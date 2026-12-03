import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch
import numpy as np
plt.rcParams["font.family"] = ["Liberation Serif", "DejaVu Serif"]

INK, MUTE, LINE, HEAD, FILL = "#1a1a1a", "#555555", "#444444", "#e4e4e4", "#ffffff"

# ---------- Figure 1: star schema ----------
fig, ax = plt.subplots(figsize=(7.1, 2.35))
ax.set_xlim(0, 7.1); ax.set_ylim(0.1, 2.4); ax.axis("off")
RH = 0.158

def table(x, y, w, title, rows):
    h = 0.2 + RH * len(rows)
    ax.add_patch(Rectangle((x, y - h), w, h, fc=FILL, ec=LINE, lw=0.8, zorder=2))
    ax.add_patch(Rectangle((x, y - 0.2), w, 0.2, fc=HEAD, ec=LINE, lw=0.8, zorder=3))
    ax.text(x + w / 2, y - 0.1, title, ha="center", va="center", fontsize=7.2, fontweight="bold", color=INK, zorder=4)
    for i, (mk, txt) in enumerate(rows):
        yy = y - 0.2 - RH * (i + 0.5)
        ax.text(x + 0.06, yy, mk, ha="left", va="center", fontsize=6.1, color=MUTE, fontweight="bold", zorder=4)
        ax.text(x + 0.30, yy, txt, ha="left", va="center", fontsize=6.4, color=INK, zorder=4)
    return dict(l=x, r=x + w, t=y, b=y - h)

def rowy(t, i): return t["t"] - 0.2 - RH * (i + 0.5)

dt = table(0.05, 2.38, 1.85, "dim_time (743 rows)", [
    ("PK", "time_key (= step)"), ("", "ts, date, day_no"), ("", "hour_of_day"), ("", "period_of_day"),
    ("", "week_start"), ("", "is_holiday, holiday_name"), ("", "is_weekend, is_payday")])
dy = table(0.05, 0.98, 1.85, "dim_type (5 rows)", [("PK", "type_key"), ("", "type_name")])
f = table(2.55, 2.38, 2.0, "fact_transaction (6,362,620)", [
    ("PK", "txn_id (degenerate)"), ("FK", "time_key"), ("FK", "type_key"), ("FK", "channel_key"),
    ("FK", "branch_key"), ("", "nameorig, namedest"), ("", "dest_role"), ("", "amount"),
    ("", "old/new balance (orig, dest)"), ("", "orig_delta, dest_delta"), ("", "emptied, dest_both_zero"),
    ("", "balance_consistent"), ("", "is_flagged_fraud, is_fraud")])
dc = table(5.2, 2.38, 1.85, "dim_channel (5 rows)", [("PK", "channel_key"), ("", "channel_name")])
db = table(5.2, 1.55, 1.85, "dim_branch (601, Type 2)", [
    ("PK", "branch_key (surrogate)"), ("", "branch_id (business key)"), ("", "branch_name, tier"),
    ("", "region"), ("", "valid_from, valid_to"), ("", "is_current")])

def link(dim_x, dim_y, fact_x, fact_y):
    ax.plot([dim_x, fact_x], [dim_y, fact_y], color=LINE, lw=0.8, zorder=1)
    s = 1 if dim_x < fact_x else -1          # direction from the dimension to the fact
    tipx = fact_x - s * 0.10
    tipy = fact_y + (dim_y - fact_y) * 0.10 / abs(fact_x - dim_x)
    for d in (-0.05, 0.0, 0.05):
        ax.plot([tipx, fact_x], [tipy, fact_y + d], color=LINE, lw=0.8, zorder=1)

link(dt["r"], rowy(dt, 0), f["l"], rowy(f, 1))
link(dy["r"], rowy(dy, 0), f["l"], rowy(f, 2))
link(dc["l"], rowy(dc, 0), f["r"], rowy(f, 3))
link(db["l"], rowy(db, 0), f["r"], rowy(f, 4))
fig.savefig("fig/star_schema.pdf", bbox_inches="tight", pad_inches=0.02)
fig.savefig("fig/star_schema.png", dpi=170, bbox_inches="tight", pad_inches=0.02)

# ---------- Figure 2: benchmark ----------
q = ["Q1", "Q2", "Q3", "Q4", "Q5"]
A = [5960, 156.7, 255.6, 757.6, 439.8]
B = [5699, 8.2, 7.3, 752.7, 423.3]
C = [5864, 8.3, 8.0, 813.9, 534.3]
cols = ["#2a78d6", "#eb6834", "#1baf7a"]
fig, ax = plt.subplots(figsize=(3.45, 2.25))
x = np.arange(5); w = 0.26
for i, (vals, lab, col, hatch) in enumerate([(A, "A baseline", cols[0], None), (B, "B indexes", cols[1], "///"),
                                            (C, "C partitions", cols[2], "xxx")]):
    bars = ax.bar(x + (i - 1) * w, vals, w * 0.92, color=col, label=lab, hatch=hatch, edgecolor="white", linewidth=0.4)
for xs, vals in [(x - w, A), (x, B), (x + w, C)]:
    pass
ax.set_yscale("log"); ax.set_ylim(4, 14000)
ax.set_xticks(x); ax.set_xticklabels(q, fontsize=7)
ax.tick_params(axis="y", labelsize=6.5)
ax.set_ylabel("median time (ms, log scale)", fontsize=7)
for s in ("top", "right"): ax.spines[s].set_visible(False)
ax.grid(axis="y", color="#dddddd", lw=0.5); ax.set_axisbelow(True)
# value labels for the two big wins and the baseline bars
for k in (1, 2):
    ax.text(x[k] - w, A[k] * 1.12, f"{A[k]:.0f}", ha="center", fontsize=6, color=INK)
    ax.text(x[k], B[k] * 1.12, f"{B[k]:.1f}", ha="center", fontsize=6, color=INK)
    ax.text(x[k] + w, C[k] * 1.12, f"{C[k]:.1f}", ha="center", fontsize=6, color=INK)
ax.legend(fontsize=6.3, frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.13), handlelength=1.4, columnspacing=1.0)
fig.tight_layout(pad=0.3)
fig.savefig("fig/benchmark.pdf"); fig.savefig("fig/benchmark.png", dpi=170)
print("ok")
