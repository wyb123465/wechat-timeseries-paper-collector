# Metadata And PDF Enrichment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

Status: Implemented and verified on 2026-06-28. `python -m pytest -q` passes with 64 tests. OpenReview metadata enrichment is also implemented in addition to the original arXiv/Crossref scope.

**Goal:** Add opt-in metadata enrichment and PDF download to the Phase 1 paper collector without making normal local ingest depend on network success.

**Architecture:** Add standalone enrichment and download modules with injectable fetch functions for tests. Wire them into `pipeline.ingest()` and CLI flags while keeping the archive format compatible with existing `metadata.json` files.

**Tech Stack:** Python standard library, `urllib.request`, `xml.etree.ElementTree`, JSON parsing, existing pytest suite.

---

## File Structure

- Create: `paper_collector/enrich.py` - arXiv Atom, Crossref JSON, and OpenReview JSON metadata enrichment.
- Create: `paper_collector/download.py` - optional PDF binary download helper.
- Modify: `paper_collector/pipeline.py` - apply enrichment and PDF download when requested.
- Modify: `paper_collector/cli.py` - add `ingest --enrich` and `ingest --download-pdfs`.
- Modify: `paper_collector/config.py` - add `enrich_metadata` and keep `download_pdfs` default false.
- Modify: `README.md` - document enrichment and PDF flags.
- Test: `tests/test_enrich.py`
- Test: `tests/test_download.py`
- Test: `tests/test_cli_integration.py`

## Task 1: Metadata Enrichment

- [x] Write tests for arXiv Atom and Crossref JSON parsing using fake fetch functions.
- [x] Run the tests and confirm they fail because `paper_collector.enrich` is missing.
- [x] Implement `enrich_paper(paper, fetch_text=...)` with safe failure fallback.
- [x] Run `python -m pytest tests/test_enrich.py -q` and confirm it passes.

## Task 2: Optional PDF Download

- [x] Write tests for successful PDF download and no-op behavior when `pdf_url` is absent.
- [x] Run the tests and confirm they fail because `paper_collector.download` is missing.
- [x] Implement `download_pdf(paper, destination, fetch_bytes=...)`.
- [x] Run `python -m pytest tests/test_download.py -q` and confirm it passes.

## Task 3: Pipeline And CLI Wiring

- [x] Add an integration test showing `pipeline.ingest(..., enrich_metadata=True, fetch_text=fake)` writes enriched metadata.
- [x] Add CLI argument tests for `--enrich` and `--download-pdfs` parser acceptance.
- [x] Wire `ingest --enrich` and `ingest --download-pdfs` into `pipeline.ingest()`.
- [x] Keep defaults unchanged: normal `ingest` does not call remote APIs or download PDFs.

## Task 4: Verification

- [x] Run `python -m pytest -q`.
- [x] Run smoke test with existing fixtures.
- [x] Update README and design status notes.
