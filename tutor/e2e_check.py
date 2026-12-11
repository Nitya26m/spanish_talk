"""Headless end-to-end check: play a recorded WAV into a room and time the tutor's reply.

Usage: .venv/bin/python e2e_check.py ../spike/audio16/5spanish.wav
Needs the agent worker running (agent/agent.py dev). WAV must be 16 kHz mono 16-bit.
Prints transcripts, tutor reply counts (during playback vs after), and timings.
Does not print any credentials.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import uuid
import wave
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT))

from config import config  # noqa: E402
from livekit import api, rtc  # noqa: E402

SR, FRAME_MS = 16000, 10


async def main(wav_path: str, button_hold: bool = False, coach: bool = False) -> int:
    with wave.open(wav_path, "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (SR, 1, 2), "need 16 kHz mono 16-bit WAV"
        pcm = w.readframes(w.getnframes())

    room_name = f"e2e-{uuid.uuid4().hex[:6]}"
    token = (
        api.AccessToken(config.livekit.api_key, config.livekit.api_secret)
        .with_identity("e2e_learner")
        .with_grants(api.VideoGrants(room_join=True, room=room_name))
        .with_room_config(api.RoomConfiguration(agents=[api.RoomAgentDispatch(agent_name="spanish-tutor")]))
        .to_jwt()
    )

    t0 = time.monotonic()
    agent_audio_times: list[float] = []
    texts: list[tuple[float, str, str]] = []
    state = {"last_agent_frame": 0.0, "speech_end": None, "clip_start": 0.0}

    room = rtc.Room()

    async def read_stream(reader: rtc.TextStreamReader, identity: str) -> None:
        text = await reader.read_all()
        texts.append((time.monotonic() - t0, identity, text))

    def on_text(reader: rtc.TextStreamReader, identity: str) -> None:
        asyncio.ensure_future(read_stream(reader, identity))

    room.register_text_stream_handler("lk.transcription", on_text)

    async def consume_audio(track: rtc.Track) -> None:
        async for ev in rtc.AudioStream(track):
            now = time.monotonic()
            data = ev.frame.data
            if max(data, default=0) > 200 or min(data, default=0) < -200:
                state["last_agent_frame"] = now
                agent_audio_times.append(now)

    @room.on("track_subscribed")
    def _on_track(track: rtc.Track, pub, participant) -> None:
        if track.kind == rtc.TrackKind.KIND_AUDIO:
            asyncio.ensure_future(consume_audio(track))

    got: dict[str, tuple[float, dict]] = {}

    @room.on("data_received")
    def _on_data(dp: rtc.DataPacket) -> None:
        if dp.topic in ("tutor_gloss", "tutor_summary"):
            got[dp.topic] = (time.monotonic(), json.loads(dp.data.decode("utf-8")))

    await room.connect(config.livekit.url, token)
    print(f"connected room={room.name}")

    source = rtc.AudioSource(SR, 1)
    track = rtc.LocalAudioTrack.create_audio_track("mic", source)
    await room.local_participant.publish_track(track, rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))

    # Wait for the tutor greeting: first agent audio, then 2.5 s of agent silence
    print("waiting for tutor greeting...")
    while not agent_audio_times and time.monotonic() - t0 < 40:
        await asyncio.sleep(0.1)
    if not agent_audio_times:
        print("FAIL: no agent audio within 40 s (agent not dispatched, or TTS failed)")
        await room.disconnect()
        return 1
    print(f"greeting first audio at +{agent_audio_times[0]-t0:.2f}s after connect")
    while time.monotonic() - state["last_agent_frame"] < 2.5:
        await asyncio.sleep(0.1)
    greeting_frames = len(agent_audio_times)

    async def send_hold(active: bool) -> None:
        payload = json.dumps({"action": "set_hold", "hold": active}).encode()
        await room.local_participant.publish_data(payload, reliable=True, topic="tutor_control")

    # Play the clip in real time, then 14 s of silence so the tutor can answer
    if button_hold:
        await send_hold(True)
        print("Hold button ON (sent as tutor_control, like the browser button)")
        await asyncio.sleep(1.0)
    chunk = SR * FRAME_MS // 1000
    print("playing clip...")
    t_play = time.monotonic()
    state["clip_start"] = t_play
    silence = b"\x00\x00" * chunk
    total = len(pcm) // 2
    i = 0
    nxt = time.monotonic()
    while i < total:
        buf = pcm[i * 2 : (i + chunk) * 2]
        if len(buf) < chunk * 2:
            buf = buf + b"\x00\x00" * (chunk - len(buf) // 2)
        await source.capture_frame(rtc.AudioFrame(buf, SR, 1, chunk))
        i += chunk
        nxt += FRAME_MS / 1000
        await asyncio.sleep(max(0, nxt - time.monotonic()))
    speech_end = time.monotonic()
    state["speech_end"] = speech_end
    print(f"clip finished ({speech_end - t_play:.1f}s), sending silence...")

    # Check if agent spoke DURING clip playback (between greeting end and speech_end)
    during_clip_audio = [t for t in agent_audio_times[greeting_frames:] if state["clip_start"] < t <= speech_end]

    if button_hold:
        # Stay silent for 8 s: the tutor must not reply while the button is on.
        for _ in range(800):
            await source.capture_frame(rtc.AudioFrame(silence, SR, 1, chunk))
            await asyncio.sleep(FRAME_MS / 1000)
        held_audio = [t for t in agent_audio_times[greeting_frames:] if t > speech_end]
        print(f"tutor audio frames while the button was on (after the clip): {len(held_audio)}")
        await send_hold(False)
        print("Hold button OFF")
        speech_end = time.monotonic()

    deadline = speech_end + 15
    reply_first = None
    while time.monotonic() < deadline:
        await source.capture_frame(rtc.AudioFrame(silence, SR, 1, chunk))
        await asyncio.sleep(FRAME_MS / 1000)
        after_clip_audio = [t for t in agent_audio_times[greeting_frames:] if t > speech_end]
        if after_clip_audio and reply_first is None:
            reply_first = after_clip_audio[0]
        if reply_first and time.monotonic() - state["last_agent_frame"] > 2.5:
            break

    await asyncio.sleep(1.0)
    print("--- transcripts (time since start, speaker, text) ---")
    for t, ident, text in texts:
        print(f"+{t:6.2f}s {ident}: {text}")
    print("--- result ---")
    replies = [t for t in texts if t[1].startswith("agent")]
    print(f"Tutor messages (greeting included): {len(replies)}")
    print(f"Audio during playback (premature cutoffs): {len(during_clip_audio)} frames")
    if reply_first is None:
        print("FAIL: no tutor reply audio after the clip")
        rc = 1
    else:
        print(f"end of speech -> first tutor audio: {reply_first - speech_end:.2f}s")
        if len(during_clip_audio) > 0:
            print("WARNING: Agent spoke during playback before end of speech!")
        elif len(replies) != 2:
            print(f"CHECK: expected the greeting plus exactly one reply, saw {len(replies)} tutor messages")
        else:
            print("OK: the tutor waited until the clip ended and replied once.")
        rc = 0
    if coach:
        rc = max(rc, await check_coach(room, replies, got))
    await room.disconnect()
    return rc


async def check_coach(room: rtc.Room, replies: list, got: dict) -> int:
    """Send translate and end_session like the page does, and report what the agent publishes."""

    async def send(obj: dict) -> None:
        await room.local_participant.publish_data(
            json.dumps(obj).encode(), reliable=True, topic="tutor_control"
        )

    print("--- coach check ---")
    rc = 0
    if replies:
        t_sent = time.monotonic()
        await send({"action": "translate", "id": "g1", "text": replies[-1][2]})
        for _ in range(150):
            if "tutor_gloss" in got:
                break
            await asyncio.sleep(0.1)
        if "tutor_gloss" in got:
            print(f"tutor_gloss after {got['tutor_gloss'][0] - t_sent:.2f}s: {got['tutor_gloss'][1]}")
        else:
            print("FAIL: no tutor_gloss within 15 s")
            rc = 1
    t_sent = time.monotonic()
    await send({"action": "end_session"})
    for _ in range(300):
        if "tutor_summary" in got:
            break
        await asyncio.sleep(0.1)
    if "tutor_summary" in got:
        print(f"tutor_summary after {got['tutor_summary'][0] - t_sent:.2f}s:")
        print(json.dumps(got["tutor_summary"][1], indent=2, ensure_ascii=False))
    else:
        print("FAIL: no tutor_summary within 30 s")
        rc = 1
    return rc


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    sys.exit(
        asyncio.run(
            main(args[0], button_hold="--hold-button" in sys.argv, coach="--coach" in sys.argv)
        )
    )
