from paper_collector.enrich import enrich_paper
from paper_collector.models import Paper


def test_enriches_arxiv_metadata_from_atom():
    paper = _paper(
        paper_id="arxiv-2210-02186",
        title="arXiv 2210.02186",
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url="https://arxiv.org/pdf/2210.02186",
    )

    enriched = enrich_paper(paper, fetch_text=lambda _: ARXIV_XML)

    assert enriched.title == "TimesNet: Temporal 2D-Variation Modeling for General Time Series Analysis"
    assert enriched.authors == ["Haixu Wu", "Tengge Hu"]
    assert enriched.year == 2022
    assert enriched.abstract == "A general time series analysis model."
    assert enriched.pdf_url == "https://arxiv.org/pdf/2210.02186"


def test_enriches_doi_metadata_from_crossref_json():
    paper = _paper(
        paper_id="doi-10-1145-1234567-8901234",
        title="DOI 10.1145/1234567.8901234",
        paper_url="https://doi.org/10.1145/1234567.8901234",
        pdf_url=None,
    )

    enriched = enrich_paper(paper, fetch_text=lambda _: CROSSREF_JSON)

    assert enriched.title == "A Time-Series Benchmark"
    assert enriched.authors == ["Ada Lovelace", "Alan Turing"]
    assert enriched.year == 2024
    assert enriched.venue == "Proceedings of Time Series"


def test_enriches_openreview_metadata_from_json():
    paper = _paper(
        paper_id="openreview-abc123",
        title="OpenReview abc123",
        paper_url="https://openreview.net/forum?id=abc123",
        pdf_url=None,
    )

    enriched = enrich_paper(paper, fetch_text=lambda _: OPENREVIEW_JSON)

    assert enriched.title == "Foundation Models for Time Series Forecasting"
    assert enriched.authors == ["Ada Lovelace", "Alan Turing"]
    assert enriched.year == 2026
    assert enriched.venue == "ICLR 2026"
    assert enriched.abstract == "A time-series foundation model."
    assert enriched.pdf_url == "https://openreview.net/pdf?id=abc123"


def test_enrich_returns_original_paper_on_fetch_failure():
    paper = _paper(
        paper_id="arxiv-2210-02186",
        title="arXiv 2210.02186",
        paper_url="https://arxiv.org/abs/2210.02186",
        pdf_url=None,
    )

    def fail(_: str) -> str:
        raise OSError("network down")

    assert enrich_paper(paper, fetch_text=fail) == paper


def _paper(paper_id: str, title: str, paper_url: str, pdf_url: str | None) -> Paper:
    return Paper(
        paper_id=paper_id,
        title=title,
        authors=[],
        year=None,
        abstract=None,
        venue=None,
        paper_url=paper_url,
        pdf_url=pdf_url,
        code_url=None,
        source_articles=["article-1"],
        raw_context="forecasting",
        confidence=0.9,
        primary_category="forecasting",
        tags=["forecasting"],
    )


ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>TimesNet: Temporal 2D-Variation Modeling for General Time Series Analysis</title>
    <summary>A general time series analysis model.</summary>
    <published>2022-10-05T00:00:00Z</published>
    <author><name>Haixu Wu</name></author>
    <author><name>Tengge Hu</name></author>
    <link title="pdf" href="https://arxiv.org/pdf/2210.02186" />
  </entry>
</feed>
"""


CROSSREF_JSON = """{
  "message": {
    "title": ["A Time-Series Benchmark"],
    "author": [
      {"given": "Ada", "family": "Lovelace"},
      {"given": "Alan", "family": "Turing"}
    ],
    "published-print": {"date-parts": [[2024, 6, 1]]},
    "container-title": ["Proceedings of Time Series"]
  }
}
"""


OPENREVIEW_JSON = """{
  "notes": [
    {
      "id": "abc123",
      "cdate": 1782448800000,
      "content": {
        "title": {"value": "Foundation Models for Time Series Forecasting"},
        "authors": {"value": ["Ada Lovelace", "Alan Turing"]},
        "abstract": {"value": "A time-series foundation model."},
        "venue": {"value": "ICLR 2026"},
        "pdf": {"value": "/pdf?id=abc123"}
      }
    }
  ]
}
"""
