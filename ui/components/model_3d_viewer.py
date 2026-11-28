"""Trình xem Mô hình Kết cấu 3D (BIM-lite Plotly Mesh3d) xoay 360° toàn bộ Cổ móng, Cột, Dầm, Đà kiềng, Sàn, Ban công, Cầu thang, Móng & Cos cao độ tầng."""

from typing import List, Optional, Tuple

import plotly.graph_objects as go
import streamlit as st

from models.project_model import ProjectInfo, get_story_scope_note, make_column_axis_id


def _append_box(
    vx: List[float],
    vy: List[float],
    vz: List[float],
    ii: List[int],
    jj: List[int],
    kk: List[int],
    ex: List[Optional[float]],
    ey: List[Optional[float]],
    ez: List[Optional[float]],
    x0: float,
    y0: float,
    z0: float,
    x1: float,
    y1: float,
    z1: float,
) -> None:
    """Thêm 1 khối hộp chữ nhật (8 đỉnh, 12 tam giác + 12 cạnh khung dây) vào bộ đệm gộp."""
    if x1 <= x0 + 1e-4 or y1 <= y0 + 1e-4 or z1 <= z0 + 1e-4:
        return
    base = len(vx)
    vx.extend([x0, x1, x1, x0, x0, x1, x1, x0])
    vy.extend([y0, y0, y1, y1, y0, y0, y1, y1])
    vz.extend([z0, z0, z0, z0, z1, z1, z1, z1])

    tris = [
        (0, 1, 2), (0, 2, 3),  # đáy
        (4, 6, 5), (4, 7, 6),  # đỉnh
        (0, 4, 5), (0, 5, 1),  # trước
        (2, 6, 7), (2, 7, 3),  # sau
        (0, 3, 7), (0, 7, 4),  # trái
        (1, 5, 6), (1, 6, 2),  # phải
    ]
    for a, b, c in tris:
        ii.append(base + a)
        jj.append(base + b)
        kk.append(base + c)

    edges = [
        (0, 1), (1, 2), (2, 3), (3, 0),
        (4, 5), (5, 6), (6, 7), (7, 4),
        (0, 4), (1, 5), (2, 6), (3, 7),
    ]
    xs_l = [x0, x1, x1, x0, x0, x1, x1, x0]
    ys_l = [y0, y0, y1, y1, y0, y0, y1, y1]
    zs_l = [z0, z0, z0, z0, z1, z1, z1, z1]
    for u, v in edges:
        ex.extend([xs_l[u], xs_l[v], None])
        ey.extend([ys_l[u], ys_l[v], None])
        ez.extend([zs_l[u], zs_l[v], None])


def _make_mesh_trace(
    vx: List[float],
    vy: List[float],
    vz: List[float],
    ii: List[int],
    jj: List[int],
    kk: List[int],
    color: str,
    opacity: float,
    name: str,
) -> Optional[go.Mesh3d]:
    if not ii:
        return None
    return go.Mesh3d(
        x=vx,
        y=vy,
        z=vz,
        i=ii,
        j=jj,
        k=kk,
        color=color,
        opacity=opacity,
        flatshading=True,
        lighting=dict(ambient=0.58, diffuse=0.75, specular=0.2, roughness=0.65),
        name=name,
        hoverinfo="name",
    )


def plot_building_3d_model(
    info: ProjectInfo,
    show_slabs: bool = True,
    show_beams: bool = True,
    show_columns: bool = True,
    show_foundations: bool = True,
    show_stairs: bool = True,
    show_level_markers: bool = True,
    dark_bg: bool = True,
    height: int = 580,
) -> go.Figure:
    """Dựng mô hình kết cấu 3D toàn công trình (BIM-lite) đồng bộ 100% Cổ móng, số tầng & Cos cao độ."""
    info.ensure_story_layouts()
    xs = info.grid.x_coords_m
    ys = info.grid.y_coords_m
    max_x, max_y = xs[-1], ys[-1]

    # Chiều cao Cổ móng & Cao độ sàn từng tầng đồng bộ 100% với Bảng Bước 1 và FEM Bước 3
    neck_h_m = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 3))
    z_levels: List[float] = [0.0]
    for st_cfg in info.stories:
        z_levels.append(round(z_levels[-1] + float(st_cfg.height_m), 3))

    ftype = info.soil.foundation_type
    f_h = 0.70 if ftype == "Móng cọc ép" else 0.50
    z_top_f = -neck_h_m
    z_bot_f = round(z_top_f - f_h, 3)

    def _new_buf():
        return [], [], [], [], [], []

    c_buf = _new_buf()
    nk_buf = _new_buf()
    b_buf = _new_buf()
    s_buf = _new_buf()
    bc_buf = _new_buf()
    st_buf = _new_buf()
    f_buf = _new_buf()
    p_buf = _new_buf()
    ex: List[Optional[float]] = []
    ey: List[Optional[float]] = []
    ez: List[Optional[float]] = []

    t1_s = info.stories[0] if info.stories else None

    # 1. CỘT THÂN (đúng tiết diện từng tầng Tầng 1..N & từng trục)
    if show_columns:
        for s_idx, st_cfg in enumerate(info.stories):
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            for x, xl in zip(xs, info.grid.x_labels):
                for y, yl in zip(ys, info.grid.y_labels):
                    ax = make_column_axis_id(xl, yl)
                    cb, ch = info.get_column_section_mm(st_cfg, ax)
                    hx = max(0.10, (ch / 1000.0) / 2.0)
                    hy = max(0.10, (cb / 1000.0) / 2.0)
                    _append_box(*c_buf, ex, ey, ez, x - hx, y - hy, z0, x + hx, y + hy, z1)

    # 1b. CỔ MÓNG / CỔ CỘT (đồng bộ đúng foundation_neck_height_m từ -H_cổ lên cốt ±0.00)
    if neck_h_m > 1e-4 and (show_columns or show_foundations):
        for x, xl in zip(xs, info.grid.x_labels):
            for y, yl in zip(ys, info.grid.y_labels):
                ax = make_column_axis_id(xl, yl)
                cb, ch = info.get_column_section_mm(t1_s, ax) if t1_s else (220, 300)
                hx = max(0.11, (ch / 1000.0) / 2.0)
                hy = max(0.11, (cb / 1000.0) / 2.0)
                _append_box(*nk_buf, ex, ey, ez, x - hx, y - hy, z_top_f, x + hx, y + hy, 0.0)

    # 2. HỆ DẦM THÂN (DC, DD, DP tại đỉnh từng tầng) & ĐÀ KIỀNG (tại cốt ±0.00)
    if show_beams:
        for s_idx, st_cfg in enumerate(info.stories):
            z_top = z_levels[s_idx + 1]
            for bm in st_cfg.beams:
                if not bm.active:
                    continue
                bw = max(0.12, bm.b_mm / 1000.0)
                bh = max(0.20, bm.h_mm / 1000.0)
                x0, x1 = min(bm.x1_m, bm.x2_m), max(bm.x1_m, bm.x2_m)
                y0, y1 = min(bm.y1_m, bm.y2_m), max(bm.y1_m, bm.y2_m)
                if abs(x1 - x0) >= abs(y1 - y0):
                    _append_box(*b_buf, ex, ey, ez, x0, y0 - bw / 2.0, z_top - bh, x1, y0 + bw / 2.0, z_top)
                else:
                    _append_box(*b_buf, ex, ey, ez, x0 - bw / 2.0, y0, z_top - bh, x0 + bw / 2.0, y1, z_top)

        # Hệ Đà kiềng bám đúng đỉnh tại cốt ±0.00 nối toàn bộ lưới trục
        dk_h = min(0.40, neck_h_m) if neck_h_m >= 0.25 else 0.40
        for y in ys:
            _append_box(*b_buf, ex, ey, ez, 0.0, y - 0.10, -dk_h, max_x, y + 0.10, 0.0)
        for x in xs:
            _append_box(*b_buf, ex, ey, ez, x - 0.10, 0.0, -dk_h, x + 0.10, max_y, 0.0)

    # 3. BẢN SÀN & BAN CÔNG (chừa trống ô Trống và ô Cầu thang toàn phần)
    if show_slabs:
        for s_idx, st_cfg in enumerate(info.stories):
            z_top = z_levels[s_idx + 1]
            for ix in range(len(info.grid.x_spans_m)):
                for iy in range(len(info.grid.y_spans_m)):
                    mode = info.get_bay_mode(st_cfg, ix, iy)
                    if mode in ("Trống", "Cầu thang"):
                        continue
                    hs = max(0.08, info.get_bay_thickness_mm(st_cfg, ix, iy) / 1000.0)
                    bx0, bx1 = xs[ix], xs[ix + 1]
                    by0, by1 = ys[iy], ys[iy + 1]
                    sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                    if sw_rect is not None:
                        sx0, sy0, sx1, sy1 = sw_rect
                        if (sx1 - sx0) * (sy1 - sy0) >= 0.90 * (bx1 - bx0) * (by1 - by0):
                            continue
                        if bx1 - sx1 > 0.25:
                            _append_box(*s_buf, ex, ey, ez, sx1, by0, z_top - hs, bx1, by1, z_top)
                        if sx0 - bx0 > 0.25:
                            _append_box(*s_buf, ex, ey, ez, bx0, by0, z_top - hs, sx0, by1, z_top)
                        if by1 - sy1 > 0.25:
                            _append_box(*s_buf, ex, ey, ez, sx0, sy1, z_top - hs, sx1, by1, z_top)
                        if sy0 - by0 > 0.25:
                            _append_box(*s_buf, ex, ey, ez, sx0, by0, z_top - hs, sx1, sy0, z_top)
                    else:
                        _append_box(*s_buf, ex, ey, ez, bx0, by0, z_top - hs, bx1, by1, z_top)

            fc = max(0.0, float(st_cfg.front_cantilever_m))
            if fc > 0.05:
                h_fc = max(0.08, float(st_cfg.front_cantilever_h_mm) / 1000.0)
                _append_box(*bc_buf, ex, ey, ez, 0.0, -fc, z_top - h_fc, max_x, 0.0, z_top)
            rc = max(0.0, float(st_cfg.rear_cantilever_m))
            if rc > 0.05:
                h_rc = max(0.08, float(st_cfg.rear_cantilever_h_mm) / 1000.0)
                _append_box(*bc_buf, ex, ey, ez, 0.0, max_y, z_top - h_rc, max_x, max_y + rc, z_top)

    # 4. BẢN CẦU THANG BỘ 2 VẾ (mô phỏng bậc/chiếu nghỉ theo tầng có cầu thang)
    if show_stairs and info.stairwell.enabled:
        sw = info.stairwell
        for s_idx in range(len(info.stories)):
            sw_rect = info.get_stairwell_rect_in_bay(s_idx, sw.bay_ix, sw.bay_iy)
            if sw_rect is None:
                continue
            sx0, sy0, sx1, sy1 = sw_rect
            z0, z1 = z_levels[s_idx], z_levels[s_idx + 1]
            z_mid = 0.5 * (z0 + z1)
            lx_s, ly_s = sx1 - sx0, sy1 - sy0
            if lx_s <= 0.4 or ly_s <= 0.4:
                continue
            n_st = 6
            if str(sw.span_direction).upper() == "Y":
                land_l = min(0.32 * ly_s, 1.1)
                _append_box(*st_buf, ex, ey, ez, sx0, sy1 - land_l, z_mid - 0.14, sx1, sy1, z_mid)
                xm = 0.5 * (sx0 + sx1)
                run_y = max(0.5, ly_s - land_l)
                for i in range(n_st):
                    ya = sy0 + i * (run_y / n_st)
                    yb = sy0 + (i + 1) * (run_y / n_st)
                    za = z0 + (i + 0.5) * ((z_mid - z0) / n_st)
                    zb = z_mid + (i + 0.5) * ((z1 - z_mid) / n_st)
                    _append_box(*st_buf, ex, ey, ez, sx0, ya, za - 0.14, xm - 0.03, yb, za)
                    _append_box(*st_buf, ex, ey, ez, xm + 0.03, sy1 - land_l - (i + 1) * (run_y / n_st), zb - 0.14, sx1, sy1 - land_l - i * (run_y / n_st), zb)
            else:
                land_l = min(0.32 * lx_s, 1.1)
                _append_box(*st_buf, ex, ey, ez, sx1 - land_l, sy0, z_mid - 0.14, sx1, sy1, z_mid)
                ym = 0.5 * (sy0 + sy1)
                run_x = max(0.5, lx_s - land_l)
                for i in range(n_st):
                    xa = sx0 + i * (run_x / n_st)
                    xb = sx0 + (i + 1) * (run_x / n_st)
                    za = z0 + (i + 0.5) * ((z_mid - z0) / n_st)
                    zb = z_mid + (i + 0.5) * ((z1 - z_mid) / n_st)
                    _append_box(*st_buf, ex, ey, ez, xa, sy0, za - 0.14, xb, ym - 0.03, za)
                    _append_box(*st_buf, ex, ey, ez, sx1 - land_l - (i + 1) * (run_x / n_st), ym + 0.03, zb - 0.14, sx1 - land_l - i * (run_x / n_st), sy1, zb)

    # 5. HỆ MÓNG & CỌC ÉP (nằm ngay dưới chân Cổ móng tại cao độ z_top_f = -H_cổ)
    if show_foundations:
        if ftype == "Móng băng":
            for x in xs:
                _append_box(*f_buf, ex, ey, ez, x - 0.65, -0.5, z_bot_f, x + 0.65, max_y + 0.5, z_top_f)
        else:
            fl = 1.45 if ftype == "Móng cọc ép" else 1.55
            fb = 1.15 if ftype == "Móng cọc ép" else 1.55
            for x in xs:
                for y in ys:
                    _append_box(*f_buf, ex, ey, ez, x - fl / 2.0, y - fb / 2.0, z_bot_f, x + fl / 2.0, y + fb / 2.0, z_top_f)
                    if ftype == "Móng cọc ép":
                        dp = max(0.20, (info.soil.pile_section_mm or 250) / 1000.0)
                        p_vis_len = min(3.2, max(2.0, float(getattr(info.soil, "pile_length_m", 12.0)) * 0.22))
                        for dx_p in (-0.38, 0.38):
                            _append_box(*p_buf, ex, ey, ez, x + dx_p - dp / 2.0, y - dp / 2.0, z_bot_f - p_vis_len, x + dx_p + dp / 2.0, y + dp / 2.0, z_bot_f)

    fig = go.Figure()
    traces = [
        _make_mesh_trace(*c_buf, "#22D3EE" if dark_bg else "#0284C7", 0.95, "Cột BTCT (Phần thân)"),
        _make_mesh_trace(*nk_buf, "#FB7185" if dark_bg else "#E11D48", 0.96, f"Cổ móng / Cổ cột (H={neck_h_m:.2f}m)"),
        _make_mesh_trace(*b_buf, "#FACC15" if dark_bg else "#D97706", 0.90, "Hệ Dầm & Đà kiềng"),
        _make_mesh_trace(*s_buf, "#3B82F6" if dark_bg else "#93C5FD", 0.42, "Bản sàn BTCT"),
        _make_mesh_trace(*bc_buf, "#F59E0B", 0.55, "Ban công công-xôn"),
        _make_mesh_trace(*st_buf, "#C084FC" if dark_bg else "#9333EA", 0.85, "Cầu thang bộ"),
        _make_mesh_trace(*f_buf, "#10B981" if dark_bg else "#059669", 0.88, f"Hệ Móng ({ftype})"),
        _make_mesh_trace(*p_buf, "#94A3B8" if dark_bg else "#475569", 0.90, "Thân cọc ép BTCT"),
    ]
    for tr in traces:
        if tr is not None:
            fig.add_trace(tr)

    # Khung dây mảnh tạo sắc nét biên cạnh khối
    if ex:
        fig.add_trace(
            go.Scatter3d(
                x=ex,
                y=ey,
                z=ez,
                mode="lines",
                line=dict(color="rgba(226, 232, 240, 0.32)" if dark_bg else "rgba(15, 23, 42, 0.35)", width=1.2),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    bg_c = "#0B1120" if dark_bg else "#FFFFFF"
    txt_c = "#F8FAFC" if dark_bg else "#0F172A"
    grid_c = "#1E293B" if dark_bg else "#CBD5E1"
    lvl_line_c = "#38BDF8" if dark_bg else "#0369A1"
    lvl_txt_c = "#FDE047" if dark_bg else "#0F172A"

    # 6. COS TÊN TẦNG, CAO ĐỘ TỪNG TẦNG & NHÃN LƯỚI TRỤC TRỰC TIẾP TRÊN MÔ HÌNH 3D
    first_st_name = info.stories[0].name if info.stories else "Tầng 1"
    levels_info: List[Tuple[float, str, str]] = []  # (z_m, label_3d, hover_detail)
    if neck_h_m > 1e-4:
        levels_info.append(
            (
                -neck_h_m,
                f"Cổ móng (-{neck_h_m:.2f}m)",
                f"Chân Cổ móng / Mặt móng | Cao độ: -{neck_h_m:.2f} m | H_cổ = {neck_h_m:.2f} m (Móng → {first_st_name})",
            )
        )
    levels_info.append(
        (
            0.0,
            f"Cốt ±0.00 ({first_st_name} / ĐK)",
            f"Cốt nền ±0.00 m | Đỉnh Cổ móng & Đà kiềng | Sàn nền {first_st_name}",
        )
    )
    for s_idx, st_cfg in enumerate(info.stories):
        zv = z_levels[s_idx + 1]
        scope_txt = get_story_scope_note(info.stories, s_idx)
        if s_idx == len(info.stories) - 1:
            lbl_3d = f"Mái / Đỉnh {st_cfg.name} (+{zv:.2f}m)"
        else:
            nxt_name = info.stories[s_idx + 1].name
            lbl_3d = f"Sàn {nxt_name} / Đỉnh {st_cfg.name} (+{zv:.2f}m)"
        hov_3d = f"{st_cfg.name} ({scope_txt}) | Chiều cao H = {st_cfg.height_m:.2f} m | Cao độ đỉnh: +{zv:.2f} m"
        levels_info.append((zv, lbl_3d, hov_3d))

    if show_level_markers and levels_info:
        front_ext = max([0.0] + [float(s.front_cantilever_m) for s in info.stories])
        px_lbl = -max(1.05, 0.24 * max_x)
        py_lbl = -max(0.85, front_ext + 0.65)
        z_min_pole = min(z for z, _, _ in levels_info)
        z_max_pole = max(z for z, _, _ in levels_info)

        # Trục đứng đo cao độ & các đường gióng ngang về góc cột (0, 0, z)
        lx: List[Optional[float]] = [px_lbl, px_lbl, None]
        ly: List[Optional[float]] = [py_lbl, py_lbl, None]
        lz: List[Optional[float]] = [z_min_pole, z_max_pole, None]
        for zv, _, _ in levels_info:
            lx.extend([px_lbl, 0.0, 0.0, None])
            ly.extend([py_lbl, py_lbl, 0.0, None])
            lz.extend([zv, zv, zv, None])

        fig.add_trace(
            go.Scatter3d(
                x=lx,
                y=ly,
                z=lz,
                mode="lines",
                line=dict(color=lvl_line_c, width=2.2, dash="dash"),
                showlegend=False,
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter3d(
                x=[px_lbl] * len(levels_info),
                y=[py_lbl] * len(levels_info),
                z=[z for z, _, _ in levels_info],
                mode="markers+text",
                marker=dict(size=5.5, color=lvl_line_c, symbol="diamond"),
                text=[lbl for _, lbl, _ in levels_info],
                textposition="middle left",
                textfont=dict(size=11, color=lvl_txt_c),
                customdata=[hov for _, _, hov in levels_info],
                hovertemplate="%{customdata}<extra></extra>",
                name="Cos cao độ & Tên tầng",
            )
        )

        # Nhãn trục lưới X (1, 2...) & Y (A, B...) tại cốt ±0.00 giúp đối chiếu nhanh mặt bằng
        ax_x_pts = list(xs) + [max_x + 0.55] * len(ys)
        ax_y_pts = [-max(0.45, front_ext + 0.30)] * len(xs) + list(ys)
        ax_z_pts = [0.0] * (len(xs) + len(ys))
        ax_txts = [f"Trục {xl}" for xl in info.grid.x_labels] + [f"Trục {yl}" for yl in info.grid.y_labels]
        fig.add_trace(
            go.Scatter3d(
                x=ax_x_pts,
                y=ax_y_pts,
                z=ax_z_pts,
                mode="text",
                text=ax_txts,
                textfont=dict(size=10, color="#94A3B8" if dark_bg else "#475569"),
                showlegend=False,
                hoverinfo="skip",
            )
        )

    tick_zs = [round(z, 2) for z, _, _ in levels_info]
    tick_txts = ["±0.00" if abs(z) < 1e-4 else f"{z:+.2f}" for z in tick_zs]
    neck_ttl = f" | Cổ móng={neck_h_m:.2f}m" if neck_h_m > 1e-4 else ""

    fig.update_layout(
        title=dict(
            text=f"<b>Mô hình Kết cấu 3D (BIM-lite) — {info.project_name} ({info.num_stories} tầng, H={info.total_height_m:.2f}m{neck_ttl})</b>",
            font=dict(size=13.5, color=txt_c),
            x=0.02,
        ),
        paper_bgcolor=bg_c,
        height=height,
        margin=dict(l=0, r=0, t=44, b=8),
        legend=dict(orientation="h", yanchor="bottom", y=0.01, xanchor="center", x=0.5, font=dict(size=10.2, color=txt_c)),
        scene=dict(
            bgcolor=bg_c,
            aspectmode="data",
            xaxis=dict(title="X (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            yaxis=dict(title="Y (m)", color=txt_c, gridcolor=grid_c, backgroundcolor=bg_c),
            zaxis=dict(
                title="Cao độ Z (m)",
                color=txt_c,
                gridcolor=grid_c,
                backgroundcolor=bg_c,
                tickmode="array",
                tickvals=tick_zs,
                ticktext=tick_txts,
            ),
            camera=dict(eye=dict(x=1.65, y=-1.75, z=1.05)),
        ),
    )
    return fig


def render_building_3d_expander(info: ProjectInfo, key_prefix: str = "p1") -> None:
    """Hộp thu gọn hiển thị Mô hình Kết cấu 3D tương tác (tắt tải mặc định để trang siêu mượt)."""
    with st.expander("🧊 Xem Mô hình Kết cấu 3D Toàn công trình (BIM-lite — xoay 360°)", expanded=False):
        if st.toggle("👁️ Dựng mô hình khối 3D (Cổ móng, Cột, Dầm, Sàn, Cầu thang & Móng)", value=False, key=f"tgl_3d_{key_prefix}"):
            c1, c2, c3, c4, c5, c6 = st.columns(6, gap="small")
            sh_col = c1.checkbox("Cột & Cổ móng", value=True, key=f"3d_col_{key_prefix}")
            sh_bm = c2.checkbox("Dầm & ĐK", value=True, key=f"3d_bm_{key_prefix}")
            sh_sl = c3.checkbox("Sàn & BC", value=True, key=f"3d_sl_{key_prefix}")
            sh_st = c4.checkbox("Cầu thang", value=True, key=f"3d_st_{key_prefix}")
            sh_fn = c5.checkbox("Móng", value=True, key=f"3d_fn_{key_prefix}")
            sh_lv = c6.checkbox("Cos cao độ", value=True, key=f"3d_lv_{key_prefix}")

            fig_3d = plot_building_3d_model(
                info,
                show_slabs=sh_sl,
                show_beams=sh_bm,
                show_columns=sh_col,
                show_foundations=sh_fn,
                show_stairs=sh_st,
                show_level_markers=sh_lv,
                dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
                height=580,
            )
            st.plotly_chart(fig_3d, use_container_width=True, key=f"chart_3d_{key_prefix}", config={"displaylogo": False})
