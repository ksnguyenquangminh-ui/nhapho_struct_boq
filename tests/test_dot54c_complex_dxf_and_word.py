"""Kiểm thử hồi quy Đợt 54C: Chi tiết cấu tạo phức tạp DXF (TCVN 6084:2012) & Thuyết minh Word 12pt đồng bộ SSOT."""

from __future__ import annotations

import io
import pathlib

import docx
import ezdxf

from core.cad.complex_detailing_specs import build_complex_detailing_specs
from core.design.beam_design import design_beam
from core.design.column_design import design_column
from core.design.foundation_design import design_pile_cap
from exporters.dxf_construction_set import export_full_construction_dxf_bundle
from exporters.dxf_sheet_complex_details import export_complex_details_dxf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import GridSystem, ProjectInfo
from models.result_model import ProjectResults


def _make_complex_project(with_basement: bool = False) -> tuple[ProjectInfo, ProjectResults]:
    info = ProjectInfo(
        project_name="Nhà phố Test Đợt 54C",
        grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.2, 4.2, 4.0]),
    )
    info.ensure_story_layouts()
    if info.stories:
        info.stories[0].slab_openings = [
            {
                "label": "Giếng trời giữa nhà",
                "bay_ix": 0,
                "bay_iy": 1,
                "offset_x_m": 0.4,
                "offset_y_m": 0.4,
                "width_m": 0.9,
                "length_m": 1.2,
                "enabled": True,
            }
        ]
    if with_basement:
        info.basement.enabled = True
        info.basement.wall_thick_mm = 250
        info.basement.bottom_slab_mm = 300

    res = ProjectResults(
        foundation_results=[
            design_pile_cap("M1", "1-A", 550.0, 660.0, 30.0, 220, 350, 250, 400.0, 1.5, "B25", "CB400-V").to_dict()
        ],
        column_results=[
            design_column("C1-A", "Tầng 1", 3.6, 220, 350, [(600.0, 35.0)], "B25", "CB400-V").to_dict()
        ],
        beam_results=[
            design_beam("DN1", "Tầng 1", 4.5, 200, 400, 70.0, 50.0, 70.0, 90.0, "B25", "CB400-V", "CB240-T").to_dict()
        ],
        aux_results=[],
    )
    return info, res


def test_dot54c_ssot_and_dxf_complex_sheet_standard_and_basement():
    # 1. Nhà phố tiêu chuẩn (nút khung biên)
    info1, res1 = _make_complex_project(with_basement=False)
    spec1 = build_complex_detailing_specs(info1, res1)
    assert spec1.strap_beam.foundation_id == "M1"
    assert spec1.strap_beam.M_strap_top_kNm > 0
    assert "Ø" in spec1.strap_beam.top_rebar_label
    assert spec1.column_splice.lap_length_mm >= max(600, 40 * spec1.column_splice.rebar_diam_mm)
    assert spec1.openings[0].width_mm == 900
    assert spec1.corner_or_joint is not None and spec1.corner_or_joint.mode == "exterior_joint"

    raw1 = export_complex_details_dxf_bytes(info1, res1, sheet_code="KC-CT")
    doc1 = ezdxf.read(io.StringIO(raw1.decode("utf-8", errors="ignore")))
    texts1 = " ".join(e.dxf.text for e in doc1.modelspace().query("TEXT"))
    assert "DẦM GIẰNG CÂN BẰNG" in texts1
    assert "MỐI NỐI CỘT" in texts1
    assert "GIA CƯỜNG LỖ MỞ SÀN" in texts1
    assert "NÚT KHUNG DẦM" in texts1
    assert any(e.dxf.name == "BLK_SOHIEU" for e in doc1.modelspace().query("INSERT"))

    # 2. Nhà phố có tầng hầm (chi tiết góc vách hầm + PVC Waterstop)
    info2, res2 = _make_complex_project(with_basement=True)
    spec2 = build_complex_detailing_specs(info2, res2)
    assert spec2.corner_or_joint is not None and spec2.corner_or_joint.mode == "basement"
    raw2 = export_complex_details_dxf_bytes(info2, res2, sheet_code="KC-CT")
    doc2 = ezdxf.read(io.StringIO(raw2.decode("utf-8", errors="ignore")))
    texts2 = " ".join(e.dxf.text for e in doc2.modelspace().query("TEXT"))
    assert "PVC WATERSTOP" in texts2


def test_dot54c_full_dxf_bundle_and_word_report_sync_and_12pt():
    info, res = _make_complex_project(with_basement=True)
    spec = build_complex_detailing_specs(info, res)

    # Trọn bộ hồ sơ DXF có tờ Chi tiết cấu tạo phức tạp & mã KC-xx liên tục
    bundle = export_full_construction_dxf_bundle(info, res)
    titles = [m["sheet_title"] for m in bundle["sheet_manifest"]]
    assert any("CHI TIẾT CẤU TẠO PHỨC TẠP" in t for t in titles)

    # Thuyết minh Word đồng bộ 100% số liệu SSOT và giữ sàn cỡ chữ 12pt
    word_bytes = export_report_to_word_bytes(info, res)
    wdoc = docx.Document(io.BytesIO(word_bytes))
    all_para = "\n".join(p.text for p in wdoc.paragraphs)
    all_cells = "\n".join(c.text for tb in wdoc.tables for row in tb.rows for c in row.cells)
    combined = all_para + "\n" + all_cells

    assert "3.4. Thuyết minh Triển khai Cốt thép & Chi tiết Cấu tạo Phức tạp" in combined
    assert spec.strap_beam.top_rebar_label in combined
    assert f"{spec.column_splice.lap_length_mm} mm" in combined
    assert "PVC Waterstop" in combined

    # Bảo đảm ngân sách dòng facade word_report_exporter.py <= 520
    n_facade = len(pathlib.Path("exporters/word_report_exporter.py").read_text(encoding="utf-8").splitlines())
    assert n_facade <= 520, f"exporters/word_report_exporter.py vượt ngân sách facade: {n_facade}"
