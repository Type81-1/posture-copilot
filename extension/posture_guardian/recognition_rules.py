"""Deterministic fall-state and sign-language translation rules."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import math
import time

VALID_SOURCE_STATUSES = {"live", "replay", "unavailable"}


def _confidence(value) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return 0.0
    if math.isnan(result):
        return 0.0
    return max(0.0, min(1.0, result))


def _source_status(value: str) -> str:
    return value if value in VALID_SOURCE_STATUSES else "unavailable"


@dataclass(frozen=True)
class FallDecision:
    state: str
    confidence: float
    duration_s: float
    requires_attention: bool
    source_status: str
    metrics: dict

    def as_event(self) -> dict:
        payload = asdict(self)
        payload.update(type="fall", timestamp=datetime.now(timezone.utc).isoformat())
        return payload


class FallRuleEngine:
    """Confirm a fall and escalate sustained low-motion lying as prolonged immobility."""

    def __init__(
        self,
        confirm_after_s: float = 1.0,
        prolonged_after_s: float = 30.0,
        minimum_confidence: float = 0.6,
        low_motion_threshold: float = 0.12,
    ) -> None:
        if confirm_after_s < 0 or prolonged_after_s < confirm_after_s:
            raise ValueError("fall timing thresholds are invalid")
        if not 0.0 <= minimum_confidence <= 1.0:
            raise ValueError("minimum_confidence must be between 0 and 1")
        if not 0.0 <= low_motion_threshold <= 1.0:
            raise ValueError("low_motion_threshold must be between 0 and 1")
        self.confirm_after_s = confirm_after_s
        self.prolonged_after_s = prolonged_after_s
        self.minimum_confidence = minimum_confidence
        self.low_motion_threshold = low_motion_threshold
        self._fallen_since: float | None = None

    def evaluate(
        self,
        raw_state: str,
        confidence,
        motion_score: float | None = None,
        metrics: dict | None = None,
        source_status: str = "live",
        now: float | None = None,
    ) -> FallDecision:
        current = time.monotonic() if now is None else now
        confidence = _confidence(confidence)
        source_status = _source_status(source_status)
        metrics = dict(metrics or {})
        if motion_score is not None:
            try:
                motion_score = max(0.0, min(1.0, float(motion_score)))
            except (TypeError, ValueError):
                motion_score = None
            metrics["motion_score"] = motion_score

        reliable = confidence >= self.minimum_confidence and source_status != "unavailable"
        if raw_state not in {"upright", "fallen"} or not reliable:
            # An occluded or unreliable interval cannot count toward a claim of
            # prolonged immobility. Require a fresh continuous observation.
            self._fallen_since = None
            return FallDecision("unknown", confidence, 0.0, False, source_status, metrics)

        if raw_state == "upright":
            self._fallen_since = None
            return FallDecision("upright", confidence, 0.0, False, source_status, metrics)

        if self._fallen_since is None:
            self._fallen_since = current
        duration = max(0.0, current - self._fallen_since)
        low_motion = motion_score is not None and motion_score <= self.low_motion_threshold

        if duration < self.confirm_after_s:
            state = "unknown"
        elif duration >= self.prolonged_after_s and low_motion:
            state = "prolonged_immobility"
        else:
            state = "fall_detected"
        return FallDecision(
            state,
            confidence,
            round(duration, 2),
            state in {"fall_detected", "prolonged_immobility"},
            source_status,
            metrics,
        )


DEFAULT_SIGN_TRANSLATIONS = {
    "hello": "你好",
    "thanks": "谢谢",
    "help": "我需要帮助",
    "yes": "是",
    "no": "否",
    "stop": "停止",
}


@dataclass(frozen=True)
class SignLanguageDecision:
    state: str
    gesture: str
    translated_text: str
    confidence: float
    source_status: str

    def as_event(self) -> dict:
        payload = asdict(self)
        payload.update(type="sign_language", timestamp=datetime.now(timezone.utc).isoformat())
        return payload


class SignLanguageTranslator:
    """Translate a recognized gesture label without triggering any downstream action."""

    def __init__(self, translations: dict | None = None, minimum_confidence: float = 0.65) -> None:
        if not 0.0 <= minimum_confidence <= 1.0:
            raise ValueError("minimum_confidence must be between 0 and 1")
        self.translations = dict(translations or DEFAULT_SIGN_TRANSLATIONS)
        self.minimum_confidence = minimum_confidence

    def translate(
        self,
        gesture: str,
        confidence,
        source_status: str = "live",
    ) -> SignLanguageDecision:
        confidence = _confidence(confidence)
        source_status = _source_status(source_status)
        text = self.translations.get(gesture, "")
        recognized = (
            bool(text)
            and confidence >= self.minimum_confidence
            and source_status != "unavailable"
        )
        return SignLanguageDecision(
            state="recognized" if recognized else "unknown",
            gesture=gesture if recognized else "",
            translated_text=text if recognized else "",
            confidence=confidence,
            source_status=source_status,
        )


class StableGestureFilter:
    """Emit a gesture after repeated frames and suppress duplicate translations."""

    def __init__(self, stable_frames: int = 3, repeat_after_s: float = 3.0) -> None:
        if stable_frames < 1 or repeat_after_s < 0:
            raise ValueError("gesture stability settings are invalid")
        self.stable_frames = stable_frames
        self.repeat_after_s = repeat_after_s
        self._candidate = ""
        self._count = 0
        self._last_emitted = ""
        self._last_emitted_at = float("-inf")

    def evaluate(self, gesture: str, now: float | None = None) -> str:
        current = time.monotonic() if now is None else now
        if not gesture:
            self._candidate = ""
            self._count = 0
            return ""
        if gesture != self._candidate:
            self._candidate = gesture
            self._count = 1
        else:
            self._count += 1
        if self._count < self.stable_frames:
            return ""
        if gesture == self._last_emitted and current - self._last_emitted_at < self.repeat_after_s:
            return ""
        self._last_emitted = gesture
        self._last_emitted_at = current
        return gesture
