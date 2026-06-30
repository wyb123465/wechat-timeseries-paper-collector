from pathlib import Path

from paper_collector.sources import load_articles_from_path


def test_markdown_source_loads_article(tmp_path: Path):
    article_path = tmp_path / "article.md"
    article_path.write_text(
        "# Time-Series Papers\nSource: WeChat TS\n\nSee https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    [article] = load_articles_from_path(article_path)

    assert article.title == "Time-Series Papers"
    assert article.source_name == "WeChat TS"
    assert article.links == ["https://arxiv.org/abs/2210.02186"]


def test_markdown_source_handles_utf8_bom(tmp_path: Path):
    article_path = tmp_path / "article.md"
    article_path.write_text("\ufeff# Time-Series Papers\nhttps://arxiv.org/abs/2210.02186", encoding="utf-8")

    [article] = load_articles_from_path(article_path)

    assert article.title == "Time-Series Papers"
    assert not article.content_text.startswith("\ufeff")


def test_directory_source_loads_html_and_markdown(tmp_path: Path):
    (tmp_path / "a.md").write_text("# A\nhttps://openreview.net/forum?id=abc123", encoding="utf-8")
    (tmp_path / "b.html").write_text(
        "<h1>B</h1><a href='https://example.com/paper.pdf'>PDF</a>",
        encoding="utf-8",
    )

    articles = load_articles_from_path(tmp_path)

    assert [article.title for article in articles] == ["A", "B"]
    assert articles[1].links == ["https://example.com/paper.pdf"]
