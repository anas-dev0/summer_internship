from sqlalchemy.ext.asyncio import create_async_engine,  async_sessionmaker

from app.core.config import settings



engine = create_async_engine(settings.DATABASE_URL, pool_size=20, max_overflow=10)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)
