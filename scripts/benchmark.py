#!/usr/bin/env python3
"""
Benchmark the 5 OLAP queries in sql/05_olap_queries.sql under three configurations.

  A_baseline     primary key only, no extra indexes (what ETL produced)
  B_indexed      + indexes from sql/10_indexes.sql
  C_partitioned  + weekly partitions from sql/11_partition.sql (also with the indexes)

For every (configuration, query): 1 warm-up run (discarded) + N timed runs.
Time = "Execution Time" from EXPLAIN (ANALYZE), i.e. server-side time. The result is the MEDIAN of
the N runs (the median ignores one unlucky slow run). The script also records which scan types
PostgreSQL used on fact_transaction and how many partitions it touched, as evidence for the report.

Needs only the Python standard library. Run from the project root:
    python scripts/benchmark.py
Options:
    --runs 5          timed runs per query
    --cmd "docker exec -i dw_postgres psql -U dw -d dw"   how to reach psql (stdin is used for SQL)
Output: results/benchmark.csv, results/benchmark_plans/*.json
"""
import argparse
import csv
import json
import re
import shlex
import statistics
import subprocess
import sys
import time
from pathlib import Path

SETTINGS = "SET work_mem = '256MB'; SET jit = off;\n"
DROP_INDEXES = "DROP INDEX IF EXISTS ix_fact_time, ix_fact_fraud;\nDROP SCHEMA IF EXISTS part CASCADE;\n"


def run_psql(cmd, sql):
    """Send SQL to psql on stdin, return stdout. Stops with a clear message on any SQL error."""
    p = subprocess.run(cmd + ["-q", "-A", "-t", "-v", "ON_ERROR_STOP=1", "-f", "-"],
                       input=sql, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        sys.exit(f"psql failed (exit {p.returncode}):\n{p.stderr.strip()}")
    return p.stdout


def load_queries(path):
    """Split 05_olap_queries.sql on its \\echo '=== Qn ...' marker lines."""
    queries, name, buf = {}, None, []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        m = re.match(r"\\echo '=== (Q\d)\b", line)
        if m:
            if name:
                queries[name] = "\n".join(buf).strip().rstrip(";")
            name, buf = m.group(1), []
        elif name:
            buf.append(line)
    if name:
        queries[name] = "\n".join(buf).strip().rstrip(";")
    if len(queries) != 5:
        sys.exit(f"expected 5 queries in {path}, found {len(queries)}")
    return queries


def explain(cmd, search_path, query):
    sql = (SETTINGS + f"SET search_path = {search_path};\n"
           "EXPLAIN (ANALYZE, TIMING OFF, BUFFERS, FORMAT JSON)\n" + query + ";\n")
    return json.loads(run_psql(cmd, sql))[0]


def walk(node):
    yield node
    for child in node.get("Plans", []):
        yield from walk(child)


def summarize(plan):
    """Which scan types were used on fact_transaction, and how many partitions were scanned."""
    scans, rels = set(), set()
    for n in walk(plan["Plan"]):
        rel = n.get("Relation Name", "")
        if rel.startswith("fact_transaction"):
            scans.add(n["Node Type"])
            rels.add(rel)
    parts = {r for r in rels if r.startswith("fact_transaction_w")}
    return "; ".join(sorted(scans)), len(parts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--cmd", default="docker exec -i dw_postgres psql -U dw -d dw")
    ap.add_argument("--sql-dir", default="sql")
    ap.add_argument("--out", default="results")
    args = ap.parse_args()

    cmd = shlex.split(args.cmd, posix=(sys.platform != "win32"))
    sql_dir, out = Path(args.sql_dir), Path(args.out)
    (out / "benchmark_plans").mkdir(parents=True, exist_ok=True)
    queries = load_queries(sql_dir / "05_olap_queries.sql")

    configs = [
        ("A_baseline", "public", DROP_INDEXES + "VACUUM (ANALYZE) fact_transaction;\n"),
        ("B_indexed", "public", (sql_dir / "10_indexes.sql").read_text(encoding="utf-8")),
        ("C_partitioned", "part, public", (sql_dir / "11_partition.sql").read_text(encoding="utf-8")),
    ]

    rows = []
    for cfg, search_path, setup_sql in configs:
        t0 = time.time()
        print(f"\n=== {cfg}: preparing ...", flush=True)
        run_psql(cmd, setup_sql)
        print(f"    ready in {time.time() - t0:.0f} s", flush=True)
        for q, text in queries.items():
            explain(cmd, search_path, text)                       # warm-up, discarded
            times, last = [], None
            for _ in range(args.runs):
                last = explain(cmd, search_path, text)
                times.append(last["Execution Time"])
            scans, parts = summarize(last)
            (out / "benchmark_plans" / f"{cfg}_{q}.json").write_text(json.dumps(last, indent=1), encoding="utf-8")
            rows.append({"config": cfg, "query": q,
                         "median_ms": round(statistics.median(times), 1),
                         "min_ms": round(min(times), 1), "max_ms": round(max(times), 1),
                         "scan_types": scans, "partitions_scanned": parts, "runs": args.runs})
            print(f"    {q}: median {rows[-1]['median_ms']:>9} ms   ({scans}"
                  f"{', ' + str(parts) + ' partitions' if parts else ''})", flush=True)

    with open(out / "benchmark.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    # summary table: median ms per query per configuration, and speed-up vs baseline
    print("\nMedian execution time (ms) and speed-up vs baseline")
    print(f"{'query':<6}{'A_baseline':>12}{'B_indexed':>12}{'C_partitioned':>15}{'B vs A':>9}{'C vs A':>9}")
    for q in queries:
        m = {r["config"]: r["median_ms"] for r in rows if r["query"] == q}
        a, b, c = m["A_baseline"], m["B_indexed"], m["C_partitioned"]
        print(f"{q:<6}{a:>12}{b:>12}{c:>15}{a / b:>8.1f}x{a / c:>8.1f}x")
    print(f"\nSaved {out / 'benchmark.csv'} and plans in {out / 'benchmark_plans'}")


if __name__ == "__main__":
    main()
