"""Trang phân hệ Nhánh 3 — Thiết kế MEP (Điện & Cấp thoát nước) quy trình 6 bước chuẩn QCVN/TCVN.

Đợt 77B:
- Đưa bản vẽ 2D & mô hình 3D trực tiếp vào từng bước thiết kế riêng (Công năng, Điện, Cấp nước, Thoát nước).
- Cho phép chỉnh sửa trực tiếp chức năng từng phòng, thiết bị lớn, thiết bị vệ sinh và thêm/xóa phòng ở Bước 1.
- Tích hợp Bảng thống kê Thiết bị Điện theo từng phòng, Hướng dẫn & Thuyết minh chuẩn TCVN/QCVN,
  cùng bộ Sơ đồ Đấu nối Đặc biệt 2D & 3D (Công tắc cầu thang, Bồn mái–Bơm–2 Phao–NLMT, RCBO 30mA).
"""

from __future__ import annotations

from typing import Dict, List

import pandas as pd
import streamlit as st

from core.mep import (
    MEPProjectInput,
    build_mep_input_from_project,
    build_mep_input_standalone,
    run_full_mep_design,
    summarize_mep_kpi,
)
from core.mep.mep_models import MEPRoomSpec
from core.mep.mep_plumbing_models import MEPFullDesignResult
from core.project_profile import MEP_WORKFLOW_MODULES
from models.project_model import ProjectInfo
from ui.components.mep_3d_viewer import plot_mep_3d_overlay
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
    "1. Công năng & Phòng",
    "2. Thiết kế Điện",
    "3. Cấp nước & Bơm",
    "4. Thoát nước & Bể",
    "5. Đấu nối & 3D Tổng",
    "6. BOQ & Hồ sơ",
]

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
            help="Chọn tầng cần xem bản vẽ mặt bằng 2D chi tiết cho hạng mục đang thiết kế.",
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


def _render_step1_setup(info: ProjectInfo, mep_in: MEPProjectInput, ver: int) -> MEPProjectInput:
    render_zone_header(
        "Bước 1 — Quy mô, Chọn chức năng từng Phòng & Hộp kỹ thuật MEP",
        "input",
        "Kế thừa 1 chạm từ Dự án Kết cấu hoặc chỉnh sửa trực tiếp công năng từng phòng, thiết bị điện–nước và xem ngay mặt bằng 2D.",
    )
    render_mep_step1_guide(mep_in)

    src_c1, src_c2 = st.columns([1.2, 1.8], gap="medium")
    with src_c1:
        if st.button(
            "🔄 Kế thừa 1 chạm từ Dự án Kết cấu hiện tại",
            type="primary",
            width="stretch",
            key=f"mep_inherit_struct_{ver}",
            help="Đọc lưới trục X–Y, chiều cao tầng, ô cầu thang, tầng hầm và thang máy từ Hồ sơ Kết cấu hiện tại (không làm ảnh hưởng chữ ký FEM).",
        ):
            new_in = build_mep_input_from_project(info)
            st.session_state[f"_mep_input_{ver}"] = new_in
            st.session_state[f"_mep_room_rev_{ver}"] = int(st.session_state.get(f"_mep_room_rev_{ver}", 0)) + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()
    with src_c2:
        st.info(
            f"Nguồn dữ liệu hiện tại: **{'Kế thừa từ Kết cấu' if mep_in.source_mode == 'from_structure' else 'Nhập độc lập MEP'}** • "
            f"{mep_in.width_m:.1f}×{mep_in.length_m:.1f}m • {mep_in.num_stories} tầng nổi ({mep_in.total_floor_area_m2:,.1f} m² • {len(mep_in.rooms)} phòng)"
        )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        with c1:
            w_m = float(
                st.number_input(
                    "Bề rộng mặt tiền B (m)",
                    min_value=3.0,
                    max_value=20.0,
                    value=float(mep_in.width_m),
                    step=0.5,
                    key=f"mep_w_{ver}",
                    help="Chiều rộng mặt tiền lô đất xây dựng (m).",
                )
            )
        with c2:
            l_m = float(
                st.number_input(
                    "Chiều sâu nhà L (m)",
                    min_value=6.0,
                    max_value=40.0,
                    value=float(mep_in.length_m),
                    step=0.5,
                    key=f"mep_l_{ver}",
                    help="Chiều dài sâu của mặt bằng xây dựng (m).",
                )
            )
        with c3:
            n_st = int(
                st.number_input(
                    "Số tầng nổi (1–7)",
                    min_value=1,
                    max_value=7,
                    value=int(mep_in.num_stories),
                    step=1,
                    key=f"mep_nst_{ver}",
                    help="Số tầng nổi của nhà phố / biệt thự.",
                )
            )
        with c4:
            occ = int(
                st.number_input(
                    "Số người sử dụng",
                    min_value=2,
                    max_value=25,
                    value=int(mep_in.occupants),
                    step=1,
                    key=f"mep_occ_{ver}",
                    help="Căn cứ tính nhu cầu dùng nước ngày (200 L/người·ngày), bồn mái, NLMT và bể tự hoại 3 ngăn.",
                )
            )

        r2c1, r2c2, r2c3, r2c4 = st.columns(4, gap="medium")
        with r2c1:
            v_opts = ["auto", "1P", "3P"]
            v_lbl = {"auto": "Tự động (1P ≤12kW / 3P)", "1P": "Cố định 1 pha 220V", "3P": "Cố định 3 pha 380V"}
            v_mode = st.selectbox(
                "Chế độ nguồn điện",
                v_opts,
                index=v_opts.index(mep_in.voltage_mode) if mep_in.voltage_mode in v_opts else 0,
                format_func=lambda k: v_lbl[k],
                key=f"mep_vmode_{ver}",
                help="Tự động chuyển sang 3 pha 380V và cân pha L1-L2-L3 khi phụ tải tính toán > 12 kW hoặc có thang máy.",
            )
        with r2c2:
            rho_soil = float(
                st.number_input(
                    "Điện trở suất đất ρ (Ω·m)",
                    min_value=20.0,
                    max_value=500.0,
                    value=float(mep_in.soil_resistivity_ohm_m),
                    step=10.0,
                    key=f"mep_rho_{ver}",
                    help="Đất sét ẩm ~40–80 Ω·m; đất pha cát ~100–150 Ω·m; đất cát sỏi khô ~200–350 Ω·m (tự kích hoạt GEM nếu cao).",
                )
            )
        with r2c3:
            has_bm = st.checkbox(
                "Có Tầng hầm / Bán hầm",
                value=bool(mep_in.has_basement),
                key=f"mep_bm_{ver}",
                help="Bổ sung chiếu sáng/ổ cắm hầm chống ẩm IP65, tủ DB-Hầm và điều chỉnh cao độ cột áp bơm.",
            )
            has_ev = st.checkbox(
                "Có Thang máy gia đình",
                value=bool(mep_in.has_elevator),
                key=f"mep_ev_{ver}",
                help="Tự bổ sung lộ cấp nguồn riêng 5.5 kW tại MSB và chuyển nguồn 3 pha 380V.",
            )
        with r2c4:
            has_solar = st.checkbox(
                "Dùng Máy nước nóng NLMT",
                value=bool(mep_in.has_solar_water_heater),
                key=f"mep_solar_{ver}",
                help="Thiết kế đồng bộ đường ống nước nóng PPR PN20 trục đứng từ máy năng lượng mặt trời mái.",
            )
            has_boost = st.checkbox(
                "Lắp Bơm tăng áp mái",
                value=bool(mep_in.has_booster_pump),
                key=f"mep_boost_{ver}",
                help="Đảm bảo áp lực tự do tầng áp mái ≥ 7.0 m cột nước cho vòi sen và máy giặt.",
            )

        if st.button(
            "✅ Áp dụng & Tính đồng bộ toàn bộ hệ thống MEP",
            type="primary",
            key=f"mep_apply_cfg_{ver}",
            help="Cập nhật cấu hình tổng thể, sinh lại bố cục phòng mẫu theo quy mô mới và chạy lại toàn bộ 14 cổng kiểm tra Điện – Cấp thoát nước – BOQ.",
        ):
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

    # BẢNG CHỈNH SỬA TRỰC TIẾP CHỨC NĂNG PHÒNG & THIẾT BỊ + MẶT BẰNG 2D PHÂN KHU
    st.markdown("### 🏠 Bảng Chọn Chức năng từng Phòng & Thiết bị Điện–Nước (tương tác)")
    room_rev = int(st.session_state.get(f"_mep_room_rev_{ver}", 0))
    room_rows: List[Dict[str, object]] = []
    for r in mep_in.rooms:
        fx = r.fixtures or {}
        room_rows.append(
            {
                "Tầng": r.story_name,
                "Mã phòng": r.room_id,
                "Tên phòng": r.label,
                "Chức năng phòng": ROOM_TYPE_LABELS.get(r.room_type, "Phòng khách"),
                "S (m²)": r.area_m2,
                "Ẩm ướt (RCBO)": bool(r.is_wet_zone),
                "ĐHKK (BTU)": int(r.ac_btu) if (r.has_ac and int(r.ac_btu) in _AC_BTU_OPTS) else 0,
                "Bếp từ": bool(r.has_induction_cooker),
                "Nóng lạnh": bool(r.has_water_heater),
                "Máy giặt": bool(r.has_washing_machine),
                "Bồn cầu": int(fx.get("wc", 0)),
                "Lavabo": int(fx.get("lavabo", 0)),
                "Sen tắm": int(fx.get("shower", 0)),
                "Chậu bếp": int(fx.get("kitchen_sink", 0)),
            }
        )

    edited_rooms = st.data_editor(
        pd.DataFrame(room_rows),
        key=f"mep_room_editor_{ver}_{room_rev}",
        hide_index=True,
        width="stretch",
        disabled=["Tầng", "Mã phòng", "S (m²)"],
        column_config={
            "Chức năng phòng": st.column_config.SelectboxColumn(
                "Chức năng phòng",
                options=list(ROOM_TYPE_LABELS.values()),
                help="Chọn đúng chức năng phòng để hệ thống tự áp tiêu chuẩn độ rọi TCVN 7114, ổ cắm và vùng ẩm ướt QCVN 12.",
            ),
            "Ẩm ướt (RCBO)": st.column_config.CheckboxColumn(help="Bắt buộc bảo vệ lộ bằng RCBO 30mA theo QCVN 12:2014."),
            "ĐHKK (BTU)": st.column_config.SelectboxColumn(options=_AC_BTU_OPTS, help="Công suất điều hòa cục bộ (0 = không lắp điều hòa)."),
            "Bếp từ": st.column_config.CheckboxColumn(help="Tự tạo lộ riêng 3.5 kW, CB 20A, cáp 4.0 mm²."),
            "Nóng lạnh": st.column_config.CheckboxColumn(help="Tự tạo lộ bình nóng lạnh 2.5 kW qua RCBO 30mA."),
            "Máy giặt": st.column_config.CheckboxColumn(help="Tự tạo lộ máy giặt 2.0 kW qua RCBO 30mA + điểm cấp/thoát nước."),
            "Bồn cầu": st.column_config.NumberColumn(min_value=0, max_value=4, step=1),
            "Lavabo": st.column_config.NumberColumn(min_value=0, max_value=4, step=1),
            "Sen tắm": st.column_config.NumberColumn(min_value=0, max_value=4, step=1),
            "Chậu bếp": st.column_config.NumberColumn(min_value=0, max_value=3, step=1),
        },
    )

    eb1, eb2 = st.columns([1.4, 1.6], gap="medium")
    with eb1:
        if st.button(
            "💾 Lưu bảng Chức năng phòng & Tính lại MEP",
            type="primary",
            width="stretch",
            key=f"mep_save_rooms_{ver}",
            help="Áp dụng toàn bộ thay đổi chức năng phòng, điều hòa, thiết bị bếp/WC và tự động tính lại Điện, Cấp thoát nước, Sơ đồ và BOQ.",
        ):
            for idx, row in edited_rooms.iterrows():
                if idx < len(mep_in.rooms):
                    rm = mep_in.rooms[idx]
                    rm.label = str(row["Tên phòng"] or rm.label)
                    rm.room_type = ROOM_TYPE_FROM_LABEL.get(str(row["Chức năng phòng"]), rm.room_type)
                    rm.is_wet_zone = bool(row["Ẩm ướt (RCBO)"]) or (rm.room_type in ("wc", "kitchen", "balcony", "rooftop", "basement_garage"))
                    btu_val = int(row["ĐHKK (BTU)"] or 0)
                    rm.ac_btu = btu_val
                    rm.has_ac = btu_val > 0
                    rm.has_induction_cooker = bool(row["Bếp từ"])
                    rm.has_water_heater = bool(row["Nóng lạnh"])
                    rm.has_washing_machine = bool(row["Máy giặt"])
                    new_fx = dict(rm.fixtures or {})
                    for k_fx, col_fx in [("wc", "Bồn cầu"), ("lavabo", "Lavabo"), ("shower", "Sen tắm"), ("kitchen_sink", "Chậu bếp")]:
                        v_fx = int(row[col_fx] or 0)
                        if v_fx > 0:
                            new_fx[k_fx] = v_fx
                        else:
                            new_fx.pop(k_fx, None)
                    if rm.has_washing_machine:
                        new_fx["washing_machine"] = max(1, int(new_fx.get("washing_machine", 1)))
                    else:
                        new_fx.pop("washing_machine", None)
                    rm.fixtures = new_fx
            st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
            st.session_state.pop(f"_mep_result_sig_{ver}", None)
            st.rerun()
    with eb2:
        with st.expander("➕ Thêm phòng mới hoặc Xóa phòng", expanded=False):
            story_opts = sorted({r.story_index for r in mep_in.rooms}) or [0]
            story_lbls = {s: next((r.story_name for r in mep_in.rooms if r.story_index == s), f"Tầng {s + 1}") for s in story_opts}
            a1, a2, a3 = st.columns(3, gap="small")
            add_st = int(a1.selectbox("Tầng đặt phòng", story_opts, format_func=lambda s: story_lbls[s], key=f"mep_add_st_{ver}", help="Chọn tầng muốn bổ sung thêm phòng mới."))
            add_type_lbl = a2.selectbox("Chức năng", list(ROOM_TYPE_LABELS.values()), key=f"mep_add_tp_{ver}", help="Loại phòng mới cần thêm.")
            add_name = a3.text_input("Tên phòng mới", value="Phòng bổ sung", key=f"mep_add_nm_{ver}", help="Tên hiển thị của phòng trên bản vẽ và bảng tính.")
            b_add, b_del = st.columns(2, gap="small")
            with b_add:
                if st.button("➕ Thêm phòng vào tầng này", width="stretch", key=f"mep_btn_add_rm_{ver}", help="Thêm 1 phòng mới vào cuối danh sách và tính lại hệ thống MEP."):
                    rtype = ROOM_TYPE_FROM_LABEL.get(add_type_lbl, "study")
                    new_id = f"T{add_st + 1}-R{len(mep_in.rooms) + 1}" if add_st >= 0 else f"BM-R{len(mep_in.rooms) + 1}"
                    is_wet = rtype in ("wc", "kitchen", "balcony", "rooftop", "basement_garage")
                    mep_in.rooms.append(
                        MEPRoomSpec(
                            room_id=new_id,
                            story_index=add_st,
                            story_name=story_lbls[add_st],
                            room_type=rtype,
                            label=add_name.strip() or add_type_lbl,
                            x0_m=0.0,
                            y0_m=round(mep_in.length_m * 0.65, 2),
                            x1_m=round(mep_in.width_m * 0.5, 2),
                            y1_m=round(mep_in.length_m, 2),
                            ceiling_h_m=2.8,
                            has_ac=(rtype in ("living", "bedroom", "study")),
                            ac_btu=9000 if rtype in ("living", "bedroom", "study") else 0,
                            is_wet_zone=is_wet,
                            fixtures={"wc": 1, "lavabo": 1, "floor_drain": 1} if rtype == "wc" else {},
                        )
                    )
                    st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                    st.session_state.pop(f"_mep_result_sig_{ver}", None)
                    st.rerun()
            with b_del:
                del_id = st.selectbox("Chọn phòng để xóa", [r.room_id for r in mep_in.rooms], key=f"mep_del_sel_{ver}", help="Chọn mã phòng cần gỡ bỏ (giữ lại tối thiểu 1 phòng).")
                if len(mep_in.rooms) > 1 and st.button("🗑️ Xóa phòng đã chọn", width="stretch", key=f"mep_btn_del_rm_{ver}", help="Xóa phòng đang chọn khỏi mô hình MEP và tính lại."):
                    mep_in.rooms = [r for r in mep_in.rooms if r.room_id != del_id]
                    st.session_state[f"_mep_room_rev_{ver}"] = room_rev + 1
                    st.session_state.pop(f"_mep_result_sig_{ver}", None)
                    st.rerun()

    st.markdown("---")
    sel_st1 = _story_selector(mep_in, key=f"mep_s1_story_{ver}", label="Chọn tầng xem Mặt bằng Phân khu Công năng 2D:")
    st.plotly_chart(plot_room_zoning_floor_plan(mep_in, sel_st1), width="stretch", key=f"mep_s1_plan_{ver}_{sel_st1}_{room_rev}")
    return mep_in


def _render_step2_electrical(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    elec = full_res.electrical
    render_zone_header(
        "Bước 2 — Thiết kế Hệ thống Điện, Bảng Thiết bị & Sơ đồ 2D/3D trực tiếp",
        "auto",
        "Chiếu sáng Lumen, Bảng thiết bị điện theo phòng, Sơ đồ nguyên lý SLD, Mặt bằng 2D, Đấu nối công tắc cầu thang/RCBO & 3D Điện.",
    )
    k1, k2, k3, k4, k5 = st.columns(5, gap="small")
    k1.metric("Nguồn & MSB", f"{elec.phase_mode} • {elec.msb_panel.main_in_a}A")
    k2.metric("Công suất tính toán", f"{elec.total_p_calc_kw:.2f} kW")
    k3.metric("Lệch pha L1–L3", f"{elec.phase_imbalance_pct:.1f}%")
    k4.metric("Max sụt áp ΔU", f"{max(elec.max_total_vdrop_lighting_pct, elec.max_total_vdrop_power_pct):.2f}%")
    k5.metric("Điện trở nối đất", f"{elec.grounding.r_ground_ohm:.2f} Ω")

    t_eq, t_light, t_sld, t_wire, t_3d, t_guide = st.tabs(
        [
            "🔌 1. Bảng Thiết bị & MB Ổ cắm 2D",
            "💡 2. Chiếu sáng & MB Đèn 2D",
            "⚡ 3. Sơ đồ SLD & Bảng Tủ MSB/DB",
            "🔀 4. Đấu nối Cầu thang & RCBO (2D/3D)",
            "🛡️ 5. Tiếp địa, Trục đứng & 3D Điện",
            "📖 6. Hướng dẫn & Thuyết minh (TCVN)",
        ]
    )

    with t_eq:
        st.markdown("**Bảng thống kê Thiết bị Điện chi tiết theo từng phòng**")
        df_eq = build_electrical_equipment_schedule_df(full_res)
        st.dataframe(df_eq, width="stretch", hide_index=True)
        sel_st_p = _story_selector(mep_in, key=f"mep_s2_pow_story_{ver}", label="Chọn tầng xem Mặt bằng Ổ cắm & Điều hòa 2D:")
        st.plotly_chart(plot_power_sockets_floor_plan(mep_in, elec, sel_st_p), width="stretch", key=f"mep_s2_pow_fig_{ver}_{sel_st_p}")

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
        st.plotly_chart(plot_lighting_floor_plan(mep_in, elec, sel_st_l), width="stretch", key=f"mep_s2_lgt_fig_{ver}_{sel_st_l}")

    with t_sld:
        st.plotly_chart(plot_electrical_sld(elec), width="stretch", key=f"mep_s2_sld_fig_{ver}")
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

    with t_wire:
        sw_mode = st.radio(
            "Chọn sơ đồ đấu nối mạch Công tắc Cầu thang:",
            ["2way", "3way"],
            horizontal=True,
            format_func=lambda m: "🔀 Công tắc đảo chiều (2 vị trí — 2 công tắc 3 cực)" if m == "2way" else "🔀 Công tắc trung gian (3 vị trí — 2 công tắc 3 cực + 1 trung gian 4 cực)",
            key=f"mep_s2_sw_mode_{ver}",
            help="Chuyển đổi giữa mạch đảo chiều 2 tầng (2 công tắc 3 cực) và mạch trung gian 3 tầng trở lên (bổ sung công tắc trung gian 4 cực).",
        )
        wc1, wc2 = st.columns([1.25, 1.0], gap="medium")
        with wc1:
            st.plotly_chart(plot_stair_switch_wiring_2d(mode=sw_mode), width="stretch", key=f"mep_s2_sw2d_{ver}_{sw_mode}")
        with wc2:
            st.plotly_chart(plot_stair_switch_wiring_3d(num_stories=max(3 if sw_mode == "3way" else 2, mep_in.num_stories)), width="stretch", key=f"mep_s2_sw3d_{ver}_{sw_mode}")
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s2_rcbo2d_{ver}")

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
            st.plotly_chart(plot_electrical_riser_and_grounding(mep_in, elec), width="stretch", key=f"mep_s2_riser_{ver}")
        with c_3d:
            st.plotly_chart(
                plot_mep_3d_overlay(full_res, show_structure=True, show_electrical=True, show_water=False, show_drainage=False),
                width="stretch",
                key=f"mep_s2_3d_el_{ver}",
            )

    with t_guide:
        render_mep_electrical_guide(full_res)


def _render_step3_water(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    ws = full_res.water_supply
    render_zone_header(
        "Bước 3 — Thiết kế Cấp nước Lạnh, Nóng NLMT, Đấu nối Bồn mái–Bơm & Sơ đồ 2D/3D",
        "auto",
        "Thủy lực ống PPR Hazen-Williams, Mặt bằng cấp nước 2D từng tầng, Sơ đồ đấu Bồn mái–Bơm–2 Phao–NLMT (2D & 3D) và Thuyết minh TCVN 4513.",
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
        st.plotly_chart(plot_water_supply_floor_plan(mep_in, ws, sel_st_w), width="stretch", key=f"mep_s3_wplan_{ver}_{sel_st_w}")

    with t_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(ws, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s3_pump2d_{ver}",
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, ws), width="stretch", key=f"mep_s3_pump3d_{ver}")

    with t_3d:
        c_r, c_3d = st.columns([1.05, 1.0], gap="medium")
        with c_r:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, ws, full_res.drainage), width="stretch", key=f"mep_s3_riser_{ver}")
        with c_3d:
            st.plotly_chart(
                plot_mep_3d_overlay(full_res, show_structure=True, show_electrical=False, show_water=True, show_drainage=False),
                width="stretch",
                key=f"mep_s3_3d_w_{ver}",
            )

    with t_guide:
        render_mep_water_guide(full_res)


def _render_step4_drainage(full_res: MEPFullDesignResult, ver: int) -> None:
    mep_in = full_res.mep_input
    dr = full_res.drainage
    sp = dr.septic_tank
    render_zone_header(
        "Bước 4 — Thiết kế Thoát nước Đen/Xám/Mưa, Bể tự hoại 3 ngăn & Sơ đồ 2D/3D",
        "auto",
        "Giải Manning dòng chảy không đầy (h/D ≤ 0.60, v ≥ 0.70 m/s), Mặt bằng thoát nước 2D từng tầng, Chi tiết Bể 3 ngăn & 3D Thoát nước.",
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
        st.plotly_chart(plot_drainage_floor_plan(mep_in, dr, sel_st_d), width="stretch", key=f"mep_s4_dplan_{ver}_{sel_st_d}")

    with t_sep:
        c_s1, c_s2 = st.columns([1.05, 1.0], gap="medium")
        with c_s1:
            st.plotly_chart(plot_septic_tank_detail(sp), width="stretch", key=f"mep_s4_septic_{ver}")
        with c_s2:
            st.plotly_chart(plot_plumbing_riser_diagram(mep_in, full_res.water_supply, dr), width="stretch", key=f"mep_s4_riser_{ver}")

    with t_3d:
        st.plotly_chart(
            plot_mep_3d_overlay(full_res, show_structure=True, show_electrical=False, show_water=False, show_drainage=True),
            width="stretch",
            key=f"mep_s4_3d_d_{ver}",
        )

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
        o1, o2, o3, o4 = st.columns(4)
        sh_st = o1.checkbox("Khung Kết cấu mờ", value=True, key=f"mep_3d_st_{ver}", help="Hiển thị khung cột, dầm, sàn Kết cấu để kiểm tra giao cắt không gian.")
        sh_el = o2.checkbox("Hệ thống Điện", value=True, key=f"mep_3d_el_{ver}", help="Hiển thị tủ MSB/DB, trục cáp điện đứng và đèn LED trần.")
        sh_wa = o3.checkbox("Hệ thống Cấp nước", value=True, key=f"mep_3d_wa_{ver}", help="Hiển thị bể ngầm, bồn mái, NLMT và trục đứng nước lạnh/nóng.")
        sh_dr = o4.checkbox("Hệ thống Thoát nước", value=True, key=f"mep_3d_dr_{ver}", help="Hiển thị trục thoát đen/xám/mưa và bể tự hoại 3 ngăn.")
        st.plotly_chart(
            plot_mep_3d_overlay(full_res, show_structure=sh_st, show_electrical=sh_el, show_water=sh_wa, show_drainage=sh_dr),
            width="stretch",
            key=f"mep_s5_3d_all_{ver}",
        )
    with tab_sw:
        c1, c2 = st.columns(2, gap="medium")
        with c1:
            st.plotly_chart(plot_stair_switch_wiring_2d("2way"), width="stretch", key=f"mep_s5_sw2_{ver}")
        with c2:
            st.plotly_chart(plot_stair_switch_wiring_2d("3way"), width="stretch", key=f"mep_s5_sw3_{ver}")
        st.plotly_chart(plot_stair_switch_wiring_3d(mep_in.num_stories), width="stretch", key=f"mep_s5_sw3d_{ver}")
    with tab_pump:
        st.plotly_chart(
            plot_roof_tank_pump_solar_2d(full_res.water_supply, has_solar=mep_in.has_solar_water_heater, has_booster=mep_in.has_booster_pump),
            width="stretch",
            key=f"mep_s5_pump2d_{ver}",
        )
        st.plotly_chart(plot_roof_tank_pump_3d(mep_in, full_res.water_supply), width="stretch", key=f"mep_s5_pump3d_{ver}")
    with tab_rcbo:
        st.plotly_chart(plot_wet_zone_rcbo_wiring_2d(), width="stretch", key=f"mep_s5_rcbo_{ver}")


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
            help="Tải bộ bản vẽ MEP AutoCAD (.dxf) phân lớp Layer chuẩn: SLD, Chiếu sáng/Ổ cắm, Cấp–Thoát nước, Trục đứng & Bể phốt 3 ngăn.",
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
    """Điểm vào chính của Nhánh 3 — Thiết kế MEP (Điện & Cấp thoát nước)."""
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))

    mep_in = _get_or_init_mep_input(info, ver)
    full_res = _get_or_run_mep_result(mep_in, ver)

    st.title("⚡💧 Thiết kế MEP — Điện & Cấp thoát nước")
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
        _render_step1_setup(info, mep_in, ver)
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
