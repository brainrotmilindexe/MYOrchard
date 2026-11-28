# Data dictionary

## Demonstration dataset (synthetic)

The seeded demonstration dataset is the original MYOrchard mango dataset,
preserved from the first version of this project. It is **entirely synthetic**:
all businesses, people, transactions, prices and costs are fictional. Findings
from it demonstrate the analytics engine and must never be presented as real
agricultural observations.

Seven related tables, 15 seasons (2011-12 to 2025-26).

### `seasons.csv` — 15 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `season_id` | text | identifier | Primary key, e.g. `S2011`. |
| `season` | text | category | Label such as `2011-12`. |
| `start_year` | integer | measure | Calendar year the season starts. |
| `pandemic_scenario` | boolean | boolean | Synthetic scenario flag, not a measured event. |
| `market_pressure_scenario` | boolean | boolean | Synthetic scenario flag. |
| `scenario_note` | text | text | Description of the synthetic scenario. |

### `varieties.csv` — 5 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `variety_id` | text | identifier | Primary key, e.g. `V01`. |
| `variety` | text | crop | Variety name (Alphonso, Banganapalli, Kesar, Totapuri, Dasheri). |
| `acre_share` | float | measure | Share of orchard area assigned to the variety. |
| `base_price_per_kg` | float | price | Synthetic base selling price. |

### `orchard_blocks.csv` — 5 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `block_id` | text | identifier | Primary key, e.g. `B01`. |
| `block_name` | text | segment | Display name (North Block, …). |
| `acres` | float | area | Block size in acres. |

### `buyers.csv` — 8 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `buyer_id` | text | customer | Primary key, e.g. `C001`. |
| `buyer_name` | text | customer | Fictional trading name. |
| `buyer_type` | text | segment | Distributor, wholesaler, etc. |
| `market` | text | segment | City or market area. |

### `harvest.csv` — 375 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `harvest_id` | text | identifier | Primary key for a season × block × variety record. |
| `season_id` | text | category | Foreign key → `seasons.season_id`. |
| `block_id` | text | category | Foreign key → `orchard_blocks.block_id`. |
| `variety_id` | text | crop | Foreign key → `varieties.variety_id`. |
| `acres_allocated` | float | area | Acres devoted to this variety in this block this season. |
| `harvested_kg` | float | quantity | Gross harvested mass. |
| `rejected_kg` | float | quantity | Mass rejected at grading. |
| `saleable_kg` | float | quantity | `harvested_kg − rejected_kg` in the source data. |

### `sales.csv` — 592 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `invoice_line_id` | text | identifier | Invoice line key. |
| `invoice_date` | date | date | Sale date. |
| `season_id` | text | category | Foreign key → `seasons.season_id`. |
| `buyer_id` | text | customer | Foreign key → `buyers.buyer_id`. |
| `variety_id` | text | crop | Foreign key → `varieties.variety_id`. |
| `quantity_kg` | integer | quantity | Mass sold on the line. |
| `price_per_kg` | float | price | Realised price before discount. |
| `discount_amount` | float | measure | Currency discount applied. |
| `revenue` | float | money | Net revenue for the line. |
| `amount_collected` | float | money | Cash collected to date. |
| `payment_status` | text | category | Paid / Partly paid / Unpaid. |

### `expenses.csv` — 75 rows

| Column | Type | Role | Description |
| --- | --- | --- | --- |
| `expense_id` | text | identifier | Expense key. |
| `season_id` | text | category | Foreign key → `seasons.season_id`. |
| `expense_date` | date | date | Posting date. |
| `category` | text | segment | Harvest labour, packing, transport, etc. |
| `amount` | float | cost | Synthetic cost amount. |
| `assumption_note` | text | text | States that the cost is modelled. |

## Detected relationships in the demo dataset

The ingestion engine proposes these keys (shown to the user, never applied
implicitly):

* `harvest.season_id` → `seasons.season_id`
* `harvest.block_id` → `orchard_blocks.block_id`
* `harvest.variety_id` → `varieties.variety_id`
* `sales.season_id` → `seasons.season_id`
* `sales.buyer_id` → `buyers.buyer_id`
* `sales.variety_id` → `varieties.variety_id`
* `expenses.season_id` → `seasons.season_id`

## Semantic role vocabulary

Roles are what the analytical modules use to find fields.

| Role | Meaning | Example triggers |
| --- | --- | --- |
| `identifier` | Primary or unique key | `*_id`, `code`, near-unique values |
| `date` | Date or timestamp | datetime dtype, date-like names, parseable values |
| `boolean` | Two-state flag | boolean dtype, yes/no/true/false |
| `measure` | Generic numeric | numeric with no stronger match |
| `money` | Monetary amount | revenue, amount, turnover, sales_value |
| `price` | Unit price | price, rate, tariff |
| `cost` | Cost or expense | cost, expense, spend, overhead |
| `margin` | Profit or margin | margin, profit, contribution |
| `quantity` | Mass, volume or unit count | qty, quantity, kg, units, volume |
| `area` | Land area | acre, hectare, sqm, field_size |
| `yield` | Productivity per area | yield, productivity, per_acre |
| `grade` | Quality grade or rejection | grade, quality, reject, waste |
| `crop` | Crop, variety or product | crop, variety, product, cultivar |
| `customer` | Customer or buyer | customer, buyer, client, account |
| `segment` | Grouping attribute | segment, channel, region, market |
| `category` | Low-cardinality text | ≤ 30 distinct values |
| `text` | Free text | high-cardinality text |
| `number` | Numeric fallback | — |

Users can override any role from **Data & cleaning → Column meanings**; the
override is stored in `column_mappings` and takes precedence for every later
analysis.

## Bringing your own data

There is no required schema. The platform infers types and roles, then enables
only the modules the data supports:

* **Commercial analytics** needs revenue, or price + quantity.
* **Agricultural analytics** needs a production quantity plus at least one of
  area, crop/variety, block/field, tree count or season.
* **Modelling** needs ≥ 30 usable rows, a varying target and at least one
  feature.
* **Forecasting** needs a date column and ≥ 10 aggregated periods.
