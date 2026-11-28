# Machine-learning documentation

## Scope

Five task families are supported: regression, classification, clustering,
anomaly detection and time-series forecasting. Availability is decided by the
data: a request that cannot be validated responsibly is refused with `422` and a
reason.

| Refusal | Condition |
| --- | --- |
| Too few rows | fewer than 30 usable rows (configurable) |
| Constant target | the target has no variation |
| Single class | classification target has < 2 classes |
| Too many classes | > 20 classes (use regression or group rare classes) |
| Short series | < 10 aggregated periods for forecasting |
| No features | no usable feature columns |

## Algorithms

**Regression**: linear, ridge (α=1), lasso (α=0.01), decision tree (depth 6,
min leaf 5), random forest (200 trees), histogram gradient boosting.
Default: random forest.

**Classification**: logistic regression (max_iter 2000), decision tree, random
forest, gradient boosting. Default: random forest.

**Clustering**: K-means (n_init 10), agglomerative Ward, DBSCAN (eps 0.8,
min_samples 5). Features are standardised first.

**Anomaly**: Isolation Forest with a 5% contamination assumption, plus robust
z-scores (median/IQR) to explain which columns drove each flag.

**Forecasting**: naive, seasonal naive, 3-period moving average, Holt-Winters
(additive trend, additive seasonality with 12 periods when ≥ 24 months),
ARIMA(1,1,1), gradient boosting on 3 lagged values. `auto` picks the lowest
hold-out RMSE.

## Validation

* **Hold-out split**: 75/25 by default (configurable 10–50%), never used for
  fitting.
* **Time-aware split**: when a time column is supplied, rows are sorted
  chronologically and the latest fraction becomes the test set. No shuffling.
* **Cross-validation**: 5-fold on the training portion only. `KFold(shuffle)` for
  i.i.d. data; `TimeSeriesSplit` when a time column is present. Fold scores, mean
  and SD are returned.
* **Baselines**: regression compares against a mean predictor (`DummyRegressor`);
  classification against the majority class (`DummyClassifier`); forecasting
  against the naive last-value method. Improvement is reported explicitly.

## Leakage controls

* Categorical encoding, imputation and scaling live inside a scikit-learn
  `Pipeline` fitted on training data only.
* Time-based splits prevent future observations from informing past predictions.
* Forecast features are lagged values only; the recursive model never sees the
  hold-out or future values.
* If the time column is also included as a feature, the response warns about
  potential leakage.
* Single-column permutation importance is computed on the test split, after
  fitting.

## Metrics

| Metric | Definition | Reading |
| --- | --- | --- |
| R² | 1 − SS_res / SS_tot | Share of held-out variance explained |
| MAE | mean(\|y − ŷ\|) | Typical absolute error in target units |
| RMSE | √mean((y − ŷ)²) | Same units, penalises large errors |
| MAPE | mean(\|y − ŷ\| / \|y\|) × 100 | Scale-free; undefined where y = 0 |
| Accuracy | correct / n | Misleading under class imbalance |
| Balanced accuracy | mean per-class recall | Fairer under imbalance |
| Macro F1 | unweighted mean of per-class F1 | Balances precision and recall |
| ROC AUC | rank quality (binary) | 0.5 = random |
| Silhouette | (b − a) / max(a, b) | −1…1; higher = better separated |
| Davies-Bouldin | mean cluster similarity ratio | Lower = better |
| Inertia | within-cluster sum of squares | K-means only |

## Interpretability

* **Permutation importance** (test set, 3 repeats, ≤ 2,000 rows): error increase
  when a column is shuffled. Reported as absolute and relative.
* **Partial dependence**: average prediction as one numeric feature varies over
  its 10th–90th percentile grid, holding other features fixed. For classifiers
  this is the mean predicted probability of the positive class.
* **Residual plot** for regression; **confusion matrix** and class balance for
  classification; **cluster profiles** (count/mean/median per feature) and a PCA
  projection for clustering; **driver attribution** for anomalies.

Predictive reliance is not causal effect. The UI and reports state this wherever
importance or dependence is shown.

## Persistence

Trained pipelines are serialised with Python `pickle` to
`storage/models/<dataset_id>/<run_id>.pkl`. The artifact contains the fitted
pipeline, feature list, task, target, algorithm and class labels. Metadata and
metrics live in the `model_runs` table so the UI can list history without
loading artifacts. Deleting a run removes the artifact.

`pickle` can execute code on load, so artifacts must be treated as trusted
server-side files. They are written only by this application, are never exposed
for download, and are never read from user input — this is documented in
`SECURITY.md`.

## Prediction API

`POST /api/datasets/{id}/models/{run_id}/predict` accepts up to 500 records.
Keys must match the model's feature list (missing keys produce a `400` with the
missing names). Categorical values unseen in training are handled by the
pipeline's `handle_unknown="ignore"`. Regression returns `prediction`;
classification returns `prediction` and `class_probabilities`.

## Stated limitations

* One hold-out split is noisy; the cross-validation spread is the stability check.
* Models describe the population and time range in the dataset; extrapolation is
  unreliable.
* Clustering results depend on scaling and k; groupings are descriptive, not
  evidence of distinct populations.
* Anomaly contamination is an assumption, and flags change with the feature set.
* Forecasting assumes the historical pattern continues; short histories give
  unstable seasonal estimates.
