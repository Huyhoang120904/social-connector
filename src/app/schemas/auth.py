from pydantic import BaseModel, EmailStr

from app.schemas.user import UserCreate


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RegisterIn(UserCreate):
    pass


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshIn(BaseModel):
    refresh_token: str
