from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Project:
    id: str = ""
    name: str = "untitled"
    script: str = ""
    engine: str = "kokoro"
    voice: str = "af_heart"
    ref_file_id: Optional[str] = None
    ref_text: str = ""
    tuning: dict = field(default_factory=dict)
    post_processing: dict = field(default_factory=dict)
    audio_url: Optional[str] = None
    character_pack: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "script": self.script,
            "engine": self.engine, "voice": self.voice,
            "ref_file_id": self.ref_file_id, "ref_text": self.ref_text,
            "tuning": self.tuning, "post_processing": self.post_processing,
            "audio_url": self.audio_url, "character_pack": self.character_pack,
        }
