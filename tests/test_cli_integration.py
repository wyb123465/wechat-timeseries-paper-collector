from datetime import date
from pathlib import Path
from types import SimpleNamespace

import paper_collector.cli as cli
from paper_collector.cli import main
from paper_collector.pipeline import ingest


def test_init_creates_project_layout(tmp_path: Path):
    rc = main(["init", "--root", str(tmp_path)])

    assert rc == 0
    assert (tmp_path / "config.yaml").exists()
    assert (tmp_path / "config" / "categories.yaml").exists()
    assert (tmp_path / "articles").is_dir()
    assert (tmp_path / "library").is_dir()
    assert (tmp_path / "indexes").is_dir()
    assert (tmp_path / "logs").is_dir()
    assert (tmp_path / "accounts.txt").exists()


def test_accounts_resolve_command_is_available(tmp_path: Path):
    parser = main.__globals__["build_parser"]()

    args = parser.parse_args(["accounts", "resolve", "--root", str(tmp_path), "--accounts", "accounts.txt"])

    assert args.command == "accounts"
    assert args.accounts_command == "resolve"
    assert args.accounts == "accounts.txt"


def test_accounts_import_command_writes_accounts_file(tmp_path: Path, capsys):
    source = tmp_path / "subscriptions.html"
    source.write_text('<a data-fakeid="MzFake123">Paper Digest</a>', encoding="utf-8")

    rc = main(["accounts", "import", "--root", str(tmp_path), "--source", str(source)])

    output = capsys.readouterr().out
    assert rc == 0
    assert (tmp_path / "accounts.txt").read_text(encoding="utf-8") == "Paper Digest|MzFake123\n"
    assert "Accounts imported: discovered=1 total=1" in output


def test_run_command_is_available(tmp_path: Path):
    parser = main.__globals__["build_parser"]()

    args = parser.parse_args(["run", "--root", str(tmp_path)])

    assert args.command == "run"


def test_run_command_reads_sources_from_config(tmp_path: Path, monkeypatch, capsys):
    (tmp_path / "config.yaml").write_text(
        "input_path: articles\n"
        "urls_file: urls.txt\n"
        "feed_file: feeds.xml\n"
        "feed_url: https://example.com/feed.xml\n"
        "wechat_accounts: accounts.txt\n"
        "wechat_max_pages: 4\n"
        "wechat_page_size: 8\n"
        "wechat_since_days: 3\n"
        "enrich_metadata: true\n"
        "download_pdfs: true\n",
        encoding="utf-8",
    )
    captured: dict[str, object] = {}

    def fake_ingest(root, **kwargs):
        captured["root"] = root
        captured.update(kwargs)
        return SimpleNamespace(articles=[object()], papers=[object(), object()], failures=[])

    monkeypatch.setattr(cli, "ingest", fake_ingest)
    monkeypatch.setattr(cli, "_wechat_since_date", lambda since, since_days: "2026-06-24")

    rc = main(["run", "--root", str(tmp_path)])

    output = capsys.readouterr().out
    assert rc == 0
    assert captured["root"] == tmp_path
    assert captured["input_path"] == tmp_path / "articles"
    assert captured["urls_path"] == tmp_path / "urls.txt"
    assert captured["feed_path"] == tmp_path / "feeds.xml"
    assert captured["feed_url"] == "https://example.com/feed.xml"
    assert captured["wechat_accounts_path"] == tmp_path / "accounts.txt"
    assert captured["wechat_max_pages"] == 4
    assert captured["wechat_page_size"] == 8
    assert captured["wechat_since"] == "2026-06-24"
    assert captured["enrich_metadata"] is True
    assert captured["download_pdfs"] is True
    assert "Run complete: articles=1 papers=2 failures=0" in output


def test_run_command_requires_at_least_one_configured_source(tmp_path: Path):
    (tmp_path / "config.yaml").write_text(
        "enrich_metadata: true\n"
        "download_pdfs: false\n",
        encoding="utf-8",
    )

    try:
        main(["run", "--root", str(tmp_path)])
    except SystemExit as exc:
        assert exc.code == 2
    else:
        raise AssertionError("run should require at least one configured source")


def test_run_command_imports_configured_wechat_account_source(tmp_path: Path, monkeypatch, capsys):
    source = tmp_path / "subscriptions.html"
    source.write_text('<a data-fakeid="MzFake123">Paper Digest</a>', encoding="utf-8")
    (tmp_path / "config.yaml").write_text(
        "wechat_account_source: subscriptions.html\n"
        "wechat_accounts: accounts.txt\n",
        encoding="utf-8",
    )
    captured: dict[str, object] = {}

    def fake_ingest(root, **kwargs):
        captured["root"] = root
        captured.update(kwargs)
        return SimpleNamespace(articles=[], papers=[], failures=[])

    monkeypatch.setattr(cli, "ingest", fake_ingest)

    rc = main(["run", "--root", str(tmp_path)])

    output = capsys.readouterr().out
    assert rc == 0
    assert (tmp_path / "accounts.txt").read_text(encoding="utf-8") == "Paper Digest|MzFake123\n"
    assert captured["wechat_accounts_path"] == tmp_path / "accounts.txt"
    assert "Accounts imported: discovered=1 total=1" in output


def test_schedule_windows_command_writes_task_scripts(tmp_path: Path, capsys):
    rc = main(
        [
            "schedule",
            "windows",
            "--root",
            str(tmp_path),
            "--task-name",
            "TS Paper Collector",
            "--time",
            "09:30",
        ]
    )

    output = capsys.readouterr().out
    run_script = tmp_path / "scripts" / "run_collector.ps1"
    install_script = tmp_path / "scripts" / "install_windows_task.ps1"
    assert rc == 0
    assert run_script.exists()
    assert install_script.exists()
    assert f"Set-Location -LiteralPath '{tmp_path}'" in run_script.read_text(encoding="utf-8")
    assert f"python -m paper_collector run --root '{tmp_path}'" in run_script.read_text(encoding="utf-8")
    install_text = install_script.read_text(encoding="utf-8")
    assert "$TaskName = 'TS Paper Collector'" in install_text
    assert "$StartTime = '09:30'" in install_text
    assert "schtasks" in install_text
    assert "Schedule scripts written" in output


def test_schedule_windows_install_runs_schtasks(tmp_path: Path, monkeypatch):
    calls: list[list[str]] = []

    def fake_run(command, check):
        calls.append(command)
        assert check is True

    monkeypatch.setattr(cli.subprocess, "run", fake_run)

    rc = main(
        [
            "schedule",
            "windows",
            "--root",
            str(tmp_path),
            "--task-name",
            "TS Paper Collector",
            "--time",
            "09:30",
            "--install",
        ]
    )

    assert rc == 0
    assert calls == [
        [
            "schtasks",
            "/Create",
            "/SC",
            "DAILY",
            "/TN",
            "TS Paper Collector",
            "/TR",
            f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{tmp_path / "scripts" / "run_collector.ps1"}"',
            "/ST",
            "09:30",
            "/F",
        ]
    ]


def test_ingest_accepts_wechat_since_argument(tmp_path: Path):
    parser = main.__globals__["build_parser"]()

    args = parser.parse_args(
        [
            "ingest",
            "--root",
            str(tmp_path),
            "--wechat-accounts",
            "accounts.txt",
            "--wechat-since",
            "2026-06-25",
        ]
    )

    assert args.wechat_since == "2026-06-25"


def test_ingest_accepts_wechat_since_days_argument(tmp_path: Path):
    parser = main.__globals__["build_parser"]()

    args = parser.parse_args(
        [
            "ingest",
            "--root",
            str(tmp_path),
            "--wechat-accounts",
            "accounts.txt",
            "--wechat-since-days",
            "3",
        ]
    )

    assert args.wechat_since_days == 3


def test_wechat_since_days_calculates_date_from_today():
    assert cli._wechat_since_date(None, 3, today=date(2026, 6, 27)) == "2026-06-24"
    assert cli._wechat_since_date("2026-06-25", 3, today=date(2026, 6, 27)) == "2026-06-25"


def test_ingest_passes_wechat_since_days_to_pipeline(tmp_path: Path, monkeypatch):
    captured: dict[str, object] = {}

    def fake_ingest(*_args, **kwargs):
        captured.update(kwargs)
        return SimpleNamespace(articles=[], papers=[], failures=[])

    monkeypatch.setattr(cli, "ingest", fake_ingest)
    monkeypatch.setattr(cli, "_wechat_since_date", lambda since, since_days: "2026-06-24")

    rc = main(
        [
            "ingest",
            "--root",
            str(tmp_path),
            "--wechat-accounts",
            "accounts.txt",
            "--wechat-since-days",
            "3",
        ]
    )

    assert rc == 0
    assert captured["wechat_since"] == "2026-06-24"


def test_ingest_local_directory_creates_indexes(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# Survey\nA forecasting paper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    rc = main(["ingest", "--input", str(articles), "--root", str(tmp_path)])

    assert rc == 0
    assert (tmp_path / "indexes" / "articles.jsonl").exists()
    assert (tmp_path / "indexes" / "papers.csv").exists()
    assert list((tmp_path / "library" / "forecasting").glob("**/metadata.json"))


def test_ingest_prints_run_summary(tmp_path: Path, capsys):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# Survey\nA forecasting paper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    rc = main(["ingest", "--input", str(articles), "--root", str(tmp_path)])

    output = capsys.readouterr().out
    assert rc == 0
    assert "Ingest complete: articles=1 papers=1 failures=0" in output
    assert f"Indexes: {tmp_path / 'indexes'}" in output


def test_accounts_resolve_prints_summary(tmp_path: Path, capsys, monkeypatch):
    def fake_resolve(*_args, **_kwargs):
        return SimpleNamespace(resolved_fakeids={"Time Series Papers": "MzFake"}, failures=[])

    monkeypatch.setattr(cli, "resolve_wechat_accounts", fake_resolve)

    rc = main(["accounts", "resolve", "--root", str(tmp_path), "--accounts", "accounts.txt"])

    output = capsys.readouterr().out
    assert rc == 0
    assert "Accounts resolved: resolved=1 failures=0" in output
    assert f"Cache: {tmp_path / 'indexes' / 'wechat_accounts.jsonl'}" in output


def test_ingest_accepts_enrich_and_download_flags_without_candidates(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "note.md").write_text("# Notes\nNo paper links here.", encoding="utf-8")

    rc = main(["ingest", "--input", str(articles), "--root", str(tmp_path), "--enrich", "--download-pdfs"])

    assert rc == 0
    assert (tmp_path / "indexes" / "articles.jsonl").exists()


def test_pipeline_can_enrich_metadata_with_fake_fetcher(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# Forecasting\nPaper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    result = ingest(tmp_path, input_path=articles, enrich_metadata=True, fetch_text=lambda _: ARXIV_XML)

    assert result.papers[0].title == "TimesNet: Temporal 2D-Variation Modeling"
    assert result.papers[0].authors == ["Haixu Wu"]


def test_pipeline_reclassifies_using_enriched_metadata(tmp_path: Path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "categories.yaml").write_text(
        "anomaly_detection:\n  - anomaly detection\nforecasting:\n  - forecasting\nother: []\n",
        encoding="utf-8",
    )
    articles = tmp_path / "articles"
    articles.mkdir()
    # Extraction context has no category keywords, so pre-enrichment this is "other".
    (articles / "sample.md").write_text(
        "# Digest\nA paper https://arxiv.org/abs/2210.02186 mentioned with no topical hints here.",
        encoding="utf-8",
    )
    anomaly_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<title>Deep Anomaly Detection for Multivariate Time Series</title>"
        "<summary>We study anomaly detection in sensor streams.</summary>"
        "<published>2022-10-05T00:00:00Z</published>"
        "<author><name>A. Researcher</name></author>"
        "</entry></feed>"
    )

    result = ingest(tmp_path, input_path=articles, enrich_metadata=True, fetch_text=lambda _url: anomaly_xml)

    assert result.papers[0].primary_category == "anomaly_detection"
    assert "anomaly_detection" in result.papers[0].tags


def test_pipeline_can_enrich_openreview_metadata_with_fake_fetcher(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# OpenReview Digest\nPaper https://openreview.net/forum?id=abc123",
        encoding="utf-8",
    )

    result = ingest(tmp_path, input_path=articles, enrich_metadata=True, fetch_text=lambda _: OPENREVIEW_JSON)

    assert result.papers[0].title == "Foundation Models for Time Series Forecasting"
    assert result.papers[0].authors == ["Ada Lovelace"]


def test_pipeline_can_download_pdfs_with_fake_fetcher(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# Forecasting\nPaper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    ingest(tmp_path, input_path=articles, download_pdfs=True, fetch_bytes=lambda _: b"%PDF-1.4")

    [pdf] = list((tmp_path / "library").glob("**/paper.pdf"))
    assert pdf.read_bytes() == b"%PDF-1.4"


def test_ingest_feed_file_creates_indexes(tmp_path: Path):
    feed_path = tmp_path / "feed.xml"
    feed_path.write_text(RSS_FEED, encoding="utf-8")

    rc = main(["ingest", "--feed", str(feed_path), "--root", str(tmp_path)])

    assert rc == 0
    assert (tmp_path / "indexes" / "articles.jsonl").exists()
    assert list((tmp_path / "library" / "forecasting").glob("**/metadata.json"))


def test_ingest_title_only_paper_mention_creates_metadata(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "title-only.md").write_text(
        "# Weekly Digest\n"
        "Paper: Foundation Models for Time Series Forecasting\n"
        "Task: long-term forecasting benchmark\n",
        encoding="utf-8",
    )

    result = ingest(tmp_path, input_path=articles)

    assert len(result.papers) == 1
    assert result.papers[0].paper_id == "title-foundation-models-for-time-series-forecasting"
    assert result.papers[0].title == "Foundation Models for Time Series Forecasting"
    assert result.papers[0].confidence == 0.5
    assert list((tmp_path / "library" / "forecasting").glob("**/metadata.json"))


def test_pipeline_uses_custom_category_rules(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "config.yaml").write_text(
        "categories_file: config/categories.yaml\n",
        encoding="utf-8",
    )
    (tmp_path / "config" / "categories.yaml").write_text(
        "\ufeffcustom_ts:\n"
        "  - motif discovery\n"
        "other: []\n",
        encoding="utf-8",
    )
    (articles / "sample.md").write_text(
        "# Motif Digest\nA motif discovery paper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )

    result = ingest(tmp_path, input_path=articles)

    assert result.papers[0].primary_category == "custom_ts"
    assert list((tmp_path / "library" / "custom_ts").glob("**/metadata.json"))


def test_rebuild_classification_uses_custom_category_rules(tmp_path: Path):
    articles = tmp_path / "articles"
    articles.mkdir()
    (articles / "sample.md").write_text(
        "# Motif Digest\nA motif discovery paper https://arxiv.org/abs/2210.02186",
        encoding="utf-8",
    )
    ingest(tmp_path, input_path=articles)
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config.yaml").write_text(
        "categories_file: config/categories.yaml\n",
        encoding="utf-8",
    )
    (tmp_path / "config" / "categories.yaml").write_text(
        "custom_ts:\n"
        "  - motif discovery\n"
        "other: []\n",
        encoding="utf-8",
    )

    rc = main(["classify", "--rebuild", "--root", str(tmp_path)])

    assert rc == 0
    assert list((tmp_path / "library" / "custom_ts").glob("**/metadata.json"))


ARXIV_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <title>TimesNet: Temporal 2D-Variation Modeling</title>
    <summary>A model.</summary>
    <published>2022-10-05T00:00:00Z</published>
    <author><name>Haixu Wu</name></author>
    <link title="pdf" href="https://arxiv.org/pdf/2210.02186" />
  </entry>
</feed>
"""


OPENREVIEW_JSON = """{
  "notes": [
    {
      "id": "abc123",
      "cdate": 1782448800000,
      "content": {
        "title": {"value": "Foundation Models for Time Series Forecasting"},
        "authors": {"value": ["Ada Lovelace"]},
        "abstract": {"value": "A time-series foundation model."},
        "venue": {"value": "ICLR 2026"}
      }
    }
  ]
}
"""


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
