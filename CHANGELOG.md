## Unreleased

- Reject non-finite values in state and history data and in the CLI `--now` option.
- Skip negative values in history data.

## v0.1.0 — 2026-11-23

- Added strict JSON configuration, file and command counter readers, and proc-style interface parsing.
- Added reset-aware accumulation, atomic state replacement, CSV history, quota estimates, burn-rate alerts, and documented exit codes.
- Added deterministic synthetic burn-spike demo, pytest coverage, and a Python 3.11/3.12 CI workflow.
- Final test count: 37 tests.
