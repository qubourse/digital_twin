from fastapi import APIRouter

from app.api.v1 import chat, knowledge, memory, usage

router = APIRouter()
router.include_router(chat.router)
router.include_router(knowledge.router)
router.include_router(memory.router)
router.include_router(usage.router)
