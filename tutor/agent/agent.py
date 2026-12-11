"""LiveKit Agents voice worker for Spanish Voice Tutor (Sub-Task 4).

Connects Deepgram Flux STT (v2), Google Gemini LLM, ElevenLabs Flash TTS,
Silero VAD, and custom TurnManager for pauses, thinking hold, and trailing fillers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Callable, Awaitable

# Ensure tutor package and agent directory are on sys.path
_TUTOR_ROOT = Path(__file__).resolve().parent.parent
_AGENT_DIR = Path(__file__).resolve().parent
if str(_TUTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(_TUTOR_ROOT))
if str(_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(_AGENT_DIR))

try:
    from agent.prompt import PLACEHOLDER_TUTOR_PROMPT
except (ImportError, ModuleNotFoundError):
    from prompt import PLACEHOLDER_TUTOR_PROMPT

try:
    from agent.coach import Coach
except (ImportError, ModuleNotFoundError):
    from coach import Coach

try:
    from agent.turn_manager import TurnManager, TurnDecision, TurnResult
except (ImportError, ModuleNotFoundError):
    from turn_manager import TurnManager, TurnDecision, TurnResult

try:
    from config import config
except (ImportError, ModuleNotFoundError):
    from tutor.config import config

from livekit import rtc
from livekit.agents import (
    AutoSubscribe,
    JobContext,
    WorkerOptions,
    cli,
    AgentSession,
    Agent,
    StopResponse,
    TurnHandlingOptions,
    ConversationItemAddedEvent,
    UserInputTranscribedEvent,
    AgentStateChangedEvent,
    metrics,
    llm,
)
from livekit.plugins import deepgram, google, elevenlabs, silero

logger = logging.getLogger("spanish-tutor.agent")
logger.setLevel(logging.INFO)


def create_stt() -> deepgram.STTv2:
    """Create Deepgram Flux STTv2 instance with configured pause thresholds."""
    return deepgram.STTv2(
        model=config.stt.model,
        language_hint=config.stt.language_hint,
        eot_threshold=config.stt.eot_threshold,
        eot_timeout_ms=config.stt.eot_timeout_ms,
    )


def create_llm() -> google.LLM:
    """Create Google Gemini LLM instance with minimal thinking."""
    return google.LLM(
        model=config.llm.model,
        thinking_config={"thinking_level": config.llm.thinking_level},
    )


def create_tts() -> elevenlabs.TTS:
    """Create ElevenLabs Flash TTS instance with speed control."""
    return elevenlabs.TTS(
        model=config.tts.model,
        voice_id=config.tts.voice_id,
        language=config.tts.language,
        voice_settings=elevenlabs.VoiceSettings(
            stability=0.75,
            similarity_boost=0.75,
            speed=config.tts.speed,
        ),
    )


def create_vad() -> silero.VAD:
    """Load Silero VAD instance."""
    return silero.VAD.load()


def create_turn_handling_options() -> TurnHandlingOptions:
    """Build turn handling options for STT-driven turn detection with VAD interruption."""
    return TurnHandlingOptions(
        turn_detection="stt",
        endpointing={
            "mode": "fixed",
            "min_delay": config.stt.endpointing_min_delay,
            "max_delay": config.stt.endpointing_max_delay,
        },
        preemptive_generation={"enabled": False},
        interruption={"enabled": True, "mode": "vad", "min_words": 0},
    )


class SpanishTutorAgent(Agent):
    """Custom Agent subclass integrating TurnManager for thinking hold & pauses.

    The turn hook never sleeps: a trailing filler or a hold raises StopResponse, and a timer
    (filler wait, maximum hold) or the Hold button replies later with the combined text.
    """

    def __init__(
        self,
        instructions: str,
        turn_manager: TurnManager,
        broadcast_fn: Callable[[str, dict | None], Awaitable[None]] | None = None,
    ) -> None:
        super().__init__(instructions=instructions)
        self.turn_manager = turn_manager
        self.broadcast_fn = broadcast_fn
        self._filler_task: asyncio.Task | None = None
        self._hold_task: asyncio.Task | None = None
        self._ended = False

    async def _broadcast(self, state: str, extra: dict | None = None) -> None:
        if self.broadcast_fn:
            await self.broadcast_fn(state, extra)

    @staticmethod
    def _cancel(task: asyncio.Task | None) -> None:
        if task is not None and not task.done():
            task.cancel()

    def _reply_to(self, text: str) -> None:
        """Start a tutor reply to text that was held back."""
        logger.info("[TurnManager] Replying to held text: '%s'", text)
        self.session.generate_reply(user_input=text)

    def stop_for_summary(self) -> None:
        """The user ended the conversation: drop held text and pending timers, answer nothing more."""
        self._cancel(self._filler_task)
        self._cancel(self._hold_task)
        self.turn_manager.release_hold()
        self._ended = True

    def set_button_hold(self, active: bool) -> bool:
        """Hold button pressed (True) or pressed again (False). Returns the new hold state."""
        self._cancel(self._filler_task)
        if active:
            self.turn_manager.begin_button_hold()
            self._start_hold_timer()
        else:
            self._cancel(self._hold_task)
            text = self.turn_manager.release_hold()
            if text:
                self._reply_to(text)
        return self.turn_manager.is_held

    def _start_hold_timer(self) -> None:
        self._cancel(self._hold_task)
        self._hold_task = asyncio.create_task(self._hold_expiry())

    async def _hold_expiry(self) -> None:
        """End a hold that lasted max_hold_seconds. Reply only if the user said something."""
        await asyncio.sleep(self.turn_manager.max_hold_seconds)
        if not self.turn_manager.is_held:
            return
        text = self.turn_manager.release_hold()
        logger.info("[TurnManager] Maximum hold time reached -> hold ended (pending text: %s)", bool(text))
        await self._broadcast("listening", {"reason": "max_hold_reached"})
        if text:
            self._reply_to(text)

    async def _filler_reply(self) -> None:
        """After a trailing filler, wait a little; if the user did not continue, reply."""
        await asyncio.sleep(self.turn_manager.filler_wait_seconds)
        while self.session.user_state == "speaking":
            await asyncio.sleep(0.3)
        if self.turn_manager.is_held:
            return
        text = self.turn_manager.take_pending()
        if text:
            await self._broadcast("thinking", {"prepared_text": text})
            self._reply_to(text)

    async def on_user_turn_completed(
        self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage
    ) -> None:
        """Called when the user has finished speaking and the LLM is about to respond."""
        if self._ended:
            raise StopResponse()
        self._cancel(self._filler_task)
        raw_text = new_message.text_content or ""
        was_held = self.turn_manager.is_held
        result = self.turn_manager.process_turn(raw_text)
        logger.info(
            "[TurnManager] Turn: '%s' | held before: %s | Decision: %s | Reason: %s | Text: '%s'",
            raw_text,
            was_held,
            result.decision.value,
            result.reason,
            result.text,
        )

        if self.turn_manager.is_held:
            if not was_held:
                self._start_hold_timer()
        else:
            self._cancel(self._hold_task)

        if result.decision == TurnDecision.HOLD:
            await self._broadcast("held", {"reason": result.reason, "raw_turn": raw_text})
            raise StopResponse()

        if result.decision == TurnDecision.EXTEND_WAIT:
            logger.info(
                "[TurnManager] Trailing filler: waiting %.1fs for the user to continue",
                self.turn_manager.filler_wait_seconds,
            )
            await self._broadcast("listening", {"reason": result.reason})
            self._filler_task = asyncio.create_task(self._filler_reply())
            raise StopResponse()

        if not result.text:
            # A release cue with nothing waiting: nothing to answer.
            await self._broadcast("listening", {"reason": result.reason})
            raise StopResponse()

        await self._broadcast("thinking", {"prepared_text": result.text})
        new_message.content = [result.text]


async def entrypoint(ctx: JobContext) -> None:  # noqa: C901
    """LiveKit agent worker entrypoint called when a room is assigned."""
    logger.info("Connecting to room: %s", ctx.room.name)
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)

    # Turn Manager instance with config
    turn_manager = TurnManager(
        hold_cues=config.turn_manager.hold_cues,
        release_cues=config.turn_manager.release_cues,
        fillers=config.turn_manager.fillers,
        max_hold_seconds=config.turn_manager.max_hold_seconds,
        filler_wait_seconds=config.turn_manager.filler_wait_seconds,
    )

    # Helper to broadcast tutor state to web UI via data channel
    async def broadcast_state(state_name: str, extra: dict | None = None) -> None:
        if not ctx.room or not ctx.room.isconnected():
            return
        payload = {"state": state_name, "timestamp": time.time()}
        if extra:
            payload.update(extra)
        try:
            data = json.dumps(payload).encode("utf-8")
            await ctx.room.local_participant.publish_data(data, topic="tutor_state", reliable=True)
        except Exception as e:
            logger.debug("Failed to broadcast state '%s': %s", state_name, e)

    agents: list[SpanishTutorAgent] = []  # filled once the agent is created below
    coach = Coach()
    transcript: list[tuple[str, str]] = []  # (role, text) for the end-of-session summary

    async def publish_json(topic: str, payload: dict) -> None:
        if not ctx.room or not ctx.room.isconnected():
            return
        try:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            await ctx.room.local_participant.publish_data(data, topic=topic, reliable=True)
        except Exception as e:
            logger.warning("Failed to publish on '%s': %s", topic, e)

    async def handle_translate(msg_id: str, text: str) -> None:
        english = await coach.translate(text)
        await publish_json("tutor_gloss", {"id": msg_id, "english": english})

    async def handle_end_session() -> None:
        """Stop the tutor and send the end-of-conversation summary."""
        if agents:
            agents[0].stop_for_summary()
        try:
            await session.interrupt()
        except Exception as e:
            logger.debug("interrupt on end failed: %s", e)
        summary = await coach.summarize(list(transcript))
        logger.info("[Coach] Summary ready: %s", "ok" if summary else "failed")
        await publish_json("tutor_summary", {"summary": summary} if summary else {"error": "summary_failed"})

    # Listen to Data Channel messages from web client (Hold button, translate, end session)
    @ctx.room.on("data_received")
    def on_room_data(dp: rtc.DataPacket) -> None:
        try:
            if dp.topic != "tutor_control":
                return
            payload = json.loads(dp.data.decode("utf-8"))
            action = payload.get("action")
            if action == "set_hold" and agents:
                active = bool(payload.get("hold", False))
                held = agents[0].set_button_hold(active)
                logger.info("[DataChannel] Hold button -> %s", "ON" if held else "OFF")
                asyncio.create_task(broadcast_state("held" if held else "listening"))
            elif action == "translate":
                asyncio.create_task(handle_translate(str(payload["id"]), str(payload["text"])))
            elif action == "end_session":
                logger.info("[DataChannel] End session requested")
                asyncio.create_task(handle_end_session())
        except Exception as e:
            logger.warning("[DataChannel] Error parsing data packet: %s", e)

    # Initialize pipeline components
    stt = create_stt()
    llm_instance = create_llm()
    tts = create_tts()
    vad = create_vad()
    turn_handling = create_turn_handling_options()

    session = AgentSession(
        stt=stt,
        vad=vad,
        llm=llm_instance,
        tts=tts,
        turn_handling=turn_handling,
    )

    # Latency and transcript logging
    @session.on("user_input_transcribed")
    def on_user_transcribed(ev: UserInputTranscribedEvent) -> None:
        if ev.is_final and ev.transcript.strip():
            logger.info("[User Final Transcript]: %s", ev.transcript)
            transcript.append(("user", ev.transcript.strip()))
        elif not ev.is_final and ev.transcript.strip():
            logger.debug("[User Interim Transcript]: %s", ev.transcript)

    @session.on("agent_state_changed")
    def on_agent_state(ev: AgentStateChangedEvent) -> None:
        state = ev.new_state
        if turn_manager.is_held and state == "listening":
            state = "held"
        asyncio.create_task(broadcast_state(state))

    @session.on("conversation_item_added")
    def on_conversation_item(ev: ConversationItemAddedEvent) -> None:
        item = ev.item
        role = getattr(item, "role", "unknown")
        text = getattr(item, "text_content", "") or ""
        m = getattr(item, "metrics", {}) or {}

        if role == "assistant":
            logger.info("[Tutor Reply]: %s", text)
            if text.strip():
                transcript.append(("tutor", text.strip()))
            # Per-turn latency reporting
            e2e = m.get("e2e_latency")
            ttft = m.get("llm_node_ttft")
            ttfb = m.get("tts_node_ttfb")
            tps = m.get("llm_node_tps")

            latency_parts = []
            if ttft is not None:
                latency_parts.append(f"LLM TTFT: {ttft*1000:.1f}ms")
            if ttfb is not None:
                latency_parts.append(f"TTS TTFB: {ttfb*1000:.1f}ms")
            if e2e is not None:
                latency_parts.append(f"End-to-End Latency: {e2e*1000:.1f}ms")
            if tps is not None:
                latency_parts.append(f"LLM Speed: {tps:.1f} tps")

            if latency_parts:
                logger.info("[Turn Metrics] %s", " | ".join(latency_parts))
        elif role == "user":
            tx_delay = m.get("transcription_delay")
            eot_delay = m.get("end_of_turn_delay")
            if tx_delay is not None or eot_delay is not None:
                logger.info(
                    "[User Turn Timing] EOT delay: %.1fms, Tx delay: %.1fms",
                    (eot_delay or 0) * 1000,
                    (tx_delay or 0) * 1000,
                )

    # Standard metrics logger hook
    @session.on("metrics_collected")
    def on_metrics(ev: Any) -> None:
        if hasattr(ev, "metrics"):
            metrics.log_metrics(ev.metrics, logger=logger)

    # Tutor agent definition with SpanishTutorAgent subclass
    agent = SpanishTutorAgent(
        instructions=PLACEHOLDER_TUTOR_PROMPT,
        turn_manager=turn_manager,
        broadcast_fn=broadcast_state,
    )
    agents.append(agent)

    logger.info("Starting AgentSession with SpanishTutorAgent...")
    await session.start(agent=agent, room=ctx.room)

    # Wait for participant or greet
    participant = await ctx.wait_for_participant()
    logger.info("Participant joined: %s (identity: %s)", participant.name, participant.identity)

    # Initial friendly Spanish greeting
    await session.say("¡Hola! Soy tu tutor de español. ¿De qué te gustaría platicar hoy?", allow_interruptions=True)


def run_agent() -> None:
    """CLI runner for the agent worker."""
    cli.run_app(
        WorkerOptions(
            entrypoint_fnc=entrypoint,
            agent_name="spanish-tutor",
        )
    )


if __name__ == "__main__":
    run_agent()
