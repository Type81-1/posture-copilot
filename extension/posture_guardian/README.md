# Posture Guardian starter

This directory is the B-team boundary. The server and frontend consume only
the frozen posture event contract; model internals can evolve independently.

Run the dependency-free mock publisher after FastAPI is running:

```powershell
python extension/posture_guardian/mock_monitor.py --loop
```

Run the rules tests:

```powershell
python -m unittest discover extension/posture_guardian/tests
```

The initial `posture_monitor.py` is intentionally a model adapter scaffold for
B1-B3. It must ultimately read the newest frame, run YOLO11n-pose, calculate
calibrated metrics, pass the raw state through `PostureRuleEngine`, and publish
the resulting event to `/api/posture/publish`.
