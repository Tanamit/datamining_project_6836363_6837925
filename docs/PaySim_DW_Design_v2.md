# PaySim Fraud Detection Warehouse: Logical & Dimensional Design

ITCS544 Term Project, Progress Report, Logical & Physical Modeling (revision 2, aligned with the warehouse as built)

Revision note: this version keeps the structure and the best parts of draft 1 (four-step design, additivity, feature-table idea, label-leakage rule) and corrects it to match the warehouse that is running and verified in PostgreSQL 16 (6,362,620 fact rows, 9 of 9 data-quality checks pass). The main changes are listed in section 7.

## 1. Layers

Raw sources (PaySim CSV, two channel-log CSV exports, branch master JSON, holiday calendar CSV) → Staging (`paysim_raw`, `stg_*` tables) → Warehouse (star schema, section 3) → Mining layer.

The pipeline is ELT: files are loaded unchanged into staging inside PostgreSQL, then SQL scripts clean, integrate and load the star schema (`sql/07_staging_sources.sql`, `sql/08_etl.sql`). Staging tables are 1:1 copies of the files and are not drawn in the star schema. The project brief asks for "Staging → Enterprise DW / Data Marts", and this design follows that: staging, then one dimensional warehouse. A separate normalized layer (NDS) was considered and not built, because with a single fact table it would only repeat the staging tables.

Derived columns (`emptied`, deltas, `hour_of_day`, `day_no`, `dest_role`, `balance_consistent`, `dest_both_zero`) are computed once, in `08_etl.sql`, so each definition lives in one place.

---

## 2. ERD: source and staging model (how the sources link)

The brief requires data from several linked sources. PaySim has no channel, branch or calendar, so three extra sources were generated (seed 42, `scripts/generate_sources.py`). The generator never reads `isFraud`, so channel and branch carry no planted fraud signal.

```mermaid
erDiagram
    PAYSIM_RAW ||--o{ CHANNEL_LOG_A : "txn_id"
    PAYSIM_RAW ||--o{ CHANNEL_LOG_B : "txn_id"
    BRANCH_MASTER |o--o{ CHANNEL_LOG_A : "branch_id"
    BRANCH_MASTER |o--o{ CHANNEL_LOG_B : "branch_code = branch_id"
    HOLIDAY_CALENDAR ||--o{ PAYSIM_RAW : "date (derived from step)"

    PAYSIM_RAW {
        bigint txn_id PK "row number in the CSV"
        int step "hour 1 to 743"
        text type
        numeric amount
        text nameorig
        numeric oldbalanceorg
        numeric newbalanceorig
        text namedest
        numeric oldbalancedest
        numeric newbalancedest
        smallint isfraud
        smallint isflaggedfraud
    }
    CHANNEL_LOG_A {
        bigint txn_id "may repeat (duplicates)"
        text channel "NULL or lowercase in places"
        int branch_id "some ids not in master"
    }
    CHANNEL_LOG_B {
        bigint txn_id "may repeat (duplicates)"
        text txn_channel "same data, renamed column"
        int branch_code "same data, renamed column"
    }
    BRANCH_MASTER {
        int branch_id "one row per branch version"
        text branch_name
        text region "some in lowercase"
        text tier
        date effective_date
    }
    HOLIDAY_CALENDAR {
        date date PK
        text holiday_name
        boolean is_holiday
        boolean is_weekend
        boolean is_payday "own rule, not real data"
    }
```

### Sources

| Source | File | Grain | Planted problems (known, used to score the ETL) |
| --- | --- | --- | --- |
| PaySim | `PS_..._log.csv` | One row per transaction | None injected. Real simulator quirks only (for example, 51.2% of PAYMENT rows and 88.5% of CASH_OUT rows have an origin balance that does not match amount). |
| Channel log, export A and B | `channel_log_2025_12_a/b.csv` | One row per transaction, split over two files | Second file uses different column names (schema drift). 127,252 exact duplicate rows. 190,878 NULL channels. 318,131 lowercase channels. 63,626 branch ids that do not exist in the master. |
| Branch master | `branch_master.json` | One row per branch version | 500 branches, 100 of them have two versions (region change on a given date), 12 rows with the region spelled in lowercase. 600 rows in total. |
| Holiday calendar | `holiday_calendar.csv` | One row per day (31 days) | Thai public holidays from the `holidays` package. `is_payday` is our own rule (day 25 and month end). |

The links are: `txn_id` joins PaySim to the channel log, `branch_id` joins the channel log to the branch master, and the date derived from `step` joins to the calendar.

Assumption to state in the report: PaySim has no dates, so step 1 is mapped to 2025-12-01 00:00 and `timestamp = start + (step - 1) hours`.

---

## 3. Dimensional model: warehouse

### 3.1 Four-step design

1. **Business process:** mobile money transactions.
2. **Grain:** one row in `fact_transaction` is one PaySim transaction record.
3. **Dimensions:** time, transaction type, channel, branch (with history). Origin and destination accounts stay as columns on the fact (`nameorig`, `namedest`), see section 3.5.
4. **Facts:** amount, origin and destination balances, balance deltas, fraud flags, and a few derived indicators.

### 3.2 Star schema

```mermaid
erDiagram
    DIM_TIME ||--o{ FACT_TRANSACTION : "time_key"
    DIM_TYPE ||--o{ FACT_TRANSACTION : "type_key"
    DIM_CHANNEL ||--o{ FACT_TRANSACTION : "channel_key"
    DIM_BRANCH ||--o{ FACT_TRANSACTION : "branch_key"

    DIM_TIME {
        int time_key PK "equals step"
        int step
        timestamp ts
        date date
        int day_no
        int hour_of_day
        text period_of_day "night, morning, afternoon, evening"
        date week_start
        boolean is_holiday
        text holiday_name
        boolean is_weekend
        boolean is_payday
    }
    DIM_TYPE {
        int type_key PK
        text type_name UK
    }
    DIM_CHANNEL {
        int channel_key PK
        text channel_name UK "APP, ATM, AGENT, WEB, UNKNOWN"
    }
    DIM_BRANCH {
        int branch_key PK "surrogate, one per version"
        int branch_id "business key"
        text branch_name
        text region
        text tier
        date valid_from
        date valid_to
        boolean is_current
    }
    FACT_TRANSACTION {
        bigint txn_id PK "degenerate dimension"
        int time_key FK
        int type_key FK
        int channel_key FK
        int branch_key FK
        text nameorig
        text namedest
        text dest_role "MERCHANT or CUSTOMER"
        numeric amount
        numeric oldbalanceorg
        numeric newbalanceorig
        numeric oldbalancedest
        numeric newbalancedest
        numeric orig_delta
        numeric dest_delta
        boolean emptied
        boolean dest_both_zero
        boolean balance_consistent
        smallint is_flagged_fraud
        smallint is_fraud
    }
```

The schema is a pure star: every dimension is flat and joins to the fact by one key. `dim_branch` is a Type 2 dimension, so one business branch can have several rows.

### 3.3 Bus matrix

The warehouse has one business process, so the matrix has one row. The columns are the conformed dimensions; the second table lists the levels each dimension offers for roll-up and drill-down.

| Business process | Grain | dim_time | dim_type | dim_channel | dim_branch |
| --- | --- | --- | --- | --- | --- |
| Mobile money transaction | One row per PaySim transaction record | X | X | X | X (Type 2) |

| Dimension | Hierarchy (coarse → fine) |
| --- | --- |
| dim_time | week (`week_start`) → day (`date`, `day_no`) → period of day → hour (`step`); `is_holiday`, `is_weekend`, `is_payday` are attributes of the day |
| dim_branch | region → tier → branch |
| dim_type | flat (5 members) |
| dim_channel | flat (4 channels plus UNKNOWN) |

### 3.4 Slowly changing dimension: `dim_branch` (Type 2)

When a branch changes region, the old row is closed and a new row is opened, so history is kept.

- `branch_key` is the surrogate key, new for every version. `branch_id` is the business key.
- `valid_from` is the `effective_date` from the master. `valid_to` is the day before the next version starts, or 9999-12-31 for the current version. `is_current` marks the last version.
- The fact load picks the version valid on the transaction date: `t.date BETWEEN b.valid_from AND b.valid_to`. A transaction therefore reports the region the branch had at that time.
- Row `branch_key = 0` is the UNKNOWN member. Transactions whose `branch_id` is not in the master (63,626) point to it instead of being dropped.
- Example (branch 3): Northeast from 2025-12-01 to 2025-12-15, South from 2025-12-16, each version holds the transactions of its own period.
- Why branch and not account: in PaySim almost every account appears in one transaction only, so an account dimension would have one version for nearly every member and no history to track. Branch changes are real in the generated source (100 of 500 branches changed region).

### 3.5 Why there is no account dimension

Draft 1 proposed `dim_account` as Type 2 on a `risk_status` derived from `isFlaggedFraud` and `isFraud`. It was not built, for three reasons:

1. **No history to keep.** About 9 thousand origin accounts out of 6.35 million appear more than once. Almost every account would have one version.
2. **Size and cost.** A distinct union of origin and destination accounts is about 9 million rows, larger than anything else in the schema, and the fact would join to it twice with a time-range condition.
3. **Label leakage inside the dimension.** The version `CONFIRMED_FRAUD` is created at the `txn_ts` of the fraudulent transaction, and the lookup rule `effective_timestamp <= txn_ts` then links that same transaction to its own `CONFIRMED_FRAUD` version. Any report by `risk_status` would repeat `is_fraud`. A model feature built from it would be the answer itself.

Account identifiers remain on the fact as `nameorig` and `namedest`, with `dest_role` (from the `C` or `M` prefix). Account-level questions are answered with `GROUP BY nameorig` on the fact. `risk_status` is never a model feature.

---

## 4. Fact and dimension descriptions (source to target)

Source column names follow the Kaggle file, in lowercase as loaded into PostgreSQL.

### 4.1 dim_time (743 rows, one per simulated hour)

| Target column | Type | Source | Rule |
| --- | --- | --- | --- |
| time_key | int, PK | `step` | Equals `step`. |
| step | int | `step` | 1 to 743. |
| ts | timestamp | `step` | `2025-12-01 00:00 + (step - 1) hours`. |
| date | date | `ts` | Date part of `ts`. |
| day_no | int | `step` | `(step - 1) / 24 + 1` (integer division). |
| hour_of_day | int | `step` | `(step - 1) % 24`. |
| period_of_day | text | `hour_of_day` | night 0-5, morning 6-11, afternoon 12-17, evening 18-23. |
| week_start | date | `ts` | Monday of the week. |
| is_holiday, holiday_name | boolean, text | holiday calendar | Join on `date`; false when the date is not in the calendar. |
| is_weekend | boolean | holiday calendar | Saturday or Sunday. |
| is_payday | boolean | holiday calendar | Own rule (day 25 and month end), not real data. |

743 steps cover 30 days and 23 hours, so day 31 is partial.

### 4.2 dim_type (5 rows)

| Target column | Type | Source | Rule |
| --- | --- | --- | --- |
| type_key | int, PK | generated | Surrogate key. |
| type_name | text, unique | `type` | CASH_IN, CASH_OUT, DEBIT, PAYMENT, TRANSFER. |

Profiling found fraud only in TRANSFER and CASH_OUT. A column `is_fraud_eligible` for this (idea from draft 1) is planned as a small addition, see section 6.

### 4.3 dim_channel (5 rows)

| Target column | Type | Source | Rule |
| --- | --- | --- | --- |
| channel_key | int, PK | generated | Surrogate key. |
| channel_name | text, unique | channel log | `UPPER(TRIM(...))`; NULL or empty becomes UNKNOWN. Members: AGENT, APP, ATM, UNKNOWN, WEB. |

### 4.4 dim_branch (601 rows, Type 2)

| Target column | Type | Source | Rule |
| --- | --- | --- | --- |
| branch_key | int, PK | generated | Surrogate key, one per version. 0 = UNKNOWN. |
| branch_id | int | branch master | Business key. -1 on the UNKNOWN row. |
| branch_name | text | branch master | Copy. |
| region | text | branch master | `INITCAP(TRIM(...))`, fixes lowercase spellings. |
| tier | text | branch master | A, B or C. |
| valid_from, valid_to | date | branch master | See section 3.4. |
| is_current | boolean | derived | True for the latest version. |

### 4.5 fact_transaction (6,362,620 rows)

| Target column | Type | Source | Rule | Additivity |
| --- | --- | --- | --- | --- |
| txn_id | bigint, PK | `paysim_raw.txn_id` | Row number in the CSV. Degenerate dimension and join key to the channel log. | n/a |
| time_key | int, FK | `step` | Lookup in `dim_time`. | n/a |
| type_key | int, FK | `type` | Lookup in `dim_type`. | n/a |
| channel_key | int, FK | channel log | Lookup by `txn_id`, then `dim_channel`; UNKNOWN when missing. | n/a |
| branch_key | int, FK | channel log + branch master | Version valid on the transaction date; 0 when the branch is not in the master. | n/a |
| nameorig, namedest | text | `nameorig`, `namedest` | Copy (account identifiers). | n/a |
| dest_role | text | `namedest` | `M` prefix = MERCHANT, otherwise CUSTOMER. | n/a |
| amount | numeric(14,2) | `amount` | Copy. | Additive |
| oldbalanceorg, newbalanceorig | numeric(14,2) | same names | Copy. | Non-additive (balance snapshot) |
| oldbalancedest, newbalancedest | numeric(14,2) | same names | Copy. Merchant destinations are 0 in the source and stay 0; use `dest_role` to separate them. | Non-additive |
| orig_delta | numeric | derived | `newbalanceorig - oldbalanceorg` (negative = money left the account). | Additive |
| dest_delta | numeric | derived | `newbalancedest - oldbalancedest`. | Additive |
| emptied | boolean | derived | `oldbalanceorg > 0 AND newbalanceorig = 0` (RQ2). | Count |
| dest_both_zero | boolean | derived | `oldbalancedest = 0 AND newbalancedest = 0`. | Count |
| balance_consistent | boolean | derived | Origin side only: `ABS(oldbalanceorg - amount - newbalanceorig) <= 0.01`; for CASH_IN the amount is added instead. | Count |
| is_flagged_fraud | smallint | `isflaggedfraud` | Copy (platform rule flag). | Count |
| is_fraud | smallint | `isfraud` | Copy (ground truth). | Count |

Indexes and constraints as built: primary key on `txn_id`, four foreign keys to the dimensions, index `(branch_id, valid_from, valid_to)` on `dim_branch`. Further indexes and partitioning belong to the benchmarking step.

### 4.6 Delta sign

The warehouse uses new minus old (a negative origin delta means money left). Draft 1 and the proposal use old minus new. Only one convention exists in the code; the report states which one it uses, and the two differ only by sign.

---

## 5. How the design supports the next deliverables

- **ETL and quality metrics:** the generator writes `dq_ground_truth.json` (what was injected). `sql/09_dq_scorecard.sql` compares what the ETL found before cleaning, what was injected, and what remains after cleaning. All 9 checks pass (duplicates, NULL channels, lowercase channels, orphan branches, lowercase regions, branches with two versions, one current version per branch, no overlapping versions, every PaySim row has a channel-log row). Quality metrics for the report come from this table.
- **OLAP benchmarking:** the fact joins to four dimensions, which gives realistic multi-join queries. `time_key` (equal to `step`) is the natural range-partition key. Foreign keys and a partial index on fraud rows are the index candidates. Window functions run over hours and weeks. Each query is tied to a user use case (fraud analyst, compliance officer, risk manager).
- **Mining pipeline:** `is_fraud` is the label. `emptied`, `dest_both_zero`, `balance_consistent`, type, hour and day are the first features. `is_flagged_fraud` is the platform baseline (it caught 16 of 8,213 frauds, so it is a weak baseline). Channel and branch are generated independently of the label and are expected to carry no signal. Anything derived from `isFraud` (including a `risk_status`) is excluded to avoid label leakage. Report limitation: PaySim fraud has a simulator signature (for example TRANSFER with both destination balances zero is 97.46% fraud), so high scores partly reflect the simulator.

---

## 6. Open items

Resolved from draft 1:

| Draft 1 open item | Answer |
| --- | --- |
| Channel and branch values, parent level, per transaction or per account | Channels APP, ATM, AGENT, WEB plus UNKNOWN. Branch has region and tier. Assigned per transaction. Every PaySim row has a channel-log row; UNKNOWN is used only for NULL channels and unmatched branches. |
| `balance_consistent` formula | Origin side only, tolerance 0.01. |
| RQ2 wording | `oldbalanceorg > 0 AND newbalanceorig = 0`, matches the code. |
| Delta sign | New minus old in the code, see section 4.6. |

Still open:

1. **Bus matrix:** confirm the lecture's format with a classmate or the instructor (one process, one row in this design).
2. **`is_fraud_eligible` on `dim_type`:** planned two-line addition to `08_etl.sql` (1 for TRANSFER and CASH_OUT). Not built yet.
3. **Physical design:** indexes, range partitioning on `time_key`, and benchmark of the five OLAP queries before and after.
4. **Row-level DQ log:** draft 1 proposed `ETL_BATCH` and `DQ_ISSUE_LOG`. The current scorecard works at metric level. A row-level log (about 700 thousand issue rows) is optional; decide only if time remains.

---

## 7. Changes from draft 1

| Area | Draft 1 | This version | Reason |
| --- | --- | --- | --- |
| Layers | Staging, NDS, DDS | Staging, star warehouse | Matches the brief and the build. |
| Sources | PaySim plus one generated file | Four sources, two with planted problems | Matches `generate_sources.py` and `07_staging_sources.sql`. |
| Account | `dim_account`, Type 2 on `risk_status` | Account ids on the fact, no account dimension | No history, 9M rows, label leakage (section 3.5). |
| SCD Type 2 | Account | Branch (`valid_from`, `valid_to`, `is_current`) | Real changes exist in the branch source. |
| `dim_branch` | Type 1, no region | Type 2 with region and tier | Gives a roll-up hierarchy and a demonstrable SCD2. |
| Channel and branch for PaySim rows | UNKNOWN for all | Real value per transaction; UNKNOWN only for NULL or orphan | The generated sources cover every `txn_id`. |
| Names | `transaction_key`, `source_row_id`, `time_bucket`, `balance_delta_*` | `txn_id`, `period_of_day`, `orig_delta`, `dest_delta` | One name per concept, as in the code. |
| Merchant balances | NULL | 0 plus `dest_role` | Source value kept; merchants can still be separated. |
| Derived flags | Feature table only | In the fact | Already built and tested; cheaper to query. |
| DQ tooling | `ETL_BATCH`, `DQ_ISSUE_LOG` | Scorecard against ground truth | Metric-level proof, row-level log optional (section 6). |

Kept from draft 1: the four-step design, additivity column, the rule that risk or fraud-derived attributes are never model features, `time_key`-based partitioning plan, and the open-item list format.
