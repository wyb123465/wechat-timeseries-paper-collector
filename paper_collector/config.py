from __future__ import annotations

from pathlib import Path


DEFAULT_CONFIG = """library_dir: library
indexes_dir: indexes
logs_dir: logs
input_path: ""
urls_file: ""
feed_file: ""
feed_url: ""
wechat_account_source: ""
wechat_accounts: ""
wechat_max_pages: 1
wechat_page_size: 5
wechat_since: ""
wechat_since_days: ""
download_pdfs: false
enrich_metadata: false
request_delay_seconds: 1
user_agent: wechat-timeseries-paper-collector/0.1
categories_file: config/categories.yaml
dedupe_strategy: arxiv,doi,title,url
wechat_token: ""
wechat_cookie: ""
"""

DEFAULT_ACCOUNTS = """# One WeChat Official Account per line.
# Use an account name to search fakeid automatically:
# Time Series Papers
#
# Or use name|fakeid when you already know the fakeid:
# Paper Digest|MzFake123
"""

DEFAULT_CATEGORIES = """forecasting:
  - forecasting
  - forecast
  - forecasts
  - prediction
  - time series forecasting
  - time-series forecasting
  - multivariate forecasting
  - probabilistic forecasting
  - long-term forecast
  - long-term forecasting
  - short-term forecast
  - 时序预测
  - 时间序列预测
  - 预测
anomaly_detection:
  - anomaly detection
  - anomaly
  - anomalies
  - anomalous
  - outlier
  - outliers
  - abnormal
  - fault detection
  - novelty detection
  - 异常检测
  - 异常
classification:
  - time-series classification
  - time series classification
  - classification
  - classifier
  - TSC
  - 时间序列分类
  - 分类
representation_learning:
  - contrastive learning
  - contrastive
  - representation learning
  - representation
  - embedding
  - embeddings
  - self-supervised
  - self supervised
  - 表征学习
  - 自监督
  - 对比学习
foundation_models:
  - foundation model
  - foundation models
  - time series foundation model
  - large model
  - large language model
  - LLM
  - pretrain
  - pretraining
  - pre-training
  - pre-trained
  - zero-shot
  - few-shot
  - in-context
  - 大模型
  - 基础模型
  - 预训练
  - 时序大模型
spatio_temporal:
  - spatio-temporal
  - spatiotemporal
  - spatial-temporal
  - spatial temporal
  - graph
  - graph neural network
  - GNN
  - traffic
  - traffic forecasting
  - traffic flow
  - 时空
  - 时空预测
  - 交通预测
  - 交通
imputation:
  - imputation
  - impute
  - missing value
  - missing values
  - missing data
  - interpolation
  - 缺失值
  - 插补
  - 填补
datasets_benchmarks:
  - dataset
  - datasets
  - benchmark
  - benchmarks
  - leaderboard
  - evaluation protocol
  - 数据集
  - 基准
  - 基准测试
survey:
  - survey
  - surveys
  - review
  - literature review
  - systematic review
  - overview
  - tutorial
  - benchmark survey
  - 综述
  - 文献综述
  - 回顾
other: []
"""


def write_default_files(root: Path) -> None:
    _write_if_missing(root / "config.yaml", DEFAULT_CONFIG)
    _write_if_missing(root / "config" / "categories.yaml", DEFAULT_CATEGORIES)
    _write_if_missing(root / "accounts.txt", DEFAULT_ACCOUNTS)


def parse_simple_yaml(text: str) -> dict[str, object]:
    data: dict[str, object] = {}
    current_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not raw_line.startswith(" ") and ":" in line:
            key, value = line.split(":", 1)
            current_key = key.strip()
            value = value.strip()
            if value == "[]":
                data[current_key] = []
            elif value == "":
                data[current_key] = []
            else:
                data[current_key] = _parse_scalar(value)
            continue
        if current_key and line.strip().startswith("- "):
            values = data.setdefault(current_key, [])
            if not isinstance(values, list):
                raise ValueError(f"Cannot append list item to scalar key {current_key!r}")
            values.append(line.strip()[2:].strip())
    return data


def load_simple_yaml(path: Path) -> dict[str, object]:
    return parse_simple_yaml(path.read_text(encoding="utf-8-sig"))


def _parse_scalar(value: str) -> object:
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if value.isdigit():
        return int(value)
    return value


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
