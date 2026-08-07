"""Central configuration for the recognition backend.

All tunable parameters live here. Override via environment variables, e.g.:
    $env:OFFLINE_THRESHOLD_S=15
    $env:HISTORY_MAX_LEN=30
"""
import os


def _env_int(key: str, default: int) -> int:
    val = os.getenv(key)
    return int(val) if val else default


def _env_float(key: str, default: float) -> float:
    val = os.getenv(key)
    return float(val) if val else default


# Server
HOST = os.getenv("RECOGNITION_HOST", "127.0.0.1")
PORT = _env_int("RECOGNITION_PORT", 8000)

# Offline detection: module is offline if no POST within this many seconds
OFFLINE_THRESHOLD_S = _env_float("OFFLINE_THRESHOLD_S", 10.0)

# History: max number of recent events kept per module
HISTORY_MAX_LEN = _env_int("HISTORY_MAX_LEN", 20)

# Logging level: DEBUG, INFO, WARNING, ERROR
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

# Simulator defaults
SIM_BASE_URL = os.getenv("SIM_BASE_URL", "http://127.0.0.1:8000")
SIM_INTERVAL_S = _env_float("SIM_INTERVAL_S", 2.0)
SIM_SCENARIO_FILE = os.getenv("SIM_SCENARIO_FILE", "scenarios.json")
