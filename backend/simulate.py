"""Simulate recognition events to drive the backend and frontend in demo mode.

Reads scenarios from a JSON file (default: scenarios.json). To customize the demo
flow, edit that file -- no Python changes needed.

Usage:
    python simulate.py [--scenario scenarios.json] [--base-url http://127.0.0.1:8000] [--interval 2.0]
"""
import argparse
import json
import os
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone


def load_scenarios(path: str) -> dict:
    """Load scenario data from a JSON file. Falls back to built-in defaults if file missing."""
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    print(f"[WARN] Scenario file not found: {path}. Using built-in defaults.")
    # Minimal built-in defaults so the script still works without the JSON file
    return {
        "posture": [{"state": "normal", "confidence": 0.95, "duration_s": 0.0, "requires_reminder": False}],
        "fall":    [{"state": "upright", "confidence": 0.96, "duration_s": 0.0, "requires_attention": False, "metrics": {}}],
        "sign_language": [{"gesture": "hello", "state": "recognized", "confidence": 0.93}],
    }


def post_event(base_url: str, path: str, payload: dict) -> dict | None:
    """Send a JSON POST to the backend. Returns parsed JSON on success, None on failure."""
    url = f"{base_url}{path}"
    data = json.dumps(payload, default=str).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"  [ERROR] POST {path} -> {e.code}: {body}")
        return None
    except Exception as e:
        print(f"  [ERROR] POST {path} -> {type(e).__name__}: {e}")
        return None


def get_json(base_url: str, path: str) -> dict | None:
    """Simple GET helper for reading current state from the backend."""
    url = f"{base_url}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        print(f"  [WARN] GET  {path} -> {e.code}: {body}")
        return None


def run(base_url: str, interval: float, scenario_file: str) -> None:
    """Main loop: cycles through JSON scenarios, POSTs to backend, prints summary. Ctrl+C to stop."""
    scenarios = load_scenarios(scenario_file)
    posture_list = scenarios.get("posture", [])
    fall_list = scenarios.get("fall", [])
    sign_list = scenarios.get("sign_language", [])

    if not posture_list or not fall_list or not sign_list:
        print("[ERROR] Scenario file must contain posture, fall, and sign_language arrays.")
        return

    print(f"Simulator starting -> {base_url}")
    print(f"Scenarios from: {scenario_file}")
    print(f"Posture scenes: {len(posture_list)}, Fall scenes: {len(fall_list)}, Sign scenes: {len(sign_list)}")
    print("Press Ctrl+C to stop.\n")

    pi = fi = si = 0

    try:
        while True:
            now = datetime.now(timezone.utc).isoformat()

            # --- Posture ---
            ps = posture_list[pi]
            pi = (pi + 1) % len(posture_list)
            result = post_event(base_url, "/api/posture/publish", {
                "timestamp": now,
                "state": ps["state"],
                "confidence": ps["confidence"],
                "duration_s": ps["duration_s"],
                "requires_reminder": ps["requires_reminder"],
                "source_status": "replay",
            })
            if result is None:
                time.sleep(interval)
                continue
            print(f"[posture]  {ps['state']:20s} conf={ps['confidence']:.2f} dur={ps['duration_s']:.1f}s")

            # --- Fall ---
            fs = fall_list[fi]
            fi = (fi + 1) % len(fall_list)
            result = post_event(base_url, "/api/recognition/fall/publish", {
                "timestamp": now,
                "state": fs["state"],
                "confidence": fs["confidence"],
                "duration_s": fs["duration_s"],
                "requires_attention": fs["requires_attention"],
                "source_status": "replay",
                "metrics": fs.get("metrics", {}),
            })
            if result is None:
                time.sleep(interval)
                continue
            print(f"[fall]     {fs['state']:20s} conf={fs['confidence']:.2f} dur={fs['duration_s']:.1f}s attn={fs['requires_attention']}")

            # --- Sign Language ---
            ss = sign_list[si]
            si = (si + 1) % len(sign_list)
            result = post_event(base_url, "/api/recognition/sign-language/publish", {
                "timestamp": now,
                "state": ss["state"],
                "gesture": ss["gesture"],
                "confidence": ss["confidence"],
                "source_status": "replay",
            })
            if result is None:
                time.sleep(interval)
                continue
            print(f"[sign]     {ss['gesture']:20s} state={ss['state']:15s} conf={ss['confidence']:.2f}")

            # --- Summary ---
            summary = get_json(base_url, "/api/recognition/current")
            if summary:
                print(f"  >> Summary: {summary.get('summary_text', 'N/A')}")
            print()

            time.sleep(interval)

    except KeyboardInterrupt:
        print("\nSimulator stopped.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate recognition events from JSON scenarios")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--scenario", default="scenarios.json", help="Path to JSON scenario file")
    args = parser.parse_args()
    run(args.base_url, args.interval, args.scenario)
