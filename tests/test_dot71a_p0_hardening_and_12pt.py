"""Kiểm thử hồi quy Đợt 71A:
1. Đồng nhất 100% cỡ chữ 12.0pt toàn bộ thuyết minh Word Zamil & Nhà phố Khung thép.
2. Cấu hình mặc định Nhà phố Khung thép 4T đạt xanh sạch 9/9 cổng QA/QC (QC-TH-07 PASS).
3. Sơ bộ Zamil nhịp lớn 36m cao 11m vùng gió IV + Móng cọc ép hội tụ ĐẠT cả khung, xà gồ & đài cọc (tự tăng số cọc theo nhổ + cắt ngang).
4. Tối ưu 1 chạm Nhà phố Khung thép tích hợp kiểm tra Động đất TCVN 9386 & Dao động bước chân Sàn Deck."""

from __future__ import annotations

import io
from docx import Document

from core.steel.steel_modal_and_optimizer import (
    optimize_townhouse_sections,
    run_townhouse_modal_analysis,
)
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc, evaluate_zamil_qa_qc
from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import PURLIN_CATALOG, run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import suggest_preliminary_zamil_sections
from exporters.steel_shop_drawing_dxf import (
    build_townhouse_shop_drawing_data,
    build_zamil_shop_drawing_data,
)
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from exporters.steel_zamil_exporters import export_zamil_word_bytes
from models.project_model import ProjectInfo


def _collect_docx_font_sizes(docx_bytes: bytes) -> set[float]:
    doc = Document(io.BytesIO(docx_bytes))
    sizes: set[float] = set()
    for p in doc.paragraphs:
        for r in p.runs:
            if r.text.strip() and r.font.size is not None:
                sizes.add(round(float(r.font.size.pt), 1))
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for r in p.runs:
                        if r.text.strip() and r.font.size is not None:
                            sizes.add(round(float(r.font.size.pt), 1))
    return sizes


def test_dot71a_steel_word_exports_strictly_uniform_12pt():
    """Thuyết minh Word của cả Khung Zamil và Nhà phố Khung thép phải đồng nhất tuyệt đối 12.0pt."""
    pz = ProjectInfo(project_name="Zamil 12pt Strict")
    for k, v in suggest_preliminary_zamil_sections(pz.steel_zamil, info=pz).items():
        setattr(pz.steel_zamil, k, v)
    zf = run_zamil_fem_analysis(pz, pz.steel_zamil)
    zd = run_zamil_design_checks(pz, fem_result=zf, cfg=pz.steel_zamil)
    zcb = build_zamil_connections_and_boq(pz, fem_result=zf, design_result=zd)
    wz = export_zamil_word_bytes(pz, fem=zf, design=zd, conn_boq=zcb)
    assert _collect_docx_font_sizes(wz) == {12.0}

    pt = ProjectInfo(project_name="Townhouse 12pt Strict")
    tf = run_steel_townhouse_fem(pt, pt.steel_townhouse)
    td = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse)
    tcb = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)
    wt = export_steel_townhouse_word_bytes(pt, fem=tf, design=td, conn_boq=tcb)
    assert _collect_docx_font_sizes(wt) == {12.0}


def test_dot71a_default_townhouse_steel_passes_all_9_qa_qc_gates():
    """Ca mặc định Nhà phố Khung thép 4T phải xanh sạch 9/9 cổng QA/QC (kể cả QC-TH-07 G_f)."""
    pt = ProjectInfo(project_name="Default 4T Clean 71A", wind_zone="II", terrain_category="C")
    tf = run_steel_townhouse_fem(pt, pt.steel_townhouse)
    tf3 = run_steel_townhouse_space_frame_3d(pt, pt.steel_townhouse, fem_2d=tf)
    td = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse, fem_3d=tf3)
    tcb = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)
    tmod = run_townhouse_modal_analysis(pt, fem=tf)
    tshop = build_townhouse_shop_drawing_data(pt, fem=tf, design=td, conn_boq=tcb)
    qa = evaluate_townhouse_steel_qa_qc(pt, tf, tf3, td, tcb, tmod, tshop)

    assert qa["can_release"] is True
    assert len(qa["checks"]) == 9
    assert all(c["status"] == "PASS" for c in qa["checks"]), f"Cổng chưa PASS: {qa['checks']}"


def test_dot71a_extreme_zamil_36m_wind4_and_pile_cap_auto_converge():
    """Zamil nhịp 36m cao 11m bước 7.5m vùng gió IV + Móng cọc ép hội tụ ĐẠT toàn diện sau sơ bộ."""
    assert "Z300x80x20x2.5" in PURLIN_CATALOG
    pz = ProjectInfo(project_name="Zamil 36m Wind IV 71A", wind_zone="IV", terrain_category="A")
    pz.steel_zamil.span_m = 36.0
    pz.steel_zamil.eave_height_m = 11.0
    pz.steel_zamil.bay_spacing_m = 7.5
    pz.steel_zamil.num_bays = 8
    pz.steel_zamil.foundation_type = "Móng cọc ép"
    pz.steel_zamil.foundation_R0_kPa = 80.0

    sug = suggest_preliminary_zamil_sections(pz.steel_zamil, info=pz)
    for k, v in sug.items():
        setattr(pz.steel_zamil, k, v)

    zf = run_zamil_fem_analysis(pz, pz.steel_zamil)
    zf3 = run_zamil_space_frame_3d(pz, pz.steel_zamil, fem_2d=zf)
    zd = run_zamil_design_checks(pz, fem_result=zf, cfg=pz.steel_zamil, fem_3d=zf3)
    zcb = build_zamil_connections_and_boq(pz, fem_result=zf, design_result=zd)
    zshop = build_zamil_shop_drawing_data(pz, fem=zf, design=zd, conn_boq=zcb)
    qa = evaluate_zamil_qa_qc(pz, zf, zf3, zd, zcb, zshop)

    assert zd["overall_ok"] is True
    assert float(zd["max_dc_ratio"]) <= 1.0
    assert zf["serviceability"]["drift_ok"] is True
    assert zf["serviceability"]["defl_ok"] is True
    assert zcb["foundation"]["overall_ok"] is True
    assert zcb["foundation"]["footing"]["pile_count"] >= 4
    assert qa["can_release"] is True


def test_dot71a_townhouse_optimizer_checks_seismic_and_footfall_vibration():
    """Bộ tối ưu 1 chạm Nhà phố Khung thép phải đảm bảo cả Động đất TCVN 9386 và cải thiện dao động bước chân."""
    pt6 = ProjectInfo(project_name="PhoThep 6T Opt 71A", wind_zone="III", terrain_category="B")
    pt6.steel_townhouse.num_stories = 6
    pt6.steel_townhouse.width_x_m = 4.0
    pt6.steel_townhouse.seismic_ag_g = 0.12
    pt6.steel_townhouse.seismic_ground_type = "D"

    tf6 = run_steel_townhouse_fem(pt6, pt6.steel_townhouse)
    td6 = run_steel_townhouse_design(pt6, fem_result=tf6, cfg=pt6.steel_townhouse)
    opt6 = optimize_townhouse_sections(pt6, fem=tf6, design=td6)
    assert opt6["found_passing"] is True
    assert opt6["opt_dc"] <= 1.0
    assert opt6["opt_seismic_ok"] is True
    assert opt6["opt_vib_ok"] is True
    assert opt6["opt_fn_Hz"] >= 4.0
    assert "D/C=" in opt6["summary"]

    # Sàn nhịp rộng 6.5m dầm phụ yếu -> tối ưu nâng dầm phụ đạt dao động bước chân
    pv = ProjectInfo(project_name="PhoThep Vib Opt 71A", wind_zone="II", terrain_category="C")
    pv.steel_townhouse.width_x_m = 6.5
    pv.steel_townhouse.sec_beam_profile = "I200x100x5.5x8"
    fv = run_steel_townhouse_fem(pv, pv.steel_townhouse)
    dv = run_steel_townhouse_design(pv, fem_result=fv, cfg=pv.steel_townhouse)
    optv = optimize_townhouse_sections(pv, fem=fv, design=dv)
    assert optv["found_passing"] is True
    assert optv["opt_vib_ok"] is True
    assert optv["opt_fn_Hz"] >= float(dv["footfall_vibration"]["fn_Hz"])
