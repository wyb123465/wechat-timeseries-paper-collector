from pathlib import Path

import paper_collector.feeds as feeds
import paper_collector.net as net
from paper_collector.feeds import load_articles_from_feed_file, load_articles_from_feed_text


def test_feed_url_fetch_retries_transient_errors(monkeypatch):
    monkeypatch.setattr(net.time, "sleep", lambda _seconds: None)
    calls = {"n": 0}

    class _Response:
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

        def read(self):
            return RSS_FEED.encode("utf-8")

    def flaky_urlopen(_request, timeout=None):
        calls["n"] += 1
        if calls["n"] < 2:
            raise OSError("temporary network error")
        return _Response()

    monkeypatch.setattr(feeds, "urlopen", flaky_urlopen)

    articles, failures = feeds.load_articles_from_feed_url("https://example.com/feed.xml", user_agent="ua")

    assert calls["n"] == 2
    assert failures == []
    assert [article.title for article in articles] == ["Weekly Time-Series Papers"]


def test_loads_rss_items_with_content_encoded():
    [article] = load_articles_from_feed_text(RSS_FEED)

    assert article.title == "Weekly Time-Series Papers"
    assert article.source_name == "WeChat TS Feed"
    assert article.url == "https://mp.weixin.qq.com/s/example"
    assert article.published_at == "Tue, 25 Jun 2026 10:00:00 +0800"
    assert article.links == ["https://arxiv.org/abs/2210.02186"]
    assert "forecasting paper" in article.content_text


def test_loads_atom_entries_with_html_content(tmp_path: Path):
    feed_path = tmp_path / "feed.xml"
    feed_path.write_text(ATOM_FEED, encoding="utf-8")

    [article] = load_articles_from_feed_file(feed_path)

    assert article.title == "Atom Time-Series Digest"
    assert article.source_name == "Atom WeChat Feed"
    assert article.url == "https://mp.weixin.qq.com/s/atom"
    assert article.published_at == "2026-06-25T10:00:00+08:00"
    assert article.links == ["https://openreview.net/forum?id=abc123"]


RSS_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>WeChat TS Feed</title>
    <item>
      <title>Weekly Time-Series Papers</title>
      <link>https://mp.weixin.qq.com/s/example</link>
      <pubDate>Tue, 25 Jun 2026 10:00:00 +0800</pubDate>
      <content:encoded><![CDATA[
        <p>forecasting paper <a href="https://arxiv.org/abs/2210.02186">arXiv</a></p>
      ]]></content:encoded>
    </item>
  </channel>
</rss>
"""


ATOM_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom WeChat Feed</title>
  <entry>
    <title>Atom Time-Series Digest</title>
    <link href="https://mp.weixin.qq.com/s/atom" />
    <updated>2026-06-25T10:00:00+08:00</updated>
    <content type="html">&lt;p&gt;paper &lt;a href="https://openreview.net/forum?id=abc123"&gt;OpenReview&lt;/a&gt;&lt;/p&gt;</content>
  </entry>
</feed>
"""
