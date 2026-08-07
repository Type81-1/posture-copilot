# B4 integration record

## Ownership

B4 owns the reminder state machine, frozen posture event construction, resilient
HTTP publishing, local JSONL logs, and B-team integration. B4 does not own video
capture, pose inference, calibrated metrics, FastAPI routes, frontend TTS, or
flight commands.

## Input from B3

```json
{
  "state": "head_down",
  "confidence": 0.87,
  "source_status": "live",
  "metrics": {
    "head_pitch_deg": 23.5,
    "person_scale": 0.31,
    "landmarks_visible": 0.92
  }
}
```

`state` must be `normal`, `head_down`, `too_close`, or `unknown`.
`source_status` must be `live`, `replay`, or `unavailable`. B3 must not generate
`requires_reminder`; only `PostureRuleEngine` owns that field.

## Timing semantics

- An abnormal candidate becomes active after 5 continuous seconds.
- Normal becomes active after 3 continuous seconds of recovery.
- Reminder events are pulses. A new `true` pulse is allowed only after the
  30-second cooldown.
- Pausing suppresses reminder pulses but continues posture observation.
- Low confidence, an invalid state, or an unavailable source becomes `unknown`
  and never creates a reminder.
- Switching between abnormal types restarts the 5-second persistence timer.

## Independent verification

```powershell
python -m unittest discover extension/posture_guardian/tests -v
python -m compileall -q extension/posture_guardian
python extension/posture_guardian/posture_publisher.py --simulate --local-only --interval 0
```

The local-only command requires no model, camera, FastAPI service, frontend, or
drone. It writes JSONL records to `logs/posture_guardian.jsonl`; raw frames and
tokens are never logged.

## A3 integration

When FastAPI is available:

```powershell
python extension/posture_guardian/posture_publisher.py --simulate --interval 1
Invoke-RestMethod http://127.0.0.1:8000/api/posture/current
```

Set `COPILOT_TOKEN` only if A3 enables the telemetry token. HTTP failures are
logged and returned to the loop instead of terminating posture processing.

## Pending external integration

- B1: supply `source_status` and the newest frame without storing raw video.
- B2/B3: replace simulated inputs with the final inference and metric adapter.
- A3: confirm authentication and error response behavior for the publish route.
- A4: consume each `requires_reminder=true` value as one TTS trigger pulse.
