"""Spike A: STT latency and end-of-turn behaviour on hesitant Spanish audio.

Streams a WAV file to Deepgram in real time and logs every transcript / turn event
with wall-clock time and audio position. Supports Flux (/v2/listen) and Nova-3 (/v1/listen).

Input audio must be 16 kHz, mono, 16-bit PCM WAV (convert with:
  ffmpeg -i in.m4a -ar 16000 -ac 1 -c:a pcm_s16le audio/sample.wav).

Examples:
  # Flux multilingual, Spanish hint, default thresholds
  python stt_test.py audio/hesitant.wav --model flux-general-multi --language-hint es

  # Flux with long pause tolerance
  python stt_test.py audio/hesitant.wav --model flux-general-multi --language-hint es \
      --eot-threshold 0.9 --eot-timeout-ms 8000

  # Flux with turn ends fully owned by us (we send ForceEndTurn after N ms of audio silence is NOT
  # simulated here; this only shows that no EndOfTurn fires on its own, except the timeout backstop)
  python stt_test.py audio/hesitant.wav --model flux-general-multi --language-hint es \
      --eot-threshold 1.0 --eot-timeout-ms 30000

  # Nova-3 Spanish fallback with endpointing + utterance end
  python stt_test.py audio/hesitant.wav --model nova-3 --language es \
      --endpointing 1200 --utterance-end-ms 1500

Optional: --reference "texto esperado" prints a simple word error rate against the final transcript.
"""
import argparse
import asyncio
import json
import time
import wave
from urllib.parse import urlencode

import websockets

from common import require_env, results_dir

CHUNK_MS = 100
TAIL_SILENCE_S = 4.0  # silence appended so end-of-turn has a chance to fire


def load_pcm(path: str) -> bytes:
    with wave.open(path, "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            raise SystemExit(
                f"{path}: need 16 kHz mono 16-bit PCM, got "
                f"{w.getframerate()} Hz, {w.getnchannels()} ch, {8 * w.getsampwidth()}-bit."
            )
        return w.readframes(w.getnframes())


def build_url(a: argparse.Namespace) -> str:
    base = {"encoding": "linear16", "sample_rate": 16000}
    if a.model.startswith("flux"):
        q = list(base.items()) + [("model", a.model)]
        if a.eot_threshold is not None:
            q.append(("eot_threshold", a.eot_threshold))
        if a.eager_eot_threshold is not None:
            q.append(("eager_eot_threshold", a.eager_eot_threshold))
        if a.eot_timeout_ms is not None:
            q.append(("eot_timeout_ms", a.eot_timeout_ms))
        for h in a.language_hint:
            q.append(("language_hint", h))  # flux-general-multi only; 400 on other models
        return "wss://api.deepgram.com/v2/listen?" + urlencode(q)
    q = list(base.items()) + [
        ("model", a.model),
        ("language", a.language),
        ("interim_results", "true"),
        ("smart_format", "true"),
        ("punctuate", "true"),
    ]
    if a.endpointing is not None:
        q.append(("endpointing", a.endpointing))
    if a.utterance_end_ms is not None:
        q.append(("utterance_end_ms", a.utterance_end_ms))
        q.append(("vad_events", "true"))
    return "wss://api.deepgram.com/v1/listen?" + urlencode(q)


def wer(ref: str, hyp: str) -> float:
    import re

    norm = lambda s: re.sub(r"[^\w\sáéíóúñü]", "", s.lower()).split()
    r, h = norm(ref), norm(hyp)
    d = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        d[i][0] = i
    for j in range(len(h) + 1):
        d[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            d[i][j] = min(
                d[i - 1][j] + 1,
                d[i][j - 1] + 1,
                d[i - 1][j - 1] + (r[i - 1] != h[j - 1]),
            )
    return d[-1][-1] / max(len(r), 1)


async def run(a: argparse.Namespace) -> None:
    key = require_env("DEEPGRAM_API_KEY")["DEEPGRAM_API_KEY"]
    pcm = load_pcm(a.audio)
    speech_s = len(pcm) / 2 / 16000
    pcm += b"\x00" * int(TAIL_SILENCE_S * 16000 * 2)
    chunk_bytes = int(16000 * 2 * CHUNK_MS / 1000)
    url = build_url(a)
    print(f"URL: {url}")
    print(f"audio: {speech_s:.2f}s speech + {TAIL_SILENCE_S:.1f}s tail silence\n")

    events: list[dict] = []
    t0 = {"v": 0.0}
    sent_s = {"v": 0.0}

    def log(kind: str, **kw):
        now = time.monotonic() - t0["v"]
        rec = {"wall_s": round(now, 3), "audio_sent_s": round(sent_s["v"], 3), "kind": kind, **kw}
        events.append(rec)
        extra = " ".join(f"{k}={v!r}" for k, v in kw.items())
        print(f"[wall {now:6.2f}s | audio {sent_s['v']:6.2f}s] {kind:18s} {extra}")

    async with websockets.connect(url, additional_headers={"Authorization": f"Token {key}"}) as ws:
        t0["v"] = time.monotonic()

        async def sender():
            for i in range(0, len(pcm), chunk_bytes):
                await ws.send(pcm[i : i + chunk_bytes])
                sent_s["v"] = min(len(pcm), i + chunk_bytes) / 2 / 16000
                await asyncio.sleep(CHUNK_MS / 1000)  # real-time pacing
            # Flux and Nova both accept CloseStream
            await ws.send(json.dumps({"type": "CloseStream"}))

        async def receiver():
            first_text = False
            async for raw in ws:
                if isinstance(raw, bytes):
                    continue
                m = json.loads(raw)
                if a.model.startswith("flux"):
                    if m.get("type") != "TurnInfo":
                        log(m.get("type", "?"), **{k: v for k, v in m.items() if k != "type"})
                        continue
                    ev = m.get("event")
                    txt = m.get("transcript", "")
                    if txt and not first_text:
                        first_text = True
                        log("FIRST_TRANSCRIPT", text=txt)
                    log(
                        ev,
                        text=txt,
                        eot_conf=m.get("end_of_turn_confidence"),
                        trigger=m.get("trigger"),
                        langs=m.get("languages"),
                        turn=m.get("turn_index"),
                    )
                else:
                    t = m.get("type")
                    if t == "Results":
                        alt = m["channel"]["alternatives"][0]
                        txt = alt.get("transcript", "")
                        if txt and not first_text:
                            first_text = True
                            log("FIRST_TRANSCRIPT", text=txt)
                        if txt or m.get("speech_final"):
                            log(
                                "Final" if m.get("is_final") else "Interim",
                                text=txt,
                                speech_final=m.get("speech_final"),
                            )
                    else:
                        log(t or "?", **{k: v for k, v in m.items() if k != "type"})

        await asyncio.gather(sender(), receiver())

    # Summary
    finals = [e for e in events if e["kind"] in ("EndOfTurn", "Final")]
    eots = [e for e in events if e["kind"] == "EndOfTurn"]
    first = next((e for e in events if e["kind"] == "FIRST_TRANSCRIPT"), None)
    print("\n=== SUMMARY ===")
    print(f"speech length            : {speech_s:.2f}s")
    if first:
        print(f"first transcript (wall)  : {first['wall_s']:.2f}s after start (audio sent {first['audio_sent_s']:.2f}s)")
    print(f"EndOfTurn events         : {len(eots)}  (a hesitant single utterance should ideally give 1)")
    for e in eots:
        lag = e["audio_sent_s"] - speech_s
        print(f"  EndOfTurn at audio {e['audio_sent_s']:.2f}s -> {lag:+.2f}s vs end of speech, trigger={e.get('trigger')}")
    full = " ".join(e["text"] for e in finals if e.get("text"))
    print(f"transcript               : {full}")
    if a.reference:
        print(f"WER vs reference         : {wer(a.reference, full):.2%}")

    out = results_dir() / f"stt_{a.model}_{int(time.time())}.json"
    out.write_text(json.dumps({"args": vars(a), "url": url.split("?")[0], "events": events}, indent=2, ensure_ascii=False))
    print(f"saved {out}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("audio")
    p.add_argument("--model", default="flux-general-multi", help="flux-general-multi | flux-general-en | nova-3")
    p.add_argument("--language", default="es", help="Nova only")
    p.add_argument("--language-hint", action="append", default=[], help="flux-general-multi only; repeatable")
    p.add_argument("--eot-threshold", type=float)
    p.add_argument("--eager-eot-threshold", type=float)
    p.add_argument("--eot-timeout-ms", type=int)
    p.add_argument("--endpointing", type=int, help="Nova only, ms")
    p.add_argument("--utterance-end-ms", type=int, help="Nova only, ms (>=1000 recommended)")
    p.add_argument("--reference")
    asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    main()
