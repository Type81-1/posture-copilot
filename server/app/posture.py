"""In-memory posture event relay for the Posture Guardian MVP."""

import asyncio
import json
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .config import CONFIG

router = APIRouter(prefix="/posture", tags=["posture"])


class PostureMetrics(BaseModel):
    head_pitch_deg: float | None = None
    head_height_ratio: float | None = None
    torso_angle_deg: float | None = None
    person_scale: float | None = None
    landmarks_visible: float | None = Field(default=None, ge=0.0, le=1.0)


class PostureEvent(BaseModel):
    type: Literal["posture"] = "posture"
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    state: Literal["normal", "head_down", "too_close", "unknown"]
    confidence: float = Field(ge=0.0, le=1.0)
    duration_s: float = Field(default=0.0, ge=0.0)
    requires_reminder: bool = False
    source_status: Literal["live", "replay", "unavailable"] = "unavailable"
    metrics: PostureMetrics = Field(default_factory=PostureMetrics)


def _dump(event: PostureEvent) -> dict:
    if hasattr(event, "model_dump"):
        return event.model_dump(mode="json")
    return event.dict()


_latest = PostureEvent(
    state="unknown",
    confidence=0.0,
    source_status="unavailable",
)
_subscribers: set[WebSocket] = set()
_lock = asyncio.Lock()


def snapshot() -> dict:
    return _dump(_latest)


def _expected_token() -> str:
    return CONFIG.get("drone", {}).get("telemetry_token", "") or ""


def _authorize(token: str = Query(default="")) -> None:
    expected = _expected_token()
    if expected and token != expected:
        raise HTTPException(status_code=403, detail="invalid telemetry token")


async def _broadcast(frame: dict) -> None:
    message = json.dumps(frame)
    dead: set[WebSocket] = set()
    for websocket in list(_subscribers):
        try:
            await websocket.send_text(message)
        except Exception:
            dead.add(websocket)
    _subscribers.difference_update(dead)


@router.post("/publish", dependencies=[Depends(_authorize)])
async def publish_posture(event: PostureEvent) -> dict:
    global _latest
    async with _lock:
        _latest = event
    frame = {"type": "posture", "data": snapshot()}
    await _broadcast(frame)
    return snapshot()


@router.get("/current", dependencies=[Depends(_authorize)])
async def get_current_posture() -> dict:
    return snapshot()


@router.websocket("")
async def posture_subscribe(websocket: WebSocket) -> None:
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
