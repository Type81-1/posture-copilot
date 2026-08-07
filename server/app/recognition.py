"""In-memory relay for fall detection and sign-language recognition events."""

import asyncio
import json
from copy import deepcopy
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field

from .config import CONFIG

router = APIRouter(prefix="/recognition", tags=["human-recognition"])


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class FallMetrics(BaseModel):
    motion_score: float | None = Field(default=None, ge=0.0, le=1.0)
    body_angle_deg: float | None = Field(default=None, ge=0.0, le=180.0)
    body_aspect_ratio: float | None = Field(default=None, ge=0.0)
    landmarks_visible: float | None = Field(default=None, ge=0.0, le=1.0)


class FallEvent(BaseModel):
    type: Literal["fall"] = "fall"
    timestamp: str = Field(default_factory=_utc_now)
    state: Literal["upright", "fall_detected", "prolonged_immobility", "unknown"]
    confidence: float = Field(ge=0.0, le=1.0)
    duration_s: float = Field(default=0.0, ge=0.0)
    requires_attention: bool = False
    source_status: Literal["live", "replay", "unavailable"] = "unavailable"
    metrics: FallMetrics = Field(default_factory=FallMetrics)


class SignLanguageEvent(BaseModel):
    type: Literal["sign_language"] = "sign_language"
    timestamp: str = Field(default_factory=_utc_now)
    state: Literal["recognized", "unknown"]
    gesture: str = Field(default="", max_length=64)
    translated_text: str = Field(default="", max_length=256)
    confidence: float = Field(ge=0.0, le=1.0)
    source_status: Literal["live", "replay", "unavailable"] = "unavailable"


def _dump(event: BaseModel) -> dict:
    if hasattr(event, "model_dump"):
        return event.model_dump(mode="json")
    return event.dict()


_latest = {
    "fall": _dump(FallEvent(state="unknown", confidence=0.0)),
    "sign_language": _dump(SignLanguageEvent(state="unknown", confidence=0.0)),
}
_subscribers: set[WebSocket] = set()
_lock = asyncio.Lock()


def snapshot() -> dict:
    return deepcopy(_latest)


def reset_recognition() -> None:
    _latest["fall"] = _dump(FallEvent(state="unknown", confidence=0.0))
    _latest["sign_language"] = _dump(SignLanguageEvent(state="unknown", confidence=0.0))


def _expected_token() -> str:
    return CONFIG.get("drone", {}).get("telemetry_token", "") or ""


def _authorize(token: str = Query(default="")) -> None:
    expected = _expected_token()
    if expected and token != expected:
        raise HTTPException(status_code=403, detail="invalid telemetry token")


async def _broadcast(kind: str) -> None:
    message = json.dumps({"type": kind, "data": snapshot()[kind]})
    dead: set[WebSocket] = set()
    for websocket in list(_subscribers):
        try:
            await websocket.send_text(message)
        except Exception:
            dead.add(websocket)
    _subscribers.difference_update(dead)


@router.post("/fall/publish", dependencies=[Depends(_authorize)])
async def publish_fall(event: FallEvent) -> dict:
    async with _lock:
        _latest["fall"] = _dump(event)
    await _broadcast("fall")
    return deepcopy(_latest["fall"])


@router.get("/fall/current", dependencies=[Depends(_authorize)])
async def get_current_fall() -> dict:
    return deepcopy(_latest["fall"])


@router.post("/sign-language/publish", dependencies=[Depends(_authorize)])
async def publish_sign_language(event: SignLanguageEvent) -> dict:
    async with _lock:
        _latest["sign_language"] = _dump(event)
    await _broadcast("sign_language")
    return deepcopy(_latest["sign_language"])


@router.get("/sign-language/current", dependencies=[Depends(_authorize)])
async def get_current_sign_language() -> dict:
    return deepcopy(_latest["sign_language"])


@router.get("/current", dependencies=[Depends(_authorize)])
async def get_current_recognition() -> dict:
    return snapshot()


@router.websocket("")
async def recognition_subscribe(websocket: WebSocket) -> None:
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
