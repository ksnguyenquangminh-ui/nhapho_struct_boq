"""Bộ kiểm định Đợt 30B: Tầng SSOT detailing_specs + Chi tiết Dầm (ngắt dòng, 3 vùng đai, MC 1-1..n-n) + Cột (MB & MC) đồng bộ Bước 4 & DXF."""

import io

import ezdxf

from core.cad.detailing_specs import (
    build_beam_detailing_spec,
    build_column_section_spec,
    build_column_story_sheet_spec,
    split_beam_spec_into_rows,
)
from exporters.dxf_sheet_beams_cols import export_beams_dxf_bytes, export_columns_dxf_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.rebar_drawings_2d import (
    plot_beam_cross_section_2d,
    plot_beam_longitudinal_2d,
    plot_column_section_2d,
    plot_continuous_beam_longitudinal_2d,
)


def _sample_single_beam() -> dict:
    return {
        "beam_id": "DN1-T1",
        "story_name": "Tầng 1",
        "b_mm": 200,
        "h_mm": 300,
        "span_m": 4.0,
        "left_support_name": "A",
        "right_support_name": "B",
        "top_left": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
        "bot_mid": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
        "top_right": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
        "shear": {"label": "Ø8a150/200"},
    }


def _sample_long_continuous_beam() -> list:
    spans = []
    lengths = [4.5, 1.5, 3.0, 1.5, 4.7]
    for idx, L in enumerate(lengths):
        spans.append(
            {
                "beam_id": f"DD1-{idx + 1}-T1",
                "beam_line_id": "DLT-T1-TrucA",
                "story_name": "Tầng 1",
                "b_mm": 200,
                "h_mm": 300,
                "span_m": L,
                "left_support_name": str(idx + 1),
                "right_support_name": str(idx + 2),
                "top_left": {"main_count": 2, "main_diam_mm": 16, "add_count": 2, "add_diam_mm": 16},
                "bot_mid": {"main_count": 2, "main_diam_mm": 16, "add_count": 1 if L >= 3.0 else 0, "add_diam_mm": 16},
                "top_right": {"main_count": 2, "main_diam_mm": 16, "add_count": 2, "add_diam_mm": 16},
                "shear": {"label": "Ø8a150/200"},
            }
        )
    return spans


def test_dot30b_ssot_beam_3_stirrup_zones_marks_and_row_splitting():
    # 1. Dầm đơn 1 nhịp: tổng 3 vùng đai + 2*50mm == đúng thông thủy nhịp
    spec1 = build_beam_detailing_spec([_sample_single_beam()], elevation_m=3.95)
    sp0 = spec1.spans[0]
    total_zones = 2.0 * sp0.edge_gap_mm + sp0.stirrup_sup_l_mm + sp0.stirrup_mid_mm + sp0.stirrup_sup_r_mm
    assert abs(total_zones - sp0.clear_span_mm) < 1e-6
    assert len(spec1.cut_sections) == 3
    assert [c.cut_name for c in spec1.cut_sections] == ["MC 1-1", "MC 2-2", "MC 3-3"]
    # Vòng tròn số hiệu khớp giữa gối trái/phải dầm đơn đối xứng (01, 02, 03, 04)
    marks = {b.mark_no for b in spec1.bars}
    assert {"01", "02", "03", "04"}.issubset(marks)

    # 2. Dầm dọc 5 nhịp dài ~15.2m vượt khổ A3 TL 1/25 -> tự ngắt thành >= 2 dòng có nét gãy
    spec_long = build_beam_detailing_spec(_sample_long_continuous_beam(), elevation_m=3.95)
    rows = split_beam_spec_into_rows(spec_long, max_row_length_mm=8400.0)
    assert len(rows) >= 2
    assert rows[0].break_left is False and rows[0].break_right is True
    assert rows[-1].break_left is True and rows[-1].break_right is False
    assert sum(len(r.span_indices) for r in rows) == 5


def test_dot30b_ssot_column_c_ties_and_story_grouping():
    # Cột 6Ø18 phải tự sinh đai C giằng cặp thanh trung gian
    c6 = build_column_section_spec({"col_id": "C2", "b_mm": 250, "h_mm": 200, "rebar_count": 6, "rebar_diam_mm": 18, "stirrup_label": "Ø8a150/200"})
    assert c6.rebar_count == 6
    assert len(c6.bar_coords_mm) == 6
    assert len(c6.c_ties_segments_mm) >= 1
    assert c6.top_row_count == 3 and c6.bot_row_count == 3

    info = ProjectInfo(project_name="Nhà Phố 30B")
    info.ensure_story_layouts()
    spec_st = build_column_story_sheet_spec(info, column_results=[], story_index=0)
    assert len(spec_st.plan_items) >= 4
    assert len(spec_st.section_types) >= 1


def test_dot30b_dxf_beams_and_columns_export_and_step4_plotly_sync():
    info = ProjectInfo(project_name="Nhà Phố 30B DXF", client_name="Anh Minh")
    info.ensure_story_layouts()
    results = ProjectResults()
    results.beam_results = [_sample_single_beam()] + _sample_long_continuous_beam()
    results.column_results = [
        {
            "col_id": f"C{ax}-T1",
            "axis_label": ax,
            "story_name": info.stories[0].name,
            "b_mm": 200 if idx % 2 == 0 else 250,
            "h_mm": 200,
            "rebar_count": 4 if idx % 2 == 0 else 6,
            "rebar_diam_mm": 16 if idx % 2 == 0 else 18,
            "stirrup_label": "Ø8a150/200",
        }
        for idx, ax in enumerate(["1-A", "1-B", "2-A", "2-B"])
    ]

    # 1. Xuất DXF Dầm (kiểm tra Layout A3, BLK_SOHIEU, BLK_NETGAY, BLK_CAODO, DIMENSION _ARCHTICK)
    beam_bytes = export_beams_dxf_bytes(info, results)
    assert len(beam_bytes) > 10000
    doc_b = ezdxf.read(io.StringIO(beam_bytes.decode("utf-8")))
    assert any(name.startswith("KC-") for name in doc_b.layouts.names())
    b_inserts = {e.dxf.name for e in doc_b.modelspace().query("INSERT")}
    assert {"BLK_SOHIEU", "BLK_CAODO", "BLK_CATNGANG", "BLK_KHUNGTEN_A3_NG"}.issubset(b_inserts)
    assert "BLK_NETGAY" in b_inserts  # Đã tự ngắt dòng dầm dài có nét gãy
    assert len(list(doc_b.modelspace().query("DIMENSION"))) >= 10

    # 2. Xuất DXF Cột (kiểm tra SOLID fill cột, BLK_TRUC, Mặt cắt TL 1/25, Layout A3)
    col_bytes = export_columns_dxf_bytes(info, results)
    assert len(col_bytes) > 10000
    doc_c = ezdxf.read(io.StringIO(col_bytes.decode("utf-8")))
    assert any(name.startswith("KC-") for name in doc_c.layouts.names())
    c_inserts = {e.dxf.name for e in doc_c.modelspace().query("INSERT")}
    assert {"BLK_TRUC", "BLK_KHUNGTEN_A3_NG"}.issubset(c_inserts)
    col_texts = "\n".join(e.dxf.text for e in doc_c.modelspace().query("TEXT"))
    assert "MẶT BẰNG BỐ TRÍ CỘT" in col_texts
    assert "MẶT CẮT CỘT C1" in col_texts

    # 3. Kiểm tra đồng bộ Bước 4 Plotly đọc chung từ SSOT
    fig1 = plot_beam_longitudinal_2d(_sample_single_beam())
    assert len(fig1.data) >= 2
    fig_cont = plot_continuous_beam_longitudinal_2d(_sample_long_continuous_beam())
    assert len(fig_cont.data) >= 2
    spec1 = build_beam_detailing_spec([_sample_single_beam()])
    fig_sec = plot_beam_cross_section_2d(spec1.cut_sections[0])
    assert len(fig_sec.data) >= 1
    fig_col = plot_column_section_2d(results.column_results[1])
    assert len(fig_col.data) >= 1
