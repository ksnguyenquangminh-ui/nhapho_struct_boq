"""
ui/components/p1_substructure_tab.py
Giao diện hợp nhất dạng Workbench 2 cột (Trái: Sub-tab gọn | Phải: Bản vẽ Sticky thông minh) cho Tab 5: 'Phần ngầm'.

Bố cục Cột trái:
  1. 🧱 Móng        : Khối hợp nhất [Thao tác nhanh + Quy cách + Tinh chỉnh từng móng (Móng góc/biên/giữa + nút Xác nhận thay đổi)]
                      đặt PHÍA TRÊN Bảng Sơ bộ Kích thước Móng (mặc định rỗng khi chưa nhấn Đề xuất sơ bộ theo số tầng).
  2. 🔗 Giằng móng  : Phương bố trí + Gán nhanh b×h + Bảng từng cặp giằng móng.
  3. 📏 Đà kiềng    : Gán nhanh b×h + Bật/tắt nhanh + Bảng nhịp đà kiềng có cột Vị trí ĐK (Tự động / Đà kiềng biên / Đà kiềng giữa / Biên đảo chiều).
  4. 🚗 Ram dốc Hầm : (Chỉ hiện khi bật Tầng hầm ở Tab 1) Cấu tạo hình học Ram dốc + thẻ dẫn hướng sang Bước 2 → Tải trọng Hầm.

Cột phải (Sticky):
  - Không vẽ đường ranh đất thừa (nhà phố lưới trục trùng ranh đất).
  - Tự động bật/tắt 3 lớp theo cao độ & sub-tab đang đứng:
    + Chung cao độ (H_cổ = 0, không hầm): mặc định hiện cả 3 lớp (Móng + Giằng móng + Đà kiềng).
    + Khác cao độ: vào tab Móng / Giằng móng mặc định hiện Móng + Giằng móng (ẩn Đà kiềng);
      vào tab Đà kiềng mặc định chỉ hiện Đà kiềng (ẩn Móng + Giằng móng).
    + Người dùng vẫn có thể tự tích bật/tắt bất kỳ nút Hiện nào theo nhu cầu.
"""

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


def render_substructure_tie_plinth_editor(
    info: Any,
    ver: int,
    fnd_els: Optional[List[Any]] = None,
    draft: Optional[Dict[str, Tuple[int, int]]] = None,
    plotly_cfg: Optional[Dict[str, Any]] = None,
    render_foundation_inputs_cb: Optional[Callable[[], bool]] = None,
    is_prelim_suggested: bool = True,
) -> Tuple[SubstructureBeamConfig, ResolvedSubstructure]:
    """
    Giao diện Phần ngầm Workbench 2 cột (Cột trái Sub-tab ngang | Cột phải Bản vẽ Sticky thông minh).
    """
    _inject_sticky_substructure_css()
    neck_h = sync_foundation_depth_with_neck(info)
    layout = ensure_foundation_layout(info)
    # Luôn tự động căn biên móng góc / móng biên / móng giữa theo vị trí cột (tôn trọng các móng đã tùy biến)
    auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
    layout["show_boundary"] = False

    cfg = get_or_sync_substructure_config(info)
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)

    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    is_pile = ft == "Móng cọc ép"
    is_strip = ft == "Móng băng"

    z_plinth_str = "±0.000 m"
    z_tie_str = "±0.000 m" if abs(neck_h) <= 1e-6 else f"-{neck_h:.3f} m"

    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    _sub_role_ui = (
        info.get_sub_column_role_labels()
        if hasattr(info, "get_sub_column_role_labels")
        else {"is_basement": False, "plinth_label": "Đà kiềng", "height_sym": "H_cổ"}
    )
    _dk_lbl_ui = str(_sub_role_ui.get("plinth_label") or "Đà kiềng")
    _h_sym_ui = str(_sub_role_ui.get("height_sym") or "H_cổ")

    if has_bm:
        _bm_lbl_st = "Bán hầm" if str(getattr(bm, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm"
        _bm_ch_st = max(1.80, float(getattr(bm, "clear_height_m", 2.40) or 2.40))
        _bm_tb_st = max(0.20, float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0)
        st.info(
            f"🏢 **Đồng bộ {_bm_lbl_st} (SSOT Tab 1):** Sàn hầm **-{_bm_ch_st:.2f} m**, bản đáy **{int(round(_bm_tb_st*1000))} mm** → "
            f"**Đỉnh Móng & Giằng móng:** **{z_tie_str}** • **{_dk_lbl_ui}:** **{z_plinth_str}** • "
            "*(Áp lực đất–nước & chống đẩy nổi chỉnh tại **Bước 2 → 5. Tải trọng Hầm**)*."
        )
    elif abs(neck_h) <= 1e-6:
        st.warning(
            f"📌 **Đồng bộ Tab 1:** **Df = H_cổ = 0.00 m** → **Móng, Giằng móng và Đà kiềng** nằm chung cao độ **{z_plinth_str}** "
            "(bản vẽ mặc định hiện cả 3 lớp; tự động loại bỏ Đà kiềng tại nhịp trùng Giằng móng)."
        )
    else:
        st.info(
            f"📌 **Đồng bộ Tab 1 (Chỉ đọc):** **Df = H_cổ = {neck_h:.2f} m** • "
            f"**{_dk_lbl_ui}:** **{z_plinth_str}** • **Giằng móng & Đỉnh móng:** **{z_tie_str}** "
            "*(bản vẽ tự động tách hiển thị theo cao độ của từng tab)*."
        )

    left_col, right_col = st.columns([1.14, 1.26], gap="medium")
    tbl_rev = int(st.session_state.get(f"sub_tbl_rev_{ver}", 0))
    fnd_rev_key = f"sub_fnd_rev_{ver}"
    fnd_rev = int(st.session_state.get(fnd_rev_key, 0))
    highlight_uid: Optional[str] = None

    with left_col:
        st.markdown('<span class="ng-sub-sticky-anchor" style="display:none"></span>', unsafe_allow_html=True)

        sub_sections = ["fnd", "tie", "plinth"] + (["ramp"] if has_bm else [])
        sub_labels = {
            "fnd": "🧱 1. Móng",
            "tie": "🔗 2. Giằng móng",
            "plinth": f"📏 3. {_dk_lbl_ui}",
            "ramp": "🚗 4. Ram dốc Hầm",
        }
        active_sub = st.radio(
            "✍️ Chọn hạng mục Phần ngầm cần thiết lập:",
            options=sub_sections,
            format_func=lambda k: sub_labels[k],
            horizontal=True,
            key=f"sub_work_section_{ver}",
            help="Chuyển nhanh giữa Móng, Giằng móng, Đà kiềng (và Ram dốc Hầm nếu có) ngay cạnh Bản vẽ Phần ngầm cố định bên phải.",
        )

        # ==================================================================
        # SUB-TAB 1: MÓNG
        #   Thứ tự: [1] Khối gộp Thao tác nhanh + Quy cách + Tinh chỉnh từng móng (Móng góc/biên/giữa + nút Xác nhận)
        #           [2] Bảng Sơ bộ Kích thước Móng (rỗng nếu chưa bấm Đề xuất sơ bộ theo số tầng)
        # ==================================================================
        if active_sub == "fnd":
            with st.container(border=True):
                gh1, gh2 = st.columns([2.1, 1.0], gap="small")
                with gh1:
                    st.markdown("**⚙️ Quy cách & Tinh chỉnh từng móng (tự căn theo cột)**")
                with gh2:
                    _pop = getattr(st, "popover", None)
                    if _pop is not None:
                        with _pop("📖 Hướng dẫn TCVN", width="stretch"):
                            _render_foundation_tcvn_guide()
                    elif st.button(
                        "📖 Hướng dẫn TCVN",
                        key=f"sub_fnd_guide_btn_{ver}",
                        width="stretch",
                        help="Mở bảng hướng dẫn chọn thông số mặt bằng móng theo TCVN 9362, 5574 và 10304.",
                    ):
                        st.session_state[f"sub_fnd_guide_open_{ver}"] = not st.session_state.get(f"sub_fnd_guide_open_{ver}", False)

                if getattr(st, "popover", None) is None and st.session_state.get(f"sub_fnd_guide_open_{ver}", False):
                    _render_foundation_tcvn_guide()

                # Hàng nút thao tác nhanh (đã bỏ nút Căn theo vị trí cột vì hệ thống tự căn liên tục)
                ab1, ab2 = st.columns(2, gap="small")
                with ab1:
                    if st.button(
                        "🧭 Đảo hướng toàn bộ",
                        key=f"sub_fnd_flip_all_{ver}",
                        width="stretch",
                        help="Đảo nhanh hướng đặt cạnh dài toàn bộ đế móng / đài cọc giữa Phương X và Phương Y.",
                    ):
                        flip_all_orientations(info, layout)
                        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                        st.session_state[fnd_rev_key] = fnd_rev + 1
                        st.rerun()
                with ab2:
                    if st.button(
                        "📐 Đặt đồng tâm tất cả (e=0)",
                        key=f"sub_fnd_center_all_{ver}",
                        width="stretch",
                        help="Đặt toàn bộ móng về trạng thái Móng giữa đồng tâm với tim cột (ex = ey = 0).",
                    ):
                        if is_strip:
                            for stp in layout.get("strips", []):
                                stp["position_override"] = "inner"
                                stp["concentric"] = True
                                stp["manual_ecc"] = False
                                stp["ecc_m"] = 0.0
                        else:
                            for it in layout.get("items", []):
                                it["position_override"] = "inner"
                                it["concentric"] = True
                                it["manual_ecc"] = False
                                it["ecc_x_m"] = 0.0
                                it["ecc_y_m"] = 0.0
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
                        key=f"sub_fnd_strip_dir_{ver}_{fnd_rev}",
                        help="Chọn phương đặt dải móng băng chính (dọc trục X, dọc trục Y hay giao thoa 2 phương).",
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
                            key=f"sub_fnd_pile_spd_{ver}_{fnd_rev}",
                            help="Khoảng cách tối thiểu giữa tim 2 cọc liền kề theo cạnh cọc D (TCVN 10304:2025 quy định ≥ 3.0·D).",
                        )
                    with pc2:
                        new_ec = st.number_input(
                            "✍️ Mép cọc → mép đài (m)",
                            0.15,
                            0.50,
                            float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                            0.05,
                            key=f"sub_fnd_pile_ec_{ver}_{fnd_rev}",
                            help="Khoảng cách từ mép ngoài cọc đến mép đài cọc (m); khuyến nghị 0.20–0.25 m.",
                        )
                    if abs(new_sp - float(layout.get("pile_spacing_d", 3.0) or 3.0)) > 1e-4 or abs(new_ec - float(layout.get("pile_edge_clear_m", 0.25) or 0.25)) > 1e-4:
                        layout["pile_spacing_d"] = float(new_sp)
                        layout["pile_edge_clear_m"] = float(new_ec)
                        pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                        for it in layout.get("items", []):
                            bx, ly = calc_auto_pile_cap_dims(int(it.get("n_piles", 2)), it.get("orientation", "Phương X"), pile_sec, new_sp, new_ec)
                            it["b_m"], it["l_m"] = bx, ly
                        auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                        st.session_state[fnd_rev_key] = fnd_rev + 1
                        st.rerun()

                st.divider()
                st.markdown("**🎯 Chọn & tinh chỉnh từng móng (tự phát sáng trên bản vẽ bên phải)**")

                if is_strip:
                    strips = layout.get("strips", [])
                    strip_map = {f"{s['code']} — {s['axis_label']} (Phương {s['axis_dir']})": s for s in strips}
                    if strip_map:
                        sel_lbl = st.selectbox(
                            "✍️ Chọn dải móng băng cần chỉnh:",
                            list(strip_map.keys()),
                            key=f"sub_pick_strip_{ver}",
                            help="Chọn dải móng băng cụ thể để tùy biến vị trí biên/giữa, bề rộng cánh B, dầm móng hoặc độ dịch tâm e.",
                        )
                        cur_s = strip_map[sel_lbl]
                        highlight_uid = str(cur_s["uid"])

                        cur_s_pos = str(cur_s.get("position_override", "auto") or "auto")
                        if cur_s_pos not in _STRIP_POS_CODES:
                            cur_s_pos = "auto"
                        ed_s_pos = st.radio(
                            "✍️ Xác định vị trí dải móng:",
                            options=_STRIP_POS_CODES,
                            index=_STRIP_POS_CODES.index(cur_s_pos),
                            format_func=lambda c: _STRIP_POS_TO_LBL[c],
                            horizontal=True,
                            key=f"sub_fs_pos_{highlight_uid}_{fnd_rev}",
                            help="Hệ thống tự căn theo cột biên/giữa; chọn Móng biên, Móng giữa hoặc Biên đảo chiều để tùy biến nếu cần.",
                        )

                        sc1, sc2 = st.columns(2, gap="small")
                        with sc1:
                            ed_s_act = st.checkbox(
                                "Bật dải móng này",
                                value=bool(cur_s.get("active", True)),
                                key=f"sub_fs_act_{highlight_uid}_{fnd_rev}",
                                help="Bật hoặc tắt dải móng băng đang chọn khỏi mô hình phần ngầm và BOQ.",
                            )
                            ed_s_w = float(
                                st.number_input(
                                    "✍️ Bề rộng B (m)",
                                    0.6,
                                    3.5,
                                    float(cur_s.get("width_m", 1.2)),
                                    0.1,
                                    key=f"sub_fs_w_{highlight_uid}_{fnd_rev}",
                                    help="Bề rộng đáy bản móng băng B (m) theo TCVN 9362:2012.",
                                )
                            )
                        with sc2:
                            ed_s_e = float(
                                st.slider(
                                    "✍️ Lệch tâm e (m)",
                                    -1.5,
                                    1.5,
                                    float(cur_s.get("ecc_m", 0.0)),
                                    0.05,
                                    key=f"sub_fs_e_{highlight_uid}_{fnd_rev}",
                                    help="Độ dịch bản móng băng so với tim trục (m); kéo tay nếu muốn ghi đè độ lệch tâm tự tính.",
                                )
                            )
                            ed_s_bw = float(
                                st.number_input(
                                    "✍️ Bề rộng dầm móng (m)",
                                    0.20,
                                    0.60,
                                    float(cur_s.get("beam_w_m", 0.30)),
                                    0.05,
                                    key=f"sub_fs_bw_{highlight_uid}_{fnd_rev}",
                                    help="Bề rộng sườn dầm móng băng (m), thường ≥ bề rộng cổ cột + 50–100 mm.",
                                )
                            )

                        if st.button(
                            "✅ Xác nhận thay đổi móng",
                            key=f"sub_btn_confirm_fnd_strip_{ver}",
                            width="stretch",
                            type="primary",
                            help="Áp dụng thay đổi của dải móng đang chọn vào mặt bằng và tự động cập nhật xuống Bảng Sơ bộ kích thước móng.",
                        ):
                            old_e = float(cur_s.get("ecc_m", 0.0) or 0.0)
                            cur_s["active"] = bool(ed_s_act)
                            cur_s["width_m"] = round(ed_s_w, 2)
                            cur_s["beam_w_m"] = round(ed_s_bw, 2)
                            cur_s["position_override"] = ed_s_pos
                            cur_s["concentric"] = (ed_s_pos == "inner")
                            if abs(ed_s_e - old_e) > 1e-4 and ed_s_pos == cur_s_pos:
                                cur_s["ecc_m"] = round(ed_s_e, 3)
                                cur_s["manual_ecc"] = True
                            else:
                                cur_s["manual_ecc"] = False
                                auto_align_foundations_from_columns(info, layout, force_non_concentric=False)
                            sync_single_foundation_to_draft(info, cur_s, fnd_els, draft)
                            layout["fnd_confirm_rev"] = int(layout.get("fnd_confirm_rev", 0)) + 1
                            from ui.components.p1_prelim_helpers import _invalidate_prelim_cache

                            _invalidate_prelim_cache()
                            st.session_state.prelim_applied_snapshot = None
                            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
                            if "prelim_reset_rev" in st.session_state:
                                st.session_state.prelim_reset_rev = int(st.session_state.prelim_reset_rev) + 1
                            st.session_state.pop(f"_sub_fnd_draft_snap_{ver}", None)
                            st.session_state[fnd_rev_key] = fnd_rev + 1
                            st.session_state[f"_sub_fnd_confirm_msg_{ver}"] = (
                                f"Đã cập nhật **{cur_s['code']}** ({_STRIP_POS_TO_LBL[ed_s_pos]}, B={cur_s['width_m']:.2f} m) vào Bảng Sơ bộ, Bản vẽ & Sơ bộ toàn nhà."
                            )
                            st.rerun()
                else:
                    items = layout.get("items", [])
                    item_map = {f"{it['code']} — Trục {it['axis']} ({it['x_col']:.2f}, {it['y_col']:.2f})": it for it in items}
                    if item_map:
                        sel_lbl = st.selectbox(
                            "✍️ Chọn móng / đài cọc cần chỉnh:",
                            list(item_map.keys()),
                            key=f"sub_pick_item_{ver}",
                            help="Chọn từng móng đơn hoặc đài cọc tại nút trục để tùy biến vị trí góc/biên/giữa và kích thước B×L×H.",
                        )
                        cur_it = item_map[sel_lbl]
                        highlight_uid = str(cur_it["uid"])

                        cur_pos = str(cur_it.get("position_override", "auto") or "auto")
                        if cur_pos not in _FND_POS_CODES:
                            cur_pos = "auto"
                        ed_pos = st.radio(
                            "✍️ Xác định vị trí móng:",
                            options=_FND_POS_CODES,
                            index=_FND_POS_CODES.index(cur_pos),
                            format_func=lambda c: _FND_POS_CODE_TO_LBL[c],
                            horizontal=True,
                            key=f"sub_fi_pos_{highlight_uid}_{fnd_rev}",
                            help="Hệ thống tự căn theo cột góc/biên/giữa; chọn Móng góc, Móng biên hoặc Móng giữa để tùy biến lại nếu cần.",
                        )

                        ed_side_code = "auto"
                        if ed_pos == "edge":
                            cur_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), "edge")
                            ed_side_code = st.selectbox(
                                "✍️ Cạnh ép biên cho Móng biên:",
                                options=_EDGE_SIDE_CODES,
                                index=_EDGE_SIDE_CODES.index(cur_side) if cur_side in _EDGE_SIDE_CODES else 0,
                                format_func=lambda c: _EDGE_SIDE_TO_LBL[c],
                                key=f"sub_fi_edge_side_{highlight_uid}_{fnd_rev}",
                                help="Chọn cạnh biên muốn ép mép ngoài móng phẳng trục lưới (hoặc để Tự động theo cạnh gần nhất).",
                            )
                        elif ed_pos == "corner":
                            cur_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), "corner")
                            ed_side_code = st.selectbox(
                                "✍️ Góc ép biên cho Móng góc:",
                                options=_CORNER_SIDE_CODES,
                                index=_CORNER_SIDE_CODES.index(cur_side) if cur_side in _CORNER_SIDE_CODES else 0,
                                format_func=lambda c: _CORNER_SIDE_TO_LBL[c],
                                key=f"sub_fi_corner_side_{highlight_uid}_{fnd_rev}",
                                help="Chọn góc 2 cạnh muốn ép mép ngoài móng phẳng 2 trục biên (hoặc để Tự động theo góc lưới).",
                            )

                        ic1, ic2 = st.columns(2, gap="small")
                        with ic1:
                            ed_act = st.checkbox(
                                "Bật móng này",
                                value=bool(cur_it.get("active", True)),
                                key=f"sub_fi_act_{highlight_uid}_{fnd_rev}",
                                help="Bật hoặc tắt móng tại nút trục đang chọn.",
                            )
                            orient_opts = ["Phương X", "Phương Y"]
                            cur_or = str(cur_it.get("orientation", "Phương X"))
                            ed_or = st.selectbox(
                                "✍️ Hướng móng:",
                                orient_opts,
                                index=orient_opts.index(cur_or) if cur_or in orient_opts else 0,
                                key=f"sub_fi_or_{highlight_uid}_{fnd_rev}",
                                help="Xoay hướng cạnh dài đế móng hoặc cụm đài cọc (song song X hay Y).",
                            )
                        with ic2:
                            if is_pile:
                                old_np = int(cur_it.get("n_piles", 2) or 2)
                                ed_np = int(
                                    st.number_input(
                                        "✍️ Số lượng cọc (1–6)",
                                        1,
                                        6,
                                        old_np,
                                        1,
                                        key=f"sub_fi_np_{highlight_uid}_{fnd_rev}",
                                        help="Số lượng cọc bố trí trong đài cọc đang chọn (1–6 cọc) theo TCVN 10304:2025.",
                                    )
                                )
                            else:
                                old_np = 0
                                ed_np = 0
                            ed_h = float(
                                st.number_input(
                                    "✍️ Chiều cao móng H (m)",
                                    0.30,
                                    1.80,
                                    float(cur_it.get("h_m", 0.70 if is_pile else 0.50)),
                                    0.05,
                                    key=f"sub_fi_h_{highlight_uid}_{fnd_rev}",
                                    help="Chiều cao toàn phần đế móng hoặc đài cọc H (m) đảm bảo chống chọc thủng TCVN 5574:2018.",
                                )
                            )

                        id1, id2 = st.columns(2, gap="small")
                        with id1:
                            ed_b = float(
                                st.number_input(
                                    "✍️ Cạnh B / X (m)",
                                    0.60,
                                    5.00,
                                    float(cur_it.get("b_m", 1.40)),
                                    0.05,
                                    key=f"sub_fi_b_{highlight_uid}_{fnd_rev}",
                                    help="Kích thước đế móng hoặc đài cọc theo phương X (m).",
                                )
                            )
                        with id2:
                            ed_l = float(
                                st.number_input(
                                    "✍️ Cạnh L / Y (m)",
                                    0.60,
                                    5.00,
                                    float(cur_it.get("l_m", 1.40)),
                                    0.05,
                                    key=f"sub_fi_l_{highlight_uid}_{fnd_rev}",
                                    help="Kích thước đế móng hoặc đài cọc theo phương Y (m).",
                                )
                            )

                        ie1, ie2 = st.columns(2, gap="small")
                        with ie1:
                            ed_ex = float(
                                st.slider(
                                    "✍️ Lệch tâm e_x (m)",
                                    -1.50,
                                    1.50,
                                    float(cur_it.get("ecc_x_m", 0.0)),
                                    0.05,
                                    key=f"sub_fi_ex_{highlight_uid}_{fnd_rev}",
                                    help="Độ dịch tâm đế móng theo phương X so với tim cột (m); để nguyên để hệ thống tự căn theo vị trí móng đã chọn.",
                                )
                            )
                        with ie2:
                            ed_ey = float(
                                st.slider(
                                    "✍️ Lệch tâm e_y (m)",
                                    -1.50,
                                    1.50,
                                    float(cur_it.get("ecc_y_m", 0.0)),
                                    0.05,
                                    key=f"sub_fi_ey_{highlight_uid}_{fnd_rev}",
                                    help="Độ dịch tâm đế móng theo phương Y so với tim cột (m); để nguyên để hệ thống tự căn theo vị trí móng đã chọn.",
                                )
                            )

                        if st.button(
                            "✅ Xác nhận thay đổi móng",
                            key=f"sub_btn_confirm_fnd_item_{ver}",
                            width="stretch",
                            type="primary",
                            help="Áp dụng toàn bộ thay đổi của móng đang chọn (vị trí góc/biên/giữa, kích thước, số cọc, lệch tâm) và tự cập nhật xuống Bảng Sơ bộ kích thước.",
                        ):
                            old_ex = float(cur_it.get("ecc_x_m", 0.0) or 0.0)
                            old_ey = float(cur_it.get("ecc_y_m", 0.0) or 0.0)
                            old_side = _encode_edge_side(cur_it.get("edge_x_override"), cur_it.get("edge_y_override"), cur_pos)

                            cur_it["active"] = bool(ed_act)
                            cur_it["orientation"] = ed_or
                            cur_it["h_m"] = round(ed_h, 2)
                            cur_it["position_override"] = ed_pos
                            cur_it["concentric"] = (ed_pos == "inner")
                            ex_ov, ey_ov = _decode_edge_side(ed_side_code)
                            cur_it["edge_x_override"] = ex_ov
                            cur_it["edge_y_override"] = ey_ov

                            if is_pile:
                                cur_it["n_piles"] = ed_np
                                if ed_np != old_np or ed_or != cur_or:
                                    pile_sec = int(getattr(info.soil, "pile_section_mm", 250) or 250)
                                    bx_a, ly_a = calc_auto_pile_cap_dims(
                                        ed_np,
                                        ed_or,
                                        pile_sec,
                                        float(layout.get("pile_spacing_d", 3.0) or 3.0),
                                        float(layout.get("pile_edge_clear_m", 0.25) or 0.25),
                                    )
                                    cur_it["b_m"], cur_it["l_m"] = bx_a, ly_a
                                else:
                                    cur_it["b_m"], cur_it["l_m"] = round(ed_b, 2), round(ed_l, 2)
                            else:
                                cur_it["b_m"], cur_it["l_m"] = round(ed_b, 2), round(ed_l, 2)

                            user_dragged_ecc = (abs(ed_ex - old_ex) > 1e-4 or abs(ed_ey - old_ey) > 1e-4)
                            changed_pos_rule = (ed_pos != cur_pos) or (ed_side_code != old_side)
                            if user_dragged_ecc and not changed_pos_rule:
                                cur_it["ecc_x_m"] = round(ed_ex, 3)
                                cur_it["ecc_y_m"] = round(ed_ey, 3)
                                cur_it["manual_ecc"] = True
                            else:
                                cur_it["manual_ecc"] = False
                                auto_align_foundations_from_columns(info, layout, force_non_concentric=False)

                            sync_single_foundation_to_draft(info, cur_it, fnd_els, draft)
                            layout["fnd_confirm_rev"] = int(layout.get("fnd_confirm_rev", 0)) + 1
                            from ui.components.p1_prelim_helpers import _invalidate_prelim_cache

                            _invalidate_prelim_cache()
                            st.session_state.prelim_applied_snapshot = None
                            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
                            if "prelim_reset_rev" in st.session_state:
                                st.session_state.prelim_reset_rev = int(st.session_state.prelim_reset_rev) + 1
                            st.session_state.pop(f"_sub_fnd_draft_snap_{ver}", None)
                            st.session_state[fnd_rev_key] = fnd_rev + 1
                            dim_txt = (
                                f"{cur_it['n_piles']} cọc, đài {cur_it['b_m']:.2f}×{cur_it['l_m']:.2f}×{cur_it['h_m']:.2f} m"
                                if is_pile
                                else f"{cur_it['b_m']:.2f}×{cur_it['l_m']:.2f}×{cur_it['h_m']:.2f} m"
                            )
                            st.session_state[f"_sub_fnd_confirm_msg_{ver}"] = (
                                f"Đã xác nhận **{cur_it['code']}** ({_FND_POS_CODE_TO_LBL[ed_pos]} • {dim_txt}) và đồng bộ xuống Bảng Sơ bộ & Sơ bộ toàn nhà."
                            )
                            st.rerun()

                _cfm_msg = st.session_state.pop(f"_sub_fnd_confirm_msg_{ver}", None)
                if _cfm_msg:
                    st.success(f"✅ {_cfm_msg}")

            # [2] BẢNG SƠ BỘ KÍCH THƯỚC MÓNG (ĐẶT BÊN DƯỚI KHỐI TINH CHỈNH; RỖNG KHI CHƯA BẤM ĐỀ XUẤT SƠ BỘ)
            if is_prelim_suggested:
                if render_foundation_inputs_cb is not None:
                    render_foundation_inputs_cb()
                    _sync_draft_changes_into_layout(info, layout, fnd_els, draft, ver)
            else:
                with st.container(border=True):
                    st.markdown(f"**📋 Bảng Sơ bộ Kích thước {ft} (0 móng — Chưa đề xuất)**")
                    if is_pile:
                        empty_cols = ["🤖 Ký hiệu", "🤖 Vị trí", "✍️ Số cọc", "✍️ H đài (mm)", "🤖 Trạng thái"]
                    elif is_strip:
                        empty_cols = ["🤖 Ký hiệu", "🤖 Trục", "✍️ Bề rộng B (mm)", "✍️ Chiều cao H (mm)", "🤖 Trạng thái"]
                    else:
                        empty_cols = ["🤖 Ký hiệu", "🤖 Vị trí", "✍️ Cạnh B (mm)", "✍️ Cạnh L (mm)", "🤖 Trạng thái"]
                    st.dataframe(pd.DataFrame(columns=empty_cols), width="stretch", hide_index=True, height=90)
                    st.warning(
                        "📌 Bảng sơ bộ kích thước hiện đang rỗng. Nhấn nút **● Đề xuất sơ bộ theo số tầng** "
                        "(màu đỏ ở phía trên) để tự động tính sơ bộ và điền bảng."
                    )

        # ==================================================================
        # SUB-TAB 2: GIẰNG MÓNG (CỐT ĐỈNH MÓNG)
        # ==================================================================
        elif active_sub == "tie":
            with st.container(border=True):
                st.markdown(f"**🔗 Giằng móng — Cốt đỉnh móng ({z_tie_str})**")
                dir_keys = list(TIE_DIRECTION_MODES.keys())
                cur_dir_mode = cfg.tie_direction_mode if cfg.tie_direction_mode in dir_keys else "XY"

                sel_dir_mode = st.selectbox(
                    "✍️ Phương bố trí giằng móng:",
                    options=dir_keys,
                    index=dir_keys.index(cur_dir_mode),
                    format_func=lambda k: TIE_DIRECTION_MODES[k],
                    key=f"sub_tie_dir_mode_{ver}",
                    help="Chọn bố trí hệ giằng móng theo 1 phương hay cả 2 phương (khuyến nghị X + Y cho móng cọc hoặc đất yếu).",
                )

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
                    b_opts = [150, 200, 220, 250, 300, 350, 400]
                    h_opts = [250, 300, 350, 400, 450, 500, 600, 700]
                    def_tb = cfg.default_tie_b_mm if cfg.default_tie_b_mm in b_opts else 200
                    def_th = cfg.default_tie_h_mm if cfg.default_tie_h_mm in h_opts else 400

                    qb1, qb2, qb3 = st.columns([1.0, 1.0, 1.15], gap="small")
                    with qb1:
                        quick_tie_b = int(
                            st.selectbox(
                                "Rộng b_GM (mm)",
                                b_opts,
                                index=b_opts.index(def_tb),
                                key=f"sub_q_tie_b_{ver}_{tbl_rev}",
                                help="Bề rộng tiết diện giằng móng nối các đài/đế móng (mm), thường chọn 250–300 mm.",
                            )
                        )
                    with qb2:
                        quick_tie_h = int(
                            st.selectbox(
                                "Cao h_GM (mm)",
                                h_opts,
                                index=h_opts.index(def_th),
                                key=f"sub_q_tie_h_{ver}_{tbl_rev}",
                                help="Chiều cao tiết diện giằng móng (mm), thường chọn 400–600 mm để khử lún lệch và mô-men lệch tâm.",
                            )
                        )
                    with qb3:
                        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if st.button(
                            "Gán nhanh b×h GM",
                            key=f"sub_btn_q_tie_{ver}",
                            width="stretch",
                            help="Áp dụng đồng loạt tiết diện b×h vừa chọn cho toàn bộ các đoạn giằng móng đang hiển thị.",
                        ):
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
                        height=min(360, 44 + 35 * max(1, len(tie_rows))),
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

        # ==================================================================
        # SUB-TAB 3: ĐÀ KIỀNG (CỐT TẦNG 1: ±0.000 m — CÓ XÁC ĐỊNH ĐÀ KIỀNG BIÊN / GIỮA)
        # ==================================================================
        elif active_sub == "plinth":
            with st.container(border=True):
                st.markdown(f"**📏 {_dk_lbl_ui} — Cốt Tầng 1 ({z_plinth_str})**")
                dk_b_opts = [150, 200, 220, 250, 300]
                dk_h_opts = [200, 250, 300, 350, 400, 450, 500]
                def_db = cfg.default_plinth_b_mm if cfg.default_plinth_b_mm in dk_b_opts else 200
                def_dh = cfg.default_plinth_h_mm if cfg.default_plinth_h_mm in dk_h_opts else 350

                qp1, qp2, qp3, qp4 = st.columns([0.95, 0.95, 1.05, 0.95], gap="small")
                with qp1:
                    quick_dk_b = int(
                        st.selectbox(
                            "Rộng b_ĐK (mm)",
                            dk_b_opts,
                            index=dk_b_opts.index(def_db),
                            key=f"sub_q_dk_b_{ver}_{tbl_rev}",
                            help="Bề rộng tiết diện đà kiềng / dầm nắp hầm cốt ±0.000 (mm), thường ≥ bề dày tường tầng 1.",
                        )
                    )
                with qp2:
                    quick_dk_h = int(
                        st.selectbox(
                            "Cao h_ĐK (mm)",
                            dk_h_opts,
                            index=dk_h_opts.index(def_dh),
                            key=f"sub_q_dk_h_{ver}_{tbl_rev}",
                            help="Chiều cao tiết diện đà kiềng / dầm nắp hầm cốt ±0.000 (mm), thường chọn 350–500 mm.",
                        )
                    )
                with qp3:
                    st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                    if st.button(
                        "Gán nhanh b×h ĐK",
                        key=f"sub_btn_q_dk_{ver}",
                        width="stretch",
                        help="Áp dụng đồng loạt tiết diện b×h vừa chọn cho toàn bộ các đoạn đà kiềng.",
                    ):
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
                    if st.button(
                        "Tắt hết ĐK" if all_dk_on else "Bật hết ĐK",
                        key=f"sub_btn_tgl_dk_{ver}",
                        width="stretch",
                        help="Bật hoặc tắt nhanh toàn bộ hệ đà kiềng tại cốt ±0.000.",
                    ):
                        for b in cfg.plinth_beams:
                            b.enabled = not all_dk_on
                        save_substructure_config(info, cfg)
                        st.session_state[f"sub_tbl_rev_{ver}"] = tbl_rev + 1
                        st.rerun()

                st.caption(
                    "🧭 **Căn biên Đà kiềng:** Chọn cột **Vị trí ĐK** là *Đà kiềng biên* (mép ngoài phẳng trục biên, ăn vào trong nhà), "
                    "*Đà kiềng giữa* (đồng tâm trục) hoặc *Tự động* theo cột biên/giữa."
                )

                active_tie_edges = {p.edge_key for p in cfg.tie_pairs if p.enabled}
                same_elev = abs(neck_h) <= 1e-6

                dk_rows = []
                for b in cfg.plinth_beams:
                    is_suppressed = same_elev and b.enabled and (b.edge_key in active_tie_edges)
                    pm = str(getattr(b, "position_mode", "auto") or "auto")
                    pm_lbl = _DK_POS_MODE_TO_LBL.get(pm, "Tự động")
                    is_edge_eff = abs(float(getattr(b, "dx_off_m", 0.0) or 0.0)) > 1e-5 or abs(float(getattr(b, "dy_off_m", 0.0) or 0.0)) > 1e-5
                    align_txt = "Tự loại (trùng GM)" if is_suppressed else (
                        ("Biên (căn mép)" if is_edge_eff else "Giữa (đồng tâm)") if b.enabled else "—"
                    )
                    dk_rows.append(
                        {
                            "segment_id": b.segment_id,
                            "Bố trí": bool(b.enabled),
                            "Tên ĐK": str(b.name),
                            "Vị trí ĐK": pm_lbl,
                            "b (mm)": int(b.b_mm),
                            "h (mm)": int(b.h_mm),
                            "L (m)": round(float(b.length_m), 2),
                            "Căn biên": align_txt,
                        }
                    )
                dk_df = pd.DataFrame(dk_rows)
                edited_dk_df = st.data_editor(
                    dk_df,
                    key=f"sub_plinth_ed_{ver}_{tbl_rev}",
                    hide_index=True,
                    width="stretch",
                    height=min(380, 44 + 35 * max(1, len(dk_rows))),
                    column_config={
                        "segment_id": st.column_config.TextColumn("Nhịp trục", disabled=True, width="small"),
                        "Bố trí": st.column_config.CheckboxColumn("ĐK?", width="small"),
                        "Tên ĐK": st.column_config.TextColumn("Ký hiệu", width="small"),
                        "Vị trí ĐK": st.column_config.SelectboxColumn(
                            "Vị trí ĐK",
                            options=_DK_POS_LABELS,
                            required=True,
                            width="medium",
                            help="Xác định đoạn đà kiềng là Đà kiềng biên (căn mép ngoài phẳng trục) hay Đà kiềng giữa (đồng tâm trục).",
                        ),
                        "b (mm)": st.column_config.NumberColumn("b (mm)", min_value=150, max_value=500, step=10, width="small"),
                        "h (mm)": st.column_config.NumberColumn("h (mm)", min_value=200, max_value=800, step=50, width="small"),
                        "L (m)": st.column_config.NumberColumn("L (m)", disabled=True, format="%.2f", width="small"),
                        "Căn biên": st.column_config.TextColumn("Căn biên thực tế", disabled=True, width="medium"),
                    },
                )
                for idx, row in edited_dk_df.iterrows():
                    if idx < len(cfg.plinth_beams):
                        cfg.plinth_beams[idx].enabled = bool(row["Bố trí"])
                        cfg.plinth_beams[idx].name = str(row["Tên ĐK"] or f"DK{idx+1}").strip()
                        cfg.plinth_beams[idx].position_mode = _DK_POS_LBL_TO_MODE.get(str(row["Vị trí ĐK"] or "Tự động"), "auto")
                        cfg.plinth_beams[idx].b_mm = int(row["b (mm)"] or 200)
                        cfg.plinth_beams[idx].h_mm = int(row["h (mm)"] or 350)

                if soil is not None:
                    with st.expander("⚙️ Tùy chọn tải tường dự phòng trên Đà kiềng (nếu không nhập chi tiết ở Bước 2)", expanded=False):
                        soil.tie_beam_wall_load_kN_m = float(
                            st.number_input(
                                "✍️ Tải tường xây Tầng 1 đều trên ĐK/GM (kN/m, tiêu chuẩn):",
                                min_value=0.0,
                                max_value=40.0,
                                value=float(getattr(soil, "tie_beam_wall_load_kN_m", 0.0) or 0.0),
                                step=0.5,
                                key=f"sub_dk_wall_load_{ver}",
                                help="Giá trị dự phòng (mặc định 0.0 vì tải tường tầng 1 được khai báo chi tiết từng trục tại Bước 2 → 2. Tải Tường).",
                            )
                        )

        # ==================================================================
        # SUB-TAB 4: HÌNH HỌC RAM DỐC TẦNG HẦM (CHỈ HIỆN KHI BẬT HẦM Ở TAB 1)
        # ==================================================================
        elif active_sub == "ramp" and bm is not None and has_bm:
            with st.container(border=True):
                st.markdown("**🚗 Cấu tạo Hình học Ram dốc Tầng hầm**")
                _bm_mode_lbl = "Bán hầm (nổi 1 phần)" if str(bm.mode) == "ban_ham" else "Tầng hầm chìm hoàn toàn"
                _above_preview = 0.0 if bm.mode == "ham_chim" else max(0.0, float(bm.clear_height_m) - float(bm.buried_depth_m))
                st.caption(
                    f"📌 **Hình học hầm (SSOT Tab 1):** {_bm_mode_lbl} • Thông thủy **{float(bm.clear_height_m):.2f} m** • "
                    f"Chôn đất **-{float(bm.buried_depth_m):.2f} m** (nổi **+{_above_preview:.2f} m**) • "
                    f"Vách **{int(bm.wall_thick_mm)} mm** • Đáy **{int(bm.bottom_slab_mm)} mm**."
                )

                if bool(bm.has_ramp):
                    rc1, rc2, rc3 = st.columns(3, gap="small")
                    with rc1:
                        bm.ramp_length_m = float(
                            st.number_input(
                                "✍️ Dài ram dốc (m)",
                                2.5,
                                15.0,
                                float(bm.ramp_length_m or 5.5),
                                0.5,
                                key=f"sub_bm_rl_{ver}",
                                help="Chiều dài chiếu bằng của đoạn ram dốc xe xuống hầm (m); độ dốc khuyến nghị ≤ 15–18%.",
                            )
                        )
                    with rc2:
                        bm.ramp_width_m = float(
                            st.number_input(
                                "✍️ Rộng ram dốc (m)",
                                2.0,
                                5.0,
                                float(bm.ramp_width_m or 2.8),
                                0.1,
                                key=f"sub_bm_rw_{ver}",
                                help="Chiều rộng thông thủy của ram dốc xe (m); nhà phố thường chọn 2.6–3.2 m.",
                            )
                        )
                    with rc3:
                        rt_opts = [150, 180, 200, 220, 250]
                        rt_cur = int(getattr(bm, "ramp_slab_mm", 180) or 180)
                        if rt_cur not in rt_opts:
                            rt_cur = 180
                        bm.ramp_slab_mm = int(
                            st.selectbox(
                                "✍️ Dày bản ram dốc (mm)",
                                rt_opts,
                                index=rt_opts.index(rt_cur),
                                key=f"sub_bm_rt_{ver}",
                                help="Chiều dày bản BTCT ram dốc xe xuống hầm theo TCVN 5574:2018 (nhà phố thường chọn 180–200 mm).",
                            )
                        )
                    _ramp_slope_pct = round((float(bm.buried_depth_m or 1.6) / max(float(bm.ramp_length_m or 5.5), 1.0)) * 100.0, 1)
                    if _ramp_slope_pct > 18.0:
                        st.warning(
                            f"⚠️ Độ dốc ram dốc ước tính **i = {_ramp_slope_pct:.1f}%** (> 18%): "
                            f"xe gầm thấp dễ cạ gầm — nên kéo dài ram dốc ≥ **{float(bm.buried_depth_m)/0.18:.1f} m** hoặc làm vuốt chuyển tiếp 2 đầu."
                        )
                    else:
                        st.success(f"✅ Độ dốc ram dốc ước tính: **i = {_ramp_slope_pct:.1f}%** (đạt khuyến nghị ≤ 18% cho ô tô).")
                else:
                    st.info("ℹ️ Tầng hầm hiện **chưa bật Ram dốc** (có thể bật lại tại **Tab 1 — Thông tin dự án**).")

                st.info(
                    "🏗️ **Áp lực đất–nước, hoạt tải mặt đất ngoài, mực nước ngầm & giải pháp chống đẩy nổi Tầng hầm** "
                    "nằm tại **Bước 2 → 5. Tải trọng Hầm**."
                )

    # Lưu đồng bộ toàn bộ thay đổi trước khi dựng Bản vẽ Phần ngầm Sticky bên phải
    resolved = save_substructure_config(info, cfg)
    summary = resolved.boq_summary()
    foundations_cad, strips_cad, _ = _build_cad_foundations_from_layout(info, layout)

    # Tự động cập nhật mặc định 3 checkbox hiển thị khi đổi sub-tab hoặc thay đổi trạng thái chung/khác cao độ;
    # nếu người dùng đang đứng cùng sub-tab & tự tích bật/tắt thì tôn trọng lựa chọn của người dùng.
    vis_ctx_key = f"_sub_vis_ctx_{ver}"
    cur_vis_ctx = (str(active_sub), bool(resolved.same_elevation))
    fnd_cb_key = f"sub_show_fnd_{ver}"
    tie_cb_key = f"sub_show_tie_{ver}"
    dk_cb_key = f"sub_show_dk_{ver}"
    if st.session_state.get(vis_ctx_key) != cur_vis_ctx:
        def_fnd, def_tie, def_dk = get_default_substructure_layer_visibility(active_sub, resolved.same_elevation)
        st.session_state[fnd_cb_key] = def_fnd
        st.session_state[tie_cb_key] = def_tie
        st.session_state[dk_cb_key] = def_dk
        st.session_state[vis_ctx_key] = cur_vis_ctx

    with right_col:
        st.markdown(f"#### 📐 Bản vẽ Phần ngầm (Móng — Giằng móng — {_dk_lbl_ui})")
        sub_chart_box = st.container()

        view_mode = st.radio(
            "✍️ Chế độ bản vẽ 2D:",
            ["📐 Mặt bằng 2D (AutoCAD TCVN)", "🏗️ Mặt đứng 2D (Cao độ)"],
            horizontal=True,
            key=f"sub_cad_view_mode_{ver}",
            help="Chuyển nhanh giữa Mặt bằng Phần ngầm và Mặt cắt đứng Móng – Cổ móng/Hầm – Giằng móng – Đà kiềng.",
        )
        is_elev_mode = "Mặt đứng" in view_mode

        t1, t2, t3 = st.columns(3, gap="small")
        with t1:
            show_fnd = st.checkbox(
                "☑️ Hiện Móng",
                key=fnd_cb_key,
                help="Bật/tắt hiển thị lớp đế móng hoặc đài cọc trên bản vẽ phần ngầm 2D (tự chọn mặc định theo cao độ & tab đang mở).",
            )
        with t2:
            show_tie = st.checkbox(
                "☑️ Hiện Giằng móng",
                key=tie_cb_key,
                help="Bật/tắt hiển thị hệ giằng móng (cốt đỉnh móng) trên bản vẽ phần ngầm 2D.",
            )
        with t3:
            show_dk = st.checkbox(
                f"☑️ Hiện {_dk_lbl_ui}",
                key=dk_cb_key,
                help="Bật/tắt hiển thị hệ Đà kiềng / Dầm nắp hầm tại cốt ±0.000 trên bản vẽ phần ngầm 2D.",
            )

        cut_dir = "X"
        cut_axis = grid.y_labels[0] if grid.y_labels else "A"
        if is_elev_mode:
            ec1, ec2 = st.columns(2, gap="small")
            with ec1:
                cut_dir_lbl = st.selectbox(
                    "✍️ Phương mặt cắt đứng:",
                    ["Cắt dọc Phương X (theo trục A, B...)", "Cắt dọc Phương Y (theo trục 1, 2...)"],
                    key=f"sub_elev_dir_{ver}",
                    help="Chọn phương cắt đứng phần ngầm dọc trục X (mặt tiền) hoặc dọc trục Y (chiều sâu).",
                )
                cut_dir = "X" if "Phương X" in cut_dir_lbl else "Y"
            with ec2:
                axis_opts = list(grid.y_labels) if cut_dir == "X" else list(grid.x_labels)
                cut_axis = st.selectbox(
                    "✍️ Chọn trục cắt:",
                    axis_opts,
                    key=f"sub_elev_axis_{ver}_{cut_dir}",
                    help="Chọn trục lưới cụ thể để trích mặt cắt đứng phần ngầm.",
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
            "show": [show_fnd, show_tie, show_dk, False, 0.0],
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
            "dark_bg": bool(st.session_state.get("plan_dark_bg", True)),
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
                    height=600,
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
                    height=600,
                    show_foundations=show_fnd,
                    show_tie_beams=show_tie,
                    show_plinth_beams=show_dk,
                    show_boundary=False,
                    boundary_offset_m=0.0,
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

        m1, m2, m3 = st.columns(3, gap="small")
        m1.metric("Giằng móng hiệu lực", f"{summary['tie_count']} đoạn", f"ΣL = {summary['tie_length_total_m']} m")
        m2.metric(f"{_dk_lbl_ui} hiệu lực", f"{summary['plinth_count']} đoạn", f"ΣL = {summary['plinth_length_total_m']} m")
        m3.metric(
            f"Chiều sâu Df = {_h_sym_ui}",
            f"{neck_h:.2f} m",
            f"Loại trùng: {summary['suppressed_plinth_count']} ĐK" if resolved.same_elevation else f"Đỉnh GM: {z_tie_str}",
        )

    return cfg, resolved
