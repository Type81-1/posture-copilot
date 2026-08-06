#!/usr/bin/env python3
"""Publish a repeatable posture scenario without a model or camera."""

import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

SCENARIO = [
    ("normal", 0.96, 4),
    ("head_down", 0.89, 8),
    ("normal", 0.94, 4),
    ("too_close", 0.91, 8),
    ("unknown", 0.20, 4),
]


def publish(base_url: str, token: str, payload: dict) -> dict:
    query = f"?{urllib.parse.urlencode({'token': token})}" if token else ""
    url = f"{base_url.rstrip('/')}/api/posture/publish{query}"
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    token = os.environ.get("COPILOT_TOKEN", "")

    try:
        while True:
            for state, confidence, seconds in SCENARIO:
                started = time.monotonic()
                for elapsed in range(seconds):
                    payload = {
                        "type": "posture",
                        "state": state,
                        "confidence": confidence,
                        "duration_s": float(elapsed),
                        "requires_reminder": state in {"head_down", "too_close"} and elapsed >= 5,
                        "source_status": "replay",
                        "metrics": {
                            "head_pitch_deg": 25.0 if state == "head_down" else 5.0,
                            "person_scale": 0.45 if state == "too_close" else 0.28,
                            "landmarks_visible": confidence,
                        },
                    }
                    result = publish(args.base_url, token, payload)
                    print(json.dumps(result, ensure_ascii=False))
                    target = started + elapsed + args.interval
                    time.sleep(max(0.0, target - time.monotonic()))
            if not args.loop:
                return 0
    except (urllib.error.URLError, TimeoutError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            return 130
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
