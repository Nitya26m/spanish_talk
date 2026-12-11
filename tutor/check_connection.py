"""Automated smoke test and connection check for Spanish Voice Tutor (Sub-Task 3).

Verifies configuration, component initialization, token minting, and LiveKit Cloud room connection.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

_TUTOR_ROOT = Path(__file__).resolve().parent
if str(_TUTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(_TUTOR_ROOT))

from config import config
from agent.prompt import PLACEHOLDER_TUTOR_PROMPT
from livekit import api, rtc
from livekit.plugins import deepgram, google, elevenlabs, silero

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("check_connection")


async def run_smoke_test() -> bool:
    logger.info("=== STEP 1: Verify Configuration ===")
    assert config.livekit.url, "LIVEKIT_URL is required"
    assert config.livekit.api_key, "LIVEKIT_API_KEY is required"
    assert config.livekit.api_secret, "LIVEKIT_API_SECRET is required"
    assert config.stt.model == "flux-general-multi", f"Unexpected STT model: {config.stt.model}"
    assert config.llm.model == "gemini-3.5-flash-lite", f"Unexpected LLM model: {config.llm.model}"
    assert config.tts.model == "eleven_flash_v2_5", f"Unexpected TTS model: {config.tts.model}"
    logger.info("Configuration loaded and verified.")

    logger.info("=== STEP 2: Instantiate Pipeline Components ===")
    stt = deepgram.STTv2(
        model=config.stt.model,
        language_hint=config.stt.language_hint,
        eot_threshold=config.stt.eot_threshold,
        eot_timeout_ms=config.stt.eot_timeout_ms,
    )
    llm = google.LLM(
        model=config.llm.model,
        thinking_config={"thinking_level": config.llm.thinking_level},
    )
    tts = elevenlabs.TTS(
        model=config.tts.model,
        voice_id=config.tts.voice_id,
        language=config.tts.language,
        voice_settings=elevenlabs.VoiceSettings(
            stability=0.75,
            similarity_boost=0.75,
            speed=config.tts.speed,
        ),
    )
    vad = silero.VAD.load()
    logger.info("STTv2, LLM, TTS, VAD initialized successfully.")

    logger.info("=== STEP 3: Mint Access Token ===")
    test_room = "spanish-tutor-smoke-test"
    token = (
        api.AccessToken(config.livekit.api_key, config.livekit.api_secret)
        .with_identity("test_smoke_participant")
        .with_name("SmokeTestRunner")
        .with_grants(api.VideoGrants(room_join=True, room=test_room))
        .to_jwt()
    )
    assert token and len(token) > 50, "Token generation failed"
    logger.info("LiveKit access token minted successfully.")

    logger.info("=== STEP 4: Connect to LiveKit Room ===")
    room = rtc.Room()
    await room.connect(config.livekit.url, token)
    logger.info("Connected to room '%s' as participant '%s'", room.name, room.local_participant.identity)

    # Clean disconnect
    await room.disconnect()
    logger.info("Disconnected cleanly from room.")

    logger.info("=== ALL SMOKE CHECKS PASSED ===")
    return True


if __name__ == "__main__":
    success = asyncio.run(run_smoke_test())
    sys.exit(0 if success else 1)
