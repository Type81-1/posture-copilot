#!/usr/bin/env python3
"""Apply B4 reminder rules and publish frozen posture events."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from .posture_rules import PostureRuleEngine
except ImportError:  # Support direct execution from the repository root.
    from posture_rules import PostureRuleEngine


SIMULATION = (
    ("normal", 0.96, 4),
    ("head_down", 0.89, 8),
    ("normal", 0.94, 4),
    ("too_close", 0.91, 8),
    ("unknown", 0.20, 4),
)


@dataclass(frozen=True)
class PublishResult:
    ok: bool
    event: dict
    response: dict | None = None
    error: str = ""


class PosturePublisher:
    """Publish events without allowing a transient HTTP failure to stop inference."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        token: str = "",
        timeout_s: float = 5.0,
        log_file: str | Path | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout_s = timeout_s
        self.log_file = Path(log_file) if log_file else None

    @property
    def publish_url(self) -> str:
        query = f"?{urllib.parse.urlencode({'token': self.token})}" if self.token else ""
        return f"{self.base_url}/api/posture/publish{query}"

    def _write_log(self, record: dict) -> None:
        if self.log_file is None:
            return
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        with self.log_file.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")

    def emit(self, event: dict, local_only: bool = False) -> PublishResult:
        if local_only:
            result = PublishResult(ok=True, event=event, response=event)
            self._write_log({"status": "local_only", "event": event})
            return result

        request = urllib.request.Request(
            self.publish_url,
            data=json.dumps(event).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                body = json.loads(response.read().decode("utf-8"))
            result = PublishResult(ok=True, event=event, response=body)
            self._write_log({"status": "published", "event": event})
            return result
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            error = str(exc)
            result = PublishResult(ok=False, event=event, error=error)
            self._write_log({"status": "publish_failed", "error": error, "event": event})
            return result


def simulated_inputs():
    for state, confidence, seconds in SIMULATION:
        for elapsed in range(seconds):
            metrics = {
                "head_pitch_deg": 25.0 if state == "head_down" else 5.0,
                "person_scale": 0.45 if state == "too_close" else 0.28,
                "landmarks_visible": confidence,
            }
            yield state, confidence, metrics, float(elapsed)


def run_simulation(
    publisher: PosturePublisher,
    interval_s: float,
    loop: bool,
    local_only: bool,
) -> int:
    engine = PostureRuleEngine()
    simulated_now = 0.0
    while True:
        for state, confidence, metrics, _ in simulated_inputs():
            decision = engine.evaluate(
                state,
                confidence,
                metrics=metrics,
                source_status="replay",
                now=simulated_now,
            )
            result = publisher.emit(decision.as_event(), local_only=local_only)
            print(
                json.dumps(
                    result.response if result.ok else {"error": result.error, "event": result.event},
                    ensure_ascii=False,
                )
            )
            simulated_now += 1.0
            if interval_s:
                time.sleep(interval_s)
        if not loop:
            return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate", action="store_true", help="use repeatable fake B3 states")
    parser.add_argument("--local-only", action="store_true", help="log and print without HTTP")
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--token", default=os.environ.get("COPILOT_TOKEN", ""))
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--log-file", default="logs/posture_guardian.jsonl")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.simulate:
        print("B1-B3 adapter is not connected; use --simulate for independent B4 testing.", file=sys.stderr)
        return 2
    if args.interval < 0 or args.timeout <= 0:
        print("--interval must be non-negative and --timeout must be positive", file=sys.stderr)
        return 2
    publisher = PosturePublisher(
        base_url=args.base_url,
        token=args.token,
        timeout_s=args.timeout,
        log_file=args.log_file,
    )
    try:
        return run_simulation(publisher, args.interval, args.loop, args.local_only)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
