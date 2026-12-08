"""Kiểm thử hồi quy Đợt 70B:
- Nhà phố Khung thép: Động đất TCVN 9386:2012, Dao động bước chân Sàn Deck (AISC DG11 / SCI P354),
  Lỗ mở cầu thang / Hố thang máy (trừ BOQ Deck & cộng thép khung hố thang), cổng QC-TH-09 và Word/PDF.
- Nhà phố BTCT: Sanity Guard Bước 1 (7 nhóm kiểm tra cấu tạo) & Tối ưu Tiết diện 1 chạm Bước 4."""

from __future__ import annotations

import io
from types import SimpleNamespace
from docx import Document

from core.design.btct_sanity_and_optimizer import (
    apply_btct_one_click_optimization,
    build_btct_one_click_optimization_plan,
    check_btct_sanity_guard,
)
from core.steel.steel_modal_and_optimizer import run_townhouse_modal_analysis
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc
from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.townhouse_seismic_vibration import check_townhouse_deck_footfall_vibration
from exporters.steel_pdf_exporter import export_steel_townhouse_pdf_bytes
from exporters.steel_shop_drawing_dxf import build_townhouse_shop_drawing_data
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.project_io import load_project_with_meta, serialize_project_bytes


def test_dot70b_townhouse_seismic_footfall_openings_qaqc_and_exports():
    """Động đất TCVN 9386, dao động bước chân (mặc định đạt vs nhịp 7.5m báo lỗi), lỗ mở trừ BOQ, QC-TH-09 & Word/PDF."""
    pt = ProjectInfo(project_name="PhoThep 70B", wind_zone="II", terrain_category="C")
    tf = run_steel_townhouse_fem(pt, pt.steel_townhouse)
    tf3 = run_steel_townhouse_space_frame_3d(pt, pt.steel_townhouse, fem_2d=tf)
    td = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse, fem_3d=tf3)
    tcb_base = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)

    assert td["seismic"]["overall_ok"] is True
    assert td["seismic"]["X"]["Fb_kN"] > 50.0 and td["seismic"]["Y"]["Fb_kN"] > 40.0
    assert td["footfall_vibration"]["ok"] is True
    assert td["footfall_vibration"]["fn_Hz"] >= 4.0

    # Ca nhịp dài 7.5m dầm mảnh phải bắt được lỗi nhạy dao động bước chân
    p_long = ProjectInfo(project_name="Long Vib 70B")
    p_long.steel_townhouse.width_x_m = 7.5
    p_long.steel_townhouse.sec_beam_profile = "I200x100x5.5x8"
    p_long.steel_townhouse.main_beam_profile = "I300x150x6.5x9"
    f_long = run_steel_townhouse_fem(p_long, p_long.steel_townhouse)
    v_long = check_townhouse_deck_footfall_vibration(p_long.steel_townhouse, f_long["loads"])
    assert v_long["ok"] is False and v_long["ap_over_g_pct"] > v_long["limit_pct_g"]

    # Bật lỗ mở cầu thang + thang máy 450kg -> trừ Deck/BT, cộng thép viền + khung hố thang
    pt.steel_townhouse.stair_opening_enabled = True
    pt.steel_townhouse.elevator_enabled = True
    td_opn = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse, fem_3d=tf3)
    tcb_opn = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td_opn)
    assert tcb_opn["kpi"]["deck_sheet_m2"] < tcb_base["kpi"]["deck_sheet_m2"]
    assert tcb_opn["kpi"]["deck_conc_m3"] < tcb_base["kpi"]["deck_conc_m3"]
    assert tcb_opn["kpi"]["frame_steel_kg"] > tcb_base["kpi"]["frame_steel_kg"]
    assert any("Dầm viền lỗ mở" in r["Mô tả cấu kiện"] for r in tcb_opn["boq_rows"])

    # QA/QC QC-TH-09 + Word 12pt + PDF A4
    tmod = run_townhouse_modal_analysis(pt, fem=tf)
    tshop = build_townhouse_shop_drawing_data(pt, fem=tf, design=td_opn, conn_boq=tcb_opn)
    qa = evaluate_townhouse_steel_qa_qc(pt, tf, tf3, td_opn, tcb_opn, tmod, tshop)
    g9 = next(c for c in qa["checks"] if c["code"] == "QC-TH-09")
    assert g9["status"] == "PASS" and qa["can_release"] is True

    w_bytes = export_steel_townhouse_word_bytes(pt, fem=tf, design=td_opn, conn_boq=tcb_opn)
    doc = Document(io.BytesIO(w_bytes))
    full_txt = "\n".join(p.text for p in doc.paragraphs)
    assert "4.2. Kiểm tra Dao động bước chân Sàn Deck" in full_txt

    p_bytes = export_steel_townhouse_pdf_bytes(pt, fem=tf, design=td_opn, conn_boq=tcb_opn)
    assert p_bytes.startswith(b"%PDF") and len(p_bytes) > 10_000


def test_dot70b_roundtrip_new_townhouse_fields():
    """Lưu/Mở tệp dự án bảo toàn toàn bộ tham số Động đất, Dao động sàn & Lỗ mở Nhà phố Khung thép."""
    p0 = ProjectInfo(project_name="RT 70B")
    p0.steel_townhouse.seismic_ag_g = 0.11
    p0.steel_townhouse.seismic_ground_type = "C"
    p0.steel_townhouse.floor_damping_beta = 0.04
    p0.steel_townhouse.stair_opening_enabled = True
    p0.steel_townhouse.elevator_enabled = True
    p0.steel_townhouse.elevator_capacity_kg = 630

    raw = serialize_project_bytes(p0, BuildingGeometry(), ProjectResults())
    loaded = load_project_with_meta(raw)
    p1 = loaded[0] if isinstance(loaded, tuple) else loaded
    assert abs(p1.steel_townhouse.seismic_ag_g - 0.11) < 1e-6
    assert p1.steel_townhouse.seismic_ground_type == "C"
    assert abs(p1.steel_townhouse.floor_damping_beta - 0.04) < 1e-6
    assert p1.steel_townhouse.stair_opening_enabled is True
    assert p1.steel_townhouse.elevator_enabled is True
    assert p1.steel_townhouse.elevator_capacity_kg == 630


def test_dot70b_btct_sanity_guard_and_one_click_optimizer():
    """Sanity Guard BTCT phát hiện đúng lỗi cấu tạo; Tối ưu 1 chạm gom và áp dụng được nâng tiết diện cột/dầm."""
    # 1. Mặc định không có lỗi đỏ
    p_ok = ProjectInfo(project_name="BTCT OK 70B")
    p_ok.ensure_story_layouts()
    alerts_ok = check_btct_sanity_guard(p_ok)
    assert all(a["severity"] != "error" for a in alerts_ok)

    # 2. Cố tình tạo lỗi: cột 150x150, Df=0.5m, vách hầm 150mm -> bắt đủ 3 lỗi đỏ
    p_bad = ProjectInfo(project_name="BTCT Bad 70B")
    p_bad.ensure_story_layouts()
    p_bad.soil.foundation_depth_m = 0.50
    p_bad.basement.enabled = True
    p_bad.basement.wall_thick_mm = 150
    first_col_key = next(iter(p_bad.stories[0].column_sections.keys()), "A1")
    p_bad.stories[0].column_sections[first_col_key] = (150, 150)
    alerts_bad = check_btct_sanity_guard(p_bad)
    err_codes = {a["code"] for a in alerts_bad if a["severity"] == "error"}
    assert {"SG-BT-04", "SG-BT-05", "SG-BT-06"}.issubset(err_codes)

    # 3. Tối ưu 1 chạm gom lỗi cột & dầm và áp dụng nâng tiết diện thành công
    p_opt = ProjectInfo(project_name="BTCT Opt 70B")
    p_opt.ensure_story_layouts()
    st0 = p_opt.stories[0]
    col_key = next(iter(st0.column_sections.keys()))
    st0.column_sections[col_key] = (200, 200)
    bm0 = st0.beams[0]
    bm0.b_mm, bm0.h_mm = 200, 300

    res_mock = ProjectResults()
    res_mock.column_results = [
        SimpleNamespace(
            column_id=f"C-{col_key}-T1",
            story_name=st0.name,
            b_mm=200,
            h_mm=200,
            status="KHÔNG ĐẠT",
            overall_status="KHÔNG ĐẠT",
            rebar_ratio_pct=4.5,
            note="Hàm lượng thép vượt giới hạn",
        )
    ]
    res_mock.beam_results = [
        SimpleNamespace(
            beam_id=bm0.label,
            story_name=st0.name,
            b_mm=200,
            h_mm=300,
            status="KHÔNG ĐẠT",
            overall_status="KHÔNG ĐẠT",
            deflection_ok=False,
            shear_ok=True,
            note="Võng vượt giới hạn",
        )
    ]
    opt = build_btct_one_click_optimization_plan(p_opt, res_mock)
    assert opt["has_changes"] is True
    assert opt["column_changes"] >= 1 or opt["beam_changes"] >= 1
    applied = apply_btct_one_click_optimization(p_opt, opt)
    assert (applied.get("columns", 0) + applied.get("beams", 0)) >= 1
