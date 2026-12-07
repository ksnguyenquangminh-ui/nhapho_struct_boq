"""Kiểm thử hồi quy Đợt 59: Biểu đồ Nội lực 3D thực (My/Mz/V/N/T), So sánh % 2D–3D & Tùy chọn lấy nội lực 3D cho Bước 4–5."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from models.project_model import ProjectInfo
from ui.components.steel_space_frame_3d_plot import (
    plot_2d_vs_3d_comparison_bar,
    plot_steel_space_frame_3d,
)

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot59_3d_force_diagrams_all_modes_and_detailed_compare():
    """Kiểm tra vẽ biểu đồ tung độ 3D đủ 6 chế độ (MY/MZ/V/N/T/DEFORM) và bảng so sánh % 2D–3D cho cả Zamil & Nhà phố Thép."""
    info = ProjectInfo(project_name="Test 59 3D Forces", wind_zone="II", terrain_category="B")

    z3 = run_zamil_space_frame_3d(info)
    assert len(z3["detailed_compare_2d_3d"]) >= 6
    assert len(z3["base_reactions_3d"]) >= 4
    assert all("Chênh lệch (%)" in r for r in z3["detailed_compare_2d_3d"])
    for mode in ("MY", "MZ", "V", "N", "T", "DEFORM"):
        fig = plot_steel_space_frame_3d(z3, "ULS-3D-COMB", mode)
        assert len(fig.data) >= 2
    bar_z = plot_2d_vs_3d_comparison_bar(z3["detailed_compare_2d_3d"], "Zamil 2D vs 3D")
    assert len(bar_z.data) == 2

    t3 = run_steel_townhouse_space_frame_3d(info)
    assert len(t3["detailed_compare_2d_3d"]) >= 6
    assert len(t3["base_reactions_3d"]) >= 4
    for mode in ("MY", "MZ", "V", "N", "T", "DEFORM"):
        fig = plot_steel_space_frame_3d(t3, "ULS-3D-BIAX", mode)
        assert len(fig.data) >= 2
    bar_t = plot_2d_vs_3d_comparison_bar(t3["detailed_compare_2d_3d"], "Nhà phố 2D vs 3D")
    assert len(bar_t.data) == 2


def test_dot59_2d_vs_3d_force_source_switch_updates_design_and_connections():
    """Đổi analysis_force_source sang '3D' cập nhật thực sự nội lực Bước 4 & Bước 5 và lưu/nạp JSON an toàn."""
    info = ProjectInfo(project_name="Test 59 Force Switch", wind_zone="II", terrain_category="B")

    # 1. Zamil 2D vs 3D
    info.steel_zamil.analysis_force_source = "2D"
    z_des_2d = run_zamil_design_checks(info)
    info.steel_zamil.analysis_force_source = "3D"
    z_des_3d = run_zamil_design_checks(info)
    z_cb_3d = build_zamil_connections_and_boq(info, design_result=z_des_3d)
    assert z_des_2d["force_source"] == "2D"
    assert z_des_3d["force_source"] == "3D"
    assert any("(3D)" in s["gov_combo"] for s in z_des_3d["segment_checks"])
    assert z_cb_3d["base_conn"]["bolt_qty"] >= 4

    # 2. Nhà phố Khung thép 2D vs 3D
    info.steel_townhouse.analysis_force_source = "2D"
    t_des_2d = run_steel_townhouse_design(info)
    info.steel_townhouse.analysis_force_source = "3D"
    t_des_3d = run_steel_townhouse_design(info)
    t_cb_3d = build_steel_townhouse_connections_and_boq(info, design_result=t_des_3d)
    assert t_des_2d["force_source"] == "2D"
    assert t_des_3d["force_source"] == "3D"
    assert all("(3D)" in c["gov_combo"] for c in t_des_3d["column_checks"])
    assert t_cb_3d["base_conn"]["bolt_qty"] >= 4

    # Lưu/nạp JSON giữ nguyên analysis_force_source="3D"
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.steel_zamil.analysis_force_source == "3D"
    assert reloaded.steel_townhouse.analysis_force_source == "3D"


def test_dot59_e2e_step3_three_tabs_and_force_source_radio_and_help():
    """E2E: Bước 3 cả 2 nhánh Nhà Thép có 3 tab (2D | 3D | So sánh & Chọn nguồn) + 100% widget có help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(r.key == "zm_s3_force_source_0" for r in at.radio)
    assert any(r.key == "zm_s3_3d_mode_0" for r in at.radio)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(r.key == "st_s3_force_source_0" for r in at.radio)
    assert any(r.key == "st_s3_3d_mode_0" for r in at.radio)

    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step3_4.py", "ui/components/steel_townhouse_step3_4.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
