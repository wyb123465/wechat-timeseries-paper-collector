from __future__ import annotations

import json
import os
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path

from .archive import ArchiveWriter
from .classify import classify_text
from .config import DEFAULT_CONFIG, load_simple_yaml, parse_simple_yaml
from .download import FetchBytes, download_pdf
from .enrich import FetchText, enrich_paper
from .extract import extract_candidates
from .feeds import load_articles_from_feed_file, load_articles_from_feed_url
from .models import Article, Paper, PaperCandidate, RunFailure
from .sources import load_articles_from_path, load_articles_from_urls_file
from .text import slugify
from .wechat_history import load_accounts_file, load_articles_from_wechat_history


class PipelineResult:
    def __init__(self, articles: list[Article], papers: list[Paper], failures: list[RunFailure]) -> None:
        self.articles = articles
        self.papers = papers
        self.failures = failures


class WechatAccountResolveResult:
    def __init__(self, resolved_fakeids: dict[str, str], failures: list[RunFailure]) -> None:
        self.resolved_fakeids = resolved_fakeids
        self.failures = failures


def ingest(
    root: Path | str,
    input_path: Path | str | None = None,
    urls_path: Path | str | None = None,
    feed_path: Path | str | None = None,
    feed_url: str | None = None,
    wechat_accounts_path: Path | str | None = None,
    wechat_token: str | None = None,
    wechat_cookie: str | None = None,
    wechat_max_pages: int = 1,
    wechat_page_size: int = 5,
    wechat_since: str | None = None,
    enrich_metadata: bool | None = None,
    download_pdfs: bool | None = None,
    fetch_text: FetchText | None = None,
    fetch_bytes: FetchBytes | None = None,
    fetch_wechat_json=None,
    fetch_wechat_text=None,
    sleep_wechat=None,
) -> PipelineResult:
    project_root = Path(root)
    config = _load_config(project_root)
    user_agent = str(config.get("user_agent", "wechat-timeseries-paper-collector/0.1"))
    articles: list[Article] = []
    failures: list[RunFailure] = []

    if input_path:
        articles.extend(load_articles_from_path(input_path))
    if urls_path:
        fetched, fetch_failures = load_articles_from_urls_file(
            urls_path,
            user_agent=user_agent,
        )
        articles.extend(fetched)
        failures.extend(fetch_failures)
    if feed_path:
        articles.extend(load_articles_from_feed_file(feed_path))
    if feed_url:
        fetched, feed_failures = load_articles_from_feed_url(
            feed_url,
            user_agent=user_agent,
        )
        articles.extend(fetched)
        failures.extend(feed_failures)
    if wechat_accounts_path:
        token = _credential(wechat_token, config, "wechat_token", "WECHAT_TOKEN")
        cookie = _credential(wechat_cookie, config, "wechat_cookie", "WECHAT_COOKIE")
        if not token or not cookie:
            failures.append(
                RunFailure(
                    source=str(wechat_accounts_path),
                    reason="wechat_credentials_missing",
                    detail="wechat_token and wechat_cookie are required",
                )
            )
        else:
            accounts = load_accounts_file(wechat_accounts_path)
            fakeid_cache = _load_wechat_account_cache(project_root)
            resolved_fakeids: dict[str, str] = {}
            fetched, wechat_failures = load_articles_from_wechat_history(
                accounts,
                token=token,
                cookie=cookie,
                user_agent=user_agent,
                max_pages=wechat_max_pages,
                page_size=wechat_page_size,
                existing_article_urls=_existing_article_urls(project_root),
                fakeid_cache=fakeid_cache,
                on_fakeid_resolved=lambda name, fakeid: resolved_fakeids.__setitem__(name, fakeid),
                since=wechat_since,
                request_delay_seconds=_wechat_request_delay(
                    config,
                    fetch_wechat_json=fetch_wechat_json,
                    fetch_wechat_text=fetch_wechat_text,
                    sleep_wechat=sleep_wechat,
                ),
                sleep=sleep_wechat,
                fetch_json=fetch_wechat_json,
                fetch_text=fetch_wechat_text,
            )
            articles.extend(fetched)
            failures.extend(wechat_failures)
            if resolved_fakeids:
                _write_wechat_account_cache(project_root, {**fakeid_cache, **resolved_fakeids})

    categories = _load_categories(project_root, config)
    papers = _papers_from_articles(articles, categories)
    if _enabled(enrich_metadata, config, "enrich_metadata"):
        papers = [_reclassify(enrich_paper(paper, fetch_text=fetch_text), categories) for paper in papers]

    writer = ArchiveWriter(project_root)
    writer.write_articles(articles)
    papers = writer.write_papers(papers)
    if _enabled(download_pdfs, config, "download_pdfs"):
        failures.extend(_download_pdfs(writer, papers, fetch_bytes))
    _write_failures(project_root, failures)
    return PipelineResult(articles=articles, papers=papers, failures=failures)


def resolve_wechat_accounts(
    root: Path | str,
    accounts_path: Path | str,
    wechat_token: str | None = None,
    wechat_cookie: str | None = None,
    fetch_wechat_json=None,
    sleep_wechat=None,
) -> WechatAccountResolveResult:
    project_root = Path(root)
    config = _load_config(project_root)
    token = _credential(wechat_token, config, "wechat_token", "WECHAT_TOKEN")
    cookie = _credential(wechat_cookie, config, "wechat_cookie", "WECHAT_COOKIE")
    if not token or not cookie:
        return WechatAccountResolveResult(
            resolved_fakeids={},
            failures=[
                RunFailure(
                    source=str(accounts_path),
                    reason="wechat_credentials_missing",
                    detail="wechat_token and wechat_cookie are required",
                )
            ],
        )

    fakeid_cache = _load_wechat_account_cache(project_root)
    resolved_fakeids: dict[str, str] = {}
    _, failures = load_articles_from_wechat_history(
        load_accounts_file(accounts_path),
        token=token,
        cookie=cookie,
        user_agent=str(config.get("user_agent", "wechat-timeseries-paper-collector/0.1")),
        max_pages=0,
        fakeid_cache=fakeid_cache,
        on_fakeid_resolved=lambda name, fakeid: resolved_fakeids.__setitem__(name, fakeid),
        request_delay_seconds=_wechat_request_delay(
            config,
            fetch_wechat_json=fetch_wechat_json,
            fetch_wechat_text=None,
            sleep_wechat=sleep_wechat,
        ),
        sleep=sleep_wechat,
        fetch_json=fetch_wechat_json,
        fetch_text=lambda _url, _headers: "",
    )
    if resolved_fakeids:
        _write_wechat_account_cache(project_root, {**fakeid_cache, **resolved_fakeids})
    return WechatAccountResolveResult(resolved_fakeids=resolved_fakeids, failures=failures)


def rebuild_indexes(root: Path | str) -> list[Paper]:
    project_root = Path(root)
    papers = read_papers_from_library(project_root)
    ArchiveWriter(project_root).write_papers(papers)
    return papers


def rebuild_classification(root: Path | str) -> list[Paper]:
    project_root = Path(root)
    config = _load_config(project_root)
    categories = _load_categories(project_root, config)
    papers = []
    for paper in read_papers_from_library(project_root):
        result = classify_text(f"{paper.title}\n{paper.raw_context}", categories)
        papers.append(
            Paper(
                paper_id=paper.paper_id,
                title=paper.title,
                authors=paper.authors,
                year=paper.year,
                abstract=paper.abstract,
                venue=paper.venue,
                paper_url=paper.paper_url,
                pdf_url=paper.pdf_url,
                code_url=paper.code_url,
                source_articles=paper.source_articles,
                raw_context=paper.raw_context,
                confidence=paper.confidence,
                primary_category=result.primary,
                tags=result.tags,
            )
        )
    ArchiveWriter(project_root).write_papers(papers)
    return papers


def read_papers_from_library(root: Path | str) -> list[Paper]:
    library = Path(root) / "library"
    papers: list[Paper] = []
    if not library.exists():
        return papers
    for metadata in sorted(library.glob("**/metadata.json")):
        data = json.loads(metadata.read_text(encoding="utf-8"))
        papers.append(Paper(**data))
    return papers


def _papers_from_articles(articles: list[Article], categories: dict[str, list[str]]) -> list[Paper]:
    by_article = {article.article_id: article for article in articles}
    papers: list[Paper] = []
    for article in articles:
        for candidate in extract_candidates(article):
            papers.append(_paper_from_candidate(candidate, by_article[candidate.source_article_id], categories))
    return papers


def _paper_from_candidate(candidate: PaperCandidate, article: Article, categories: dict[str, list[str]]) -> Paper:
    result = classify_text(candidate.context, categories)
    return Paper(
        paper_id=_paper_id(candidate),
        title=_paper_title(candidate, article),
        authors=[],
        year=_candidate_year(candidate),
        abstract=None,
        venue=None,
        paper_url=candidate.url,
        pdf_url=_pdf_url(candidate),
        code_url=candidate.code_url,
        source_articles=[article.article_id],
        raw_context=candidate.context,
        confidence=_candidate_confidence(candidate),
        primary_category=result.primary,
        tags=result.tags,
    )


def _reclassify(paper: Paper, categories: dict[str, list[str]]) -> Paper:
    """Re-run classification using enriched title and abstract.

    Extraction-time classification only sees the short context window around the
    link. Once enrichment fills in the real title and abstract, that richer text
    is a far better classification signal, so reclassify when it is available.
    """
    signal = "\n".join(part for part in (paper.title, paper.abstract, paper.raw_context) if part)
    result = classify_text(signal, categories)
    return replace(paper, primary_category=result.primary, tags=result.tags)


def _paper_id(candidate: PaperCandidate) -> str:
    if candidate.kind == "arxiv":
        return f"arxiv-{candidate.identifier.replace('.', '-')}"
    if candidate.kind == "doi":
        return f"doi-{slugify(candidate.identifier.replace('/', '-'))}"
    if candidate.kind == "openreview":
        return f"openreview-{slugify(candidate.identifier)}"
    return f"{candidate.kind}-{slugify(candidate.identifier)}"


def _paper_title(candidate: PaperCandidate, article: Article) -> str:
    if candidate.kind == "arxiv":
        return f"arXiv {candidate.identifier}"
    if candidate.kind == "doi":
        return f"DOI {candidate.identifier}"
    if candidate.kind == "openreview":
        return f"OpenReview {candidate.identifier}"
    if candidate.kind == "title":
        return candidate.identifier
    return article.title


def _candidate_year(candidate: PaperCandidate) -> int | None:
    if candidate.kind != "arxiv" or len(candidate.identifier) < 2:
        return None
    year = int(candidate.identifier[:2])
    return 2000 + year if year < 50 else 1900 + year


def _pdf_url(candidate: PaperCandidate) -> str | None:
    if candidate.kind == "pdf":
        return candidate.url
    if candidate.kind == "arxiv":
        arxiv_id = candidate.identifier.removesuffix(".pdf")
        return f"https://arxiv.org/pdf/{arxiv_id}"
    return None


def _candidate_confidence(candidate: PaperCandidate) -> float:
    if candidate.kind in {"arxiv", "doi", "openreview"}:
        return 0.9
    if candidate.kind == "title":
        return 0.5
    return 0.7


def _load_config(root: Path) -> dict[str, object]:
    config_path = root / "config.yaml"
    if config_path.exists():
        return parse_simple_yaml(config_path.read_text(encoding="utf-8-sig"))
    return parse_simple_yaml(DEFAULT_CONFIG)


def _load_categories(root: Path, config: dict[str, object]) -> dict[str, list[str]]:
    categories_file = str(config.get("categories_file", "config/categories.yaml"))
    categories_path = Path(categories_file)
    if not categories_path.is_absolute():
        categories_path = root / categories_path
    if not categories_path.exists():
        return {}
    parsed = load_simple_yaml(categories_path)
    return {key: list(value) if isinstance(value, list) else [] for key, value in parsed.items()}


def _existing_article_urls(root: Path) -> set[str]:
    path = root / "indexes" / "articles.jsonl"
    urls: set[str] = set()
    if not path.exists():
        return urls
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        url = data.get("url")
        if isinstance(url, str) and url:
            urls.add(url)
    return urls


def _load_wechat_account_cache(root: Path) -> dict[str, str]:
    path = root / "indexes" / "wechat_accounts.jsonl"
    cache: dict[str, str] = {}
    if not path.exists():
        return cache
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        name = data.get("name")
        fakeid = data.get("fakeid")
        if isinstance(name, str) and name and isinstance(fakeid, str) and fakeid:
            cache[name] = fakeid
    return cache


def _write_wechat_account_cache(root: Path, cache: dict[str, str]) -> None:
    indexes = root / "indexes"
    indexes.mkdir(parents=True, exist_ok=True)
    path = indexes / "wechat_accounts.jsonl"
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for name in sorted(cache):
            handle.write(json.dumps({"name": name, "fakeid": cache[name]}, ensure_ascii=False) + "\n")


def _write_failures(root: Path, failures: list[RunFailure]) -> None:
    if not failures:
        return
    logs = root / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = logs / f"run-{stamp}.log"
    with path.open("w", encoding="utf-8") as handle:
        for failure in failures:
            handle.write(json.dumps(asdict(failure), ensure_ascii=False) + "\n")


def _enabled(explicit: bool | None, config: dict[str, object], key: str) -> bool:
    if explicit is not None:
        return explicit
    return bool(config.get(key, False))


def _credential(explicit: str | None, config: dict[str, object], config_key: str, env_key: str) -> str:
    if explicit:
        return explicit
    configured = str(config.get(config_key, "")).strip().strip('"').strip("'")
    if configured:
        return configured
    return os.environ.get(env_key, "")


def _float_config(config: dict[str, object], key: str, default: float) -> float:
    value = config.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _wechat_request_delay(
    config: dict[str, object],
    fetch_wechat_json,
    fetch_wechat_text,
    sleep_wechat,
) -> float:
    if sleep_wechat is None and (fetch_wechat_json is not None or fetch_wechat_text is not None):
        return 0
    return _float_config(config, "request_delay_seconds", default=0)


def _download_pdfs(writer: ArchiveWriter, papers: list[Paper], fetch_bytes: FetchBytes | None) -> list[RunFailure]:
    failures: list[RunFailure] = []
    for paper in papers:
        try:
            download_pdf(paper, writer.paper_dir(paper) / "paper.pdf", fetch_bytes=fetch_bytes)
        except OSError as exc:
            failures.append(RunFailure(source=paper.paper_id, reason="pdf_download_failed", detail=str(exc)))
    return failures
