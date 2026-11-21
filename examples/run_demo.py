"""Create a deterministic synthetic burn-rate demonstration."""
import json
import contextlib
import io
import sys
import tempfile
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_watchdog.cli import main

def run(output_path=None):
    readings = [0, 10_000_000_000, 20_000_000_000, 120_000_000_000, 220_000_000_000]
    with tempfile.TemporaryDirectory() as temp:
        base = Path(temp)
        counter = base / "counter.txt"
        cfg = {
            "counter_source": "file", "counter_file": str(counter),
            "state_file": str(base / "state"), "history_file": str(base / "history"),
            "cycle_cap_gb": 1000, "meter_ratio": 1.0,
            "cycle_used_at_anchor_gb": 0, "anchor_accumulated_gb": 0,
            "burn_alert_gb_day": 50, "min_days_left": 5, "min_left_gb": 100,
        }
        config = base / "config.json"
        config.write_text(json.dumps(cfg), encoding="utf-8")
        outputs = []
        for day, amount in enumerate(readings):
            counter.write_text(str(amount), encoding="utf-8")
            capture = io.StringIO()
            with contextlib.redirect_stdout(capture):
                code = main(["check", "--config", str(config), "--now", str(day * 86400)])
            outputs.append((capture.getvalue().strip(), code))
        report = "# Synthetic burn-rate demo\n\n" + "\n".join(f"Day {i}:\n\n```text\n{line}\n```\n\nExit: {code}\n" for i, (line, code) in enumerate(outputs)) + "\nThe spike triggers a burn alert while substantial quota remains.\n"
        output = Path(output_path) if output_path is not None else ROOT / "examples" / "demo_report.md"
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(report, encoding="utf-8")
        return 0

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output")
    raise SystemExit(run(parser.parse_args().output))
