"""Turn Manager for Spanish Voice Tutor (Sub-Task 4).

Pure text rules (hold cue, release cue, trailing filler) plus a small stateful TurnManager
that decides, for each finished user turn, whether the tutor should reply, keep waiting
(thinking hold) or wait a little longer (trailing filler).

Text the tutor has not replied to yet is kept as fragments, so a thought spoken in several
pieces is answered once, as a whole.
"""

from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

# Words that may surround a hold cue without changing its meaning ("un momento, por favor").
_HOLD_PADDING = ("por favor", "porfa", "eh", "este", "pues", "mmm", "mm", "em")


def strip_accents(text: str) -> str:
    """Normalize text and remove combining diacritical marks for robust matching."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(c for c in nfkd if unicodedata.category(c) != "Mn")


def normalize_text(text: str, remove_accents: bool = True) -> str:
    """Lowercase, strip punctuation and extra whitespace."""
    if not text:
        return ""
    t = text.replace("...", " ").replace("…", " ")
    t = re.sub(r"[^\w\s]", "", t)
    t = t.lower()
    if remove_accents:
        t = strip_accents(t)
    return " ".join(t.split())


def _strip_padding(norm: str) -> str:
    """Remove polite words and fillers from both ends of an already normalized text."""
    words = norm.split()
    changed = True
    while words and changed:
        changed = False
        for pad in _HOLD_PADDING:
            p = pad.split()
            k = len(p)
            if len(words) > k and words[:k] == p:
                words = words[k:]
                changed = True
            if len(words) > k and words[-k:] == p:
                words = words[:-k]
                changed = True
    return " ".join(words)


def is_hold_cue(text: str, hold_cues: Sequence[str]) -> bool:
    """True when the whole turn is a hold cue, ignoring punctuation, accents and padding.

    'Un momento, por favor.' is a cue. 'Hace un momento comí tacos' and
    'Estoy pensando en mi familia' are ordinary speech and must not be.
    """
    norm = normalize_text(text)
    if not norm:
        return False
    cues = {normalize_text(c) for c in hold_cues}
    return norm in cues or _strip_padding(norm) in cues


def is_release_cue(text: str, release_cues: Sequence[str]) -> bool:
    """True only when the whole turn is a release cue ('ya', 'listo', 'ya terminé').

    'ya tengo hambre' must return False.
    """
    norm = normalize_text(text)
    if not norm:
        return False
    return norm in {normalize_text(c) for c in release_cues}


def is_trailing_filler(text: str, fillers: Sequence[str]) -> bool:
    """True when the text ends with a trailing ellipsis or a filler word.

    'Yo quiero este...' -> True, 'Me gusta la comida, o sea' -> True,
    'Hola, buenos días.' -> False.
    """
    raw = text.strip() if text else ""
    if not raw:
        return False
    if raw.endswith("...") or raw.endswith("…"):
        return True

    words = normalize_text(raw).split()
    for filler in fillers:
        filler_words = normalize_text(filler).split()
        k = len(filler_words)
        if k and len(words) >= k and words[-k:] == filler_words:
            return True
    return False


def join_fragments(
    fragments: Sequence[str], hold_cues: Sequence[str], release_cues: Sequence[str]
) -> str:
    """Join the fragments the user really said, dropping fragments that were only cues.

    Words are never removed from inside a real sentence, so 'Yo ya tengo hambre' stays intact.
    """
    kept = [
        f.strip()
        for f in fragments
        if f.strip() and not is_hold_cue(f, hold_cues) and not is_release_cue(f, release_cues)
    ]
    return " ".join(kept)


class TurnDecision(str, Enum):
    HOLD = "HOLD"  # do not reply; keep waiting for the user
    RELEASE_AND_REPLY = "RELEASE_AND_REPLY"  # a hold ended; reply to the combined text
    REPLY = "REPLY"  # normal turn; reply to the text
    EXTEND_WAIT = "EXTEND_WAIT"  # trailing filler; wait for the user to continue, then reply


@dataclass
class TurnResult:
    decision: TurnDecision
    text: str  # combined text to reply to (empty for HOLD)
    raw_turn: str  # the turn exactly as transcribed
    reason: str  # human-readable rationale for logging


class TurnManager:
    """Decides what to do with each finished user turn."""

    def __init__(
        self,
        hold_cues: Sequence[str] | None = None,
        release_cues: Sequence[str] | None = None,
        fillers: Sequence[str] | None = None,
        max_hold_seconds: float = 60.0,
        filler_wait_seconds: float = 2.5,
    ) -> None:
        self.hold_cues = list(hold_cues or [
            "un momento", "un momentito", "dame un momento",
            "espera un momento", "espérame un momento", "esperame un momento",
            "déjame pensar", "dejame pensar", "estoy pensando",
        ])
        self.release_cues = list(release_cues or [
            "ya", "listo", "ya terminé", "ya termine", "ya quedo", "ya quedó",
        ])
        self.fillers = list(fillers or [
            "eh", "este", "es...", "o sea", "pues", "mmm", "mm", "bueno", "em", "a ver",
        ])
        self.max_hold_seconds = max_hold_seconds
        self.filler_wait_seconds = filler_wait_seconds

        self.spoken_hold: bool = False  # entered by saying a hold cue
        self.button_hold: bool = False  # entered with the Hold button
        self.hold_started_at: float | None = None
        self.fragments: list[str] = []  # said by the user, not answered yet

    @property
    def is_held(self) -> bool:
        return self.spoken_hold or self.button_hold

    def _clear_holds(self) -> None:
        self.spoken_hold = False
        self.button_hold = False
        self.hold_started_at = None

    def _pending(self) -> str:
        return join_fragments(self.fragments, self.hold_cues, self.release_cues)

    def take_pending(self) -> str | None:
        """Return the unanswered text (cues removed) and forget it."""
        text = self._pending()
        self.fragments.clear()
        return text or None

    def begin_button_hold(self) -> None:
        """The Hold button was switched on. The hold lasts until release_hold()."""
        if not self.is_held:
            self.hold_started_at = time.time()
        self.button_hold = True

    def release_hold(self) -> str | None:
        """End every hold (button pressed again). Returns text still waiting for a reply."""
        self._clear_holds()
        return self.take_pending()

    def check_max_hold_timeout(self) -> bool:
        """True if the current hold has lasted at least max_hold_seconds."""
        if not self.is_held or self.hold_started_at is None:
            return False
        return (time.time() - self.hold_started_at) >= self.max_hold_seconds

    def process_turn(self, turn_text: str) -> TurnResult:
        """Evaluate one finished user turn from the STT stream."""
        text = turn_text.strip()
        if not text:
            decision = TurnDecision.HOLD if self.is_held else TurnDecision.REPLY
            return TurnResult(decision, "", text, "empty turn")

        # A hold that ran too long ends here; the turn is then handled as a normal one.
        expired = self.check_max_hold_timeout()
        if expired:
            self._clear_holds()

        is_hold = is_hold_cue(text, self.hold_cues)
        is_release = is_release_cue(text, self.release_cues)
        has_filler = is_trailing_filler(text, self.fillers)

        if self.is_held:
            if is_hold:
                self.fragments.append(text)
                return TurnResult(TurnDecision.HOLD, "", text, "hold cue repeated while on hold")

            if is_release:
                self._clear_holds()
                joined = self.take_pending() or ""
                return TurnResult(
                    TurnDecision.RELEASE_AND_REPLY, joined, text, "release cue spoken -> hold ended"
                )

            self.fragments.append(text)
            if self.button_hold:
                # The button keeps the hold open until it is pressed again.
                return TurnResult(
                    TurnDecision.HOLD, "", text, "speech kept while the Hold button is on"
                )

            # Spoken hold: real speech ends it.
            self._clear_holds()
            if has_filler:
                return TurnResult(
                    TurnDecision.EXTEND_WAIT, self._pending(), text,
                    "speech after hold ends in a filler -> waiting for more",
                )
            return TurnResult(
                TurnDecision.RELEASE_AND_REPLY, self.take_pending() or "", text,
                "real sentence spoken while on hold -> hold ended",
            )

        if is_hold:
            self.spoken_hold = True
            self.hold_started_at = time.time()
            self.fragments.append(text)
            return TurnResult(TurnDecision.HOLD, "", text, "hold cue -> entering hold")

        self.fragments.append(text)
        if has_filler:
            return TurnResult(
                TurnDecision.EXTEND_WAIT, self._pending(), text,
                "trailing filler -> waiting for more",
            )

        decision = TurnDecision.RELEASE_AND_REPLY if expired else TurnDecision.REPLY
        reason = "hold expired -> reply" if expired else "standard turn"
        return TurnResult(decision, self.take_pending() or text, text, reason)
