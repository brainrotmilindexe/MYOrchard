# Competitive positioning

MYOrchard is not presented as a replacement for the tools below. Each is strong
at something MYOrchard does not attempt. The table states what each is good for,
and where MYOrchard's workflow differs.

## Summary

| Tool category | Strong at | What it does not provide by itself | Where MYOrchard differs |
| --- | --- | --- | --- |
| Google Search | Finding information, documentation, explanations, public datasets | A persistent environment that processes, validates and records a user's own analysis | MYOrchard runs the analysis on your data and keeps the steps |
| General-purpose AI assistants | Explanation, code generation, exploratory reasoning, drafting text | Verified calculations on your file, recorded transformations, stored model configurations, reproducible exports | Numbers come from deterministic code; the record of each step is stored |
| Excel / Google Sheets | Data entry, quick arithmetic, small models, flexible formatting | Auditable, reproducible pipelines once formulas and manual edits multiply | Cleaning and analysis are explicit operations with a lineage log |
| Power BI / Tableau | Interactive dashboards, scheduled reporting, wide data connectivity | Preprocessing, inferential statistics and model validation in the same place | Statistics, models and reports sit beside the quality and cleaning steps |
| Python / R | Full analytical freedom, custom methods, research code, any package | A non-programmer workflow, or a built-in record of steps for a non-coder | MYOrchard offers a guided path; it does not claim Python's flexibility |
| Specialised statistical software | Mature implementations of specific procedures, regulatory-grade outputs | General data management, visual exploration, ML and reporting in one flow | Supported methods are documented and tested; others are not claimed |

## Notes on each

### Google Search

Excellent for finding a method, a definition or an external dataset. It is a
discovery tool, not an analytical environment: it does not hold your file,
compute your test or keep your result. MYOrchard is used after that discovery,
when the method must be applied to your own data.

### General-purpose AI assistants

Useful for explaining a concept, suggesting an approach, writing code or
critiquing an interpretation. They are not a substitute for a computation whose
inputs and method can be inspected later. A chat reply is a statement; a stored
analysis run is evidence.

MYOrchard's position: AI can help explain and communicate results. The
calculations must remain deterministic and inspectable. See the AI section in
`WHY_MYORCHARD.md`.

### Excel and Google Sheets

The most widely used analytical tools in the world, and the right choice for many
tasks. Their weakness is not capability but auditability at scale: when thirty
formulas, two pivot tables and a manual filter sit between the raw data and the
number, reconstructing the path is slow. MYOrchard makes each transformation an
operation with parameters and a record.

### Power BI and Tableau

Strong at interactive dashboards, sharing and monitoring across many sources.
They are reporting and monitoring layers. MYOrchard is not a dashboard product;
it pairs reporting with data quality, inferential statistics, model validation
and documented assumptions for one dataset.

### Python and R

The most capable open analytical environments available. MYOrchard is built on
Python and does not hide that. It complements these ecosystems for users who
need a guided workflow, and for reviewers who need to see the steps without
reading a notebook.

### Specialised statistical software

Often provides deeper or formally validated implementations of specific
procedures. MYOrchard documents the methods it supports, the assumptions it
checks and the tests that cover them. It does not claim equivalence for
procedures it does not implement. See `METHODOLOGY.md` and `LIMITATIONS.md`.

## What is genuinely differentiated here

Only claims with implementation behind them:

1. **One record per analysis.** Dataset, cleaning steps, statistical result,
   model run and report are stored together per workspace.
2. **Cleaning with lineage and reset.** Every applied operation is numbered and
   listed; the original upload is never modified.
3. **Statistics with their assumptions attached.** Each result carries the
   question, hypotheses, assumption checks, effect size and limitations.
4. **Model runs with a baseline and leakage checks.** A score is reported next to
   a naive baseline and a stated validation scheme.
5. **Domain analytics that refuse to guess.** Agricultural and commercial
   modules activate only when the required column roles exist.
6. **Reports rebuilt at export time.** No cached or hand-copied figures.
7. **Forecasting with holdout backtesting.** Models are compared on held-out
   periods, not on the data used to fit them.
8. **Honest refusal.** When the data cannot support a method, the platform
   returns an explanation instead of a fabricated result.

## What is not claimed

- Better statistical accuracy than established libraries.
- Coverage of every statistical or machine-learning method.
- Suitability for regulated reporting without further validation.
- Multi-user access control, audit trails for compliance, or enterprise
  deployment guarantees.
- That any competing tool cannot do these things; only that MYOrchard combines
  them for one dataset in one workspace.
