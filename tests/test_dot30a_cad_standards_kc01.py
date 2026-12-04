"""Bộ kiểm định Đợt 30A: Lõi đồ họa CAD (exporters/cad_standards.py) & Tờ KC-01 (dxf_sheet_kc01_notes.py)."""

import io

import ezdxf

from exporters.cad_standards import (
    A3SheetManager,
    FONT_BOLD_STYLE,
    FONT_REGULAR_STYLE,
    STANDARD_BLOCK_NAMES,
    STANDARD_LAYERS,
    add_dim_chain,
    add_rebar_leader,
    compute_dim_chain_text_offsets,
    create_standard_dxf_doc,
    recommend_plan_scale,
    resolve_vertical_label_collisions,
)
from exporters.dxf_sheet_kc01_notes import export_kc01_general_notes_dxf_bytes
from exporters.dxf_sketch_exporter import export_kc01_general_notes_dxf_bytes as facade_export_kc01
from models.project_model import ProjectInfo


def test_dot30a_doc_standards_layers_fonts_dimstyles_and_blocks():
    doc = create_standard_dxf_doc()
    assert doc.header["$INSUNITS"] == 4
    assert doc.header["$MEASUREMENT"] == 1

    # 1. Font Tahoma Unicode
    assert FONT_REGULAR_STYLE in doc.styles
    assert FONT_BOLD_STYLE in doc.styles
    assert doc.styles.get(FONT_REGULAR_STYLE).dxf.font.lower() == "tahoma.ttf"
    assert doc.styles.get(FONT_BOLD_STYLE).dxf.font.lower() == "tahomabd.ttf"

    # 2. Đủ 12 Layer chuẩn + Lineweight + KC_DEFPOINTS No-plot
    assert len(STANDARD_LAYERS) == 12
    for name, color, _ltype, lw, is_plot in STANDARD_LAYERS:
        assert name in doc.layers
        ly = doc.layers.get(name)
        assert ly.dxf.color == color
        assert ly.dxf.lineweight == lw
        assert bool(ly.dxf.plot) is is_plot
    assert doc.layers.get("KC_DEFPOINTS").dxf.plot == 0

    # 3. DimStyle chuẩn _ARCHTICK & NG_TAHOMA
    for sc in (25, 50, 75, 100):
        ds_name = f"NG_DIM_{sc}"
        assert ds_name in doc.dimstyles
        ds = doc.dimstyles.get(ds_name)
        assert ds.dxf.dimtxsty == FONT_REGULAR_STYLE
        assert ds.dxf.dimdec == 0
        assert ds.dxf.dimtad == 1
        assert float(ds.dxf.dimscale) == float(sc)
        assert "ARCHTICK" in str(ds.dxf.dimblk).upper()

    # 4. Đủ 6 AutoCAD Block chuẩn
    for blk_name in STANDARD_BLOCK_NAMES:
        assert blk_name in doc.blocks


def test_dot30a_collision_engine_and_dim_chain_render():
    # 1. Chống đè cụm leader dọc trục Y (min_gap >= 2.6 * text_height)
    th = 50.0  # 2.0mm ở tỷ lệ 1/25
    ys_in = [100.0, 110.0, 115.0, 120.0]
    ys_out = resolve_vertical_label_collisions(ys_in, text_height=th, min_gap_factor=2.6)
    ys_sorted = sorted(ys_out)
    for a, b in zip(ys_sorted, ys_sorted[1:]):
        assert (b - a) >= 2.6 * th - 1e-3

    # 2. Chống đè số Dim ngắn (VD: 200 | 50 | 1050 | 1400 | 1050 | 50 | 200 ở tỷ lệ 1/25)
    coords = [0.0, 200.0, 250.0, 1300.0, 2700.0, 3750.0, 3800.0, 4000.0]
    offsets = compute_dim_chain_text_offsets(coords, scale=25.0)
    assert len(offsets) == len(coords) - 1
    assert offsets[0] != (0.0, 0.0) or offsets[1] != (0.0, 0.0)
    assert offsets[2] == (0.0, 0.0)  # 1050mm đủ rộng, không cần đẩy

    # 3. Dựng chuỗi DIMENSION thật & leader có chấm tròn + vòng tròn số hiệu
    doc = create_standard_dxf_doc()
    msp = doc.modelspace()
    dims = add_dim_chain(doc, msp, coords, ref_coord=0.0, dim_line_coord=300.0, scale=25, orientation="H")
    assert len(dims) == len(coords) - 1
    dim_entities = list(msp.query("DIMENSION"))
    assert len(dim_entities) == len(coords) - 1
    assert all(e.dxf.layer == "KC_DIM" for e in dim_entities)

    add_rebar_leader(msp, 500.0, 250.0, 700.0, 450.0, "01", "2Ø16 + 1Ø16", scale=25.0)
    assert any(e.dxf.name == "BLK_SOHIEU" for e in msp.query("INSERT"))


def test_dot30a_sheet_manager_auto_scale_and_paperspace_viewport():
    assert recommend_plan_scale(4000.0, 16400.0) == 50
    assert recommend_plan_scale(5000.0, 21000.0) == 75
    assert recommend_plan_scale(5000.0, 29000.0) == 100

    info = ProjectInfo(project_name="Nhà Phố Test 30A", client_name="Anh Minh", location="TP. Thủ Đức")
    doc = create_standard_dxf_doc()
    mgr = A3SheetManager(doc, info=info)
    slot = mgr.allocate_sheet("KC-02", "MẶT BẰNG MÓNG - ĐÀ KIỀNG", scale=50)

    assert slot.layout_name == "KC-02"
    assert "KC-02" in doc.layouts
    layout = doc.layouts.get("KC-02")
    vps = list(layout.query("VIEWPORT"))
    assert any(vp.dxf.layer == "KC_DEFPOINTS" and (int(vp.dxf.flags) & 16384) for vp in vps)

    tb_refs = [e for e in doc.modelspace().query("INSERT") if e.dxf.name == "BLK_KHUNGTEN_A3_NG"]
    assert len(tb_refs) == 1
    attrib_map = {a.dxf.tag: a.dxf.text for a in tb_refs[0].attribs}
    assert attrib_map["SHEET_CODE"] == "KC-02"
    assert attrib_map["SCALE_TEXT"] == "1/50"
    assert "NHÀ PHỐ TEST 30A" in attrib_map["PROJECT_NAME"]


def test_dot30a_kc01_general_notes_sheet_unicode_and_project_sync():
    info = ProjectInfo(
        project_name="Nhà Phố Nguyễn Gia 4 Tầng",
        client_name="Chị Lan",
        location="Quận Tân Phú, TP.HCM",
    )
    info.materials.concrete_grade = "B25"
    info.materials.lean_concrete_grade = "B10"
    info.materials.main_rebar_grade = "CB400-V"
    info.materials.slab_rebar_grade = "CB300-V"
    info.materials.stirrup_rebar_grade = "CB240-T"

    dxf_bytes = export_kc01_general_notes_dxf_bytes(info)
    assert len(dxf_bytes) > 8000
    assert facade_export_kc01 is export_kc01_general_notes_dxf_bytes

    # Đọc lại file DXF vừa xuất để kiểm chứng cấu trúc & nội dung Unicode Tahoma
    doc_in = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    assert "KC-01" in doc_in.layouts
    all_texts = [e.dxf.text for e in doc_in.modelspace().query("TEXT")]
    joined = "\n".join(all_texts)
    assert "TCVN 2737:2023" in joined
    assert "TCVN 5574:2018" in joined
    assert "TCVN 10304:2025" in joined
    assert "B25 (M350)" in joined
    assert "B10 (M150)" in joined
    assert "CB400-V" in joined
    assert "Ø10" in joined
    assert "MÓC 180°" in joined
    assert "ĐAI 135°" in joined
