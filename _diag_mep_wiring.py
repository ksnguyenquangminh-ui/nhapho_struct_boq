from __future__ import annotations
from pathlib import Path

ROOT = Path.cwd()
OUT = ROOT / "_diag_mep_wiring.txt"
lines: list[str] = []

targets = [
    ("core/project_profile.py", 1, 120),
    ("core/unified_result_summary.py", 1, 120),
    ("core/boq/unit_price_store.py", 1, 140),
    ("app.py", 1, 180),
]

for rel, lo, hi in targets:
    fp = ROOT / rel
    lines.append(f"=== {rel} ===")
    if not fp.exists():
        lines.append("  [NOT FOUND]")
        continue
    fl = fp.read_text(encoding="utf-8", errors="replace").splitlines()
    lines.append(f"  (total lines: {len(fl)})")
    for i in range(lo - 1, min(hi, len(fl))):
        lines.append(f"{i+1:4d}: {fl[i]}")

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"WROTE {OUT} ({len(lines)} lines)")