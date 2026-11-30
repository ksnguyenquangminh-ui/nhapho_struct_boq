"""
ui/components/p1_substructure_tab.py
Giao diện chuyên dụng cho Sub-tab 5: 'Phần ngầm' theo đúng thứ tự:
  1. Móng & Giằng móng chung (Chiều sâu chôn móng Df = Chiều dài cổ cột đồng bộ từ Tab 1)
  2. Đà kiềng (Cốt Tầng 1: ±0.000 m)

Bản vẽ chung bên phải thể hiện đồng thời Móng - Giằng móng - Đà kiềng:
- Có 3 checkbox bật/tắt độc lập từng thành phần hiển thị.
- Có tùy chọn chuyển qua lại giữa Mặt bằng 2D và Mặt đứng 2D (theo trục cắt) để nhìn rõ cao độ.
- Tự động đồng bộ tức thì khi thay đổi bất kỳ kích thước nào ở Móng, Giằng móng hoặc Đà kiềng.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Dict, List, Optional, Tuple
import pandas as pd
import streamlit as st

from models.substructure_model import (
    TIE_DIRECTION_MODES,
    ResolvedSubstructure,
    SubstructureBeamConfig,
    apply_tie_direction_preset,
    get_or_sync_substructure_config,
    save_substructure_config,
    sync_foundation_depth_with_neck,
)
from utils.layered_plan_2d import (
    plot_substructure_cad_tcvn,
    plot_substructure_elevation_2d,
)


def _extract_foundations_for_cad(
    info: Any,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> List[Dict[str, Any]]:
    """
    Trích xuất danh sách móng (tọa độ, kích thước B×L, chiều cao đài Hm, độ lệch tâm, loại móng)
    từ foundation_layout và sơ bộ draft để bản vẽ 2D (Mặt bằng & Mặt đứng) luôn đồng bộ tức thì.
    """
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)
    if grid is None:
        return []

    x_spans = list(getattr(grid, "x_spans_m", []))
    y_spans = list(getattr(grid, "y_spans_m", []))
    x_labels = list(getattr(grid, "x_labels", []))
    y_labels = list(getattr(grid, "y_labels", []))

    x_coords = [0.0]
    for s in x_spans:
        x_coords.append(round(x_coords[-1] + float(s), 4))
    y_coords = [0.0]
    for s in y_spans:
        y_coords.append(round(y_coords[-1] + float(s), 4))

    ftype_raw = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn").lower()
    cad_ftype = "pile" if "cọc" in ftype_raw else ("strip" if "băng" in ftype_raw else "single")

    lay = getattr(soil, "foundation_layout", None) if soil is not None else None
    lay_nodes: Dict[str, Dict[str, Any]] = {}
    if isinstance(lay, dict):
        for item in lay.get("foundations", []) or []:
            if isinstance(item, dict):
                ax_key = str(item.get("axis_id") or item.get("node_id") or item.get("name") or "").strip()
                if ax_key:
                    lay_nodes[ax_key] = item

    # Đọc kích thước sơ bộ từ draft (ưu tiên đồng bộ ngay khi kỹ sư chỉnh bảng sơ bộ móng)
    draft_dims: Dict[str, Tuple[float, float, float]] = {}
    if fnd_els and draft:
        for el in fnd_els:
            if el.uid in draft:
                b_val, h_val = draft[el.uid]
                if cad_ftype == "pile" and b_val <= 20:
                    n_piles = max(1, int(b_val))
                    hm_m = max(0.5, float(h_val) / 1000.0) if h_val >= 300 else 0.70
                    if n_piles <= 1:
                        bx_m, by_m = 0.9, 0.9
                    elif n_piles == 2:
                        bx_m, by_m = 1.6, 0.9
                    elif n_piles <= 4:
                        bx_m, by_m = 1.6, 1.6
                    else:
                        bx_m, by_m = 2.1, 1.8
                else:
                    bx_m = max(0.8, float(b_val) / 1000.0)
                    by_m = max(0.8, float(h_val) / 1000.0)
                    hm_m = 0.50
                draft_dims[str(el.element_id)] = (bx_m, by_m, hm_m)

    col_b_m = float(getattr(getattr(info, "preliminary", None), "col_b_mm", 200) or 200) / 1000.0
    col_h_m = float(getattr(getattr(info, "preliminary", None), "col_h_mm", 300) or 300) / 1000.0

    foundations: List[Dict[str, Any]] = []
    idx_m = 0
    for iy, yl in enumerate(y_labels):
        for ix, xl in enumerate(x_labels):
            idx_m += 1
            axis_1 = f"{xl}-{yl}"
            axis_2 = f"{yl}{xl}"
            axis_3 = f"{xl}{yl}"

            node_cfg = lay_nodes.get(axis_1) or lay_nodes.get(axis_2) or lay_nodes.get(axis_3) or {}

            bx_m, by_m, hm_m = 0.0, 0.0, 0.0
            # Ưu tiên draft mới nhất nếu người dùng vừa đổi trong bảng sơ bộ Móng
            for k_try, dims in draft_dims.items():
                if axis_1 in k_try or axis_2 in k_try or axis_3 in k_try:
                    bx_m, by_m, hm_m = dims
                    break

            if bx_m <= 0.1 or by_m <= 0.1:
                bx_m = float(node_cfg.get("B_m") or node_cfg.get("bx_m") or 0.0)
                by_m = float(node_cfg.get("L_m") or node_cfg.get("by_m") or 0.0)
            if hm_m <= 0.1:
                hm_m = float(node_cfg.get("H_m") or node_cfg.get("hm_m") or (0.70 if cad_ftype == "pile" else 0.50))
            if bx_m <= 0.1 or by_m <= 0.1:
                bx_m, by_m = (1.6, 1.6) if cad_ftype == "pile" else (1.4, 1.4)

            fname = str(node_cfg.get("name") or f"M{idx_m}")
            foundations.append(
                {
                    "name": fname,
                    "axis_id": axis_2,
                    "x_m": x_coords[ix],
                    "y_m": y_coords[iy],
                    "bx_m": round(bx_m, 3),
                    "by_m": round(by_m, 3),
                    "hm_m": round(hm_m, 3),
                    "ecc_x_m": float(node_cfg.get("ecc_x_m", 0.0) or 0.0),
                    "ecc_y_m": float(node_cfg.get("ecc_y_m", 0.0) or 0.0),
                    "type": cad_ftype,
                    "col_b_m": col_b_m,
                    "col_h_m": col_h_m,
                }
            )

    return foundations


def render_substructure_tie_plinth_editor(
    info: Any,
    ver: int,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
    plotly_cfg: Optional[Dict[str, Any]] = None,
    render_foundation_inputs_cb: Optional[Callable[[], bool]] = None,
) -> Tuple[SubstructureBeamConfig, ResolvedSubstructure]:
    """
    Giao diện Phần ngầm 2 cột đồng bộ tức thì:
    - Cột trái:
        1️⃣ Móng & Giằng móng (Chiều sâu chôn móng Df = Chiều dài cổ cột đồng bộ từ Tab 1)
        2️⃣ Đà kiềng (Cốt Tầng 1: ±0.000 m)
    - Cột phải:
        Bản vẽ chung Móng — Giằng móng — Đà kiềng (chọn Mặt bằng 2D / Mặt đứng 2D + checkbox bật/tắt 3 thành phần).
    """
    neck_h = sync_foundation_depth_with_neck(info)
    cfg = get_or_sync_substructure_config(info)
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)

    z_plinth_str = "±0.000 m"
    z_tie_str = "±0.000 m" if abs(neck_h) <= 1e-6 else f"-{neck_h:.3f} m"

    # Thông báo đồng bộ cao độ & chiều sâu chôn móng Df = H_cổ từ Tab 1
    if abs(neck_h) <= 1e-6:
        st.warning(
            f"📌 **Đồng bộ từ Tab 1 (Thông tin dự án):** Chiều sâu chôn móng **Df = Chiều dài cổ cột = 0.00 m** → "
            f"**Giằng móng** và **Đà kiềng** nằm cùng cao độ (**{z_plinth_str}**). "
            "Hệ thống tự động **loại bỏ Đà kiềng** tại các nhịp đã bố trí Giằng móng."
        )
    else:
        st.info(
            f"📌 **Đồng bộ từ Tab 1 (Thông tin dự án):** Chiều sâu chôn móng **Df = Chiều dài cổ cột = {neck_h:.2f} m** • "
            f"**Đà kiềng:** cốt Tầng 1 (**{z_plinth_str}**) • **Giằng móng & Đỉnh móng:** cốt **{z_tie_str}**."
        )

    left_col, right_col = st.columns([1.15, 1.25], gap="medium")
    tbl_rev = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0))

    with left_col:
        # ==================================================================
        # PHẦN 1: MÓNG & GIẰNG MÓNG CHUNG
        # ==================================================================
        st.markdown("#### 1️⃣ Móng & Giằng móng")

        # Hiển thị thông số chiều sâu chôn móng khóa đồng bộ theo cổ cột Tab 1
        st.caption(
            f"🔒 **Chiều sâu chôn móng Df = {neck_h:.2f} m** *(tự động bằng Chiều dài cổ cột khai báo ở Tab 1 — Thông tin dự án)*."
        )

        # Nếu caller truyền callback vẽ phần thiết lập/bảng kích thước Móng -> đặt chung ngay trong Phần 1
        if render_foundation_inputs_cb is not None:
            render_foundation_inputs_cb()

        st.markdown("**🔗 Giằng móng — Xác nhận phương & Chọn từng cặp móng**")
        dir_keys = list(TIE_DIRECTION_MODES.keys())
        cur_dir_idx = dir_keys.index(cfg.tie_direction_mode) if cfg.tie_direction_mode in dir_keys else 3

        dc1, dc2 = st.columns([1.55, 0.95], gap="small")
        with dc1:
            sel_dir_mode = st.selectbox(
                "✍️ Phương bố trí giằng móng ban đầu:",
                options=dir_keys,
                index=cur_dir_idx,
                format_func=lambda k: TIE_DIRECTION_MODES[k],
                key=f"sub_tie_dir_mode_{ver}",
            )
        with dc2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button(
                "⚡ Áp phương cho các cặp",
                key=f"sub_apply_tie_dir_{ver}",
                use_container_width=True,
                help="Bật/tắt nhanh toàn bộ cặp giằng móng theo phương vừa chọn, sau đó tinh chỉnh từng cặp bên dưới.",
            ):
                apply_tie_direction_preset(
                    cfg,
                    sel_dir_mode,
                    grid.x_spans_m,
                    grid.y_spans_m,
                    x_labels=grid.x_labels,
                    y_labels=grid.y_labels,
                )
                save_substructure_config(info, cfg)
                st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                st.rerun()

        qb1, qb2, qb3 = st.columns([1.0, 1.0, 1.15], gap="small")
        with qb1:
            quick_tie_b = int(
                st.selectbox(
                    "Rộng b_GM (mm)",
                    [150, 200, 220, 250, 300, 350, 400],
                    index=1,
                    key=f"sub_q_tie_b_{ver}",
                )
            )
        with qb2:
            quick_tie_h = int(
                st.selectbox(
                    "Cao h_GM (mm)",
                    [250, 300, 350, 400, 450, 500, 600, 700],
                    index=3,
                    key=f"sub_q_tie_h_{ver}",
                )
            )
        with qb3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("Gán nhanh b×h GM", key=f"sub_btn_q_tie_{ver}", use_container_width=True):
                cfg.default_tie_b_mm = quick_tie_b
                cfg.default_tie_h_mm = quick_tie_h
                for p in cfg.tie_pairs:
                    p.b_mm = quick_tie_b
                    p.h_mm = quick_tie_h
                save_substructure_config(info, cfg)
                st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                st.rerun()

        tie_rows = [
            {
                "pair_id": p.pair_id,
                "Bố trí": bool(p.enabled),
                "Tên GM": str(p.name),
                "Phương": str(p.axis_dir),
                "L (m)": round(float(p.length_m), 2),
                "b (mm)": int(p.b_mm),
                "h (mm)": int(p.h_mm),
            }
            for p in cfg.tie_pairs
        ]
        tie_df = pd.DataFrame(tie_rows)
        edited_tie_df = st.data_editor(
            tie_df,
            key=f"sub_tie_pairs_ed_{ver}_{tbl_rev}",
            hide_index=True,
            use_container_width=True,
            height=min(280, 44 + 35 * max(1, len(tie_rows))),
            column_config={
                "pair_id": st.column_config.TextColumn("Cặp móng", disabled=True, width="small"),
                "Bố trí": st.column_config.CheckboxColumn("Giằng?", width="small"),
                "Tên GM": st.column_config.TextColumn("Ký hiệu", width="small"),
                "Phương": st.column_config.TextColumn("Phương", disabled=True, width="small"),
                "L (m)": st.column_config.NumberColumn("L (m)", disabled=True, format="%.2f", width="small"),
                "b (mm)": st.column_config.NumberColumn("b (mm)", min_value=150, max_value=600, step=10, width="small"),
                "h (mm)": st.column_config.NumberColumn("h (mm)", min_value=200, max_value=1000, step=50, width="small"),
            },
        )
        for idx, row in edited_tie_df.iterrows():
            if idx < len(cfg.tie_pairs):
                cfg.tie_pairs[idx].enabled = bool(row["Bố trí"])
                cfg.tie_pairs[idx].name = str(row["Tên GM"] or f"GM{idx+1}").strip()
                cfg.tie_pairs[idx].b_mm = int(row["b (mm)"] or 200)
                cfg.tie_pairs[idx].h_mm = int(row["h (mm)"] or 400)

        st.divider()

        # ==================================================================
        # PHẦN 2: ĐÀ KIỀNG (BỎ CHỮ 'THIẾT LẬP TƯƠNG TỰ DẦM' TRÊN TIÊU ĐỀ)
        # ==================================================================
        st.markdown("#### 2️⃣ Đà kiềng (Cốt Tầng 1: ±0.000 m)")
        qp1, qp2, qp3, qp4 = st.columns([0.95, 0.95, 1.05, 0.95], gap="small")
        with qp1:
            quick_dk_b = int(
                st.selectbox(
                    "Rộng b_ĐK (mm)",
                    [150, 200, 220, 250, 300],
                    index=1,
                    key=f"sub_q_dk_b_{ver}",
                )
            )
        with qp2:
            quick_dk_h = int(
                st.selectbox(
                    "Cao h_ĐK (mm)",
                    [200, 250, 300, 350, 400, 450, 500],
                    index=3,
                    key=f"sub_q_dk_h_{ver}",
                )
            )
        with qp3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("Gán nhanh b×h ĐK", key=f"sub_btn_q_dk_{ver}", use_container_width=True):
                cfg.default_plinth_b_mm = quick_dk_b
                cfg.default_plinth_h_mm = quick_dk_h
                for b in cfg.plinth_beams:
                    b.b_mm = quick_dk_b
                    b.h_mm = quick_dk_h
                save_substructure_config(info, cfg)
                st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                st.rerun()
        with qp4:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            all_dk_on = all(b.enabled for b in cfg.plinth_beams) if cfg.plinth_beams else False
            if st.button("Tắt hết ĐK" if all_dk_on else "Bật hết ĐK", key=f"sub_btn_tgl_dk_{ver}", use_container_width=True):
                for b in cfg.plinth_beams:
                    b.enabled = not all_dk_on
                save_substructure_config(info, cfg)
                st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                st.rerun()

        if soil is not None:
            soil.tie_beam_wall_load_kN_m = float(
                st.number_input(
                    "✍️ Tải tường xây Tầng 1 lên Đà kiềng / Giằng (kN/m, tiêu chuẩn):",
                    min_value=0.0,
                    max_value=40.0,
                    value=float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0),
                    step=0.5,
                    key=f"sub_dk_wall_load_{ver}",
                )
            )

        active_tie_edges = {p.edge_key for p in cfg.tie_pairs if p.enabled}
        same_elev = abs(neck_h) <= 1e-6

        dk_rows = []
        for b in cfg.plinth_beams:
            is_suppressed = same_elev and b.enabled and (b.edge_key in active_tie_edges)
            dk_rows.append(
                {
                    "segment_id": b.segment_id,
                    "Bố trí": bool(b.enabled),
                    "Tên ĐK": str(b.name),
                    "Phương": str(b.axis_dir),
                    "L (m)": round(float(b.length_m), 2),
                    "b (mm)": int(b.b_mm),
                    "h (mm)": int(b.h_mm),
                    "Trạng thái": "Tự loại (trùng GM)" if is_suppressed else ("Cốt ±0.000" if b.enabled else "—"),
                }
            )
        dk_df = pd.DataFrame(dk_rows)
        edited_dk_df = st.data_editor(
            dk_df,
            key=f"sub_plinth_ed_{ver}_{tbl_rev}",
            hide_index=True,
            use_container_width=True,
            height=min(280, 44 + 35 * max(1, len(dk_rows))),
            column_config={
                "segment_id": st.column_config.TextColumn("Nhịp trục", disabled=True, width="small"),
                "Bố trí": st.column_config.CheckboxColumn("ĐK?", width="small"),
                "Tên ĐK": st.column_config.TextColumn("Ký hiệu", width="small"),
                "Phương": st.column_config.TextColumn("Phương", disabled=True, width="small"),
                "L (m)": st.column_config.NumberColumn("L (m)", disabled=True, format="%.2f", width="small"),
                "b (mm)": st.column_config.NumberColumn("b (mm)", min_value=150, max_value=500, step=10, width="small"),
                "h (mm)": st.column_config.NumberColumn("h (mm)", min_value=200, max_value=800, step=50, width="small"),
                "Trạng thái": st.column_config.TextColumn("Cao độ / Trạng thái", disabled=True, width="medium"),
            },
        )
        for idx, row in edited_dk_df.iterrows():
            if idx < len(cfg.plinth_beams):
                cfg.plinth_beams[idx].enabled = bool(row["Bố trí"])
                cfg.plinth_beams[idx].name = str(row["Tên ĐK"] or f"DK{idx+1}").strip()
                cfg.plinth_beams[idx].b_mm = int(row["b (mm)"] or 200)
                cfg.plinth_beams[idx].h_mm = int(row["h (mm)"] or 350)

    # Lưu đồng bộ toàn bộ thay đổi trước khi dựng bản vẽ bên phải
    resolved = save_substructure_config(info, cfg)
    summary = resolved.boq_summary()
    foundations_cad = _extract_foundations_for_cad(info, fnd_els=fnd_els, draft=draft)

    with right_col:
        st.markdown("#### 📐 Bản vẽ Phần ngầm (Móng — Giằng móng — Đà kiềng)")

        # Bộ điều khiển góc nhìn (Mặt bằng 2D / Mặt đứng 2D)
        view_mode = st.radio(
            "✍️ Chế độ bản vẽ 2D:",
            ["📐 Mặt bằng 2D (AutoCAD TCVN)", "🏗️ Mặt đứng 2D (Cao độ)"],
            horizontal=True,
            key=f"sub_cad_view_mode_{ver}",
        )
        is_elev_mode = "Mặt đứng" in view_mode

        # 3 Checkbox chọn thành phần hiển thị trên bản vẽ chung
        t1, t2, t3 = st.columns(3, gap="small")
        with t1:
            show_fnd = st.checkbox("☑️ Hiện Móng", value=True, key=f"sub_show_fnd_{ver}")
        with t2:
            show_tie = st.checkbox("☑️ Hiện Giằng móng", value=True, key=f"sub_show_tie_{ver}")
        with t3:
            show_dk = st.checkbox("☑️ Hiện Đà kiềng", value=True, key=f"sub_show_dk_{ver}")

        cut_dir = "X"
        cut_axis = grid.y_labels[0] if grid.y_labels else "A"
        if is_elev_mode:
            ec1, ec2 = st.columns(2, gap="small")
            with ec1:
                cut_dir_lbl = st.selectbox(
                    "✍️ Phương mặt cắt đứng:",
                    ["Cắt dọc Phương X (theo trục A, B...)", "Cắt dọc Phương Y (theo trục 1, 2...)"],
                    key=f"sub_elev_dir_{ver}",
                )
                cut_dir = "X" if "Phương X" in cut_dir_lbl else "Y"
            with ec2:
                axis_opts = list(grid.y_labels) if cut_dir == "X" else list(grid.x_labels)
                cut_axis = st.selectbox(
                    "✍️ Chọn trục cắt:",
                    axis_opts,
                    key=f"sub_elev_axis_{ver}_{cut_dir}",
                )

        # Tạo chữ ký MD5 đầy đủ của Móng + Giằng móng + Đà kiềng + Df + Layer để đồng bộ tức thì 100%
        sig_payload = {
            "mode": view_mode,
            "show": [show_fnd, show_tie, show_dk],
            "cut": [cut_dir, cut_axis],
            "neck_h": neck_h,
            "fnds": foundations_cad,
            "ties": [t.to_dict() for t in resolved.active_tie_beams],
            "plinths": [p.to_dict() for p in resolved.active_plinth_beams],
        }
        cad_sig = hashlib.md5(json.dumps(sig_payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:10]

        if is_elev_mode:
            fig_cad = plot_substructure_elevation_2d(
                x_spans=grid.x_spans_m,
                y_spans=grid.y_spans_m,
                resolved=resolved,
                foundations=foundations_cad,
                cut_direction=cut_dir,
                cut_axis_label=cut_axis,
                x_labels=grid.x_labels,
                y_labels=grid.y_labels,
                show_foundations=show_fnd,
                show_tie_beams=show_tie,
                show_plinth_beams=show_dk,
                height=620,
            )
        else:
            fig_cad = plot_substructure_cad_tcvn(
                x_spans=grid.x_spans_m,
                y_spans=grid.y_spans_m,
                resolved=resolved,
                foundations=foundations_cad,
                x_labels=grid.x_labels,
                y_labels=grid.y_labels,
                title="MẶT BẰNG PHẦN NGẦM — MÓNG • GIẰNG MÓNG • ĐÀ KIỀNG (TCVN)",
                height=620,
                show_foundations=show_fnd,
                show_tie_beams=show_tie,
                show_plinth_beams=show_dk,
            )

        st.plotly_chart(
            fig_cad,
            use_container_width=True,
            key=f"substructure_cad_{ver}_{cad_sig}",
            config=plotly_cfg or {"scrollZoom": True, "displaylogo": False},
        )

        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Giằng móng hiệu lực", f"{summary['tie_count']} đoạn", f"ΣL = {summary['tie_length_total_m']} m")
        m2.metric("Đà kiềng hiệu lực", f"{summary['plinth_count']} đoạn", f"ΣL = {summary['plinth_length_total_m']} m")
        m3.metric(
            "Chiều sâu Df = H_cổ",
            f"{neck_h:.2f} m",
            f"Loại trùng: {summary['suppressed_plinth_count']} ĐK" if resolved.same_elevation else f"Đỉnh GM: {z_tie_str}",
        )

    return cfg, resolved
