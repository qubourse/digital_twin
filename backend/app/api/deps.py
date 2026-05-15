from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.services.llm import LLMClient, build_llm_client


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLMClient:
    return build_llm_client(
        openai_api_key=settings.openai_api_key,
        openai_base_url=settings.openai_base_url,
        openai_model=settings.openai_model,
    )
