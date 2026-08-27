"""Generation API routes — single voice, multi-voice."""
import os, re, asyncio, traceback

import numpy as np
import soundfile as sf
from fastapi import APIRouter, Request, UploadFile, File
from fastapi.responses import JSONResponse

from config import BASE, UPLOADS_DIR, GENERATED_DIR, ALL_KOKORO_VOICE_IDS, SAMPLE_RATE
import shutil, uuid, subprocess

router = APIRouter(prefix="/api", tags=["Generation"])


def _uid():
    return uuid.uuid4().hex[:10]


def _convert_upload(src_path):
    import subprocess
    out = os.path.join(UPLOADS_DIR, _uid() + ".wav")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", src_path,
        "-ar", str(SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", out,
    ], check=True)
    data, sr = sf.read(out)
    return out, round(len(data) / sr, 2)


@router.post("/upload")
async def upload_audio(file: UploadFile = File(...)):
    """Upload an audio file as a reference for voice cloning."""
    tmp = os.path.join(UPLOADS_DIR, file.filename)
    with open(tmp, "wb") as f:
        shutil.copyfileobj(file.file, f)
    wav_path, duration = await asyncio.to_thread(_convert_upload, tmp)
    if os.path.abspath(tmp) != os.path.abspath(wav_path):
        try: os.remove(tmp)
        except: pass
    file_id = os.path.basename(wav_path)
    return {"id": file_id, "filename": file.filename, "duration": duration,
            "path": f"/uploads/{file_id}"}


@router.post("/generate/clone")
async def generate_clone(request: Request):
    """Generate speech using Chatterbox voice cloning with a reference audio file."""
    try:
        body = await request.json()
        wav_path = os.path.join(UPLOADS_DIR, body["ref_file_id"])
        engine = request.app.state.chatterbox
        out, duration = await asyncio.to_thread(
            engine.generate, text=body["gen_text"], ref_file=wav_path,
            exaggeration=float(body.get("exaggeration", 0.5)),
            cfg_weight=float(body.get("cfg_weight", 0.5)),
            temperature=float(body.get("temperature", 0.8)),
        )
        whisper = request.app.state.whisper
        words = await asyncio.to_thread(whisper.word_timestamps, out) if whisper else []
        return {"audio_url": f"/generated/{os.path.basename(out)}",
                "duration": duration, "engine": "chatterbox", "words": words}
    except Exception as e:
        print(f"CLONE ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/generate/kokoro")
async def generate_kokoro(request: Request):
    """Generate speech using Kokoro TTS with a preset voice."""
    try:
        body = await request.json()
        engine = request.app.state.kokoro
        out, duration = await asyncio.to_thread(
            engine.generate, text=body["gen_text"],
            voice=body.get("voice_name", "af_heart"),
            speed=float(body.get("speed", 1.0)),
        )
        whisper = request.app.state.whisper
        words = await asyncio.to_thread(whisper.word_timestamps, out) if whisper else []
        return {"audio_url": f"/generated/{os.path.basename(out)}",
                "duration": duration, "engine": "kokoro", "words": words}
    except Exception as e:
        print(f"KOKORO ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/generate/qwen3")
async def generate_qwen3(request: Request):
    """Generate speech using Qwen3-TTS with optional delivery instructions."""
    try:
        body = await request.json()
        qwen3 = request.app.state.qwen3
        if not qwen3:
            from engines.qwen3 import Qwen3Provider
            qwen3 = Qwen3Provider()
            request.app.state.qwen3 = qwen3
        out, duration = await asyncio.to_thread(
            qwen3.generate, text=body["gen_text"],
            voice=body.get("voice_name", "Chelsie"),
            instruct=body.get("instruct", ""),
            speed=float(body.get("speed", 1.0)),
        )
        whisper = request.app.state.whisper
        words = await asyncio.to_thread(whisper.word_timestamps, out) if whisper else []
        return {"audio_url": f"/generated/{os.path.basename(out)}",
                "duration": duration, "engine": "qwen3", "words": words}
    except Exception as e:
        print(f"QWEN3 ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


def _parse_multi_voice(text):
    segments = []
    tag_pattern = re.compile(r'\[([^\]]+)\]')
    current_voice = None
    current_settings = {}
    pos = 0
    for match in tag_pattern.finditer(text):
        before = text[pos:match.start()].strip()
        if before and current_voice:
            segments.append({"voice": current_voice, "text": before, "settings": dict(current_settings)})
        tag_content = match.group(1).strip()
        parts = tag_content.split()
        current_voice = parts[0]
        current_settings = {}
        for p in parts[1:]:
            if '=' in p:
                k, v = p.split('=', 1)
                try: current_settings[k] = float(v)
                except: current_settings[k] = v
        pos = match.end()
    remaining = text[pos:].strip()
    if remaining:
        if current_voice:
            segments.append({"voice": current_voice, "text": remaining, "settings": dict(current_settings)})
        else:
            segments.append({"voice": None, "text": remaining, "settings": {}})
    return segments


@router.post("/generate/multi")
async def generate_multi(request: Request):
    """Generate multi-voice speech with inline voice tags like [af_heart] Hello! [am_adam] Hi!"""
    try:
        body = await request.json()
        text = body["gen_text"]
        default_voice = body.get("default_voice", "af_heart")
        ref_file_id = body.get("ref_file_id")
        default_speed = float(body.get("speed", 1.0))

        segments = _parse_multi_voice(text)
        if not segments:
            segments = [{"voice": default_voice, "text": text, "settings": {}}]

        kokoro = request.app.state.kokoro
        chatterbox = request.app.state.chatterbox

        all_audio = []
        crossfade_samples = int(0.04 * SAMPLE_RATE)
        segment_info = []
        cumulative = 0.0

        for i, seg in enumerate(segments):
            voice = seg["voice"] or default_voice
            seg_text = seg["text"]
            seg_settings = seg.get("settings", {})
            if not seg_text.strip(): continue

            print(f"  Multi {i+1}/{len(segments)}: [{voice}] {seg_text[:50]}...")

            if voice in ALL_KOKORO_VOICE_IDS:
                out, dur = await asyncio.to_thread(
                    kokoro.generate, text=seg_text, voice=voice,
                    speed=seg_settings.get("speed", default_speed))
            elif ref_file_id:
                wav_path = os.path.join(UPLOADS_DIR, ref_file_id)
                out, dur = await asyncio.to_thread(
                    chatterbox.generate, text=seg_text, ref_file=wav_path,
                    exaggeration=seg_settings.get("exaggeration", 0.5),
                    temperature=seg_settings.get("temperature", 0.8))
            else:
                out, dur = await asyncio.to_thread(
                    kokoro.generate, text=seg_text, voice="af_heart",
                    speed=seg_settings.get("speed", default_speed))

            data, sr = sf.read(out)
            chunk = data.astype(np.float32)
            if i > 0 and len(all_audio) > 0 and crossfade_samples > 0:
                prev = all_audio[-1]
                overlap = min(crossfade_samples, len(prev), len(chunk))
                if overlap > 1:
                    fade_out = np.linspace(1.0, 0.0, overlap, dtype=np.float32)
                    fade_in = np.linspace(0.0, 1.0, overlap, dtype=np.float32)
                    prev[-overlap:] = prev[-overlap:] * fade_out + chunk[:overlap] * fade_in
                    chunk = chunk[overlap:]

            segment_info.append({
                "voice": voice, "text": seg_text, "duration": dur,
                "start": round(cumulative, 3), "end": round(cumulative + dur, 3),
                "settings": seg_settings,
            })
            cumulative += dur
            all_audio.append(chunk)

        combined = np.concatenate(all_audio) if all_audio else np.zeros(1000, dtype=np.float32)
        final_out = os.path.join(GENERATED_DIR, f"multi_{_uid()}.wav")
        sf.write(final_out, combined, SAMPLE_RATE)
        total_dur = round(len(combined) / SAMPLE_RATE, 2)

        whisper = request.app.state.whisper
        words = await asyncio.to_thread(whisper.word_timestamps, final_out) if whisper else []
        for w in words:
            for seg in segment_info:
                if seg["start"] <= w["start"] < seg["end"]:
                    w["voice"] = seg["voice"]
                    break

        return {"audio_url": f"/generated/{os.path.basename(final_out)}",
                "duration": total_dur, "engine": "multi", "words": words,
                "segments": segment_info}
    except Exception as e:
        print(f"MULTI ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/generate/region")
async def regenerate_region(request: Request):
    """Regenerate a specific time region in an existing audio file."""
    import traceback
    try:
        body = await request.json()
        audio_file = body["audio_url"].split("/")[-1]
        original_path = os.path.join(GENERATED_DIR, audio_file)
        region_start = float(body["start"])
        region_end = float(body["end"])
        new_text = body["text"]
        voice = body.get("voice", "")
        ref_file_id = body.get("ref_file_id")
        engine = body.get("engine", "kokoro")

        if not os.path.isfile(original_path):
            return JSONResponse(status_code=404, content={"error": "Original audio not found"})

        original_audio, orig_sr = sf.read(original_path)
        start_sample = int(region_start * orig_sr)
        end_sample = int(region_end * orig_sr)

        kokoro = request.app.state.kokoro
        chatterbox = request.app.state.chatterbox

        if engine == "chatterbox" and ref_file_id:
            wav_path = os.path.join(UPLOADS_DIR, ref_file_id)
            out, dur = await asyncio.to_thread(
                chatterbox.generate, text=new_text, ref_file=wav_path)
        elif voice and voice in ALL_KOKORO_VOICE_IDS:
            out, dur = await asyncio.to_thread(
                kokoro.generate, text=new_text, voice=voice)
        else:
            out, dur = await asyncio.to_thread(
                kokoro.generate, text=new_text, voice="af_heart")

        new_audio, new_sr = sf.read(out)

        if new_sr != orig_sr:
            resampled = out + ".rs.wav"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", out,
                "-ar", str(orig_sr), "-ac", str(2 if original_audio.ndim == 2 else 1),
                resampled], check=True)
            new_audio, _ = sf.read(resampled)
            os.remove(resampled)

        if original_audio.ndim == 2 and new_audio.ndim == 1:
            new_audio = np.column_stack([new_audio, new_audio])
        elif original_audio.ndim == 1 and new_audio.ndim == 2:
            new_audio = new_audio.mean(axis=1)

        before = original_audio[:start_sample]
        after = original_audio[end_sample:]
        spliced = np.concatenate([before, new_audio.astype(original_audio.dtype), after])

        spliced_path = os.path.join(GENERATED_DIR, f"edited_{_uid()}.wav")
        sf.write(spliced_path, spliced, orig_sr)
        total_dur = round(len(spliced) / orig_sr, 2)

        whisper = request.app.state.whisper
        words = await asyncio.to_thread(whisper.word_timestamps, spliced_path) if whisper else []

        return {"audio_url": f"/generated/{os.path.basename(spliced_path)}",
                "duration": total_dur, "words": words}
    except Exception as e:
        print(f"REGION ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})
