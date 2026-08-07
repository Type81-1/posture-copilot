"""
FastAPI backend for the multi-function human behavior recognition system.

Endpoints:
  POST /api/posture/publish
  GET  /api/posture/current
  GET  /api/posture/history?limit=10
  POST /api/recognition/fall/publish
  GET  /api/recognition/fall/current
  GET  /api/recognition/fall/history?limit=10
  POST /api/recognition/sign-language/publish
  GET  /api/recognition/sign-language/current
  GET  /api/recognition/sign-language/history?limit=10
  GET  /api/recognition/current
  GET  /health
"""
import logging
from collections import deque
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import config
from models import (
    PostureEvent,
    FallEvent,
    SignLanguageEvent,
    RecognitionSummary,
    EventHistory,
    ErrorResponse,
)

# ---- Logging ----
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("recognition-api")


# ========================================================================
# StateStore -- in-memory store with heartbeat + history queue
# ========================================================================

class StateStore:
    """In-memory store: latest event + recent N history + last-seen timestamp per module.

    get_summary() checks heartbeat against config.OFFLINE_THRESHOLD_S (default 10s).
    """

    def __init__(self) -> None:
        self.posture: Optional[PostureEvent] = None
        self.fall: Optional[FallEvent] = None
        self.sign_language: Optional[SignLanguageEvent] = None

        self.posture_last_seen: Optional[datetime] = None
        self.fall_last_seen: Optional[datetime] = None
        self.sign_last_seen: Optional[datetime] = None

        # History queues (deque with maxlen for automatic eviction)
        self.posture_history: deque[dict] = deque(maxlen=config.HISTORY_MAX_LEN)
        self.fall_history: deque[dict] = deque(maxlen=config.HISTORY_MAX_LEN)
        self.sign_history: deque[dict] = deque(maxlen=config.HISTORY_MAX_LEN)

    def _is_module_online(self, last_seen: Optional[datetime]) -> bool:
        if last_seen is None:
            return False
        elapsed = (datetime.now(timezone.utc) - last_seen).total_seconds()
        return elapsed < config.OFFLINE_THRESHOLD_S

    def get_summary(self) -> RecognitionSummary:
        posture_ok = self._is_module_online(self.posture_last_seen)
        fall_ok = self._is_module_online(self.fall_last_seen)
        sign_ok = self._is_module_online(self.sign_last_seen)
        all_online = posture_ok and fall_ok and sign_ok

        parts: list[str] = []
        if self.posture and posture_ok:
            parts.append(f"\u59ff\u6001: {self.posture.state} (\u7f6e\u4fe1\u5ea6 {self.posture.confidence:.0%})")
        elif not posture_ok:
            parts.append("\u59ff\u6001: \u4e0d\u53ef\u7528")

        if self.fall and fall_ok:
            parts.append(f"\u8dcc\u5012: {self.fall.state} (\u6301\u7eed {self.fall.duration_s:.0f}s)")
        elif not fall_ok:
            parts.append("\u8dcc\u5012: \u4e0d\u53ef\u7528")

        if self.sign_language and sign_ok:
            parts.append(f"\u624b\u8bed: {self.sign_language.translated_text} ({self.sign_language.gesture})")
        elif not sign_ok:
            parts.append("\u624b\u8bed: \u4e0d\u53ef\u7528")

        return RecognitionSummary(
            posture=self.posture if posture_ok else None,
            fall=self.fall if fall_ok else None,
            sign_language=self.sign_language if sign_ok else None,
            all_online=all_online,
            summary_text="; ".join(parts) if parts else "\u7b49\u5f85\u6570\u636e\u4e2d...",
        )

    def get_history(self, module: str, limit: int = 10) -> EventHistory:
        if module == "posture":
            events = list(self.posture_history)[-limit:]
        elif module == "fall":
            events = list(self.fall_history)[-limit:]
        elif module == "sign_language":
            events = list(self.sign_history)[-limit:]
        else:
            events = []
        return EventHistory(module=module, events=events, count=len(events))


store = StateStore()


# ========================================================================
# FastAPI app
# ========================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Server starting: offline_threshold=%ss, history_max=%s",
                config.OFFLINE_THRESHOLD_S, config.HISTORY_MAX_LEN)
    yield
    logger.info("Server shutting down")


app = FastAPI(
    title="Recognition API",
    description="Multi-function human behavior recognition backend",
    version="0.2.0",
    lifespan=lifespan,
)

# Allow all origins during dev; restrict in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---- Global exception handler: log raw request on validation failure ----
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error("Unhandled exception: %s %s -- %s", request.method, request.url.path, exc)
    return JSONResponse(status_code=500, content={"detail": str(exc)})


# ========================================================================
# Posture endpoints
# ========================================================================

@app.post(
    "/api/posture/publish",
    response_model=PostureEvent,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": ErrorResponse}},
    tags=["Posture"],
)
async def publish_posture(event: PostureEvent):
    """Publish a posture recognition event. Validation errors auto-return 422."""
    store.posture = event
    store.posture_last_seen = datetime.now(timezone.utc)
    store.posture_history.append(event.model_dump(mode="json"))
    logger.info("Posture: state=%s confidence=%.2f duration=%.1fs",
                event.state, event.confidence, event.duration_s)
    return event


@app.get(
    "/api/posture/current",
    response_model=PostureEvent,
    responses={404: {"model": ErrorResponse}},
    tags=["Posture"],
)
async def get_current_posture():
    """Get the latest posture event. Returns 404 if none published yet."""
    if store.posture is None:
        raise HTTPException(status_code=404, detail="No posture event published yet")
    return store.posture


@app.get(
    "/api/posture/history",
    response_model=EventHistory,
    tags=["Posture"],
)
async def get_posture_history(limit: int = Query(default=10, ge=1, le=config.HISTORY_MAX_LEN)):
    """Get recent posture event history (last N records)."""
    return store.get_history("posture", limit)


# ========================================================================
# Fall endpoints
# ========================================================================

@app.post(
    "/api/recognition/fall/publish",
    response_model=FallEvent,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": ErrorResponse}},
    tags=["Fall"],
)
async def publish_fall(event: FallEvent):
    """Publish a fall detection event."""
    store.fall = event
    store.fall_last_seen = datetime.now(timezone.utc)
    store.fall_history.append(event.model_dump(mode="json"))
    flag = "!!" if event.requires_attention else "--"
    logger.info("Fall %s: state=%s confidence=%.2f duration=%.1fs",
                flag, event.state, event.confidence, event.duration_s)
    return event


@app.get(
    "/api/recognition/fall/current",
    response_model=FallEvent,
    responses={404: {"model": ErrorResponse}},
    tags=["Fall"],
)
async def get_current_fall():
    """Get the latest fall event."""
    if store.fall is None:
        raise HTTPException(status_code=404, detail="No fall event published yet")
    return store.fall


@app.get(
    "/api/recognition/fall/history",
    response_model=EventHistory,
    tags=["Fall"],
)
async def get_fall_history(limit: int = Query(default=10, ge=1, le=config.HISTORY_MAX_LEN)):
    """Get recent fall event history (last N records)."""
    return store.get_history("fall", limit)


# ========================================================================
# Sign Language endpoints
# ========================================================================

@app.post(
    "/api/recognition/sign-language/publish",
    response_model=SignLanguageEvent,
    status_code=status.HTTP_201_CREATED,
    responses={422: {"model": ErrorResponse}},
    tags=["Sign Language"],
)
async def publish_sign_language(event: SignLanguageEvent):
    """Publish a sign language recognition event.

    IMPORTANT: This endpoint only stores and returns the translation text.
    It does NOT trigger any flight commands, alarms, or other control actions.
    """
    store.sign_language = event
    store.sign_last_seen = datetime.now(timezone.utc)
    store.sign_history.append(event.model_dump(mode="json"))
    logger.info("Sign: gesture=%s translated=%s confidence=%.2f",
                event.gesture, event.translated_text, event.confidence)
    return event


@app.get(
    "/api/recognition/sign-language/current",
    response_model=SignLanguageEvent,
    responses={404: {"model": ErrorResponse}},
    tags=["Sign Language"],
)
async def get_current_sign_language():
    """Get the latest sign language event."""
    if store.sign_language is None:
        raise HTTPException(status_code=404, detail="No sign language event published yet")
    return store.sign_language


@app.get(
    "/api/recognition/sign-language/history",
    response_model=EventHistory,
    tags=["Sign Language"],
)
async def get_sign_language_history(limit: int = Query(default=10, ge=1, le=config.HISTORY_MAX_LEN)):
    """Get recent sign language event history (last N records)."""
    return store.get_history("sign_language", limit)


# ========================================================================
# Composite / Copilot summary endpoint
# ========================================================================

@app.get(
    "/api/recognition/current",
    response_model=RecognitionSummary,
    tags=["Summary"],
)
async def get_recognition_summary():
    """Return a unified summary of all three recognition modules.

    Used by the Copilot page to display current posture, fall, and
    sign-language status in a single response.
    """
    summary = store.get_summary()
    logger.debug("Summary: %s", summary.summary_text)
    return summary


# ========================================================================
# Health check
# ========================================================================

@app.get("/health", tags=["System"])
async def health():
    """Simple liveness probe; returns 200 + timestamp."""
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}
