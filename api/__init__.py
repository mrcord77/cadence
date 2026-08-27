from fastapi import APIRouter
from .generation import router as generation_router
from .voices import router as voices_router
from .projects import router as projects_router
from .transcription import router as transcription_router
from .downloads import router as downloads_router
from .batch import router as batch_router
from .jobs import router as jobs_router
from .mcp import router as mcp_router
from .llm import router as llm_router
from .streaming import router as streaming_router
from .conversation import router as conversation_router
from .settings import router as settings_router

api_router = APIRouter()
api_router.include_router(generation_router)
api_router.include_router(voices_router)
api_router.include_router(projects_router)
api_router.include_router(transcription_router)
api_router.include_router(downloads_router)
api_router.include_router(batch_router)
api_router.include_router(jobs_router)
api_router.include_router(mcp_router)
api_router.include_router(llm_router)
api_router.include_router(streaming_router)
api_router.include_router(conversation_router)
api_router.include_router(settings_router)
