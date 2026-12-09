"""Kiểm thử Đợt 84 & 85: Bóc tách dây 3D theo màu chuẩn VN, Sơ đồ Đấu dây Tủ điện DIN-Rail & đồng bộ DXF."""

from __future__ import annotations

import io
import ezdxf

from core.mep import build_mep_input_from_project, run_full_mep_design
from core.mep.mep_cad_placements import apply_story_cad_placements, build_story_cad_placements
from core.mep.mep_wire_takeoff import build_panel_ferrule_schedule, compute_building_3d_wire_takeoff
from exporters.mep_dxf_exporter import export_mep_dxf_bytes
from models.project_model import ProjectInfo
from ui.components.mep_panel_wiring_diagram import plot_panel_din_wiring_2d


def test_3d_wire_takeoff_and_ferrule_schedule() -> None:
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    full_res = run_full_mep_design(mep_in)

    wt = compute_building_3d_wire_takeoff(full_res)
    assert wt["total_wire_m"] > 100.0
    assert wt["total_conduit_m"] > 40.0
    assert wt["total_flush_boxes"] >= 5
    assert len(wt["per_story"]) >= 2
    colors = " ".join(r["color_vn"] for r in wt["wire_schedule"])
    assert "Tiếp địa PE" in colors
    assert "Trung tính N" in colors

    ferrules_msb = build_panel_ferrule_schedule(full_res.electrical.msb_panel)
    assert len(ferrules_msb) >= 2
    ferrules_db = build_panel_ferrule_schedule(full_res.electrical.db_panels[0])
    assert any("RCBO" in str(r["Quy tắc đấu Nguội (N)"]) for r in ferrules_db)


def test_din_rail_wiring_diagrams_and_custom_cad_to_dxf() -> None:
    info = ProjectInfo()
    mep_in = build_mep_input_from_project(info)
    full_res = run_full_mep_design(mep_in)

    fig_msb = plot_panel_din_wiring_2d(full_res.electrical.msb_panel, full_res.electrical)
    fig_db = plot_panel_din_wiring_2d(full_res.electrical.db_panels[0], full_res.electrical)
    assert fig_msb.layout.dragmode == "pan"
    assert fig_db.layout.dragmode == "pan"
    assert len(fig_msb.layout.shapes) >= 8

    # Thêm 1 công tắc trung gian 4 cực trên CAD 2D rồi xuất DXF -> phải có block SYM_SW_3WAY trong modelspace
    pl0 = build_story_cad_placements(mep_in, full_res, 0)
    pl0.append(
        {
            "id": "STG-TEST",
            "symbol": "sw_3way",
            "label": "Công tắc trung gian",
            "room_id": "",
            "x_m": 0.12,
            "y_m": 6.5,
            "z_m": 1.2,
            "wall_side": "west",
            "rotation_deg": 270,
        }
    )
    apply_story_cad_placements(mep_in, 0, pl0)
    full_res2 = run_full_mep_design(mep_in)
    raw = export_mep_dxf_bytes(full_res2, info=info)
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8")))
    assert "SYM_SW_3WAY" in doc.blocks
    inserts = [e.dxf.name for e in doc.modelspace().query("INSERT")]
    assert "SYM_SW_3WAY" in inserts
