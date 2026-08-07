"""
Pydantic models for the recognition system.
Defines posture, fall, and sign-language event schemas with validation.
"""
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

import config


# ========================================================================
# StrEnum definitions -- replaces bare string sets; IDE autocompletion
# eliminates typos like "head_downn" at write time instead of runtime.
# ========================================================================

class PostureState(StrEnum):
    """Zuozhi zhuangtai (doc section 4.1)."""
    NORMAL = "normal"
    HEAD_DOWN = "head_down"
    TOO_CLOSE = "too_close"
    UNKNOWN = "unknown"


class FallState(StrEnum):
    """Diedao zhuangtai (doc section 4.2)."""
    UPRIGHT = "upright"
    FALL_DETECTED = "fall_detected"
    PROLONGED_IMMOBILITY = "prolonged_immobility"
    UNKNOWN = "unknown"


class SignGesture(StrEnum):
    """Shouyu shoushi (6 words + unknown fallback)."""
    HELLO = "hello"
    THANKS = "thanks"
    HELP = "help"
    YES = "yes"
    NO = "no"
    STOP = "stop"
    UNKNOWN = "unknown"


class SignState(StrEnum):
    """Shouyu recognition state."""
    RECOGNIZED = "recognized"
    UNRECOGNIZED = "unrecognized"


class SourceStatus(StrEnum):
    """Shipin yuan zhuangtai."""
    LIVE = "live"
    OFFLINE = "offline"
    REPLAY = "replay"


# helper: collect all values from a StrEnum
def _values(enum_cls):
    return {e.value for e in enum_cls}


# Gesture-to-Chinese translation table
GESTURE_TRANSLATIONS: dict[str, str] = {
    "hello":   "\u4f60\u597d",
    "thanks":  "\u8c22\u8c22",
    "help":    "\u6211\u9700\u8981\u5e2e\u52a9",
    "yes":     "\u662f",
    "no":      "\u5426",
    "stop":    "\u505c\u6b62",
    "unknown": "\u672a\u8bc6\u522b",
}


# ========================================================================
# Posture Event (doc section 4.1)
# ========================================================================

class PostureEvent(BaseModel):
    """Zuozhi shijian. Field validation: frozen type, auto-UTC timestamp, 0-1 confidence."""

    type: str = Field(default="posture", frozen=True)
    timestamp: datetime
    state: str
    confidence: float = Field(ge=0.0, le=1.0)
    duration_s: float = Field(ge=0.0)
    requires_reminder: bool = False
    source_status: str = "live"
    metrics: dict[str, Any] = Field(default_factory=dict)

    @field_validator("state")
    @classmethod
    def validate_state(cls, v: str) -> str:
        if v not in _values(PostureState):
            raise ValueError(f"Invalid posture state '{v}'. Allowed: {_values(PostureState)}")
        return v

    @field_validator("source_status")
    @classmethod
    def validate_source_status(cls, v: str) -> str:
        if v not in _values(SourceStatus):
            raise ValueError(f"Invalid source_status '{v}'. Allowed: {_values(SourceStatus)}")
        return v

    @model_validator(mode="after")
    def auto_timestamp(self) -> "PostureEvent":
        if self.timestamp.tzinfo is None:
            self.timestamp = self.timestamp.replace(tzinfo=timezone.utc)
        return self


# ========================================================================
# Fall Event (doc section 4.2)
# ========================================================================

class FallMetrics(BaseModel):
    """Diedao zhibiao -- optional because not every frame has full metrics."""
    motion_score: Optional[float] = None
    body_angle_deg: Optional[float] = None


class FallEvent(BaseModel):
    """Diedao shijian. Includes FallMetrics sub-model."""

    type: str = Field(default="fall", frozen=True)
    timestamp: datetime
    state: str
    confidence: float = Field(ge=0.0, le=1.0)
    duration_s: float = Field(ge=0.0)
    requires_attention: bool = False
    source_status: str = "live"
    metrics: FallMetrics = Field(default_factory=FallMetrics)

    @field_validator("state")
    @classmethod
    def validate_state(cls, v: str) -> str:
        if v not in _values(FallState):
            raise ValueError(f"Invalid fall state '{v}'. Allowed: {_values(FallState)}")
        return v

    @field_validator("source_status")
    @classmethod
    def validate_source_status(cls, v: str) -> str:
        if v not in _values(SourceStatus):
            raise ValueError(f"Invalid source_status '{v}'. Allowed: {_values(SourceStatus)}")
        return v

    @model_validator(mode="after")
    def auto_timestamp(self) -> "FallEvent":
        if self.timestamp.tzinfo is None:
            self.timestamp = self.timestamp.replace(tzinfo=timezone.utc)
        return self


# ========================================================================
# Sign Language Event (doc section 4.3)
# CRITICAL: only stores + returns translation; NEVER triggers flight/alarm.
# ========================================================================

class SignLanguageEvent(BaseModel):
    """Shouyu shibie shijian. Translation only, no flight commands."""

    type: str = Field(default="sign_language", frozen=True)
    timestamp: datetime
    state: str = "recognized"
    gesture: str
    translated_text: str = ""
    confidence: float = Field(ge=0.0, le=1.0)
    source_status: str = "live"

    @field_validator("state")
    @classmethod
    def validate_state(cls, v: str) -> str:
        if v not in _values(SignState):
            raise ValueError(f"Invalid sign-language state '{v}'. Allowed: {_values(SignState)}")
        return v

    @field_validator("gesture")
    @classmethod
    def validate_gesture(cls, v: str) -> str:
        if v not in _values(SignGesture):
            raise ValueError(f"Invalid gesture '{v}'. Allowed: {_values(SignGesture)}")
        return v

    @field_validator("source_status")
    @classmethod
    def validate_source_status(cls, v: str) -> str:
        if v not in _values(SourceStatus):
            raise ValueError(f"Invalid source_status '{v}'. Allowed: {_values(SourceStatus)}")
        return v

    @model_validator(mode="after")
    def auto_translate_and_timestamp(self) -> "SignLanguageEvent":
        if self.timestamp.tzinfo is None:
            self.timestamp = self.timestamp.replace(tzinfo=timezone.utc)
        if not self.translated_text:
            self.translated_text = GESTURE_TRANSLATIONS.get(self.gesture, "\u672a\u8bc6\u522b")
        return self


# ========================================================================
# Summary model (GET /api/recognition/current)
# ========================================================================

class RecognitionSummary(BaseModel):
    """Aggregates latest event from each module; marks offline if >threshold since last POST."""

    posture: Optional[PostureEvent] = None
    fall: Optional[FallEvent] = None
    sign_language: Optional[SignLanguageEvent] = None
    all_online: bool = False
    summary_text: str = ""
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ========================================================================
# History model (new)
# ========================================================================

class EventHistory(BaseModel):
    """Recent N events for a single module."""

    module: str
    events: list[dict[str, Any]] = Field(default_factory=list)
    count: int = 0
    max_len: int = config.HISTORY_MAX_LEN


# ========================================================================
# Error response
# ========================================================================

class ErrorResponse(BaseModel):
    """Unified error body for 404/422 responses."""
    detail: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
