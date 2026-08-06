import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from extension.posture_guardian.posture_publisher import PosturePublisher


class _Response:
    def __init__(self, body: dict):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.body).encode("utf-8")


class PosturePublisherTests(unittest.TestCase):
    def setUp(self):
        self.event = {
            "type": "posture",
            "timestamp": "2026-08-06T10:00:00Z",
            "state": "head_down",
            "confidence": 0.87,
            "duration_s": 5.0,
            "requires_reminder": True,
            "source_status": "replay",
            "metrics": {},
        }

    @patch("extension.posture_guardian.posture_publisher.urllib.request.urlopen")
    def test_successful_publish_returns_server_response(self, urlopen):
        urlopen.return_value = _Response(self.event)
        publisher = PosturePublisher(token="secret")

        result = publisher.emit(self.event)

        self.assertTrue(result.ok)
        self.assertEqual(result.response, self.event)
        request = urlopen.call_args.args[0]
        self.assertIn("token=secret", request.full_url)

    @patch("extension.posture_guardian.posture_publisher.urllib.request.urlopen")
    def test_network_failure_is_returned_instead_of_raised(self, urlopen):
        urlopen.side_effect = urllib.error.URLError("offline")
        result = PosturePublisher().emit(self.event)

        self.assertFalse(result.ok)
        self.assertIn("offline", result.error)

    def test_local_only_writes_jsonl_without_token(self):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "posture.jsonl"
            publisher = PosturePublisher(token="must-not-leak", log_file=log_file)

            result = publisher.emit(self.event, local_only=True)
            contents = log_file.read_text(encoding="utf-8")

        self.assertTrue(result.ok)
        self.assertIn('"status": "local_only"', contents)
        self.assertNotIn("must-not-leak", contents)


if __name__ == "__main__":
    unittest.main()
