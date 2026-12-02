import re, sys
from pathlib import Path
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path.cwd()
out = []
lines = (ROOT / "utils/layered_plan_substructure.py").read_text(encoding="utf-8").splitlines()
out.append("=== layered_plan_substructure.py L470..510 ===")
for i in range(470, 511):
    out.append(f"L{i:>4}: {lines[i-1]}")
out.append("=== layered_plan_substructure.py L800..888 ===")
for i in range(800, len(lines) + 1):
    out.append(f"L{i:>4}: {lines[i-1]}")
out.append("=== Callers of plot_substructure_elevation_2d ===")
for p in sorted((ROOT / "ui").rglob("*.py")):
    src = p.read_text(encoding="utf-8", errors="replace").splitlines()
    for i, ln in enumerate(src, 1):
        if "plot_substructure_elevation_2d" in ln:
            for j in range(max(1, i - 3), min(len(src), i + 25) + 1):
                out.append(f"{p.relative_to(ROOT)}:L{j:>4}: {src[j-1]}")
txt = "\n".join(out)
(ROOT / "_inspect_b4_elev_sig.txt").write_text(txt, encoding="utf-8")
print(txt)