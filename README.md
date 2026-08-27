# Cadence

**Craft, clone, create.** A local-first TTS + voice cloning studio served as a web app. No cloud, no API keys, no rate limits — everything runs on your machine.

![Studio](docs/screenshots/studio.png)

## Features

### Three TTS Engines
- **Kokoro** (82M) — fast CPU-realtime preset voices with 28 options across American/British male/female
- **Chatterbox Turbo** — zero-shot voice cloning from as little as 3 seconds of reference audio
- **Qwen3-TTS** (0.6B) — natural-language delivery instructions ("warm, slow, cinematic")

### Voice Cloning + Scoring
- Clone from **file upload**, **mic recording**, or **tab/system audio capture**
- **Resemblyzer similarity scoring** — see how close your clone is to the original
- Save cloned voices and use them across sessions

### Voice Blender + Voice Lab

![Voices](docs/screenshots/voices.png)

- **Kokoro voice blending** — mix two preset voices by any ratio for unique combinations
- **20 real-time audio effects** organized by category:
  - **Tone**: Bass, Mid, Treble, Warmth, Brightness
  - **Effects**: Pitch, Ring Mod, Distortion, Formant
  - **Texture**: Air, Flanger, Bitcrusher, Tremolo
  - **Filter & Space**: High Pass, Low Pass, Noise Gate, Echo
  - **Dynamics**: Compression, Volume, Pace
- Save and load custom effect presets

### Character Packs + Projects

![Projects](docs/screenshots/projects.png)

- Group voices into **character packs** for multi-voice scripts (e.g. podcast hosts, game characters)
- Save and load full project state

### Long-form & Multi-voice
- **Crossfade stitching** — seamless sentence joins, no clicks or gaps
- Multi-voice scripts with inline tags: `[af_heart] Hello! [am_adam] Hi there!`
- **Region regenerate/splice** — select any section in the waveform, re-generate with different text or voice

### Transcription
- **Whisper** with 6 selectable model sizes (tiny to turbo)
- **LLM transcript refinement** — clean filler words and fix punctuation (toggleable)

### Personalities
- Attach a free-text persona to any voice
- **Rewrite** — rephrase your script in-character, preserving every idea
- **Compose** — generate a fresh in-character line

### MCP Server (AI Agent Integration)
- `cadence.speak({text, profile})` — generate speech from any MCP client
- `cadence.list_voices()` — discover available voices
- `cadence.transcribe({file_id})` — Whisper passthrough
- Also: `POST /speak` for non-MCP callers (curl, scripts)

### Local REST API
- Fully documented at `http://127.0.0.1:8877/docs` (Swagger UI)
- No keys, no rate limits, fully offline

### Streaming Speech API
- WebSocket TTS at `/api/stream/tts` with fixed 20/40/100 ms frames
- PCM S16LE and telephone-ready G.711 mu-law at 8 kHz
- Incremental Kokoro model chunks and Chatterbox sentence chunks
- Explicit cancellation and barge-in control messages
- Measured time-to-first-audio and generated-audio duration on every request
- WebSocket audio ingest at `/api/stream/stt` with explicit utterance commits
- Capability discovery at `/api/stream/capabilities`

Streaming labels are intentionally precise: Qwen3 is currently buffered, and
Whisper returns final committed utterances rather than partial transcripts.

For an offline call runtime, place a Transformers-compatible Whisper snapshot
at `.model-cache/whisper-base`, or set `CADENCE_WHISPER_MODEL_PATH` to an
equivalent local directory. Cadence prefers the local snapshot and otherwise
uses the official `openai/whisper-base` model identifier.
Requests are serialized per engine because the loaded model instances are not
assumed to be thread-safe; production concurrency requires qualified model
replicas rather than unsafe concurrent access to one instance.
Cadence should remain private behind an authenticated call/session service; do
not expose its local API directly through a public development tunnel.

For the telephone-test profile, set `CADENCE_CHATTERBOX_ENABLED=false`. This
avoids loading an unused cloning model; Kokoro remains the call voice and
Chatterbox stays available in the normal studio profile.

---

## Quickstart (Windows)

### Prerequisites
- **Python 3.11+** — [python.org/downloads](https://www.python.org/downloads/)
- **ffmpeg** — [ffmpeg.org](https://ffmpeg.org/) (add to PATH)
- **CUDA GPU recommended** for Chatterbox and Qwen3 (Kokoro runs fine on CPU)

### Install

```bash
cd cadence
pip install -r requirements.txt
```

### Run

**Option A — Double-click:**
Double-click `start.pyw`. Cadence starts silently and opens your browser when ready.

**Option B — Terminal:**
```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8877
```
Then open `http://127.0.0.1:8877`.

Models download from HuggingFace on first launch:

| Model | Size | When |
|---|---|---|
| Kokoro | ~200 MB | Always loaded |
| Chatterbox Turbo | ~1 GB | Always loaded |
| Qwen3-TTS | ~1.2 GB | On first use |
| Whisper | 40 MB – 3 GB | On first use (varies by size) |

### Configuration

Cadence runs with **zero configuration** — every setting has a sensible
default and nothing is tied to a particular machine.

**The easy way (no files):** open the **Settings** page from the gear menu in
the top bar. Point the conversation model at your Ollama server (with a
one-click **Detect models**), choose GPU/CPU, and Save. Conversation changes
apply instantly; hardware/port changes prompt you to restart.

**The file way (optional, for automation):** copy `.env.example` to `.env` and
edit it, or set the same names as environment variables. Precedence is
**dashboard settings → environment variable → default**.

| Variable | Default | What it does |
|---|---|---|
| `CADENCE_HOST` / `CADENCE_PORT` | `127.0.0.1` / `8877` | Where the web app listens (`0.0.0.0` to expose on your LAN) |
| `CADENCE_CHATTERBOX_DEVICE` | `auto` | Device for the cloning engine: `auto` (GPU if present, else CPU), `cuda`, `cuda:0`, `cuda:1`, `cpu` |
| `CADENCE_WHISPER_DEVICE` | `auto` | Device for transcription (same options) |
| `CADENCE_QWEN3_DEVICE` | `auto` | Device for Qwen3-TTS (same options) |
| `CADENCE_CHATTERBOX_ENABLED` | `true` | Set `false` to skip the cloning model and save VRAM |
| `CADENCE_OLLAMA_URL` | `http://127.0.0.1:11434` | Local LLM server for **live** conversation |
| `CADENCE_CONVERSATION_MODEL` | `qwen2.5:7b-instruct-q8_0` | Chat model used for **live** conversation |

`auto` means Cadence detects your hardware at startup — a fresh clone works on
a CUDA GPU or a CPU-only machine with no changes.

### Conversation (Converse tab)

The **Converse** tab is a two-way spoken conversation, powered entirely by
Cadence's own hearing (Whisper) and voice (Kokoro/Chatterbox):

- **Live mode** talks freely in a persona you write. It needs a local LLM:
  install [Ollama](https://ollama.com), then `ollama pull qwen2.5:7b-instruct-q8_0`
  (or point `CADENCE_OLLAMA_URL` / `CADENCE_CONVERSATION_MODEL` at any
  OpenAI-style Ollama model). No cloud, no keys.
- **Scripted mode** plays an authored question flow and needs **no LLM at all**.
- Choose **push-to-talk** or **hands-free**, and interrupt it any time (barge-in).

If no local model is reachable, live mode reports "model offline" and scripted
mode keeps working.

---

## Create a Desktop Shortcut (Windows)

Run once from the cadence folder:

```bash
python create_shortcut.py
```

This creates a **Cadence** shortcut on your Desktop that launches the server and opens your browser with one click — no terminal window.

If `pywin32` isn't installed, it falls back to a `.vbs` launcher that does the same thing.

---

## API

Open `http://127.0.0.1:8877/docs` for the interactive Swagger UI.

Key endpoints:

```bash
# Generate with Kokoro
curl -X POST http://127.0.0.1:8877/api/generate/kokoro \
  -H "Content-Type: application/json" \
  -d '{"gen_text":"Hello!","voice_name":"af_heart"}'

# Speak (simplified, any engine)
curl -X POST http://127.0.0.1:8877/speak \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello!","profile":"af_heart"}'

# Health check
curl http://127.0.0.1:8877/health

# Streaming capability contract
curl http://127.0.0.1:8877/api/stream/capabilities
```

### WebSocket TTS protocol

The first client frame is JSON:

```json
{"type":"start","request_id":"call-1","engine":"kokoro","text":"Hello.","voice":"af_heart","encoding":"mulaw_8000","sample_rate":8000,"frame_ms":20}
```

Cadence returns a JSON `started` frame, binary audio frames, then a JSON
`completed` frame. Send `{"type":"barge_in"}` or `{"type":"cancel"}` to stop
delivering generated audio. A blocking model inference already in flight cannot
be forcibly preempted, but its result is discarded after cancellation.

For STT, send a JSON `start` frame, binary PCM or mu-law audio, then
`{"type":"commit","utterance_id":"turn-1"}`. Cadence returns one final
transcript for that utterance and clears its bounded audio buffer.

---

## MCP Configuration

Add to your Claude Code / Cursor / Cline MCP settings:

```json
{
  "mcpServers": {
    "cadence": {
      "url": "http://127.0.0.1:8877/mcp"
    }
  }
}
```

---

## Keyboard Shortcuts

| Key | Action |
|---|---|
| `Ctrl+Enter` | Generate |
| `Space` | Play / Stop (when not in a text field) |
| `Ctrl+Shift+R` | Re-roll selected region |

---

## Project Structure

```
cadence/
  app.py              # FastAPI application entry point
  config.py           # Configuration
  start.pyw           # Desktop launcher (no console window)
  create_shortcut.py  # One-time desktop shortcut creator
  requirements.txt    # Python dependencies
  api/                # REST + WebSocket endpoints
  engines/            # TTS engines (Kokoro, Chatterbox, Qwen3, Whisper)
  models/             # Data models
  services/           # Business logic
  static/             # Frontend JS (app.js, waveform.js)
  templates/          # Jinja2 HTML templates
  generated/          # TTS output (gitignored)
  uploads/            # User uploads (gitignored)
  cloned-voices/      # Saved voice clones (gitignored)
  projects/           # Saved projects (gitignored)
  previews/           # Voice preview cache (gitignored)
```

---

## What Makes Cadence Different

1. **Clone similarity scoring** — Resemblyzer cosine similarity tells you how close your clone is
2. **Voice blending** — mix any two Kokoro voices by ratio
3. **20 real-time audio effects** — shape any voice with a full signal chain
4. **Region regenerate/splice** — surgical edits: select, rewrite, re-generate
5. **MCP integration** — AI agents can speak through Cadence
6. **Fully local** — no accounts, no cloud, no data leaves your machine

---

## License

MIT. See [LICENSE](LICENSE).

## Usage & Consent

See [USAGE.md](USAGE.md) for voice cloning ethics and acceptable use guidelines.
