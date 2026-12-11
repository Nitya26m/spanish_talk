"""Live check of agent/coach.py against the Gemini API. Needs GOOGLE_API_KEY in tutor/.env."""
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "agent"))
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")
from coach import Coach

WITH_ERRORS = [
    ("tutor", "¡Hola! ¿Cómo te llamas y de dónde eres?"),
    ("user", "Hola me llamo Nitya yo soy de la India"),
    ("tutor", "¡Qué padre! ¿Y qué te gusta hacer en tu tiempo libre?"),
    ("user", "Yo tiene muchos hobbies. Me gusta leer los libros y yo gusta la música."),
    ("tutor", "Ah, ¡qué bien! ¿Qué tipo de música te gusta?"),
    ("user", "Me gustan la música clásica y yo estoy aprender español."),
]
CLEAN = [
    ("tutor", "¿Qué haces los fines de semana?"),
    ("user", "Los sábados juego al tenis con mi amiga."),
    ("tutor", "¡Qué padre! ¿Y los domingos?"),
    ("user", "Los domingos descanso y veo películas."),
]
SILENT = [("tutor", "¡Hola! Soy tu tutor de español.")]


async def main() -> None:
    coach = Coach()
    for tutor_line in ("¡Qué padre! ¿Y qué te gusta hacer en tu tiempo libre?", "¿Dónde vives ahorita?"):
        t0 = time.perf_counter()
        en = await coach.translate(tutor_line)
        print(f"translate ({time.perf_counter() - t0:.2f}s): {tutor_line!r} -> {en!r}")
    for name, turns in (("WITH_ERRORS", WITH_ERRORS), ("CLEAN", CLEAN), ("SILENT", SILENT)):
        t0 = time.perf_counter()
        s = await coach.summarize(turns)
        print(f"\n== summarize {name} ({time.perf_counter() - t0:.2f}s) ==")
        print(json.dumps(s, indent=2, ensure_ascii=False))


asyncio.run(main())
