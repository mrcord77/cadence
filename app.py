"""Cadence — craft, clone, create. Application entry point."""
import asyncio
import os
import patches
patches.apply()

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from config import BASE, DIRS, KOKORO_VOICES, CHATTERBOX_DEVICE, CHATTERBOX_ENABLED, resolve_device
from api import api_router

for d in DIRS:
    os.makedirs(d, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from engines.chatterbox import ChatterboxProvider
    from engines.kokoro import KokoroProvider
    from services.voice_service import VoiceService
    from services.project_service import ProjectService
    from services.job_queue import JobQueue

    if CHATTERBOX_ENABLED:
        device = resolve_device(CHATTERBOX_DEVICE)
        print(f"Loading Chatterbox Turbo on {device}...")
        app.state.chatterbox = ChatterboxProvider(device=device)
    else:
        print("Chatterbox disabled for this Cadence profile.")
        app.state.chatterbox = None
    print("Loading Kokoro...")
    app.state.kokoro = KokoroProvider()
    print("Warming Kokoro streaming path...")
    await asyncio.to_thread(app.state.kokoro.warmup)
    app.state.qwen3 = None
    app.state.whisper = None
    from services.pack_service import PackService
    app.state.voice_service = VoiceService()
    app.state.project_service = ProjectService()
    app.state.pack_service = PackService()
    app.state.job_queue = JobQueue()
    print("Cadence ready.")
    yield
    del app.state.chatterbox
    del app.state.kokoro
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass


app = FastAPI(
    title="Cadence",
    description="Local TTS + voice cloning studio. Generate speech with Kokoro, Chatterbox, or Qwen3-TTS. Clone voices, blend presets, apply effects, and transcribe with Whisper. No keys, no rate limits, fully offline.",
    version="1.0.0",
    lifespan=lifespan,
)
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
app.mount("/uploads", StaticFiles(directory=os.path.join(BASE, "uploads")), name="uploads")
app.mount("/generated", StaticFiles(directory=os.path.join(BASE, "generated")), name="generated")
app.mount("/previews", StaticFiles(directory=os.path.join(BASE, "previews")), name="previews")
app.include_router(api_router)

templates = Jinja2Templates(directory=os.path.join(BASE, "templates"))


@app.get("/")
async def studio_page(request: Request):
    voice_svc = request.app.state.voice_service
    project_svc = request.app.state.project_service
    return templates.TemplateResponse("studio.html", {
        "request": request, "page": "studio",
        "kokoro_voices": KOKORO_VOICES,
        "cloned_voices": voice_svc.list_cloned(),
    })


@app.get("/voices")
async def voices_page(request: Request):
    voice_svc = request.app.state.voice_service
    return templates.TemplateResponse("voices.html", {
        "request": request, "page": "voices",
        "kokoro_voices": KOKORO_VOICES,
        "cloned_voices": voice_svc.list_cloned(),
    })


@app.get("/projects")
async def projects_page(request: Request):
    project_svc = request.app.state.project_service
    pack_svc = request.app.state.pack_service
    voice_svc = request.app.state.voice_service
    return templates.TemplateResponse("projects.html", {
        "request": request, "page": "projects",
        "projects": project_svc.list_all(),
        "packs": pack_svc.list_all(),
        "kokoro_voices": KOKORO_VOICES,
        "cloned_voices": voice_svc.list_cloned(),
    })


@app.get("/conversation")
async def conversation_page(request: Request):
    voice_svc = request.app.state.voice_service
    return templates.TemplateResponse("conversation.html", {
        "request": request, "page": "conversation",
        "kokoro_voices": KOKORO_VOICES,
        "cloned_voices": voice_svc.list_cloned(),
    })


@app.get("/integrations")
async def integrations_page(request: Request):
    return templates.TemplateResponse("integrations.html", {
        "request": request, "page": "integrations",
    })


@app.get("/settings")
async def settings_page(request: Request):
    return templates.TemplateResponse("settings.html", {
        "request": request, "page": "settings",
    })


@app.get("/batch")
async def batch_page(request: Request):
    return templates.TemplateResponse("batch.html", {
        "request": request, "page": "batch",
        "kokoro_voices": KOKORO_VOICES,
    })


@app.get("/health", tags=["System"])
async def health():
    """Health check — confirms the app is running and which engines are loaded."""
    return {"status": "ok",
            "chatterbox": app.state.chatterbox is not None,
            "kokoro": app.state.kokoro is not None,
            "qwen3": app.state.qwen3 is not None,
            "streaming": True}


@app.get("/models/status", tags=["System"])
async def models_status():
    """Engine and model status — what's loaded and available."""
    whisper_size = app.state.whisper.model_size if app.state.whisper else None
    return {
        "engines": {
            "kokoro": {"loaded": app.state.kokoro is not None, "model": "hexgrad/Kokoro-82M"},
            "chatterbox": {"loaded": app.state.chatterbox is not None, "model": "ChatterboxTurboTTS"},
            "qwen3": {"loaded": app.state.qwen3 is not None, "model": "Qwen/Qwen3-TTS-0.6B"},
        },
        "whisper": {"loaded": app.state.whisper is not None, "model_size": whisper_size},
    }
