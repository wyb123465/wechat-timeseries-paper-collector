# WeChat Time-Series Paper Collector Design

Date: 2026-06-24
Status: Phase 2 implemented (feed + authenticated WeChat); extraction adds bare arXiv IDs, conference/proceedings pages, and explicit title-only mentions; network retry/backoff, scripts/verify.py, and configurable archive dedupe are implemented; further real-world hardening remains
Workspace: C:\Users\lenovo\Desktop\111

## Goal

Build a local Python CLI that collects paper information from time-series related WeChat Official Account articles, extracts paper metadata and links, and organizes the results into categorized folders.

The system starts with a stable import-first workflow and can later add automated WeChat article discovery. This keeps the first implementation useful without depending on fragile WeChat crawling behavior.

## Implementation Status

Checked on 2026-06-30:

- `python -m pytest -q` passes with 86 tests.
- `python -m paper_collector --help` exposes `init`, `run`, `schedule`, `ingest`, `classify`, `index`, and `accounts`.
- Sample ingest from `examples/articles` succeeds with 1 article, 1 paper, and 0 failures.
- Fixture ingest from `tests/fixtures/articles` succeeds with 2 articles, 4 papers, and 0 failures.
- The workspace is not currently a Git repository, so future development should first establish a versioned baseline.

Implemented capabilities:

- Local Markdown/HTML imports, URL list imports, RSS/Atom feed file imports, and remote feed URL imports.
- Authenticated WeChat Official Account history import using user-provided token/cookie credentials.
- Account import from exported subscription/following files and account fakeid resolution/cache.
- Date-window filtering, duplicate WeChat article URL skipping, and configurable request delay.
- arXiv links and bare IDs, OpenReview, DOI, direct PDF, major conference/proceedings, explicit title-only labels, and nearby code-link extraction.
- Keyword classification into editable categories, including Chinese keyword rules.
- Categorized archive folders, per-paper metadata, Markdown link/source files, and CSV/JSONL/Markdown indexes.
- Configurable archive dedupe by stable ID, canonical URL, and normalized title.
- Opt-in arXiv, Crossref, and OpenReview metadata enrichment.
- Opt-in PDF download with non-fatal failure logging.
- Retry/backoff for network fetches and repeatable `scripts/verify.py` local verification.
- Windows Task Scheduler helper script generation.

Known gaps:

- Real WeChat backend access still depends on valid user credentials and can be affected by expired cookies, rate limits, or response changes.
- The current config parser handles the simple project YAML subset rather than full YAML.
- Unlabeled title mentions in natural paragraphs remain future extraction work.

## Phase 1 Decisions

- Use import-first sources: URL lists, local HTML files, and local Markdown files.
- Keep the first version CLI-only.
- Use English filesystem-safe slugs for paper folders.
- Do not download PDFs by default. Store links first; use opt-in PDF download when requested.
- Use transparent keyword rules for classification rather than opaque model calls.
- Preserve partial results when article fetching, metadata enrichment, classification, or PDF download fails.

## Background And Constraints

WeChat Official Account crawling has practical constraints:

- Historical article access usually requires login cookies, tokens, or exported article URLs.
- Some search-based methods only return recent articles or temporary links.
- Request frequency can trigger rate limits or temporary blocking.
- Public crawler projects are useful references, but not complete solutions for paper extraction and domain-specific classification.

Relevant projects found during research:

- `wechat-article/wechat-article-exporter`: TypeScript, MIT, strong article export/downloading capability. Good candidate for future article export integration.
- `rachelos/we-mp-rss`: Python, converts WeChat Official Accounts to RSS/Markdown/PDF and supports scheduled updates. Good candidate for future subscription-style ingestion.
- `wnma3mz/wechat_articles_spider`: Python, Apache-2.0, focused on WeChat article crawling but requires cookies/tokens and hands-on setup.
- `chyroc/WechatSogou`: Python, Apache-2.0, Sogou-based WeChat search. Useful for search fallback, but limited by recent article availability and expiring links.
- `DIYgod/RSSHub`: TypeScript, AGPL-3.0, broad RSS framework. Useful conceptually, but license and custom route work make it less suitable as the core of this local tool.

## Recommended Scope

### Phase 1: Stable Local Import And Organization

Inputs:

- `urls.txt` containing WeChat article URLs and other article URLs.
- Local exported WeChat article HTML files.
- Local Markdown files converted from WeChat articles.

Core features:

- Fetch or read article content.
- Extract article metadata: title, source account, publication date when available, original URL.
- Extract candidate papers from links and surrounding text.
- Recognize arXiv, OpenReview, DOI, PDF, GitHub/code links, and conference pages.
- Classify papers into time-series categories.
- Create categorized folders and per-paper metadata files.
- Generate global indexes for browsing and later review.

Out of scope for Phase 1:

- Fully automatic crawling of every historical article from every followed account.
- Bypassing WeChat restrictions or hidden APIs.
- Guaranteed PDF download for every paper.
- Perfect semantic classification without user review.

### Phase 2: WeChat Source Automation

Add source adapters for one or more of:

- `wechat-article-exporter` exported content.
- `we-mp-rss` feeds or Markdown/PDF output.
- A careful WeChat crawler adapter using user-provided cookies/tokens where legal and practical.
- Sogou search fallback for recent public articles.

Phase 2 must reuse the same extraction, classification, archive, and indexing pipeline from Phase 1.

## Architecture

The program is a Python CLI package with small, testable modules and no mandatory third-party runtime dependency.

### CLI

Commands:

- `paper_collector init`: create sample config, categories, input, output, and fixture folders.
- `paper_collector run`: run collection from `config.yaml`.
- `paper_collector ingest --urls urls.txt`: fetch and process article URLs.
- `paper_collector ingest --input articles/`: process local HTML and Markdown files.
- `paper_collector ingest --feed feed.xml`: process RSS/Atom feed files.
- `paper_collector ingest --feed-url URL`: fetch and process remote RSS/Atom feeds.
- `paper_collector ingest --wechat-accounts accounts.txt`: process authenticated WeChat account history.
- `paper_collector classify --rebuild`: re-run classification over stored metadata.
- `paper_collector index --rebuild`: rebuild CSV and JSONL indexes.
- `paper_collector accounts import`: import account names/fakeids from exported lists.
- `paper_collector accounts resolve`: resolve account names to fakeids and cache them.
- `paper_collector schedule windows`: create or install Windows Task Scheduler helpers.

### Source Layer

Purpose: turn external inputs into normalized `Article` records.

Adapters:

- `UrlSource`: reads URLs from text files and fetches web pages.
- `HtmlSource`: reads local HTML exports.
- `MarkdownSource`: reads local Markdown files.
- `FeedSource`: consumes RSS/Atom output from tools such as `we-mp-rss`.
- `WechatHistorySource`: consumes authenticated WeChat backend article history with user-provided session credentials.
- Future `WechatExporterSource`: consumes output from `wechat-article-exporter`.

Each adapter returns:

- `article_id`
- `title`
- `source_name`
- `published_at`
- `url`
- `content_text`
- `content_html` when available
- `links`

### Paper Extraction Layer

Purpose: identify papers mentioned in an article.

Signals:

- arXiv URLs and IDs.
- OpenReview URLs.
- DOI strings and DOI URLs.
- PDF URLs.
- GitHub URLs near paper mentions.
- Future: conference URLs such as NeurIPS, ICML, ICLR, AAAI, IJCAI, KDD, WWW, ACL, EMNLP.
- Surrounding text patterns like `论文`, `paper`, `title`, `arXiv`, `code`, `PDF`, `OpenReview`.

Output: `PaperCandidate` records with source article context.

### Metadata Layer

Phase 1 should normalize candidates without relying on remote metadata APIs. The first implementation can infer:

- `paper_id`
- `title`
- `authors`
- `year`
- `paper_url`
- `pdf_url`
- `code_url`
- `source_articles`
- `raw_context`
- `confidence`

Remote enrichment through arXiv, Crossref, and OpenReview is implemented as an opt-in `--enrich` path.

### Classification Layer

Phase 1 uses transparent keyword rules from `config/categories.yaml`.

Default categories:

- `forecasting`: forecasting, prediction, long-term forecast, short-term forecast, 时序预测, 时间序列预测
- `anomaly_detection`: anomaly detection, outlier, abnormal, 异常检测
- `classification`: time-series classification, TSC, 分类
- `representation_learning`: contrastive learning, representation, embedding, 表征学习
- `foundation_models`: foundation model, large model, LLM, pretrain, 大模型, 基础模型, 预训练
- `spatio_temporal`: spatio-temporal, graph, traffic, spatial-temporal, 时空, 交通预测
- `datasets_benchmarks`: dataset, benchmark, leaderboard, 数据集, 基准
- `survey`: survey, review, benchmark survey, 综述
- `other`: fallback category

A paper may have multiple tags, but the primary folder is the highest-scoring category. Ambiguous papers go to `other` with tags preserved.

### Archive Layer

Default output layout:

```text
library/
  forecasting/
    2026/
      safe-paper-title/
        metadata.json
        links.md
        source_article.md
  anomaly_detection/
  classification/
  representation_learning/
  foundation_models/
  spatio_temporal/
  datasets_benchmarks/
  survey/
  other/
indexes/
  papers.csv
  papers.jsonl
  articles.jsonl
logs/
  run-YYYYMMDD-HHMMSS.log
```

Rules:

- Folder names must be filesystem-safe.
- Duplicate papers should merge into one folder by arXiv ID, DOI, normalized title, or canonical URL.
- If PDF download fails or is disabled, keep `links.md` and `metadata.json` so the paper is not lost.
- `source_article.md` should preserve article title, source, original URL, and excerpt where the paper was found.

## Configuration

Default config file: `config.yaml`

Important settings:

- `library_dir`: output library path.
- `indexes_dir`: output index path.
- `logs_dir`: output log path.
- `download_pdfs`: default false.
- `request_delay_seconds`: polite fetch delay.
- `user_agent`: custom fetch user-agent.
- `categories_file`: path to category rules.
- `dedupe_strategy`: arxiv/doi/title/url priority.
- `max_articles_per_run`: optional safety limit.
- `wechat_token` and `wechat_cookie`: authenticated WeChat backend credentials, also available through environment variables.

## Error Handling

- Network failures: record failure details in logs and continue processing other sources.
- WeChat article blocked or expired: record URL and failure reason.
- Metadata normalization failure: keep extracted candidate with context.
- PDF download failure: keep PDF URL in `links.md`.
- Classification uncertainty: use `other` and preserve tags.
- Duplicate detection conflict: keep both source records and log the conflict.

Future hardening should focus on clearer credential-expiry diagnostics and real-world tuning for WeChat/feed source behavior.

## Testing Strategy

Test fixtures should include:

- HTML article with arXiv links.
- Markdown article with OpenReview links.
- Article containing multiple papers and code links.
- Article with only PDF links.
- Article with duplicated paper mentions.
- Article with no papers.

Unit tests:

- URL and local file source adapters.
- Link extraction and context window extraction.
- arXiv, DOI, OpenReview, PDF, GitHub candidate recognition.
- Metadata normalization.
- Category scoring.
- Folder name sanitization.
- Duplicate merging.

Integration test:

- Run the CLI on fixture articles.
- Verify categorized folders are created.
- Verify `metadata.json`, `links.md`, and global indexes exist.
- Verify failures are logged without stopping the whole run.

## Acceptance Criteria

Phase 1 is complete when:

- A user can add WeChat article URLs or exported HTML/Markdown files.
- The CLI extracts paper candidates from those articles.
- The tool creates categorized paper folders.
- The tool writes `papers.csv`, `papers.jsonl`, and `articles.jsonl`.
- Duplicate papers from multiple articles are merged or clearly linked.
- Failed article fetches or PDF downloads are recorded without crashing the run.
- Tests verify the extraction, classification, archive layout, and index generation.

Phase 2 is complete when:

- At least one automated WeChat article source adapter is integrated.
- The adapter feeds the same Phase 1 pipeline.
- New article discovery can run repeatedly without duplicating already processed papers.

Current status: RSS/Atom feed ingestion and authenticated WeChat history ingestion are implemented and tested. Remaining Phase 2 work is primarily real-world source hardening and operational validation.
