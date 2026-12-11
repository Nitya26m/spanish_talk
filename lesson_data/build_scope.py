#!/usr/bin/env python3
"""Build a cumulative scope block for a tutor system prompt.

Usage: python build_scope.py N [--compact] [--stats]
  N          focus lesson (1..11); lessons 1..N are allowed, N is the focus
  --compact  earlier-lesson vocabulary as Spanish words only (no English gloss)
  --stats    print size to stderr (chars, approx tokens at 4 chars/token)

Stdlib only. Reads lesson_data/lessons/lesson_NN.json.
"""
import argparse
import json
import sys
from collections import OrderedDict
from pathlib import Path

LESSONS_DIR = Path(__file__).parent / "lessons"


def load(n):
    return json.loads((LESSONS_DIR / f"lesson_{n:02d}.json").read_text(encoding="utf-8"))


def group_vocab(lessons, compact, seen):
    """Group vocabulary by theme, skipping Spanish entries already seen."""
    groups = OrderedDict()
    for d in lessons:
        for v in d["vocabulary"]:
            key = v["es"].strip().lower()
            if key in seen:
                continue
            seen.add(key)
            groups.setdefault(v["theme"], []).append(
                v["es"] if compact else f'{v["es"]} = {v["en"]}'
            )
    return groups


def render_groups(groups):
    return "\n".join(f"- {theme}: " + "; ".join(items) for theme, items in groups.items())


def build(n, compact=False):
    if not 1 <= n <= 11:
        raise SystemExit("N must be between 1 and 11")
    lessons = [load(i) for i in range(1, n + 1)]
    focus, earlier = lessons[-1], lessons[:-1]
    out = []
    out.append(f"SCOPE: the learner has completed lessons 1-{n}. Use ONLY the grammar and vocabulary below.")
    out.append(f"FOCUS LESSON: {n} - {focus['title']}. Steer the conversation toward the focus items; recycle earlier items lightly.")
    out.append("Do not use anything from later lessons. If the learner uses outside material, understand it and answer with in-scope Spanish.")
    out.append("")
    out.append("== ALLOWED GRAMMAR (lessons 1-%d) ==" % n)
    for d in lessons:
        for g in d["grammar_topics"]:
            out.append(f"- L{d['lesson']}: {g}")
    out.append("")
    out.append(f"== FOCUS STRUCTURES (lesson {n}) ==")
    for s in focus["target_structures"]:
        out.append(f"- {s}")
    out.append("")
    seen = set()
    # Focus vocabulary first so it wins deduplication.
    focus_groups = group_vocab([focus], False, seen)
    out.append(f"== FOCUS VOCABULARY (lesson {n}) ==")
    out.append(render_groups(focus_groups))
    if earlier:
        out.append("")
        out.append(f"== EARLIER VOCABULARY (lessons 1-{n - 1}){' [Spanish only]' if compact else ''} ==")
        out.append(render_groups(group_vocab(earlier, compact, seen)))
    out.append("")
    out.append("== EXAMPLE EXCHANGES (focus lesson, style reference) ==")
    for dlg in focus["sample_dialogues"][:3]:
        out.append(f"[{dlg['title']}]")
        for t in dlg["turns"]:
            out.append(f"{t['speaker']}: {t['es']}")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("n", type=int)
    ap.add_argument("--compact", action="store_true")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    text = build(a.n, a.compact)
    sys.stdout.write(text)
    if a.stats:
        print(f"[lesson {a.n}] {len(text)} chars, ~{len(text) // 4} tokens", file=sys.stderr)


if __name__ == "__main__":
    main()
