"""How members pay the gym by scanning: the owner's UPI ID and, optionally, the scanner image from their payments app."""
import base64
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import audit
from ..db import get_db
from ..security import AdminUser, AnyUser, User
from ..services.logo import process_logo

router = APIRouter(prefix="/gym/pay", tags=["gym"])

UPI_RE = re.compile(r"^[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9]{1,31}$")


class PayIn(BaseModel):
    upi_id: str = Field("", max_length=100)
    upi_name: str = Field("", max_length=60)


class QrIn(BaseModel):
    data_url: str = Field(..., max_length=1_500_000)


@router.get("")
def get_pay(user: User = AnyUser, db=Depends(get_db)):
    t = db.execute(text("select name, upi_id, upi_name from tenants where id = :t"), {"t": user.tenant_id}).mappings().first()
    qr = db.execute(text("select png, etag from gym_pay_qr where tenant_id = :t"), {"t": user.tenant_id}).mappings().first()
    return {
        "gym_name": t["name"], "upi_id": t["upi_id"], "upi_name": t["upi_name"] or t["name"],
        "qr_image": ("data:image/png;base64," + base64.b64encode(bytes(qr["png"])).decode()) if qr else None,
        "enabled": bool(t["upi_id"] or qr),
    }


@router.put("")
def put_pay(body: PayIn, user: User = AdminUser, db=Depends(get_db)):
    upi = body.upi_id.strip().lower()
    if upi and not UPI_RE.match(upi):
        raise HTTPException(422, "That does not look like a UPI ID. It looks like name@bank.")
    db.execute(
        text("update tenants set upi_id = :u, upi_name = :n where id = :t"),
        {"u": upi, "n": body.upi_name.strip(), "t": user.tenant_id},
    )
    audit(db, user.tenant_id, user.id, "gym.upi_updated", "", {"upi_id": upi})
    db.commit()
    return {"ok": True}


@router.put("/qr")
def put_qr(body: QrIn, user: User = AdminUser, db=Depends(get_db)):
    png, _webp, etag = process_logo(body.data_url, side=900, what="scanner image")
    db.execute(
        text("""
            insert into gym_pay_qr (tenant_id, png, etag, updated_at) values (:t, :p, :e, now())
            on conflict (tenant_id) do update set png = excluded.png, etag = excluded.etag, updated_at = now()
        """),
        {"t": user.tenant_id, "p": png, "e": etag},
    )
    audit(db, user.tenant_id, user.id, "gym.pay_qr_updated")
    db.commit()
    return {"ok": True}


@router.delete("/qr")
def delete_qr(user: User = AdminUser, db=Depends(get_db)):
    db.execute(text("delete from gym_pay_qr where tenant_id = :t"), {"t": user.tenant_id})
    audit(db, user.tenant_id, user.id, "gym.pay_qr_removed")
    db.commit()
    return {"ok": True}
