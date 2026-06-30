from __future__ import annotations

import html
import re
from dataclasses import dataclass
from pathlib import Path

from .wechat_history import WechatAccount, load_accounts_file


@dataclass(frozen=True, slots=True)
class AccountImportResult:
    discovered: list[WechatAccount]
    accounts_path: Path
    total_accounts: int


FAKEID_RE = re.compile(r"(?:fakeid|__biz|biz)[\"'\s:=]+([A-Za-z0-9_-]{4,})", re.IGNORECASE)
JSON_NAME_RE = re.compile(r"[\"'](?:nickname|name|account_name|title)[\"']\s*:\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
JSON_FAKEID_RE = re.compile(r"[\"'](?:fakeid|__biz|biz)[\"']\s*:\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
ANCHOR_RE = re.compile(r"<a\b(?P<attrs>[^>]*)>(?P<body>.*?)</a>", re.IGNORECASE | re.DOTALL)
OUTLINE_TEXT_RE = re.compile(r"<outline\b[^>]*(?:text|title)=[\"']([^\"']+)[\"'][^>]*>", re.IGNORECASE)
ATTR_NAME_RE = re.compile(r"(?:data-nickname|data-name|title|alt|aria-label)=[\"']([^\"']+)[\"']", re.IGNORECASE)


def discover_accounts_from_text(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for raw_line in text.splitlines():
        _extend_unique(accounts, _accounts_from_text_fragment(raw_line))
    return accounts


def import_accounts_file(source: Path | str, output: Path | str) -> AccountImportResult:
    source_path = Path(source)
    output_path = Path(output)
    discovered = discover_accounts_from_text(source_path.read_text(encoding="utf-8-sig"))
    existing = load_accounts_file(output_path) if output_path.exists() else []
    merged = _merge_accounts(existing, discovered)
    _write_accounts(output_path, merged)
    return AccountImportResult(discovered=discovered, accounts_path=output_path, total_accounts=len(merged))


def _accounts_from_json_blocks(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for block in re.findall(r"\{[^{}]+\}", text, flags=re.DOTALL):
        name_match = JSON_NAME_RE.search(block)
        fakeid_match = JSON_FAKEID_RE.search(block)
        if name_match:
            name = _clean_name(name_match.group(1))
            if name:
                accounts.append(WechatAccount(name=name, fakeid=fakeid_match.group(1) if fakeid_match else None))
    return accounts


def _accounts_from_text_fragment(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    _extend_unique(accounts, _accounts_from_json_blocks(text))
    _extend_unique(accounts, _accounts_from_anchor_tags(text))
    _extend_unique(accounts, _accounts_from_outline_tags(text))
    _extend_unique(accounts, _accounts_from_lines(text))
    return accounts


def _accounts_from_anchor_tags(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for match in ANCHOR_RE.finditer(text):
        attrs = match.group("attrs")
        fakeid = _fakeid_from_text(attrs)
        name = _clean_name(match.group("body")) or _name_from_attrs(attrs)
        if name and fakeid:
            accounts.append(WechatAccount(name=name, fakeid=fakeid))
    return accounts


def _accounts_from_outline_tags(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for match in OUTLINE_TEXT_RE.finditer(text):
        name = _clean_name(match.group(1))
        if name:
            tag = match.group(0)
            accounts.append(WechatAccount(name=name, fakeid=_fakeid_from_text(tag)))
    return accounts


def _accounts_from_lines(text: str) -> list[WechatAccount]:
    accounts: list[WechatAccount] = []
    for raw_line in text.splitlines():
        line = html.unescape(raw_line).strip()
        if not line or line.startswith("#") or "<" in line or ">" in line or "{" in line or "}" in line:
            continue
        if "http://" in line or "https://" in line:
            continue
        account = _account_from_delimited_line(line) or _account_from_plain_line(line)
        if account:
            accounts.append(account)
    return accounts


def _account_from_delimited_line(line: str) -> WechatAccount | None:
    for delimiter in ("|", ",", "\t"):
        if delimiter not in line:
            continue
        first, second = [part.strip() for part in line.split(delimiter, 1)]
        if first.lower() in {"name", "nickname", "account"}:
            return None
        name = _clean_name(first)
        fakeid = second if re.fullmatch(r"[A-Za-z0-9_-]{4,}", second) else None
        if name:
            return WechatAccount(name=name, fakeid=fakeid)
    return None


def _account_from_plain_line(line: str) -> WechatAccount | None:
    name = _clean_name(line)
    if not name or len(name) > 80:
        return None
    if ":" in name:
        return None
    return WechatAccount(name=name, fakeid=None)


def _merge_accounts(existing: list[WechatAccount], discovered: list[WechatAccount]) -> list[WechatAccount]:
    merged: list[WechatAccount] = []
    _extend_unique(merged, existing)
    _extend_unique(merged, discovered)
    return merged


def _extend_unique(target: list[WechatAccount], accounts: list[WechatAccount]) -> None:
    seen = {_account_key(account) for account in target}
    for account in accounts:
        key = _account_key(account)
        if key not in seen:
            target.append(account)
            seen.add(key)


def _account_key(account: WechatAccount) -> tuple[str, str]:
    if account.fakeid:
        return ("fakeid", account.fakeid.lower())
    return ("name", account.name.casefold())


def _write_accounts(path: Path, accounts: list[WechatAccount]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for account in accounts:
            if account.fakeid:
                handle.write(f"{account.name}|{account.fakeid}\n")
            else:
                handle.write(f"{account.name}\n")


def _fakeid_from_text(text: str) -> str | None:
    match = FAKEID_RE.search(text)
    return match.group(1) if match else None


def _name_from_attrs(attrs: str) -> str | None:
    match = ATTR_NAME_RE.search(attrs)
    return _clean_name(match.group(1)) if match else None


def _clean_name(value: str) -> str:
    text = html.unescape(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().strip("\"'")
