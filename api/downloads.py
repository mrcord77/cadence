"""Download API routes — WAV and MP3."""
import os, subprocess
from fastapi import APIRouter
from fastapi.responses import JSONResponse, FileResponse

from config import GENERATED_DIR

router = APIRouter(prefix="/api", tags=["Downloads"])


@router.get("/download/wav")
async def download_wav(audio_url: str):
    filename = audio_url.split("/")[-1]
    wav_path = os.path.join(GENERATED_DIR, filename)
    if not os.path.isfile(wav_path):
        return JSONResponse(status_code=404, content={"error": "File not found"})
    return FileResponse(wav_path, media_type="audio/wav", filename=filename)


@router.get("/download/mp3")
async def download_mp3(audio_url: str):
    filename = audio_url.split("/")[-1]
    wav_path = os.path.join(GENERATED_DIR, filename)
    if not os.path.isfile(wav_path):
        return JSONResponse(status_code=404, content={"error": "File not found"})
    mp3_name = filename.rsplit(".", 1)[0] + ".mp3"
    mp3_path = os.path.join(GENERATED_DIR, mp3_name)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
                    "-codec:a", "libmp3lame", "-q:a", "2", mp3_path], check=True)
    return FileResponse(mp3_path, media_type="audio/mpeg", filename=mp3_name)
