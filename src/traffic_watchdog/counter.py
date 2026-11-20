"""Counter source reading and parsing."""
import re
import shlex
import subprocess
from pathlib import Path

class CounterError(RuntimeError):
    pass

def parse_counter(text, interface=None):
    stripped = text.strip()
    if re.fullmatch(r"\d+", stripped):
        return int(stripped)
    found = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name, tail = line.split(":", 1)
        fields = tail.split()
        if len(fields) >= 16 and all(x.isdigit() for x in (fields[0], fields[8])):
            found[name.strip()] = int(fields[0]) + int(fields[8])
    if interface is None and len(found) == 1:
        return next(iter(found.values()))
    if interface in found:
        return found[interface]
    if interface is None and found:
        raise CounterError("counter: interface is required when multiple interfaces are present")
    if interface is not None:
        raise CounterError(f"counter: interface {interface!r} not found")
    raise CounterError("counter: input is neither an integer nor valid proc net dev data")

def read_counter(cfg):
    try:
        if cfg["counter_source"] == "file":
            raw = Path(cfg["counter_file"]).read_text(encoding="utf-8")
        else:
            command = shlex.split(cfg["command"])
            if not command:
                raise CounterError("counter: command is empty")
            result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
            raw = result.stdout
        return parse_counter(raw, cfg.get("interface"))
    except CounterError:
        raise
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise CounterError(f"counter: {exc}") from None
