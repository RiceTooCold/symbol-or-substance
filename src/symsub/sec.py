"""Shared helpers for fetching from SEC EDGAR politely.

SEC asks automated clients to send a contact in the User-Agent and to stay
under 10 requests per second: https://www.sec.gov/os/accessing-edgar-data
"""

import gzip
import os
import time
from pathlib import Path

import httpx
from dotenv import load_dotenv

RETRY_STATUS = {429, 500, 502, 503, 504}


def sec_user_agent() -> str:
    load_dotenv()
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise SystemExit("SEC_USER_AGENT is not set; copy .env.example to .env and fill it in.")
    return ua


def write_atomic(path: Path, data: bytes, compress: bool = False) -> int:
    """Write via a .part file so an interrupted run never leaves a truncated file. Returns bytes written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if compress:
        data = gzip.compress(data)
    tmp = path.with_name(path.name + ".part")
    tmp.write_bytes(data)
    tmp.rename(path)
    return len(data)


def download(url: str, path: Path, client: httpx.Client) -> Path:
    """Stream a large file to disk; skipped if it already exists."""
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with client.stream("GET", url) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes():
                f.write(chunk)
    tmp.rename(path)
    return path


class SecClient:
    """Rate-limited GET with retries; counts requests and bytes for cost reports."""

    def __init__(self, per_second: float = 5, max_tries: int = 5):
        self.min_interval = 1 / per_second
        self.max_tries = max_tries
        self.requests = 0
        self.bytes = 0
        self._last = 0.0
        self._client = httpx.Client(
            headers={"User-Agent": sec_user_agent()}, timeout=60, follow_redirects=True
        )

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._client.close()

    def get(self, url: str) -> bytes | None:
        """Body of url, or None on 404. Raises after max_tries failures."""
        for attempt in range(self.max_tries):
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.requests += 1
            try:
                r = self._client.get(url)
            except httpx.TransportError:
                if attempt == self.max_tries - 1:
                    raise
            else:
                if r.status_code == 404:
                    return None
                if r.status_code not in RETRY_STATUS:
                    r.raise_for_status()
                    self.bytes += len(r.content)
                    return r.content
                if attempt == self.max_tries - 1:
                    r.raise_for_status()
            time.sleep(2**attempt)
        raise RuntimeError(f"unreachable: {url}")
