# Sub-Task 2 findings: stack verification spike

Date of research: 2026-12-08. Sources are the live vendor docs (URLs in the last section). Nothing here was measured:
**no API keys and no audio files were available, so there are no latency numbers and no listening verdicts.**
Anything not read in the docs is marked **UNVERIFIED**. Vendor latency figures are marketing medians, not measurements.

## 1. Decision summary

| Question | Answer | Status |
| :-- | :-- | :-- |
| Does Flux support Spanish? | **Yes, but only the multilingual model `flux-general-multi`.** `flux-general-en` is English only. Spanish is in the list of 10 languages. | Confirmed (docs). Accuracy on hesitant beginner speech: UNVERIFIED |
| Is the Nova fallback needed? | Not for language coverage. Keep `nova-3` with `language=es` as the fallback if Flux misses real speech or cuts off too early. | Confirmed (docs) |
| Can LiveKit use Flux's turn detection? | Yes: `turn_detection="stt"`. VAD still handles interruptions. | Confirmed (docs) |
| Can we tune Flux's pause tolerance via LiveKit? | Yes: `eot_threshold`, `eager_eot_threshold`, `eot_timeout_ms` on `deepgram.STTv2`, changeable mid-session with `update_options`. | Confirmed (docs) |
| Can we turn off LiveKit/Flux turn detection and own it? | Yes: `turn_detection="manual"` plus `session.commit_user_turn()` / `clear_user_turn()`. | Confirmed (docs). Behaviour with Flux in this mode: UNVERIFIED |
| TTS model | User chose **ElevenLabs Flash (`eleven_flash_v2_5`)**, which supports a `speed` setting for "más despacio". `eleven_v4_turbo` (no speed setting) is kept only as a comparison. | Confirmed (docs). Exact Flash model ID and speed range in the plugin: confirm in Sub-Task 3 |
| Latency target (~1 s end of turn to first tutor audio) | Not measured. | UNVERIFIED |
| es-MX voice quality | Not heard. No voice IDs obtained. | UNVERIFIED |

## 2. Confirmed facts

### LiveKit Agents (Python)
- Install extras (docs say `~=1.8`): `livekit-agents[deepgram]`, `[google]`, `[elevenlabs]`, `[silero]`. The built-in multimodal turn detector needs `livekit-agents` 1.8.12 or later.
- Env vars: `DEEPGRAM_API_KEY`, `GOOGLE_API_KEY` (Gemini API), `ELEVEN_API_KEY`, plus LiveKit URL, key and secret.
- **ElevenLabs is no longer served by LiveKit Inference** (retired 2026-08-31). Use the plugin with our own key. Deepgram and Gemini are available both through LiveKit Inference and as plugins with our own keys. We will use our own keys so provider swaps stay in config.
- Turn detection modes (`TurnHandlingOptions.turn_detection`): `TurnDetector()` (default, multimodal), `"stt"`, `"vad"`, `"realtime_llm"`, `"manual"`.
- The multimodal turn detector supports Spanish. It reads the language from the STT, or from `language="es"` on the STT.
- Endpointing options: `mode` fixed or dynamic, `min_delay` (default 0.5 s, or 0.3 with the multimodal detector), `max_delay` (default 3.0 s, or 2.5), `alpha`. In STT mode `min_delay` is applied **on top of** the STT provider's own delay. Changeable at runtime with `session.update_options(endpointing_opts=...)`.
- Interruption options: `enabled`, `mode` (`adaptive` or `vad`), `min_duration` (0.5 s), `min_words` (0), `false_interruption_timeout` (2.0 s), `resume_false_interruption` (True). Adaptive mode is the default only on LiveKit Cloud or in dev mode, otherwise it falls back to `vad`.
- **In `manual` turn mode the docs say the automatic interruption paths do not apply.** We must call `session.interrupt()` ourselves for barge-in.
- `preemptive_generation` is enabled by default: the LLM starts before the turn is confirmed. `preemptive_tts` is off by default.
- `user_turn_limit` (`max_words`, `max_duration`) is off by default. It is agent-initiated and could serve as a safety cap.
- Silero VAD: `silero.VAD.load()` passed as `vad=`.

### Deepgram Flux
- Models: `flux-general-en` and `flux-general-multi`. Multilingual languages: en, es, fr, de, hi, ru, pt, ja, it, nl. Locale tags such as `es-MX` fall back to the base language.
- `language_hint` (repeatable) works **only on `flux-general-multi`**; on any other model it returns HTTP 400. Without hints the model auto-detects. For this app use `language_hint=es` (single hint), or `en` + `es` if beginner code-switching is a problem. Deepgram says single-hint accuracy is on par with monolingual models; that is a vendor claim.
- `TurnInfo` events on multilingual include `languages` (detected) and `languages_hinted`.
- End-of-turn parameters (Deepgram docs):

| Parameter | Range | Default | Use for this app |
| :-- | :-- | :-- | :-- |
| `eot_threshold` | 0.5 to 1.0 | 0.7 | Raise (0.85 to 0.9) for pause tolerance. `1.0` suppresses native end-of-turn |
| `eager_eot_threshold` | 0.3 to 0.9, unset = off | off | Leave off at first. Must be <= `eot_threshold` |
| `eot_timeout_ms` | 500 to 60000 | 5000 | Silence backstop. Raise for hesitant speakers |

- Events: `StartOfTurn`, `Update` (about every 0.25 s), `EagerEndOfTurn`, `TurnResumed`, `EndOfTurn` with `trigger` = `model` | `manual` | `timeout`.
- `ForceEndTurn` message ends the current turn immediately (`trigger: manual`). Combined with `eot_threshold=1.0` this is Deepgram's documented "bring your own turn detection" recipe. `Configure` can change thresholds and keyterms mid-stream. Both are **Flux (`/v2/listen`) only**.
- Nova-3 (`/v1/listen`): `language=es` supported; the LiveKit Inference list also shows `es-419`. Deepgram describes Nova-3 as having no turn detection. `endpointing` (ms, silence before a result is finalized) and `utterance_end_ms` (1000 to 5000, needs `interim_results`) are available.

### Google Gemini
- LiveKit plugin: `google.LLM(model=...)`. Default model in the plugin is `gemini-3.8-flash`.
- Model codes listed on ai.google.dev: `gemini-3.8-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite`, `gemini-4-hydrogen`, `gemini-4-neon`, `gemini-4-carbon`, `gemini-4-argon` (deprecated, auto-routes to carbon from 2026-12-15).
- Gemini 3 and 4: `temperature` / `top_p` are ignored. Thinking uses `thinking_config={"thinking_level": "minimal"|"low"|"medium"|"high"}`.
- **Gemini 4 risk for a voice app:** thinking tokens count toward `max_output_tokens`. A low limit can yield an empty reply, and long replies can be split over several requests. Keep replies short and test with a low thinking level.
- There is no model literally named "Gemini 4 Flash" in the lists I read. See section 4.

### ElevenLabs
- Models page: `eleven_v4_turbo` (~100 ms median, excludes network), `eleven_v4`, `eleven_flash_v2_5` (~100 ms on the models page, ~75 ms in the ElevenLabs skills repo; sources disagree), `eleven_multilingual_v2`. v4 family: 90+ languages, Spanish (`es`) included.
- **`eleven_v4_turbo` is served through the Text to Dialogue WebSocket** (`wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input`), one voice per connection. First message registers the voice and key. The server buffers about 40 characters / 8 words before emitting audio; `{"flush": true}` forces shorter text. 20 s inactivity timeout (`keep_alive` resets it).
- **v4 has no Speed or Style setting and no SSML.** Only stability and similarity (plus `clone_strength` for fine-tuned PVCs). Pace is steered with punctuation and audio tags. `speed` still works on `eleven_flash_v2_5`.
- The LiveKit ElevenLabs plugin source says `eleven_v3`, `eleven_v3_conversational`, `eleven_v4` and `eleven_v4_turbo` route through the text-to-dialogue API. For these models it **ignores** `chunk_length_schedule`, `streaming_latency`, `enable_ssml_parsing` and unsupported voice settings (it logs a warning). A merged PR (livekit/agents #8481, 2026-11-12) passes `similarity_boost` as `similarity`.
- **Known plugin issue (livekit/agents #8512, reported 2026-11-11 on 1.8.5):** `TTS.prewarm()` with a dialogue model opens a socket that idles out after 20 s, causing repeated error logs and reconnects before the first reply. I did not check whether it is fixed. Pin and test the plugin version in Sub-Task 3.
- Accent behaviour (ElevenLabs help center): when the generation language matches the reference voice's language the accent is preserved; when it differs, v4 produces fluent target-language speech rather than carrying over the reference accent. So an es-MX sound needs a voice whose reference is Mexican Spanish.
- Voice discovery: `GET /v1/voices/accents?language=es` and `GET /v1/shared-voices` with `language`, `accent`, `locale`, `gender`, `age` filters; results include `voice_id`, `accent`, `locale`, `preview_url`, `verified_languages`.

## 3. Unverified (do not rely on these yet)
- Any latency number: time to first transcript, first LLM token, first TTS audio, end of turn to first tutor audio.
- Flux Spanish accuracy on halting, accented beginner speech and on Spanish/English mixing.
- Whether Flux would split a long mid-sentence pause into several turns at `eot_threshold` 0.9 and `eot_timeout_ms` 8000. This is the main test for `stt_test.py`.
- **Threshold range mismatch:** LiveKit's plugin page says `eot_threshold` is 0.5 to 0.9; Deepgram says 0.5 to 1.0. Whether the LiveKit plugin accepts `1.0` is unknown.
- Whether the LiveKit plugin exposes `ForceEndTurn`. It is not in the plugin docs I read. If not, option (b) in Sub-Task 4 must use LiveKit `manual` mode instead.
- Whether LiveKit's `max_delay` (3.0 s default) also caps waiting in `stt` mode. Set it high and test.
- How the plugin behaves in `manual` mode when Flux still emits its own `EndOfTurn`.
- Which Gemini model best matches "Flash, fast frontier". Docs inconsistencies: LiveKit's examples use `gemini-4-argon`, which Google lists as deprecated; LiveKit Inference marks `gemini-3.6-flash` retired 2026-11-19 while ai.google.dev still lists it.
- Pricing and rate limits for Deepgram, Gemini, ElevenLabs and LiveKit (not retrieved).
- Whether `livekit-agents[elevenlabs]` at the pinned version includes dialogue-model support and the #8512 fix.
- Python version support: local Python is 3.13.15; I did not check LiveKit Agents' supported range.
- Which es-MX voices exist and sound right; whether v4 Turbo honors `language_code=es` for them. `--locale` value format for the shared voices filter.
- Whether `thinking_level="minimal"` is accepted by the model you pick. The installed `google-genai` SDK did accept the field, but the API response was not tested.

## 4. Recommended settings (starting points, to be tuned)

STT: `deepgram.STTv2(model="flux-general-multi", language_hint=["es"], eot_threshold=0.85, eot_timeout_ms=8000)`, no `eager_eot_threshold` (a long-pause app gains little from eager turns, and it multiplies LLM calls).
Session: `turn_handling=TurnHandlingOptions(turn_detection="stt", endpointing={"mode": "fixed", "min_delay": 0.5, "max_delay": 10.0}, interruption={"mode": "vad", "min_words": 1})`. Also set `preemptive_generation.enabled=False` until the turn design is settled, so long pauses do not trigger wasted LLM calls.
LLM: test `gemini-3.8-flash` first (plugin default, named Flash), then `gemini-4-hydrogen`, `gemini-4-neon` and `gemini-3.5-flash-lite` for first-token latency; use a low thinking level and `max_output_tokens` of at least 512 so thinking cannot empty the reply.
TTS: `elevenlabs.TTS(model="eleven_flash_v2_5", voice_id=<chosen>, language="es")`, with `speed` below 1.0 for "más despacio" (whether the LiveKit plugin exposes `speed` is UNVERIFIED; confirm in Sub-Task 3). Compare `eleven_v4_turbo` only for accent quality; it has no speed setting.

## 5. Changes to the architecture table
- **STT:** `flux-general-multi` with `language_hint=es`, not `flux-general-en`. Fallback `nova-3`, `language=es`.
- **TTS:** `eleven_flash_v2_5` (user choice), HTTP/WebSocket streaming with `speed` support. `eleven_v4_turbo` is a comparison only.
- **Turn manager:** two options now documented (see section 6). Barge-in must be handled by us if `manual` mode is used.
- **LLM:** model ID not yet fixed (section 4).
- Other rows unchanged.

## 6. Turn design for Sub-Task 4

1. **Baseline (try first, in Sub-Task 3):** `turn_detection="stt"` with Flux at high `eot_threshold` and long `eot_timeout_ms`, plus high `max_delay`. Native interruptions stay on. Adjust at runtime with `STTv2.update_options` and `session.update_options`.
2. **If Flux still cuts hesitant speech, or we need the "un momento" hold:** use `turn_detection="manual"`. Our turn manager reads interim and final text, runs the silence timer, filler rules and hold state, and calls `session.commit_user_turn()` when ready. It must also call `session.interrupt()` on user speech (Flux `StartOfTurn` or VAD), because automatic interruption does not apply in manual mode. The Hold button and "un momento" simply suppress the commit.
3. **Flux-native alternative:** `eot_threshold=1.0` plus `ForceEndTurn`, if the LiveKit plugin or a direct Deepgram connection allows it (UNVERIFIED).
4. **If Flux is dropped for Nova-3:** Nova has no model-based turn detection, so the turn end comes from LiveKit (`TurnDetector` with `language="es"` plus VAD) or from our manager. Use `endpointing` of about 1200 to 1500 ms and `utterance_end_ms` of 1500 or more only as inputs to our silence timer.

## 7. What the user must provide

| Item | Needed for | Where |
| :-- | :-- | :-- |
| `DEEPGRAM_API_KEY` | `stt_test.py`, Sub-Task 3+ | console.deepgram.com |
| `GOOGLE_API_KEY` (Google AI Studio / Gemini API) | `gemini_test.py`, Sub-Task 3+ | aistudio.google.com |
| `ELEVEN_API_KEY` | `tts_test.py`, Sub-Task 3+ | elevenlabs.io. v4 Turbo and library voices may need a paid plan (UNVERIFIED) |
| `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` | Sub-Task 3+ only | LiveKit Cloud project or self-hosted server |
| 4 to 6 recorded Spanish clips, WAV, 16 kHz mono 16-bit, in `spike/audio/` | `stt_test.py` | Your own voice. Suggested: (1) a short fluent sentence; (2) a sentence with "eh... este..." fillers; (3) a sentence with a 3 to 4 s pause mid-sentence; (4) a sentence with a 6 to 8 s pause; (5) "un momento" followed by a pause and then a sentence; (6) optional: mixed English/Spanish. Convert with `ffmpeg -i in.m4a -ar 16000 -ac 1 -c:a pcm_s16le spike/audio/name.wav`. Add `--reference "texto esperado"` for a word error rate |
| Listening judgement of es-MX voices | `tts_test.py` | Run `--list-accents`, `--find`, pick 3 to 5 voices, then listen to `spike/out/*.mp3` |

## 8. How to run
```
cd spike
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # fill in keys; never commit .env
.venv/bin/python stt_test.py audio/hesitant.wav --model flux-general-multi --language-hint es --eot-threshold 0.85 --eot-timeout-ms 8000
.venv/bin/python stt_test.py audio/hesitant.wav --model nova-3 --language es --endpointing 1200 --utterance-end-ms 1500
.venv/bin/python gemini_test.py --model gemini-3.8-flash --thinking-level minimal
.venv/bin/python tts_test.py --list-accents
.venv/bin/python tts_test.py --find --accent <value from list>
.venv/bin/python tts_test.py --voices ID1,ID2,ID3 --speeds 0.8,1.0
.venv/bin/python tts_test.py --voices ID1,ID2,ID3 --model eleven_v4_turbo   # comparison only
```
Results are written to `spike/results/*.json` and audio to `spike/out/`. These folders and `.env` should not be committed. I could not create `spike/.gitignore` (the workspace blocks writes to `.gitignore` files), so add those entries yourself.
`.env.example`, the scripts and the dependency list were checked for syntax and for a clean exit when a key is missing. No script has been run against a live API.

## 9. Sources (read 2026-12-08)
- LiveKit: docs.livekit.io/agents/models/stt/plugins/deepgram/, /agents/logic/turns/, /agents/logic/turns/turn-detector/, /agents/logic/turns/vad/, /reference/agents/turn-handling-options/, /agents/models/llm/plugins/gemini/, /agents/models/tts/plugins/elevenlabs/
- LiveKit source and issues: livekit/agents `livekit-plugins-elevenlabs/.../tts.py`, PR #8481, issue #8512
- Deepgram: developers.deepgram.com/docs/flux/configuration, /flux/language-prompting, /flux/force-end-turn, /flux/own-turn-detection, /flux/configure, /flux/state, /flux/voice-agent-eager-eot, /models-languages-overview, /endpointing, /utterance-end; deepgram.com/blog/introducing-flux-multilingual
- Google: ai.google.dev/gemini-api/docs/models
- ElevenLabs: elevenlabs.io/docs/overview/models, /api-reference/text-to-speech/stream, /api-reference/voices/voice-library/get-shared, /api-reference/voices/accents/get, help-center "What is Eleven v4?", github.com/elevenlabs/skills text-to-speech/references (streaming.md, voice-settings.md)

## 10. Measured results (2026-12-08, run from the user's Mac, real keys and recordings)

Inputs: six clips recorded at 48 kHz, converted to 16 kHz mono 16-bit copies in `spike/audio16/` with `afconvert` (originals untouched). References: none given, so no word error rate. Transcripts were read by eye against what the clips are described as.

### STT: Flux `flux-general-multi`, `language_hint=es`
| Clip | Content | `eot_threshold` 0.85, timeout 8 s | `eot_threshold` 0.9, timeout 15 s |
| :-- | :-- | :-- | :-- |
| 1 | Fluent sentence | 1 turn, correct transcript, EndOfTurn 0.2 s before end of audio | not run |
| 2 | Fillers (eh, este) | 1 turn, correct, +0.33 s after speech end | 1 turn, correct |
| 3 | 3-4 s mid-sentence pause | 1 turn, correct, +0.36 s | 1 turn, correct |
| 4 | 6-8 s mid-sentence pause | **2 turns** (split after "Fui a una fiesta...") | **1 turn**, full sentence, EndOfTurn +0 s after speech |
| 5 | "Un momento", pause, sentence | 2 turns | 2 turns (split after "Un momento.") |
| 6 | Spanish + English phrase | 2 turns | 2 turns |

- Spanish transcription was accurate on every clip, including fillers ("de, eh, inauguración") and English words ("air conditioner", "Thank you").
- Time to first transcript was 1.0 to 3.7 s after start of the clip, which includes the speaker's own lead-in silence. This is not a latency figure for a reply.
- **Raising `eot_threshold` to 0.9 and `eot_timeout_ms` to 15000 kept a 6-8 s pause inside one turn. 0.85 / 8000 did not.** The `EndOfTurn` events in clips 5 and 6 split where the speaker stopped on purpose for several seconds, so Flux alone cannot tell "finished" from "thinking". That confirms the Sub-Task 4 hold design is needed.
- Clip 5 shows the "un momento" cue: Flux ended the turn right after "Un momento." The turn manager must treat that phrase as hold and not commit the turn.
- Not measured: the shipped LiveKit plugin path (these runs used the Deepgram WebSocket directly), and `eot_threshold` above 0.9.

### STT: Nova-3 (`language=es`, endpointing 1200 ms, utterance_end 1500 ms), clip 4 only
- Correct transcript, one final result per phrase, no turn events. First transcript 2.1 s. Nova needs our own turn logic, as documented. Flux is not worse on this clip, so there is no reason to switch to Nova.

### LLM: Gemini draft tutor prompt, 6 prompts x 3 runs (n=18 per setting)
| Model / thinking level | Median first token | Empty replies | Notes |
| :-- | :-- | :-- | :-- |
| `gemini-3.5-flash-lite` / minimal | **0.47 s** (p90 0.52 s) | 0/18 | accepted `minimal` |
| `gemini-3.5-flash-lite` / low | 0.48 s | 0/18 | |
| `gemini-3.8-flash` / low | 1.67 s (p90 2.77 s) | 0/18 | **`minimal` is rejected with HTTP 400 for this model** |
| `gemini-4-hydrogen` / low | 2.10 s | **3/18** | `minimal` rejected |
| `gemini-4-neon` / low | 4.58 s | **10/18** | `minimal` rejected |

- No reply had more than 25 words, English words or vosotros forms in any run.
- **Only `gemini-3.5-flash-lite` fits a 1 s voice budget.** The larger Gemini models spend their time on thinking tokens and sometimes return nothing. This contradicts the earlier assumption that a bigger "Flash" would be the default. The tutor default should be `gemini-3.5-flash-lite` at `minimal`, unless reply quality is judged too weak.
- **Quality problems seen in the draft prompt (fix in Sub-Task 5, not model problems yet):**
  1. The tutor addresses one learner as "ustedes" ("¿Ustedes están en casa ahora?"). `ustedes` is plural. The prompt should say to use tú with the learner and reserve ustedes for groups.
  2. When the learner said "Yo tiene dos hermanos", two of three replies echoed "usted tiene" instead of recasting to "yo tengo". The recast rule needs a concrete example in the prompt.
  3. Slang such as "qué chido" appeared once. Decide whether the tutor may use it.
- Thinking level and `max_output_tokens` were not varied further. Reply quality was read by eye on one run of the lite model only.

### TTS: ElevenLabs Flash `eleven_flash_v2_5` (measured after the key permission was fixed)
- `voices_read` now works. `--list-accents` returns a `mexican` accent filter, and the shared-voice search returns 10 voices with `locale=es-MX` verified for `eleven_flash_v2_5`: Angelica (twZzvyYIl5ntDHC1Vatv, f), Emily (SLiC4fN7sbVbYUgtVxNM, f), Diana Sanchez (FIhWHKTvfI9sX1beLEJ8, f), Tony (lRf3yb6jZby4fn3q3Q7M, m), Arthur (6BEk9bRlUBhlAoIbhBYK, m), Jose (y2ijeTfmnXjzheHO6zeN, m), Julian A-Calm (JgmJ33RuT4tPQOENamHR, m), Mateo Aragon (vPrtQbTwtAoP87VnQmID, m), El Marino (biVhKaGPFRZ0mT3FINbI, m), Pamela (pmruOMcxgUotq2bYO5Ne, f). Preview URLs are printed by `tts_test.py --find --accent mexican`.
- **Blocker: the Mexican library voices cannot be used on the free plan.** Synthesis with four of them returned HTTP 402 `paid_plan_required` ("Free users cannot use library voices via the API") and HTTP 400 `free_users_not_allowed` ("creator tier or above") for Julian A-Calm. The other six were not tried. The account reports `tier: free`, 10,000 characters per month.
- Only the premade voices are usable on the free plan. Their labels are American or British, not Mexican (for example Sarah, Eric). Flash can speak Spanish with them, but the accent is **not es-MX and was not judged by ear**.
- **Latency on premade voices, Flash, HTTP streaming, 3 runs per setting, client side, includes network:** median first audio 0.19 to 0.30 s, median total 0.25 to 0.35 s for a short sentence. This is below the 1 s budget.
- **Speed works:** audio size grows as speed drops (about 24 KB at 1.0, 27 KB at 0.85, 32 to 36 KB at 0.7 for similar lines), and the API accepted 0.7, 0.85 and 1.0 with no error. That shows the setting changes duration. Whether 0.7 or 0.85 sounds natural was not judged. The saved mp3 files are in `spike/out/`.
- Not tested: the WebSocket streaming path the LiveKit plugin uses (only HTTP streaming was timed), and the eleven_v4_turbo comparison.
- To get an es-MX voice the user needs a paid ElevenLabs plan (the error text names the Creator tier), or a voice added to their own account's "My Voices" via the voice library UI. Whether the second route works on the free plan is UNVERIFIED.

### Recommended STT settings after measurement
`eot_threshold=0.9`, `eot_timeout_ms=15000` as the starting point for Sub-Task 3, with the hold logic in Sub-Task 4 on top. 0.9 is also the top of the LiveKit plugin's documented range.
