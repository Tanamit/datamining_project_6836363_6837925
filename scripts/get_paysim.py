"""Download PaySim with kagglehub and copy the CSV to data/. Run from the project root:
    py -m pip install kagglehub
    py scripts\\get_paysim.py
"""
import shutil
from pathlib import Path

import kagglehub

path = Path(kagglehub.dataset_download("ealaxi/paysim1"))
print("Downloaded to:", path)
src = next(path.rglob("*.csv"))
dst = Path("data") / "PS_20174392719_1491204439457_log.csv"
dst.parent.mkdir(exist_ok=True)
shutil.copy2(src, dst)
print("Copied to:", dst.resolve(), f"({dst.stat().st_size:,} bytes)")
