"""Transcription API routes."""
import os, asyncio
from fastapi import APIRouter, Request

from config import UPLOADS_DIR

router = APIRouter(prefix="/api", tags=["Transcription"])


@router.post("/transcribe")
async def transcribe(request: Request):
    body = await request.json()
    wav_path = os.path.join(UPLOADS_DIR, body["file_id"])
    model_size = body.get("model_size", None)

    whisper = request.app.state.whisper
    if not whisper or (model_size and whisper.model_size != model_size):
        from engines.whisper import WhisperProvider
        whisper = WhisperProvider(model_size=model_size)
        request.app.state.whisper = whisper
    verbatim = body.get("verbatim", True)
    result = await asyncio.to_thread(whisper.transcribe, wav_path, verbatim=verbatim)
    return {"text": result, "model_size": whisper.model_size}


@router.get("/whisper/models")
async def whisper_models(request: Request):
    from engines.whisper import WHISPER_MODELS, DEFAULT_WHISPER_SIZE
    current = request.app.state.whisper.model_size if request.app.state.whisper else None
    return {
        "models": list(WHISPER_MODELS.keys()),
        "default": DEFAULT_WHISPER_SIZE,
        "current": current,
    }
