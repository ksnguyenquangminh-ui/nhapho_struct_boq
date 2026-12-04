"""Kiểm thử hồi quy Đợt 39 — Đồng bộ Bước 6 (Ban công 4 phía, Tầng hầm gọn biên lưới, Cột theo tầng, Giếng trời, TTGH2 & Vệ sinh import)."""

from __future__ import annotations

import ast
import io
from pathlib import Path

import ezdxf
import pytest

from core.cad.plan_detailing_specs import build_foundation_plan_spec
from core.design.status_map_3d import enrich_3d_catalog_with_design_results
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from exporters.dxf_sheets import _build_basement_sheet_dxf_bytes, _build_story_sheet_dxf_bytes
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.report_figures import render_structural_plan_png
from models.project_model import ProjectInfo, get_story_slab_level_name, make_column_axis_id
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent


def _make_full_feature_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.4
    info.basement.buried_depth_m = 1.6
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    info.basement.has_ramp = True
    info.basement.ramp_slab_mm = 200
    st1 = info.stories[min(1, len(info.stories) - 1)]
    st1.front_cantilever_m = 1.2
    st1.rear_cantilever_m = 0.8
    st1.left_cantilever_m = 0.9
    st1.right_cantilever_m = 0.7
    st1.slab_openings = [
        {"label": "GIENG TROI 1", "x0_m": 1.0, "y0_m": 1.0, "x1_m": 2.2, "y1_m": 2.4}
    ]
    info.ensure_story_layouts()
    return info


def test_dot39_kc_ham_sheet_stays_within_grid_width():
    """Tờ KC-HAM phải vẽ vách chắn & bản đáy nằm gọn bề rộng lưới trục W_mm (mép ngoài = ox .. ox + W_mm)."""
    info = _make_full_feature_project()
    raw = _build_basement_sheet_dxf_bytes(info, ProjectResults(), sheet_code="KC-HAM")
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8")))
    msp = doc.modelspace()

    beam_polys = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "BEAM"]
    assert beam_polys
    all_xs = [pt[0] for pl in beam_polys for pt in pl.get_points()]
    span_w = max(all_xs) - min(all_xs)
    expected_w_mm = max(3000.0, float(info.grid.total_width_m) * 1000.0)
    assert span_w == pytest.approx(expected_w_mm, abs=1.0), f"KC-HAM bề rộng phủ bì {span_w} != W_mm {expected_w_mm}"


def test_dot39_dxf_and_png_include_4_side_balconies_and_openings():
    """DXF tờ tầng, DXF tổng thể và PNG mặt bằng thuyết minh phải vẽ đủ Ban công 4 phía & Lỗ mở giếng trời."""
    info = _make_full_feature_project()
    s_idx = min(1, len(info.stories) - 1)

    story_dxf = _build_story_sheet_dxf_bytes(info, ProjectResults(), story_index=s_idx, sheet_code="KC-03")
    txt_story = story_dxf.decode("utf-8")
    for token in ("BAN CONG TRUOC", "BAN CONG SAU", "BAN CONG TRAI", "BAN CONG PHAI", "GIENG TROI"):
        assert token in txt_story, f"Thiếu '{token}' trong tờ DXF tầng"

    sketch_dxf = export_sketches_to_dxf_bytes(info, ProjectResults(), include_per_story_sheets=False)
    txt_sketch = sketch_dxf.decode("utf-8")
    for token in ("BAN CONG TRAI", "BAN CONG PHAI", "GIENG TROI"):
        assert token in txt_sketch, f"Thiếu '{token}' trong bản vẽ tổng thể DXF"

    png_bytes = render_structural_plan_png(info)
    assert isinstance(png_bytes, (bytes, bytearray)) and len(png_bytes) > 5000


def test_dot39_foundation_plan_spec_respects_basement_column_story_index():
    """build_foundation_plan_spec phải lọc cột chân móng theo story_index=-1 (hầm) hoặc 0 (tầng 1)."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    ax_drop = make_column_axis_id(info.grid.x_labels[0], info.grid.y_labels[0])
    lay0 = info.get_story_column_layout(0)
    lay0[ax_drop]["active"] = False
    info.stories[0].column_layout = lay0
    assert not info.is_column_active(ax_drop, story_index=0)
    spec = build_foundation_plan_spec(info, ProjectResults())
    inst_axes = {inst.axis_id for inst in spec.instances}
    assert ax_drop not in inst_axes


def test_dot39_status_map_3d_matches_4_balconies_and_beam_sls_and_qaqc():
    """Status Map 3D khớp riêng từng phía ban công BC-LEFT/RIGHT và báo FAIL khi dầm fail TTGH2; QA/QC chạy sạch."""
    info = _make_full_feature_project()
    s_idx = min(1, len(info.stories) - 1)
    lvl = get_story_slab_level_name(info.stories, s_idx)

    results = ProjectResults()
    results.slab_results = [
        {
            "story_name": lvl,
            "panel_id": "BC-LEFT",
            "slab_type": "Ban công trái",
            "overall_status": "ĐẠT",
            "est_deflection_mm": 3.0,
            "allow_deflection_mm": 12.0,
            "deflection_ok": True,
            "bot_short": {"label": "Ø10a150"},
            "bot_long": {"label": "Ø8a200"},
            "top_short": {"label": "Ø10a120"},
            "q_design_kN_m2": 6.5,
        },
        {
            "story_name": lvl,
            "panel_id": "BC-RIGHT",
            "slab_type": "Ban công phải",
            "overall_status": "KHÔNG ĐẠT",
            "est_deflection_mm": 18.0,
            "allow_deflection_mm": 12.0,
            "deflection_ok": False,
            "bot_short": {"label": "Ø10a150"},
            "bot_long": {"label": "Ø8a200"},
            "top_short": {"label": "Ø12a120"},
            "q_design_kN_m2": 8.0,
        },
    ]
    results.beam_results = [
        {
            "beam_id": f"DX-1-T{s_idx + 1}",
            "story_name": info.stories[s_idx].name,
            "beam_role": "bridging",
            "b_mm": 200,
            "h_mm": 400,
            "span_m": 6.0,
            "effective_span_m": 6.0,
            "overall_status": "ĐẠT",
            "sls": {"overall_ok": False, "f_long_mm": 28.5, "f_allow_mm": 22.0, "a_crc_long_max_mm": 0.35},
            "top_left": {"mu_pct": 0.8, "alpha_m": 0.15, "rebar_label": "3Ø18", "moment_kNm": 60.0, "As_prov_mm2": 763.0},
            "bot_mid": {"mu_pct": 0.9, "alpha_m": 0.18, "rebar_label": "3Ø18", "moment_kNm": 85.0, "As_prov_mm2": 763.0},
            "top_right": {"mu_pct": 0.8, "alpha_m": 0.15, "rebar_label": "3Ø18", "moment_kNm": 60.0, "As_prov_mm2": 763.0},
            "shear": {"V_max_kN": 45.0, "Qu_capacity_kN": 120.0, "label": "Ø8a150"},
        }
    ]
    catalog = [
        {"uid": f"SLAB-BC-LEFT-T{s_idx + 1}", "group": "balcony", "name": f"Ban công trái — {lvl}", "dimensions": "0.9×4.5"},
        {"uid": f"SLAB-BC-RIGHT-T{s_idx + 1}", "group": "balcony", "name": f"Ban công phải — {lvl}", "dimensions": "0.7×4.5"},
        {"uid": "BM-1", "group": "beam", "name": f"DX-1 ({lvl})", "dimensions": "200×400"},
    ]
    enrich_3d_catalog_with_design_results(info, catalog, results)
    assert catalog[0]["check_status"] == "PASS"
    assert catalog[1]["check_status"] == "FAIL"
    assert catalog[2]["check_status"] == "FAIL"
    assert "[Vượt nhịp]" in catalog[2]["rebar_summary"]

    qa = evaluate_project_qa_qc(info, results)
    assert isinstance(qa, dict) and "checks" in qa


def test_dot39_step6_cleaned_files_have_no_unused_top_imports():
    """Các file Bước 6 đã dọn không còn top-level import thừa (trừ __future__ và noqa)."""
    checked = [
        "exporters/cad_standards.py",
        "exporters/dxf_primitives.py",
        "exporters/dxf_sheet_beam_slab_plans.py",
        "exporters/dxf_sheet_beams_cols.py",
        "exporters/dxf_sheet_foundations.py",
        "exporters/dxf_sheet_kc01_notes.py",
        "exporters/dxf_sheet_stair_aux_bbs.py",
        "exporters/dxf_sheets.py",
        "exporters/dxf_sketch_exporter.py",
        "exporters/pdf_report_exporter.py",
        "exporters/report_figures.py",
        "exporters/site_docs_exporter.py",
        "exporters/word_report_ch1245.py",
        "exporters/word_report_ch3.py",
        "core/cad/plan_detailing_specs.py",
        "ui/pages/p6_export.py",
    ]
    for rel in checked:
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src)
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
        }
        lines = src.splitlines()
        for node in tree.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            block = "\n".join(lines[node.lineno - 1 : (node.end_lineno or node.lineno)])
            if "noqa" in block:
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' còn sót ở {rel}:L{node.lineno}"
