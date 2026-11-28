from app.db.base_class import Base
from app.db.session import engine

# Import all models here so they are registered on Base.metadata
# before create_all is called.
import app.models  # noqa: F401 - registers models on Base.metadata


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
