"""Abstract TTS provider interface. All engines conform to this."""
from abc import ABC, abstractmethod
from collections.abc import Iterator

import soundfile as sf


class TTSProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate(self, text: str, voice: str = "", ref_file: str = "", **kwargs) -> tuple[str, float]:
        """Generate speech. Returns (output_path, duration_seconds)."""
        ...

    @abstractmethod
    def supports_cloning(self) -> bool:
        ...

    @abstractmethod
    def list_voices(self) -> dict:
        ...

    def supports_blending(self) -> bool:
        return False

    def supports_incremental_streaming(self) -> bool:
        """Whether audio is available before the complete utterance is rendered."""
        return False

    def streaming_mode(self) -> str:
        return "buffered"

    def stream_sample_rate(self) -> int:
        """Native sample rate returned by :meth:`stream`."""
        from config import SAMPLE_RATE
        return SAMPLE_RATE

    def stream(self, text: str, voice: str = "", ref_file: str = "",
               **kwargs) -> Iterator[tuple[object, int]]:
        """Yield mono float audio blocks and their native sample rate.

        Providers that cannot render incrementally use this safe compatibility
        implementation.  The protocol labels those providers ``buffered`` so
        transport streaming is never confused with lower time-to-first-audio.
        """
        path, _ = self.generate(text=text, voice=voice, ref_file=ref_file, **kwargs)
        with sf.SoundFile(path) as source:
            for block in source.blocks(blocksize=4096, dtype="float32", always_2d=False):
                yield block, source.samplerate

    def generate_blend(self, text: str, voice_mix: str, **kwargs) -> tuple[str, float]:
        raise NotImplementedError
