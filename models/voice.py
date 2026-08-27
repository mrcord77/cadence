from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Voice:
    id: str
    name: str
    engine: str                         # "chatterbox" | "kokoro"
    source: str = "preset"              # "preset" | "cloned" | "blended"
    language: str = "en"
    gender: str = "unknown"
    versions: list[str] = field(default_factory=list)
    active_version: str = "v1"
    similarity_score: Optional[float] = None
    stability_score: Optional[float] = None
    emotional_range: Optional[float] = None
    created: str = ""
    ref_text: str = ""
    metadata: dict = field(default_factory=dict)

    def to_dict(self):
        return {
            "id": self.id, "name": self.name, "engine": self.engine,
            "source": self.source, "language": self.language, "gender": self.gender,
            "versions": self.versions, "active_version": self.active_version,
            "similarity_score": self.similarity_score,
            "stability_score": self.stability_score,
            "emotional_range": self.emotional_range,
            "created": self.created, "ref_text": self.ref_text,
            "metadata": self.metadata,
        }
