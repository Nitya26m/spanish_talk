"""Background coach for the Spanish tutor (Sub-Task 7).

Two jobs, both off the speech path:
  - translate(): English translation of one tutor line, shown on tap in the page.
  - summarize(): end-of-conversation corrections and tips from the whole transcript.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

_TUTOR_ROOT = Path(__file__).resolve().parent.parent
if str(_TUTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(_TUTOR_ROOT))

try:
    from config import config
except (ImportError, ModuleNotFoundError):
    from tutor.config import config

from google import genai
from google.genai import types

logger = logging.getLogger("spanish-tutor.coach")

TRANSLATE_PROMPT = (
    "Translate the Spanish text into natural English. "
    "Reply with the English translation only, no quotes and no notes."
)

SUMMARY_PROMPT = """You review a spoken Spanish practice conversation between a learner and a tutor.
The learner is a beginner studying Mexican Spanish in a class. Text for the learner's turns comes from
speech-to-text, so it can contain transcription mistakes.

Rules:
- Only report a correction when the learner's sentence is clearly wrong Spanish (grammar, agreement,
  verb form, missing article, wrong word). Do not report something that is only an odd spelling,
  missing punctuation or accent mark, or a word that may have been misheard.
- Quote the learner's words exactly as written in the transcript in "you_said".
- "better" must be a natural Mexican Spanish version of the same idea.
- "why" is one short sentence in English.
- Give at most 5 corrections, picking the most useful ones. If there are none, return an empty list.
- Give 2 or 3 grammar tips in English, each tied to a mistake or a pattern the learner actually used.
  If the learner made no mistakes, give tips for what to practice next.
- The class has only covered the present tense (regular verbs, ser, estar, tener, gustar-type verbs,
  adjectives, question words, the present progressive). Use that only to choose what to suggest
  practicing next. Never mark a sentence as wrong just because it uses a tense or structure the class
  has not covered: if the sentence is correct Spanish, it is not a correction.
- Only state grammar facts you are certain of. Do not claim a correct sentence is "not what Mexicans
  say". If you are not sure a tip is correct, leave it out.
- "went_well" lists 1 to 3 specific things the learner did well, in English. Only praise a structure
  in a sentence where it was used correctly, never one you also listed as a correction.
- "overview" is 1 or 2 sentences in English describing what the conversation was about.
- If the learner said almost nothing, say so in "overview" and return empty lists.
"""

SUMMARY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "overview": {"type": "string"},
        "corrections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "you_said": {"type": "string"},
                    "better": {"type": "string"},
                    "why": {"type": "string"},
                },
                "required": ["you_said", "better", "why"],
            },
        },
        "grammar_tips": {"type": "array", "items": {"type": "string"}},
        "went_well": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["overview", "corrections", "grammar_tips", "went_well"],
}


class Coach:
    def __init__(
        self,
        model: str | None = None,
        thinking_level: str | None = None,
        summary_thinking_level: str = "high",
    ) -> None:
        self._client = genai.Client()  # reads GOOGLE_API_KEY from the environment
        self._model = model or config.llm.model
        self._thinking_level = thinking_level or config.llm.thinking_level
        # The summary runs once, after the conversation, so it can afford more thinking.
        self._summary_thinking_level = summary_thinking_level

    def _config(self, thinking_level: str | None = None, **kwargs: Any) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level=thinking_level or self._thinking_level),
            **kwargs,
        )

    async def translate(self, spanish: str) -> str:
        """English translation of one tutor line. Returns "" on failure."""
        spanish = spanish.strip()
        if not spanish:
            return ""
        try:
            resp = await self._client.aio.models.generate_content(
                model=self._model,
                contents=spanish,
                config=self._config(system_instruction=TRANSLATE_PROMPT, temperature=0.0),
            )
            return (resp.text or "").strip()
        except Exception as e:  # never let a coach failure reach the voice loop
            logger.warning("translate failed: %s", e)
            return ""

    async def summarize(self, turns: list[tuple[str, str]]) -> dict[str, Any] | None:
        """Summary of the conversation. turns is [(role, text)] with role 'user' or 'tutor'.

        Returns None when the call fails or the reply is not valid JSON.
        """
        lines = [
            f"{'Learner' if role == 'user' else 'Tutor'}: {text.strip()}"
            for role, text in turns
            if text.strip()
        ]
        if not any(line.startswith("Learner:") for line in lines):
            return {
                "overview": "You did not say anything in this conversation, so there is nothing to review.",
                "corrections": [],
                "grammar_tips": [],
                "went_well": [],
            }
        try:
            resp = await self._client.aio.models.generate_content(
                model=self._model,
                contents="\n".join(lines),
                config=self._config(
                    thinking_level=self._summary_thinking_level,
                    system_instruction=SUMMARY_PROMPT,
                    response_mime_type="application/json",
                    response_schema=SUMMARY_SCHEMA,
                    temperature=0.2,
                ),
            )
            data = json.loads(resp.text or "")
            for key in ("overview", "corrections", "grammar_tips", "went_well"):
                if key not in data:
                    raise ValueError(f"missing key {key}")
            return data
        except Exception as e:
            logger.warning("summarize failed: %s", e)
            return None
