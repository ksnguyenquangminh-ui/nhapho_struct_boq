"""Kiểm thử hồi quy Đợt 53A: Chuẩn hóa bản vẽ CAD .dxf theo TCVN 6084:2012."""

from __future__ import annotations

import io

import ezdxf

from exporters.cad_standards import (
    add_rebar_leader,
    add_slab_rebar_with_hooks,
    create_standard_dxf_doc,
    ensure_dimstyle,
    format_rebar_callout_tcvn,
    normalize_rebar_grade_tcvn,
    unicode_cad_text,
)
from exporters.dxf_primitives import _add_bar_callout_dxf, _setup_layers


def test_dot53a_rebar_callout_and_grade_tcvn6084_normalization():
    assert normalize_rebar_grade_tcvn("CI") == "CB240-T"
    assert normalize_rebar_grade_tcvn("A-III") == "CB400-V"
    assert normalize_rebar_grade_tcvn("cb400-v") == "CB400-V"

    assert unicode_cad_text("%%c10a150 + %%C12") == "Ø10a150 + Ø12"
    assert format_rebar_callout_tcvn("3d18") == "3Ø18"
    assert format_rebar_callout_tcvn("2 D 16 + 1d16") == "2Ø16 + 1Ø16"
    assert format_rebar_callout_tcvn("%%c8 a 100 / 200") == "Ø8a100/200"
    assert format_rebar_callout_tcvn("D10 @ 150") == "Ø10a150"
    assert format_rebar_callout_tcvn("3Ø18", use_dxf_diam_code=True) == "3%%c18"
    # Không biến dạng ký hiệu chiều dày sàn/bể D100/D120/D200 hay tên dầm D1
    assert format_rebar_callout_tcvn("SÀN D120 | ĐÁY BỂ D200: 2 LỚP d10a150") == "SÀN D120 | ĐÁY BỂ D200: 2 LỚP Ø10a150"
    assert format_rebar_callout_tcvn("DẦM D1 (200x400)") == "DẦM D1 (200x400)"


def test_dot53a_leader_dot_tick45_shelf_and_dim_lineweights():
    doc = create_standard_dxf_doc(scales=(25, 50))
    msp = doc.modelspace()

    ds_name = ensure_dimstyle(doc, 25)
    ds = doc.dimstyles.get(ds_name)
    assert int(ds.dxf.dimlwd) == 13
    assert int(ds.dxf.dimlwe) == 13

    # Leader dạng chấm tròn (mặt cắt ngang) + thanh đỡ chữ
    add_rebar_leader(msp, 100.0, 100.0, 350.0, 220.0, "01", "3d18", scale=25.0, anchor_style="dot")
    # Leader dạng gạch chéo 45° (mặt bằng / khai triển dọc)
    add_rebar_leader(msp, 500.0, 100.0, 750.0, 220.0, "02", "d8 a 100/200", scale=25.0, anchor_style="tick45")

    texts = [e.dxf.text for e in msp.query("TEXT")]
    assert "3Ø18" in texts
    assert "Ø8a100/200" in texts

    # Gạch chéo 45° vẽ trên layer KC_THEP_CHU
    tick_lines = [e for e in msp.query("LINE") if e.dxf.layer == "KC_THEP_CHU"]
    assert len(tick_lines) == 1
    p0, p1 = tick_lines[0].dxf.start, tick_lines[0].dxf.end
    assert abs((p1.x - p0.x) - (p1.y - p0.y)) < 1e-6

    # Đường dẫn + thanh chân đỡ chữ trên KC_DIM (2 leader * 2 đoạn = 4 đoạn)
    dim_lines = [e for e in msp.query("LINE") if e.dxf.layer == "KC_DIM"]
    assert len(dim_lines) >= 4


def test_dot53a_slab_rebar_hooks_orientation_bottom_vs_top():
    doc = create_standard_dxf_doc(scales=(50,))
    msp = doc.modelspace()

    # Thanh ngang: BOTTOM móc lên (+y), TOP móc xuống (-y)
    pts_bot_h = add_slab_rebar_with_hooks(msp, (0.0, 1000.0), (4000.0, 1000.0), layer_kind="BOTTOM", hook_len_mm=130.0)
    pts_top_h = add_slab_rebar_with_hooks(msp, (0.0, 2000.0), (4000.0, 2000.0), layer_kind="TOP", hook_len_mm=130.0)
    assert pts_bot_h[0][1] > pts_bot_h[1][1]
    assert pts_top_h[0][1] < pts_top_h[1][1]

    # Thanh đứng: BOTTOM móc sang phải (+x), TOP móc sang trái (-x)
    pts_bot_v = add_slab_rebar_with_hooks(msp, (1000.0, 0.0), (1000.0, 4000.0), layer_kind="BOTTOM", hook_len_mm=130.0)
    pts_top_v = add_slab_rebar_with_hooks(msp, (2000.0, 0.0), (2000.0, 4000.0), layer_kind="TOP", hook_len_mm=130.0)
    assert pts_bot_v[0][0] > pts_bot_v[1][0]
    assert pts_top_v[0][0] < pts_top_v[1][0]


def test_dot53a_dxf_primitives_tcvn_dim_archtick_and_bar_callout():
    doc = ezdxf.new("R2010")
    _setup_layers(doc)
    ds = doc.dimstyles.get("TCVN_DIM")
    assert int(ds.dxf.dimtad) == 1
    assert "ARCHTICK" in str(ds.dxf.dimblk).upper()

    msp = doc.modelspace()
    _add_bar_callout_dxf(msp, 0.0, 0.0, 300.0, 300.0, "01", "3Ø18", r=95.0, anchor_style="tick45")
    rebar_lines = [e for e in msp.query("LINE") if e.dxf.layer == "REBAR"]
    callout_lines = [e for e in msp.query("LINE") if e.dxf.layer == "CALLOUT"]
    assert len(rebar_lines) == 1
    assert len(callout_lines) == 2  # 1 đoạn dẫn dừng biên + 1 đoạn chân đỡ chữ
    buf = io.StringIO()
    doc.write(buf)
    assert len(buf.getvalue()) > 2000
