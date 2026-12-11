# Spanish Voice Tutor (Mexican Spanish) - Architecture and Build Plan

## Top-Level Overview

**Goal:** A low-latency, hands-free voice chat tutor for spoken Mexican Spanish (es-MX). It is grounded in the user's class lessons 1-11, gives a live transcript, and lets the user pause to think without being cut off.

> **Update (Sub-Task 2):** Flux Spanish needs the multilingual model `flux-general-multi`. TTS stays ElevenLabs Flash (`eleven_flash_v2_5`) as the user chose; `eleven_v4_turbo` is only an optional comparison in the spike (it has no speed setting). See the Sub-Task 2 notes and [`spike/FINDINGS.md`](spike/FINDINGS.md).

**Approach:** This plan revises [`tech_spec.md`](tech_spec.md). It replaces the single speech-to-speech Realtime API with a **streaming pipeline (STT -> LLM -> TTS) on LiveKit Agents**. Each stage sits behind a swappable provider interface.

**Why the change from the original spec:**
- Provider-agnostic: each stage can be swapped independently. A speech-to-speech vendor locks the whole loop to one protocol.
- Owned turn-taking: the "thinking" hold (a button or a spoken cue like "un momento") needs custom turn logic, and a pipeline lets us build it directly.
- Verbatim user text: a chosen STT model returns what the user actually said, which the coach needs to find real errors.
- A speech-to-speech adapter can be added later as an optional comparison, with no rewrite.

**Confirmed decisions (from the user):**
- Turn control: hands-free with a long silence timeout, plus a thinking button or the spoken cue "un momento" that holds the turn open.
- Providers stay swappable behind config, even though defaults are now chosen.
- Lesson grounding through config (no lesson selector in the UI). The MVP is voice chat, live transcript, and the thinking-hold control.
- Implementation base: LiveKit Agents (Python agent, web client).
- **Chosen stack:** STT = Deepgram Flux (multilingual model `flux-general-multi`); LLM = Gemini Flash (fast frontier model); TTS = ElevenLabs Flash (`eleven_flash_v2_5`, supports `speed` for "más despacio"). `eleven_v4_turbo` is a spike comparison only.

**Non-goals for MVP:** summaries and cross-session memory (see optional Sub-Task 8), a mobile app, dialect presets other than es-MX.

**Evidence from the repo:**
- [`tech_spec.md`](tech_spec.md) is the starting design (Realtime API, VAD about 1,000 ms, spoken escape commands, summary card).
- `spanish class reference/` has 11 lesson folders of text-extractable PDFs (class notes, Guias, Ejercicios, answer keys, dialogues).
- The lessons use *ustedes* only (no *vosotros*) and Mexican vocabulary (*chamarra*, *flojera*, *chanclas*).
- The lessons cover present tense, present progressive, ser/estar, gustar-type verbs, adjectives and questions. They do not cover past tenses, reflexives or commands. This conflicts with the spec's "present/simple past" requirement. The tutor should stay in present tense and present progressive unless the user opts in.
- *Verified in Sub-Task 1:* the above holds, with nuance. The "easy future" (ir a + infinitive) is also used, and taught explicitly in L11. A few one-off past, perfect and subjunctive examples appear as fixed phrases only. Details are in [`lesson_data/scope.md`](lesson_data/scope.md).

**Items not verified yet (checked in Sub-Task 2, which now gates the rest):**
1. **Flux Spanish support (highest risk).** Flux is built for conversational turn detection, but it has not been confirmed that it transcribes Spanish (or code-switched beginner Spanish/English). If it does not, the fallback is a Deepgram Nova streaming model with Spanish, with turn logic moved fully into our own turn manager.
2. **Flux turn detection vs. our turn manager.** Flux does its own end-of-turn detection, with configurable thresholds and an early end-of-turn signal. The "un momento" hold and the longer pause tolerance must be built on or around this. Sub-Task 2 confirms which Flux settings are exposed through the LiveKit Deepgram plugin, and whether LiveKit lets us disable or override turn detection.
3. **Exact model IDs, current pricing and rate limits** for Gemini Flash and ElevenLabs Flash (`eleven_flash_v2_5`), and the LiveKit plugin names and versions for all three.
4. **es-MX voice quality.** ElevenLabs Flash must be heard with Mexican-accent voices from the voice library, and whether the LiveKit plugin exposes `speed` must be confirmed.
5. **Pronunciation and Spanish quality of Gemini Flash replies** at A1-A2 level (does it stay within the lesson scope).

---

## Target Architecture (reference)

| Layer | Choice | Responsibility |
| :-- | :-- | :-- |
| Web client | Browser (React or plain JS) + LiveKit client SDK | Mic with echo cancellation, playback, live transcript, Hold button |
| Transport | LiveKit (WebRTC) | Low-latency audio in and out, interruption signalling |
| Agent | LiveKit Agents (Python) | Orchestrates VAD, turn manager, STT, LLM, TTS |
| Turn manager (custom) | Python module in the agent | Long silence timeout, trailing-filler extension, "un momento" cue, Hold button, barge-in |
| STT | Deepgram Flux multilingual `flux-general-multi` with `language_hint=es` (fallback: Deepgram `nova-3`, `language=es`) | Streaming transcription with interim and final text, plus model-side end-of-turn signals |
| Tutor LLM | Gemini Flash (fast tier, streaming; exact model ID to be picked from the Sub-Task 2 shortlist once measured) | Short spoken replies within the selected lesson scope |
| TTS | ElevenLabs Flash `eleven_flash_v2_5` (supports `speed`), Mexican-accent voice | Sentence-chunked streaming speech |
| Coach LLM (async) | Gemini Flash (same or a stronger Gemini tier, to be decided in Sub-Task 2) | Corrections, English glosses and hints, off the spoken path |
| Lesson knowledge | Per-lesson JSON built from the PDFs | Grammar and vocabulary scope for the tutor prompt |
| Persistence | SQLite | Sessions, transcripts, corrections |

---

## Sub-Tasks

### Sub-Task 1: Lesson knowledge extraction
- **Intent:** Turn the class PDFs into structured per-lesson data so the tutor stays within what the user has learned.
- **Expected Outcomes:** One JSON file per lesson (1-11) with `grammar_topics`, `target_structures`, `vocabulary` (Spanish -> English, tagged by theme), `sample_dialogues`, `cumulative` flags. A short reference doc lists the class conventions (ustedes only, Mexican vocabulary, tu and usted usage).
- **Todo List:**
  1. Choose a PDF text-extraction approach and test it on a few PDFs.
  2. Extract raw text per lesson, covering notes, Guias and dialogues. Answer keys are optional.
  3. Use an LLM-assisted pass to structure the text into the JSON schema. Spot-check each lesson by hand.
  4. Define the cumulative-scope rule: selecting lesson N allows lessons 1..N, with lesson N as the focus.
  5. Record gaps (no past tense, reflexives or commands) and a decision on how the tutor treats them.
- **Relevant Context:** `spanish class reference/Lesson */`. Per-lesson topics are in the research summary: L1 phonetics, tener idioms and intro to gustar; L2 articles and gender; L3-4 gustar-like verbs; L5-7 ser and estar; L8 adjectives; L9 regular present verbs and clothing; L10 questions; L11 present progressive.
- **Status:** `[x] done` (with the uncertainties below).
- **Notes for later sub-tasks:**
  - **Layout** (all under `lesson_data/`, which holds copyrighted class text and should not be published or committed): `extract_text.py` (PDF to text), `raw/lesson_NN/*.txt` (answer keys are `*.answerkey.txt`), `lessons/lesson_01.json` ... `lesson_11.json`, `scope.md` (rules and tutor policy), `build_scope.py` (prompt block), `validate.py` (schema check), `.venv/` (PyMuPDF).
  - **Run:** `lesson_data/.venv/bin/python -W ignore lesson_data/build_scope.py N [--compact] [--stats]` (the build script is stdlib only). Extraction used PyMuPDF because `pdftotext` is not installed. All 36 PDFs gave clean text with accents intact. Only Lesson 1 sections 1.1 and 1.2 are images and were not extracted.
  - **JSON schema:** `lesson` (int), `title`, `grammar_topics` (list of strings), `target_structures` (list of strings), `vocabulary` (list of `{es, en, theme}`), `sample_dialogues` (list of `{title, source, turns:[{speaker, es}]}`), `source_files`, `coverage_notes`. There is no per-lesson `cumulative` flag. The cumulative rule is applied by `build_scope.py` (lessons 1..N allowed, N is the focus), so Sub-Task 5 should call it instead of re-implementing the rule.
  - **Prompt-block size** (`--stats`, about 4 chars per token): N=1 about 1.5k tokens, N=5 about 5.5k (4.5k compact), N=11 about 12k (9k compact). That is large for a low-latency voice prompt. Sub-Task 5 should use `--compact`, and may trim the earlier-vocabulary section (about 26k chars at N=11) or put the allowed grammar first and the vocabulary after, relying on prompt caching.
  - **Policy decisions are in `lesson_data/scope.md`:** default tu (usted for role-play), ustedes only, Mexican words from the PDFs, no past tense/reflexives/commands/subjunctive, one-off phrases allowed as fixed phrases, and an optional "beyond class" switch.
  - **Uncertain:** (1) vocabulary is a curated, hand-written subset per lesson (see each `coverage_notes`); (2) student turns in `sample_dialogues` are templates built from question frames, not verbatim class dialogues; (3) `validate.py` flags about 35 vocabulary entries as not verbatim in the raw text. The ones I checked by grep (brócoli, supermercado, correo electrónico, ninguno(a), conocer a, abogado/ingeniero/maestro) are in the PDFs with a different accent, gender or number form (the PDF has "brocoli", "súpermercado", "correos electrónicos", "ninguna"). The rest are gender/option forms such as `muerto(a) / vivo(a)` and some conjugated forms in L10 that I did not each check by grep; (4) L1 greetings sections are missing because they are images. Re-run the checks from inside `lesson_data/` with `.venv/bin/python -W ignore validate.py`.

### Sub-Task 2: Stack verification spike (Flux + Gemini Flash + ElevenLabs Flash)
- **Intent:** Confirm the chosen stack actually meets the requirements before building on it, and pick fallbacks where it does not. This sub-task gates Sub-Tasks 3-7.
- **Expected Outcomes:** A short decision doc with: confirmed model IDs and LiveKit plugin names; a yes/no on Flux Spanish support; the Flux turn-detection settings that can be set through LiveKit; measured latency (time to first transcript, time to first LLM token, time to first audio byte, total end-of-turn to first tutor audio); a listening verdict on es-MX voices and speed control; and the list of API keys needed (Deepgram, Google AI/Gemini, ElevenLabs, LiveKit).
- **Todo List:**
  1. Read the current LiveKit Agents documentation for the Deepgram (including Flux), Google Gemini and ElevenLabs plugins. Record how end-of-turn detection, VAD and interruptions are configured and overridden.
  2. Read the Deepgram Flux documentation for supported languages and end-of-turn parameters. If Spanish is not supported, select the Deepgram Nova Spanish streaming model as the STT fallback and note the change to the turn design (Sub-Task 4).
  3. Write a small test script that sends recorded beginner Spanish (including hesitant speech and long mid-sentence pauses) to the STT, and logs latency, transcript accuracy and when end-of-turn fires.
  4. Test Gemini Flash with a draft tutor prompt at a low lesson level: reply length, staying in Spanish, Mexican vocabulary, *ustedes* only, first-token latency.
  5. Audition 3-5 Mexican-accent ElevenLabs voices on Flash `eleven_flash_v2_5` (`eleven_v4_turbo` only as a comparison): first-audio latency, accent, and whether `speed` below 1.0 sounds natural.
  6. Write up results and any change to the architecture table.
- **Relevant Context:** Latency target is about 1 s from end of user turn to first tutor audio (a target, not a guarantee). Flux's own turn detection may fire earlier than the pause tolerance this app needs, so step 3 must measure that.
- **Status:** `[~] mostly done` - STT, LLM and TTS latency are measured (see section 10 of [`spike/FINDINGS.md`](spike/FINDINGS.md)). **Open blocker: the Mexican (es-MX) ElevenLabs voices cannot be used on the free plan** (HTTP 402 / 400 from the API), so no Mexican voice has been heard. Also still open: end-to-end latency through the LiveKit plugins (Sub-Task 3), and whether the LiveKit plugin exposes `speed`.
- **TTS results (2026-12-08):** with `eleven_flash_v2_5` and free-plan premade voices (American accent), median first audio was 0.19 to 0.30 s over HTTP streaming, and `speed` values 0.7, 0.85 and 1.0 were accepted and lengthened the audio. Ten es-MX voices exist in the library for Flash (ids and names in `FINDINGS.md`), but using them via the API needs a paid plan. Decision needed from the user: upgrade ElevenLabs (the error names the Creator tier), or build with a premade voice for now and swap in an es-MX voice later through config.
- **Measured results (2026-12-08, 6 recorded clips and 18 LLM runs per setting):**
  - **Flux Spanish works** on hesitant speech, fillers and English words. At `eot_threshold=0.85` / 8 s a 6-8 s mid-sentence pause was split into two turns; at **0.9 / 15000 ms it stayed one turn**. Pauses taken on purpose (after "un momento", after a spoken English phrase) still ended the turn, so the Sub-Task 4 hold is required, not optional.
  - **Gemini:** only `gemini-3.5-flash-lite` meets a voice latency budget (0.47 s median first token at `minimal`). `gemini-3.8-flash` was 1.67 s and rejects `minimal`; `gemini-4-hydrogen` and `gemini-4-neon` were 2.1 s and 4.6 s with 3/18 and 10/18 empty replies. Default the tutor to `gemini-3.5-flash-lite` at `minimal` unless reply quality proves too weak. The earlier candidate list below is superseded by this.
  - **Prompt issues for Sub-Task 5:** the tutor said "ustedes" to a single learner (use tú), and echoed "usted tiene" instead of recasting "yo tiene" to "yo tengo".
- **Notes for later sub-tasks (details and sources in `spike/FINDINGS.md`):**
  - **Flux and Spanish (answers the highest-risk question):** `flux-general-en` is English only. Spanish is supported by `flux-general-multi` (10 languages; `language_hint=es`, which returns HTTP 400 on any other model). Real accuracy on halting beginner speech is unverified. Fallback is `nova-3` with `language=es` (or `es-419`); Nova-3 has no model-based turn detection.
  - **LiveKit packages:** `livekit-agents[deepgram,google,elevenlabs,silero]~=1.8` (the multimodal turn detector needs 1.8.12 or later). Deepgram class for Flux is `deepgram.STTv2`; for Nova it is `deepgram.STT`. ElevenLabs is no longer served by LiveKit Inference, so use the plugin with our own `ELEVEN_API_KEY`. Env vars: `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY`, `ELEVEN_API_KEY`, LiveKit URL, key and secret.
  - **Sub-Task 3 baseline:** `turn_detection="stt"`, `STTv2(model="flux-general-multi", language_hint=["es"], eot_threshold=0.9, eot_timeout_ms=15000)` (measured to keep a 6-8 s pause in one turn), LiveKit `endpointing.max_delay` raised well above its 3.0 s default, `preemptive_generation` off. Flux thresholds can be changed live with `STTv2.update_options`. LiveKit's plugin page lists `eot_threshold` as 0.5-0.9 while Deepgram says 0.5-1.0, so keep it at or below 0.9 in the plugin.
  - **Sub-Task 4 turn design:** LiveKit allows `turn_detection` to be `"stt"`, `"vad"`, `"manual"` or the default multimodal `TurnDetector` (which supports Spanish). For the hold feature, option (b) in Sub-Task 4 maps to `turn_detection="manual"` plus `session.commit_user_turn()` / `clear_user_turn()`. In manual mode the automatic interruption paths do not apply, so the turn manager must call `session.interrupt()` itself on user speech. Flux also has `ForceEndTurn` with `eot_threshold=1.0` (Deepgram's "bring your own turn detection"), but it is not documented in the LiveKit plugin, so treat it as unverified there. If the Nova fallback is used, turn ends come only from our silence timer and filler rules, with Nova `endpointing` and `utterance_end_ms` (at least 1000) as inputs.
  - **TTS:** ElevenLabs Flash (`eleven_flash_v2_5`) supports a `speed` setting, which is how "más despacio" and the Slow pace option should be done. Whether the LiveKit ElevenLabs plugin exposes `speed` is unverified; confirm in Sub-Task 3. For comparison only: `eleven_v4_turbo` has no speed or style setting and no SSML, uses the text-to-dialogue WebSocket (one voice per connection, about 40 characters / 8 words buffered before audio), and had an open plugin issue livekit/agents #8512 (idle prewarm socket errors) when checked.
  - **Gemini:** thinking level controls reasoning on Gemini 3 and 4 (`thinking_config={"thinking_level": ...}`); temperature is ignored. On Gemini 4, thinking tokens count against the output limit, so a small limit can produce empty replies (measured). Measured first-token medians: `gemini-3.5-flash-lite` 0.47 s, `gemini-3.8-flash` 1.67 s, `gemini-4-hydrogen` 2.10 s, `gemini-4-neon` 4.58 s. `gemini-4-argon` is deprecated. The coach LLM (Sub-Task 7) runs off the spoken path, so a slower, stronger model such as `gemini-3.8-flash` can be tested there.
  - **User must provide:** `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY`, `ELEVEN_API_KEY`, LiveKit URL/key/secret (the last three only from Sub-Task 3), and 4 to 6 recorded WAV clips (16 kHz mono) of hesitant Spanish in `spike/audio/`. Then run the three scripts in `spike/` and add the numbers to `FINDINGS.md`.

### Sub-Task 3: Project scaffold and headless voice loop
- **Intent:** Get a working end-to-end voice conversation with no custom logic, so latency and audio quality are known early.
- **Expected Outcomes:** A LiveKit Agents project that connects to a minimal web page. The user speaks Spanish and hears a Spanish reply, with live text for both sides. Provider choices come from configuration, not code.
- **Todo List:**
  1. Create the project layout (agent, web client, config, lesson data folder, `.env` template).
  2. Define thin STT, LLM and TTS selection driven by config, using the Sub-Task 2 confirmed models (Flux or its fallback, Gemini Flash, ElevenLabs Flash `eleven_flash_v2_5` and the chosen voice).
  3. Run the agent with default VAD and turn detection, and connect a minimal web client.
  4. Enable browser echo cancellation and noise suppression. Note headphone guidance.
  5. Measure end-to-end latency and note it as the baseline.
- **Relevant Context:** Reuse LiveKit Agents' built-in pipeline rather than hand-rolling audio, VAD or interruption code.
- **Status:** `[~] built and verified headlessly; browser and microphone test by the user still pending.` The worker registers with LiveKit Cloud, and `tutor/e2e_check.py` plays a recorded clip into a room and gets a spoken Spanish reply. No human has used the browser page yet, so the web client, the captions in the browser and echo behaviour are unverified.
- **User feedback after trying the browser page (2026-12-08):** captions show up and the premade voice's accent sounds good to the user. Speed is set to 0.7 (`TTS_SPEED`) for slower speech; this was not re-run through the pipeline. The user accepts the measured 2.4 to 3.1 s end-to-end latency, so latency tuning is **not** a goal for now. Still unverified: echo behaviour with speakers, and whether 0.7 sounds natural over a long session.
- **Resume point:** Sub-Task 4 (turn manager: "un momento" hold, Hold button, trailing-filler rule). Sub-Task 2 still has the es-MX voice item open, which is no longer blocking since the user is keeping a premade voice for now.
- **Fixed after the subtask finished (found while testing):** the worker uses `agent_name="spanish-tutor"` (explicit dispatch), so the token from `web/server.py` must request the agent or no tutor joins the room. Added `with_room_config(RoomConfiguration(agents=[RoomAgentDispatch(agent_name="spanish-tutor")]))` and checked the minted token contains it. Also pinned the browser SDK to `livekit-client@2.26.3` instead of an unpinned CDN URL.
- **Measured (2026-12-08, headless, 3 runs through the real pipeline, Flux 0.9 / 15000 ms, `gemini-3.5-flash-lite`, premade voice Sarah):**
  - The tutor greeting played with TTS first audio of 128 to 227 ms.
  - Spanish replies were correct and short, for example "¡Qué padre! ¿Qué necesitas comprar para tu casa hoy?". The 6-8 s pause clip (4) stayed one turn through the plugin path, with the tutor answering once.
  - Agent-reported per-turn latency: end-of-turn wait 1.19 to 1.91 s, LLM first token 0.81 to 0.99 s, TTS first audio 0.13 to 0.14 s, **end-to-end 2.37 to 3.06 s**. This is above the 1 s target. Most of it is the end-of-turn wait (Flux plus the long pause setting) and the LLM first token.
  - The LLM first token here (about 0.8 to 1.0 s) is slower than the spike's 0.47 s for the same model. The cause is not identified. Candidates: longer prompt and context, the plugin's request path, network. Check this in Sub-Task 5 before assuming it is fixed.
  - `e2e_check.py` also prints a client-side "end of your speech to first tutor audio" of 1.6 to 1.8 s, but that is measured from the end of the WAV file, which has trailing silence, so it understates the delay. Use the agent-reported number.
  - Not measured: any run with a live microphone, and any tuning to reduce the end-of-turn wait (for example Flux eager end-of-turn, which the spike left off on purpose).
- **Quirks seen:** `agent.py dev` prints that dev mode is deprecated in favour of `lk agent dev` (the CLI is not installed; the Python command still works). `metrics_collected` is deprecated in livekit-agents 1.9.1 (per-turn metrics now come from `ChatMessage.metrics`, which the agent already reads), so the `metrics_collected` hook can be removed. One job start printed "no warmed process available", which only delays the first connection. I saw no ElevenLabs prewarm errors on Flash.
- **Notes for later sub-tasks:**
  - **Layout (under `tutor/`):**
    - `agent/agent.py`: Worker entrypoint (`run_agent()`, `entrypoint()`), pipeline initialization (`AgentSession`, `Agent`), per-turn latency logging.
    - `agent/prompt.py`: Placeholder Spanish tutor prompt (`PLACEHOLDER_TUTOR_PROMPT`). Sub-Task 5 will replace this with lesson-grounded prompt assembler.
    - `config/__init__.py`: Dataclass config loaded from `tutor/.env`.
    - `web/server.py`: aiohttp server serving `web/index.html` and `GET /api/token` for LiveKit JWT minting without exposing secret to browser.
    - `web/index.html`: Browser WebRTC client with echo cancellation, noise suppression, auto gain control, and live captions.
    - `lesson_data`: Symlink pointing to `../lesson_data`.
    - `check_connection.py`: Automated smoke test verifying config, component instantiation, and LiveKit room connectivity.
  - **Installed & Pinned Package Versions:** `livekit-agents==1.9.1`, `livekit-plugins-deepgram==1.9.1`, `livekit-plugins-google==1.9.1`, `livekit-plugins-elevenlabs==1.9.1`, `livekit-plugins-silero==1.9.1`, `livekit-api==2.0.1`.
  - **Plugin Class Names & Options Verified:**
    - Deepgram STTv2: `deepgram.STTv2(model="flux-general-multi", language_hint=["es"], eot_threshold=0.9, eot_timeout_ms=15000)`.
    - Google LLM: `google.LLM(model="gemini-3.5-flash-lite", thinking_config={"thinking_level": "minimal"})`.
    - ElevenLabs TTS: `elevenlabs.TTS(model="eleven_flash_v2_5", voice_id=..., language="es", voice_settings=elevenlabs.VoiceSettings(stability=0.75, similarity_boost=0.75, speed=...))`. `VoiceSettings.speed` is confirmed supported in the plugin.
    - Silero VAD: `silero.VAD.load()`.
  - **Where to Hook Sub-Task 4 (Turn Manager):** In [`tutor/agent/agent.py`](tutor/agent/agent.py), `create_turn_handling_options()` configures `TurnHandlingOptions`. The hold cue detector ("un momento"), trailing-filler extensions, and Hold button signal will plug in here (e.g. via `turn_detection="manual"` and `session.commit_user_turn()`).
  - **Where the Prompt Lives for Sub-Task 5:** [`tutor/agent/prompt.py`](tutor/agent/prompt.py). The prompt currently implements the two measured rules (addressing learner as *tú*, natural error recasting).
  - **Voice & Accent Status:** Free ElevenLabs tier cannot use library es-MX voices (HTTP 402/400). Default is premade voice Sarah (`EXAVITQu4vr4xnSDxMaL`). Accent is not Mexican yet; Mexican voice ID can be set via `TTS_VOICE_ID` in `.env` once on a paid plan.
  - **Verification:** Worker registration confirmed against LiveKit Cloud (`registered worker id AW_... region Mexico`). Web token endpoint and room connection verified via `check_connection.py`.

### Sub-Task 4: Turn manager - pauses and "thinking" hold
- **Intent:** Meet the core requirement: the tutor must not respond while the user is still thinking.
- **Expected Outcomes:**
  - A configurable end-of-turn silence timeout (default longer than typical, about 1.2-1.5 s, tunable in the UI).
  - A trailing-filler rule extends the wait when the last words are fillers ("eh", "este", "es...") or end without a sentence boundary.
  - Saying "un momento" (keyword match on streaming transcript, no LLM call) holds the turn open. The user ends the hold by saying "ya" or "listo", by pressing the button again, or after a maximum hold time.
  - A Hold button in the web UI does the same thing.
  - User barge-in stops tutor speech immediately.
  - An optional on-screen "listening, waiting for you" state shows while the turn is held.
- **Design Decision (Sub-Task 4):**
  - **Chosen approach:** Option (a) — keep `turn_detection="stt"` with Deepgram Flux (`flux-general-multi`, `eot_threshold=0.9`, `eot_timeout_ms=15000`) and implement the Turn Manager via `Agent.on_user_turn_completed` and `StopResponse` in `livekit-agents` 1.9.1.
  - **Why chosen:** `livekit-agents` 1.9.1 supports `StopResponse` in `Agent.on_user_turn_completed` to suppress a reply, `session.generate_reply(user_input=...)` to answer held text later, and keeps native VAD barge-in (`interruption={"enabled": True, "mode": "vad"}`).
  - **Why rejected Option (b) (`turn_detection="manual"`):** Manual mode bypasses the built-in VAD interruption, speech scheduling and endpointing, and would need a larger custom state machine for no gain.
  - **Design rule (found in review):** the turn hook never sleeps. A trailing filler or a hold raises `StopResponse`; a timer (filler wait, maximum hold) or the Hold button answers later with `generate_reply`. The first version slept inside the hook, which blocks the turn pipeline.
- **Defects found in review of the first version and fixed (2026-12-09):**
  1. A cue anywhere in a sentence counted as a hold, so "Estoy pensando en mi familia" got no reply. Now only a turn that is wholly a cue (ignoring "por favor", "eh") is a hold.
  2. Cleaning removed "ya", "listo" and cue words from inside real sentences ("Yo ya tengo hambre y estoy listo" became "Yo tengo hambre y estoy"). Now only fragments that are entirely cues are dropped; real sentences are never edited.
  3. The Hold button ended after the first sentence. Now it keeps collecting until pressed again (or "listo", or the maximum hold).
  4. After a filler during a hold, stale text stayed stored and was repeated on a later turn. Text is now cleared whenever it is handed to a reply.
- **Todo List:**
  1. Decide and document turn logic interaction with Flux (done).
  2. Implement pure text rules in `tutor/agent/turn_manager.py` (cue detection, release detection, filler detection, trailing-off detection, text cleaning) with unit tests (done).
  3. Implement `TurnManager` state machine (holding, accumulating transcripts, releasing on cue or continuation, max hold safeguard, filler delay) (done).
  4. Wire `TurnManager` into `SpanishTutorAgent` in `tutor/agent/agent.py` and handle data channel control messages (`tutor_control`) & state broadcasts (`tutor_state`) (done).
  5. Update `tutor/web/index.html` with Hold button ("Estoy pensando"), dynamic state indicator (`listening`, `held`, `thinking`, `speaking`), and data channel communication (done).
  6. Verify with unit tests and headless audio playback checks (clips 5, 4, 2) (done).
- **Relevant Context:** [`tech_spec.md`](tech_spec.md) section 3A and section 7 (premature cutoffs, echo). The user chose hands-free plus hold, so push-to-talk is not required.
- **Status:** `[~] built; text rules and three headless paths verified; several paths and the browser still unverified (see below)`
- **Verified by running (2026-12-09, after the fixes, one worker only):**
  - **Unit tests:** 26/26 pass in [`tutor/test_turn_manager.py`](tutor/test_turn_manager.py), including a test for each defect above.
  - **Clip 5** ("Un momento." / pause / "Voy a nadar en la piscina comunitaria."): the log shows `HOLD` for the cue, then `RELEASE_AND_REPLY`; the tutor said nothing during the pause and answered once.
  - **Clips 4 and 2** (6-8 s pause; hesitant speech): one turn each, one answer each.
  - **Hold button** (sent as a `tutor_control` data packet by `e2e_check.py --hold-button`, on clip 3): while the button was on, the tutor produced 0 audio frames for 8 s after the clip; on release it answered once to the held sentence ("Voy a pasar tiempo con mis amigos").
  - Worker note: an old worker from the previous day was still registered under the same agent name and took one test job with old code. It was stopped with the user's permission. Run only one worker when testing.
- **NOT verified by a real run (do not assume these work):**
  - **Trailing filler timer.** Flux dropped the "eh..." from a synthetic Spanish clip and returned a finished sentence, so the filler path (`EXTEND_WAIT`, wait, then reply) was never triggered. It is covered by unit tests only. It is also unknown whether Flux transcribes real "eh"/"este" fillers at all; clip 2 and the spike showed some are kept, so test by speaking.
  - **Maximum hold (60 s)** expiry and its reply or silence behaviour: unit-tested logic only, timer not run.
  - **Spoken "listo"/"ya" release** with a real voice, and "Un momento" followed by a sentence containing "ya"/"listo": a synthetic clip with both in one breath arrived as one turn ("Un momento, yo ya tengo hambre...") and was answered once as an ordinary turn, which is correct but is not the multi-turn path.
  - **Barge-in** after these changes: not re-tested (no code touching it changed, but no run covered it).
  - **Chat history:** in the installed livekit-agents source, a turn ended with `StopResponse` returns without adding the user message to the chat history, and `generate_reply(user_input=...)` adds the combined text once. So held fragments should not be seen twice, but this was read from source, not confirmed in a run.
  - **Browser:** the button in a real page, the state badge, and everything with a real microphone. The page's state badge relies on `agent_state_changed` plus these broadcasts; not seen in a browser.
- **Notes for later sub-tasks:**
  - **Sub-Task 5 (Prompting):** Will replace `PLACEHOLDER_TUTOR_PROMPT` in `tutor/agent/prompt.py`. Held text is passed to the model as the user's message, so the prompt does not need to know about holds. The recast problem ("Yo tiene" echoed as "usted tiene") is still open there.
  - **Sub-Task 6 (Web UI & Controls):** UI already has the Hold button and state badge; Sub-Task 6 added no lesson selector or speed control, by the user's choice. The English line per tutor message was removed here and then added back in Sub-Task 7 (translations, hidden until tapped).

### Sub-Task 5: Tutor persona and lesson-grounded prompting
- **Intent:** Make the tutor speak simple Mexican Spanish and stay within the chosen lessons.
- **Expected Outcomes:** The lesson scope is set outside the UI (a config value, default lessons 1-11), since the user does not want a lesson selector. The tutor replies with 1-2 short sentences, uses only lesson 1..N grammar and vocabulary plus a small allowance of common words, uses *ustedes* (never *vosotros*), and uses Mexican vocabulary. It recasts errors naturally instead of lecturing, and stays in Spanish unless the user asks for English.
- **Todo List:**
  1. Write the system prompt template with slots for lesson scope, vocabulary focus list, pace, and dialect rules.
  2. Build the prompt assembler from Sub-Task 1 JSON for the selected lesson.
  3. Port the spoken escape commands from the spec ("mas despacio", "repite, por favor", "en ingles, por favor") and add "no entiendo" and "como se dice ...".
  4. Add scenario seeds (cafe, hotel, directions, doctor) mapped to lesson scope. The research summary shows these scenarios fit lessons 1, 6, 7, 9 and 10.
  5. Run test conversations at lessons 1, 5 and 11, and check that the tutor stays within scope.
- **Relevant Context:** [`tech_spec.md`](tech_spec.md) section 3B and 3C; lesson JSON from Sub-Task 1.
- **Status:** `[ ] pending`

### Sub-Task 6: Web UI and live transcript
- **Intent:** Give the user a simple screen to start a session, see captions, and control pauses.
- **Expected Outcomes:** A single-screen page with Start and End buttons, a Mute button, a Hold ("estoy pensando") button, a state indicator (idle, listening, held, thinking, speaking), and a live transcript for both sides. The user's transcript shows interim words while they speak. The user decided against a lesson selector and a speed control on the page. Tutor speed is fixed by `TTS_SPEED` (0.7) in `tutor/.env`. An English toggle was removed here and later returned under Sub-Task 7, once there was a translation to show.
- **Todo List:**
  1. Build the page and connect it to the LiveKit room.
  2. Render interim and final transcripts for user and tutor.
  3. Add controls and state indicators, wired to the Sub-Task 4 signals.
- **Relevant Context:** [`tech_spec.md`](tech_spec.md) section 4 (spoiler-shielded transcript idea).
- **Status:** `[~] built, not tested in a browser`
  - **Done:** [`tutor/web/index.html`](tutor/web/index.html) was rewritten with plain English labels, a state panel (not connected, connecting, your turn, holding, tutor thinking, tutor speaking), a large Hold button, Start/End/Mute, and interim user text. The page's script passes `node --check`; `agent.py` compiles and the 26 turn-manager tests pass.
  - **Removed at the user's request:** the lesson selector, the first English toggle (it only showed "not available yet"), and a speed dropdown. The dropdown was tried first; the user reported that the conversation only worked at the medium and high speeds, so it was taken out and 0.7 stays as the fixed default. The cause of that failure was not investigated.
  - **Not done:** the page has not been opened in a browser.

### Sub-Task 7: Async coach (English translations and end-of-session summary)
- **Intent:** Provide learning feedback without slowing the spoken conversation.
- **Decisions from the user:** no "give me a hint" action or hint button, and no per-turn grammar notes. Corrections and grammar tips appear only in a summary after the conversation ends. During the conversation, the only extra is an English translation of each tutor line, hidden until tapped.
- **Expected Outcomes:**
  - Each tutor line in the transcript has a "Show English" control. The translation comes from a background Gemini call that never blocks speech, and it is hidden until the user taps.
  - When the user presses End, the agent makes one Gemini call over the whole conversation and the page shows a summary: a short overview, corrections ("you said / better / why"), a few grammar tips, and what went well. The page then disconnects.
- **Todo List:**
  1. Write `tutor/agent/coach.py`: `translate(text)` and `summarize(turns)`, both through the Gemini API, with a JSON schema for the summary.
  2. In the agent, collect the user and tutor turns; for each tutor line, translate in the background and publish it on the data channel topic `tutor_gloss`.
  3. Handle the `end_session` control message: stop the tutor speaking, build the summary, publish it on topic `tutor_summary`.
  4. Page: add the hidden-until-tapped English line on tutor bubbles, and make End request the summary, show it, then disconnect.
  5. Test the coach against the live API with sample conversations, then run the pipeline headlessly to confirm both data-channel messages arrive.
- **Relevant Context:** The summary works from the STT text of what the user said, so it cannot judge pronunciation. A transcription error can look like a grammar mistake, so the summary prompt must only flag errors that are clearly language errors. Tying tips to class lessons waits for Sub-Task 5.
- **Status:** `[~] built; verified headlessly, not tried in a browser or with a real microphone`
  - **Built:** [`tutor/agent/coach.py`](tutor/agent/coach.py) (`translate`, `summarize`), data-channel handling in [`agent.py`](tutor/agent/agent.py) (`translate` and `end_session` in; `tutor_gloss` and `tutor_summary` out), the page changes in [`index.html`](tutor/web/index.html) (hidden-until-tapped English line on tutor bubbles, "End and get summary" button, summary card), and a `--coach` flag in [`e2e_check.py`](tutor/e2e_check.py). No hint button and no per-turn grammar notes, as decided.
  - **Verified by running:**
    - Live Gemini calls (`test_coach.py`): translation 0.55-0.73 s; summary 1.0-2.7 s at the thinking levels tried first. A conversation with four clear planted errors had all four reported (plus one extra, "leer los libros", that is arguable). A correct conversation gave no corrections. An empty conversation returns a fixed message without calling Gemini.
    - Headless pipeline (`e2e_check.py ... --coach`, one fresh worker): the translation came back on `tutor_gloss` in 0.6-0.7 s and the summary on `tutor_summary` in 3.7-4.2 s, both in the final code.
  - **Problem found and fixed:** my first summary prompt said "do not suggest past or future tenses". The model then marked the correct sentence "Fui a una fiesta..." as an error. I reworded it to say a correct sentence is never a correction. Re-tests with `gemini-3.5-flash-lite` at thinking `high` (three runs on that past-tense text, two other conversations) gave no false correction. The summary now uses thinking level `high`: on `gemini-3.5-flash-lite` it took a median of 4.4 s over three runs, and about the same in the headless pipeline. I did not run the lower levels through the same repeated false-correction test, so `high` is chosen for caution, not shown to be the minimum needed. Three runs is a small sample.
  - **Model comparison:** `gemini-3.8-flash` at `medium` also gave no false correction but took a median of 10.5 s, and its tips assumed the learner already knew the past tense. It was not adopted. `gemini-3.8-flash` at `high` was not run.
  - **Not verified:** the page in a browser (tap to show English, the summary card layout, the End flow, and the 30 s wait before giving up); a real microphone; ending while the tutor is speaking or while a hold is active; whether the summary is correct for real learner speech with transcription errors. Closing the tab without pressing End gives no summary.
  - **Tips are not tied to class lessons.** That waits for Sub-Task 5. The tips seen in tests were sometimes generic ("practice present tense regular verbs").

### Sub-Task 8 (optional, after MVP): Persistence, session limits and summary
- **Intent:** Keep history and weak-spot tracking, and control cost.
- **Expected Outcomes:** SQLite stores sessions, turns and corrections. An end-of-session summary lists 3-5 corrected phrases and one grammar focus. Sessions have a visible timer, a configurable maximum length, and an idle disconnect.
- **Todo List:**
  1. Create the SQLite schema and write turns and coach output during the session.
  2. Add the post-session summary call and a simple view.
  3. Feed recurring weak vocabulary into the next session prompt.
  4. Add session timer and idle timeout.
- **Relevant Context:** [`tech_spec.md`](tech_spec.md) milestone 4 and section 7 (cost runaway).
- **Status:** `[ ] pending`

---

## Suggested Order
1 (lesson data) and 2 (bake-off) can proceed independently. Then 3 -> 4 -> 5 -> 6 -> 7 -> 8. The MVP is Sub-Tasks 1-6; Sub-Task 7 follows immediately because it is the main learning feature.

## Risks
- **Latency:** a pipeline adds hops compared to speech-to-speech. Mitigation: streaming everywhere, sentence-chunked TTS, short replies, and a measured baseline in Sub-Task 3.
- **Echo or self-interruption:** use browser echo cancellation and headphones.
- **Accent quality:** only a listening test can confirm a Mexican voice. This is covered in Sub-Task 2.
- **Flux language coverage and turn detection:** Flux may not support Spanish, and its built-in turn detection may cut off hesitant speakers. Both are checked in Sub-Task 2 before any build work, with a Nova-based fallback.
- **Cost:** three paid APIs plus LiveKit. Sub-Task 2 records current pricing, and Sub-Task 8 adds session limits.
- **Beginner speech and STT accuracy:** accented or halting Spanish may transcribe poorly. Compare STT candidates on the user's own speech.
- **Curriculum gap:** the class has not covered past tense, so the tutor must stay in present tense unless the user opts in.
