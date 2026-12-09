"""Trang phân hệ Thiết kế MEP (Điện & Cấp thoát nước) quy trình 6 bước chuẩn QCVN/TCVN.

Đợt 82:
- Cổng Xác nhận Nạp Mô hình từ Sơ bộ toàn nhà (Smart Sync tự động đọc lưới trục, tầng, công năng ô sàn & tường).
- Thiết kế lại Bước 1 MEP tách riêng theo từng tầng + Bảng Click chọn Catalog Thiết bị Điện–Nước cho từng phòng.
- Bật phóng to/thu nhỏ bằng con lăn chuột & kéo di chuyển (scrollZoom + dragmode='pan') cho toàn bộ bản vẽ.
"""

from __future__ import annotations

import copy
from typing import Dict, List

import pandas as pd
import streamlit as st

from core.mep import (
    MEPProjectInput,
    build_mep_input_from_project,
    build_mep_input_standalone,
    compute_structure_mep_sync_sig,
    run_full_mep_design,
    smart_sync_mep_input_from_project,
    summarize_mep_kpi,
)
from core.mep.mep_equipment_catalog import (
    MEP_ELECTRICAL_CATALOG,
    MEP_PLUMBING_FIXTURE_LABELS,
    default_electrical_devices_for_room,
    sync_room_flags_from_electrical_devices,
)
from core.mep.mep_models import MEPRoomSpec
from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.project_profile import MEP_DOMAIN_INDUSTRIAL, MEP_DOMAIN_TOWNHOUSE, MEP_WORKFLOW_MODULES
from models.project_model import ProjectInfo
from ui.components.mep_3d_viewer import plot_mep_3d_overlay, render_mep_3d_webgl_viewer
from ui.components.mep_diagrams_elec import (
    plot_electrical_riser_and_grounding,
    plot_electrical_sld,
    plot_lighting_floor_plan,
    plot_power_sockets_floor_plan,
)
from ui.components.mep_diagrams_plumb import (
    plot_drainage_floor_plan,
    plot_plumbing_riser_diagram,
    plot_septic_tank_detail,
    plot_water_supply_floor_plan,
)
from ui.components.mep_special_wiring_diagrams import (
    plot_roof_tank_pump_3d,
    plot_roof_tank_pump_solar_2d,
    plot_room_zoning_floor_plan,
    plot_stair_switch_wiring_2d,
    plot_stair_switch_wiring_3d,
    plot_wet_zone_rcbo_wiring_2d,
)
from ui.components.mep_standards_guides import (
    ROOM_TYPE_FROM_LABEL,
    ROOM_TYPE_LABELS,
    build_electrical_equipment_schedule_df,
    render_mep_drainage_guide,
    render_mep_electrical_guide,
    render_mep_step1_guide,
    render_mep_water_guide,
)
from ui.components.sidebar import request_scroll_to_top
from ui.ui_helpers import render_zone_header

_MEP_SHORT_STEPS = [
    "1. Công năng & Thiết bị",
    "2. Thiết kế Điện",
    "3. Cấp nước & Bơm",
    "4. Thoát nước & Bể",
    "5. Đấu nối & 3D Tổng",
    "6. BOQ & Hồ sơ",
]

_MEP_PLOTLY_CFG = {
    "scrollZoom": True,
    "doubleClick": "reset",
    "displayModeBar": True,
    "displaylogo": False,
}

_AC_BTU_OPTS = [0, 9000, 12000, 18000, 24000]


def _story_selector(mep_in: MEPProjectInput, key: str, label: str = "Chọn tầng xem mặt bằng 2D:") -> int:
    story_opts = sorted({r.story_index for r in mep_in.rooms}) or [0]
    story_lbls = {
        s: next((r.story_name for r in mep_in.rooms if r.story_index == s), f"Tầng {s + 1}")
        for s in story_opts
    }
    return int(
        st.selectbox(
            label,
            story_opts,
            index=0,
            format_func=lambda s: story_lbls[s],
            key=key,
            help="Chọn tầng cần xem bản vẽ mặt bằng 2D (cuộn chuột để phóng to/thu nhỏ, kéo chuột để di chuyển).",
        )
    )


def _get_or_init_mep_input(info: ProjectInfo, ver: int) -> MEPProjectInput:
    key = f"_mep_input_{ver}"
    cur = st.session_state.get(key)
    if isinstance(cur, MEPProjectInput):
        return cur
    mep_in = build_mep_input_from_project(info)
    st.session_state[key] = mep_in
    return mep_in


def _get_or_run_mep_result(mep_in: MEPProjectInput, ver: int) -> MEPFullDesignResult:
    res_key = f"_mep_result_{ver}"
    sig_key = f"_mep_result_sig_{ver}"
    cur_sig = repr(mep_in.to_dict())
    cached = st.session_state.get(res_key)
    if isinstance(cached, MEPFullDesignResult) and st.session_state.get(sig_key) == cur_sig:
        return cached
    full_res = run_full_mep_design(mep_in)
    st.session_state[res_key] = full_res
    st.session_state[sig_key] = cur_sig
    return full_res


def _set_mep_step(ver: int, idx: int) -> None:
    if 0 <= idx < len(MEP_WORKFLOW_MODULES):
        st.session_state[f"mep_active_mod_{ver}"] = MEP_WORKFLOW_MODULES[idx]
        request_scroll_to_top()


def _render_structure_sync_gate(info: ProjectInfo, mep_in: MEPProjectInput, ver: int) -> None:
    """Cổng Xác nhận Nạp Mô hình từ Sơ bộ toàn nhà (Phân hệ Nhà Phố) — có Smart Sync giữ thiết bị đã chọn."""
    cur_sig = compute_structure_mep_sync_sig(info)
    confirmed_sig = str(st.session_state.get(f"_mep_struct_confirmed_sig_{ver}", "") or "")
    n_walls_struct = sum(
        sum(1 for w in (getattr(s, "walls", None) or []) if int(getattr(w, "thickness_mm", 0) or 0) > 0)
        + len(getattr(s, "slab_partition_walls", None) or [])
        for s in (getattr(info, "stories", None) or [])
    )
    n_bays_struct = len(info.grid.x_spans_m) * len(info.grid.y_spans_m) * max(1, len(info.stories))

    with st.container(border=True):
        g1, g2 = st.columns([2.1, 1.15], gap="medium")
        with g1:
            if not confirmed_sig:
                st.warning(
                    f"🔗 **Cổng Xác nhận Nạp Mô hình từ Sơ bộ toàn nhà (Bước 1 Kết cấu):**\n\n"
                    f"Mô hình Kết cấu hiện có **{info.grid.total_width_m:.1f}×{info.grid.total_length_m:.1f} m** • "
                    f"**{len(info.stories)} tầng** • **{n_bays_struct} ô sàn** (đã gắn công năng) • **{n_walls_struct} đoạn tường**.\n"
                    "Nhấn nút bên phải để xác nhận nạp mô hình tầng, công năng phòng và tường thật sang MEP."
                )
            elif confirmed_sig != cur_sig:
                st.warning(
                    "🔄 **Mô hình Kết cấu (Sàn / Công năng / Tường) vừa thay đổi!** "
                    "Nhấn **Cập nhật thông minh (Smart Sync)** để đồng bộ hình học mới mà vẫn giữ nguyên danh sách thiết bị điện–nước bạn đã chọn ở các phòng không đổi."
                )
            else:
                st.success(
                    f"✅ **Đã đồng bộ khớp 100% với Sơ bộ toàn nhà (SSOT):** "
                    f"{mep_in.width_m:.1f}×{mep_in.length_m:.1f} m • {mep_in.num_stories} tầng • "
                    f"{len(mep_in.rooms)} phòng • {len(mep_in.wall_segments)} đoạn tường thật."
                )
        with g2:
            st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)
            btn_lbl = (
                "✅ Xác nhận nạp mô hình từ Sơ bộ toàn nhà"
                if not confirmed_sig
                else ("🔄 Cập nhật Smart Sync từ Kết cấu" if confirmed_sig != cur_sig else "🔄 Nạp lại từ Sơ bộ toàn nhà")
            )
            if st.button(
                btn_lbl,
                type="primary",
                width="stretch",
                key=f"mep_inherit_struct_{ver}",
                help="Đọc lưới trục X–Y, chiều cao tầng, công năng từng ô sàn (bay_functions), tường bao/tường ngăn, cầu thang, hầm và thang máy từ Hồ sơ Kết cấu mà không làm đổi chữ ký FEM.",
            ):
                synced = smart_sync_mep_input_from_project(info, mep_in if confirmed_sig else None)
                st.session_state[f"_mep_input_{ver}"] = synced
                st.session_state[f"_mep_struct_confirmed_sig_{ver}"] = cur_sig
                st.session_state[f"_mep_room_rev_{ver}"] = int(st.session_state.get(f"_mep_room_rev_{ver}", 0)) + 1
                st.session_state.pop(f"_mep_result_sig_{ver}", None)
                st.rerun()


def _render_step1_setup(info: ProjectInfo, mep_in: MEPProjectInput, full_res: MEPFullDesignResult, ver: int) -> MEPProjectInput:
    mep_dom = str(st.session_state.get("mep_domain", MEP_DOMAIN_TOWNHOUSE))
    render_zone_header(
        "Bước 1 — Nạp Mô hình, Chọn Công năng & Danh sách Thiết bị theo từng Tầng",
        "input",
        "Chọn từng tầng riêng biệt để cấu hình phòng, click chọn thiết bị điện–nước từng phòng và kiểm tra mặt bằng 2D có Zoom/Pan chuột.",
    )
    if mep_dom == MEP_DOMAIN_INDUSTRIAL:
        st.info("🏭 **Chế độ MEP Nhà Công Nghiệp / Nhà Xưởng:** Dùng chung thông số quy mô dự án, sẵn sàng cấu hình nguồn 3 pha 380V, chiếu sáng và cấp thoát nước.")
    else:
        _render_structure_sync_gate(info, mep_in, ver)

    render_mep_step1_guide(mep_in)

    with st.expander("⚙️ Thông số Nguồn điện, Đất tiếp địa, Bơm/NLMT & Quy mô tổng thể", expanded=False):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        with c1:
            w_m = float(st.number_input("Bề rộng mặt tiền B (m)", 3.0, 40.0, float(mep_in.width_m), 0.5, key=f"mep_w_{ver}", help="Chiều rộng công trình (m)."))
        with c2:
            l_m = float(st.number_input("Chiều sâu nhà L (m)", 6.0, 80.0, float(mep_in.length_m), 0.5, key=f"mep_l_{ver}", help="Chiều dài sâu công trình (m)."))
        with c3:
            n_st = int(st.number_input("Số tầng nổi (1–7)", 1, 7, int(mep_in.num_stories), 1, key=f"mep_nst_{ver}", help="Số tầng nổi thiết kế MEP."))
        with c4:
            occ = int(st.number_input("Số người sử dụng", 2, 50, int(mep_in.occupants), 1, key=f"mep_occ_{ver}", help="Căn cứ tính nhu cầu dùng nước ngày, bồn mái, NLMT & bể tự hoại 3 ngăn."))

        r2c1, r2c2, r2c3, r2c4 = st.columns(4, gap="medium")
        with r2c1:
            v_opts = ["auto", "1P", "3P"]
            v_lbl = {"auto": "Tự động (1P ≤12kW / 3P)", "1P": "Cố định 1 pha 220V", "3P": "Cố định 3 pha 380V"}
            v_mode = st.selectbox("Chế độ nguồn điện", v_opts, index=v_opts.index(mep_in.voltage_mode) if mep_in.voltage_mode in v_opts else 0, format_func=lambda k: v_lbl[k], key=f"mep_vmode_{ver}", help="Tự động chuyển sang 3 pha 380V và cân pha L1–L3 khi phụ tải > 12 kW hoặc có thang máy.")
        with r2c2:
            rho_soil = float(st.number_input("Điện trở suất đất ρ (Ω·m)", 20.0, 500.0, float(mep_in.soil_resistivity_ohm_m), 10.0, key=f"mep_rho_{ver}", help="Đất sét ẩm ~40–80 Ω·m; pha cát ~100–150 Ω·m; cát sỏi khô ~200–350 Ω·m."))
        with r2c3:
            has_bm = st.checkbox("Có Tầng hầm / Bán hầm", value=bool(mep_in.has_basement), key=f"mep_bm_{ver}", help="Bổ sung chiếu sáng/ổ cắm hầm IP65 và tủ DB-Hầm.")
            has_ev = st.checkbox("Có Thang máy gia đình", value=bool(mep_in.has_elevator), key=f"mep_ev_{ver}", help="Bổ sung lộ nguồn riêng 5.5 kW tại MSB và chuyển nguồn 3 pha.")
        with r2c4:
            has_solar = st.checkbox("Dùng Máy nước nóng NLMT", value=bool(mep_in.has_solar_water_heater), key=f"mep_solar_{ver}", help="Thiết kế đồng bộ trục đứng nước nóng PPR PN20 từ máy NLMT mái.")
            has_boost = st.checkbox("Lắp Bơm tăng áp mái", value=bool(mep_in.has_booster_pump), key=f"mep_boost_{ver}", help="Đảm bảo áp lực tự do tầng áp mái ≥ 7.0 m cột nước.")

        if st.button("✅ Áp dụng thông số tổng thể (Chế độ nhập độc lập)", type="primary", key=f"mep_apply_cfg_{ver}", help="Tạo lại mô hình MEP theo kích thước nhập tay ở trên và chạy lại toàn bộ 14 cổng QA/QC."):
            updated = build_mep_input_standalone(
                project_name=str(info.project_name or mep_in.project_name),
                width_m=w_m,
                length_m=l_m,
                num_stories=n_st,
                has_basement=has_bm,
                has_elevator=has_ev,
                occupants=occ,
                voltage_mode=v_mode,
                soil_resistivity_ohm_m=rho_soil,
                has_solar_water_heater=has_solar,
            )
            updated.has_booster_pump = has_boost
            st.session_state[f"_mep_input_{ver}"] = updated
            st.session_state[f"_mep_room_rev_{ver}"] = int(st.session_state.get(f"_mep_room_rev_{ver}", 0)) + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()

    # ==========================================================================
    # THANH CHỌN TẦNG RIÊNG BIỆT (CHỌN TẦNG NÀO CHỈ HIỆN PHÒNG & THIẾT BỊ TẦNG ĐÓ)
    # ==========================================================================
    story_opts = sorted({r.story_index for r in mep_in.rooms}) or [0]
    story_lbls = {
        s: next((r.story_name for r in mep_in.rooms if r.story_index == s), f"Tầng {s + 1}")
        for s in story_opts
    }
    fl_state_key = f"mep_s1_active_floor_{ver}"
    if fl_state_key not in st.session_state or int(st.session_state[fl_state_key]) not in story_opts:
        st.session_state[fl_state_key] = story_opts[0]

    st.markdown("### 🏢 Chọn Tầng làm việc (chỉ hiển thị phòng & thiết bị của tầng đang chọn)")
    fl_cols = st.columns(len(story_opts), gap="small")
    for col_f, s_i in zip(fl_cols, story_opts):
        n_rm_f = sum(1 for r in mep_in.rooms if r.story_index == s_i)
        is_sel = int(st.session_state[fl_state_key]) == s_i
        with col_f:
            if st.button(
                f"{'🔵 ' if is_sel else ''}{story_lbls[s_i]} ({n_rm_f})",
                type="primary" if is_sel else "secondary",
                width="stretch",
                key=f"mep_fl_tab_{ver}_{s_i}",
                help=f"Chuyển sang quản lý công năng phòng & thiết bị điện–nước của {story_lbls[s_i]}.",
            ):
                st.session_state[fl_state_key] = s_i
                st.rerun()

    active_fl = int(st.session_state[fl_state_key])
    active_fl_name = story_lbls[active_fl]
    fl_rooms = [r for r in mep_in.rooms if r.story_index == active_fl]
    room_rev = int(st.session_state.get(f"_mep_room_rev_{ver}", 0))

    # Thanh thao tác nhanh cho tầng đang chọn (Chép từ tầng khác / Thêm phòng / Xóa phòng)
    q1, q2, q3 = st.columns([1.3, 1.35, 1.15], gap="small")
    with q1:
        other_fls = [s for s in story_opts if s != active_fl]
        if other_fls:
            src_fl = int(st.selectbox("Chép thiết bị từ tầng:", other_fls, format_func=lambda s: story_lbls[s], key=f"mep_cp_fl_src_{ver}_{active_fl}", help="Sao chép danh sách thiết bị điện–nước giữa các tầng có bố trí phòng tương đồng."))
        else:
            src_fl = None
    with q2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if src_fl is not None and st.button(f"📋 Chép thiết bị sang {active_fl_name}", width="stretch", key=f"mep_cp_fl_btn_{ver}_{active_fl}", help="Áp dụng danh mục thiết bị điện–nước từ tầng nguồn sang các phòng cùng chức năng ở tầng hiện tại."):
            src_by_type = {r.room_type: r for r in mep_in.rooms if r.story_index == src_fl}
            for rm in fl_rooms:
                sr = src_by_type.get(rm.room_type)
                if sr is not None:
                    rm.electrical_devices = copy.deepcopy(sr.electrical_devices or default_electrical_devices_for_room(sr))
                    sync_room_flags_from_electrical_devices(rm)
                    rm.fixtures = copy.deepcopy(sr.fixtures or {})
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()
    with q3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        with st.popover("➕ Thêm / Xóa phòng", width="stretch"):
            add_type_lbl = st.selectbox("Chức năng phòng mới", list(ROOM_TYPE_LABELS.values()), key=f"mep_add_tp_{ver}_{active_fl}", help="Chọn chức năng phòng cần thêm vào tầng đang mở.")
            add_name = st.text_input("Tên phòng mới", value=f"Phòng mới ({active_fl_name})", key=f"mep_add_nm_{ver}_{active_fl}", help="Tên hiển thị trên bản vẽ và bảng thiết bị.")
            if st.button("➕ Thêm vào tầng này", type="primary", width="stretch", key=f"mep_btn_add_rm_{ver}_{active_fl}", help="Thêm 1 phòng mới vào tầng đang chọn."):
                rtype = ROOM_TYPE_FROM_LABEL.get(add_type_lbl, "study")
                new_id = f"T{active_fl + 1}-R{len(mep_in.rooms) + 1}" if active_fl >= 0 else f"BM-R{len(mep_in.rooms) + 1}"
                is_wet = rtype in ("wc", "kitchen", "balcony", "rooftop", "basement_garage")
                new_rm = MEPRoomSpec(
                    room_id=new_id,
                    story_index=active_fl,
                    story_name=active_fl_name,
                    room_type=rtype,
                    label=add_name.strip() or add_type_lbl,
                    x0_m=0.0,
                    y0_m=round(mep_in.length_m * 0.60, 2),
                    x1_m=round(mep_in.width_m * 0.50, 2),
                    y1_m=round(mep_in.length_m, 2),
                    ceiling_h_m=2.8,
                    has_ac=(rtype in ("living", "bedroom", "study")),
                    ac_btu=9000 if rtype in ("living", "bedroom", "study") else 0,
                    is_wet_zone=is_wet,
                    fixtures={"wc": 1, "lavabo": 1, "floor_drain": 1} if rtype == "wc" else {},
                )
                new_rm.electrical_devices = default_electrical_devices_for_room(new_rm)
                mep_in.rooms.append(new_rm)
                st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                st.session_state.pop(f"_mep_result_sig_{ver}", None)
                st.rerun()
            if len(fl_rooms) > 1:
                del_id = st.selectbox("Xóa phòng ở tầng này:", [r.room_id for r in fl_rooms], key=f"mep_del_sel_{ver}_{active_fl}", help="Chọn mã phòng cần xóa khỏi tầng hiện tại.")
                if st.button("🗑️ Xóa phòng đã chọn", width="stretch", key=f"mep_btn_del_rm_{ver}_{active_fl}", help="Gỡ phòng khỏi tầng đang chọn và tính lại MEP."):
                    mep_in.rooms = [r for r in mep_in.rooms if r.room_id != del_id]
                    st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                    st.session_state.pop(f"_mep_result_sig_{ver}", None)
                    st.rerun()

    # ==========================================================================
    # BỐ CỤC 2 CỘT: TRÁI = PHÒNG + CATALOG THIẾT BỊ TẦNG ĐANG CHỌN | PHẢI = MẶT BẰNG 2D ZOOM/PAN
    # ==========================================================================
    left_c, right_c = st.columns([1.28, 1.0], gap="medium")

    with left_c:
        st.markdown(f"**1. Danh sách Phòng thuộc {active_fl_name} ({len(fl_rooms)} phòng)**")
        fl_rows = []
        for r in fl_rooms:
            if not r.electrical_devices:
                r.electrical_devices = default_electrical_devices_for_room(r)
            n_el_pts = sum(max(0, int(v or 0)) for v in r.electrical_devices.values())
            n_pl_pts = sum(max(0, int(v or 0)) for v in (r.fixtures or {}).values())
            fl_rows.append(
                {
                    "Mã phòng": r.room_id,
                    "Tên phòng": r.label,
                    "Chức năng phòng": ROOM_TYPE_LABELS.get(r.room_type, "Phòng ngủ"),
                    "S (m²)": r.area_m2,
                    "RCBO 30mA": bool(r.is_wet_zone),
                    "TB Điện": n_el_pts,
                    "TB Nước": n_pl_pts,
                }
            )
        ed_fl = st.data_editor(
            pd.DataFrame(fl_rows),
            key=f"mep_fl_room_ed_{ver}_{active_fl}_{room_rev}",
            hide_index=True,
            width="stretch",
            disabled=["Mã phòng", "S (m²)", "TB Điện", "TB Nước"],
            column_config={
                "Chức năng phòng": st.column_config.SelectboxColumn(options=list(ROOM_TYPE_LABELS.values()), help="Đổi chức năng phòng của tầng đang chọn."),
                "RCBO 30mA": st.column_config.CheckboxColumn(help="Khu ẩm ướt bắt buộc bảo vệ RCBO 30mA theo QCVN 12:2014."),
            },
        )
        if st.button(f"💾 Lưu chức năng các phòng — {active_fl_name}", width="stretch", key=f"mep_save_fl_rooms_{ver}_{active_fl}", help="Lưu thay đổi tên phòng, chức năng & vùng ẩm ướt của tầng hiện tại."):
            for idx, row in ed_fl.iterrows():
                if idx < len(fl_rooms):
                    rm = fl_rooms[idx]
                    rm.label = str(row["Tên phòng"] or rm.label)
                    new_rt = ROOM_TYPE_FROM_LABEL.get(str(row["Chức năng phòng"]), rm.room_type)
                    if new_rt != rm.room_type:
                        rm.room_type = new_rt
                        rm.electrical_devices = default_electrical_devices_for_room(rm)
                        sync_room_flags_from_electrical_devices(rm)
                    rm.is_wet_zone = bool(row["RCBO 30mA"]) or (rm.room_type in ("wc", "kitchen", "balcony", "rooftop", "basement_garage"))
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()

        st.markdown("---")
        st.markdown(f"**2. Click chọn Danh sách Thiết bị Điện & Nước cho từng phòng ({active_fl_name})**")
        if fl_rooms:
            sel_rm_id = st.selectbox(
                "Chọn phòng cần khai báo thiết bị:",
                [r.room_id for r in fl_rooms],
                format_func=lambda rid: next((f"{r.room_id} — {r.label} ({r.area_m2:.1f} m²)" for r in fl_rooms if r.room_id == rid), rid),
                key=f"mep_sel_rm_dev_{ver}_{active_fl}",
                help="Chọn từng phòng để tích chọn danh sách thiết bị điện (ổ cắm, quạt, TV, tủ lạnh, ĐHKK, bếp từ, bình nóng lạnh, sạc EV...) và thiết bị cấp thoát nước.",
            )
            cur_rm = next(r for r in fl_rooms if r.room_id == sel_rm_id)
            if not cur_rm.electrical_devices:
                cur_rm.electrical_devices = default_electrical_devices_for_room(cur_rm)

            dev_rows = []
            dev_keys = list(MEP_ELECTRICAL_CATALOG.keys())
            for dk in dev_keys:
                sp = MEP_ELECTRICAL_CATALOG[dk]
                qty_cur = int(cur_rm.electrical_devices.get(dk, 0) or 0)
                dev_rows.append(
                    {
                        "Sử dụng": qty_cur > 0,
                        "Thiết bị điện": sp.label,
                        "Số lượng": max(1, qty_cur) if qty_cur > 0 else 0,
                        "P (W)": int(sp.power_w),
                        "RCBO 30mA": "Có" if sp.is_wet_rcbo else "—",
                        "Ghi chú": sp.note,
                    }
                )
            ed_devs = st.data_editor(
                pd.DataFrame(dev_rows),
                key=f"mep_dev_ed_{ver}_{active_fl}_{sel_rm_id}_{room_rev}",
                hide_index=True,
                width="stretch",
                height=310,
                disabled=["Thiết bị điện", "P (W)", "RCBO 30mA", "Ghi chú"],
                column_config={
                    "Sử dụng": st.column_config.CheckboxColumn(width="small", help="Tích chọn nếu phòng này có sử dụng thiết bị tương ứng."),
                    "Số lượng": st.column_config.NumberColumn(min_value=0, max_value=20, step=1, width="small", help="Số lượng bộ thiết bị trong phòng (nếu tích Sử dụng và để 0, hệ thống tự tính là 1)."),
                },
            )

            # Chọn thiết bị cấp thoát nước cho cùng phòng
            fx_cur = dict(cur_rm.fixtures or {})
            pl_cols = st.columns(4, gap="small")
            new_fx_vals: Dict[str, int] = {}
            for i_pl, (fk, flbl) in enumerate(MEP_PLUMBING_FIXTURE_LABELS.items()):
                with pl_cols[i_pl % 4]:
                    new_fx_vals[fk] = int(
                        st.number_input(
                            flbl,
                            min_value=0,
                            max_value=6,
                            value=int(fx_cur.get(fk, 0) or 0),
                            step=1,
                            key=f"mep_plfx_{ver}_{active_fl}_{sel_rm_id}_{fk}_{room_rev}",
                            help=f"Số lượng {flbl} bố trí trong {cur_rm.label}.",
                        )
                    )

            if st.button(f"✅ Lưu thiết bị cho {cur_rm.label} & Tính lại đường dây / BOQ", type="primary", width="stretch", key=f"mep_save_dev_{ver}_{active_fl}_{sel_rm_id}", help="Cập nhật toàn bộ thiết bị điện & nước của phòng này và tính lại phụ tải, CB/RCBO, dây dẫn và dự toán MEP."):
                updated_devs: Dict[str, int] = {}
                for idx_d, row_d in ed_devs.iterrows():
                    dk = dev_keys[idx_d]
                    used = bool(row_d["Sử dụng"])
                    q_v = int(row_d["Số lượng"] or 0)
                    if used:
                        updated_devs[dk] = max(1, q_v)
                cur_rm.electrical_devices = updated_devs
                cur_rm.fixtures = {k: v for k, v in new_fx_vals.items() if v > 0}
                sync_room_flags_from_electrical_devices(cur_rm)
                st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                st.session_state.pop(f"_mep_result_sig_{ver}", None)
                st.rerun()

    with right_c:
        st.caption("🖱️ Cuộn bánh xe chuột để phóng to/thu nhỏ • Kéo chuột trái để di chuyển bản vẽ • Nhấp đúp để vừa khung.")
        st.plotly_chart(
            plot_room_zoning_floor_plan(mep_in, active_fl),
            width="stretch",
            key=f"mep_s1_plan_{ver}_{active_fl}_{room_rev}",
            config=_MEP_PLOTLY_CFG,
        )

    # ==========================================================================
    # BỘ BIÊN TẬP CAD 2D TƯƠNG TÁC (MẶT BẰNG & MẶT CẮT TƯỜNG — KÝ HIỆU TCVN)
    # ==========================================================================
    st.markdown("---")
    render_zone_header(
        f"3. Bố trí Trực quan Ổ cắm, Công tắc, Đèn & Tủ DB trên Bản vẽ CAD 2D — {active_fl_name} (Ký hiệu TCVN)",
        "mixed",
        "Chọn ký hiệu bên trái rồi click vào phòng để đặt mới • Kéo chuột trái để di chuyển (tự bắt dính tường) • Chuyển sang Mặt cắt Tường 2D để kéo chỉnh cao độ Z • Nhấn Lưu bố trí để đồng bộ tính dây điện.",
    )
    from core.mep.mep_cad_placements import (
        apply_story_cad_placements,
        build_story_cad_placements,
        calc_3d_wire_lengths_from_placements,
    )
    from ui.components.mep_cad_editor import render_mep_interactive_cad_editor

    cad_event = render_mep_interactive_cad_editor(
        mep_in=mep_in,
        full_res=full_res,
        story_index=active_fl,
        key=f"mep_cad_ed_{ver}_{active_fl}",
        rev=room_rev,
    )
    last_ts_key = f"_mep_cad_last_ts_{ver}_{active_fl}"
    if isinstance(cad_event, dict) and cad_event.get("action") == "save_placements":
        ev_ts = cad_event.get("save_ts")
        if ev_ts and ev_ts != st.session_state.get(last_ts_key):
            st.session_state[last_ts_key] = ev_ts
            n_saved = apply_story_cad_placements(mep_in, active_fl, cad_event.get("placements") or [])
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.toast(f"✅ Đã lưu tọa độ 3D của {n_saved} thiết bị trên {active_fl_name}!", icon="💾")
            st.rerun()

    cur_pl = build_story_cad_placements(mep_in, full_res, active_fl)
    w_stats = calc_3d_wire_lengths_from_placements(mep_in, active_fl, cur_pl)
    sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
    sc1.metric(f"Thiết bị đặt trên {active_fl_name}", f"{w_stats['device_count']} điểm")
    sc2.metric("Tổng chiều dài ống PVC (3D)", f"{w_stats['total_conduit_m']:.1f} m")
    sc3.metric("Tổng chiều dài dây đồng (3D)", f"{w_stats['total_wire_m']:.1f} m")
    sc4.metric(
        "Phân bổ dây (1.5 / 2.5 / 4.0mm²)",
        f"{w_stats['wire_by_mm2'].get('1.5', 0):.0f} / {w_stats['wire_by_mm2'].get('2.5', 0):.0f} / {w_stats['wire_by_mm2'].get('4.0', 0):.0f} m",
    )
    return mep_in


def _render_step2_electrical(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    elec = full_res.electrical
    render_zone_header(
        "Bước 2 — Thiết kế Hệ thống Điện, Bảng Thiết bị & Sơ đồ 2D/3D trực tiếp",
        "auto",
        "Chiếu sáng Lumen, Bảng thiết bị điện theo phòng, Sơ đồ nguyên lý SLD, Mặt bằng 2D (Zoom/Pan chuột), Đấu nối công tắc cầu thang/RCBO & 3D Điện.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Nguồn & MSB", f"{elec.phase_mode} • {elec.msb_panel.main_in_a}A")
    k2.metric("Công suất tính toán", f"{elec.total_p_calc_kw:.2f} kW")
    k3.metric("Lệch pha L1–L3", f"{elec.phase_imbalance_pct:.1f}%")
    k4.metric("Max sụt áp ΔU", f"{max(elec.max_total_vdrop_lighting_pct, elec.max_total_vdrop_power_pct):.2f}%")
    k5.metric("Điện trở nối đất", f"{elec.grounding.r_ground_ohm:.2f} Ω")

    t_eq, t_light, t_sld, t_panel_w, t_wire, t_3d, t_guide = st.tabs(
        [
            "🔌 1. Bảng Thiết bị & MB Ổ cắm",
            "💡 2. Chiếu sáng & MB Đèn",
            "⚡ 3. Sơ đồ SLD & Phân lộ",
            "🧰 4. Đấu dây Tủ MSB/DB & Bóc dây 3D",
            "🔀 5. Cầu thang & RCBO (2D/3D)",
            "🛡️ 6. Tiếp địa & 3D Điện",
            "📖 7. Thuyết minh (TCVN)",
        ]
    )

    with t_eq:
        st.markdown("**Bảng thống kê Thiết bị Điện chi tiết theo từng phòng**")
        df_eq = build_electrical_equipment_schedule_df(full_res)
        st.dataframe(df_eq, width="stretch", hide_index=True)
        sel_st_p = _story_selector(mep_in, key=f"mep_s2_pow_story_{ver}", label="Chọn tầng xem Mặt bằng Ổ cắm & Điều hòa 2D:")
        st.plotly_chart(plot_power_sockets_floor_plan(mep_in, elec, sel_st_p), width="stretch", key=f"mep_s2_pow_fig_{ver}_{sel_st_p}", config=_MEP_PLOTLY_CFG)

    with t_light:
        df_l = pd.DataFrame(
            [
                {
                    "Tầng": r.story_name,
                    "Phòng": r.label,
                    "S (m²)": r.area_m2,
                    "E_tc (lx)": r.target_lux,
                    "E_tt (lx)": r.achieved_lux,
                    "Loại đèn": r.luminaire_name,
                    "Lưới": f"{r.n_cols}×{r.n_rows}",
                    "Số bộ": r.num_fixtures,
                    "P (W)": r.total_power_w,
                    "Đạt": "✅" if r.compliant else "❌",
                }
                for r in elec.lighting_results
            ]
        )
        st.dataframe(df_l, width="stretch", hide_index=True)
        sel_st_l = _story_selector(mep_in, key=f"mep_s2_lgt_story_{ver}", label="Chọn tầng xem Mặt bằng Chiếu sáng & Công tắc 2D:")
        st.plotly_chart(plot_lighting_floor_plan(mep_in, elec, sel_st_l), width="stretch", key=f"mep_s2_lgt_fig_{ver}_{sel_st_l}", config=_MEP_PLOTLY_CFG)

    with t_sld:
        st.plotly_chart(plot_electrical_sld(elec), width="stretch", key=f"mep_s2_sld_fig_{ver}", config=_MEP_PLOTLY_CFG)
        all_c = [c for p in elec.db_panels for c in p.circuits] + elec.msb_panel.circuits
        df_c = pd.DataFrame(
            [
                {
                    "Tủ": c.panel_id,
                    "Mã lộ": c.circuit_id,
                    "Mô tả phụ tải": c.description,
                    "Pha": c.phase,
                    "P_tt (kW)": c.p_calc_kw,
                    "Ib (A)": c.ib_a,
                    "CB / RCBO": f"{c.breaker_type} {c.poles} {c.in_a}A" + (f" ({c.rcd_ma}mA)" if c.rcd_ma else ""),
                    "Cáp đồng": c.cable_spec,
                    "Ống PVC": f"D{c.conduit_mm}",
                    "ΔU tổng (%)": c.total_delta_u_pct,
                    "Trạng thái": "✅ ĐẠT" if c.overall_ok else "❌ LỖI",
                }
                for c in all_c
            ]
        )
        st.dataframe(df_c, width="stretch", hide_index=True)

    with t_panel_w:
        from core.mep.mep_wire_takeoff import build_panel_ferrule_schedule, compute_building_3d_wire_takeoff
        from ui.components.mep_panel_wiring_diagram import plot_panel_din_wiring_2d

        all_panels = [elec.msb_panel] + list(elec.db_panels)
        sel_p_id = st.selectbox(
            "Chọn Tủ điện xem Sơ đồ Đấu dây DIN-Rail thực tế (MSB & từng DB tầng):",
            [p.panel_id for p in all_panels],
            format_func=lambda pid: next((f"{p.panel_id} — {p.story_name} ({p.phase_mode} • {p.main_in_a}A)" for p in all_panels if p.panel_id == pid), pid),
            key=f"mep_s2_panel_sel_{ver}",
            help="Xem mặt bố trí thanh ray DIN, thanh cái lược đồng, N-Bar, PE-Bar và tách dây Nguội N riêng cho từng lộ RCBO 30mA.",
        )
        cur_panel = next(p for p in all_panels if p.panel_id == sel_p_id)
        st.plotly_chart(plot_panel_din_wiring_2d(cur_panel, elec), width="stretch", key=f"mep_s2_panel_din_{ver}_{sel_p_id}", config=_MEP_PLOTLY_CFG)

        st.markdown(f"**Bảng Đánh số Đầu cốt dây (Wire Ferrule Schedule) — Tủ {cur_panel.panel_id}**")
        st.dataframe(pd.DataFrame(build_panel_ferrule_schedule(cur_panel)), width="stretch", hide_index=True)

        st.markdown("---")
        st.markdown("### 🧵 Bảng Bóc tách Số lượng Dây điện các loại theo Tọa độ 3D thực tế (TCVN)")
        wt = compute_building_3d_wire_takeoff(full_res)
        w1, w2, w3, w4 = st.columns(4, gap="small")
        w1.metric("Tổng mét dây đồng (3D)", f"{wt['total_wire_m']:,.1f} m")
        w2.metric("Tổng ống luồn PVC", f"{wt['total_conduit_m']:,.1f} m")
        w3.metric("Đế âm tường (Sino/Pana)", f"{wt['total_flush_boxes']} cái")
        w4.metric("Hộp nối chia ngả trần", f"{wt['total_junction_boxes']} cái")

        wc_a, wc_b = st.columns([1.25, 1.0], gap="medium")
        with wc_a:
            st.markdown("**1. Chi tiết từng tiết diện & màu dây chuẩn Việt Nam**")
            df_ws = pd.DataFrame(
                [
                    {
                        "Mã dây": r["code"],
                        "Quy cách dây": r["wire_spec"],
                        "Màu vỏ chuẩn VN": r["color_vn"],
                        "Tiết diện (mm²)": r["mm2"],
                        "Chiều dài 3D (m)": r["length_m"],
                    }
                    for r in wt["wire_schedule"]
                ]
            )
            st.dataframe(df_ws, width="stretch", hide_index=True)
        with wc_b:
            st.markdown("**2. Tổng hợp dây & ống theo từng Tầng**")
            st.dataframe(pd.DataFrame(wt["per_story"]), width="stretch", hide_index=True)

    with t_wire:
        sw_mode = st.radio(
            "Chọn sơ đồ đấu nối mạch Công tắc Cầu thang:",
            ["2way", "3way"],
            horizontal=True,
            format_func=lambda m: "🔀 Công tắc đảo chiều (2 vị trí — 2 công tắc 3 cực)" if m == "2way" else "🔀 Công tắc trung gian (3 vị trí — 2 công tắc 3 cực + 1 trung gian 4 cực)",
            key=f"mep_s2_sw_mode_{ver}",
            help="Chuyển đổi giữa mạch đảo chiều 2 tầng và mạch trung gian 3 tầng trở lên.",
        )
        wc1, wc2 = st.columns([1.25, 1.0], gap="medium")
        with wc1:
            st.plotly_chart(plot_stair_switch_wiring_2d(mode=sw_mode), width="stretch", key=f"mep_s2_sw2d_{ver}_{sw_mode}", config=_MEP_PLOTLY_CFG)
        with wc2:
            st.plotly_chart(plot_stair_switch_wiring_3d(num_stories=max(3 if sw_mode == "3way" else 2, mep_in.num_stories)), width="stretch", key=f"mep_s2_sw3d_{ver}_{sw_mode}", config=_MEP_PLOTLY_CFG)
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s2_rcbo2d_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        gr = elec.grounding
        st.success(
            f"**Kết quả Tiếp địa:** {gr.num_rods} cọc đồng D{int(gr.rod_diam_mm)} dài {gr.rod_length_m:.1f}m "
            f"(cách nhau {gr.rod_spacing_m:.1f}m, {'có hóa chất GEM' if gr.use_gem_backfill else 'đất tự nhiên'}) → "
            f"**R_nd = {gr.r_ground_ohm:.2f} Ω ≤ {gr.r_limit_ohm:.1f} Ω** • Dây PE chính: **Cu/PVC {gr.earth_cable_mm2:g} mm²** • {elec.msb_panel.spd_spec}"
        )
        for n in gr.notes:
            st.markdown(f"- {n}")
        c_r, c_3d = st.columns([1.05, 1.0], gap="medium")
        with c_r:
            st.plotly_chart(plot_electrical_riser_and_grounding(mep_in, elec), width="stretch", key=f"mep_s2_riser_{ver}", config=_MEP_PLOTLY_CFG)
        with c_3d:
            render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=True, show_water=False, show_drainage=False, height=560)

    with t_guide:
        render_mep_electrical_guide(full_res)


def _render_step3_water(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    ws = full_res.water_supply
    render_zone_header(
        "Bước 3 — Thiết kế Cấp nước Lạnh, Nóng NLMT, Đấu nối Bồn mái–Bơm & Sơ đồ 2D/3D",
        "auto",
        "Thủy lực ống PPR Hazen-Williams, Mặt bằng cấp nước 2D từng tầng (Zoom/Pan chuột), Sơ đồ đấu Bồn mái–Bơm–2 Phao–NLMT (2D & 3D) và Thuyết minh TCVN 4513.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Nhu cầu ngày Q_ngđ", f"{ws.daily_demand_m3:.2f} m³/ng")
    k2.metric("Bể nước ngầm", f"{ws.underground_tank.volume_m3:.1f} m³")
    k3.metric("Bồn mái Inox", f"{ws.roof_tank.volume_l:,} L")
    k4.metric("Máy NLMT", f"{ws.solar_heater.volume_l} L" if ws.solar_heater.volume_l else "Không dùng")
    k5.metric("Áp lực tầng trên", f"{ws.top_floor_free_head_m:.1f} m")

    t_hyd, t_pump, t_3d, t_guide = st.tabs(
        [
            "💧 1. Thủy lực PPR & MB Cấp nước 2D",
            "🔧 2. Đấu nối Bồn mái – Bơm – 2 Phao – NLMT (2D/3D)",
            "🧊 3. Trục đứng & 3D Cấp nước",
            "📖 4. Hướng dẫn & Thuyết minh (TCVN 4513)",
        ]
    )

    with t_hyd:
        df_w = pd.DataFrame(
            [
                {
                    "Mã tuyến": p.segment_id,
                    "Hệ": "Nước nóng" if p.system == "hot" else ("Bơm đẩy" if p.system == "pump_rising" else "Nước lạnh"),
                    "Mô tả tuyến ống": p.label,
                    "Đương lượng N": p.fixture_units_n,
                    "Q (L/s)": p.flow_l_s,
                    "Ống PPR": f"DN{p.dn_mm} ({p.ppr_pn})",
                    "v (m/s)": p.velocity_m_s,
                    "Dài (m)": p.length_m,
                    "Tổn thất h (m)": p.head_loss_m,
                    "Đạt": "✅" if p.velocity_ok else "❌",
                }
                for p in ws.pipes
            ]
        )
        st.dataframe(df_w, width="stretch", hide_index=True)
        c_p1, c_p2 = st.columns(2, gap="medium")
        with c_p1:
            st.info(f"**Bơm đẩy lên mái:** {ws.transfer_pump.model_spec}\n\n{ws.transfer_pump.note}")
        with c_p2:
            if ws.pressure_ok:
                st.success(f"**Bơm tăng áp:** {ws.booster_pump.model_spec}\n\n{ws.booster_pump.note}")
            else:
                st.error(f"**Cảnh báo áp lực yếu:** {ws.booster_pump.model_spec} — {ws.booster_pump.note}")
        sel_st_w = _story_selector(mep_in, key=f"mep_s3_w_story_{ver}", label="Chọn tầng xem Mặt bằng Cấp nước Lạnh/Nóng 2D:")
        st.plotly_chart(plot_water_supply_floor_plan(mep_in, ws, sel_st_w), width="stretch", key=f"mep_s3_wplan_{ver}_{sel_st_w}", config=_MEP_PLOTLY_CFG)

    with t_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(ws, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s3_pump2d_{ver}",
            config=_MEP_PLOTLY_CFG,
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, ws), width="stretch", key=f"mep_s3_pump3d_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        c_r, c_3d = st.columns([1.05, 1.0], gap="medium")
        with c_r:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, ws, full_res.drainage), width="stretch", key=f"mep_s3_riser_{ver}", config=_MEP_PLOTLY_CFG)
        with c_3d:
            render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=False, show_water=True, show_drainage=False, height=575)

    with t_guide:
        render_mep_water_guide(full_res)


def _render_step4_drainage(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    dr = full_res.drainage
    sp = dr.septic_tank
    render_zone_header(
        "Bước 4 — Thiết kế Thoát nước Đen/Xám/Mưa, Bể tự hoại 3 ngăn & Sơ đồ 2D/3D",
        "auto",
        "Giải Manning dòng chảy không đầy (h/D ≤ 0.60, v ≥ 0.70 m/s), Mặt bằng thoát nước 2D từng tầng (Zoom/Pan chuột), Chi tiết Bể 3 ngăn & 3D Thoát nước.",
    )
    k1, k2, k3, k4 = st.columns(4, gap="small")
    k1.metric("Thoát phân / xám", f"{dr.total_black_flow_l_s:.2f} / {dr.total_grey_flow_l_s:.2f} L/s")
    k2.metric("Nước mưa mái", f"{dr.storm_flow_l_s:.2f} L/s ({dr.num_storm_risers}×D{dr.storm_riser_dn_mm})")
    k3.metric("Thông hơi / Bẫy mỡ", f"D{dr.vent_riser_dn_mm} / {dr.grease_trap_l} L")
    k4.metric("Bể tự hoại 3 ngăn", f"{sp.volume_useful_m3:.2f} m³ ({sp.length_m}×{sp.width_m}m)")

    t_hyd, t_sep, t_3d, t_guide = st.tabs(
        [
            "🌊 1. Thủy lực Manning & MB Thoát nước 2D",
            "🧱 2. Chi tiết Bể tự hoại 3 ngăn & Trục đứng",
            "🧊 3. Mô hình 3D Hệ thống Thoát nước",
            "📖 4. Hướng dẫn & Thuyết minh (TCVN 4474)",
        ]
    )

    with t_hyd:
        df_d = pd.DataFrame(
            [
                {
                    "Mã tuyến": p.pipe_id,
                    "Hệ": {"black": "Nước đen", "grey": "Nước xám", "vent": "Thông hơi", "storm": "Nước mưa"}.get(p.system, p.system),
                    "Phương": "Đứng" if p.orientation == "vertical" else "Ngang",
                    "Mô tả": p.label,
                    "Q (L/s)": p.flow_l_s,
                    "uPVC": f"D{p.dn_mm}",
                    "Độ dốc (%)": f"{p.slope_pct:.1f}%" if p.orientation == "horizontal" else "Đứng",
                    "Độ đầy h/D": p.fill_ratio_hd,
                    "v (m/s)": p.velocity_m_s,
                    "Trạng thái": "✅ ĐẠT" if p.overall_ok else "❌ LỖI",
                }
                for p in dr.pipes
            ]
        )
        st.dataframe(df_d, width="stretch", hide_index=True)
        if sp.clash_detected:
            st.warning(f"⚠️ **Cảnh báo giao cắt móng/lưới trục:** {sp.foundation_clash_warning}")
        else:
            st.success(f"✅ **Bể tự hoại 3 ngăn (50%–25%–25% = {sp.chamber_lengths_m} m):** {sp.foundation_clash_warning}")
        sel_st_d = _story_selector(mep_in, key=f"mep_s4_d_story_{ver}", label="Chọn tầng xem Mặt bằng Thoát nước Đen/Xám/Mưa 2D:")
        st.plotly_chart(plot_drainage_floor_plan(mep_in, dr, sel_st_d), width="stretch", key=f"mep_s4_dplan_{ver}_{sel_st_d}", config=_MEP_PLOTLY_CFG)

    with t_sep:
        c_s1, c_s2 = st.columns([1.05, 1.0], gap="medium")
        with c_s1:
            st.plotly_chart(plot_septic_tank_detail(sp), width="stretch", key=f"mep_s4_septic_{ver}", config=_MEP_PLOTLY_CFG)
        with c_s2:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, full_res.water_supply, dr), width="stretch", key=f"mep_s4_riser_{ver}", config=_MEP_PLOTLY_CFG)

    with t_3d:
        render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=False, show_water=False, show_drainage=True, height=620)

    with t_guide:
        render_mep_drainage_guide(full_res)


def _render_step5_diagrams(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    render_zone_header(
        "Bước 5 — Phối hợp 3D Toàn hệ thống (MEP + Kết cấu) & Trung tâm Sơ đồ Đấu nối Đặc biệt",
        "auto",
        "Đối chiếu giao cắt không gian 3D đồng thời cả Điện – Cấp nước – Thoát nước – Kết cấu và xem tập trung các sơ đồ đấu nối đặc biệt.",
    )
    tab_3d, tab_sw, tab_pump, tab_rcbo = st.tabs(
        [
            "🧊 1. Phối hợp 3D MEP + Kết cấu",
            "🔀 2. Công tắc Cầu thang (2D & 3D)",
            "🔧 3. Bồn mái – Bơm – 2 Phao – NLMT (2D & 3D)",
            "🛡️ 4. Đấu nối Khu ẩm ướt RCBO 30mA",
        ]
    )
    with tab_3d:
        render_mep_3d_webgl_viewer(full_res, show_structure=True, show_electrical=True, show_water=True, show_drainage=True, height=660)
    with tab_sw:
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.plotly_chart(plot_stair_switch_wiring_2d("2way"), width="stretch", key=f"mep_s5_sw2_{ver}", config=_MEP_PLOTLY_CFG)
        with c2:
            st.plotly_chart(plot_stair_switch_wiring_2d("3way"), width="stretch", key=f"mep_s5_sw3_{ver}", config=_MEP_PLOTLY_CFG)
        st.plotly_chart(plot_stair_switch_wiring_3d(mep_in.num_stories), width="stretch", key=f"mep_s5_sw3d_{ver}", config=_MEP_PLOTLY_CFG)
    with tab_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(full_res.water_supply, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s5_pump2d_{ver}",
            config=_MEP_PLOTLY_CFG,
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, full_res.water_supply), width="stretch", key=f"mep_s5_pump3d_{ver}", config=_MEP_PLOTLY_CFG)
    with tab_rcbo:
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s5_rcbo_{ver}", config=_MEP_PLOTLY_CFG)


def _render_step6_boq_qa(info: ProjectInfo, full_res: MEPFullDesignResult, ver: int) -> None:
    boq = full_res.boq
    _ = summarize_mep_kpi(full_res)
    render_zone_header(
        "Bước 6 — Cổng QA/QC 14 Tiêu chí, Bóc tách Khối lượng (MEP BOQ) & Xuất Hồ sơ",
        "auto",
        "Tổng hợp chi tiết vật tư Điện, Tiếp địa, Cấp nước, Thoát nước & Bể tự hoại và xuất trọn bộ Word/PDF/Excel/AutoCAD DXF.",
    )
    m1, m2, m3, m4 = st.columns(4, gap="small")
    m1.metric("Cổng QA/QC MEP", f"{full_res.pass_count}/{full_res.total_count} PASS")
    m2.metric("Tổng dự toán MEP", f"{boq.total_mep_vnd:,.0f} đ")
    m3.metric("Suất đầu tư MEP", f"{boq.cost_per_m2_vnd:,.0f} đ/m²")
    m4.metric("Tổng dây điện / Ống nước", f"{boq.summary_metrics.get('total_wire_m', 0):.0f}m / {boq.summary_metrics.get('total_ppr_m', 0) + boq.summary_metrics.get('total_upvc_m', 0):.0f}m")

    with st.expander(f"🛡️ Bảng kiểm tra QA/QC MEP ({full_res.pass_count}/{full_res.total_count} PASS)", expanded=not full_res.can_release):
        qa_df = pd.DataFrame(full_res.qa_checks)
        st.dataframe(qa_df, width="stretch", hide_index=True)

    c_sub1, c_sub2, c_sub3, c_sub4 = st.columns(4, gap="small")
    c_sub1.metric("1. Hệ thống Điện", f"{boq.subtotal_electrical_vnd:,.0f} đ")
    c_sub2.metric("2. Tiếp địa & SPD", f"{boq.subtotal_grounding_vnd:,.0f} đ")
    c_sub3.metric("3. Cấp nước & Bồn/Bơm", f"{boq.subtotal_water_supply_vnd:,.0f} đ")
    c_sub4.metric("4. Thoát nước & Bể phốt", f"{boq.subtotal_drainage_vnd:,.0f} đ")

    boq_df = pd.DataFrame(
        [
            {
                "STT": it.stt,
                "Nhóm": it.group,
                "Hạng mục vật tư / công việc": it.item,
                "Quy cách kỹ thuật": it.spec,
                "ĐVT": it.unit,
                "Khối lượng": it.quantity,
                "Đơn giá (VNĐ)": it.unit_price_vnd,
                "Thành tiền (VNĐ)": it.total_vnd,
            }
            for it in boq.items
        ]
    )
    st.dataframe(boq_df, width="stretch", hide_index=True)
    st.markdown("---")
    render_zone_header(
        "Xuất trọn bộ Hồ sơ Kỹ thuật MEP (Word 12pt • PDF 12pt • Excel BOQ • AutoCAD DXF • ZIP)",
        "auto",
        "Đệm bộ tệp theo chữ ký cấu hình hiện hành — sẵn sàng tải lẻ hoặc tải trọn bộ 1 chạm (.zip).",
    )
    exp_sig = f"{repr(full_res.mep_input.to_dict())}|{getattr(info, 'project_name', '')}|{getattr(info, 'client_name', '')}"
    cache_key = f"_mep_export_cache_{ver}"
    cached_exp = st.session_state.get(cache_key)
    if not isinstance(cached_exp, dict) or cached_exp.get("sig") != exp_sig:
        from exporters.mep_word_pdf_exporter import export_mep_full_zip_bytes

        _, bundle = export_mep_full_zip_bytes(full_res, info=info)
        bundle["sig"] = exp_sig
        st.session_state[cache_key] = bundle
        cached_exp = bundle

    slug = cached_exp["slug"]
    stamp = cached_exp["stamp"]
    d1, d2, d3, d4 = st.columns(4, gap="small")
    with d1:
        st.download_button(
            "📘 Thuyết minh Word (.docx)",
            data=cached_exp["word_bytes"],
            file_name=f"ThuyetMinh_MEP_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            key=f"mep_dl_word_{ver}",
            help="Tải Thuyết minh Thiết kế MEP định dạng Word (.docx) đồng nhất 100% cỡ chữ 12.0pt.",
        )
    with d2:
        st.download_button(
            "📕 Thuyết minh PDF (.pdf)",
            data=cached_exp["pdf_bytes"],
            file_name=f"ThuyetMinh_MEP_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            key=f"mep_dl_pdf_{ver}",
            help="Tải Thuyết minh Thiết kế MEP định dạng PDF khổ A4 đồng nhất cỡ chữ 12.0pt.",
        )
    with d3:
        st.download_button(
            "📗 Bảng tính & BOQ Excel (.xlsx)",
            data=cached_exp["excel_bytes"],
            file_name=f"BOQ_MEP_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            key=f"mep_dl_excel_{ver}",
            help="Tải bảng tính Điện, Cấp thoát nước và Dự toán BOQ MEP có công thức Excel (.xlsx).",
        )
    with d4:
        st.download_button(
            "📐 Bản vẽ AutoCAD (.dxf)",
            data=cached_exp["dxf_bytes"],
            file_name=f"BanVe_MEP_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            key=f"mep_dl_dxf_{ver}",
            help="Tải bộ 5 bản vẽ MEP AutoCAD (.dxf) phân lớp Layer & Block chuẩn Điện–Nước Việt Nam.",
        )
    st.download_button(
        "📦 TẢI TRỌN BỘ HỒ SƠ MEP (Word 12pt + PDF 12pt + Excel BOQ + AutoCAD DXF .zip)",
        data=cached_exp["zip_bytes"],
        file_name=f"HoSo_MEP_{slug}_{stamp}.zip",
        mime="application/zip",
        type="primary",
        width="stretch",
        key=f"mep_dl_zip_{ver}",
        help="Tải toàn bộ 4 tệp hồ sơ thiết kế MEP nén gọn trong 1 gói .zip duy nhất.",
    )


def render() -> None:
    """Điểm vào chính của Phân hệ Thiết kế MEP (Nhà Phố & Nhà Công Nghiệp)."""
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))

    mep_in = _get_or_init_mep_input(info, ver)
    full_res = _get_or_run_mep_result(mep_in, ver)

    mep_dom = str(st.session_state.get("mep_domain", MEP_DOMAIN_TOWNHOUSE))
    dom_lbl = "Nhà Công Nghiệp" if mep_dom == MEP_DOMAIN_INDUSTRIAL else "Nhà Phố"
    st.title(f"⚡💧 Thiết kế MEP {dom_lbl} — Điện & Cấp thoát nước")
    st.caption(
        f"Công trình: **{mep_in.project_name}** • {mep_in.width_m:.1f}×{mep_in.length_m:.1f}m • {mep_in.num_stories} tầng "
        f"({mep_in.total_floor_area_m2:,.1f} m² • {len(mep_in.rooms)} phòng) • QA/QC: **{full_res.pass_count}/{full_res.total_count} PASS**"
    )

    mod_key = f"mep_active_mod_{ver}"
    cur_mod = st.session_state.get(mod_key, MEP_WORKFLOW_MODULES[0])
    if cur_mod not in MEP_WORKFLOW_MODULES:
        cur_mod = MEP_WORKFLOW_MODULES[0]
        st.session_state[mod_key] = cur_mod
    cur_idx = MEP_WORKFLOW_MODULES.index(cur_mod)

    nav_cols = st.columns(6, gap="small")
    for idx, short_lbl in enumerate(_MEP_SHORT_STEPS):
        with nav_cols[idx]:
            st.button(
                short_lbl,
                type="primary" if idx == cur_idx else "secondary",
                width="stretch",
                key=f"mep_top_step_{ver}_{idx}",
                on_click=_set_mep_step,
                args=(ver, idx),
                help=f"Chuyển đến {MEP_WORKFLOW_MODULES[idx]}.",
            )

    if cur_idx == 0:
        _render_step1_setup(info, mep_in, full_res, ver)
    elif cur_idx == 1:
        _render_step2_electrical(full_res, ver)
    elif cur_idx == 2:
        _render_step3_water(full_res, ver)
    elif cur_idx == 3:
        _render_step4_drainage(full_res, ver)
    elif cur_idx == 4:
        _render_step5_diagrams(full_res, ver)
    else:
        _render_step6_boq_qa(info, full_res, ver)

    st.markdown("---")
    b_prev, _, b_next = st.columns([1.0, 1.5, 1.0])
    with b_prev:
        if cur_idx > 0:
            st.button(
                f"◀ {_MEP_SHORT_STEPS[cur_idx - 1]}",
                width="stretch",
                key=f"mep_prev_{ver}_{cur_idx}",
                on_click=_set_mep_step,
                args=(ver, cur_idx - 1),
                help="Quay lại bước MEP trước đó.",
            )
    with b_next:
        if cur_idx < len(MEP_WORKFLOW_MODULES) - 1:
            st.button(
                f"{_MEP_SHORT_STEPS[cur_idx + 1]} ▶",
                type="primary",
                width="stretch",
                key=f"mep_next_{ver}_{cur_idx}",
                on_click=_set_mep_step,
                args=(ver, cur_idx + 1),
                help="Chuyển sang bước MEP kế tiếp.",
            )
