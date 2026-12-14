"""Atomic accumulated-counter state and CSV history."""
import csv
import math
import os
import tempfile
from pathlib import Path


def _atomic_text(path, content):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=target.name + ".", dir=target.parent, text=True)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise

def load_state(path):
    try:
        parts = Path(path).read_text(encoding="utf-8").strip().split(",")
        if len(parts) != 2:
            raise ValueError()
        raw, accumulated = int(parts[0]), float(parts[1])
        if raw < 0 or accumulated < 0 or not math.isfinite(accumulated):
            raise ValueError()
        return raw, accumulated
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        raise ValueError("state_file: invalid state") from None

def update_state(state_path, history_path, raw, now):
    previous = load_state(state_path)
    if previous is None:
        accumulated = float(raw)
    else:
        last_raw, accumulated_before = previous
        delta = raw - last_raw
        if delta < 0:
            delta = raw
        accumulated = accumulated_before + delta
    history = Path(history_path)
    history.parent.mkdir(parents=True, exist_ok=True)
    with history.open("a", encoding="utf-8", newline="") as stream:
        # State keeps bytes; history is the public rate-calculation series in GB.
        csv.writer(stream, lineterminator="\n").writerow([f"{now:.6f}", f"{accumulated / 1_000_000_000:.12g}"])
        stream.flush()
        os.fsync(stream.fileno())
    _atomic_text(state_path, f"{raw},{accumulated:.12g}\n")
    return accumulated

def read_history(path):
    try:
        with Path(path).open(encoding="utf-8", newline="") as stream:
            rows = list(csv.reader(stream))
        points = []
        for row in rows:
            if len(row) != 2:
                continue
            try:
                timestamp, accumulated = float(row[0]), float(row[1])
            except ValueError:
                continue
            if math.isfinite(timestamp) and math.isfinite(accumulated) and timestamp >= 0 and accumulated >= 0:
                points.append((timestamp, accumulated))
        return points
    except FileNotFoundError:
        return []
