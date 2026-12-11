# Spanish Voice Tutor (Mexican Spanish) - Sub-Task 4 Turn Manager

Low-latency real-time voice loop for Mexican Spanish conversation practice using LiveKit Agents, Deepgram Flux STT, Google Gemini LLM, ElevenLabs Flash TTS, Silero VAD, and custom TurnManager for pauses and thinking hold.

## Architecture & Providers

| Stage | Component | Configuration |
| :--- | :--- | :--- |
| **STT** | Deepgram Flux (`flux-general-multi`) | `language_hint=["es"]`, `eot_threshold=0.9`, `eot_timeout_ms=15000` |
| **Turn Manager** | Custom `TurnManager` | Spoken cues ("un momento"), standalone release ("ya"/"listo"), trailing-filler extension (2.5s), Hold button |
| **LLM** | Google Gemini (`gemini-3.5-flash-lite`) | `thinking_level="minimal"` |
| **TTS** | ElevenLabs Flash (`eleven_flash_v2_5`) | `voice_id="EXAVITQu4vr4xnSDxMaL"` (Sarah, premade), `speed=0.7` (set by `TTS_SPEED`) |
| **VAD** | Silero VAD | `silero.VAD.load()` with barge-in interruption enabled |
| **Transport** | LiveKit WebRTC | Echo cancellation, noise suppression, auto gain control, data channels |

> **Accent Note:** The default TTS voice is a premade ElevenLabs voice (Sarah) available on the free tier. ElevenLabs library Mexican (es-MX) voices require a paid plan (Creator tier). Once upgraded, Mexican voice IDs (such as Angelica `twZzvyYIl5ntDHC1Vatv` or Julian `JgmJ33RuT4tPQOENamHR`) can be set via `TTS_VOICE_ID` in `.env`.

---

## File Layout

```
tutor/
├── .env.example          # Template for required environment variables
├── .env                  # Local API keys (never commit)
├── config/               # Central configuration module (typed dataclasses)
│   └── __init__.py
├── agent/                # LiveKit Agents worker
│   ├── __init__.py
│   ├── __main__.py
│   ├── agent.py          # Worker entrypoint, pipeline orchestration, latency metrics
│   ├── turn_manager.py   # Pure text rules & TurnManager state machine (Sub-Task 4)
│   ├── coach.py          # English translation and end-of-session summary (Sub-Task 7)
│   └── prompt.py         # Sub-Task 3 placeholder Spanish tutor prompt
├── web/                  # Minimal WebRTC browser client & token endpoint
│   ├── __init__.py
│   ├── __main__.py
│   ├── server.py         # aiohttp server & LiveKit JWT token minting
│   └── index.html        # Single-page client: Hold button, live captions, English lines, end summary
├── test_turn_manager.py  # Unit tests for text rules and state machine
├── test_coach.py         # Live check of the coach against Gemini
├── lesson_data -> ../lesson_data  # Symlink pointer to extracted lesson curriculum
├── e2e_check.py          # Headless playback check (timed replies & cutoff verification)
├── check_connection.py   # Automated smoke test
└── requirements.txt      # Pinned dependencies
```

---

## How Thinking Hold & Turn Management Works

The rules are in [`agent/turn_manager.py`](agent/turn_manager.py) (plain functions, unit tested) and are applied by `SpanishTutorAgent.on_user_turn_completed` in [`agent/agent.py`](agent/agent.py). Flux still decides when a turn ends; the turn manager decides whether the tutor answers it.

1. **Spoken hold ("un momento").** If the *whole* turn is a hold cue (*"un momento"*, *"un momentito"*, *"dame un momento"*, *"espera un momento"*, *"déjame pensar"*, *"estoy pensando"*, with or without "por favor" or "eh"), the tutor stays silent. A longer sentence that merely contains the words, such as *"Estoy pensando en mi familia"*, is an ordinary turn and is answered.
2. **Ending a spoken hold.** The next real sentence ends the hold, and the tutor answers once to what you said. A standalone *"ya"*, *"listo"* or *"ya terminé"* also ends it. The same words inside a sentence (*"ya tengo hambre"*) do nothing special.
3. **Hold button ("Estoy pensando").** Switches the hold on until you press it again. Everything you say meanwhile is collected, nothing is answered, and pressing the button again answers once to all of it. Saying *"listo"* also ends it.
4. **Maximum hold.** After `MAX_HOLD_SECONDS` (60 s) of hold, the tutor leaves the hold. It answers only if you had said something; otherwise it stays quiet and the page goes back to listening.
5. **Trailing filler.** If your turn ends in a filler (*"eh"*, *"este"*, *"o sea"*, *"pues"*, *"mmm"*, *"bueno"*, *"a ver"*) or an ellipsis, the tutor waits `FILLER_WAIT_SECONDS` (2.5 s) for you to continue. If you do, both parts are answered together; if not, it answers the first part. Words are never removed from what you said.
6. **Barge-in.** Speaking while the tutor talks interrupts it (Silero VAD, unchanged from Sub-Task 3).

Page states: `listening`, `held` (waiting for you), `thinking`, `speaking`.

---

## Coach: English Lines and End Summary

[`agent/coach.py`](agent/coach.py) makes two Gemini calls, both outside the speech path. It uses the same model as the tutor (`LLM_MODEL`).

- **English line.** Each tutor line in the page asks for a translation (`tutor_control` `{"action":"translate","id","text"}`). The agent answers on topic `tutor_gloss` (`{"id","english"}`). The line stays hidden until you tap "Show English".
- **End summary.** "End and get summary" sends `{"action":"end_session"}`. The agent stops the tutor, drops any held text, and sends one Gemini call over the whole conversation (thinking level `high`). The result arrives on topic `tutor_summary` as `{"summary": {overview, corrections[{you_said, better, why}], grammar_tips[], went_well[]}}`, or `{"error": "summary_failed"}`. The page waits up to 30 s, shows it, then disconnects.
- **Limits.** The summary reads the speech-to-text text, so it cannot judge pronunciation, and a transcription error can look like a mistake. The prompt tells the model to report only clear language errors. Closing the browser tab without pressing the button gives no summary. Turns are kept in memory only.

Live checks without a microphone: `.venv/bin/python test_coach.py` (calls Gemini with sample conversations) and `e2e_check.py ... --coach`.

---

## Configuration Settings

Configured in `tutor/.env` (see `tutor/.env.example`):
- `HOLD_CUES`: Comma-separated list of phrases that trigger thinking hold.
- `RELEASE_CUES`: Comma-separated list of standalone phrases that release thinking hold.
- `FILLERS`: Comma-separated list of trailing filler words.
- `MAX_HOLD_SECONDS`: Maximum seconds to stay on hold before auto-releasing (default `60.0`).
- `FILLER_WAIT_SECONDS`: Additional wait time when trailing filler is detected (default `2.5`).

---

## Setup & Installation

```bash
cd tutor
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # Fill in API keys (or copy from spike/.env)
```

Required API keys in `.env`:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`
- `DEEPGRAM_API_KEY`
- `GOOGLE_API_KEY`
- `ELEVEN_API_KEY`

---

## Running the Application

### 1. Start the LiveKit Agent Worker (Terminal 1)
```bash
cd tutor
.venv/bin/python agent/agent.py dev
```
You should see: `INFO livekit.agents - registered worker {"agent_name": "spanish-tutor", ...}`.

### 2. Start the Web Client & Token Server (Terminal 2)
```bash
cd tutor
.venv/bin/python web/server.py
```
Server starts on `http://localhost:8080`.

### 3. Open in Browser & Practice
1. Open [http://localhost:8080](http://localhost:8080) in Chrome/Safari/Firefox.
2. 🎧 **Wear headphones** to avoid acoustic echo and microphone feedback.
3. Click **"Start Chat"** and allow microphone access.
4. Speak in Spanish — you will hear the tutor respond in real time with live transcripts displayed on screen.
5. Tap **"Show English"** under a tutor line to see its translation.
6. Click **"End and get summary"** when you are done. The page shows corrections, grammar tips and what went well, then disconnects.

---

## Latency Metrics & Console Logs

During voice sessions, per-turn latency is logged to the agent console:
- **LLM TTFT:** Time to first LLM token (measured at `llm_node`)
- **TTS TTFB:** Time to first synthesized audio frame (measured at `tts_node`)
- **End-to-End Latency:** Time from user speech completion to agent audio playback
- **User Turn Timing:** EOT (end-of-turn) delay and STT transcription delay

---

## Headless End-to-End Check

With the agent running, play a recorded 16 kHz mono WAV into a room and see the tutor's reply and timings (no microphone needed):
```bash
cd tutor
.venv/bin/python -W ignore e2e_check.py ../spike/audio16/1spanish.wav
.venv/bin/python -W ignore e2e_check.py ../spike/audio16/3spanish.wav --hold-button   # presses the Hold button first, releases it 8 s after the clip
.venv/bin/python -W ignore e2e_check.py ../spike/audio16/4spanish.wav --coach         # then asks for a translation and the end summary
```
The agent console prints the real per-turn latency and every `[TurnManager]` decision. The script's own "end of speech" figure is measured from the end of the file, so it understates the delay. Only one agent worker must be running, or an old one may take the job.

---

## Automated Smoke & Unit Checks

### 1. Run Unit Tests (Pure text rules and state machine)
```bash
cd tutor
.venv/bin/python -m unittest test_turn_manager.py
```

### 2. Smoke Test (Component instantiation and LiveKit connectivity)
```bash
cd tutor
.venv/bin/python check_connection.py
```

---

## Notes for Subsequent Sub-Tasks

- **Sub-Task 4 (Turn Manager & Hold):** done; see "How Thinking Hold & Turn Management Works" above.
- **Sub-Task 5 (Lesson Prompt Grounding):** The tutor system prompt is located in [`tutor/agent/prompt.py`](agent/prompt.py) and can be swapped with the cumulative lesson scope builder from `lesson_data/build_scope.py`.
- **Sub-Task 6 (Web UI & Controls):** built; the browser UI is in [`tutor/web/index.html`](web/index.html). It has no lesson selector or speed control by the user's choice; speed is fixed by `TTS_SPEED`.
- **Sub-Task 7 (Async Coach):** built and checked headlessly; see "Coach: English Lines and End Summary" above.
