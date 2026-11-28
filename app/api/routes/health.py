from fastapi import APIRouter

from app.services.observability import TRACING_ENABLED

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check() -> dict:
    return {"status": "ok", "tracing": TRACING_ENABLED}
