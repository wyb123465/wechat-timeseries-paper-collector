from paper_collector.extract import extract_candidates
from paper_collector.models import Article


def test_extracts_arxiv_openreview_pdf_and_code():
    article = Article(
        article_id="a",
        title="Papers",
        source_name="WeChat",
        published_at=None,
        url=None,
        content_text=(
            "TimesNet https://arxiv.org/abs/2210.02186 "
            "code https://github.com/thuml/TimesNet and "
            "https://openreview.net/forum?id=abc plus https://x.test/paper.pdf"
        ),
        content_html=None,
        links=[
            "https://arxiv.org/abs/2210.02186",
            "https://github.com/thuml/TimesNet",
            "https://openreview.net/forum?id=abc",
            "https://x.test/paper.pdf",
        ],
    )

    candidates = extract_candidates(article)

    kinds = {candidate.kind for candidate in candidates}
    assert {"arxiv", "openreview", "pdf"}.issubset(kinds)
    assert candidates[0].source_article_id == "a"
    assert candidates[0].code_url == "https://github.com/thuml/TimesNet"


def test_extracts_doi_from_plain_text():
    article = Article(
        article_id="b",
        title="DOI",
        source_name=None,
        published_at=None,
        url=None,
        content_text="Paper DOI: 10.1145/1234567.8901234 for anomaly detection.",
        content_html=None,
        links=[],
    )

    [candidate] = extract_candidates(article)

    assert candidate.kind == "doi"
    assert candidate.identifier == "10.1145/1234567.8901234"
    assert candidate.url == "https://doi.org/10.1145/1234567.8901234"


def test_extracts_conference_proceedings_links():
    links = [
        "https://proceedings.neurips.cc/paper_files/paper/2023/hash/abcd-Abstract-Conference.html",
        "https://proceedings.mlr.press/v202/author23a.html",
        "https://aclanthology.org/2023.acl-long.123/",
        "https://ojs.aaai.org/index.php/AAAI/article/view/12345",
        "https://www.ijcai.org/proceedings/2023/0123",
    ]
    article = Article(
        article_id="c",
        title="Conference Digest",
        source_name="WeChat",
        published_at=None,
        url=None,
        content_text="A spatio-temporal forecasting paper from the proceedings.",
        content_html=None,
        links=links,
    )

    candidates = extract_candidates(article)

    conference = [candidate for candidate in candidates if candidate.kind == "conference"]
    assert len(conference) == len(links)
    assert {candidate.url for candidate in conference} == set(links)
    # identifiers should carry a readable venue prefix and stay filesystem-safe
    assert any(candidate.identifier.startswith("neurips-") for candidate in conference)
    assert any(candidate.identifier.startswith("acl-") for candidate in conference)
    assert all(candidate.identifier == candidate.identifier.lower() for candidate in conference)


def test_arxiv_url_still_wins_over_conference_for_arxiv_links():
    article = Article(
        article_id="d",
        title="Mixed",
        source_name=None,
        published_at=None,
        url=None,
        content_text="paper",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186"],
    )

    [candidate] = extract_candidates(article)

    assert candidate.kind == "arxiv"


def test_extracts_bare_arxiv_id_from_text():
    article = Article(
        article_id="e",
        title="Bare arXiv",
        source_name=None,
        published_at=None,
        url=None,
        content_text="A new forecasting model, see arXiv:2301.12345 for details.",
        content_html=None,
        links=[],
    )

    [candidate] = extract_candidates(article)

    assert candidate.kind == "arxiv"
    assert candidate.identifier == "2301.12345"
    assert candidate.url == "https://arxiv.org/abs/2301.12345"


def test_extracts_title_only_paper_mentions():
    article = Article(
        article_id="title-only",
        title="Weekly Digest",
        source_name="WeChat",
        published_at=None,
        url=None,
        content_text=(
            "Paper: Foundation Models for Time Series Forecasting\n"
            "Task: long-term forecasting benchmark"
        ),
        content_html=None,
        links=[],
    )

    [candidate] = extract_candidates(article)

    assert candidate.kind == "title"
    assert candidate.identifier == "Foundation Models for Time Series Forecasting"
    assert candidate.url == "title:Foundation Models for Time Series Forecasting"
    assert "long-term forecasting" in candidate.context


def test_bare_arxiv_id_does_not_duplicate_url_candidate():
    article = Article(
        article_id="f",
        title="arXiv twice",
        source_name=None,
        published_at=None,
        url=None,
        content_text="See arXiv:2210.02186 at https://arxiv.org/abs/2210.02186",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186"],
    )

    candidates = extract_candidates(article)

    arxiv = [candidate for candidate in candidates if candidate.kind == "arxiv"]
    assert len(arxiv) == 1
    assert arxiv[0].identifier == "2210.02186"


def test_pairs_each_paper_with_nearest_code_link():
    text = (
        "First paper https://arxiv.org/abs/2210.02186 with code "
        "https://github.com/thuml/TimesNet . Much later, a second paper "
        "https://openreview.net/forum?id=xyz and its repo https://github.com/foo/bar ."
    )
    article = Article(
        article_id="multi",
        title="Two papers",
        source_name=None,
        published_at=None,
        url=None,
        content_text=text,
        content_html=None,
        links=[
            "https://arxiv.org/abs/2210.02186",
            "https://github.com/thuml/TimesNet",
            "https://openreview.net/forum?id=xyz",
            "https://github.com/foo/bar",
        ],
    )

    by_kind = {candidate.kind: candidate for candidate in extract_candidates(article)}

    assert by_kind["arxiv"].code_url == "https://github.com/thuml/TimesNet"
    assert by_kind["openreview"].code_url == "https://github.com/foo/bar"


def test_ignores_non_repo_code_substring_urls():
    article = Article(
        article_id="g",
        title="No real repo",
        source_name=None,
        published_at=None,
        url=None,
        content_text="Paper https://arxiv.org/abs/2210.02186 see also https://example.com/encode/guide",
        content_html=None,
        links=["https://arxiv.org/abs/2210.02186", "https://example.com/encode/guide"],
    )

    [candidate] = [c for c in extract_candidates(article) if c.kind == "arxiv"]

    assert candidate.code_url is None
