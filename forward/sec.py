"""The SEC's XBRL company facts (data.sec.gov), asked as the forward test asks EODHD: one request per company, kept.

    companyfacts/CIK0000320193      ->  https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json

The SEC asks every automated client to name itself and a contact in its User-Agent; the forward test reads it from
SEC_USER_AGENT (a repository secret) and never writes it anywhere. The SEC allows 10 requests a second; this client sends
fewer. A company the SEC has no facts for (404) is kept as the JSON null, as EODHD's "nothing" is.

The answers are public data, kept in the same private store as EODHD's (forward/answers.py) so that a quality ranking can be
rebuilt exactly from what the SEC said on the ranking's evening.
"""
from __future__ import annotations

import os
import threading
import time
import urllib.error
import urllib.request

BASE = "https://data.sec.gov/api/xbrl/"
PAUSE = 0.15                 # seconds between requests (the SEC allows 10 a second)

_lock = threading.Lock()
_last = [0.0]


def user_agent() -> str:
    agent = os.environ.get("SEC_USER_AGENT", "").strip()
    if not agent:
        raise RuntimeError("SEC_USER_AGENT is not set: the SEC requires a name and contact on every request.")
    return agent


def path_of(cik: str) -> str:
    return f"companyfacts/CIK{int(cik):010d}"


def fetch(path: str, query: str = "") -> bytes:
    """One request to the SEC; its 404 is kept as the JSON null."""
    url = f"{BASE}{path}.json"
    request = urllib.request.Request(url, headers={"User-Agent": user_agent(), "Accept-Encoding": "identity"})
    for attempt in range(1, 7):
        with _lock:
            wait = _last[0] + PAUSE - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.monotonic()
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return b"null"
            if e.code in (429, 500, 502, 503, 504) and attempt < 6:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"SEC {path}: {e.code}.") from None
        except urllib.error.URLError:
            if attempt < 6:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"SEC {path}: no answer.") from None
    raise RuntimeError(f"SEC {path}: no answer.")
