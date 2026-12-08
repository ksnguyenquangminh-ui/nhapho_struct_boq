"""Các cụm trực quan hóa & tùy biến chuyên sâu cho Bước 2 (Đợt 34):
- Heatmap 2D tải trọng sàn & ban công 4 phía (gd + qd, kN/m²).
- Tạo / Nhân bản / Xóa Preset hoàn thiện mới.
- Quản lý Tải đặc biệt (sửa trực tiếp, xóa bất kỳ dòng, 5 mẫu nhanh 1-click) & Tải tuyến mép ban công tùy biến.
- Thanh gán nhanh tường xây theo nhóm & đánh dấu tường ngăn trên sàn trên mặt bằng 2D.
- Đối chiếu Gió 2 phương X–Y & Mô-men lật đáy M_lat.
- Đối chiếu trực diện Gió vs. Động đất (Fb / V_gio).
- Xem trước Ma trận Tổ hợp Tải trọng (Điều 7 TCVN 2737:2023) & Tóm tắt Áp lực đất/nước + Đẩy nổi Tầng hầm.
"""

from __future__ import annotations

import math
from dataclasses import asdict
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    get_default_finishing_presets,
    resolve_finishing_layers_for_preset,
)
from core.loads.load_combinations import get_standard_combinations
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import ProjectInfo, SpecialLoadItem, get_story_slab_level_name

BALCONY_EDGE_LOAD_PRESETS: Dict[str, float] = {
    "Không cộng thêm (0.0 kN/m — mặc định)": 0.0,
    "Lan can sắt / kính cường lực (0.5 kN/m)": 0.5,
    "Tường gạch 100 cao 1.1m (2.2 kN/m)": 2.2,
    "Tường gạch + bồn hoa BTCT mép ngoài (4.5 kN/m)": 4.5,
}

SPECIAL_LOAD_TEMPLATES: List[Tuple[str, str, float, float, float, float]] = [
    ("💧 Bồn nước 2000L", "Bồn nước Inox 2000L (mái)", 2.0, 20.0, 1.1, 1.2),
    ("☀️ Máy NLMT 300L", "Máy năng lượng mặt trời 300L", 1.2, 3.3, 1.1, 1.2),
    ("🌿 Bồn cây sân thượng", "Bồn cây + đất trồng sân thượng", 12.0, 2.0, 1.2, 1.3),
    ("❄️ Cục nóng VRV", "Tổ máy lạnh trung tâm VRV/Multi", 4.5, 0.5, 1.1, 1.2),
    ("🚗 Ô tô con Gara", "Tải trọng xe ô tô con (Gara T1)", 0.0, 20.0, 1.1, 1.3),
]


def _cum_coords(spans: List[float]) -> List[float]:
    acc = 0.0
    out = [0.0]
    for v in spans:
        acc += float(v)
        out.append(round(acc, 4))
    return out


def _heat_rgba(total_kN_m2: float, vmin: float, vmax: float, is_balcony: bool = False) -> Tuple[str, str]:
    """Ánh xạ cường độ tải tổng (gd + qd) sang dải màu trực quan xanh lục -> vàng hổ phách -> cam đỏ."""
    t = 0.5 if vmax <= vmin + 1e-6 else max(0.0, min(1.0, (total_kN_m2 - vmin) / (vmax - vmin)))
    if t <= 0.5:
        u = t / 0.5
        r = int(round(16 + (245 - 16) * u))
        g = int(round(185 + (158 - 185) * u))
        b = int(round(129 + (11 - 129) * u))
    else:
        u = (t - 0.5) / 0.5
        r = int(round(245 + (239 - 245) * u))
        g = int(round(158 + (68 - 158) * u))
        b = int(round(11 + (68 - 11) * u))
    alpha = 0.34 if is_balcony else 0.42
    return f"rgba({r},{g},{b},{alpha})", f"rgb({r},{g},{b})"


def plot_story_slab_load_heatmap(
    info: ProjectInfo,
    story_index: int,
    layers: List[SlabLayer],
    dark_bg: bool = True,
    height: int = 440,
) -> go.Figure:
    """Vẽ Mặt bằng 2D Heatmap tải trọng sàn (gd + qd, kN/m²) & Preset hoàn thiện cho tầng `story_index`."""
    grid = info.grid
    xs = _cum_coords(list(grid.x_spans_m))
    ys = _cum_coords(list(grid.y_spans_m))
    max_x, max_y = xs[-1], ys[-1]
    story = info.stories[max(0, min(int(story_index), len(info.stories) - 1))]
    lvl_name = get_story_slab_level_name(info.stories, story_index)

    bg = "#0B1120" if dark_bg else "#FFFFFF"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    grid_c = "rgba(148,163,184,0.28)" if dark_bg else "rgba(71,85,105,0.28)"

    panels: List[Dict[str, Any]] = []
    for ix, lx in enumerate(grid.x_spans_m):
        for iy, ly in enumerate(grid.y_spans_m):
            bk = f"{ix}-{iy}"
            mode = info.get_bay_mode(story, ix, iy)
            sw_full = (
                info.is_stairwell_on_story(story_index)
                and bool(info.stairwell.full_bay)
                and info.stairwell.bay_ix == ix
                and info.stairwell.bay_iy == iy
            )
            if mode == "Trống":
                panels.append({"key": bk, "x0": xs[ix], "y0": ys[iy], "x1": xs[ix + 1], "y1": ys[iy + 1], "void": True, "label": "TRỐNG"})
                continue
            if mode == "Cầu thang" or sw_full:
                panels.append({"key": bk, "x0": xs[ix], "y0": ys[iy], "x1": xs[ix + 1], "y1": ys[iy + 1], "stair": True, "label": "CẦU THANG"})
                continue
            cfg = info.get_bay_load_config(story, bk)
            hs_mm = info.get_bay_thickness_mm(story, ix, iy)
            p_ly = resolve_finishing_layers_for_preset(cfg.finishing_preset, info.finishing_presets, layers)
            eff_u = cfg.usage_code if cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
            qk_ov = cfg.qk_override_kN_m2 if cfg.qk_override_kN_m2 >= 0 else None
            sl = calc_slab_loads(hs_mm, eff_u, p_ly, cfg.partition_equiv_kN_m2, cfg.extra_dead_kN_m2, qk_ov)
            pw_eq = calc_slab_partition_wall_equiv_load(info.get_bay_partition_walls(story, bk), max(lx * ly, 1e-6))
            gd_tot = round(float(sl["total_gd"]) + float(pw_eq["equiv_gd_kN_m2"]), 2)
            qd_tot = round(float(sl["qd"]), 2)
            panels.append(
                {
                    "key": bk,
                    "x0": xs[ix], "y0": ys[iy], "x1": xs[ix + 1], "y1": ys[iy + 1],
                    "gd": gd_tot, "qd": qd_tot, "tot": round(gd_tot + qd_tot, 2),
                    "preset": cfg.finishing_preset, "hs": int(hs_mm), "is_bc": False,
                }
            )

    # Bổ sung đủ 4 ban công (Trước / Sau / Trái / Phải)
    bc_defs = [
        ("BC-FRONT", float(getattr(story, "front_cantilever_m", 0.0) or 0.0), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), 0.0, -1.0, max_x, 0.0),
        ("BC-REAR", float(getattr(story, "rear_cantilever_m", 0.0) or 0.0), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), 0.0, max_y, max_x, max_y + 1.0),
        ("BC-LEFT", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), -1.0, 0.0, 0.0, max_y),
        ("BC-RIGHT", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), max_x, 0.0, max_x + 1.0, max_y),
    ]
    x_min_plot, x_max_plot = 0.0, max_x
    y_min_plot, y_max_plot = 0.0, max_y
    for bk, bc_len, bc_h, rx0, ry0, rx1, ry1 in bc_defs:
        if bc_len <= 1e-4:
            continue
        if bk == "BC-FRONT":
            ry0 = -bc_len
            y_min_plot = min(y_min_plot, ry0)
        elif bk == "BC-REAR":
            ry1 = max_y + bc_len
            y_max_plot = max(y_max_plot, ry1)
        elif bk == "BC-LEFT":
            rx0 = -bc_len
            x_min_plot = min(x_min_plot, rx0)
        else:
            rx1 = max_x + bc_len
            x_max_plot = max(x_max_plot, rx1)
        cfg = info.get_bay_load_config(story, bk)
        p_ly = resolve_finishing_layers_for_preset(cfg.finishing_preset, info.finishing_presets, layers)
        eff_u = cfg.usage_code if cfg.usage_code else "A1_BAN_CONG"
        qk_ov = cfg.qk_override_kN_m2 if cfg.qk_override_kN_m2 >= 0 else None
        sl = calc_slab_loads(bc_h, eff_u, p_ly, cfg.partition_equiv_kN_m2, cfg.extra_dead_kN_m2, qk_ov)
        panels.append(
            {
                "key": bk, "x0": rx0, "y0": ry0, "x1": rx1, "y1": ry1,
                "gd": round(float(sl["total_gd"]), 2), "qd": round(float(sl["qd"]), 2),
                "tot": round(float(sl["total_design_kN_m2"]), 2),
                "preset": cfg.finishing_preset, "hs": int(bc_h), "is_bc": True,
            }
        )

    active_tots = [p["tot"] for p in panels if "tot" in p]
    vmin = min(active_tots) if active_tots else 6.0
    vmax = max(active_tots) if active_tots else 12.0

    fig = go.Figure()
    for x, xl in zip(xs, grid.x_labels):
        fig.add_trace(go.Scatter(x=[x, x], y=[y_min_plot - 0.4, y_max_plot + 0.4], mode="lines", line=dict(color=grid_c, width=1, dash="dashdot"), hoverinfo="skip", showlegend=False))
        fig.add_annotation(x=x, y=y_min_plot - 0.65, text=f"<b>{xl}</b>", showarrow=False, font=dict(color=fg, size=10.5))
    for y, yl in zip(ys, grid.y_labels):
        fig.add_trace(go.Scatter(x=[x_min_plot - 0.4, x_max_plot + 0.4], y=[y, y], mode="lines", line=dict(color=grid_c, width=1, dash="dashdot"), hoverinfo="skip", showlegend=False))
        fig.add_annotation(x=x_min_plot - 0.65, y=y, text=f"<b>{yl}</b>", showarrow=False, font=dict(color=fg, size=10.5))

    for p in panels:
        x0, y0, x1, y1 = p["x0"], p["y0"], p["x1"], p["y1"]
        xc, yc = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        if p.get("void") or p.get("stair"):
            fill_c = "rgba(100,116,139,0.14)" if p.get("stair") else "rgba(15,23,42,0.06)"
            line_c = "#94A3B8"
            fig.add_trace(go.Scatter(x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0], mode="lines", fill="toself", fillcolor=fill_c, line=dict(color=line_c, width=1.2, dash="dot"), hoverinfo="skip", showlegend=False))
            fig.add_annotation(x=xc, y=yc, text=f"<i>{p['label']}</i>", showarrow=False, font=dict(size=9.5, color="#94A3B8"))
            continue

        fill_c, line_c = _heat_rgba(p["tot"], vmin, vmax, is_balcony=bool(p.get("is_bc")))
        hov = (
            f"<b>Ô {p['key']}</b> (h={p['hs']} mm)<br>"
            f"Preset: <b>{p['preset']}</b><br>"
            f"Tĩnh tải tt g_d = <b>{p['gd']:.2f} kN/m²</b><br>"
            f"Hoạt tải tt q_d = <b>{p['qd']:.2f} kN/m²</b><br>"
            f"Tổng tải tt = <b>{p['tot']:.2f} kN/m²</b>"
        )
        fig.add_trace(
            go.Scatter(
                x=[x0, x1, x1, x0, x0], y=[y0, y0, y1, y1, y0],
                mode="lines", fill="toself", fillcolor=fill_c,
                line=dict(color=line_c, width=1.8, dash="dash" if p.get("is_bc") else "solid"),
                hovertemplate=hov + "<extra></extra>",
                showlegend=False,
            )
        )
        short_pr = p["preset"] if len(p["preset"]) <= 12 else (p["preset"][:11] + "…")
        fig.add_annotation(
            x=xc, y=yc,
            text=f"<b>{p['key']}</b><br><b>{p['tot']:.1f}</b> kN/m²<br><span style='font-size:9px'>{short_pr}</span>",
            showarrow=False,
            font=dict(size=9.8, color=fg),
            bgcolor="rgba(15,23,42,0.55)" if dark_bg else "rgba(255,255,255,0.75)",
            borderpad=2,
        )

    fig.update_layout(
        title=dict(text=f"<b>Heatmap tải sàn {lvl_name} (g_d + q_d, kN/m²)</b>", font=dict(size=12.5, color=fg), x=0.02),
        paper_bgcolor=bg,
        plot_bgcolor=bg,
        height=height,
        margin=dict(l=16, r=16, t=38, b=16),
        xaxis=dict(visible=False, scaleanchor="y", scaleratio=1, range=[x_min_plot - 1.0, x_max_plot + 0.6]),
        yaxis=dict(visible=False, range=[y_min_plot - 1.0, y_max_plot + 0.6]),
    )
    return fig


def render_custom_preset_creator(
    info: ProjectInfo,
    ver: int,
    sel_preset: str,
    cur_layers: List[SlabLayer],
    on_change: Callable[[], None],
) -> None:
    """Cho phép kỹ sư tự tạo / nhân bản Preset hoàn thiện mới hoặc xóa Preset tùy chỉnh."""
    builtin_names = {"Mặc định"} | set(get_default_finishing_presets().keys())
    p_rev = int(st.session_state.get("p2_preset_rev", 0))
    bl_rev = int(st.session_state.get("p2_bl_rev", 0))

    c_new1, c_new2, c_new3 = st.columns([1.8, 1.0, 0.9], gap="small")
    with c_new1:
        new_pname = st.text_input(
            "✍️ Tạo Preset mới (nhân bản từ cấu hình đang chọn):",
            value="",
            placeholder="VD: Sân vườn đất 350mm, Sàn đá Granite...",
            key=f"p2_new_preset_name_{ver}_{p_rev}",
            help="Nhập tên cấu hình hoàn thiện sàn mới để nhân bản danh sách các lớp hiện tại thành 1 Preset riêng tái sử dụng cho nhiều ô sàn.",
        )
    with c_new2:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        if st.button("➕ Tạo Preset", width="stretch", key=f"p2_btn_create_preset_{ver}", help='Thực hiện thao tác: Tạo Preset (kiểm tra lại thông số sau khi thay đổi).'):
            clean_nm = new_pname.strip()
            if not clean_nm:
                st.warning("Hãy nhập tên Preset mới trước khi bấm Tạo.")
            elif clean_nm in builtin_names:
                st.warning(f"Tên '{clean_nm}' trùng cấu hình chuẩn có sẵn — hãy chọn tên khác.")
            else:
                if not isinstance(info.finishing_presets, dict):
                    info.finishing_presets = {}
                info.finishing_presets[clean_nm] = [asdict(x) for x in cur_layers]
                on_change()
                st.session_state["p2_preset_rev"] = p_rev + 1
                st.session_state["p2_bl_rev"] = bl_rev + 1
                st.rerun()
    with c_new3:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        can_del = (sel_preset not in builtin_names) and (sel_preset in (info.finishing_presets or {}))
        if st.button("🗑️ Xóa Preset", disabled=not can_del, width="stretch", key=f"p2_btn_del_preset_{ver}_{sel_preset}", help='Thực hiện thao tác: Xóa Preset (kiểm tra lại thông số sau khi thay đổi).'):
            info.finishing_presets.pop(sel_preset, None)
            # Chuyển các ô đang trỏ về Preset bị xóa về Mặc định
            for st_it in info.stories:
                for b_cfg in (st_it.bay_loads or {}).values():
                    if getattr(b_cfg, "finishing_preset", "") == sel_preset:
                        b_cfg.finishing_preset = "Mặc định"
            on_change()
            st.session_state["p2_preset_rev"] = p_rev + 1
            st.session_state["p2_bl_rev"] = bl_rev + 1
            st.rerun()


def render_balcony_edge_load_control(
    info: ProjectInfo,
    ver: int,
    on_change: Callable[[], None],
) -> None:
    """Cho phép tùy biến minh bạch tải tuyến mép ngoài ban công (lan can / tường chắn / bồn hoa)."""
    cur_val = round(max(0.0, float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0)), 2)
    c1, c2 = st.columns([1.6, 1.0], gap="small")
    with c1:
        preset_labels = list(BALCONY_EDGE_LOAD_PRESETS.keys()) + ["Tùy chỉnh trực tiếp (nhập bên phải)"]
        matched_lbl = next((k for k, v in BALCONY_EDGE_LOAD_PRESETS.items() if abs(v - cur_val) < 1e-3), preset_labels[-1])
        chosen_lbl = st.selectbox(
            "✍️ Mẫu tải tuyến mép ngoài Ban công (lan can / tường chắn / bồn hoa):",
            preset_labels,
            index=preset_labels.index(matched_lbl),
            key=f"p2_bc_rail_pre_{ver}",
            help="Tải trọng tiêu chuẩn phân bố dọc mép tự do ban công (kN/m): tự động truyền sang Báo cáo truyền tải 4 cấp, mô-men âm bản công-xôn & mô-men xoắn dầm biên ở Bước 4.",
        )
        if chosen_lbl in BALCONY_EDGE_LOAD_PRESETS:
            target_v = BALCONY_EDGE_LOAD_PRESETS[chosen_lbl]
            if abs(target_v - cur_val) > 1e-4:
                info.balcony_railing_kN_m = float(target_v)
                on_change()
                st.rerun()
    with c2:
        new_rail = st.number_input(
            "✍️ Tải tuyến mép BC g_lc (kN/m, tc):",
            min_value=0.0,
            max_value=15.0,
            value=float(cur_val),
            step=0.25,
            key=f"p2_bc_rail_val_{ver}",
            help="Giá trị tiêu chuẩn (kN/m) tác dụng lên mép ngoài ban công (0.0 = không cộng thêm; 0.5 = lan can kính/sắt; 2.2 = tường 100 cao 1.1m; 4.5 = tường + bồn hoa).",
        )
        if abs(float(new_rail) - cur_val) > 1e-4:
            info.balcony_railing_kN_m = round(float(new_rail), 2)
            on_change()
            st.rerun()


def render_special_loads_pro_manager(
    info: ProjectInfo,
    ver: int,
    on_change: Callable[[], None],
) -> None:
    """Quản lý Tải đặc biệt chuyên nghiệp: 5 mẫu nhanh 1-click + bảng sửa trực tiếp & chọn xóa bất kỳ dòng nào."""
    sp_rev = int(st.session_state.get("p2_sp_rev", 0))
    bay_opts: List[str] = [
        f"{ix}-{iy}"
        for ix in range(len(info.grid.x_spans_m))
        for iy in range(len(info.grid.y_spans_m))
    ] + ["BC-FRONT", "BC-REAR", "BC-LEFT", "BC-RIGHT"]

    st.caption("⚡ **Thêm nhanh mẫu tải đặc biệt phổ biến (1-click — tự đặt lên tầng phù hợp, có thể sửa lại ngay trong bảng):**")
    t_cols = st.columns(len(SPECIAL_LOAD_TEMPLATES), gap="small")
    for idx_t, (btn_lbl, t_name, t_gk, t_qk, t_gg, t_gq) in enumerate(SPECIAL_LOAD_TEMPLATES):
        with t_cols[idx_t]:
            if st.button(btn_lbl, width="stretch", key=f"p2_sp_tpl_{ver}_{idx_t}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.'):
                target_st = 0 if "Gara" in t_name else max(0, len(info.stories) - 1)
                info.special_loads.append(
                    SpecialLoadItem(
                        load_id=f"SP-{len(info.special_loads) + 1}-{target_st}",
                        name=t_name,
                        story_index=target_st,
                        bay_key=bay_opts[0],
                        gk_kN=float(t_gk),
                        qk_kN=float(t_qk),
                        gamma_f_g=float(t_gg),
                        gamma_f_q=float(t_gq),
                    )
                )
                on_change()
                st.session_state["p2_sp_rev"] = sp_rev + 1
                st.rerun()

    if info.special_loads:
        story_lbl_map = {
            i: f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})"
            for i in range(len(info.stories))
        }
        inv_story_map = {v: k for k, v in story_lbl_map.items()}
        rows_sp = [
            {
                "🗑️ Xóa": False,
                "🤖 ID": sp.load_id,
                "✍️ Mặt bằng sàn": story_lbl_map.get(sp.story_index, story_lbl_map[0]),
                "✍️ Mã ô": sp.bay_key if sp.bay_key in bay_opts else bay_opts[0],
                "✍️ Tên tải đặc biệt": sp.name,
                "✍️ gk (kN)": float(sp.gk_kN),
                "✍️ qk (kN)": float(sp.qk_kN),
                "✍️ γf_g": float(sp.gamma_f_g),
                "✍️ γf_q": float(sp.gamma_f_q),
            }
            for sp in info.special_loads
        ]
        ed_sp = st.data_editor(
            pd.DataFrame(rows_sp),
            width="stretch",
            hide_index=True,
            disabled=["🤖 ID"],
            column_config={
                "🗑️ Xóa": st.column_config.CheckboxColumn(width="small", help="Tích chọn dòng cần xóa rồi bấm nút Xóa các dòng đã chọn bên dưới."),
                "✍️ Mặt bằng sàn": st.column_config.SelectboxColumn(options=list(story_lbl_map.values()), required=True),
                "✍️ Mã ô": st.column_config.SelectboxColumn(options=bay_opts, required=True),
                "✍️ gk (kN)": st.column_config.NumberColumn(min_value=0.0, max_value=300.0, step=0.5),
                "✍️ qk (kN)": st.column_config.NumberColumn(min_value=0.0, max_value=200.0, step=0.5),
                "✍️ γf_g": st.column_config.NumberColumn(min_value=1.0, max_value=1.5, step=0.05),
                "✍️ γf_q": st.column_config.NumberColumn(min_value=1.0, max_value=1.5, step=0.05),
            },
            key=f"p2_sp_table_ed_{ver}_{sp_rev}",
        )
        del_indices: List[int] = []
        sp_changed = False
        for i_r, (_, r) in enumerate(ed_sp.iterrows()):
            if bool(r["🗑️ Xóa"]):
                del_indices.append(i_r)
            sp_obj = info.special_loads[i_r]
            ns_i = inv_story_map.get(str(r["✍️ Mặt bằng sàn"]), sp_obj.story_index)
            nb_k = str(r["✍️ Mã ô"])
            nn_m = str(r["✍️ Tên tải đặc biệt"]).strip() or sp_obj.name
            ngk = max(0.0, float(r["✍️ gk (kN)"]))
            nqk = max(0.0, float(r["✍️ qk (kN)"]))
            ngg = max(1.0, float(r["✍️ γf_g"]))
            ngq = max(1.0, float(r["✍️ γf_q"]))
            if (
                sp_obj.story_index != ns_i
                or sp_obj.bay_key != nb_k
                or sp_obj.name != nn_m
                or abs(sp_obj.gk_kN - ngk) > 1e-6
                or abs(sp_obj.qk_kN - nqk) > 1e-6
                or abs(sp_obj.gamma_f_g - ngg) > 1e-6
                or abs(sp_obj.gamma_f_q - ngq) > 1e-6
            ):
                sp_obj.story_index = ns_i
                sp_obj.bay_key = nb_k
                sp_obj.name = nn_m
                sp_obj.gk_kN = ngk
                sp_obj.qk_kN = nqk
                sp_obj.gamma_f_g = ngg
                sp_obj.gamma_f_q = ngq
                sp_changed = True
        if sp_changed:
            on_change()
            st.rerun()
        if del_indices:
            if st.button(f"🗑️ Xóa {len(del_indices)} dòng tải đặc biệt đã chọn", width="stretch", key=f"p2_sp_del_sel_{ver}_{sp_rev}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.'):
                info.special_loads = [sp for idx_s, sp in enumerate(info.special_loads) if idx_s not in set(del_indices)]
                on_change()
                st.session_state["p2_sp_rev"] = sp_rev + 1
                st.rerun()
    else:
        st.info("Chưa có tải trọng đặc biệt nào. Dùng các nút mẫu nhanh phía trên hoặc biểu mẫu tùy chỉnh bên dưới.")


def apply_wall_batch_preset(info: ProjectInfo, story_index: int, action: str) -> int:
    """Áp nhanh cấu hình tường xây theo nhóm (tường biên / tường ngăn / lan can sân thượng) cho tầng `story_index`."""
    story = info.stories[max(0, min(int(story_index), len(info.stories) - 1))]
    active_beam_ids = {b.beam_id for b in story.beams if b.active}
    changed_cnt = 0
    for w in story.walls:
        bid = w.beam_id or f"B{w.direction.upper()}-{w.axis_label}-{w.span_index}"
        if bid not in active_beam_ids:
            continue
        is_perim = (
            (w.direction == "X" and w.axis_label in (info.grid.y_labels[0], info.grid.y_labels[-1]))
            or (w.direction == "Y" and w.axis_label in (info.grid.x_labels[0], info.grid.x_labels[-1]))
        )
        if action == "perim_aac_200" and is_perim:
            w.thickness_mm = 200
            w.brick_type = "tuong_gach_nhe_aac"
            changed_cnt += 1
        elif action == "perim_brick_200" and is_perim:
            w.thickness_mm = 200
            w.brick_type = "tuong_gach_ong_xay_vua"
            changed_cnt += 1
        elif action == "inner_100" and not is_perim:
            w.thickness_mm = 100
            w.brick_type = "tuong_gach_ong_xay_vua"
            changed_cnt += 1
        elif action == "roof_parapet_11":
            if is_perim:
                w.thickness_mm = 200
                w.custom_height_m = 1.1
                w.opening_ratio = 0.0
            else:
                w.thickness_mm = 0
            changed_cnt += 1
    return changed_cnt


def render_wall_quick_batch_bar(
    info: ProjectInfo,
    story_index: int,
    ver: int,
    on_change: Callable[[], None],
) -> None:
    """Thanh gán nhanh tường xây theo nhóm cho tầng hiện hành."""
    wrev = int(st.session_state.get("p2_wall_rev", 0))
    st.caption("⚡ **Gán nhanh hàng loạt theo nhóm tường cho tầng đang chọn:**")
    c1, c2, c3, c4 = st.columns(4, gap="small")
    for col, (lbl, act) in zip(
        (c1, c2, c3, c4),
        (
            ("🧱 Biên → Gạch ống 200", "perim_brick_200"),
            ("🪶 Biên → Gạch AAC 200", "perim_aac_200"),
            ("🏠 Ngăn trong → 100mm", "inner_100"),
            ("🧱 Lan can mái H=1.1m", "roof_parapet_11"),
        ),
    ):
        with col:
            if st.button(lbl, width="stretch", key=f"p2_wbatch_{act}_{ver}_{story_index}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.'):
                apply_wall_batch_preset(info, story_index, act)
                on_change()
                st.session_state["p2_wall_rev"] = wrev + 1
                st.rerun()


def overlay_partition_walls_on_plan(fig: go.Figure, info: ProjectInfo, story_index: int, dark_bg: bool = True) -> None:
    """Đánh dấu trực tiếp các ô sàn có Tường ngăn trên sàn (SlabPartitionWall) lên mặt bằng tường 2D."""
    story = info.stories[max(0, min(int(story_index), len(info.stories) - 1))]
    pws = getattr(story, "slab_partition_walls", None) or []
    if not pws:
        return
    xs = _cum_coords(list(info.grid.x_spans_m))
    ys = _cum_coords(list(info.grid.y_spans_m))
    by_bay: Dict[str, List[Any]] = {}
    for pw in pws:
        by_bay.setdefault(str(pw.bay_key), []).append(pw)
    for bk, items in by_bay.items():
        if "-" not in bk:
            continue
        try:
            ix, iy = (int(v) for v in bk.split("-", 1))
        except ValueError:
            continue
        if not (0 <= ix < len(info.grid.x_spans_m) and 0 <= iy < len(info.grid.y_spans_m)):
            continue
        x0, x1 = xs[ix], xs[ix + 1]
        y0, y1 = ys[iy], ys[iy + 1]
        area = max((x1 - x0) * (y1 - y0), 1e-6)
        eq = calc_slab_partition_wall_equiv_load(items, area)
        fig.add_annotation(
            x=0.5 * (x0 + x1),
            y=0.5 * (y0 + y1),
            text=f"<b>🧱 {len(items)} tường sàn</b><br>+{eq['equiv_gd_kN_m2']:.2f} kN/m²",
            showarrow=False,
            font=dict(size=9.5, color="#FDE047" if dark_bg else "#9A3412"),
            bgcolor="rgba(120,53,15,0.72)" if dark_bg else "rgba(254,243,199,0.92)",
            bordercolor="#F59E0B",
            borderwidth=1,
            borderpad=3,
        )


def calc_wind_xy_overturning_summary(info: ProjectInfo) -> Dict[str, Any]:
    """Tính đồng thời tổng lực cắt đáy (Vd, Vk) và mô-men lật đáy (M_lat) của gió theo cả 2 phương X & Y."""
    out: Dict[str, Any] = {}
    for d in ("Y", "X"):
        rows = calc_wind_loads_by_story(
            info, direction=d, gust_factor_Gf=info.wind_gf, parapet_height_m=info.parapet_height_m
        )
        bm_r = calc_semi_basement_wind_load(
            info, direction=d, gust_factor_Gf=info.wind_gf, parapet_height_m=info.parapet_height_m
        )
        all_r = ([bm_r] if bm_r is not None else []) + list(rows)
        vd = round(sum(float(r.force_d_kN) for r in all_r), 2)
        vk = round(sum(float(r.force_k_kN) for r in all_r), 2)
        mlat_d = round(sum(float(r.force_d_kN) * float(r.elevation_m) for r in all_r), 1)
        out[d] = {"Vd_kN": vd, "Vk_kN": vk, "M_lat_kNm": mlat_d, "rows": all_r}
    return out


def render_wind_xy_comparison_and_overturning(info: ProjectInfo) -> Dict[str, Any]:
    """Hiển thị KPI đối chiếu song song 2 phương Gió X–Y và mô-men lật đáy M_lật ngay trên Tab Gió."""
    wxy = calc_wind_xy_overturning_summary(info)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("💨 Cắt đáy Gió Y (Mặt tiền)", f"{wxy['Y']['Vd_kN']:.1f} kN", f"tc: {wxy['Y']['Vk_kN']:.1f} kN")
    c2.metric("🔄 Mô-men lật Gió Y", f"{wxy['Y']['M_lat_kNm']:,.1f} kNm", "Quanh trục X tại đáy")
    c3.metric("💨 Cắt đáy Gió X (Mặt hông)", f"{wxy['X']['Vd_kN']:.1f} kN", f"tc: {wxy['X']['Vk_kN']:.1f} kN")
    c4.metric("🔄 Mô-men lật Gió X", f"{wxy['X']['M_lat_kNm']:,.1f} kNm", "Quanh trục Y tại đáy")
    return wxy


def render_wind_vs_seismic_panel(info: ProjectInfo, eq_x: Any, eq_y: Any) -> None:
    """So sánh trực diện Lực cắt đáy Gió (TCVN 2737:2023) vs. Động đất (TCVN 9386:2012) theo cả 2 phương X & Y."""
    wxy = calc_wind_xy_overturning_summary(info)
    vx_w, vy_w = float(wxy["X"]["Vd_kN"]), float(wxy["Y"]["Vd_kN"])
    fb_x, fb_y = float(eq_x.base_shear_Fb_kN), float(eq_y.base_shear_Fb_kN)
    gov_x = "🌊 Động đất khống chế" if fb_x >= vx_w else "💨 Gió khống chế"
    gov_y = "🌊 Động đất khống chế" if fb_y >= vy_w else "💨 Gió khống chế"
    df_cmp = pd.DataFrame(
        [
            {
                "🤖 Phương tác dụng": "Phương X (Mặt hông — trục dọc)",
                "🤖 Gió V_d (kN)": round(vx_w, 1),
                "🤖 Động đất F_b (kN)": round(fb_x, 1),
                "🤖 Tỷ số F_b / V_gió": f"{(fb_x / max(vx_w, 0.1)):.2f}×" if vx_w > 0.1 else "∞ (Gió hông bị che)",
                "🤖 Tải ngang khống chế": gov_x,
            },
            {
                "🤖 Phương tác dụng": "Phương Y (Mặt tiền — trục ngang)",
                "🤖 Gió V_d (kN)": round(vy_w, 1),
                "🤖 Động đất F_b (kN)": round(fb_y, 1),
                "🤖 Tỷ số F_b / V_gió": f"{(fb_y / max(vy_w, 0.1)):.2f}×" if vy_w > 0.1 else "∞",
                "🤖 Tải ngang khống chế": gov_y,
            },
        ]
    )
    st.markdown("**⚖️ Đối chiếu trực diện Tải trọng ngang: Gió (TCVN 2737:2023) vs. Động đất (TCVN 9386:2012)**")
    st.dataframe(df_cmp, width="stretch", hide_index=True)


def calc_basement_earth_water_summary(info: ProjectInfo, total_dead_std_kN: float) -> Optional[Dict[str, Any]]:
    """Tính tóm tắt áp lực đất (Ke = max(Ka, 0.85·K0)), áp lực nước ngầm & chống đẩy nổi đồng bộ 100% với core/design/basement_design.py."""
    bm = getattr(info, "basement", None)
    if bm is None or not bool(getattr(bm, "enabled", False)):
        return None
    mode = str(getattr(bm, "mode", "ban_ham") or "ban_ham")
    clear_h = max(1.8, float(getattr(bm, "clear_height_m", 2.4) or 2.4))
    raw_bur = max(0.8, float(getattr(bm, "buried_depth_m", 1.6) or 1.6))
    h_buried = max(raw_bur, clear_h) if mode == "ham_chim" else min(raw_bur, clear_h)
    tb_m = max(0.20, float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0)
    phi_deg = max(10.0, min(42.0, float(getattr(bm, "soil_phi_deg", 24.0) or 24.0)))
    q_sur = max(0.0, float(getattr(bm, "surcharge_q_kPa", 10.0) or 10.0))
    gamma_soil = max(15.0, float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5))
    gamma_w = 9.81
    gamma_sub = max(8.0, gamma_soil - gamma_w)

    ka = math.tan(math.radians(45.0 - 0.5 * phi_deg)) ** 2
    k0 = round(max(ka, 1.0 - math.sin(math.radians(phi_deg))), 3)
    ke = round(max(ka, 0.85 * k0), 3)

    wt_cfg = float(getattr(bm, "water_table_depth_m", -1.0))
    wt_m = wt_cfg if wt_cfg >= 0.0 else float(getattr(info.soil, "groundwater_depth_m", 3.0) or 3.0)
    h_dry = min(h_buried, max(0.0, wt_m))
    hw_wall = max(0.0, h_buried - max(0.0, wt_m))
    hw_uplift = max(0.0, (h_buried + tb_m) - max(0.0, wt_m))

    e0_bot_kPa = round(ke * (gamma_soil * h_dry + gamma_sub * hw_wall + q_sur), 2)
    pw_bot_kPa = round(gamma_w * hw_wall, 2)
    pw_uplift_kPa = round(gamma_w * hw_uplift, 2)

    area_bm = max(1.0, float(info.grid.total_width_m) * float(info.grid.total_length_m))
    uplift_kN = round(pw_uplift_kPa * area_bm, 1)
    # Tỷ số tự trọng tiêu chuẩn / lực đẩy nổi đáy bản (TCVN 5574 & 9362: K >= 1.15)
    fs_uplift = round(float(total_dead_std_kN) / max(uplift_kN, 1e-3), 2) if uplift_kN > 0.1 else 99.0
    return {
        "mode_label": "Bán hầm nổi" if mode == "ban_ham" else "Tầng hầm chìm",
        "h_buried_m": round(h_buried, 2),
        "K0": k0,
        "Ke": ke,
        "e0_bot_kPa": e0_bot_kPa,
        "hw_m": round(hw_uplift, 2),
        "pw_bot_kPa": pw_bot_kPa,
        "pw_uplift_kPa": pw_uplift_kPa,
        "uplift_kN": uplift_kN,
        "total_dead_std_kN": round(float(total_dead_std_kN), 1),
        "fs_uplift": fs_uplift,
        "ok": fs_uplift >= 1.15 - 1e-4,
        "uplift_ok": fs_uplift >= 1.15 - 1e-4,
    }


def render_step2_combos_and_basement_summary(info: ProjectInfo, report: Any) -> None:
    """Hiển thị xem trước Ma trận Tổ hợp Tải trọng đẩy sang Bước 3 và tóm tắt Áp lực đất/nước Tầng hầm."""
    bm_sum = calc_basement_earth_water_summary(info, total_dead_std_kN=float(getattr(report, "total_source_std_kN", 0.0) or 0.0))
    if bm_sum is not None:
        with st.expander(f"🏗️ Tóm tắt Tải ngang Đất – Nước & Chống đẩy nổi ({bm_sum['mode_label']})", expanded=True):
            b1, b2, b3, b4 = st.columns(4)
            b1.metric("Áp lực đất tĩnh đáy hầm e₀", f"{bm_sum['e0_bot_kPa']:.1f} kPa", f"K₀={bm_sum['K0']:.3f}, H_chôn={bm_sum['h_buried_m']:.2f}m")
            b2.metric("Áp lực nước ngầm p_w", f"{bm_sum['pw_bot_kPa']:.1f} kPa", f"Cột nước h_w={bm_sum['hw_m']:.2f}m")
            b3.metric("Tổng lực đẩy nổi F_uplift", f"{bm_sum['uplift_kN']:,.1f} kN", f"Tổng G_tc={bm_sum['total_dead_std_kN']:,.1f} kN")
            b4.metric(
                "Hệ số chống đẩy nổi K",
                "Không ngập" if bm_sum["uplift_kN"] <= 0.1 else f"{bm_sum['fs_uplift']:.2f}",
                "✅ Đạt (≥ 1.15)" if bm_sum.get("ok", bm_sum.get("uplift_ok", True)) else "⚠️ Cần cọc neo / van giảm áp",
            )

    gn = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))
    eq_cfg = getattr(info, "seismic", None)
    inc_eq = bool(eq_cfg is not None and getattr(eq_cfg, "enabled", False))
    psi2 = float(getattr(eq_cfg, "psi_2", 0.30) or 0.30) if eq_cfg is not None else 0.30
    combos = get_standard_combinations(
        gamma_n=gn,
        include_live_patterns=True,
        include_wind=True,
        include_seismic=inc_eq,
        psi_2=psi2,
    )
    with st.expander(f"📋 Xem trước Ma trận Tổ hợp Tải trọng đẩy sang Bước 3 ({len(combos)} tổ hợp — Điều 7 TCVN 2737:2023)", expanded=False):
        rows_cb = []
        for cb in combos:
            fac_txt = " + ".join(f"{v:.2f}·{k}" for k, v in cb.factors.items() if abs(float(v)) > 1e-6)
            rows_cb.append(
                {
                    "🤖 Mã tổ hợp": cb.code,
                    "🤖 Trạng thái": cb.limit_state,
                    "🤖 Công thức hệ số (đã gồm γ_n)": fac_txt,
                    "🤖 Ý nghĩa kỹ thuật": cb.description,
                }
            )
        st.dataframe(pd.DataFrame(rows_cb), width="stretch", hide_index=True)
