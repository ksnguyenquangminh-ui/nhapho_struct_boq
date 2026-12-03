"""
ui/components/p1_substructure_tab.py
Giao diện hợp nhất duy nhất cho Tab 5: 'Phần ngầm'.

Thứ tự bố cục Cột trái:
  1️⃣ Móng & Giằng móng:
     1.1. Thiết lập chung bản vẽ mặt bằng móng (có nút 📖 Hướng dẫn TCVN,
          3 nút Tự căn trong ranh đất / Đảo hướng toàn bộ / Đặt đồng tâm)
     1.2. Bảng Sơ bộ Kích thước Móng (đồng bộ 2 chiều với thiết lập chung & bản vẽ)
     1.3. Chọn & chỉnh nhanh từng móng (tự phát sáng trên Bản vẽ Phần ngầm)
     1.4. Giằng móng (chọn phương tự áp dụng ngay, bảng chỉ hiện đúng phương đã chọn)
  2️⃣ Đà kiềng (Cốt Tầng 1: ±0.000 m)

Cột phải:
  1 Bản vẽ Phần ngầm duy nhất (Mặt bằng 2D có ranh đất / Mặt đứng 2D cao độ)
  kèm 3 checkbox chọn thành phần hiển thị (Móng, Giằng móng, Đà kiềng).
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
from ui.components.foundation_plan_2d import (
    auto_align_foundations_from_columns,
    calc_auto_pile_cap_dims,
    ensure_foundation_layout,
    flip_all_orientations,
    get_effective_footing_xy_dims,
    get_pile_local_offsets,
)
from utils.layered_plan_2d import (
    plot_substructure_cad_tcvn,
    plot_substructure_elevation_2d,
)

_STRIP_DIR_LABELS = {
    "Y": "Dọc theo Phương Y (dọc nhà)",
    "X": "Ngang theo Phương X (mặt tiền)",
    "XY": "Giao thoa cả 2 phương (X & Y)",
}


def _render_foundation_tcvn_guide() -> None:
    """Bảng hướng dẫn chọn thông số thiết lập chung bản vẽ mặt bằng móng theo TCVN."""
    st.markdown(
        r"""
#### 📖 Hướng dẫn Thiết lập chung Mặt bằng Móng theo TCVN

| Thông số thiết lập | Quy định khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Khoảng cách tim cọc** | $s \ge 3d$ với cọc ma sát (nhà phố thường dùng $3.0d$); có thể giảm tới $2.5d$ với cọc chống đặt vào lớp đất tốt/đá. | **TCVN 10304:2025** *(Thiết kế móng cọc)* / TCVN 10304:2014 |
| **Mép cọc → mép đài** | $\ge \max(0.5d,\; 150\text{–}250\text{ mm})$; thực tế thi công nhà phố chọn $200\text{–}250\text{ mm}$ để đảm bảo chiều dài neo thép đài & chống chọc thủng. | **TCVN 10304:2025** & **TCVN 5574:2018** |
| **Biên ranh đất & Lệch tâm** | Móng biên không được lấn sang đất liền kề; khoảng tim cột biên ra ranh đất thường bằng nửa bề rộng cột ($0.10\text{–}0.15\text{ m}$). Dùng **Tự căn ranh đất** kết hợp **Giằng móng / Đà kiềng** để khử mô-men lệch tâm. | **TCVN 9362:2012** *(Thiết kế nền nhà và công trình)* |
| **Chiều sâu chôn móng $D_f$** | Tự động lấy bằng **Chiều dài cổ cột** từ Tab 1 (thường $1.0\text{–}1.8\text{ m}$ với nhà phố); đáy móng phải đặt vào lớp đất tự nhiên ổn định và dưới mực ăn mòn bề mặt. | **TCVN 9362:2012** |
| **Chiều cao đài móng $H$** | Móng đơn: $H \ge 400\text{–}500\text{ mm}$; Đài cọc: $H \ge 600\text{–}800\text{ mm}$ (đảm bảo ngàm đầu cọc $100\text{ mm}$ và điều kiện chống chọc thủng). | **TCVN 5574:2018** & **TCVN 10304:2025** |
"""
    )


def _sync_draft_changes_into_layout(
    info: Any,
    layout: Dict[str, Any],
    fnd_els: Optional[List[Any]],
    draft: Optional[Dict[str, Tuple[int, int]]],
    ver: int,
) -> None:
    """
    Khi người dùng vừa sửa kích thước / số cọc trong Bảng Sơ bộ Móng (draft),
    đồng bộ tức thì vào layout['items'] để Chỉnh nhanh từng móng & Bản vẽ Phần ngầm cập nhật ngay.
    """
    if not fnd_els or not draft:
        return

    ft = str(getattr(info.soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    snap_key = f"_sub_fnd_draft_snap_{ver}"
    prev_snap: Dict[str, Tuple[int, int]] = st.session_state.get(snap_key, {})
    cur_snap: Dict[str, Tuple[int, int]] = {
        el.uid: (int(draft[el.uid][0]), int(draft[el.uid][1])) for el in fnd_els if el.uid in draft
    }

    changed_els = [el for el in fnd_els if el.uid in cur_snap and prev_snap.get(el.uid) != cur_snap[el.uid]]
    if not changed_els:
        st.session_state[snap_key] = cur_snap
        return

    pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
    sp_d = float(layout.get("pile_spacing_d", 3.0) or 3.0)
    ec_m = float(layout.get("pile_edge_clear_m", 0.25) or 0.25)

    for el in changed_els:
        b_val, h_val = cur_snap[el.uid]
        el_id = str(getattr(el, "element_id", "") or "")
        if is_strip:
            for stp in layout.get("strips", []):
                if str(stp.get("code", "")) in el_id or str(stp.get("axis_label", "")) in el_id:
                    stp["width_m"] = round(max(0.6, b_val / 1000.0), 2)
        else:
            for it in layout.get("items", []):
                ax = str(it.get("axis", "") or "")
                code = str(it.get("code", "") or "")
                ax_alt = ax.replace("-", "")
                if (ax and ax in el_id) or (ax_alt and ax_alt in el_id) or (code and code in el_id):
                    if is_pile and b_val <= 20:
                        n_p = max(1, min(6, int(b_val)))
                        it["n_piles"] = n_p
                        if h_val >= 300:
                            it["h_m"] = round(h_val / 1000.0, 2)
                        bx, ly = calc_auto_pile_cap_dims(n_p, it.get("orientation", "Phương X"), pile_sec, sp_d, ec_m)
                        it["b_m"], it["l_m"] = bx, ly
                    else:
                        it["b_m"] = round(max(0.6, b_val / 1000.0), 2)
                        it["l_m"] = round(max(0.6, h_val / 1000.0), 2)

    auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
    st.session_state[snap_key] = cur_snap


def _build_cad_foundations_from_layout(info: Any, layout: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """
    Trích xuất danh sách móng đơn / đài cọc, móng băng và danh sách lỗi vượt ranh đất
    trực tiếp từ foundation_layout (nguồn duy nhất đã đồng bộ Thiết lập chung + Sơ bộ + Chỉnh từng móng).
    """
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)
    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    col_b_m = float(getattr(getattr(info, "preliminary", None), "col_b_mm", 200) or 200) / 1000.0
    col_h_m = float(getattr(getattr(info, "preliminary", None), "col_h_mm", 300) or 300) / 1000.0

    pile_d_m = float(getattr(soil, "pile_section_mm", 250) or 250) / 1000.0
    sp_m = round(pile_d_m * float(layout.get("pile_spacing_d", 3.0) or 3.0), 3)

    x_max = sum(float(s) for s in grid.x_spans_m)
    y_max = sum(float(s) for s in grid.y_spans_m)
    b_off = max(0.0, float(layout.get("boundary_offset_m", 0.15) or 0.0))
    show_bnd = bool(layout.get("show_boundary", True))
    bx_min, bx_max = -b_off, x_max + b_off
    by_min, by_max = -b_off, y_max + b_off

    oob_codes: List[str] = []
    cad_items: List[Dict[str, Any]] = []
    cad_strips: List[Dict[str, Any]] = []

    if is_strip:
        for stp in layout.get("strips", []):
            cad_strips.append(dict(stp))
            if show_bnd and bool(stp.get("active", True)):
                w_m = float(stp.get("width_m", 1.2) or 1.2)
                ecc = float(stp.get("ecc_m", 0.0) or 0.0)
                ext_s = float(stp.get("ext_start_m", 0.15) or 0.0)
                ext_e = float(stp.get("ext_end_m", 0.15) or 0.0)
                coord = float(stp.get("coord_m", 0.0) or 0.0)
                if str(stp.get("axis_dir", "Y")).upper() == "X":
                    rx0, rx1 = -ext_s, x_max + ext_e
                    ry0, ry1 = coord + ecc - w_m / 2.0, coord + ecc + w_m / 2.0
                else:
                    ry0, ry1 = -ext_s, y_max + ext_e
                    rx0, rx1 = coord + ecc - w_m / 2.0, coord + ecc + w_m / 2.0
                if rx0 < bx_min - 1e-3 or rx1 > bx_max + 1e-3 or ry0 < by_min - 1e-3 or ry1 > by_max + 1e-3:
                    oob_codes.append(str(stp.get("code", "MB")))
    else:
        from core.geometry.layout_resolver import resolve_column_placement

        t1_s = info.stories[0] if getattr(info, "stories", None) else None
        has_bm_c = bool(getattr(getattr(info, "basement", None), "enabled", False))
        for it in layout.get("items", []):
            ax_id = str(it.get("axis", "") or "")
            if ax_id and not it.get("is_custom", False) and hasattr(info, "is_column_active") and not info.is_column_active(ax_id):
                continue
            bx_m, by_m = get_effective_footing_xy_dims(it, is_pile)
            ex = float(it.get("ecc_x_m", 0.0) or 0.0)
            ey = float(it.get("ecc_y_m", 0.0) or 0.0)
            if ax_id and not it.get("is_custom", False):
                if has_bm_c and hasattr(info, "get_basement_column_section_mm"):
                    cb_mm, ch_mm = info.get_basement_column_section_mm(ax_id)
                elif t1_s is not None and hasattr(info, "get_column_section_mm"):
                    cb_mm, ch_mm = info.get_column_section_mm(t1_s, ax_id)
                else:
                    cb_mm, ch_mm = int(round(col_b_m * 1000)), int(round(col_h_m * 1000))
                pl_c = resolve_column_placement(info, ax_id, cb_mm, ch_mm, use_eccentric=True)
                xc, yc = float(pl_c["x_center_m"]), float(pl_c["y_center_m"])
                c_dx_m, c_dy_m = float(pl_c["dim_x_m"]), float(pl_c["dim_y_m"])
            else:
                xc = float(it.get("x_col", 0.0) or 0.0)
                yc = float(it.get("y_col", 0.0) or 0.0)
                c_dx_m, c_dy_m = col_h_m, col_b_m

            n_piles = int(it.get("n_piles", 2) or 2) if is_pile else 0
            orient = str(it.get("orientation", "Phương X") or "Phương X")
            p_offs = get_pile_local_offsets(n_piles, orient, sp_m) if is_pile else []

            hm_m = float(it.get("h_m", 0.70 if is_pile else 0.50) or (0.70 if is_pile else 0.50))
            code = str(it.get("code", "M1"))
            active = bool(it.get("active", True))

            if show_bnd and active:
                fx0, fx1 = xc + ex - bx_m / 2.0, xc + ex + bx_m / 2.0
                fy0, fy1 = yc + ey - by_m / 2.0, yc + ey + by_m / 2.0
                if fx0 < bx_min - 1e-3 or fx1 > bx_max + 1e-3 or fy0 < by_min - 1e-3 or fy1 > by_max + 1e-3:
                    oob_codes.append(code)

            cad_items.append(
                {
                    "uid": str(it.get("uid", code)),
                    "name": code,
                    "axis_id": ax_id,
                    "active": active,
                    "x_m": xc,
                    "y_m": yc,
                    "bx_m": round(bx_m, 3),
                    "by_m": round(by_m, 3),
                    "hm_m": round(hm_m, 3),
                    "ecc_x_m": round(ex, 3),
                    "ecc_y_m": round(ey, 3),
                    "type": "pile" if is_pile else "single",
                    "n_piles": n_piles,
                    "pile_offsets_m": p_offs,
                    "col_b_m": c_dx_m,
                    "col_h_m": c_dy_m,
                }
            )

    return cad_items, cad_strips, oob_codes


def render_substructure_tie_plinth_editor(
    info: Any,
    ver: int,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
    plotly_cfg: Optional[Dict[str, Any]] = None,
    render_foundation_inputs_cb: Optional[Callable[[], bool]] = None,
) -> Tuple[SubstructureBeamConfig, ResolvedSubstructure]:
    """
    Giao diện Phần ngầm thống nhất 2 cột:
    - Cột trái:
        1️⃣ Móng & Giằng móng (Thiết lập chung -> Sơ bộ móng -> Chỉnh nhanh từng móng -> Giằng móng tự lọc phương)
        2️⃣ Đà kiềng (Cốt Tầng 1: ±0.000 m)
    - Cột phải:
        1 Bản vẽ Phần ngầm duy nhất (Mặt bằng 2D có ranh đất / Mặt đứng 2D cao độ + 3 checkbox bật/tắt thành phần).
    """
    neck_h = sync_foundation_depth_with_neck(info)
    layout = ensure_foundation_layout(info)
    cfg = get_or_sync_substructure_config(info)
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)

    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    z_plinth_str = "±0.000 m"
    z_tie_str = "±0.000 m" if abs(neck_h) <= 1e-6 else f"-{neck_h:.3f} m"

    _bm_st = getattr(info, "basement", None)
    if _bm_st is not None and bool(getattr(_bm_st, "enabled", False)):
        _bm_lbl_st = "Bán hầm" if str(getattr(_bm_st, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm"
        _bm_ch_st = max(1.80, float(getattr(_bm_st, "clear_height_m", 2.40) or 2.40))
        _bm_tb_st = max(0.20, float(getattr(_bm_st, "bottom_slab_mm", 300) or 300) / 1000.0)
        st.info(
            f"🏢 **Đồng bộ {_bm_lbl_st}:** Mặt sàn hầm **-{_bm_ch_st:.2f} m**, bản đáy dày **{int(round(_bm_tb_st*1000))} mm** → "
            f"**Đỉnh Móng & Giằng móng** tự động hạ xuống cốt đáy hầm **{z_tie_str}** • "
            f"**Hệ Đà kiềng / Dầm nắp hầm** tại cốt Tầng 1 (**{z_plinth_str}**)."
        )
    elif abs(neck_h) <= 1e-6:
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
    fnd_rev_key = f"sub_fnd_rev_{ver}"
    fnd_rev = int(st.session_state.get(fnd_rev_key, 0))
    highlight_uid: Optional[str] = None

    with left_col:
        # ==================================================================
        # PHẦN 1: MÓNG & GIẰNG MÓNG CHUNG
        # ==================================================================
        st.markdown("#### 1️⃣ Móng & Giằng móng")
        st.caption(
            f"🔒 **Chiều sâu chôn móng Df = {neck_h:.2f} m** *(đồng bộ tự động bằng Chiều dài cổ cột từ Tab 1 — Thông tin dự án)*."
        )

        # --- 1.1. THIẾT LẬP CHUNG BẢN VẼ MẶT BẰNG MÓNG (NẰM TRÊN BẢNG SƠ BỘ MÓNG) ---
        with st.container(border=True):
            gh1, gh2 = st.columns([2.2, 0.95], gap="small")
            with gh1:
                st.markdown("**⚙️ Thiết lập chung bản vẽ mặt bằng móng**")
            with gh2:
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop("📖 Hướng dẫn TCVN", width="stretch"):
                        _render_foundation_tcvn_guide()
                elif st.button("📖 Hướng dẫn TCVN", key=f"sub_fnd_guide_btn_{ver}", width="stretch"):
                    st.session_state[f"sub_fnd_guide_open_{ver}"] = not st.session_state.get(f"sub_fnd_guide_open_{ver}", False)

            if getattr(st, "popover", None) is None and st.session_state.get(f"sub_fnd_guide_open_{ver}", False):
                _render_foundation_tcvn_guide()

            # Móng tự căn theo vị trí Cột (Cột góc / Cột biên / Cột giữa); giữ Đảo hướng & Đặt đồng tâm
            st.caption("🏛️ **Vị trí móng tự động căn theo Cột** đã vẽ ở Tab 1 (chỉ sinh móng tại nơi có cột; Cột góc căn 2 biên, Cột biên căn 1 biên, Cột giữa đồng tâm).")
            ab1, ab2, ab3 = st.columns(3, gap="small")
            with ab1:
                if st.button("🧭 Đảo hướng toàn bộ", key=f"sub_fnd_flip_all_{ver}", width="stretch", type="primary"):
                    flip_all_orientations(info, layout)
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.rerun()
            with ab2:
                if st.button("📐 Đặt đồng tâm (e=0)", key=f"sub_fnd_center_all_{ver}", width="stretch"):
                    if is_strip:
                        for stp in layout.get("strips", []):
                            stp["concentric"] = True
                            stp["ecc_m"] = 0.0
                    else:
                        for it in layout.get("items", []):
                            it["concentric"] = True
                            it["ecc_x_m"] = 0.0
                            it["ecc_y_m"] = 0.0
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.rerun()
            with ab3:
                if st.button("🏛️ Căn theo vị trí cột", key=f"sub_fnd_align_col_{ver}", width="stretch"):
                    auto_align_foundations_from_columns(info, layout, force_non_concentric=True)
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.rerun()

            if is_strip:
                sdir_keys = list(_STRIP_DIR_LABELS.keys())
                cur_sdir = str(layout.get("strip_direction", "Y"))
                new_sdir = st.selectbox(
                    "✍️ Hướng hệ móng băng chính:",
                    sdir_keys,
                    index=sdir_keys.index(cur_sdir) if cur_sdir in sdir_keys else 0,
                    format_func=lambda k: _STRIP_DIR_LABELS[k],
                    key=f"sub_fnd_strip_dir_{ver}_{fnd_rev}", help="Chọn phương đặt dải móng băng chính (dọc trục X hay dọc trục Y) tùy theo khoảng cách cột và tải trọng khung."
                )
                if new_sdir != cur_sdir:
                    layout["strip_direction"] = new_sdir
                    for stp in layout.get("strips", []):
                        stp["active"] = (new_sdir == "XY") or (stp.get("axis_dir") == new_sdir)
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.rerun()

            if is_pile:
                pc1, pc2 = st.columns(2, gap="small")
                with pc1:
                    new_sp = st.number_input(
                        "✍️ Khoảng cách tim cọc (×D)",
                        2.5,
                        4.5,
                        float(layout.get("pile_spacing_d", 3.0) or 3.0),
                        0.5,
                        key=f"sub_fnd_pile_spd_{ver}_{fnd_rev}", help="Khoảng cách tối thiểu giữa tim 2 cọc liền kề tính theo đường kính/cạnh cọc D (TCVN 10304:2025 quy định ≥ 3.0·D)."
                    )
                with pc2:
                    new_ec = st.number_input(
                        "✍️ Mép cọc → mép đài (m)",
                        0.15,
                        0.50,
                        float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                        0.05,
                        key=f"sub_fnd_pile_ec_{ver}_{fnd_rev}", help="Khoảng cách từ mép ngoài cọc đến mép đài cọc (m); TCVN 10304 khuyến nghị ≥ max(0.5·D, 0.20–0.25 m) để bảo vệ thép và chống cắt."
                    )
                if abs(new_sp - float(layout.get("pile_spacing_d", 3.0) or 3.0)) > 1e-4 or abs(new_ec - float(layout.get("pile_edge_clear_m", 0.25) or 0.25)) > 1e-4:
                    layout["pile_spacing_d"] = float(new_sp)
                    layout["pile_edge_clear_m"] = float(new_ec)
                    pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                    for it in layout.get("items", []):
                        bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, new_sp, new_ec)
                        it["b_m"], it["l_m"] = bx, ly
                    st.session_state[fnd_rev_key] = fnd_rev + 1
                    st.rerun()

            b1, b2 = st.columns([1.0, 1.2], gap="small")
            with b1:
                st.markdown("<div style='height: 24px;'></div>", unsafe_allow_html=True)
                layout["show_boundary"] = st.checkbox(
                    "Vẽ đường ranh đất",
                    value=bool(layout.get("show_boundary", True)),
                    key=f"sub_fnd_show_bnd_{ver}", help="Bật hiển thị đường bao ranh giới khu đất công trình để kiểm soát móng biên không vượt ranh đất."
                )
            with b2:
                layout["boundary_offset_m"] = float(
                    st.number_input(
                        "✍️ Biên ranh đất từ tim trục biên (m)",
                        0.0,
                        1.0,
                        float(layout.get("boundary_offset_m", 0.15) or 0.15),
                        0.05,
                        help="Khoảng cách từ tim trục cột biên ra ranh đất (thường bằng nửa bề rộng cột ≈ 0.10–0.15 m).",
                        key=f"sub_fnd_bnd_off_{ver}",
                    )
                )

        # --- 1.2. BẢNG SƠ BỘ KÍCH THƯỚC MÓNG (NẰM DƯỚI THIẾT LẬP CHUNG) ---
        if render_foundation_inputs_cb is not None:
            render_foundation_inputs_cb()
            _sync_draft_changes_into_layout(info, layout, fnd_els, draft, ver)

        # --- 1.3. CHỌN & CHỈNH NHANH TỪNG MÓNG (NẰM DƯỚI BẢNG SƠ BỘ KÍCH THƯỚC MÓNG) ---
        with st.container(border=True):
            st.markdown("**🎯 Chọn & chỉnh nhanh từng móng (tự phát sáng trên bản vẽ Phần ngầm)**")
            if is_strip:
                strips = layout.get("strips", [])
                strip_map = {f"{s['code']} — {s['axis_label']} (Phương {s['axis_dir']})": s for s in strips}
                if strip_map:
                    sel_lbl = st.selectbox("✍️ Chọn dải móng băng cần chỉnh:", list(strip_map.keys()), key=f"sub_pick_strip_{ver}", help="Chọn dải móng băng cụ thể để tinh chỉnh bề rộng cánh B, bề rộng dầm móng hoặc độ dịch tâm tránh ranh đất.")
                    cur_s = strip_map[sel_lbl]
                    highlight_uid = str(cur_s["uid"])
                    sc1, sc2 = st.columns(2, gap="small")
                    with sc1:
                        cur_s["active"] = st.checkbox("Bật dải móng này", value=bool(cur_s.get("active", True)), key=f"sub_fs_act_{highlight_uid}_{fnd_rev}", help="Bật hoặc tắt dải móng băng đang chọn khỏi mô hình phần ngầm và bóc tách khối lượng.")
                        cur_s["width_m"] = float(st.number_input("✍️ Bề rộng B (m)", 0.6, 3.5, float(cur_s.get("width_m", 1.2)), 0.1, key=f"sub_fs_w_{highlight_uid}_{fnd_rev}", help="Bề rộng đáy bản móng băng B (m); điều chỉnh để áp lực nền p_tc ≤ R theo TCVN 9362:2012."))
                    with sc2:
                        cur_s["ecc_m"] = float(st.slider("✍️ Dịch tâm / Lệch tâm e (m)", -1.5, 1.5, float(cur_s.get("ecc_m", 0.0)), 0.05, key=f"sub_fs_e_{highlight_uid}_{fnd_rev}", help="Độ lệch tâm e (m) dịch chuyển bản móng vào trong khi móng biên bị vướng ranh đất hàng xóm (cần giằng móng cân bằng mô-men lệch tâm)."))
                        cur_s["beam_w_m"] = float(st.number_input("✍️ Bề rộng dầm móng (m)", 0.20, 0.60, float(cur_s.get("beam_w_m", 0.30)), 0.05, key=f"sub_fs_bw_{highlight_uid}_{fnd_rev}", help="Bề rộng sườn dầm móng băng (m), thường lấy ≥ bề rộng cổ cột + 50–100 mm."))
            else:
                items = layout.get("items", [])
                item_map = {f"{it['code']} — Trục {it['axis']} ({it['x_col']:.2f}, {it['y_col']:.2f})": it for it in items}
                if item_map:
                    sel_lbl = st.selectbox("✍️ Chọn móng / đài cọc cần chỉnh:", list(item_map.keys()), key=f"sub_pick_item_{ver}", help="Chọn từng móng đơn hoặc đài cọc tại nút trục để chỉnh kích thước B×L×H, số cọc hoặc độ lệch tâm ex/ey.")
                    cur_it = item_map[sel_lbl]
                    highlight_uid = str(cur_it["uid"])

                    ic1, ic2 = st.columns(2, gap="small")
                    with ic1:
                        cur_it["active"] = st.checkbox("Bật móng này", value=bool(cur_it.get("active", True)), key=f"sub_fi_act_{highlight_uid}_{fnd_rev}", help="Bật hoặc tắt móng tại nút trục đang chọn.")
                        orient_opts = ["Phương X", "Phương Y"]
                        cur_or = str(cur_it.get("orientation", "Phương X"))
                        new_or = st.selectbox(
                            "✍️ Hướng móng:",
                            orient_opts,
                            index=orient_opts.index(cur_or) if cur_or in orient_opts else 0,
                            key=f"sub_fi_or_{highlight_uid}_{fnd_rev}", help="Xoay hướng cạnh dài của đế móng đơn hoặc cụm đài cọc (song song X hay song song Y) theo phương mô-men lớn."
                        )
                    with ic2:
                        if is_pile:
                            old_np = int(cur_it.get("n_piles", 2) or 2)
                            new_np = int(st.number_input("✍️ Số lượng cọc (1–6)", 1, 6, old_np, 1, key=f"sub_fi_np_{highlight_uid}_{fnd_rev}", help="Số lượng cọc bố trí trong đài cọc đang chọn (1–6 cọc); đảm bảo lực đầu cọc P_max ≤ P_tk theo TCVN 10304:2025."))
                        else:
                            old_np = 0
                            new_np = 0
                        cur_it["h_m"] = float(st.number_input("✍️ Chiều cao móng H (m)", 0.30, 1.80, float(cur_it.get("h_m", 0.70 if is_pile else 0.50)), 0.05, key=f"sub_fi_h_{highlight_uid}_{fnd_rev}", help="Chiều cao toàn phần của đế móng đơn hoặc đài cọc H (m); cần đủ dày để đạt kiểm tra chọc thủng theo TCVN 5574:2018 §8.1.4."))

                    # Nếu đổi hướng hoặc số cọc -> tự tính lại kích thước đài cọc theo thiết lập chung
                    if is_pile and (new_np != old_np or new_or != cur_or):
                        cur_it["n_piles"] = new_np
                        cur_it["orientation"] = new_or
                        pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                        bx_a, ly_a = calc_auto_pile_cap_dims(
                            new_np,
                            new_or,
                            pile_sec,
                            float(layout.get("pile_spacing_d", 3.0) or 3.0),
                            float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                        )
                        cur_it["b_m"], cur_it["l_m"] = bx_a, ly_a
                        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                        st.session_state[fnd_rev_key] = fnd_rev + 1
                        st.rerun()
                    else:
                        cur_it["orientation"] = new_or

                    id1, id2 = st.columns(2, gap="small")
                    with id1:
                        cur_it["b_m"] = float(st.number_input("✍️ Cạnh B / X (m)", 0.60, 5.00, float(cur_it.get("b_m", 1.40)), 0.05, key=f"sub_fi_b_{highlight_uid}_{fnd_rev}", help="Kích thước đế móng hoặc đài cọc theo phương X (m)."))
                    with id2:
                        cur_it["l_m"] = float(st.number_input("✍️ Cạnh L / Y (m)", 0.60, 5.00, float(cur_it.get("l_m", 1.40)), 0.05, key=f"sub_fi_l_{highlight_uid}_{fnd_rev}", help="Kích thước đế móng hoặc đài cọc theo phương Y (m)."))

                    ie1, ie2 = st.columns(2, gap="small")
                    with ie1:
                        cur_it["ecc_x_m"] = float(st.slider("✍️ Lệch tâm e_x (m)", -1.50, 1.50, float(cur_it.get("ecc_x_m", 0.0)), 0.05, key=f"sub_fi_ex_{highlight_uid}_{fnd_rev}", help="Độ dịch tâm đế móng theo phương X so với tim cột (m) để móng nằm gọn trong ranh đất."))
                    with ie2:
                        cur_it["ecc_y_m"] = float(st.slider("✍️ Lệch tâm e_y (m)", -1.50, 1.50, float(cur_it.get("ecc_y_m", 0.0)), 0.05, key=f"sub_fi_ey_{highlight_uid}_{fnd_rev}", help="Độ dịch tâm đế móng theo phương Y so với tim cột (m) để móng nằm gọn trong ranh đất."))

        # --- 1.4. GIẰNG MÓNG (TỰ LỌC BẢNG THEO PHƯƠNG ĐÃ CHỌN — BỎ NÚT ÁP PHƯƠNG) ---
        st.markdown("**🔗 Giằng móng — Chọn phương bố trí & Kích thước từng cặp móng**")
        dir_keys = list(TIE_DIRECTION_MODES.keys())
        cur_dir_mode = cfg.tie_direction_mode if cfg.tie_direction_mode in dir_keys else "XY"

        sel_dir_mode = st.selectbox(
            "✍️ Phương bố trí giằng móng:",
            options=dir_keys,
            index=dir_keys.index(cur_dir_mode),
            format_func=lambda k: TIE_DIRECTION_MODES[k],
            key=f"sub_tie_dir_mode_{ver}", help="Chọn bố trí hệ giằng móng/đà kiềng theo 1 phương hay cả 2 phương (khuyến nghị cả 2 phương với móng cọc hoặc đất yếu theo TCVN 10304)."
        )

        # Tự động áp dụng ngay khi đổi phương (không cần nút 'Áp phương cho các cặp')
        if sel_dir_mode != cfg.tie_direction_mode:
            apply_tie_direction_preset(
                cfg,
                sel_dir_mode,
                grid.x_spans_m,
                grid.y_spans_m,
                x_labels=grid.x_labels,
                y_labels=grid.y_labels,
                active_axes=(info.get_active_column_axes() if hasattr(info, "get_active_column_axes") else None),
            )
            save_substructure_config(info, cfg)
            st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
            st.rerun()

        # Lọc đúng các cặp thuộc phương đang chọn và đảm bảo phương còn lại luôn tắt
        if sel_dir_mode == "none":
            for p in cfg.tie_pairs:
                p.enabled = False
            st.info("ℹ️ Đang chọn **Không bố trí giằng móng**. Toàn bộ giằng móng đã được tắt.")
        else:
            allowed_dirs = {"X"} if sel_dir_mode == "X" else ({"Y"} if sel_dir_mode == "Y" else {"X", "Y"})
            for p in cfg.tie_pairs:
                if p.axis_dir not in allowed_dirs:
                    p.enabled = False

            filtered_ties = [p for p in cfg.tie_pairs if p.axis_dir in allowed_dirs]

            qb1, qb2, qb3 = st.columns([1.0, 1.0, 1.15], gap="small")
            with qb1:
                quick_tie_b = int(
                    st.selectbox(
                        "Rộng b_GM (mm)",
                        [150, 200, 220, 250, 300, 350, 400],
                        index=1,
                        key=f"sub_q_tie_b_{ver}", help="Bề rộng tiết diện giằng móng nối các đài/đế móng (mm), thường chọn 250–300 mm."
                    )
                )
            with qb2:
                quick_tie_h = int(
                    st.selectbox(
                        "Cao h_GM (mm)",
                        [250, 300, 350, 400, 450, 500, 600, 700],
                        index=3,
                        key=f"sub_q_tie_h_{ver}", help="Chiều cao tiết diện giằng móng (mm), thường chọn 400–600 mm để đủ độ cứng khử lún lệch và mô-men lệch tâm móng biên."
                    )
                )
            with qb3:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                if st.button("Gán nhanh b×h GM", key=f"sub_btn_q_tie_{ver}", width="stretch"):
                    cfg.default_tie_b_mm = quick_tie_b
                    cfg.default_tie_h_mm = quick_tie_h
                    for p in filtered_ties:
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
                for p in filtered_ties
            ]
            tie_df = pd.DataFrame(tie_rows)
            edited_tie_df = st.data_editor(
                tie_df,
                key=f"sub_tie_pairs_ed_{ver}_{sel_dir_mode}_{tbl_rev}",
                hide_index=True,
                width="stretch",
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
            tie_by_id = {p.pair_id: p for p in cfg.tie_pairs}
            for _, row in edited_tie_df.iterrows():
                pid = str(row["pair_id"])
                if pid in tie_by_id:
                    tie_by_id[pid].enabled = bool(row["Bố trí"])
                    tie_by_id[pid].name = str(row["Tên GM"] or pid).strip()
                    tie_by_id[pid].b_mm = int(row["b (mm)"] or 200)
                    tie_by_id[pid].h_mm = int(row["h (mm)"] or 400)

        st.divider()

        # ==================================================================
        # PHẦN 2: ĐÀ KIỀNG (CỐT TẦNG 1: ±0.000 m)
        # ==================================================================
        st.markdown("#### 2️⃣ Đà kiềng (Cốt Tầng 1: ±0.000 m)")
        qp1, qp2, qp3, qp4 = st.columns([0.95, 0.95, 1.05, 0.95], gap="small")
        with qp1:
            quick_dk_b = int(
                st.selectbox(
                    "Rộng b_ĐK (mm)",
                    [150, 200, 220, 250, 300],
                    index=1,
                    key=f"sub_q_dk_b_{ver}", help="Bề rộng tiết diện đà kiềng / dầm nắp hầm tại cốt ±0.000 (mm), thường 200–250 mm (≥ dày tường tầng 1)."
                )
            )
        with qp2:
            quick_dk_h = int(
                st.selectbox(
                    "Cao h_ĐK (mm)",
                    [200, 250, 300, 350, 400, 450, 500],
                    index=3,
                    key=f"sub_q_dk_h_{ver}", help="Chiều cao tiết diện đà kiềng / dầm nắp hầm cốt ±0.000 (mm), sơ bộ chọn 350–500 mm tùy nhịp cột và tải sàn/tường."
                )
            )
        with qp3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("Gán nhanh b×h ĐK", key=f"sub_btn_q_dk_{ver}", width="stretch"):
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
            if st.button("Tắt hết ĐK" if all_dk_on else "Bật hết ĐK", key=f"sub_btn_tgl_dk_{ver}", width="stretch"):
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
                    key=f"sub_dk_wall_load_{ver}", help="Tải trọng tường xây tiêu chuẩn tầng 1 đặt lên hệ đà kiềng/giằng móng (kN/m) — tự đồng bộ sang Bước 2, FEM Bước 3 và thiết kế thép ĐK Bước 4."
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
            width="stretch",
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

        # ==================================================================
        # 3️⃣ BÁN HẦM / TẦNG HẦM BTCT (P2.2 — TƯỜNG CHẮN ĐẤT & CHỐNG ĐẨY NỔI)
        # ==================================================================
        st.divider()
        st.markdown("#### 3️⃣ Bán hầm / Tầng hầm BTCT (Đồng bộ từ Tab Thông tin dự án — Tinh chỉnh địa chất & chống đẩy nổi)")
        bm = getattr(info, "basement", None)
        if bm is not None:
            st.caption("ℹ️ Bật/tắt và hình học chính của Tầng hầm được khai báo chung với **Số tầng** tại Tab **1. Thông tin dự án** (có thể hiệu chỉnh chi tiết thêm ngay tại đây).")
            bm.enabled = st.checkbox(
                "✍️ Công trình có Bán hầm / Tầng hầm BTCT (đồng bộ Tab Thông tin dự án, 3D, Bước 4, BOQ, BBS & DXF)",
                value=bool(bm.enabled),
                key=f"sub_bm_en_{ver}", help="Bật để kích hoạt đồng bộ kết cấu Bán hầm / Tầng hầm BTCT (vách chắn đất, bản đáy, chống đẩy nổi, lò xo FEM, BOQ/BBS và tờ KC-HAM)."
            )
            if bm.enabled:
                bm_mode_opts = ["ban_ham", "ham_chim"]
                bm_mode_cur = bm.mode if bm.mode in bm_mode_opts else "ban_ham"
                bc1, bc2 = st.columns(2, gap="small")
                with bc1:
                    bm.mode = st.selectbox(
                        "✍️ Loại tầng hầm:",
                        bm_mode_opts,
                        index=bm_mode_opts.index(bm_mode_cur),
                        format_func=lambda k: "Bán hầm (nổi 1 phần)" if k == "ban_ham" else "Tầng hầm chìm hoàn toàn",
                        key=f"sub_bm_mode_{ver}", help="Bán hầm: một phần nổi trên cốt vỉa hè (tính thêm tải gió phần nổi theo TCVN 2737:2023); Hầm chìm: chôn hoàn toàn dưới mặt đất tự nhiên."
                    )
                with bc2:
                    up_opts = ["tu_trong_ket_cau", "coc_neo_chong_noi", "van_giam_ap"]
                    up_cur = bm.anti_uplift_method if bm.anti_uplift_method in up_opts else "tu_trong_ket_cau"
                    bm.anti_uplift_method = st.selectbox(
                        "✍️ Giải pháp chống đẩy nổi:",
                        up_opts,
                        index=up_opts.index(up_cur),
                        format_func=lambda k: {
                            "tu_trong_ket_cau": "Tự trọng kết cấu",
                            "coc_neo_chong_noi": "Cọc neo chống nổi",
                            "van_giam_ap": "Van giảm áp + bơm chìm",
                        }[k],
                        key=f"sub_bm_up_{ver}", help="Chọn phương án chống đẩy nổi (K_đn ≥ 1.15): dùng tự trọng kết cấu + bản đáy dày, hoặc bổ sung cọc neo chịu nhổ theo TCVN 10304:2025."
                    )

                bc3, bc4, bc5, bc6 = st.columns(4, gap="small")
                with bc3:
                    bm.clear_height_m = float(
                        st.number_input("✍️ Cao thông thủy (m)", 1.9, 4.0, float(bm.clear_height_m or 2.4), 0.1, key=f"sub_bm_ch_{ver}", help="Chiều cao thông thủy tầng hầm từ mặt sàn đáy hầm đến đáy dầm/sàn nắp hầm (nhà phố gara thường chọn 2.2–2.6 m).")
                    )
                with bc4:
                    max_bur = 4.2 if bm.mode == "ham_chim" else float(bm.clear_height_m)
                    cur_bur = min(max_bur, max(0.8, float(bm.buried_depth_m or 1.6)))
                    bm.buried_depth_m = float(
                        st.number_input("✍️ Chiều sâu chôn (m)", 0.8, max(0.9, max_bur), cur_bur, 0.1, key=f"sub_bm_bd_{ver}", help="Chiều sâu chôn đất từ mặt đất tự nhiên xung quanh xuống đáy bản sàn hầm (m) — quyết định áp lực ngang đất & lực đẩy nổi thủy tĩnh.")
                    )
                with bc5:
                    w_opts = [200, 220, 250, 300, 350, 400]
                    w_cur = int(bm.wall_thick_mm or 250)
                    if w_cur not in w_opts:
                        w_cur = 250
                    bm.wall_thick_mm = int(st.selectbox("✍️ Dày vách (mm)", w_opts, index=w_opts.index(w_cur), key=f"sub_bm_tw_{ver}", help="Chiều dày vách chắn đất BTCT tầng hầm (TCVN 5574:2018: thường chọn 200–300 mm để chống thấm và chịu uốn/cắt áp lực đất)."))
                with bc6:
                    b_opts = [250, 300, 350, 400, 450, 500]
                    b_cur = int(bm.bottom_slab_mm or 300)
                    if b_cur not in b_opts:
                        b_cur = 300
                    bm.bottom_slab_mm = int(st.selectbox("✍️ Dày bản đáy (mm)", b_opts, index=b_opts.index(b_cur), key=f"sub_bm_tb_{ver}", help="Chiều dày bản đáy BTCT tầng hầm (thường 250–400 mm để chống thấm, chống chọc thủng chân cột và tăng trọng lượng chống đẩy nổi)."))

                bc7, bc8, bc9 = st.columns(3, gap="small")
                with bc7:
                    bm.surcharge_q_kPa = float(
                        st.number_input("✍️ Hoạt tải mặt đất ngoài (kPa)", 0.0, 30.0, float(bm.surcharge_q_kPa or 10.0), 1.0, key=f"sub_bm_q_{ver}", help="Hoạt tải phân bố trên mặt đất kề ngoài vách hầm (kPa): vỉa hè/nhà kề thường lấy 5–10 kPa; đường xe cơ giới lấy 10–20 kPa.")
                    )
                with bc8:
                    bm.soil_phi_deg = float(
                        st.number_input("✍️ Góc ma sát trong φ (°)", 12.0, 38.0, float(bm.soil_phi_deg or 24.0), 1.0, key=f"sub_bm_phi_{ver}", help="Góc ma sát trong φ (°) của đất đắp sau lưng vách hầm dùng tính hệ số áp lực đất chủ động Ka = tan²(45° - φ/2) theo TCVN 9362:2012.")
                    )
                with bc9:
                    sync_zw = float(getattr(soil, "groundwater_depth_m", 3.0) or 3.0) if soil is not None else 3.0
                    cur_zw = sync_zw if float(bm.water_table_depth_m) < 0 else float(bm.water_table_depth_m)
                    bm.water_table_depth_m = float(
                        st.number_input("✍️ Mực nước ngầm (m)", 0.0, 15.0, cur_zw, 0.2, key=f"sub_bm_zw_{ver}", help="Độ sâu mực nước ngầm tính từ mặt đất tự nhiên (m); nhập < 0 nếu bỏ qua áp lực thủy tĩnh/đẩy nổi nước ngầm.")
                    )

                if bm.anti_uplift_method == "coc_neo_chong_noi":
                    ac1, ac2 = st.columns(2, gap="small")
                    with ac1:
                        bm.anchor_pile_count = int(
                            st.number_input("✍️ Số cọc neo chống nổi (0=tự động)", 0, 60, int(bm.anchor_pile_count or 0), 1, key=f"sub_bm_anc_{ver}", help="Số lượng cọc neo chịu kéo chống đẩy nổi cho bản đáy hầm (nhập 0 để hệ thống tự tính theo lưới cột & lực đẩy nổi dư).")
                        )
                    with ac2:
                        bm.anchor_pile_tension_kN = float(
                            st.number_input("✍️ Sức chịu nhổ 1 cọc (kN)", 40.0, 400.0, float(bm.anchor_pile_tension_kN or 120.0), 10.0, key=f"sub_bm_ant_{ver}", help="Sức chịu kéo/nhổ thiết kế của 1 cọc neo (kN) xác định theo ma sát thành cọc giảm trừ theo TCVN 10304:2025.")
                        )

                rc1, rc2, rc3 = st.columns([1.2, 1.0, 1.0], gap="small")
                with rc1:
                    bm.has_ramp = st.checkbox("☑️ Có ram dốc xe xuống hầm", value=bool(bm.has_ramp), key=f"sub_bm_ramp_{ver}", help="Bật nếu có đường dốc xe xuống bán hầm/tầng hầm để tự động tính bê tông, ván khuôn, cốt thép ram dốc vào BOQ/BBS.")
                if bm.has_ramp:
                    with rc2:
                        bm.ramp_length_m = float(
                            st.number_input("✍️ Dài ram dốc (m)", 2.5, 12.0, float(bm.ramp_length_m or 5.5), 0.5, key=f"sub_bm_rl_{ver}", help="Chiều dài chiếu bằng của đoạn ram dốc xe xuống hầm (m); độ dốc khuyến nghị ≤ 15–18% cho ô tô nhà phố.")
                        )
                    with rc3:
                        bm.ramp_width_m = float(
                            st.number_input("✍️ Rộng ram dốc (m)", 2.0, 5.0, float(bm.ramp_width_m or 2.8), 0.1, key=f"sub_bm_rw_{ver}", help="Chiều rộng thông thủy của ram dốc xe (m); nhà phố thường chọn 2.6–3.2 m cho xe con.")
                        )

                above_preview = 0.0 if bm.mode == "ham_chim" else max(0.0, float(bm.clear_height_m) - float(bm.buried_depth_m))
                st.caption(
                    f"📌 Hầm **{bm.clear_height_m:.2f} m** (chôn **-{bm.buried_depth_m:.2f} m**, nổi **+{above_preview:.2f} m**) • "
                    f"Vách **{bm.wall_thick_mm} mm** • Bản đáy **{bm.bottom_slab_mm} mm** • MNN **-{bm.water_table_depth_m:.2f} m**."
                )

    # Lưu đồng bộ toàn bộ thay đổi trước khi dựng Bản vẽ Phần ngầm duy nhất bên phải
    resolved = save_substructure_config(info, cfg)
    summary = resolved.boq_summary()
    foundations_cad, strips_cad, oob_codes = _build_cad_foundations_from_layout(info, layout)
    show_bnd = bool(layout.get("show_boundary", True))
    bnd_off = float(layout.get("boundary_offset_m", 0.15) or 0.15)

    with right_col:
        _sub_role_ui = (
            info.get_sub_column_role_labels()
            if hasattr(info, "get_sub_column_role_labels")
            else {"is_basement": False, "plinth_label": "Đà kiềng", "height_sym": "H_cổ"}
        )
        _dk_lbl_ui = str(_sub_role_ui.get("plinth_label") or "Đà kiềng")
        _h_sym_ui = str(_sub_role_ui.get("height_sym") or "H_cổ")
        st.markdown(f"#### 📐 Bản vẽ Phần ngầm (Móng — Giằng móng — {_dk_lbl_ui})")
        sub_chart_box = st.container()

        view_mode = st.radio(
            "✍️ Chế độ bản vẽ 2D:",
            ["📐 Mặt bằng 2D (AutoCAD TCVN)", "🏗️ Mặt đứng 2D (Cao độ)"],
            horizontal=True,
            key=f"sub_cad_view_mode_{ver}", help="Chuyển nhanh giữa Mặt bằng Phần ngầm và Mặt cắt đứng Móng – Cổ móng/Hầm – Giằng móng – Đà kiềng."
        )
        is_elev_mode = "Mặt đứng" in view_mode

        t1, t2, t3 = st.columns(3, gap="small")
        with t1:
            show_fnd = st.checkbox("☑️ Hiện Móng", value=True, key=f"sub_show_fnd_{ver}", help="Bật/tắt hiển thị lớp đế móng hoặc đài cọc trên bản vẽ phần ngầm 2D.")
        with t2:
            show_tie = st.checkbox("☑️ Hiện Giằng móng", value=True, key=f"sub_show_tie_{ver}", help="Bật/tắt hiển thị hệ giằng móng (cốt đỉnh móng) trên bản vẽ phần ngầm 2D.")
        with t3:
            show_dk = st.checkbox(f"☑️ Hiện {_dk_lbl_ui}", value=True, key=f"sub_show_dk_{ver}", help="Bật/tắt hiển thị hệ Đà kiềng / Dầm nắp hầm tại cốt ±0.000 trên bản vẽ phần ngầm 2D.")

        cut_dir = "X"
        cut_axis = grid.y_labels[0] if grid.y_labels else "A"
        if is_elev_mode:
            ec1, ec2 = st.columns(2, gap="small")
            with ec1:
                cut_dir_lbl = st.selectbox(
                    "✍️ Phương mặt cắt đứng:",
                    ["Cắt dọc Phương X (theo trục A, B...)", "Cắt dọc Phương Y (theo trục 1, 2...)"],
                    key=f"sub_elev_dir_{ver}", help="Chọn phương cắt đứng phần ngầm dọc trục X (mặt tiền) hoặc dọc trục Y (chiều sâu)."
                )
                cut_dir = "X" if "Phương X" in cut_dir_lbl else "Y"
            with ec2:
                axis_opts = list(grid.y_labels) if cut_dir == "X" else list(grid.x_labels)
                cut_axis = st.selectbox(
                    "✍️ Chọn trục cắt:",
                    axis_opts,
                    key=f"sub_elev_axis_{ver}_{cut_dir}", help="Chọn trục lưới cụ thể để trích mặt cắt đứng phần ngầm thể hiện rõ cao độ móng, cổ cột/hầm và đà kiềng."
                )

        _bm_el_info = None
        if hasattr(info, "get_basement_elevations"):
            _bm_raw_e = info.get_basement_elevations()
            if _bm_raw_e.get("enabled"):
                _bm_el_info = dict(_bm_raw_e)
                _bm_el_info["wall_thick_m"] = max(0.20, float(getattr(info.basement, "wall_thick_mm", 250) or 250) / 1000.0)
                _bm_el_info["above_ground_m"] = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0

        sig_payload = {
            "mode": view_mode,
            "ft": ft,
            "show": [show_fnd, show_tie, show_dk, show_bnd, bnd_off],
            "hl": highlight_uid,
            "cut": [cut_dir, cut_axis],
            "neck_h": neck_h,
            "xs": list(grid.x_spans_m),
            "ys": list(grid.y_spans_m),
            "xl": list(grid.x_labels),
            "yl": list(grid.y_labels),
            "bm": _bm_el_info,
            "fnds": foundations_cad,
            "strips": strips_cad,
            "ties": [t.to_dict() for t in resolved.active_tie_beams],
            "plinths": [p.to_dict() for p in resolved.active_plinth_beams],
        }
        cad_sig = hashlib.md5(json.dumps(sig_payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:10]

        from utils.perf_cache import cached_plotly_figure

        if is_elev_mode:
            fig_cad = cached_plotly_figure(
                "substructure_elev_2d",
                sig_payload,
                lambda: plot_substructure_elevation_2d(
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
                    height=640,
                    basement_info=_bm_el_info,
                ),
            )
        else:
            fig_cad = cached_plotly_figure(
                "substructure_plan_2d",
                sig_payload,
                lambda: plot_substructure_cad_tcvn(
                    x_spans=grid.x_spans_m,
                    y_spans=grid.y_spans_m,
                    resolved=resolved,
                    foundations=foundations_cad,
                    x_labels=grid.x_labels,
                    y_labels=grid.y_labels,
                    title=f"MẶT BẰNG PHẦN NGẦM ({ft.upper()}) — MÓNG • GIẰNG MÓNG • {_dk_lbl_ui.upper()}",
                    height=640,
                    show_foundations=show_fnd,
                    show_tie_beams=show_tie,
                    show_plinth_beams=show_dk,
                    show_boundary=show_bnd,
                    boundary_offset_m=bnd_off,
                    highlight_uid=highlight_uid,
                    strips=strips_cad,
                ),
            )

        with sub_chart_box:
            st.plotly_chart(
                fig_cad,
                width="stretch",
                key=f"substructure_cad_{ver}_{cad_sig}",
                config=plotly_cfg or {"scrollZoom": True, "displaylogo": False},
            )

        if show_bnd and show_fnd:
            if oob_codes:
                st.warning(
                    f"⚠️ Phát hiện **{len(oob_codes)} móng đang mở rộng ra ngoài biên lưới**: {', '.join(oob_codes[:8])}. "
                    "Bấm **🏛️ Căn theo vị trí cột** để ép biên tự động theo cột góc/biên (hoặc giữ nguyên nếu cạnh đó là mặt thoáng)."
                )
            else:
                st.success("✅ Toàn bộ mặt bằng móng nằm gọn trong ranh đất công trình.")

        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Giằng móng hiệu lực", f"{summary['tie_count']} đoạn", f"ΣL = {summary['tie_length_total_m']} m")
        m2.metric(f"{_dk_lbl_ui} hiệu lực", f"{summary['plinth_count']} đoạn", f"ΣL = {summary['plinth_length_total_m']} m")
        m3.metric(
            f"Chiều sâu Df = {_h_sym_ui}",
            f"{neck_h:.2f} m",
            f"Loại trùng: {summary['suppressed_plinth_count']} ĐK" if resolved.same_elevation else f"Đỉnh GM: {z_tie_str}",
        )

    return cfg, resolved
