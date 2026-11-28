"""Machine-learning pipeline: correctness, leakage prevention and refusals."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from backend.app.services import ml


def regression_frame(n: int = 200) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    x1 = rng.normal(10, 2, n)
    x2 = rng.normal(5, 1, n)
    noise = rng.normal(0, 0.3, n)
    y = 3 * x1 + 2 * x2 + 5 + noise
    return pd.DataFrame({"x1": x1, "x2": x2, "y": y, "category": rng.choice(["a", "b", "c"], n)})


def test_chronological_split_never_shuffles():
    df = pd.DataFrame(
        {"t": pd.date_range("2020-01-01", periods=100, freq="D"), "v": np.arange(100)}
    )
    train, test, kind = ml._split(df, "t", 0.25)
    assert kind == "chronological"
    assert len(test) == 25
    assert train["t"].max() < test["t"].min()


def test_regression_beats_baseline_on_linear_data():
    df = regression_frame()
    result = ml.train_supervised(df, "t", "regression", "y", ["x1", "x2", "category"], "random_forest", None, 0.25)
    assert result["metrics"]["r2"] > 0.9
    assert result["metrics"]["rmse"] < result["metrics"]["baseline_rmse"]
    assert result["validation"] == "random"
    assert result["n_test"] > 0
    assert len(result["feature_importance"]) == 3
    assert result["cross_validation"]["mean"] is not None
    assert result["model_object"] is not None


def test_regression_refuses_tiny_dataset():
    df = regression_frame(10)
    with pytest.raises(ml.ModelError, match="at least"):
        ml.train_supervised(df, "t", "regression", "y", ["x1"], "random_forest", None, 0.25)


def test_regression_refuses_constant_target():
    df = regression_frame(100)
    df["y"] = 5.0
    with pytest.raises(ml.ModelError, match="no variation"):
        ml.train_supervised(df, "t", "regression", "y", ["x1"], "random_forest", None, 0.25)


def test_classification_learns_separable_signal():
    rng = np.random.default_rng(1)
    n = 300
    x = rng.normal(0, 1, n)
    df = pd.DataFrame({"x": x, "z": rng.normal(0, 1, n), "label": np.where(x > 0.3, "high", "low")})
    result = ml.train_supervised(df, "t", "classification", "label", ["x", "z"], "logistic", None, 0.25)
    assert result["metrics"]["accuracy"] > 0.85
    assert result["metrics"]["accuracy"] > result["metrics"]["baseline_accuracy"]
    assert "confusion_matrix" in result["diagnostics"]
    assert result["metrics"]["classes"] == ["high", "low"]


def test_classification_refuses_single_class():
    df = pd.DataFrame({"x": np.arange(60, dtype=float), "label": ["one"] * 60})
    with pytest.raises(ml.ModelError, match="fewer than two classes"):
        ml.train_supervised(df, "t", "classification", "label", ["x"], "logistic", None, 0.25)


def test_clustering_finds_blobs():
    rng = np.random.default_rng(5)
    blobs = [rng.normal(c, 0.25, (60, 2)) for c in (0, 5, 10)]
    data = np.vstack(blobs)
    df = pd.DataFrame({"a": data[:, 0], "b": data[:, 1]})
    result = ml.train_clustering(df, "t", ["a", "b"], "kmeans", 3)
    assert result["metrics"]["silhouette"] > 0.7
    assert result["metrics"]["clusters"] == 3
    assert len(result["cluster_profiles"]) == 3


def test_anomaly_detection_flags_injected_outliers():
    rng = np.random.default_rng(9)
    df = pd.DataFrame({"a": rng.normal(0, 1, 200), "b": rng.normal(0, 1, 200)})
    df.loc[0] = [50, -50]
    df.loc[1] = [-60, 60]
    result = ml.detect_anomalies(df, "t", ["a", "b"])
    assert result["anomaly_count"] >= 1
    flagged_rows = {a["row_index"] for a in result["anomalies"]}
    assert 0 in flagged_rows or 1 in flagged_rows


def test_forecast_is_time_ordered_and_beats_nothing_fraudulently():
    dates = pd.date_range("2019-01-01", periods=48, freq="MS")
    values = 100 + np.arange(48) * 2 + 10 * np.sin(np.arange(48) / 12 * 2 * np.pi)
    df = pd.DataFrame({"date": dates, "value": values})
    result = ml.forecast(df, "t", "date", "value", "ME", "sum", 6, "auto")
    assert len(result["forecast"]) == 6
    last_history = pd.Timestamp(result["history"][-1]["date"])
    first_forecast = pd.Timestamp(result["forecast"][0]["date"])
    assert first_forecast > last_history
    assert result["metrics"]["holdout_periods"] == 6
    assert any(c["key"] == "naive" for c in result["comparison"])
    assert result["metrics"]["beats_naive_baseline"] in (True, False)


def test_forecast_refuses_short_series():
    df = pd.DataFrame({"date": pd.date_range("2024-01-01", periods=5, freq="MS"), "value": range(5)})
    with pytest.raises(ml.ModelError):
        ml.forecast(df, "t", "date", "value", "ME", "sum", 2, "auto")


def test_model_persistence_and_prediction_roundtrip(tmp_path):
    df = regression_frame(120)
    result = ml.train_supervised(df, "t", "regression", "y", ["x1", "x2"], "linear_regression", None, 0.25)
    path = ml.save_model("a" * 32, "run123", {
        "task": "regression",
        "target": "y",
        "features": result["features"],
        "model_object": result["model_object"],
        "classes": None,
    })
    payload = ml.load_model(path)
    predictions = ml.predict(payload, [{"x1": 10.0, "x2": 5.0}])
    # y = 3*10 + 2*5 + 5 = 45
    assert predictions[0]["prediction"] == pytest.approx(45, abs=1.0)


def test_prediction_requires_features():
    with pytest.raises(ml.ModelError, match="Missing required features"):
        ml.predict({"task": "regression", "model_object": None, "features": ["a"]}, [{"b": 1}])
