from __future__ import annotations

import re
from dataclasses import dataclass

from .config import DEFAULT_CATEGORIES, parse_simple_yaml


@dataclass(slots=True)
class ClassificationResult:
    primary: str
    tags: list[str]
    scores: dict[str, int]


def default_categories() -> dict[str, list[str]]:
    parsed = parse_simple_yaml(DEFAULT_CATEGORIES)
    return {key: list(value) if isinstance(value, list) else [] for key, value in parsed.items()}


def classify_text(text: str, categories: dict[str, list[str]] | None = None) -> ClassificationResult:
    category_rules = categories or default_categories()
    lowered = text.lower()
    scores = {
        category: sum(_keyword_count(lowered, keyword) for keyword in keywords)
        for category, keywords in category_rules.items()
        if category != "other"
    }
    tags = [category for category in category_rules if scores.get(category, 0) > 0]
    if not tags:
        return ClassificationResult(primary="other", tags=["other"], scores={**scores, "other": 0})

    primary = max(tags, key=lambda category: (scores[category], -list(category_rules).index(category)))
    return ClassificationResult(primary=primary, tags=tags, scores={**scores, "other": 0})


def _keyword_count(text: str, keyword: str) -> int:
    if not keyword:
        return 0
    lowered_keyword = keyword.lower()
    if lowered_keyword.isascii():
        pattern = re.compile(rf"(?<![a-z0-9]){re.escape(lowered_keyword)}(?![a-z0-9])")
        return len(pattern.findall(text))
    return text.count(lowered_keyword)
