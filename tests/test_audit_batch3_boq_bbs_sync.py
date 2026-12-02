"""Kiểm thử hồi quy Đợt 3 — Đồng bộ 100% BOQ, Đào đắp, Sàn Nắp hầm & BBS cho Tầng hầm / Bán hầm."""

from __future__ import annotations

import math

from core.boq import BOQSettings, get_effective_neck_height_m, get_ground_slab_boq_details
from core.boq.boq_aggregator import aggregate_project_boq
from core.boq.earthwork_boq import calc_earthwork_boq
from core.design.basement_design import design_basement_system
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_batch3_basement_columns_boq_uses_clear_height_ch_sections_and_step4_rebar():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.soil.foundation_neck_height_m = 1.0
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.clear_height_m = 2.80
    info.basement.buried_depth_m = 2.80
    info.basement.bottom_slab_mm = 350

    # Đặt tiết diện riêng to hơn cho tất cả cột hầm CH-... (300×400 vs T1 200×300)
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            info.set_basement_column_section_mm(f"{xl}-{yl}", 300, 400)

    assert math.isclose(get_effective_neck_height_m(info), 2.80, abs_tol=1e-3)

    # Giả lập kết quả Bước 4 có thép cột hầm CH-... là 6Ø20
    res = ProjectResults()
    res.neck_column_results = [
        {
            "col_id": f"CH-{xl}-{yl}",
            "axis_label": f"{xl}-{yl}",
            "story_name": "Tầng hầm",
            "b_mm": 300,
            "h_mm": 400,
            "rebar_count": 6,
            "rebar_diam_mm": 20,
            "stirrup_label": "Ø8a100",
        }
        for xl in info.grid.x_labels
        for yl in info.grid.y_labels
    ]
    boq = aggregate_project_boq(info, res, BOQSettings())

    n_cols = len(info.grid.x_labels) * len(info.grid.y_labels)
    expected_ch_vol = round(n_cols * 0.30 * 0.40 * 2.80, 3)

    ch_conc = next(it for it in boq.concrete_items if "Cột Tầng hầm" in it.element_name)
    assert math.isclose(ch_conc.net_qty, expected_ch_vol, abs_tol=0.05)
    assert "300×400" in ch_conc.element_name

    ch_fw = next(it for it in boq.formwork_items if "Cột Tầng hầm" in it.element_name)
    expected_ch_fw = round(n_cols * 2.0 * (0.30 + 0.40) * 2.80, 2)
    assert math.isclose(ch_fw.net_qty, expected_ch_fw, abs_tol=0.1)

    ch_rb = next(it for it in boq.rebar_items if "Cột Tầng hầm" in it.element_name)
    assert "6Ø20" in ch_rb.element_name
    assert ch_rb.net_qty > 500.0


def test_batch3_earthwork_eliminates_foundation_and_plinth_overlap_with_basement_pit():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.basement.enabled = True
    info.basement.mode = "ham_chim"
    info.basement.clear_height_m = 2.80
    info.basement.buried_depth_m = 2.80
    info.basement.bottom_slab_mm = 350

    bm_res = design_basement_system(info)
    res_bm = ProjectResults(aux_results=[bm_res.to_dict()])

    ew_items, ew_sum = calc_earthwork_boq(info, res_bm, BOQSettings(), submerged_concrete_m3=15.0)
    # Không được sinh hạng mục "Đào rãnh đà kiềng" lơ lửng trên không gian hầm
    assert not any(it.element_name == "Đào rãnh đà kiềng" for it in ew_items)
    # Đào hố móng chỉ là đào cục bộ dưới đáy hầm (nhỏ hơn nhiều so với đào hố tầng hầm)
    fnd_exc = next(it for it in ew_items if "Đào đất hố móng cục bộ dưới đáy hầm" in it.element_name)
    bm_exc = next(it for it in ew_items if "Đào đất hố Bán hầm / Tầng hầm" in it.element_name)
    assert fnd_exc.net_qty < bm_exc.net_qty * 0.45
    assert ew_sum["total_excavation_m3"] > bm_exc.net_qty


def test_batch3_basement_forces_structural_ground_slab_and_syncs_bbs_ch_columns():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.50
    info.basement.buried_depth_m = 1.60
    info.basement.bottom_slab_mm = 300
    info.set_basement_column_section_mm("A-1", 300, 450)

    # Sàn cốt ±0.00 tự động ép về Sàn BTCT chịu lực (Nắp hầm)
    gs = get_ground_slab_boq_details(info)
    assert gs["has_ground_slab"] is True
    assert gs["is_structural"] is True
    assert gs["concrete_m3"] > 5.0
    assert gs["formwork_m2"] > 40.0

    # BBS có đủ thép dọc & thép đai Cột Bán hầm (CH-A-1) đúng chiều cao & tiết diện
    res = ProjectResults(
        foundation_results=[
            {
                "foundation_id": "M1",
                "axis_id": "A-1",
                "foundation_type": "Móng đơn",
                "L_m": 1.6,
                "B_m": 1.4,
                "H_m": 0.6,
                "rebar_x_label": "Ø12a150",
                "rebar_y_label": "Ø12a150",
            }
        ],
        neck_column_results=[
            {
                "col_id": "CH-A-1",
                "axis_label": "A-1",
                "story_name": "Bán hầm",
                "b_mm": 300,
                "h_mm": 450,
                "rebar_count": 6,
                "rebar_diam_mm": 18,
                "stirrup_label": "Ø8a120",
            }
        ],
    )
    bbs = generate_project_bbs_items(info, res)
    ch_main = [it for it in bbs if "Cột Bán hầm CH-A-1" in it.element_name and "Thép dọc" in it.position_note]
    ch_stir = [it for it in bbs if "Cột Bán hầm CH-A-1" in it.element_name and "Thép đai" in it.position_note]
    assert len(ch_main) == 1
    assert len(ch_stir) == 1
    assert ch_main[0].diameter_mm == 18
    assert ch_main[0].bars_per_element == 6
    assert ch_main[0].bar_length_mm >= 3500
