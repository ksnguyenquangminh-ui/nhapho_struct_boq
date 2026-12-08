"""Kiểm thử hồi quy Đợt 69 (Gói P0):
- Mặc định Nhà phố Thép ĐẠT 100% ngay khi mở + Mở rộng H400/SHS300/SHS350/I500 cứu ca 6 tầng 4m.
- Hồi tiếp hệ số giật gió động G_f (TCVN 2737:2023 §10.2.7) khi Modal báo f1 < 1.0 Hz.
- Lưu/Mở tệp dự án bảo toàn cả 3 nhánh (BTCT + Zamil + Phố Thép + nguồn 2D/3D).
- Đồng bộ force_source 2D/3D ở Bước 5 và QA/QC Gatekeeper chặn hồ sơ lỗi ở Bước 6 Nhà Thép.
- 100% widget toàn thư mục ui/ có chú thích help=."""

from __future__ import annotations

import ast
from pathlib import Path

from core.steel.steel_modal_and_optimizer import (
    calc_dynamic_gust_factor_tcvn2737,
    optimize_townhouse_sections,
    run_townhouse_modal_analysis,
)
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc, evaluate_zamil_qa_qc
from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d, run_zamil_space_frame_3d
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import suggest_preliminary_zamil_sections
from exporters.steel_shop_drawing_dxf import build_townhouse_shop_drawing_data, build_zamil_shop_drawing_data
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from utils.project_io import load_project_with_meta, serialize_project_bytes


def test_dot69_default_townhouse_steel_passes_and_extreme_6story_optimizes():
    """Mặc định Nhà phố Thép đạt 100% ngay khi mở; ca khắc nghiệt 6 tầng hẹp 4m Gió III tối ưu tìm được phương án ĐẠT."""
    info = ProjectInfo(project_name="Default Pho Thep", wind_zone="II", terrain_category="C")
    fem = run_steel_townhouse_fem(info, info.steel_townhouse)
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=info.steel_townhouse)
    assert des["overall_ok"] is True
    assert all(b["ok"] for b in des["beam_checks"])

    p_ext = ProjectInfo(project_name="Pho Thep 6T 4m W-III", wind_zone="III", terrain_category="B")
    p_ext.steel_townhouse = SteelTownhouseConfig(
        num_stories=6, width_x_m=4.0, col_profile="H200x200x8x12", main_beam_profile="I250x125x6x9"
    )
    mod_ext = run_townhouse_modal_analysis(p_ext)
    assert mod_ext["is_rigid_wind"] is False
    assert mod_ext["recommended_Gf"] > 0.85
    assert mod_ext["gf_ok"] is False

    g_rigid = calc_dynamic_gust_factor_tcvn2737(1.25, 14.0, 5.0, "C")
    g_flex = calc_dynamic_gust_factor_tcvn2737(0.55, 22.0, 4.0, "B")
    assert g_rigid["recommended_Gf"] == 0.85 and g_rigid["is_rigid"] is True
    assert g_flex["recommended_Gf"] > 0.85 and g_flex["is_rigid"] is False

    opt = optimize_townhouse_sections(p_ext)
    assert opt["found_passing"] is True
    assert opt["opt_dc"] <= 1.0


def test_dot69_save_load_roundtrip_all_3_branches_and_step5_source_sync():
    """Lưu/Mở tệp dự án bảo toàn cả 3 nhánh; Bước 5 Zamil & Phố Thép đồng bộ chính xác force_source 2D/3D."""
    p0 = ProjectInfo(project_name="Roundtrip 3 Nhanh Dot 69")
    p0.steel_zamil.span_m = 27.5
    p0.steel_zamil.crane_enabled = True
    p0.steel_zamil.analysis_force_source = "3D"
    p0.steel_townhouse.col_profile = "H400x400x13x21"
    p0.steel_townhouse.analysis_force_source = "3D"
    p0.steel_townhouse.wind_gust_Gf = 1.08

    raw = serialize_project_bytes(p0, BuildingGeometry(), ProjectResults())
    loaded = load_project_with_meta(raw)
    p1 = loaded[0] if isinstance(loaded, tuple) else loaded
    assert abs(p1.steel_zamil.span_m - 27.5) < 1e-6
    assert p1.steel_zamil.crane_enabled is True
    assert p1.steel_zamil.analysis_force_source == "3D"
    assert p1.steel_townhouse.col_profile == "H400x400x13x21"
    assert p1.steel_townhouse.analysis_force_source == "3D"
    assert abs(p1.steel_townhouse.wind_gust_Gf - 1.08) < 1e-6

    pz = ProjectInfo(project_name="Sync Zamil 69", wind_zone="II", terrain_category="B")
    pz.steel_zamil.analysis_force_source = "2D"
    zcb2 = build_zamil_connections_and_boq(pz)
    pz.steel_zamil.analysis_force_source = "3D"
    zcb3 = build_zamil_connections_and_boq(pz)
    assert zcb2["force_source"] == "2D" and zcb3["force_source"] == "3D"

    pt = ProjectInfo(project_name="Sync Pho Thep 69", wind_zone="II", terrain_category="C")
    pt.steel_townhouse.analysis_force_source = "2D"
    tcb2 = build_steel_townhouse_connections_and_boq(pt)
    pt.steel_townhouse.analysis_force_source = "3D"
    tcb3 = build_steel_townhouse_connections_and_boq(pt)
    assert tcb2["force_source"] == "2D" and tcb3["force_source"] == "3D"


def test_dot69_steel_qa_qc_gatekeeper_blocks_failures_and_passes_valid():
    """QA/QC Gatekeeper cho cả 2 nhánh Nhà Thép: đạt chuẩn với mô hình hợp lệ và chặn phát hành khi mô hình lỗi."""
    pz = ProjectInfo(project_name="QA Zamil", wind_zone="II", terrain_category="B")
    for k, v in suggest_preliminary_zamil_sections(pz.steel_zamil).items():
        setattr(pz.steel_zamil, k, v)
    zf = run_zamil_fem_analysis(pz, pz.steel_zamil)
    zf3 = run_zamil_space_frame_3d(pz, pz.steel_zamil, fem_2d=zf)
    zd = run_zamil_design_checks(pz, fem_result=zf, cfg=pz.steel_zamil, fem_3d=zf3)
    zcb = build_zamil_connections_and_boq(pz, fem_result=zf, design_result=zd)
    zshop = build_zamil_shop_drawing_data(pz, fem=zf, design=zd, conn_boq=zcb)
    qa_z_ok = evaluate_zamil_qa_qc(pz, zf, zf3, zd, zcb, zshop)
    assert qa_z_ok["can_release"] is True and qa_z_ok["fail_count"] == 0

    pz_bad = ProjectInfo(project_name="QA Zamil Bad", wind_zone="IV", terrain_category="A")
    pz_bad.steel_zamil = SteelZamilConfig(span_m=30.0, col_h_top_mm=350, rafter_h_eave_mm=350, rafter_h_mid_mm=450)
    zfb = run_zamil_fem_analysis(pz_bad, pz_bad.steel_zamil)
    zfb3 = run_zamil_space_frame_3d(pz_bad, pz_bad.steel_zamil, fem_2d=zfb)
    zdb = run_zamil_design_checks(pz_bad, fem_result=zfb, cfg=pz_bad.steel_zamil, fem_3d=zfb3)
    zcbb = build_zamil_connections_and_boq(pz_bad, fem_result=zfb, design_result=zdb)
    zshopb = build_zamil_shop_drawing_data(pz_bad, fem=zfb, design=zdb, conn_boq=zcbb)
    qa_z_bad = evaluate_zamil_qa_qc(pz_bad, zfb, zfb3, zdb, zcbb, zshopb)
    assert qa_z_bad["can_release"] is False and qa_z_bad["fail_count"] >= 2

    pt = ProjectInfo(project_name="QA Pho Thep", wind_zone="II", terrain_category="C")
    tf = run_steel_townhouse_fem(pt, pt.steel_townhouse)
    tf3 = run_steel_townhouse_space_frame_3d(pt, pt.steel_townhouse, fem_2d=tf)
    td = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse, fem_3d=tf3)
    tcb = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)
    tmod = run_townhouse_modal_analysis(pt, fem=tf)
    tshop = build_townhouse_shop_drawing_data(pt, fem=tf, design=td, conn_boq=tcb)
    qa_t_ok = evaluate_townhouse_steel_qa_qc(pt, tf, tf3, td, tcb, tmod, tshop)
    assert qa_t_ok["can_release"] is True and qa_t_ok["fail_count"] == 0


def test_dot69_zero_ui_widgets_missing_help_across_entire_app():
    """100% widget tương tác trong toàn bộ thư mục ui/ phải có tham số help= (0 widget thiếu)."""
    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox", "multiselect", "slider", "toggle"}
    missing = []
    for p in sorted(Path("ui").rglob("*.py")):
        tr = ast.parse(p.read_text(encoding="utf-8"))
        for node in ast.walk(tr):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                if "help" not in {kw.arg for kw in node.keywords}:
                    missing.append(f"{p.as_posix()}:L{node.lineno} ({node.func.attr})")
    assert missing == [], f"Còn widget thiếu help=: {missing[:10]}"
