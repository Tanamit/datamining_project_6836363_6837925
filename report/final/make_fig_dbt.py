"""Draw the dbt lineage graph (sources -> models -> tests) as fig/dbt_lineage.pdf."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
plt.rcParams["font.family"] = ["Liberation Serif", "DejaVu Serif"]
INK, LINE = "#1a1a1a", "#444444"
fig, ax = plt.subplots(figsize=(3.6, 3.0))
ax.set_xlim(0, 3.6); ax.set_ylim(0, 3.0); ax.axis("off")
pos = {}
def node(key, x, y, label, fc):
    w, h = 1.12, 0.22
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0,rounding_size=0.04",
                                fc=fc, ec=LINE, lw=0.7))
    ax.text(x, y, label, ha="center", va="center", fontsize=5.1, color=INK, family="monospace")
    pos[key] = (x, y, w, h)
SRC, MOD, FAC = "#ececec", "#ffffff", "#dfe9f5"
for i, (k, l) in enumerate([("raw", "paysim_raw"), ("a", "stg_channel_log_a"), ("b", "stg_channel_log_b"),
                            ("bm", "stg_branch_master"), ("hc", "stg_holiday_calendar")]):
    node(k, 0.57, 2.5 - i * 0.5, l, SRC)
node("clean", 1.80, 2.25, "stg_channel_clean", MOD)
node("gt", 1.80, 0.25, "dq_ground_truth", MOD)
node("dchan", 1.80, 1.75, "dim_channel", MOD)
node("dtype", 1.80, 1.25, "dim_type", MOD)
node("dbr", 1.80, 0.75, "dim_branch (SCD2)", MOD)
node("dtime", 3.02, 0.75, "dim_time", MOD)
node("fact", 3.02, 1.75, "fact_transaction", FAC)
def arrow(a, b):
    xa, ya, wa, _ = pos[a]; xb, yb, wb, _ = pos[b]
    ax.add_patch(FancyArrowPatch((xa + wa / 2, ya), (xb - wb / 2, yb), arrowstyle="-|>", mutation_scale=6,
                                 lw=0.6, color=LINE, connectionstyle="arc3,rad=0.0", shrinkA=1, shrinkB=1))
for a, b in [("a", "clean"), ("b", "clean"), ("raw", "dtype"), ("bm", "dbr"),
             ("clean", "fact"), ("dtype", "fact"), ("dchan", "fact"), ("dbr", "fact")]:
    arrow(a, b)
ax.add_patch(FancyArrowPatch((pos["clean"][0], pos["clean"][1] - 0.11), (pos["dchan"][0], pos["dchan"][1] + 0.11),
                             arrowstyle="-|>", mutation_scale=6, lw=0.6, color=LINE, shrinkA=1, shrinkB=1))
ax.add_patch(FancyArrowPatch((pos["raw"][0], pos["raw"][1] + 0.11), (pos["fact"][0] + 0.2, pos["fact"][1] + 0.11),
                             arrowstyle="-|>", mutation_scale=6, lw=0.6, color=LINE, ls="--",
                             connectionstyle="arc3,rad=-0.25", shrinkA=1, shrinkB=1))
# dim_time from paysim_raw (step range) and holiday calendar: route as lines into its left side
xa, ya, wa, _ = pos["hc"]; xt, yt, wt, _ = pos["dtime"]
ax.add_patch(FancyArrowPatch((xa + wa / 2, ya), (xt - wt / 2, yt - 0.05), arrowstyle="-|>", mutation_scale=6, lw=0.6,
                             color=LINE, connectionstyle="arc3,rad=0.25", shrinkA=1, shrinkB=1))
ax.add_patch(FancyArrowPatch((pos["dtime"][0], yt + 0.11), (pos["fact"][0], pos["fact"][1] - 0.11), arrowstyle="-|>",
                             mutation_scale=6, lw=0.6, color=LINE, shrinkA=1, shrinkB=1))
ax.text(0.57, 2.9, "sources (staging)", ha="center", fontsize=6.3, style="italic", color="#555555")
ax.text(2.4, 2.9, "dbt models (tables)", ha="center", fontsize=6.3, style="italic", color="#555555")
fig.savefig("fig/dbt_lineage.pdf", bbox_inches="tight", pad_inches=0.02)
fig.savefig("fig/dbt_lineage.png", dpi=200, bbox_inches="tight", pad_inches=0.02)
print("ok")
