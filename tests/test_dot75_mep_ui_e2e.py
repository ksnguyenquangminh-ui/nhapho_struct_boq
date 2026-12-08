"""Kiểm thử Đợt 75: 8 sơ đồ MEP 2D + mô hình 3D + luồng E2E 6 bước nhánh MEP qua AppTest."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.mep import build_mep_input_standalone, run_full_mep_design
from ui.components.mep_3d_viewer import plot_mep_3d_overlay
from ui.components.mep_diagrams_elec import (
    plot_electrical_riser_and_grounding,
    plot_electrical_sld,
    plot_lighting_floor_plan,
    plot_power_sockets_floor_plan,
)
from ui.components.mep_diagrams_plumb import (
    plot_drainage_floor_plan,
    plot_plumbing_riser_diagram,
    plot_septic_tank_detail,
    plot_water_supply_floor_plan,
)

ROOT = Path(__file__).resolve().parents[1]
APP_FILE = ROOT / "app.py"


def test_dot75_all_8_mep_2d_diagrams_and_3d_overlay_render_cleanly() -> None:
    """Toàn bộ 8 sơ đồ MEP 2D + mô hình 3D chồng khung Kết cấu dựng thành công, đủ traces/shapes."""
    mep_in = build_mep_input_standalone(
        project_name="Nhà phố 4 tầng 3D MEP",
        width_m=5.0,
        length_m=16.0,
        num_stories=4,
        has_basement=True,
        has_elevator=True,
    )
    full = run_full_mep_design(mep_in)
    assert full.overall_ok is True

    figs = [
        plot_electrical_sld(full.electrical),
        plot_lighting_floor_plan(mep_in, full.electrical, 0),
        plot_power_sockets_floor_plan(mep_in, full.electrical, 0),
        plot_electrical_riser_and_grounding(mep_in, full.electrical),
        plot_water_supply_floor_plan(mep_in, full.water_supply, 0),
        plot_drainage_floor_plan(mep_in, full.drainage, 0),
        plot_plumbing_riser_diagram(mep_in, full.water_supply, full.drainage),
        plot_septic_tank_detail(full.drainage.septic_tank),
        plot_mep_3d_overlay(full),
    ]
    for fig in figs:
        assert (len(fig.data) + len(fig.layout.shapes)) >= 4


def test_dot75_e2e_streamlit_mep_branch_all_6_steps_no_exception() -> None:
    """E2E AppTest: Trang chủ -> Vào nhánh MEP -> đi đủ 6 bước -> không có exception Streamlit."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0)
    at.run(timeout=90.0)
    assert len(at.exception) == 0

    enter_btn = next((b for b in at.button if b.key == "home_enter_mep_btn_0"), None)
    assert enter_btn is not None, "Không thấy nút home_enter_mep_btn_0 trên Trang chủ"
    enter_btn.click().run(timeout=90.0)
    assert len(at.exception) == 0
    assert at.session_state["workspace_branch"] == "design_mep"

    # Duyệt lần lượt cả 6 bước trên thanh top-step MEP
    for idx in range(6):
        step_btn = next((b for b in at.button if b.key == f"mep_top_step_0_{idx}"), None)
        assert step_btn is not None, f"Thiếu nút mep_top_step_0_{idx}"
        step_btn.click().run(timeout=90.0)
        assert len(at.exception) == 0, f"Exception tại bước MEP #{idx + 1}: {at.exception}"

    # Xác nhận kết quả tính toán trong session_state đạt 14/14 QA PASS
    mep_res = at.session_state["_mep_result_0"]
    assert mep_res.pass_count == 14
    assert mep_res.total_count == 14
    assert mep_res.boq.total_mep_vnd > 0


def test_dot75_mep_ui_files_hygiene_and_widget_help() -> None:
    """Tất cả tệp UI MEP mới: 0 BOM, 0 except...pass, 100% widget tương tác có help=."""
    ui_files = [
        ROOT / "ui" / "components" / "mep_diagrams_elec.py",
        ROOT / "ui" / "components" / "mep_diagrams_plumb.py",
        ROOT / "ui" / "components" / "mep_3d_viewer.py",
        ROOT / "ui" / "pages" / "p_mep_design.py",
    ]
    bom = bytes([0xEF, 0xBB, 0xBF])
    widget_names = {"button", "checkbox", "number_input", "selectbox", "text_input", "radio", "slider"}
    for fp in ui_files:
        raw = fp.read_bytes()
        assert not raw.startswith(bom), f"BOM found in {fp}"
        tree = ast.parse(raw.decode("utf-8"), filename=str(fp))
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    raise AssertionError(f"Silent except...pass in {fp}:{node.lineno}")
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if node.func.attr in widget_names:
                    kw_names = {kw.arg for kw in node.keywords if kw.arg}
                    assert "help" in kw_names, f"Thiếu help= tại {fp}:{node.lineno} ({node.func.attr})"
