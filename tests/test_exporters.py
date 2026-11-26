"""Unit test kiểm chứng 3 module xuất hồ sơ kỹ thuật: Excel (.xlsx), Word (.docx) và AutoCAD (.dxf)."""

import io

import ezdxf
from docx import Document
from openpyxl import load_workbook

from core.boq.boq_aggregator import aggregate_project_boq
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _build_sample_project():
    info = ProjectInfo(project_name="Nhà phố 4 tầng Kiểm thử", client_name="Nguyễn Văn A", engineer_name="KS Kết cấu")
    results = ProjectResults()
    results.beam_results = [
        design_beam("D1-T1", "Tầng Trệt", 4.5, 200, 400, 70.0, 50.0, 70.0, 90.0, "B25", "CB400-V", "CB240-T").to_dict()
    ]
    results.column_results = [
        design_column("C1-T1", "Tầng Trệt", 3.8, 200, 300, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
    ]
    results.foundation_results = [
        design_pile_cap("DC1", "1-A", 550.0, 660.0, 30.0, 200, 300, 250, 400.0, 1.5, "B25", "CB400-V").to_dict()
    ]
    boq_report = aggregate_project_boq(info, results)
    return info, results, boq_report


def test_excel_boq_export_valid_workbook():
    info, _, report = _build_sample_project()
    data = export_boq_to_excel_bytes(info, report)
    assert len(data) > 5000

    wb = load_workbook(io.BytesIO(data))
    assert "01_Tong_hop" in wb.sheetnames
    assert "02_Dat_hang_Thep" in wb.sheetnames
    assert "04_Be_tong" in wb.sheetnames
    assert "05_Cot_thep_Chi_tiet" in wb.sheetnames


def test_word_report_export_valid_docx():
    info, results, report = _build_sample_project()
    data = export_report_to_word_bytes(info, results, report)
    assert len(data) > 10000

    doc = Document(io.BytesIO(data))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "THUYẾT MINH TÍNH TOÁN KẾT CẤU" in full_text
    assert "CHƯƠNG 5. TỔNG HỢP KHỐI LƯỢNG" in full_text
    assert len(doc.tables) >= 5


def test_dxf_sketch_export_valid_cad():
    info, results, _ = _build_sample_project()
    data = export_sketches_to_dxf_bytes(info, results)
    assert len(data) > 2000

    doc = ezdxf.read(io.StringIO(data.decode("utf-8")))
    msp = doc.modelspace()
    assert len(list(msp)) > 20
    assert "REBAR" in doc.layers
    assert "GRID" in doc.layers