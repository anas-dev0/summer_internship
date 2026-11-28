from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.schemas.doc import ChatModelOption
from app.services.llm import chat_model_options

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ChatModelOption], dependencies=[Depends(get_current_user)])
def list_chat_models():
    """Chat models enabled on the server (CHAT_MODEL + CHAT_MODELS)."""
    return chat_model_options()
