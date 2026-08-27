"""Settings API — powers the dashboard Settings page.

  GET  /api/settings                current values + metadata (+ Ollama models)
  POST /api/settings                validate & save; live-applies the brain
  GET  /api/settings/ollama-models  list models at a given Ollama URL

Conversation settings apply immediately; device/host/port need a restart, which
the response flags so the UI can tell the owner.
"""
from __future__ import annotations

import traceback

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

import config
from services import settings_store
from services.conversation import ConversationEngine

router = APIRouter(prefix="/api/settings", tags=["Settings"])


async def _ollama_models(url: str) -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(4.0)) as client:
            response = await client.get(f"{url.rstrip('/')}/api/tags")
            response.raise_for_status()
            return [m.get("name") for m in response.json().get("models", []) if m.get("name")]
    except (httpx.HTTPError, ValueError, TypeError):
        return []


@router.get("")
async def get_settings(request: Request):
    """Return every setting's effective value plus the installed Ollama models."""
    fields = settings_store.effective()
    url = config.setting("CADENCE_OLLAMA_URL", "http://127.0.0.1:11434")
    return {"fields": fields, "ollama_url": url, "ollama_models": await _ollama_models(url)}


@router.get("/ollama-models")
async def ollama_models(url: str = ""):
    """Probe an Ollama server (as the owner types a URL) for its models."""
    target = url.strip() or config.setting("CADENCE_OLLAMA_URL", "http://127.0.0.1:11434")
    models = await _ollama_models(target)
    return {"url": target, "reachable": bool(models) or await _reachable(target), "models": models}


async def _reachable(url: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(3.0)) as client:
            r = await client.get(f"{url.rstrip('/')}/api/tags")
            return r.status_code == 200
    except httpx.HTTPError:
        return False


@router.post("")
async def save_settings(request: Request):
    """Validate and persist settings; live-apply the conversation brain."""
    try:
        body = await request.json()
        before = {f["key"]: f["value"] for f in settings_store.effective()}
        saved = settings_store.save(body if isinstance(body, dict) else {})

        # Live-apply conversation brain (no model reload needed).
        if "CADENCE_OLLAMA_URL" in saved or "CADENCE_CONVERSATION_MODEL" in saved:
            config.OLLAMA_URL = config.setting("CADENCE_OLLAMA_URL", "http://127.0.0.1:11434")
            config.CONVERSATION_MODEL = config.setting("CADENCE_CONVERSATION_MODEL", "qwen2.5:7b-instruct-q8_0")
            request.app.state.conversation_engine = ConversationEngine(
                ollama_url=config.OLLAMA_URL, model=config.CONVERSATION_MODEL)

        restart_keys = [k for k in saved
                        if settings_store.FIELDS[k]["restart"] and str(saved[k]) != str(before.get(k))]
        return {"saved": saved, "needs_restart": bool(restart_keys), "restart_keys": restart_keys}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    except Exception as exc:
        print(f"SETTINGS SAVE ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(exc)})
