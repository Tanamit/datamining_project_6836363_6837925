import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch, FancyArrowPatch
plt.rcParams["font.family"] = ["Liberation Serif", "DejaVu Serif"]
INK, MUTE, LINE, HEAD, FILL = "#1a1a1a", "#555555", "#444444", "#e4e4e4", "#ffffff"
W, H = 7.1, 3.15
fig, ax = plt.subplots(figsize=(W, H)); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis("off")
RH = 0.152
def table(x, y, w, title, rows):
    h = 0.2 + RH * len(rows)
    ax.add_patch(Rectangle((x, y - h), w, h, fc=FILL, ec=LINE, lw=0.8, zorder=2))
    ax.add_patch(Rectangle((x, y - 0.2), w, 0.2, fc=HEAD, ec=LINE, lw=0.8, zorder=3))
    ax.text(x + w / 2, y - 0.1, title, ha="center", va="center", fontsize=7, fontweight="bold", color=INK, zorder=4)
    for i, (mk, txt) in enumerate(rows):
        yy = y - 0.2 - RH * (i + 0.5)
        ax.text(x + 0.05, yy, mk, ha="left", va="center", fontsize=5.9, color=MUTE, fontweight="bold", zorder=4)
        ax.text(x + 0.27, yy, txt, ha="left", va="center", fontsize=6.3, color=INK, zorder=4)
    return dict(l=x, r=x + w, t=y, b=y - h, w=w, x=x)
def ry(t, i): return t["t"] - 0.2 - RH * (i + 0.5)

top = 3.1
ps = table(0.05, top, 1.7, "paysim_raw", [("PK", "txn_id (row number)"), ("", "step (1 to 743)"), ("", "type, amount"),
          ("", "nameorig, namedest"), ("", "old/new balance x4"), ("", "isfraud, isflaggedfraud")])
ch = table(2.2, top, 1.75, "channel_log_a / _b", [("FK", "txn_id (repeats)"), ("", "channel | txn_channel"),
          ("FK", "branch_id | branch_code"), ("", "(two exports, drifted names)")])
br = table(4.4, top, 1.35, "branch_master", [("PK", "branch_id + date"), ("", "branch_name"), ("", "region, tier"), ("", "effective_date")])
hc = table(5.95, top, 1.1, "holiday_calendar", [("PK", "date"), ("", "holiday_name"), ("", "is_holiday"), ("", "is_weekend"), ("", "is_payday")])

def rel(x1, y1, x2, y2, label, many_at=None, lx=None, ly=None):
    ax.plot([x1, x2], [y1, y2], color=LINE, lw=0.8, zorder=1)
    if many_at is not None:
        s = 1 if many_at == "right" else -1
        xe, ye = (x2, y2) if many_at == "right" else (x1, y1)
        for d in (-0.045, 0, 0.045):
            ax.plot([xe - s * 0.09, xe], [ye, ye + d], color=LINE, lw=0.8, zorder=1)
    ax.text((x1 + x2) / 2 if lx is None else lx, y1 + 0.06 if ly is None else ly, label, ha="center", fontsize=6.2, color=MUTE, style="italic")
rel(ps["r"], ry(ps, 0), ch["l"], ry(ch, 0), "txn_id", many_at="right", ly=ry(ps,0)+0.07)
rel(ch["r"], ry(ch, 2), br["l"], ry(br, 0), "branch_id", many_at="left", lx=(ch["r"]+br["l"])/2, ly=ry(ch, 2) - 0.14)
# date link: from paysim bottom around to holiday_calendar bottom
yb = 1.8
ax.plot([ps["x"] + 0.85, ps["x"] + 0.85, hc["x"] + 0.55, hc["x"] + 0.55], [ps["b"], yb, yb, hc["b"]], color=LINE, lw=0.8, zorder=1, ls=(0, (4, 2)))
ax.text(3.3, yb + 0.06, "date derived from step (step 1 = 2025-12-01 00:00)", ha="center", fontsize=6.2, color=MUTE, style="italic")

# pipeline row
by, bh = 1.28, 0.78
def box(x, w, title, lines, bold=True):
    ax.add_patch(FancyBboxPatch((x, by - bh), w, bh, boxstyle="round,pad=0.0,rounding_size=0.06", fc="#f4f4f4", ec=LINE, lw=0.9))
    ax.text(x + w / 2, by - 0.13, title, ha="center", va="center", fontsize=7.2, fontweight="bold", color=INK)
    for i, l in enumerate(lines):
        ax.text(x + w / 2, by - 0.30 - 0.14 * i, l, ha="center", va="center", fontsize=6.2, color=INK)
    return x, x + w
b1 = box(0.05, 1.5, "1. Staging", ["files loaded unchanged,", "no constraints", "(paysim_raw, stg_*)"])
b2 = box(1.95, 1.7, "2. ELT with dbt", ["7 models: clean, integrate,", "derive, load (in PostgreSQL)", "38 dbt tests + 9 DQ checks"])
b3 = box(4.05, 1.4, "3. Star schema", ["1 fact + 4 dimensions", "6,362,620 fact rows", "(Fig. 2)"])
b4 = box(5.75, 1.3, "4. Mining", ["XGBoost, logistic reg.,", "Isolation Forest", "CV, SHAP, ablation"])
for xa, xb in [(b1[1], b2[0]), (b2[1], b3[0]), (b3[1], b4[0])]:
    ax.add_patch(FancyArrowPatch((xa + 0.02, by - bh / 2), (xb - 0.02, by - bh / 2), arrowstyle="-|>", mutation_scale=9, lw=1.0, color=LINE))
ax.text(0.05, 0.22, "Sources (top, ERD) feed the pipeline (bottom), all in Docker. Dashed line: a join on a derived date, not a stored key.", fontsize=6.4, color=MUTE)
fig.savefig("fig/arch.pdf", bbox_inches="tight", pad_inches=0.02); fig.savefig("fig/arch.png", dpi=170, bbox_inches="tight", pad_inches=0.02)
print("ok")
