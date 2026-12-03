"""Kiểm thử P1.1 (DXF tách từng tầng + khung tên A3/A2 + BBS chi tiết) và P1.2 (Xuất PDF 1 trang & nhiều trang)."""

import io

import ezdxf

from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from core.design.slab_design import design_slab_panel
from exporters.dxf_sketch_exporter import (
    export_per_story_dxf_sheets_map,
    export_sketches_to_dxf_bytes,
)
from exporters.pdf_report_exporter import (
    export_qa_qc_onepage_pdf_bytes,
    export_report_to_pdf_bytes,
)
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _build_sample_project_and_results():
    info = ProjectInfo(project_name="Nhà phố 3 tầng P1.1-P1.2", location="TP. Hồ Chí Minh")
    info.ensure_story_layouts(force_reset=True)
    info.stairwell.enabled = True
    info.stairwell.full_bay = False
    info.stairwell.width_m = 2.4
    info.stairwell.length_m = 4.0

    res = ProjectResults()
    res.slab_results = [
        design_slab_panel(
            SlabPanel(id="S1", story_name="Tầng 2", lx_m=4.0, ly_m=4.5, thickness_mm=120, usage="A1_PHONG_O", edge_condition="4_ngam"),
            "B25",
            "CB300-V",
        ).to_dict(),
        design_slab_panel(
            SlabPanel(id="S1", story_name="Tầng Mái", lx_m=4.0, ly_m=4.5, thickness_mm=120, usage="A1_MAI_KHONG_SU_DUNG", edge_condition="4_ngam"),
            "B25",
            "CB300-V",
        ).to_dict(),
    ]
    res.beam_results = [
        design_beam("D1-1", "Tầng 2", 4.5, 200, 400, 48.0, 35.0, 45.0, 52.0, "B25", "CB400-V", "CB240-T").to_dict()
    ]
    res.column_results = [
        design_column("C1-A", "Tầng 1", 3.6, 200, 300, [(520.0, 38.0)], "B25", "CB400-V").to_dict()
    ]
    res.foundation_results = [
        design_pile_cap("MC-1A", "1-A", 480.0, 580.0, 32.0, 200, 300, 250, 400.0, 1.5, "B25", "CB400-V", Hx_design_kN=22.0).to_dict()
    ]
    boq = aggregate_project_boq(info, res)
    return info, res, boq


def test_p11_dxf_multi_story_sheets_and_bbs_detail_a3_a2():
    info, res, _ = _build_sample_project_and_results()

    dxf_a3 = export_sketches_to_dxf_bytes(info, res, include_per_story_sheets=True, paper_size="A3")
    doc = ezdxf.read(io.StringIO(dxf_a3.decode("utf-8")))
    texts = [e.dxf.text for e in doc.modelspace().query("TEXT")]
    joined = "\n".join(texts)

    assert "KC-01" in joined
    assert "KC-02" in joined
    assert f"KC-{len(info.stories) + 1:02d}" in joined
    assert "KC-BBS" in joined
    assert "KHO A3" in joined
    assert "MAT BANG KET CAU TANG MAI" in joined
    assert "MAT BANG COT THEP SAN TANG MAI" in joined
    assert "BANG THONG KE SO HIEU COT THEP CHI TIET" in joined

    dxf_a2 = export_sketches_to_dxf_bytes(info, res, include_per_story_sheets=True, paper_size="A2")
    assert b"KHO A2" in dxf_a2

    sheet_map = export_per_story_dxf_sheets_map(info, res, paper_size="A3")
    assert len(sheet_map) == len(info.stories) + 2  # KC-01 + KC-02..KC-0N + KC-DM
    assert "KC-01_TongThe_ChiTiet.dxf" in sheet_map
    assert all(len(v) > 2000 for v in sheet_map.values())


def test_p12_qaqc_onepage_pdf_and_full_multipage_pdf_export():
    info, res, boq = _build_sample_project_and_results()

    qa_pdf = export_qa_qc_onepage_pdf_bytes(info, res, boq_report=boq)
    assert isinstance(qa_pdf, (bytes, bytearray))
    assert qa_pdf.startswith(b"%PDF-")
    assert len(qa_pdf) > 15_000
    assert qa_pdf.count(b"/Type /Page") >= 1

    full_pdf = export_report_to_pdf_bytes(info, res, boq_report=boq)
    assert isinstance(full_pdf, (bytes, bytearray))
    assert full_pdf.startswith(b"%PDF-")
    assert len(full_pdf) > 30_000
    assert full_pdf.count(b"/Type /Page") >= 2
