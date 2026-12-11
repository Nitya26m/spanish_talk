"""Configuration module for Spanish Voice Tutor.

Loads environment variables from tutor/.env with sensible defaults.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

# Find .env in tutor/ or current directory
_TUTOR_ROOT = Path(__file__).resolve().parent.parent
_ENV_PATH = _TUTOR_ROOT / ".env"
if _ENV_PATH.exists():
    load_dotenv(_ENV_PATH)
else:
    load_dotenv()


@dataclass
class LiveKitConfig:
    url: str = field(default_factory=lambda: os.getenv("LIVEKIT_URL", ""))
    api_key: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_KEY", ""))
    api_secret: str = field(default_factory=lambda: os.getenv("LIVEKIT_API_SECRET", ""))


@dataclass
class STTConfig:
    model: str = field(default_factory=lambda: os.getenv("STT_MODEL", "flux-general-multi"))
    language_hint: list[str] = field(
        default_factory=lambda: [os.getenv("STT_LANGUAGE_HINT", "es")]
    )
    eot_threshold: float = field(
        default_factory=lambda: float(os.getenv("STT_EOT_THRESHOLD", "0.9"))
    )
    eot_timeout_ms: int = field(
        default_factory=lambda: int(os.getenv("STT_EOT_TIMEOUT_MS", "15000"))
    )
    endpointing_min_delay: float = field(
        default_factory=lambda: float(os.getenv("STT_ENDPOINTING_MIN_DELAY", "0.5"))
    )
    endpointing_max_delay: float = field(
        default_factory=lambda: float(os.getenv("STT_ENDPOINTING_MAX_DELAY", "10.0"))
    )


@dataclass
class LLMConfig:
    model: str = field(
        default_factory=lambda: os.getenv("LLM_MODEL", "gemini-3.5-flash-lite")
    )
    thinking_level: str = field(
        default_factory=lambda: os.getenv("LLM_THINKING_LEVEL", "minimal")
    )


@dataclass
class TTSConfig:
    model: str = field(
        default_factory=lambda: os.getenv("TTS_MODEL", "eleven_flash_v2_5")
    )
    # Default: Sarah (premade voice, available on free plan).
    # Eric (premade): cjVigY5qzO86Huf0OWal
    # Library es-MX voices require paid plan.
    voice_id: str = field(
        default_factory=lambda: os.getenv("TTS_VOICE_ID", "EXAVITQu4vr4xnSDxMaL")
    )
    speed: float = field(
        default_factory=lambda: float(os.getenv("TTS_SPEED", "1.0"))
    )
    language: str = "es"


@dataclass
class TurnManagerConfig:
    hold_cues: list[str] = field(
        default_factory=lambda: [
            s.strip()
            for s in os.getenv(
                "HOLD_CUES",
                "un momento, un momentito, dame un momento, espera un momento, espérame un momento, esperame un momento, déjame pensar, dejame pensar, estoy pensando",
            ).split(",")
            if s.strip()
        ]
    )
    release_cues: list[str] = field(
        default_factory=lambda: [
            s.strip()
            for s in os.getenv(
                "RELEASE_CUES",
                "ya, listo, ya terminé, ya termine, ya quedo, ya quedó",
            ).split(",")
            if s.strip()
        ]
    )
    fillers: list[str] = field(
        default_factory=lambda: [
            s.strip()
            for s in os.getenv(
                "FILLERS",
                "eh, este, es..., o sea, pues, mmm, mm, bueno, em, a ver",
            ).split(",")
            if s.strip()
        ]
    )
    max_hold_seconds: float = field(
        default_factory=lambda: float(os.getenv("MAX_HOLD_SECONDS", "60.0"))
    )
    filler_wait_seconds: float = field(
        default_factory=lambda: float(os.getenv("FILLER_WAIT_SECONDS", "2.5"))
    )


@dataclass
class TutorConfig:
    livekit: LiveKitConfig = field(default_factory=LiveKitConfig)
    stt: STTConfig = field(default_factory=STTConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)
    tts: TTSConfig = field(default_factory=TTSConfig)
    turn_manager: TurnManagerConfig = field(default_factory=TurnManagerConfig)
    lesson_data_dir: Path = field(
        default_factory=lambda: _TUTOR_ROOT / "lesson_data"
    )
    web_port: int = field(
        default_factory=lambda: int(os.getenv("WEB_PORT", "8080"))
    )


# Global default config instance
config = TutorConfig()

__all__ = [
    "TutorConfig",
    "LiveKitConfig",
    "STTConfig",
    "LLMConfig",
    "TTSConfig",
    "TurnManagerConfig",
    "config",
]
