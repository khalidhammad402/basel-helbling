"""All tunable defaults in one place (spec: values marked "(default)" live in one config file).

Environment variables win over the repo-root .env file, which wins over the defaults here.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass
class Settings:
    llm_name: str = ""
    llm_base_url: str = ""
    llm_api_key: str = field(default="", repr=False)
    llm_timeout_s: float = 30.0
    db_path: Path = ROOT / "src" / "data" / "hoteltwin.db"
    seed_path: Path = ROOT / "src" / "backend" / "seed.json"
    frontend_dir: Path = ROOT / "src" / "frontend"
    key_max_failures: int = 3
    robot_max_failures: int = 5
    robot_window_s: int = 3600
    enrol_code_ttl_h: int = 24
    session_ttl_s: int = 900
    expiry_job_interval_s: int = 3600
    min_response_s: float = 0.35
    confidence_apply: float = 0.85
    confidence_clarify: float = 0.5
    lockout_mode: str = "puzzle"
    admin_stay_days: int = 3
    elevenlabs_api_key: str = field(default="", repr=False)
    elevenlabs_voices: dict = field(default_factory=dict)
    elevenlabs_model: str = "eleven_flash_v2_5"
    tts_timeout_s: float = 15.0

    @classmethod
    def load(cls, env_file: Path | None = None, **overrides) -> "Settings":
        env = {**read_env_file(env_file or ROOT / ".env"), **os.environ}
        s = cls(
            llm_name=env.get("LLM_NAME", ""),
            llm_base_url=env.get("LLM_BASE_URL", "").rstrip("/"),
            llm_api_key=env.get("LLM_API_KEY", ""),
            elevenlabs_api_key=env.get("ELEVENLABS_API_KEY", ""),
            elevenlabs_voices={lang: env[f"ELEVENLABS_VOICE_{lang.upper()}"] for lang in ("de", "fr", "it", "en")
                               if env.get(f"ELEVENLABS_VOICE_{lang.upper()}")},
        )
        if env.get("HOTELTWIN_DB"):
            s.db_path = Path(env["HOTELTWIN_DB"])
        for key, value in overrides.items():
            setattr(s, key, value)
        return s
