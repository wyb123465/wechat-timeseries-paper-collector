from __future__ import annotations

import csv
import json
import shutil
from dataclasses import asdict
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .config import load_simple_yaml
from .models import Article, Paper
from .text import slugify


DEFAULT_DEDUPE_STRATEGY = ("arxiv", "doi", "openreview", "url", "title")


class ArchiveWriter:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.library_dir = self.root / "library"
        self.indexes_dir = self.root / "indexes"
        self.logs_dir = self.root / "logs"

    def write_papers(self, papers: list[Paper]) -> list[Paper]:
        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.indexes_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        merged = _dedupe_papers(papers + self._read_existing_papers(), self._dedupe_strategy())

        for paper in merged:
            paper_dir = self.paper_dir(paper)
            self._relocate_stale_paper_dirs(paper, paper_dir)
            paper_dir.mkdir(parents=True, exist_ok=True)
            (paper_dir / "metadata.json").write_text(
                json.dumps(asdict(paper), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            (paper_dir / "links.md").write_text(_links_markdown(paper), encoding="utf-8")
            (paper_dir / "source_article.md").write_text(_source_markdown(paper), encoding="utf-8")

        self._write_paper_indexes(merged)
        return merged

    def write_articles(self, articles: list[Article]) -> None:
        self.indexes_dir.mkdir(parents=True, exist_ok=True)
        path = self.indexes_dir / "articles.jsonl"
        merged = _dedupe_articles(self._read_existing_articles() + articles)
        with path.open("w", encoding="utf-8", newline="\n") as handle:
            for article in merged:
                row = asdict(article)
                row["content_text"] = article.content_text[:500]
                row["content_html"] = None
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    def paper_dir(self, paper: Paper) -> Path:
        year = str(paper.year or "unknown")
        slug = slugify(paper.title or paper.paper_id)
        return self.library_dir / paper.primary_category / year / slug

    def _relocate_stale_paper_dirs(self, paper: Paper, target_dir: Path) -> None:
        stale_dirs = [
            metadata.parent
            for metadata in sorted(self.library_dir.glob("**/metadata.json"))
            if metadata.parent != target_dir and _metadata_paper_id(metadata) == paper.paper_id
        ]
        if stale_dirs and not target_dir.exists():
            target_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stale_dirs[0]), str(target_dir))
            stale_dirs = stale_dirs[1:]
        for stale_dir in stale_dirs:
            if _is_inside(stale_dir, self.library_dir):
                shutil.rmtree(stale_dir)

    def _read_existing_papers(self) -> list[Paper]:
        papers: list[Paper] = []
        if not self.library_dir.exists():
            return papers
        for metadata in sorted(self.library_dir.glob("**/metadata.json")):
            try:
                papers.append(Paper(**json.loads(metadata.read_text(encoding="utf-8"))))
            except (OSError, TypeError, json.JSONDecodeError):
                continue
        return papers

    def _read_existing_articles(self) -> list[Article]:
        path = self.indexes_dir / "articles.jsonl"
        articles: list[Article] = []
        if not path.exists():
            return articles
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                data = json.loads(line)
                articles.append(Article(**data))
            except (TypeError, json.JSONDecodeError):
                continue
        return articles

    def _write_paper_indexes(self, papers: list[Paper]) -> None:
        csv_path = self.indexes_dir / "papers.csv"
        fieldnames = [
            "paper_id",
            "title",
            "year",
            "primary_category",
            "tags",
            "paper_url",
            "pdf_url",
            "code_url",
            "source_articles",
            "confidence",
        ]
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            for paper in papers:
                writer.writerow(
                    {
                        "paper_id": paper.paper_id,
                        "title": paper.title,
                        "year": paper.year or "",
                        "primary_category": paper.primary_category,
                        "tags": ";".join(paper.tags),
                        "paper_url": paper.paper_url,
                        "pdf_url": paper.pdf_url or "",
                        "code_url": paper.code_url or "",
                        "source_articles": ";".join(paper.source_articles),
                        "confidence": paper.confidence,
                    }
                )

        jsonl_path = self.indexes_dir / "papers.jsonl"
        with jsonl_path.open("w", encoding="utf-8", newline="\n") as handle:
            for paper in papers:
                handle.write(json.dumps(asdict(paper), ensure_ascii=False) + "\n")

        markdown_path = self.indexes_dir / "papers.md"
        markdown_path.write_text(_papers_markdown(papers), encoding="utf-8")

    def _dedupe_strategy(self) -> tuple[str, ...]:
        config_path = self.root / "config.yaml"
        if not config_path.exists():
            return DEFAULT_DEDUPE_STRATEGY
        try:
            value = load_simple_yaml(config_path).get("dedupe_strategy", "")
        except (OSError, ValueError):
            return DEFAULT_DEDUPE_STRATEGY
        parts = [part.strip().lower() for part in str(value).split(",")]
        strategy = tuple(part for part in parts if part)
        return strategy or DEFAULT_DEDUPE_STRATEGY


def _dedupe_papers(papers: list[Paper], strategy: tuple[str, ...] = DEFAULT_DEDUPE_STRATEGY) -> list[Paper]:
    merged: list[Paper] = []
    keys_by_index: list[set[tuple[str, str]]] = []
    index_by_key: dict[tuple[str, str], int] = {}
    for paper in papers:
        keys = _dedupe_keys(paper, strategy)
        existing_index = _existing_paper_index(keys, index_by_key)
        if existing_index is None:
            index_by_key.update((key, len(merged)) for key in keys)
            keys_by_index.append(set(keys))
            merged.append(paper)
            continue
        merged[existing_index] = _merge_paper(merged[existing_index], paper)
        keys_by_index[existing_index].update(keys)
        for key in keys_by_index[existing_index]:
            index_by_key[key] = existing_index
    return merged


def _existing_paper_index(keys: set[tuple[str, str]], index_by_key: dict[tuple[str, str], int]) -> int | None:
    for key in keys:
        if key in index_by_key:
            return index_by_key[key]
    return None


def _merge_paper(existing: Paper, paper: Paper) -> Paper:
    return Paper(
        paper_id=existing.paper_id,
        title=existing.title or paper.title,
        authors=existing.authors or paper.authors,
        year=existing.year or paper.year,
        abstract=existing.abstract or paper.abstract,
        venue=existing.venue or paper.venue,
        paper_url=existing.paper_url or paper.paper_url,
        pdf_url=existing.pdf_url or paper.pdf_url,
        code_url=existing.code_url or paper.code_url,
        source_articles=_merge_unique(existing.source_articles, paper.source_articles),
        raw_context=_merge_context(existing.raw_context, paper.raw_context),
        confidence=max(existing.confidence, paper.confidence),
        primary_category=existing.primary_category,
        tags=_merge_unique(existing.tags, paper.tags),
    )


def _dedupe_keys(paper: Paper, strategy: tuple[str, ...]) -> set[tuple[str, str]]:
    keys = {("paper_id", paper.paper_id)}
    for rule in strategy:
        value = _dedupe_value(paper, rule)
        if value:
            keys.add((rule, value))
    return keys


def _dedupe_value(paper: Paper, rule: str) -> str | None:
    if rule == "arxiv":
        return _stable_id_value(paper.paper_id, "arxiv-")
    if rule == "doi":
        return _stable_id_value(paper.paper_id, "doi-")
    if rule == "openreview":
        return _stable_id_value(paper.paper_id, "openreview-")
    if rule == "url":
        return _canonical_url(paper.paper_url)
    if rule == "title":
        return slugify(paper.title)
    return None


def _stable_id_value(paper_id: str, prefix: str) -> str | None:
    return paper_id.removeprefix(prefix).lower() if paper_id.startswith(prefix) else None


def _canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return None
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower().removeprefix("www."), path, query, ""))


def _merge_unique(first: list[str], second: list[str]) -> list[str]:
    merged = list(first)
    for value in second:
        if value not in merged:
            merged.append(value)
    return merged


def _merge_context(first: str, second: str) -> str:
    if not second or second in first:
        return first
    if not first:
        return second
    return f"{first}\n\n{second}"


def _dedupe_articles(articles: list[Article]) -> list[Article]:
    merged: dict[str, Article] = {}
    for article in articles:
        merged[article.article_id] = article
    return list(merged.values())


def _metadata_paper_id(path: Path) -> str | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    paper_id = data.get("paper_id")
    return paper_id if isinstance(paper_id, str) else None


def _is_inside(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
    except ValueError:
        return False
    return True


def _links_markdown(paper: Paper) -> str:
    lines = [f"# {paper.title}", ""]
    lines.append(f"- Paper: {paper.paper_url}")
    if paper.pdf_url:
        lines.append(f"- PDF: {paper.pdf_url}")
    if paper.code_url:
        lines.append(f"- Code: {paper.code_url}")
    return "\n".join(lines) + "\n"


def _source_markdown(paper: Paper) -> str:
    lines = [f"# Source Context For {paper.title}", ""]
    lines.append(f"- Source articles: {', '.join(paper.source_articles)}")
    lines.append("")
    lines.append("```text")
    lines.append(paper.raw_context)
    lines.append("```")
    return "\n".join(lines) + "\n"


def _papers_markdown(papers: list[Paper]) -> str:
    lines = ["# Paper Index", ""]
    grouped: dict[str, list[Paper]] = {}
    for paper in papers:
        grouped.setdefault(paper.primary_category, []).append(paper)
    for category in sorted(grouped):
        lines.append(f"## {category}")
        lines.append("")
        for paper in sorted(grouped[category], key=lambda item: (item.year or 0, item.title.lower()), reverse=True):
            year = str(paper.year or "unknown")
            lines.append(f"- [{paper.title}]({paper.paper_url}) ({year})")
            details = []
            if paper.venue:
                details.append(f"Venue: {paper.venue}")
            if paper.pdf_url:
                details.append(f"PDF: {paper.pdf_url}")
            if paper.code_url:
                details.append(f"Code: {paper.code_url}")
            if paper.tags:
                details.append(f"Tags: {', '.join(paper.tags)}")
            if details:
                lines.append(f"  - {'; '.join(details)}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
