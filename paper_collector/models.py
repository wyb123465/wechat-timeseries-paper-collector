from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(slots=True)
class Article:
    article_id: str
    title: str
    source_name: str | None
    published_at: str | None
    url: str | None
    content_text: str
    content_html: str | None
    links: list[str] = field(default_factory=list)


@dataclass(slots=True)
class PaperCandidate:
    candidate_id: str
    kind: str
    identifier: str
    url: str
    source_article_id: str
    context: str
    code_url: str | None = None


@dataclass(slots=True)
class Paper:
    paper_id: str
    title: str
    authors: list[str]
    year: int | None
    abstract: str | None
    venue: str | None
    paper_url: str
    pdf_url: str | None
    code_url: str | None
    source_articles: list[str]
    raw_context: str
    confidence: float
    primary_category: str
    tags: list[str]


@dataclass(slots=True)
class RunFailure:
    source: str
    reason: str
    detail: str | None = None
