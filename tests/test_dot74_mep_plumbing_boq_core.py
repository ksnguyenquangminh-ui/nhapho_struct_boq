"""Kiểm thử Đợt 74: Lõi Cấp thoát nước (TCVN 4513/4474), Bể tự hoại 3 ngăn, MEP BOQ & 14 cổng QA/QC."""

from __future__ import annotations

import ast
from pathlib import Path

from core.loads.dead_live_load import get_default_finishing_layers
from core.mep import (
    build_mep_input_from_project,
    build_mep_input_standalone,
    design_drainage_and_septic_system,
    design_water_supply_system,
    run_full_mep_design,
    summarize_mep_kpi,
)
from models.project_model import ProjectInfo
from ui.components.workflow_status import _compute_sigs_light

ROOT = Path(__file__).resolve().parents[1]


def test_dot74_full_mep_design_4story_townhouse_14_qa_pass() -> None:
    """Chạy đồng bộ 1 chạm Nhà phố 4 tầng 5x16m: 14/14 cổng QA PASS, BOQ & KPI hợp lệ."""
    mep_in = build_mep_input_standalone(
        project_name="Nhà phố 4 tầng Full MEP",
        width_m=5.0,
        length_m=16.0,
        num_stories=4,
        occupants=6,
    )
    full = run_full_mep_design(mep_in)

    assert full.overall_ok is True, f"QA FAIL: {[c for c in full.qa_checks if c['status'] != 'PASS']}"
    assert full.total_count == 14
    assert full.pass_count == 14
    assert full.can_release is True

    # Kiểm tra thông số cấp nước
    ws = full.water_supply
    assert ws.daily_demand_m3 == 1.2
    assert ws.underground_tank.volume_m3 >= 2.0
    assert ws.roof_tank.volume_l >= 1500
    assert ws.solar_heater.volume_l >= 240
    assert ws.booster_pump.required is True
    assert ws.top_floor_free_head_m >= 7.0
    assert all(p.velocity_m_s <= 2.0 for p in ws.pipes)

    # Kiểm tra thoát nước & bể tự hoại 3 ngăn
    dr = full.drainage
    assert dr.num_storm_risers >= 2
    assert dr.vent_riser_dn_mm >= 60
    assert dr.septic_tank.volume_useful_m3 >= 3.0
    assert len(dr.septic_tank.chamber_lengths_m) == 3
    assert abs(sum(dr.septic_tank.chamber_lengths_m) - dr.septic_tank.length_m) <= 0.02
    for p in dr.pipes:
        if p.orientation == "horizontal":
            assert p.fill_ratio_hd <= 0.60
            assert p.velocity_m_s >= 0.70

    # Kiểm tra BOQ & đơn giá thực tế (nhà phố 320m2 MEP thường 120–450 triệu VNĐ)
    boq = full.boq
    assert len(boq.items) >= 18
    assert boq.subtotal_electrical_vnd > 0
    assert boq.subtotal_grounding_vnd > 0
    assert boq.subtotal_water_supply_vnd > 0
    assert boq.subtotal_drainage_vnd > 0
    assert boq.total_mep_vnd == (
        boq.subtotal_electrical_vnd
        + boq.subtotal_grounding_vnd
        + boq.subtotal_water_supply_vnd
        + boq.subtotal_drainage_vnd
    )
    assert 150_000 <= boq.cost_per_m2_vnd <= 2_500_000

    kpi = summarize_mep_kpi(full)
    assert kpi["can_release"] is True
    assert kpi["qa_pass_count"] == 14


def test_dot74_missing_booster_pump_flags_qc_mw_03_fail() -> None:
    """Nếu tắt bơm tăng áp khi bồn mái chỉ cao hơn sàn tầng áp mái 1m -> QC-MW-03 phải cảnh báo FAIL."""
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=4)
    mep_in.has_booster_pump = False
    ws = design_water_supply_system(mep_in)

    assert ws.booster_pump.required is True
    assert ws.pressure_ok is False
    qc03 = next(c for c in ws.qa_checks if c["code"] == "QC-MW-03")
    assert qc03["status"] == "FAIL"


def test_dot74_unit_price_override_recalculates_boq_cleanly() -> None:
    """Ghi đè đơn giá dây điện / ống PPR phải phản ánh đúng vào tổng dự toán BOQ."""
    mep_in = build_mep_input_standalone(width_m=5.0, length_m=16.0, num_stories=3)
    base = run_full_mep_design(mep_in)
    doubled = run_full_mep_design(mep_in, unit_price_overrides={"led_fixture": 480_000, "septic_tank_m3": 6_000_000})

    assert doubled.boq.total_mep_vnd > base.boq.total_mep_vnd
    assert doubled.boq.subtotal_electrical_vnd > base.boq.subtotal_electrical_vnd
    assert doubled.boq.subtotal_drainage_vnd > base.boq.subtotal_drainage_vnd


def test_dot74_narrow_lot_septic_clash_warning_and_readonly_structure() -> None:
    """Lô đất hẹp có bước lưới nhỏ phải cảnh báo kiểm tra đài móng & giữ nguyên chữ ký Kết cấu."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    sig_before = _compute_sigs_light(info, layers)

    mep_in = build_mep_input_from_project(info)
    full = run_full_mep_design(mep_in)
    sig_after = _compute_sigs_light(info, layers)

    assert sig_before == sig_after
    assert full.overall_ok is True

    # Thử lô đất rất hẹp (bước lưới 2.0 x 2.0m) -> phải phát hiện cảnh báo sát vùng đài móng
    mep_narrow = build_mep_input_standalone(width_m=3.2, length_m=8.0, num_stories=3, occupants=8)
    mep_narrow.grid_x_m = [0.0, 2.0]
    mep_narrow.grid_y_m = [0.0, 2.0, 4.0, 6.0, 8.0]
    dr_narrow = design_drainage_and_septic_system(mep_narrow)
    assert dr_narrow.septic_tank.clash_detected is True
    assert "đài móng" in dr_narrow.septic_tank.foundation_clash_warning


def test_dot74_all_core_mep_files_hygiene_and_compactness() -> None:
    """Tất cả tệp core/mep/ đều thuần Python, không BOM, không except...pass và < 900 dòng."""
    mep_files = sorted((ROOT / "core" / "mep").glob("*.py"))
    assert len(mep_files) >= 11
    bom = bytes([0xEF, 0xBB, 0xBF])
    for fp in mep_files:
        raw = fp.read_bytes()
        assert not raw.startswith(bom), f"BOM found in {fp}"
        text = raw.decode("utf-8")
        assert len(text.splitlines()) < 900, f"File too large: {fp}"
        tree = ast.parse(text, filename=str(fp))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "streamlit" and not alias.name.startswith("streamlit.")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert mod != "streamlit" and not mod.startswith("streamlit.")
            elif isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    raise AssertionError(f"Silent except...pass in {fp}:{node.lineno}")
