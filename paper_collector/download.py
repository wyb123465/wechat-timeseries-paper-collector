from __future__ import annotations

from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen

from .models import Paper
from .net import fetch_with_retries


FetchBytes = Callable[[str], bytes]


def download_pdf(paper: Paper, destination: Path | str, fetch_bytes: FetchBytes | None = None) -> bool:
    if not paper.pdf_url:
        return False
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    fetch = fetch_bytes or _fetch_bytes
    target.write_bytes(fetch(paper.pdf_url))
    return True


def _fetch_bytes(url: str) -> bytes:
    def _read() -> bytes:
        request = Request(url, headers={"User-Agent": "wechat-timeseries-paper-collector/0.1"})
        with urlopen(request, timeout=30) as response:
            return response.read()

    return fetch_with_retries(_read)
