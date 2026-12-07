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


def render_steel_townhouse_step6_export(info: ProjectInfo, ver: int) -> None:
    """Bước 6: Kiểm tra đồng bộ, xem trước Thuyết minh 5 chương & Xuất trọn bộ Word 12pt, PDF A4, Excel, DXF & ZIP."""
    from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
    from utils.steel_calc_notes import (
        build_steel_townhouse_design_memo,
        build_steel_townhouse_fem_memo,
        build_steel_townhouse_load_memo,
    )

    fem = run_steel_townhouse_fem(info, info.steel_townhouse)
    fem_3d = run_steel_townhouse_space_frame_3d(info, info.steel_townhouse, fem_2d=fem)
    des = run_steel_townhouse_design(info, fem_result=fem, cfg=info.steel_townhouse, fem_3d=fem_3d)
    anchor_grade = str(st.session_state.get(f"st_s5_anchor_grade_{ver}", list(ANCHOR_BOLT_GRADES.keys())[1]))
    hs_grade = str(st.session_state.get(f"st_s5_hs_grade_{ver}", list(HS_BOLT_GRADES.keys())[0]))
    cb = build_steel_townhouse_connections_and_boq(info, fem_result=fem, design_result=des, anchor_grade=anchor_grade, hs_grade=hs_grade)

    src_lbl = "Không gian 3D (6 DOF)" if des.get("force_source") == "3D" else "Khung phẳng 2D"
    render_zone_header(
        "6.1. Kiểm tra Trạng thái Đồng bộ Hồ sơ Nhà phố Khung thép + Sàn Deck",
        "auto",
        f"Toàn bộ 4 định dạng hồ sơ (Word 12pt, PDF A4 Tiếng Việt, Excel BOQ & AutoCAD .dxf 3 tờ A3) được xuất đồng bộ theo nguồn nội lực: {src_lbl}.",
    )
    srv = fem["serviceability"]
    kpi = cb["kpi"]
    st.dataframe(
        pd.DataFrame(
            [
                {"Hạng mục": "1. Hình học, Thép hình & Sàn Deck", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"{fem['geom']['num_stories']} tầng ({fem['geom']['width_x_m']:.1f}×{fem['geom']['total_length_y_m']:.1f}m) • {info.steel_townhouse.col_profile}"},
                {"Hạng mục": "2. Tải trọng Sàn & Gió TCVN 2737", "Trạng thái": "✅ Sẵn sàng", "Chi tiết": f"Vùng gió {info.wind_zone} • ΣVx={fem['loads']['wind_meta']['base_shear_x_d_kN']:.1f} / ΣVy={fem['loads']['wind_meta']['base_shear_y_d_kN']:.1f} kN"},
                {"Hạng mục": "3. Giải FEM 2 phương & Không gian 3D", "Trạng thái": "✅ ĐẠT" if (fem["equilibrium_ok"] and fem_3d["equilibrium_ok"] and srv["drift_x_ok"] and srv["drift_y_ok"]) else "⚠️ Cần soát", "Chi tiết": f"Nguồn thiết kế: {src_lbl} • Đỉnh X={srv['top_drift_x_mm']} / Y={srv['top_drift_y_mm']} mm"},
                {"Hạng mục": "4. Thiết kế Deck, Dầm & Cột 2P", "Trạng thái": "✅ ĐẠT" if des["overall_ok"] else "⚠️ Cần điều chỉnh", "Chi tiết": f"Max D/C={des['max_dc_ratio']:.3f} • Sàn Deck ({des['deck']['status']})"},
                {"Hạng mục": "5. Liên kết & BOQ Thép/Deck", "Trạng thái": "✅ ĐẠT" if cb["all_connections_ok"] else "⚠️ Cần soát", "Chi tiết": f"Khung thép {kpi['frame_steel_ton']:.2f} tấn ({kpi['frame_kg_per_m2']:.1f} kg/m²) • BT {kpi['deck_conc_m3']:.1f} m³"},
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander("📖 Xem trước Thuyết minh Tính toán Chi tiết Nhà phố Khung thép (Đầy đủ 5 Chương trước khi xuất)", expanded=False):
        st.markdown("### CHƯƠNG 2. TẢI TRỌNG SÀN DECK &amp; GIÓ 2 PHƯƠNG (TCVN 2737:2023)")
        st.markdown(build_steel_townhouse_load_memo(info, fem["loads"]))
        st.markdown("### CHƯƠNG 3. PHÂN TÍCH NỘI LỰC FEM 2 PHƯƠNG &amp; KHÔNG GIAN 3D")
        st.markdown(build_steel_townhouse_fem_memo(info, fem, fem_3d))
        st.markdown("### CHƯƠNG 4. THIẾT KẾ SÀN DECK 2 GIAI ĐOẠN, DẦM STUD &amp; CỘT 2 PHƯƠNG")
        st.markdown(build_steel_townhouse_design_memo(info, des))
        st.markdown("### CHƯƠNG 5. THIẾT KẾ 4 LIÊN KẾT ĐIỂN HÌNH")
        st.markdown(build_steel_townhouse_connections_memo(info, cb))

    render_zone_header(
        "6.2. Tải xuống Bộ Hồ sơ Kỹ thuật & Thuyết minh Nhà phố Khung thép + Sàn Deck",
        "mixed",
        "Bấm tải từng hồ sơ lẻ (Word 12pt, PDF A4, Excel BOQ, AutoCAD .dxf) hoặc tải trọn bộ 1 tệp nén .zip.",
    )
    bundle = export_steel_townhouse_zip_bundle(info, fem=fem, design=des, conn_boq=cb)
    slug = _safe_slug(info.project_name)
    stamp = bundle["stamp"]

    d1, d2, d3, d4 = st.columns(4, gap="small")
    with d1:
        st.download_button(
            "📄 Thuyết minh Word (.docx)",
            data=bundle["word_bytes"],
            file_name=f"ThuyetMinh_NhaPhoThep_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"st_dl_word_{ver}",
            help="Tải thuyết minh tính toán Nhà phố Khung thép + Sàn Deck cỡ chữ 12pt Times New Roman.",
        )
    with d2:
        st.download_button(
            "📕 Thuyết minh PDF (.pdf)",
            data=bundle["pdf_bytes"],
            file_name=f"ThuyetMinh_NhaPhoThep_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"st_dl_pdf_{ver}",
            help="Tải thuyết minh tính toán Nhà phố Khung thép + Sàn Deck định dạng PDF khổ A4 Tiếng Việt, đánh số trang & khung ký duyệt sẵn sàng in ấn.",
        )
    with d3:
        st.download_button(
            "📊 BOQ & Kiểm tra (.xlsx)",
            data=bundle["excel_bytes"],
            file_name=f"BOQ_NhaPhoThep_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"st_dl_excel_{ver}",
            help="Tải bảng khối lượng thép hình/Deck/bê tông/đinh Stud và kết quả kiểm tra Excel 4 sheet.",
        )
    with d4:
        st.download_button(
            "📐 Bản vẽ AutoCAD (.dxf)",
            data=bundle["dxf_bytes"],
            file_name=f"BanVe_NhaPhoThep_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"st_dl_dxf_{ver}",
            help="Tải bộ 3 tờ bản vẽ A3 (KT-01 Mặt đứng khung thép, KT-02 Mặt bằng dầm Deck & BOQ, KT-03 Chi tiết liên kết & Stud).",
        )

    st.download_button(
        "📦 TẢI TRỌN BỘ HỒ SƠ NHÀ PHỐ KHUNG THÉP (Word 12pt + PDF A4 + Excel BOQ + AutoCAD DXF .zip)",
        data=bundle["zip_bytes"],
        file_name=f"HoSo_NhaPhoKhungThep_{slug}_{stamp}.zip",
        mime="application/zip",
        type="primary",
        width="stretch",
        key=f"st_dl_zip_{ver}",
        help="Tải 1 tệp nén .zip chứa đầy đủ 4 định dạng: Thuyết minh Word 12pt, Thuyết minh PDF A4, Excel BOQ và AutoCAD .dxf.",
    )
