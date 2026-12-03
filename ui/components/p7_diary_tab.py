"""Tab 1 của Quản Lý & Nghiệm Thu: Nhật ký thi công (Phụ lục IIa NĐ 06/2021), Chấm nhân công & Vật tư nhập trong ngày."""

from __future__ import annotations

from datetime import date as _date
from typing import Any, List

import pandas as pd
import streamlit as st

from core.site_management import (
    LABOR_TEAM_PRESETS,
    MATERIAL_GROUP_OPTIONS,
    UNIT_OPTIONS,
    WEATHER_OPTIONS,
    normalize_rebar_spec_code,
    summarize_site_management,
)
from models.project_model import ProjectInfo
from models.site_management_model import (
    DailyDiaryEntry,
    DailyLaborEntry,
    DailyMaterialEntry,
    SiteManagementData,
)
from ui.ui_helpers import render_zone_header

_LABOR_ROLES = ["Thợ chính", "Thợ phụ", "Tổ trưởng", "Kỹ sư / Chỉ huy", "Lao động phổ thông"]
_DEFAULT_ROLE_WAGES = {
    "Thợ chính": 550_000.0,
    "Thợ phụ": 420_000.0,
    "Tổ trưởng": 650_000.0,
    "Kỹ sư / Chỉ huy": 800_000.0,
    "Lao động phổ thông": 400_000.0,
}


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f} đ"


def _default_material_preset(mt_grp: str, pf: dict) -> tuple[str, str, str, float]:
    """Trả về (tên mặc định, quy cách mặc định, đơn vị mặc định, đơn giá mặc định) theo nhóm vật tư."""
    c_gr = str(pf.get("concrete_grade", "B25") or "B25")
    r_gr = str(pf.get("rebar_grade", "CB400-V") or "CB400-V")
    presets = {
        "Bê tông thương phẩm": (f"Bê tông tươi {c_gr}", c_gr, "m³", 1_450_000.0),
        "Thép xây dựng": (f"Thép cây {r_gr}", "Ø16", "kg", 16_500.0),
        "Xi măng": ("Xi măng PCB40 (50kg/bao)", "PCB40", "bao", 92_000.0),
        "Cát - Đá": ("Cát bê tông / Đá 1×2", "1×2", "m³", 480_000.0),
        "Gạch xây": ("Gạch ống 4 lỗ 8×8×18", "8×8×18", "viên", 1_450.0),
        "Cọc BTCT": ("Cọc BTCT ép 250×250", "250×250", "md", 260_000.0),
        "Ván khuôn - Phụ liệu": ("Ván phủ phim / phụ liệu", "18mm", "m²", 120_000.0),
        "Vật tư M&E": ("Ống cấp thoát nước / dây điện", "M&E", "bộ", 500_000.0),
        "Vật tư hoàn thiện": ("Gạch lát / Sơn / Chống thấm", "HT", "m²", 220_000.0),
    }
    return presets.get(mt_grp, (mt_grp, "", "cái", 100_000.0))


def render_site_diary_tab(info: ProjectInfo, boq_report: Any, ver: int) -> None:
    """Hiển thị & quản lý Nhật ký thi công theo ngày, Chấm nhân công trong ngày & Vật tư nhập trong ngày."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    render_zone_header(
        "📓 Sổ Nhật ký Thi công, Chấm nhân công & Vật tư nhập trong ngày (Phụ lục IIa — NĐ 06/2021/NĐ-CP)",
        "input",
        "Ghi chép diễn biến công trường hàng ngày, chấm công tổ đội, nhập kho vật tư có CO/CQ và tự động đối chiếu lũy kế với BOQ Bước 5.",
    )

    zone_opts: List[str] = ["Phần Móng & Ngầm"]
    if pf.get("has_basement"):
        zone_opts.append("Tầng hầm / Bán hầm")
    zone_opts.extend(pf.get("story_names") or ["Tầng 1", "Tầng 2", "Tầng Mái"])
    zone_opts.extend(["Cầu thang / Thang máy", "Hoàn thiện & M&E", "Toàn công trình"])

    # --- 1. TẠO HOẶC CHỌN NGÀY NHẬT KÝ ---
    c_sel, c_new = st.columns([1.45, 1.0], gap="medium")
    with c_new:
        with st.container(border=True):
            st.markdown("##### ➕ Mở trang Nhật ký ngày mới")
            new_d = st.date_input(
                "Chọn ngày ghi nhật ký:",
                value=_date.today(),
                key=f"p7_new_diary_date_{ver}",
                help="Chọn ngày thi công cần lập trang Nhật ký theo Phụ lục IIa Nghị định 06/2021/NĐ-CP.",
            )
            new_zone = st.selectbox(
                "Khu vực / Tầng thi công chính:",
                zone_opts,
                key=f"p7_new_diary_zone_{ver}",
                help="Chọn tầng hoặc khu vực đang thi công chính trong ngày (tự đồng bộ danh sách tầng công trình).",
            )
            if st.button(
                "📝 Tạo / Mở trang Nhật ký ngày này",
                type="primary",
                width="stretch",
                key=f"p7_btn_add_diary_{ver}",
                help="Tạo mới trang nhật ký cho ngày đã chọn (nếu đã tồn tại sẽ tự chọn mở trang đó).",
            ):
                d_str = new_d.strftime("%Y-%m-%d")
                existing_idx = next((i for i, e in enumerate(sm.diary_entries) if e.date == d_str), None)
                if existing_idx is None:
                    sm.diary_entries.append(
                        DailyDiaryEntry(
                            entry_id=f"NK-{len(sm.diary_entries) + 1:03d}",
                            date=d_str,
                            story_zone=new_zone,
                            progress_pct=summ["latest_progress_pct"],
                        )
                    )
                    sm.diary_entries.sort(key=lambda x: x.date)
                st.session_state[f"p7_selected_diary_date_{ver}"] = d_str
                st.rerun()

    with c_sel:
        if not sm.diary_entries:
            st.info("📌 Chưa có trang nhật ký nào. Hãy chọn ngày ở khung bên phải và nhấn **«Tạo / Mở trang Nhật ký ngày này»** để bắt đầu ghi nhật ký, chấm nhân công & nhập vật tư.")
            return
        dates_sorted = sorted([e.date for e in sm.diary_entries], reverse=True)
        default_d = st.session_state.get(f"p7_selected_diary_date_{ver}")
        if default_d not in dates_sorted:
            default_d = dates_sorted[0]
        sel_col, del_day_col = st.columns([2.2, 0.9], gap="small")
        with sel_col:
            sel_date = st.selectbox(
                f"📅 Chọn trang Nhật ký đang biên tập ({len(dates_sorted)} ngày đã ghi):",
                dates_sorted,
                index=dates_sorted.index(default_d),
                key=f"p7_sel_diary_box_{ver}",
                help="Chọn ngày để xem/cập nhật nhật ký thi công, bảng chấm công nhân công và phiếu nhập vật tư trong ngày.",
            )
            st.session_state[f"p7_selected_diary_date_{ver}"] = sel_date
        cur_entry = next(e for e in sm.diary_entries if e.date == sel_date)
        with del_day_col:
            st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
            if st.button(
                "🗑️ Xóa ngày này",
                width="stretch",
                key=f"p7_btn_del_day_{cur_entry.date}_{ver}",
                help="Xóa trang nhật ký ngày đang chọn (dùng khi lỡ tạo nhầm ngày).",
            ):
                sm.diary_entries = [e for e in sm.diary_entries if e.date != sel_date]
                st.session_state.pop(f"p7_selected_diary_date_{ver}", None)
                st.rerun()

        day_man_days = sum(lb.man_days for lb in cur_entry.labor_entries)
        day_labor_vnd = sum(lb.total_cost_vnd for lb in cur_entry.labor_entries)
        day_mat_vnd = sum(mt.total_cost_vnd for mt in cur_entry.material_entries if "từ chối" not in mt.qc_status.lower())
        k1, k2, k3 = st.columns(3)
        k1.metric("🤖 Công trong ngày", f"{day_man_days:.1f} công", f"{len(cur_entry.labor_entries)} tổ đội")
        k2.metric("🤖 Chi nhân công ngày", _fmt_vnd(day_labor_vnd), f"Lũy kế: {_fmt_vnd(summ['total_labor_cost_vnd'])}")
        k3.metric("🤖 Vật tư nhập ngày", _fmt_vnd(day_mat_vnd), f"Lũy kế: {_fmt_vnd(summ['total_material_cost_vnd'])}")

    # --- 2. THÔNG TIN NHẬT KÝ HIỆN TRƯỜNG NGÀY ĐANG CHỌN ---
    with st.expander(f"📋 Nội dung Nhật ký Thi công ngày {cur_entry.date} (Phụ lục IIa NĐ 06/2021/NĐ-CP)", expanded=True):
        r1c1, r1c2, r1c3, r1c4 = st.columns(4)
        with r1c1:
            w_am_idx = WEATHER_OPTIONS.index(cur_entry.weather_am) if cur_entry.weather_am in WEATHER_OPTIONS else 0
            cur_entry.weather_am = st.selectbox(
                "Thời tiết buổi sáng:",
                WEATHER_OPTIONS,
                index=w_am_idx,
                key=f"p7_wam_{cur_entry.date}_{ver}",
                help="Ghi nhận điều kiện thời tiết buổi sáng theo yêu cầu Sổ nhật ký thi công (Phụ lục IIa NĐ 06/2021).",
            )
        with r1c2:
            w_pm_idx = WEATHER_OPTIONS.index(cur_entry.weather_pm) if cur_entry.weather_pm in WEATHER_OPTIONS else 0
            cur_entry.weather_pm = st.selectbox(
                "Thời tiết buổi chiều:",
                WEATHER_OPTIONS,
                index=w_pm_idx,
                key=f"p7_wpm_{cur_entry.date}_{ver}",
                help="Ghi nhận điều kiện thời tiết buổi chiều để làm căn cứ gia hạn tiến độ nếu có mưa lớn.",
            )
        with r1c3:
            cur_entry.rain_stop_hours = float(
                st.number_input(
                    "Giờ ngừng do mưa/sự cố (giờ):",
                    min_value=0.0,
                    max_value=24.0,
                    value=float(cur_entry.rain_stop_hours),
                    step=0.5,
                    key=f"p7_rain_{cur_entry.date}_{ver}",
                    help="Số giờ tạm ngừng thi công ngoài trời do thời tiết bất lợi hoặc lý do khách quan.",
                )
            )
        with r1c4:
            cur_entry.progress_pct = float(
                st.number_input(
                    "Tiến độ lũy kế (%):",
                    min_value=0.0,
                    max_value=100.0,
                    value=float(cur_entry.progress_pct),
                    step=1.0,
                    key=f"p7_prog_{cur_entry.date}_{ver}",
                    help="Tỷ lệ % khối lượng hoàn thành lũy kế của toàn công trình tính đến cuối ngày.",
                )
            )

        r2c1, r2c2 = st.columns([1.0, 2.0])
        with r2c1:
            z_idx = zone_opts.index(cur_entry.story_zone) if cur_entry.story_zone in zone_opts else 0
            cur_entry.story_zone = st.selectbox(
                "Hạng mục / Tầng thi công:",
                zone_opts,
                index=z_idx,
                key=f"p7_zone_{cur_entry.date}_{ver}",
                help="Vị trí thi công chính được ghi nhận trong trang nhật ký này.",
            )
            cur_entry.temp_c = st.text_input(
                "Nhiệt độ môi trường (°C):",
                value=cur_entry.temp_c,
                key=f"p7_temp_{cur_entry.date}_{ver}",
                help="Khoảng nhiệt độ ngày (quan trọng khi đổ và bảo dưỡng bê tông theo TCVN 4453:1995).",
            )
        with r2c2:
            cur_entry.work_summary = st.text_area(
                "Diễn biến & Công việc thi công chính trong ngày:",
                value=cur_entry.work_summary,
                height=105,
                key=f"p7_work_{cur_entry.date}_{ver}",
                help="Mô tả cụ thể các đầu việc thi công trong ngày, vị trí trục/tầng, khối lượng thực hiện.",
            )

        r3c1, r3c2 = st.columns(2)
        with r3c1:
            cur_entry.equipment_used = st.text_input(
                "Máy móc, thiết bị thi công huy động:",
                value=cur_entry.equipment_used,
                key=f"p7_eqp_{cur_entry.date}_{ver}",
                help="Liệt kê thiết bị hiện trường (máy trộn, đầm dùi, tời, bơm bê tông, máy cắt uốn sắt...).",
            )
            cur_entry.safety_hse_note = st.text_input(
                "An toàn lao động & Vệ sinh môi trường (HSE):",
                value=cur_entry.safety_hse_note,
                key=f"p7_hse_{cur_entry.date}_{ver}",
                help="Ghi nhận công tác trang bị bảo hộ, giàn giáo, lưới bao che, điện thi công (NĐ 06/2021).",
            )
            cur_entry.quality_issue_note = st.text_input(
                "Tình hình chất lượng / Xử lý kỹ thuật:",
                value=cur_entry.quality_issue_note,
                key=f"p7_qc_{cur_entry.date}_{ver}",
                help="Ghi nhận kiểm tra cốt thép, cốp pha, độ sụt bê tông, sai lệch kỹ thuật & biện pháp khắc phục.",
            )
        with r3c2:
            cur_entry.supervisor_comment = st.text_area(
                "Ý kiến chỉ đạo của Tư vấn giám sát (TVGS):",
                value=cur_entry.supervisor_comment,
                height=78,
                key=f"p7_sup_{cur_entry.date}_{ver}",
                help="Ghi lại ý kiến kiểm tra, yêu cầu chỉnh sửa hoặc xác nhận chuyển bước của TVGS.",
            )
            cur_entry.client_comment = st.text_area(
                "Ý kiến / Xác nhận của Chủ đầu tư:",
                value=cur_entry.client_comment,
                height=78,
                key=f"p7_cli_cmt_{cur_entry.date}_{ver}",
                help="Ghi lại yêu cầu thay đổi hoặc xác nhận hiện trường của Chủ đầu tư (in trực tiếp vào Sổ Nhật ký Word).",
            )

    # --- 3. BẢNG CHẤM NHÂN CÔNG TRONG NGÀY ---
    with st.expander(f"👷 Chấm nhân công ngày {cur_entry.date} ({len(cur_entry.labor_entries)} tổ đội — {day_man_days:.1f} công)", expanded=True):
        lc1, lc2, lc3, lc4, lc5 = st.columns([1.4, 1.0, 0.7, 0.8, 1.0])
        with lc1:
            lb_team = st.selectbox(
                "Tổ đội thi công:",
                LABOR_TEAM_PRESETS,
                key=f"p7_lb_team_{cur_entry.date}_{ver}",
                help="Chọn tổ đội nhân công làm việc tại công trường trong ngày.",
            )
        with lc2:
            lb_role = st.selectbox(
                "Bậc thợ / Vai trò:",
                _LABOR_ROLES,
                key=f"p7_lb_role_{cur_entry.date}_{ver}",
                help="Phân loại bậc thợ phục vụ chấm công và tự gợi ý đơn giá công nhật tương ứng.",
            )
        role_idx = _LABOR_ROLES.index(lb_role)
        with lc3:
            lb_cnt = int(
                st.number_input(
                    "Số người:",
                    min_value=1,
                    max_value=200,
                    value=4,
                    step=1,
                    key=f"p7_lb_cnt_{cur_entry.date}_{ver}",
                    help="Số lượng nhân công thực tế có mặt của tổ đội trong ngày.",
                )
            )
        with lc4:
            lb_fac = float(
                st.number_input(
                    "Hệ số công:",
                    min_value=0.25,
                    max_value=2.0,
                    value=1.0,
                    step=0.25,
                    key=f"p7_lb_fac_{cur_entry.date}_{ver}",
                    help="0.5 = làm nửa ngày; 1.0 = đủ 1 ngày công chuẩn (8h); 1.25–1.5 = có tăng ca đổ bê tông.",
                )
            )
        with lc5:
            lb_wage = float(
                st.number_input(
                    "Đơn giá công (VNĐ):",
                    min_value=0.0,
                    max_value=5_000_000.0,
                    value=_DEFAULT_ROLE_WAGES.get(lb_role, 500_000.0),
                    step=20_000.0,
                    key=f"p7_lb_wage_{cur_entry.date}_{role_idx}_{ver}",
                    help="Đơn giá ngày công nhật (VNĐ/công) tự gợi ý theo bậc thợ để tính chi phí nhân công ngày & lũy kế.",
                )
            )
        lb_note = st.text_input(
            "Vị trí làm việc / Ghi chú chấm công:",
            value=cur_entry.story_zone,
            key=f"p7_lb_note_{cur_entry.date}_{ver}",
            help="Ghi chú công việc tổ đội thực hiện hoặc tên công nhân vắng/tăng ca.",
        )
        if st.button(
            "➕ Ghi dòng chấm công",
            type="primary",
            width="stretch",
            key=f"p7_btn_add_lb_{cur_entry.date}_{ver}",
            help="Lưu dòng chấm công tổ đội vừa nhập vào trang nhật ký ngày đang chọn.",
        ):
            cur_entry.labor_entries.append(
                DailyLaborEntry(
                    team_name=lb_team,
                    worker_role=lb_role,
                    headcount=lb_cnt,
                    day_factor=lb_fac,
                    unit_wage_vnd=lb_wage,
                    work_zone=cur_entry.story_zone,
                    note=lb_note,
                )
            )
            st.rerun()

        if cur_entry.labor_entries:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "TT": idx + 1,
                            "Tổ đội": x.team_name,
                            "Bậc thợ": x.worker_role,
                            "Số người": x.headcount,
                            "Hệ số": x.day_factor,
                            "Tổng công": x.man_days,
                            "Đơn giá (VNĐ)": int(x.unit_wage_vnd),
                            "Thành tiền (VNĐ)": int(x.total_cost_vnd),
                            "Ghi chú": x.note,
                        }
                        for idx, x in enumerate(cur_entry.labor_entries)
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            dl1, dl2 = st.columns([2.2, 0.9], gap="small")
            lb_labels = [f"#{i + 1} — {x.team_name} ({x.worker_role}, {x.man_days:.1f} công)" for i, x in enumerate(cur_entry.labor_entries)]
            with dl1:
                sel_lb_del = st.selectbox(
                    "Chọn dòng chấm công cần xóa:",
                    lb_labels,
                    index=len(lb_labels) - 1,
                    key=f"p7_sel_del_lb_{cur_entry.date}_{ver}",
                    help="Chọn chính xác dòng chấm công muốn xóa khỏi ngày nhật ký này.",
                )
            with dl2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🗑️ Xóa dòng đã chọn",
                    width="stretch",
                    key=f"p7_btn_del_lb_{cur_entry.date}_{ver}",
                    help="Xóa đúng dòng chấm công đang chọn ở ô bên trái.",
                ):
                    cur_entry.labor_entries.pop(lb_labels.index(sel_lb_del))
                    st.rerun()

    # --- 4. BẢNG VẬT TƯ NHẬP TRONG NGÀY ---
    with st.expander(f"🚚 Vật tư nhập công trường ngày {cur_entry.date} ({len(cur_entry.material_entries)} phiếu — {_fmt_vnd(day_mat_vnd)})", expanded=True):
        mc1, mc2, mc3, mc4 = st.columns([1.2, 1.4, 0.8, 0.8])
        with mc1:
            mt_grp = st.selectbox(
                "Nhóm vật tư:",
                MATERIAL_GROUP_OPTIONS,
                key=f"p7_mt_grp_{cur_entry.date}_{ver}",
                help="Chọn nhóm vật tư nhập (Bê tông thương phẩm, Cọc BTCT và Thép xây dựng tự động đối chiếu với BOQ Bước 5).",
            )
        grp_idx = MATERIAL_GROUP_OPTIONS.index(mt_grp)
        def_name, def_spec, def_unit, def_price = _default_material_preset(mt_grp, pf)
        with mc2:
            mt_name = st.text_input(
                "Tên vật tư / Quy cách:",
                value=def_name,
                key=f"p7_mt_name_{cur_entry.date}_{grp_idx}_{ver}",
                help="Tên chi tiết, mác vật tư hoặc thương hiệu nhập về công trường.",
            )
        with mc3:
            mt_spec = st.text_input(
                "Mã / Đường kính:",
                value=def_spec,
                key=f"p7_mt_spec_{cur_entry.date}_{grp_idx}_{ver}",
                help="Với cốt thép có thể ghi Ø16, D16, phi16 hoặc 16 — hệ thống tự chuẩn hóa thành Ø16 để đối chiếu BOQ.",
            )
        with mc4:
            mt_unit = st.selectbox(
                "Đơn vị tính:",
                UNIT_OPTIONS,
                index=UNIT_OPTIONS.index(def_unit) if def_unit in UNIT_OPTIONS else 0,
                key=f"p7_mt_unit_{cur_entry.date}_{grp_idx}_{ver}",
                help="Đơn vị đo lường theo phiếu giao hàng của nhà cung cấp.",
            )

        mc5, mc6, mc7, mc8 = st.columns([0.9, 1.1, 1.1, 0.9])
        with mc5:
            mt_qty = float(
                st.number_input(
                    "Số lượng nhập:",
                    min_value=0.0,
                    max_value=1_000_000.0,
                    value=10.0,
                    step=1.0,
                    key=f"p7_mt_qty_{cur_entry.date}_{grp_idx}_{ver}",
                    help="Khối lượng vật tư thực nhận tại công trường trong ngày.",
                )
            )
        with mc6:
            mt_price = float(
                st.number_input(
                    "Đơn giá (VNĐ):",
                    min_value=0.0,
                    max_value=500_000_000.0,
                    value=def_price,
                    step=1_000.0,
                    key=f"p7_mt_price_{cur_entry.date}_{grp_idx}_{ver}",
                    help="Đơn giá nhập thực tế (VNĐ/đơn vị) tự gợi ý theo nhóm vật tư để quản lý chi phí công trường.",
                )
            )
        with mc7:
            mt_sup = st.text_input(
                "Nhà cung cấp / Trạm trộn:",
                value="",
                key=f"p7_mt_sup_{cur_entry.date}_{ver}",
                help="Tên nhà cung cấp vật tư, đại lý thép hoặc trạm trộn bê tông thương phẩm.",
            )
        with mc8:
            mt_doc_no = st.text_input(
                "Số phiếu giao / Hóa đơn:",
                value="",
                key=f"p7_mt_docno_{cur_entry.date}_{ver}",
                help="Số phiếu giao hàng / phiếu xuất trạm để truy xuất khi thanh quyết toán & nghiệm thu đầu vào.",
            )

        mc9, mc10, mc11 = st.columns([0.8, 1.0, 1.8])
        with mc9:
            mt_cocq = st.checkbox(
                "Đủ CO/CQ",
                value=True,
                key=f"p7_mt_cocq_{cur_entry.date}_{ver}",
                help="Đánh dấu nếu lô hàng có đủ chứng chỉ xuất xứ (CO), chứng chỉ chất lượng (CQ) hoặc phiếu xuất xưởng.",
            )
        with mc10:
            mt_qc = st.selectbox(
                "Kiểm tra QC đầu vào:",
                ["Đạt", "Chờ thí nghiệm", "Từ chối trả về"],
                key=f"p7_mt_qc_{cur_entry.date}_{ver}",
                help="Trạng thái kiểm tra đầu vào tại công trường (lô 'Từ chối trả về' sẽ không cộng vào chi phí & lũy kế BOQ).",
            )
        with mc11:
            mt_note = st.text_input(
                "Ghi chú lô vật tư (độ sụt / vị trí tập kết):",
                value="",
                key=f"p7_mt_note_{cur_entry.date}_{ver}",
                help="Ví dụ: Độ sụt 12cm, xe trộn số 3, đổ dầm sàn Tầng 2.",
            )

        if st.button(
            "➕ Ghi phiếu nhập vật tư",
            type="primary",
            width="stretch",
            key=f"p7_btn_add_mt_{cur_entry.date}_{ver}",
            help="Lưu phiếu nhập vật tư vào sổ nhật ký ngày đang chọn và tự động cộng lũy kế đối chiếu BOQ.",
        ):
            norm_spec = normalize_rebar_spec_code(mt_spec, mt_name) if "thép" in mt_grp.lower() else mt_spec.strip()
            cur_entry.material_entries.append(
                DailyMaterialEntry(
                    material_group=mt_grp,
                    material_name=mt_name or mt_grp,
                    spec_code=norm_spec,
                    unit=mt_unit,
                    quantity=mt_qty,
                    unit_price_vnd=mt_price,
                    supplier=mt_sup,
                    delivery_note_no=mt_doc_no,
                    has_co_cq=mt_cocq,
                    qc_status=mt_qc,
                    note=mt_note,
                )
            )
            st.rerun()

        if cur_entry.material_entries:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "TT": idx + 1,
                            "Nhóm vật tư": x.material_group,
                            "Tên vật tư": x.material_name,
                            "Quy cách": x.spec_code,
                            "ĐVT": x.unit,
                            "Số lượng": x.quantity,
                            "Đơn giá (VNĐ)": int(x.unit_price_vnd),
                            "Thành tiền (VNĐ)": int(x.total_cost_vnd),
                            "NCC / Số phiếu": f"{x.supplier} / {x.delivery_note_no}".strip(" /"),
                            "CO/CQ": "✅ Có" if x.has_co_cq else "⚠️ Thiếu",
                            "QC": x.qc_status,
                        }
                        for idx, x in enumerate(cur_entry.material_entries)
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            dm1, dm2 = st.columns([2.2, 0.9], gap="small")
            mt_labels = [f"#{i + 1} — {x.material_name} ({x.quantity:g} {x.unit}, {_fmt_vnd(x.total_cost_vnd)})" for i, x in enumerate(cur_entry.material_entries)]
            with dm1:
                sel_mt_del = st.selectbox(
                    "Chọn phiếu vật tư cần xóa:",
                    mt_labels,
                    index=len(mt_labels) - 1,
                    key=f"p7_sel_del_mt_{cur_entry.date}_{ver}",
                    help="Chọn chính xác phiếu vật tư muốn xóa khỏi ngày nhật ký này.",
                )
            with dm2:
                st.markdown("<div style='height:1.7rem'></div>", unsafe_allow_html=True)
                if st.button(
                    "🗑️ Xóa phiếu đã chọn",
                    width="stretch",
                    key=f"p7_btn_del_mt_{cur_entry.date}_{ver}",
                    help="Xóa đúng phiếu vật tư đang chọn ở ô bên trái.",
                ):
                    cur_entry.material_entries.pop(mt_labels.index(sel_mt_del))
                    st.rerun()

    # --- 5. TỔNG HỢP LŨY KẾ NHÂN CÔNG & ĐỐI CHIẾU VẬT TƯ VS BOQ BƯỚC 5 ---
    with st.expander("📊 Tổng hợp Lũy kế Nhân công theo Tổ đội & Đối chiếu Vật tư thực nhập vs BOQ", expanded=bool(summ["boq_compare_rows"])):
        t1, t2 = st.columns([1.0, 1.35], gap="medium")
        with t1:
            st.markdown("##### 👷 Lũy kế Nhân công theo tổ đội")
            if summ["labor_by_team"]:
                st.dataframe(pd.DataFrame(summ["labor_by_team"]), width="stretch", hide_index=True)
            else:
                st.caption("Chưa có dữ liệu chấm công lũy kế.")
        with t2:
            st.markdown("##### 📦 Đối chiếu Vật tư thực nhập lũy kế vs Dự toán / BOQ")
            if summ["boq_compare_rows"]:
                st.dataframe(pd.DataFrame(summ["boq_compare_rows"]), width="stretch", hide_index=True)
            else:
                st.caption("Nhập dữ liệu bê tông / thép / cọc hoặc chạy Bước 5 BOQ để bật đối chiếu kiểm soát hao hụt tự động.")
