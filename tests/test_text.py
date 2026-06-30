from paper_collector.text import context_window, extract_links, html_to_text, slugify


def test_slugify_keeps_safe_readable_names():
    assert slugify("TimesNet: Temporal 2D-Variation Modeling!") == "timesnet-temporal-2d-variation-modeling"


def test_extract_links_finds_markdown_html_and_plain_urls():
    text = (
        "Paper: [arXiv](https://arxiv.org/abs/2210.02186) "
        "<a href='https://openreview.net/forum?id=abc123'>review</a> "
        "code https://github.com/a/b."
    )

    assert extract_links(text) == [
        "https://arxiv.org/abs/2210.02186",
        "https://openreview.net/forum?id=abc123",
        "https://github.com/a/b",
    ]


def test_html_to_text_removes_tags_and_scripts():
    html = "<h1>Title</h1><script>bad()</script><p>Paper link</p>"

    assert html_to_text(html) == "Title\nPaper link"


def test_context_window_keeps_text_around_match():
    text = "A" * 20 + "https://arxiv.org/abs/2210.02186" + "B" * 20

    assert context_window(text, "https://arxiv.org/abs/2210.02186", radius=5) == "AAAAAhttps://arxiv.org/abs/2210.02186BBBBB"
