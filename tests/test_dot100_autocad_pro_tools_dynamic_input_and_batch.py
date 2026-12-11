"""Kiểm thử hồi quy Đợt 100:
- Phép toán AutoCAD Pro: Dynamic Input (`mm` & `@ΔX,ΔY`), Offset, Trim/Extend, Split dầm (`core/geometry/cad_edit_ops.py`).
- Frontend CAD Pro (`cad_autocad_pro.js` + `index.html` + 3 layer): Window/Crossing marquee, Batch Inspector, Match Properties (MA), Offset (O), Trim/Extend (TR/EX), Split (BR), Dynamic Input.
"""

from __future__ import annotations

from pathlib import Path

from core.geometry.cad_edit_ops import (
    offset_beam_segment,
    parse_dynamic_input_vector_m,
    split_beam_segment,
    trim_or_extend_beam_segment,
)

ROOT = Path(__file__).resolve().parent.parent


def test_dot100_dynamic_input_offset_trim_extend_and_split_math() -> None:
    v_rel = parse_dynamic_input_vector_m("@2400,-1200", (0.0, 0.0), (1.0, 1.0), ortho=False)
    assert v_rel == (2.4, -1.2)
    v_len = parse_dynamic_input_vector_m("1500", (0.0, 0.0), (0.2, 2.0), ortho=True)
    assert v_len == (0.0, 1.5)

    off = offset_beam_segment(0.0, 0.0, 4.5, 0.0, 1800, (2.0, 1.0))
    assert off == (0.0, 1.8, 4.5, 1.8)

    other_bms = [(0.0, 0.0, 0.0, 5.0), (4.5, 0.0, 4.5, 5.0)]
    res_ext = trim_or_extend_beam_segment((0.5, 2.0, 4.5, 2.0), (0.6, 2.0), other_bms)
    assert res_ext is not None and res_ext["op"] == "extend"
    assert res_ext["coords"] == (0.0, 2.0, 4.5, 2.0)

    res_trim = trim_or_extend_beam_segment((-0.8, 2.0, 4.5, 2.0), (-0.7, 2.0), other_bms)
    assert res_trim is not None and res_trim["op"] == "trim"
    assert res_trim["coords"] == (0.0, 2.0, 4.5, 2.0)

    pieces = split_beam_segment((0.0, 2.0, 4.5, 2.0), (2.2, 2.0), [(2.25, 0.0, 2.25, 4.0)])
    assert pieces is not None and len(pieces) == 2
    assert pieces[0] == (0.0, 2.0, 2.25, 2.0)
    assert pieces[1] == (2.25, 2.0, 4.5, 2.0)


def test_dot100_frontend_autocad_pro_assets_wired_cleanly() -> None:
    pro_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_autocad_pro.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    col_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_columns.js").read_text(encoding="utf-8")
    beam_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    slab_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")

    for tok in (
        "parseDynamicInputVectorM",
        "selectByMarquee",
        "applyMatchProperties",
        "computeOffsetBeamCoords",
        "trimOrExtendBeam",
        "splitBeamAtClick",
        "renderBatchInspector",
        "cad-marquee-box",
        "cad-offset-preview",
        "cad-dyn-badge",
    ):
        assert tok in pro_js, f"Thiếu '{tok}' trong cad_autocad_pro.js"

    for tok in (
        "cad_autocad_pro.js",
        "btnToolMatch",
        "btnToolOffset",
        "btnToolTrimExt",
        "btnToolSplit",
        "inpOffsetMm",
        "multiSelectedIds",
        "dynInput",
        'cmd === "MA"',
        "commitDrawnBeamToPoint",
        "pushSlabPolyPoint",
    ):
        assert tok in index_html, f"Thiếu '{tok}' trong index.html"

    for name, src in (("layer_columns.js", col_js), ("layer_beams.js", beam_js), ("layer_slabs.js", slab_js)):
        assert "CadAutoCadPro" in src, f"{name} chưa tích hợp CadAutoCadPro"
        assert "multiSelectedIds" in src, f"{name} chưa highlight đa chọn"
