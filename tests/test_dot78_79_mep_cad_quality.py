"""Kiểm thử Đợt 78 & 79: Chất lượng Sơ đồ 2D AutoCAD Dark & Bản vẽ DXF chuẩn Điện–Nước VN."""

from __future__ import annotations

import io
import ezdxf

from core.mep import build_mep_input_standalone, run_full_mep_design
from exporters.mep_dxf_exporter import MEP_DXF_LAYERS, export_mep_dxf_bytes
from ui.components.mep_diagrams_elec import (
    CAD_BG,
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


def test_all_8_mep_2d_diagrams_use_autocad_dark_blueprint_theme() -> None:
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=4, has_solar_water_heater=True)
    full_res = run_full_mep_design(mep_in)
    figs = [
        plot_electrical_sld(full_res.electrical),
        plot_lighting_floor_plan(mep_in, full_res.electrical, 0),
        plot_power_sockets_floor_plan(mep_in, full_res.electrical, 0),
        plot_electrical_riser_and_grounding(mep_in, full_res.electrical),
        plot_water_supply_floor_plan(mep_in, full_res.water_supply, 0),
        plot_drainage_floor_plan(mep_in, full_res.drainage, 0),
        plot_plumbing_riser_diagram(mep_in, full_res.water_supply, full_res.drainage),
        plot_septic_tank_detail(full_res.drainage.septic_tank),
    ]
    for fig in figs:
        assert fig.layout.plot_bgcolor == CAD_BG


def test_mep_dxf_contains_5_sheets_standard_blocks_and_legends() -> None:
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=4, has_solar_water_heater=True)
    full_res = run_full_mep_design(mep_in)
    raw = export_mep_dxf_bytes(full_res)
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8")))

    # Đủ toàn bộ layer chuẩn + 15 Block ký hiệu chuyên ngành
    for lname in MEP_DXF_LAYERS:
        assert lname in doc.layers

    expected_blocks = [
        "SYM_LIGHT_LED",
        "SYM_SW_1WAY",
        "SYM_SW_2WAY",
        "SYM_SOCKET",
        "SYM_SOCKET_WP",
        "SYM_AC",
        "SYM_DB",
        "SYM_MCB",
        "SYM_RCBO",
        "SYM_GROUND",
        "SYM_VALVE",
        "SYM_CHECK_VALVE",
        "SYM_WC",
        "SYM_FD",
        "SYM_STORM",
    ]
    for blk in expected_blocks:
        assert blk in doc.blocks

    msp = doc.modelspace()
    inserts = list(msp.query("INSERT"))
    assert len(inserts) >= 25

    all_texts = " ".join(e.dxf.text for e in msp.query("TEXT"))
    for sheet_code in ("MEP-01", "MEP-02", "MEP-03", "MEP-04", "MEP-05"):
        assert sheet_code in all_texts
    assert "BANG KY HIEU QUY UOC DIEN" in all_texts
    assert "BANG KY HIEU CAP THOAT NUOC" in all_texts
