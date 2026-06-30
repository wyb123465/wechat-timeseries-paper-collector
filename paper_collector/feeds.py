from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET

from .models import Article, RunFailure
from .net import fetch_with_retries
from .text import extract_links, html_to_text, normalize_whitespace, slugify


CONTENT_NS = "{http://purl.org/rss/1.0/modules/content/}encoded"


def load_articles_from_feed_file(path: Path | str) -> list[Article]:
    return load_articles_from_feed_text(Path(path).read_text(encoding="utf-8"))


def load_articles_from_feed_url(url: str, user_agent: str) -> tuple[list[Article], list[RunFailure]]:
    def _read() -> str:
        request = Request(url, headers={"User-Agent": user_agent})
        with urlopen(request, timeout=20) as response:
            return response.read().decode("utf-8", errors="replace")

    try:
        text = fetch_with_retries(_read)
        return load_articles_from_feed_text(text), []
    except (OSError, ET.ParseError, UnicodeDecodeError) as exc:
        return [], [RunFailure(source=url, reason="feed_fetch_failed", detail=str(exc))]


def load_articles_from_feed_text(text: str) -> list[Article]:
    root = ET.fromstring(text)
    if _local_name(root.tag) == "rss":
        return _rss_articles(root)
    if _local_name(root.tag) == "feed":
        return _atom_articles(root)
    raise ValueError(f"Unsupported feed root: {_local_name(root.tag)}")


def _rss_articles(root: ET.Element) -> list[Article]:
    channel = _first_child(root, "channel")
    if channel is None:
        return []
    source_name = _child_text(channel, "title")
    articles: list[Article] = []
    for item in _children(channel, "item"):
        title = _child_text(item, "title") or "Untitled feed item"
        url = _child_text(item, "link")
        published_at = _child_text(item, "pubDate")
        content_html = _rss_content(item)
        content_text = _content_to_text(content_html)
        articles.append(
            Article(
                article_id=_article_id(title, url, content_html),
                title=title,
                source_name=source_name,
                published_at=published_at,
                url=url,
                content_text=content_text,
                content_html=content_html,
                links=extract_links(content_html),
            )
        )
    return articles


def _atom_articles(root: ET.Element) -> list[Article]:
    source_name = _child_text(root, "title")
    articles: list[Article] = []
    for entry in _children(root, "entry"):
        title = _child_text(entry, "title") or "Untitled feed entry"
        url = _atom_link(entry)
        published_at = _child_text(entry, "updated") or _child_text(entry, "published")
        content_html = _child_text(entry, "content") or _child_text(entry, "summary") or ""
        articles.append(
            Article(
                article_id=_article_id(title, url, content_html),
                title=title,
                source_name=source_name,
                published_at=published_at,
                url=url,
                content_text=_content_to_text(content_html),
                content_html=content_html,
                links=extract_links(content_html),
            )
        )
    return articles


def _rss_content(item: ET.Element) -> str:
    content = item.find(CONTENT_NS)
    if content is not None and content.text:
        return content.text
    return _child_text(item, "description") or ""


def _content_to_text(content: str) -> str:
    if "<" in content and ">" in content:
        return html_to_text(content)
    return normalize_whitespace(content)


def _atom_link(entry: ET.Element) -> str | None:
    for child in entry:
        if _local_name(child.tag) == "link" and child.attrib.get("href"):
            return child.attrib["href"]
    return None


def _first_child(parent: ET.Element, name: str) -> ET.Element | None:
    for child in parent:
        if _local_name(child.tag) == name:
            return child
    return None


def _children(parent: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in parent if _local_name(child.tag) == name]


def _child_text(parent: ET.Element, name: str) -> str | None:
    child = _first_child(parent, name)
    if child is None or child.text is None:
        return None
    return normalize_whitespace(child.text)


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _article_id(title: str, url: str | None, content: str) -> str:
    seed = f"{title}\n{url or ''}\n{content}"
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()[:10]
    return f"{slugify(title)}-{digest}"
