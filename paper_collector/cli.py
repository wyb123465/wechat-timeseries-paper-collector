from __future__ import annotations

import argparse
import subprocess
from datetime import date, datetime, timedelta
from pathlib import Path

from .account_discovery import import_accounts_file
from .config import load_simple_yaml, write_default_files
from .pipeline import ingest, rebuild_classification, rebuild_indexes, resolve_wechat_accounts
from .wechat_history import WECHAT_TZ


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="paper_collector")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create project folders and sample config.")
    init_parser.add_argument("--root", default=".", help="Project root to initialize.")

    run_parser = subparsers.add_parser("run", help="Run collection from config.yaml.")
    run_parser.add_argument("--root", default=".", help="Project root.")

    schedule_parser = subparsers.add_parser("schedule", help="Create scheduled collection helpers.")
    schedule_subparsers = schedule_parser.add_subparsers(dest="schedule_command", required=True)
    windows_parser = schedule_subparsers.add_parser("windows", help="Create or install a Windows scheduled task.")
    windows_parser.add_argument("--root", default=".", help="Project root.")
    windows_parser.add_argument("--task-name", default="WeChat Time-Series Paper Collector", help="Windows task name.")
    windows_parser.add_argument("--time", default="09:00", help="Daily start time in HH:MM format.")
    windows_parser.add_argument("--install", action="store_true", help="Register the task with schtasks after writing scripts.")

    ingest_parser = subparsers.add_parser("ingest", help="Import articles and organize papers.")
    ingest_parser.add_argument("--root", default=".", help="Project root.")
    ingest_parser.add_argument("--input", help="Markdown/HTML file or directory to ingest.")
    ingest_parser.add_argument("--urls", help="Text file containing article URLs to fetch.")
    ingest_parser.add_argument("--feed", help="RSS/Atom feed XML file to ingest.")
    ingest_parser.add_argument("--feed-url", help="RSS/Atom feed URL to fetch and ingest.")
    ingest_parser.add_argument("--wechat-accounts", help="Text file with one WeChat account name or name|fakeid per line.")
    ingest_parser.add_argument("--wechat-token", help="WeChat Official Account backend token.")
    ingest_parser.add_argument("--wechat-cookie", help="WeChat Official Account backend cookie.")
    ingest_parser.add_argument("--wechat-max-pages", type=int, default=1, help="History pages to fetch per account.")
    ingest_parser.add_argument("--wechat-page-size", type=int, default=5, help="Articles to request per history page.")
    since_group = ingest_parser.add_mutually_exclusive_group()
    since_group.add_argument("--wechat-since", help="Only process WeChat articles on or after YYYY-MM-DD.")
    since_group.add_argument(
        "--wechat-since-days",
        type=_non_negative_int,
        help="Only process WeChat articles from the last N days, using Asia/Shanghai dates.",
    )
    ingest_parser.add_argument("--enrich", action="store_true", help="Fetch arXiv/Crossref metadata.")
    ingest_parser.add_argument("--download-pdfs", action="store_true", help="Download PDFs when pdf_url is available.")

    classify_parser = subparsers.add_parser("classify", help="Rebuild paper classification.")
    classify_parser.add_argument("--root", default=".", help="Project root.")
    classify_parser.add_argument("--rebuild", action="store_true", help="Re-run classification over metadata.")

    index_parser = subparsers.add_parser("index", help="Rebuild paper indexes.")
    index_parser.add_argument("--root", default=".", help="Project root.")
    index_parser.add_argument("--rebuild", action="store_true", help="Rebuild CSV and JSONL indexes.")

    accounts_parser = subparsers.add_parser("accounts", help="Manage WeChat account inputs and cache.")
    accounts_subparsers = accounts_parser.add_subparsers(dest="accounts_command", required=True)
    import_parser = accounts_subparsers.add_parser("import", help="Import account names/fakeids from an exported list.")
    import_parser.add_argument("--root", default=".", help="Project root.")
    import_parser.add_argument("--source", required=True, help="Exported account list file: HTML, text, CSV, JSON fragments, or OPML.")
    import_parser.add_argument("--output", default="accounts.txt", help="Accounts file to write.")
    resolve_parser = accounts_subparsers.add_parser("resolve", help="Resolve account names to fakeids and cache them.")
    resolve_parser.add_argument("--root", default=".", help="Project root.")
    resolve_parser.add_argument("--accounts", default="accounts.txt", help="Account file with one name or name|fakeid per line.")
    resolve_parser.add_argument("--wechat-token", help="WeChat Official Account backend token.")
    resolve_parser.add_argument("--wechat-cookie", help="WeChat Official Account backend cookie.")

    return parser


def init_project(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for directory in ("config", "articles", "library", "indexes", "logs"):
        (root / directory).mkdir(parents=True, exist_ok=True)
    write_default_files(root)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "init":
        init_project(Path(args.root))
        return 0
    if args.command == "run":
        root = Path(args.root)
        init_project(root)
        try:
            config = load_simple_yaml(root / "config.yaml")
            _import_accounts_from_config(root, config)
            ingest_kwargs = _ingest_kwargs_from_config(root, config)
        except ValueError as exc:
            parser.error(str(exc))
        if not any(
            [
                ingest_kwargs["input_path"],
                ingest_kwargs["urls_path"],
                ingest_kwargs["feed_path"],
                ingest_kwargs["feed_url"],
                ingest_kwargs["wechat_accounts_path"],
            ]
        ):
            parser.error("run requires at least one source in config.yaml: input_path, urls_file, feed_file, feed_url, or wechat_accounts")
        result = ingest(root, **ingest_kwargs)
        _print_pipeline_summary("Run", result, root)
        return 0
    if args.command == "schedule":
        if args.schedule_command == "windows":
            root = Path(args.root)
            init_project(root)
            run_script, install_script = _write_windows_schedule_scripts(root, args.task_name, args.time)
            if args.install:
                _install_windows_task(args.task_name, args.time, run_script)
                print(f"Windows scheduled task installed: {args.task_name}")
            print(f"Schedule scripts written: {run_script}")
            print(f"Install script: {install_script}")
            return 0
    if args.command == "ingest":
        if not any([args.input, args.urls, args.feed, args.feed_url, args.wechat_accounts]):
            parser.error("ingest requires --input, --urls, --feed, --feed-url, or --wechat-accounts")
        root = Path(args.root)
        init_project(root)
        result = ingest(
            root,
            input_path=args.input,
            urls_path=args.urls,
            feed_path=args.feed,
            feed_url=args.feed_url,
            wechat_accounts_path=args.wechat_accounts,
            wechat_token=args.wechat_token,
            wechat_cookie=args.wechat_cookie,
            wechat_max_pages=args.wechat_max_pages,
            wechat_page_size=args.wechat_page_size,
            wechat_since=_wechat_since_date(args.wechat_since, args.wechat_since_days),
            enrich_metadata=args.enrich,
            download_pdfs=args.download_pdfs,
        )
        _print_pipeline_summary("Ingest", result, root)
        return 0
    if args.command == "classify":
        if not args.rebuild:
            parser.error("classify requires --rebuild")
        rebuild_classification(Path(args.root))
        return 0
    if args.command == "index":
        if not args.rebuild:
            parser.error("index requires --rebuild")
        rebuild_indexes(Path(args.root))
        return 0
    if args.command == "accounts":
        if args.accounts_command == "import":
            root = Path(args.root)
            init_project(root)
            result = import_accounts_file(_path_from_root(root, args.source), _path_from_root(root, args.output))
            print(f"Accounts imported: discovered={len(result.discovered)} total={result.total_accounts}")
            print(f"Accounts: {result.accounts_path}")
            return 0
        if args.accounts_command == "resolve":
            root = Path(args.root)
            init_project(root)
            result = resolve_wechat_accounts(
                root,
                accounts_path=args.accounts,
                wechat_token=args.wechat_token,
                wechat_cookie=args.wechat_cookie,
            )
            print(f"Accounts resolved: resolved={len(result.resolved_fakeids)} failures={len(result.failures)}")
            print(f"Cache: {root / 'indexes' / 'wechat_accounts.jsonl'}")
            return 0 if not result.failures else 1

    parser.error(f"unknown command: {args.command}")
    return 2


def console() -> int:
    return main()


def _ingest_kwargs_from_config(root: Path, config: dict[str, object] | None = None) -> dict[str, object]:
    config = config or load_simple_yaml(root / "config.yaml")
    wechat_since_days = _optional_int_config(config, "wechat_since_days")
    wechat_accounts_path = _optional_path_config(root, config, "wechat_accounts")
    if wechat_accounts_path is None and _optional_str_config(config, "wechat_account_source"):
        wechat_accounts_path = root / "accounts.txt"
    return {
        "input_path": _optional_path_config(root, config, "input_path"),
        "urls_path": _optional_path_config(root, config, "urls_file"),
        "feed_path": _optional_path_config(root, config, "feed_file"),
        "feed_url": _optional_str_config(config, "feed_url"),
        "wechat_accounts_path": wechat_accounts_path,
        "wechat_max_pages": _optional_int_config(config, "wechat_max_pages", default=1),
        "wechat_page_size": _optional_int_config(config, "wechat_page_size", default=5),
        "wechat_since": _wechat_since_date(_optional_str_config(config, "wechat_since"), wechat_since_days),
        "enrich_metadata": _optional_bool_config(config, "enrich_metadata"),
        "download_pdfs": _optional_bool_config(config, "download_pdfs"),
    }


def _import_accounts_from_config(root: Path, config: dict[str, object]) -> None:
    source = _optional_path_config(root, config, "wechat_account_source")
    if source is None:
        return
    output = _optional_path_config(root, config, "wechat_accounts") or root / "accounts.txt"
    result = import_accounts_file(source, output)
    print(f"Accounts imported: discovered={len(result.discovered)} total={result.total_accounts}")
    print(f"Accounts: {result.accounts_path}")


def _path_from_root(root: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _optional_path_config(root: Path, config: dict[str, object], key: str) -> Path | None:
    value = _optional_str_config(config, key)
    if value is None:
        return None
    path = Path(value)
    return path if path.is_absolute() else root / path


def _optional_str_config(config: dict[str, object], key: str) -> str | None:
    value = config.get(key)
    if value in (None, ""):
        return None
    text = str(value).strip().strip('"').strip("'")
    return text or None


def _optional_int_config(config: dict[str, object], key: str, default: int | None = None) -> int | None:
    value = _optional_str_config(config, key)
    if value is None:
        return default
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{key} must be an integer") from exc
    if parsed < 0:
        raise ValueError(f"{key} must be a non-negative integer")
    return parsed


def _optional_bool_config(config: dict[str, object], key: str) -> bool | None:
    value = config.get(key)
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().strip('"').strip("'").lower()
    if text in ("", "none", "null"):
        return None
    if text in ("true", "yes", "1", "on"):
        return True
    if text in ("false", "no", "0", "off"):
        return False
    raise ValueError(f"{key} must be true or false")


def _print_pipeline_summary(label: str, result, root: Path) -> None:
    print(f"{label} complete: articles={len(result.articles)} papers={len(result.papers)} failures={len(result.failures)}")
    print(f"Indexes: {root / 'indexes'}")
    print(f"Library: {root / 'library'}")


def _write_windows_schedule_scripts(root: Path, task_name: str, start_time: str) -> tuple[Path, Path]:
    scripts = root / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    run_script = scripts / "run_collector.ps1"
    install_script = scripts / "install_windows_task.ps1"
    run_script.write_text(
        "\n".join(
            [
                "Set-StrictMode -Version Latest",
                '$ErrorActionPreference = "Stop"',
                f"Set-Location -LiteralPath {_ps_single_quote(root)}",
                f"python -m paper_collector run --root {_ps_single_quote(root)}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    install_script.write_text(
        "\n".join(
            [
                "Set-StrictMode -Version Latest",
                '$ErrorActionPreference = "Stop"',
                f"$TaskName = {_ps_single_quote(task_name)}",
                f"$StartTime = {_ps_single_quote(start_time)}",
                f"$ScriptPath = {_ps_single_quote(run_script)}",
                '$TaskRun = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$ScriptPath`""',
                'schtasks /Create /SC DAILY /TN $TaskName /TR $TaskRun /ST $StartTime /F',
                "",
            ]
        ),
        encoding="utf-8",
    )
    return run_script, install_script


def _install_windows_task(task_name: str, start_time: str, run_script: Path) -> None:
    subprocess.run(
        [
            "schtasks",
            "/Create",
            "/SC",
            "DAILY",
            "/TN",
            task_name,
            "/TR",
            f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{run_script}"',
            "/ST",
            start_time,
            "/F",
        ],
        check=True,
    )


def _ps_single_quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be a non-negative integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return parsed


def _wechat_since_date(since: str | None, since_days: int | None, today: date | None = None) -> str | None:
    if since:
        return since
    if since_days is None:
        return None
    current_date = today or datetime.now(WECHAT_TZ).date()
    return (current_date - timedelta(days=since_days)).isoformat()
