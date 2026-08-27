"""Voice library management — CRUD, versioning, scoring."""
import os, json, shutil, subprocess
from datetime import datetime
from pathlib import Path

import soundfile as sf
from config import CLONED_DIR, UPLOADS_DIR
from models.voice import Voice


class VoiceService:
    def __init__(self):
        os.makedirs(CLONED_DIR, exist_ok=True)

    def list_cloned(self) -> list[dict]:
        voices = []
        if not os.path.isdir(CLONED_DIR):
            return voices
        for name in sorted(os.listdir(CLONED_DIR)):
            settings_path = os.path.join(CLONED_DIR, name, "settings.json")
            if os.path.isfile(settings_path):
                with open(settings_path) as f:
                    info = json.load(f)
                info["id"] = name
                voices.append(info)
        return voices

    def save(self, name: str, ref_wav_path: str, settings: dict,
             preview_wav_path: str = None) -> str:
        safe = name.lower().replace(" ", "-")
        dest = os.path.join(CLONED_DIR, safe)
        os.makedirs(dest, exist_ok=True)
        shutil.copy2(ref_wav_path, os.path.join(dest, "ref.wav"))
        settings["name"] = name
        settings["created"] = datetime.now().isoformat(timespec="seconds")
        with open(os.path.join(dest, "settings.json"), "w") as f:
            json.dump(settings, f, indent=2)
        if preview_wav_path and os.path.isfile(preview_wav_path):
            shutil.copy2(preview_wav_path, os.path.join(dest, "preview.wav"))
        return dest

    def delete(self, voice_id: str) -> bool:
        path = os.path.join(CLONED_DIR, voice_id)
        if os.path.isdir(path):
            shutil.rmtree(path)
            return True
        return False

    def use(self, voice_id: str) -> dict:
        ref_path = os.path.join(CLONED_DIR, voice_id, "ref.wav")
        settings_path = os.path.join(CLONED_DIR, voice_id, "settings.json")
        if not os.path.isfile(ref_path):
            return None
        upload_id = f"clone_{voice_id}.wav"
        dest = os.path.join(UPLOADS_DIR, upload_id)
        shutil.copy2(ref_path, dest)
        settings = {}
        if os.path.isfile(settings_path):
            with open(settings_path) as f:
                settings = json.load(f)
        return {"ref_file_id": upload_id, "settings": settings}

    def create_version(self, voice_id: str, ref_wav: str, settings: dict) -> str:
        voice_dir = os.path.join(CLONED_DIR, voice_id)
        existing = [d for d in os.listdir(voice_dir) if d.startswith("v") and d[1:].isdigit()] if os.path.isdir(voice_dir) else []
        next_v = f"v{len(existing) + 1}"
        version_dir = os.path.join(voice_dir, next_v)
        os.makedirs(version_dir, exist_ok=True)
        shutil.copy2(ref_wav, os.path.join(version_dir, "ref.wav"))
        settings["version"] = next_v
        settings["created"] = datetime.now().isoformat(timespec="seconds")
        with open(os.path.join(version_dir, "settings.json"), "w") as f:
            json.dump(settings, f, indent=2)
        return next_v

    def score_voice(self, original_wav: str, cloned_wav: str) -> dict:
        """Score voice clone quality using Resemblyzer embeddings."""
        try:
            from resemblyzer import VoiceEncoder, preprocess_wav
            import numpy as np
            encoder = VoiceEncoder()
            orig_embed = encoder.embed_utterance(preprocess_wav(Path(original_wav)))
            clone_embed = encoder.embed_utterance(preprocess_wav(Path(cloned_wav)))
            similarity = float(np.dot(orig_embed, clone_embed))
            return {
                "similarity": round(similarity * 100, 1),
                "stability": None,
                "emotional_range": None,
            }
        except ImportError:
            return {"similarity": None, "stability": None, "emotional_range": None,
                    "error": "Install resemblyzer: pip install resemblyzer"}
        except Exception as e:
            return {"similarity": None, "error": str(e)}
