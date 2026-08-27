"""Kokoro TTS provider — preset voices with blending support."""
import os, uuid
import torch
import numpy as np
import soundfile as sf

from .base import TTSProvider
from config import GENERATED_DIR, SAMPLE_RATE, KOKORO_VOICES


class KokoroProvider(TTSProvider):
    name = "kokoro"

    def __init__(self):
        from kokoro import KPipeline
        self._KPipeline = KPipeline
        self._pipelines = {}
        self._pipelines['a'] = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")

    def supports_cloning(self) -> bool:
        return False

    def supports_blending(self) -> bool:
        return True

    def supports_incremental_streaming(self) -> bool:
        return True

    def streaming_mode(self) -> str:
        return "model-chunk"

    def stream_sample_rate(self) -> int:
        return SAMPLE_RATE

    def warmup(self) -> None:
        """Pay one-time graph/kernel initialization cost before the first caller."""
        iterator = self.stream("Ready.", voice="af_heart", speed=1.0)
        next(iterator, None)

    def list_voices(self) -> dict:
        return KOKORO_VOICES

    def _get_pipeline(self, voice):
        lang = 'b' if voice.startswith('b') else 'a'
        if lang not in self._pipelines:
            self._pipelines[lang] = self._KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
        return self._pipelines[lang]

    def _load_voice_tensor(self, pipeline, voice_name):
        """Load a voice tensor from the pipeline's cache or HuggingFace."""
        from huggingface_hub import hf_hub_download
        voice_path = hf_hub_download(repo_id="hexgrad/Kokoro-82M",
                                      filename=f"voices/{voice_name}.pt")
        return torch.load(voice_path, weights_only=True)

    def generate(self, text: str, voice: str = "af_heart", ref_file: str = "",
                 speed: float = 1.0, **kwargs) -> tuple[str, float]:
        samples = [audio for audio, _ in self.stream(
            text=text, voice=voice, speed=speed, **kwargs)]
        if not samples:
            raise ValueError("Kokoro produced no audio")
        audio = np.concatenate(samples)
        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"kokoro_{uid}.wav")
        sf.write(out, audio, SAMPLE_RATE)
        return out, round(len(audio) / SAMPLE_RATE, 2)

    def stream(self, text: str, voice: str = "af_heart", ref_file: str = "",
               speed: float = 1.0, **kwargs):
        """Yield Kokoro model chunks as soon as they are synthesized."""
        pipeline = self._get_pipeline(voice)
        for chunk in pipeline(text, voice=voice, speed=speed):
            audio = chunk.audio.detach().cpu().float().numpy()
            if audio.size:
                yield audio, SAMPLE_RATE

    def generate_blend(self, text: str, voice1: str = "af_heart", voice2: str = "am_adam",
                       ratio: float = 50.0, speed: float = 1.0, **kwargs) -> tuple[str, float]:
        """Generate with blended voices by mixing normalized voice tensors."""
        pipeline = self._get_pipeline(voice1)

        v1_tensor = self._load_voice_tensor(pipeline, voice1)
        v2_tensor = self._load_voice_tensor(pipeline, voice2)

        v1_norm = torch.norm(v1_tensor)
        v2_norm = torch.norm(v2_tensor)
        target_norm = (v1_norm + v2_norm) / 2.0
        v1_balanced = v1_tensor * (target_norm / v1_norm) if v1_norm > 0 else v1_tensor
        v2_balanced = v2_tensor * (target_norm / v2_norm) if v2_norm > 0 else v2_tensor

        t = ratio / 100.0
        weight1 = 0.5 + 0.5 * (2.0 * abs(t - 0.5)) ** 0.65 * (1.0 if t >= 0.5 else -1.0)
        weight2 = 1.0 - weight1
        blended = v1_balanced * weight1 + v2_balanced * weight2

        samples = []
        for chunk in pipeline(text, voice=blended, speed=speed):
            samples.append(chunk.audio.numpy())
        audio = np.concatenate(samples)
        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"blend_{uid}.wav")
        sf.write(out, audio, SAMPLE_RATE)
        return out, round(len(audio) / SAMPLE_RATE, 2)
