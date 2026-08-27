from __future__ import annotations

import json
import os
import sys
import time
import wave

import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from api.streaming import router
from engines.chatterbox import ChatterboxProvider
from services.streaming_audio import (
    AudioFramer, float_to_pcm16, mulaw_to_pcm16, pcm16_to_mulaw,
)


class FakeStreamingEngine:
    def supports_incremental_streaming(self):
        return True

    def streaming_mode(self):
        return "model-chunk"

    def stream(self, **kwargs):
        assert kwargs["text"]
        yield np.linspace(-0.25, 0.25, 1200, dtype=np.float32), 24000
        yield np.linspace(0.25, -0.25, 1200, dtype=np.float32), 24000


class FakeWhisper:
    model_size = "base"

    def transcribe(self, path, verbatim=False):
        assert verbatim is True
        with wave.open(path, "rb") as source:
            assert source.getnchannels() == 1
            assert source.getsampwidth() == 2
            assert source.getframerate() == 8000
            assert source.getnframes() == 160
        return "testing one two"


class SlowStreamingEngine(FakeStreamingEngine):
    def stream(self, **kwargs):
        for _ in range(20):
            time.sleep(0.01)
            yield np.zeros(480, dtype=np.float32), 24000


class FakeTensor:
    def __init__(self, values):
        self.values = values

    def squeeze(self):
        return self

    def detach(self):
        return self

    def cpu(self):
        return self

    def float(self):
        return self

    def numpy(self):
        return self.values.copy()


class FakeChatterboxModel:
    sr = 24000

    def __init__(self):
        self.sentences = []

    def prepare_conditionals(self, ref_file, exaggeration=0.5):
        assert ref_file == "reference.wav"

    def generate(self, sentence, **kwargs):
        self.sentences.append(sentence)
        return FakeTensor(np.ones(2400, dtype=np.float32) * 0.1)


def app_with_fakes():
    app = FastAPI()
    app.include_router(router)
    app.state.kokoro = FakeStreamingEngine()
    app.state.chatterbox = None
    app.state.qwen3 = None
    app.state.whisper = FakeWhisper()
    return app


def receive_event(socket):
    message = socket.receive()
    if message.get("text"):
        return "json", json.loads(message["text"])
    return "bytes", message.get("bytes", b"")


def test_tts_stream_emits_fixed_telephony_frames_and_metrics():
    with TestClient(app_with_fakes()) as client:
        with client.websocket_connect("/api/stream/tts") as socket:
            socket.send_json({"type": "start", "request_id": "call-1",
                              "engine": "kokoro", "text": "Hello there.",
                              "voice": "af_heart", "encoding": "mulaw_8000",
                              "sample_rate": 8000, "frame_ms": 20})
            started = socket.receive_json()
            assert started["type"] == "started"
            assert started["incremental_generation"] is True
            frames = []
            while True:
                kind, value = receive_event(socket)
                if kind == "bytes":
                    frames.append(value)
                    continue
                assert value["type"] == "completed"
                completed = value
                break
            assert len(frames) == 5
            assert all(len(frame) == 160 for frame in frames)
            assert completed["frames"] == 5
            assert completed["audio_ms"] == 100.0
            assert completed["time_to_first_audio_ms"] is not None


def test_tts_stream_fails_closed_on_invalid_request():
    with TestClient(app_with_fakes()) as client:
        with client.websocket_connect("/api/stream/tts") as socket:
            socket.send_json({"type": "start", "engine": "unknown", "text": "hello"})
            error = socket.receive_json()
            assert error["type"] == "error"
            assert error["code"] == "invalid_request"


def test_tts_barge_in_stops_delivery():
    app = app_with_fakes()
    app.state.kokoro = SlowStreamingEngine()
    with TestClient(app) as client:
        with client.websocket_connect("/api/stream/tts") as socket:
            socket.send_json({"type": "start", "engine": "kokoro", "text": "Long answer",
                              "encoding": "pcm_s16le", "sample_rate": 24000,
                              "frame_ms": 20})
            assert socket.receive_json()["type"] == "started"
            assert len(socket.receive_bytes()) == 960
            socket.send_json({"type": "barge_in"})
            while True:
                kind, value = receive_event(socket)
                if kind == "json":
                    assert value["type"] == "cancelled"
                    assert value["frames"] < 20
                    break


def test_stt_accepts_telephony_audio_and_commits_an_utterance():
    with TestClient(app_with_fakes()) as client:
        with client.websocket_connect("/api/stream/stt") as socket:
            socket.send_json({"type": "start", "request_id": "call-2",
                              "encoding": "mulaw_8000", "sample_rate": 8000,
                              "model_size": "base"})
            started = socket.receive_json()
            assert started["mode"] == "utterance-buffered"
            assert started["partial_transcripts"] is False
            pcm = float_to_pcm16(np.zeros(160, dtype=np.float32))
            socket.send_bytes(pcm16_to_mulaw(pcm))
            socket.send_json({"type": "commit", "utterance_id": "utterance-1"})
            transcript = socket.receive_json()
            assert transcript == {"type": "transcript", "utterance_id": "utterance-1",
                                  "text": "testing one two", "duration_ms": 20.0,
                                  "final": True}


def test_mulaw_round_trip_and_framing_are_bounded():
    pcm = float_to_pcm16(np.array([-1.0, -0.5, 0.0, 0.5, 1.0], dtype=np.float32))
    encoded = pcm16_to_mulaw(pcm)
    decoded = mulaw_to_pcm16(encoded)
    assert len(encoded) == 5
    assert len(decoded) == len(pcm)
    assert encoded[2] == 0xFF

    framer = AudioFramer("pcm_s16le", 8000, 20)
    assert list(framer.feed(b"x" * 319)) == []
    assert list(framer.feed(b"y" * 321)) == [b"x" * 319 + b"y", b"y" * 320]
    assert framer.flush() == b""


def test_capabilities_do_not_overstate_engine_or_stt_streaming():
    with TestClient(app_with_fakes()) as client:
        value = client.get("/api/stream/capabilities").json()
    assert value["tts"]["engines"]["kokoro"]["incremental_generation"] is True
    assert value["tts"]["engines"]["qwen3"]["incremental_generation"] is False
    assert value["tts"]["concurrency"] == "serialized-per-engine"
    assert value["stt"]["partial_transcripts"] is False


def test_chatterbox_streams_at_honest_sentence_boundaries():
    provider = ChatterboxProvider.__new__(ChatterboxProvider)
    provider.model = FakeChatterboxModel()
    provider._to_s16 = lambda path: path
    chunks = list(provider.stream("First sentence. Second sentence!",
                                  ref_file="reference.wav"))
    assert provider.model.sentences == ["First sentence.", "Second sentence!"]
    assert [rate for _, rate in chunks] == [24000, 24000]
    assert all(len(audio) == 2400 for audio, _ in chunks)
