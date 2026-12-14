# Why MYOrchard exists

> Analysis is not just about getting an answer. It is about understanding,
> verifying and reproducing how that answer was obtained.

## The problem it addresses

A single analytical question usually crosses several tools. Data sits in a
spreadsheet. Cleaning happens by hand in another sheet. A statistic is computed
in a script, a model in a notebook, a chart in a dashboard tool, and the write-up
in a document. Each step leaves its own record, in its own format, in its own
place — or no record at all.

When the answer is questioned later, the work has to be reconstructed. Which
rows were removed? Which columns were treated as numbers? Which test was used,
and were its assumptions checked? Which model version produced the number in the
report? In scattered workflows these questions are expensive to answer, and
sometimes unanswerable.

MYOrchard is built for that gap: **one workspace where the steps of an analysis
stay attached to its results.**

## What MYOrchard is

An integrated analytical environment for structured tabular data. One server
holds the datasets, every cleaning step, every statistical result, every model
run and every exported report for a workspace. The browser is the interface; the
calculations run in Python on the server with documented methods.

The flagship domain is agricultural business analysis — production, yield,
rejection, price, revenue and margin — demonstrated with a synthetic mango
dataset. The same engine works on any table with columns and rows: sales,
customers, costs, operations.

## The proposition

MYOrchard does **not** claim better algorithms than established statistical or
machine-learning libraries. It computes with SciPy, statsmodels and
scikit-learn, which are the same libraries used inside many other products.

The proposition is about **workflow**:

1. Data and its provenance live in one place.
2. Cleaning is explicit, previewable, recorded and reversible.
3. Statistics are computed by code, with assumptions and effect sizes shown.
4. Models are evaluated against a held-out set and a naive baseline.
5. Interpretations are written from the computed numbers, not the reverse.
6. Reports are regenerated from the current data at export time.

## Core principles, and where each is implemented

| Principle | How it is implemented | Status |
| --- | --- | --- |
| Integrated workflow | One FastAPI service + one React workspace covering ingest → clean → EDA → stats → models → simulate → report | Implemented |
| Dataset provenance | Raw upload kept in `raw.parquet`, cleaned copy in `clean.parquet`, source filename and format stored | Implemented |
| Reproducible preprocessing | Cleaning operations are parameterised, previewable, numbered in a lineage log, and resettable | Implemented |
| Transparent statistics | Every test returns question, hypotheses, assumptions, statistic, df, p-value, effect size, interpretation, limitations | Implemented |
| Model evaluation | Held-out metrics, cross-validation, naive baseline, permutation importance, leakage checks | Implemented |
| Agricultural BI | Production, yield per area, rejection, price, revenue per acre, by season/variety/block | Implemented |
| Predictive analytics | Regression, classification, clustering, anomaly detection, forecasting with holdout backtests | Implemented |
| Scenario analysis | Deterministic what-if on price, volume, cost, wastage, with one-at-a-time sensitivity | Implemented |
| Experiment tracking | Model runs and analysis runs stored with parameters, metrics and timestamps | Implemented (single workspace) |
| Reproducible reports | PDF, HTML, Excel, CSV, JSON rebuilt from current data at export time | Implemented |

Planned work is listed in `ROADMAP.md`. It is not described as available.

## Who it is for

- Orchard, farm and agribusiness managers who need production and margin
  answers from their own records, without writing code.
- Analysts and students who need a structured path from a raw table to a
  defensible statistical result.
- Reviewers and supervisors who must see how a number was produced.
- Teams that want model results with validation and stated limitations, not a
  single accuracy figure.

## What MYOrchard does not try to replace

- It does not replace Python or R for custom methods, simulation studies or
  research code.
- It does not replace a BI platform for organisation-wide dashboards across many
  data sources.
- It does not replace a spreadsheet for data entry or ad-hoc arithmetic.
- It does not replace specialised statistical packages for procedures it does
  not implement.
- It does not replace a search engine or an AI assistant for explanation and
  discovery.

It aims to be the place where those pieces are joined for one dataset, with the
record kept.

## The honest summary

MYOrchard is useful when the **path** to an answer matters as much as the answer.
It is not the right tool when the task is a quick calculation in one cell, a
company-wide dashboard, or a bespoke statistical method that it does not
implement.
