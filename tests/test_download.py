from pathlib import Path

from paper_collector.download import download_pdf
from paper_collector.models import Paper


def test_download_pdf_writes_file(tmp_path: Path):
    paper = _paper(pdf_url="https://example.com/paper.pdf")

    downloaded = download_pdf(paper, tmp_path / "paper.pdf", fetch_bytes=lambda _: b"%PDF-1.4")

    assert downloaded is True
    assert (tmp_path / "paper.pdf").read_bytes() == b"%PDF-1.4"


def test_download_pdf_noops_without_pdf_url(tmp_path: Path):
    paper = _paper(pdf_url=None)

    downloaded = download_pdf(paper, tmp_path / "paper.pdf", fetch_bytes=lambda _: b"unexpected")

    assert downloaded is False
    assert not (tmp_path / "paper.pdf").exists()


def _paper(pdf_url: str | None) -> Paper:
    return Paper(
        paper_id="arxiv-2210-02186",
        title="TimesNet",
        authors=[],
        year=2022,
        abstract=None,
        venue=None,
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url=pdf_url,
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.9,
        primary_category="forecasting",
        tags=["forecasting"],
    )
