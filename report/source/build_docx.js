const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, Footer,
  AlignmentType, HeadingLevel, WidthType, BorderStyle, ShadingType, PageNumber,
  SectionType, VerticalAlign,
} = require("docx");

// ---------------------------------------------------------------- constants
const FONT = "Times New Roman";
const MONO = "Courier New";
const COLW = 5040;            // one column, DXA (3.5 in)
const FULLW = 10440;          // full text width, DXA (7.25 in)
const PX_PER_IN = 96;

// labels in order of appearance
const TABS = ["src", "bus", "hier", "fact", "dim", "dq", "run", "q", "bench", "ans", "eda", "rq", "mine", "abl"];
const ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV"];
const FIGS = ["arch", "star", "bench", "pr"];
function ref(s) {
  return s.replace(/\{(tab|fig):(\w+)\}/g, (m, k, n) => {
    if (k === "tab") return "Table " + ROMAN[TABS.indexOf(n)];
    return "Fig. " + (FIGS.indexOf(n) + 1);
  });
}

// ---------------------------------------------------------------- inline markup
// **bold**  *italic*  `code`  ^sup^  ==highlight==
function runs(text, base = {}) {
  text = ref(text);
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*|\^[^^]+\^|==[^=]+==)/g;
  let last = 0, m;
  const push = (t, extra = {}) => { if (t) out.push(new TextRun({ text: t, font: FONT, size: 20, ...base, ...extra })); };
  while ((m = re.exec(text)) !== null) {
    push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) push(tok.slice(2, -2), { bold: true });
    else if (tok.startsWith("`")) push(tok.slice(1, -1), { font: MONO, size: (base.size || 20) - 2 });
    else if (tok.startsWith("==")) push(tok.slice(2, -2), { shading: { type: ShadingType.CLEAR, fill: "FFFF00", color: "auto" } });
    else if (tok.startsWith("^")) push(tok.slice(1, -1), { superScript: true });
    else push(tok.slice(1, -1), { italics: true });
    last = m.index + tok.length;
  }
  push(text.slice(last));
  return out;
}

// ---------------------------------------------------------------- block builders
const body = (text, opts = {}) => new Paragraph({
  alignment: AlignmentType.JUSTIFIED,
  indent: opts.noIndent ? undefined : { firstLine: 200 },
  spacing: { after: 40, line: 240 },
  keepNext: opts.keepNext,
  children: runs(text),
});
const h1 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_1, keepNext: true, children: [new TextRun({ text, font: FONT, size: 18, smallCaps: true })] });
const h2 = (text) => new Paragraph({ heading: HeadingLevel.HEADING_2, keepNext: true, children: runs(text, { italics: true, size: 18 }) });

function codeBlock(lines) {
  const B = { style: BorderStyle.SINGLE, size: 4, color: "999999", space: 3 };
  return [
    new Paragraph({
      spacing: { before: 20, after: 0, line: 220 },
      keepLines: true,
      shading: { type: ShadingType.CLEAR, fill: "F2F2F2", color: "auto" },
      border: { top: B, bottom: B, left: B, right: B },
      children: lines.map((l, i) => new TextRun({ text: l, font: MONO, size: 15, break: i === 0 ? undefined : 1 })),
    }),
    new Paragraph({ spacing: { after: 60 }, children: [] }),
  ];
}

function caption(kind, key, title, full = false) {
  if (kind === "tab") {
    const n = ROMAN[TABS.indexOf(key)];
    return [
      new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 80, after: 0 },
        children: [new TextRun({ text: "TABLE " + n, font: FONT, size: 16, smallCaps: false })] }),
      new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { after: 60 },
        children: [new TextRun({ text: title.replace(/`/g, "").toUpperCase(), font: FONT, size: 15 })] }),
    ];
  }
  const n = FIGS.indexOf(key) + 1;
  return [new Paragraph({ alignment: full ? AlignmentType.CENTER : AlignmentType.JUSTIFIED, spacing: { before: 40, after: 100 },
    children: [new TextRun({ text: `Fig. ${n}. `, font: FONT, size: 16 }), ...runs(title, { size: 16 })] })];
}

const NONE = { style: BorderStyle.NONE, size: 0, color: "FFFFFF" };
const RULE = { style: BorderStyle.SINGLE, size: 6, color: "000000" };
const THIN = { style: BorderStyle.SINGLE, size: 4, color: "000000" };

// header: array of strings; rows: array of arrays of strings; widths sums to table width
function table(key, title, widths, header, rows, opts = {}) {
  const total = widths.reduce((a, b) => a + b, 0);
  const align = opts.align || widths.map(() => AlignmentType.LEFT);
  const sz = opts.size || 16;
  const cell = (txt, i, rowIdx, isHead, isLast) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA },
    verticalAlign: VerticalAlign.TOP,
    margins: { top: 20, bottom: 20, left: 50, right: 50 },
    borders: {
      top: isHead ? RULE : NONE,
      bottom: isHead ? THIN : (isLast ? RULE : NONE),
      left: NONE, right: NONE,
    },
    children: [new Paragraph({ alignment: align[i], spacing: { after: 0, line: 220 }, children: runs(txt, { size: sz }) })],
  });
  const trs = [new TableRow({ tableHeader: true, cantSplit: true, children: header.map((h, i) => cell(h, i, -1, true, false)) })];
  rows.forEach((r, ri) => trs.push(new TableRow({ cantSplit: true, children: r.map((t, i) => cell(t, i, ri, false, ri === rows.length - 1)) })));
  const out = [...caption("tab", key, title),
    new Table({ width: { size: total, type: WidthType.DXA }, columnWidths: widths, rows: trs })];
  if (opts.notes) out.push(new Paragraph({ spacing: { before: 30, after: 0 }, children: runs(opts.notes, { size: 14 }) }));
  out.push(new Paragraph({ spacing: { after: 80 }, children: [] }));
  return out;
}

function figure(key, file, widthIn, title, full = false) {
  const buf = fs.readFileSync(file);
  const w = buf.readUInt32BE(16), h = buf.readUInt32BE(20);
  const wpx = Math.round(widthIn * PX_PER_IN), hpx = Math.round(wpx * h / w);
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 60, after: 20 },
      children: [new ImageRun({ type: "png", data: buf, transformation: { width: wpx, height: hpx },
        altText: { title: `Fig. ${FIGS.indexOf(key) + 1}`, description: title, name: key } })] }),
    ...caption("fig", key, title, full),
  ];
}

// ---------------------------------------------------------------- content
// items: {k:'h1'|'h2'|'p'|'p0'|'raw'|'full'} ; 'full' = full-width block (own one-column section)
const C = [];
const add = (...x) => C.push(...x);
const P = (t) => add({ k: "raw", v: [body(t)] });
const P0 = (t) => add({ k: "raw", v: [body(t, { noIndent: true })] });
const H1 = (t) => add({ k: "raw", v: [h1(t)] });
const H2 = (t) => add({ k: "raw", v: [h2(t)] });
const RAW = (arr) => add({ k: "raw", v: arr });

// ---- I
H1("I.  Introduction");
P("Mobile-money fraud is rare and costly: in PaySim [1] only 0.129% of transactions are fraud, so a system that never raises an alarm is 99.87% accurate and useless. This project builds the data warehouse that fraud analysts, compliance officers and risk managers would query, and the mining pipeline that scores transactions. This report covers the 25% progress milestone: (II) logical and physical modeling, (III) ETL and data quality, (IV) a benchmark of five OLAP queries with indexing and partitioning, and (V) the preliminary mining pipeline with baselines and an ablation study. {fig:arch} gives the overview.");
P("Every number in this report is produced by a script in the project repository (`sql/` for the warehouse, `scripts/` for benchmark and mining), run against the full data set in PostgreSQL 16 inside Docker. Section VI lists what remains.");

// ---- II
H1("II.  Data Sources and Dimensional Model");
H2("A.  Sources and how they link");
P("PaySim has one table, with no channel, branch or dates. The project brief asks for several linked sources, so we generated three more with a fixed seed (42). The generator never reads the fraud label, so channel and branch carry no planted fraud signal. {tab:src} lists the sources. They link by `txn_id` (PaySim row number to the channel log), `branch_id` (channel log to branch master) and calendar date (derived from `step`). Assumption: PaySim `step` is one hour, and step 1 is mapped to 2025-12-01 00:00, so 743 steps cover 30 days and 23 hours.");
RAW(table("src", "Sources and the problems injected into them", [1000, 4040], ["Source", "Content and injected problems"], [
  ["PaySim", "6,362,620 rows, one per transaction. Nothing injected."],
  ["Channel log (two exports)", "One row per transaction, split over two files; the second file renames two columns (schema drift). 127,252 exact duplicate rows, 190,878 NULL channels, 318,131 lowercase channels, 63,626 branch ids missing from the master."],
  ["Branch master (JSON)", "500 branches, 600 rows: 100 branches have two versions (region change on a date); 12 regions spelled in lowercase."],
  ["Holiday calendar", "31 days: Thai public holidays, weekends, and our own payday rule (day 25 and month end)."],
]));
add({ k: "full", v: figure("arch", "fig/arch.png", 7.25, "Source ERD (top) and the four stages of the pipeline (bottom). Crow’s feet mark the “many” side. The channel log may repeat a `txn_id` (duplicates), which the ETL removes.", true) });

H2("B.  Four-step design");
P("Following the four-step method [2]: **business process:** mobile-money transactions. **Grain:** one fact row is one PaySim transaction record. **Dimensions:** time, transaction type, channel, branch. **Facts:** amount, balances, balance changes, fraud flags and three derived indicators. {fig:star} shows the star schema; every dimension is flat and joins to the fact by a single key.");
add({ k: "full", v: figure("star", "fig/star_schema.png", 6.8, "Star schema as built (PostgreSQL 16). Row counts are the loaded tables. `dim_branch` is Type 2, so one branch may have several rows.", true) });

H2("C.  Bus matrix and hierarchies");
P("The warehouse has one business process, so the bus matrix ({tab:bus}) has one row. All four dimensions are conformed: they are defined once and any later fact table would reuse them. {tab:hier} gives the roll-up and drill-down paths used by the OLAP queries.");
RAW(table("bus", "Bus matrix", [2000, 600, 600, 800, 1040], ["Business process", "time", "type", "channel", "branch"],
  [["Mobile-money transaction", "X", "X", "X", "X (Type 2)"]],
  { align: ["left", "center", "center", "center", "center"].map(a => a === "left" ? AlignmentType.LEFT : AlignmentType.CENTER) }));
RAW(table("hier", "Dimension hierarchies (coarse to fine)", [1000, 4040], ["Dimension", "Hierarchy"], [
  ["dim_time", "week → day → period of day (night, morning, afternoon, evening) → hour; holiday, weekend and payday are attributes of the day"],
  ["dim_branch", "region → tier → branch"],
  ["dim_type, dim_channel", "flat: 5 types (CASH_IN, CASH_OUT, DEBIT, PAYMENT, TRANSFER); 4 channels (APP, ATM, AGENT, WEB) plus UNKNOWN"],
]));

H2("D.  Fact table and additivity");
P("{tab:fact} describes the fact columns. Balances are snapshots, so summing them over time is meaningless; amounts and balance changes (new minus old, negative means money left the account) are additive; the flags are counted. The derived columns are computed once, in the ETL, so each definition lives in one place: `emptied` is `oldbalanceorg > 0 AND newbalanceorig = 0`; `dest_both_zero` is both destination balances equal to zero; `balance_consistent` checks the origin side, `|old - amount - new| <= 0.01`, and adds the amount for CASH_IN.");
RAW(table("fact", "Fact table `fact_transaction`: 6,362,620 rows", [2200, 900, 1940], ["Columns", "Type", "Additivity"], [
  ["txn_id (PK)", "bigint", "degenerate dimension"],
  ["time_key, type_key, channel_key, branch_key", "int (FK)", "dimension keys"],
  ["nameorig, namedest, dest_role", "text", "identifiers, MERCHANT or CUSTOMER"],
  ["amount", "numeric(14,2)", "additive"],
  ["old/new balance, origin and destination", "numeric(14,2)", "non-additive (snapshot)"],
  ["orig_delta, dest_delta", "numeric", "additive"],
  ["emptied, dest_both_zero, balance_consistent", "boolean", "counted"],
  ["is_flagged_fraud, is_fraud", "smallint", "counted"],
]));
P("{tab:dim} gives the loading rule of each dimension. `dim_time` is generated from the PaySim step range, not read from a file, so it has one row for every simulated hour.");
RAW(table("dim", "Dimension tables and loading rules", [1000, 4040], ["Dimension (rows)", "Key and rules"], [
  ["dim_time (743)", "`time_key` = `step`. `ts` = 2025-12-01 + (step − 1) hours; `hour_of_day` = (step − 1) mod 24; `period_of_day`: night 0–5, morning 6–11, afternoon 12–17, evening 18–23; `week_start` = Monday; holiday, weekend and payday flags come from the calendar (false when the date is missing)."],
  ["dim_type (5)", "Surrogate `type_key`; one row per distinct PaySim type."],
  ["dim_channel (5)", "Surrogate `channel_key`; `UPPER(TRIM(channel))`; NULL or empty becomes UNKNOWN. Members: AGENT, APP, ATM, UNKNOWN, WEB."],
  ["dim_branch (601)", "Surrogate `branch_key`, business key `branch_id`; region fixed with `INITCAP(TRIM(...))`; `valid_from`, `valid_to`, `is_current`; row 0 is UNKNOWN."],
]));

H2("E.  Slowly changing dimension: dim_branch");
P("When a branch changes region, the old row is closed and a new row is opened (Type 2), so history is kept. `branch_key` is a surrogate key, new for each version; `branch_id` is the business key. A version is valid from its `effective_date` until the day before the next version starts (9999-12-31 for the current one). The fact load picks the version valid on the transaction date, so a report by region shows the region the branch had at that time. Example: branch 3 is in the Northeast until 2025-12-15 and in the South from 2025-12-16, and each version holds the transactions of its own period. Row `branch_key = 0` is an UNKNOWN member for the 63,626 transactions whose branch is not in the master, so they are kept instead of dropped.");
P("The lookup that picks the right version is a range join in the fact load:");
RAW(codeBlock(["LEFT JOIN dim_branch b", "  ON  b.branch_id = c.branch_id", "  AND t.date BETWEEN b.valid_from AND b.valid_to"]));

H2("F.  Why there is no account dimension");
P("An earlier draft proposed a Type 2 `dim_account` on a risk status. We did not build it, for three reasons. (1) There is no history to keep: only about 9 thousand of 6.35 million origin accounts appear more than once. (2) Size: the union of origin and destination accounts is about 9 million rows, larger than anything else in the schema. (3) Label leakage: a risk status derived from the fraud label would be created at the time of the fraud and joined back to that same transaction, so any report or model feature built from it would repeat the answer. Account identifiers stay on the fact, and account questions use `GROUP BY nameorig`. The same rule applies everywhere: nothing derived from the label is used as a feature.");

H2("G.  Physical design as built");
P("All money columns are `numeric(14,2)`, which stores exact decimals, so sums over millions of rows do not drift as floating point would. The fact table has a primary key on `txn_id` and four foreign keys; `dim_branch` has an index on `(branch_id, valid_from, valid_to)`, which the ETL uses for the time-range join. The foreign keys are enforced by PostgreSQL, so a fact row cannot point to a missing dimension row; together with the row-count reconciliation this is our schema validation. Tuning indexes and partitions are added and measured in Section IV.");

// ---- III
H1("III.  ETL and Data Quality");
H2("A.  Pipeline");
P("The pipeline is ELT. Files are loaded unchanged into staging tables in PostgreSQL (`paysim_raw`, `stg_*`), with no constraints, so that the ETL can count problems instead of failing or silently dropping rows. One SQL script (`08_etl.sql`) then runs these steps: (1) load the generator’s ground-truth JSON; (2) clean the channel log: rename the drifted columns of the second export, union both exports (`UNION` removes exact duplicates), apply `UPPER(TRIM(...))`, turn NULL or empty channels into UNKNOWN, and add a primary key on `txn_id` as a guard that fails loudly if any duplicate survives; (3) build `dim_branch` (Type 2) with a `LEAD()` window over the effective dates, plus the UNKNOWN row; (4) build `dim_type` and `dim_channel`; (5) build `dim_time` with `generate_series`; (6) build the fact table by joining PaySim to the dimensions, with the derived columns; (7) reconcile: the script raises an error unless the fact table has exactly as many rows as `paysim_raw`. We set `work_mem` to 256 MB for this script; with the default 4 MB the 6.3-million-row joins spilled to disk and took minutes.");
H2("B.  Quality metrics before and after cleaning");
P("Because we know what was injected, quality is scored against the truth instead of by eye. For each problem, {tab:dq} shows the count found in staging before cleaning, the count the generator injected, and the count left in the warehouse after cleaning. The last column is the injected rate relative to the 6,362,620 transactions.");
RAW(table("dq", "Data-quality scorecard (all 9 checks pass)", [1900, 800, 800, 800, 740],
  ["Problem", "Before", "Injected", "After", "Rate"], [
  ["Exact duplicate rows", "127,252", "127,252", "0", "2.0%"],
  ["NULL channel", "190,878", "190,878", "0^a^", "3.0%"],
  ["Lowercase channel", "318,131", "318,131", "0", "5.0%"],
  ["Branch id not in master", "63,626", "63,626", "0^b^", "1.0%"],
  ["Lowercase region", "12", "12", "0", "–"],
  ["Branches with 2 versions", "100", "100", "100^c^", "–"],
  ["One current version per branch", "–", "500", "500", "–"],
  ["Overlapping versions", "–", "0", "0", "–"],
  ["PaySim rows without channel row", "0", "0", "0", "–"],
], { align: [AlignmentType.LEFT, AlignmentType.RIGHT, AlignmentType.RIGHT, AlignmentType.RIGHT, AlignmentType.RIGHT],
     notes: "^a^Mapped to channel UNKNOWN (190,878 fact rows). ^b^Mapped to the UNKNOWN branch, kept. ^c^Kept on purpose: this is the history that Type 2 stores." }));
P("Every problem was detected exactly (found equals injected), and after cleaning no duplicate, NULL or lowercase value remains, every transaction has a branch and a channel, and the fact table holds all 6,362,620 PaySim rows with all 8,213 fraud labels. Completeness of the channel column goes from 97.0% non-NULL to 100%; 3.0% of fact rows are UNKNOWN, a true statement about missing data rather than a guess.");
P("One quality issue is in PaySim itself: the origin balance does not match the amount for 51.2% of PAYMENT and 88.5% of CASH_OUT rows. We do not delete these rows (that would remove most of CASH_OUT and TRANSFER). The `balance_consistent` flag records them, and the mining step decides what they are worth.");
H2("C.  Execution order and reproducibility");
P("The whole warehouse is rebuilt by running scripts in a fixed order ({tab:run}). The ETL script drops and recreates every table it builds, so it can be re-run safely, and it stops with an error instead of finishing with wrong data (primary key on `txn_id`, row-count reconciliation). The generator is seeded, so the sources and the ground truth are identical on every machine.");
RAW(table("run", "Scripts in execution order (SQL in sql/, Python in scripts/)", [2400, 2640], ["Script", "Purpose"], [
  ["`generate_sources.py`", "write the three generated sources and `dq_ground_truth.json` (seed 42)"],
  ["`01_paysim_raw.sql`, `07_staging_sources.sql`", "load PaySim and the generated sources unchanged into staging"],
  ["`08_etl.sql`", "clean, integrate, build dimensions and fact, reconcile"],
  ["`09_dq_scorecard.sql`", "{tab:dq}"],
  ["`05_olap_queries.sql`", "the five OLAP queries"],
  ["`10_indexes.sql`, `11_partition.sql`", "designs B and C"],
  ["`benchmark.py`", "{tab:bench}"],
  ["`mining_01` to `03`", "export and split; baselines and models; ablation"],
]));

// ---- IV
H1("IV.  Physical Tuning and OLAP Benchmark");
H2("A.  Queries");
P("Five queries cover the three user roles. The roles are written from the viewpoints of a fraud analyst, a compliance officer and a risk manager; interviews with practitioners are still to be done, so we label these use cases proxy personas. {tab:q} lists them.");
RAW(table("q", "Benchmark queries", [400, 1200, 3440], ["", "Role", "Question and SQL technique"], [
  ["Q1", "Fraud analyst", "Fraud rate by type × channel × hour with all subtotals; `CUBE`, 3 joins, all rows"],
  ["Q2", "Fraud analyst", "Branches with at least 2 frauds among at least 5 transactions in any 6-hour window of the last 48 hours; window `SUM` with `RANGE`, Type 2 join"],
  ["Q3", "Compliance", "Top 10 branches per week by fraud amount, with the region total; `RANK`, `SUM OVER`, fraud rows only"],
  ["Q4", "Compliance", "Precision and recall of the platform flag by week and type, with cumulative caught and missed; `FILTER`, running window"],
  ["Q5", "Risk manager", "Fraud rate by period of day for TRANSFER and CASH_OUT, with lift over the type average"],
]));
H2("B.  Method");
P("We compare three designs. **A, baseline:** primary keys only, as the ETL leaves it. **B, indexes:** an index on `(time_key)` that also stores `branch_key` and `is_fraud`, and a partial index on `(time_key, branch_key)` that stores `amount` and contains only the fraud rows (8,213 of 6.36 million).");
RAW(codeBlock(["CREATE INDEX ix_fact_time ON fact_transaction", "  (time_key) INCLUDE (branch_key, is_fraud);", "CREATE INDEX ix_fact_fraud ON fact_transaction", "  (time_key, branch_key) INCLUDE (amount)", "  WHERE is_fraud = 1;"]));
P0("**C, partitions:** the fact table range-partitioned on `time_key` into five weekly partitions, with the same two indexes. For each query and design we run one warm-up and five timed runs of `EXPLAIN (ANALYZE, TIMING OFF, BUFFERS)` and report the median server-side execution time (the median ignores one unlucky run), with `work_mem` 256 MB and JIT off. The test machine is ==[CPU, RAM, disk of the test machine]==. PostgreSQL runs in Docker with 1 GB of shared memory.");
H2("C.  Results");
P("{tab:bench} and {fig:bench} show the medians. Q2 and Q3 gain from the indexes (19 and 35 times); Q1, Q4 and Q5 do not.");
RAW(table("bench", "Median execution time in ms (5 runs) and speed-up over baseline", [440, 900, 900, 1000, 900, 900],
  ["", "A base", "B index", "C partition", "B vs A", "C vs A"], [
  ["Q1", "5,960", "5,699", "5,864", "1.05×", "1.02×"],
  ["Q2", "156.7", "8.2", "8.3", "19.1×", "18.9×"],
  ["Q3", "255.6", "7.3", "8.0", "35.0×", "32.0×"],
  ["Q4", "757.6", "752.7", "813.9", "1.01×", "0.93×"],
  ["Q5", "439.8", "423.3", "534.3", "1.04×", "0.82×"],
], { align: [AlignmentType.LEFT, ...Array(5).fill(AlignmentType.RIGHT)] }));
RAW(figure("bench", "fig/benchmark.png", 3.45, "Median time per query under the three designs (log scale). Labels are given for Q2 and Q3, where the design matters; {tab:bench} has all values."));
P("The pattern follows how much of the table each query needs. Q2 looks at 48 of 743 hours and Q3 at the 0.13% of rows that are fraud, so the indexes let PostgreSQL skip almost everything: both run as index-only scans. Q1, Q4 and Q5 aggregate all or most of the 6.36 million rows, so there is nothing to skip, and their time is the cost of scanning and grouping. Q1 is the slowest because the `CUBE` builds eight grouping sets from every row. Weekly partitioning did not help any query: for Q2 the planner reads only one of the five partitions, but the index already made that cheap, and for the full-scan queries the five partitions add overhead (Q5 is 21% slower than baseline). We keep design B. For Q1, Q4 and Q5 the remaining lever is not an index but a pre-aggregated summary table, which we plan to test as design D.");
H2("D.  What the queries tell the users");
P("The queries are not only timed; each answers a question on the real data ({tab:ans}). Each answer is one a user could act on: Q4 shows the compliance officer that the platform rule is effectively inactive, and Q5 shows the risk manager that the risk is concentrated in a few quiet hours.");
RAW(table("ans", "Answers returned by the five queries (full data)", [400, 4640], ["", "Result"], [
  ["Q1", "897 groups. Overall 0.129%; TRANSFER 0.769%; CASH_OUT 0.184%."],
  ["Q2", "Branch 247 had 3 frauds among 8 transactions (37.5%) in the 6 hours ending at step 705."],
  ["Q3", "Week of 2025-12-01: Branch 212 (East) leads with 27.2 million in fraud amount over 8 transactions; East total 502.2 million."],
  ["Q4", "The flag caught 16 frauds, all TRANSFER: precision 100%, recall 0.39% of TRANSFER frauds, 0 of 4,116 CASH_OUT frauds."],
  ["Q5", "Night: 25.6% of TRANSFERs and 15.2% of CASH_OUTs are fraud (33 and 83 times the type average); other periods 0.1% to 0.7%."],
]));

// ---- V
H1("V.  Preliminary Mining Pipeline");
H2("A.  Data preparation and split");
P("One query joins the fact table to the type and time dimensions and exports one row per transaction. The label is `is_fraud`. The feature columns are type, hour of day, day number, destination role, amount, the four balances and the five derived columns of Section II (18 model inputs after one-hot coding of type). We do *not* export account names (identifiers), channel and branch keys (generated at random, so no signal by construction), or anything built from the label; a runtime check stops the code if a label column slips into the inputs. The platform’s `is_flagged_fraud` is kept only as a baseline to compare against. Rows are split 70/15/15 into train, validation and test, *stratified* so each part has the same fraud rate (seed 42): about 4.45 million, 0.95 million and 0.95 million rows, with 5,749, 1,232 and 1,232 frauds.");
H2("B.  Exploratory data analysis");
P("The data set is highly imbalanced: 8,213 frauds in 6,362,620 rows (0.129%), so “never alarm” scores 99.8709% accuracy and accuracy is not reported as a result. None of the 18 model inputs has a missing value. Fraud occurs only in TRANSFER and CASH_OUT ({tab:eda}), and a TRANSFER whose destination balances are both zero is fraud 97.46% of the time. The platform’s own flag caught 16 of the 8,213 frauds (0.19%): all in TRANSFER, none among the 4,116 CASH_OUT frauds (Q4).");
RAW(table("eda", "Fraud by transaction type (all rows)", [1400, 1300, 1100, 1240], ["Type", "Rows", "Frauds", "Fraud rate"], [
  ["CASH_IN", "1,399,284", "0", "0"],
  ["CASH_OUT", "2,237,500", "4,116", "0.184%"],
  ["DEBIT", "41,432", "0", "0"],
  ["PAYMENT", "2,151,495", "0", "0"],
  ["TRANSFER", "532,909", "4,097", "0.769%"],
], { align: [AlignmentType.LEFT, AlignmentType.RIGHT, AlignmentType.RIGHT, AlignmentType.RIGHT] }));
P("Time behaves differently for counts and for rates. In each type about 1,000 frauds fall in every six-hour period (TRANSFER: 1,026 at night, 1,034 in the afternoon) while transaction volume swings from 4,002 to 237,028. The fraud rate therefore peaks at night (25.6% of night TRANSFERs, 33 times the type average) only because legitimate traffic disappears. We read this as a property of the simulator, not as customer behaviour, and the hour-of-day feature carries little weight in XGBoost (gain 0.002). {tab:rq} relates these findings to the questions of our proposal.");
RAW(table("rq", "Preliminary answers to the proposal’s questions", [900, 2500, 1640], ["Question", "Evidence", "Reading"], [
  ["H1, RQ1 types", "TRANSFER 0.769% and CASH_OUT 0.184%; the other three types 0. TRANSFER is 4.2 times riskier per transaction.", "Supported"],
  ["H2, RQ2 emptied", "Rule R1 catches 97.7% of frauds but with 0.7% precision (176,705 false alarms). XGBoost without `emptied`: PR-AUC 0.9983 against 0.9978 with it.", "Common in fraud, not specific, and redundant for the model"],
  ["H3, RQ3 time", "Rate peaks at night; count per period is flat.", "Rate yes, count no; likely simulator effect"],
]));
H2("C.  Feature strategy");
P("Features are derived once in the warehouse (Section II-D) and read by the models, so training and querying agree. Trees use the raw columns. Logistic regression gets a signed log of the money columns, because amounts are heavily skewed, followed by standardization. Planned next: a temporal split, since random splitting is the easier test, and an explicit check that channel and branch add nothing, as expected from how they were generated.");
H2("D.  Baselines and models");
P("**Baselines:** the platform flag; rule R1 (TRANSFER or CASH_OUT with the sender account emptied); rule R2 (TRANSFER with both destination balances zero, from the exploration). **Models:** logistic regression with balanced class weights; XGBoost [3] (histogram trees, depth 6, learning rate 0.1, at most 300 trees, fraud rows weighted by the ratio of non-fraud to fraud, early stopping on validation PR-AUC). The decision threshold is chosen on the validation part (best F1) and then fixed; the test part is scored once. The main metric is PR-AUC (average precision), because on rare classes it is more informative than ROC [4]; we also report precision, recall and F1 at the chosen threshold, and the counts behind them.");
H2("E.  Results");
P("{tab:mine} and {fig:pr} show the test results (1,232 frauds). The platform flag has perfect precision but finds 2 of 1,232 frauds. R1 finds almost all frauds but 176,705 of its 177,908 alarms are false. R2 is precise but finds half. Logistic regression reaches 0.902. XGBoost reaches 0.998, with 6 frauds missed and no false alarm; the same model on the validation part scores 0.999, so the result is stable. XGBoost’s most used features are `type_CASH_IN` (a type that never contains fraud), `orig_delta`, `emptied`, `balance_consistent` and `newbalanceorig`.");
P("To check for overfitting we scored the same model on all three parts: PR-AUC is 0.9991 on train, 0.9991 on validation and 0.9978 on test, a train-to-test gap of 0.0013. A model with only two levels per tree and seven trees, which cannot memorize 4.45 million rows, still reaches 0.9959 on test, so the pattern is simple, not memorized.");
P("To check for label leakage we also shuffled the training and validation labels at random and retrained ten times: the test PR-AUC has a median of about 0.0013 (the fraud rate) and a maximum of 0.0205, against 0.9978 with the real labels, so the high score is earned from the input columns.");
RAW(table("mine", "Test results (1,232 frauds in the test part)", [1500, 700, 560, 640, 480, 660, 500],
  ["Model", "PR-AUC", "Prec.", "Recall", "TP", "FP", "FN"], [
  ["Platform flag", "0.003", "1.000", "0.002", "2", "0", "1,230"],
  ["Rule R1 (emptied)", "0.007", "0.007", "0.977", "1,203", "176,705", "29"],
  ["Rule R2 (dest. 0 and 0)", "0.475", "0.976", "0.486", "599", "15", "633"],
  ["Logistic regression", "0.902", "0.830", "0.991", "1,221", "250", "11"],
  ["XGBoost", "0.998", "1.000", "0.995", "1,226", "0", "6"],
], { align: [AlignmentType.LEFT, ...Array(6).fill(AlignmentType.RIGHT)], size: 15 }));
RAW(figure("pr", "fig/pr_curve.png", 3.45, "Precision-recall curves on the test part. The closer to the top right, the better. The three baselines are single points."));
H2("F.  Ablation: how much does the score depend on balance arithmetic?");
P("Feature importance shows what a model *uses*, not what it *needs*. To test need, we retrain the same XGBoost (same split, same settings, same threshold rule) without a group of columns and compare the test scores ({tab:abl}).");
RAW(table("abl", "Ablation: XGBoost without groups of columns (test part)", [2000, 700, 800, 800, 740],
  ["Columns removed", "Inputs", "PR-AUC", "Recall", "Missed"], [
  ["none", "18", "0.9978", "0.995", "6"],
  ["`emptied` only", "17", "0.9983", "0.995", "6"],
  ["5 balance indicators^a^", "13", "0.9667", "0.877", "151"],
  ["all 9 balance columns^b^", "9", "0.5169", "0.441", "689"],
], { align: [AlignmentType.LEFT, ...Array(4).fill(AlignmentType.RIGHT)],
     notes: "^a^orig_delta, dest_delta, emptied, dest_both_zero, balance_consistent. ^b^the five above plus the four raw balances." }));
P("Removing `emptied` alone changes nothing (the 0.0005 rise is too small to count as a gain): the model recovers the same information from `orig_delta`, `balance_consistent` and `newbalanceorig`. So for research question 2, `emptied` is *redundant* with the other balance columns, not useless. Removing the five indicators costs 0.031 PR-AUC and 145 more missed frauds, because the raw balances still let the trees find the pattern. Removing every balance column leaves only type, time, amount and destination role, and the score falls to 0.517 (recall 0.441). That is still far above the 0.001 of random guessing, but only about half the score of the full model.");
H2("G.  Limitations");
P("PaySim is a simulator and its fraud follows a fixed script: the fraudster takes over an account and empties it, which leaves a clean trace in the balance columns. We therefore treat 0.998 as an upper bound that real transaction data is unlikely to reach, and 0.517 as the score obtained without balance information. Other limits: the channel and branch columns are generated, not observed; the date is an assumption (step 1 = 2025-12-01); the split is random, not temporal; and the use cases are proxy personas until we interview a practitioner.");

// ---- VI
H1("VI.  Status and Next Steps");
P("Done: star schema and SCD Type 2, ELT with a 9-of-9 scorecard, five OLAP queries benchmarked under three designs, and a mining pipeline with baselines and an ablation. Before the presentation (17 November): a pre-aggregated summary table for Q1, Q4 and Q5 (design D); an `is_fraud_eligible` attribute on `dim_type` (only TRANSFER and CASH_OUT contain fraud); a temporal split and a cost-based threshold; a check that channel and branch add no signal; and at least one interview with a fraud or compliance practitioner to replace the proxy personas. The final report and repository are due on 30 November.");
P("**Live demonstration plan.** (1) start the database with `docker compose up`; (2) run `08_etl.sql` and show the row counts; (3) run the scorecard `09_dq_scorecard.sql` and the Type 2 example for branch 3; (4) run one star query and its plan with and without the index; (5) show `benchmark.csv` and `mining_02_results.csv`.");

// references
const refsHead = new Paragraph({ heading: HeadingLevel.HEADING_1, keepNext: true, children: [new TextRun({ text: "References", font: FONT, size: 18, smallCaps: true })] });
const REFS = [
  "E. A. Lopez-Rojas, A. Elmir and S. Axelsson, “PaySim: A financial mobile money simulator for fraud detection,” in *Proc. 28th European Modeling and Simulation Symposium (EMSS)*, Larnaca, Cyprus, 2016.",
  "R. Kimball and M. Ross, *The Data Warehouse Toolkit*, 3rd ed. Wiley, 2013.",
  "T. Chen and C. Guestrin, “XGBoost: A scalable tree boosting system,” in *Proc. 22nd ACM SIGKDD*, 2016, pp. 785–794.",
  "T. Saito and M. Rehmsmeier, “The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets,” *PLoS ONE*, vol. 10, no. 3, e0118432, 2015.",
];
RAW([refsHead, ...REFS.map((t, i) => new Paragraph({
  alignment: AlignmentType.JUSTIFIED, spacing: { after: 40 }, indent: { left: 360, hanging: 360 },
  children: [new TextRun({ text: `[${i + 1}]\t`, font: FONT, size: 17 }), ...runs(t, { size: 17 })],
  tabStops: [{ type: "left", position: 360 }],
}))]);

// ---------------------------------------------------------------- sections
const PAGE = { size: { width: 12240, height: 15840 }, margin: { top: 1080, bottom: 1296, left: 900, right: 900 } };
const footer = new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 18 })] })] });

const titleBlock = [
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 160 },
    children: [new TextRun({ text: "Fraud Detection Data Warehouse and Mining on PaySim:", bold: true, font: FONT, size: 40 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 200 },
    children: [new TextRun({ text: "Progress Report", bold: true, font: FONT, size: 40 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 },
    children: [new TextRun({ text: "Ekkasith Singmaneechai", font: FONT, size: 22 }), new TextRun({ text: "          Tanamit Ruenjit", font: FONT, size: 22 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 100 },
    children: [new TextRun({ text: "Student ID 6837925          Student ID 6836363", font: FONT, size: 18 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0 },
    children: [new TextRun({ text: "ITCS544 Data Mining and Data Warehousing, Faculty of ICT, Mahidol University", font: FONT, size: 18 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
    children: [new TextRun({ text: "Progress report, 13 October 2026", font: FONT, size: 18 })] }),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 80 },
    children: [new TextRun({ text: "Abstract—", bold: true, italics: true, font: FONT, size: 18 }),
      ...runs("We build an ELT data warehouse in PostgreSQL 16 and a first fraud-mining pipeline on the PaySim mobile-money simulator (6,362,620 transactions, 8,213 frauds, 0.129%). PaySim has no channel, branch or calendar, so we add three linked sources with injected quality problems whose exact counts we keep as ground truth. The warehouse is a star schema (one fact table, four dimensions, a Type 2 branch dimension), and a scorecard against the ground truth finds every injected problem (9 of 9 checks). Five OLAP queries are benchmarked under three physical designs: indexes make two of them 19 and 35 times faster, the other three must read every row and do not change, and weekly partitioning gives no gain. On a held-out test set, XGBoost reaches a precision-recall AUC of 0.998 against 0.003 for the platform’s own fraud flag. An ablation shows that this score depends on the simulator’s balance arithmetic: without any balance column it falls to 0.517. We report both numbers.", { size: 18 })] }),
  new Paragraph({ alignment: AlignmentType.JUSTIFIED, spacing: { after: 120 },
    children: [new TextRun({ text: "Keywords—", bold: true, italics: true, font: FONT, size: 18 }),
      new TextRun({ text: "data warehouse, star schema, slowly changing dimension, ETL, OLAP, fraud detection, class imbalance, XGBoost", font: FONT, size: 18 })] }),
];

const sections = [];
sections.push({ properties: { page: PAGE, column: { count: 1 } }, footers: { default: footer }, children: titleBlock });
let cur = [];
const flush = () => {
  if (cur.length) {
    sections.push({ properties: { type: SectionType.CONTINUOUS, page: PAGE, column: { count: 2, space: 360, equalWidth: true } }, children: cur });
    cur = [];
  }
};
for (const it of C) {
  if (it.k === "full") {
    flush();
    sections.push({ properties: { type: SectionType.CONTINUOUS, page: PAGE, column: { count: 1 } }, children: it.v });
  } else cur.push(...it.v);
}
flush();

const doc = new Document({
  creator: "Ekkasith Singmaneechai, Tanamit Ruenjit",
  title: "Fraud Detection Data Warehouse and Mining on PaySim: Progress Report",
  styles: {
    default: { document: { run: { font: FONT, size: 20 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 18, smallCaps: true, bold: false },
        paragraph: { alignment: AlignmentType.CENTER, spacing: { before: 160, after: 80 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 18, italics: true, bold: false },
        paragraph: { alignment: AlignmentType.LEFT, spacing: { before: 100, after: 40 }, outlineLevel: 1 } },
    ],
  },
  sections,
});
Packer.toBuffer(doc).then((b) => { fs.writeFileSync("ITCS544_Progress_Report.docx", b); console.log("written", b.length); });
