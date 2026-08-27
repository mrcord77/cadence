"""Cadence configuration — paths and constants."""
import os

BASE = os.path.dirname(os.path.abspath(__file__))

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

# ── Conversation mode (native back-and-forth voice) ──
# Local LLM "brain" for live conversation. Defaults to a local Ollama server;
# override with env vars. No cloud, no keys required.
OLLAMA_URL = os.environ.get("CADENCE_OLLAMA_URL", "http://127.0.0.1:11434")
CONVERSATION_MODEL = os.environ.get("CADENCE_CONVERSATION_MODEL", "qwen2.5:7b-instruct-q8_0")
CONVERSATION_HISTORY_TURNS = 8
