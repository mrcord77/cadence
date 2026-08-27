"""Audio framing and G.711 helpers for Cadence streaming transports."""
from __future__ import annotations

from dataclasses import dataclass
import struct

import numpy as np


class StreamingProtocolError(ValueError):
    """A caller supplied an unsupported or unsafe streaming parameter."""


SUPPORTED_SAMPLE_RATES = {8000, 16000, 24000, 48000}
SUPPORTED_ENCODINGS = {"pcm_s16le", "mulaw_8000"}


def mono_float32(value: object) -> np.ndarray:
    audio = np.asarray(value, dtype=np.float32)
    if audio.ndim == 2:
        audio = audio.mean(axis=1)
    elif audio.ndim != 1:
        raise StreamingProtocolError("audio block must be mono or channel-major PCM")
    if not np.isfinite(audio).all():
        raise StreamingProtocolError("audio block contains non-finite samples")
    return np.clip(audio, -1.0, 1.0)


def resample_linear(audio: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate <= 0 or target_rate not in SUPPORTED_SAMPLE_RATES:
        raise StreamingProtocolError("unsupported sample rate")
    if source_rate == target_rate or audio.size == 0:
        return audio.astype(np.float32, copy=False)
    output_count = max(1, int(round(audio.size * target_rate / source_rate)))
    source_positions = np.arange(audio.size, dtype=np.float64)
    target_positions = np.linspace(0, max(0, audio.size - 1), output_count)
    return np.interp(target_positions, source_positions, audio).astype(np.float32)


def float_to_pcm16(audio: np.ndarray) -> bytes:
    clipped = np.clip(audio, -1.0, 1.0)
    values = np.where(clipped < 0, clipped * 32768.0, clipped * 32767.0)
    return values.astype("<i2").tobytes()


def pcm16_to_mulaw(pcm: bytes) -> bytes:
    """Encode little-endian 16-bit PCM as ITU-T G.711 mu-law."""
    if len(pcm) % 2:
        raise StreamingProtocolError("PCM payload length must be even")
    result = bytearray(len(pcm) // 2)
    for index, (raw,) in enumerate(struct.iter_unpack("<h", pcm)):
        sign = 0x80 if raw < 0 else 0
        magnitude = min(32635, abs(raw)) + 0x84
        exponent = max(0, min(7, magnitude.bit_length() - 8))
        mantissa = (magnitude >> (exponent + 3)) & 0x0F
        result[index] = (~(sign | (exponent << 4) | mantissa)) & 0xFF
    return bytes(result)


def mulaw_to_pcm16(payload: bytes) -> bytes:
    """Decode ITU-T G.711 mu-law into little-endian 16-bit PCM."""
    output = bytearray(len(payload) * 2)
    for index, encoded in enumerate(payload):
        value = (~encoded) & 0xFF
        sign = value & 0x80
        exponent = (value >> 4) & 0x07
        mantissa = value & 0x0F
        magnitude = ((mantissa << 3) + 0x84) << exponent
        sample = (0x84 - magnitude) if sign else (magnitude - 0x84)
        struct.pack_into("<h", output, index * 2, max(-32768, min(32767, sample)))
    return bytes(output)


def encode_block(audio: object, source_rate: int, encoding: str,
                 target_rate: int) -> bytes:
    if encoding not in SUPPORTED_ENCODINGS:
        raise StreamingProtocolError("unsupported audio encoding")
    if encoding == "mulaw_8000" and target_rate != 8000:
        raise StreamingProtocolError("mulaw_8000 requires an 8000 Hz sample rate")
    values = resample_linear(mono_float32(audio), source_rate, target_rate)
    pcm = float_to_pcm16(values)
    return pcm16_to_mulaw(pcm) if encoding == "mulaw_8000" else pcm


@dataclass
class AudioFramer:
    """Convert arbitrary model blocks into stable real-time frame sizes."""

    encoding: str
    sample_rate: int
    frame_ms: int
    _pending: bytes = b""

    def __post_init__(self):
        if self.encoding not in SUPPORTED_ENCODINGS:
            raise StreamingProtocolError("unsupported audio encoding")
        if self.sample_rate not in SUPPORTED_SAMPLE_RATES:
            raise StreamingProtocolError("unsupported sample rate")
        if self.frame_ms not in {20, 40, 100}:
            raise StreamingProtocolError("frame_ms must be 20, 40, or 100")

    @property
    def bytes_per_sample(self) -> int:
        return 1 if self.encoding == "mulaw_8000" else 2

    @property
    def frame_bytes(self) -> int:
        return self.sample_rate * self.frame_ms // 1000 * self.bytes_per_sample

    def feed(self, payload: bytes):
        self._pending += payload
        while len(self._pending) >= self.frame_bytes:
            yield self._pending[:self.frame_bytes]
            self._pending = self._pending[self.frame_bytes:]

    def flush(self) -> bytes:
        payload, self._pending = self._pending, b""
        return payload

