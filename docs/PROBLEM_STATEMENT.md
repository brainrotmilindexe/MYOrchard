# Problem statement

## The situation

Analytical work on one dataset is rarely done in one place. A typical path looks
like this:

1. The export arrives as a spreadsheet and is saved in a folder.
2. Missing values and duplicates are fixed by hand in a copy of that sheet.
3. Somebody computes averages, growth rates or a significance test in a second
   file, or in a script kept on a laptop.
4. A model is trained in a notebook with a different cleaned copy of the data.
5. Charts are pasted into slides or a document.
6. The assumptions, the excluded rows and the model settings are explained in a
   message — if they are explained at all.

Each tool works. The problem is the joins between them.

## What goes wrong

**Data lives in one place and its cleaned version in another.** Two copies drift
apart. Nobody can say which one produced the chart in the deck.

**Cleaning is manual and undocumented.** A filter hides rows, a formula replaces
blanks, and the change is not written down. The next person repeats the work
differently.

**Statistics are computed without their assumptions in view.** A t-test is run on
skewed data with unequal variances; a p-value is reported without an effect size;
a correlation is described as a cause.

**Models are evaluated once, on the same data used to tune them.** The reported
score is optimistic, and no baseline shows whether the model earns its
complexity.

**Reports are assembled by hand.** Numbers are copied from several sources. When
the data changes, the report does not.

**Previous analyses are hard to reconstruct.** The dataset version, the cleaning
steps, the chosen test and the seed are spread across files and memory.

**Uncertainty disappears.** A single forecast or a scenario total is presented as
if it were a fact, without intervals, caveats or the assumptions behind it.

These problems do not affect every team. Small, one-off analyses are often fine
in a spreadsheet. The cost appears when an analysis must be **repeated,
reviewed, extended or defended**.

## The cost

- Time spent rebuilding a previous result.
- Conflicting numbers in circulation.
- Decisions taken on a number nobody can reproduce.
- Review time spent on method questions that the artefacts cannot answer.
- Re-work when new data arrives and the old pipeline cannot be re-run.

## The alternative MYOrchard provides

| Scattered workflow | MYOrchard |
| --- | --- |
| File in a folder; cleaned copy elsewhere | One dataset record; raw and cleaned versions stored together |
| Manual edits, no record | Cleaning operations with parameters, preview, lineage and reset |
| Statistic computed ad hoc | Test chosen from the data shape, assumptions checked and shown |
| Model in a notebook, score reported once | Model run stored with features, validation scheme, metrics and diagnostics |
| Charts pasted into a document | Reports generated from the stored data on demand |
| Assumptions in a message | Assumptions, limitations and formula returned with every result |
| Old result hard to rebuild | Re-run from the stored dataset, settings and seed |
| Forecast presented as fact | Holdout backtest, forecast interval and stated uncertainty |

## Scope of the claim

This is not a claim that scattered tools are always wrong, or that every
organisation has this problem. It is a claim about a specific situation: when an
analysis must stay understandable and reproducible after the person who built it
has moved on.

MYOrchard does not remove the need for judgement. It keeps the evidence for that
judgement in one place.
