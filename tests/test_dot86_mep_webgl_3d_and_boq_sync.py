"""Kiểm thử Đợt 86: Mô hình 3D MEP Three.js WebGL & Đồng bộ Bóc tách Dây 3D vào BOQ."""

from __future__ import annotations

from core.mep import build_mep_input_from_project, run_full_mep_design
from core.mep.mep_cad_placements import apply_story_cad_placements, build_story_cad_placements
from models.project_model import ProjectInfo
from ui.components.mep_3d_viewer import build_mep_3d_webgl_html


def test_mep_3d_webgl_html_contains_threejs_pipes_walls_and_slicer() -> None:
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    full_res = run_full_mep_design(mep_in)

    html = build_mep_3d_webgl_html(full_res)
    assert "three.min.js" in html
    assert "CylinderGeometry" in html
    assert "selStory" in html
    assert "rngXray" in html
    assert "ROOF-TANK" in html
    assert "SEPTIC-3C" in html


def test_boq_reflects_custom_3d_cad_placements() -> None:
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    res_base = run_full_mep_design(mep_in)
    base_wire = res_base.boq.summary_metrics["total_wire_m"]

    pl0 = build_story_cad_placements(mep_in, res_base, 0)
    # Đặt thêm 2 bếp từ công suất lớn ở cuối nhà (Y=15.5m) -> phải làm tăng mét dây 4.0mm2 trong BOQ
    pl0.append(
        {
            "id": "CK-EXTRA-1",
            "symbol": "cooker",
            "label": "Bếp phụ",
            "room_id": "",
            "x_m": 4.5,
            "y_m": 15.5,
            "z_m": 0.8,
            "wall_side": "east",
            "rotation_deg": 90,
        }
    )
    apply_story_cad_placements(mep_in, 0, pl0)
    res_after = run_full_mep_design(mep_in)
    assert res_after.boq.summary_metrics["total_wire_m"] > base_wire
    assert any("4 mm²" in it.item for it in res_after.boq.items)
