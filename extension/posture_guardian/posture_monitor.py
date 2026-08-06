#!/usr/bin/env python3
"""Vision entry point reserved for the B1-B3 team members.

The shared starter deliberately keeps model-specific logic behind this small
interface. Replace ``infer_raw_state`` with YOLO11n-pose keypoint processing;
keep the returned fields and the PostureRuleEngine contract stable.
"""

import argparse
import json

from posture_rules import PostureRuleEngine


def infer_raw_state(frame) -> tuple[str, float, dict]:
    """Return raw_state, confidence and metrics for one newest video frame."""
    raise NotImplementedError("B2/B3: connect YOLO11n-pose and calibrated metrics")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", default="http://127.0.0.1:8082/stream")
    parser.add_argument("--analysis-fps", type=float, default=5.0)
    parser.parse_args()
    engine = PostureRuleEngine()
    print(
        json.dumps(
            {
                "status": "starter_ready",
                "next": "implement infer_raw_state and publish decisions",
                "states": ["normal", "head_down", "too_close", "unknown"],
                "engine": engine.__class__.__name__,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
