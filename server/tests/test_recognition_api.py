import asyncio
import unittest

from pydantic import ValidationError

from server.app import recognition


class RecognitionApiTests(unittest.TestCase):
    def setUp(self):
        recognition.reset_recognition()

    def test_fall_publish_updates_snapshot(self):
        event = recognition.FallEvent(
            state="fall_detected",
            confidence=0.91,
            duration_s=2.0,
            requires_attention=True,
            source_status="replay",
            metrics={"motion_score": 0.05, "body_angle_deg": 80.0},
        )
        result = asyncio.run(recognition.publish_fall(event))

        self.assertEqual(result["state"], "fall_detected")
        self.assertTrue(recognition.snapshot()["fall"]["requires_attention"])

    def test_sign_language_publish_only_stores_translation(self):
        event = recognition.SignLanguageEvent(
            state="recognized",
            gesture="help",
            translated_text="我需要帮助",
            confidence=0.9,
            source_status="replay",
        )
        result = asyncio.run(recognition.publish_sign_language(event))

        self.assertEqual(result["translated_text"], "我需要帮助")
        self.assertNotIn("action", result)

    def test_invalid_confidence_is_rejected(self):
        with self.assertRaises(ValidationError):
            recognition.FallEvent(state="upright", confidence=1.2)


if __name__ == "__main__":
    unittest.main()
