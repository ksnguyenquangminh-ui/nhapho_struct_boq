"""Kiểm thử Đợt 16: Chống kẹt đá & tự tách 2 lớp thép tính lại h0 (TCVN 5574 §10.3.1) + Bản vẽ AutoCAD DXF thi công."""

import io

import ezdxf

from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.rebar_spacing_check import check_beam_rebar_layout_tcvn, check_column_rebar_layout_tcvn
from core.design.rebar_user_check import apply_user_beam_override, apply_user_column_override
from exporters.dxf_sketch_exporter import (
    export_per_story_dxf_sheets_map,
    export_sketches_to_dxf_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_dot16_beam_spacing_auto_split_2layers_and_h0_recalc():
    """4Ø20 trên dầm b=200 không đủ khe hở t0 xếp 1 hàng -> tự tách 2 lớp và giảm h0 thực tế khi kiểm tra uốn."""
    chk_1l = check_beam_rebar_layout_tcvn(200, 400, main_count=2, main_diam_mm=18, is_top=True)
    assert chk_1l.layers_used == 1
    assert chk_1l.spacing_ok is True
    assert chk_1l.h0_eff_mm > 350.0

    # 4Ø20 trên b=200: avail_w = 200 - 2*(25+8) = 134mm; 4*20=80 -> clear=54/3=18mm < 30mm -> tự tách 2+2 lớp
    chk_2l = check_beam_rebar_layout_tcvn(200, 400, main_count=4, main_diam_mm=20, is_top=True)
    assert chk_2l.layers_used == 2
    assert chk_2l.auto_split_2layers is True
    assert chk_2l.spacing_ok is True
    assert chk_2l.h0_eff_mm < chk_1l.h0_eff_mm - 20.0  # Trọng tâm dịch sâu vào trong -> h0 giảm rõ rệt

    # Kiểm tra trực tiếp trong design_beam & apply_user_beam_override
    bm = design_beam(
        beam_id="DC-1", story_name="Tầng 1", span_m=5.0, b_mm=200, h_mm=400,
        M_left_neg_kNm=110.0, M_mid_pos_kNm=75.0, M_right_neg_kNm=110.0, V_max_kN=95.0,
        concrete_grade="B25", main_rebar_grade="CB400-V", stirrup_rebar_grade="CB240-T",
    )
    assert bm.top_left.h0_eff_mm > 0.0
    assert bm.top_left.clear_spacing_mm >= 30.0

    rec = bm.to_dict()
    rep = apply_user_beam_override(
        rec,
        top_left=(4, 20, 0, 0),
        bot_mid=(3, 18, 0, 0),
        top_right=(4, 20, 0, 0),
        stirrup_d=8, stirrup_s_sup=100, stirrup_s_mid=200, n_legs=2,
        concrete_grade="B25", main_rebar_grade="CB400-V", stirrup_rebar_grade="CB240-T",
    )
    assert rec["top_left"]["rebar_layers"] == 2
    assert "2 lớp" in rec["top_left"]["rebar_label"]
    assert rec["top_left"]["h0_eff_mm"] == chk_2l.h0_eff_mm
    assert rep["passed"] is True


def test_dot16_column_spacing_check_prevents_aggregate_congestion():
    """Kiểm tra khoảng hở chống kẹt đá cốt thép cột theo TCVN 5574:2018 §10.3.1."""
    ok_sp = check_column_rebar_layout_tcvn(200, 300, n_bars=4, diam_mm=16)
    assert ok_sp.spacing_ok is True
    assert ok_sp.min_clear_mm >= 50.0

    # Cột 200x200 (cover=25mm, đai Ø8) đặt 8Ø25: avail=134mm, 3 thanh/cạnh -> (134 - 75)/2 = 29.5mm < 30mm -> báo kẹt đá
    bad_sp = check_column_rebar_layout_tcvn(200, 200, n_bars=8, diam_mm=25)
    assert bad_sp.spacing_ok is False
    assert "Kẹt đá" in bad_sp.note

    col = design_column("C1", "Tầng 1", 3.4, 200, 200, [(300.0, 20.0)], "B25", "CB400-V")
    assert col.spacing_ok is True and col.clear_spacing_mm >= 30.0
    rec_c = col.to_dict()
    rep_c = apply_user_column_override(rec_c, rebar_count=8, rebar_diam_mm=25, stirrup_d=8, stirrup_s_sup=100, stirrup_s_mid=200, concrete_grade="B25", main_rebar_grade="CB400-V")
    assert rep_c["passed"] is False
    assert rec_c["spacing_ok"] is False


def test_dot16_dxf_shop_drawings_layers_true_dims_and_kc_dm_sheet():
    """Bản vẽ AutoCAD DXF đủ 100% layer khai báo, mặt cắt dầm/cột ghi đúng dim thật (không nhân 3x) & có tờ KC-DM."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    bm = design_beam(
        beam_id="DC-1", story_name="Tầng 1", span_m=4.5, b_mm=200, h_mm=400,
        M_left_neg_kNm=70.0, M_mid_pos_kNm=55.0, M_right_neg_kNm=65.0, V_max_kN=75.0,
        concrete_grade="B25", main_rebar_grade="CB400-V", stirrup_rebar_grade="CB240-T",
    )
    col = design_column("C1-T1", "Tầng 1", 3.4, 200, 300, [(450.0, 25.0)], "B25", "CB400-V")
    res.beam_results = [bm.to_dict()]
    res.column_results = [col.to_dict()]

    # 1. Kiểm tra file tổng hợp + mọi layer được sử dụng đều có khai báo trong bảng doc.layers
    dxf_bytes = export_sketches_to_dxf_bytes(info, res, include_per_story_sheets=True, paper_size="A3")
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    defined_layers = {ly.dxf.name for ly in doc.layers}
    used_layers = {e.dxf.layer for e in doc.modelspace()}
    assert used_layers.issubset(defined_layers), f"Các layer chưa khai báo: {used_layers - defined_layers}"
    assert "TCVN_STYLE" in doc.styles
    assert "TCVN_DIM" in doc.dimstyles

    # Dim trên mặt cắt Dầm 200x400 phải hiển thị đúng '200' và '400' (không bị lỗi nhân scale 3x thành '600'/'1200')
    dim_texts = [e.dxf.text for e in doc.modelspace().query("TEXT") if e.dxf.layer == "DIM"]
    assert "200" in dim_texts and "400" in dim_texts
    assert "1200" not in dim_texts

    # 2. Kiểm tra tờ mới KC-DM_ChiTiet_Dam_Cot.dxf gồm mặt cắt dọc, 3 ký hiệu 1-1/2-2/3-3, trụ cột liên tầng & hình dáng BBS
    sheets = export_per_story_dxf_sheets_map(info, res, paper_size="A3")
    assert "KC-DM_ChiTiet_Dam_Cot.dxf" in sheets
    dm_doc = ezdxf.read(io.StringIO(sheets["KC-DM_ChiTiet_Dam_Cot.dxf"].decode("utf-8")))
    dm_texts = "\n".join(e.dxf.text for e in dm_doc.modelspace().query("TEXT"))
    assert "1-1" in dm_texts and "2-2" in dm_texts and "3-3" in dm_texts
    assert "CHI TIET COT LIEN TANG TU MONG DEN MAI" in dm_texts
    assert "NOI l_lap=" in dm_texts
    assert "HINH DANG" in dm_texts
