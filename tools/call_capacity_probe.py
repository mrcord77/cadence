"""Bounded live capacity probe for Cadence's telephone speech path.

This is a diagnostic, not a production load generator.  It measures Kokoro
G.711 synthesis and Whisper transcription at small concurrency levels and
prints machine-readable results without retaining caller audio.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
import uuid

import websockets


async def tts_once(base: str, text: str) -> tuple[list[bytes], dict]:
    started = time.perf_counter()
    frames: list[bytes] = []
    completed: dict = {}
    async with websockets.connect(f"{base.rstrip('/')}/tts", open_timeout=10) as socket:
        await socket.send(json.dumps({
            "type": "start", "request_id": uuid.uuid4().hex,
            "engine": "kokoro", "text": text, "voice": "af_heart",
            "encoding": "mulaw_8000", "sample_rate": 8000, "frame_ms": 20,
        }))
        while True:
            message = await asyncio.wait_for(socket.recv(), timeout=90)
            if isinstance(message, bytes):
                frames.append(message)
                continue
            event = json.loads(message)
            if event.get("type") == "completed":
                completed = event
                break
            if event.get("type") == "error":
                raise RuntimeError(str(event))
    completed["client_elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
    completed["frame_count"] = len(frames)
    return frames, completed


async def stt_once(base: str, frames: list[bytes]) -> dict:
    started = time.perf_counter()
    async with websockets.connect(f"{base.rstrip('/')}/stt", open_timeout=10) as socket:
        await socket.send(json.dumps({
            "type": "start", "request_id": uuid.uuid4().hex,
            "encoding": "mulaw_8000", "sample_rate": 8000,
            "model_size": "base",
        }))
        event = json.loads(await asyncio.wait_for(socket.recv(), timeout=30))
        if event.get("type") != "started":
            raise RuntimeError(str(event))
        for frame in frames:
            await socket.send(frame)
        await socket.send(json.dumps({"type": "commit", "utterance_id": uuid.uuid4().hex}))
        event = json.loads(await asyncio.wait_for(socket.recv(), timeout=120))
        if event.get("type") != "transcript":
            raise RuntimeError(str(event))
    event["client_elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
    return event


def summarize(events: list[dict]) -> dict:
    elapsed = [float(item["client_elapsed_ms"]) for item in events]
    return {
        "requests": len(events),
        "minimum_ms": min(elapsed),
        "median_ms": round(statistics.median(elapsed), 2),
        "maximum_ms": max(elapsed),
        "events": events,
    }


async def probe(base: str, levels: list[int]) -> dict:
    phrase = "My name is Jordan Lee, and my callback number is five five five, one two three, four five six seven."
    frames, warm_tts = await tts_once(base, phrase)
    warm_stt = await stt_once(base, frames)
    results = []
    for count in levels:
        tts_pairs = await asyncio.gather(*(tts_once(base, phrase) for _ in range(count)))
        tts_events = [pair[1] for pair in tts_pairs]
        stt_events = await asyncio.gather(*(stt_once(base, frames) for _ in range(count)))
        results.append({
            "concurrency": count,
            "tts": summarize(tts_events),
            "stt": summarize(stt_events),
            "stt_content_matches": sum(
                "jordan" in item.get("text", "").lower()
                and ("555" in item.get("text", "") or "five five five" in item.get("text", "").lower())
                for item in stt_events
            ),
        })
    return {
        "schema": "cadence-call-capacity-probe-v1",
        "warning": "bounded diagnostic; not a production capacity certification",
        "source_audio_ms": warm_stt.get("duration_ms"),
        "warmup": {"tts": warm_tts, "stt": warm_stt},
        "levels": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cadence", default="ws://127.0.0.1:8877/api/stream")
    parser.add_argument("--levels", default="1,2,4")
    args = parser.parse_args()
    levels = [int(value) for value in args.levels.split(",") if value.strip()]
    if not levels or any(value < 1 or value > 8 for value in levels):
        raise SystemExit("levels must contain integers from 1 through 8")
    print(json.dumps(asyncio.run(probe(args.cadence, levels)), indent=2))


if __name__ == "__main__":
    main()
