"""LLM feature API routes — refine, rewrite, compose."""
import asyncio
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api")


@router.get("/llm/status")
async def llm_status():
    from services.llm_service import is_available, _get_provider
    return {"available": is_available(), "provider": _get_provider()}


@router.post("/llm/refine")
async def refine(request: Request):
    from services.llm_service import refine_transcript, is_available
    if not is_available():
        return JSONResponse(status_code=503, content={"error": "No LLM available. Set CADENCE_LLM_API_KEY + CADENCE_LLM_API_URL or install a local model."})
    body = await request.json()
    text = body.get("text", "").strip()
    if not text:
        return JSONResponse(status_code=400, content={"error": "text is required"})
    result = await asyncio.to_thread(refine_transcript, text)
    return {"original": text, "refined": result}


@router.post("/llm/rewrite")
async def rewrite(request: Request):
    from services.llm_service import rewrite_as_persona, is_available
    if not is_available():
        return JSONResponse(status_code=503, content={"error": "No LLM available"})
    body = await request.json()
    text = body.get("text", "").strip()
    personality = body.get("personality", "").strip()
    if not text or not personality:
        return JSONResponse(status_code=400, content={"error": "text and personality are required"})
    result = await asyncio.to_thread(rewrite_as_persona, text, personality)
    return {"original": text, "rewritten": result, "personality": personality}


@router.post("/llm/compose")
async def compose(request: Request):
    from services.llm_service import compose_as_persona, is_available
    if not is_available():
        return JSONResponse(status_code=503, content={"error": "No LLM available"})
    body = await request.json()
    personality = body.get("personality", "").strip()
    context = body.get("context", "").strip()
    if not personality:
        return JSONResponse(status_code=400, content={"error": "personality is required"})
    result = await asyncio.to_thread(compose_as_persona, personality, context)
    return {"composed": result, "personality": personality}


@router.post("/voices/{voice_id}/personality")
async def set_personality(voice_id: str, request: Request):
    """Set or update the personality field on a cloned voice."""
    import os, json
    from config import CLONED_DIR
    settings_path = os.path.join(CLONED_DIR, voice_id, "settings.json")
    if not os.path.isfile(settings_path):
        return JSONResponse(status_code=404, content={"error": "Voice not found"})
    body = await request.json()
    with open(settings_path) as f:
        settings = json.load(f)
    settings["personality"] = body.get("personality", "")
    with open(settings_path, "w") as f:
        json.dump(settings, f, indent=2)
    return {"saved": True, "voice_id": voice_id}


@router.get("/voices/{voice_id}/personality")
async def get_personality(voice_id: str):
    import os, json
    from config import CLONED_DIR
    settings_path = os.path.join(CLONED_DIR, voice_id, "settings.json")
    if not os.path.isfile(settings_path):
        return JSONResponse(status_code=404, content={"error": "Voice not found"})
    with open(settings_path) as f:
        settings = json.load(f)
    return {"personality": settings.get("personality", ""), "voice_id": voice_id}
