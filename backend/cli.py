"""CLI query tool for the recognition backend. Compatible with Copilot.

Usage:
    python cli.py posture              # Get current posture
    python cli.py fall                 # Get current fall status
    python cli.py sign                 # Get latest sign language result
    python cli.py summary              # Get unified summary
    python cli.py posture --history    # Get posture event history
    python cli.py summary --text-only  # Print summary text only

The tool returns structured JSON by default; use --text-only for human-readable output.
"""
import argparse
import json
import sys
import urllib.request
import urllib.error

BASE_URL = "http://127.0.0.1:8000"

# -- CLI command to API path mappings --
ENDPOINTS = {
    "posture": "/api/posture/current",
    "fall":    "/api/recognition/fall/current",
    "sign":    "/api/recognition/sign-language/current",
    "summary": "/api/recognition/current",
}

HISTORY_ENDPOINTS = {
    "posture": "/api/posture/history?limit=20",
    "fall":    "/api/recognition/fall/history?limit=20",
    "sign":    "/api/recognition/sign-language/history?limit=20",
}


def fetch(base_url: str, path: str) -> dict | None:
    """GET a JSON endpoint; returns parsed dict or an error dict with 'error': True."""
    url = f"{base_url}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        return {"error": True, "status": e.code, "detail": body}
    except urllib.error.URLError as e:
        return {"error": True, "detail": str(e.reason)}


def format_posture(data: dict) -> str:
    """Format a posture event as human-readable text (for --text-only mode)."""
    if data.get("error"):
        return f"Posture: unavailable ({data.get('detail', 'unknown')})"
    return (
        f"Posture: {data['state']}\n"
        f"  Confidence: {data['confidence']:.0%}\n"
        f"  Duration:   {data['duration_s']:.1f}s\n"
        f"  Reminder:   {'yes' if data['requires_reminder'] else 'no'}\n"
        f"  Source:     {data['source_status']}"
    )


def format_fall(data: dict) -> str:
    """Format a fall event as human-readable text (for --text-only mode)."""
    if data.get("error"):
        return f"Fall: unavailable ({data.get('detail', 'unknown')})"
    return (
        f"Fall: {data['state']}\n"
        f"  Confidence: {data['confidence']:.0%}\n"
        f"  Duration:   {data['duration_s']:.1f}s\n"
        f"  Attention:  {'yes' if data['requires_attention'] else 'no'}\n"
        f"  Source:     {data['source_status']}"
    )


def format_sign(data: dict) -> str:
    """Format a sign language event as human-readable text (for --text-only mode)."""
    if data.get("error"):
        return f"Sign Language: unavailable ({data.get('detail', 'unknown')})"
    return (
        f"Sign Language: {data['gesture']}\n"
        f"  Translation: {data['translated_text']}\n"
        f"  State:       {data['state']}\n"
        f"  Confidence:  {data['confidence']:.0%}\n"
        f"  Source:      {data['source_status']}"
    )


def format_summary(data: dict) -> str:
    """Extract summary_text from the RecognitionSummary response."""
    return data.get("summary_text", "No data available.")


def format_history(data: dict) -> str:
    """Format event history as text."""
    if data.get("error"):
        return f"History: unavailable ({data.get('detail', 'unknown')})"
    module = data.get("module", "?")
    count = data.get("count", 0)
    lines = [f"History for {module} ({count} events):", "-" * 40]
    for i, ev in enumerate(data.get("events", [])):
        ts = ev.get("timestamp", "")[:19]
        st = ev.get("state", ev.get("gesture", "?"))
        conf = ev.get("confidence", 0)
        lines.append(f"  {i+1}. [{ts}] {st} (conf={conf:.2f})")
    return "\n".join(lines)


def main():
    """Parse CLI args, fetch data, and print either JSON (default) or formatted text (--text-only)."""
    parser = argparse.ArgumentParser(description="Recognition API CLI query tool")
    parser.add_argument(
        "command",
        choices=["posture", "fall", "sign", "summary"],
        help="Which module to query",
    )
    parser.add_argument(
        "--text-only",
        action="store_true",
        help="Output human-readable text instead of JSON",
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="Query event history instead of current state",
    )
    parser.add_argument(
        "--base-url",
        default=BASE_URL,
        help=f"API base URL (default: {BASE_URL})",
    )
    args = parser.parse_args()

    if args.history and args.command in HISTORY_ENDPOINTS:
        path = HISTORY_ENDPOINTS[args.command]
    else:
        path = ENDPOINTS.get(args.command, ENDPOINTS["summary"])

    data = fetch(args.base_url, path)
    if data is None:
        print(f"Error: could not reach {BASE_URL}", file=sys.stderr)
        sys.exit(1)

    if args.text_only:
        if args.history:
            print(format_history(data))
        elif args.command == "posture":
            print(format_posture(data))
        elif args.command == "fall":
            print(format_fall(data))
        elif args.command == "sign":
            print(format_sign(data))
        elif args.command == "summary":
            print(format_summary(data))
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
