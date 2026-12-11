"""Unit tests for the turn manager text rules and state machine (Sub-Task 4).

Run: .venv/bin/python test_turn_manager.py
"""

import sys
import time
import unittest
from pathlib import Path

_TUTOR_ROOT = Path(__file__).resolve().parent
if str(_TUTOR_ROOT) not in sys.path:
    sys.path.insert(0, str(_TUTOR_ROOT))

from agent.turn_manager import (  # noqa: E402
    TurnDecision,
    TurnManager,
    is_hold_cue,
    is_release_cue,
    is_trailing_filler,
    join_fragments,
    normalize_text,
    strip_accents,
)
from config import config  # noqa: E402

HOLD = config.turn_manager.hold_cues
RELEASE = config.turn_manager.release_cues
FILLERS = config.turn_manager.fillers


def make_tm(**kw) -> TurnManager:
    return TurnManager(hold_cues=HOLD, release_cues=RELEASE, fillers=FILLERS, **kw)


class TestNormalization(unittest.TestCase):
    def test_strip_accents(self):
        self.assertEqual(strip_accents("déjame pensar"), "dejame pensar")
        self.assertEqual(strip_accents("ya terminé"), "ya termine")

    def test_normalize_text(self):
        self.assertEqual(normalize_text("¡Un momento, por favor!"), "un momento por favor")
        self.assertEqual(normalize_text("  Déjame   pensar... "), "dejame pensar")
        self.assertEqual(normalize_text("¿Listo?"), "listo")


class TestHoldCues(unittest.TestCase):
    def test_whole_turn_cues_are_holds(self):
        for phrase in [
            "un momento", "Un momento.", "UN MOMENTO", "un momento...", "¡Un momento!",
            "un momentito", "dame un momento", "espera un momento", "espérame un momento",
            "esperame un momento", "déjame pensar", "dejame pensar", "Déjame pensar...",
            "estoy pensando", "Estoy pensando.", "Un momento, por favor.", "Eh, un momento",
            "un momento por favor",
        ]:
            with self.subTest(phrase=phrase):
                self.assertTrue(is_hold_cue(phrase, HOLD))

    def test_cue_words_inside_real_sentences_are_not_holds(self):
        for phrase in [
            "Hace un momento comí tacos.",
            "Espero un momento para comer.",
            "Estoy pensando en mi familia.",
            "Estoy pensando en comprar una chamarra",
            "Un momento antes de salir tomé café",
            "Espera un momento, déjame ver",
            "hola", "buenos días", "yo quiero un café", "", "   ",
        ]:
            with self.subTest(phrase=phrase):
                self.assertFalse(is_hold_cue(phrase, HOLD))


class TestReleaseCues(unittest.TestCase):
    def test_standalone_release(self):
        for phrase in ["ya", "Ya.", "¡Ya!", "YA", "listo", "¡Listo!", "ya terminé", "Ya quedó."]:
            with self.subTest(phrase=phrase):
                self.assertTrue(is_release_cue(phrase, RELEASE))

    def test_embedded_release_words_are_not_releases(self):
        for phrase in [
            "ya voy al mercado", "ya tengo hambre", "ya terminé mi tarea de español",
            "no estoy listo", "estoy listo para la lección", "listo para ordenar", "",
        ]:
            with self.subTest(phrase=phrase):
                self.assertFalse(is_release_cue(phrase, RELEASE))


class TestFillers(unittest.TestCase):
    def test_trailing_fillers(self):
        for phrase in [
            "Yo quiero este...", "Yo voy a la tienda, eh", "Me gusta mucho, o sea", "Pues...",
            "Mmm...", "Bueno...", "Este...", "Quiero comprar pan y...", "A ver...",
        ]:
            with self.subTest(phrase=phrase):
                self.assertTrue(is_trailing_filler(phrase, FILLERS))

    def test_finished_sentences_are_not_fillers(self):
        for phrase in [
            "Hola, buenos días.", "Yo quiero comprar pan.", "Tengo tres hermanos.",
            "¿Dónde está el baño?", "Buenos días, maestro.", "Me gusta este café.",
        ]:
            with self.subTest(phrase=phrase):
                self.assertFalse(is_trailing_filler(phrase, FILLERS))


class TestJoinFragments(unittest.TestCase):
    def test_cue_only_fragments_are_dropped(self):
        self.assertEqual(
            join_fragments(["Un momento.", "Quiero una manzana.", "Listo."], HOLD, RELEASE),
            "Quiero una manzana.",
        )

    def test_words_inside_real_sentences_are_kept(self):
        sentence = "Yo ya tengo hambre y estoy listo para comer"
        self.assertEqual(join_fragments(["Un momento.", sentence], HOLD, RELEASE), sentence)

    def test_fragments_are_joined_in_order(self):
        self.assertEqual(
            join_fragments(["Quiero un café.", "Y un pan."], HOLD, RELEASE),
            "Quiero un café. Y un pan.",
        )


class TestScenarios(unittest.TestCase):
    def test_spoken_hold_then_sentence_replies_once_with_the_sentence(self):
        tm = make_tm()
        r1 = tm.process_turn("Un momento.")
        self.assertEqual(r1.decision, TurnDecision.HOLD)
        self.assertTrue(tm.is_held)
        r2 = tm.process_turn("Quiero una mesa para dos personas.")
        self.assertEqual(r2.decision, TurnDecision.RELEASE_AND_REPLY)
        self.assertEqual(r2.text, "Quiero una mesa para dos personas.")
        self.assertFalse(tm.is_held)
        self.assertEqual(tm.fragments, [])

    def test_sentence_with_ya_and_listo_after_hold_is_not_damaged(self):
        tm = make_tm()
        tm.process_turn("Un momento.")
        r = tm.process_turn("Yo ya tengo hambre y estoy listo para comer.")
        self.assertEqual(r.text, "Yo ya tengo hambre y estoy listo para comer.")

    def test_ordinary_sentences_with_cue_words_are_answered(self):
        for s in ["Hace un momento comí tacos.", "Estoy pensando en mi familia."]:
            with self.subTest(s=s):
                tm = make_tm()
                r = tm.process_turn(s)
                self.assertEqual(r.decision, TurnDecision.REPLY)
                self.assertEqual(r.text, s)
                self.assertFalse(tm.is_held)

    def test_release_word_ends_a_spoken_hold(self):
        tm = make_tm()
        tm.process_turn("Déjame pensar...")
        r = tm.process_turn("listo")
        self.assertEqual(r.decision, TurnDecision.RELEASE_AND_REPLY)
        self.assertEqual(r.text, "")  # nothing was said besides the cues
        self.assertFalse(tm.is_held)

    def test_ya_outside_a_hold_is_an_ordinary_turn(self):
        tm = make_tm()
        r = tm.process_turn("Ya.")
        self.assertEqual(r.decision, TurnDecision.REPLY)

    def test_button_hold_keeps_collecting_until_released(self):
        tm = make_tm()
        tm.begin_button_hold()
        self.assertTrue(tm.is_held)
        for s in ["Yo quiero un café.", "Y también un pan."]:
            r = tm.process_turn(s)
            self.assertEqual(r.decision, TurnDecision.HOLD)
            self.assertTrue(tm.is_held)
        self.assertEqual(tm.release_hold(), "Yo quiero un café. Y también un pan.")
        self.assertFalse(tm.is_held)
        self.assertEqual(tm.fragments, [])
        self.assertEqual(tm.process_turn("Hola.").decision, TurnDecision.REPLY)

    def test_button_hold_released_with_nothing_said(self):
        tm = make_tm()
        tm.begin_button_hold()
        self.assertIsNone(tm.release_hold())

    def test_release_word_ends_a_button_hold_too(self):
        tm = make_tm()
        tm.begin_button_hold()
        tm.process_turn("Quiero un taco.")
        r = tm.process_turn("listo")
        self.assertEqual(r.decision, TurnDecision.RELEASE_AND_REPLY)
        self.assertEqual(r.text, "Quiero un taco.")
        self.assertFalse(tm.is_held)

    def test_button_off_after_spoken_cue_leaves_no_stale_text(self):
        tm = make_tm()
        tm.process_turn("Un momento.")
        self.assertIsNone(tm.release_hold())
        self.assertEqual(tm.fragments, [])

    def test_trailing_filler_waits_and_text_is_kept_for_the_next_turn(self):
        tm = make_tm()
        r1 = tm.process_turn("Yo quiero este...")
        self.assertEqual(r1.decision, TurnDecision.EXTEND_WAIT)
        self.assertEqual(r1.text, "Yo quiero este...")
        r2 = tm.process_turn("un café, por favor.")
        self.assertEqual(r2.decision, TurnDecision.REPLY)
        self.assertEqual(r2.text, "Yo quiero este... un café, por favor.")
        self.assertEqual(tm.fragments, [])

    def test_filler_timer_takes_the_pending_text_once(self):
        tm = make_tm()
        tm.process_turn("Pues...")
        self.assertEqual(tm.take_pending(), "Pues...")
        self.assertIsNone(tm.take_pending())

    def test_filler_after_a_spoken_hold_does_not_leave_the_hold_on(self):
        tm = make_tm()
        tm.process_turn("Un momento.")
        r = tm.process_turn("Quiero este...")
        self.assertEqual(r.decision, TurnDecision.EXTEND_WAIT)
        self.assertFalse(tm.is_held)
        self.assertEqual(r.text, "Quiero este...")
        r2 = tm.process_turn("un taco.")
        self.assertEqual(r2.decision, TurnDecision.REPLY)
        self.assertEqual(r2.text, "Quiero este... un taco.")

    def test_max_hold_expired_turn_is_answered_normally(self):
        tm = make_tm(max_hold_seconds=5.0)
        tm.process_turn("Un momento.")
        tm.hold_started_at = time.time() - 10.0
        self.assertTrue(tm.check_max_hold_timeout())
        r = tm.process_turn("Hola, buenos días.")
        self.assertEqual(r.decision, TurnDecision.RELEASE_AND_REPLY)
        self.assertEqual(r.text, "Hola, buenos días.")
        self.assertFalse(tm.is_held)

    def test_max_hold_applies_to_the_button_hold(self):
        tm = make_tm(max_hold_seconds=5.0)
        tm.begin_button_hold()
        tm.process_turn("Quiero un taco.")
        tm.hold_started_at = time.time() - 10.0
        r = tm.process_turn("Y una soda.")
        self.assertEqual(r.decision, TurnDecision.RELEASE_AND_REPLY)
        self.assertEqual(r.text, "Quiero un taco. Y una soda.")
        self.assertFalse(tm.is_held)

    def test_empty_turn(self):
        tm = make_tm()
        self.assertEqual(tm.process_turn("  ").decision, TurnDecision.REPLY)
        tm.begin_button_hold()
        self.assertEqual(tm.process_turn("").decision, TurnDecision.HOLD)


if __name__ == "__main__":
    unittest.main()
