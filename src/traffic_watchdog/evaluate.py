"""Pure quota and alert calculations."""
BYTES_PER_GB = 1_000_000_000

def evaluate(history, accumulated_bytes, cfg):
    accumulated_gb = accumulated_bytes / BYTES_PER_GB
    burn = None
    if len(history) >= 2:
        (t0, a0), (t1, a1) = history[-2:]
        elapsed = (t1 - t0) / 86400
        if elapsed > 0:
            burn = (a1 - a0) / elapsed
    used = cfg["cycle_used_at_anchor_gb"] + (accumulated_gb - cfg["anchor_accumulated_gb"]) * cfg["meter_ratio"]
    left = cfg["cycle_cap_gb"] - used
    days = left / burn if burn is not None and burn > 0 else None
    alerts = []
    if burn is not None and burn > cfg["burn_alert_gb_day"]:
        alerts.append("BURN")
    if days is not None and days <= cfg["min_days_left"]:
        alerts.append("DAYS")
    if left <= cfg["min_left_gb"]:
        alerts.append("LEFT")
    return {"used": used, "left": left, "burn": burn, "days": days, "alerts": alerts}

def status_line(result):
    fmt = lambda n: "n/a" if n is None else f"{n:.2f}"
    alerts = ",".join(result["alerts"]) or "NONE"
    return f"REACH=OK EST_USED_GB={fmt(result['used'])} LEFT_GB={fmt(result['left'])} BURN_GB_DAY={fmt(result['burn'])} DAYS_LEFT={fmt(result['days'])} ALERTS={alerts}"
