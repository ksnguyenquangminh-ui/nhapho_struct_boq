"""Tab 2 (Hồ sơ Nghiệm thu & Sổ mẫu thí nghiệm) & Tab 3 (Quản lý Hợp đồng, Phát sinh & Thanh toán) cho Quản Lý & Nghiệm Thu."""

from __future__ import annotations

from datetime import date as _date
from typing import Any

import pandas as pd
import streamlit as st

from core.site_management import (
    CONCRETE_CUBE_R28_MPA,
    CONTRACT_TYPE_OPTIONS,
    evaluate_concrete_sample_status,
    generate_default_acceptance_records,
    generate_default_payment_milestones,
    summarize_site_management,
)
from models.project_model import ProjectInfo
from models.site_management_model import (
    AcceptanceRecord,
    ConcreteTestSample,
    ContractAddendum,
    PaymentMilestone,
    SiteManagementData,
)
from ui.ui_helpers import render_zone_header


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def render_acceptance_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Tab 2: Bộ Hồ sơ Nghiệm thu Công trình nhà dân dụng (NĐ 06/2021, NĐ 35/2023, TT 10/2021, TCVN 4453:1995)."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    render_zone_header(
        "✅ Bộ Hồ sơ Nghiệm thu Công trình Nhà dân dụng (NĐ 06/2021 • NĐ 35/2023 • TT 10/2021 • TCVN 4453:1995)",
        "auto",
        "Tự động khởi tạo danh mục biên bản nghiệm thu đầu vào, công việc từng tầng, giai đoạn & hoàn thành đưa vào sử dụng + Sổ theo dõi mẫu nén bê tông R7/R28.",
    )

    a1, a2, a3 = st.columns([1.2, 1.0, 1.0])
    with a1:
        if st.button(
            "🔄 Tự sinh / Làm mới Danh mục Nghiệm thu theo công trình",
            type="primary",
            width="stretch",
            key=f"p7_gen_acc_{ver}",
            help="Tự động sinh trọn bộ biên bản nghiệm thu vật liệu, phần móng/cọc/hầm, khung từng tầng, hoàn thiện & bàn giao khớp cấu hình công trình.",
        ):
            sm.acceptance_records = generate_default_acceptance_records(pf)
            st.rerun()
    with a2:
        stage_opts = ["Tất cả giai đoạn"] + sorted({r.stage for r in sm.acceptance_records})
        sel_stage = st.selectbox(
            "Lọc theo giai đoạn:",
            stage_opts,
            key=f"p7_acc_stage_flt_{ver}",
            help="Lọc nhanh các biên bản nghiệm thu theo giai đoạn thi công.",
        )
    with a3:
        st.metric(
            "🤖 Tiến độ Nghiệm thu",
            f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT",
            f"{summ['acceptance_pct']:.1f}% hoàn tất",
        )

    if not sm.acceptance_records:
        st.info("📌 Nhấn nút **«Tự sinh / Làm mới Danh mục Nghiệm thu theo công trình»** phía trên để khởi tạo ngay bộ biên bản chuẩn NĐ 06/2021/NĐ-CP.")
    else:
        shown_recs = [
            (idx, r)
            for idx, r in enumerate(sm.acceptance_records)
            if sel_stage == "Tất cả giai đoạn" or r.stage == sel_stage
        ]
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Số BB": r.record_no,
                        "Phân loại": r.category,
                        "Giai đoạn": r.stage,
                        "Nội dung nghiệm thu": r.title,
                        "Tiêu chuẩn": r.standard_ref,
                        "Ngày NT": r.inspect_date or "—",
                        "Trạng thái": "✅ Đạt" if r.status == "Đạt" else ("❌ Không đạt" if "không" in r.status.lower() else "⚪ Chưa thực hiện"),
                    }
                    for _, r in shown_recs
                ]
            ),
            width="stretch",
            hide_index=True,
        )

        # Cập nhật chi tiết 1 biên bản đang chọn
        rec_labels = [f"{r.record_no} — {r.title}" for _, r in shown_recs]
        sel_rec_lbl = st.selectbox(
            "✍️ Chọn Biên bản cần cập nhật ngày nghiệm thu, tiêu chí & kết luận:",
            rec_labels,
            key=f"p7_acc_edit_sel_{ver}",
            help="Chọn biên bản cụ thể để cập nhật ngày nghiệm thu, trạng thái Đạt/Không đạt, tiêu chí kiểm tra và kết luận trước khi xuất Word.",
        )
        sel_orig_idx = shown_recs[rec_labels.index(sel_rec_lbl)][0]
        rec = sm.acceptance_records[sel_orig_idx]
        with st.container(border=True):
            ec1, ec2, ec3 = st.columns([0.9, 1.0, 1.1])
            with ec1:
                rec.inspect_date = st.text_input(
                    "Ngày nghiệm thu (YYYY-MM-DD):",
                    value=rec.inspect_date or _date.today().strftime("%Y-%m-%d"),
                    key=f"p7_acc_dt_{sel_orig_idx}_{ver}",
                    help="Ngày lập biên bản nghiệm thu hiện trường (ghi vào mẫu biên bản Word).",
                )
            with ec2:
                st_opts = ["Chưa thực hiện", "Đạt", "Không đạt - khắc phục"]
                rec.status = st.selectbox(
                    "Trạng thái nghiệm thu:",
                    st_opts,
                    index=st_opts.index(rec.status) if rec.status in st_opts else 0,
                    key=f"p7_acc_st_{sel_orig_idx}_{ver}",
                    help="Đánh dấu 'Đạt' khi đủ điều kiện chuyển bước thi công tiếp theo (Điều 21–23 NĐ 06/2021).",
                )
            with ec3:
                rec.location_zone = st.text_input(
                    "Vị trí / Phạm vi nghiệm thu:",
                    value=rec.location_zone,
                    key=f"p7_acc_loc_{sel_orig_idx}_{ver}",
                    help="Trục, tầng hoặc cấu kiện cụ thể được nghiệm thu.",
                )
            rec.check_criteria = st.text_area(
                "Nội dung kiểm tra & Tiêu chí đánh giá:",
                value=rec.check_criteria,
                height=75,
                key=f"p7_acc_crit_{sel_orig_idx}_{ver}",
                help="Các thông số kỹ thuật, sai số cho phép, điều kiện đối chiếu bản vẽ & TCVN.",
            )
            rec.conclusion = st.text_input(
                "Kết luận nghiệm thu:",
                value=rec.conclusion,
                key=f"p7_acc_conc_{sel_orig_idx}_{ver}",
                help="Nội dung kết luận in trực tiếp tại mục 7 của Biên bản nghiệm thu.",
            )

    # Thêm biên bản phát sinh riêng
    with st.expander("➕ Thêm Biên bản Nghiệm thu bổ sung (nếu công trình có hạng mục đặc thù)", expanded=False):
        nc1, nc2, nc3 = st.columns(3)
        with nc1:
            n_cat = st.selectbox(
                "Phân loại biên bản:",
                ["Nghiệm thu công việc xây dựng", "Vật liệu đầu vào", "Nghiệm thu giai đoạn", "Nghiệm thu hoàn thành"],
                key=f"p7_new_acc_cat_{ver}",
                help="Phân nhóm biên bản theo NĐ 06/2021/NĐ-CP.",
            )
        with nc2:
            n_stage = st.text_input(
                "Giai đoạn:",
                value="Hoàn thiện & M&E",
                key=f"p7_new_acc_stg_{ver}",
                help="Tên giai đoạn để gom nhóm trong danh mục hồ sơ nghiệm thu.",
            )
        with nc3:
            n_std = st.text_input(
                "Tiêu chuẩn căn cứ:",
                value="NĐ 06/2021/NĐ-CP; TCVN 4453:1995",
                key=f"p7_new_acc_std_{ver}",
                help="Mã văn bản/TCVN làm căn cứ kiểm tra nghiệm thu.",
            )
        n_title = st.text_input(
            "Tên nội dung biên bản nghiệm thu:",
            value="",
            key=f"p7_new_acc_title_{ver}",
            help="Ví dụ: Nghiệm thu lắp đặt hệ thống PCCC / Hồ bơi / Bể phốt BTCT.",
        )
        if st.button("➕ Thêm vào danh mục nghiệm thu", key=f"p7_btn_add_acc_{ver}"):
            if n_title.strip():
                sm.acceptance_records.append(
                    AcceptanceRecord(
                        record_no=f"NT-BS-{len(sm.acceptance_records) + 1:02d}",
                        category=n_cat,
                        stage=n_stage or "Bổ sung",
                        title=n_title.strip(),
                        standard_ref=n_std,
                    )
                )
                st.rerun()

    # Sổ theo dõi lấy mẫu nén bê tông R7 / R28
    with st.expander(f"🧪 Sổ theo dõi Tổ mẫu Thí nghiệm Nén Bê tông R7 / R28 ({len(sm.concrete_samples)} tổ mẫu — TCVN 4453:1995 & TCVN 3118:2022)", expanded=True):
        sc1, sc2, sc3, sc4, sc5, sc6 = st.columns([0.8, 1.2, 0.8, 0.7, 0.7, 0.7])
        with sc1:
            s_code = st.text_input(
                "Mã tổ mẫu:",
                value=f"M-{len(sm.concrete_samples) + 1:02d}",
                key=f"p7_smp_code_{ver}",
                help="Mã ký hiệu tổ mẫu đúc tại công trường (mỗi tổ gồm 3 viên 150×150×150 mm).",
            )
        with sc2:
            s_el = st.text_input(
                "Cấu kiện đổ bê tông:",
                value="Dầm – Sàn Tầng 2",
                key=f"p7_smp_el_{ver}",
                help="Tên cấu kiện/tầng tương ứng với tổ mẫu bê tông (TCVN 4453:1995: mỗi 20 m³ cột/dầm/sàn lấy tối thiểu 1 tổ mẫu).",
            )
        with sc3:
            s_grade = st.selectbox(
                "Cấp độ bền:",
                list(CONCRETE_CUBE_R28_MPA.keys()),
                index=list(CONCRETE_CUBE_R28_MPA.keys()).index(pf["concrete_grade"]) if pf["concrete_grade"] in CONCRETE_CUBE_R28_MPA else 3,
                key=f"p7_smp_gr_{ver}",
                help="Cấp độ bền chịu nén thiết kế (B20→R28≥25.7 MPa; B25→R28≥32.1 MPa; B30→R28≥38.5 MPa theo TCVN 5574:2018).",
            )
        with sc4:
            s_vol = float(
                st.number_input(
                    "KL (m³):",
                    min_value=0.5,
                    max_value=500.0,
                    value=15.0,
                    step=1.0,
                    key=f"p7_smp_vol_{ver}",
                    help="Khối lượng bê tông đại diện của tổ mẫu.",
                )
            )
        with sc5:
            s_r7 = float(
                st.number_input(
                    "R7 (MPa):",
                    min_value=0.0,
                    max_value=100.0,
                    value=0.0,
                    step=0.5,
                    key=f"p7_smp_r7_{ver}",
                    help="Kết quả nén mẫu 7 ngày tuổi (để 0 nếu chưa đến ngày nén; yêu cầu tham khảo ≥ 70% R28).",
                )
            )
        with sc6:
            s_r28 = float(
                st.number_input(
                    "R28 (MPa):",
                    min_value=0.0,
                    max_value=100.0,
                    value=0.0,
                    step=0.5,
                    key=f"p7_smp_r28_{ver}",
                    help="Kết quả nén mẫu chuẩn 28 ngày tuổi từ phòng thí nghiệm LAS-XD (TCVN 3118:2022).",
                )
            )
        sb1, sb2 = st.columns([1.2, 1.0])
        with sb1:
            if st.button("➕ Lưu tổ mẫu bê tông", type="primary", width="stretch", key=f"p7_btn_add_smp_{ver}"):
                smp = ConcreteTestSample(
                    sample_code=s_code,
                    cast_date=_date.today().strftime("%Y-%m-%d"),
                    element_name=s_el,
                    concrete_grade=s_grade,
                    volume_m3=s_vol,
                    r7_mpa=s_r7,
                    r28_mpa=s_r28,
                )
                smp.result_status = evaluate_concrete_sample_status(smp)
                sm.concrete_samples.append(smp)
                st.rerun()
        with sb2:
            if sm.concrete_samples and st.button("🗑️ Xóa tổ mẫu cuối", width="stretch", key=f"p7_btn_del_smp_{ver}"):
                sm.concrete_samples.pop()
                st.rerun()

        if sm.concrete_samples:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Mã mẫu": s.sample_code,
                            "Ngày đổ": s.cast_date,
                            "Cấu kiện": s.element_name,
                            "Mác BT": s.concrete_grade,
                            "KL (m³)": s.volume_m3,
                            "R7 (MPa)": s.r7_mpa,
                            "R28 (MPa)": s.r28_mpa,
                            "R28 yêu cầu (MPa)": CONCRETE_CUBE_R28_MPA.get(s.concrete_grade.upper(), 32.1),
                            "Đánh giá TCVN 3118": evaluate_concrete_sample_status(s),
                        }
                        for s in sm.concrete_samples
                    ]
                ),
                width="stretch",
                hide_index=True,
            )


def render_contract_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Tab 3: Quản lý Hợp đồng thi công, Phụ lục phát sinh & Lịch thanh toán theo đợt (TT 02/2023/TT-BXD)."""
    sm: SiteManagementData = info.site_management
    ct = sm.contract
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    render_zone_header(
        "📜 Quản lý Hợp đồng, Phụ lục Phát sinh & Dòng tiền Công trình (NĐ 37/2015 • NĐ 50/2021 • TT 02/2023/TT-BXD)",
        "input",
        "Theo dõi giá trị hợp đồng gốc, phát sinh tăng/giảm, tiến độ thanh toán gắn mốc nghiệm thu, thời hạn bảo hành (Điều 28 NĐ 06/2021) và dòng tiền thực tế.",
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🤖 HĐ sau điều chỉnh", _fmt_vnd(summ["revised_contract_vnd"]), f"Phát sinh: {summ['approved_addenda_vnd']:+,.0f} đ")
    k2.metric("🤖 Đã thu của CĐT", _fmt_vnd(summ["total_paid_in_vnd"]), f"Còn thu: {_fmt_vnd(summ['receivable_vnd'])}")
    k3.metric("🤖 Chi thực tế (NC+VT)", _fmt_vnd(summ["total_site_spend_vnd"]), f"NC {_fmt_vnd(summ['total_labor_cost_vnd'])}")
    k4.metric("🤖 Dòng tiền ròng", _fmt_vnd(summ["net_cashflow_vnd"]), f"Biên LN tạm: {summ['est_margin_pct']:.1f}%")

    # 1. Thông tin Hợp đồng gốc
    with st.expander("📄 Thông tin Hợp đồng Thi công Gốc & Điều khoản Bảo hành", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            ct.contract_no = st.text_input(
                "Số Hợp đồng:",
                value=ct.contract_no,
                key=f"p7_ct_no_{ver}",
                help="Số hiệu hợp đồng thi công xây dựng ký giữa Chủ đầu tư (Bên A) và Nhà thầu (Bên B).",
            )
        with c2:
            ct.sign_date = st.text_input(
                "Ngày ký (YYYY-MM-DD):",
                value=ct.sign_date,
                key=f"p7_ct_dt_{ver}",
                help="Ngày ký kết hợp đồng xây dựng.",
            )
        with c3:
            ct_idx = CONTRACT_TYPE_OPTIONS.index(ct.contract_type) if ct.contract_type in CONTRACT_TYPE_OPTIONS else 0
            ct.contract_type = st.selectbox(
                "Hình thức Hợp đồng (TT 02/2023):",
                CONTRACT_TYPE_OPTIONS,
                index=ct_idx,
                key=f"p7_ct_type_{ver}",
                help="Hình thức giá hợp đồng thi công theo Nghị định 37/2015 & TT 02/2023/TT-BXD.",
            )
        with c4:
            ct.original_value_vnd = float(
                st.number_input(
                    "Giá trị Hợp đồng gốc (VNĐ):",
                    min_value=0.0,
                    max_value=500_000_000_000.0,
                    value=float(ct.original_value_vnd),
                    step=10_000_000.0,
                    key=f"p7_ct_val_{ver}",
                    help="Tổng giá trị hợp đồng gốc trước phụ lục phát sinh (VNĐ).",
                )
            )

        c5, c6, c7, c8 = st.columns(4)
        with c5:
            ct.duration_days = int(
                st.number_input(
                    "Tiến độ hợp đồng (ngày):",
                    min_value=15,
                    max_value=1000,
                    value=int(ct.duration_days),
                    step=5,
                    key=f"p7_ct_dur_{ver}",
                    help="Tổng thời gian thi công cam kết trong hợp đồng (ngày lịch).",
                )
            )
        with c6:
            ct.advance_pct = float(
                st.number_input(
                    "Tỷ lệ tạm ứng (%):",
                    min_value=0.0,
                    max_value=50.0,
                    value=float(ct.advance_pct),
                    step=5.0,
                    key=f"p7_ct_adv_{ver}",
                    help="Tỷ lệ tạm ứng ngay khi ký hợp đồng (thông thường 10%–20%, không vượt 50% theo NĐ 37/2015).",
                )
            )
        with c7:
            ct.retention_pct = float(
                st.number_input(
                    "Giữ lại bảo hành (%):",
                    min_value=0.0,
                    max_value=10.0,
                    value=float(ct.retention_pct),
                    step=1.0,
                    key=f"p7_ct_ret_{ver}",
                    help="Mức tiền giữ lại bảo hành công trình (thông thường 3%–5% giá trị quyết toán theo NĐ 06/2021 Điều 28).",
                )
            )
        with c8:
            ct.warranty_months = int(
                st.number_input(
                    f"Bảo hành (tháng, ≥{pf['min_warranty_months']}th):",
                    min_value=6,
                    max_value=120,
                    value=max(int(ct.warranty_months), int(pf["min_warranty_months"])),
                    step=6,
                    key=f"p7_ct_war_{ver}",
                    help=f"Điều 28 NĐ 06/2021/NĐ-CP: tối thiểu {pf['min_warranty_months']} tháng cho công trình {pf['building_grade']} (12 tháng Cấp III/IV; 24 tháng Cấp II trở lên).",
                )
            )

        p1, p2 = st.columns(2)
        with p1:
            ct.party_a_name = st.text_input(
                "Bên A — Chủ đầu tư:",
                value=ct.party_a_name or pf["client_name"],
                key=f"p7_ct_pa_{ver}",
                help="Họ tên hoặc đơn vị Chủ đầu tư ký hợp đồng.",
            )
        with p2:
            ct.party_b_name = st.text_input(
                "Bên B — Nhà thầu thi công:",
                value=ct.party_b_name,
                key=f"p7_ct_pb_{ver}",
                help="Tên pháp nhân nhà thầu thi công xây dựng.",
            )
        if not summ["warranty_ok"]:
            st.warning(f"⚠️ Thời hạn bảo hành đang nhập ({ct.warranty_months} tháng) thấp hơn mức tối thiểu {pf['min_warranty_months']} tháng theo Điều 28 NĐ 06/2021/NĐ-CP cho {pf['building_grade']}.")

    # 2. Phụ lục phát sinh tăng / giảm
    with st.expander(f"📝 Phụ lục Phát sinh Tăng / Giảm ({len(sm.addenda)} phụ lục — Đã duyệt: {summ['approved_addenda_vnd']:+,.0f} đ)", expanded=True):
        ac1, ac2, ac3, ac4 = st.columns([1.4, 0.9, 1.0, 0.9])
        with ac1:
            a_desc = st.text_input(
                "Nội dung phát sinh:",
                value="",
                key=f"p7_add_desc_{ver}",
                help="Mô tả hạng mục phát sinh tăng hoặc giảm ngoài hợp đồng gốc.",
            )
        with ac2:
            a_type = st.selectbox(
                "Loại phát sinh:",
                ["Phát sinh tăng", "Phát sinh giảm"],
                key=f"p7_add_type_{ver}",
                help="Chọn tăng (+) hoặc giảm (−) giá trị hợp đồng.",
            )
        with ac3:
            a_amt = float(
                st.number_input(
                    "Giá trị (VNĐ):",
                    min_value=0.0,
                    max_value=100_000_000_000.0,
                    value=0.0,
                    step=1_000_000.0,
                    key=f"p7_add_amt_{ver}",
                    help="Giá trị tuyệt đối của phụ lục phát sinh (VNĐ).",
                )
            )
        with ac4:
            a_stat = st.selectbox(
                "Trạng thái duyệt:",
                ["Đã duyệt", "Đang trình", "Từ chối"],
                key=f"p7_add_stat_{ver}",
                help="Chỉ các phụ lục trạng thái 'Đã duyệt' mới cộng vào Giá trị Hợp đồng sau điều chỉnh.",
            )
        ab1, ab2 = st.columns([1.2, 1.0])
        with ab1:
            if st.button("➕ Thêm Phụ lục phát sinh", type="primary", width="stretch", key=f"p7_btn_add_pl_{ver}"):
                if a_desc.strip() and a_amt > 0:
                    sm.addenda.append(
                        ContractAddendum(
                            addendum_no=f"PL-{len(sm.addenda) + 1:02d}",
                            date=_date.today().strftime("%Y-%m-%d"),
                            description=a_desc.strip(),
                            change_type=a_type,
                            amount_vnd=a_amt,
                            status=a_stat,
                        )
                    )
                    st.rerun()
        with ab2:
            if sm.addenda and st.button("🗑️ Xóa phụ lục cuối", width="stretch", key=f"p7_btn_del_pl_{ver}"):
                sm.addenda.pop()
                st.rerun()

        if sm.addenda:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Số PL": a.addendum_no,
                            "Ngày": a.date,
                            "Nội dung": a.description,
                            "Loại": a.change_type,
                            "Giá trị điều chỉnh (VNĐ)": int(a.signed_amount_vnd),
                            "Trạng thái": a.status,
                        }
                        for a in sm.addenda
                    ]
                ),
                width="stretch",
                hide_index=True,
            )

    # 3. Lịch thanh toán theo đợt gắn mốc nghiệm thu
    with st.expander(f"💳 Tiến độ Thanh toán theo Đợt & Mốc Nghiệm thu ({len(sm.payment_milestones)} đợt)", expanded=True):
        if st.button(
            "🔄 Tự tạo Lịch thanh toán 6 đợt chuẩn theo Giá trị HĐ hiện tại",
            width="stretch",
            key=f"p7_gen_pay_{ver}",
            help="Tự động chia các đợt thanh toán theo tỷ lệ tạm ứng, các mốc nghiệm thu giai đoạn và giữ lại bảo hành.",
        ):
            sm.payment_milestones = generate_default_payment_milestones(
                pf, summ["revised_contract_vnd"], ct.advance_pct, ct.retention_pct
            )
            st.rerun()

        if sm.payment_milestones:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "Đợt": m.stage_no,
                            "Nội dung đợt": m.milestone_name,
                            "Mốc nghiệm thu": m.linked_acceptance,
                            "% HĐ": m.pct_contract,
                            "Phải thu (VNĐ)": int(m.amount_due_vnd),
                            "Đã thu (VNĐ)": int(m.amount_paid_vnd),
                            "Ngày TT": m.paid_date or "—",
                            "Trạng thái": m.status,
                        }
                        for m in sm.payment_milestones
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            pay_lbls = [f"{m.stage_no} — {m.milestone_name}" for m in sm.payment_milestones]
            sel_pay_lbl = st.selectbox(
                "✍️ Chọn Đợt thanh toán để cập nhật số tiền đã thu:",
                pay_lbls,
                key=f"p7_pay_edit_sel_{ver}",
                help="Chọn đợt thanh toán để ghi nhận số tiền Chủ đầu tư đã chuyển và ngày thanh toán thực tế.",
            )
            p_idx = pay_lbls.index(sel_pay_lbl)
            pm = sm.payment_milestones[p_idx]
            pc1, pc2, pc3 = st.columns(3)
            with pc1:
                pm.amount_paid_vnd = float(
                    st.number_input(
                        "Số tiền đã thanh toán (VNĐ):",
                        min_value=0.0,
                        max_value=500_000_000_000.0,
                        value=float(pm.amount_paid_vnd),
                        step=5_000_000.0,
                        key=f"p7_pay_amt_{p_idx}_{ver}",
                        help="Số tiền thực nhận từ Chủ đầu tư cho đợt thanh toán này.",
                    )
                )
            with pc2:
                pm.paid_date = st.text_input(
                    "Ngày nhận tiền (YYYY-MM-DD):",
                    value=pm.paid_date,
                    key=f"p7_pay_dt_{p_idx}_{ver}",
                    help="Ngày thực nhận chuyển khoản/tiền mặt theo chứng từ thanh toán.",
                )
            with pc3:
                p_opts = ["Chưa thanh toán", "Đã đề nghị", "Đã thanh toán"]
                pm.status = st.selectbox(
                    "Trạng thái đợt:",
                    p_opts,
                    index=p_opts.index(pm.status) if pm.status in p_opts else 0,
                    key=f"p7_pay_st_{p_idx}_{ver}",
                    help="Cập nhật tiến độ giải ngân của đợt thanh toán.",
                )
