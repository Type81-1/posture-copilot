import unittest

from extension.posture_guardian.posture_rules import PostureRuleEngine


class PostureRuleEngineTests(unittest.TestCase):
    def test_short_abnormal_state_does_not_remind(self):
        engine = PostureRuleEngine(abnormal_after_s=5, reminder_cooldown_s=30)
        engine.evaluate("normal", 0.9, now=0)
        result = engine.evaluate("head_down", 0.9, now=4)
        self.assertFalse(result.requires_reminder)

    def test_persistent_abnormal_state_reminds_once(self):
        engine = PostureRuleEngine(abnormal_after_s=5, reminder_cooldown_s=30)
        engine.evaluate("head_down", 0.9, now=0)
        first = engine.evaluate("head_down", 0.9, now=5)
        second = engine.evaluate("head_down", 0.9, now=6)
        self.assertEqual(first.state, "head_down")
        self.assertTrue(first.requires_reminder)
        self.assertFalse(second.requires_reminder)

    def test_low_confidence_becomes_unknown(self):
        engine = PostureRuleEngine(minimum_confidence=0.55)
        result = engine.evaluate("head_down", 0.2, now=0)
        self.assertEqual(result.state, "unknown")
        self.assertFalse(result.requires_reminder)

    def test_normal_state_requires_recovery_time(self):
        engine = PostureRuleEngine(abnormal_after_s=1, recover_after_s=3)
        engine.evaluate("head_down", 0.9, now=0)
        engine.evaluate("head_down", 0.9, now=1)
        engine.evaluate("normal", 0.9, now=2)
        recovering = engine.evaluate("normal", 0.9, now=4)
        recovered = engine.evaluate("normal", 0.9, now=5)
        self.assertEqual(recovering.state, "head_down")
        self.assertEqual(recovered.state, "normal")


if __name__ == "__main__":
    unittest.main()
