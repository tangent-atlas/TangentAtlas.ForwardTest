"""The daily timestamps (forward/stamp.py), with a stand-in for the OpenTimestamps client."""
import datetime as dt
import hashlib
from pathlib import Path

from forward import stamp

DAY = dt.date(2027, 1, 5)


def client(command, path):
    if command == "stamp":
        Path(path + ".ots").write_bytes(b"pending")
    else:
        Path(path + ".bak").write_bytes(Path(path).read_bytes())
        Path(path).write_bytes(b"proof" + stamp.CONFIRMED)
    return True


def repository(root):
    (root / "data").mkdir()
    (root / "data" / "joe20.csv").write_text("date\n")
    (root / "data" / ".gitkeep").write_text("")
    (root / "PREREGISTRATION-JOE20.md").write_text("rules")
    (root / "README.md").write_text("not in the list")
    return root


def test_a_list_holds_each_published_file_and_its_hash(tmp_path):
    path = stamp.stamp(repository(tmp_path), DAY, client)
    assert path.name == "2027-01-05.sha256" and Path(f"{path}.ots").exists()
    assert path.read_text() == (f"{hashlib.sha256(b'rules').hexdigest()}  PREREGISTRATION-JOE20.md\n"
                                f"{hashlib.sha256(b'date' + chr(10).encode()).hexdigest()}  data/joe20.csv\n")


def test_a_list_is_never_written_over(tmp_path):
    root = repository(tmp_path)
    first = stamp.stamp(root, DAY, client)
    kept = first.read_text()
    assert stamp.stamp(root, DAY, client) is None                       # nothing changed: nothing added
    (root / "data" / "joe20.csv").write_text("date\n2027-01-05\n")
    assert stamp.stamp(root, DAY, client).name == "2027-01-05-2.sha256"
    assert first.read_text() == kept
    assert stamp.stamp(root, DAY + dt.timedelta(days=1), client) is None


def test_no_proof_leaves_no_list(tmp_path):
    root = repository(tmp_path)
    assert stamp.stamp(root, DAY, lambda *a: False) is None

    def missing(*a):
        raise FileNotFoundError("ots")
    assert stamp.stamp(root, DAY, missing) is None
    assert not list((root / "timestamps").iterdir())


def test_a_proof_is_completed_once_and_then_left_alone(tmp_path):
    root = repository(tmp_path)
    proof = Path(f"{stamp.stamp(root, DAY, client)}.ots")
    assert stamp.complete(root, DAY, lambda *a: False) == 1             # Bitcoin hasn't confirmed it yet
    assert stamp.complete(root, DAY + dt.timedelta(days=1), client) == 0
    assert stamp.CONFIRMED in proof.read_bytes() and not Path(f"{proof}.bak").exists()

    def refuse(*a):
        raise AssertionError("a confirmed proof is not asked after again")
    assert stamp.complete(root, DAY + dt.timedelta(days=2), refuse) == 0
