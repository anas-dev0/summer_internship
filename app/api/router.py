from fastapi import APIRouter

from app.api.routes import health, auth , ingestion , conversations, models

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(ingestion.router)
api_router.include_router(conversations.router)
api_router.include_router(models.router)
