"""Kiểm thử hồi quy Đợt 70A: Liên thông Thiết kế Móng (Móng đơn / Móng cọc ép), Cổ móng & Đà kiềng
cho Khung Zamil và Nhà phố Khung thép + Sàn Deck (2D/3D, BOQ, Báo giá, QA/QC, Word 12pt & PDF)."""

from __future__ import annotations

import io
from docx import Document

from core.steel.steel_cost_estimate import build_steel_cost_estimate
from core.steel.steel_modal_and_optimizer import run_townhouse_modal_analysis
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc, evaluate_zamil_qa_qc
from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d, run_zamil_space_frame_3d
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import suggest_preliminary_zamil_sections
from exporters.steel_pdf_exporter import export_steel_townhouse_pdf_bytes, export_zamil_pdf_bytes
from exporters.steel_shop_drawing_dxf import build_townhouse_shop_drawing_data, build_zamil_shop_drawing_data
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from exporters.steel_zamil_exporters import export_zamil_word_bytes
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.project_io import load_project_with_meta, serialize_project_bytes


def test_dot70a_zamil_and_townhouse_foundation_2d_3d_isolated_and_pile():
    """Cả 2 nhánh Nhà thép đạt thiết kế Móng đơn & Móng cọc ép ở cả 2D và 3D, khớp hình học bản đế–cổ móng."""
    for ftype in ("Móng đơn", "Móng cọc ép"):
        for src in ("2D", "3D"):
            pz = ProjectInfo(project_name="Zamil 70A", wind_zone="II", terrain_category="B")
            pz.steel_zamil.foundation_type = ftype
            pz.steel_zamil.analysis_force_source = src
            zcb = build_zamil_connections_and_boq(pz)
            zfnd = zcb["foundation"]
            assert zfnd["overall_ok"] is True, f"Zamil {src}/{ftype}: {zfnd['issues']}"
            assert zfnd["force_source"] == src
            assert zfnd["pedestal"]["geom_fit_ok"] is True
            assert zfnd["pedestal"]["anchor_embed_ok"] is True
            if ftype == "Móng đơn":
                assert zfnd["footing"]["uplift_sf"] >= 1.15
                assert zfnd["footing"]["top_rebar_x_label"] != ""
            else:
                assert zfnd["footing"]["pile_count"] >= 2
                assert zfnd["quantities"]["pile_total_m"] > 0.0

            pt = ProjectInfo(project_name="PhoThep 70A", wind_zone="II", terrain_category="C")
            pt.steel_townhouse.foundation_type = ftype
            pt.steel_townhouse.analysis_force_source = src
            tcb = build_steel_townhouse_connections_and_boq(pt)
            tfnd = tcb["foundation"]
            assert tfnd["overall_ok"] is True, f"PhoThep {src}/{ftype}: {tfnd['issues']}"
            assert tfnd["force_source"] == src
            assert tfnd["pedestal"]["geom_fit_ok"] is True
            assert tfnd["pedestal"]["anchor_embed_ok"] is True
            assert tfnd["tie_beam"]["ok"] is True


def test_dot70a_foundation_boq_toggle_cost_estimate_and_roundtrip():
    """Bật/tắt cộng dồn BOQ phần ngầm, định giá phần ngầm TP.HCM và Lưu/Mở bảo toàn tham số móng."""
    p0 = ProjectInfo(project_name="BOQ & RT 70A")
    p0.steel_zamil.foundation_type = "Móng cọc ép"
    p0.steel_zamil.pile_length_m = 15.0
    p0.steel_townhouse.soil_R0_kPa = 200.0
    p0.steel_townhouse.tie_beam_h_mm = 500

    # Roundtrip lưu/mở tệp dự án
    raw = serialize_project_bytes(p0, BuildingGeometry(), ProjectResults())
    loaded = load_project_with_meta(raw)
    p1 = loaded[0] if isinstance(loaded, tuple) else loaded
    assert p1.steel_zamil.foundation_type == "Móng cọc ép"
    assert abs(p1.steel_zamil.pile_length_m - 15.0) < 1e-6
    assert abs(p1.steel_townhouse.soil_R0_kPa - 200.0) < 1e-6
    assert p1.steel_townhouse.tie_beam_h_mm == 500

    # BOQ + Báo giá có hạng mục Móng & Phần ngầm (kể cả cọc BTCT)
    zcb_on = build_zamil_connections_and_boq(p1)
    fnd_rows = [r for r in zcb_on["boq_rows"] if r["Hạng mục"] == "Móng & Phần ngầm"]
    assert len(fnd_rows) == 5  # Đào đất, BT lót, BT kết cấu, Cốt thép, Cọc BTCT
    from core.boq.unit_price_store import get_factory_unit_price_book
    factory_book = get_factory_unit_price_book()
    est_z = build_steel_cost_estimate(
        zcb_on,
        floor_area_m2=p1.steel_zamil.floor_area_m2,
        kind="zamil",
        price_book=factory_book,
    )
    est_fnd = [r for r in est_z["rows"] if r["Hạng mục"] == "Móng & Phần ngầm"]
    assert len(est_fnd) == 5
    prices_by_desc = {r["Mô tả cấu kiện"]: r["Đơn giá (VNĐ)"] for r in est_fnd}
    assert any("Đào đất" in k and v == factory_book["excavation"]["unit_price_vnd"] for k, v in prices_by_desc.items())
    assert any("Bê tông lót" in k and v == factory_book["lean_concrete_B7.5"]["unit_price_vnd"] for k, v in prices_by_desc.items())
    assert any("Cọc BTCT" in k and v == factory_book["pile_250"]["unit_price_vnd"] for k, v in prices_by_desc.items())

    # Tắt cờ cộng dồn phần ngầm vào BOQ
    p1.steel_zamil.include_foundation_in_boq = False
    zcb_off = build_zamil_connections_and_boq(p1)
    assert not any(r["Hạng mục"] == "Móng & Phần ngầm" for r in zcb_off["boq_rows"])


def test_dot70a_qa_qc_foundation_gates_and_word_pdf_exports():
    """Cổng QA/QC QC-ZM-07 & QC-TH-08 đạt khi móng hợp lệ, chặn khi chiều sâu ngàm bu-lông không đủ; xuất Word 12pt & PDF có mục Móng."""
    # 1. Zamil hợp lệ + Word/PDF
    pz = ProjectInfo(project_name="Zamil Export 70A", wind_zone="II", terrain_category="B")
    for k, v in suggest_preliminary_zamil_sections(pz.steel_zamil).items():
        setattr(pz.steel_zamil, k, v)
    zf = run_zamil_fem_analysis(pz, pz.steel_zamil)
    zf3 = run_zamil_space_frame_3d(pz, pz.steel_zamil, fem_2d=zf)
    zd = run_zamil_design_checks(pz, fem_result=zf, cfg=pz.steel_zamil, fem_3d=zf3)
    zcb = build_zamil_connections_and_boq(pz, fem_result=zf, design_result=zd)
    zshop = build_zamil_shop_drawing_data(pz, fem=zf, design=zd, conn_boq=zcb)
    qa_z = evaluate_zamil_qa_qc(pz, zf, zf3, zd, zcb, zshop)
    g_zm7 = next(c for c in qa_z["checks"] if c["code"] == "QC-ZM-07")
    assert g_zm7["status"] == "PASS" and qa_z["can_release"] is True

    # Giả lập móng Zamil không đạt -> chặn phát hành tại QC-ZM-07
    zcb_bad = {**zcb, "foundation": {**zcb["foundation"], "overall_ok": False, "status": "KHÔNG ĐẠT"}}
    qa_z_bad = evaluate_zamil_qa_qc(pz, zf, zf3, zd, zcb_bad, zshop)
    assert next(c for c in qa_z_bad["checks"] if c["code"] == "QC-ZM-07")["status"] == "FAIL"
    assert qa_z_bad["can_release"] is False

    w_z = export_zamil_word_bytes(pz, fem=zf, design=zd, conn_boq=zcb)
    doc_z = Document(io.BytesIO(w_z))
    full_z = "\n".join(p.text for p in doc_z.paragraphs)
    assert "5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng" in full_z
    pdf_z = export_zamil_pdf_bytes(pz, fem=zf, design=zd, conn_boq=zcb)
    assert pdf_z.startswith(b"%PDF") and len(pdf_z) > 10_000

    # 2. Nhà phố Thép hợp lệ + ca Df nông 0.8m bị chặn tại QC-TH-08 + Word/PDF
    pt = ProjectInfo(project_name="PhoThep Export 70A", wind_zone="II", terrain_category="C")
    tf = run_steel_townhouse_fem(pt, pt.steel_townhouse)
    tf3 = run_steel_townhouse_space_frame_3d(pt, pt.steel_townhouse, fem_2d=tf)
    td = run_steel_townhouse_design(pt, fem_result=tf, cfg=pt.steel_townhouse, fem_3d=tf3)
    tcb = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)
    tmod = run_townhouse_modal_analysis(pt, fem=tf)
    tshop = build_townhouse_shop_drawing_data(pt, fem=tf, design=td, conn_boq=tcb)
    qa_t = evaluate_townhouse_steel_qa_qc(pt, tf, tf3, td, tcb, tmod, tshop)
    assert next(c for c in qa_t["checks"] if c["code"] == "QC-TH-08")["status"] == "PASS"
    assert qa_t["can_release"] is True

    # Chôn móng nông Df=0.80m không đủ ngàm bu-lông neo 950mm -> phải chặn phát hành
    pt.steel_townhouse.foundation_Df_m = 0.80
    tcb_shallow = build_steel_townhouse_connections_and_boq(pt, fem_result=tf, design_result=td)
    assert tcb_shallow["foundation"]["pedestal"]["anchor_embed_ok"] is False
    qa_t_bad = evaluate_townhouse_steel_qa_qc(pt, tf, tf3, td, tcb_shallow, tmod, tshop)
    assert next(c for c in qa_t_bad["checks"] if c["code"] == "QC-TH-08")["status"] == "FAIL"
    assert qa_t_bad["can_release"] is False

    w_t = export_steel_townhouse_word_bytes(pt, fem=tf, design=td, conn_boq=tcb)
    doc_t = Document(io.BytesIO(w_t))
    full_t = "\n".join(p.text for p in doc_t.paragraphs)
    assert "5.2. Liên thông Thiết kế Móng, Cổ móng & Đà kiềng" in full_t
    pdf_t = export_steel_townhouse_pdf_bytes(pt, fem=tf, design=td, conn_boq=tcb)
    assert pdf_t.startswith(b"%PDF") and len(pdf_t) > 10_000
