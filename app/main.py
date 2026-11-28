from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.services.s3_client import create_bucket_if_not_exists
from app.api.router import api_router
from app.core.config import settings
from app.db.init_db import init_db
from app.services.observability import flush as flush_traces


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_bucket_if_not_exists()
    # For production, prefer Alembic migrations over create_all.
    await init_db()
    yield
    flush_traces()  # send buffered Langfuse events before the process exits

def create_application() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        debug=settings.DEBUG,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
        lifespan=lifespan,
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(api_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_application()
