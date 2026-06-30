from __future__ import annotations

import hashlib
import re
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from .models import Article, RunFailure
from .net import fetch_with_retries
from .text import extract_links, html_to_text, normalize_whitespace, slugify


SUPPORTED_ARTICLE_EXTENSIONS = {".md", ".markdown", ".html", ".htm"}


def load_articles_from_path(path: Path | str) -> list[Article]:
    target = Path(path)
    if target.is_dir():
        articles: list[Article] = []
        for child in sorted(target.rglob("*")):
            if child.is_file() and child.suffix.lower() in SUPPORTED_ARTICLE_EXTENSIONS:
                articles.extend(load_articles_from_path(child))
        return articles
    if target.suffix.lower() in {".md", ".markdown"}:
        return [_load_markdown(target)]
    if target.suffix.lower() in {".html", ".htm"}:
        return [_load_html(target)]
    raise ValueError(f"Unsupported article input: {target}")


def load_articles_from_urls_file(path: Path | str, user_agent: str) -> tuple[list[Article], list[RunFailure]]:
    articles: list[Article] = []
    failures: list[RunFailure] = []
    urls = [
        line.strip()
        for line in Path(path).read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    for url in urls:
        try:
            articles.append(_load_url(url, user_agent))
        except (OSError, URLError, UnicodeDecodeError) as exc:
            failures.append(RunFailure(source=url, reason="fetch_failed", detail=str(exc)))
    return articles, failures


def _load_markdown(path: Path) -> Article:
    raw = path.read_text(encoding="utf-8-sig")
    title = _markdown_title(raw) or path.stem
    source_name = _metadata_line(raw, "Source")
    published_at = _metadata_line(raw, "Published")
    text = normalize_whitespace(raw)
    return Article(
        article_id=_article_id(path, raw),
        title=title,
        source_name=source_name,
        published_at=published_at,
        url=_metadata_line(raw, "URL"),
        content_text=text,
        content_html=None,
        links=extract_links(raw),
    )


def _load_html(path: Path) -> Article:
    raw = path.read_text(encoding="utf-8-sig")
    text = html_to_text(raw)
    title = _html_title(raw) or _first_line(text) or path.stem
    return Article(
        article_id=_article_id(path, raw),
        title=title,
        source_name=None,
        published_at=None,
        url=None,
        content_text=text,
        content_html=raw,
        links=extract_links(raw),
    )


def _load_url(url: str, user_agent: str) -> Article:
    def _read() -> bytes:
        request = Request(url, headers={"User-Agent": user_agent})
        with urlopen(request, timeout=20) as response:
            return response.read()

    raw_bytes = fetch_with_retries(_read)
    raw = raw_bytes.decode("utf-8", errors="replace")
    text = html_to_text(raw) if "<html" in raw.lower() or "<body" in raw.lower() else normalize_whitespace(raw)
    title = _html_title(raw) or _first_line(text) or url
    return Article(
        article_id=f"{slugify(title)}-{hashlib.sha1(url.encode('utf-8')).hexdigest()[:10]}",
        title=title,
        source_name=None,
        published_at=None,
        url=url,
        content_text=text,
        content_html=raw if "<" in raw and ">" in raw else None,
        links=extract_links(raw),
    )


def _markdown_title(raw: str) -> str | None:
    for line in raw.splitlines():
        match = re.match(r"^#\s+(.+?)\s*$", line)
        if match:
            return match.group(1)
    return None


def _metadata_line(raw: str, key: str) -> str | None:
    pattern = re.compile(rf"^{re.escape(key)}:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
    match = pattern.search(raw)
    return match.group(1) if match else None


def _html_title(raw: str) -> str | None:
    for pattern in (
        re.compile(r"<h1[^>]*>(.*?)</h1>", re.IGNORECASE | re.DOTALL),
        re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL),
    ):
        match = pattern.search(raw)
        if match:
            return normalize_whitespace(html_to_text(match.group(1)))
    return None


def _first_line(text: str) -> str | None:
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return None


def _article_id(path: Path, content: str) -> str:
    digest = hashlib.sha1(content.encode("utf-8")).hexdigest()[:10]
    return f"{slugify(path.stem)}-{digest}"
