"""MCP server + REST /speak endpoint — lets agents talk in cloned voices."""
import os, asyncio, json, traceback
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from config import UPLOADS_DIR, GENERATED_DIR, ALL_KOKORO_VOICE_IDS, HOST, PORT

router = APIRouter()

MCP_HOST = "127.0.0.1" if HOST in {"0.0.0.0", ""} else HOST
MCP_PORT = PORT


# ── Plain REST endpoint (non-MCP callers) ──
@router.post("/speak")
async def speak(request: Request):
    """Generate speech from text. Mirrors Voicebox's POST /speak."""
    try:
        body = await request.json()
        text = body.get("text", "").strip()
        if not text:
            return JSONResponse(status_code=400, content={"error": "text is required"})

        profile = body.get("profile", body.get("voice", "af_heart"))
        engine = body.get("engine", "")
        instruct = body.get("instruct", "")

        result = await _generate(request, text, profile, engine, instruct)
        return result
    except Exception as e:
        print(f"SPEAK ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


# ── MCP tool definitions ──
MCP_TOOLS = [
    {
        "name": "cadence.speak",
        "description": "Generate speech audio from text using a voice profile. Returns a URL to the generated audio file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The text to speak"},
                "profile": {"type": "string", "description": "Voice name (Kokoro preset, Qwen3 speaker, or cloned voice ID)", "default": "af_heart"},
                "engine": {"type": "string", "description": "Engine override: kokoro, chatterbox, qwen3. Auto-detected from profile if omitted.", "default": ""},
                "instruct": {"type": "string", "description": "Delivery instruction for Qwen3 (e.g. 'warm, slow, cinematic')", "default": ""},
            },
            "required": ["text"],
        },
    },
    {
        "name": "cadence.list_voices",
        "description": "List all available voice profiles (Kokoro presets, Qwen3 speakers, and cloned voices).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "cadence.transcribe",
        "description": "Transcribe an audio file using Whisper. Provide a file path relative to the uploads directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string", "description": "Upload file ID (from a previous upload)"},
            },
            "required": ["file_id"],
        },
    },
]


@router.get("/mcp")
async def mcp_manifest():
    """MCP tool manifest — agents discover tools here."""
    return {
        "name": "cadence",
        "description": "Local TTS + voice cloning studio. Generate speech in preset or cloned voices.",
        "version": "1.0.0",
        "tools": MCP_TOOLS,
    }


@router.post("/mcp")
async def mcp_call(request: Request):
    """MCP tool execution endpoint."""
    try:
        body = await request.json()
        tool_name = body.get("name", body.get("tool", ""))
        args = body.get("arguments", body.get("input", {}))

        if tool_name == "cadence.speak":
            text = args.get("text", "").strip()
            if not text:
                return _mcp_error("text is required")
            profile = args.get("profile", "af_heart")
            engine = args.get("engine", "")
            instruct = args.get("instruct", "")
            result = await _generate(request, text, profile, engine, instruct)
            return _mcp_result(result)

        elif tool_name == "cadence.list_voices":
            from engines.qwen3 import QWEN3_SPEAKERS
            voice_svc = request.app.state.voice_service
            from config import KOKORO_VOICES
            voices = {
                "kokoro": KOKORO_VOICES,
                "qwen3": QWEN3_SPEAKERS,
                "cloned": voice_svc.list_cloned(),
            }
            return _mcp_result(voices)

        elif tool_name == "cadence.transcribe":
            file_id = args.get("file_id", "")
            wav_path = os.path.join(UPLOADS_DIR, file_id)
            whisper = request.app.state.whisper
            if not whisper:
                from engines.whisper import WhisperProvider
                whisper = WhisperProvider()
                request.app.state.whisper = whisper
            text = await asyncio.to_thread(whisper.transcribe, wav_path)
            return _mcp_result({"text": text})

        else:
            return _mcp_error(f"Unknown tool: {tool_name}")

    except Exception as e:
        print(f"MCP ERROR: {traceback.format_exc()}")
        return _mcp_error(str(e))


def _mcp_result(data):
    return {"content": [{"type": "text", "text": json.dumps(data)}]}


def _mcp_error(msg):
    return JSONResponse(status_code=400, content={"error": msg, "content": [{"type": "text", "text": msg}]})


async def _generate(request: Request, text: str, profile: str, engine: str = "", instruct: str = ""):
    """Shared generation logic for /speak and MCP cadence.speak."""
    kokoro = request.app.state.kokoro
    chatterbox = request.app.state.chatterbox

    if not engine:
        if profile in ALL_KOKORO_VOICE_IDS:
            engine = "kokoro"
        else:
            from engines.qwen3 import QWEN3_SPEAKERS
            if profile in QWEN3_SPEAKERS:
                engine = "qwen3"
            else:
                voice_svc = request.app.state.voice_service
                cloned = voice_svc.list_cloned()
                if any(v.get("id") == profile for v in cloned):
                    engine = "chatterbox"
                else:
                    engine = "kokoro"

    if engine == "qwen3":
        qwen3 = request.app.state.qwen3
        if not qwen3:
            from engines.qwen3 import Qwen3Provider
            qwen3 = Qwen3Provider()
            request.app.state.qwen3 = qwen3
        out, duration = await asyncio.to_thread(
            qwen3.generate, text=text, voice=profile, instruct=instruct)
    elif engine == "chatterbox":
        voice_svc = request.app.state.voice_service
        voice_data = voice_svc.use(profile)
        if not voice_data:
            return JSONResponse(status_code=400, content={"error": f"Cloned voice '{profile}' not found"})
        ref_path = os.path.join(UPLOADS_DIR, voice_data["ref_file_id"])
        out, duration = await asyncio.to_thread(
            chatterbox.generate, text=text, ref_file=ref_path)
    else:
        voice = profile if profile in ALL_KOKORO_VOICE_IDS else "af_heart"
        out, duration = await asyncio.to_thread(
            kokoro.generate, text=text, voice=voice)

    audio_url = f"/generated/{os.path.basename(out)}"
    return {
        "audio_url": audio_url,
        "duration": duration,
        "engine": engine,
        "voice": profile,
        "url": f"http://{MCP_HOST}:{MCP_PORT}{audio_url}",
    }
