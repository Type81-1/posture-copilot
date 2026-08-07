# Human Recognition extension

This extension supplies posture, fall-state and limited gesture-translation
events to the FastAPI backend. It works without a drone and supports three
input modes: deterministic simulation, a local video file, or a webcam/stream.

Run the dependency-free mock publisher after FastAPI is running:

```powershell
python extension/posture_guardian/mock_monitor.py --loop
```

Run the complete three-feature simulation after FastAPI is running:

```powershell
python extension/posture_guardian/recognition_monitor.py --simulate --loop
```

Run a webcam with MediaPipe inference:

```powershell
pip install -r extension/posture_guardian/requirements.txt
python extension/posture_guardian/recognition_monitor.py --source 0 --preview --demo-thresholds
```

Run a video file:

```powershell
python extension/posture_guardian/recognition_monitor.py --source C:\path\demo.mp4 --loop --preview
```

Run the complete B4 path without FastAPI or any other team dependency:

```powershell
python extension/posture_guardian/posture_publisher.py --simulate --local-only --interval 0
```

Publishing failures are written to `logs/posture_guardian.jsonl` and do not
terminate the simulation loop. See `B4_INTEGRATION.md` for the frozen B3 input
and A3/A4 handoff contracts.

Run the rules tests:

```powershell
python -m unittest discover extension/posture_guardian/tests
```

The real-time adapter uses MediaPipe Pose and Hands. Its six translated gestures
are a project-specific prototype vocabulary, not a complete standard sign
language system. Gesture output is informational only and never triggers flight.
