import json
import os
import subprocess
import sys
from pathlib import Path
import pytest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from traffic_watchdog.config import ConfigError, load_config
from traffic_watchdog.counter import CounterError, parse_counter
from traffic_watchdog.evaluate import evaluate
from traffic_watchdog.state import load_state, read_history, update_state
from traffic_watchdog.cli import main

BASE = {"counter_source":"file", "counter_file":"counter", "cycle_cap_gb":1000, "meter_ratio":1.0, "cycle_used_at_anchor_gb":0, "anchor_accumulated_gb":0, "burn_alert_gb_day":50, "min_days_left":5, "min_left_gb":100}

def test_plain_counter(): assert parse_counter("123\n") == 123
def test_whitespace_integer(): assert parse_counter(" 123 ") == 123
def test_proc_counter(): assert parse_counter("eth0: 10 0 0 0 0 0 0 0 20 0 0 0 0 0 0 0\n", "eth0") == 30
def test_proc_single_interface_infers(): assert parse_counter("e: 3 0 0 0 0 0 0 0 4 0 0 0 0 0 0 0") == 7
def test_proc_missing_interface():
    with pytest.raises(CounterError, match="not found"): parse_counter("e: 3 0 0 0 0 0 0 0 4 0 0 0 0 0 0 0", "x")
def test_proc_multiple_requires_interface():
    with pytest.raises(CounterError, match="required"): parse_counter("e: 3 0 0 0 0 0 0 0 4 0 0 0 0 0 0 0\nf: 3 0 0 0 0 0 0 0 4 0 0 0 0 0 0 0")
def test_garbage_rejected():
    with pytest.raises(CounterError): parse_counter("oops")
def test_reset_accumulates(tmp_path):
    s, h = tmp_path / "s", tmp_path / "h"
    assert update_state(s,h,100,0) == 100
    assert update_state(s,h,150,10) == 150
    assert update_state(s,h,20,20) == 170
def test_first_state():
    assert load_state("/unlikely/no/state") is None
@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
def test_state_rejects_non_finite_accumulated(tmp_path, value):
    state = tmp_path / "state"
    state.write_text(f"100,{value}\n")
    with pytest.raises(ValueError, match="state_file: invalid state"):
        load_state(state)
@pytest.mark.parametrize("column,value", [(0, "nan"), (0, "inf"), (1, "nan"), (1, "inf")])
def test_history_skips_non_finite_values_and_keeps_valid_rows(tmp_path, column, value):
    history = tmp_path / "history"
    row = ["86400", "25"]
    row[column] = value
    history.write_text(f"0,0\n{','.join(row)}\n172800,50\n")
    assert read_history(history) == [(0.0, 0.0), (172800.0, 50.0)]
@pytest.mark.parametrize("column", [0, 1])
def test_history_skips_negative_values_and_keeps_valid_rows(tmp_path, column):
    history = tmp_path / "history"
    row = ["86400", "25"]
    row[column] = "-1"
    history.write_text(f"0,0\n{','.join(row)}\n172800,50\n")
    assert read_history(history) == [(0.0, 0.0), (172800.0, 50.0)]
def test_atomic_state_content(tmp_path):
    s,h=tmp_path/"s",tmp_path/"h"; update_state(s,h,44,1)
    assert s.read_text() == "44,44\n" and {p.name for p in tmp_path.iterdir()} == {"s", "h"}
    # A failed replacement cleans its temporary file and preserves the old state.
    with patch("traffic_watchdog.state.os.replace", side_effect=OSError("simulated replace failure")):
        with pytest.raises(OSError): update_state(s,h,55,2)
    assert s.read_text() == "44,44\n" and {p.name for p in tmp_path.iterdir()} == {"s", "h"}
def test_history_rows(tmp_path):
    s,h=tmp_path/"s",tmp_path/"h"; update_state(s,h,10,12)
    assert h.read_text() == "12.000000,1e-08\n"
def test_first_burn_na():
    r=evaluate([(0, 1)], 1_000_000_000, BASE); assert r["burn"] is None and r["days"] is None
def test_zero_elapsed_burn_na():
    assert evaluate([(0,1),(0,2)],2_000_000_000,BASE)["burn"] is None
def test_burn_math():
    r=evaluate([(0,0),(86400,25)], 25_000_000_000, BASE); assert r["burn"] == 25
def test_quota_anchor_ratio():
    c={**BASE,"cycle_used_at_anchor_gb":30,"anchor_accumulated_gb":10,"meter_ratio":2}
    r=evaluate([(0,0)],15_000_000_000,c); assert r["used"] == 40 and r["left"] == 960
def test_alert_burn():
    assert evaluate([(0,0),(86400,60)],60_000_000_000,BASE)["alerts"] == ["BURN"]
def test_alert_days():
    c={**BASE,"min_days_left":10}; assert "DAYS" in evaluate([(0,0),(86400,100)],100_000_000_000,c)["alerts"]
def test_alert_left():
    c={**BASE,"cycle_cap_gb":100,"min_left_gb":100}; assert "LEFT" in evaluate([(0,0)],0,c)["alerts"]
def test_combined_alerts():
    c={**BASE,"min_days_left":10,"cycle_cap_gb":200,"min_left_gb":150}; assert evaluate([(0,0),(86400,100)],100_000_000_000,c)["alerts"] == ["BURN","DAYS","LEFT"]
def test_no_burn_no_days():
    assert evaluate([(0,0),(86400,0)],0,BASE)["days"] is None
def test_valid_config(tmp_path):
    p=tmp_path/"c"; p.write_text(json.dumps(BASE)); assert load_config(p)["meter_ratio"] == 1
def test_unknown_config_key(tmp_path):
    p=tmp_path/"c"; p.write_text(json.dumps({**BASE,"extra":1}))
    with pytest.raises(ConfigError,match="extra"): load_config(p)
def test_missing_config_key(tmp_path):
    p=tmp_path/"c"; c=BASE.copy(); del c["cycle_cap_gb"]; p.write_text(json.dumps(c))
    with pytest.raises(ConfigError,match="cycle_cap_gb"): load_config(p)
@pytest.mark.parametrize("key,value",[("cycle_cap_gb",True),("burn_alert_gb_day","4"),("min_left_gb",-1),("meter_ratio",0)])
def test_invalid_number(tmp_path,key,value):
    p=tmp_path/"c"; p.write_text(json.dumps({**BASE,key:value}))
    with pytest.raises(ConfigError,match=key): load_config(p)
def test_invalid_source(tmp_path):
    p=tmp_path/"c"; p.write_text(json.dumps({**BASE,"counter_source":"bad"}))
    with pytest.raises(ConfigError,match="counter_source"): load_config(p)
def test_cli_clean_exit(tmp_path):
    c=tmp_path/"c.json"; counter=tmp_path/"count"; counter.write_text("0")
    cfg={**BASE,"counter_file":str(counter),"state_file":str(tmp_path/"s"),"history_file":str(tmp_path/"h")}
    c.write_text(json.dumps(cfg)); assert main(["check","--config",str(c),"--now","0"]) == 0
def test_cli_counter_failure_code3(tmp_path,capsys):
    state, history = tmp_path/"state", tmp_path/"history"
    state.write_bytes(b"10,10\n"); history.write_bytes(b"1.000000,1e-08\n")
    before = state.read_bytes(), history.read_bytes()
    c=tmp_path/"c"; c.write_text(json.dumps({**BASE,"counter_file":str(tmp_path/"missing"),"state_file":str(state),"history_file":str(history)})); assert main(["check","--config",str(c)]) == 3
    assert "REACH=FAIL" in capsys.readouterr().out
    assert (state.read_bytes(), history.read_bytes()) == before
def test_cli_config_failure_code2(tmp_path,capsys):
    c=tmp_path/"c"; c.write_text("{}")
    assert main(["check","--config",str(c)]) == 2 and "error:" in capsys.readouterr().err
@pytest.mark.parametrize("now", ["nan", "inf"])
def test_cli_non_finite_now_rejected_without_touching_data(tmp_path, capsys, now):
    counter = tmp_path / "counter"; counter.write_text("0")
    state, history = tmp_path / "state", tmp_path / "history"
    state.write_text("10,10\n"); history.write_text("1,1\n")
    before = state.read_bytes(), history.read_bytes()
    config = tmp_path / "config"
    config.write_text(json.dumps({**BASE, "counter_file": str(counter), "state_file": str(state), "history_file": str(history)}))
    assert main(["check", "--config", str(config), "--now", now]) == 2
    captured = capsys.readouterr()
    assert "error:" in captured.err and "Traceback" not in captured.err
    assert (state.read_bytes(), history.read_bytes()) == before
@pytest.mark.parametrize("now", ["nan", "inf"])
def test_cli_non_finite_now_does_not_create_data_files(tmp_path, capsys, now):
    counter = tmp_path / "counter"; counter.write_text("0")
    state, history = tmp_path / "state", tmp_path / "history"
    config = tmp_path / "config"
    config.write_text(json.dumps({**BASE, "counter_file": str(counter), "state_file": str(state), "history_file": str(history)}))
    assert main(["check", "--config", str(config), "--now", now]) == 2
    assert not state.exists() and not history.exists()
    assert "error:" in capsys.readouterr().err
def test_cli_nan_history_row_does_not_poison_burn(tmp_path, capsys):
    counter = tmp_path / "counter"; counter.write_text("30000000000")
    state, history = tmp_path / "state", tmp_path / "history"
    state.write_text("30000000000,30000000000\n")
    history.write_text("0,0\n86400,10\n172800,nan\n")
    config = tmp_path / "config"
    config.write_text(json.dumps({**BASE, "counter_file": str(counter), "state_file": str(state), "history_file": str(history)}))
    assert main(["check", "--config", str(config), "--now", "259200"]) == 0
    output = capsys.readouterr().out
    assert "BURN_GB_DAY=10.00" in output and "nan" not in output.lower()
def test_cli_negative_history_row_does_not_poison_burn(tmp_path, capsys):
    counter = tmp_path / "counter"; counter.write_text("30000000000")
    state, history = tmp_path / "state", tmp_path / "history"
    state.write_text("30000000000,30000000000\n")
    history.write_text("0,0\n86400,10\n172800,-990\n")
    config = tmp_path / "config"
    config.write_text(json.dumps({**BASE, "counter_file": str(counter), "state_file": str(state), "history_file": str(history)}))
    assert main(["check", "--config", str(config), "--now", "259200"]) == 0
    assert "BURN_GB_DAY=10.00" in capsys.readouterr().out
def test_cli_non_utf8_config_code2(tmp_path,capsys):
    c=tmp_path/"c"; c.write_bytes(b"\xff")
    assert main(["check","--config",str(c)]) == 2
    captured=capsys.readouterr(); assert "error:" in captured.err and "Traceback" not in captured.err
def test_cli_unclosed_command_quote_is_config_error(tmp_path,capsys):
    c=tmp_path/"c"; c.write_text(json.dumps({**BASE,"counter_source":"command","command":"'unterminated"}))
    assert main(["check","--config",str(c)]) == 2
    assert "error:" in capsys.readouterr().err
def test_cli_alert_code1(tmp_path):
    cfg={**BASE,"burn_alert_gb_day":1,"counter_file":str(tmp_path/"count"),"state_file":str(tmp_path/"s"),"history_file":str(tmp_path/"h")}
    p=tmp_path/"cfg"; p.write_text(json.dumps(cfg)); count=tmp_path/"count"
    count.write_text("0"); assert main(["check","--config",str(p),"--now","0"]) == 0
    count.write_text("10000000000"); assert main(["check","--config",str(p),"--now","86400"]) == 1
def test_cli_sequential_spike_history_burn_and_alert(tmp_path,capsys):
    counter=tmp_path/"count"; config=tmp_path/"cfg"
    cfg={**BASE,"burn_alert_gb_day":50,"counter_file":str(counter),"state_file":str(tmp_path/"s"),"history_file":str(tmp_path/"h")}
    config.write_text(json.dumps(cfg))
    outputs=[]; codes=[]
    for day, value in enumerate([0,10_000_000_000,110_000_000_000,210_000_000_000]):
        counter.write_text(str(value))
        codes.append(main(["check","--config",str(config),"--now",str(day*86400)]))
        outputs.append(capsys.readouterr().out)
    assert codes == [0,0,1,1]
    assert "BURN_GB_DAY=100.00" in outputs[2] and "ALERTS=BURN" in outputs[2]
    assert "BURN_GB_DAY=100.00" in outputs[3] and "ALERTS=BURN" in outputs[3]
    assert "DAYS_LEFT=8.90" in outputs[2]
    assert "DAYS_LEFT=7.90" in outputs[3]
def test_history_append_failure_preserves_state(tmp_path):
    s,h=tmp_path/"s",tmp_path/"history-dir"; h.mkdir(); s.write_text("44,44\n")
    with pytest.raises(OSError): update_state(s,h,55,2)
    assert s.read_text() == "44,44\n"
def test_demo_reproducible(tmp_path):
    output=tmp_path/"demo.md"
    subprocess.run([sys.executable,str(ROOT/"examples/run_demo.py"),"--output",str(output)],check=True)
    assert output.read_bytes() == (ROOT/"examples/demo_report.md").read_bytes()
    report=output.read_text()
    assert "BURN_GB_DAY=100.00" in report and "ALERTS=BURN" in report
