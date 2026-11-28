from collections.abc import AsyncIterator
from typing import Annotated
from fastapi import Depends , HTTPException , status
from app.models.users import User 
from jwt.exceptions import InvalidTokenError
from uuid import UUID
from app.db.session import AsyncSessionLocal
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from app.api.security import oauth2_scheme
from app.core.config import settings

async def get_db() -> AsyncIterator[AsyncSession]:
    """One session per request, always closed afterwards so its connection
    returns to the pool (the previous version never closed it, leaking
    connections until the garbage collector terminated them)."""
    async with AsyncSessionLocal() as db:
        yield db


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        id = payload.get("sub")
        if id is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception
    user = await db.get(User, UUID(id))
    if user is None:
        raise credentials_exception
    return user
