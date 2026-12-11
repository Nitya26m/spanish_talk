# Spanish Voice Tutor

A hands-free voice chat tutor for practising conversational Mexican Spanish. You speak, it transcribes you live, and a tutor answers out loud in simple Spanish. It waits while you think, and when you finish it gives you corrections and grammar tips.

![A friendly robot tutor and a learner practising Spanish together](tutor/spanish_tutor.png)

Built as a personal project for one learner. It runs on your own machine.

## What it does

- **Live conversation.** Speak into the microphone. The tutor replies by voice, and both sides appear as captions. Your words show up while you are still speaking.
- **Room to think.** Pauses are tolerated. Say "un momento" on its own, or press the **I need a moment to think** button, and the tutor holds until you are ready. It also waits when you trail off with a filler such as "eh" or "o sea".
- **Interrupting.** Start speaking while the tutor talks and it stops.
- **English on tap.** Each tutor line has a **Show English** control. The translation stays hidden until you tap it.
- **End-of-conversation summary.** Press **End and get summary**. The page shows an overview, corrections (what you said, a better version, why), grammar tips, and what went well. Nothing is corrected while you are talking.

## How it works

```mermaid
flowchart LR
    B[Browser: mic, speaker, captions] <-->|WebRTC audio + data messages| L[LiveKit Cloud]
    L <--> A[Agent worker, Python]
    A -->|speech| S[Deepgram Flux: STT]
    A -->|text| G[Gemini: tutor reply]
    A -->|text| E[ElevenLabs Flash: TTS]
    A -->|translation + summary| C[Gemini: coach]
```

| Part | Choice |
|---|---|
| Real-time framework | LiveKit Agents (Python) on LiveKit Cloud |
| Speech to text | Deepgram Flux `flux-general-multi` |
| Tutor model | Google Gemini, default `gemini-3.5-flash-lite` |
| Text to speech | ElevenLabs Flash `eleven_flash_v2_5`, premade voice Sarah, speed 0.7 |
| Turn control | Rules in [`tutor/agent/turn_manager.py`](tutor/agent/turn_manager.py) |
| Coach (translations, summary) | Gemini, off the speech path |
| Web page | One static page plus a small token server (aiohttp) |

The design replaces the single speech-to-speech API in [`tech_spec.md`](tech_spec.md) with a streaming pipeline, so each stage can be chosen and tuned separately. The reasoning and the measurements are in [`spanish-tutor-plan.md`](spanish-tutor-plan.md) and [`spike/FINDINGS.md`](spike/FINDINGS.md).

Measured end-to-end latency, from the end of your speech to the first tutor audio, was 2.4 to 3.1 seconds when run from a laptop.

## Requirements

- Python 3.13 (developed on 3.13.15)
- A microphone and **headphones**. Without headphones the tutor hears itself.
- A browser that allows the microphone on `localhost` (Chrome, Safari or Firefox)
- Accounts and API keys for:
  - [LiveKit Cloud](https://livekit.io) (a free project works)
  - [Deepgram](https://deepgram.com)
  - [Google AI Studio](https://aistudio.google.com) (Gemini)
  - [ElevenLabs](https://elevenlabs.io) (the free tier works with the premade voices; Mexican library voices need a paid plan)

## Setup

```bash
git clone https://github.com/Nitya26m/personalproj.git
cd personalproj/tutor
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Open `tutor/.env` and fill in the six keys: `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY` and `ELEVEN_API_KEY`. The other settings have working defaults. `.env` is ignored by git, so your keys are never committed.

`tutor/lesson_data` is a symlink to `../lesson_data`. If the clone does not create it, run `ln -s ../lesson_data lesson_data` inside `tutor/`.

## Run

Use two terminals, both in `tutor/`:

```bash
.venv/bin/python agent/agent.py dev     # terminal 1: the tutor
.venv/bin/python web/server.py          # terminal 2: the web page
```

Open <http://localhost:8080>, put on headphones, press **Start Chat**, allow the microphone, and speak Spanish.

Run only one agent worker at a time. A stale worker with the same name can take your session.

To stop everything: `pkill -f "agent/agent.py"; pkill -f "web/server.py"`.

## Settings

All settings live in `tutor/.env`. The ones you are most likely to change:

| Setting | Default | Meaning |
|---|---|---|
| `TTS_SPEED` | `0.7` | Tutor speaking speed. ElevenLabs rejects values below 0.7. |
| `TTS_VOICE_ID` | Sarah | ElevenLabs voice |
| `LLM_MODEL` | `gemini-3.5-flash-lite` | Tutor and coach model |
| `STT_EOT_THRESHOLD`, `STT_EOT_TIMEOUT_MS` | `0.9`, `15000` | How long a pause the transcriber tolerates before ending your turn |
| `MAX_HOLD_SECONDS` | `60` | How long the hold button waits before giving up |
| `FILLER_WAIT_SECONDS` | `2.5` | How long the tutor waits after a trailing "eh" |
| `WEB_PORT` | `8080` | Port for the web page |

The full list, with the hold phrases, is in [`tutor/.env.example`](tutor/.env.example).

## Checks without a microphone

```bash
cd tutor
.venv/bin/python test_turn_manager.py                       # 26 unit tests for the turn rules
.venv/bin/python test_coach.py                              # live Gemini check of translations and the summary
.venv/bin/python e2e_check.py ../spike/audio16/4spanish.wav --coach   # needs the agent running and the spike audio
```

The spike audio is not in the repository. The first two checks do not need it. See [`tutor/README.md`](tutor/README.md) for what each check covers.

## Project layout

```
.
├── tutor/                 The app
│   ├── agent/             LiveKit worker: pipeline, turn manager, coach, prompt
│   ├── web/               Web page and token server
│   ├── config/            Settings read from .env
│   ├── spanish_tutor.png  Picture shown on the page
│   └── README.md          Developer notes: hold behaviour, message topics, checks
├── lesson_data/           Class lessons 1-11 as JSON, plus the scripts that built them
├── spike/                 Early experiments and measured results (FINDINGS.md)
├── spanish-tutor-plan.md  Plan, decisions and status of each sub-task
└── tech_spec.md           The original idea this project started from
```

## Status

Built and checked headlessly:

- Voice loop and turn manager, including the hold button and spoken holds
- Web page with live captions, state indicator and controls
- English lines and the end-of-conversation summary

Not done yet:

- **Lesson grounding (Sub-Task 5).** The tutor still uses a placeholder prompt. It does not yet stay within your class lessons, and it sometimes says "ustedes" to a single learner or repeats a mistake instead of recasting it. The lesson data it will use is already extracted.
- **Saved history and session limits (Sub-Task 8).** Conversations are kept in memory only, and there is no maximum session length. Closing the tab without pressing End gives no summary.

Details, measurements and open items are in [`spanish-tutor-plan.md`](spanish-tutor-plan.md).

## What is not in the repository

Kept out on purpose, and listed in `.gitignore`:

- `.env` files with your API keys
- `spanish class reference/` and `lesson_data/raw/`, the class PDFs and text, which are not mine to republish
- Virtual environments and the recorded spike audio

If you move to a new machine, copy your API keys and the class material across yourself.

## Security note

The token endpoint (`/api/token`) hands out LiveKit tokens to anyone who can reach the server, and the server listens on all network interfaces. That is fine on a home network. Do not put it on the open internet without adding access control, because anyone could then run sessions on your API keys.
