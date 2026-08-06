---
name: drone-copilot
description: Query a Crazyflie drone and send carefully gated flight commands through the local copilot API.
---

# Drone Copilot

Use `../copilot_ctl.py` for every drone status query and flight command. Its JSON output is the source of truth. Never claim that an action happened unless the response contains `"delivered":true`.

## Commands

```bash
python ../copilot_ctl.py status
python ../copilot_ctl.py posture
python ../copilot_ctl.py mission start --mode dry_run
python ../copilot_ctl.py mission pause
python ../copilot_ctl.py mission resume
python ../copilot_ctl.py mission return
python ../copilot_ctl.py mission land
python ../copilot_ctl.py mission abort
python ../copilot_ctl.py command takeoff --height 0.5
python ../copilot_ctl.py command move --vx 0.2 --vy 0 --vz 0 --yawrate 0
python ../copilot_ctl.py command forward --distance 0.2
python ../copilot_ctl.py command back --distance 0.2
python ../copilot_ctl.py command left --distance 0.2
python ../copilot_ctl.py command right --distance 0.2
python ../copilot_ctl.py command up --distance 0.2
python ../copilot_ctl.py command down --distance 0.2
python ../copilot_ctl.py command land
python ../copilot_ctl.py command stop
python ../copilot_ctl.py command estop
```

## Safety Rules

1. Run `status` before any takeoff or movement and verify that `gate.enabled` is true.
2. Before takeoff, require a reported battery voltage of at least 3.5 V. If voltage is unavailable, tell the user and ask for confirmation before continuing.
3. Send one discrete action at a time. Re-read status before the next action so telemetry can confirm the result.
4. Keep takeoff height between 0.1 and 1.5 m, movement speed at or below 0.5 m/s, yaw rate at or below 120 degrees/s, and step distance between 0.05 and 1.0 m.
5. When `delivered` is false, report the exact `reason` value to the user. Do not paraphrase it as success.
6. End every completed flight task with `land`, then query status and report the latest altitude and link state.
7. Use `stop` to halt movement while retaining flight control. Use `estop` only for an immediate safety emergency because it cuts the motors.
8. Never attempt to open or bypass the human flight gate. The operator must enable it in the `/copilot` page.
9. Treat posture events as health reminders, not medical diagnoses. Report low-confidence and `unknown` states honestly.
10. Observation missions are dry-run only in this starter. Never work around a `real_mode_not_enabled` response.
11. Use one high-level mission action at a time. Do not synthesize an orbit from repeated low-level movement commands.
