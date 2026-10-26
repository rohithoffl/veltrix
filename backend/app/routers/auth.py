from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..common import parse_uuid
from ..db import get_db
from ..security import create_token, current_user, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    tenant_id: str = Field(..., max_length=64)
    email: str = Field(..., max_length=120)
    password: str = Field(..., max_length=200)


@router.post("/login")
def login(body: LoginIn, db=Depends(get_db)):
    tenant_id = parse_uuid(body.tenant_id.strip())
    user = db.execute(
        text("""
            select id, tenant_id, email, role, password_hash
            from users
            where tenant_id = :t and email = lower(:e)
        """),
        {"t": tenant_id, "e": body.email.strip()},
    ).mappings().first()

    # Same message for a wrong gym, email or password, so the form does not reveal which accounts exist.
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(401, "Wrong gym ID, email or password")

    token = create_token(user["id"], user["tenant_id"], user["role"], user["email"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"]}


@router.get("/me")
def me(user: dict = Depends(current_user), db=Depends(get_db)):
    row = db.execute(
        text("select full_name, email, role from users where id = :u and tenant_id = :t"),
        {"u": user["id"], "t": user["tenant_id"]},
    ).mappings().first()
    if row is None:
        raise HTTPException(401, "This account no longer exists")
    return dict(row)
