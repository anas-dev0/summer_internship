from fastapi import APIRouter, Depends, HTTPException, status
from datetime import datetime, timedelta, timezone
from typing import Annotated
import jwt
from fastapi.security import  OAuth2PasswordRequestForm
from pwdlib import PasswordHash
from app.models.users import User
from app.api.deps import get_db
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from app.schemas.users import  UserOut, UserRegister
from uuid import UUID
from app.core.config import settings
from app.api.deps import get_current_user
from app.api.security import oauth2_scheme
from app.schemas.reponse import APIResponse
ACCESS_TOKEN_EXPIRE_MINUTES = 30

class Token(BaseModel):
    access_token: str
    token_type: str


password_hash = PasswordHash.recommended()


router = APIRouter(prefix="/auth", tags=["auth"])


def verify_password(plain_password, hashed_password):
    return password_hash.verify(plain_password, hashed_password)


def get_password_hash(password):
    return password_hash.hash(password)


async def get_user(db: AsyncSession, email: str) -> User | None:
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | bool:
    user = await get_user(db, email)
    if not user:
        return False
    if not verify_password(password, user.hashed_password):  # match your actual column name
        return False
    return user


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=15)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


@router.post("/token")
async def login_for_access_token(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Token:
    user = await authenticate_user(db, form_data.username, form_data.password)
    print(user)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(user.id)}, expires_delta=access_token_expires
    )
    return Token(access_token=access_token, token_type="bearer")


@router.get("/users/me/")
async def read_users_me(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserOut:
    return current_user


@router.post("/register", response_model=APIResponse[UserOut] , response_model_exclude_none=True)
async def register(user: UserRegister, db: Annotated[AsyncSession, Depends(get_db)]):
    hashed_pass = get_password_hash(user.password)
    try:
        new_user = User(email=user.email, hashed_password=hashed_pass, full_name=user.full_name)
        db.add(new_user)
        await db.commit()
        await db.refresh(new_user)
        return APIResponse(code = 201 , message = "user created sucseesfully" , data = new_user)
    except Exception as err :
        return APIResponse(code = 409 , message = str(err) , data = None)