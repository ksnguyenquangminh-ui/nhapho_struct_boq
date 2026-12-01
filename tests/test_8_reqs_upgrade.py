"""Kiểm thử hồi quy cho 8 yêu cầu nâng cấp: Tầng hầm P1, Click-guard/Scroll, Cầu thang CAD TCVN, Bước 4 tinh gọn & Kiểm toán Hầm."""

from __future__ import annotations

import streamlit as st

from core.design.stair_design import design_staircase
from core.loads.dead_live_load import get_default_finishing_layers
from models.geometry_model import BuildingGeometry
from models.project_model import PlantedColumnConfig, ProjectInfo
from models.result_model import ProjectResults
from ui.components.rebar_drawings_2d import (
    plot_basement_rebar_plan_2d,
    plot_basement_section_2d,
    plot_stair_rebar_plan_2d,
    plot_stair_section_2d,
)
from ui.pages.p1_project_setup import _build_p1_project_info_payload
from ui.pages.p4_rebar_design import _run_all_step4_design
from utils.calc_notes import build_aux_calc_memo
from utils.plotting_plans import plot_master_grid_elevation, plot_master_grid_plan


def test_req1_basement_in_p1_payload_and_master_grid_drawings() -> None:
    """Mục 1: Bật/tắt Tầng hầm ở Tab Thông tin dự án đổi payload và hiển thị trên Mặt bằng + Cao độ mặt đứng."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    p_off = _build_p1_project_info_payload(info)
    assert p_off["basement_proj"]["enabled"] is False

    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.6
    info.basement.buried_depth_m = 1.8
    p_on = _build_p1_project_info_payload(info)
    assert p_on["basement_proj"]["enabled"] is True
    assert p_on != p_off

    fig_plan = plot_master_grid_plan(info, dark_bg=True)
    fig_elev = plot_master_grid_elevation(info, direction="Y", dark_bg=True)
    assert "Bán hầm" in str(fig_plan.layout.title.text)
    assert "Bán hầm" in str(fig_elev.layout.title.text)
    assert float(fig_elev.layout.yaxis.range[0]) < -2.9


def test_req5_stair_cad_tcvn_rebar_plan_and_section_all_5_types() -> None:
    """Mục 5: Bản vẽ Mặt bằng kết cấu thép Cầu thang & Mặt cắt dọc 1-1 chuẩn CAD TCVN chạy sạch cho cả 5 dạng thang."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    for stype in ("2_ve_chu_U", "1_ve_thang", "2_ve_chu_L", "3_ve_chu_U", "ban_gap_khuc"):
        r = design_staircase(
            stair_id="CT-1",
            story_name="Tầng 1",
            story_height_m=3.4,
            total_steps=21,
            step_tread_mm=260,
            flight_width_m=1.05,
            landing_width_m=1.10,
            stairwell_width_m=2.30,
            waist_thickness_mm=120,
            concrete_grade="B25",
            slab_rebar_grade="CB300-V",
            main_rebar_grade="CB400-V",
            stirrup_rebar_grade="CB240-T",
            stair_type_code=stype,
        ).to_dict()
        fig_plan = plot_stair_rebar_plan_2d(info, r, dark_bg=True)
        fig_sec = plot_stair_section_2d(info, r, dark_bg=True)
        assert len(fig_plan.data) >= 2
        assert len(fig_sec.data) >= 3
        assert "Mặt bằng Kết cấu & Cốt thép" in str(fig_plan.layout.title.text)
        assert "Mặt cắt dọc 1-1" in str(fig_sec.layout.title.text)


def test_req6_7_8_step4_only_designs_basement_with_real_superstructure_loads_and_drawings(monkeypatch) -> None:
    """Mục 6, 7, 8: Bước 4 bỏ Lanh tô/Bể ngầm/Thép thang máy/Dầm chuyển; Tầng hầm nhận tải thực từ FEM + bản vẽ MB/MC + thuyết minh chi tiết."""
    class _FakeSS(dict):
        def __getattr__(self, name):
            try:
                return self[name]
            except KeyError as exc:
                raise AttributeError(name) from exc

        def __setattr__(self, name, value):
            self[name] = value

    fake_ss = _FakeSS()
    fake_ss["slab_layers"] = get_default_finishing_layers()
    monkeypatch.setattr(st, "session_state", fake_ss)

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.elevator.enabled = True
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.clear_height_m = 2.6
    info.basement.buried_depth_m = 2.6
    info.basement.water_table_depth_m = 1.2
    info.planted_columns = [PlantedColumnConfig(col_id="CC-1", enabled=True)]

    geom = BuildingGeometry()
    results = ProjectResults(aux_results=[{"kind": "lintel"}, {"kind": "tank"}])

    _run_all_step4_design(info, geom, results, ver=0)

    kinds = [x.get("kind") for x in results.aux_results]
    assert kinds == ["basement"]

    bm = results.aux_results[0]
    assert "FEM Bước 3" in str(bm.get("superstructure_load_source", ""))
    assert float(bm["superstructure_dead_std_kN"]) > 100.0
    assert float(bm["total_building_N_des_kN"]) > 100.0
    assert float(bm["wall_R_top_des_kN_m"]) > 0.0
    assert float(bm["wall_As_outer_prov_mm2_m"]) >= float(bm["wall_As_outer_req_mm2_m"])
    assert float(bm["slab_As_prov_mm2_m"]) >= float(bm["slab_As_req_mm2_m"])

    memo = build_aux_calc_memo(info, bm)
    assert "Tường chắn đất BTCT" in memo
    assert "PVC Waterstop" in memo
    assert "chọc thủng" in memo.lower()

    fig_bm_plan = plot_basement_rebar_plan_2d(info, bm, dark_bg=True)
    fig_bm_sec = plot_basement_section_2d(info, bm, dark_bg=True)
    assert len(fig_bm_plan.data) >= 3
    assert len(fig_bm_sec.data) >= 5
    assert "Mặt cắt đứng A-A" in str(fig_bm_sec.layout.title.text)
