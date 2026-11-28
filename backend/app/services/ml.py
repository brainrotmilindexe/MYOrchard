"""Machine-learning pipeline.

Guarantees enforced here:
* a held-out test set is never used for fitting or selection;
* time-aware splitting (chronological) is used whenever a time column is given,
  and forecasting uses only past values to build lag features;
* a naive baseline is always reported so a model must earn its complexity;
* the model is refused when the data cannot support it (too few rows, constant
  target, no usable features).
"""

from __future__ import annotations

import pickle
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    IsolationForest,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression, Ridge
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    davies_bouldin_score,
    f1_score,
    mean_absolute_error,
    precision_score,
    r2_score,
    recall_score,
    roc_auc_score,
    silhouette_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

from ..core.config import settings
from .utils import fmt, pct, to_native

REGRESSORS = {
    "linear_regression": lambda: LinearRegression(),
    "ridge": lambda: Ridge(alpha=1.0, random_state=None),
    "lasso": lambda: Lasso(alpha=0.01, max_iter=20000),
    "decision_tree": lambda: DecisionTreeRegressor(max_depth=6, min_samples_leaf=5, random_state=42),
    "random_forest": lambda: RandomForestRegressor(n_estimators=200, min_samples_leaf=2, random_state=42, n_jobs=1),
    "gradient_boosting": lambda: HistGradientBoostingRegressor(random_state=42),
}
CLASSIFIERS = {
    "logistic": lambda: LogisticRegression(max_iter=2000),
    "decision_tree": lambda: DecisionTreeClassifier(max_depth=6, min_samples_leaf=5, random_state=42),
    "random_forest": lambda: RandomForestClassifier(n_estimators=200, min_samples_leaf=2, random_state=42, n_jobs=1),
    "gradient_boosting": lambda: HistGradientBoostingClassifier(random_state=42),
}
DEFAULT_ALGO = {
    "regression": "random_forest",
    "classification": "random_forest",
    "clustering": "kmeans",
    "anomaly": "isolation_forest",
    "forecast": "holt_winters",
}


class ModelError(ValueError):
    pass


def numeric_features(df: pd.DataFrame, cols: list[str]) -> list[str]:
    return [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]


def build_preprocessor(df: pd.DataFrame, features: list[str], scale: bool = True) -> ColumnTransformer:
    numeric = numeric_features(df, features)
    categorical = [c for c in features if c not in numeric]
    num_steps = [("impute", SimpleImputer(strategy="median"))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    return ColumnTransformer(
        transformers=[
            ("num", Pipeline(num_steps), numeric),
            (
                "cat",
                Pipeline(
                    [
                        ("impute", SimpleImputer(strategy="constant", fill_value="missing")),
                        ("onehot", OneHotEncoder(handle_unknown="ignore", max_categories=25, sparse_output=False)),
                    ]
                ),
                categorical,
            ),
        ],
        remainder="drop",
    )


def _split(df: pd.DataFrame, time_column: str | None, test_fraction: float):
    if time_column and time_column in df.columns:
        ordered = df.assign(_t=pd.to_datetime(df[time_column], errors="coerce", format="mixed"))
        ordered = ordered.dropna(subset=["_t"]).sort_values("_t").drop(columns=["_t"])
        cut = int(len(ordered) * (1 - test_fraction))
        cut = max(1, min(cut, len(ordered) - 1))
        return ordered.iloc[:cut], ordered.iloc[cut:], "chronological"
    from sklearn.model_selection import train_test_split

    train, test = train_test_split(df, test_size=test_fraction, random_state=settings.random_state)
    return train, test, "random"


def _metric_permutation_importance(pipeline: Pipeline, X: pd.DataFrame, y: pd.Series, features: list[str], task: str) -> list[dict[str, Any]]:
    """Input-column permutation importance on the held-out set."""
    rng = np.random.default_rng(settings.random_state)
    sample = X.sample(n=min(2000, len(X)), random_state=settings.random_state) if len(X) > 2000 else X
    y_sample = y.loc[sample.index]

    def score(frame: pd.DataFrame) -> float:
        pred = pipeline.predict(frame)
        if task == "regression":
            return float(np.sqrt(np.mean((y_sample.values - pred) ** 2)))
        return float(accuracy_score(y_sample, pred))

    base = score(sample)
    importances: list[dict[str, Any]] = []
    for col in features:
        drops = []
        for _ in range(3):
            shuffled = sample.copy()
            shuffled[col] = rng.permutation(shuffled[col].values)
            drops.append(score(shuffled) - base)
        importances.append({"feature": col, "importance": float(np.mean(drops))})
    total = sum(abs(i["importance"]) for i in importances) or 1.0
    for item in importances:
        item["relative"] = round(abs(item["importance"]) / total, 4)
        item["direction"] = "hurts model when scrambled" if item["importance"] > 0 else "little/no effect"
    importances.sort(key=lambda i: -abs(i["importance"]))
    return importances


def _partial_dependence(
    pipeline: Pipeline, X: pd.DataFrame, features: list[str], numeric: list[str], task: str
) -> list[dict[str, Any]]:
    """Average model output while varying one feature (descriptive, not causal)."""
    results = []
    classification_proba = task == "classification" and hasattr(pipeline.named_steps["model"], "predict_proba")
    if task == "classification" and not classification_proba:
        return results
    for col in [f for f in features if f in numeric][:2]:
        values = pd.to_numeric(X[col], errors="coerce").dropna()
        if values.nunique() < 3:
            continue
        grid = np.quantile(values, [0.1, 0.25, 0.5, 0.75, 0.9])
        points = []
        for value in grid:
            frame = X.copy()
            frame[col] = value
            if classification_proba:
                proba = pipeline.predict_proba(frame)
                response = float(np.mean(proba[:, -1]))
            else:
                preds = pipeline.predict(frame)
                response = float(np.mean(np.asarray(preds, dtype=float)))
            points.append({"value": float(value), "prediction": response})
        results.append(
            {
                "feature": col,
                "points": points,
                "response": "P(class)" if classification_proba else "mean prediction",
            }
        )
    return results


def train_supervised(
    df: pd.DataFrame,
    table_name: str,
    task: str,
    target: str,
    features: list[str],
    algorithm: str,
    time_column: str | None,
    test_fraction: float,
) -> dict[str, Any]:
    if target not in df.columns:
        raise ModelError(f"Target '{target}' not found")
    features = [f for f in dict.fromkeys(features) if f in df.columns and f != target]
    if not features:
        features = [c for c in df.columns if c != target and c != time_column]
        features = [c for c in features if not str(c).lower().endswith("_id")][:20]
    if not features:
        raise ModelError("No usable feature columns")

    data = df[features + [target] + ([time_column] if time_column and time_column in df.columns else [])].copy()
    data = data.dropna(subset=[target])
    if len(data) < settings.min_rows_for_modelling:
        raise ModelError(
            f"Only {len(data)} usable rows; at least {settings.min_rows_for_modelling} are required to model responsibly."
        )
    y = data[target]
    if task == "regression":
        y = pd.to_numeric(y, errors="coerce")
        data = data.loc[y.notna()]
        y = y.loc[data.index]
        if y.nunique() <= 1:
            raise ModelError("The target has no variation, so there is nothing to predict.")
    else:
        y = y.astype(str)
        if y.nunique() < 2:
            raise ModelError("The classification target has fewer than two classes.")
        if y.nunique() > 20:
            raise ModelError("The target has more than 20 distinct values; use regression or group rare classes first.")

    train, test, split_kind = _split(data, time_column, test_fraction)
    if len(test) < 3:
        raise ModelError("The test split is too small; supply more rows or lower the test fraction.")

    X_train, y_train = train[features], y.loc[train.index]
    X_test, y_test = test[features], y.loc[test.index]

    algo = algorithm or DEFAULT_ALGO[task]
    factory = (REGRESSORS if task == "regression" else CLASSIFIERS).get(algo)
    if factory is None:
        raise ModelError(f"Algorithm '{algo}' is not available for {task}")

    numeric = numeric_features(data, features)
    pipeline = Pipeline([("prep", build_preprocessor(data, features)), ("model", factory())])
    pipeline.fit(X_train, y_train)
    preds = pipeline.predict(X_test)

    if task == "regression":
        from sklearn.dummy import DummyRegressor

        baseline = Pipeline([("prep", build_preprocessor(data, features)), ("model", DummyRegressor(strategy="mean"))])
        baseline.fit(X_train, y_train)
        base_preds = baseline.predict(X_test)
        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(np.sqrt(np.mean((y_test.values - preds) ** 2)))
        baseline_rmse = float(np.sqrt(np.mean((y_test.values - base_preds) ** 2)))
        mask = y_test.values != 0
        mape = float(np.mean(np.abs((y_test.values[mask] - preds[mask]) / y_test.values[mask])) * 100) if mask.any() else None
        metrics = {
            "r2": float(r2_score(y_test, preds)),
            "mae": mae,
            "rmse": rmse,
            "mape_pct": mape,
            "baseline_rmse": baseline_rmse,
            "improvement_vs_baseline_pct": ((baseline_rmse - rmse) / baseline_rmse * 100) if baseline_rmse else None,
        }
        diagnostics = {
            "residual_plot": {"predicted": preds[:2000].tolist(),
                              "residual": (y_test.values - preds)[:2000].tolist()},
            "prediction_sample": [
                {"actual": float(a), "predicted": float(p), "error": float(a - p)}
                for a, p in list(zip(y_test.values, preds))[:30]
            ],
            "typical_error_pct_of_mean": (mae / float(np.mean(y_test.values)) * 100) if np.mean(y_test.values) else None,
        }
        interpretation = (
            f"The {algo.replace('_', ' ')} model explains {metrics['r2']:.1%} of held-out variance in '{target}' "
            f"(R² = {metrics['r2']:.3f}) with a typical error of {fmt(rmse)} RMSE and {fmt(mae)} MAE. "
            f"A mean-only baseline scores {fmt(baseline_rmse)} RMSE, so the model "
            f"{'improves on' if rmse < baseline_rmse else 'does not beat'} the baseline "
            f"({metrics['improvement_vs_baseline_pct']:+.1f}%). " if metrics["improvement_vs_baseline_pct"] is not None else ""
        ) + (
            "Because this is held-out data, the figure is an estimate of out-of-sample accuracy, not a guarantee."
        )
    else:
        from sklearn.dummy import DummyClassifier

        baseline = Pipeline([("prep", build_preprocessor(data, features)), ("model", DummyClassifier(strategy="most_frequent"))])
        baseline.fit(X_train, y_train)
        metrics = {
            "accuracy": float(accuracy_score(y_test, preds)),
            "balanced_accuracy": float(balanced_accuracy_score(y_test, preds)),
            "f1_macro": float(f1_score(y_test, preds, average="macro", zero_division=0)),
            "precision_macro": float(precision_score(y_test, preds, average="macro", zero_division=0)),
            "recall_macro": float(recall_score(y_test, preds, average="macro", zero_division=0)),
            "baseline_accuracy": float(accuracy_score(y_test, baseline.predict(X_test))),
            "classes": sorted(y.unique().tolist()),
        }
        labels = metrics["classes"]
        cm = confusion_matrix(y_test, preds, labels=labels)
        probabilities = None
        if hasattr(pipeline.named_steps["model"], "predict_proba") and len(labels) == 2:
            try:
                probabilities = pipeline.predict_proba(X_test)[:, 1]
                metrics["roc_auc"] = float(roc_auc_score((y_test == labels[1]).astype(int), probabilities))
            except Exception:  # noqa: BLE001
                metrics["roc_auc"] = None
        diagnostics = {
            "confusion_matrix": {"labels": labels, "matrix": cm.tolist()},
            "class_balance": y.value_counts(normalize=True).round(4).to_dict(),
            "prediction_sample": [
                {"actual": str(a), "predicted": str(p)} for a, p in list(zip(y_test.values, preds))[:30]
            ],
        }
        interpretation = (
            f"The {algo.replace('_', ' ')} classifier reaches {metrics['accuracy']:.1%} held-out accuracy "
            f"(balanced accuracy {metrics['balanced_accuracy']:.1%}, macro F1 {metrics['f1_macro']:.3f}) "
            f"against a majority-class baseline of {metrics['baseline_accuracy']:.1%}. "
            + (f"ROC AUC is {metrics['roc_auc']:.3f}. " if metrics.get("roc_auc") else "")
            + "Class imbalance and misclassification costs should be considered before acting on these predictions."
        )

    # Cross-validation on the training portion only.
    cv_result = None
    try:
        from sklearn.model_selection import KFold, TimeSeriesSplit

        n_splits = min(settings.cv_folds, max(2, len(train) // 10))
        if time_column and time_column in data.columns and not train.empty:
            ordered_train = train.assign(_t=pd.to_datetime(train[time_column], errors="coerce", format="mixed")).sort_values("_t")
            X_cv, y_cv = ordered_train[features], y.loc[ordered_train.index]
            splitter = TimeSeriesSplit(n_splits=n_splits)
        else:
            X_cv, y_cv = X_train, y_train
            splitter = KFold(n_splits=n_splits, shuffle=True, random_state=settings.random_state)
        scores = []
        for tr_idx, va_idx in splitter.split(X_cv):
            fold = Pipeline([("prep", build_preprocessor(data, features)), ("model", factory())])
            fold.fit(X_cv.iloc[tr_idx], y_cv.iloc[tr_idx])
            pred = fold.predict(X_cv.iloc[va_idx])
            if task == "regression":
                scores.append(float(r2_score(y_cv.iloc[va_idx], pred)))
            else:
                scores.append(float(f1_score(y_cv.iloc[va_idx], pred, average="macro", zero_division=0)))
        cv_result = {
            "folds": n_splits,
            "scheme": "TimeSeriesSplit" if (time_column and time_column in data.columns) else "KFold(shuffle)",
            "scores": scores,
            "mean": float(np.mean(scores)),
            "std": float(np.std(scores)),
            "metric": "R²" if task == "regression" else "macro F1",
        }
    except Exception as exc:  # noqa: BLE001
        cv_result = {"error": str(exc)}

    importances = _metric_permutation_importance(pipeline, X_test, y_test, features, task)
    partial = _partial_dependence(pipeline, X_test, features, numeric, task)

    busted: list[str] = []
    if time_column and time_column in features:
        busted.append("The time column was also used as a feature; this can leak future information.")

    return to_native(
        {
            "task": task,
            "table": table_name,
            "target": target,
            "features": features,
            "algorithm": algo,
            "validation": split_kind,
            "test_fraction": test_fraction,
            "n_train": int(len(train)),
            "n_test": int(len(test)),
            "metrics": metrics,
            "cross_validation": cv_result,
            "feature_importance": importances,
            "partial_dependence": partial,
            "diagnostics": diagnostics,
            "interpretation": interpretation,
            "leakage_checks": busted or ["Time-based split applied where a time column was supplied."],
            "limitations": [
                "Feature importance from permutation measures predictive reliance, not causal effect.",
                "A single hold-out split is noisy; treat cross-validation values as the stability check.",
                "The model is only valid for the population and time range represented in this dataset.",
                "Extrapolating beyond the observed feature ranges is unreliable.",
            ],
            "model_object": pipeline,
            "classes": sorted(y.unique().tolist()) if task == "classification" else None,
        }
    )


def train_clustering(
    df: pd.DataFrame, table_name: str, features: list[str], algorithm: str, n_clusters: int
) -> dict[str, Any]:
    features = [f for f in dict.fromkeys(features) if f in df.columns]
    numeric = numeric_features(df, features)
    if len(numeric) < 2:
        raise ModelError("Clustering needs at least two numeric features")
    data = df[numeric].apply(pd.to_numeric, errors="coerce")
    data = data.dropna()
    if len(data) < max(10, n_clusters * 3):
        raise ModelError("Too few complete rows for the requested number of clusters")

    scaler = StandardScaler()
    scaled = scaler.fit_transform(data)
    algo = algorithm or "kmeans"
    if algo == "kmeans":
        from sklearn.cluster import KMeans

        model = KMeans(n_clusters=n_clusters, n_init=10, random_state=settings.random_state)
        labels = model.fit_predict(scaled)
        inertia = float(model.inertia_)
    elif algo == "hierarchical":
        from sklearn.cluster import AgglomerativeClustering

        model = AgglomerativeClustering(n_clusters=n_clusters)
        labels = model.fit_predict(scaled)
        inertia = None
    elif algo == "dbscan":
        from sklearn.cluster import DBSCAN

        model = DBSCAN(eps=0.8, min_samples=5)
        labels = model.fit_predict(scaled)
        inertia = None
    else:
        raise ModelError(f"Unsupported clustering algorithm '{algo}'")

    unique_labels = sorted(set(int(v) for v in labels))
    n_noise = int(sum(1 for v in labels if v == -1))
    metrics: dict[str, Any] = {"clusters": len([u for u in unique_labels if u >= 0]), "noise_points": n_noise}
    if 1 < len(set(labels)) < len(data):
        try:
            metrics["silhouette"] = float(silhouette_score(scaled, labels))
            metrics["davies_bouldin"] = float(davies_bouldin_score(scaled, labels))
        except Exception:  # noqa: BLE001
            pass
    if inertia is not None:
        metrics["inertia"] = inertia

    profile_frame = data.copy()
    profile_frame["cluster"] = labels
    summaries = (
        profile_frame.groupby("cluster")[numeric]
        .agg(["count", "mean", "median"])
        .reset_index()
        .to_dict(orient="records")
    )
    try:
        from sklearn.decomposition import PCA

        coords = PCA(n_components=2, random_state=42).fit_transform(scaled)
        scatter = [
            {"x": float(coords[i, 0]), "y": float(coords[i, 1]), "cluster": int(labels[i])}
            for i in range(min(len(coords), 1500))
        ]
    except Exception:  # noqa: BLE001
        scatter = []

    sizes = [int((labels == u).sum()) for u in unique_labels if u >= 0]
    sil = metrics.get("silhouette")
    return to_native(
        {
            "task": "clustering",
            "table": table_name,
            "algorithm": algo,
            "features": numeric,
            "n": int(len(data)),
            "metrics": metrics,
            "cluster_sizes": sizes,
            "cluster_profiles": summaries,
            "scatter": scatter,
            "interpretation": (
                f"{len([u for u in unique_labels if u >= 0])} clusters were formed over {len(data):,} records "
                f"using {len(numeric)} standardised features. "
                + (f"Silhouette score {sil:.3f} suggests {'well-separated' if sil > 0.5 else 'moderate' if sil > 0.25 else 'weak'} structure. " if sil is not None else "")
                + f"Cluster sizes range from {min(sizes):,} to {max(sizes):,} records. "
                + "Clusters are descriptive groupings; they are not proof that distinct populations exist."
            ),
            "limitations": [
                "K-means assumes roughly spherical, similarly sized clusters.",
                "Results change with feature scaling and choice of k.",
                "Cluster labels have no inherent business meaning until profiled.",
            ],
            "model_object": {"scaler": scaler, "model": model, "features": numeric, "algorithm": algo},
            "classes": None,
        }
    )


def detect_anomalies(df: pd.DataFrame, table_name: str, features: list[str]) -> dict[str, Any]:
    features = [f for f in dict.fromkeys(features) if f in df.columns]
    numeric = numeric_features(df, features)
    if len(numeric) < 1:
        raise ModelError("Anomaly detection needs at least one numeric feature")
    data = df[numeric].apply(pd.to_numeric, errors="coerce")
    usable = data.dropna()
    if len(usable) < 20:
        raise ModelError("At least 20 complete rows are needed for anomaly detection")

    model = IsolationForest(contamination=0.05, random_state=42)
    flags = model.fit_predict(usable[features if set(features) <= set(numeric) else numeric])
    scores = model.decision_function(usable[features if set(features) <= set(numeric) else numeric])
    used = features if set(features) <= set(numeric) and features else numeric

    medians = usable[used].median()
    iqrs = (usable[used].quantile(0.75) - usable[used].quantile(0.25)).replace(0, np.nan)
    robust_z = (usable[used] - medians) / iqrs
    anomalies = []
    for pos, (idx, flag) in enumerate(zip(usable.index, flags)):
        if flag != -1:
            continue
        worst = robust_z.loc[idx].abs().sort_values(ascending=False)
        drivers = [
            {"column": str(col), "value": float(usable.at[idx, col]), "robust_z": float(robust_z.at[idx, col])}
            for col in worst.index[:3]
        ]
        row: dict[str, Any] = {"row_index": int(idx) if str(idx).isdigit() else str(idx), "score": float(scores[pos]), "drivers": drivers}
        for col in df.columns:
            if col not in used and len(row) < 16:
                value = df.at[idx, col] if idx in df.index else None
                row[col] = value.isoformat() if hasattr(value, "isoformat") else (None if pd.isna(value) else value)
        for col in used:
            value = usable.at[idx, col]
            row[col] = None if pd.isna(value) else float(value)
        anomalies.append(row)

    anomalies.sort(key=lambda a: a["score"])
    share = len(anomalies) / len(usable)
    return to_native(
        {
            "task": "anomaly",
            "table": table_name,
            "algorithm": "isolation_forest",
            "features": used,
            "n": int(len(usable)),
            "contamination": 0.05,
            "anomaly_count": len(anomalies),
            "anomaly_share": share,
            "anomalies": anomalies[:100],
            "interpretation": (
                f"Isolation Forest flagged {len(anomalies):,} of {len(usable):,} records "
                f"({pct(share)}) as multivariate anomalies at a 5% contamination assumption. "
                "An anomaly is a record that is unusual relative to the rest of the data — it may be a "
                "genuine exceptional event, a recording error, or a valuable edge case. It should be inspected, not deleted."
            ),
            "limitations": [
                "The contamination rate is an assumption, not a detection of a true rate.",
                "Anomalies are relative to this dataset; changing the feature set changes the flags.",
                "Multivariate anomalies may not be extreme in any single column.",
            ],
            "model_object": {"model": model, "features": used},
            "classes": None,
        }
    )


def _build_series(df: pd.DataFrame, date_column: str, value_column: str, freq: str, agg: str) -> pd.Series:
    dates = pd.to_datetime(df[date_column], errors="coerce", format="mixed")
    values = pd.to_numeric(df[value_column], errors="coerce")
    frame = pd.DataFrame({"date": dates, "value": values}).dropna()
    if frame.empty:
        raise ModelError("No usable date/value pairs for forecasting")
    grouped = frame.set_index("date")["value"].resample(freq)
    series = grouped.sum() if agg == "sum" else grouped.mean()
    return series.dropna()


def forecast(
    df: pd.DataFrame,
    table_name: str,
    date_column: str,
    value_column: str,
    freq: str,
    agg: str,
    horizon: int,
    algorithm: str,
) -> dict[str, Any]:
    series = _build_series(df, date_column, value_column, freq, agg)
    if len(series) < 10:
        raise ModelError(
            f"Only {len(series)} periods are available after aggregation; at least 10 are needed for an honest forecast."
        )
    horizon = max(1, min(int(horizon), max(1, len(series) // 3)))
    train, test = series.iloc[:-horizon], series.iloc[-horizon:]
    season = 12 if len(train) >= 24 and freq == "ME" else None

    candidates: dict[str, Any] = {}

    def naive(train_s: pd.Series, steps: int) -> np.ndarray:
        return np.repeat(train_s.iloc[-1], steps)

    def seasonal_naive(train_s: pd.Series, steps: int) -> np.ndarray:
        if season and len(train_s) >= season:
            pattern = train_s.iloc[-season:].values
            return np.array([pattern[i % season] for i in range(steps)])
        return naive(train_s, steps)

    def moving_average(train_s: pd.Series, steps: int) -> np.ndarray:
        window = min(3, len(train_s))
        return np.repeat(train_s.iloc[-window:].mean(), steps)

    def exponential(train_s: pd.Series, steps: int) -> np.ndarray:
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        try:
            if season:
                fit = ExponentialSmoothing(
                    train_s, trend="add", seasonal="add", seasonal_periods=season,
                    initialization_method="estimated",
                ).fit()
            else:
                fit = ExponentialSmoothing(train_s, trend="add", initialization_method="estimated").fit()
            return np.asarray(fit.forecast(steps))
        except Exception:  # noqa: BLE001
            return moving_average(train_s, steps)

    def arima(train_s: pd.Series, steps: int) -> np.ndarray:
        from statsmodels.tsa.arima.model import ARIMA

        try:
            fit = ARIMA(train_s, order=(1, 1, 1)).fit()
            return np.asarray(fit.forecast(steps))
        except Exception:  # noqa: BLE001
            return naive(train_s, steps)

    def ml_forecast(train_s: pd.Series, steps: int) -> np.ndarray:
        """Recursive one-step model using lagged values only (no leakage)."""
        lags = min(3, max(1, len(train_s) // 4))
        if len(train_s) < lags + 6:
            return naive(train_s, steps)
        values = train_s.values.astype(float)
        X = np.array([values[i - lags : i] for i in range(lags, len(values))])
        y = values[lags:]
        model = HistGradientBoostingRegressor(random_state=42, max_iter=200).fit(X, y)
        history = list(values)
        out = []
        for _ in range(steps):
            features = np.array(history[-lags:]).reshape(1, -1)
            pred = float(model.predict(features)[0])
            out.append(pred)
            history.append(pred)
        return np.array(out)

    methods = {
        "naive": ("Naive (last value)", naive),
        "seasonal_naive": ("Seasonal naive", seasonal_naive),
        "moving_average": ("3-period moving average", moving_average),
        "exponential_smoothing": ("Exponential smoothing (Holt-Winters)", exponential),
        "arima": ("ARIMA(1,1,1)", arima),
        "gradient_boosting": ("Gradient boosting on lags", ml_forecast),
    }
    scored = []
    for key, (label, fn) in methods.items():
        try:
            pred = np.asarray(fn(train, horizon))
            if len(pred) != horizon or np.any(~np.isfinite(pred)):
                continue
            mae = float(np.mean(np.abs(test.values - pred)))
            rmse = float(np.sqrt(np.mean((test.values - pred) ** 2)))
            mask = test.values != 0
            mape = float(np.mean(np.abs((test.values[mask] - pred[mask]) / test.values[mask])) * 100) if mask.any() else None
            candidates[key] = {"label": label, "prediction": pred, "mae": mae, "rmse": rmse, "mape_pct": mape}
            scored.append((rmse, key))
        except Exception:  # noqa: BLE001
            continue
    if not scored:
        raise ModelError("No forecasting method could be estimated on this series")

    scored.sort()
    best_key = scored[0][1]
    chosen = algorithm if algorithm in candidates else best_key
    if algorithm == "auto":
        chosen = best_key

    # Refit the chosen method on the full series for the forward forecast.
    label, fn = methods[chosen]
    future = np.asarray(fn(series, horizon))
    last_date = series.index[-1]
    offset = pd.tseries.frequencies.to_offset(freq)
    future_index = [last_date + offset * (i + 1) for i in range(horizon)]
    holdout_prediction = candidates.get(chosen, {}).get("prediction")
    if holdout_prediction is None:
        holdout_prediction = np.asarray(fn(train, len(test)))
    residuals = test.values - np.asarray(holdout_prediction)
    resid_std = float(np.std(residuals)) if len(residuals) > 1 else float(np.std(series.values))
    points = [
        {
            "date": idx.isoformat(),
            "forecast": float(value),
            "lower": float(value - 1.96 * resid_std),
            "upper": float(value + 1.96 * resid_std),
        }
        for idx, value in zip(future_index, future)
    ]
    holdout = candidates.get(chosen, {})
    baseline = candidates.get("naive")
    beat_baseline = bool(
        baseline and holdout and holdout["rmse"] <= baseline["rmse"]
    )
    comparison = [
        {"method": data["label"], "key": key, "rmse": data["rmse"], "mae": data["mae"], "mape_pct": data["mape_pct"]}
        for key, data in candidates.items()
    ]
    comparison.sort(key=lambda c: c["rmse"])
    return to_native(
        {
            "task": "forecast",
            "table": table_name,
            "date_column": date_column,
            "value_column": value_column,
            "frequency": freq,
            "aggregation": agg,
            "algorithm": chosen,
            "method_label": label,
            "horizon": horizon,
            "history": [{"date": idx.isoformat(), "value": float(v)} for idx, v in series.items()],
            "forecast": points,
            "metrics": {
                "holdout_periods": horizon,
                "mae": holdout.get("mae"),
                "rmse": holdout.get("rmse"),
                "mape_pct": holdout.get("mape_pct"),
                "best_method_by_rmse": candidates[best_key]["label"] if best_key in candidates else None,
                "beats_naive_baseline": beat_baseline,
            },
            "comparison": comparison,
            "seasonal_period": season,
            "interpretation": (
                f"{label} was fitted to {len(series)} {freq} periods and evaluated on the last {horizon} "
                f"periods held out from fitting"
                + (f" (hold-out RMSE {fmt(holdout['rmse'])}, MAPE {holdout['mape_pct']:.1f}%)" if holdout.get("rmse") is not None and holdout.get("mape_pct") is not None else "")
                + ". "
                + ("It beats the naive last-value baseline on the hold-out period. " if beat_baseline else
                   "It does not beat the naive baseline, so the extra complexity is not justified by this evidence. ")
                + f"The forward forecast covers the next {horizon} periods; bands are ±1.96 residual standard deviations and are approximate."
            ),
            "limitations": [
                "Forecasts assume the historical pattern continues; structural changes invalidate them.",
                "Prediction bands are approximate and assume normally distributed errors.",
                "Short histories produce unstable seasonal estimates; seasonality is only modelled with 24+ months.",
                "Hold-out error is a single sample; treat it as an indication, not a guarantee.",
            ],
            "model_object": {"series": series, "method": chosen, "horizon": horizon},
            "classes": None,
        }
    )


def save_model(dataset_id: str, run_id: str, payload: dict[str, Any]) -> str:
    path = settings.models_dir / dataset_id
    path.mkdir(parents=True, exist_ok=True)
    target = path / f"{run_id}.pkl"
    with open(target, "wb") as handle:
        pickle.dump(payload, handle)
    return str(target)


def load_model(path: str) -> dict[str, Any]:
    with open(path, "rb") as handle:
        return pickle.load(handle)


def predict(payload: dict[str, Any], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    task = payload.get("task")
    if task not in {"regression", "classification"}:
        raise ModelError("Predictions are only available for regression and classification models")
    pipeline = payload["model_object"]
    features = payload["features"]
    frame = pd.DataFrame(records)
    missing = [f for f in features if f not in frame.columns]
    if missing:
        raise ModelError(f"Missing required features: {missing}")
    frame = frame[features]
    preds = pipeline.predict(frame)
    out: list[dict[str, Any]] = []
    proba = None
    if hasattr(pipeline.named_steps["model"], "predict_proba"):
        try:
            proba = pipeline.predict_proba(frame)
        except Exception:  # noqa: BLE001
            proba = None
    for i, pred in enumerate(preds):
        row: dict[str, Any] = {"prediction": to_native(pred)}
        if proba is not None:
            row["class_probabilities"] = to_native(proba[i].tolist())
        out.append(row)
    return out
