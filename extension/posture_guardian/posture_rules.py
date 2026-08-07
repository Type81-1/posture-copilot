"""Deterministic posture timing rules, independent from the vision model."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import time

VALID_STATES = {"normal", "head_down", "too_close", "unknown"}
VALID_SOURCE_STATUSES = {"live", "replay", "unavailable"}


@dataclass(frozen=True)
class PostureDecision:
    state: str
    confidence: float
    duration_s: float
    requires_reminder: bool
    source_status: str
    metrics: dict = field(default_factory=dict)

    def as_event(self) -> dict:
        payload = asdict(self)
        payload.update(
            type="posture",
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        return payload


class PostureRuleEngine:
    """Apply persistence, recovery and reminder cooldown to raw model states."""

    def __init__(
        self,
        abnormal_after_s: float = 5.0,
        recover_after_s: float = 3.0,
        reminder_cooldown_s: float = 30.0,
        minimum_confidence: float = 0.55,
    ) -> None:
        if abnormal_after_s < 0 or recover_after_s < 0 or reminder_cooldown_s < 0:
            raise ValueError("timing thresholds must be non-negative")
        if not 0.0 <= minimum_confidence <= 1.0:
            raise ValueError("minimum_confidence must be between 0 and 1")
        self.abnormal_after_s = abnormal_after_s
        self.recover_after_s = recover_after_s
        self.reminder_cooldown_s = reminder_cooldown_s
        self.minimum_confidence = minimum_confidence
        self._candidate = "unknown"
        self._candidate_since = time.monotonic()
        self._active = "unknown"
        self._last_reminder_at = float("-inf")
        self._paused = False

    def set_paused(self, paused: bool) -> None:
        self._paused = paused

    def evaluate(
        self,
        raw_state: str,
        confidence: float,
        metrics: dict | None = None,
        source_status: str = "live",
        now: float | None = None,
    ) -> PostureDecision:
        current = time.monotonic() if now is None else now
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.0
        if confidence != confidence:  # NaN is not a usable model confidence.
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        metrics = dict(metrics or {})

        if source_status not in VALID_SOURCE_STATUSES:
            source_status = "unavailable"
        if raw_state not in VALID_STATES:
            raw_state = "unknown"
        if confidence < self.minimum_confidence or source_status == "unavailable":
            raw_state = "unknown"

        if raw_state != self._candidate:
            self._candidate = raw_state
            self._candidate_since = current

        duration = max(0.0, current - self._candidate_since)
        if raw_state == "unknown":
            self._active = "unknown"
        elif raw_state == "normal":
            if duration >= self.recover_after_s:
                self._active = "normal"
        elif duration >= self.abnormal_after_s:
            self._active = raw_state

        reminder = False
        if (
            not self._paused
            and self._active in {"head_down", "too_close"}
            and self._active == raw_state
            and duration >= self.abnormal_after_s
            and current - self._last_reminder_at >= self.reminder_cooldown_s
        ):
            reminder = True
            self._last_reminder_at = current

        return PostureDecision(
            state=self._active,
            confidence=confidence,
            duration_s=round(duration, 2),
            requires_reminder=reminder,
            source_status=source_status,
            metrics=metrics,
        )
