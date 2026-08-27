"""Chatterbox Turbo TTS provider — voice cloning engine."""
import os, re, subprocess
import numpy as np
import soundfile as sf

from .base import TTSProvider
from config import GENERATED_DIR, SAMPLE_RATE, SENTENCE_GAP_SECONDS
import uuid


class ChatterboxProvider(TTSProvider):
    name = "chatterbox"

    def __init__(self, device=None):
        import torch
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        from config import CHATTERBOX_DEVICE, resolve_device
        device = resolve_device(device or CHATTERBOX_DEVICE)
        self.torch = torch
        self.model = ChatterboxTurboTTS.from_pretrained(device=device)

    def supports_cloning(self) -> bool:
        return True

    def list_voices(self) -> dict:
        return {}

    def supports_blending(self) -> bool:
        return False

    def supports_incremental_streaming(self) -> bool:
        return True

    def streaming_mode(self) -> str:
        return "sentence"

    def stream_sample_rate(self) -> int:
        return int(self.model.sr)

    def _to_s16(self, path):
        s16_path = path + ".s16.wav"
        if os.path.isfile(s16_path):
            return s16_path
        subprocess.run([
            "ffmpeg", "-y", "-loglevel", "error", "-i", path,
            "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", s16_path,
        ], check=True)
        return s16_path

    def _split_sentences(self, text):
        parts = re.split(r'(?<=[.!?])\s+', text.strip())
        return [p.strip() for p in parts if p.strip()]

    def generate(self, text: str, voice: str = "", ref_file: str = "",
                 exaggeration=0.5, cfg_weight=0.5, temperature=0.8, **kwargs) -> tuple[str, float]:
        if not ref_file:
            raise ValueError("Chatterbox requires a reference audio file")

        streamed_audio = [chunk for chunk, _ in self.stream(
            text=text, ref_file=ref_file, exaggeration=exaggeration,
            cfg_weight=cfg_weight, temperature=temperature, **kwargs)]
        if not streamed_audio:
            raise ValueError("Chatterbox produced no audio")
        crossfade_samples = int(0.04 * self.model.sr)
        all_audio = []
        for chunk in streamed_audio:
            if all_audio and crossfade_samples > 0:
                prev = all_audio[-1]
                overlap = min(crossfade_samples, len(prev), len(chunk))
                if overlap > 1:
                    fade_out = np.linspace(1.0, 0.0, overlap, dtype=np.float32)
                    fade_in = np.linspace(0.0, 1.0, overlap, dtype=np.float32)
                    prev[-overlap:] = prev[-overlap:] * fade_out + chunk[:overlap] * fade_in
                    chunk = chunk[overlap:]
            all_audio.append(chunk)
        combined = np.concatenate(all_audio)
        uid = uuid.uuid4().hex[:10]
        out = os.path.join(GENERATED_DIR, f"cb_{uid}.wav")
        sf.write(out, combined, self.model.sr)
        return out, round(len(combined) / self.model.sr, 2)

    def stream(self, text: str, voice: str = "", ref_file: str = "",
               exaggeration=0.5, cfg_weight=0.5, temperature=0.8, **kwargs):
        """Yield each sentence after it is synthesized.

        Chatterbox Turbo does not expose token/audio-frame generation through
        its public API, so sentence boundaries are the first honest incremental
        boundary available to Cadence.
        """
        if not ref_file:
            raise ValueError("Chatterbox requires a reference audio file")
        ref_s16 = self._to_s16(ref_file)
        self.model.prepare_conditionals(ref_s16, exaggeration=exaggeration)
        sentences = self._split_sentences(text) or [text]
        for index, sentence in enumerate(sentences):
            print(f"  [{self.name}] {index + 1}/{len(sentences)}: {sentence[:60]}...")
            wav = self.model.generate(
                sentence, exaggeration=exaggeration,
                cfg_weight=cfg_weight, temperature=temperature,
            )
            chunk = wav.squeeze().detach().cpu().float().numpy()
            if chunk.size:
                # Tiny fades prevent clicks because a previous sentence may
                # already have been delivered and cannot be crossfaded later.
                fade = min(int(0.008 * self.model.sr), len(chunk) // 2)
                if fade > 1:
                    chunk[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
                    chunk[-fade:] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
                yield chunk, int(self.model.sr)
