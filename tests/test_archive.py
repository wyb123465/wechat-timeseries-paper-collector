import json
from pathlib import Path

from paper_collector.archive import ArchiveWriter
from paper_collector.models import Article, Paper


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
    assert (metadata.parent / "links.md").exists()
    assert (metadata.parent / "source_article.md").exists()
    assert (tmp_path / "indexes" / "papers.csv").exists()
    assert (tmp_path / "indexes" / "papers.jsonl").exists()
    assert (tmp_path / "indexes" / "papers.md").exists()


def test_archive_writes_markdown_paper_index_grouped_by_category(tmp_path: Path):
    writer = ArchiveWriter(tmp_path)
    papers = [
        Paper(
            paper_id="arxiv-2210-02186",
            title="TimesNet",
            authors=[],
            year=2022,
            abstract=None,
            venue=None,
            paper_url="https://arxiv.org/abs/2210.02186",
            pdf_url="https://arxiv.org/pdf/2210.02186",
            code_url=None,
            source_articles=["article-1"],
            raw_context="forecasting",
            confidence=0.9,
            primary_category="forecasting",
            tags=["forecasting"],
        ),
        Paper(
            paper_id="openreview-abc123",
            title="Foundation Forecasting",
            authors=[],
            year=None,
            abstract=None,
            venue="ICLR",
            paper_url="https://openreview.net/forum?id=abc123",
            pdf_url=None,
            code_url="https://github.com/example/foundation",
            source_articles=["article-2"],
            raw_context="foundation model",
            confidence=0.9,
            primary_category="foundation_models",
            tags=["foundation_models"],
        ),
    ]

    writer.write_papers(papers)

    index = (tmp_path / "indexes" / "papers.md").read_text(encoding="utf-8")
    assert "# Paper Index" in index
    assert "## forecasting" in index
    assert "- [TimesNet](https://arxiv.org/abs/2210.02186) (2022)" in index
    assert "PDF: https://arxiv.org/pdf/2210.02186" in index
    assert "## foundation_models" in index
    assert "- [Foundation Forecasting](https://openreview.net/forum?id=abc123) (unknown)" in index
    assert "Code: https://github.com/example/foundation" in index


def test_archive_writes_articles_index(tmp_path: Path):
    article = Article(
        article_id="article-1",
        title="Digest",
        source_name="WeChat",
        published_at=None,
        url="https://example.com",
        content_text="paper",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186"],
    )
    writer = ArchiveWriter(tmp_path)

    writer.write_articles([article])

    rows = (tmp_path / "indexes" / "articles.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(rows[0])["article_id"] == "article-1"


def test_archive_preserves_existing_articles_when_writing_new_batch(tmp_path: Path):
    writer = ArchiveWriter(tmp_path)
    first = Article(
        article_id="article-1",
        title="First Digest",
        source_name="WeChat",
        published_at=None,
        url="https://example.com/one",
        content_text="forecasting https://arxiv.org/abs/2210.02186",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186"],
    )
    second = Article(
        article_id="article-2",
        title="Second Digest",
        source_name="WeChat",
        published_at=None,
        url="https://example.com/two",
        content_text="foundation model https://openreview.net/forum?id=abc123",
        content_html=None,
        links=["https://openreview.net/forum?id=abc123"],
    )

    writer.write_articles([first])
    writer.write_articles([second])

    rows = (tmp_path / "indexes" / "articles.jsonl").read_text(encoding="utf-8").splitlines()
    article_ids = {json.loads(row)["article_id"] for row in rows}
    assert article_ids == {"article-1", "article-2"}


def test_archive_preserves_existing_papers_when_writing_new_batch(tmp_path: Path):
    writer = ArchiveWriter(tmp_path)
    first = Paper(
        paper_id="arxiv-2210-02186",
        title="TimesNet",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url=None,
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.9,
        primary_category="forecasting",
        tags=["forecasting"],
    )
    second = Paper(
        paper_id="openreview-abc123",
        title="Foundation Forecasting",
        authors=[],
        year=None,
        abstract=None,
        venue=None,
        paper_url="https://openreview.net/forum?id=abc123",
        pdf_url=None,
        code_url=None,
        source_articles=["article-2"],
        raw_context="foundation model forecasting",
        confidence=0.9,
        primary_category="foundation_models",
        tags=["foundation_models", "forecasting"],
    )

    writer.write_papers([first])
    writer.write_papers([second])

    rows = (tmp_path / "indexes" / "papers.jsonl").read_text(encoding="utf-8").splitlines()
    paper_ids = {json.loads(row)["paper_id"] for row in rows}
    assert paper_ids == {"arxiv-2210-02186", "openreview-abc123"}


def test_archive_dedupes_papers_by_normalized_title(tmp_path: Path):
    writer = ArchiveWriter(tmp_path)
    first = Paper(
        paper_id="conference-neurips-timesnet",
        title="TimesNet: Temporal 2D-Variation Modeling",
        authors=[],
        year=2022,
        abstract=None,
        venue="NeurIPS",
        paper_url="https://proceedings.neurips.cc/paper_files/paper/2022/hash/timesnet.html",
        pdf_url=None,
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.7,
        primary_category="forecasting",
        tags=["forecasting"],
    )
    second = Paper(
        paper_id="pdf-timesnet",
        title="TimesNet Temporal 2D Variation Modeling",
        authors=[],
        year=2022,
        abstract="A temporal 2D variation model.",
        venue=None,
        paper_url="https://example.com/timesnet.pdf",
        pdf_url="https://example.com/timesnet.pdf",
        code_url="https://github.com/thuml/TimesNet",
        source_articles=["article-2"],
        raw_context="forecasting benchmark",
        confidence=0.7,
        primary_category="forecasting",
        tags=["forecasting", "datasets_benchmarks"],
    )

    writer.write_papers([first, second])

    rows = (tmp_path / "indexes" / "papers.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 1
    merged = json.loads(rows[0])
    assert merged["paper_id"] == "conference-neurips-timesnet"
    assert merged["source_articles"] == ["article-1", "article-2"]
    assert merged["tags"] == ["forecasting", "datasets_benchmarks"]
    assert merged["pdf_url"] == "https://example.com/timesnet.pdf"
    assert merged["code_url"] == "https://github.com/thuml/TimesNet"
    assert merged["abstract"] == "A temporal 2D variation model."


def test_archive_respects_configured_dedupe_strategy(tmp_path: Path):
    (tmp_path / "config.yaml").write_text("dedupe_strategy: arxiv,doi,url\n", encoding="utf-8")
    writer = ArchiveWriter(tmp_path)
    first = Paper(
        paper_id="conference-neurips-timesnet",
        title="TimesNet: Temporal 2D-Variation Modeling",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://proceedings.neurips.cc/paper_files/paper/2022/hash/timesnet.html",
        pdf_url=None,
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.7,
        primary_category="forecasting",
        tags=["forecasting"],
    )
    second = Paper(
        paper_id="pdf-timesnet",
        title="TimesNet Temporal 2D Variation Modeling",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://example.com/timesnet.pdf",
        pdf_url="https://example.com/timesnet.pdf",
        code_url=None,
        source_articles=["article-2"],
        raw_context="forecasting",
        confidence=0.7,
        primary_category="forecasting",
        tags=["forecasting"],
    )

    writer.write_papers([first, second])

    rows = (tmp_path / "indexes" / "papers.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(rows) == 2


def test_archive_moves_paper_directory_when_category_changes(tmp_path: Path):
    writer = ArchiveWriter(tmp_path)
    original = Paper(
        paper_id="arxiv-2210-02186",
        title="TimesNet",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url="https://arxiv.org/pdf/2210.02186",
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.9,
        primary_category="forecasting",
        tags=["forecasting"],
    )
    reclassified = Paper(
        paper_id="arxiv-2210-02186",
        title="TimesNet",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url="https://arxiv.org/pdf/2210.02186",
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.9,
        primary_category="custom_ts",
        tags=["custom_ts"],
    )

    writer.write_papers([original])
    old_dir = writer.paper_dir(original)
    (old_dir / "paper.pdf").write_bytes(b"%PDF-1.4")
    writer.write_papers([reclassified])

    metadata_paths = list((tmp_path / "library").glob("**/metadata.json"))
    assert len(metadata_paths) == 1
    assert "custom_ts" in metadata_paths[0].parts
    assert not (old_dir / "metadata.json").exists()
    assert (writer.paper_dir(reclassified) / "paper.pdf").read_bytes() == b"%PDF-1.4"
