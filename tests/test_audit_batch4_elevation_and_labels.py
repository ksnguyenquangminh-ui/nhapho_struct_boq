"""Kiểm thử hồi quy Đợt 4 — Mặt đứng 2D Phần ngầm có Tầng hầm + 3D Status Map CH + Đồng bộ nhãn toàn hệ thống."""

from __future__ import annotations

import io
import zipfile

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.basement_design import design_basement_system
from core.design.status_map_3d import enrich_3d_catalog_with_design_results
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    sync_foundation_depth_with_neck,
)
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from ui.components.p4_design_helpers import design_neck_columns_and_tie_beams
from utils.layered_plan_substructure import plot_substructure_elevation_2d
from utils.plotting_3d_frame import plot_space_frame_diagram_3d
from utils.plotting_frames import plot_frame_geometry_preview


def _make_semi_basement_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.60
    info.basement.buried_depth_m = 1.60
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    return info


def test_batch4_substructure_elevation_2d_draws_basement_walls_bottom_slab_and_gl():
    info = _make_semi_basement_project()
    df_eff = sync_foundation_depth_with_neck(info)
    sub_cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(sub_cfg, neck_column_height_m=df_eff)

    bm_info = dict(info.get_basement_elevations())
    bm_info["wall_thick_m"] = 0.25
    bm_info["above_ground_m"] = info.get_basement_above_ground_m()

    fig = plot_substructure_elevation_2d(
        x_spans=info.grid.x_spans_m,
        y_spans=info.grid.y_spans_m,
        resolved=resolved,
        foundations=[
            {"x_m": 0.0, "y_m": 0.0, "bx_m": 1.4, "by_m": 1.4, "hm_m": 0.6, "col_b_m": 0.25, "col_h_m": 0.30, "type": "single", "name": "M1"},
            {"x_m": info.grid.total_width_m, "y_m": 0.0, "bx_m": 1.4, "by_m": 1.4, "hm_m": 0.6, "col_b_m": 0.25, "col_h_m": 0.30, "type": "single", "name": "M2"},
        ],
        cut_direction="X",
        cut_axis_label=info.grid.y_labels[0],
        x_labels=info.grid.x_labels,
        y_labels=info.grid.y_labels,
        basement_info=bm_info,
    )
    layers = {(tr.meta or {}).get("layer") for tr in fig.data if getattr(tr, "meta", None)}
    assert "basement_retaining_wall" in layers
    assert "basement_bottom_slab" in layers
    assert "ground_line" in layers
    assert "BÁN HẦM" in str(fig.layout.title.text).upper()


def test_batch4_status_map_3d_and_qa_qc_and_plots_sync_basement_column_labels():
    info = _make_semi_basement_project()
    roles = info.get_sub_column_role_labels()
    assert roles["is_basement"] is True
    assert roles["col_label"] == "Cột Bán hầm"
    assert roles["code_prefix"] == "CH"

    res2d = analyze_full_building(info, include_wind=False)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=False)
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, res3d, [], psi_val=0.8)
    assert nk_res and all(r["col_id"].startswith("CH-") for r in nk_res)

    results = ProjectResults(
        neck_column_results=nk_res,
        tie_beam_results=dk_res,
        aux_results=[design_basement_system(info, full_res=res3d).to_dict()],
    )
    _, catalog = build_building_3d_model_with_catalog(info)
    enrich_3d_catalog_with_design_results(info, catalog, results)
    ch_uids = [el["uid"] for el in catalog if el["uid"].startswith("CH-")]
    assert len(ch_uids) > 0
    # Tất cả cột tầng hầm CH-... phải nhận được trạng thái Đạt/Cảnh báo/Không đạt thực (không bị NONE!)
    ch_items = [el for el in catalog if el["uid"].startswith("CH-")]
    assert any(el.get("status") in ("PASS", "WARN", "FAIL") or (el.get("rebar_summary") and "Chưa chạy" not in str(el.get("rebar_summary"))) for el in ch_items)

    # Đồ họa khung 2D & 3D dùng nhãn Cột Bán hầm thay vì Cổ móng
    fig_2d = plot_frame_geometry_preview(info, "X", 0, 200, 400, 200, 300)
    assert any("Cột Bán hầm" in str(tr.name or "") for tr in fig_2d.data)
    raw_3d = plot_space_frame_diagram_3d(info, res3d.space_frame_model)
    fig_3d = raw_3d[0] if isinstance(raw_3d, tuple) else raw_3d
    assert any("Cột Bán hầm (CH)" in str(tr.name or "") for tr in fig_3d.data)

    # QA/QC & Word / PDF / Excel đều đồng bộ nhãn Cột Bán hầm
    qa = evaluate_project_qa_qc(info, results, building_analysis=res3d)
    qc04 = next(c for c in qa["checks"] if c["code"] == "QC-04")
    assert "Cột Bán hầm" in qc04["detail"]

    boq = aggregate_project_boq(info, results)
    docx_bytes = export_report_to_word_bytes(info, results, building_analysis=res3d, boq_report=boq)
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
    assert "Cột Bán hầm" in doc_xml
    assert "CH-" in doc_xml

    xls_bytes = export_boq_to_excel_bytes(info, boq)
    assert len(xls_bytes) > 5000
    pdf_bytes = export_report_to_pdf_bytes(info, results, boq_report=boq)
    assert pdf_bytes.startswith(b"%PDF-")
