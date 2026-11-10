"""Gym logos: the owner (or the Veltrix team) uploads one; the sign-in page and every dashboard show it."""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit, parse_uuid
from ..db import get_db
from ..security import AdminUser, User, current_platform_admin
from ..services.logo import process_logo

router = APIRouter(tags=["branding"])


class LogoIn(BaseModel):
    data_url: str = Field(..., max_length=1_500_000)


def save_logo(db, tenant_id: str, data_url: str, by: str) -> str:
    png, webp, etag = process_logo(data_url)
    db.execute(
        text("""
            insert into gym_logos (tenant_id, png, webp, etag, updated_by, updated_at)
            values (:t, :p, :w, :e, :b, now())
            on conflict (tenant_id) do update set png = excluded.png, webp = excluded.webp, etag = excluded.etag,
              updated_by = excluded.updated_by, updated_at = now()
        """),
        {"t": tenant_id, "p": png, "w": webp, "e": etag, "b": by[:120]},
    )
    return etag


def logo_version(db, tenant_id: str) -> str | None:
    return db.execute(text("select etag from gym_logos where tenant_id = :t"), {"t": tenant_id}).scalar()


@router.put("/gym/logo")
def put_logo(body: LogoIn, user: User = AdminUser, db=Depends(get_db)):
    etag = save_logo(db, user.tenant_id, body.data_url, f"owner:{user.id}")
    audit(db, user.tenant_id, user.id, "gym.logo_updated")
    db.commit()
    return {"logo_v": etag}


@router.delete("/gym/logo")
def delete_logo(user: User = AdminUser, db=Depends(get_db)):
    db.execute(text("delete from gym_logos where tenant_id = :t"), {"t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "gym.logo_removed")
    db.commit()
    return {"ok": True}


@router.put("/platform/gyms/{gym_id}/logo")
def platform_put_logo(gym_id: str, body: LogoIn, admin=Depends(current_platform_admin), db=Depends(get_db)):
    gid = parse_uuid(gym_id)
    if db.execute(text("select 1 from tenants where id = :t"), {"t": gid}).first() is None:
        raise HTTPException(404, "Gym not found")
    etag = save_logo(db, gid, body.data_url, f"platform:{admin.email}")
    audit(db, gid, None, "platform.logo_updated", gid, {"by": admin.email})
    db.commit()
    return {"logo_v": etag}


@router.delete("/platform/gyms/{gym_id}/logo")
def platform_delete_logo(gym_id: str, admin=Depends(current_platform_admin), db=Depends(get_db)):
    gid = parse_uuid(gym_id)
    db.execute(text("delete from gym_logos where tenant_id = :t"), {"t": gid})
    audit(db, gid, None, "platform.logo_removed", gid, {"by": admin.email})
    db.commit()
    return {"ok": True}


@router.get("/auth/gym/{code}/logo")
def public_logo(code: str, fmt: str = Query("webp", pattern="^(webp|png)$"), db=Depends(get_db)):
    """Public on purpose: the sign-in page needs it before anyone is signed in. Cached hard, busted by ?v=."""
    row = db.execute(
        text("""select l.png, l.webp, l.etag from gym_logos l join tenants t on t.id = l.tenant_id
                where t.code = :c and t.active"""),
        {"c": code.strip().lower()},
    ).mappings().first()
    if row is None:
        raise HTTPException(404, "No logo")
    body, mime = (bytes(row["webp"]), "image/webp") if fmt == "webp" else (bytes(row["png"]), "image/png")
    return Response(body, media_type=mime, headers={
        "Cache-Control": "public, max-age=86400", "ETag": f'"{row["etag"]}-{fmt}"', "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "cross-origin",
    })
