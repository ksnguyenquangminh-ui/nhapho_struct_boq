"""
ui/components/p2_ground_loads.py
Đồng bộ tải trọng Phần ngầm & Tầng 1 (Sàn Tầng 1 cốt ±0.000, Tường xây Tầng 1 trên
Đà kiềng/Giằng móng, Trọng lượng bản thân Cổ móng – GM – ĐK theo substructure_v2)
và sinh payload Dirty Check cho Bước 2 (2. Tải Trọng).
"""

from __future__ import annotations

from typing import (
    Any,
    Callable,
    Dict,
    List,
)

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import LIVE_LOAD_PRESETS
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_wall_line_load,
    resolve_finishing_layers_for_preset,
)
from models.project_model import (
    WALL_BRICK_TYPES,
    ProjectInfo,
    make_column_axis_id,
)
from ui.components.p1_ground_slab import (
    GROUND_SLAB_SYSTEM_OPTIONS,
    get_or_sync_ground_slab,
)

from ui.components.p2_ground_loads_calc import (  # noqa: F401
    _cum_coords,
    resolve_substructure_for_project,
    _nearest_grid_axis_id,
    _get_datum_wall_support_segments,
    _is_perimeter_segment,
    _default_t1_wall_height_m,
    get_or_sync_ground_wall_configs,
    apply_default_t1_wall_preset,
    get_ground_slab_bay_load_cfg,
    is_ground_slab_structural,
    compute_substructure_nodal_loads,
    build_step2_payload,
)


def render_ground_slab_loads_editor(
    info: ProjectInfo,
    ver: int,
    layers: List[SlabLayer],
    preset_opts: List[str],
    on_change: Callable[[], None],
) -> None:
    """Giao diện gán Preset hoàn thiện & hoạt tải từng ô cho Sàn Tầng 1 (cốt ±0.000)."""
    gcfg = get_or_sync_ground_slab(info)
    sys_name = str(gcfg.get("system", GROUND_SLAB_SYSTEM_OPTIONS[0]))
    is_struct = is_ground_slab_structural(info)
    g_rev = int(st.session_state.get("p2_gslab_rev", 0))

    if is_struct:
        st.success(
            f"🏗️ **Hệ Sàn Tầng 1 (đồng bộ từ Bước 1):** `{sys_name}` — "
            "Tải trọng Sàn Tầng 1 sẽ tự động truyền xuống hệ **Đà kiềng & Nền móng**."
        )
        cur_tf = bool(gcfg.get("transfer_to_foundation", True))
        new_tf = st.checkbox(
            "☑️ Truyền tải trọng Sàn Tầng 1 xuống Đà kiềng & Móng trong Sơ đồ truyền tải",
            value=cur_tf,
            key=f"p2_gslab_tf_{ver}", help="Bật để truyền tải trọng sàn BTCT tầng 1 xuống đà kiềng & móng trong sơ đồ truyền tải 4 cấp và FEM (tắt nếu nền trệt đặt trên đất)."
        )
        if new_tf != cur_tf:
            gcfg["transfer_to_foundation"] = new_tf
            on_change()
            st.rerun()
    else:
        st.info(
            f"📌 **Hệ Sàn Tầng 1 (đồng bộ từ Bước 1):** `{sys_name}` — "
            "Sàn tựa trực tiếp lên nền đất đầm chặt (**0 kN** truyền vào khung/cọc). "
            "*(Muốn đổi sang sàn chịu lực kê đà kiềng, chỉnh tại Bước 1 → Tab Sàn → Sàn Tầng 1).*"
        )

    c_b1, c_b2, c_b3 = st.columns([1.4, 1.0, 1.0])
    with c_b1:
        bulk_p = st.selectbox("✍️ Áp nhanh Preset cho Sàn Tầng 1:", preset_opts, key=f"p2_gslab_bulkp_{ver}", help="Áp dụng nhanh bộ lớp hoàn thiện sàn tiêu chuẩn (Phòng ở, WC chống thấm, Ban công, Mái lát gạch...) cho toàn bộ ô sàn tầng đang chọn.")
    with c_b2:
        st.write("")
        if st.button("⚡ Áp cả Sàn T1", width="stretch", key=f"p2_gslab_bulkbtn_{ver}", help='Thực hiện thao tác: Áp cả Sàn T1.'):
            bl = gcfg.setdefault("bay_loads", {})
            for ix in range(len(info.grid.x_spans_m)):
                for iy in range(len(info.grid.y_spans_m)):
                    bk = f"{ix}-{iy}"
                    if str((gcfg.get("bay_modes") or {}).get(bk, "Sàn chính")) == "Trống":
                        continue
                    cur = get_ground_slab_bay_load_cfg(info, bk)
                    cur["finishing_preset"] = bulk_p
                    bl[bk] = cur
            on_change()
            st.session_state["p2_gslab_rev"] = g_rev + 1
            st.rerun()
    with c_b3:
        st.write("")
        if st.button("🔄 Đặt lại Sàn T1", width="stretch", key=f"p2_gslab_rstbtn_{ver}", help='Thực hiện thao tác: Đặt lại Sàn T1.'):
            gcfg["bay_loads"] = {}
            on_change()
            st.session_state["p2_gslab_rev"] = g_rev + 1
            st.rerun()

    usage_opts = ["(Kế thừa Tầng 1)"] + list(LIVE_LOAD_PRESETS.keys())
    st0_usage = info.stories[0].usage if info.stories else "A1_NHA_O"
    bay_modes = gcfg.get("bay_modes") or {}
    bay_hs = gcfg.get("bay_thickness_mm") or {}

    rows = []
    row_keys: List[str] = []
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bk = f"{ix}-{iy}"
            md = str(bay_modes.get(bk, "Sàn chính"))
            if md == "Trống":
                continue
            hs_mm = int(bay_hs.get(bk, gcfg.get("default_h_mm", 100)) or 100)
            cfg = get_ground_slab_bay_load_cfg(info, bk)
            p_layers = resolve_finishing_layers_for_preset(cfg["finishing_preset"], info.finishing_presets, layers)
            eff_u = cfg["usage_code"] if cfg["usage_code"] else st0_usage
            qk_ov = cfg["qk_override_kN_m2"] if cfg["qk_override_kN_m2"] >= 0 else None
            sl = calc_slab_loads(hs_mm, eff_u, p_layers, cfg["partition_equiv_kN_m2"], cfg["extra_dead_kN_m2"], qk_ov)
            pos_lbl = f"({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]})×({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]})"
            row_keys.append(bk)
            rows.append(
                {
                    "🤖 Mã ô": bk,
                    "🤖 Vị trí / Loại": f"{pos_lbl} • {md} ({lx:.1f}×{ly:.1f}m)",
                    "🤖 h (mm)": hs_mm,
                    "✍️ Preset hoàn thiện": cfg["finishing_preset"] if cfg["finishing_preset"] in preset_opts else "Mặc định",
                    "✍️ Công năng riêng": cfg["usage_code"] if cfg["usage_code"] in usage_opts else "(Kế thừa Tầng 1)",
                    "✍️ Ghi đè qk (-1=Tự)": float(cfg["qk_override_kN_m2"]),
                    "✍️ Tĩnh tải thêm": float(cfg["extra_dead_kN_m2"]),
                    "✍️ Tường ngăn q.đổi": float(cfg["partition_equiv_kN_m2"]),
                    "🤖 gd / qd (kN/m²)": f"{sl['total_gd']:.2f} / {sl['qd']:.2f}",
                    "🤖 Tổng tt (kN/m²)": round(sl["total_gd"] + sl["qd"], 2),
                }
            )

    if not rows:
        st.info("Sàn Tầng 1 hiện chưa có ô sàn nào đang bật.")
        return

    ed = st.data_editor(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        disabled=["🤖 Mã ô", "🤖 Vị trí / Loại", "🤖 h (mm)", "🤖 gd / qd (kN/m²)", "🤖 Tổng tt (kN/m²)"],
        column_config={
            "✍️ Preset hoàn thiện": st.column_config.SelectboxColumn(options=preset_opts),
            "✍️ Công năng riêng": st.column_config.SelectboxColumn(options=usage_opts),
            "✍️ Ghi đè qk (-1=Tự)": st.column_config.NumberColumn(min_value=-1.0, max_value=15.0, step=0.5),
            "✍️ Tĩnh tải thêm": st.column_config.NumberColumn(min_value=0.0, max_value=15.0, step=0.2),
            "✍️ Tường ngăn q.đổi": st.column_config.NumberColumn(min_value=0.0, max_value=8.0, step=0.2),
        },
        key=f"p2_gslab_ed_{ver}_{g_rev}",
    )

    changed = False
    bl_store = gcfg.setdefault("bay_loads", {})
    for idx_r, (_, r) in enumerate(ed.iterrows()):
        bk = row_keys[idx_r]
        raw_u = str(r["✍️ Công năng riêng"])
        new_item = {
            "finishing_preset": str(r["✍️ Preset hoàn thiện"]),
            "usage_code": "" if raw_u == "(Kế thừa Tầng 1)" else raw_u,
            "qk_override_kN_m2": float(r["✍️ Ghi đè qk (-1=Tự)"]),
            "extra_dead_kN_m2": max(0.0, float(r["✍️ Tĩnh tải thêm"])),
            "partition_equiv_kN_m2": max(0.0, float(r["✍️ Tường ngăn q.đổi"])),
        }
        old_item = get_ground_slab_bay_load_cfg(info, bk)
        if new_item != old_item:
            bl_store[bk] = new_item
            changed = True
    if changed:
        on_change()
        st.rerun()


def _plot_ground_walls_plan_2d(
    info: ProjectInfo,
    segs: List[Dict[str, Any]],
    w_cfgs: Dict[str, Dict[str, Any]],
    hl_keys: set,
    dark_bg: bool = True,
    height: int = 520,
) -> go.Figure:
    """Vẽ mặt bằng 2D tường xây Tầng 1 đặt trên Đà kiềng / Giằng móng cốt ±0.000."""
    xs = _cum_coords(list(info.grid.x_spans_m))
    ys = _cum_coords(list(info.grid.y_spans_m))
    max_x = xs[-1] if xs else 4.5
    max_y = ys[-1] if ys else 15.0

    bg = "#0B1120" if dark_bg else "#FFFFFF"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    grid_c = "rgba(148,163,184,0.28)" if dark_bg else "rgba(71,85,105,0.28)"
    beam_c = "#475569" if dark_bg else "#94A3B8"

    fig = go.Figure()

    # Lưới trục mờ
    for x, xl in zip(xs, info.grid.x_labels):
        fig.add_trace(
            go.Scatter(
                x=[x, x], y=[-0.5, max_y + 0.5], mode="lines",
                line=dict(color=grid_c, width=1, dash="dashdot"),
                hoverinfo="skip", showlegend=False,
            )
        )
        fig.add_annotation(x=x, y=-0.72, text=f"<b>{xl}</b>", showarrow=False, font=dict(color=fg, size=11))
    for y, yl in zip(ys, info.grid.y_labels):
        fig.add_trace(
            go.Scatter(
                x=[-0.5, max_x + 0.5], y=[y, y], mode="lines",
                line=dict(color=grid_c, width=1, dash="dashdot"),
                hoverinfo="skip", showlegend=False,
            )
        )
        fig.add_annotation(x=-0.72, y=y, text=f"<b>{yl}</b>", showarrow=False, font=dict(color=fg, size=11))

    # Vẽ từng đoạn ĐK/GM (viền đứt mảnh nếu không tường) & Tường Tầng 1 dạng SOLID ĐẶC theo bề dày thực
    import math as _m_gw

    for seg in segs:
        sk = seg["seg_key"]
        wc = w_cfgs.get(sk, {})
        th = int(wc.get("thickness_mm", 0) or 0)
        is_hl = sk in hl_keys
        x1, y1, x2, y2 = float(seg["x1_m"]), float(seg["y1_m"]), float(seg["x2_m"]), float(seg["y2_m"])
        xm, ym = 0.5 * (x1 + x2), 0.5 * (y1 + y2)
        dx_s, dy_s = x2 - x1, y2 - y1
        L_s = _m_gw.hypot(dx_s, dy_s)

        eff_h = float(wc.get("custom_height_m", 0.0) or 0.0) or _default_t1_wall_height_m(info, seg)
        wl = (
            calc_wall_line_load(
                eff_h, th, brick_type=str(wc.get("brick_type", WALL_BRICK_TYPES[0])),
                opening_ratio=float(wc.get("opening_ratio", 0.0) or 0.0),
            )
            if th > 0
            else {"gd_kN_m": 0.0}
        )
        hov = (
            f"<b>{seg['beam_name']} ({seg['kind']})</b><br>"
            f"Nhịp: {seg['node_start']}–{seg['node_end']} (L={seg['length_m']:.2f}m)<br>"
            f"Tường T1 SOLID: {th} mm | H={eff_h:.2f}m | gd={wl['gd_kN_m']:.2f} kN/m"
        )
        if th > 0 and L_s > 1e-4:
            half_wt = max(0.085, (float(th) / 1000.0) * 0.65)
            nx_s, ny_s = -dy_s / L_s, dx_s / L_s
            px_s = [x1 + nx_s * half_wt, x2 + nx_s * half_wt, x2 - nx_s * half_wt, x1 - nx_s * half_wt, x1 + nx_s * half_wt]
            py_s = [y1 + ny_s * half_wt, y2 + ny_s * half_wt, y2 - ny_s * half_wt, y1 - ny_s * half_wt, y1 + ny_s * half_wt]
            if is_hl:
                fill_c = "rgba(244, 63, 94, 0.94)"
                line_c, lw = "#FFE4E6", 2.2
            elif th >= 200:
                fill_c = "rgba(239, 68, 68, 0.88)" if dark_bg else "rgba(185, 28, 28, 0.88)"
                line_c, lw = ("#FCA5A5" if dark_bg else "#7F1D1D"), 1.4
            else:
                fill_c = "rgba(14, 165, 233, 0.86)" if dark_bg else "rgba(2, 132, 199, 0.86)"
                line_c, lw = ("#BAE6FD" if dark_bg else "#075985"), 1.2
            fig.add_trace(
                go.Scatter(
                    x=px_s, y=py_s, mode="lines", fill="toself",
                    fillcolor=fill_c, line=dict(color=line_c, width=lw),
                    hovertemplate=hov + "<extra></extra>",
                    showlegend=False,
                )
            )
        else:
            fig.add_trace(
                go.Scatter(
                    x=[x1, x2], y=[y1, y2], mode="lines",
                    line=dict(color="#F43F5E" if is_hl else beam_c, width=3.0 if is_hl else 1.5, dash="dot"),
                    hovertemplate=hov + "<extra></extra>",
                    showlegend=False,
                )
            )
        if th > 0:
            lbl = f"T{th} ({wl['gd_kN_m']:.1f})"
            fig.add_annotation(
                x=xm, y=ym, text=lbl, showarrow=False,
                font=dict(size=10, color="#FFFFFF" if dark_bg else "#0F172A"),
                bgcolor="rgba(15,23,42,0.75)" if dark_bg else "rgba(255,255,255,0.85)",
                borderpad=2,
            )

    # Nút cột (chỉ hiển thị cột hoạt động Tầng 1)
    cx_pts: List[float] = []
    cy_pts: List[float] = []
    for _ix_c, _x_c in enumerate(xs):
        for _iy_c, _y_c in enumerate(ys):
            _ax_c = make_column_axis_id(info.grid.x_labels[_ix_c], info.grid.y_labels[_iy_c])
            if hasattr(info, "is_column_active") and not info.is_column_active(_ax_c, story_index=0):
                continue
            cx_pts.append(_x_c)
            cy_pts.append(_y_c)
    fig.add_trace(
        go.Scatter(
            x=cx_pts, y=cy_pts, mode="markers",
            marker=dict(symbol="square", size=9, color="#22D3EE" if dark_bg else "#0284C7", line=dict(color=fg, width=1)),
            hoverinfo="skip", showlegend=False,
        )
    )

    fig.update_layout(
        title=dict(
            text="<b>Mặt bằng Tường xây Tầng 1 trên Đà kiềng / GM (Cốt ±0.000)</b>",
            font=dict(size=13, color=fg), x=0.02,
        ),
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        height=height,
        margin=dict(l=20, r=20, t=42, b=20),
        xaxis=dict(visible=False, scaleanchor="y", scaleratio=1, range=[-1.2, max_x + 1.0]),
        yaxis=dict(visible=False, range=[-1.2, max_y + 1.0]),
    )
    return fig


def render_ground_walls_editor(
    info: ProjectInfo,
    ver: int,
    on_change: Callable[[], None],
    plotly_cfg: Dict[str, Any],
) -> None:
    """Giao diện khai báo Tường xây Tầng 1 đặt trực tiếp lên Đà kiềng / Giằng móng cốt ±0.000."""
    wrev = int(st.session_state.get("p2_gwall_rev", 0))
    segs = _get_datum_wall_support_segments(info)
    w_cfgs = get_or_sync_ground_wall_configs(info)
    resolved = resolve_substructure_for_project(info)

    hl_key = f"p2_hl_gwalls_{ver}"
    if hl_key not in st.session_state:
        st.session_state[hl_key] = set()

    st.info(
        f"🧱 **Tường xây Tầng 1 đặt trên hệ dầm cốt ±0.000** (đồng bộ từ Bước 1 → Tab 5. Phần ngầm): "
        f"Hiện có **{len(segs)} đoạn** đỡ tường "
        f"({'Đà kiềng cốt ±0.000' if not resolved.same_elevation else 'Giằng móng + Đà kiềng đã khử trùng do H_cổ = 0'}). "
        "Tải tường Tầng 1 được truyền trực tiếp xuống Đà kiềng & Móng (không tính nhầm vào khung tầng trên)."
    )

    b1, b2, _ = st.columns([1.4, 1.1, 1.5])
    with b1:
        if st.button("⚡ Áp mẫu chuẩn T1 (Biên 200 / Trong 100)", width="stretch", key=f"p2_gw_preset_{ver}", help='Thực hiện thao tác: Áp mẫu chuẩn T1 (Biên 200 / Trong 100).'):
            apply_default_t1_wall_preset(info, clear_all=False)
            on_change()
            st.session_state["p2_gwall_rev"] = wrev + 1
            st.rerun()
    with b2:
        if st.button("🧹 Xóa hết tường T1", width="stretch", key=f"p2_gw_clear_{ver}", help='Thực hiện thao tác: Xóa hết tường T1 (kiểm tra lại thông số sau khi thay đổi).'):
            apply_default_t1_wall_preset(info, clear_all=True)
            on_change()
            st.session_state["p2_gwall_rev"] = wrev + 1
            st.rerun()

    if not segs:
        st.warning("Chưa có đoạn Đà kiềng hoặc Giằng móng nào ở cốt ±0.000. Hãy bật tại Bước 1 → Tab 5. Phần ngầm.")
        return

    edit_col, plot_col = st.columns([1.3, 1.0])
    cur_hl = st.session_state[hl_key]

    with edit_col:
        rows = []
        seg_keys: List[str] = []
        for seg in segs:
            sk = seg["seg_key"]
            wc = w_cfgs[sk]
            th = int(wc["thickness_mm"])
            cust_h = float(wc["custom_height_m"])
            eff_h = cust_h if cust_h > 0.05 else _default_t1_wall_height_m(info, seg)
            wl = (
                calc_wall_line_load(
                    eff_h, th, brick_type=str(wc["brick_type"]), opening_ratio=float(wc["opening_ratio"])
                )
                if th > 0
                else {"gd_kN_m": 0.0}
            )
            seg_keys.append(sk)
            rows.append(
                {
                    "✨ Soi": sk in cur_hl,
                    "🤖 Đoạn ĐK/GM": f"{seg['beam_name']} ({seg['node_start']}–{seg['node_end']})",
                    "🤖 Trục": f"{seg['axis_line']} ({seg['axis_dir']})",
                    "🤖 L (m)": round(seg["length_m"], 2),
                    "✍️ Dày (mm)": th,
                    "✍️ Cửa (%)": int(round(float(wc["opening_ratio"]) * 100)),
                    "✍️ Vật liệu": wc["brick_type"],
                    "✍️ H riêng (0=Tự)": cust_h,
                    "🤖 gd (kN/m)": round(float(wl["gd_kN_m"]), 2),
                }
            )

        ed_gw = st.data_editor(
            pd.DataFrame(rows),
            width="stretch",
            hide_index=True,
            disabled=["🤖 Đoạn ĐK/GM", "🤖 Trục", "🤖 L (m)", "🤖 gd (kN/m)"],
            column_config={
                "✨ Soi": st.column_config.CheckboxColumn(),
                "✍️ Dày (mm)": st.column_config.SelectboxColumn(options=[0, 100, 110, 150, 200, 220, 250]),
                "✍️ Cửa (%)": st.column_config.NumberColumn(min_value=0, max_value=80, step=5),
                "✍️ Vật liệu": st.column_config.SelectboxColumn(options=list(WALL_BRICK_TYPES)),
                "✍️ H riêng (0=Tự)": st.column_config.NumberColumn(min_value=0.0, max_value=6.0, step=0.1),
            },
            key=f"p2_gw_ed_{ver}_{wrev}",
        )

        new_hl = set()
        changed = False
        for idx_r, (_, r) in enumerate(ed_gw.iterrows()):
            sk = seg_keys[idx_r]
            if bool(r["✨ Soi"]):
                new_hl.add(sk)
            old_wc = w_cfgs[sk]
            new_wc = {
                "thickness_mm": int(r["✍️ Dày (mm)"]),
                "opening_ratio": round(max(0.0, min(0.8, float(r["✍️ Cửa (%)"]) / 100.0)), 3),
                "brick_type": str(r["✍️ Vật liệu"]),
                "custom_height_m": round(max(0.0, float(r["✍️ H riêng (0=Tự)"])), 2),
                "align_mode": str(old_wc.get("align_mode", "center") or "center"),
            }
            if (
                int(old_wc.get("thickness_mm", 0) or 0) != new_wc["thickness_mm"]
                or abs(float(old_wc.get("opening_ratio", 0.0) or 0.0) - new_wc["opening_ratio"]) > 1e-4
                or str(old_wc.get("brick_type", "")) != new_wc["brick_type"]
                or abs(float(old_wc.get("custom_height_m", 0.0) or 0.0) - new_wc["custom_height_m"]) > 1e-4
            ):
                w_cfgs[sk] = new_wc
                changed = True

        if new_hl != cur_hl:
            st.session_state[hl_key] = new_hl
            if not changed:
                st.rerun()

        if changed:
            info.soil.foundation_layout["substructure_v2_walls"] = w_cfgs
            on_change()
            st.rerun()

    with plot_col:
        dark_bg = bool(st.session_state.get("plan_dark_bg", True))
        fig_gw = _plot_ground_walls_plan_2d(info, segs, w_cfgs, st.session_state[hl_key], dark_bg=dark_bg, height=500)
        st.plotly_chart(fig_gw, width="stretch", key=f"p2_gw_plot_{ver}_{wrev}", config=plotly_cfg)

        len_200 = sum(s["length_m"] for s in segs if int(w_cfgs[s["seg_key"]]["thickness_mm"]) >= 200)
        len_100 = sum(s["length_m"] for s in segs if 0 < int(w_cfgs[s["seg_key"]]["thickness_mm"]) < 200)
        st.caption(
            f"🤖 **Tổng tường Tầng 1 trên ĐK/GM:** Tường ≥200mm: **{len_200:.1f} m** • Tường 100–150mm: **{len_100:.1f} m**."
        )
    from ui.components.p2_load_guides_and_wind_viz import render_wall_load_guide

    render_wall_load_guide()
