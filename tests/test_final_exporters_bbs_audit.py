"""Kiểm thử độc lập đợt cuối: core/boq/__init__, BBS không cộng đúp 80d, DXF/Word/Excel Exporters."""

import io

import ezdxf
from openpyxl import load_workbook

from core.boq import BOQSettings, get_effective_foundations, get_story_beams_detailed, get_story_slabs_detailed
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.aux_elements import design_underground_tank
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from core.design.rebar_user_check import apply_user_beam_override, apply_user_slab_override
from core.design.stair_design import design_staircase
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_final_boq_init_overrides_stair_and_foundations():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.pile_length_m = 16.0
    info.stairwell.enabled = True
    info.stairwell.full_bay = True
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 2
    info.ensure_story_layouts()

    res = ProjectResults()
    # 1. Ô cầu thang chiếm trọn ô phải bị loại khỏi get_story_slabs_detailed khi chưa chạy Bước 4
    slabs_t1, _ = get_story_slabs_detailed(info, info.stories[0], res)
    assert all(p["panel_id"] != f"Bay-{info.stairwell.bay_ix}-{info.stairwell.bay_iy}" for p in slabs_t1)

    # 2. get_effective_foundations phải đọc đúng pile_length_m = 16.0m từ info.soil
    fnds = get_effective_foundations(info, res)
    assert fnds and all(f["pile_length_m"] == 16.0 for f in fnds)

    # 3. get_story_beams_detailed phải đọc đúng đai tự chọn từ rebar_user_check (diam_mm, s_sup_mm, s_mid_mm)
    bm0 = {
        "beam_id": "DC-A(1-2)-T1", "story_name": info.stories[0].name, "b_mm": 200, "h_mm": 400,
        "top_left": {"moment_kNm": 25.0, "As_req_mm2": 200.0},
        "bot_mid": {"moment_kNm": 25.0, "As_req_mm2": 200.0},
        "top_right": {"moment_kNm": 25.0, "As_req_mm2": 200.0},
        "shear": {"V_max_kN": 40.0, "stirrup_diam_mm": 6, "s_support_mm": 150, "s_midspan_mm": 200, "legs": 2},
    }
    apply_user_beam_override(bm0, (2, 16, 0, 0), (2, 16, 0, 0), (2, 16, 0, 0), 10, 100, 150, 2, "B25", "CB400-V", "CB240-T")
    res.beam_results = [bm0]
    bms_det = get_story_beams_detailed(info, info.stories[0], 0, res, BOQSettings())
    m_b = next(x for x in bms_det if x["beam_id"] == "DC-A(1-2)-T1")
    assert (m_b["stirrup_d"], m_b["s_sup_mm"], m_b["s_mid_mm"]) == (10, 100, 150)


def test_final_bbs_no_strip_y_tiebeam_no_double_lap_and_reads_overrides():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng băng"
    info.stairwell.enabled = True
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 2
    info.ensure_story_layouts()

    res = ProjectResults()
    # Sàn người dùng tự đổi sang Ø12a125 (giữ diameter_mm cũ = 10 để kiểm tra BBS đọc đúng label/diam_mm)
    sl = {
        "panel_id": "S1", "full_panel_id": "S1-T1", "story_name": info.stories[0].name,
        "lx_m": 4.2, "ly_m": 4.5, "thickness_mm": 120, "slab_type": "Sàn 2 phương",
        "bot_short": {"diameter_mm": 10, "spacing_mm": 150, "As_req_mm2_m": 300.0, "M_kNm": 6.0},
        "bot_long": {"diameter_mm": 10, "spacing_mm": 150, "As_req_mm2_m": 250.0, "M_kNm": 5.0},
        "top_short": {"diameter_mm": 10, "spacing_mm": 150, "As_req_mm2_m": 300.0, "M_kNm": 6.0},
        "top_long": {"diameter_mm": 10, "spacing_mm": 150, "As_req_mm2_m": 250.0, "M_kNm": 5.0},
    }
    apply_user_slab_override(sl, {"bot_short": (12, 125), "bot_long": (12, 150), "top_short": (12, 125), "top_long": (12, 150)}, "B25", "CB300-V")
    res.slab_results = [sl]

    # Cầu thang 3 tầng (start=0, end=2 -> 3 tầng)
    res.stair_results = [
        design_staircase("THANG-1", "Trệt -> Lầu 2", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T").to_dict()
    ]

    # Bể ngầm tách đáy Ø12 & nắp Ø14
    tk = design_underground_tank("BE-1", "Bể tự hoại", 2.6, 1.6, 1.6, 200, 200, 150, 0.8).to_dict()
    tk["kind"] = "tank"
    tk["wall_rebar_label"] = "Ø10a150 (2 lớp)"
    tk["bottom_rebar_label"] = "Ø12a150 (2 lớp)"
    tk["top_rebar_label"] = "Ø14a150 (2 lớp)"
    res.aux_results = [tk]

    # Móng băng dài 16.5m (> 11.7m): kiểm tra không cộng đúp nối chồng 80d
    res.foundation_results = [{
        "foundation_id": "MB-Trục 1", "foundation_type": "Móng băng", "axis_id": "Trục 1",
        "L_m": 16.5, "B_m": 1.4, "H_m": 0.45, "beam_b_mm": 300, "beam_h_mm": 600,
        "rebar_x_label": "Ø12a150", "rebar_y_label": "Ø10a200", "extra_beam_rebar": "Trên 3Ø18 | Dưới 3Ø18 | Đai Ø8a150",
    }]

    items = generate_project_bbs_items(info, res)
    # 1. Không sinh đà kiềng phương Y khi dùng Móng băng
    assert not any("Đà kiềng phương Y" in it.element_name for it in items)
    # 2. Thanh dọc móng băng dài 16.5m không bị cộng trước 40d (a == 16400mm), để optimize_rebar_cutting cộng 1 lần duy nhất
    mb_long = [it for it in items if "Dầm móng băng" in it.position_note and it.diameter_mm == 18]
    assert mb_long and mb_long[0].dims_mm["a"] == 16400
    # 3. Cầu thang tính đúng 3 tầng
    assert any("3 tầng" in it.element_name for it in items if it.component_group == "Cầu thang")
    # 4. Sàn đọc đúng thép Ø12 người dùng chọn
    assert any(it.component_group == "Bản sàn" and it.diameter_mm == 12 for it in items)
    # 5. Bể ngầm tách đủ 3 đường kính Ø10 (thành), Ø12 (đáy), Ø14 (nắp)
    tank_diams = {it.diameter_mm for it in items if "Bể tự hoại" in it.element_name}
    assert {10, 12, 14}.issubset(tank_diams)

    cut = optimize_rebar_cutting(items)
    assert cut["totals"]["purchase_kg"] >= cut["totals"]["design_kg"] > 0.0


def test_final_dxf_6piles_10bars_excel_formula_and_word_export():
    info = ProjectInfo()
    info.soil.foundation_type = "Móng cọc ép"
    info.ensure_story_layouts()
    res = ProjectResults()
    col_d = design_column(
        "C1-A-T1", info.stories[0].name, 3.8, 250, 400,
        [(600.0, 45.0)], "B25", "CB400-V",
    ).to_dict()
    col_d["rebar_count"] = 10
    col_d["rebar_diam_mm"] = 18
    col_d["rebar_label"] = "10Ø18"
    res.column_results = [col_d]

    fnd_d = design_pile_cap(
        "DC-1-A", "1-A", 1000.0, 1200.0, 60.0, 250, 400,
        250, 350.0, 1.5, "B25", "CB400-V", 12.0,
    ).to_dict()
    fnd_d["pile_count"] = 6
    res.foundation_results = [fnd_d]

    cfg = BOQSettings(tie_beam_b_mm=250, tie_beam_h_mm=400, tie_beam_rebar_diam_mm=18)
    dxf_bytes = export_sketches_to_dxf_bytes(info, res, boq_settings=cfg)
    doc_dxf = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    # Cột 10 thanh phải sinh đủ 10 đường tròn thép trên layer REBAR
    col_circles = [e for e in doc_dxf.modelspace() if e.dxftype() == "CIRCLE" and e.dxf.layer == "REBAR"]
    assert len(col_circles) >= 10

    # Excel Sheet 2 phải dùng công thức động =IF($F$...) cho cột Tỷ trọng (%)
    rep = aggregate_project_boq(info, res, cfg)
    xls_bytes = export_boq_to_excel_bytes(info, rep)
    wb = load_workbook(io.BytesIO(xls_bytes))
    ws2 = wb["02_Dat_hang_Thep"]
    assert str(ws2["G4"].value).startswith("=IF($F$")

    # Word xuất sạch không lỗi khi truyền boq_settings
    word_bytes = export_report_to_word_bytes(info, res, rep, boq_settings=cfg)
    assert len(word_bytes) > 10000
