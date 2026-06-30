# WeChat Time-Series Paper Collector Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: Baseline implementation completed and verified on 2026-06-28. `python -m pytest -q` passes with 64 tests. This plan is preserved as the original implementation checklist; current project status and remaining work are summarized in `README.md` and the design spec.

**Goal:** Build a Phase 1 Python CLI that imports URL lists, local HTML, and local Markdown articles, extracts paper candidates, classifies them, writes categorized folders, and rebuilds CSV/JSONL indexes.

**Architecture:** Keep the pipeline small and local-first: source adapters produce `Article` records, extraction produces `PaperCandidate` records, normalization/classification produces `Paper` records, and the archive layer persists folders plus indexes. The CLI coordinates those modules but keeps domain behavior in testable functions.

**Tech Stack:** Python 3.10+, standard library runtime, `pytest` for tests, `argparse` CLI, JSON/CSV outputs, simple YAML-compatible config/category parser for the limited project format.

---

## File Structure

- Create: `pyproject.toml` - package metadata, console script, pytest config.
- Create: `README.md` - setup, CLI commands, and Phase 1 workflow.
- Create: `paper_collector/__init__.py` - package version.
- Create: `paper_collector/__main__.py` - `python -m paper_collector` entrypoint.
- Create: `paper_collector/models.py` - `Article`, `PaperCandidate`, `Paper`, and `RunFailure` dataclasses.
- Create: `paper_collector/text.py` - slug, text cleanup, HTML stripping, link extraction, context windows.
- Create: `paper_collector/config.py` - default config/category content and strict simple config parser.
- Create: `paper_collector/sources.py` - URL, HTML, Markdown, and directory source loading.
- Create: `paper_collector/extract.py` - paper identifier/link recognition and candidate creation.
- Create: `paper_collector/classify.py` - keyword scoring and primary category selection.
- Create: `paper_collector/archive.py` - metadata folder creation, dedupe merge, links/source files, indexes.
- Create: `paper_collector/pipeline.py` - ingest, rebuild classification, rebuild index orchestration.
- Create: `paper_collector/cli.py` - `init`, `ingest`, `classify`, and `index` commands.
- Create: `tests/fixtures/articles/sample.md` - Markdown fixture with arXiv, OpenReview, GitHub.
- Create: `tests/fixtures/articles/sample.html` - HTML fixture with DOI/PDF links.
- Create: `tests/test_text.py` - text/link/slug tests.
- Create: `tests/test_extract.py` - candidate recognition tests.
- Create: `tests/test_classify.py` - category scoring tests.
- Create: `tests/test_sources.py` - local source adapter tests.
- Create: `tests/test_archive.py` - folder and index writing tests.
- Create: `tests/test_cli_integration.py` - CLI end-to-end test.

## Task 1: Bootstrap Package And CLI Skeleton

**Files:**
- Create: `pyproject.toml`
- Create: `README.md`
- Create: `paper_collector/__init__.py`
- Create: `paper_collector/__main__.py`
- Create: `paper_collector/cli.py`
- Test: `tests/test_cli_integration.py`

- [ ] **Step 1: Write the failing CLI init test**

```python
from pathlib import Path

from paper_collector.cli import main


def test_init_creates_project_layout(tmp_path: Path):
    rc = main(["init", "--root", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "config.yaml").exists()
    assert (tmp_path / "config" / "categories.yaml").exists()
    assert (tmp_path / "articles").is_dir()
    assert (tmp_path / "library").is_dir()
    assert (tmp_path / "indexes").is_dir()
    assert (tmp_path / "logs").is_dir()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_cli_integration.py::test_init_creates_project_layout -q`
Expected: FAIL because `paper_collector` or `main` is not defined yet.

- [ ] **Step 3: Create minimal package skeleton**

Create the files above. `paper_collector/cli.py` should expose `main(argv: list[str] | None = None) -> int` and support `init --root PATH`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_cli_integration.py::test_init_creates_project_layout -q`
Expected: PASS.

## Task 2: Models, Config, And Text Utilities

**Files:**
- Create: `paper_collector/models.py`
- Create: `paper_collector/config.py`
- Create: `paper_collector/text.py`
- Test: `tests/test_text.py`

- [ ] **Step 1: Write failing utility tests**

```python
from paper_collector.text import extract_links, html_to_text, slugify


def test_slugify_keeps_safe_readable_names():
    assert slugify("TimesNet: Temporal 2D-Variation Modeling!") == "timesnet-temporal-2d-variation-modeling"


def test_extract_links_finds_markdown_and_plain_urls():
    text = "Paper: [arXiv](https://arxiv.org/abs/2210.02186) code https://github.com/a/b"
    assert extract_links(text) == ["https://arxiv.org/abs/2210.02186", "https://github.com/a/b"]


def test_html_to_text_removes_tags_and_scripts():
    html = "<h1>Title</h1><script>bad()</script><p>Paper link</p>"
    assert html_to_text(html) == "Title\nPaper link"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_text.py -q`
Expected: FAIL because utilities are missing.

- [ ] **Step 3: Implement dataclasses and utility functions**

Define frozen-ish data records using `@dataclass(slots=True)`. Implement `slugify`, `extract_links`, `html_to_text`, `normalize_whitespace`, and `context_window`.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_text.py -q`
Expected: PASS.

## Task 3: Local Source Adapters

**Files:**
- Create: `paper_collector/sources.py`
- Create: `tests/fixtures/articles/sample.md`
- Create: `tests/fixtures/articles/sample.html`
- Test: `tests/test_sources.py`

- [ ] **Step 1: Write failing source tests**

```python
from pathlib import Path

from paper_collector.sources import load_articles_from_path


def test_markdown_source_loads_article(tmp_path: Path):
    article_path = tmp_path / "article.md"
    article_path.write_text("# Time-Series Papers\nSource: WeChat TS\n\nSee https://arxiv.org/abs/2210.02186", encoding="utf-8")
    [article] = load_articles_from_path(article_path)
    assert article.title == "Time-Series Papers"
    assert article.source_name == "WeChat TS"
    assert article.links == ["https://arxiv.org/abs/2210.02186"]


def test_directory_source_loads_html_and_markdown(tmp_path: Path):
    (tmp_path / "a.md").write_text("# A\nhttps://openreview.net/forum?id=abc123", encoding="utf-8")
    (tmp_path / "b.html").write_text("<h1>B</h1><a href='https://example.com/paper.pdf'>PDF</a>", encoding="utf-8")
    articles = load_articles_from_path(tmp_path)
    assert [article.title for article in articles] == ["A", "B"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_sources.py -q`
Expected: FAIL because `sources.py` is missing.

- [ ] **Step 3: Implement local source loading**

Support `.md`, `.markdown`, `.html`, and `.htm`. Directory loading should be deterministic by sorted path.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_sources.py -q`
Expected: PASS.

## Task 4: Paper Candidate Extraction

**Files:**
- Create: `paper_collector/extract.py`
- Test: `tests/test_extract.py`

- [ ] **Step 1: Write failing extraction tests**

```python
from paper_collector.extract import extract_candidates
from paper_collector.models import Article


def test_extracts_arxiv_openreview_pdf_and_code():
    article = Article(
        article_id="a",
        title="Papers",
        source_name="WeChat",
        published_at=None,
        url=None,
        content_text="TimesNet https://arxiv.org/abs/2210.02186 code https://github.com/thuml/TimesNet and https://openreview.net/forum?id=abc plus https://x.test/paper.pdf",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186", "https://github.com/thuml/TimesNet", "https://openreview.net/forum?id=abc", "https://x.test/paper.pdf"],
    )
    candidates = extract_candidates(article)
    kinds = {candidate.kind for candidate in candidates}
    assert {"arxiv", "openreview", "pdf"}.issubset(kinds)
    assert candidates[0].source_article_id == "a"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_extract.py -q`
Expected: FAIL because extraction is missing.

- [ ] **Step 3: Implement recognition rules**

Recognize arXiv IDs, DOI URLs/strings, OpenReview forum links, PDF URLs, and attach nearby GitHub/code links when available.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_extract.py -q`
Expected: PASS.

## Task 5: Classification

**Files:**
- Create: `paper_collector/classify.py`
- Test: `tests/test_classify.py`

- [ ] **Step 1: Write failing classification tests**

```python
from paper_collector.classify import classify_text, default_categories


def test_forecasting_wins_from_keywords():
    result = classify_text("long-term time series forecasting benchmark", default_categories())
    assert result.primary == "forecasting"
    assert "forecasting" in result.tags


def test_unknown_text_falls_back_to_other():
    result = classify_text("a generic optimization paper", default_categories())
    assert result.primary == "other"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_classify.py -q`
Expected: FAIL because classification is missing.

- [ ] **Step 3: Implement transparent keyword scoring**

Return a `ClassificationResult(primary: str, tags: list[str], scores: dict[str, int])`. Choose the highest score, break ties by category order, and use `other` when all scores are zero.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_classify.py -q`
Expected: PASS.

## Task 6: Archive And Index Writing

**Files:**
- Create: `paper_collector/archive.py`
- Test: `tests/test_archive.py`

- [ ] **Step 1: Write failing archive test**

```python
import json
from pathlib import Path

from paper_collector.archive import ArchiveWriter
from paper_collector.models import Paper


def test_archive_writes_metadata_links_and_indexes(tmp_path: Path):
    paper = Paper(
        paper_id="arxiv-2210-02186",
        title="TimesNet: Temporal 2D-Variation Modeling",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url="https://arxiv.org/pdf/2210.02186",
        code_url="https://github.com/thuml/TimesNet",
        source_articles=["article-1"],
        raw_context="long-term forecasting",
        confidence=0.9,
        primary_category="forecasting",
        tags=["forecasting"],
    )
    writer = ArchiveWriter(tmp_path)
    writer.write_papers([paper])
    metadata = next((tmp_path / "library").glob("forecasting/2022/*/metadata.json"))
    assert json.loads(metadata.read_text(encoding="utf-8"))["paper_id"] == "arxiv-2210-02186"
    assert (tmp_path / "indexes" / "papers.csv").exists()
    assert (tmp_path / "indexes" / "papers.jsonl").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_archive.py -q`
Expected: FAIL because archive writing is missing.

- [ ] **Step 3: Implement archive writer**

Write `metadata.json`, `links.md`, `source_article.md`, `papers.csv`, and `papers.jsonl`. Use category/year/slug folder paths and stable UTF-8 JSON.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_archive.py -q`
Expected: PASS.

## Task 7: Pipeline And Ingest CLI

**Files:**
- Create: `paper_collector/pipeline.py`
- Modify: `paper_collector/cli.py`
- Test: `tests/test_cli_integration.py`

- [ ] **Step 1: Write failing end-to-end ingest test**

```python
from pathlib import Path

from paper_collector.cli import main


def test_ingest_local_directory_creates_indexes(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text("# Survey\nA forecasting paper https://arxiv.org/abs/2210.02186", encoding="utf-8")

    rc = main(["ingest", "--input", str(articles), "--root", str(tmp_path)])

    assert rc == 0
    assert (tmp_path / "indexes" / "articles.jsonl").exists()
    assert (tmp_path / "indexes" / "papers.csv").exists()
    assert list((tmp_path / "library" / "forecasting").glob("**/metadata.json"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m pytest tests/test_cli_integration.py::test_ingest_local_directory_creates_indexes -q`
Expected: FAIL because pipeline and command are missing.

- [ ] **Step 3: Implement pipeline and CLI commands**

Implement `ingest --input PATH --root PATH`, `classify --rebuild --root PATH`, and `index --rebuild --root PATH`. Keep `--urls` support by reading one URL per line and fetching with `urllib.request` using a project user agent.

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m pytest tests/test_cli_integration.py -q`
Expected: PASS.

## Task 8: Final Verification And Documentation

**Files:**
- Modify: `README.md`
- Modify: `docs/superpowers/specs/2026-06-24-wechat-timeseries-paper-collector-design.md`

- [ ] **Step 1: Run the full test suite**

Run: `python -m pytest -q`
Expected: all tests pass.

- [ ] **Step 2: Run a manual CLI smoke test**

Run:

```bash
python -m paper_collector init --root .demo
python -m paper_collector ingest --input tests/fixtures/articles --root .demo
python -m paper_collector index --rebuild --root .demo
```

Expected: `.demo/library`, `.demo/indexes/papers.csv`, `.demo/indexes/papers.jsonl`, and `.demo/indexes/articles.jsonl` exist.

- [ ] **Step 3: Update README with exact usage**

Document install, init, ingest, output folders, limitations, and Phase 2 ideas.

- [ ] **Step 4: Self-review against the design spec**

Check that Phase 1 acceptance criteria are covered:

- URL list or local HTML/Markdown input.
- Candidate extraction.
- Categorized folder creation.
- CSV/JSONL indexes.
- Duplicate merge or clear linking by stable `paper_id`.
- Failure recording without stopping the run.
- Focused tests for extraction, classification, archive, and index generation.
