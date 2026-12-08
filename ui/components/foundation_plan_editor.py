"""Giao diện chỉnh sửa tương tác Mặt bằng Móng 2D."""

import copy
import math
from typing import Any, Dict, List, Tuple
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header

from ui.components.foundation_plan_layout import (
    _PLOTLY_CFG,
    _ORIENT_FOOTING,
    _ORIENT_PILE,
    _STRIP_DIR_OPTS,
)

from ui.components.foundation_plan_layout import (
    get_grid_coords_and_labels,
    calc_auto_pile_cap_dims,
    auto_align_foundations_from_columns,
    build_default_foundation_layout,
    ensure_foundation_layout,
    flip_all_orientations,
)

from ui.components.foundation_plan_plot import (
    plot_foundation_plan_2d,
)


def render_foundation_plan_editor(info: ProjectInfo, ver: int) -> None:
    """Giao diện hoàn chỉnh thiết kế & điều chỉnh Mặt bằng Móng 2D đặt trong Tab Địa chất & Móng."""
    layout = ensure_foundation_layout(info)
    ft = str(info.soil.foundation_type)
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"
    rev_key = f"fnd_plan_rev_{ver}"
    if rev_key not in st.session_state:
        st.session_state[rev_key] = 0
    rev = st.session_state[rev_key]

    st.divider()
    render_zone_header(
        f"Mặt bằng Móng 2D tương tác — {ft} (Điều chỉnh hướng, vị trí & lệch tâm)",
        "mixed",
        "Tự động đồng bộ lưới trục chuẩn • Hỗ trợ xoay hướng móng, dịch tâm tránh lấn ranh đất nhà phố & lưu kèm file dự án",
    )

    # Hàng nút thao tác nhanh
    tb1, tb2, tb3, tb4, tb5 = st.columns([1.25, 1.35, 1.15, 1.15, 1.10], gap="small")
    with tb1:
        if st.button("🏛️ Căn theo vị trí cột", key=f"fnd_auto_align_{ver}", width="stretch", type="primary", help='Thực hiện thao tác: Căn theo vị trí cột.'):
            auto_align_foundations_from_columns(info, layout, force_non_concentric=True)
            st.session_state[rev_key] += 1
            st.rerun()
    with tb2:
        if st.button("🧭 Đảo hướng toàn bộ (X↔Y)", key=f"fnd_flip_all_{ver}", width="stretch", help='Thực hiện thao tác: Đảo hướng toàn bộ (X↔Y).'):
            flip_all_orientations(info, layout)
            st.session_state[rev_key] += 1
            st.rerun()
    with tb3:
        if st.button("📐 Đặt đồng tâm (e=0)", key=f"fnd_center_all_{ver}", width="stretch", help='Thực hiện thao tác: Đặt đồng tâm (e=0).'):
            if is_strip:
                for stp in layout.get("strips", []):
                    stp["concentric"] = True
                    stp["ecc_m"] = 0.0
            else:
                for it in layout.get("items", []):
                    it["concentric"] = True
                    it["ecc_x_m"] = 0.0
                    it["ecc_y_m"] = 0.0
            st.session_state[rev_key] += 1
            st.rerun()
    with tb4:
        if st.button("🔄 Tạo lại mặc định", key=f"fnd_reset_def_{ver}", width="stretch", help='Thực hiện chức năng: Tạo lại mặc định.'):
            info.soil.foundation_layout = build_default_foundation_layout(info, strip_direction=layout.get("strip_direction", "Y"))
            st.session_state[rev_key] += 1
            st.rerun()
    with tb5:
        bg_opts = ["⬛ Nền Đen (AutoCAD)", "⬜ Nền Trắng"]
        bg_idx = 0 if st.session_state.get("plan_dark_bg", True) else 1
        chosen_bg = st.selectbox(
            "Nền bản vẽ",
            bg_opts,
            index=bg_idx,
            label_visibility="collapsed",
            key=f"fnd_bg_sel_{ver}", help="Chuyển nền bản vẽ 2D giữa nền đen phong cách AutoCAD và nền trắng phù hợp in ấn thuyết minh."
        )
        st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")

    col_ctrl, col_plot = st.columns([1.05, 1.35], gap="medium")

    # Vùng giữ chỗ để render biểu đồ 2D SAU khi mọi nút chỉnh sửa & bảng cập nhật xong (0 độ trễ)
    with col_plot:
        chart_slot = st.empty()
        warn_slot = st.empty()
        kpi_slot = st.empty()

    highlight_uid = None

    with col_ctrl:
        # 1. Thiết lập chung mặt bằng móng
        with st.container(border=True):
            st.markdown("**⚙️ Thiết lập chung bản vẽ mặt bằng móng**")
            if is_strip:
                sdir_keys = list(_STRIP_DIR_OPTS.keys())
                cur_sdir = layout.get("strip_direction", "Y")
                new_sdir = st.selectbox(
                    "✍️ Hướng hệ móng băng chính",
                    sdir_keys,
                    index=sdir_keys.index(cur_sdir) if cur_sdir in sdir_keys else 0,
                    format_func=lambda k: _STRIP_DIR_OPTS[k],
                    key=f"fnd_strip_dir_{ver}_{rev}", help="Chọn phương đặt dải móng băng chính (dọc trục X hay dọc trục Y) tùy theo khoảng cách cột và tải trọng khung."
                )
                if new_sdir != cur_sdir:
                    layout["strip_direction"] = new_sdir
                    for stp in layout.get("strips", []):
                        stp["active"] = (new_sdir == "XY") or (stp.get("axis_dir") == new_sdir)
                    st.session_state[rev_key] += 1
                    st.rerun()

            if is_pile:
                pc1, pc2 = st.columns(2, gap="small")
                with pc1:
                    new_sp = st.number_input(
                        "✍️ Khoảng cách tim cọc (×D)",
                        2.5,
                        4.5,
                        float(layout.get("pile_spacing_d", 3.0)),
                        0.5,
                        key=f"fnd_pile_spd_{ver}_{rev}", help="Khoảng cách tối thiểu giữa tim 2 cọc liền kề tính theo đường kính/cạnh cọc D (TCVN 10304:2025 quy định ≥ 3.0·D)."
                    )
                with pc2:
                    new_ec = st.number_input(
                        "✍️ Mép cọc → mép đài (m)",
                        0.15,
                        0.50,
                        float(layout.get("pile_edge_clear_m", 0.25)),
                        0.05,
                        key=f"fnd_pile_ec_{ver}_{rev}", help="Khoảng cách từ mép ngoài cọc đến mép đài cọc (m); TCVN 10304 khuyến nghị ≥ max(0.5·D, 0.20–0.25 m) để bảo vệ thép và chống cắt."
                    )
                if abs(new_sp - float(layout.get("pile_spacing_d", 3.0))) > 1e-4 or abs(new_ec - float(layout.get("pile_edge_clear_m", 0.25))) > 1e-4:
                    layout["pile_spacing_d"] = float(new_sp)
                    layout["pile_edge_clear_m"] = float(new_ec)
                    pile_sec = int(info.soil.pile_section_mm or 250)
                    for it in layout.get("items", []):
                        bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, new_sp, new_ec)
                        it["b_m"], it["l_m"] = bx, ly
                    st.session_state[rev_key] += 1
                    st.rerun()

            g1, g2, g3 = st.columns([1.0, 1.0, 1.1], gap="small")
            with g1:
                layout["show_tie_beams"] = st.checkbox(
                    "Vẽ giằng móng / đà kiềng",
                    value=bool(getattr(info.soil, "tie_beam_enabled", layout.get("show_tie_beams", True))),
                    key=f"fnd_show_tie_{ver}", help="Bật/tắt lớp hiển thị các đoạn giằng móng và đà kiềng trên mặt bằng phần ngầm 2D."
                )
                layout["tie_beam_b_mm"] = int(getattr(info.soil, "tie_beam_b_mm", layout.get("tie_beam_b_mm", 200)) or 200)
                layout["tie_beam_h_mm"] = int(getattr(info.soil, "tie_beam_h_mm", layout.get("tie_beam_h_mm", 350)) or 350)
            with g2:
                layout["show_boundary"] = st.checkbox(
                    "Vẽ ranh đất",
                    value=bool(layout.get("show_boundary", True)),
                    key=f"fnd_show_bnd_{ver}", help="Bật hiển thị đường bao ranh giới khu đất công trình để kiểm tra trực quan móng biên có bị lấn sang đất liền kề hay không."
                )
            with g3:
                layout["boundary_offset_m"] = st.number_input(
                    "✍️ Biên ranh (m)",
                    0.0,
                    1.0,
                    float(layout.get("boundary_offset_m", 0.15)),
                    0.05,
                    help="Khoảng cách từ tim trục cột biên ra mép ranh đất (nhà phố thường bằng nửa bề rộng cột ≈ 0.10–0.15 m).",
                    key=f"fnd_bnd_off_{ver}",
                )

        # 2. Chỉnh nhanh 1 cấu kiện đang chọn (có highlight phát sáng trên bản vẽ 2D)
        with st.container(border=True):
            st.markdown("**🎯 Chọn & chỉnh nhanh từng móng (tự phát sáng trên bản vẽ 2D)**")
            if is_strip:
                strips = layout.get("strips", [])
                strip_map = {f"{s['code']} — {s['axis_label']} (Phương {s['axis_dir']})": s for s in strips}
                if strip_map:
                    sel_lbl = st.selectbox(
                        "✍️ Chọn dải móng băng cần chỉnh",
                        list(strip_map.keys()),
                        key=f"fnd_pick_strip_{ver}", help="Chọn dải móng băng cụ thể để tinh chỉnh bề rộng cánh B, bề rộng dầm móng hoặc độ dịch tâm tránh ranh đất."
                    )
                    cur_s = strip_map[sel_lbl]
                    highlight_uid = cur_s["uid"]
                    sc_a, sc_b = st.columns(2, gap="small")
                    with sc_a:
                        cur_s["active"] = st.checkbox("Bật dải móng này", value=bool(cur_s.get("active", True)), key=f"fs_act_{highlight_uid}_{rev}", help="Bật hoặc tắt dải móng băng đang chọn khỏi mô hình phần ngầm và bóc tách khối lượng.")
                        cur_s["width_m"] = st.number_input("✍️ Bề rộng B (m)", 0.6, 3.5, float(cur_s.get("width_m", 1.2)), 0.1, key=f"fs_w_{highlight_uid}_{rev}", help="Bề rộng đáy bản móng băng B (m); điều chỉnh để áp lực nền p_tc ≤ R theo TCVN 9362:2012.")
                    with sc_b:
                        cur_s["ecc_m"] = st.slider("✍️ Dịch vị trí / Lệch tâm e (m)", -1.5, 1.5, float(cur_s.get("ecc_m", 0.0)), 0.05, key=f"fs_e_{highlight_uid}_{rev}", help="Độ lệch tâm e (m) dịch bản móng băng vào trong ranh đất công trình.")
                        cur_s["beam_w_m"] = st.number_input("✍️ Bề rộng dầm móng (m)", 0.20, 0.60, float(cur_s.get("beam_w_m", 0.30)), 0.05, key=f"fs_bw_{highlight_uid}_{rev}", help="Bề rộng sườn dầm móng băng (m), thường lấy ≥ bề rộng cổ cột + 50–100 mm.")
                    se1, se2 = st.columns(2, gap="small")
                    with se1:
                        cur_s["ext_start_m"] = st.number_input("✍️ Vươn đầu (m)", 0.0, 1.5, float(cur_s.get("ext_start_m", 0.15)), 0.05, key=f"fs_es_{highlight_uid}_{rev}", help="Đoạn dầm/bản móng băng vươn ra ngoài trục cột đầu dải (m) để phân bố đều ứng suất đáy móng.")
                    with se2:
                        cur_s["ext_end_m"] = st.number_input("✍️ Vươn cuối (m)", 0.0, 1.5, float(cur_s.get("ext_end_m", 0.15)), 0.05, key=f"fs_ee_{highlight_uid}_{rev}", help="Đoạn dầm/bản móng băng vươn ra ngoài trục cột cuối dải (m).")
            else:
                items = layout.get("items", [])
                item_map = {f"{it['code']} — Trục {it['axis']} ({it['x_col']:.2f}, {it['y_col']:.2f})": it for it in items}
                if item_map:
                    sel_lbl = st.selectbox(
                        "✍️ Chọn móng / đài cọc cần chỉnh",
                        list(item_map.keys()),
                        key=f"fnd_pick_item_{ver}", help="Chọn từng móng đơn hoặc đài cọc tại nút trục để chỉnh kích thước B×L×H, số cọc hoặc độ lệch tâm ex/ey."
                    )
                    cur_it = item_map[sel_lbl]
                    highlight_uid = cur_it["uid"]

                    ic1, ic2 = st.columns(2, gap="small")
                    with ic1:
                        cur_it["active"] = st.checkbox("Bật móng này", value=bool(cur_it.get("active", True)), key=f"fi_act_{highlight_uid}_{rev}", help="Bật hoặc tắt móng tại nút trục đang chọn.")
                        orient_list = _ORIENT_PILE if is_pile else _ORIENT_FOOTING
                        cur_o = cur_it.get("orientation", "Phương X")
                        if cur_o not in orient_list:
                            cur_o = "Phương X"
                        new_o = st.selectbox(
                            "✍️ Hướng móng",
                            orient_list,
                            index=orient_list.index(cur_o),
                            key=f"fi_ori_{highlight_uid}_{rev}", help="Xoay hướng cạnh dài của đế móng đơn hoặc cụm đài cọc (song song X hay song song Y) theo phương mô-men lớn."
                        )
                        if new_o != cur_it.get("orientation"):
                            cur_it["orientation"] = new_o
                            if is_pile:
                                bx, ly = calc_auto_pile_cap_dims(
                                    int(cur_it.get("n_piles", 2)),
                                    new_o,
                                    int(info.soil.pile_section_mm or 250),
                                    float(layout.get("pile_spacing_d", 3.0)),
                                    float(layout.get("pile_edge_clear_m", 0.25)),
                                )
                                cur_it["b_m"], cur_it["l_m"] = bx, ly
                                st.session_state[rev_key] += 1
                                st.rerun()
                    with ic2:
                        if is_pile:
                            new_np = st.number_input(
                                "✍️ Số lượng cọc (1–6)",
                                1,
                                6,
                                int(cur_it.get("n_piles", 2)),
                                1,
                                key=f"fi_np_{highlight_uid}_{rev}", help="Số lượng cọc bố trí trong đài cọc đang chọn (1–6 cọc); đảm bảo lực đầu cọc P_max ≤ P_tk theo TCVN 10304:2025."
                            )
                            if int(new_np) != int(cur_it.get("n_piles", 2)):
                                cur_it["n_piles"] = int(new_np)
                                bx, ly = calc_auto_pile_cap_dims(
                                    int(new_np),
                                    cur_it.get("orientation", "Phương X"),
                                    int(info.soil.pile_section_mm or 250),
                                    float(layout.get("pile_spacing_d", 3.0)),
                                    float(layout.get("pile_edge_clear_m", 0.25)),
                                )
                                cur_it["b_m"], cur_it["l_m"] = bx, ly
                                st.session_state[rev_key] += 1
                                st.rerun()
                        cur_it["h_m"] = st.number_input(
                            "✍️ Chiều cao móng H (m)",
                            0.30,
                            1.80,
                            float(cur_it.get("h_m", 0.70 if is_pile else 0.50)),
                            0.05,
                            key=f"fi_h_{highlight_uid}_{rev}", help="Chiều cao toàn phần của đế móng đơn hoặc đài cọc H (m); cần đủ dày để đạt kiểm tra chọc thủng theo TCVN 5574:2018 §8.1.4."
                        )

                    id1, id2 = st.columns(2, gap="small")
                    with id1:
                        cur_it["b_m"] = st.number_input(
                            "✍️ Cạnh B / X (m)",
                            0.50,
                            5.00,
                            float(cur_it.get("b_m", 1.2)),
                            0.05,
                            key=f"fi_b_{highlight_uid}_{rev}", help="Kích thước đế móng hoặc đài cọc theo phương X (m)."
                        )
                    with id2:
                        cur_it["l_m"] = st.number_input(
                            "✍️ Cạnh L / Y (m)",
                            0.50,
                            5.00,
                            float(cur_it.get("l_m", 1.4)),
                            0.05,
                            key=f"fi_l_{highlight_uid}_{rev}", help="Kích thước đế móng hoặc đài cọc theo phương Y (m)."
                        )

                    ie1, ie2 = st.columns(2, gap="small")
                    with ie1:
                        cur_it["ecc_x_m"] = st.slider(
                            "✍️ Dịch vị trí X — ex (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_x_m", 0.0)),
                            0.05,
                            key=f"fi_ex_{highlight_uid}_{rev}", help="Độ dịch tâm đế móng theo phương X so với tim cột (m) khi sát ranh đất."
                        )
                    with ie2:
                        cur_it["ecc_y_m"] = st.slider(
                            "✍️ Dịch vị trí Y — ey (m)",
                            -1.50,
                            1.50,
                            float(cur_it.get("ecc_y_m", 0.0)),
                            0.05,
                            key=f"fi_ey_{highlight_uid}_{rev}", help="Độ dịch tâm đế móng theo phương Y so với tim cột (m) khi sát ranh đất."
                        )

                # Thêm móng bổ sung tại tọa độ bất kỳ (hố thang máy, cột phụ...)
                with st.expander("➕ Thêm vị trí móng bổ sung (ngoài lưới trục)", expanded=False):
                    x_coords, _, y_coords, _ = get_grid_coords_and_labels(info)
                    ax1, ax2, ax3 = st.columns([1.0, 1.0, 1.1], gap="small")
                    with ax1:
                        add_x = st.number_input("Tọa độ X (m)", 0.0, float(x_coords[-1]), round(x_coords[-1] / 2.0, 2), 0.1, key=f"fnd_add_x_{ver}", help="Tọa độ tâm X (m) của móng bổ sung tùy chỉnh trên mặt bằng lưới trục.")
                    with ax2:
                        add_y = st.number_input("Tọa độ Y (m)", 0.0, float(y_coords[-1]), round(y_coords[-1] / 2.0, 2), 0.1, key=f"fnd_add_y_{ver}", help="Tọa độ tâm Y (m) của móng bổ sung tùy chỉnh trên mặt bằng lưới trục.")
                    with ax3:
                        add_code = st.text_input("Ký hiệu", value=f"{'ĐC' if is_pile else 'M'}_PHU{len(items) + 1}", key=f"fnd_add_code_{ver}", help="Tên ký hiệu nhận diện của cấu kiện móng bổ sung trên bản vẽ CAD và bảng BOQ.")
                    if st.button("➕ Thêm móng vào mặt bằng", key=f"btn_add_fnd_{ver}", width="stretch", help='Thực hiện chức năng: Thêm móng vào mặt bằng.'):
                        bx0, ly0 = (
                            calc_auto_pile_cap_dims(2, "Phương X", int(info.soil.pile_section_mm or 250), float(layout.get("pile_spacing_d", 3.0)), float(layout.get("pile_edge_clear_m", 0.25)))
                            if is_pile
                            else (1.2, 1.2)
                        )
                        items.append(
                            {
                                "uid": f"F_CUSTOM_{len(items) + 1}_{rev}",
                                "code": add_code.strip() or f"M_PHU{len(items) + 1}",
                                "axis": "Tùy chỉnh",
                                "x_col": round(float(add_x), 3),
                                "y_col": round(float(add_y), 3),
                                "active": True,
                                "is_custom": True,
                                "orientation": "Phương X",
                                "b_m": bx0,
                                "l_m": ly0,
                                "h_m": 0.70 if is_pile else 0.50,
                                "n_piles": 2,
                                "ecc_x_m": 0.0,
                                "ecc_y_m": 0.0,
                            }
                        )
                        st.session_state[rev_key] += 1
                        st.rerun()

    # 3. Bảng chỉnh sửa hàng loạt toàn bộ mặt bằng móng
    with st.expander("📋 Bảng điều chỉnh hàng loạt toàn bộ Móng (Ký hiệu, Hướng, Kích thước, Lệch tâm)", expanded=False):
        if is_strip:
            strips = layout.get("strips", [])
            df_s = pd.DataFrame(
                [
                    {
                        "✍️ Ký hiệu": s["code"],
                        "🤖 Trục": f"{s['axis_label']} (Phương {s['axis_dir']})",
                        "✍️ Bật": bool(s.get("active", True)),
                        "✍️ Rộng B (m)": float(s.get("width_m", 1.2)),
                        "✍️ Dầm móng (m)": float(s.get("beam_w_m", 0.30)),
                        "✍️ Lệch tâm e (m)": float(s.get("ecc_m", 0.0)),
                        "✍️ Vươn đầu (m)": float(s.get("ext_start_m", 0.15)),
                        "✍️ Vươn cuối (m)": float(s.get("ext_end_m", 0.15)),
                    }
                    for s in strips
                ]
            )
            ed_s = st.data_editor(
                df_s,
                width="stretch",
                hide_index=True,
                disabled=["🤖 Trục"],
                column_config={
                    "✍️ Rộng B (m)": st.column_config.NumberColumn(min_value=0.6, max_value=3.5, step=0.1, format="%.2f"),
                    "✍️ Dầm móng (m)": st.column_config.NumberColumn(min_value=0.2, max_value=0.6, step=0.05, format="%.2f"),
                    "✍️ Lệch tâm e (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
                    "✍️ Vươn đầu (m)": st.column_config.NumberColumn(min_value=0.0, max_value=1.5, step=0.05, format="%.2f"),
                    "✍️ Vươn cuối (m)": st.column_config.NumberColumn(min_value=0.0, max_value=1.5, step=0.05, format="%.2f"),
                },
                key=f"fnd_strip_tbl_{ver}_{rev}",
            )
            for idx_r, (_, r) in enumerate(ed_s.iterrows()):
                if idx_r < len(strips):
                    strips[idx_r]["code"] = str(r["✍️ Ký hiệu"]).strip() or strips[idx_r]["code"]
                    strips[idx_r]["active"] = bool(r["✍️ Bật"])
                    strips[idx_r]["width_m"] = float(r["✍️ Rộng B (m)"]) if pd.notna(r["✍️ Rộng B (m)"]) else 1.2
                    strips[idx_r]["beam_w_m"] = float(r["✍️ Dầm móng (m)"]) if pd.notna(r["✍️ Dầm móng (m)"]) else 0.30
                    strips[idx_r]["ecc_m"] = float(r["✍️ Lệch tâm e (m)"]) if pd.notna(r["✍️ Lệch tâm e (m)"]) else 0.0
                    strips[idx_r]["ext_start_m"] = float(r["✍️ Vươn đầu (m)"]) if pd.notna(r["✍️ Vươn đầu (m)"]) else 0.15
                    strips[idx_r]["ext_end_m"] = float(r["✍️ Vươn cuối (m)"]) if pd.notna(r["✍️ Vươn cuối (m)"]) else 0.15
        else:
            items = layout.get("items", [])
            rows_it = []
            for it in items:
                row_d = {
                    "✍️ Ký hiệu": it["code"],
                    "🤖 Trục": it["axis"],
                    "✍️ Bật": bool(it.get("active", True)),
                    "✍️ X (m)": float(it["x_col"]),
                    "✍️ Y (m)": float(it["y_col"]),
                    "✍️ Hướng": str(it.get("orientation", "Phương X")),
                    "✍️ B (m)": float(it.get("b_m", 1.2)),
                    "✍️ L (m)": float(it.get("l_m", 1.4)),
                    "✍️ H (m)": float(it.get("h_m", 0.5)),
                    "✍️ Lệch ex (m)": float(it.get("ecc_x_m", 0.0)),
                    "✍️ Lệch ey (m)": float(it.get("ecc_y_m", 0.0)),
                }
                if is_pile:
                    row_d["✍️ Số cọc"] = int(it.get("n_piles", 2))
                rows_it.append(row_d)

            col_cfg = {
                "✍️ Hướng": st.column_config.SelectboxColumn(options=_ORIENT_PILE if is_pile else _ORIENT_FOOTING),
                "✍️ X (m)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "✍️ Y (m)": st.column_config.NumberColumn(step=0.1, format="%.2f"),
                "✍️ B (m)": st.column_config.NumberColumn(min_value=0.5, max_value=5.0, step=0.05, format="%.2f"),
                "✍️ L (m)": st.column_config.NumberColumn(min_value=0.5, max_value=5.0, step=0.05, format="%.2f"),
                "✍️ H (m)": st.column_config.NumberColumn(min_value=0.3, max_value=1.8, step=0.05, format="%.2f"),
                "✍️ Lệch ex (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
                "✍️ Lệch ey (m)": st.column_config.NumberColumn(min_value=-1.5, max_value=1.5, step=0.05, format="%.2f"),
            }
            if is_pile:
                col_cfg["✍️ Số cọc"] = st.column_config.NumberColumn(min_value=1, max_value=6, step=1)

            ed_it = st.data_editor(
                pd.DataFrame(rows_it),
                width="stretch",
                hide_index=True,
                disabled=["🤖 Trục"],
                column_config=col_cfg,
                key=f"fnd_item_tbl_{ver}_{rev}",
            )
            for idx_r, (_, r) in enumerate(ed_it.iterrows()):
                if idx_r < len(items):
                    it = items[idx_r]
                    it["code"] = str(r["✍️ Ký hiệu"]).strip() or it["code"]
                    it["active"] = bool(r["✍️ Bật"])
                    it["x_col"] = float(r["✍️ X (m)"]) if pd.notna(r["✍️ X (m)"]) else it["x_col"]
                    it["y_col"] = float(r["✍️ Y (m)"]) if pd.notna(r["✍️ Y (m)"]) else it["y_col"]
                    it["orientation"] = str(r["✍️ Hướng"]) if pd.notna(r["✍️ Hướng"]) else "Phương X"
                    it["b_m"] = float(r["✍️ B (m)"]) if pd.notna(r["✍️ B (m)"]) else it["b_m"]
                    it["l_m"] = float(r["✍️ L (m)"]) if pd.notna(r["✍️ L (m)"]) else it["l_m"]
                    it["h_m"] = float(r["✍️ H (m)"]) if pd.notna(r["✍️ H (m)"]) else it["h_m"]
                    it["ecc_x_m"] = float(r["✍️ Lệch ex (m)"]) if pd.notna(r["✍️ Lệch ex (m)"]) else 0.0
                    it["ecc_y_m"] = float(r["✍️ Lệch ey (m)"]) if pd.notna(r["✍️ Lệch ey (m)"]) else 0.0
                    if is_pile and "✍️ Số cọc" in r and pd.notna(r["✍️ Số cọc"]):
                        it["n_piles"] = max(1, min(6, int(round(float(r["✍️ Số cọc"])))))

    # Vẽ bản vẽ 2D ngay vào chart_slot sau khi mọi điều chỉnh đã được áp dụng
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    fig, stats = plot_foundation_plan_2d(
        info,
        layout,
        dark_bg=dark_bg,
        highlight_uid=highlight_uid,
        height=560,
    )
    chart_slot.plotly_chart(fig, width="stretch", key=f"fnd_plan_2d_chart_{ver}", config=_PLOTLY_CFG)

    if stats["out_of_bounds_codes"]:
        warn_slot.warning(
            f"⚠️ Phát hiện **{len(stats['out_of_bounds_codes'])} móng vượt ngoài ranh đất**: "
            f"`{', '.join(stats['out_of_bounds_codes'])}`. "
            "Bấm nút **🧲 Tự căn trong ranh đất** ở góc trên trái để tự động dời lệch tâm vào trong lô đất!"
        )
    else:
        warn_slot.success("✅ Toàn bộ mặt bằng móng nằm gọn trong ranh đất công trình.")

    with kpi_slot.container():
        m1, m2, m3 = st.columns(3)
        if is_pile:
            m1.metric("🤖 Số đài / Tổng cọc", f"{stats['n_active']} / {stats['total_piles']}", f"Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}")
        elif is_strip:
            m1.metric("🤖 Số dải móng băng", f"{stats['n_active']} dải", f"Hướng {layout.get('strip_direction', 'Y')}")
        else:
            m1.metric("🤖 Số móng đơn", f"{stats['n_active']} móng", "Bố trí theo lưới")
        m2.metric("🤖 Tổng S đáy móng", f"{stats['total_area_m2']:.1f} m²", f"Chiếm {stats['coverage_pct']:.1f}% lô đất")
        m3.metric("🤖 Kiểm tra ranh đất", "Đạt" if not stats["out_of_bounds_codes"] else f"{len(stats['out_of_bounds_codes'])} lỗi", f"Biên ±{float(layout.get('boundary_offset_m', 0.15)):.2f}m")

