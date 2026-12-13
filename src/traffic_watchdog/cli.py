"""Command line entry point."""
import argparse
import math
import sys
import time
from .config import ConfigError, load_config
from .counter import CounterError, read_counter
from .evaluate import evaluate, status_line
from .state import read_history, update_state

def main(argv=None):
    parser = argparse.ArgumentParser(prog="traffic-watchdog")
    sub = parser.add_subparsers(dest="action", required=True)
    check = sub.add_parser("check")
    check.add_argument("--config", required=True)
    check.add_argument("--now", type=float)
    args = parser.parse_args(argv)
    if args.now is not None and not math.isfinite(args.now):
        print("error: --now: must be finite", file=sys.stderr)
        return 2
    try:
        cfg = load_config(args.config)
        state_path = cfg.get("state_file", "traffic-watchdog.state")
        history_path = cfg.get("history_file", "traffic-watchdog.csv")
        raw = read_counter(cfg)
    except CounterError as exc:
        print(f"REACH=FAIL ERROR={exc}", flush=True)
        return 3
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    now = time.time() if args.now is None else args.now
    try:
        history = read_history(history_path)
        accumulated = update_state(state_path, history_path, raw, now)
        result = evaluate(history + [(now, accumulated / 1_000_000_000)], accumulated, cfg)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(status_line(result))
    return 1 if result["alerts"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
