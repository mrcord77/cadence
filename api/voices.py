"""Voice library API routes."""
import os, json, asyncio, shutil
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from config import BASE, UPLOADS_DIR, GENERATED_DIR, PREVIEWS_DIR, KOKORO_VOICES, EFFECTS_PRESETS, PRESETS_DIR

router = APIRouter(prefix="/api", tags=["Voices"])


@router.get("/voices")
async def list_voices(request: Request):
    """List all available voices — Kokoro presets, Qwen3 speakers, and cloned voices."""
    from engines.qwen3 import QWEN3_SPEAKERS
    voice_svc = request.app.state.voice_service
    return {"kokoro": KOKORO_VOICES, "qwen3": QWEN3_SPEAKERS,
            "cloned": voice_svc.list_cloned()}


@router.post("/save-to-library")
async def save_to_library(request: Request):
    voice_svc = request.app.state.voice_service
    body = await request.json()
    ref_file = os.path.join(UPLOADS_DIR, body["ref_file_id"])
    preview_file = None
    if body.get("audio_url"):
        preview_file = os.path.join(GENERATED_DIR, body["audio_url"].split("/")[-1])
    dest = voice_svc.save(
        name=body["name"], ref_wav_path=ref_file,
        settings={"engine": "chatterbox", "ref_text": body.get("ref_text", ""),
                   "tuning": body.get("tuning", {}),
                   "post_processing": body.get("post_processing", {}),
                   "seed": body.get("seed")},
        preview_wav_path=preview_file,
    )
    return {"saved": True, "path": dest}


@router.get("/voices/{voice_id}/use")
async def use_voice(voice_id: str, request: Request):
    voice_svc = request.app.state.voice_service
    result = voice_svc.use(voice_id)
    if not result:
        return JSONResponse(status_code=404, content={"error": "Voice not found"})
    return result


@router.delete("/voices/{voice_id}")
async def remove_voice(voice_id: str, request: Request):
    voice_svc = request.app.state.voice_service
    ok = voice_svc.delete(voice_id)
    return {"deleted": ok}


@router.get("/preview/{voice_name}")
async def get_preview(voice_name: str, request: Request):
    preview_path = os.path.join(PREVIEWS_DIR, f"{voice_name}.wav")
    if os.path.isfile(preview_path):
        return {"audio_url": f"/previews/{voice_name}.wav", "cached": True}
    try:
        kokoro = request.app.state.kokoro
        out, dur = await asyncio.to_thread(
            kokoro.generate,
            text="Hello, this is a preview of my voice. I can speak clearly and naturally, with warmth and expression. Listen to how I handle different tones — from calm and steady, to bright and energetic. Every voice has its own character.",
            voice=voice_name, speed=0.95,
        )
        shutil.copy2(out, preview_path)
        return {"audio_url": f"/previews/{voice_name}.wav", "cached": False}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/voices/blend")
async def blend_voices(request: Request):
    try:
        body = await request.json()
        voice1 = body.get("voice1", "af_heart")
        voice2 = body.get("voice2", "am_adam")
        ratio = float(body.get("ratio", 50))
        text = body["gen_text"]
        speed = float(body.get("speed", 1.0))
        kokoro = request.app.state.kokoro
        out, dur = await asyncio.to_thread(
            kokoro.generate_blend, text=text, voice1=voice1, voice2=voice2,
            ratio=ratio, speed=speed)
        return {"audio_url": f"/generated/{os.path.basename(out)}",
                "duration": dur, "engine": "kokoro-blend"}
    except Exception as e:
        import traceback
        print(f"BLEND ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/voices/{voice_id}/score")
async def score_voice(voice_id: str, request: Request):
    body = await request.json()
    voice_svc = request.app.state.voice_service
    scores = await asyncio.to_thread(
        voice_svc.score_voice, body["original_wav"], body["cloned_wav"])
    return scores


@router.post("/postprocess")
async def postprocess(request: Request):
    from engines.postprocessor import AudioPostProcessor
    body = await request.json()
    audio_file = body["audio_url"].split("/")[-1]
    input_path = os.path.join(GENERATED_DIR, audio_file)
    out = await asyncio.to_thread(
        AudioPostProcessor.process, input_path,
        warmth_db=float(body.get("warmth_db", 2.5)),
        brightness_db=float(body.get("brightness_db", 2.0)),
        compression_ratio=float(body.get("compression_ratio", 4)),
        pitch_semitones=float(body.get("pitch_semitones", 0)),
        remove_silence=body.get("remove_silence", False),
        reverb_mix=float(body.get("reverb_mix", 0)),
        reverb_decay=float(body.get("reverb_decay", 0.3)),
        delay_ms=float(body.get("delay_ms", 0)),
        delay_feedback=float(body.get("delay_feedback", 0.3)),
        chorus_depth=float(body.get("chorus_depth", 0)),
        chorus_rate=float(body.get("chorus_rate", 1.5)),
    )
    return {"audio_url": f"/generated/{os.path.basename(out)}"}


@router.post("/bake")
async def bake_audio(request: Request):
    from engines.postprocessor import AudioPostProcessor
    body = await request.json()
    audio_file = body["audio_url"].split("/")[-1]
    input_path = os.path.join(GENERATED_DIR, audio_file)
    out = await asyncio.to_thread(
        AudioPostProcessor.bake, input_path,
        bass=float(body.get("bass", 0)),
        mid=float(body.get("mid", 0)),
        treble=float(body.get("treble", 0)),
        warmth=float(body.get("warmth", 0)),
        brightness=float(body.get("brightness", 0)),
        compression=float(body.get("compression", 4)),
        volume=float(body.get("volume", 1.0)),
        pace=float(body.get("pace", 1.0)),
        remove_silence=body.get("remove_silence", False),
        reverb=float(body.get("reverb", 0)),
        delay=float(body.get("delay", 0)),
        chorus=float(body.get("chorus", 0)),
    )
    return {"audio_url": f"/generated/{os.path.basename(out)}"}


@router.get("/presets")
async def list_presets():
    presets = {}
    for k, v in EFFECTS_PRESETS.items():
        presets[k] = dict(v)
    for f in sorted(os.listdir(PRESETS_DIR)):
        if f.endswith(".json"):
            try:
                with open(os.path.join(PRESETS_DIR, f)) as fh:
                    data = json.load(fh)
                data["builtin"] = False
                presets[f[:-5]] = data
            except Exception:
                pass
    return {"presets": presets}


@router.post("/presets")
async def save_preset(request: Request):
    body = await request.json()
    name = body.get("name", "").strip()
    if not name:
        return JSONResponse(status_code=400, content={"error": "Name required"})
    safe = name.lower().replace(" ", "-")
    if safe in EFFECTS_PRESETS:
        return JSONResponse(status_code=400, content={"error": "Cannot overwrite built-in preset"})
    data = {k: body[k] for k in body if k != "name"}
    data["label"] = name
    data["builtin"] = False
    with open(os.path.join(PRESETS_DIR, f"{safe}.json"), "w") as f:
        json.dump(data, f, indent=2)
    return {"saved": True, "id": safe}


@router.delete("/presets/{preset_id}")
async def delete_preset(preset_id: str):
    if preset_id in EFFECTS_PRESETS:
        return JSONResponse(status_code=400, content={"error": "Cannot delete built-in preset"})
    path = os.path.join(PRESETS_DIR, f"{preset_id}.json")
    if os.path.isfile(path):
        os.remove(path)
        return {"deleted": True}
    return JSONResponse(status_code=404, content={"error": "Preset not found"})
