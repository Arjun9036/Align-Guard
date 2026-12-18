"""Authentication & Role Session routes for AlignGuard."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.security import AuthUser, VALID_ROLES, create_access_token, get_current_user

router = APIRouter(prefix="/auth", tags=["Auth"])


class LoginRequest(BaseModel):
    user_id: str
    full_name: str
    role: str


@router.post("/login")
def login(req: LoginRequest) -> dict:
    if req.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Role must be one of {VALID_ROLES}")
    token = create_access_token(user_id=req.user_id, full_name=req.full_name, role=req.role)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"user_id": req.user_id, "full_name": req.full_name, "role": req.role},
    }


@router.get("/me")
def whoami(user: AuthUser = Depends(get_current_user)) -> dict:
    return {"user_id": user.user_id, "full_name": user.full_name, "role": user.role}
