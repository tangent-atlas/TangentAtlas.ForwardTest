"""EODHD's answers, kept: every answer a ranking used, so the ranking can be rebuilt exactly later (PREREGISTRATION-JOE20.md).

A store is one folder per ranking day (ANSWERS_DIR/<day>/), never shared between rankings, so a later ranking never replaces
an earlier one's answers. In it:

    index.tsv            one line per request: the request, when it was fetched (UTC), and its file
    <sha256>.gz          each answer's body as the vendor sent it, gzipped (the name is the SHA-256 of the request)

The requests are written exactly as the ledger keeps them in market.VendorAnswer (TangentAtlas.LedgerService,
EodhdRankingSource.cs): "fundamentals/AAPL.US?filter=General,outstandingShares,SharesStats", "eod-bulk-last-day/US?date=...".
So a store can also be exported from the ledger's database (tools/Export-LedgerAnswers.ps1) and the forward test's ranking
rebuilt from the very answers the ledger used: the parity check.

The answers hold EODHD's licensed prices: a store is never committed to this public repository. It is kept in the private
archive repository, and the SHA-256 of its manifest is published in archive/hashes.csv the day it is made.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

from . import eodhd

INDEX = "index.tsv"


class MissingAnswer(RuntimeError):
    """A request the store doesn't hold, in a run not allowed to ask the vendor."""


def file_name(request: str) -> str:
    return hashlib.sha256(request.encode("utf-8")).hexdigest() + ".gz"


def parse(body: bytes):
    """An answer as JSON, numbers as Decimal (as the ledger reads them); None for the vendor's "nothing"."""
    return json.loads(body, parse_float=Decimal, parse_int=Decimal)


class Store:
    """One ranking's answers. `live` lets it ask the vendor for an answer it doesn't hold (and keep it); otherwise a missing
    answer stops the run, so a ranking rebuilt later can never quietly use what the vendor says later."""

    def __init__(self, folder: Path, live: bool = False, fetcher=None, cost=None):
        self.folder = Path(folder)
        self.live = live
        self.fetcher = fetcher      # another source's fetch (forward/sec.py); EODHD's by default
        self.cost = cost            # API calls counted for a request's path; EODHD's counts by default
        self._lock = threading.Lock()
        self._index: dict[str, tuple[str, str]] = {}
        self.used: set[str] = set()   # requests read in this run
        self.asked = 0          # requests sent to the vendor
        self.calls = 0          # API calls EODHD counts for them
        path = self.folder / INDEX
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    request, fetched, name = line.split("\t")
                    self._index[request] = (fetched, name)

    def requests(self) -> list[str]:
        return sorted(self._index)

    def body(self, request: str) -> bytes:
        return gzip.decompress((self.folder / self._index[request][1]).read_bytes())

    def get(self, path: str, query: str = ""):
        request = f"{path}?{query}" if query else path
        with self._lock:
            self.used.add(request)
        if request in self._index:
            return parse(self.body(request))
        if not self.live:
            raise MissingAnswer(f"The store {self.folder} has no answer for {request}.")
        body = (self.fetcher or fetch)(path, query)
        with self._lock:
            self.asked += 1
            self.calls += self.cost(path) if self.cost else {"fundamentals": 10, "eod-bulk-last-day": 100}.get(path.split("/")[0], 1)
            self.folder.mkdir(parents=True, exist_ok=True)
            name = file_name(request)
            (self.folder / name).write_bytes(gzip.compress(body, mtime=0))
            fetched = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3]
            with (self.folder / INDEX).open("a", encoding="utf-8", newline="\n") as f:
                f.write(f"{request}\t{fetched}\t{name}\n")
            self._index[request] = (fetched, name)
        return parse(body)


    def copy(self, requests, folder: Path) -> int:
        """Copies these requests' answers, as kept (with when they were fetched), into a new store; returns how many."""
        folder = Path(folder)
        if (folder / INDEX).exists():
            raise RuntimeError(f"{folder} already holds a store: an archived store is never rewritten.")
        folder.mkdir(parents=True, exist_ok=True)
        lines = []
        for request in sorted(requests):
            if request not in self._index:
                continue
            fetched, name = self._index[request]
            (folder / name).write_bytes((self.folder / name).read_bytes())
            lines.append(f"{request}\t{fetched}\t{name}\n")
        (folder / INDEX).write_text("".join(lines), encoding="utf-8", newline="\n")
        return len(lines)


def fetch(path: str, query: str) -> bytes:
    """One request to the vendor, as the ledger makes it; the vendor's "nothing" (404) is kept as the JSON null."""
    token = eodhd.token()
    url = f"{eodhd.BASE}{path}?fmt=json{'&' + query if query else ''}&api_token={urllib.parse.quote(token, safe='')}"
    for attempt in range(1, 7):
        try:
            with urllib.request.urlopen(url, timeout=120) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b"null"
            if e.code == 402:
                raise RuntimeError(f"EODHD refused {path.split('/')[0]}: the day's API calls are used up (402).") from None
            if e.code in (429, 500, 502, 503, 504) and attempt < 6:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"EODHD {path}: {e.code}.") from None     # the address holds the token: never shown
        except urllib.error.URLError:
            if attempt < 6:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"EODHD {path}: no answer.") from None


def manifest(folder: Path) -> bytes:
    """The store's manifest: each request and the SHA-256 of its answer, sorted. Its own SHA-256, published the day the store
    is made, shows later that no answer in it was changed."""
    store = Store(folder)
    lines = [f"{request}\t{hashlib.sha256(store.body(request)).hexdigest()}\n" for request in store.requests()]
    return "".join(lines).encode("utf-8")


def publish(folder: Path, day: str, purpose: str, hashes: Path) -> str:
    """Writes the manifest beside the answers and appends its SHA-256 to the public hashes file (once per folder)."""
    import csv
    body = manifest(folder)
    (Path(folder) / "manifest.tsv").write_bytes(body)
    digest = hashlib.sha256(body).hexdigest()
    name = f"answers/{Path(folder).name}/manifest.tsv"
    rows = list(csv.DictReader(hashes.open())) if hashes.exists() else []
    if not any(r["file"] == name for r in rows):
        new = not hashes.exists()
        hashes.parent.mkdir(parents=True, exist_ok=True)
        with hashes.open("a", newline="") as f:
            w = csv.DictWriter(f, ["ranked", "purpose", "file", "sha256", "listings"])
            if new:
                w.writeheader()
            w.writerow({"ranked": day, "purpose": purpose, "file": name, "sha256": digest, "listings": body.count(b"\n")})
    return digest


if __name__ == "__main__":
    # python -m forward.answers publish <folder> <ranking day> "<purpose>"
    if len(sys.argv) >= 4 and sys.argv[1] == "publish":
        from .common import ROOT
        print(publish(Path(sys.argv[2]), sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "EODHD answers", ROOT / "archive" / "hashes.csv"))
    else:
        sys.exit('Usage: python -m forward.answers publish <folder> <ranking day> "<purpose>"')
