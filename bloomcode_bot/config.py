from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int | None
    log_level: str

    @classmethod
    def load(cls) -> "Config":
        token = os.getenv("DISCORD_TOKEN", "").strip()
        if not token:
            raise RuntimeError("DISCORD_TOKEN is missing. Copy .env.example to .env and add your bot token.")
        raw_guild = os.getenv("GUILD_ID", "").strip()
        try:
            guild_id = int(raw_guild) if raw_guild else None
        except ValueError as exc:
            raise RuntimeError("GUILD_ID must be a numeric Discord server ID.") from exc
        return cls(token, guild_id, os.getenv("LOG_LEVEL", "INFO").upper())
