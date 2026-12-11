"""Extract raw text from every class PDF into lesson_data/raw/<lesson-folder>/<pdf-name>.txt.

Run with the local venv:  lesson_data/.venv/bin/python lesson_data/extract_text.py
Requires: pymupdf (installed in lesson_data/.venv only).
"""
import re
import sys
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "spanish class reference"
OUT = Path(__file__).resolve().parent / "raw"


def kind(name: str) -> str:
    n = name.lower()
    if n.startswith(("answer key",)):
        return "answer_key"
    return "main"


def lesson_number(folder: str) -> int:
    m = re.match(r"Lesson (\d+)", folder)
    return int(m.group(1)) if m else 0


def main() -> int:
    total = 0
    for folder in sorted(SRC.iterdir(), key=lambda p: lesson_number(p.name)):
        if not folder.is_dir():
            continue
        short = f"lesson_{lesson_number(folder.name):02d}"
        out_dir = OUT / short
        out_dir.mkdir(parents=True, exist_ok=True)
        for pdf in sorted(folder.glob("*.pdf")):
            with pymupdf.open(pdf) as doc:
                pages = [p.get_text("text") for p in doc]
            text = "\n".join(f"--- page {i + 1} ---\n{t}" for i, t in enumerate(pages))
            suffix = ".answerkey.txt" if kind(pdf.name) == "answer_key" else ".txt"
            (out_dir / (pdf.stem + suffix)).write_text(text, encoding="utf-8")
            total += 1
            print(f"{short}  {pdf.name}  pages={len(pages)} chars={len(text)}")
    print(f"extracted {total} PDFs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
