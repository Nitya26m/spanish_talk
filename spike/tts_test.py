"""Spike C: ElevenLabs TTS first-audio latency for Mexican-accent voices.

Default model: eleven_flash_v2_5 (chosen by the user; HTTP streaming, supports `speed`). Documented facts that shape this script:
- eleven_v4_turbo is kept only as a comparison via --model. It is served over the Text to Dialogue WebSocket
  (wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input), NOT the regular /text-to-speech stream-input socket.
- v4 models have no `speed` or `style` setting and no SSML (pace is controlled with text/punctuation/audio tags).
- The v4 server buffers ~40 characters / 8 words before emitting audio; send {"flush": true} to force shorter text.

Step 1 - discover candidates (no voice IDs are hardcoded; none were verified):
  python tts_test.py --list-accents          # Spanish accents known to the voice library for the chosen model
  python tts_test.py --find --accent <value> # shared voices for language=es + that accent (id, name, locale, preview)

Step 2 - measure and record audio for 3-5 chosen voices:
  python tts_test.py --voices ID1,ID2,ID3 --speeds 0.8,1.0              # eleven_flash_v2_5 (default), with speed
  python tts_test.py --voices ID1,ID2,ID3 --model eleven_v4_turbo       # comparison only, WebSocket, no speed

Reported per voice: connect time, time from sending text to first audio chunk, total time. Audio is saved to
spike/out/ so YOU can listen and judge the Mexican accent. All numbers are client-side (include network).
"""
import argparse
import asyncio
import base64
import json
import os
import statistics
import time

import httpx
import websockets

from common import require_env, results_dir, out_dir

API = "https://api.elevenlabs.io"
WS_DIALOGUE = "wss://api.elevenlabs.io/v1/text-to-dialogue/stream-input"
V4_MODELS = {"eleven_v4", "eleven_v4_turbo"}
LINES = [
    "¡Hola! ¿Cómo están ustedes hoy? Yo estoy muy bien, gracias.",
    "Muy bien. Ahora, ¿qué están haciendo ustedes en la casa?",
    "Me gusta tu chamarra. ¿Es nueva? ¿De qué color es?",
]


def headers(key: str) -> dict:
    return {"xi-api-key": key}


def list_accents(key: str, model: str):
    r = httpx.get(
        f"{API}/v1/voices/accents",
        params={"language": "es", "model_id": model},
        headers=headers(key),
        timeout=30,
    )
    r.raise_for_status()
    for a in r.json()["accents"]:
        print(f"accent={a['accent']!r:20} code={a['code']!r:20} name={a['name']}")


def find_voices(key: str, accent: str | None, locale: str | None):
    params = {"language": "es", "page_size": 30, "sort": "usage_character_count_1y"}
    if accent:
        params["accent"] = accent
    if locale:
        params["locale"] = locale
    r = httpx.get(f"{API}/v1/shared-voices", params=params, headers=headers(key), timeout=30)
    r.raise_for_status()
    d = r.json()
    print(f"total_count={d.get('total_count')} has_more={d.get('has_more')}")
    for v in d["voices"]:
        langs = [(x.get("language"), x.get("model_id"), x.get("accent")) for x in (v.get("verified_languages") or [])]
        print(
            f"{v['voice_id']}  {v['name']!r:24} accent={v.get('accent')!r} locale={v.get('locale')!r} "
            f"gender={v.get('gender')} age={v.get('age')}\n    verified_languages={langs}\n    preview: {v.get('preview_url')}"
        )


async def tts_dialogue_ws(key, voice_id, model, text, fmt, language_code):
    """eleven_v4 / eleven_v4_turbo over the Text to Dialogue WebSocket (documented in elevenlabs/skills streaming.md)."""
    q = f"?model_id={model}&output_format={fmt}"
    if language_code:
        q += f"&language_code={language_code}"
    t_conn = time.monotonic()
    async with websockets.connect(WS_DIALOGUE + q) as ws:
        # First message registers the (single) voice and authenticates.
        await ws.send(json.dumps({"voices": [voice_id], "xi_api_key": key}))
        connect_s = time.monotonic() - t_conn
        t0 = time.monotonic()
        await ws.send(json.dumps({"inputs": [{"text": text, "voice_id": voice_id, "new_turn": False}]}))
        await ws.send(json.dumps({"flush": True}))
        await ws.send(json.dumps({"close_socket": True}))
        first = None
        audio = bytearray()
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=30))
            if msg.get("error"):
                raise RuntimeError(str(msg)[:300])
            if msg.get("audio"):
                if first is None:
                    first = time.monotonic() - t0
                audio += base64.b64decode(msg["audio"])
            if msg.get("is_final"):
                break
    return connect_s, first, time.monotonic() - t0, bytes(audio)


def tts_http_stream(key, voice_id, model, text, speed, fmt, language_code):
    """Regular HTTP streaming (used for eleven_flash_v2_5 comparison; supports `speed`)."""
    body = {
        "text": text,
        "model_id": model,
        "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "speed": speed},
    }
    if language_code:
        body["language_code"] = language_code
    t0 = time.monotonic()
    first = None
    audio = bytearray()
    with httpx.stream(
        "POST",
        f"{API}/v1/text-to-speech/{voice_id}/stream",
        params={"output_format": fmt},
        json=body,
        headers=headers(key),
        timeout=60,
    ) as r:
        if r.status_code >= 400:
            r.read()
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
        for chunk in r.iter_bytes():
            if chunk and first is None:
                first = time.monotonic() - t0
            audio += chunk
    return None, first, time.monotonic() - t0, bytes(audio)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--list-accents", action="store_true")
    p.add_argument("--find", action="store_true")
    p.add_argument("--accent")
    p.add_argument("--locale", help="value format UNVERIFIED; use --list-accents/--find output")
    p.add_argument("--voices", help="comma-separated voice IDs")
    p.add_argument("--speeds", default="0.8,1.0", help="only honoured for non-v4 models (e.g. eleven_flash_v2_5)")
    p.add_argument("--model", default=os.environ.get("ELEVEN_MODEL", "eleven_flash_v2_5"))
    p.add_argument("--language-code", default="es", help="ISO 639-1; set empty to omit")
    p.add_argument("--format", default="mp3_44100_64", help="output_format; pcm_* needs higher tiers per docs")
    p.add_argument("--repeats", type=int, default=3)
    a = p.parse_args()

    key = require_env("ELEVEN_API_KEY")["ELEVEN_API_KEY"]
    is_v4 = a.model in V4_MODELS

    if a.list_accents:
        return list_accents(key, a.model)
    if a.find:
        return find_voices(key, a.accent, a.locale)
    if not a.voices:
        p.error("give --voices, or use --list-accents / --find")

    speeds = [1.0] if is_v4 else [float(s) for s in a.speeds.split(",")]
    if is_v4 and a.speeds != "0.8,1.0":
        print("NOTE: v4 models have no speed setting (documented); --speeds ignored.")
    rows = []
    ext = "mp3" if a.format.startswith("mp3") else "pcm"
    for vid in a.voices.split(","):
        for sp in speeds:
            conns, firsts, totals, sizes = [], [], [], []
            for i in range(a.repeats):
                text = LINES[i % len(LINES)]
                try:
                    if is_v4:
                        conn, first, total, audio = asyncio.run(
                            tts_dialogue_ws(key, vid, a.model, text, a.format, a.language_code or None)
                        )
                    else:
                        conn, first, total, audio = tts_http_stream(
                            key, vid, a.model, text, sp, a.format, a.language_code or None
                        )
                except Exception as e:  # print API errors (402/403/400) instead of hiding them
                    print(f"voice={vid} speed={sp}: {type(e).__name__}: {e}")
                    break
                if conn is not None:
                    conns.append(conn)
                firsts.append(first)
                totals.append(total)
                sizes.append(len(audio))
                (out_dir() / f"{a.model}_{vid}_speed{sp}_{i}.{ext}").write_bytes(audio)
            if firsts:
                row = {
                    "voice_id": vid,
                    "model": a.model,
                    "speed": sp,
                    "connect_s": [round(x, 3) for x in conns],
                    "first_audio_s": [round(x, 3) for x in firsts if x is not None],
                    "median_first_audio_s": round(statistics.median([x for x in firsts if x is not None]), 3),
                    "median_total_s": round(statistics.median(totals), 3),
                    "bytes": sizes,
                }
                rows.append(row)
                print(
                    f"voice={vid} model={a.model} speed={sp} connect={row['connect_s']} "
                    f"first_audio_median={row['median_first_audio_s']}s total_median={row['median_total_s']}s bytes={sizes}"
                )
    out = results_dir() / f"tts_{a.model}_{int(time.time())}.json"
    out.write_text(json.dumps({"model": a.model, "format": a.format, "rows": rows}, indent=2))
    print(f"\nsaved {out}\nListen to spike/out/{a.model}_*.{ext} and judge Mexican accent and pace.")


if __name__ == "__main__":
    main()
