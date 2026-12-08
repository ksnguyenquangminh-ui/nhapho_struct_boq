"""Kiểm thử Đợt 73: Lõi mô hình MEP & Tính toán Điện chuẩn QCVN 12:2014 / TCVN 9206 / 9207 / 7114 / 9385."""

from __future__ import annotations

import ast
from pathlib import Path

from core.loads.dead_live_load import get_default_finishing_layers
from core.mep import (
    build_mep_input_from_project,
    build_mep_input_standalone,
    design_electrical_system,
    design_grounding_system,
)
from core.project_profile import MEP_WORKFLOW_MODULES, WORKSPACE_BRANCH_MEP
from models.project_model import ProjectInfo
from ui.components.workflow_status import _compute_sigs_light

ROOT = Path(__file__).resolve().parents[1]


def test_dot73_standalone_4story_townhouse_electrical_full_pass() -> None:
    """Nhà phố 4 tầng 5x16m chạy độc lập: 3 pha tự động, cân pha tốt, toàn bộ 7 cổng QA PASS."""
    mep_in = build_mep_input_standalone(
        project_name="Nhà phố 4 tầng MEP",
        width_m=5.0,
        length_m=16.0,
        num_stories=4,
    )
    res = design_electrical_system(mep_in)

    assert res.overall_ok is True, f"QA FAIL: {[c for c in res.qa_checks if c['status'] != 'PASS']}"
    assert len(res.qa_checks) == 7
    assert res.phase_mode == "3P"
    assert res.phase_imbalance_pct <= 12.0
    assert res.max_total_vdrop_lighting_pct <= 3.0
    assert res.max_total_vdrop_power_pct <= 5.0
    assert res.total_fixtures >= 20
    assert res.total_sockets >= 10
    assert res.total_switches >= 8
    assert res.grounding.grounding_ok is True
    assert res.grounding.r_ground_ohm <= 4.0

    # Kiểm tra toàn bộ lộ ẩm ướt bắt buộc dùng RCBO 30mA
    all_circuits = [c for p in res.db_panels for c in p.circuits] + res.msb_panel.circuits
    wet_circuits = [c for c in all_circuits if c.rcbo_required]
    assert len(wet_circuits) >= 5
    for wc in wet_circuits:
        assert wc.breaker_type == "RCBO"
        assert wc.rcd_ma == 30


def test_dot73_small_1story_house_selects_single_phase_auto() -> None:
    """Nhà cấp 4 (1 tầng) công suất nhỏ -> tự chọn nguồn 1 pha 220V."""
    mep_in = build_mep_input_standalone(
        project_name="Nhà 1 tầng",
        width_m=4.5,
        length_m=12.0,
        num_stories=1,
        voltage_mode="auto",
    )
    res = design_electrical_system(mep_in)
    assert res.overall_ok is True
    assert res.phase_mode == "1P"
    assert res.msb_panel.main_poles == "2P"
    assert all(c.phase == "L1" for p in res.db_panels for c in p.circuits)


def test_dot73_inherit_from_project_is_strictly_readonly_and_handles_basement_elevator() -> None:
    """Kế thừa từ ProjectInfo có hầm + thang máy: tuyệt đối không làm biến đổi model_sig/struct_sig Kết cấu."""
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.depth_m = 2.7
    info.elevator.enabled = True
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    sig_before = _compute_sigs_light(info, layers)
    mep_in = build_mep_input_from_project(info)
    sig_after = _compute_sigs_light(info, layers)

    assert sig_before == sig_after, "build_mep_input_from_project đã làm thay đổi chữ ký Kết cấu!"
    assert mep_in.source_mode == "from_structure"
    assert mep_in.has_basement is True
    assert mep_in.has_elevator is True
    assert any(r.room_type == "basement_garage" for r in mep_in.rooms)

    res = design_electrical_system(mep_in)
    assert res.overall_ok is True
    assert res.phase_mode == "3P"
    assert any(c.category == "elevator" and c.phase == "3P" for c in res.msb_panel.circuits)
    assert any(p.story_index == -1 for p in res.db_panels)


def test_dot73_high_resistivity_soil_auto_scales_grounding_rods() -> None:
    """Đất điện trở suất cao (250 Ohm.m) phải tự động tăng số cọc để đạt R_nd <= 4.0 Ohm."""
    g_low = design_grounding_system(soil_resistivity_ohm_m=60.0, main_phase_cable_mm2=16.0)
    g_high = design_grounding_system(soil_resistivity_ohm_m=250.0, main_phase_cable_mm2=25.0)

    assert g_low.grounding_ok is True
    assert g_high.grounding_ok is True
    assert g_high.num_rods > g_low.num_rods
    assert g_high.r_ground_ohm <= 4.0
    assert g_high.earth_cable_mm2 == 16.0


def test_dot73_mep_core_hygiene_no_streamlit_no_bom_no_silent_except() -> None:
    """Xác minh tầng core/mep/ sạch 100%: 0 import streamlit, 0 UTF-8 BOM, 0 except...pass."""
    assert WORKSPACE_BRANCH_MEP == "design_mep"
    assert len(MEP_WORKFLOW_MODULES) == 6

    mep_files = sorted((ROOT / "core" / "mep").glob("*.py"))
    assert len(mep_files) >= 6
    for fp in mep_files:
        raw = fp.read_bytes()
        assert not raw.startswith(bytes([0xEF, 0xBB, 0xBF])), f"BOM found in {fp}"
        text = raw.decode("utf-8")
        tree = ast.parse(text, filename=str(fp))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name != "streamlit" and not alias.name.startswith("streamlit."), f"streamlit import in {fp}"
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert mod != "streamlit" and not mod.startswith("streamlit."), f"streamlit import in {fp}"
            elif isinstance(node, ast.ExceptHandler):
                if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                    raise AssertionError(f"Silent except...pass in {fp}:{node.lineno}")
