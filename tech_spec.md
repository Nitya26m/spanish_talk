# Technical Specification: Personal Spanish Talker (MVP)

## 1. System Overview & Goals
* **Product Goal:** A low-latency, bidirectional voice practice web application that lets a beginner (CEFR A1–A2) hold spoken Spanish conversations with an adaptive AI tutor.
* **Core Experience:** Sub-second conversational turn-taking, natural barge-in (interruptions), gentle inline error recasting, and post-turn transcript/translation support without breaking spoken immersion.
* **Target Dialect:** Configurable regional Spanish (default: neutral Latin American / Mexican Spanish; optional Castilian or Rioplatense presets).

---

## 2. Recommended Architecture (Speech-to-Speech Realtime)
Use a **Browser-to-Realtime-API** architecture with a lightweight backend token broker so your API keys never touch the client while keeping audio latency under 800 ms.

| Layer | Technology Choice | Responsibility |
| :--- | :--- | :--- |
| **Frontend Client** | React / Next.js + Web Audio API / WebRTC | Captures mic input (16 kHz PCM or WebRTC audio track), plays streaming 24 kHz audio output, renders live session controls and blurred transcripts. |
| **Backend Broker** | Python (FastAPI) or Node.js | Issues short-lived ephemeral session tokens / handles WebRTC SDP exchange, stores session logs, and loads user vocabulary state. |
| **Realtime Voice Engine** | Gemini Live API (`gemini-live` / native audio) or OpenAI Realtime API (`gpt-live`) | Handles streaming speech-to-speech inference, voice activity detection (VAD), barge-in, and simultaneous input/output audio transcription. |
| **Persistence (MVP)** | SQLite or local JSON store | Tracks completed sessions, struggled vocabulary/grammar tags, and target roleplay scenarios. |

---

## 3. Core Functional Requirements

### A. Audio & Session Lifecycle
* **Connection:** Client requests an ephemeral token (WebSocket) or exchanges an SDP offer (WebRTC) via `POST /api/session`.
* **Turn Detection & Barge-In:** Server-side VAD configured with a slightly longer silence threshold (~900–1,100 ms) so beginners have time to pause and think mid-sentence without getting cut off, while still allowing immediate user barge-in when speaking over the tutor.
* **Audio Transcription:** Enable both `input_audio_transcription` and `output_audio_transcription` so text streams alongside audio chunks.

### B. Pedagogical Tutor Behavior (System Prompt Spec)
* **Level & Pacing:** Restrict responses to CEFR A1–A2 vocabulary, present/simple past tenses, and **1–2 short sentences per turn** (~15–25 words max). Instruct the model to speak at ~0.85x–0.9x natural conversational speed.
* **Recasting Over Lecturing:** When the user makes a grammatical or gender/conjugation error, model the corrected phrase naturally in the reply before asking the next question (e.g., *"¡Ah, fuiste al mercado! Qué bien. ¿Qué compraste allí?"*).
* **Language Guardrails:** Stay 90%+ in Spanish. Only switch to brief English if the user explicitly asks (*"How do you say..."* / *"What does that mean?"*) or stalls twice on the same concept.
* **Escape-Hatch Voice Commands:** Recognize and immediately honor spoken triggers:
  * *"Más despacio"* → Repeat previous turn slower and simpler.
  * *"Repite, por favor"* → Repeat last sentence verbatim.
  * *"En inglés, por favor"* → Briefly translate the last turn, then return to Spanish.

### C. Practice Modes
1. **Guided Roleplay:** Pre-seeded scenarios (ordering coffee, checking into a hotel, asking for directions, doctor visit) with a clear 3-step conversational goal.
2. **Free Talk + Daily Prompt:** Open conversation anchored around a single beginner topic (food, weekend plans, family, hobbies).
3. **Vocab Drill Mode:** Tutor weaves 5–8 target words from the user's saved study list into natural questions.

---

## 4. UI / UX Specification (Single-Screen MVP)
* **Primary Stage:** Central audio visualizer orb (Idle / Listening / Thinking / Speaking states) + **Mute**, **Repeat Last**, and **End Session** buttons.
* **Mode & Dialect Selector (Pre-Call):** Dropdowns for **Dialect** (Mexico, Spain, Colombia, Argentina), **Pace** (Slow / Normal), and **Scenario**.
* **Spoiler-Shielded Transcript Drawer:** Live Spanish captions appear below the orb; English translations and grammar tips stay blurred/collapsed until tapped so the user listens first.
* **Post-Session Summary Card:** Automatically generated upon hang-up via a standard text LLM call over the session transcript, outputting:
  * 3–5 new or corrected phrases (`Spanish` → `English` + brief tip).
  * 1 recurring grammar focus area for the next session.

---

## 5. API & Data Contracts

### `POST /api/session`
Creates a configured realtime session and returns connection credentials.
* **Request Body:**
  ```json
  {
    "dialect": "es-MX",
    "pace": "slow",
    "mode": "roleplay",
    "scenario_id": "cafe_order",
    "focus_vocab": ["la cuenta", "sin azúcar", "para llevar"]
  }
  ```
* **Response:** `{ "session_id": "uuid", "ephemeral_token": "...", "expires_at": "..." }`

### `POST /api/session/{id}/summary`
* **Input:** Full turn-by-turn input/output transcript array.
* **Output:** Structured JSON containing `corrections[]`, `vocab_practiced[]`, and `next_session_focus`.

---

## 6. Milestones & Build Plan
1. **Milestone 1 — Headless Audio Loop (Day 1):** Connect microphone and speaker to the Realtime API via a minimal local script or barebones web page; validate Spanish voice selection, latency, and VAD pause tolerance.
2. **Milestone 2 — Tutor Prompt & Scenarios (Day 2):** Implement dynamic system prompt injection for dialect, CEFR level, and roleplay scenarios; tune silence duration for beginner hesitation.
3. **Milestone 3 — Web UI & Transcript Sidecar (Days 3–4):** Build the React interface with live input/output captions, tap-to-reveal translations, and quick-action buttons (*Repeat*, *Slower*).
4. **Milestone 4 — Memory & Post-Session Review (Day 5):** Persist session transcripts to SQLite, generate the post-call correction summary, and feed weak vocabulary into the next `POST /api/session` prompt.

---

## 7. Key Risks & Mitigations
* **Echo / Self-Interruption:** Speaker audio bleeding into the mic triggers false barge-ins; enforce browser echo cancellation (`echoCancellation: true`) and prompt users to wear headphones.
* **Premature Turn Cutoffs:** Default 500 ms VAD endpoints cut off beginners mid-thought; configure VAD silence threshold to ~1,000 ms and provide a push-to-talk toggle fallback.
* **Session Timeouts / Cost Runaway:** Cap MVP sessions at 10–15 minutes with a visible timer and automatic idle disconnect after 30 seconds of silence.