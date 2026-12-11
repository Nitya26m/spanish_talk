"""Spike B: Gemini Flash with a draft low-level tutor prompt.

Sends scripted beginner utterances (lesson 1-5 level) through a draft system prompt, streams the reply,
and reports first-token latency, total time, reply length (sentences / words), and simple automatic checks:
  - reply is Spanish (no common English words)
  - ustedes only (no vosotros forms)
  - 1-2 short sentences
These checks are crude heuristics; read the printed replies yourself to judge Mexican vocabulary and level.

Usage:
  python gemini_test.py                       # uses GEMINI_MODEL from .env, 3 runs per prompt
  python gemini_test.py --model gemini-4-neon --runs 5
  python gemini_test.py --thinking-level minimal
"""
import argparse
import json
import re
import statistics
import time

from google import genai
from google.genai import types

from common import require_env, results_dir
import os

# Draft prompt. Lesson scope here is a stand-in for the JSON that Sub-Task 1 will produce.
SYSTEM_PROMPT = """Eres un tutor de español mexicano para un principiante (nivel A1) que habla contigo por voz.
Reglas:
- Responde SIEMPRE en español, en 1 o 2 oraciones cortas (máximo 20 palabras en total).
- Usa solo presente simple y presente progresivo. No uses pasado, reflexivos ni mandatos.
- Usa "ustedes" para el plural. Nunca uses "vosotros" ni formas como "tenéis" o "estáis".
- Usa vocabulario mexicano (chamarra, flojera, chanclas, camión, padre/chido).
- Alcance de la lección (1 a 5): saludos, números, artículos y género, gustar, ser y estar básicos.
- Si el usuario comete un error, repite la frase correcta de forma natural dentro de tu respuesta; no des una lección.
- Termina con una pregunta sencilla para continuar la conversación.
- No uses inglés salvo que el usuario lo pida explícitamente."""

TEST_TURNS = [
    "Hola, me llamo Ana. Y tú?",
    "Yo... eh... me gusta el café. Y... este... la chamarra es azul.",
    "Ustedes son de México?",
    "Yo estoy cansada, tengo mucha flojera hoy.",
    "No entiendo. Más despacio, por favor.",
    "Yo tiene dos hermanos y una hermana.",
]

ENGLISH_HINTS = re.compile(r"\b(the|and|you|are|is|what|how|please|hello|your|with|that|this)\b", re.I)
VOSOTROS = re.compile(r"\b(vosotros|vosotras|tenéis|estáis|sois|queréis|podéis|vuestro|vuestra|vuestros|vuestras)\b", re.I)


def count_sentences(t: str) -> int:
    return len(re.findall(r"[.!?]+", t)) or 1


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=os.environ.get("GEMINI_MODEL", "gemini-3.8-flash"))
    p.add_argument("--runs", type=int, default=3)
    p.add_argument("--thinking-level", default=os.environ.get("GEMINI_THINKING_LEVEL", ""))
    # Documented (LiveKit Google plugin page): on Gemini 4, thinking tokens count toward max_output_tokens, so a
    # small limit can be consumed by thinking and give an EMPTY reply. Keep this generous and watch the empty count.
    p.add_argument("--max-output-tokens", type=int, default=512)
    a = p.parse_args()

    key = require_env("GOOGLE_API_KEY")["GOOGLE_API_KEY"]
    client = genai.Client(api_key=key)

    cfg_kwargs = {"system_instruction": SYSTEM_PROMPT, "max_output_tokens": a.max_output_tokens}
    if a.thinking_level:
        # Documented for Gemini 3 / 4 in the LiveKit Google plugin page; SDK field name is UNVERIFIED locally.
        cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level=a.thinking_level)
    config = types.GenerateContentConfig(**cfg_kwargs)

    rows = []
    for turn in TEST_TURNS:
        for r in range(a.runs):
            t0 = time.monotonic()
            first = None
            text = ""
            for chunk in client.models.generate_content_stream(model=a.model, contents=turn, config=config):
                if chunk.text:
                    if first is None:
                        first = time.monotonic() - t0
                    text += chunk.text
            total = time.monotonic() - t0
            words = len(text.split())
            row = {
                "user": turn,
                "reply": text.strip(),
                "first_token_s": round(first, 3) if first else None,
                "total_s": round(total, 3),
                "words": words,
                "sentences": count_sentences(text),
                "english_hits": bool(ENGLISH_HINTS.search(text)),
                "vosotros_hits": bool(VOSOTROS.search(text)),
                "over_25_words": words > 25,
                "empty": not text.strip(),
            }
            rows.append(row)
            print(f"\nUSER : {turn}\nTUTOR: {row['reply']}")
            print(
                f"  first_token={row['first_token_s']}s total={row['total_s']}s words={words} "
                f"english={row['english_hits']} vosotros={row['vosotros_hits']}"
            )

    ft = [r["first_token_s"] for r in rows if r["first_token_s"] is not None]
    print("\n=== SUMMARY ===")
    print(f"model                : {a.model}   thinking_level={a.thinking_level or 'default'}")
    if ft:
        print(f"first token median   : {statistics.median(ft):.3f}s   p90~: {sorted(ft)[int(0.9 * (len(ft) - 1))]:.3f}s   n={len(ft)}")
    print(f"empty replies        : {sum(r['empty'] for r in rows)}/{len(rows)}  (non-zero => raise --max-output-tokens or lower thinking)")
    print(f"replies >25 words    : {sum(r['over_25_words'] for r in rows)}/{len(rows)}")
    print(f"English-word flags   : {sum(r['english_hits'] for r in rows)}/{len(rows)}  (heuristic; the 'no entiendo' turn may be legitimate)")
    print(f"vosotros flags       : {sum(r['vosotros_hits'] for r in rows)}/{len(rows)}")
    out = results_dir() / f"gemini_{a.model}_{int(time.time())}.json"
    out.write_text(json.dumps({"model": a.model, "thinking_level": a.thinking_level, "rows": rows}, indent=2, ensure_ascii=False))
    print(f"saved {out}")


if __name__ == "__main__":
    main()
