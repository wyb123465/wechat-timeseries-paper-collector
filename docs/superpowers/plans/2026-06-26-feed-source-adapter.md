# Feed Source Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: Implemented and verified on 2026-06-28. `python -m pytest -q` passes with 64 tests.

**Goal:** Add a safe Phase 2 source adapter for RSS/Atom feeds, so exported or generated WeChat subscription feeds can enter the existing extraction/classification/archive pipeline.

**Architecture:** Keep feed parsing inside `paper_collector/feeds.py`, return normalized `Article` records, and wire local feed files plus remote feed URLs into `pipeline.ingest()` and `paper_collector ingest`.

**Tech Stack:** Python standard library, `xml.etree.ElementTree`, `urllib.request`, existing pytest suite.

---

## Task 1: Feed Source Parsing

- [x] Write tests for RSS and Atom XML items containing title, link, published date, and HTML content.
- [x] Implement `load_articles_from_feed_text()` and `load_articles_from_feed_file()`.
- [x] Ensure item content is converted to text while preserving extracted links.

## Task 2: Pipeline And CLI Wiring

- [x] Add `pipeline.ingest(feed_path=..., feed_url=...)`.
- [x] Add CLI flags `--feed` and `--feed-url`.
- [x] Ensure feed articles reuse the same extraction, enrichment, download, archive, and indexing pipeline.

## Task 3: Verification And Docs

- [x] Run `python -m pytest -q`.
- [x] Run smoke test with a feed fixture.
- [x] Update README and design notes.
