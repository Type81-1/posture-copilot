import math
import unittest

from extension.posture_guardian.posture_rules import PostureRuleEngine


class PostureRuleEngineTests(unittest.TestCase):
    def test_abnormal_boundary_is_five_seconds(self):
        engine = PostureRuleEngine()
        engine.evaluate("head_down", 0.9, now=0)

        before = engine.evaluate("head_down", 0.9, now=4.99)
        at_boundary = engine.evaluate("head_down", 0.9, now=5)

        self.assertFalse(before.requires_reminder)
        self.assertEqual(before.state, "unknown")
        self.assertTrue(at_boundary.requires_reminder)
        self.assertEqual(at_boundary.state, "head_down")

    def test_reminder_cooldown_boundary_is_thirty_seconds(self):
        engine = PostureRuleEngine()
        engine.evaluate("head_down", 0.9, now=0)
        first = engine.evaluate("head_down", 0.9, now=5)
        before = engine.evaluate("head_down", 0.9, now=34.99)
        at_boundary = engine.evaluate("head_down", 0.9, now=35)

        self.assertTrue(first.requires_reminder)
        self.assertFalse(before.requires_reminder)
        self.assertTrue(at_boundary.requires_reminder)

    def test_pause_suppresses_reminders_and_resume_restores_them(self):
        engine = PostureRuleEngine()
        engine.evaluate("too_close", 0.9, now=0)
        engine.set_paused(True)
        paused = engine.evaluate("too_close", 0.9, now=5)
        engine.set_paused(False)
        resumed = engine.evaluate("too_close", 0.9, now=6)

        self.assertFalse(paused.requires_reminder)
        self.assertTrue(resumed.requires_reminder)

    def test_normal_state_requires_three_second_recovery(self):
        engine = PostureRuleEngine(abnormal_after_s=1)
        engine.evaluate("head_down", 0.9, now=0)
        engine.evaluate("head_down", 0.9, now=1)
        engine.evaluate("normal", 0.9, now=2)

        before = engine.evaluate("normal", 0.9, now=4.99)
        recovered = engine.evaluate("normal", 0.9, now=5)

        self.assertEqual(before.state, "head_down")
        self.assertEqual(recovered.state, "normal")
        self.assertFalse(recovered.requires_reminder)

    def test_low_invalid_and_nan_confidence_become_unknown(self):
        for confidence in (0.2, "bad", math.nan):
            with self.subTest(confidence=confidence):
                result = PostureRuleEngine().evaluate("head_down", confidence, now=0)
                self.assertEqual(result.state, "unknown")
                self.assertFalse(result.requires_reminder)

    def test_unavailable_or_invalid_source_becomes_unknown(self):
        for source in ("unavailable", "broken"):
            with self.subTest(source=source):
                result = PostureRuleEngine().evaluate(
                    "head_down", 0.9, source_status=source, now=0
                )
                self.assertEqual(result.state, "unknown")
                self.assertEqual(result.source_status, "unavailable")
                self.assertFalse(result.requires_reminder)

    def test_invalid_state_becomes_unknown(self):
        result = PostureRuleEngine().evaluate("slouching", 0.9, now=0)
        self.assertEqual(result.state, "unknown")
        self.assertFalse(result.requires_reminder)

    def test_switching_abnormal_type_restarts_persistence_timer(self):
        engine = PostureRuleEngine()
        engine.evaluate("head_down", 0.9, now=0)
        engine.evaluate("head_down", 0.9, now=5)
        switched = engine.evaluate("too_close", 0.9, now=6)
        before = engine.evaluate("too_close", 0.9, now=10.99)
        persisted = engine.evaluate("too_close", 0.9, now=11)

        self.assertEqual(switched.duration_s, 0)
        self.assertFalse(switched.requires_reminder)
        self.assertFalse(before.requires_reminder)
        self.assertEqual(persisted.state, "too_close")

    def test_event_matches_frozen_contract(self):
        decision = PostureRuleEngine(abnormal_after_s=0).evaluate(
            "head_down",
            0.87,
            metrics={"head_pitch_deg": 23.5},
            source_status="replay",
            now=0,
        )
        event = decision.as_event()

        self.assertEqual(
            set(event),
            {
                "type",
                "timestamp",
                "state",
                "confidence",
                "duration_s",
                "requires_reminder",
                "source_status",
                "metrics",
            },
        )
        self.assertEqual(event["type"], "posture")

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            PostureRuleEngine(abnormal_after_s=-1)
        with self.assertRaises(ValueError):
            PostureRuleEngine(minimum_confidence=1.1)


if __name__ == "__main__":
    unittest.main()
