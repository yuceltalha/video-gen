from dataclasses import dataclass
import os
from pathlib import Path
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Config:
    data: Path
    timezone: str = "Europe/Istanbul"
    encoder: str = "auto"
    provider: str = "ollama"
    paid_enabled: bool = False
    demonstration: bool = False

    def __post_init__(self):
        ZoneInfo(self.timezone)
        if self.encoder not in {"auto", "cpu", "nvenc"}:
            raise ValueError("Encoder must be auto, cpu or nvenc")
        if self.provider not in {"local", "ollama", "claude"}:
            raise ValueError("Provider must be local, ollama or claude")

    @classmethod
    def from_env(cls):
        return cls(
            data=Path(os.environ.get("AGENCY_DATA", "data")).resolve(),
            timezone=os.environ.get("AGENCY_TIMEZONE", "Europe/Istanbul"),
            encoder=os.environ.get("AGENCY_ENCODER", "auto"),
            provider=os.environ.get("AGENCY_PROVIDER", "ollama"),
            paid_enabled=os.environ.get("AGENCY_ALLOW_PAID") == "yes",
        )
