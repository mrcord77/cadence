"""WebSocket speech transports for low-latency Cadence integrations."""
from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
import wave

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import UPLOADS_DIR
from engines.whisper import DEFAULT_WHISPER_SIZE, WHISPER_MODELS
from services.streaming_audio import (
    AudioFramer, StreamingProtocolError, SUPPORTED_SAMPLE_RATES,
    encode_block, mulaw_to_pcm16,
)


router = APIRouter(prefix="/api/stream", tags=["Streaming speech"])
MAX_TEXT_LENGTH = 4000
MAX_STT_SECONDS = 120
START_TIMEOUT_SECONDS = 15


@router.get("/capabilities")
async def streaming_capabilities():
    """Describe transport and generation semantics without loading a model."""
    return {
        "schema": "cadence-streaming-capabilities-v1",
        "tts": {
            "endpoint": "/api/stream/tts", "transport": "websocket",
            "concurrency": "serialized-per-engine",
            "encodings": ["pcm_s16le", "mulaw_8000"],
            "sample_rates": sorted(SUPPORTED_SAMPLE_RATES),
            "frame_ms": [20, 40, 100],
            "engines": {
                "kokoro": {"mode": "model-chunk", "incremental_generation": True},
                "chatterbox": {"mode": "sentence", "incremental_generation": True},
                "qwen3": {"mode": "buffered", "incremental_generation": False},
            },
        },
        "stt": {
            "endpoint": "/api/stream/stt", "transport": "websocket",
            "mode": "utterance-buffered", "partial_transcripts": False,
            "encodings": ["pcm_s16le", "mulaw_8000"],
            "maximum_utterance_seconds": MAX_STT_SECONDS,
        },
    }


def _tts_request(value: object) -> dict:
    if not isinstance(value, dict) or value.get("type") != "start":
        raise StreamingProtocolError("first message must be a start object")
    engine = value.get("engine", "kokoro")
    if engine not in {"kokoro", "chatterbox", "qwen3"}:
        raise StreamingProtocolError("engine must be kokoro, chatterbox, or qwen3")
    text = value.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH:
        raise StreamingProtocolError("text must contain 1 to 4000 characters")
    voice = value.get("voice", "af_heart" if engine == "kokoro" else "")
    if not isinstance(voice, str) or len(voice) > 160:
        raise StreamingProtocolError("voice must be text up to 160 characters")
    encoding = value.get("encoding", "pcm_s16le")
    sample_rate = value.get("sample_rate", 8000 if encoding == "mulaw_8000" else 24000)
    if not isinstance(sample_rate, int) or sample_rate not in SUPPORTED_SAMPLE_RATES:
        raise StreamingProtocolError("sample_rate must be 8000, 16000, 24000, or 48000")
    frame_ms = value.get("frame_ms", 20)
    if frame_ms not in {20, 40, 100}:
        raise StreamingProtocolError("frame_ms must be 20, 40, or 100")
    speed = value.get("speed", 1.0)
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not 0.5 <= speed <= 2.0:
        raise StreamingProtocolError("speed must be between 0.5 and 2.0")
    ref_file_id = value.get("ref_file_id", "")
    if not isinstance(ref_file_id, str) or os.path.basename(ref_file_id) != ref_file_id:
        raise StreamingProtocolError("ref_file_id must be a file identifier")
    request_id = str(value.get("request_id") or uuid.uuid4().hex)
    if len(request_id) > 160:
        raise StreamingProtocolError("request_id must be at most 160 characters")
    return {
        "request_id": request_id,
        "engine": engine, "text": text.strip(), "voice": voice,
        "encoding": encoding, "sample_rate": sample_rate,
        "frame_ms": frame_ms, "speed": float(speed),
        "ref_file_id": ref_file_id,
        "instruct": str(value.get("instruct", ""))[:500],
    }


def _engine(app, name: str):
    provider = getattr(app.state, name, None)
    if provider is None and name == "qwen3":
        from engines.qwen3 import Qwen3Provider
        provider = Qwen3Provider()
        app.state.qwen3 = provider
    if provider is None:
        raise StreamingProtocolError(f"{name} engine is unavailable")
    return provider


def _next(iterator):
    try:
        return True, next(iterator)
    except StopIteration:
        return False, None


async def _control_receiver(websocket: WebSocket, cancelled: asyncio.Event):
    try:
        while True:
            value = await websocket.receive_json()
            if value.get("type") in {"cancel", "barge_in"}:
                cancelled.set()
                return
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        cancelled.set()


def _lock_for(app, name: str) -> asyncio.Lock:
    locks = getattr(app.state, "tts_stream_locks", None)
    if locks is None:
        locks = {}
        app.state.tts_stream_locks = locks
    return locks.setdefault(name, asyncio.Lock())


@router.websocket("/tts")
async def stream_tts(websocket: WebSocket):
    """Stream TTS as binary PCM or telephony-ready G.711 mu-law frames.

    Client JSON: ``start`` followed optionally by ``cancel``/``barge_in``.
    Server JSON frames carry lifecycle metadata; binary frames carry audio.
    """
    await websocket.accept()
    control_task = None
    try:
        request = _tts_request(await asyncio.wait_for(
            websocket.receive_json(), timeout=START_TIMEOUT_SECONDS))
        provider = _engine(websocket.app, request["engine"])
        framer = AudioFramer(request["encoding"], request["sample_rate"], request["frame_ms"])
        cancelled = asyncio.Event()
        control_task = asyncio.create_task(_control_receiver(websocket, cancelled))
        started_at = time.perf_counter()
        first_audio_at = None
        total_bytes = 0
        sequence = 0
        ref_file = os.path.join(UPLOADS_DIR, request["ref_file_id"]) if request["ref_file_id"] else ""
        if ref_file and not os.path.isfile(ref_file):
            raise StreamingProtocolError("reference audio does not exist")
        await websocket.send_json({
            "type": "started", "request_id": request["request_id"],
            "engine": request["engine"], "encoding": request["encoding"],
            "sample_rate": request["sample_rate"], "frame_ms": request["frame_ms"],
            "streaming_mode": provider.streaming_mode(),
            "incremental_generation": provider.supports_incremental_streaming(),
        })
        kwargs = {"text": request["text"], "voice": request["voice"],
                  "ref_file": ref_file, "speed": request["speed"],
                  "instruct": request["instruct"]}
        async with _lock_for(websocket.app, request["engine"]):
            iterator = iter(provider.stream(**kwargs))
            while not cancelled.is_set():
                available, item = await asyncio.to_thread(_next, iterator)
                if not available:
                    break
                audio, source_rate = item
                encoded = encode_block(audio, int(source_rate), request["encoding"],
                                       request["sample_rate"])
                for frame in framer.feed(encoded):
                    if cancelled.is_set():
                        break
                    if first_audio_at is None:
                        first_audio_at = time.perf_counter()
                    await websocket.send_bytes(frame)
                    total_bytes += len(frame)
                    sequence += 1
            tail = framer.flush()
            if tail and not cancelled.is_set():
                if first_audio_at is None:
                    first_audio_at = time.perf_counter()
                await websocket.send_bytes(tail)
                total_bytes += len(tail)
                sequence += 1
        elapsed_ms = round((time.perf_counter() - started_at) * 1000, 2)
        if cancelled.is_set():
            await websocket.send_json({"type": "cancelled", "request_id": request["request_id"],
                                       "frames": sequence, "elapsed_ms": elapsed_ms})
        else:
            bytes_per_sample = 1 if request["encoding"] == "mulaw_8000" else 2
            audio_ms = round(total_bytes / bytes_per_sample / request["sample_rate"] * 1000, 2)
            ttfa_ms = None if first_audio_at is None else round(
                (first_audio_at - started_at) * 1000, 2)
            await websocket.send_json({
                "type": "completed", "request_id": request["request_id"],
                "frames": sequence, "audio_ms": audio_ms,
                "time_to_first_audio_ms": ttfa_ms, "elapsed_ms": elapsed_ms,
            })
    except asyncio.TimeoutError:
        await websocket.send_json({"type": "error", "code": "start_timeout"})
        await websocket.close(code=1008)
    except (StreamingProtocolError, KeyError, TypeError, ValueError) as exc:
        await websocket.send_json({"type": "error", "code": "invalid_request",
                                   "message": str(exc)})
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        await websocket.send_json({"type": "error", "code": "generation_failed",
                                   "message": str(exc)})
        await websocket.close(code=1011)
    finally:
        if control_task:
            control_task.cancel()


def _stt_start(value: object) -> dict:
    if not isinstance(value, dict) or value.get("type") != "start":
        raise StreamingProtocolError("first message must be a start object")
    encoding = value.get("encoding", "pcm_s16le")
    if encoding not in {"pcm_s16le", "mulaw_8000"}:
        raise StreamingProtocolError("unsupported input encoding")
    sample_rate = value.get("sample_rate", 8000 if encoding == "mulaw_8000" else 16000)
    if sample_rate not in SUPPORTED_SAMPLE_RATES:
        raise StreamingProtocolError("unsupported input sample rate")
    if encoding == "mulaw_8000" and sample_rate != 8000:
        raise StreamingProtocolError("mulaw_8000 requires 8000 Hz")
    model_size = value.get("model_size", DEFAULT_WHISPER_SIZE)
    if model_size not in WHISPER_MODELS:
        raise StreamingProtocolError("unsupported Whisper model size")
    request_id = str(value.get("request_id") or uuid.uuid4().hex)
    if len(request_id) > 160:
        raise StreamingProtocolError("request_id must be at most 160 characters")
    return {"encoding": encoding, "sample_rate": sample_rate, "model_size": model_size,
            "request_id": request_id}


def _write_wav(path: str, pcm: bytes, sample_rate: int):
    with wave.open(path, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(sample_rate)
        output.writeframes(pcm)


@router.websocket("/stt")
async def stream_stt(websocket: WebSocket):
    """Accept streaming audio and transcribe explicitly committed utterances."""
    await websocket.accept()
    try:
        request = _stt_start(await asyncio.wait_for(
            websocket.receive_json(), timeout=START_TIMEOUT_SECONDS))
        await websocket.send_json({
            "type": "started", "request_id": request["request_id"],
            "mode": "utterance-buffered", "encoding": request["encoding"],
            "sample_rate": request["sample_rate"], "model_size": request["model_size"],
            "partial_transcripts": False,
        })
        pcm = bytearray()
        max_bytes = MAX_STT_SECONDS * request["sample_rate"] * 2
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            if message.get("bytes") is not None:
                payload = message["bytes"]
                if request["encoding"] == "mulaw_8000":
                    payload = mulaw_to_pcm16(payload)
                if len(payload) % 2:
                    raise StreamingProtocolError("PCM frame length must be even")
                if len(pcm) + len(payload) > max_bytes:
                    raise StreamingProtocolError("utterance exceeds maximum duration")
                pcm.extend(payload)
                continue
            value = json.loads(message.get("text") or "{}")
            kind = value.get("type")
            if kind == "reset":
                pcm.clear()
                await websocket.send_json({"type": "reset"})
            elif kind in {"cancel", "close"}:
                await websocket.send_json({"type": "closed"})
                await websocket.close(code=1000)
                return
            elif kind == "commit":
                if not pcm:
                    raise StreamingProtocolError("cannot commit an empty utterance")
                utterance_id = str(value.get("utterance_id") or uuid.uuid4().hex)
                path = os.path.join(UPLOADS_DIR, f"stream_{uuid.uuid4().hex}.wav")
                try:
                    await asyncio.to_thread(_write_wav, path, bytes(pcm), request["sample_rate"])
                    whisper = getattr(websocket.app.state, "whisper", None)
                    if whisper is None or whisper.model_size != request["model_size"]:
                        from engines.whisper import WhisperProvider
                        whisper = await asyncio.to_thread(
                            WhisperProvider, model_size=request["model_size"])
                        websocket.app.state.whisper = whisper
                    text = await asyncio.to_thread(whisper.transcribe, path, verbatim=True)
                finally:
                    if os.path.isfile(path):
                        os.remove(path)
                duration_ms = round(len(pcm) / 2 / request["sample_rate"] * 1000, 2)
                pcm.clear()
                await websocket.send_json({"type": "transcript", "utterance_id": utterance_id,
                                           "text": text, "duration_ms": duration_ms,
                                           "final": True})
            else:
                raise StreamingProtocolError("expected binary audio, commit, reset, or close")
    except asyncio.TimeoutError:
        await websocket.send_json({"type": "error", "code": "start_timeout"})
        await websocket.close(code=1008)
    except (StreamingProtocolError, json.JSONDecodeError) as exc:
        await websocket.send_json({"type": "error", "code": "invalid_request",
                                   "message": str(exc)})
        await websocket.close(code=1008)
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        await websocket.send_json({"type": "error", "code": "transcription_failed",
                                   "message": str(exc)})
        await websocket.close(code=1011)
