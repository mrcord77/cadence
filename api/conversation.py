"""Conversation API — the native back-and-forth brain for Cadence.

The browser page drives Cadence's own streaming STT and TTS for ears and
voice; these routes are the "brain" in the middle:

  POST /api/conversation/reply   live model reply given transcript + history
  POST /api/conversation/script  next line of an authored scripted flow
  GET  /api/conversation/status  whether the local model is reachable

No dependency on any external product — all local.
"""
from __future__ import annotations

import traceback

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from config import CONVERSATION_MODEL
from services.conversation import ConversationEngine, ScriptedFlow

router = APIRouter(prefix="/api/conversation", tags=["Conversation"])

MAX_TRANSCRIPT = 4000
MAX_HISTORY = 32


def _engine(request: Request) -> ConversationEngine:
    engine = getattr(request.app.state, "conversation_engine", None)
    if engine is None:
        engine = ConversationEngine()
        request.app.state.conversation_engine = engine
    return engine


def _sanitize_history(raw) -> list[dict]:
    history = []
    if isinstance(raw, list):
        for turn in raw[-MAX_HISTORY:]:
            role = turn.get("role") if isinstance(turn, dict) else None
            content = turn.get("content") if isinstance(turn, dict) else None
            if role in {"user", "assistant"} and isinstance(content, str):
                history.append({"role": role, "content": content[:MAX_TRANSCRIPT]})
    return history


@router.get("/status")
async def conversation_status(request: Request):
    """Report whether the local conversation model is reachable."""
    engine = _engine(request)
    return {"model": engine.model, "ollama_url": engine.ollama_url,
            "available": await engine.available()}


@router.post("/reply")
async def conversation_reply(request: Request):
    """Generate the assistant's next spoken line (live mode)."""
    try:
        body = await request.json()
        transcript = str(body.get("transcript", ""))[:MAX_TRANSCRIPT]
        persona = str(body.get("persona", ""))[:2000]
        history = _sanitize_history(body.get("history"))
        reply = await _engine(request).reply(transcript, history, persona)
        return {"reply": reply}
    except Exception as exc:
        print(f"CONVERSATION REPLY ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(exc)})


@router.post("/warmup")
async def conversation_warmup(request: Request):
    """Preload the model so the first turn isn't cold-slow (best-effort)."""
    try:
        await _engine(request).warmup()
        return {"warmed": True, "model": CONVERSATION_MODEL}
    except Exception as exc:
        return JSONResponse(status_code=200, content={"warmed": False, "error": str(exc)})


@router.post("/script")
async def conversation_script(request: Request):
    """Advance an authored scripted flow.

    Body: {script:{steps:[...],completion}, index, answers, user_text, start}.
    On ``start`` returns the opening line; otherwise records the answer for the
    current step and returns the next line plus whether the flow is complete.
    """
    try:
        body = await request.json()
        flow = ScriptedFlow.from_json(body.get("script") or {})
        flow.index = int(body.get("index", 0) or 0)
        answers = body.get("answers")
        if isinstance(answers, dict):
            flow.answers = answers
        if body.get("start"):
            return {"reply": flow.opening(), "index": 0, "done": False, "answers": flow.answers}
        if not 0 <= flow.index < len(flow.steps):
            return JSONResponse(status_code=400, content={"error": "index out of range"})
        reply, done = flow.advance(str(body.get("user_text", "")))
        return {"reply": reply, "index": flow.index, "done": done, "answers": flow.answers}
    except ValueError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    except Exception as exc:
        print(f"CONVERSATION SCRIPT ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(exc)})
