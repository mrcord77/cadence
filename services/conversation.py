"""Cadence-native voice conversation — the back-and-forth ability.

Turns Cadence's own ears (Whisper STT) and voice (streaming TTS) into a
two-way spoken conversation. The "brain" is a local Ollama chat model by
default; if Ollama is unavailable it falls back to Cadence's bundled
``llm_service``. This module is self-contained and has no dependency on any
external product — it is a first-class Cadence capability.

Two shapes of conversation are supported:
  * live     — the model replies freely, in-persona (``ConversationEngine``)
  * scripted — an authored ordered flow of lines/questions (``ScriptedFlow``)

Turn-taking (push-to-talk vs. hands-free) is orchestrated by the browser page,
which drives Cadence's own streaming STT and TTS around this brain.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from config import OLLAMA_URL, CONVERSATION_MODEL, CONVERSATION_HISTORY_TURNS

DEFAULT_PERSONA = (
    "You are a warm, concise voice assistant having a spoken conversation. "
    "Reply in at most two short sentences. Ask one simple follow-up question "
    "when it is useful. Do not use lists, markdown, or emoji. Never claim to "
    "perform real-world actions (sending messages, booking, purchasing) that "
    "you cannot actually do."
)

MAX_REPLY_CHARS = 600


def _clean_reply(text: str) -> str:
    """Collapse whitespace and bound length for spoken output."""
    return " ".join(str(text).split())[:MAX_REPLY_CHARS].strip()


class ConversationEngine:
    """Live conversational brain backed by a local Ollama chat model."""

    def __init__(self, ollama_url: str | None = None, model: str | None = None):
        self.ollama_url = (ollama_url or OLLAMA_URL).rstrip("/")
        self.model = model or CONVERSATION_MODEL

    async def available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(4.0)) as client:
                response = await client.get(f"{self.ollama_url}/api/tags")
                response.raise_for_status()
                names = [m.get("name") for m in response.json().get("models", [])]
                return self.model in names
        except (httpx.HTTPError, ValueError, TypeError):
            return False

    async def warmup(self) -> None:
        """Preload the model so the first spoken turn is not cold-slow."""
        payload = {
            "model": self.model, "stream": False, "keep_alive": "30m",
            "messages": [{"role": "user", "content": "Reply with READY."}],
            "options": {"temperature": 0, "num_predict": 4},
        }
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0)) as client:
            response = await client.post(f"{self.ollama_url}/api/chat", json=payload)
            response.raise_for_status()

    async def reply(self, transcript: str, history: list[dict],
                    persona: str = "") -> str:
        """Generate the assistant's next spoken line for ``transcript``.

        ``history`` is a rolling list of {"role", "content"} turns. Falls back
        to the bundled local llm_service if Ollama cannot be reached.
        """
        transcript = (transcript or "").strip()
        if not transcript:
            return "Sorry, I didn't catch that. Could you say it again?"
        system = persona.strip() or DEFAULT_PERSONA
        messages = [{"role": "system", "content": system}]
        messages.extend(history[-CONVERSATION_HISTORY_TURNS:])
        messages.append({"role": "user", "content": transcript})
        payload = {
            "model": self.model, "stream": False, "keep_alive": "30m",
            "messages": messages,
            "options": {"temperature": 0.4, "num_predict": 160},
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(30.0)) as client:
                response = await client.post(f"{self.ollama_url}/api/chat", json=payload)
                response.raise_for_status()
            reply = _clean_reply(response.json().get("message", {}).get("content", ""))
            if reply:
                return reply
        except (httpx.HTTPError, ValueError, TypeError):
            pass
        return self._fallback(system, transcript)

    def _fallback(self, system: str, transcript: str) -> str:
        """Bundled local model (transformers) when Ollama is unavailable."""
        try:
            from services import llm_service
            if llm_service.is_available():
                text = llm_service._call_llm(system, transcript)
                cleaned = _clean_reply(text)
                if cleaned and cleaned != transcript:
                    return cleaned
        except Exception:
            pass
        return ("I'm having trouble reaching my language model right now. "
                "Please make sure a local model is running and try again.")


# ── Scripted conversation ──────────────────────────────────────────────────

@dataclass
class ScriptStep:
    say: str                       # the line the assistant speaks
    field: str | None = None       # optional key to store the caller's answer


@dataclass
class ScriptedFlow:
    """An authored, ordered conversation. Deterministic — no model calls.

    The assistant speaks ``steps[i].say``; the caller's spoken answer is stored
    under ``steps[i].field`` (when set); then it advances. When the steps run
    out the flow is complete.
    """

    steps: list[ScriptStep]
    completion: str = "Thank you. That's everything I needed."
    index: int = 0
    answers: dict = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: dict) -> "ScriptedFlow":
        steps = [ScriptStep(say=str(s.get("say", "")).strip(),
                            field=(s.get("field") or None))
                 for s in data.get("steps", []) if str(s.get("say", "")).strip()]
        if not steps:
            raise ValueError("a scripted flow needs at least one step with 'say'")
        return cls(steps=steps,
                   completion=str(data.get("completion") or cls.completion))

    def opening(self) -> str:
        self.index = 0
        return self.steps[0].say

    def advance(self, user_text: str) -> tuple[str, bool]:
        """Record the answer to the current step, return (next_line, done)."""
        current = self.steps[self.index]
        if current.field:
            self.answers[current.field] = (user_text or "").strip()
        self.index += 1
        if self.index >= len(self.steps):
            return self.completion, True
        return self.steps[self.index].say, False
