"""The beta record's end (forward/beta.py): December's reports and the final report, once every track has reached the close
of December 31, 2026, and never before. No network."""
import csv
import datetime as dt
import json

from forward import beta, joe10, tiers


def write_track(path, name, start, days, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, ["date", "stock_share", name, "spy"])
        w.writeheader()
        day, v, s = start, 1.0, 1.0
        for _ in range(days):
            w.writerow({"date": day.isoformat(), "stock_share": "0.5", name: f"{v:.8f}", "spy": f"{s:.8f}"})
            day += dt.timedelta(days=1 if day.weekday() < 4 else 3)
            v *= 1 + value
            s *= 1.001
    return day


def test_the_final_report_waits_for_every_track_and_is_written_once(tmp_path, monkeypatch):
    monkeypatch.setattr(joe10, "STATE", tmp_path / "state" / "joe10.json")
    monkeypatch.setattr(joe10, "TRACK", tmp_path / "data" / "joe10.csv")
    monkeypatch.setattr(joe10, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(tiers, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(tiers, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(tiers, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(beta, "FINAL", tmp_path / "reports" / "beta-final.md")
    (tmp_path / "state").mkdir()
    for name, start in (("joe10", dt.date(2026, 11, 6)), ("joe25", dt.date(2026, 11, 24)), ("joe50", dt.date(2026, 11, 24)), ("joe100", dt.date(2026, 11, 24))):
        write_track(beta.track_path(name), name, start, 30, 0.0005)
        beta.state_path(name).write_text(json.dumps({"last_date": "2026-12-30"}))
    assert beta.final() is None                                  # one close to go
    for name in beta.TRACKS:
        beta.state_path(name).write_text(json.dumps({"last_date": "2026-12-31"}))
    path = beta.final()
    text = path.read_text()
    for label in ("Joe 10 by Size", "Joe 25 by Size", "Joe 50 by Size", "Joe 100 by Size"):
        assert f"| {label} |" in text
    assert "will not be made" in text and "PREREGISTRATION-JOE20.md" in text
    assert (tmp_path / "reports" / "joe10-2026-12.md").exists() and (tmp_path / "reports" / "joe100-2026-12.md").exists()
    assert beta.final() is None                                  # once
