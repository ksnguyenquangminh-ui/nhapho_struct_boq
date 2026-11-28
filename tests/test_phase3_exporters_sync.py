"""Kiểm thử Giai đoạn 3: Đồng bộ Word (.docx), Ảnh biểu đồ khung, Excel BOQ (.xlsx) & AutoCAD (.dxf)."""

import io
import docx
import ezdxf
import openpyxl

from core.analysis.building_analysis import analyze_full_building
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_isolated_footing
from core.design.slab_design import SlabPanel, design_slab_panel
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.report_figures import render_frame_moment_envelope_png
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _extract_docx_all_text(raw_bytes: bytes) -> str:
    doc = docx.Document(io.BytesIO(raw_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            parts.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(parts)


def test_phase3_word_excel_dxf_and_figure_sync_all_phase2_features():
    info = ProjectInfo()
    info.soil.foundation_neck_height_m = 1.35
    info.wind_side_exposure = "Liền kề 2 bên"
    info.wind_neighbor_height_m = 9.0
    info.ensure_story_layouts(force_reset=True)
    # Đặt cột biên 1-A tiết diện 200x300 để kiểm tra cảnh báo neo thép gối dầm Ø20 vào cột mỏng
    info.stories[0].column_sections["1-A"] = [200, 300]

    full_res = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    bundle = next(iter(full_res.frame_bundles.values()))

    # 1. Ảnh biểu đồ bao mô-men khung nhúng Word hỗ trợ Cổ móng y < 0
    png_bytes = render_frame_moment_envelope_png(bundle)
    assert png_bytes is not None and png_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    # 2. Chuẩn bị kết quả thiết kế mẫu cho Word / Excel / DXF
    res = ProjectResults()
    res.slab_results = [
        design_slab_panel(SlabPanel("S1", info.stories[0].name, 4.0, 4.5, 120), "B25", "CB300-V").to_dict()
    ]
    bm_rec = design_beam(
        "DD-1(A-B)-T1", info.stories[0].name, 4.2, 200, 400, 95.0, 60.0, 80.0, 95.0, "B25", "CB400-V", "CB240-T"
    ).to_dict()
    bm_rec["beam_type"] = "Dầm dọc"
    bm_rec["top_left"]["main_diam_mm"] = 20
    bm_rec["top_left"]["rebar_label"] = "2Ø20+1Ø20"
    res.beam_results = [bm_rec]
    res.column_results = [
        design_column("C1-A-T1", info.stories[0].name, 3.8, 200, 300, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
    ]
    res.foundation_results = [
        design_isolated_footing(foundation_id="M1", axis_id="1-A", N_std_kN=450.0, N_design_kN=580.0, M_design_kNm=25.0, col_b_mm=200, col_h_mm=300, R0_kPa=150.0, Df_m=1.5, concrete_grade="B25", rebar_grade="CB400-V", Mx_design_kNm=20.0, My_design_kNm=25.0, Mx_std_kNm=20.0, My_std_kNm=25.0).to_dict()
    ]
    boq_rep = aggregate_project_boq(info, res)

    # 3. Kiểm tra Thuyết minh Word (.docx)
    word_bytes = export_report_to_word_bytes(
        info, res, boq_report=boq_rep, frame_bundle=bundle, building_analysis=full_res
    )
    txt = _extract_docx_all_text(word_bytes)
    assert "Bảng 0.1. Quy mô chiều cao Cổ móng" in txt
    assert "Móng → Tầng 1" in txt
    assert "Tầng 1 → Tầng 2" in txt
    assert "Tầng 4 → Tầng Mái" in txt
    assert "Liền kề 2 bên" in txt
    assert "Bảng 3.0b. Kiểm tra Chuyển vị ngang đỉnh" in txt
    assert "Bảng 3.0c. Nội lực Bao đốt cột Cổ móng" in txt
    assert "Bảng 3.0d. Nội lực Bao Hệ Đà kiềng" in txt
    assert "Kiểm tra Neo thép gối dầm vào Cột biên" in txt
    assert "Cột mỏng" in txt

    # 4. Kiểm tra Excel BOQ (.xlsx)
    xl_bytes = export_boq_to_excel_bytes(info, boq_rep)
    wb = openpyxl.load_workbook(io.BytesIO(xl_bytes))
    ws1 = wb["01_Tong_hop"]
    ws1_txt = " | ".join(
        str(ws1.cell(row=r, column=c).value or "")
        for r in range(1, ws1.max_row + 1)
        for c in range(1, 6)
    )
    assert "Cổ móng = 1.35 m" in ws1_txt
    assert "Liền kề 2 bên" in ws1_txt
    assert "Tầng 1 → Tầng 2" in ws1_txt

    # 5. Kiểm tra bản vẽ AutoCAD (.dxf)
    dxf_bytes = export_sketches_to_dxf_bytes(info, res)
    dxf_doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    dxf_texts = [e.dxf.text for e in dxf_doc.modelspace() if e.dxftype() == "TEXT"]
    joined_dxf = "\n".join(dxf_texts)
    assert "H_CO=1350mm" in joined_dxf
    assert "CO MONG=1.35M" in joined_dxf
