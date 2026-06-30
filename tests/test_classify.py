from paper_collector.classify import classify_text, default_categories


def test_forecasting_wins_from_keywords():
    result = classify_text("long-term time series forecasting benchmark", default_categories())

    assert result.primary == "forecasting"
    assert "forecasting" in result.tags


def test_unknown_text_falls_back_to_other():
    result = classify_text("a generic optimization paper", default_categories())

    assert result.primary == "other"
    assert result.tags == ["other"]


def test_chinese_keywords_are_supported():
    result = classify_text("这个论文关注时间序列预测和交通预测", default_categories())

    assert result.primary in {"forecasting", "spatio_temporal"}
    assert "forecasting" in result.tags


def test_openreview_url_does_not_overpower_topic_keyword():
    text = (
        "Forecasting paper: https://arxiv.org/abs/2210.02186\n"
        "Review: https://openreview.net/forum?id=abc123"
    )

    result = classify_text(text, default_categories())

    assert result.primary == "forecasting"


def test_imputation_category_is_recognized():
    result = classify_text("an imputation method for missing values in a time series", default_categories())

    assert result.primary == "imputation"
    assert "imputation" in result.tags


def test_anomaly_plural_and_variants_are_recognized():
    result = classify_text("detecting anomalies in multivariate sensor streams", default_categories())

    assert result.primary == "anomaly_detection"


def test_spatiotemporal_without_hyphen_is_recognized():
    result = classify_text("spatiotemporal graph forecasting of road networks", default_categories())

    assert result.primary == "spatio_temporal"
