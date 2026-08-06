"""Fail-closed dry-run mission controller for the two-day team MVP."""

import asyncio
import json
from copy import deepcopy
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from .config import CONFIG

router = APIRouter(prefix="/copilot/mission", tags=["copilot-mission"])

MissionAction = Literal["start", "pause", "resume", "return", "land", "abort"]
TERMINAL_STATES = {"IDLE", "COMPLETED", "ABORTED"}
WAYPOINT_COUNT = 5


class MissionRequest(BaseModel):
    action: MissionAction
    mode: Literal["dry_run", "real"] = "dry_run"
    pattern: Literal["segmented_arc"] = "segmented_arc"


_status = {
    "state": "IDLE",
    "mode": "dry_run",
    "pattern": "segmented_arc",
    "current_waypoint": 0,
    "total_waypoints": WAYPOINT_COUNT,
    "progress": 0.0,
    "target_visible": False,
    "reason": "",
}
_subscribers: set[WebSocket] = set()
_runner: asyncio.Task | None = None
_pause_event = asyncio.Event()
_pause_event.set()
_resume_state = "OBSERVE"
_lock = asyncio.Lock()


def snapshot() -> dict:
    return deepcopy(_status)


def reset_mission() -> None:
    global _runner
    if _runner and not _runner.done():
        _runner.cancel()
    _runner = None
    _pause_event.set()
    _status.update(
        state="IDLE",
        mode="dry_run",
        pattern="segmented_arc",
        current_waypoint=0,
        total_waypoints=WAYPOINT_COUNT,
        progress=0.0,
        target_visible=False,
        reason="",
    )


def _expected_token() -> str:
    return CONFIG.get("drone", {}).get("telemetry_token", "") or ""


def _authorize(token: str = Query(default="")) -> None:
    expected = _expected_token()
    if expected and token != expected:
        raise HTTPException(status_code=403, detail="invalid telemetry token")


async def _broadcast() -> None:
    message = json.dumps({"type": "mission", "data": snapshot()})
    dead: set[WebSocket] = set()
    for websocket in list(_subscribers):
        try:
            await websocket.send_text(message)
        except Exception:
            dead.add(websocket)
    _subscribers.difference_update(dead)


async def _set_state(state: str, **updates) -> None:
    _status.update(state=state, **updates)
    await _broadcast()


async def _delay(seconds: float) -> None:
    remaining = seconds
    while remaining > 0:
        await _pause_event.wait()
        step = min(0.1, remaining)
        await asyncio.sleep(step)
        remaining -= step


async def _run_dry_mission() -> None:
    try:
        await _set_state("PREFLIGHT", reason="dry_run_preflight")
        await _delay(0.5)
        await _set_state("TAKEOFF", target_visible=True, reason="")
        await _delay(0.5)
        for waypoint in range(1, WAYPOINT_COUNT + 1):
            await _set_state(
                "OBSERVE",
                current_waypoint=waypoint,
                progress=(waypoint - 0.5) / WAYPOINT_COUNT,
                target_visible=True,
            )
            await _delay(1.0)
            if waypoint < WAYPOINT_COUNT:
                await _set_state(
                    "MOVE_TO_NEXT_VIEW",
                    progress=waypoint / WAYPOINT_COUNT,
                )
                await _delay(0.7)
        await _set_state("RETURNING", progress=1.0)
        await _delay(0.5)
        await _set_state("LANDING")
        await _delay(0.5)
        await _set_state("COMPLETED", target_visible=False, reason="")
    except asyncio.CancelledError:
        raise


async def _finish_with(state: str, reason: str) -> None:
    if state == "RETURNING":
        await _set_state("RETURNING", reason=reason)
        await _delay(0.4)
        await _set_state("LANDING")
        await _delay(0.4)
        await _set_state("COMPLETED", target_visible=False, reason=reason)
    elif state == "LANDING":
        await _set_state("LANDING", reason=reason)
        await _delay(0.4)
        await _set_state("COMPLETED", target_visible=False, reason=reason)


def _replace_runner(coroutine) -> None:
    global _runner
    if _runner and not _runner.done():
        _runner.cancel()
    _runner = asyncio.create_task(coroutine)


@router.get("/status", dependencies=[Depends(_authorize)])
async def get_mission_status() -> dict:
    return snapshot()


@router.post("", dependencies=[Depends(_authorize)])
async def update_mission(request: MissionRequest) -> dict:
    global _resume_state
    async with _lock:
        action = request.action
        state = _status["state"]

        if action == "start":
            if request.mode != "dry_run":
                raise HTTPException(status_code=409, detail="real_mode_not_enabled")
            if state not in TERMINAL_STATES:
                raise HTTPException(status_code=409, detail="mission_already_active")
            reset_mission()
            _status.update(mode=request.mode, pattern=request.pattern)
            _replace_runner(_run_dry_mission())
        elif action == "pause":
            if state in TERMINAL_STATES or state == "PAUSED":
                raise HTTPException(status_code=409, detail="mission_not_running")
            _resume_state = state
            _pause_event.clear()
            await _set_state("PAUSED", reason="user_paused")
        elif action == "resume":
            if state != "PAUSED":
                raise HTTPException(status_code=409, detail="mission_not_paused")
            _pause_event.set()
            await _set_state(_resume_state, reason="")
        elif action == "return":
            if state in TERMINAL_STATES:
                raise HTTPException(status_code=409, detail="mission_not_running")
            _pause_event.set()
            _replace_runner(_finish_with("RETURNING", "user_return"))
        elif action == "land":
            if state in TERMINAL_STATES:
                raise HTTPException(status_code=409, detail="mission_not_running")
            _pause_event.set()
            _replace_runner(_finish_with("LANDING", "user_land"))
        elif action == "abort":
            if _runner and not _runner.done():
                _runner.cancel()
            _pause_event.set()
            await _set_state("ABORTED", target_visible=False, reason="user_abort")
        return snapshot()


@router.websocket("")
async def mission_subscribe(websocket: WebSocket) -> None:
    await websocket.accept()
    _subscribers.add(websocket)
    try:
        await websocket.send_text(json.dumps({"type": "snapshot", "data": snapshot()}))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _subscribers.discard(websocket)
