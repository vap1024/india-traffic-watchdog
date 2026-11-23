# india-traffic-watchdog

A small Python 3.11+ watchdog for a host with a metered traffic quota. It reads a monotonic byte counter, preserves accumulated traffic across counter resets, estimates quota usage, and reports both remaining quota and current burn rate.

## Why rate matters

A stock-only watchdog can remain quiet while the daily burn rate is already high enough to exhaust a quota before the cycle ends. This package addresses that failure mode by checking burn rate on every run alongside remaining quota. The example uses synthetic round values only.

## Install and run

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install .
traffic-watchdog check --config /path/to/config.json
```

The configured counter can be a plain integer file, a `/proc/net/dev`-format file plus an interface, or stdout from a command split with `shlex` and run without a shell. State and history paths are configurable; relative paths use the process working directory.

## Configuration

| Key | Required | Meaning |
|---|---|---|
| `counter_source` | yes | `file` or `command` |
| `counter_file` | for file | Counter file path |
| `command` | for command | Executable and arguments whose stdout contains the counter |
| `interface` | no | Interface name for proc-style input |
| `state_file` | no | Atomic state path; defaults to `traffic-watchdog.state` |
| `history_file` | no | CSV history path; defaults to `traffic-watchdog.csv` |
| `cycle_cap_gb` | yes | Cycle quota in decimal GB |
| `meter_ratio` | no | Raw accumulated GB to billed GB multiplier (default 1.0) |
| `cycle_used_at_anchor_gb` | no | Known billed usage at the anchor (default 0) |
| `anchor_accumulated_gb` | no | Accumulated GB at the anchor (default 0) |
| `burn_alert_gb_day` | yes | Alert when burn is greater than this value |
| `min_days_left` | yes | Alert when estimated days remaining is at or below this value |
| `min_left_gb` | yes | Alert when estimated quota remaining is at or below this value |

Copy `examples/config.example.json` and replace its placeholder paths and values. The demo is deterministic: `python3 examples/run_demo.py` writes `examples/demo_report.md`.

## Cron

Run at an interval appropriate for the host counter and quota cycle, for example:

```cron
*/30 * * * * /path/to/venv/bin/traffic-watchdog check --config /path/to/config.json
```

## Output and exit codes

A successful read prints one machine-readable line with `REACH=OK`, estimated used and remaining GB, burn GB/day, days remaining, and alerts. A counter read failure prints `REACH=FAIL` and exits 3.

| Code | Meaning |
|---:|---|
| 0 | No alerts |
| 1 | One or more alerts |
| 2 | Usage, configuration, or persistence error |
| 3 | Counter unreachable or invalid |

## Limits

Burn uses only the latest two history points, so short intervals, counter changes, and transient traffic can make it noisy. Meter ratio and anchor values are estimates. This tool is an operational warning, not a billing source of truth. Keep the state and history files on persistent storage and avoid concurrent invocations against the same files.
