from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import replace
from typing import Callable
from urllib.parse import parse_qs, quote, urljoin, urlparse
from urllib.request import Request, urlopen

from .models import Paper
from .net import fetch_with_retries
from .text import html_to_text, normalize_whitespace


FetchText = Callable[[str], str]


def enrich_paper(paper: Paper, fetch_text: FetchText | None = None) -> Paper:
    fetch = fetch_text or _fetch_text
    try:
        if _is_arxiv(paper):
            return _enrich_arxiv(paper, fetch)
        if _is_doi(paper):
            return _enrich_crossref(paper, fetch)
        if _is_openreview(paper):
            return _enrich_openreview(paper, fetch)
    except (OSError, TypeError, ValueError, KeyError, ET.ParseError, json.JSONDecodeError):
        return paper
    return paper


def _enrich_arxiv(paper: Paper, fetch: FetchText) -> Paper:
    arxiv_id = _arxiv_id(paper)
    if not arxiv_id:
        return paper
    xml_text = fetch(f"https://export.arxiv.org/api/query?id_list={quote(arxiv_id)}")
    root = ET.fromstring(xml_text)
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entry = root.find("atom:entry", ns)
    if entry is None:
        return paper

    title = _xml_text(entry, "atom:title", ns) or paper.title
    abstract = _xml_text(entry, "atom:summary", ns) or paper.abstract
    published = _xml_text(entry, "atom:published", ns)
    authors = [
        normalize_whitespace(name.text or "")
        for name in entry.findall("atom:author/atom:name", ns)
        if (name.text or "").strip()
    ]
    pdf_url = paper.pdf_url or _arxiv_pdf_url(entry, ns)
    return replace(
        paper,
        title=title,
        authors=authors or paper.authors,
        year=_year_from_date(published) or paper.year,
        abstract=abstract,
        pdf_url=pdf_url,
    )


def _enrich_crossref(paper: Paper, fetch: FetchText) -> Paper:
    doi = _doi(paper)
    if not doi:
        return paper
    response = json.loads(fetch(f"https://api.crossref.org/works/{quote(doi, safe='')}"))
    message = response.get("message", {})
    title = _first(message.get("title")) or paper.title
    authors = [_author_name(author) for author in message.get("author", [])]
    authors = [author for author in authors if author]
    venue = _first(message.get("container-title")) or paper.venue
    abstract = _clean_abstract(message.get("abstract")) or paper.abstract
    year = _crossref_year(message) or paper.year
    return replace(
        paper,
        title=title,
        authors=authors or paper.authors,
        year=year,
        abstract=abstract,
        venue=venue,
    )


def _enrich_openreview(paper: Paper, fetch: FetchText) -> Paper:
    note_id = _openreview_id(paper)
    if not note_id:
        return paper
    response = json.loads(fetch(f"https://api2.openreview.net/notes?id={quote(note_id, safe='')}"))
    notes = response.get("notes", [])
    if not isinstance(notes, list) or not notes:
        return paper
    note = notes[0]
    if not isinstance(note, dict):
        return paper
    content = note.get("content", {})
    if not isinstance(content, dict):
        return paper

    title = _openreview_text(content, "title") or paper.title
    abstract = _openreview_text(content, "abstract") or paper.abstract
    venue = _openreview_text(content, "venue") or _openreview_text(content, "venueid") or paper.venue
    authors = _openreview_authors(content) or paper.authors
    pdf_url = paper.pdf_url or _openreview_pdf_url(content)
    year = _year_from_openreview(note) or paper.year
    return replace(
        paper,
        title=title,
        authors=authors,
        year=year,
        abstract=abstract,
        venue=venue,
        pdf_url=pdf_url,
    )


def _fetch_text(url: str) -> str:
    def _read() -> bytes:
        request = Request(url, headers={"User-Agent": "wechat-timeseries-paper-collector/0.1"})
        with urlopen(request, timeout=20) as response:
            return response.read()

    return fetch_with_retries(_read).decode("utf-8", errors="replace")


def _is_arxiv(paper: Paper) -> bool:
    return paper.paper_id.startswith("arxiv-") or "arxiv.org" in paper.paper_url


def _is_doi(paper: Paper) -> bool:
    return paper.paper_id.startswith("doi-") or "doi.org/" in paper.paper_url


def _is_openreview(paper: Paper) -> bool:
    return paper.paper_id.startswith("openreview-") or "openreview.net" in paper.paper_url


def _arxiv_id(paper: Paper) -> str | None:
    match = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)", paper.paper_url)
    if match:
        return match.group(1)
    if paper.paper_id.startswith("arxiv-"):
        return paper.paper_id.removeprefix("arxiv-").replace("-", ".", 1)
    return None


def _doi(paper: Paper) -> str | None:
    match = re.search(r"doi\.org/(10\.\d{4,9}/.+)$", paper.paper_url, re.IGNORECASE)
    return match.group(1) if match else None


def _openreview_id(paper: Paper) -> str | None:
    parsed = urlparse(paper.paper_url)
    query_id = parse_qs(parsed.query).get("id")
    if query_id and query_id[0]:
        return query_id[0]
    if paper.paper_id.startswith("openreview-"):
        return paper.paper_id.removeprefix("openreview-")
    return None


def _xml_text(entry: ET.Element, path: str, ns: dict[str, str]) -> str | None:
    child = entry.find(path, ns)
    if child is None or not child.text:
        return None
    return normalize_whitespace(child.text)


def _arxiv_pdf_url(entry: ET.Element, ns: dict[str, str]) -> str | None:
    for link in entry.findall("atom:link", ns):
        if link.attrib.get("title") == "pdf" and link.attrib.get("href"):
            return link.attrib["href"]
    return None


def _year_from_date(value: str | None) -> int | None:
    if not value or len(value) < 4 or not value[:4].isdigit():
        return None
    return int(value[:4])


def _first(value: object) -> str | None:
    if isinstance(value, list) and value:
        return normalize_whitespace(str(value[0]))
    if isinstance(value, str) and value.strip():
        return normalize_whitespace(value)
    return None


def _author_name(author: dict[str, object]) -> str | None:
    parts = [str(author.get(key, "")).strip() for key in ("given", "family")]
    name = " ".join(part for part in parts if part)
    return name or str(author.get("name", "")).strip() or None


def _crossref_year(message: dict[str, object]) -> int | None:
    for key in ("published-print", "published-online", "issued"):
        value = message.get(key)
        if isinstance(value, dict):
            date_parts = value.get("date-parts")
            if isinstance(date_parts, list) and date_parts and isinstance(date_parts[0], list) and date_parts[0]:
                year = date_parts[0][0]
                if isinstance(year, int):
                    return year
    return None


def _clean_abstract(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    return html_to_text(value)


def _openreview_text(content: dict[str, object], key: str) -> str | None:
    value = _openreview_value(content.get(key))
    if isinstance(value, str) and value.strip():
        return normalize_whitespace(value)
    return None


def _openreview_authors(content: dict[str, object]) -> list[str]:
    value = _openreview_value(content.get("authors"))
    if isinstance(value, list):
        return [normalize_whitespace(str(author)) for author in value if str(author).strip()]
    if isinstance(value, str) and value.strip():
        return [normalize_whitespace(part) for part in value.split(",") if part.strip()]
    return []


def _openreview_pdf_url(content: dict[str, object]) -> str | None:
    value = _openreview_value(content.get("pdf"))
    if not isinstance(value, str) or not value.strip():
        return None
    return urljoin("https://openreview.net", value.strip())


def _openreview_value(value: object) -> object:
    if isinstance(value, dict) and "value" in value:
        return value["value"]
    return value


def _year_from_openreview(note: dict[str, object]) -> int | None:
    for key in ("pdate", "cdate", "mdate"):
        value = note.get(key)
        if isinstance(value, int):
            timestamp = value / 1000 if value > 10_000_000_000 else value
            return _year_from_timestamp(timestamp)
    return None


def _year_from_timestamp(timestamp: float) -> int:
    from datetime import datetime, timezone

    return datetime.fromtimestamp(timestamp, tz=timezone.utc).year
