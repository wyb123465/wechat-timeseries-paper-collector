from __future__ import annotations

import re
from urllib.parse import urlsplit

from .models import Article, PaperCandidate
from .text import context_window, slugify


ARXIV_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)", re.IGNORECASE)
ARXIV_TEXT_RE = re.compile(r"arxiv\s*[:：]\s*([0-9]{4}\.[0-9]{4,5}(?:v[0-9]+)?)", re.IGNORECASE)
OPENREVIEW_RE = re.compile(r"openreview\.net/forum\?id=([^&#\s]+)", re.IGNORECASE)
DOI_URL_RE = re.compile(r"doi\.org/(10\.\d{4,9}/[^\s<>'\")\]]+)", re.IGNORECASE)
DOI_TEXT_RE = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Z0-9]+)", re.IGNORECASE)
TITLE_LINE_RE = re.compile(
    r"^\s*(?:paper|title|\u8bba\u6587|paper\s+title)\s*[:\uff1a]\s*(?P<title>.+?)\s*$",
    re.IGNORECASE,
)

# Known conference/proceedings hosts mapped to a short, readable venue prefix.
CONFERENCE_HOSTS = {
    "proceedings.neurips.cc": "neurips",
    "papers.nips.cc": "neurips",
    "proceedings.mlr.press": "pmlr",
    "aclanthology.org": "acl",
    "ojs.aaai.org": "aaai",
    "ijcai.org": "ijcai",
    "dl.acm.org": "acm",
    "ieeexplore.ieee.org": "ieee",
}
_CONFERENCE_SUFFIXES = (".html", ".htm", ".pdf")

# Hosts that indicate a real source-code repository for paper-code pairing.
CODE_HOSTS = ("github.com", "gitlab.com", "bitbucket.org")


def extract_candidates(article: Article) -> list[PaperCandidate]:
    candidates: list[PaperCandidate] = []
    seen: set[tuple[str, str]] = set()
    code_links = _code_links(article.links)

    for link in article.links:
        for candidate in _candidate_from_link(article, link, code_links):
            key = (candidate.kind, candidate.identifier.lower())
            if key not in seen:
                candidates.append(candidate)
                seen.add(key)

    for match in ARXIV_TEXT_RE.finditer(article.content_text):
        identifier = _clean_identifier(match.group(1))
        key = ("arxiv", identifier.lower())
        if key in seen:
            continue
        url = f"https://arxiv.org/abs/{identifier}"
        candidates.append(_candidate(article, "arxiv", identifier, url, code_links, anchor=match.group(0)))
        seen.add(key)

    for match in DOI_TEXT_RE.finditer(article.content_text):
        doi = _clean_identifier(match.group(1))
        key = ("doi", doi.lower())
        if key in seen:
            continue
        url = f"https://doi.org/{doi}"
        candidates.append(_candidate(article, "doi", doi, url, code_links, anchor=match.group(0)))
        seen.add(key)

    for title in _title_mentions(article.content_text):
        key = ("title", slugify(title))
        if key in seen:
            continue
        candidates.append(_candidate(article, "title", title, f"title:{title}", code_links, anchor=title))
        seen.add(key)

    return candidates


def _candidate_from_link(article: Article, link: str, code_links: list[str]) -> list[PaperCandidate]:
    arxiv = ARXIV_RE.search(link)
    if arxiv:
        identifier = _clean_identifier(arxiv.group(1).removesuffix(".pdf"))
        return [_candidate(article, "arxiv", identifier, link, code_links)]

    openreview = OPENREVIEW_RE.search(link)
    if openreview:
        identifier = _clean_identifier(openreview.group(1))
        return [_candidate(article, "openreview", identifier, link, code_links)]

    doi = DOI_URL_RE.search(link)
    if doi:
        identifier = _clean_identifier(doi.group(1))
        return [_candidate(article, "doi", identifier, f"https://doi.org/{identifier}", code_links)]

    if link.lower().split("?", 1)[0].endswith(".pdf"):
        identifier = slugify(link.rsplit("/", 1)[-1].removesuffix(".pdf"))
        return [_candidate(article, "pdf", identifier, link, code_links)]

    conference = _conference_identifier(link)
    if conference:
        return [_candidate(article, "conference", conference, link, code_links)]

    return []


def _candidate(
    article: Article,
    kind: str,
    identifier: str,
    url: str,
    code_links: list[str],
    anchor: str | None = None,
) -> PaperCandidate:
    return PaperCandidate(
        candidate_id=f"{kind}-{slugify(identifier.replace('/', '-').replace('.', '-'))}",
        kind=kind,
        identifier=identifier,
        url=url,
        source_article_id=article.article_id,
        context=context_window(article.content_text, anchor or url),
        code_url=_nearest_code_url(code_links, article.content_text, anchor or url),
    )


def _conference_identifier(link: str) -> str | None:
    parts = urlsplit(link)
    host = parts.netloc.lower().split(":", 1)[0].removeprefix("www.")
    short = CONFERENCE_HOSTS.get(host)
    if not short:
        return None
    path = parts.path.strip("/")
    tail = path.rsplit("/", 1)[-1] if path else ""
    for suffix in _CONFERENCE_SUFFIXES:
        tail = tail[: -len(suffix)] if tail.lower().endswith(suffix) else tail
    slug = slugify(f"{short}-{tail}") if tail else short
    return slug


def _code_links(links: list[str]) -> list[str]:
    result: list[str] = []
    for link in links:
        if _is_code_url(link) and link not in result:
            result.append(link)
    return result


def _is_code_url(link: str) -> bool:
    lowered = link.lower()
    return any(host in lowered for host in CODE_HOSTS)


def _nearest_code_url(code_links: list[str], text: str, anchor: str) -> str | None:
    if not code_links:
        return None
    if len(code_links) == 1:
        return code_links[0]
    anchor_pos = text.find(anchor)
    if anchor_pos < 0:
        return code_links[0]

    def distance(code: str) -> int:
        pos = text.find(code)
        return abs(pos - anchor_pos) if pos >= 0 else len(text) + 1

    return min(code_links, key=distance)


def _title_mentions(text: str) -> list[str]:
    titles: list[str] = []
    for line in text.splitlines():
        match = TITLE_LINE_RE.match(line)
        if not match:
            continue
        title = _clean_title(match.group("title"))
        if _looks_like_title(title) and title not in titles:
            titles.append(title)
    return titles


def _clean_title(value: str) -> str:
    return value.strip().strip(" \"'`*_[]()")


def _looks_like_title(value: str) -> bool:
    if not value or "http://" in value.lower() or "https://" in value.lower():
        return False
    if len(value) < 12 or len(value) > 180:
        return False
    if DOI_TEXT_RE.search(value) or ARXIV_TEXT_RE.search(value):
        return False
    return True


def _clean_identifier(identifier: str) -> str:
    return identifier.rstrip(".,;:!?)]}")
