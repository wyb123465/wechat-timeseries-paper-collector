from pathlib import Path

from paper_collector.account_discovery import discover_accounts_from_text, import_accounts_file
from paper_collector.wechat_history import WechatAccount, load_accounts_file


def test_discovers_accounts_from_exported_html_json_and_plain_text():
    text = """
    <a data-fakeid="MzFake123">Paper Digest</a>
    {"nickname": "Time Series Lab", "fakeid": "MzLab456"}
    Forecasting Weekly
    Paper Digest|MzFake123
    """

    assert discover_accounts_from_text(text) == [
        WechatAccount(name="Paper Digest", fakeid="MzFake123"),
        WechatAccount(name="Time Series Lab", fakeid="MzLab456"),
        WechatAccount(name="Forecasting Weekly", fakeid=None),
    ]


def test_import_accounts_file_merges_with_existing_accounts(tmp_path: Path):
    source = tmp_path / "subscriptions.html"
    output = tmp_path / "accounts.txt"
    source.write_text(
        '<a data-fakeid="MzFake123">Paper Digest</a>\n'
        '<outline text="Time Series Lab" />\n',
        encoding="utf-8",
    )
    output.write_text("Existing Account|MzExisting\nPaper Digest|MzFake123\n", encoding="utf-8")

    result = import_accounts_file(source, output)

    assert result.discovered == [
        WechatAccount(name="Paper Digest", fakeid="MzFake123"),
        WechatAccount(name="Time Series Lab", fakeid=None),
    ]
    assert result.accounts_path == output
    assert result.total_accounts == 3
    assert load_accounts_file(output) == [
        WechatAccount(name="Existing Account", fakeid="MzExisting"),
        WechatAccount(name="Paper Digest", fakeid="MzFake123"),
        WechatAccount(name="Time Series Lab", fakeid=None),
    ]
