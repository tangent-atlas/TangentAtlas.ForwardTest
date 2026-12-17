import csv
import json

from forward import ledger


def snapshot(day, values, cash, breaches=()):
    histories, positions = [], []
    for member, (value, ret), c in zip(ledger.MEMBERS, values, cash):
        histories.append({"accountId": member.account_id, "days": [
            {"date": "2026-12-30", "value": 1_000_000, "flow": 0, "return": None},
            {"date": day, "value": value, "flow": 0, "return": ret}]})
        positions.append({"accountId": member.account_id, "assetType": "Cash", "quantity": c})
        positions.append({"accountId": member.account_id, "assetType": "Fund", "quantity": 100})
    return {"tenantId": ledger.tenant_id(), "day": day, "histories": histories, "positions": positions, "breaches": list(breaches)}


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "ROOT", tmp_path)
    (tmp_path / "data").mkdir()
    with (tmp_path / "data" / "joe20.csv").open("w") as f:
        f.write("date,stock_share,joe20,spy\n2026-12-30,1,100,100\n2026-12-31,1,101,100.5\n")
    monkeypatch.setenv("LEDGER_DIR", str(tmp_path / "private"))


def write(folder, snap):
    path = folder / ledger.tenant_id() / f"{snap['day']}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(snap))


def test_keys_are_the_ledgers():
    # The C# key is a SHA-256 of the prefixed name, version 8, RFC variant.
    key = ledger.key_for("tenant")
    assert key.version == 8 and key.variant == "specified in RFC 4122"
    assert len({m.account_id for m in ledger.MEMBERS}) == 3


def test_a_day_is_recorded_once_beside_its_model(tmp_path, monkeypatch, capsys):
    setup(tmp_path, monkeypatch)
    folder = tmp_path / "in"
    write(folder, snapshot("2026-12-31", [(1_010_000, 0.01), (1_005_000, 0.005), (1_004_900, 0.0049)], [1000, 0, 2000]))
    assert ledger.daily(folder) == 0
    assert ledger.daily(folder) == 0
    rows = list(csv.DictReader((tmp_path / "data" / "ledger-joe20-size.csv").open()))
    assert len(rows) == 1 and rows[0]["date"] == "2026-12-31"
    assert abs(float(rows[0]["gap"])) < 1e-9                       # 1% beside the model's 1%
    spy = list(csv.DictReader((tmp_path / "data" / "ledger-spy-fully-invested.csv").open()))
    assert abs(float(spy[0]["gap"]) - (0.0049 - 0.005)) < 1e-9
    assert (tmp_path / "private" / "2026-12-31.json").exists()
    assert "Every rule" in capsys.readouterr().out


def test_spy_fully_invested_must_reinvest_within_a_close(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    for day in ("2026-12-31", "2027-01-04"):
        folder = tmp_path / day
        write(folder, snapshot(day, [(1e6, 0.0)] * 3, [0, 0, 6000]))
        result = ledger.daily(folder)
    assert result == 1


def test_a_missing_account_or_a_breach_is_reported(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    snap = snapshot("2026-12-31", [(1e6, 0.0)] * 3, [0, 0, 0],
                    breaches=[{"rule": "Drift", "nodeId": str(ledger.key_for("portfolio/joe20-size")), "message": "off"}])
    snap["histories"] = snap["histories"][1:]
    days = {m.slug: ledger.account_day(snap, m) for m in ledger.MEMBERS}
    problems = ledger.check(snap, days, {})
    assert any("no account history" in p for p in problems) and any("Drift" in p for p in problems)


def test_no_file_is_not_a_failure(tmp_path, monkeypatch):
    setup(tmp_path, monkeypatch)
    (tmp_path / "empty").mkdir()
    assert ledger.daily(tmp_path / "empty") == 0
