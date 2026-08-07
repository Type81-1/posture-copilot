"""Human-gated REST API used by the AI flight copilot."""

import json
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from . import drone_commands, telemetry
from .config import CONFIG

router = APIRouter(prefix="/copilot", tags=["copilot"])

_FLIGHT_ACTIONS = {
    "takeoff",
    "move",
    "up",
    "down",
    "forward",
    "back",
    "left",
    "right",
}
_GATE_PATH = Path(__file__).resolve().parent.parent / "data" / "copilot_gate.json"
_gate_enabled = False
logger = logging.getLogger(__name__)


class GateUpdate(BaseModel):
    enabled: bool


def _expected_token() -> str:
    return CONFIG.get("drone", {}).get("telemetry_token", "") or ""


def _authorize(token: str = Query(default="")) -> None:
    expected = _expected_token()
    if expected and token != expected:
        raise HTTPException(status_code=403, detail="invalid telemetry token")


def _write_gate(enabled: bool) -> None:
    try:
        _GATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        temporary = _GATE_PATH.with_suffix(".tmp")
        temporary.write_text(json.dumps("on" if enabled else "off"), encoding="utf-8")
        temporary.replace(_GATE_PATH)
    except OSError as exc:
        # The in-memory gate still fails closed when a read-only deployment
        # prevents persistence; a restart will therefore disable flight.
        logger.warning("could not persist copilot gate: %s", exc)


def reset_gate() -> None:
    """Fail closed on every server start, even if the prior process allowed flight."""
    global _gate_enabled
    _gate_enabled = False
    _write_gate(False)


def _gate_payload() -> dict:
    return {"enabled": _gate_enabled}


def _stream_catalog() -> list:
    mediamtx = CONFIG.get("mediamtx", {})
    streams = mediamtx.get("streams", [])
    if isinstance(streams, list) and streams:
        return streams
    whep_url = mediamtx.get("whep_url", "")
    if whep_url:
        return [{"id": "livestream", "hostname": "livestream", "description": "", "whep_url": whep_url}]
    return []


@router.get("/gate", dependencies=[Depends(_authorize)])
async def get_gate() -> dict:
    return _gate_payload()


@router.put("/gate", dependencies=[Depends(_authorize)])
async def set_gate(update: GateUpdate) -> dict:
    global _gate_enabled
    _gate_enabled = update.enabled
    _write_gate(_gate_enabled)
    return _gate_payload()


@router.get("/status", dependencies=[Depends(_authorize)])
async def get_status() -> dict:
    # Local imports avoid coupling the base command modules to the optional
    # Posture Guardian feature during application startup.
    from . import mission, posture, recognition

    return {
        "gate": _gate_payload(),
        "links": {
            "command_downlink": drone_commands.downlink_connected(),
            "telemetry_publisher": telemetry.publisher_connected(),
        },
        "telemetry": telemetry.snapshot(),
        "mission": mission.snapshot(),
        "posture": posture.snapshot(),
        "recognition": recognition.snapshot(),
        "streams": _stream_catalog(),
    }


@router.post("/command", dependencies=[Depends(_authorize)])
async def send_command(payload: dict) -> dict:
    cmd = drone_commands._validate(payload)
    if cmd is None:
        raise HTTPException(status_code=400, detail="unknown action")

    action = cmd["action"]
    if action in _FLIGHT_ACTIONS and not _gate_enabled:
        return {
            "delivered": False,
            "action": action,
            "reason": "flight_gate_off",
            "telemetry": telemetry.snapshot(),
        }

    delivered, reason = await drone_commands.forward_command(cmd, source="copilot")
    result = {
        "delivered": delivered,
        "action": action,
        "telemetry": telemetry.snapshot(),
    }
    if not delivered:
        result["reason"] = reason
    return result
