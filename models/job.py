from dataclasses import dataclass, field
from typing import Optional
import uuid
from datetime import datetime


@dataclass
class GenerationJob:
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    status: str = "queued"              # queued | running | done | failed
    voice: str = ""
    text: str = ""
    output: Optional[str] = None
    audio_url: Optional[str] = None
    progress: float = 0.0
    total_segments: int = 1
    completed_segments: int = 0
    duration: Optional[float] = None
    error: Optional[str] = None
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    words: list = field(default_factory=list)
    segments: list = field(default_factory=list)

    def to_dict(self):
        return {
            "id": self.id, "status": self.status, "voice": self.voice,
            "progress": self.progress,
            "total_segments": self.total_segments,
            "completed_segments": self.completed_segments,
            "audio_url": self.audio_url, "duration": self.duration,
            "error": self.error, "words": self.words, "segments": self.segments,
        }
