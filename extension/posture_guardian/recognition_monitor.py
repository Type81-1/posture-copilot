#!/usr/bin/env python3
"""Run simulated or MediaPipe recognition and publish all three feature events."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from .posture_rules import PostureRuleEngine
    from .recognition_rules import FallRuleEngine, SignLanguageTranslator, StableGestureFilter
    from .vision_adapter import MediaPipeVisionAdapter
except ImportError:
    from posture_rules import PostureRuleEngine
    from recognition_rules import FallRuleEngine, SignLanguageTranslator, StableGestureFilter
    from vision_adapter import MediaPipeVisionAdapter


class EventPublisher:
    def __init__(self, base_url: str, token: str = "", timeout_s: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_s = timeout_s

    def publish(self, path: str, event: dict) -> dict:
        query = f"?{urllib.parse.urlencode({'token': self.token})}" if self.token else ""
        request = urllib.request.Request(
            f"{self.base_url}/api/{path.lstrip('/')}{query}",
            data=json.dumps(event).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            return json.loads(response.read().decode("utf-8"))


class RecognitionRuntime:
    def __init__(self, demo_thresholds: bool = False) -> None:
        self.posture = PostureRuleEngine(abnormal_after_s=2.0 if demo_thresholds else 5.0)
        self.fall = FallRuleEngine(
            confirm_after_s=1.0,
            prolonged_after_s=5.0 if demo_thresholds else 30.0,
        )
        self.sign = SignLanguageTranslator()
        self.gesture_filter = StableGestureFilter(stable_frames=3, repeat_after_s=3.0)

    def events(self, inference, source_status: str, now: float | None = None) -> list[tuple[str, dict]]:
        posture = self.posture.evaluate(
            inference.posture_state,
            inference.posture_confidence,
            metrics=inference.posture_metrics,
            source_status=source_status,
            now=now,
        ).as_event()
        fall = self.fall.evaluate(
            inference.fall_state,
            inference.fall_confidence,
            motion_score=inference.fall_motion_score,
            metrics=inference.fall_metrics,
            source_status=source_status,
            now=now,
        ).as_event()
        stable_gesture = self.gesture_filter.evaluate(inference.gesture, now=now)
        sign = self.sign.translate(
            stable_gesture,
            inference.gesture_confidence,
            source_status=source_status,
        ).as_event()
        events = [
            ("posture/publish", posture),
            ("recognition/fall/publish", fall),
        ]
        # Keep the last useful translation in the backend instead of replacing
        # it with an unknown event on every frame where the hand is at rest.
        if sign["state"] == "recognized":
            events.append(("recognition/sign-language/publish", sign))
        return events


def _simulated_frames():
    from types import SimpleNamespace

    scenario = [
        ("normal", "upright", 0.45, "", 4),
        ("head_down", "upright", 0.35, "hello", 7),
        ("normal", "fallen", 0.04, "help", 8),
        ("normal", "upright", 0.5, "stop", 4),
    ]
    for posture, fall, motion, gesture, seconds in scenario:
        for _ in range(seconds):
            yield SimpleNamespace(
                posture_state=posture,
                posture_confidence=0.91,
                posture_metrics={"landmarks_visible": 0.91, "person_scale": 0.42},
                fall_state=fall,
                fall_confidence=0.92,
                fall_motion_score=motion,
                fall_metrics={"body_angle_deg": 80.0 if fall == "fallen" else 8.0},
                gesture=gesture,
                gesture_confidence=0.9 if gesture else 0.0,
            )


def _emit(publisher: EventPublisher, events: list[tuple[str, dict]], local_only: bool) -> None:
    for path, event in events:
        try:
            result = event if local_only else publisher.publish(path, event)
            print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            print(json.dumps({"path": path, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)


def run_simulation(args, publisher: EventPublisher) -> int:
    runtime = RecognitionRuntime(demo_thresholds=True)
    simulated_now = 0.0
    while True:
        for inference in _simulated_frames():
            _emit(publisher, runtime.events(inference, "replay", simulated_now), args.local_only)
            simulated_now += 1.0
            if args.interval:
                time.sleep(args.interval)
        if not args.loop:
            return 0


def run_video(args, publisher: EventPublisher) -> int:
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError("OpenCV is not installed; install the extension requirements") from exc
    source = int(args.source) if args.source.isdigit() else args.source
    capture = cv2.VideoCapture(source)
    if not capture.isOpened():
        raise RuntimeError(f"could not open video source: {args.source}")
    adapter = MediaPipeVisionAdapter()
    runtime = RecognitionRuntime(demo_thresholds=args.demo_thresholds)
    frame_interval = 1.0 / args.analysis_fps
    next_frame_at = 0.0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                if args.loop and not args.source.isdigit():
                    capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                return 0
            current = time.monotonic()
            if current < next_frame_at:
                continue
            next_frame_at = current + frame_interval
            inference = adapter.infer(frame)
            source_status = "live" if args.source.isdigit() else "replay"
            _emit(publisher, runtime.events(inference, source_status, current), args.local_only)
            if args.preview:
                cv2.imshow("Posture Copilot Recognition", frame)
                if cv2.waitKey(1) & 0xFF in (27, ord("q")):
                    return 0
    finally:
        adapter.close()
        capture.release()
        if args.preview:
            cv2.destroyAllWindows()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--simulate", action="store_true")
    mode.add_argument("--source", help="camera index such as 0, video path or stream URL")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", default=os.environ.get("COPILOT_TOKEN", ""))
    parser.add_argument("--analysis-fps", type=float, default=5.0)
    parser.add_argument("--interval", type=float, default=0.25)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--demo-thresholds", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.analysis_fps <= 0 or args.interval < 0:
        print("analysis FPS must be positive and interval non-negative", file=sys.stderr)
        return 2
    publisher = EventPublisher(args.base_url, args.token)
    try:
        return run_simulation(args, publisher) if args.simulate else run_video(args, publisher)
    except (RuntimeError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            return 130
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
