from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .models import Article, RunFailure
from .net import fetch_with_retries
from .text import extract_links, html_to_text, normalize_whitespace, slugify


SEARCH_BIZ_URL = "https://mp.weixin.qq.com/cgi-bin/searchbiz"
APPMSG_URL = "https://mp.weixin.qq.com/cgi-bin/appmsg"
WECHAT_TZ = timezone(timedelta(hours=8))

# Human-readable hints for common WeChat Official Account backend error codes,
# so logs explain credential-expiry and rate-limit failures instead of bare codes.
_WECHAT_RET_HINTS = {
    "200013": "WeChat rate limit / frequency control hit; raise request_delay_seconds or retry later",
    "200003": "WeChat session is invalid or expired; refresh the token and cookie",
    "200002": "invalid request parameters sent to the WeChat backend",
    "-1": "WeChat backend system error; retry later",
}


@dataclass(frozen=True, slots=True)
class WechatAccount:
    name: str
    fakeid: str | None = None


def load_accounts_file(path: Path | str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for raw_line in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "|" in line:
            name, fakeid = [part.strip() for part in line.split("|", 1)]
            accounts.append(WechatAccount(name=name, fakeid=fakeid or None))
        else:
            accounts.append(WechatAccount(name=line, fakeid=None))
    return accounts


def load_articles_from_wechat_history(
    accounts: list[WechatAccount] | Path | str,
    token: str,
    cookie: str,
    user_agent: str,
    max_pages: int = 1,
    page_size: int = 5,
    existing_article_urls: set[str] | None = None,
    fakeid_cache: dict[str, str] | None = None,
    on_fakeid_resolved=None,
    since: str | None = None,
    request_delay_seconds: float = 0,
    sleep=None,
    fetch_json=None,
    fetch_text=None,
) -> tuple[list[Article], list[RunFailure]]:
    fetch_json = fetch_json or _fetch_json
    fetch_text = fetch_text or _fetch_text
    sleep = sleep or time.sleep
    headers = _headers(cookie, user_agent)
    articles: list[Article] = []
    failures: list[RunFailure] = []
    account_list = load_accounts_file(accounts) if isinstance(accounts, (str, Path)) else accounts
    known_urls = existing_article_urls or set()
    known_fakeids = fakeid_cache or {}
    since_timestamp = _since_timestamp(since)

    for account in account_list:
        fakeid = account.fakeid or known_fakeids.get(account.name)
        if account.fakeid and on_fakeid_resolved:
            on_fakeid_resolved(account.name, account.fakeid)
        if fakeid is None:
            fakeid, search_failure = _search_fakeid(account, token, headers, fetch_json, request_delay_seconds, sleep)
            if search_failure:
                failures.append(search_failure)
                continue
            if on_fakeid_resolved and fakeid:
                on_fakeid_resolved(account.name, fakeid)
        fetched, account_failures = _load_account_articles(
            account=account,
            fakeid=fakeid,
            token=token,
            headers=headers,
            max_pages=max_pages,
            page_size=page_size,
            existing_article_urls=known_urls,
            since_timestamp=since_timestamp,
            request_delay_seconds=request_delay_seconds,
            sleep=sleep,
            fetch_json=fetch_json,
            fetch_text=fetch_text,
        )
        articles.extend(fetched)
        failures.extend(account_failures)

    return articles, failures


def _search_fakeid(
    account: WechatAccount,
    token: str,
    headers: dict[str, str],
    fetch_json,
    request_delay_seconds: float,
    sleep,
) -> tuple[str | None, RunFailure | None]:
    params = {
        "action": "search_biz",
        "begin": "0",
        "count": "5",
        "query": account.name,
        "token": token,
        "lang": "zh_CN",
        "f": "json",
        "ajax": "1",
    }
    try:
        payload = fetch_json(SEARCH_BIZ_URL, params, headers)
    except OSError as exc:
        _delay(request_delay_seconds, sleep)
        return None, RunFailure(source=account.name, reason="wechat_search_failed", detail=str(exc))
    _delay(request_delay_seconds, sleep)
    failure = _base_response_failure(account.name, "wechat_search_failed", payload)
    if failure:
        return None, failure
    for item in payload.get("list", []):
        if not isinstance(item, dict):
            continue
        fakeid = item.get("fakeid")
        if fakeid:
            return str(fakeid), None
    return None, RunFailure(source=account.name, reason="wechat_account_not_found", detail=None)


def _load_account_articles(
    account: WechatAccount,
    fakeid: str,
    token: str,
    headers: dict[str, str],
    max_pages: int,
    page_size: int,
    existing_article_urls: set[str],
    since_timestamp: int | None,
    request_delay_seconds: float,
    sleep,
    fetch_json,
    fetch_text,
) -> tuple[list[Article], list[RunFailure]]:
    articles: list[Article] = []
    failures: list[RunFailure] = []
    for page in range(max_pages):
        params = {
            "action": "list_ex",
            "begin": str(page * page_size),
            "count": str(page_size),
            "fakeid": fakeid,
            "type": "9",
            "query": "",
            "token": token,
            "lang": "zh_CN",
            "f": "json",
            "ajax": "1",
        }
        try:
            payload = fetch_json(APPMSG_URL, params, headers)
        except OSError as exc:
            _delay(request_delay_seconds, sleep)
            failures.append(RunFailure(source=account.name, reason="wechat_history_failed", detail=str(exc)))
            break
        _delay(request_delay_seconds, sleep)
        failure = _base_response_failure(account.name, "wechat_history_failed", payload)
        if failure:
            failures.append(failure)
            break
        messages = payload.get("app_msg_list", [])
        if not isinstance(messages, list) or not messages:
            break
        if _all_messages_before_since(messages, since_timestamp):
            break
        for message in messages:
            if isinstance(message, dict):
                url = str(message.get("link") or "")
                if url and url in existing_article_urls:
                    continue
                if _before_since(message.get("create_time"), since_timestamp):
                    continue
                article, failure = _article_from_message(
                    account,
                    message,
                    headers,
                    fetch_text,
                    request_delay_seconds,
                    sleep,
                )
                if article:
                    articles.append(article)
                if failure:
                    failures.append(failure)
        if len(messages) < page_size:
            break
    return articles, failures


def _article_from_message(
    account: WechatAccount,
    message: dict[str, object],
    headers: dict[str, str],
    fetch_text,
    request_delay_seconds: float,
    sleep,
) -> tuple[Article | None, RunFailure | None]:
    title = str(message.get("title") or "Untitled WeChat Article")
    url = str(message.get("link") or "")
    digest = str(message.get("digest") or "")
    if not url:
        return None, RunFailure(source=title, reason="wechat_article_missing_link", detail=None)
    try:
        raw = fetch_text(url, headers)
    except OSError as exc:
        _delay(request_delay_seconds, sleep)
        raw = digest
        failure = RunFailure(source=url, reason="wechat_article_fetch_failed", detail=str(exc))
    else:
        _delay(request_delay_seconds, sleep)
        failure = None

    content_html = raw if "<" in raw and ">" in raw else None
    content_text = html_to_text(raw) if content_html else normalize_whitespace(raw)
    return (
        Article(
            article_id=_article_id(title, url),
            title=title,
            source_name=account.name,
            published_at=_published_at(message.get("create_time")),
            url=url,
            content_text=content_text,
            content_html=content_html,
            links=extract_links(raw),
        ),
        failure,
    )


def _headers(cookie: str, user_agent: str) -> dict[str, str]:
    return {
        "Cookie": cookie,
        "User-Agent": user_agent,
        "Referer": "https://mp.weixin.qq.com/",
    }


def _delay(seconds: float, sleep) -> None:
    if seconds > 0:
        sleep(seconds)


def _since_timestamp(value: str | None) -> int | None:
    if not value:
        return None
    try:
        dt = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return int(dt.replace(tzinfo=WECHAT_TZ).timestamp())


def _before_since(value: object, since_timestamp: int | None) -> bool:
    if since_timestamp is None:
        return False
    try:
        return int(value) < since_timestamp
    except (TypeError, ValueError):
        return False


def _all_messages_before_since(messages: list[object], since_timestamp: int | None) -> bool:
    if since_timestamp is None:
        return False
    message_dicts = [message for message in messages if isinstance(message, dict)]
    if len(message_dicts) != len(messages) or not message_dicts:
        return False
    return all(_before_since(message.get("create_time"), since_timestamp) for message in message_dicts)


def _base_response_failure(source: str, reason: str, payload: dict[str, object]) -> RunFailure | None:
    base_resp = payload.get("base_resp")
    if not isinstance(base_resp, dict):
        return None
    ret = base_resp.get("ret")
    if ret in (0, "0", None):
        return None
    err_msg = base_resp.get("err_msg") or base_resp.get("errmsg")
    parts = [f"ret={ret}"]
    if err_msg:
        parts.append(str(err_msg))
    hint = _WECHAT_RET_HINTS.get(str(ret))
    if hint:
        parts.append(f"hint: {hint}")
    return RunFailure(source=source, reason=reason, detail=" ".join(parts))


def _published_at(value: object) -> str | None:
    if value in (None, ""):
        return None
    try:
        timestamp = int(value)
    except (TypeError, ValueError):
        return str(value)
    return datetime.fromtimestamp(timestamp, tz=WECHAT_TZ).isoformat()


def _article_id(title: str, url: str) -> str:
    digest = hashlib.sha1(url.encode("utf-8")).hexdigest()[:10]
    return f"{slugify(title)}-{digest}"


def _fetch_json(url: str, params: dict[str, str], headers: dict[str, str]) -> dict[str, object]:
    request_url = f"{url}?{urlencode(params)}"

    def _read() -> bytes:
        request = Request(request_url, headers=headers)
        with urlopen(request, timeout=20) as response:
            return response.read()

    return json.loads(fetch_with_retries(_read).decode("utf-8", errors="replace"))


def _fetch_text(url: str, headers: dict[str, str]) -> str:
    def _read() -> bytes:
        request = Request(url, headers=headers)
        with urlopen(request, timeout=20) as response:
            return response.read()

    return fetch_with_retries(_read).decode("utf-8", errors="replace")
