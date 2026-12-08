"""Giao diện Bước 5 (Liên kết Nút khung, Chân cột, Nối cột & BOQ) và Bước 6 (Xuất Hồ sơ Nhà phố Khung thép)."""

from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import ANCHOR_BOLT_GRADES, HS_BOLT_GRADES
from exporters.steel_townhouse_exporters import export_steel_townhouse_zip_bundle
from models.project_model import ProjectInfo
from ui.components.steel_tcvn_guides import render_steel_townhouse_tcvn_guide
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_steel_townhouse_connections_memo
from ui.components.steel_foundation_ui import render_steel_foundation_controls, render_steel_foundation_results


def _safe_slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "NhaPhoKhungThep")).strip("_")
    return s[:40] or "NhaPhoKhungThep"


def render_steel_townhouse_step5_connections_boq(info: ProjectInfo, ver: int) -> None:
    """Bước 5: Thiết kế 4 Liên kết điển hình (TCVN 5575:2024) & Bóc tách BOQ Thép – Sàn Deck – Bê tông – Đinh Stud."""
    render_zone_header(
        "5.1. Cấp bền Bu-lông & Kiểm tra 4 Liên kết Điển hình (TCVN 5575:2024)",
        "mixed",
        "Tính toán đồng bộ liên kết Chân cột 2 phương, Nút khung cứng Dầm chính–Cột, Khớp Dầm phụ–Dầm chính và Mối nối cột tầng.",
    )
    render_steel_townhouse_tcvn_guide("connections")
    with st.container(border=True):
        c1, c2 = st.columns(2, gap="medium")
        ab_opts = list(ANCHOR_BOLT_GRADES.keys())
        hs_opts = list(HS_BOLT_GRADES.keys())
        anchor_grade = str(
            c1.selectbox(
                "Cấp bền Bu-lông neo chân cột:",
                ab_opts,
                index=1,
                key=f"st_s5_anchor_grade_{ver}",
                help="Khuyến nghị bu-lông neo cấp 8.8 cho nhà phố khung thép nhiều tầng chịu mô-men ngàm 2 phương.",
            )
        )
        hs_grade = str(
            c2.selectbox(
                "Cấp bền Bu-lông cường độ cao (Nút khung, Dầm phụ & Nối cột):",
                hs_opts,
                index=0,
                key=f"st_s5_hs_grade_{ver}",
                help="Bu-lông cường độ cao cấp 8.8 hoặc 10.9 cho liên kết nút khung chịu mô-men và mối nối cột.",
            )
        )

    render_steel_foundation_controls(info.steel_townhouse, key_prefix="st_s5", ver=ver)

    fem = run_steel_townhouse_fem(info, info.steel_townhouse)
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=info.steel_townhouse)
    cb = build_steel_townhouse_connections_and_boq(info, fem_result=fem, design_result=des, anchor_grade=anchor_grade, hs_grade=hs_grade)
    st.session_state[f"_st_cb_cache_{ver}"] = cb

    k1, k2, k3, k4 = st.columns(4, gap="small")
    for col_box, conn in zip((k1, k2, k3, k4), cb["connections"]):
        short_t = conn["name"].split("(")[0].strip()
        col_box.metric(short_t, f"{conn['status']} (D/C={conn['max_dc']:.2f})", conn["bolt_label"])

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Liên kết điển hình": c["name"],
                    "Nội lực thiết kế": c["forces_desc"],
                    "Bản đế / Mặt bích / Bản mã": c["plate_label"],
                    "Bu-lông": c["bolt_label"],
                    "Đường hàn": f"hf={c['weld_hf_mm']} mm" if c["weld_hf_mm"] > 0 else "Bu-lông ốp 2 mặt",
                    "Max D/C": c["max_dc"],
                    "KL": c["status"],
                }
                for c in cb["connections"]
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("🔬 Kiểm tra Nâng cao Liên kết (Component Method: Prying Action, Panel Zone Shear, Ép mặt lỗ & Hình nón bê tông)", expanded=False):
        bc_t = cb["base_conn"]
        j2_t = cb["beam_col_conn"]
        cb_cone = bc_t.get("concrete_breakout") or {}
        j2_pr = j2_t.get("prying") or {}
        j2_pz = j2_t.get("panel_zone") or {}
        st.dataframe(
            pd.DataFrame(
                [
                    {"Liên kết / Thành phần": "Chân cột 2P — Phá hoại hình nón bê tông (EN 1992-4)", "Thông số / Chế độ": f"hef={cb_cone.get('hef_mm', 500):.0f} mm • N_Rd,c={cb_cone.get('N_Rd_c_kN', 0):.1f} kN", "Tỷ số D/C": cb_cone.get("eta_breakout", 0.0), "Ghi chú cấu tạo": "ĐẠT" if cb_cone.get("ok", True) else "Tăng chiều sâu chôn neo / kích thước cổ móng"},
                    {"Liên kết / Thành phần": "Nút khung Dầm–Cột — T-stub Prying Action (EN 1993-1-8)", "Thông số / Chế độ": f"{j2_pr.get('prying_mode', '-')} (Q_pry={j2_pr.get('Q_prying_kN', 0):.1f} kN)", "Tỷ số D/C": j2_pr.get("eta_tstub", 0.0), "Ghi chú cấu tạo": f"Ép mặt lỗ bu-lông D/C={j2_pr.get('eta_bearing', 0):.3f}"},
                    {"Liên kết / Thành phần": "Nút khung Dầm–Cột — Cắt vùng bụng cột (Panel Zone Shear)", "Thông số / Chế độ": f"V_wp={j2_pz.get('V_wp_Ed_kN', 0):.1f} / V_Rd={j2_pz.get('V_wp_Rd_kN', 0):.1f} kN", "Tỷ số D/C": j2_pz.get("eta_panel_zone", 0.0), "Ghi chú cấu tạo": j2_pz.get("note", "-")},
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    with st.expander("📝 Thuyết minh tính toán chi tiết 4 Liên kết Điển hình (TCVN 5575:2024)", expanded=False):
        st.markdown(build_steel_townhouse_connections_memo(info, cb))

    render_steel_foundation_results(cb.get("foundation"))

    # 5.2. BOQ Thép – Sàn Deck – Bê tông – Stud
    kpi = cb["kpi"]
    render_zone_header(
        "5.2. Tổng hợp Bóc tách Khối lượng (BOQ) Thép hình, Sàn Deck, Bê tông & Đinh Stud",
        "auto",
        "Đồng bộ 100% từ lưới khung & thép hình Bước 1, đinh chống cắt Stud Bước 4 và liên kết Bước 5.",
    )
    b1, b2, b3, b4 = st.columns(4, gap="small")
    b1.metric("Khung thép + Bản mã", f"{kpi['frame_steel_ton']:.2f} tấn", f"{kpi['frame_steel_kg']:,.0f} kg ({kpi['frame_kg_per_m2']:.1f} kg/m²)")
    b2.metric("Tôn Sàn Deck / Lưới thép", f"{kpi['deck_sheet_m2']:,.0f} m²", f"Lưới sàn: {kpi['mesh_rebar_kg']:,.0f} kg")
    b3.metric("Bê tông Sàn Deck", f"{kpi['deck_conc_m3']:.2f} m³", f"Mác {info.steel_townhouse.concrete_grade} (đã trừ sóng)")
    b4.metric("Đinh Stud / Bu-lông CĐC", f"{kpi['qty_studs']} / {kpi['qty_hs_bolts']}", f"BL neo: {kpi['qty_anchor_bolts']} bộ")

    st.dataframe(pd.DataFrame(cb["boq_rows"]), width="stretch", hide_index=True)
    sf = cb.get("surface_fire") or {}
    if sf:
        with st.expander(f"🔥 Bóc tách Chi tiết Sơn chống gỉ ({sf['total_rust_paint_m2']:,.1f} m²) & Sơn chống cháy PCCC ({sf['total_fire_paint_m2']:,.1f} m² — Ap/V max={sf['max_Ap_V']:.0f} m⁻¹)", expanded=False):
            f1, f2, f3, f4 = st.columns(4, gap="small")
            f1.metric("DT Sơn chống gỉ", f"{sf['total_rust_paint_m2']:,.1f} m²", f"TB {sf['m2_per_ton']:.1f} m²/tấn thép")
            f2.metric("DT Sơn chống cháy PCCC", f"{sf['total_fire_paint_m2']:,.1f} m²", "Cột 4 mặt / Dầm Deck 3 mặt")
            f3.metric("Hệ số Ap/V (max / TB)", f"{sf['max_Ap_V']:.0f} / {sf['avg_Ap_V']:.0f} m⁻¹", "QCVN 06:2022/BXD")
            f4.metric("DFT tham khảo R60 / R90", f"{sf['dft_r60_mm']:.2f} / {sf['dft_r90_mm']:.2f} mm", "Sơn phồng Intumescent")
            st.dataframe(pd.DataFrame(sf["member_rows"]), width="stretch", hide_index=True)

    # ==========================================================================
    # 5.3. KHÁI TOÁN & BÁO GIÁ ĐƠN GIÁ NHANH NHÀ PHỐ KHUNG THÉP + SÀN DECK
    # ==========================================================================
    from core.steel.steel_cost_estimate import build_steel_cost_estimate, export_steel_quotation_excel_bytes

    render_zone_header(
        "5.3. Khái toán & Báo giá nhanh Nhà phố Khung thép + Sàn Deck (Chỉnh đơn giá & Xuất Excel)",
        "mixed",
        "Liên thông 100% từ bảng BOQ Bước 5 (thép hình H/I, tôn Deck, bê tông, đinh Stud, bu-lông, sơn chống cháy PCCC); chỉnh đơn giá trực tiếp để cập nhật thành tiền.",
    )
    th_geom = fem["geom"]
    th_area = float(th_geom.get("total_floor_area_m2", float(th_geom["width_x_m"]) * float(th_geom["total_length_y_m"]) * int(th_geom["num_stories"])))
    vc1, vc2 = st.columns([1.4, 2.6], gap="medium")
    vat_t = float(
        vc1.selectbox(
            "Thuế suất VAT áp dụng (%):",
            [0.0, 8.0, 10.0],
            index=1,
            key=f"st_s5_vat_{ver}",
            help="Chọn mức thuế GTGT áp dụng cho báo giá kết cấu thép & sàn Deck nhà phố (8% hoặc 10%).",
        )
    )
    base_est_t = build_steel_cost_estimate(cb, floor_area_m2=th_area, vat_pct=vat_t, kind="townhouse_steel")
    ed_df_t = st.data_editor(
        pd.DataFrame(base_est_t["rows"]),
        width="stretch",
        hide_index=True,
        num_rows="fixed",
        disabled=["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng", "Thành tiền (VNĐ)"],
        column_config={
            "Khối lượng": st.column_config.NumberColumn("Khối lượng", format="%.1f"),
            "Đơn giá (VNĐ)": st.column_config.NumberColumn("Đơn giá (VNĐ)", min_value=0, step=1000, format="%d"),
            "Thành tiền (VNĐ)": st.column_config.NumberColumn("Thành tiền (VNĐ)", format="%d"),
        },
        key=f"st_s5_price_editor_{ver}",
    )
    custom_pt = {int(r["STT"]): float(r["Đơn giá (VNĐ)"]) for _, r in ed_df_t.iterrows()}
    est_t = build_steel_cost_estimate(cb, floor_area_m2=th_area, custom_prices=custom_pt, vat_pct=vat_t, kind="townhouse_steel")

    q1, q2, q3, q4 = st.columns(4, gap="small")
    q1.metric("Giá trị trước VAT", f"{est_t['subtotal_vnd']/1e6:,.1f} triệu", f"{est_t['subtotal_vnd']:,.0f} đ")
    q2.metric(f"Thuế VAT ({est_t['vat_pct']:.0f}%)", f"{est_t['vat_vnd']/1e6:,.1f} triệu", f"{est_t['vat_vnd']:,.0f} đ")
    q3.metric("Tổng cộng sau VAT", f"{est_t['grand_total_vnd']/1e6:,.1f} triệu", f"{est_t['grand_total_vnd']:,.0f} đ")
    q4.metric("Suất đầu tư / m² sàn", f"{est_t['unit_cost_per_m2_vnd']/1e6:.2f} tr/m²", f"Tổng DT {est_t['floor_area_m2']:,.0f} m²")

    with vc2:
        st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "💰 Tải Bảng Báo giá Nhà phố Khung thép (.xlsx có công thức SUM)",
            data=export_steel_quotation_excel_bytes(info, est_t, kind_label="NHÀ PHỐ KHUNG THÉP NHIỀU TẦNG + SÀN DECK"),
            file_name=f"BaoGia_NhaPhoKhungThep_{_safe_slug(info.project_name)}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"st_s5_dl_quote_{ver}",
            help="Xuất bảng khái toán & báo giá Nhà phố Khung thép + Sàn Deck định dạng Excel (.xlsx) có công thức tự tính Thành tiền, VAT và Suất đầu tư/m².",
        )


def render_steel_townhouse_step6_export(info: ProjectInfo, ver: int) -> None:
    """Bước 6: Kiểm tra đồng bộ, xem trước Thuyết minh/CNC & Xuất trọn bộ Word, PDF, Excel, DXF & Shop Drawing CNC."""
    from core.steel.steel_cache import get_cached_townhouse_analysis
    from exporters.steel_shop_drawing_dxf import build_townhouse_shop_drawing_data
    from utils.steel_calc_notes import (
        build_steel_townhouse_design_memo,
        build_steel_townhouse_fem_memo,
        build_steel_townhouse_load_memo,
    )

    fem, fem_3d = get_cached_townhouse_analysis(info)
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=info.steel_townhouse, fem_3d=fem_3d)
    anchor_grade = str(st.session_state.get(f"st_s5_anchor_grade_{ver}", list(ANCHOR_BOLT_GRADES.keys())[1]))
    hs_grade = str(st.session_state.get(f"st_s5_hs_grade_{ver}", list(HS_BOLT_GRADES.keys())[0]))
    cb = build_steel_townhouse_connections_and_boq(info, fem_result=fem, design_result=des, anchor_grade=anchor_grade, hs_grade=hs_grade)
    shop_data = build_townhouse_shop_drawing_data(info, fem=fem, design=des, conn_boq=cb)

    src_lbl = "Không gian 3D (6 DOF)" if des.get("force_source") == "3D" else "Khung phẳng 2D"
    render_zone_header(
        "6.1. Kiểm tra Trạng thái Đồng bộ Hồ sơ & Shop Drawing Nhà phố Khung thép",
        "auto",
        f"Toàn bộ 5 tệp hồ sơ (Word 12pt, PDF A4, Excel BOQ, DXF Thiết kế & Shop Drawing chế tạo CNC) được xuất đồng bộ theo nguồn nội lực: {src_lbl}.",
    )
    srv = fem["serviceability"]
    kpi = cb["kpi"]
    st.dataframe(
        pd.DataFrame(
            [
                {"Hạng mục": "1. Hình học, Thép hình & Sàn Deck", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"{fem['geom']['num_stories']} tầng ({fem['geom']['width_x_m']:.1f}×{fem['geom']['total_length_y_m']:.1f}m) • {info.steel_townhouse.col_profile}"},
                {"Hạng mục": "2. Tải trọng Sàn & Gió TCVN 2737", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"Vùng gió {info.wind_zone} • ΣVx={fem['loads']['wind_meta']['base_shear_x_d_kN']:.1f} / ΣVy={fem['loads']['wind_meta']['base_shear_y_d_kN']:.1f} kN"},
                {"Hạng mục": "3. Giải FEM 2 phương & Không gian 3D", "Trạng thái": "✅ ĐẠT" if (fem["equilibrium_ok"] and fem_3d["equilibrium_ok"] and srv["drift_x_ok"] and srv["drift_y_ok"]) else "⚠️ Cần soát", "Chi tiết": f"Nguồn thiết kế: {src_lbl} • Đỉnh X={srv['top_drift_x_mm']} / Y={srv['top_drift_y_mm']} mm"},
                {"Hạng mục": "4. Thiết kế Deck, Dầm & Cột 2P", "Trạng thái": "✅ ĐẠT" if des["overall_ok"] else "⚠️ Cần điều chỉnh", "Chi tiết": f"Max D/C={des['max_dc_ratio']:.3f} • P-Δ B2={(des.get('p_delta') or {}).get('B2_max', 1.0):.2f} • Deck ({des['deck']['status']})"},
                {"Hạng mục": "5. Liên kết Component Method & BOQ", "Trạng thái": "✅ ĐẠT" if cb["all_connections_ok"] else "⚠️ Cần soát", "Chi tiết": f"Khung thép {kpi['frame_steel_ton']:.2f} tấn • Sơn PCCC {kpi.get('fire_paint_m2', 0):,.1f} m² • 3 tờ Shop CNC"},
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("📖 Xem trước Thuyết minh Tính toán Chi tiết Nhà phố Khung thép (Đầy đủ 5 Chương trước khi xuất)", expanded=False):
        st.markdown("### CHƯƠNG 2. TẢI TRỌNG SÀN DECK & GIÓ 2 PHƯƠNG (TCVN 2737:2023)")
        st.markdown(build_steel_townhouse_load_memo(info, fem["loads"]))
        st.markdown("### CHƯƠNG 3. PHÂN TÍCH NỘI LỰC FEM 2 PHƯƠNG & KHÔNG GIAN 3D")
        st.markdown(build_steel_townhouse_fem_memo(info, fem, fem_3d))
        st.markdown("### CHƯƠNG 4. THIẾT KẾ SÀN DECK 2 GIAI ĐOẠN, DẦM STUD & CỘT 2 PHƯƠNG")
        st.markdown(build_steel_townhouse_design_memo(info, des))
        st.markdown("### CHƯƠNG 5. THIẾT KẾ 4 LIÊN KẾT ĐIỂN HÌNH & PCCC")
        st.markdown(build_steel_townhouse_connections_memo(info, cb))

    with st.expander("🏭 Xem trước Bảng Tọa độ Khoan lỗ CNC & Phôi Chế tạo Shop Drawing (SH-01..SH-03)", expanded=False):
        st.markdown("**Bảng tọa độ lỗ CNC 4 bản mã chính (gốc `(0,0)` tại góc dưới-trái bản mã):**")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Mã bản": p["plate_code"],
                        "Tên bản mã": p["name"],
                        "Quy cách (mm)": f"PL {p['L_mm']}×{p['B_mm']}×{p['t_mm']}",
                        "Khoan lỗ": f"{p['n_holes']} lỗ Ø{p['d0_mm']} (M{p['d_bolt_mm']})",
                        "e / p (mm)": f"{p['e_actual_mm']} / {p['p_actual_mm']}",
                        "TCVN Bảng 38": "ĐẠT" if p["spacing_ok"] else "SOÁT",
                        "SL tấm": p["qty_plates"],
                        "Tổng KL (kg)": p["total_wt_kg"],
                    }
                    for p in shop_data["plates"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        st.markdown("**Bảng kê phôi cắt cấu kiện chính (BOM nhà máy):**")
        st.dataframe(pd.DataFrame(shop_data["bom_rows"]), width="stretch", hide_index=True)

    from core.steel.steel_accuracy_benchmark import run_full_accuracy_verification_suite
    from core.steel.steel_cost_estimate import export_verification_certificate_docx_bytes

    ver_rep = run_full_accuracy_verification_suite()
    with st.expander(
        f"🛡️ Chứng chỉ Kiểm chuẩn Độ chính xác Lõi tính toán (QA/QC — ĐẠT {ver_rep['passed_checks']}/{ver_rep['total_checks']} tiêu chí • Sai số max {ver_rep['max_rel_err_pct']:.4f}%)",
        expanded=False,
    ):
        st.success(f"✅ Lõi tính toán đã vượt qua **{ver_rep['passed_checks']}/{ver_rep['total_checks']}** bài toán đối chuẩn độc lập (Giải tích SBVL, SAP2000/ETABS, TCVN 2737:2023, TCVN 5575:2024, EN 1993-1-8 & CNC) với sai số lớn nhất chỉ **{ver_rep['max_rel_err_pct']:.4f}%**.")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Mã": r["id"],
                        "Hạng mục": r["category"],
                        "Chỉ tiêu đối chiếu": r["title"],
                        "Giải tích": r["exact_val"],
                        "Phần mềm tính": r["app_val"],
                        "ĐVT": r["unit"],
                        "Sai số (%)": r["rel_err_pct"],
                        "KL": "ĐẠT" if r["passed"] else "LỆCH",
                    }
                    for r in ver_rep["rows"]
                ]
            ),
            width="stretch",
            hide_index=True,
        )
        st.download_button(
            "📜 Tải Phụ lục Chứng chỉ Kiểm chuẩn Độ chính xác (.docx 12pt — Kẹp hồ sơ thẩm tra)",
            data=export_verification_certificate_docx_bytes(info, ver_rep),
            file_name=f"ChungChi_KiemChuan_DoChinhXac_{_safe_slug(info.project_name)}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"st_s6_dl_cert_{ver}",
            help="Xuất Phụ lục Chứng chỉ Kiểm chuẩn 19 tiêu chí đối chiếu SAP2000/ETABS & giải tích định dạng Word 12pt Times New Roman để nộp thẩm tra.",
        )

    from core.steel.steel_modal_and_optimizer import run_townhouse_modal_analysis
    from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc

    mod_t = run_townhouse_modal_analysis(info, fem=fem)
    qa_t = evaluate_townhouse_steel_qa_qc(info, fem, fem_3d, des, cb, mod_t, shop_data)
    if qa_t["can_release"]:
        st.success(f"✅ **QA/QC GATEKEEPER NHÀ PHỐ THÉP — {qa_t['overall_status']}** ({qa_t['pass_count']}/{qa_t['total_count']} tiêu chí ĐẠT, {qa_t['warn_count']} lưu ý).")
        allow_t_dl = True
    else:
        st.error(
            f"⛔ **QA/QC GATEKEEPER NHÀ PHỐ THÉP — {qa_t['overall_status']}:** "
            f"Có {qa_t['fail_count']} chốt kiểm toán chưa đạt. Khuyến nghị quay lại **Bước 4** bấm **«⚡ Gợi ý & Áp dụng Tiết diện Tối ưu 1 chạm»** trước khi phát hành hồ sơ."
        )
        allow_t_dl = st.checkbox(
            "Tôi là kỹ sư chủ trì, xác nhận vẫn mở khóa tải hồ sơ nháp để soát xét nội bộ",
            value=False,
            key=f"st_s6_override_qa_{ver}",
            help="Đánh dấu để mở khóa tạm thời các nút tải hồ sơ Nhà phố Khung thép khi QA/QC Gatekeeper đang báo còn hạng mục chưa đạt.",
        )
    with st.expander(f"📋 Chi tiết Bảng chốt Kiểm toán QA/QC Nhà phố Khung thép ({qa_t['pass_count']}/{qa_t['total_count']} PASS)", expanded=not qa_t["can_release"]):
        st.dataframe(
            pd.DataFrame([{"Mã": c["code"], "Chốt kiểm toán": c["title"], "Kết luận": c["status"], "Chi tiết": c["detail"]} for c in qa_t["checks"]]),
            width="stretch",
            hide_index=True,
        )

    render_zone_header(
        "6.2. Tải xuống Bộ Hồ sơ Kỹ thuật & Bản vẽ Shop Drawing Chế tạo Nhà phố Khung thép",
        "mixed",
        "Bấm tải từng hồ sơ lẻ hoặc tải trọn bộ 1 tệp nén .zip gồm đủ 5 định dạng (Word, PDF, Excel, DXF Thiết kế & Shop Drawing CNC).",
    )
    bundle = export_steel_townhouse_zip_bundle(info, fem=fem, design=des, conn_boq=cb)
    slug = _safe_slug(info.project_name)
    stamp = bundle["stamp"]

    r1c1, r1c2, r1c3 = st.columns(3, gap="small")
    with r1c1:
        st.download_button(
            "📄 Thuyết minh Word (.docx)",
            data=bundle["word_bytes"],
            file_name=f"ThuyetMinh_NhaPhoThep_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"st_dl_word_{ver}",
            help="Tải thuyết minh tính toán Nhà phố Khung thép cỡ chữ 12pt Times New Roman có nhúng sẵn hình vẽ 2D/3D & bản đồ D/C.",
        )
    with r1c2:
        st.download_button(
            "📕 Thuyết minh PDF (.pdf)",
            data=bundle["pdf_bytes"],
            file_name=f"ThuyetMinh_NhaPhoThep_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"st_dl_pdf_{ver}",
            help="Tải thuyết minh tính toán Nhà phố Khung thép định dạng PDF khổ A4 Tiếng Việt, có sẵn hình vẽ & khung ký duyệt.",
        )
    with r1c3:
        st.download_button(
            "📊 BOQ & Kiểm tra (.xlsx)",
            data=bundle["excel_bytes"],
            file_name=f"BOQ_NhaPhoThep_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"st_dl_excel_{ver}",
            help="Tải bảng khối lượng thép hình/Deck/bê tông/đinh Stud/sơn PCCC và kết quả kiểm tra Excel.",
        )

    r2c1, r2c2 = st.columns(2, gap="small")
    with r2c1:
        st.download_button(
            "📐 Bản vẽ Thiết kế Kỹ thuật (.dxf)",
            data=bundle["dxf_bytes"],
            file_name=f"BanVe_ThietKe_NhaPhoThep_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"st_dl_dxf_{ver}",
            help="Tải 3 tờ A3 Thiết kế Kỹ thuật (KT-01 Mặt đứng khung thép, KT-02 Mặt bằng dầm Deck, KT-03 Chi tiết liên kết & Stud).",
        )
    with r2c2:
        st.download_button(
            "🏭 Shop Drawing Chế tạo CNC (.dxf)",
            data=bundle["shop_dxf_bytes"],
            file_name=f"ShopDrawing_CNC_NhaPhoThep_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"st_dl_shop_dxf_{ver}",
            help="Tải 3 tờ A3 Shop Drawing chế tạo nhà máy (SH-01 Cột H & Dầm Stud, SH-02 4 bản mã & tọa độ lỗ CNC, SH-03 Lịch Stud & sơn PCCC).",
        )

    st.download_button(
        "📦 TẢI TRỌN BỘ HỒ SƠ NHÀ PHỐ KHUNG THÉP (Word + PDF + Excel + DXF Thiết kế + Shop Drawing CNC .zip)",
        data=bundle["zip_bytes"],
        file_name=f"HoSo_NhaPhoKhungThep_{slug}_{stamp}.zip",
        mime="application/zip",
        type="primary",
        width="stretch",
        disabled=not allow_t_dl,
        key=f"st_dl_zip_{ver}",
        help="Tải 1 tệp nén .zip chứa trọn bộ 5 tệp hồ sơ thiết kế & chế tạo Nhà phố Khung thép + Sàn Deck.",
    )
