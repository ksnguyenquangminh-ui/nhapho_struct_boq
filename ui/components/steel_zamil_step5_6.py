"""Giao diện Bước 5 (Liên kết Chân cột, Nách khung, Đỉnh kèo & BOQ Thép) và Bước 6 (Xuất Hồ sơ Khung Zamil)."""

from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from core.steel.zamil_connections_boq import (
    ANCHOR_BOLT_GRADES,
    HS_BOLT_GRADES,
    build_zamil_connections_and_boq,
)
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from exporters.steel_zamil_exporters import export_zamil_zip_bundle
from models.project_model import ProjectInfo
from ui.components.steel_tcvn_guides import render_zamil_tcvn_guide
from ui.ui_helpers import render_zone_header
from utils.steel_calc_notes import build_zamil_connections_memo
from ui.components.steel_foundation_ui import render_steel_foundation_controls, render_steel_foundation_results


def _safe_slug(name: str) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", str(name or "KhungZamil")).strip("_")
    return s[:40] or "KhungZamil"


def render_zamil_step5_connections_boq(info: ProjectInfo, ver: int) -> None:
    """Bước 5: Thiết kế 3 liên kết điển hình (TCVN 5575:2024) & Bóc tách khối lượng Thép – Bu-lông – Tôn."""
    render_zone_header(
        "5.1. Cấu hình Cấp bền Bu-lông & Tính toán 3 Liên kết Điển hình (TCVN 5575:2024)",
        "mixed",
        "Tính toán đồng bộ liên kết Chân cột (theo bao phản lực ULS), Nách khung và Đỉnh kèo (mặt bích đầu + bu-lông cường độ cao).",
    )
    render_zamil_tcvn_guide("connections")
    with st.container(border=True):
        c1, c2 = st.columns(2, gap="medium")
        ab_opts = list(ANCHOR_BOLT_GRADES.keys())
        hs_opts = list(HS_BOLT_GRADES.keys())
        anchor_grade = str(
            c1.selectbox(
                "Cấp bền Bu-lông neo chân cột:",
                ab_opts,
                index=0,
                key=f"zm_s5_anchor_grade_{ver}",
                help="Chọn cấp bền bu-lông neo chân cột (5.6 tiêu chuẩn cho nhà xưởng thông dụng, 8.8 cho chân cột ngàm/cầu trục nặng).",
            )
        )
        hs_grade = str(
            c2.selectbox(
                "Cấp bền Bu-lông cường độ cao (Nách khung & Đỉnh kèo):",
                hs_opts,
                index=0,
                key=f"zm_s5_hs_grade_{ver}",
                help="Bu-lông cường độ cao cấp 8.8 hoặc 10.9 cho liên kết mặt bích đầu chịu mô-men.",
            )
        )

    render_steel_foundation_controls(info.steel_zamil, key_prefix="zm_s5", ver=ver)

    fem = run_zamil_fem_analysis(info, info.steel_zamil)
    des = run_zamil_design_checks(info, fem_result=fem, cfg=info.steel_zamil)
    cb = build_zamil_connections_and_boq(info, fem_result=fem, design_result=des, anchor_grade=anchor_grade, hs_grade=hs_grade)
    st.session_state[f"_zamil_cb_cache_{ver}"] = cb

    bc, ec, rc = cb["base_conn"], cb["eave_conn"], cb["ridge_conn"]
    k1, k2, k3 = st.columns(3, gap="medium")
    k1.metric("Chân cột (" + bc["support_mode"] + ")", f"{bc['status']} (D/C={bc['max_dc']:.2f})", f"{bc['plate_label']} • {bc['bolt_label']}")
    k2.metric("Nút Nách khung (R1)", f"{ec['status']} (D/C={ec['max_dc']:.2f})", f"{ec['plate_label']} • {ec['bolt_label']}")
    k3.metric("Nút Đỉnh kèo (R2)", f"{rc['status']} (D/C={rc['max_dc']:.2f})", f"{rc['plate_label']} • {rc['bolt_label']}")

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Liên kết": bc["name"],
                    "Nội lực thiết kế": f"N={bc['N_comp_kN']} / Nhổ={bc['N_uplift_kN']} kN • V={bc['Vx_kN']} kN • M={bc['Mz_kNm']} kN·m",
                    "Bản đế / Mặt bích": bc["plate_label"],
                    "Bu-lông": bc["bolt_label"],
                    "Đường hàn": f"hf={bc['weld_hf_mm']} mm",
                    "Max D/C": bc["max_dc"],
                    "KL": bc["status"],
                },
                {
                    "Liên kết": ec["name"],
                    "Nội lực thiết kế": f"M={ec['M_des_kNm']} kN·m • V={ec['V_des_kN']} kN • N={ec['N_des_kN']} kN",
                    "Bản đế / Mặt bích": ec["plate_label"],
                    "Bu-lông": ec["bolt_label"],
                    "Đường hàn": f"hf={ec['weld_hf_mm']} mm",
                    "Max D/C": ec["max_dc"],
                    "KL": ec["status"],
                },
                {
                    "Liên kết": rc["name"],
                    "Nội lực thiết kế": f"M={rc['M_des_kNm']} kN·m • V={rc['V_des_kN']} kN • N={rc['N_des_kN']} kN",
                    "Bản đế / Mặt bích": rc["plate_label"],
                    "Bu-lông": rc["bolt_label"],
                    "Đường hàn": f"hf={rc['weld_hf_mm']} mm",
                    "Max D/C": rc["max_dc"],
                    "KL": rc["status"],
                },
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("🔬 Kiểm tra Nâng cao Liên kết (Component Method: Prying Action, Panel Zone Shear, Ép mặt lỗ & Hình nón bê tông)", expanded=False):
        cb_cone = bc.get("concrete_breakout") or {}
        ec_pr = ec.get("prying") or {}
        ec_pz = ec.get("panel_zone") or {}
        rc_pr = rc.get("prying") or {}
        st.dataframe(
            pd.DataFrame(
                [
                    {"Liên kết / Thành phần": "Chân cột — Phá hoại hình nón bê tông (EN 1992-4)", "Thông số / Chế độ": f"hef={cb_cone.get('hef_mm', 500):.0f} mm • N_Rd,c={cb_cone.get('N_Rd_c_kN', 0):.1f} kN", "Tỷ số D/C": cb_cone.get("eta_breakout", 0.0), "Ghi chú cấu tạo": "ĐẠT" if cb_cone.get("ok", True) else "Tăng chiều sâu chôn neo / kích thước cổ móng"},
                    {"Liên kết / Thành phần": "Nách khung — T-stub Prying Action (EN 1993-1-8)", "Thông số / Chế độ": f"{ec_pr.get('prying_mode', '-')} (Q_pry={ec_pr.get('Q_prying_kN', 0):.1f} kN)", "Tỷ số D/C": ec_pr.get("eta_tstub", 0.0), "Ghi chú cấu tạo": f"Ép mặt lỗ bu-lông D/C={ec_pr.get('eta_bearing', 0):.3f}"},
                    {"Liên kết / Thành phần": "Nách khung — Cắt vùng bụng cột (Panel Zone Shear)", "Thông số / Chế độ": f"V_wp={ec_pz.get('V_wp_Ed_kN', 0):.1f} / V_Rd={ec_pz.get('V_wp_Rd_kN', 0):.1f} kN", "Tỷ số D/C": ec_pz.get("eta_panel_zone", 0.0), "Ghi chú cấu tạo": ec_pz.get("note", "-")},
                    {"Liên kết / Thành phần": "Đỉnh kèo — T-stub Prying Action & Ép mặt lỗ", "Thông số / Chế độ": f"{rc_pr.get('prying_mode', '-')} (Q_pry={rc_pr.get('Q_prying_kN', 0):.1f} kN)", "Tỷ số D/C": rc_pr.get("eta_tstub", 0.0), "Ghi chú cấu tạo": f"Ép mặt lỗ bu-lông D/C={rc_pr.get('eta_bearing', 0):.3f}"},
                ]
            ),
            width="stretch",
            hide_index=True,
        )

    with st.expander("📝 Thuyết minh tính toán chi tiết Liên kết Chân cột, Nách khung & Đỉnh kèo (TCVN 5575:2024)", expanded=False):
        st.markdown(build_zamil_connections_memo(info, cb))

    if bc["shear_key_needed"]:
        st.info("ℹ️ Lực cắt ngang chân cột lớn: khuyến nghị hàn thêm **khóa chống cắt (Shear Key)** bằng thép hình I150/U150 dưới đáy bản đế.")

    # ==========================================================================
    render_steel_foundation_results(cb.get("foundation"))

    # 5.2. BÓC TÁCH KHỐI LƯỢNG THÉP – BU-LÔNG – TÔN LỢP (BOQ)
    # ==========================================================================
    kpi = cb["kpi"]
    render_zone_header(
        "5.2. Tổng hợp Bóc tách Khối lượng Thép, Bu-lông & Tôn bao che (BOQ)",
        "auto",
        "Đồng bộ 100% từ tiết diện vát Bước 1, xà gồ Bước 4 và bản đế/mặt bích/bu-lông Bước 5.",
    )
    b1, b2, b3, b4 = st.columns(4, gap="small")
    b1.metric("Tổng Kết cấu Thép", f"{kpi['total_steel_ton']:.2f} tấn", f"{kpi['total_steel_kg']:,.0f} kg")
    b2.metric("Định mức Thép / m² sàn", f"{kpi['total_kg_per_m2']:.1f} kg/m²", f"Chính {kpi['main_kg_per_m2']} + Phụ {kpi['secondary_kg_per_m2']} kg/m²")
    b3.metric("Tổng Bu-lông Neo / CĐC", f"{kpi['qty_anchor_bolts']} / {kpi['qty_hs_bolts']} bộ")
    b4.metric("Tôn mái / Tôn vách", f"{kpi['roof_sheet_m2']:,.0f} / {kpi['wall_sheet_m2']:,.0f} m²")

    st.dataframe(pd.DataFrame(cb["boq_rows"]), width="stretch", hide_index=True)
    sf = cb.get("surface_fire") or {}
    if sf:
        with st.expander(f"🔥 Bóc tách Chi tiết Sơn chống gỉ ({sf['total_rust_paint_m2']:,.1f} m²) & Sơn chống cháy PCCC — Hệ số Ap/V max = {sf['max_Ap_V']:.0f} m⁻¹", expanded=False):
            f1, f2, f3, f4 = st.columns(4, gap="small")
            f1.metric("DT Sơn chống gỉ", f"{sf['total_rust_paint_m2']:,.1f} m²", f"TB {sf['m2_per_ton']:.1f} m²/tấn thép")
            f2.metric("DT Sơn chống cháy", f"{sf['total_fire_paint_m2']:,.1f} m²", "Khung chính lộ lửa 4 mặt")
            f3.metric("Hệ số Ap/V (max / TB)", f"{sf['max_Ap_V']:.0f} / {sf['avg_Ap_V']:.0f} m⁻¹", "QCVN 06:2022/BXD")
            f4.metric("DFT tham khảo R60 / R90", f"{sf['dft_r60_mm']:.2f} / {sf['dft_r90_mm']:.2f} mm", "Sơn phồng Intumescent")
            st.dataframe(pd.DataFrame(sf["member_rows"]), width="stretch", hide_index=True)

    # ==========================================================================
    # 5.3. KHÁI TOÁN & BÁO GIÁ ĐƠN GIÁ NHANH KẾT CẤU THÉP (CHỈNH ĐƠN GIÁ + EXCEL)
    # ==========================================================================
    from core.steel.steel_cost_estimate import build_steel_cost_estimate, export_steel_quotation_excel_bytes

    render_zone_header(
        "5.3. Khái toán & Báo giá nhanh Khung Zamil (Chỉnh đơn giá công ty & Xuất Excel công thức)",
        "mixed",
        "Liên thông 100% từ bảng BOQ Bước 5 sang đơn giá VNĐ (vật tư + gia công CNC + lắp dựng + sơn PCCC); sửa trực tiếp cột Đơn giá để cập nhật thành tiền tức thì.",
    )
    z_area = float(fem["mesh"]["geom"]["total_width_m"]) * float(fem["mesh"]["geom"]["total_length_m"])
    vc1, vc2 = st.columns([1.4, 2.6], gap="medium")
    vat_z = float(
        vc1.selectbox(
            "Thuế suất VAT áp dụng (%):",
            [0.0, 8.0, 10.0],
            index=1,
            key=f"zm_s5_vat_{ver}",
            help="Chọn mức thuế GTGT áp dụng cho báo giá xây lắp kết cấu thép (8% theo chính sách giảm thuế hoặc 10% tiêu chuẩn).",
        )
    )
    base_est = build_steel_cost_estimate(cb, floor_area_m2=z_area, vat_pct=vat_z, kind="zamil")
    ed_df = st.data_editor(
        pd.DataFrame(base_est["rows"]),
        width="stretch",
        hide_index=True,
        num_rows="fixed",
        disabled=["STT", "Hạng mục", "Mô tả cấu kiện", "ĐVT", "Khối lượng", "Thành tiền (VNĐ)"],
        column_config={
            "Khối lượng": st.column_config.NumberColumn("Khối lượng", format="%.1f"),
            "Đơn giá (VNĐ)": st.column_config.NumberColumn("Đơn giá (VNĐ)", min_value=0, step=1000, format="%d"),
            "Thành tiền (VNĐ)": st.column_config.NumberColumn("Thành tiền (VNĐ)", format="%d"),
        },
        key=f"zm_s5_price_editor_{ver}",
    )
    custom_p = {int(r["STT"]): float(r["Đơn giá (VNĐ)"]) for _, r in ed_df.iterrows()}
    est_z = build_steel_cost_estimate(cb, floor_area_m2=z_area, custom_prices=custom_p, vat_pct=vat_z, kind="zamil")

    q1, q2, q3, q4 = st.columns(4, gap="small")
    q1.metric("Giá trị trước VAT", f"{est_z['subtotal_vnd']/1e6:,.1f} triệu", f"{est_z['subtotal_vnd']:,.0f} đ")
    q2.metric(f"Thuế VAT ({est_z['vat_pct']:.0f}%)", f"{est_z['vat_vnd']/1e6:,.1f} triệu", f"{est_z['vat_vnd']:,.0f} đ")
    q3.metric("Tổng cộng sau VAT", f"{est_z['grand_total_vnd']/1e6:,.1f} triệu", f"{est_z['grand_total_vnd']:,.0f} đ")
    q4.metric("Suất đầu tư / m² sàn", f"{est_z['unit_cost_per_m2_vnd']/1e6:.2f} tr/m²", f"DT sàn {est_z['floor_area_m2']:,.0f} m²")

    with vc2:
        st.markdown("<div style='height: 26px;'></div>", unsafe_allow_html=True)
        st.download_button(
            "💰 Tải Bảng Báo giá Khung Zamil (.xlsx có công thức SUM)",
            data=export_steel_quotation_excel_bytes(info, est_z, kind_label="KHUNG ZAMIL — NHÀ XƯỞNG THÉP TIỀN CHẾ"),
            file_name=f"BaoGia_KhungZamil_{_safe_slug(info.project_name)}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"zm_s5_dl_quote_{ver}",
            help="Xuất bảng khái toán & báo giá kết cấu thép Khung Zamil định dạng Excel (.xlsx) có công thức tự tính Thành tiền, VAT và Suất đầu tư/m².",
        )


def render_zamil_step6_export(info: ProjectInfo, ver: int) -> None:
    """Bước 6: Kiểm tra đồng bộ, xem trước Thuyết minh/CNC & Xuất trọn bộ Word, PDF, Excel, DXF & Shop Drawing CNC."""
    from core.steel.steel_cache import get_cached_zamil_analysis
    from exporters.steel_shop_drawing_dxf import build_zamil_shop_drawing_data
    from utils.steel_calc_notes import (
        build_zamil_design_memo,
        build_zamil_fem_memo,
        build_zamil_load_memo,
    )

    fem, fem_3d = get_cached_zamil_analysis(info)
    des = run_zamil_design_checks(info, fem_result=fem, cfg=info.steel_zamil, fem_3d=fem_3d)
    anchor_grade = str(st.session_state.get(f"zm_s5_anchor_grade_{ver}", next(iter(ANCHOR_BOLT_GRADES.keys()))))
    hs_grade = str(st.session_state.get(f"zm_s5_hs_grade_{ver}", next(iter(HS_BOLT_GRADES.keys()))))
    cb = build_zamil_connections_and_boq(info, fem_result=fem, design_result=des, anchor_grade=anchor_grade, hs_grade=hs_grade)
    shop_data = build_zamil_shop_drawing_data(info, fem=fem, design=des, conn_boq=cb)

    src_lbl = "Không gian 3D (6 DOF)" if des.get("force_source") == "3D" else "Khung phẳng 2D"
    render_zone_header(
        "6.1. Kiểm tra Trạng thái Đồng bộ Hồ sơ & Shop Drawing Khung Zamil",
        "auto",
        f"Toàn bộ 5 tệp hồ sơ (Word 12pt, PDF A4, Excel BOQ, DXF Thiết kế & Shop Drawing chế tạo CNC) được xuất đồng bộ theo nguồn nội lực: {src_lbl}.",
    )
    srv = fem["serviceability"]
    kpi = cb["kpi"]
    st.dataframe(
        pd.DataFrame(
            [
                {"Hạng mục": "1. Hình học & Tiết diện vát", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"{fem['mesh']['geom']['total_width_m']:.1f}×{fem['mesh']['geom']['total_length_m']:.1f} m • {info.steel_zamil.steel_grade}"},
                {"Hạng mục": "2. Tải trọng TCVN 2737:2023", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"Vùng gió {info.wind_zone} • {len(fem['loads']['combinations'])} tổ hợp ULS/SLS"},
                {"Hạng mục": "3. Giải FEM 2D & Không gian 3D", "Trạng thái": "✅ ĐẠT" if (fem["equilibrium_ok"] and fem_3d["equilibrium_ok"] and srv["drift_ok"] and srv["defl_ok"]) else "⚠️ Cần soát", "Chi tiết": f"Nguồn thiết kế: {src_lbl} • Δ_vai={srv['drift_max_mm']}/{srv['drift_limit_mm']} mm • Giằng Tension-Only={fem_3d['brace_max_axial_kN']:.1f} kN"},
                {"Hạng mục": "4. Kiểm tra Thép TCVN 5575:2024", "Trạng thái": "✅ ĐẠT" if des["overall_ok"] else "⚠️ Cần điều chỉnh", "Chi tiết": f"Max D/C={des['max_dc_ratio']:.3f} • μ={des.get('mu_x_auto', 1.2):.2f} • P-Δ B2={(des.get('p_delta') or {}).get('B2', 1.0):.2f}"},
                {"Hạng mục": "5. Liên kết Component Method & BOQ", "Trạng thái": "✅ ĐẠT" if cb["all_connections_ok"] else "⚠️ Cần soát", "Chi tiết": f"Tổng thép {kpi['total_steel_ton']:.2f} tấn • Sơn PCCC {kpi.get('fire_paint_m2', 0):,.1f} m² • 3 tờ Shop CNC"},
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("📖 Xem trước Thuyết minh Tính toán Chi tiết Khung Zamil (Đầy đủ 5 Chương trước khi xuất)", expanded=False):
        st.markdown("### CHƯƠNG 2. TẢI TRỌNG & GIÓ NHÀ XƯỞNG (TCVN 2737:2023)")
        st.markdown(build_zamil_load_memo(info, fem["loads"]))
        st.markdown("### CHƯƠNG 3. PHÂN TÍCH NỘI LỰC FEM 2D & KHÔNG GIAN 3D")
        st.markdown(build_zamil_fem_memo(info, fem, fem_3d))
        st.markdown("### CHƯƠNG 4. KIỂM TRA BỀN – ỔN ĐỊNH CỘT, KÈO VÁT & XÀ GỒ")
        st.markdown(build_zamil_design_memo(info, des))
        st.markdown("### CHƯƠNG 5. THIẾT KẾ 3 LIÊN KẾT ĐIỂN HÌNH & PCCC")
        st.markdown(build_zamil_connections_memo(info, cb))

    with st.expander("🏭 Xem trước Bảng Tọa độ Khoan lỗ CNC & Phôi Chế tạo Shop Drawing (SH-01..SH-03)", expanded=False):
        st.markdown("**Bảng tọa độ lỗ CNC các bản mã chính (gốc `(0,0)` tại góc dưới-trái bản mã):**")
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
            key=f"zm_s6_dl_cert_{ver}",
            help="Xuất Phụ lục Chứng chỉ Kiểm chuẩn 19 tiêu chí đối chiếu SAP2000/ETABS & giải tích định dạng Word 12pt Times New Roman để nộp thẩm tra.",
        )

    from core.steel.steel_qa_qc import evaluate_zamil_qa_qc

    qa_z = evaluate_zamil_qa_qc(info, fem, fem_3d, des, cb, shop_data)
    if qa_z["can_release"]:
        st.success(f"✅ **QA/QC GATEKEEPER KHUNG ZAMIL — {qa_z['overall_status']}** ({qa_z['pass_count']}/{qa_z['total_count']} tiêu chí ĐẠT, {qa_z['warn_count']} lưu ý).")
        allow_z_dl = True
    else:
        st.error(
            f"⛔ **QA/QC GATEKEEPER KHUNG ZAMIL — {qa_z['overall_status']}:** "
            f"Có {qa_z['fail_count']} chốt kiểm toán chưa đạt. Khuyến nghị quay lại **Bước 4** bấm **«⚡ Gợi ý & Áp dụng Tiết diện Tối ưu 1 chạm»** trước khi phát hành hồ sơ."
        )
        allow_z_dl = st.checkbox(
            "Tôi là kỹ sư chủ trì, xác nhận vẫn mở khóa tải hồ sơ nháp để soát xét nội bộ",
            value=False,
            key=f"zm_s6_override_qa_{ver}",
            help="Đánh dấu để mở khóa tạm thời các nút tải hồ sơ Khung Zamil khi QA/QC Gatekeeper đang báo còn hạng mục chưa đạt.",
        )
    with st.expander(f"📋 Chi tiết Bảng chốt Kiểm toán QA/QC Khung Zamil ({qa_z['pass_count']}/{qa_z['total_count']} PASS)", expanded=not qa_z["can_release"]):
        st.dataframe(
            pd.DataFrame([{"Mã": c["code"], "Chốt kiểm toán": c["title"], "Kết luận": c["status"], "Chi tiết": c["detail"]} for c in qa_z["checks"]]),
            width="stretch",
            hide_index=True,
        )

    render_zone_header(
        "6.2. Tải xuống Bộ Hồ sơ Kỹ thuật & Bản vẽ Shop Drawing Chế tạo Khung Zamil",
        "mixed",
        "Bấm tải từng hồ sơ lẻ hoặc tải trọn bộ 1 tệp nén .zip gồm đủ 5 định dạng (Word, PDF, Excel, DXF Thiết kế & Shop Drawing CNC).",
    )
    bundle = export_zamil_zip_bundle(info, fem=fem, design=des, conn_boq=cb)
    slug = _safe_slug(info.project_name)
    stamp = bundle["stamp"]

    r1c1, r1c2, r1c3 = st.columns(3, gap="small")
    with r1c1:
        st.download_button(
            "📄 Thuyết minh Word (.docx)",
            data=bundle["word_bytes"],
            file_name=f"ThuyetMinh_Zamil_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"zm_dl_word_{ver}",
            help="Tải thuyết minh tính toán Khung Zamil cỡ chữ 12pt Times New Roman có nhúng sẵn hình vẽ 2D/3D & bản đồ D/C.",
        )
    with r1c2:
        st.download_button(
            "📕 Thuyết minh PDF (.pdf)",
            data=bundle["pdf_bytes"],
            file_name=f"ThuyetMinh_Zamil_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"zm_dl_pdf_{ver}",
            help="Tải thuyết minh tính toán Khung Zamil định dạng PDF khổ A4 Tiếng Việt, có sẵn hình vẽ, số trang & khung ký duyệt.",
        )
    with r1c3:
        st.download_button(
            "📊 BOQ & Kiểm tra (.xlsx)",
            data=bundle["excel_bytes"],
            file_name=f"BOQ_Zamil_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"zm_dl_excel_{ver}",
            help="Tải bảng khối lượng thép/tôn/bu-lông/sơn chống cháy PCCC và bảng kiểm tra D/C định dạng Excel.",
        )

    r2c1, r2c2 = st.columns(2, gap="small")
    with r2c1:
        st.download_button(
            "📐 Bản vẽ Thiết kế Kỹ thuật (.dxf)",
            data=bundle["dxf_bytes"],
            file_name=f"BanVe_ThietKe_Zamil_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"zm_dl_dxf_{ver}",
            help="Tải 3 tờ bản vẽ A3 Thiết kế Kỹ thuật (KT-01 Mặt đứng khung vát, KT-02 Mặt bằng giằng, KT-03 Chi tiết liên kết).",
        )
    with r2c2:
        st.download_button(
            "🏭 Shop Drawing Chế tạo CNC (.dxf)",
            data=bundle["shop_dxf_bytes"],
            file_name=f"ShopDrawing_CNC_Zamil_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"zm_dl_shop_dxf_{ver}",
            help="Tải 3 tờ A3 Shop Drawing chế tạo nhà máy (SH-01 Cột/Kèo & BOM, SH-02 Bản mã & tọa độ lỗ CNC, SH-03 Lịch phun bi & sơn PCCC).",
        )

    st.download_button(
        "📦 TẢI TRỌN BỘ HỒ SƠ KHUNG ZAMIL (Word + PDF + Excel + DXF Thiết kế + Shop Drawing CNC .zip)",
        data=bundle["zip_bytes"],
        file_name=f"HoSo_KhungZamil_{slug}_{stamp}.zip",
        mime="application/zip",
        type="primary",
        width="stretch",
        disabled=not allow_z_dl,
        key=f"zm_dl_zip_{ver}",
        help="Tải 1 tệp nén .zip chứa trọn bộ 5 tệp hồ sơ thiết kế & chế tạo Khung Zamil.",
    )
