"""Qwen3-TTS provider — delivery-instruction-aware TTS engine."""
import os, uuid, re
import numpy as np
import soundfile as sf

from .base import TTSProvider
from config import GENERATED_DIR, SAMPLE_RATE


QWEN3_MODEL_ID = "Qwen/Qwen3-TTS-0.6B"

QWEN3_SPEAKERS = [
    "Chelsie", "Ethan", "Aidan", "Luna", "Aria",
    "Nolan", "Quinn", "Zara", "Caleb", "Mia",
]


class Qwen3Provider(TTSProvider):
    name = "qwen3"

    def __init__(self, device=None):
        from config import QWEN3_DEVICE, resolve_device
        self.device = resolve_device(device or QWEN3_DEVICE)
        self._model = None
        self._processor = None

    def _ensure_loaded(self):
        if self._model is not None:
            return
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoProcessor
            print(f"Loading Qwen3-TTS (0.6B) on {self.device}...")
            self._processor = AutoProcessor.from_pretrained(QWEN3_MODEL_ID)
            self._model = AutoModelForCausalLM.from_pretrained(
                QWEN3_MODEL_ID,
                torch_dtype=torch.float16,
                device_map=self.device,
            )
            print("Qwen3-TTS ready.")
        except Exception as e:
            raise RuntimeError(
                f"Qwen3-TTS failed to load: {e}. "
                f"Install with: pip install transformers torch. "
                f"Model downloads ~1.2GB on first use."
            )

    def supports_cloning(self) -> bool:
        return False

    def list_voices(self) -> dict:
        return {"Qwen3 Speakers": QWEN3_SPEAKERS}

    def generate(self, text: str, voice: str = "Chelsie", ref_file: str = "",
                 instruct: str = "", speed: float = 1.0, **kwargs) -> tuple[str, float]:
        self._ensure_loaded()
        import torch

        speaker = voice if voice in QWEN3_SPEAKERS else "Chelsie"

        if instruct:
            prompt = f"<|speaker:{speaker}|><|instruct:{instruct}|>{text}"
        else:
            prompt = f"<|speaker:{speaker}|>{text}"

        inputs = self._processor(text=prompt, return_tensors="pt")
        inputs = {k: v.to(self._model.device) for k, v in inputs.items()}

        with torch.no_grad():
            outputs = self._model.generate(
                **inputs,
                max_new_tokens=4096,
            )

        audio = self._processor.batch_decode(outputs, skip_special_tokens=True)

        if hasattr(audio, 'numpy'):
            audio_np = audio.squeeze().cpu().float().numpy()
        elif isinstance(audio, np.ndarray):
            audio_np = audio.astype(np.float32)
        elif isinstance(audio, list) and len(audio) > 0:
            if hasattr(audio[0], 'numpy'):
                audio_np = audio[0].squeeze().cpu().float().numpy()
            else:
                audio_np = np.array(audio[0], dtype=np.float32)
        else:
            audio_np = np.zeros(SAMPLE_RATE, dtype=np.float32)

        if audio_np.ndim > 1:
            audio_np = audio_np.squeeze()

        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"qwen3_{uid}.wav")
        sf.write(out, audio_np, SAMPLE_RATE)
        duration = round(len(audio_np) / SAMPLE_RATE, 2)
        return out, duration
