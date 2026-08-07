#!/usr/bin/env python3
"""Small dependency-free CLI used by the drone-copilot agent skill."""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
BATTERY_FLOOR_V = 3.5


def _url(path: str) -> str:
    base = os.environ.get("COPILOT_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    token = os.environ.get("COPILOT_TOKEN", "")
    query = f"?{urllib.parse.urlencode({'token': token})}" if token else ""
    return f"{base}/api/{path.lstrip('/')}{query}"


def _request(path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        _url(path),
        data=data,
        method="GET" if data is None else "POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body)
        except json.JSONDecodeError:
            detail = body
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"copilot API unavailable: {exc}") from exc


def _command_payload(args: argparse.Namespace) -> dict:
    payload = {"action": args.action}
    if args.action == "takeoff":
        payload["height"] = args.height
    elif args.action == "move":
        payload.update(vx=args.vx, vy=args.vy, vz=args.vz, yawrate=args.yawrate)
    elif args.action in {"up", "down", "forward", "back", "left", "right"}:
        payload["distance"] = args.distance
    return payload


def _takeoff_preflight() -> dict | None:
    status = _request("copilot/status")
    if not status.get("gate", {}).get("enabled"):
        return {"delivered": False, "action": "takeoff", "reason": "flight_gate_off"}
    voltage = (status.get("telemetry", {}).get("battery") or {}).get("voltage")
    try:
        low_battery = float(voltage) < BATTERY_FLOOR_V
    except (TypeError, ValueError):
        low_battery = False
    if low_battery:
        return {
            "delivered": False,
            "action": "takeoff",
            "reason": "battery_below_floor",
            "battery_voltage": voltage,
            "battery_floor_voltage": BATTERY_FLOOR_V,
        }
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Query and command the AI flight copilot API")
    subparsers = parser.add_subparsers(dest="operation", required=True)
    subparsers.add_parser("status", help="show gate, link, telemetry and stream status")
    subparsers.add_parser("posture", help="show the latest Posture Guardian event")
    subparsers.add_parser("fall", help="show the latest fall-detection event")
    subparsers.add_parser("sign-language", help="show the latest translated gesture")
    subparsers.add_parser("recognition", help="show all non-posture recognition events")

    mission = subparsers.add_parser("mission", help="control a high-level observation mission")
    mission.add_argument(
        "action",
        choices=["start", "pause", "resume", "return", "land", "abort"],
    )
    mission.add_argument("--mode", choices=["dry_run", "real"], default="dry_run")
    mission.add_argument("--pattern", choices=["segmented_arc"], default="segmented_arc")

    command = subparsers.add_parser("command", help="send one validated flight command")
    command.add_argument(
        "action",
        choices=[
            "takeoff", "land", "stop", "estop", "move",
            "up", "down", "forward", "back", "left", "right",
        ],
    )
    command.add_argument("--height", type=float, default=0.5)
    command.add_argument("--distance", type=float, default=0.2)
    command.add_argument("--vx", type=float, default=0.0)
    command.add_argument("--vy", type=float, default=0.0)
    command.add_argument("--vz", type=float, default=0.0)
    command.add_argument("--yawrate", type=float, default=0.0)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.operation == "status":
            result = _request("copilot/status")
        elif args.operation == "posture":
            result = _request("posture/current")
        elif args.operation == "fall":
            result = _request("recognition/fall/current")
        elif args.operation == "sign-language":
            result = _request("recognition/sign-language/current")
        elif args.operation == "recognition":
            result = _request("recognition/current")
        elif args.operation == "mission":
            result = _request(
                "copilot/mission",
                {"action": args.action, "mode": args.mode, "pattern": args.pattern},
            )
        else:
            result = _takeoff_preflight() if args.action == "takeoff" else None
            if result is None:
                result = _request("copilot/command", _command_payload(args))
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        return 0 if result.get("delivered", True) else 2
    except RuntimeError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
