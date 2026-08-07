"""
API tests for the recognition backend.

Usage:
    pytest test_api.py -v
    python test_api.py   # also works if pytest is not installed
"""
import json
import sys
from datetime import datetime, timezone

try:
    from fastapi.testclient import TestClient
    HAS_TESTCLIENT = True
except ImportError:
    HAS_TESTCLIENT = False
    import urllib.request
    import urllib.error
    import subprocess
    import time


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

LIVE_BASE = "http://localhost:8000"
_client = None


def _ensure_server():
    """Start the FastAPI dev server if not already running.

    Two modes:
    - With fastapi.testclient: uses TestClient for in-process testing (fast).
    - Without: starts uvicorn as a subprocess and tests over real HTTP.
    """
    global _client
    if HAS_TESTCLIENT:
        from main import app
        _client = TestClient(app)
        return

    try:
        urllib.request.urlopen(f"{LIVE_BASE}/health", timeout=1)
        return
    except Exception:
        pass

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=BACKEND,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(30):
        try:
            urllib.request.urlopen(f"{LIVE_BASE}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    else:
        proc.terminate()
        raise RuntimeError("Server did not become ready")


def _post(path: str, payload: dict) -> tuple[int, dict]:
    if HAS_TESTCLIENT:
        resp = _client.post(path, json=payload)
        return resp.status_code, resp.json()
    url = f"{LIVE_BASE}{path}"
    data = json.dumps(payload, default=str).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(path: str) -> tuple[int, dict]:
    if HAS_TESTCLIENT:
        resp = _client.get(path)
        return resp.status_code, resp.json()
    url = f"{LIVE_BASE}{path}"
    try:
        with urllib.request.urlopen(url) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Test infrastructure
# ---------------------------------------------------------------------------

PASS = 0
FAIL = 0

_ensure_server()


def check(condition, msg):
    global PASS, FAIL
    if condition:
        PASS += 1
    else:
        FAIL += 1
        print(f"  FAIL: {msg}")


# ---- Valid payloads ----
VALID_POSTURE = {
    "timestamp": None,
    "state": "head_down",
    "confidence": 0.88,
    "duration_s": 6.2,
    "requires_reminder": True,
    "source_status": "live",
}

VALID_FALL = {
    "timestamp": None,
    "state": "fall_detected",
    "confidence": 0.91,
    "duration_s": 2.0,
    "requires_attention": True,
    "source_status": "live",
    "metrics": {"motion_score": 0.30, "body_angle_deg": 85.0},
}

VALID_SIGN = {
    "timestamp": None,
    "state": "recognized",
    "gesture": "help",
    "confidence": 0.93,
    "source_status": "live",
}


# ========================================================================
# Original tests
# ========================================================================

def test_health():
    print("test_health")
    code, body = _get("/health")
    check(code == 200, f"health returns 200, got {code}")
    check(body.get("status") == "ok", f"status is ok, got {body}")


def test_posture_publish_valid():
    print("test_posture_publish_valid")
    payload = {**VALID_POSTURE, "timestamp": now_iso()}
    code, body = _post("/api/posture/publish", payload)
    check(code == 201, f"201 expected, got {code}: {body}")
    check(body["state"] == "head_down", f"state mismatch: {body}")


def test_posture_invalid_state():
    print("test_posture_invalid_state")
    payload = {**VALID_POSTURE, "timestamp": now_iso(), "state": "sleeping"}
    code, body = _post("/api/posture/publish", payload)
    check(code == 422, f"422 expected, got {code}")


def test_posture_invalid_confidence():
    print("test_posture_invalid_confidence")
    payload = {**VALID_POSTURE, "timestamp": now_iso(), "confidence": 1.5}
    code, body = _post("/api/posture/publish", payload)
    check(code == 422, f"422 expected, got {code}")
    payload["confidence"] = -0.1
    code, body = _post("/api/posture/publish", payload)
    check(code == 422, f"422 expected, got {code}")


def test_posture_invalid_source_status():
    print("test_posture_invalid_source_status")
    payload = {**VALID_POSTURE, "timestamp": now_iso(), "source_status": "broken"}
    code, body = _post("/api/posture/publish", payload)
    check(code == 422, f"422 expected, got {code}")


def test_posture_get_current():
    print("test_posture_get_current")
    _post("/api/posture/publish", {**VALID_POSTURE, "timestamp": now_iso()})
    code, body = _get("/api/posture/current")
    check(code == 200, f"200 expected, got {code}")
    check(body["state"] == "head_down", f"state mismatch: {body}")


def test_fall_publish_valid():
    print("test_fall_publish_valid")
    payload = {**VALID_FALL, "timestamp": now_iso()}
    code, body = _post("/api/recognition/fall/publish", payload)
    check(code == 201, f"201 expected, got {code}")


def test_fall_publish_prolonged_immobility():
    print("test_fall_publish_prolonged_immobility")
    payload = {**VALID_FALL, "timestamp": now_iso(), "state": "prolonged_immobility", "duration_s": 35.0}
    code, body = _post("/api/recognition/fall/publish", payload)
    check(code == 201, f"201 expected, got {code}")
    check(body["duration_s"] == 35.0, f"duration_s mismatch")


def test_fall_invalid_state():
    print("test_fall_invalid_state")
    payload = {**VALID_FALL, "timestamp": now_iso(), "state": "sleeping"}
    code, body = _post("/api/recognition/fall/publish", payload)
    check(code == 422, f"422 expected, got {code}")


def test_sign_language_publish_valid():
    print("test_sign_language_publish_valid")
    payload = {**VALID_SIGN, "timestamp": now_iso()}
    code, body = _post("/api/recognition/sign-language/publish", payload)
    check(code == 201, f"201 expected, got {code}")
    check(body["gesture"] == "help", f"gesture mismatch")
    check(body["translated_text"] != "", "translated_text should be auto-filled")
    check("flight" not in str(body).lower(), "must not contain flight commands")


def test_sign_language_all_gestures():
    print("test_sign_language_all_gestures")
    for g in ["hello", "thanks", "help", "yes", "no", "stop"]:
        payload = {"timestamp": now_iso(), "state": "recognized", "gesture": g, "confidence": 0.9, "source_status": "live"}
        code, body = _post("/api/recognition/sign-language/publish", payload)
        check(code == 201, f"gesture {g} -> {code}")
        check(len(body["translated_text"]) > 0, f"translated_text empty for {g}")


def test_sign_language_invalid_gesture():
    print("test_sign_language_invalid_gesture")
    payload = {"timestamp": now_iso(), "state": "recognized", "gesture": "goodbye", "confidence": 0.9, "source_status": "live"}
    code, body = _post("/api/recognition/sign-language/publish", payload)
    check(code == 422, f"422 expected, got {code}")


def test_sign_language_unknown_gesture():
    print("test_sign_language_unknown_gesture")
    payload = {"timestamp": now_iso(), "state": "unrecognized", "gesture": "unknown", "confidence": 0.42, "source_status": "live"}
    code, body = _post("/api/recognition/sign-language/publish", payload)
    check(code == 201, f"201 expected, got {code}")


def test_summary():
    print("test_summary")
    _post("/api/posture/publish", {**VALID_POSTURE, "timestamp": now_iso()})
    _post("/api/recognition/fall/publish", {**VALID_FALL, "timestamp": now_iso()})
    _post("/api/recognition/sign-language/publish", {**VALID_SIGN, "timestamp": now_iso()})
    code, body = _get("/api/recognition/current")
    check(code == 200, f"200 expected, got {code}")
    check(body.get("posture") is not None, "summary should include posture")
    check(len(body.get("summary_text", "")) > 0, "summary_text not empty")


# ========================================================================
# NEW: History endpoint tests
# ========================================================================

def test_posture_history():
    """After publishing 3 posture events, history should return 3 entries."""
    print("test_posture_history")
    for _ in range(3):
        _post("/api/posture/publish", {**VALID_POSTURE, "timestamp": now_iso()})
    code, body = _get("/api/posture/history?limit=5")
    check(code == 200, f"200 expected, got {code}")
    check(body["module"] == "posture", "module should be posture")
    check(body["count"] >= 3, f"at least 3 events, got {body['count']}")
    check(len(body["events"]) >= 3, f"at least 3 events in list, got {len(body['events'])}")


def test_fall_history():
    """After publishing 2 fall events, history should return 2 entries."""
    print("test_fall_history")
    for _ in range(2):
        _post("/api/recognition/fall/publish", {**VALID_FALL, "timestamp": now_iso()})
    code, body = _get("/api/recognition/fall/history?limit=5")
    check(code == 200, f"200 expected, got {code}")
    check(body["module"] == "fall", "module should be fall")
    check(body["count"] >= 2, f"at least 2 events, got {body['count']}")


def test_sign_language_history():
    """After publishing 1 sign event, history should return 1 entry."""
    print("test_sign_language_history")
    _post("/api/recognition/sign-language/publish", {**VALID_SIGN, "timestamp": now_iso()})
    code, body = _get("/api/recognition/sign-language/history?limit=5")
    check(code == 200, f"200 expected, got {code}")
    check(body["module"] == "sign_language", "module should be sign_language")
    check(body["count"] >= 1, f"at least 1 event, got {body['count']}")


def test_history_limit():
    """Requesting limit=2 should return at most 2 events."""
    print("test_history_limit")
    for _ in range(5):
        _post("/api/posture/publish", {**VALID_POSTURE, "timestamp": now_iso()})
    code, body = _get("/api/posture/history?limit=2")
    check(code == 200, f"200 expected, got {code}")
    check(len(body["events"]) <= 2, f"at most 2 events, got {len(body['events'])}")


# ========================================================================
# NEW: StrEnum validation tests
# ========================================================================

def test_strenum_posture_state_valid():
    """StrEnum values like 'normal' should be accepted."""
    print("test_strenum_posture_state_valid")
    for state in ["normal", "head_down", "too_close", "unknown"]:
        payload = {**VALID_POSTURE, "timestamp": now_iso(), "state": state}
        code, _ = _post("/api/posture/publish", payload)
        check(code == 201, f"state '{state}' should be 201, got {code}")


def test_strenum_fall_state_valid():
    """StrEnum fall states should be accepted."""
    print("test_strenum_fall_state_valid")
    for state in ["upright", "fall_detected", "prolonged_immobility", "unknown"]:
        payload = {**VALID_FALL, "timestamp": now_iso(), "state": state}
        code, _ = _post("/api/recognition/fall/publish", payload)
        check(code == 201, f"state '{state}' should be 201, got {code}")


def test_strenum_source_status_valid():
    """StrEnum source_status values should be accepted."""
    print("test_strenum_source_status_valid")
    for status in ["live", "offline", "replay"]:
        payload = {**VALID_POSTURE, "timestamp": now_iso(), "source_status": status}
        code, _ = _post("/api/posture/publish", payload)
        check(code == 201, f"source_status '{status}' should be 201, got {code}")


# ========================================================================
# Runner
# ========================================================================

def run_all():
    global PASS, FAIL
    PASS = 0
    FAIL = 0

    tests = [
        test_health,
        test_posture_publish_valid,
        test_posture_invalid_state,
        test_posture_invalid_confidence,
        test_posture_invalid_source_status,
        test_posture_get_current,
        test_fall_publish_valid,
        test_fall_publish_prolonged_immobility,
        test_fall_invalid_state,
        test_sign_language_publish_valid,
        test_sign_language_all_gestures,
        test_sign_language_invalid_gesture,
        test_sign_language_unknown_gesture,
        test_summary,
        # New tests
        test_posture_history,
        test_fall_history,
        test_sign_language_history,
        test_history_limit,
        test_strenum_posture_state_valid,
        test_strenum_fall_state_valid,
        test_strenum_source_status_valid,
    ]

    for t in tests:
        try:
            t()
        except Exception as e:
            FAIL += 1
            print(f"  ERROR: {e}")

    print(f"\n{'='*50}")
    print(f"Results: {PASS} passed, {FAIL} failed, {PASS + FAIL} total")
    if FAIL == 0:
        print("All tests passed!")
    else:
        print("Some tests FAILED.")
    return FAIL


if __name__ == "__main__":
    sys.exit(run_all())
