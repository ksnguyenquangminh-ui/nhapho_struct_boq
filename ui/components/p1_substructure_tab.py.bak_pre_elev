"""
ui/components/p1_substructure_tab.py
Giao diện chuyên dụng cho Sub-tab 5: 'Phần ngầm' (Móng — Giằng móng theo cặp — Đà kiềng).

Tính năng chính:
1. Lựa chọn nhanh phương giằng móng (Không / Phương X / Phương Y / Cả 2 phương)
   sau đó cho phép bật/tắt & chỉnh kích thước cho TỪNG CẶP MÓNG riêng lẻ.
2. Khai báo hệ Đà kiềng tương tự bảng thiết lập Dầm (bật/tắt từng đoạn, tên, b x h, gán nhanh).
3. Tự động ghi nhận cao độ từ Tab 1 (Thông tin dự án):
   - Đà kiềng  = Cao độ Tầng 1 (±0.000 m)
   - Giằng móng = Cao độ dưới cổ cột (-H_cổ m)
   - Nếu cổ cột = 0: Đà kiềng & Giằng móng chung cao độ -> tự động loại đà kiềng tại vị trí đã có giằng móng.
4. Bản vẽ Phần ngầm chuẩn AutoCAD theo TCVN (chỉ vẽ Hệ trục, Dim mm, Móng, Giằng móng, Đà kiềng).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple
import pandas as pd
import streamlit as st

from models.substructure_model import (
    TIE_DIRECTION_MODES,
    ResolvedSubstructure,
    SubstructureBeamConfig,
    apply_tie_direction_preset,
    get_or_sync_substructure_config,
    save_substructure_config,
)
from utils.layered_plan_2d import plot_substructure_cad_tcvn


def _extract_foundations_for_cad(
    info: Any,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> List[Dict[str, Any]]:
    """
    Trích xuất danh sách móng (tọa độ, kích thước B x L, độ lệch tâm, loại móng)
    từ foundation_layout hoặc sơ bộ móng để vẽ bản vẽ Phần ngầm CAD chính xác.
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

    # Đọc thông số móng đã lưu trong foundation_layout (nếu có)
    lay = getattr(soil, "foundation_layout", None) if soil is not None else None
    lay_nodes: Dict[str, Dict[str, Any]] = {}
    if isinstance(lay, dict):
        for item in lay.get("foundations", []) or []:
            if isinstance(item, dict):
                ax_key = str(item.get("axis_id") or item.get("node_id") or item.get("name") or "").strip()
                if ax_key:
                    lay_nodes[ax_key] = item

    # Đọc kích thước sơ bộ từ draft (nếu có)
    draft_dims: Dict[str, Tuple[float, float]] = {}
    if fnd_els and draft:
        for el in fnd_els:
            if el.uid in draft:
                b_val, h_val = draft[el.uid]
                # Nếu là móng cọc (b_val có thể là số cọc), quy đổi đài cọc đại diện
                if cad_ftype == "pile" and b_val <= 20:
                    n_piles = max(1, int(b_val))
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
                draft_dims[str(el.element_id)] = (bx_m, by_m)

    # Kích thước cột tầng 1 cho cổ cột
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

            bx_m = float(node_cfg.get("B_m") or node_cfg.get("bx_m") or 0.0)
            by_m = float(node_cfg.get("L_m") or node_cfg.get("by_m") or 0.0)

            if bx_m <= 0.1 or by_m <= 0.1:
                for k_try, dims in draft_dims.items():
                    if axis_1 in k_try or axis_2 in k_try or axis_3 in k_try:
                        bx_m, by_m = dims
                        break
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
) -> Tuple[SubstructureBeamConfig, ResolvedSubstructure]:
    """
    Hiển thị khối chỉnh sửa Giằng móng theo từng cặp móng + Đà kiềng (tương tự Dầm)
    và Bản vẽ Phần ngầm chuẩn AutoCAD theo TCVN (2 cột trực quan).
    """
    cfg = get_or_sync_substructure_config(info)
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)
    neck_h = float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0) if soil is not None else 0.0

    # Thông tin cao độ tự động lấy từ Tab 1 (Thông tin dự án)
    z_plinth_str = "±0.000 m"
    z_tie_str = "±0.000 m" if abs(neck_h) <= 1e-6 else f"-{neck_h:.3f} m"

    st.markdown("### 🧱 Hệ Giằng móng (theo từng cặp móng) & Hệ Đà kiềng")
    if abs(neck_h) <= 1e-6:
        st.warning(
            f"📌 **Tự động đồng bộ cao độ từ Tab 1:** Chiều cao cổ cột = **0.00 m** → "
            f"**Giằng móng** và **Đà kiềng** nằm **cùng cao độ ({z_plinth_str})**. "
            "Hệ thống tự động **loại bỏ Đà kiềng** tại các nhịp đã bố trí Giằng móng trên cả bản vẽ CAD, 3D, FEM và BOQ."
        )
    else:
        st.info(
            f"📌 **Tự động đồng bộ cao độ từ Tab 1:** "
            f"**Đà kiềng** tại cao độ Tầng 1 (**{z_plinth_str}**) • "
            f"**Giằng móng** tại cao độ dưới cổ cột (**{z_tie_str}**, H_cổ = {neck_h:.2f} m)."
        )

    left_col, right_col = st.columns([1.15, 1.20], gap="medium")

    with left_col:
        # ------------------------------------------------------------------
        # PHẦN A: GIẰNG MÓNG (XÁC NHẬN PHƯƠNG BAN ĐẦU + CHỈNH TỪNG CẶP MÓNG)
        # ------------------------------------------------------------------
        st.markdown("#### 1️⃣ Giằng móng — Xác nhận phương & Chọn từng cặp móng")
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
                help="Bật/tắt nhanh toàn bộ cặp giằng móng theo phương vừa chọn, sau đó có thể tinh chỉnh từng cặp bên dưới.",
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
                st.session_state[f"sub_tbl_rev_{ver}"] = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0)) + 1
                st.rerun()

        # Gán nhanh tiết diện giằng móng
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
                st.session_state[f"sub_tbl_rev_{ver}"] = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0)) + 1
                st.rerun()

        tbl_rev = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0))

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

        # ------------------------------------------------------------------
        # PHẦN B: ĐÀ KIỀNG (THIẾT LẬP TƯƠNG TỰ HỆ DẦM TẦNG)
        # ------------------------------------------------------------------
        st.markdown("#### 2️⃣ Đà kiềng (Tầng 1 — thiết lập tương tự Dầm)")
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

        # Tải tường xây tầng 1 đè lên đà kiềng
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

        # Kiểm tra trước nhịp nào đang có giằng móng để hiển thị trạng thái khử trùng rõ ràng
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
                    "Ghi chú cao độ": "Tự loại (trùng GM)" if is_suppressed else ("Cốt ±0.000" if b.enabled else "—"),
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
                "Ghi chú cao độ": st.column_config.TextColumn("Trạng thái", disabled=True, width="medium"),
            },
        )
        for idx, row in edited_dk_df.iterrows():
            if idx < len(cfg.plinth_beams):
                cfg.plinth_beams[idx].enabled = bool(row["Bố trí"])
                cfg.plinth_beams[idx].name = str(row["Tên ĐK"] or f"DK{idx+1}").strip()
                cfg.plinth_beams[idx].b_mm = int(row["b (mm)"] or 200)
                cfg.plinth_beams[idx].h_mm = int(row["h (mm)"] or 350)

    # Lưu & giải khử trùng trước khi vẽ bản vẽ CAD bên phải
    resolved = save_substructure_config(info, cfg)
    summary = resolved.boq_summary()

    with right_col:
        st.markdown("#### 📐 Bản vẽ Phần ngầm chuẩn AutoCAD (TCVN)")
        foundations_cad = _extract_foundations_for_cad(info, fnd_els=fnd_els, draft=draft)
        fig_cad = plot_substructure_cad_tcvn(
            x_spans=grid.x_spans_m,
            y_spans=grid.y_spans_m,
            resolved=resolved,
            foundations=foundations_cad,
            x_labels=grid.x_labels,
            y_labels=grid.y_labels,
            title="MẶT BẰNG PHẦN NGẦM — MÓNG • GIẰNG MÓNG • ĐÀ KIỀNG (TCVN)",
            height=640,
        )
        st.plotly_chart(
            fig_cad,
            use_container_width=True,
            key=f"substructure_cad_tcvn_{ver}_{tbl_rev}",
            config=plotly_cfg or {"scrollZoom": True, "displaylogo": False},
        )

        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Giằng móng hiệu lực", f"{summary['tie_count']} đoạn", f"ΣL = {summary['tie_length_total_m']} m")
        m2.metric("Đà kiềng hiệu lực", f"{summary['plinth_count']} đoạn", f"ΣL = {summary['plinth_length_total_m']} m")
        m3.metric(
            "BT Giằng + ĐK",
            f"{summary['tie_concrete_m3'] + summary['plinth_concrete_m3']:.2f} m³",
            f"Loại trùng: {summary['suppressed_plinth_count']} ĐK" if resolved.same_elevation else f"Cổ cột: {neck_h:.2f} m",
        )

    return cfg, resolved
