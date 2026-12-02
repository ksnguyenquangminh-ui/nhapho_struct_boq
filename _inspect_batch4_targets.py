# _inspect_batch4_targets.py
# Read-only inspection of elevation 2D drawing & all hardcoded "Cổ móng / CM" labels for Batch 4
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path.cwd()
OUT = ROOT / "_inspect_batch4_report.txt"
lines = []


def log(s=""):
    lines.append(str(s))


def sec(title):
    log("\n" + "=" * 88)
    log(f"  {title}")
    log("=" * 88)


def dump_lines(rel_path, start, end):
    fp = ROOT / rel_path
    if not fp.exists():
        log(f"[MISSING] {rel_path}")
        return
    src = fp.read_text(encoding="utf-8", errors="replace").splitlines()
    log(f"\n--- {rel_path} (L{start}..L{min(end, len(src))} / total {len(src)}) ---")
    for i in range(max(1, start), min(end, len(src)) + 1):
        log(f"  L{i:>4}: {src[i-1]}")


def dump_context_matches(rel_path, pattern, ctx=3):
    fp = ROOT / rel_path
    if not fp.exists():
        log(f"[MISSING] {rel_path}")
        return
    src = fp.read_text(encoding="utf-8", errors="replace").splitlines()
    rx = re.compile(pattern, re.IGNORECASE)
    hits = [i for i, ln in enumerate(src) if rx.search(ln)]
    if not hits:
        return
    log(f"\n--- {rel_path} ({len(hits)} hits) ---")
    shown = set()
    for h in hits:
        lo = max(0, h - ctx)
        hi = min(len(src) - 1, h + ctx)
        if shown and lo > max(shown) + 1:
            log("  ...")
        for j in range(lo, hi + 1):
            if j not in shown:
                mark = ">>" if j in hits else "  "
                log(f"{mark}L{j+1:>4}: {src[j]}")
                shown.add(j)


# 1. SUBSTRUCTURE 2D ELEVATION & PLAN
sec("1. utils/layered_plan_substructure.py (plot_substructure_elevation_2d & plan labels)")
dump_lines("utils/layered_plan_substructure.py", 495, 760)
dump_context_matches("utils/layered_plan_substructure.py", r"neck_column|cổ móng|cổ cột|đà kiềng|giằng móng", ctx=2)

# 2. QA/QC & 3D STATUS MAP & 3D VIEWER
sec("2. QA/QC, 3D STATUS MAP & 3D VIEWER")
dump_lines("core/qa_qc_gatekeeper.py", 160, 230)
dump_lines("core/design/status_map_3d.py", 155, 240)
dump_context_matches("ui/components/model_3d_html.py", r"Cổ móng|neck", ctx=2)
dump_context_matches("ui/components/model_3d_viewer.py", r"Cổ móng|neck", ctx=2)

# 3. PLOTTING 2D / 3D FRAMES & LOAD TRANSFER
sec("3. PLOTTING FRAMES, 3D FRAME & LOAD TRANSFER")
dump_context_matches("utils/plotting_3d_frame.py", r"Cổ móng|CM-|CH-|neck", ctx=3)
dump_context_matches("utils/plotting_frames.py", r"Cổ móng|CM-|CH-|neck_h_m", ctx=3)
dump_context_matches("utils/plotting_load_transfer.py", r"Cổ móng|Cổ cột|CM-|CH-", ctx=2)

# 4. EXPORTERS (WORD, PDF, EXCEL, DXF)
sec("4. EXPORTERS: WORD, PDF, EXCEL, DXF")
for rp in (
    "exporters/word_report_chapters.py",
    "exporters/word_report_exporter.py",
    "exporters/pdf_report_exporter.py",
    "exporters/excel_boq_exporter.py",
    "exporters/dxf_primitives.py",
    "exporters/dxf_sheets.py",
):
    dump_context_matches(rp, r"cổ móng|cổ cột|neck_column|CM-", ctx=2)

# 5. UI PAGES & COMPONENTS (STEPS 1, 2, 3, 4, 6)
sec("5. UI PAGES & COMPONENTS (HARDCODED CỔ MÓNG / CM)")
for rp in (
    "ui/pages/p1_project_setup.py",
    "ui/components/p2_transfer_wind_tabs.py",
    "ui/pages/p3_analysis.py",
    "ui/components/p3_space_frame_tab.py",
    "ui/components/p4_found_stair_aux_tab.py",
    "ui/pages/p6_export.py",
):
    dump_context_matches(rp, r"cổ móng|CM-|neck_col|neck_h", ctx=2)

# 6. EXISTING TESTS FOR SUBSTRUCTURE ELEVATION & EXPORTERS
sec("6. EXISTING TESTS CHECKING ELEVATION 2D / CỔ MÓNG")
for fp in sorted((ROOT / "tests").glob("*.py")):
    txt = fp.read_text(encoding="utf-8", errors="replace")
    if "plot_substructure_elevation_2d" in txt or "Cổ móng" in txt:
        hits = [(i + 1, ln.strip()[:120]) for i, ln in enumerate(txt.splitlines()) if ("plot_substructure_elevation_2d" in ln or "Cổ móng" in ln)]
        if hits:
            log(f"  {fp.name}: " + " | ".join(f"L{n}:{s}" for n, s in hits[:5]))

OUT.write_text("\n".join(lines), encoding="utf-8")
print(f"Done. Report written to: {OUT} ({len(lines)} lines)")