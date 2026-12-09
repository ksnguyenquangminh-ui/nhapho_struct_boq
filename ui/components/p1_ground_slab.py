"""
ui/components/p1_ground_slab.py
Quản lý thông số, giao diện nhập liệu và bản vẽ 2D tách lớp cho Sàn Tầng 1 (cốt ±0.000).
Dữ liệu được lưu tại info.soil.foundation_layout["ground_floor_slab"] để đi theo file dự án .json
mà không làm thay đổi số tầng thân (info.stories) của bộ giải FEM khung trên.
"""

from __future__ import annotations

from typing import Any, Dict, List
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo, make_slab_panel_id
from utils.layered_plan_2d import plot_layered_story_plan

GROUND_SLAB_SYSTEM_OPTIONS: List[str] = [
    "Sàn BTCT trên đà kiềng (chịu lực — tính thép & BOQ)",
    "Sàn nền BTCT cấu tạo trên nền đầm chặt",
    "Nền lát trên đất đầm chặt (không đổ sàn BTCT)",
]

GROUND_BAY_MODE_OPTIONS: List[str] = [
    "Sàn chính",
    "Sân / Khu ẩm",
    "Trống",
]


def _cum_coords(spans: List[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


def get_or_sync_ground_slab(info: ProjectInfo) -> Dict[str, Any]:
    """Đọc hoặc khởi tạo cấu hình Sàn Tầng 1 và tự động đồng bộ theo lưới trục X–Y."""
    soil = getattr(info, "soil", None)
    grid = info.grid
    if soil is not None and not isinstance(getattr(soil, "foundation_layout", None), dict):
        soil.foundation_layout = {}

    lay = soil.foundation_layout if soil is not None else {}
    cfg = lay.get("ground_floor_slab")
    _bm_gs = getattr(info, "basement", None)
    _has_bm_gs = bool(_bm_gs is not None and getattr(_bm_gs, "enabled", False))
    if not isinstance(cfg, dict):
        cfg = {
            "system": GROUND_SLAB_SYSTEM_OPTIONS[0],
            "default_h_mm": 120 if _has_bm_gs else 100,
            "bay_modes": {},
            "bay_thickness_mm": {},
        }

    if _has_bm_gs or cfg.get("system") not in GROUND_SLAB_SYSTEM_OPTIONS:
        cfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]

    from core.room_function_catalog import ROOM_FUNCTION_CATALOG, infer_default_bay_function

    def_h = int(cfg.get("default_h_mm", 100) or 100)
    old_modes = cfg.get("bay_modes") or {}
    old_hs = cfg.get("bay_thickness_mm") or {}
    old_fns = cfg.get("bay_functions") or {}
    nx_g, ny_g = len(grid.x_spans_m), len(grid.y_spans_m)
    sw_g = getattr(info, "stairwell", None)
    st_bay_g = (int(sw_g.bay_ix), int(sw_g.bay_iy)) if (sw_g is not None and bool(getattr(sw_g, "enabled", False))) else None

    new_modes: Dict[str, str] = {}
    new_hs: Dict[str, int] = {}
    new_fns: Dict[str, str] = {}
    for ix in range(nx_g):
        for iy in range(ny_g):
            kb = f"{ix}-{iy}"
            md = str(old_modes.get(kb, "Sàn chính"))
            if md not in GROUND_BAY_MODE_OPTIONS:
                md = "Sàn chính"
            new_modes[kb] = md
            new_hs[kb] = int(old_hs.get(kb, def_h) or def_h)
            fn_k = str(old_fns.get(kb, "") or "")
            if fn_k not in ROOM_FUNCTION_CATALOG:
                fn_k = infer_default_bay_function(-1, len(info.stories), ix, iy, nx_g, ny_g, bay_mode=md, stair_bay=st_bay_g)
            new_fns[kb] = fn_k

    cfg["bay_modes"] = new_modes
    cfg["bay_thickness_mm"] = new_hs
    cfg["bay_functions"] = new_fns
    cfg["default_h_mm"] = def_h

    if soil is not None:
        lay["ground_floor_slab"] = cfg
    return cfg


def calc_ground_slab_stats(info: ProjectInfo) -> Dict[str, float]:
    """Tính tổng diện tích ô sàn và thể tích bê tông Sàn Tầng 1."""
    cfg = get_or_sync_ground_slab(info)
    grid = info.grid
    area_m2 = 0.0
    vol_m3 = 0.0
    n_active = 0

    for ix, lx in enumerate(grid.x_spans_m):
        for iy, ly in enumerate(grid.y_spans_m):
            kb = f"{ix}-{iy}"
            md = cfg["bay_modes"].get(kb, "Sàn chính")
            if md == "Trống":
                continue
            a = float(lx) * float(ly)
            h_mm = int(cfg["bay_thickness_mm"].get(kb, 100) or 100)
            area_m2 += a
            if not cfg["system"].startswith("Nền lát"):
                vol_m3 += a * (h_mm / 1000.0)
            n_active += 1

    return {
        "area_m2": round(area_m2, 2),
        "concrete_m3": round(vol_m3, 3),
        "active_bays": n_active,
    }


def apply_ground_slab_to_all_stories(info: ProjectInfo, draft: Dict[str, Any] | None = None) -> int:
    """Đồng bộ bố trí ô sàn & bề dày từ Sàn Tầng 1 lên toàn bộ Tầng 2 → Tầng Mái và xác nhận vẽ."""
    cfg = get_or_sync_ground_slab(info)
    if not isinstance(getattr(info, "slab_draw_confirmed", None), dict):
        info.slab_draw_confirmed = {}
    info.slab_draw_confirmed["-1"] = True
    def_h = int(cfg.get("default_h_mm", 100) or 100)
    info.preliminary.slab_h_mm = def_h
    for si, st_obj in enumerate(info.stories):
        for kb, md in cfg["bay_modes"].items():
            if md == "Trống":
                st_obj.bay_modes[kb] = "Trống"
            else:
                st_obj.bay_modes[kb] = "Sân thượng" if st_obj.is_roof else "Sàn chính"
        for kb, hv in cfg["bay_thickness_mm"].items():
            st_obj.bay_thickness_mm[kb] = int(hv or def_h)
        info.slab_draw_confirmed[str(si)] = True
    info.ensure_story_layouts()
    if isinstance(draft, dict) and draft:
        for uid_k, val in list(draft.items()):
            if isinstance(val, (tuple, list)) and len(val) == 2 and int(val[0]) == 0:
                draft[uid_k] = (0, def_h)
    return len(info.stories)


def render_ground_slab_editor(info: ProjectInfo, ver: int) -> None:
    """Hiển thị bảng thiết lập kết cấu & chiều dày từng ô sàn cho Sàn Tầng 1."""
    from ui.components.p1_prelim_helpers import _invalidate_prelim_cache

    cfg = get_or_sync_ground_slab(info)
    grid = info.grid
    rev_key = f"gslab_ed_rev_{ver}"
    g_rev = int(st.session_state.get(rev_key, 0))

    _bm_ed = getattr(info, "basement", None)
    _has_bm_ed = bool(_bm_ed is not None and getattr(_bm_ed, "enabled", False))
    if _has_bm_ed:
        st.markdown("**1. Giải pháp kết cấu — Sàn Nắp hầm / Sàn Tầng 1 (Cốt ±0.000)**")
        st.info("🏗️ Công trình đang bật Bán hầm / Tầng hầm: sàn cốt ±0.000 bắt buộc là **Sàn BTCT chịu lực (Nắp hầm)**, tự động đồng bộ tải trọng, ván khuôn đáy và thép 2 lớp.")
        cfg["system"] = GROUND_SLAB_SYSTEM_OPTIONS[0]
        st.selectbox(
            "🤖 Dạng Sàn Nắp hầm (khóa chịu lực):",
            GROUND_SLAB_SYSTEM_OPTIONS,
            index=0,
            disabled=True,
            key=f"gslab_sys_{ver}", help="Khi có bán hầm/tầng hầm, sàn cốt ±0.000 bắt buộc là bản sàn BTCT chịu lực tựa lên hệ dầm nắp hầm và tự động truyền tải vào FEM."
        )
    else:
        st.markdown("**1. Giải pháp kết cấu — Sàn Tầng 1 (Cốt ±0.000)**")
        cur_sys_idx = GROUND_SLAB_SYSTEM_OPTIONS.index(cfg["system"])
        cfg["system"] = st.selectbox(
            "✍️ Dạng Sàn Tầng 1:",
            GROUND_SLAB_SYSTEM_OPTIONS,
            index=cur_sys_idx,
            key=f"gslab_sys_{ver}", help="Chọn nền trệt đặt trực tiếp trên đất đầm chặt (không truyền tải sàn xuống đà kiềng) hoặc sàn BTCT chịu lực kê lên đà kiềng (dùng cho nền đất yếu)."
        )

    with st.expander("⚡ Gán nhanh bề dày cho tất cả ô Sàn Tầng 1", expanded=False):
        q1, q2 = st.columns([1.1, 1.3], gap="small")
        with q1:
            q_h = int(
                st.selectbox(
                    "Bề dày h (mm):",
                    [80, 100, 110, 120, 130, 140, 150, 160, 180, 200],
                    index=1,
                    key=f"gslab_qh_{ver}", help="Chiều dày bản sàn BTCT (mm) theo TCVN 5574:2018: nhịp ≤ 3.5 m thường chọn 100 mm; 3.5–4.5 m chọn 120 mm; > 4.5 m chọn 130–150 mm."
                )
            )
        with q2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            if st.button("⚡ Gán toàn bộ Sàn Tầng 1", key=f"gslab_qbtn_{ver}", width="stretch", help="Gán đồng loạt bề dày h (mm) vừa chọn cho toàn bộ các ô sàn của Sàn Tầng 1."):
                cfg["default_h_mm"] = q_h
                for kb in list(cfg["bay_thickness_mm"].keys()):
                    cfg["bay_thickness_mm"][kb] = q_h
                info.slab_draw_confirmed["-1"] = True
                _invalidate_prelim_cache()
                st.session_state[rev_key] = g_rev + 1
                st.rerun()

    from core.room_function_catalog import ROOM_FUNCTION_LABELS, get_room_function_label, resolve_room_function_key

    st.markdown("**2. Ô Sàn mặt bằng — Sàn Tầng 1 (chọn trạng thái, công năng phòng & bề dày h)**")
    rows = []
    bay_keys: List[str] = []
    m_c = 0
    for ix, lx in enumerate(grid.x_spans_m):
        for iy, ly in enumerate(grid.y_spans_m):
            kb = f"{ix}-{iy}"
            bay_keys.append(kb)
            md = cfg["bay_modes"].get(kb, "Sàn chính")
            if md != "Trống":
                m_c += 1
                sname = make_slab_panel_id(md, m_c)
            else:
                sname = "Trống"
            axis_txt = f"({grid.x_labels[ix]}–{grid.x_labels[ix+1]})×({grid.y_labels[iy]}–{grid.y_labels[iy+1]})"
            rows.append(
                {
                    "Ô sàn": sname,
                    "Lưới trục": axis_txt,
                    "Kích thước (m)": f"{lx:.2f}×{ly:.2f}",
                    "Trạng thái": md,
                    "Công năng phòng": get_room_function_label(cfg.get("bay_functions", {}).get(kb, "phong_khach")),
                    "Dày h (mm)": int(cfg["bay_thickness_mm"].get(kb, 100)),
                }
            )

    df = pd.DataFrame(rows)
    edited_df = st.data_editor(
        df,
        key=f"gslab_tbl_{ver}_{g_rev}",
        hide_index=True,
        width="stretch",
        height=min(340, 44 + 35 * max(1, len(rows))),
        column_config={
            "Ô sàn": st.column_config.TextColumn("Ký hiệu", disabled=True, width="small"),
            "Lưới trục": st.column_config.TextColumn("Trục", disabled=True, width="small"),
            "Kích thước (m)": st.column_config.TextColumn("L1×L2 (m)", disabled=True, width="small"),
            "Trạng thái": st.column_config.SelectboxColumn("Trạng thái", options=GROUND_BAY_MODE_OPTIONS, width="small"),
            "Công năng phòng": st.column_config.SelectboxColumn("Công năng phòng", options=ROOM_FUNCTION_LABELS, width="medium", help="Công năng phòng cho ô sàn Tầng 1 — đồng bộ thẳng sang Tải trọng & MEP."),
            "Dày h (mm)": st.column_config.NumberColumn("h (mm)", min_value=60, max_value=300, step=10, width="small"),
        },
    )

    changed_g = False
    for idx, row in edited_df.iterrows():
        if idx < len(bay_keys):
            kb = bay_keys[idx]
            new_md = str(row["Trạng thái"] or "Sàn chính")
            new_fn = resolve_room_function_key(str(row["Công năng phòng"] or "phong_khach"))
            new_h = int(row["Dày h (mm)"] or 100)
            if (
                cfg["bay_modes"].get(kb) != new_md
                or cfg.get("bay_functions", {}).get(kb) != new_fn
                or int(cfg["bay_thickness_mm"].get(kb, 100)) != new_h
            ):
                changed_g = True
            cfg["bay_modes"][kb] = new_md
            cfg.setdefault("bay_functions", {})[kb] = new_fn
            cfg["bay_thickness_mm"][kb] = new_h

    if changed_g:
        info.slab_draw_confirmed["-1"] = True
        _invalidate_prelim_cache()

    gb1, gb2 = st.columns([1.25, 1.35], gap="small")
    with gb1:
        if st.button(
            "✅ Xác nhận vẽ Sàn Tầng 1",
            type="primary",
            width="stretch",
            key=f"btn_confirm_gslab_only_{ver}",
            help="Xác nhận bố trí & bề dày Sàn Tầng 1 (cốt ±0.000) và cập nhật bản vẽ 2D.",
        ):
            info.slab_draw_confirmed["-1"] = True
            _invalidate_prelim_cache()
            st.session_state.tab4_flash = "Đã xác nhận vẽ Sàn Tầng 1 (Cốt ±0.000). Chọn Sàn Tầng 2 → Mái ở thanh trên hoặc nhấn nút bên cạnh để áp đồng loạt mọi tầng."
            st.rerun()
    with gb2:
        if st.button(
            "📋 Áp bố trí & h cho mọi tầng (T1→Mái)",
            width="stretch",
            key=f"btn_confirm_gslab_all_{ver}",
            help="Sao chép bố trí ô sàn và bề dày từ Sàn Tầng 1 lên tất cả Tầng 2 → Tầng Mái và xác nhận vẽ toàn bộ tầng để sang Tab Sơ bộ.",
        ):
            n_st_ap = apply_ground_slab_to_all_stories(info, st.session_state.get("prelim_draft_selections"))
            _invalidate_prelim_cache()
            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
            st.session_state.prelim_reset_rev = int(st.session_state.get("prelim_reset_rev", 0)) + 1
            st.session_state.tab4_flash = f"Đã xác nhận vẽ Sàn Tầng 1 và áp bố trí + bề dày cho đủ {n_st_ap}/{n_st_ap} tầng trên (Tầng 2 → Tầng Mái)."
            st.rerun()



def plot_ground_slab_plan_2d(info: ProjectInfo, height: int = 580) -> go.Figure:
    """Vẽ bản vẽ mặt bằng 2D tách lớp riêng cho Sàn Tầng 1 (chỉ ô sàn, tên & bề dày h)."""
    cfg = get_or_sync_ground_slab(info)
    grid = info.grid
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))

    slabs: List[Dict[str, Any]] = []
    m_c = 0
    for ix in range(len(grid.x_spans_m)):
        for iy in range(len(grid.y_spans_m)):
            kb = f"{ix}-{iy}"
            md = cfg["bay_modes"].get(kb, "Sàn chính")
            if md == "Trống":
                continue
            m_c += 1
            sname = make_slab_panel_id(md, m_c)
            hs_val = int(cfg["bay_thickness_mm"].get(kb, 100) or 100)
            lx_m = float(grid.x_spans_m[ix])
            ly_m = float(grid.y_spans_m[iy])
            ax_rng = f"({grid.x_labels[ix]}–{grid.x_labels[ix + 1]}) × ({grid.y_labels[iy]}–{grid.y_labels[iy + 1]})"
            slabs.append(
                {
                    "name": sname,
                    "bay_key": kb,
                    "axis_range": ax_rng,
                    "mode": md,
                    "system": str(cfg.get("system", "")),
                    "lx_m": lx_m,
                    "ly_m": ly_m,
                    "area_m2": round(lx_m * ly_m, 2),
                    "x0_m": xs[ix],
                    "y0_m": ys[iy],
                    "x1_m": xs[ix + 1],
                    "y1_m": ys[iy + 1],
                    "thickness_mm": hs_val,
                    "is_balcony": (md == "Sân / Khu ẩm"),
                }
            )

    return plot_layered_story_plan(
        view_mode="slab_only",
        x_spans=list(grid.x_spans_m),
        y_spans=list(grid.y_spans_m),
        slabs=slabs,
        floor_label="Sàn Tầng 1 (±0.000)",
        x_labels=list(grid.x_labels),
        y_labels=list(grid.y_labels),
        height=height,
    )
