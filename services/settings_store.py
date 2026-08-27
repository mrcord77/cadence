"""Dashboard-managed settings — the Settings page reads and writes these.

Values are stored in ``settings.json`` (git-ignored, per-owner) and layered by
``config.setting()`` as: dashboard settings > environment variable > default.
This lets a non-technical owner configure Cadence entirely from the UI, while
advanced users can still use env vars or .env.

Each field declares whether changing it needs a restart. The conversation
brain (Ollama URL/model) applies live; anything that loads a model at startup
(devices, engine toggle, host/port) takes effect on the next launch.
"""
from __future__ import annotations

import json
import os
import re

import config

DEVICE_RE = re.compile(r"^(auto|cpu|cuda|cuda:[0-7])$")

# key, default, needs_restart, validator (returns cleaned value or raises ValueError)
FIELDS: dict[str, dict] = {
    "CADENCE_OLLAMA_URL": {"default": "http://127.0.0.1:11434", "restart": False,
                            "label": "Conversation model server (Ollama URL)",
                            "group": "Conversation", "kind": "text"},
    "CADENCE_CONVERSATION_MODEL": {"default": "qwen2.5:7b-instruct-q8_0", "restart": False,
                                    "label": "Conversation model", "group": "Conversation", "kind": "text"},
    "CADENCE_CHATTERBOX_DEVICE": {"default": "auto", "restart": True,
                                   "label": "Voice-cloning device", "group": "Hardware", "kind": "device"},
    "CADENCE_WHISPER_DEVICE": {"default": "auto", "restart": True,
                                "label": "Transcription device", "group": "Hardware", "kind": "device"},
    "CADENCE_QWEN3_DEVICE": {"default": "auto", "restart": True,
                              "label": "Qwen3-TTS device", "group": "Hardware", "kind": "device"},
    "CADENCE_CHATTERBOX_ENABLED": {"default": "true", "restart": True,
                                    "label": "Enable voice cloning (Chatterbox)", "group": "Hardware", "kind": "bool"},
    "CADENCE_HOST": {"default": "127.0.0.1", "restart": True,
                      "label": "Bind address", "group": "Server (advanced)", "kind": "text"},
    "CADENCE_PORT": {"default": "8877", "restart": True,
                      "label": "Port", "group": "Server (advanced)", "kind": "int"},
}


def _clean(key: str, value) -> str:
    spec = FIELDS[key]
    text = str(value).strip()
    kind = spec["kind"]
    if kind == "device":
        if not DEVICE_RE.match(text.lower()):
            raise ValueError(f"{spec['label']}: use auto, cpu, cuda, or cuda:0…cuda:7")
        return text.lower()
    if kind == "bool":
        return "true" if text.lower() in {"1", "true", "yes", "on"} else "false"
    if kind == "int":
        if not text.isdigit() or not (1 <= int(text) <= 65535):
            raise ValueError(f"{spec['label']}: must be a port between 1 and 65535")
        return text
    if kind == "text":
        if len(text) > 500:
            raise ValueError(f"{spec['label']}: too long")
        return text
    return text


def load_raw() -> dict:
    try:
        with open(config.SETTINGS_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
            return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def effective() -> list[dict]:
    """Current value of every field, with default and restart metadata."""
    stored = load_raw()
    out = []
    for key, spec in FIELDS.items():
        out.append({
            "key": key, "label": spec["label"], "group": spec["group"],
            "kind": spec["kind"], "restart": spec["restart"],
            "default": spec["default"],
            "value": str(config.setting(key, spec["default"])),
            "overridden_by_env": key not in stored and key in os.environ,
        })
    return out


def save(partial: dict) -> dict:
    """Validate and persist a partial settings update; returns cleaned values."""
    if not isinstance(partial, dict):
        raise ValueError("settings payload must be an object")
    stored = load_raw()
    cleaned = {}
    for key, value in partial.items():
        if key not in FIELDS:
            continue
        stored[key] = cleaned[key] = _clean(key, value)
    tmp = config.SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(stored, handle, indent=2)
    os.replace(tmp, config.SETTINGS_PATH)
    config.reload_settings()
    return cleaned
