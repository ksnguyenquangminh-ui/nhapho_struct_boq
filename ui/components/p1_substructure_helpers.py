"""Hằng số và các hàm tính toán/đồng bộ lõi cho Tab 5 Phần ngầm (tách từ p1_substructure_tab.py)."""

from __future__ import annotations

import hashlib
import json
import math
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

_FND_POS_MODE_OPTIONS = [
    ("auto", "Tự động (theo cột)"),
    ("corner", "Móng góc"),
    ("edge", "Móng biên"),
    ("inner", "Móng giữa"),
]
_FND_POS_CODE_TO_LBL = dict(_FND_POS_MODE_OPTIONS)
_FND_POS_CODES = [c for c, _ in _FND_POS_MODE_OPTIONS]

_EDGE_SIDE_OPTIONS = [
    ("auto", "Tự động theo lưới"),
    ("x+", "Ép biên Trái (X+)"),
    ("x-", "Ép biên Phải (X-)"),
    ("y+", "Ép biên Trước (Y+)"),
    ("y-", "Ép biên Sau (Y-)"),
]
_EDGE_SIDE_CODES = [c for c, _ in _EDGE_SIDE_OPTIONS]
_EDGE_SIDE_TO_LBL = dict(_EDGE_SIDE_OPTIONS)

_CORNER_SIDE_OPTIONS = [
    ("auto", "Tự động theo góc lưới"),
    ("x+y+", "Góc Trái – Trước (X+, Y+)"),
    ("x-y+", "Góc Phải – Trước (X-, Y+)"),
    ("x+y-", "Góc Trái – Sau (X+, Y-)"),
    ("x-y-", "Góc Phải – Sau (X-, Y-)"),
]
_CORNER_SIDE_CODES = [c for c, _ in _CORNER_SIDE_OPTIONS]
_CORNER_SIDE_TO_LBL = dict(_CORNER_SIDE_OPTIONS)

_STRIP_POS_OPTIONS = [
    ("auto", "Tự động (theo cột)"),
    ("edge", "Móng biên"),
    ("inner", "Móng giữa"),
    ("edge_flip", "Biên đảo chiều"),
]
_STRIP_POS_CODES = [c for c, _ in _STRIP_POS_OPTIONS]
_STRIP_POS_TO_LBL = dict(_STRIP_POS_OPTIONS)

_DK_POS_MODE_TO_LBL = {
    "auto": "Tự động",
    "edge": "Đà kiềng biên",
    "inner": "Đà kiềng giữa",
    "edge_flip": "Biên đảo chiều",
}
_DK_POS_LBL_TO_MODE = {v: k for k, v in _DK_POS_MODE_TO_LBL.items()}
_DK_POS_LABELS = list(_DK_POS_MODE_TO_LBL.values())


def get_default_substructure_layer_visibility(
    active_sub: str,
    same_elevation: bool,
) -> Tuple[bool, bool, bool]:
    """
    Trả về bộ mặc định (show_fnd, show_tie, show_dk) theo cao độ & sub-tab đang chọn:
    - Chung 1 cao độ (same_elevation=True): hiện mặc định cả 3 lớp (True, True, True).
    - Khác cao độ (same_elevation=False):
      + Tab 'plinth' (Đà kiềng): chỉ hiện Đà kiềng (False, False, True).
      + Tab 'fnd' / 'tie' / khác: hiện Móng + Giằng móng, ẩn Đà kiềng (True, True, False).
    """
    if bool(same_elevation):
        return (True, True, True)
    if str(active_sub or "fnd") == "plinth":
        return (False, False, True)
    return (True, True, False)


def _encode_edge_side(ex: Optional[int], ey: Optional[int], pos_ov: str) -> str:
    if pos_ov == "corner":
        if ex in (-1, 1) and ey in (-1, 1):
            return f"x{'+' if ex > 0 else '-'}y{'+' if ey > 0 else '-'}"
        return "auto"
    if pos_ov == "edge":
        if ex == 1 and ey not in (-1, 1):
            return "x+"
        if ex == -1 and ey not in (-1, 1):
            return "x-"
        if ey == 1 and ex not in (-1, 1):
            return "y+"
        if ey == -1 and ex not in (-1, 1):
            return "y-"
        return "auto"
    return "auto"


def _decode_edge_side(side_code: str) -> Tuple[Optional[int], Optional[int]]:
    mapping: Dict[str, Tuple[Optional[int], Optional[int]]] = {
        "auto": (None, None),
        "x+": (1, None),
        "x-": (-1, None),
        "y+": (None, 1),
        "y-": (None, -1),
        "x+y+": (1, 1),
        "x-y+": (-1, 1),
        "x+y-": (1, -1),
        "x-y-": (-1, -1),
    }
    return mapping.get(str(side_code or "auto"), (None, None))


def _inject_sticky_substructure_css() -> None:
    """Ghim cột Bản vẽ Phần ngầm bên phải cố định khi cuộn trang."""
    st.markdown(
        """
<style>
div[data-testid="stHorizontalBlock"]:has(.ng-sub-sticky-anchor) {
    align-items: flex-start !important;
}
div[data-testid="stHorizontalBlock"]:has(.ng-sub-sticky-anchor) > div[data-testid="stColumn"]:last-child {
    position: sticky !important;
    top: 3.2rem !important;
    align-self: flex-start !important;
    z-index: 2;
}
</style>
""",
        unsafe_allow_html=True,
    )


def _render_foundation_tcvn_guide() -> None:
    """Bảng hướng dẫn chọn thông số thiết lập chung bản vẽ mặt bằng móng theo TCVN."""
    st.markdown(
        r"""
#### 📖 Hướng dẫn Thiết lập Mặt bằng Móng theo TCVN

| Thông số thiết lập | Quy định khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Khoảng cách tim cọc** | $s \ge 3d$ với cọc ma sát (nhà phố thường dùng $3.0d$); có thể giảm tới $2.5d$ với cọc chống đặt vào lớp đất tốt/đá. | **TCVN 10304:2025** *(Thiết kế móng cọc)* / TCVN 10304:2014 |
| **Mép cọc → mép đài** | $\ge \max(0.5d,\; 150\text{–}250\text{ mm})$; thực tế thi công nhà phố chọn $200\text{–}250\text{ mm}$ để đảm bảo chiều dài neo thép đài & chống chọc thủng. | **TCVN 10304:2025** & **TCVN 5574:2018** |
| **Tự căn theo cột biên/góc** | Hệ thống tự ép mép ngoài Móng góc (2 biên), Móng biên (1 biên) và đặt đồng tâm Móng giữa; có thể tùy biến lại từng móng khi cần. | **TCVN 9362:2012** *(Thiết kế nền nhà và công trình)* |
| **Chiều sâu chôn móng $D_f$** | Tự động lấy bằng **Chiều dài cổ cột** (hoặc sâu đáy hầm) từ Tab 1; đáy móng đặt vào lớp đất tự nhiên ổn định. | **TCVN 9362:2012** |
| **Chiều cao đài móng $H$** | Móng đơn: $H \ge 400\text{–}500\text{ mm}$; Đài cọc: $H \ge 600\text{–}800\text{ mm}$ (ngàm đầu cọc $100\text{ mm}$ & chống chọc thủng). | **TCVN 5574:2018** & **TCVN 10304:2025** |
"""
    )


def _axis_tributary_area_m2(info: Any, axis_id: str) -> float:
    """Tính diện tích truyền tải hình học sơ bộ (m²) cho 1 vị trí cột trục '1-A'."""
    grid = getattr(info, "grid", None)
    if grid is None:
        return 16.0
    xs = [float(s) for s in (getattr(grid, "x_spans_m", None) or [4.0])]
    ys = [float(s) for s in (getattr(grid, "y_spans_m", None) or [4.5])]
    xl = list(getattr(grid, "x_labels", None) or [str(i + 1) for i in range(len(xs) + 1)])
    yl = list(getattr(grid, "y_labels", None) or [chr(ord("A") + i) for i in range(len(ys) + 1)])

    parts = str(axis_id or "").split("-")
    if len(parts) != 2 or parts[0] not in xl or parts[1] not in yl:
        return max(4.0, (sum(xs) / max(len(xs), 1)) * (sum(ys) / max(len(ys), 1)))
    ix = xl.index(parts[0])
    iy = yl.index(parts[1])

    lx = (0.5 * xs[ix - 1] if ix > 0 else 0.0) + (0.5 * xs[ix] if ix < len(xs) else 0.0)
    ly = (0.5 * ys[iy - 1] if iy > 0 else 0.0) + (0.5 * ys[iy] if iy < len(ys) else 0.0)
    return max(3.5, lx * ly)


def _pick_closest_opt(val: float, options: List[int]) -> int:
    for opt in options:
        if opt >= val:
            return opt
    return options[-1]


def sync_single_foundation_to_draft(
    info: Any,
    item_or_strip: Dict[str, Any],
    fnd_els: Optional[List[Any]],
    draft: Optional[Dict[str, Tuple[int, int]]],
) -> int:
    """Đồng bộ trực tiếp 1 móng / dải móng vừa xác nhận thay đổi vào bảng Sơ bộ Kích thước (draft)."""
    if not fnd_els or draft is None:
        return 0
    ft = str(getattr(info.soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"
    updated = 0
    for el in fnd_els:
        el_id = str(getattr(el, "element_id", "") or "")
        if is_strip:
            code = str(item_or_strip.get("code", "") or "")
            albl = str(item_or_strip.get("axis_label", "") or "")
            if (code and code in el_id) or (albl and albl in el_id):
                w_mm = int(round(float(item_or_strip.get("width_m", 1.2)) * 1000))
                h_cur = int(draft[el.uid][1]) if el.uid in draft else int(getattr(el, "rec_h_mm", 500) or 500)
                draft[el.uid] = (w_mm, h_cur)
                updated += 1
        else:
            ax = str(item_or_strip.get("axis", "") or "")
            code = str(item_or_strip.get("code", "") or "")
            ax_alt = ax.replace("-", "")
            if (ax and ax in el_id) or (ax_alt and ax_alt in el_id) or (code and code in el_id):
                if is_pile:
                    draft[el.uid] = (
                        int(item_or_strip.get("n_piles", 2) or 2),
                        int(round(float(item_or_strip.get("h_m", 0.70) or 0.70) * 1000)),
                    )
                else:
                    draft[el.uid] = (
                        int(round(float(item_or_strip.get("b_m", 1.20) or 1.20) * 1000)),
                        int(round(float(item_or_strip.get("l_m", 1.40) or 1.40) * 1000)),
                    )
                updated += 1
    return updated


def suggest_substructure_by_stories(
    info: Any,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
) -> Dict[str, Any]:
    """
    Đề xuất sơ bộ toàn bộ kích thước Phần ngầm (Móng + Giằng móng + Đà kiềng) theo Số tầng,
    diện truyền tải từng cột và Địa chất SSOT (Tab 1) — luôn giữ nguyên Loại móng đang chọn.
    """
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)
    neck_h = sync_foundation_depth_with_neck(info)
    layout = ensure_foundation_layout(info)
    cfg = get_or_sync_substructure_config(info)

    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    n_st = max(1, int(getattr(info, "num_stories", 3) or 3))
    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    n_eff = float(n_st) + (0.8 if has_bm else 0.0)

    r0 = max(40.0, float(getattr(soil, "soil_bearing_R0_kPa", 120.0) or 120.0))
    r_net = max(25.0, r0 - 20.0 * neck_h)
    p_tk = max(150.0, float(getattr(soil, "pile_capacity_kN", 350.0) or 350.0))
    pile_sec = int(getattr(soil, "pile_section_mm", 250) or 250)
    sp_d = float(layout.get("pile_spacing_d", 3.0) or 3.0)
    ec_m = float(layout.get("pile_edge_clear_m", 0.25) or 0.25)

    q_floor_kN_m2 = 12.5

    if is_strip:
        x_tot = sum(float(s) for s in getattr(grid, "x_spans_m", [4.0]))
        y_tot = sum(float(s) for s in getattr(grid, "y_spans_m", [4.5]))
        total_area = max(12.0, x_tot * y_tot)
        active_strips = [s for s in layout.get("strips", []) if bool(s.get("active", True))]
        if not active_strips:
            active_strips = list(layout.get("strips", []))
        total_strip_len = sum(
            (x_tot if str(s.get("axis_dir", "Y")).upper() == "X" else y_tot) for s in active_strips
        )
        total_strip_len = max(4.0, total_strip_len)
        n_total_kN = n_eff * q_floor_kN_m2 * total_area
        q_line = n_total_kN / total_strip_len
        w_req = max(0.8, min(2.6, math.ceil((1.15 * q_line / r_net) * 10.0) / 10.0))
        bw_req = 0.30 if n_st <= 4 else 0.35
        for stp in layout.get("strips", []):
            stp["width_m"] = round(w_req, 2)
            stp["beam_w_m"] = bw_req
            stp["position_override"] = "auto"
            stp["manual_ecc"] = False
        fnd_desc = f"Móng băng B={w_req:.1f} m (dầm {int(bw_req*1000)} mm)"
    elif is_pile:
        p_allow = max(80.0, p_tk / 1.15)
        pile_counts: List[int] = []
        for it in layout.get("items", []):
            if it.get("is_custom", False):
                continue
            a_trib = _axis_tributary_area_m2(info, str(it.get("axis", "")))
            n_col_kN = max(140.0, n_eff * q_floor_kN_m2 * a_trib)
            n_p = max(2, min(6, int(math.ceil(n_col_kN / p_allow))))
            it["n_piles"] = n_p
            bx, ly = calc_auto_pile_cap_dims(n_p, str(it.get("orientation", "Phương X")), pile_sec, sp_d, ec_m)
            it["b_m"], it["l_m"] = bx, ly
            it["h_m"] = 0.65 if n_p <= 2 else (0.75 if n_p <= 4 else 0.85)
            it["position_override"] = "auto"
            it["manual_ecc"] = False
            pile_counts.append(n_p)
        lo_p = min(pile_counts) if pile_counts else 2
        hi_p = max(pile_counts) if pile_counts else 2
        fnd_desc = f"Đài cọc {lo_p}–{hi_p} cọc {pile_sec}×{pile_sec} (P_tk={p_tk:.0f} kN)"
    else:
        b_list: List[float] = []
        for it in layout.get("items", []):
            if it.get("is_custom", False):
                continue
            a_trib = _axis_tributary_area_m2(info, str(it.get("axis", "")))
            n_col_kN = max(120.0, n_eff * q_floor_kN_m2 * a_trib)
            a_req = max(0.81, 1.15 * n_col_kN / r_net)
            b_m = max(1.0, min(3.2, math.ceil(math.sqrt(a_req) * 10.0) / 10.0))
            l_m = min(3.6, round(b_m + 0.2, 1))
            h_m = 0.40 if l_m <= 1.4 else (0.50 if l_m <= 2.0 else (0.60 if l_m <= 2.6 else 0.70))
            it["b_m"] = round(b_m, 2)
            it["l_m"] = round(l_m, 2)
            it["h_m"] = h_m
            it["position_override"] = "auto"
            it["manual_ecc"] = False
            b_list.append(b_m)
        lo_b = min(b_list) if b_list else 1.2
        hi_b = max(b_list) if b_list else 1.4
        fnd_desc = f"Móng đơn B={lo_b:.1f}–{hi_b:.1f} m (R_net={r_net:.0f} kPa)"

    # Tự căn biên móng góc/biên theo vị trí cột
    auto_align_foundations_from_columns(info, layout, force_non_concentric=True)

    # Đề xuất tiết diện Giằng móng & Đà kiềng theo nhịp lớn nhất & số tầng
    all_spans = [float(s) for s in (getattr(grid, "x_spans_m", None) or [4.0])] + [
        float(s) for s in (getattr(grid, "y_spans_m", None) or [4.5])
    ]
    max_span_m = max(all_spans) if all_spans else 4.5

    tie_b = 300 if (is_pile or n_st >= 5) else (250 if n_st >= 3 else 200)
    tie_h_min = 450 if (is_pile or n_st >= 4) else 400
    tie_h = _pick_closest_opt(max(tie_h_min, max_span_m * 1000.0 / 10.5), [250, 300, 350, 400, 450, 500, 600, 700])

    dk_b = 250 if n_st >= 5 else 200
    dk_h = _pick_closest_opt(max(350.0, max_span_m * 1000.0 / 12.0), [200, 250, 300, 350, 400, 450, 500])

    cfg.default_tie_b_mm = tie_b
    cfg.default_tie_h_mm = tie_h
    for p in cfg.tie_pairs:
        p.b_mm = tie_b
        p.h_mm = tie_h

    cfg.default_plinth_b_mm = dk_b
    cfg.default_plinth_h_mm = dk_h
    for b in cfg.plinth_beams:
        b.b_mm = dk_b
        b.h_mm = dk_h

    save_substructure_config(info, cfg)

    layout["prelim_suggested"] = True
    layout["prelim_suggested_ftype"] = ft

    # Đồng bộ lại draft bảng sơ bộ
    if fnd_els and draft is not None:
        if is_strip:
            for stp in layout.get("strips", []):
                sync_single_foundation_to_draft(info, stp, fnd_els, draft)
        else:
            for it in layout.get("items", []):
                sync_single_foundation_to_draft(info, it, fnd_els, draft)

    warn_msg = ""
    if ft == "Móng đơn" and (r0 < 100.0 or n_st >= 4):
        warn_msg = (
            f"Công trình {n_st} tầng trên nền R = {r0:.0f} kPa đang chọn Móng đơn — "
            "cân nhắc chuyển sang **Móng băng** hoặc **Móng cọc ép** để tránh lún lệch / giao nhau đế móng."
        )
    elif ft == "Móng băng" and r0 < 85.0 and n_st >= 4:
        warn_msg = (
            f"Công trình {n_st} tầng trên nền yếu (R = {r0:.0f} kPa) — "
            "khuyến nghị cân nhắc **Móng cọc ép** theo TCVN 10304:2025."
        )

    return {
        "foundation_type": ft,
        "tie_sec_mm": (tie_b, tie_h),
        "plinth_sec_mm": (dk_b, dk_h),
        "summary_text": (
            f"Đã đề xuất sơ bộ cho nhà {n_st} tầng{' (+Hầm)' if has_bm else ''}: "
            f"{fnd_desc} • Giằng móng {tie_b}×{tie_h} mm • Đà kiềng {dk_b}×{dk_h} mm (đã tự căn biên theo cột)."
        ),
        "warning_text": warn_msg,
    }


def _sync_draft_changes_into_layout(
    info: Any,
    layout: Dict[str, Any],
    fnd_els: Optional[List[Any]],
    draft: Optional[Dict[str, Tuple[int, int]]],
    ver: int,
) -> None:
    """
    Khi người dùng vừa sửa kích thước / số cọc trong Bảng Sơ bộ Móng (draft),
    đồng bộ tức thì vào layout['items'] để Bản vẽ Phần ngầm cập nhật ngay.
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


def _build_cad_foundations_from_layout(
    info: Any,
    layout: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[str]]:
    """
    Trích xuất danh sách móng đơn / đài cọc, móng băng trực tiếp từ foundation_layout.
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
    show_bnd = bool(layout.get("show_boundary", False))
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
            if (
                ax_id
                and not it.get("is_custom", False)
                and hasattr(info, "is_column_active")
                and not info.is_column_active(ax_id, story_index=(-1 if has_bm_c else 0))
            ):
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
