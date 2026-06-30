from __future__ import annotations

import html
import re
import unicodedata
from html.parser import HTMLParser


_URL_RE = re.compile(r"https?://[^\s<>'\")\]]+")
_HREF_RE = re.compile(r"""href=["']([^"']+)["']""", re.IGNORECASE)
_MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\((https?://[^)\s]+)\)")
_TRAILING_URL_PUNCTUATION = ".,;:!?"


def slugify(value: str, fallback: str = "untitled") -> str:
    normalized = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode("ascii")
    lowered = normalized.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return slug or fallback


def normalize_whitespace(value: str) -> str:
    lines = [" ".join(line.split()) for line in value.splitlines()]
    return "\n".join(line for line in lines if line)


def extract_links(text: str) -> list[str]:
    links: list[str] = []
    for pattern in (_MARKDOWN_LINK_RE, _HREF_RE, _URL_RE):
        for match in pattern.finditer(text):
            url = match.group(1) if match.lastindex else match.group(0)
            _append_unique(links, _clean_url(url))
    return links


def html_to_text(markup: str) -> str:
    parser = _TextExtractor()
    parser.feed(markup)
    parser.close()
    return normalize_whitespace(html.unescape("\n".join(parser.parts)))


def context_window(text: str, needle: str, radius: int = 160) -> str:
    index = text.find(needle)
    if index < 0:
        return normalize_whitespace(text[: radius * 2])
    start = max(0, index - radius)
    end = min(len(text), index + len(needle) + radius)
    return normalize_whitespace(text[start:end])


def _append_unique(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)


def _clean_url(url: str) -> str:
    return html.unescape(url).rstrip(_TRAILING_URL_PUNCTUATION)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style"}:
            self._skip_depth += 1
        if tag.lower() in {"p", "div", "h1", "h2", "h3", "li", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style"} and self._skip_depth:
            self._skip_depth -= 1
        if tag.lower() in {"p", "div", "h1", "h2", "h3", "li"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data.strip():
            self.parts.append(data.strip())
