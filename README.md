# WeChat Time-Series Paper Collector

Local CLI for importing paper-bearing articles from files, URL lists, RSS/Atom feeds, and authenticated WeChat Official Account history, then extracting paper links and organizing time-series papers into categorized folders.

WeChat history access uses your own logged-in backend session or feed/export sources. Fully automatic discovery of your personal WeChat follow list is outside the current scope.

## Project Status

Status checked on 2026-06-29:

- Package version: `0.1.0`.
- Runtime: Python 3.10+ with no required third-party runtime dependencies.
- Verification: `python -m pytest -q` passes with 82 tests; `python scripts/verify.py` adds an end-to-end fixture-ingest smoke check.
- CLI smoke checks pass for `python -m paper_collector --help`, sample article ingest, and fixture article ingest.
- The workspace is not currently a Git repository; initialize Git before continuing feature work or release preparation.

Implemented source paths include local Markdown/HTML imports, URL lists, RSS/Atom feed files and URLs, and authenticated WeChat Official Account history using user-provided token/cookie credentials. Implemented processing includes paper extraction, keyword classification, archive/index writing, optional metadata enrichment, optional PDF download, account import/resolve helpers, fakeid caching, repeated-run duplicate skipping, date-window filtering, and Windows Task Scheduler script generation.

## Installation

Requires Python 3.10 or newer.

From the project root:

```bash
python -m pip install -e .
python -m paper_collector --help
```

The package has no required third-party runtime dependencies. The editable install adds the `paper_collector` console script, so this also works after installation:

```bash
paper_collector --help
```

## Quick Start With Sample Data

The repository includes one small sample article under `examples/articles/`. Run it through the collector with:

```bash
python -m paper_collector ingest --input examples/articles --root .demo
```

Then inspect the generated outputs:

```text
.demo/
  library/
  indexes/
    articles.jsonl
    papers.csv
    papers.md
    papers.jsonl
  logs/
```

For a human-readable paper list, open:

```text
.demo/indexes/papers.md
```

To rebuild indexes from the archived library later:

```bash
python -m paper_collector index --rebuild --root .demo
```

## Config-Based Runs

Initialize a reusable collector root:

```bash
python -m paper_collector init --root .demo
```

Edit `.demo/config.yaml` to choose sources before running. For local exported articles, put Markdown or HTML files under `.demo/articles` and set:

```yaml
input_path: articles
```

Then run:

```bash
python -m paper_collector run --root .demo
python -m paper_collector index --rebuild --root .demo
```

Outputs are written under the selected root:

```text
.demo/
  config.yaml
  config/categories.yaml
  library/
  indexes/
    articles.jsonl
    papers.csv
    papers.md
    papers.jsonl
  logs/
```

## Commands

```bash
python -m paper_collector init --root .
```

Creates `config.yaml`, `config/categories.yaml`, and the `articles`, `library`, `indexes`, and `logs` folders.
It also creates an `accounts.txt` template for WeChat Official Account names.

```bash
python -m paper_collector run --root .
```

Runs the collector from `config.yaml`. This is the recommended command for repeated collection and scheduled jobs because the source list, WeChat paging window, enrichment, and PDF download settings live in one file.

Common `config.yaml` fields:

```yaml
input_path: articles
urls_file: ""
feed_file: ""
feed_url: ""
wechat_account_source: subscriptions.html
wechat_accounts: accounts.txt
wechat_max_pages: 3
wechat_page_size: 5
wechat_since_days: 3
enrich_metadata: true
download_pdfs: false
```

Relative file paths in `config.yaml` are resolved from `--root`.
When `wechat_account_source` is set, `run` imports account names and fakeids from that exported list into `wechat_accounts` before collecting articles.

```bash
python -m paper_collector ingest --input articles --root .
```

Processes one Markdown/HTML file or a directory of `.md`, `.markdown`, `.html`, and `.htm` files.

Add optional network enrichment:

```bash
python -m paper_collector ingest --input articles --root . --enrich
```

`--enrich` fetches arXiv and Crossref metadata when possible, then fills title, authors, abstract, year, venue, and PDF URL fields. Failures keep the original extracted paper record.

Add optional PDF download:

```bash
python -m paper_collector ingest --input articles --root . --download-pdfs
```

`--download-pdfs` writes `paper.pdf` beside each paper's `metadata.json` when a `pdf_url` is available. Download failures are logged and do not stop the run.

```bash
python -m paper_collector ingest --urls urls.txt --root .
```

Fetches one URL per line. Fetch failures are logged and do not stop the whole run.

```bash
python -m paper_collector ingest --feed feed.xml --root .
python -m paper_collector ingest --feed-url https://example.com/wechat-feed.xml --root .
```

Imports RSS/Atom feeds. This is the recommended automation path for WeChat Official Account content in Phase 2: use a feed/export tool such as `we-mp-rss` to turn selected accounts into RSS/Atom or Markdown, then feed that output into this collector. Feed fetch failures are logged and do not stop local processing.

```bash
python -m paper_collector ingest --wechat-accounts accounts.txt --wechat-token TOKEN --wechat-cookie COOKIE --root .
```

Fetches recent historical articles from the WeChat Official Account backend using your own logged-in session. To avoid putting credentials in shell history, you can also set environment variables:

```powershell
$env:WECHAT_TOKEN="TOKEN"
$env:WECHAT_COOKIE="COOKIE"
python -m paper_collector ingest --wechat-accounts accounts.txt --root .
```

Limit WeChat history processing to a date range when doing scheduled or partial collection:

```bash
python -m paper_collector ingest --wechat-accounts accounts.txt --wechat-since 2026-06-25 --root .
```

For repeated scheduled runs, use a relative window so the command does not need to be edited every day:

```bash
python -m paper_collector ingest --wechat-accounts accounts.txt --wechat-since-days 3 --root .
```

`--wechat-since-days 3` processes articles from the last three Asia/Shanghai calendar days. `--wechat-since` and `--wechat-since-days` are mutually exclusive.

`accounts.txt` accepts one account per line:

```text
# account name, searched through the backend
Time Series Papers

# account name with known fakeid, skips account search
Paper Digest|MzFake123
```

You can resolve and cache account fakeids before collecting articles:

```bash
python -m paper_collector accounts resolve --accounts accounts.txt --root .
```

You can also import account names and fakeids from an exported following/subscription list instead of hand-writing `accounts.txt`:

```bash
python -m paper_collector accounts import --source subscriptions.html --root .
```

The importer accepts plain text, `name|fakeid`, CSV-like rows, OPML outline entries, HTML anchors with `fakeid`/`__biz`, and JSON fragments with `nickname`/`fakeid`. If an imported account has only a name, the normal WeChat backend resolver can search and cache its fakeid during `run` or `accounts resolve`.

Use this only with accounts and sessions you are allowed to access. WeChat may expire cookies, rate-limit requests, or change backend responses; failures are written to `logs/` and do not stop other sources from being processed.
On repeated runs, WeChat articles whose URLs already exist in `indexes/articles.jsonl` are skipped before fetching their full body, which reduces duplicate requests and makes scheduled collection gentler.
Resolved account fakeids are cached in `indexes/wechat_accounts.jsonl`, so account-name entries do not need to hit `searchbiz` on every run. The `request_delay_seconds` setting in `config.yaml` is applied between WeChat backend/body requests when using real network fetches.

Create Windows Task Scheduler helpers:

```powershell
cd C:\path\to\collector
python -m paper_collector schedule windows --root . --task-name "WeChat Time-Series Paper Collector" --time 09:00
```

This writes:

```text
scripts/run_collector.ps1
scripts/install_windows_task.ps1
```

To register the daily task directly:

```powershell
python -m paper_collector schedule windows --root . --task-name "WeChat Time-Series Paper Collector" --time 09:00 --install
```

Scheduled runs read `config.yaml`, so store durable source settings there. If you use WeChat backend history in a scheduled task, put `wechat_token` and `wechat_cookie` in `config.yaml` or arrange equivalent environment variables for the scheduled task account.

```bash
python -m paper_collector classify --rebuild --root .
python -m paper_collector index --rebuild --root .
```

Rebuilds classification and indexes from existing `library/**/metadata.json` files.
Normal ingest runs preserve existing article and paper indexes, then merge the new batch into them, so repeated runs can be used for incremental collection.
Open `indexes/papers.md` for a human-readable paper list grouped by category; CSV and JSONL remain available for scripts.
`run`, `ingest`, and `accounts resolve` print short summaries with counts and output/cache paths, which is useful when running the collector from scheduled jobs.

## Verification

Run the bundled checks (full test suite plus an end-to-end fixture ingest) before committing or releasing:

```bash
python scripts/verify.py
```

It exits non-zero if any test fails or if the smoke ingest does not produce `indexes/papers.md`, `papers.csv`, `papers.jsonl`, `articles.jsonl`, and at least one `library/**/metadata.json`.

## Extraction Coverage

The current extractor recognizes:

- arXiv abs/pdf links and bare `arXiv:ID` mentions in article text.
- OpenReview forum links.
- DOI links and plain DOI strings.
- Direct PDF links.
- Conference/proceedings pages: NeurIPS, PMLR/ICML, ACL Anthology, AAAI, IJCAI, ACM Digital Library, and IEEE Xplore.
- Explicit title-only mentions labeled as `Paper:`, `Title:`, `Paper Title:`, or Chinese `论文：`.
- GitHub/GitLab/Bitbucket code repositories, paired with the nearest paper mention in the article text.

The optional enricher supports:

- arXiv Atom API responses.
- Crossref REST API JSON responses.
- OpenReview note API JSON responses.

The feed adapter supports:

- RSS 2.0 items with `description` or `content:encoded`.
- Atom entries with `content` or `summary`.
- Local feed XML files and remote feed URLs.

The WeChat history adapter supports:

- Account lists written as `name` or `name|fakeid`.
- Searching `fakeid` by account name when needed, then caching resolved fakeids.
- Pulling recent backend article history with user-provided token/cookie.
- Skipping already indexed article URLs on repeated runs.
- Filtering WeChat articles with `--wechat-since YYYY-MM-DD` or `--wechat-since-days N`.
- Delaying WeChat requests according to `request_delay_seconds`.
- Reusing the same extraction, classification, archive, enrichment, and PDF download pipeline.

## Classification

The default rules live in `config/categories.yaml`. Categories include forecasting, anomaly detection, classification, representation learning, foundation models, spatio-temporal, imputation, datasets/benchmarks, survey, and other. Each category carries an expanded keyword set covering common synonyms, plurals, abbreviations, and Chinese terms.

Classification is transparent keyword scoring. Edit `config/categories.yaml` to tune the folder placement. New ingest runs use the current category file; after changing rules, run `python -m paper_collector classify --rebuild --root .` to reclassify papers already in `library/`. When `--enrich` is used, papers are reclassified on their enriched title and abstract, which is a stronger signal than the short extraction context alone.

## Current Limits

- PDF download is disabled by default and must be requested with `--download-pdfs`.
- Fully automatic discovery of your personal WeChat follow list is not included. WeChat usually requires login/session state, known accounts, or third-party export tooling for historical articles.
- WeChat backend access depends on a valid user session and can be affected by expired cookies, rate limits, or backend response changes; common backend error codes are logged with a human-readable hint (e.g. session expired, rate limited).
- The config parser intentionally supports only the simple project YAML shape used here; use plain key/value and list entries.
- Extraction is rule-based. arXiv (links and bare IDs), OpenReview, DOI, PDF, major conference/proceedings pages, explicit title-only labels, and nearby code links are covered, while unlabeled title mentions and complex article layouts need more hardening.
- Duplicate merging follows `dedupe_strategy` and can merge by stable IDs, canonical paper URL, and normalized title.
- All network fetches (article URLs, RSS/Atom feeds, WeChat backend, metadata enrichment, and PDF download) retry transient errors with exponential backoff, then record the failure and continue.

## Next Work

Recommended next steps:

- Initialize a Git repository and commit the current verified baseline.
- Run a small real-data pilot with selected RSS/export sources or authenticated WeChat accounts, then review `logs/` and `indexes/papers.md`.
- Improve extraction for unlabeled title mentions in natural paragraphs.
