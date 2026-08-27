"""Whisper transcription provider with selectable model size."""
import os

import torch

WHISPER_MODELS = {
    "tiny": "openai/whisper-tiny",
    "base": "openai/whisper-base",
    "small": "openai/whisper-small",
    "medium": "openai/whisper-medium",
    "large": "openai/whisper-large-v3",
    "turbo": "openai/whisper-large-v3-turbo",
}

DEFAULT_WHISPER_SIZE = "base"


class WhisperProvider:
    def __init__(self, model_size=None, device=None):
        from transformers import pipeline as hf_pipeline
        from config import WHISPER_DEVICE, resolve_device
        device = resolve_device(device or WHISPER_DEVICE)
        size = model_size or DEFAULT_WHISPER_SIZE
        model_id = WHISPER_MODELS.get(size, WHISPER_MODELS[DEFAULT_WHISPER_SIZE])
        configured = os.getenv("CADENCE_WHISPER_MODEL_PATH", "").strip()
        bundled = os.path.abspath(os.path.join(
            os.path.dirname(__file__), "..", ".model-cache", f"whisper-{size}"))
        model_source = configured or (bundled if os.path.isfile(
            os.path.join(bundled, "config.json")) else model_id)
        self.model_size = size
        # float16 only helps on CUDA; CPU inference must stay float32.
        dtype = torch.float16 if str(device).startswith("cuda") else torch.float32
        print(f"Loading Whisper ({size}) on {device} from {model_source}...")
        self.pipe = hf_pipeline(
            "automatic-speech-recognition",
            model=model_source,
            device=device,
            torch_dtype=dtype,
        )

    def transcribe(self, wav_path: str, verbatim: bool = False) -> str:
        if verbatim:
            try:
                result = self.pipe(wav_path, return_timestamps="word")
                words = [c.get("text", "").strip() for c in result.get("chunks", []) if c.get("text", "").strip()]
                if words:
                    return " ".join(words)
            except Exception:
                pass
        result = self.pipe(wav_path)
        return result["text"].strip()

    def word_timestamps(self, wav_path: str) -> list[dict]:
        try:
            result = self.pipe(wav_path, return_timestamps="word")
            words = []
            for chunk in result.get("chunks", []):
                text = chunk.get("text", "").strip()
                if not text:
                    continue
                ts = chunk.get("timestamp", (0, 0))
                words.append({
                    "word": text,
                    "start": float(ts[0]) if ts[0] is not None else 0,
                    "end": float(ts[1]) if ts[1] is not None else 0,
                })
            return words
        except Exception as e:
            print(f"Word timestamp error (non-fatal): {e}")
            return []
