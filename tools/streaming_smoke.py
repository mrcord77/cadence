"""Live Kokoro/WebSocket smoke for Cadence streaming.

This intentionally loads the real model. It does not require the Chatterbox
GPU or start a network listener, so it is safe to run in CI lanes that cache
Kokoro but do not expose Cadence.
"""
from __future__ import annotations

import json
import os
import sys
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = os.path.dirname(os.path.dirname(__file__))
sys.path.insert(0, ROOT)

from api.streaming import router
from engines.kokoro import KokoroProvider


def main() -> int:
    app = FastAPI()
    app.include_router(router)
    started = time.perf_counter()
    app.state.kokoro = KokoroProvider()
    app.state.kokoro.warmup()
    app.state.chatterbox = None
    app.state.qwen3 = None
    app.state.whisper = None
    loaded_ms = round((time.perf_counter() - started) * 1000, 2)

    frames = []
    with TestClient(app) as client:
        with client.websocket_connect("/api/stream/tts") as socket:
            socket.send_json({
                "type": "start", "request_id": "live-smoke",
                "engine": "kokoro", "text": "Cadence streaming is ready.",
                "voice": "af_heart", "encoding": "mulaw_8000",
                "sample_rate": 8000, "frame_ms": 20,
            })
            lifecycle = [socket.receive_json()]
            while True:
                message = socket.receive()
                if message.get("bytes") is not None:
                    frames.append(message["bytes"])
                    continue
                value = json.loads(message.get("text") or "{}")
                lifecycle.append(value)
                if value.get("type") in {"completed", "error", "cancelled"}:
                    break

    result = {
        "schema": "cadence-streaming-live-smoke-v1",
        "model_load_and_warmup_ms": loaded_ms,
        "frames": len(frames),
        "fixed_20ms_mulaw_frames": bool(frames) and all(len(frame) == 160 for frame in frames[:-1]),
        "lifecycle": lifecycle,
    }
    print(json.dumps(result, indent=2))
    complete = lifecycle[-1].get("type") == "completed"
    framed = result["fixed_20ms_mulaw_frames"]
    ttfa = lifecycle[-1].get("time_to_first_audio_ms")
    return 0 if complete and framed and isinstance(ttfa, (int, float)) else 1


if __name__ == "__main__":
    raise SystemExit(main())
