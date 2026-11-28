# Demonstration dataset

These seven CSVs are the original MYOrchard mango dataset, preserved unchanged
from the first version of the project. The application loads them when you choose
*Explore the demonstration dataset*; they are also what the test suite uses to
exercise the agricultural stack.

**All values are synthetic.** The dataset was generated to illustrate analysis
workflows. Season labels, buyers, blocks, prices and expenses are invented. No
finding from it is a real agricultural or commercial observation, and none should
be cited as one.

## Tables

| File | Rows | Grain |
| --- | --- | --- |
| `seasons.csv` | 15 | One row per season, 2011-12 to 2025-26 |
| `varieties.csv` | 5 | One row per mango variety |
| `orchard_blocks.csv` | 5 | One row per block, with acres |
| `buyers.csv` | 8 | One row per buyer |
| `harvest.csv` | 375 | Season × block × variety production record |
| `sales.csv` | 592 | One invoice line |
| `expenses.csv` | 75 | Season × expense category |

Relationships: `harvest.season_id → seasons.season_id`,
`harvest.variety_id → varieties.variety_id`,
`harvest.block_id → orchard_blocks.block_id`,
`sales.season_id → seasons.season_id`,
`sales.variety_id → varieties.variety_id`,
`sales.buyer_id → buyers.buyer_id`.

Column definitions, units and analytical caveats are in
[`docs/DATA_DICTIONARY.md`](../../docs/DATA_DICTIONARY.md).

## Units

Quantities are kilograms, areas are acres, prices and amounts are the dataset's
abstract currency. Yield per hectare is derived using 1 acre = 0.404686 ha.
