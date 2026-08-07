import unittest

from extension.posture_guardian.recognition_rules import (
    FallRuleEngine,
    SignLanguageTranslator,
    StableGestureFilter,
)


class FallRuleEngineTests(unittest.TestCase):
    def test_fall_is_confirmed_after_persistence_threshold(self):
        engine = FallRuleEngine(confirm_after_s=1, prolonged_after_s=10)
        first = engine.evaluate("fallen", 0.9, motion_score=0.05, now=0)
        confirmed = engine.evaluate("fallen", 0.9, motion_score=0.05, now=1)

        self.assertEqual(first.state, "unknown")
        self.assertEqual(confirmed.state, "fall_detected")
        self.assertTrue(confirmed.requires_attention)

    def test_low_motion_fall_becomes_prolonged_immobility(self):
        engine = FallRuleEngine(confirm_after_s=1, prolonged_after_s=10)
        engine.evaluate("fallen", 0.9, motion_score=0.05, now=0)
        result = engine.evaluate("fallen", 0.9, motion_score=0.05, now=10)

        self.assertEqual(result.state, "prolonged_immobility")
        self.assertEqual(result.duration_s, 10)

    def test_visible_motion_does_not_claim_prolonged_immobility(self):
        engine = FallRuleEngine(confirm_after_s=1, prolonged_after_s=10)
        engine.evaluate("fallen", 0.9, motion_score=0.05, now=0)
        result = engine.evaluate("fallen", 0.9, motion_score=0.7, now=20)

        self.assertEqual(result.state, "fall_detected")

    def test_upright_resets_fall_timer(self):
        engine = FallRuleEngine(confirm_after_s=1, prolonged_after_s=10)
        engine.evaluate("fallen", 0.9, motion_score=0.05, now=0)
        engine.evaluate("upright", 0.9, motion_score=0.4, now=5)
        result = engine.evaluate("fallen", 0.9, motion_score=0.05, now=6)

        self.assertEqual(result.state, "unknown")
        self.assertEqual(result.duration_s, 0)

    def test_unreliable_observation_resets_fall_timer(self):
        engine = FallRuleEngine(confirm_after_s=1, prolonged_after_s=10)
        engine.evaluate("fallen", 0.9, motion_score=0.05, now=0)
        hidden = engine.evaluate("unknown", 0.0, motion_score=None, now=20)
        visible_again = engine.evaluate("fallen", 0.9, motion_score=0.05, now=21)

        self.assertEqual(hidden.state, "unknown")
        self.assertEqual(visible_again.state, "unknown")
        self.assertEqual(visible_again.duration_s, 0)


class SignLanguageTranslatorTests(unittest.TestCase):
    def test_known_high_confidence_gesture_is_translated(self):
        result = SignLanguageTranslator().translate("help", 0.91, "replay")

        self.assertEqual(result.state, "recognized")
        self.assertEqual(result.translated_text, "我需要帮助")

    def test_unknown_or_low_confidence_gesture_returns_no_text(self):
        translator = SignLanguageTranslator()
        for gesture, confidence in (("custom", 0.9), ("hello", 0.2)):
            with self.subTest(gesture=gesture, confidence=confidence):
                result = translator.translate(gesture, confidence)
                self.assertEqual(result.state, "unknown")
                self.assertEqual(result.translated_text, "")

    def test_stability_filter_suppresses_unstable_and_duplicate_results(self):
        gesture_filter = StableGestureFilter(stable_frames=2, repeat_after_s=3)

        self.assertEqual(gesture_filter.evaluate("help", now=0), "")
        self.assertEqual(gesture_filter.evaluate("help", now=1), "help")
        self.assertEqual(gesture_filter.evaluate("help", now=2), "")
        self.assertEqual(gesture_filter.evaluate("help", now=4), "help")


if __name__ == "__main__":
    unittest.main()
