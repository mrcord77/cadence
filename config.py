"""Cadence configuration — paths and constants."""
import os

BASE = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv():
    """Load KEY=VALUE lines from a local .env into the environment.

    Dependency-free and best-effort: existing environment variables always win,
    so a new owner can configure Cadence either via .env or real env vars.
    """
    path = os.path.join(BASE, ".env")
    if not os.path.isfile(path):
        return
    try:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key, value = key.strip(), value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except OSError:
        pass


_load_dotenv()


# ── Dashboard settings (settings.json, written by the Settings page) ──
import json

SETTINGS_PATH = os.path.join(BASE, "settings.json")
_SETTINGS = {}


def _load_settings():
    global _SETTINGS
    try:
        with open(SETTINGS_PATH, encoding="utf-8") as handle:
            data = json.load(handle)
            _SETTINGS = data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        _SETTINGS = {}


def setting(key, default=None):
    """Effective value: dashboard settings.json > environment variable > default."""
    value = _SETTINGS.get(key)
    if value not in (None, ""):
        return value
    return os.environ.get(key, default)


def reload_settings():
    """Re-read settings.json after the Settings page saves a change."""
    _load_settings()


_load_settings()

UPLOADS_DIR = os.path.join(BASE, "uploads")
GENERATED_DIR = os.path.join(BASE, "generated")
PREVIEWS_DIR = os.path.join(BASE, "previews")
PROJECTS_DIR = os.path.join(BASE, "projects")
CLONED_DIR = os.path.join(BASE, "cloned-voices")

KOKORO_VOICES = {
    "American Female": [
        "af_alloy", "af_aoede", "af_bella", "af_heart", "af_jessica",
        "af_kore", "af_nicole", "af_nova", "af_river", "af_sarah", "af_sky",
    ],
    "American Male": [
        "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam",
        "am_michael", "am_onyx", "am_puck", "am_santa",
    ],
    "British Female": ["bf_alice", "bf_emma", "bf_isabella", "bf_lily"],
    "British Male": ["bm_daniel", "bm_fable", "bm_george", "bm_lewis"],
}

ALL_KOKORO_VOICE_IDS = []
for _vlist in KOKORO_VOICES.values():
    ALL_KOKORO_VOICE_IDS.extend(_vlist)

PRESETS_DIR = os.path.join(BASE, "presets")

DIRS = [UPLOADS_DIR, GENERATED_DIR, PREVIEWS_DIR, PROJECTS_DIR, CLONED_DIR, PRESETS_DIR]

SAMPLE_RATE = 24000
SENTENCE_GAP_SECONDS = 0.25
CROSSFADE_SECONDS = 0.04
EMOTION_TAGS = ["laugh", "cough", "chuckle", "sigh", "gasp"]
WHISPER_SIZES = ["tiny", "base", "small", "medium", "large", "turbo"]

EFFECTS_PRESETS = {
    "clean": {
        "label": "Clean", "builtin": True,
        "warmth_db": 0, "brightness_db": 0, "compression_ratio": 1,
        "pitch_semitones": 0, "remove_silence": False,
        "reverb_mix": 0, "reverb_decay": 0,
        "delay_ms": 0, "delay_feedback": 0,
        "chorus_depth": 0, "chorus_rate": 0,
    },
    "robotic": {
        "label": "Robotic", "builtin": True,
        "warmth_db": -2, "brightness_db": 4, "compression_ratio": 8,
        "pitch_semitones": -2, "remove_silence": False,
        "reverb_mix": 0.15, "reverb_decay": 0.3,
        "delay_ms": 30, "delay_feedback": 0.3,
        "chorus_depth": 0.7, "chorus_rate": 3.0,
    },
    "radio": {
        "label": "Radio", "builtin": True,
        "warmth_db": -3, "brightness_db": 5, "compression_ratio": 8,
        "pitch_semitones": 0, "remove_silence": False,
        "reverb_mix": 0.05, "reverb_decay": 0.1,
        "delay_ms": 0, "delay_feedback": 0,
        "chorus_depth": 0, "chorus_rate": 0,
    },
    "echo_chamber": {
        "label": "Echo Chamber", "builtin": True,
        "warmth_db": 1, "brightness_db": -1, "compression_ratio": 3,
        "pitch_semitones": 0, "remove_silence": False,
        "reverb_mix": 0.5, "reverb_decay": 0.5,
        "delay_ms": 200, "delay_feedback": 0.45,
        "chorus_depth": 0, "chorus_rate": 0,
    },
    "deep_voice": {
        "label": "Deep Voice", "builtin": True,
        "warmth_db": 5, "brightness_db": -2, "compression_ratio": 6,
        "pitch_semitones": -4, "remove_silence": False,
        "reverb_mix": 0.15, "reverb_decay": 0.3,
        "delay_ms": 0, "delay_feedback": 0,
        "chorus_depth": 0, "chorus_rate": 0,
    },
}

# ── Server ──
# Where the app binds. Override to expose on your LAN or a different port.
HOST = str(setting("CADENCE_HOST", "127.0.0.1"))
PORT = int(setting("CADENCE_PORT", "8877"))

# ── Compute device ──
# Which device each model runs on. "auto" picks CUDA when available, else CPU,
# so a fresh machine works with no configuration. Override per engine with a
# torch device string ("cuda", "cuda:0", "cuda:1", "cpu").
CHATTERBOX_DEVICE = str(setting("CADENCE_CHATTERBOX_DEVICE", "auto"))
WHISPER_DEVICE = str(setting("CADENCE_WHISPER_DEVICE", "auto"))
QWEN3_DEVICE = str(setting("CADENCE_QWEN3_DEVICE", "auto"))
CHATTERBOX_ENABLED = str(setting("CADENCE_CHATTERBOX_ENABLED", "true")).lower() in {"1", "true", "yes", "on"}


def resolve_device(preference: str = "auto") -> str:
    """Map a device preference to a concrete torch device string.

    "auto" -> "cuda:0" when a CUDA GPU is present, otherwise "cpu". Any other
    value is passed through unchanged so an owner can pin a specific device.
    """
    preference = (preference or "auto").strip().lower()
    if preference != "auto":
        return preference
    try:
        import torch
        return "cuda:0" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


# ── Conversation mode (native back-and-forth voice) ──
# Local LLM "brain" for live conversation. Defaults to a local Ollama server;
# override with env vars. No cloud, no keys required.
OLLAMA_URL = str(setting("CADENCE_OLLAMA_URL", "http://127.0.0.1:11434"))
CONVERSATION_MODEL = str(setting("CADENCE_CONVERSATION_MODEL", "qwen2.5:7b-instruct-q8_0"))
CONVERSATION_HISTORY_TURNS = 8
