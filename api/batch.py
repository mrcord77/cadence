"""Batch generation and audiobook API routes."""
import os, asyncio, zipfile, re, traceback, uuid

import numpy as np
import soundfile as sf
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from config import GENERATED_DIR, UPLOADS_DIR, ALL_KOKORO_VOICE_IDS, SAMPLE_RATE

router = APIRouter(prefix="/api", tags=["Batch"])


@router.post("/generate/batch")
async def generate_batch(request: Request):
    try:
        body = await request.json()
        lines = [l.strip() for l in body["lines"] if l.strip()]
        voice = body.get("voice_name", "af_heart")
        speed = float(body.get("speed", 1.0))
        ref_file_id = body.get("ref_file_id")

        kokoro = request.app.state.kokoro
        chatterbox = request.app.state.chatterbox

        files = []
        for i, line in enumerate(lines):
            print(f"  Batch {i+1}/{len(lines)}: {line[:50]}...")
            if voice in ALL_KOKORO_VOICE_IDS:
                out, dur = await asyncio.to_thread(
                    kokoro.generate, text=line, voice=voice, speed=speed)
            elif ref_file_id:
                wav_path = os.path.join(UPLOADS_DIR, ref_file_id)
                out, dur = await asyncio.to_thread(
                    chatterbox.generate, text=line, ref_file=wav_path)
            else:
                continue
            files.append({"path": out, "name": f"line_{i+1:03d}.wav",
                          "text": line, "duration": dur})

        uid = uuid.uuid4().hex[:10]
        zip_name = f"batch_{uid}.zip"
        zip_path = os.path.join(GENERATED_DIR, zip_name)
        with zipfile.ZipFile(zip_path, 'w') as zf:
            for f in files:
                zf.write(f["path"], f["name"])
        return {"zip_url": f"/generated/{zip_name}", "count": len(files),
                "files": [{"name": f["name"], "text": f["text"],
                           "duration": f["duration"]} for f in files]}
    except Exception as e:
        print(f"BATCH ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


@router.post("/generate/audiobook")
async def generate_audiobook(request: Request):
    try:
        body = await request.json()
        text = body["text"]
        voice = body.get("voice_name", "af_heart")
        speed = float(body.get("speed", 1.0))
        ref_file_id = body.get("ref_file_id")

        chapters = _detect_chapters(text)
        kokoro = request.app.state.kokoro
        chatterbox = request.app.state.chatterbox

        chapter_files = []
        for i, ch in enumerate(chapters):
            print(f"  Audiobook ch {i+1}/{len(chapters)}: {ch['title'][:40]}...")
            if voice in ALL_KOKORO_VOICE_IDS:
                out, dur = await asyncio.to_thread(
                    kokoro.generate, text=ch["text"], voice=voice, speed=speed)
            elif ref_file_id:
                wav_path = os.path.join(UPLOADS_DIR, ref_file_id)
                out, dur = await asyncio.to_thread(
                    chatterbox.generate, text=ch["text"], ref_file=wav_path)
            else:
                continue
            chapter_files.append({
                "path": out, "title": ch["title"],
                "name": f"ch_{i+1:03d}_{ch['title'][:30].replace(' ','_')}.wav",
                "duration": dur,
            })

        uid = uuid.uuid4().hex[:10]
        zip_name = f"audiobook_{uid}.zip"
        zip_path = os.path.join(GENERATED_DIR, zip_name)
        with zipfile.ZipFile(zip_path, 'w') as zf:
            for f in chapter_files:
                zf.write(f["path"], f["name"])
        return {"zip_url": f"/generated/{zip_name}", "count": len(chapter_files),
                "chapters": [{"title": f["title"], "name": f["name"],
                              "duration": f["duration"]} for f in chapter_files]}
    except Exception as e:
        print(f"AUDIOBOOK ERROR: {traceback.format_exc()}")
        return JSONResponse(status_code=500, content={"error": str(e)})


def _detect_chapters(text):
    patterns = [
        r'^(Chapter\s+\d+[:.]*\s*.*)',
        r'^(CHAPTER\s+\d+[:.]*\s*.*)',
        r'^(Chapter\s+(?:One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten)[:.]*\s*.*)',
        r'^(Part\s+\d+[:.]*\s*.*)',
        r'^(\d+\.\s+.*)',
    ]
    combined = '|'.join(f'(?:{p})' for p in patterns)
    splits = re.split(f'({combined})', text, flags=re.MULTILINE | re.IGNORECASE)

    chapters = []
    current_title = "Introduction"
    current_text = []

    for part in splits:
        if not part or not part.strip():
            continue
        if re.match(combined, part.strip(), re.IGNORECASE):
            if current_text:
                chapters.append({"title": current_title, "text": " ".join(current_text).strip()})
            current_title = part.strip()
            current_text = []
        else:
            current_text.append(part.strip())

    if current_text:
        chapters.append({"title": current_title, "text": " ".join(current_text).strip()})

    if not chapters:
        chapters = [{"title": "Full Text", "text": text}]

    return chapters
