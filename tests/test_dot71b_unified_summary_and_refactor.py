"""Kiểm thử hồi quy Đợt 71B:
1. 71B-1: Gỡ sạch @st.cache_data khỏi tầng core/ (chuyển lên ui/steel_cache.py), 0 cảnh báo Streamlit runtime.
2. 71B-2: core/unified_result_summary.py chuẩn hóa KPI cơ học, khối lượng & dự toán cho cả 3 nhánh.
3. 71B-3: Tách gọn 2 tệp >= 1.000 dòng (p1_input_workspace.py & space_frame_solver_runner.py) đạt chuẩn facade & 0 BOM.
"""

from __future__ import annotations

import math
from pathlib import Path

from core.analysis.building_analysis import analyze_full_building
from core.boq.boq_aggregator import aggregate_project_boq
from core.steel.steel_cache import (
    clear_steel_core_cache,
    get_cached_townhouse_analysis,
    get_cached_zamil_analysis,
)
from core.steel.steel_modal_and_optimizer import run_townhouse_modal_analysis
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc, evaluate_zamil_qa_qc
from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import suggest_preliminary_zamil_sections
from core.unified_result_summary import (
    UnifiedBranchSummary,
    build_branch_comparison_table,
    summarize_branch_results,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot71b_zero_streamlit_cache_in_core_and_ui_cache_bridge():
    """Tầng core/ không còn @st.cache_data / @st.cache_resource; cache giao diện nằm ở ui/steel_cache.py."""
    for py_file in (REPO_ROOT / "core").rglob("*.py"):
        raw = py_file.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"Phát hiện UTF-8 BOM ở {py_file}"
        txt = raw.decode("utf-8")
        assert "cache_data" not in txt and "cache_resource" not in txt, f"Vẫn còn cache Streamlit ở {py_file}"

    ui_cache_txt = (REPO_ROOT / "ui/steel_cache.py").read_text(encoding="utf-8")
    assert "@st.cache_data" in ui_cache_txt
    for rel in (
        "ui/components/steel_townhouse_step3_4.py",
        "ui/components/steel_townhouse_step5_6.py",
        "ui/components/steel_zamil_step3_4.py",
        "ui/components/steel_zamil_step5_6.py",
    ):
        s = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "from ui.steel_cache import" in s
        assert "from core.steel.steel_cache import" not in s

    # Kiểm chứng lru_cache thuần Python hoạt động trúng cache không lỗi runtime
    clear_steel_core_cache()
    info = ProjectInfo(project_name="Core Cache 71B")
    z1 = get_cached_zamil_analysis(info)
    z2 = get_cached_zamil_analysis(info)
    assert z1 is z2
    t1 = get_cached_townhouse_analysis(info)
    t2 = get_cached_townhouse_analysis(info)
    assert t1 is t2


def test_dot71b_unified_result_summary_all_three_branches():
    """Chuẩn hóa KPI cơ học, khối lượng & dự toán thống nhất cho cả 3 nhánh (BTCT, Zamil, Phố thép)."""
    # 1. Nhánh Nhà phố BTCT
    p_rc = ProjectInfo(project_name="RC Summary 71B")
    p_rc.ensure_story_layouts()
    rc_fem = analyze_full_building(p_rc, include_wind=True)
    rc_res = ProjectResults()
    rc_boq = aggregate_project_boq(p_rc, rc_res)
    sum_rc = summarize_branch_results("btct", p_rc, full_res=rc_fem, results=rc_res, boq_report=rc_boq, vat_pct=8.0)

    # 2. Nhánh Khung thép tiền chế Zamil
    p_zm = ProjectInfo(project_name="Zamil Summary 71B")
    for k, v in suggest_preliminary_zamil_sections(p_zm.steel_zamil, info=p_zm).items():
        setattr(p_zm.steel_zamil, k, v)
    zf = run_zamil_fem_analysis(p_zm, p_zm.steel_zamil)
    zf3 = run_zamil_space_frame_3d(p_zm, p_zm.steel_zamil, fem_2d=zf)
    zd = run_zamil_design_checks(p_zm, fem_result=zf, cfg=p_zm.steel_zamil, fem_3d=zf3)
    zcb = build_zamil_connections_and_boq(p_zm, fem_result=zf, design_result=zd)
    zqa = evaluate_zamil_qa_qc(p_zm, zf, zf3, zd, zcb, {"plates": []})
    sum_zm = summarize_branch_results("steel_zamil", p_zm, fem=zf, design=zd, conn_boq=zcb, qa_result=zqa)

    # 3. Nhánh Nhà phố Khung thép + Sàn Deck
    p_st = ProjectInfo(project_name="SteelTownhouse Summary 71B")
    tf = run_steel_townhouse_fem(p_st, p_st.steel_townhouse)
    tf3 = run_steel_townhouse_space_frame_3d(p_st, p_st.steel_townhouse, fem_2d=tf)
    td = run_steel_townhouse_design(p_st, fem_result=tf, cfg=p_st.steel_townhouse, fem_3d=tf3)
    tcb = build_steel_townhouse_connections_and_boq(p_st, fem_result=tf, design_result=td)
    tmod = run_townhouse_modal_analysis(p_st, fem=tf)
    tqa = evaluate_townhouse_steel_qa_qc(p_st, tf, tf3, td, tcb, tmod, {"plates": []})
    sum_st = summarize_branch_results("steel_townhouse", p_st, fem=tf, design=td, conn_boq=tcb, qa_result=tqa)

    for s in (sum_rc, sum_zm, sum_st):
        assert isinstance(s, UnifiedBranchSummary)
        assert s.floor_area_m2 > 0.0
        assert s.total_base_Rz_kN > 0.0 and math.isfinite(s.total_base_Rz_kN)
        assert s.max_col_Rz_kN > 0.0
        assert s.drift_limit_mm > 0.0
        assert s.structural_steel_kg > 0.0
        assert s.cost_grand_total_vnd > 0
        assert s.cost_per_m2_vnd > 0
        d = s.to_dict()
        assert d["branch_code"] == s.branch_code

    table = build_branch_comparison_table([sum_rc, sum_zm, sum_st])
    assert len(table) == 3
    assert {r["Nhánh kết cấu"] for r in table} == {
        "Nhà phố BTCT",
        "Khung thép tiền chế Zamil",
        "Nhà phố Khung thép + Sàn Deck",
    }


def test_dot71b_refactored_files_line_budgets_and_no_bom():
    """Hai tệp ưu tiên >= 1.000 dòng đã được tách gọn theo chuẩn facade và không chứa UTF-8 BOM."""
    budgets = {
        "ui/components/p1_input_workspace.py": 850,
        "ui/components/p1_workspace_panels.py": 600,
        "core/analysis/space_frame_solver_runner.py": 700,
        "core/analysis/space_frame_envelopes_builder.py": 700,
        "core/unified_result_summary.py": 500,
    }
    for rel, max_lines in budgets.items():
        fp = REPO_ROOT / rel
        raw = fp.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"Phát hiện UTF-8 BOM ở {rel}"
        n_lines = len(raw.decode("utf-8").splitlines())
        assert n_lines < max_lines, f"{rel} dài {n_lines} dòng (vượt trần {max_lines})"
