"""Giao diện Bước 1 MEP: Cổng Nạp Mô hình từ Sơ bộ toàn nhà, Công năng theo tầng, Catalog Thiết bị & CAD 2D/3D."""

from __future__ import annotations

import copy
from typing import Dict

import pandas as pd
import streamlit as st

from core.mep import (
    MEPProjectInput,
    build_mep_input_standalone,
    compute_structure_mep_sync_sig,
    smart_sync_mep_input_from_project,
)
from core.mep.mep_equipment_catalog import (
    DEVICE_GROUP_LABELS,
    MEP_ELECTRICAL_CATALOG,
    MEP_PLUMBING_FIXTURE_LABELS,
    add_custom_electrical_device,
    default_electrical_devices_for_room,
    list_custom_device_keys,
    remove_custom_electrical_device,
    sync_room_flags_from_electrical_devices,
)
from core.mep.mep_models import MEPRoomSpec
from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.project_profile import MEP_DOMAIN_INDUSTRIAL, MEP_DOMAIN_TOWNHOUSE
from models.project_model import ProjectInfo
from ui.components.mep_standards_guides import ROOM_TYPE_FROM_LABEL, ROOM_TYPE_LABELS, render_mep_step1_guide
from ui.pages.p_mep_common import _get_mep_story_options
from ui.ui_helpers import render_zone_header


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
    n_st_struct = max(1, len(getattr(info, "stories", None) or []))
    is_standalone = getattr(mep_in, "source_mode", "from_structure") != "from_structure"

    with st.container(border=True):
        g1, g2 = st.columns([2.1, 1.15], gap="medium")
        with g1:
            if is_standalone:
                st.info(
                    f"📐 **Đang dùng quy mô MEP nhập độc lập ({mep_in.width_m:.1f}×{mep_in.length_m:.1f} m • {mep_in.num_stories} tầng).** "
                    f"Hồ sơ Kết cấu hiện có **{n_st_struct} tầng** — nhấn nút bên phải nếu muốn đồng bộ lại từ Sơ bộ toàn nhà."
                )
            elif not confirmed_sig:
                st.warning(
                    f"🔗 **Cổng Xác nhận Nạp Mô hình từ Sơ bộ toàn nhà (Bước 1 Kết cấu):**\n\n"
                    f"Mô hình Kết cấu hiện có **{info.grid.total_width_m:.1f}×{info.grid.total_length_m:.1f} m** • "
                    f"**{n_st_struct} tầng** • **{n_bays_struct} ô sàn** (đã gắn công năng) • **{n_walls_struct} đoạn tường**.\n"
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
                if (not confirmed_sig or is_standalone)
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
        "Bước 1 — Nạp Mô hình, Chọn Công năng, Danh sách Thiết bị & Bố trí CAD 2D / 3D Tương tác",
        "input",
        "Chọn tầng trong danh sách thả xuống để khai báo phòng & thiết bị, sau đó bố trí trực quan trên Bản vẽ CAD 2D, Mặt cắt Tường 2D và Mô hình 3D tương tác trực tiếp.",
    )
    if mep_dom == MEP_DOMAIN_INDUSTRIAL:
        st.info("🏭 **Chế độ MEP Nhà Công Nghiệp / Nhà Xưởng:** Dùng chung thông số quy mô dự án, sẵn sàng cấu hình nguồn 3 pha 380V, chiếu sáng và cấp thoát nước.")
    else:
        _render_structure_sync_gate(info, mep_in, ver)

    render_mep_step1_guide(mep_in)
    room_rev = int(st.session_state.get(f"_mep_room_rev_{ver}", 0))

    with st.expander("⚙️ Thông số Nguồn điện, Đất tiếp địa, Bơm/NLMT & Quy mô tổng thể", expanded=False):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        with c1:
            w_m = float(st.number_input("Bề rộng mặt tiền B (m)", 3.0, 40.0, float(mep_in.width_m), 0.5, key=f"mep_w_{ver}_{room_rev}", help="Chiều rộng công trình (m)."))
        with c2:
            l_m = float(st.number_input("Chiều sâu nhà L (m)", 6.0, 80.0, float(mep_in.length_m), 0.5, key=f"mep_l_{ver}_{room_rev}", help="Chiều dài sâu công trình (m)."))
        with c3:
            n_st_default = max(1, min(12, int(mep_in.num_stories)))
            n_st = int(st.number_input("Số tầng nổi (1–12)", 1, 12, n_st_default, 1, key=f"mep_nst_{ver}_{room_rev}", help="Số tầng nổi thiết kế MEP (hỗ trợ 1 đến 12 tầng)."))
        with c4:
            occ = int(st.number_input("Số người sử dụng", 2, 50, int(mep_in.occupants), 1, key=f"mep_occ_{ver}_{room_rev}", help="Căn cứ tính nhu cầu dùng nước ngày, bồn mái, NLMT & bể tự hoại 3 ngăn."))

        r2c1, r2c2, r2c3, r2c4 = st.columns(4, gap="medium")
        with r2c1:
            v_opts = ["auto", "1P", "3P"]
            v_lbl = {"auto": "Tự động (1P ≤12kW / 3P)", "1P": "Cố định 1 pha 220V", "3P": "Cố định 3 pha 380V"}
            v_mode = st.selectbox("Chế độ nguồn điện", v_opts, index=v_opts.index(mep_in.voltage_mode) if mep_in.voltage_mode in v_opts else 0, format_func=lambda k: v_lbl[k], key=f"mep_vmode_{ver}_{room_rev}", help="Tự động chuyển sang 3 pha 380V và cân pha L1–L3 khi phụ tải > 12 kW hoặc có thang máy.")
        with r2c2:
            rho_soil = float(st.number_input("Điện trở suất đất ρ (Ω·m)", 20.0, 500.0, float(mep_in.soil_resistivity_ohm_m), 10.0, key=f"mep_rho_{ver}_{room_rev}", help="Đất sét ẩm ~40–80 Ω·m; pha cát ~100–150 Ω·m; cát sỏi khô ~200–350 Ω·m."))
        with r2c3:
            has_bm = st.checkbox("Có Tầng hầm / Bán hầm", value=bool(mep_in.has_basement), key=f"mep_bm_{ver}_{room_rev}", help="Bổ sung chiếu sáng/ổ cắm hầm IP65 và tủ DB-Hầm.")
            has_ev = st.checkbox("Có Thang máy gia đình", value=bool(mep_in.has_elevator), key=f"mep_ev_{ver}_{room_rev}", help="Bổ sung lộ nguồn riêng 5.5 kW tại MSB và chuyển nguồn 3 pha.")
        with r2c4:
            has_solar = st.checkbox("Dùng Máy nước nóng NLMT", value=bool(mep_in.has_solar_water_heater), key=f"mep_solar_{ver}_{room_rev}", help="Thiết kế đồng bộ trục đứng nước nóng PPR PN20 từ máy NLMT mái.")
            has_boost = st.checkbox("Lắp Bơm tăng áp mái", value=bool(mep_in.has_booster_pump), key=f"mep_boost_{ver}_{room_rev}", help="Đảm bảo áp lực tự do tầng áp mái ≥ 7.0 m cột nước.")

        if st.button("✅ Áp dụng thông số tổng thể (Chế độ nhập độc lập)", type="primary", key=f"mep_apply_cfg_{ver}", help="Tạo lại mô hình MEP theo kích thước & số tầng nhập tay ở trên và chạy lại toàn bộ 14 cổng QA/QC."):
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
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()

    # ==========================================================================
    # THANH CHỌN TẦNG DẠNG DANH SÁCH THẢ XUỐNG (HIỆN ĐỦ TẤT CẢ CÁC TẦNG 1..N)
    # ==========================================================================
    story_opts, story_lbls = _get_mep_story_options(mep_in)
    n_rm_by_fl = {s: sum(1 for r in mep_in.rooms if r.story_index == s) for s in story_opts}
    fl_state_key = f"mep_s1_active_floor_{ver}"
    if fl_state_key not in st.session_state or int(st.session_state[fl_state_key]) not in story_opts:
        st.session_state[fl_state_key] = story_opts[0]
    cur_fl_val = int(st.session_state[fl_state_key])

    st.markdown(f"### 🏢 Chọn Tầng làm việc ({len(story_opts)} tầng — chỉ hiển thị phòng & thiết bị của tầng đang chọn)")
    q0, q1, q2, q3 = st.columns([1.45, 1.2, 1.25, 1.0], gap="small")
    with q0:
        active_fl = int(
            st.selectbox(
                "Tầng đang làm việc:",
                story_opts,
                index=story_opts.index(cur_fl_val),
                format_func=lambda s: f"{story_lbls[s]} ({n_rm_by_fl.get(s, 0)} phòng)",
                key=f"mep_fl_sel_{ver}_{len(story_opts)}_{room_rev}",
                help="Sổ danh sách chọn tầng làm việc (hiển thị đầy đủ toàn bộ các tầng nổi & tầng hầm của công trình).",
            )
        )
        st.session_state[fl_state_key] = active_fl

    active_fl_name = story_lbls[active_fl]
    fl_rooms = [r for r in mep_in.rooms if r.story_index == active_fl]

    with q1:
        other_fls = [s for s in story_opts if s != active_fl]
        if other_fls:
            src_fl = int(
                st.selectbox(
                    "Chép thiết bị từ tầng:",
                    other_fls,
                    format_func=lambda s: story_lbls[s],
                    key=f"mep_cp_fl_src_{ver}_{active_fl}_{len(story_opts)}",
                    help="Sao chép danh sách thiết bị điện–nước giữa các tầng có bố trí phòng tương đồng.",
                )
            )
        else:
            src_fl = None
    with q2:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if src_fl is not None and st.button(
            f"📋 Chép sang {active_fl_name}",
            width="stretch",
            key=f"mep_cp_fl_btn_{ver}_{active_fl}",
            help="Áp dụng danh mục thiết bị điện–nước từ tầng nguồn sang các phòng cùng chức năng ở tầng hiện tại.",
        ):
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
        with st.popover("➕ Thêm / Xóa phòng", width="stretch", help="Thêm phòng mới hoặc xóa bớt phòng ở tầng đang chọn."):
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
    # BỐ CỤC 2 CỘT SẠCH: TRÁI = PHÒNG TẦNG ĐANG CHỌN | PHẢI = THIẾT BỊ ĐIỆN & NƯỚC
    # (Đã bỏ hình mặt bằng Plotly dư thừa để tập trung tối đa cho đồ họa CAD 2D & 3D)
    # ==========================================================================
    col_rooms, col_devs = st.columns([1.0, 1.18], gap="medium")

    with col_rooms:
        st.markdown(f"**1. Danh sách Phòng thuộc {active_fl_name} ({len(fl_rooms)} phòng)**")
        if fl_rooms:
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
        else:
            st.info(f"Tầng {active_fl_name} hiện chưa có phòng (ô sàn đang để Trống). Hãy nhấn **➕ Thêm / Xóa phòng** ở trên để bổ sung phòng.")

    with col_devs:
        h2_l, h2_r = st.columns([1.45, 0.85], gap="small")
        with h2_l:
            st.markdown(f"**2. Chọn Thiết bị Điện & Nước theo phòng ({active_fl_name})**")
        with h2_r:
            with st.popover("➕ Thêm / Bớt TB mặc định", width="stretch", help="Tự nhập thêm thiết bị điện ngoài danh mục (tự động lưu làm mặc định hệ thống cho mọi dự án sau) hoặc xóa thiết bị tùy chỉnh."):
                st.caption("Thiết bị mới thêm sẽ tự động lưu mặc định hệ thống (`config/mep_custom_devices.json`).")
                nd_lbl = st.text_input("Tên thiết bị điện mới", value="", placeholder="VD: Máy sấy quần áo 2.2kW / Bơm lọc hồ cá 400W", key=f"mep_cdev_lbl_{ver}_{active_fl}", help="Nhập tên hiển thị cho thiết bị điện mới.")
                nd_grp = st.selectbox("Nhóm phân lộ CB", list(DEVICE_GROUP_LABELS.keys()), index=2, format_func=lambda g: DEVICE_GROUP_LABELS[g], key=f"mep_cdev_grp_{ver}_{active_fl}", help="Chọn nhóm chiếu sáng, ổ cắm, gia dụng chung lộ ổ cắm, hoặc thiết bị công suất lớn tách lộ CB riêng.")
                nd_c1, nd_c2 = st.columns(2, gap="small")
                with nd_c1:
                    nd_w = float(st.number_input("Công suất P (W)", 10.0, 15000.0, 1000.0, 50.0, key=f"mep_cdev_w_{ver}_{active_fl}", help="Công suất định mức của thiết bị (Watt)."))
                with nd_c2:
                    nd_z = float(st.number_input("Cao độ lắp Z (m)", 0.20, 3.00, 0.40, 0.05, key=f"mep_cdev_z_{ver}_{active_fl}", help="Cao độ lắp đặt mặc định so với mặt sàn ±0.00 (m)."))
                nd_rcbo = st.checkbox("Yêu cầu chống giật RCBO 30mA", value=False, key=f"mep_cdev_rcbo_{ver}_{active_fl}", help="Tích chọn nếu thiết bị lắp ở khu ẩm ướt hoặc bắt buộc bảo vệ chống dòng rò 30mA.")
                nd_note = st.text_input("Ghi chú kỹ thuật", value="", placeholder="VD: Lộ riêng dây 2.5mm²", key=f"mep_cdev_note_{ver}_{active_fl}", help="Ghi chú hiển thị trong bảng thiết bị.")
                if st.button("💾 Thêm & Lưu mặc định hệ thống", type="primary", width="stretch", key=f"mep_cdev_add_{ver}_{active_fl}", help="Thêm thiết bị vào bảng và tự động lưu làm mặc định hệ thống."):
                    if nd_lbl.strip():
                        add_custom_electrical_device(
                            label=nd_lbl.strip(),
                            group=nd_grp,
                            power_w=nd_w,
                            is_wet_rcbo=nd_rcbo,
                            mount_h_m=nd_z,
                            note=nd_note.strip(),
                        )
                        st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                        st.toast(f"✅ Đã thêm '{nd_lbl.strip()}' vào danh mục mặc định hệ thống!", icon="💾")
                        st.rerun()
                    else:
                        st.warning("Vui lòng nhập tên thiết bị trước khi lưu.")
                custom_keys = list_custom_device_keys()
                if custom_keys:
                    st.markdown("---")
                    del_dk = st.selectbox("Xóa thiết bị tùy chỉnh:", custom_keys, format_func=lambda k: MEP_ELECTRICAL_CATALOG[k].label, key=f"mep_cdev_del_sel_{ver}_{active_fl}", help="Chọn thiết bị do bạn tự thêm để gỡ khỏi danh mục mặc định.")
                    if st.button("🗑️ Xóa thiết bị đã chọn", width="stretch", key=f"mep_cdev_del_btn_{ver}_{active_fl}", help="Xóa thiết bị tùy chỉnh khỏi danh mục mặc định hệ thống và gỡ khỏi các phòng."):
                        if remove_custom_electrical_device(del_dk):
                            for r_all in mep_in.rooms:
                                if isinstance(r_all.electrical_devices, dict):
                                    r_all.electrical_devices.pop(del_dk, None)
                            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                            st.session_state.pop(f"_mep_result_sig_{ver}", None)
                            st.rerun()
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
                height=265,
                disabled=["Thiết bị điện", "P (W)", "RCBO 30mA", "Ghi chú"],
                column_config={
                    "Sử dụng": st.column_config.CheckboxColumn(width="small", help="Tích chọn nếu phòng này có sử dụng thiết bị tương ứng."),
                    "Số lượng": st.column_config.NumberColumn(min_value=0, max_value=20, step=1, width="small", help="Số lượng bộ thiết bị trong phòng (nếu tích Sử dụng và để 0, hệ thống tự tính là 1)."),
                },
            )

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

    # ==========================================================================
    # BỘ BIÊN TẬP CAD 2D & 3D TƯƠNG TÁC TRỰC TIẾP (MẶT BẰNG • MẶT CẮT • 3D WEBGL)
    # ==========================================================================
    st.markdown("---")
    render_zone_header(
        f"3. Bố trí Trực quan Ổ cắm, Công tắc, Đèn & Tủ DB — CAD 2D & 3D Tương tác ({active_fl_name})",
        "mixed",
        "Hỗ trợ 3 chế độ đồng bộ trực tiếp: Mặt bằng 2D (Wall Snap & Xoay ngang), Mặt cắt Tường 2D (kéo cao độ Z) và 3D Tương tác WebGL (click chọn, kéo di chuyển, chỉnh X/Y/Z & đặt mới trực tiếp trên mô hình 3D).",
    )
    # Lựa chọn phương án đi dây Ổ cắm (Đi lên trần / Đi xuống sàn) — Riêng hệ Chiếu sáng luôn đi lên trần
    cur_sock_mode = str(getattr(mep_in, "socket_routing_mode", "ceiling") or "ceiling")
    if cur_sock_mode not in ("ceiling", "floor"):
        cur_sock_mode = "ceiling"
    rm_c1, rm_c2 = st.columns([1.45, 1.55], gap="medium")
    with rm_c1:
        new_sock_mode = str(
            st.radio(
                "🔀 Phương án đi ống dây hệ thống Ổ cắm (Đèn chiếu sáng luôn đi lên trần):",
                options=["ceiling", "floor"],
                index=0 if cur_sock_mode == "ceiling" else 1,
                horizontal=True,
                format_func=lambda m: "⬆️ Ổ cắm đi lên trần" if m == "ceiling" else "⬇️ Ổ cắm đi xuống sàn (âm sàn)",
                key=f"mep_sock_route_mode_{ver}_{active_fl}_{room_rev}",
                help="Tách riêng 2 hệ thống: Chiếu sáng (Đèn + Công tắc) luôn đi âm trần; Ổ cắm & tải thấp có thể chọn đi lên trần hoặc đi âm sàn. Tự động cập nhật chiều dài ống/dây 3D & BOQ.",
            )
        )
        if new_sock_mode != cur_sock_mode:
            mep_in.socket_routing_mode = new_sock_mode
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()
    with rm_c2:
        st.caption(
            "⚡ **Nguyên tắc phân nhánh theo từng CB Tủ DB:** Mỗi lộ CB trên tủ tầng (CB Chiếu sáng, CB Ổ cắm thường, CB Ổ cắm ẩm RCBO, CB Máy lạnh riêng từng phòng, CB Bếp từ / Nóng lạnh...) tẻ thành đường ống nhánh độc lập đúng loại thiết bị."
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
    from core.mep.mep_circuit_routing import build_story_cb_routing

    cb_info = build_story_cb_routing(mep_in, full_res.electrical, active_fl, cur_pl, socket_routing_mode=cur_sock_mode)
    if cb_info["breakers"]:
        with st.expander(f"📋 Danh sách nhánh ống dây xuất phát từ từng CB — {cb_info['panel_id']} ({len(cb_info['breakers'])} lộ CB)", expanded=False):
            cb_df = pd.DataFrame(
                [
                    {
                        "Mã CB": b["circuit_id"],
                        "Hệ / Công năng lộ": b["description"],
                        "Khí cụ bảo vệ": b["breaker_spec"],
                        "Cáp & Ống": f"{b['cable_spec']} (PVC D{b['conduit_mm']})",
                        "Phương án đi dây": b["route_plane_vn"],
                        "Số thiết bị": b["device_count"],
                        "Dài ống nhánh (m)": b["conduit_length_m"],
                    }
                    for b in cb_info["breakers"]
                ]
            )
            st.dataframe(cb_df, width="stretch", hide_index=True)

    return mep_in
