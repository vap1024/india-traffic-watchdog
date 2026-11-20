"""Strict JSON configuration loading."""
import json
import math
import shlex
from pathlib import Path

REQUIRED = {"counter_source", "cycle_cap_gb", "meter_ratio", "cycle_used_at_anchor_gb", "anchor_accumulated_gb", "burn_alert_gb_day", "min_days_left", "min_left_gb"}
OPTIONAL = {"counter_file", "command", "interface", "state_file", "history_file"}
DEFAULTS = {"meter_ratio": 1.0, "cycle_used_at_anchor_gb": 0.0, "anchor_accumulated_gb": 0.0}

class ConfigError(ValueError):
    pass

def load_config(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"config: {exc}") from None
    if not isinstance(data, dict):
        raise ConfigError("config: expected an object")
    unknown = set(data) - REQUIRED - OPTIONAL
    if unknown:
        key = sorted(unknown)[0]
        raise ConfigError(f"{key}: unknown field")
    for key in REQUIRED - set(data):
        if key not in DEFAULTS:
            raise ConfigError(f"{key}: required field missing")
    cfg = {**DEFAULTS, **data}
    if cfg.get("counter_source") not in ("file", "command"):
        raise ConfigError("counter_source: must be 'file' or 'command'")
    for key in ("cycle_cap_gb", "meter_ratio", "cycle_used_at_anchor_gb", "anchor_accumulated_gb", "burn_alert_gb_day", "min_days_left", "min_left_gb"):
        value = cfg[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ConfigError(f"{key}: must be a number")
        if not math.isfinite(value):
            raise ConfigError(f"{key}: must be finite")
        if value < 0 or (key == "meter_ratio" and value == 0):
            raise ConfigError(f"{key}: must be {'greater than' if key == 'meter_ratio' else 'at least'} 0")
    if cfg["counter_source"] == "file" and not isinstance(cfg.get("counter_file"), str):
        raise ConfigError("counter_file: required string for file source")
    if cfg["counter_source"] == "command" and not isinstance(cfg.get("command"), str):
        raise ConfigError("command: required string for command source")
    if cfg["counter_source"] == "command":
        try:
            if not shlex.split(cfg["command"]):
                raise ConfigError("command: must not be empty")
        except ValueError as exc:
            raise ConfigError(f"command: {exc}") from None
    if "interface" in cfg and not isinstance(cfg["interface"], str):
        raise ConfigError("interface: must be a string")
    for key in ("state_file", "history_file"):
        if key in cfg and not isinstance(cfg[key], str):
            raise ConfigError(f"{key}: must be a string")
    return cfg
