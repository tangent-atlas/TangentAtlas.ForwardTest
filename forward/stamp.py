"""A dated proof of each day's published files, kept by nobody at Tangent Atlas.

    python -m forward.stamp        # after each close, once the day's files are written and before they are committed

A commit's date is whatever its author says, and Zenodo archives this repository once a month. So each daily run also:

- writes timestamps/<run date, UTC>.sha256: the SHA-256 of every published file (the pre-registrations, data/, state/, reports/,
  archive/ and parity/), in the format of `sha256sum`;
- asks OpenTimestamps' free public calendars to anchor that list in the Bitcoin blockchain, and keeps their answer beside it in
  timestamps/<run date>.sha256.ots. Only a hash is sent. Bitcoin confirms it some hours later;
- completes the earlier days' proofs once Bitcoin has confirmed them, so that they no longer depend on the calendars.

A list and its proof are written once: later lists are added, never written over an earlier one (a second run on the same day
that finds something changed writes <run date>-2). A day whose proof could not be had is not stamped later under its own date;
the next run's list covers the same files.

To check a day: `git checkout` the commit that added its list, `sha256sum --check timestamps/<day>.sha256`, then give the list and
its .ots file to https://opentimestamps.org or to `ots verify`.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

from .common import ROOT

FOLDERS = ["archive", "data", "parity", "reports", "state"]
CONFIRMED = bytes.fromhex("0588960d73d71901")      # OpenTimestamps' tag for a proof that ends in a Bitcoin block
PENDING_DAYS = 30                                   # how long an unconfirmed proof is still asked after

Ots = Callable[..., bool]


def ots(*arguments: str) -> bool:
    """Runs the OpenTimestamps client; says whether it succeeded."""
    done = subprocess.run(["ots", *arguments], capture_output=True, text=True, timeout=120)
    if done.returncode:
        print((done.stderr or done.stdout).strip())
    return done.returncode == 0


def listing(root: Path) -> str:
    files = list(root.glob("PREREGISTRATION-*.md"))
    for folder in FOLDERS:
        files += [f for f in (root / folder).rglob("*") if f.is_file() and f.name != ".gitkeep"]
    names = sorted(f.relative_to(root).as_posix() for f in files)
    return "".join(f"{hashlib.sha256((root / name).read_bytes()).hexdigest()}  {name}\n" for name in names)


def run_day(path: Path) -> dt.date:
    return dt.date.fromisoformat(path.name[:10])


def stamp(root: Path, today: dt.date, client: Ots = ots) -> Path | None:
    """Writes and stamps today's list. None if the latest list already says the same, or if no proof could be had (the list is
    then not kept, so a list without a proof is never published)."""
    folder = root / "timestamps"
    folder.mkdir(exist_ok=True)
    text = listing(root)
    lists = sorted(folder.glob("*.sha256"), key=lambda f: (run_day(f), len(f.name), f.name))
    if lists and lists[-1].read_text(encoding="utf-8") == text:
        print(f"Nothing has changed since {lists[-1].name}.")
        return None
    path, n = folder / f"{today.isoformat()}.sha256", 1
    while path.exists():
        n += 1
        path = folder / f"{today.isoformat()}-{n}.sha256"
    path.write_text(text, encoding="utf-8", newline="\n")
    proof = Path(f"{path}.ots")
    try:
        stamped = client("stamp", str(path)) and proof.exists()
    except (OSError, subprocess.TimeoutExpired) as e:
        print(e)
        stamped = False
    if not stamped:
        path.unlink()
        proof.unlink(missing_ok=True)
        return None
    print(f"Stamped {path.name}: {text.count(chr(10))} files.")
    return path


def complete(root: Path, today: dt.date, client: Ots = ots) -> int:
    """Completes the proofs Bitcoin has confirmed since; returns how many are still waiting."""
    waiting = 0
    for proof in sorted((root / "timestamps").glob("*.sha256.ots")):
        if (today - run_day(proof)).days > PENDING_DAYS or CONFIRMED in proof.read_bytes():
            continue
        try:
            client("upgrade", str(proof))          # fails while Bitcoin hasn't confirmed it: it is asked again the next day
        except (OSError, subprocess.TimeoutExpired) as e:
            print(e)
        Path(f"{proof}.bak").unlink(missing_ok=True)
        waiting += CONFIRMED not in proof.read_bytes()
    return waiting


def main() -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    waiting = complete(ROOT, today)
    before = listing(ROOT)
    path = stamp(ROOT, today)
    print(f"{waiting} earlier proofs are waiting for Bitcoin.")
    lists = list((ROOT / "timestamps").glob("*.sha256"))
    if path is None and not any(f.read_text(encoding="utf-8") == before for f in lists):
        print("::error::Today's files could not be timestamped; the next run's list will cover them.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
