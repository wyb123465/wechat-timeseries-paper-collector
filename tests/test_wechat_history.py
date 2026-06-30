import json
from pathlib import Path

from paper_collector.pipeline import ingest, resolve_wechat_accounts
from paper_collector.wechat_history import (
    WechatAccount,
    load_accounts_file,
    load_articles_from_wechat_history,
)


def test_load_accounts_file_accepts_names_and_fakeids(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text(
        "# one account per line\n"
        "Time Series Papers\n"
        "Paper Digest|MzFake123\n",
        encoding="utf-8",
    )

    assert load_accounts_file(accounts) == [
        WechatAccount(name="Time Series Papers", fakeid=None),
        WechatAccount(name="Paper Digest", fakeid="MzFake123"),
    ]


def test_loads_wechat_history_by_searching_account_and_fetching_article(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Time Series Papers\n", encoding="utf-8")
    calls: list[tuple[str, dict[str, str]]] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        calls.append((url, params))
        if "searchbiz" in url:
            return {
                "base_resp": {"ret": 0},
                "list": [{"nickname": "Time Series Papers", "fakeid": "MzFake", "alias": "ts-paper"}],
            }
        if "appmsg" in url:
            return {
                "base_resp": {"ret": 0},
                "app_msg_cnt": 1,
                "app_msg_list": [
                    {
                        "aid": "2247480001_1",
                        "title": "Weekly Time-Series Papers",
                        "link": "https://mp.weixin.qq.com/s/example",
                        "digest": "forecasting digest",
                        "create_time": 1782448800,
                    }
                ],
            }
        raise AssertionError(url)

    def fetch_text(url: str, headers: dict[str, str]) -> str:
        assert url == "https://mp.weixin.qq.com/s/example"
        assert "Cookie" in headers
        return '<h1>Weekly</h1><p>forecasting paper <a href="https://arxiv.org/abs/2210.02186">arXiv</a></p>'

    articles, failures = load_articles_from_wechat_history(
        accounts,
        token="token-1",
        cookie="wx-cookie",
        user_agent="tester",
        max_pages=1,
        page_size=5,
        fetch_json=fetch_json,
        fetch_text=fetch_text,
    )

    assert failures == []
    assert len(articles) == 1
    assert articles[0].title == "Weekly Time-Series Papers"
    assert articles[0].source_name == "Time Series Papers"
    assert articles[0].url == "https://mp.weixin.qq.com/s/example"
    assert articles[0].published_at == "2026-06-26T12:40:00+08:00"
    assert articles[0].links == ["https://arxiv.org/abs/2210.02186"]
    assert calls[0][1]["query"] == "Time Series Papers"
    assert calls[1][1]["fakeid"] == "MzFake"


def test_pipeline_ingests_wechat_history_into_existing_paper_archive(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Paper Digest|MzFake123\n", encoding="utf-8")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        assert "searchbiz" not in url
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 1,
            "app_msg_list": [
                {
                    "aid": "2247480002_1",
                    "title": "Foundation Models for Forecasting",
                    "link": "https://mp.weixin.qq.com/s/foundation",
                    "digest": "large model forecasting",
                    "create_time": 1782448800,
                }
            ],
        }

    result = ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        fetch_wechat_json=fetch_json,
        fetch_wechat_text=lambda _url, _headers: "large model forecasting https://openreview.net/forum?id=abc123",
    )

    assert result.failures == []
    assert len(result.articles) == 1
    assert result.papers[0].paper_id == "openreview-abc123"
    assert (tmp_path / "indexes" / "papers.csv").exists()
    assert list((tmp_path / "library").glob("**/metadata.json"))


def test_pipeline_reads_wechat_credentials_from_environment(tmp_path: Path, monkeypatch):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Paper Digest|MzFake123\n", encoding="utf-8")
    monkeypatch.setenv("WECHAT_TOKEN", "env-token")
    monkeypatch.setenv("WECHAT_COOKIE", "env-cookie")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        assert params["token"] == "env-token"
        assert headers["Cookie"] == "env-cookie"
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 1,
            "app_msg_list": [
                {
                    "aid": "2247480003_1",
                    "title": "Environment Credential Article",
                    "link": "https://mp.weixin.qq.com/s/env",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                }
            ],
        }

    result = ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_max_pages=1,
        fetch_wechat_json=fetch_json,
        fetch_wechat_text=lambda _url, _headers: "forecasting https://arxiv.org/abs/2210.02186",
    )

    assert result.failures == []
    assert result.papers[0].paper_id == "arxiv-2210-02186"


def test_pipeline_skips_existing_wechat_article_body_fetches(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Paper Digest|MzFake123\n", encoding="utf-8")
    indexes = tmp_path / "indexes"
    indexes.mkdir()
    (indexes / "articles.jsonl").write_text(
        json.dumps(
            {
                "article_id": "existing-1",
                "title": "Existing Article",
                "source_name": "Paper Digest",
                "published_at": None,
                "url": "https://mp.weixin.qq.com/s/existing",
                "content_text": "old",
                "content_html": None,
                "links": [],
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    fetched_urls: list[str] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 2,
            "app_msg_list": [
                {
                    "aid": "2247480004_1",
                    "title": "Existing Article",
                    "link": "https://mp.weixin.qq.com/s/existing",
                    "digest": "already processed",
                    "create_time": 1782448800,
                },
                {
                    "aid": "2247480005_1",
                    "title": "New Article",
                    "link": "https://mp.weixin.qq.com/s/new",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                },
            ],
        }

    def fetch_text(url: str, headers: dict[str, str]) -> str:
        fetched_urls.append(url)
        return "forecasting https://arxiv.org/abs/2210.02186"

    result = ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        fetch_wechat_json=fetch_json,
        fetch_wechat_text=fetch_text,
    )

    assert fetched_urls == ["https://mp.weixin.qq.com/s/new"]
    assert [article.url for article in result.articles] == ["https://mp.weixin.qq.com/s/new"]
    assert result.papers[0].paper_id == "arxiv-2210-02186"


def test_wechat_history_skips_articles_before_since_date():
    fetched_urls: list[str] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 2,
            "app_msg_list": [
                {
                    "aid": "2247480009_1",
                    "title": "Recent Article",
                    "link": "https://mp.weixin.qq.com/s/recent",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                },
                {
                    "aid": "2247480010_1",
                    "title": "Old Article",
                    "link": "https://mp.weixin.qq.com/s/old",
                    "digest": "old forecasting",
                    "create_time": 1782276000,
                },
            ],
        }

    def fetch_text(url: str, headers: dict[str, str]) -> str:
        fetched_urls.append(url)
        return "forecasting https://arxiv.org/abs/2210.02186"

    articles, failures = load_articles_from_wechat_history(
        [WechatAccount(name="Paper Digest", fakeid="MzFake123")],
        token="token-1",
        cookie="wx-cookie",
        user_agent="tester",
        max_pages=1,
        page_size=5,
        since="2026-06-25",
        fetch_json=fetch_json,
        fetch_text=fetch_text,
    )

    assert failures == []
    assert fetched_urls == ["https://mp.weixin.qq.com/s/recent"]
    assert [article.title for article in articles] == ["Recent Article"]


def test_wechat_history_stops_paging_when_page_is_before_since_date():
    begins: list[str] = []
    fetched_urls: list[str] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        begins.append(params["begin"])
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 6,
            "app_msg_list": [
                {
                    "aid": f"old-{params['begin']}-1",
                    "title": "Old Article 1",
                    "link": f"https://mp.weixin.qq.com/s/old-{params['begin']}-1",
                    "digest": "old forecasting",
                    "create_time": 1782276000,
                },
                {
                    "aid": f"old-{params['begin']}-2",
                    "title": "Old Article 2",
                    "link": f"https://mp.weixin.qq.com/s/old-{params['begin']}-2",
                    "digest": "old forecasting",
                    "create_time": 1782276000,
                },
            ],
        }

    def fetch_text(url: str, headers: dict[str, str]) -> str:
        fetched_urls.append(url)
        return "forecasting https://arxiv.org/abs/2210.02186"

    articles, failures = load_articles_from_wechat_history(
        [WechatAccount(name="Paper Digest", fakeid="MzFake123")],
        token="token-1",
        cookie="wx-cookie",
        user_agent="tester",
        max_pages=3,
        page_size=2,
        since="2026-06-25",
        fetch_json=fetch_json,
        fetch_text=fetch_text,
    )

    assert failures == []
    assert articles == []
    assert fetched_urls == []
    assert begins == ["0"]


def test_pipeline_passes_configured_wechat_request_delay(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Paper Digest|MzFake123\n", encoding="utf-8")
    (tmp_path / "config.yaml").write_text("request_delay_seconds: 2\n", encoding="utf-8")
    sleeps: list[float] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 1,
            "app_msg_list": [
                {
                    "aid": "2247480007_1",
                    "title": "Delayed Pipeline Article",
                    "link": "https://mp.weixin.qq.com/s/pipeline-delay",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                }
            ],
        }

    result = ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        fetch_wechat_json=fetch_json,
        fetch_wechat_text=lambda _url, _headers: "forecasting https://arxiv.org/abs/2210.02186",
        sleep_wechat=sleeps.append,
    )

    assert result.failures == []
    assert sleeps == [2.0, 2.0]


def test_pipeline_passes_wechat_since_filter(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Paper Digest|MzFake123\n", encoding="utf-8")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 2,
            "app_msg_list": [
                {
                    "aid": "2247480011_1",
                    "title": "Recent Pipeline Article",
                    "link": "https://mp.weixin.qq.com/s/recent-pipeline",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                },
                {
                    "aid": "2247480012_1",
                    "title": "Old Pipeline Article",
                    "link": "https://mp.weixin.qq.com/s/old-pipeline",
                    "digest": "old forecasting",
                    "create_time": 1782276000,
                },
            ],
        }

    result = ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        wechat_since="2026-06-25",
        fetch_wechat_json=fetch_json,
        fetch_wechat_text=lambda _url, _headers: "forecasting https://arxiv.org/abs/2210.02186",
    )

    assert result.failures == []
    assert [article.title for article in result.articles] == ["Recent Pipeline Article"]


def test_pipeline_caches_resolved_wechat_fakeids(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Time Series Papers\n", encoding="utf-8")
    calls: list[str] = []

    def first_fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        calls.append(url)
        if "searchbiz" in url:
            return {
                "base_resp": {"ret": 0},
                "list": [{"nickname": "Time Series Papers", "fakeid": "MzFake", "alias": "ts-paper"}],
            }
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 1,
            "app_msg_list": [
                {
                    "aid": "2247480008_1",
                    "title": "Cached Account Article",
                    "link": "https://mp.weixin.qq.com/s/cached-account",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                }
            ],
        }

    ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        fetch_wechat_json=first_fetch_json,
        fetch_wechat_text=lambda _url, _headers: "forecasting https://arxiv.org/abs/2210.02186",
    )

    cache_rows = (tmp_path / "indexes" / "wechat_accounts.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(cache_rows[0]) == {"name": "Time Series Papers", "fakeid": "MzFake"}

    def second_fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        assert "searchbiz" not in url
        assert params["fakeid"] == "MzFake"
        return {"base_resp": {"ret": 0}, "app_msg_cnt": 0, "app_msg_list": []}

    ingest(
        tmp_path,
        wechat_accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        wechat_max_pages=1,
        fetch_wechat_json=second_fetch_json,
        fetch_wechat_text=lambda _url, _headers: "",
    )

    assert any("searchbiz" in url for url in calls)


def test_resolve_wechat_accounts_caches_fakeids_without_fetching_history(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Time Series Papers\n", encoding="utf-8")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        assert "appmsg" not in url
        return {
            "base_resp": {"ret": 0},
            "list": [{"nickname": "Time Series Papers", "fakeid": "MzFake", "alias": "ts-paper"}],
        }

    result = resolve_wechat_accounts(
        tmp_path,
        accounts_path=accounts,
        wechat_token="token-1",
        wechat_cookie="wx-cookie",
        fetch_wechat_json=fetch_json,
    )

    assert result.failures == []
    assert result.resolved_fakeids == {"Time Series Papers": "MzFake"}
    cache_rows = (tmp_path / "indexes" / "wechat_accounts.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(cache_rows[0]) == {"name": "Time Series Papers", "fakeid": "MzFake"}


def test_wechat_history_applies_request_delay_between_fetches():
    sleeps: list[float] = []

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {
            "base_resp": {"ret": 0},
            "app_msg_cnt": 1,
            "app_msg_list": [
                {
                    "aid": "2247480006_1",
                    "title": "Delayed Article",
                    "link": "https://mp.weixin.qq.com/s/delayed",
                    "digest": "forecasting",
                    "create_time": 1782448800,
                }
            ],
        }

    articles, failures = load_articles_from_wechat_history(
        [WechatAccount(name="Paper Digest", fakeid="MzFake123")],
        token="token-1",
        cookie="wx-cookie",
        user_agent="tester",
        max_pages=1,
        page_size=5,
        request_delay_seconds=0.25,
        sleep=sleeps.append,
        fetch_json=fetch_json,
        fetch_text=lambda _url, _headers: "forecasting https://arxiv.org/abs/2210.02186",
    )

    assert failures == []
    assert len(articles) == 1
    assert sleeps == [0.25, 0.25]


def test_wechat_rate_limit_failure_includes_human_hint(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Time Series Papers\n", encoding="utf-8")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {"base_resp": {"ret": 200013, "err_msg": "freq control"}}

    articles, failures = load_articles_from_wechat_history(
        accounts,
        token="t",
        cookie="c",
        user_agent="tester",
        fetch_json=fetch_json,
        fetch_text=lambda _url, _headers: "",
    )

    assert articles == []
    assert len(failures) == 1
    assert failures[0].reason == "wechat_search_failed"
    assert "ret=200013" in failures[0].detail
    assert "rate" in failures[0].detail.lower()


def test_wechat_invalid_session_failure_includes_human_hint(tmp_path: Path):
    accounts = tmp_path / "accounts.txt"
    accounts.write_text("Time Series Papers\n", encoding="utf-8")

    def fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
        return {"base_resp": {"ret": 200003, "err_msg": "invalid session"}}

    _articles, failures = load_articles_from_wechat_history(
        accounts,
        token="t",
        cookie="c",
        user_agent="tester",
        fetch_json=fetch_json,
        fetch_text=lambda _url, _headers: "",
    )

    assert len(failures) == 1
    assert "ret=200003" in failures[0].detail
    assert "session" in failures[0].detail.lower()
