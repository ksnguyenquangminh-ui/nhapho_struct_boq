"""Các hàm nền giao diện, đường kích thước CAD, cầu thang & tường cho biểu đồ Plotly 2D."""

from typing import List, Tuple
import numpy as np
import plotly.graph_objects as go
from models.project_model import ProjectInfo


def apply_high_contrast_theme(
    fig: go.Figure,
    title: str,
    height: int = 460,
    dark_bg: bool = False,
    uirevision: str | None = None,
) -> go.Figure:
    """Áp dụng bảng màu tương phản cao đồng bộ cho cả nền Trắng (giấy kỹ thuật) và nền Đen (CAD)."""
    if dark_bg:
        paper_bg = "#0B1120"
        plot_bg = "#0F172A"
        fg_main = "#F8FAFC"
        fg_tick = "#CBD5E1"
        grid_c = "#1E293B"
        zero_c = "#334155"
        leg_bg = "rgba(15, 23, 42, 0.94)"
        leg_border = "#334155"
    else:
        paper_bg = "#FFFFFF"
        plot_bg = "#F8FAFC"
        fg_main = "#0F172A"
        fg_tick = "#1E293B"
        grid_c = "#E2E8F0"
        zero_c = "#CBD5E1"
        leg_bg = "rgba(255, 255, 255, 0.95)"
        leg_border = "#CBD5E1"

    layout_kwargs = dict(
        title=dict(text=f"<b>{title}</b>", font=dict(size=15, color=fg_main), x=0.02),
        paper_bgcolor=paper_bg,
        plot_bgcolor=plot_bg,
        font=dict(family="Arial, sans-serif", size=12, color=fg_main),
        height=height,
        margin=dict(l=24, r=24, t=52, b=36),
        dragmode="pan",
        transition=dict(duration=0),
        legend=dict(
            bgcolor=leg_bg,
            bordercolor=leg_border,
            borderwidth=1,
            font=dict(color=fg_main, size=11),
            orientation="h",
            yanchor="bottom",
            y=-0.16,
            xanchor="center",
            x=0.5,
        ),
    )
    if uirevision:
        layout_kwargs["uirevision"] = uirevision

    fig.update_layout(**layout_kwargs)
    fig.update_xaxes(
        gridcolor=grid_c,
        zerolinecolor=zero_c,
        tickfont=dict(color=fg_tick, size=11),
        title_font=dict(color=fg_main, size=12),
    )
    fig.update_yaxes(
        gridcolor=grid_c,
        zerolinecolor=zero_c,
        tickfont=dict(color=fg_tick, size=11),
        title_font=dict(color=fg_main, size=12),
    )
    return fig


def _add_sec_cad_dim_h(fig: go.Figure, x0: float, x1: float, y_dim: float, y_ref: float, label: str, tick: float = 9.0) -> None:
    """Vẽ đường kích thước ngang chuẩn CAD (2 đường gióng + gạch chéo 45°) trên mặt cắt mm."""
    ext = tick * 1.2 if y_dim >= y_ref else -tick * 1.2
    for sx0, sy0, sx1, sy1 in (
        (x0, y_ref, x0, y_dim + ext),
        (x1, y_ref, x1, y_dim + ext),
        (x0 - tick, y_dim, x1 + tick, y_dim),
        (x0 - tick * 0.7, y_dim - tick * 0.7, x0 + tick * 0.7, y_dim + tick * 0.7),
        (x1 - tick * 0.7, y_dim - tick * 0.7, x1 + tick * 0.7, y_dim + tick * 0.7),
    ):
        fig.add_shape(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color="#475569", width=1.1))
    fig.add_annotation(
        x=0.5 * (x0 + x1),
        y=y_dim + (16.0 if y_dim >= y_ref else -16.0),
        text=f"<b>{label}</b>",
        showarrow=False,
        font=dict(size=10.5, color="#0F172A"),
    )


def _add_sec_cad_dim_v(fig: go.Figure, y0: float, y1: float, x_dim: float, x_ref: float, label: str, tick: float = 9.0) -> None:
    """Vẽ đường kích thước đứng chuẩn CAD (2 đường gióng + gạch chéo 45°) trên mặt cắt mm."""
    ext = tick * 1.2 if x_dim >= x_ref else -tick * 1.2
    for sx0, sy0, sx1, sy1 in (
        (x_ref, y0, x_dim + ext, y0),
        (x_ref, y1, x_dim + ext, y1),
        (x_dim, y0 - tick, x_dim, y1 + tick),
        (x_dim - tick * 0.7, y0 - tick * 0.7, x_dim + tick * 0.7, y0 + tick * 0.7),
        (x_dim - tick * 0.7, y1 - tick * 0.7, x_dim + tick * 0.7, y1 + tick * 0.7),
    ):
        fig.add_shape(type="line", x0=sx0, y0=sy0, x1=sx1, y1=sy1, line=dict(color="#475569", width=1.1))
    fig.add_annotation(
        x=x_dim + (18.0 if x_dim >= x_ref else -18.0),
        y=0.5 * (y0 + y1),
        text=f"<b>{label}</b>",
        textangle=-90,
        showarrow=False,
        font=dict(size=10.5, color="#0F172A"),
    )


def _lines_to_svg_path(xs: List[float | None], ys: List[float | None]) -> str:
    """Chuyển danh sách đoạn thẳng (có dấu ngắt None) thành chuỗi SVG path trên tọa độ dữ liệu Plotly."""
    cmds: List[str] = []
    pen_down = False
    for x, y in zip(xs, ys):
        if x is None or y is None:
            pen_down = False
            continue
        if not pen_down:
            cmds.append(f"M {x:.4f} {y:.4f}")
            pen_down = True
        else:
            cmds.append(f"L {x:.4f} {y:.4f}")
    return " ".join(cmds)


def _calc_beam_label_outside(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    half_w: float,
    max_x: float,
    max_y: float,
    fc: float = 0.0,
    rc: float = 0.0,
    pixel_shift: int = 10,
) -> Tuple[float, float, int, int, int]:
    """
    Tính tọa độ (x, y), dịch chuyển pixel (xshift, yshift) và góc xoay (textangle)
    để nhãn tên dầm luôn nằm hoàn toàn PHÍA NGOÀI mép dầm, không bao giờ đè lên thân dầm.
    """
    mid_x = 0.5 * (x1 + x2)
    mid_y = 0.5 * (y1 + y2)
    dx = x2 - x1
    dy = y2 - y1
    is_vert = abs(dy) > abs(dx)

    if not is_vert:
        # Dầm ngang (phương X)
        if abs(mid_y - max_y) <= 0.08:
            place_above = rc <= 1e-6
        elif abs(mid_y) <= 0.08:
            place_above = fc > 1e-6
        else:
            place_above = True

        if place_above:
            return mid_x, mid_y + half_w, 0, int(pixel_shift), 0
        return mid_x, mid_y - half_w, 0, -int(pixel_shift), 0

    # Dầm dọc (phương Y)
    if abs(mid_x - max_x) <= 0.08:
        return mid_x + half_w, mid_y, int(pixel_shift), 0, -90
    if abs(mid_x) <= 0.08:
        return mid_x - half_w, mid_y, -int(pixel_shift), 0, -90
    return mid_x - half_w, mid_y, -int(pixel_shift), 0, -90


def _append_cad_dim_h(
    dx_list: List[float | None],
    dy_list: List[float | None],
    fig: go.Figure,
    x0: float,
    x1: float,
    y_dim: float,
    y_ref: float,
    tick: float,
    txt_color: str,
    font_size: float = 10.0,
) -> None:
    """Thêm 1 đoạn đường kích thước AutoCAD nằm ngang (đơn vị mm) với gạch chéo 45°."""
    if abs(x1 - x0) <= 1e-4:
        return
    ext_over = tick * 0.95 if y_dim >= y_ref else -tick * 0.95
    s = tick * 0.52
    dx_list.extend(
        [
            x0, x0, None,
            x1, x1, None,
            x0 - tick * 0.55, x1 + tick * 0.55, None,
            x0 - s, x0 + s, None,
            x1 - s, x1 + s, None,
        ]
    )
    dy_list.extend(
        [
            y_ref, y_dim + ext_over, None,
            y_ref, y_dim + ext_over, None,
            y_dim, y_dim, None,
            y_dim - s, y_dim + s, None,
            y_dim - s, y_dim + s, None,
        ]
    )
    lbl_y = y_dim + (tick * 1.15 if y_dim >= y_ref else -tick * 1.15)
    fig.add_annotation(
        x=0.5 * (x0 + x1),
        y=lbl_y,
        text=f"{int(round(abs(x1 - x0) * 1000))}",
        showarrow=False,
        font=dict(family="Consolas, Arial, sans-serif", size=font_size, color=txt_color),
    )


def _append_cad_dim_v(
    dx_list: List[float | None],
    dy_list: List[float | None],
    fig: go.Figure,
    y0: float,
    y1: float,
    x_dim: float,
    x_ref: float,
    tick: float,
    txt_color: str,
    font_size: float = 10.0,
) -> None:
    """Thêm 1 đoạn đường kích thước AutoCAD thẳng đứng (đơn vị mm) với gạch chéo 45°."""
    if abs(y1 - y0) <= 1e-4:
        return
    ext_over = tick * 0.95 if x_dim >= x_ref else -tick * 0.95
    s = tick * 0.52
    dx_list.extend(
        [
            x_ref, x_dim + ext_over, None,
            x_ref, x_dim + ext_over, None,
            x_dim, x_dim, None,
            x_dim - s, x_dim + s, None,
            x_dim - s, x_dim + s, None,
        ]
    )
    dy_list.extend(
        [
            y0, y0, None,
            y1, y1, None,
            y0 - tick * 0.55, y1 + tick * 0.55, None,
            y0 - s, y0 + s, None,
            y1 - s, y1 + s, None,
        ]
    )
    lbl_x = x_dim + (tick * 1.25 if x_dim >= x_ref else -tick * 1.25)
    fig.add_annotation(
        x=lbl_x,
        y=0.5 * (y0 + y1),
        text=f"{int(round(abs(y1 - y0) * 1000))}",
        textangle=-90,
        showarrow=False,
        font=dict(family="Consolas, Arial, sans-serif", size=font_size, color=txt_color),
    )


def _append_cad_axis_bubble(
    bx_list: List[float | None],
    by_list: List[float | None],
    fig: go.Figure,
    cx: float,
    cy: float,
    radius: float,
    label: str,
    txt_color: str,
) -> None:
    """Vẽ ký hiệu trục CAD hình tròn kèm gạch tâm dấu cộng (+) vào danh sách tọa độ gộp."""
    angles = np.linspace(0.0, 2.0 * np.pi, 25)
    bx_list.extend([cx + radius * float(np.cos(a)) for a in angles] + [None])
    by_list.extend([cy + radius * float(np.sin(a)) for a in angles] + [None])
    ext = radius * 1.38
    bx_list.extend([cx - ext, cx + ext, None, cx, cx, None])
    by_list.extend([cy, cy, None, cy - ext, cy + ext, None])
    fig.add_annotation(
        x=cx,
        y=cy,
        text=f"<b>{label}</b>",
        showarrow=False,
        font=dict(family="Times New Roman, Georgia, serif", size=10.5, color=txt_color),
    )


def _resolve_wall_coords(
    w,
    story,
    info: ProjectInfo,
    x_coords: List[float],
    y_coords: List[float],
    x_idx_map: dict,
    y_idx_map: dict,
):
    """Trả về ([x1, x2], [y1, y2]) cho đoạn tường trên dầm lưới (X/Y) hoặc trên dầm phụ (DP)."""
    w_dir = str(w.direction).upper()
    if w_dir == "DP" or (getattr(w, "beam_id", "") and not str(w.beam_id).startswith(("BX-", "BY-"))):
        for bm in story.beams:
            if not bm.active:
                continue
            if (w.beam_id and bm.beam_id == w.beam_id) or (bm.is_secondary and bm.label == w.axis_label):
                return [bm.x1_m, bm.x2_m], [bm.y1_m, bm.y2_m]
        return None
    if w_dir == "X":
        iy = y_idx_map.get(w.axis_label)
        if iy is None or w.span_index >= len(info.grid.x_spans_m):
            return None
        return [x_coords[w.span_index], x_coords[w.span_index + 1]], [y_coords[iy], y_coords[iy]]
    ix = x_idx_map.get(w.axis_label)
    if ix is None or w.span_index >= len(info.grid.y_spans_m):
        return None
    return [x_coords[ix], x_coords[ix]], [y_coords[w.span_index], y_coords[w.span_index + 1]]


_STAIR_TYPE_SHORT_TAGS = {
    "2_ve_chu_U": "2 VẾ (U)",
    "1_ve_thang": "1 VẾ (I)",
    "2_ve_chu_L": "2 VẾ (L)",
    "3_ve_chu_U": "3 VẾ (U)",
    "3_ve_chu_U_2cn_chia_bac": "3 VẾ (2CN BẬC)",
    "3_ve_chu_U_1cn_chia_bac": "3 VẾ (1CN BẬC)",
    "ban_gap_khuc": "ZICZAC",
}


def _stair_short_tag(stair_type_code: str = "2_ve_chu_U") -> str:
    return _STAIR_TYPE_SHORT_TAGS.get(str(stair_type_code or "2_ve_chu_U"), "2 VẾ (U)")


def _append_stairwell_tread_lines(
    tx_list: List[float | None],
    ty_list: List[float | None],
    sx0: float,
    sy0: float,
    sx1: float,
    sy1: float,
    span_direction: str = "Y",
    stair_type_code: str = "2_ve_chu_U",
) -> None:
    """Vẽ khung & sơ đồ hình học bậc thang trên Mặt bằng CAD tương ứng đủ 5 dạng cầu thang."""
    lx = sx1 - sx0
    ly = sy1 - sy0
    if lx <= 0.1 or ly <= 0.1:
        return

    # Khung bao ô cầu thang
    tx_list.extend([sx0, sx1, sx1, sx0, sx0, None])
    ty_list.extend([sy0, sy0, sy1, sy1, sy0, None])

    sd = str(span_direction or "Y").upper()
    st_code = str(stair_type_code or "2_ve_chu_U")

    def _add_arrow(x_a: float, y_a: float, x_b: float, y_b: float) -> None:
        dx, dy = x_b - x_a, y_b - y_a
        L_arr = float(np.hypot(dx, dy))
        if L_arr <= 0.18:
            return
        ux, uy = dx / L_arr, dy / L_arr
        px, py = -uy, ux
        hl = min(0.22, L_arr * 0.28)
        hw = hl * 0.55
        tx_list.extend([x_a, x_b, None, x_b - ux * hl + px * hw, x_b, x_b - ux * hl - px * hw, None])
        ty_list.extend([y_a, y_b, None, y_b - uy * hl + py * hw, y_b, y_b - uy * hl - py * hw, None])

    # 1. THANG 1 VẾ THẲNG (CHỮ I)
    if st_code == "1_ve_thang":
        if sd == "Y":
            for y_t in np.linspace(sy0 + 0.08 * ly, sy1 - 0.08 * ly, 10):
                tx_list.extend([sx0 + 0.04 * lx, sx1 - 0.04 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(0.5 * (sx0 + sx1), sy0 + 0.14 * ly, 0.5 * (sx0 + sx1), sy1 - 0.14 * ly)
        else:
            for x_t in np.linspace(sx0 + 0.08 * lx, sx1 - 0.08 * lx, 10):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.04 * ly, sy1 - 0.04 * ly, None])
            _add_arrow(sx0 + 0.14 * lx, 0.5 * (sy0 + sy1), sx1 - 0.14 * lx, 0.5 * (sy0 + sy1))
        return

    # 2. THANG 2 VẾ CHỮ L (VUÔNG GÓC 90° + CHIẾU NGHỈ GÓC)
    if st_code == "2_ve_chu_L":
        if sd == "Y":
            xm = sx0 + 0.44 * lx
            y_land = sy1 - 0.42 * ly
            # Biên trong chữ L & đường chia chiếu nghỉ góc trên-trái
            tx_list.extend([xm, xm, sx1, None, sx0, xm, None, xm, xm, None])
            ty_list.extend([sy0, y_land, y_land, None, y_land, y_land, None, y_land, sy1, None])
            # Bậc vế 1 (đi lên bên trái)
            for y_t in np.linspace(sy0 + 0.08 * ly, y_land - 0.06 * ly, 6):
                tx_list.extend([sx0 + 0.03 * lx, xm - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            # Bậc vế 2 (rẽ phải ở phía trên)
            for x_t in np.linspace(xm + 0.06 * lx, sx1 - 0.08 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([y_land + 0.02 * ly, sy1 - 0.03 * ly, None])
            _add_arrow(0.5 * (sx0 + xm), sy0 + 0.10 * ly, 0.5 * (sx0 + xm), y_land - 0.06 * ly)
            _add_arrow(xm + 0.06 * lx, 0.5 * (y_land + sy1), sx1 - 0.10 * lx, 0.5 * (y_land + sy1))
        else:
            x_land = sx1 - 0.42 * lx
            ym = sy0 + 0.44 * ly
            tx_list.extend([sx0, x_land, x_land, None, x_land, x_land, None, x_land, sx1, None])
            ty_list.extend([ym, ym, sy1, None, sy0, ym, None, ym, ym, None])
            for x_t in np.linspace(sx0 + 0.08 * lx, x_land - 0.06 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.03 * ly, ym - 0.02 * ly, None])
            for y_t in np.linspace(ym + 0.06 * ly, sy1 - 0.08 * ly, 6):
                tx_list.extend([x_land + 0.02 * lx, sx1 - 0.03 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + ym), x_land - 0.06 * lx, 0.5 * (sy0 + ym))
            _add_arrow(0.5 * (x_land + sx1), ym + 0.06 * ly, 0.5 * (x_land + sx1), sy1 - 0.10 * ly)
        return

    # 3. THANG 3 VẾ CHỮ U (2 CHIẾU NGHỈ — ÔM THANG MÁY / GIẾNG TRỜI)
    if st_code in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
        bw = 0.28 * lx
        bh = 0.28 * ly
        if sd == "Y":
            vx0, vx1 = sx0 + bw, sx1 - bw
            vy0, vy1 = sy0, sy1 - bh
            # Lõi giếng trời / thang máy + gạch chéo X
            tx_list.extend([vx0, vx1, vx1, vx0, vx0, None, vx0, vx1, None, vx0, vx1, None])
            ty_list.extend([vy0, vy0, vy1, vy1, vy0, None, vy0, vy1, None, vy1, vy0, None])
            # Đường chia 2 chiếu nghỉ góc trên
            tx_list.extend([sx0, vx0, None, vx0, vx0, None, vx1, sx1, None, vx1, vx1, None])
            ty_list.extend([vy1, vy1, None, vy1, sy1, None, vy1, vy1, None, vy1, sy1, None])
            # Bậc vế 1 (trái) & vế 3 (phải)
            for y_t in np.linspace(sy0 + 0.07 * ly, vy1 - 0.06 * ly, 6):
                tx_list.extend([sx0 + 0.02 * lx, vx0 - 0.02 * lx, None, vx1 + 0.02 * lx, sx1 - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None, float(y_t), float(y_t), None])
            # Bậc vế 2 (giữa phía trên)
            for x_t in np.linspace(vx0 + 0.06 * lx, vx1 - 0.06 * lx, 4):
                tx_list.extend([float(x_t), float(x_t), None])
                ty_list.extend([vy1 + 0.02 * ly, sy1 - 0.02 * ly, None])
            _add_arrow(0.5 * (sx0 + vx0), sy0 + 0.10 * ly, 0.5 * (sx0 + vx0), vy1 - 0.06 * ly)
            _add_arrow(vx0 + 0.05 * lx, 0.5 * (vy1 + sy1), vx1 - 0.05 * lx, 0.5 * (vy1 + sy1))
            _add_arrow(0.5 * (vx1 + sx1), vy1 - 0.06 * ly, 0.5 * (vx1 + sx1), sy0 + 0.10 * ly)
        else:
            vx0, vx1 = sx0, sx1 - bw
            vy0, vy1 = sy0 + bh, sy1 - bh
            tx_list.extend([vx0, vx1, vx1, vx0, vx0, None, vx0, vx1, None, vx0, vx1, None])
            ty_list.extend([vy0, vy0, vy1, vy1, vy0, None, vy0, vy1, None, vy1, vy0, None])
            tx_list.extend([vx1, vx1, None, vx1, sx1, None, vx1, vx1, None, vx1, sx1, None])
            ty_list.extend([sy0, vy0, None, vy0, vy0, None, vy1, sy1, None, vy1, vy1, None])
            for x_t in np.linspace(sx0 + 0.07 * lx, vx1 - 0.06 * lx, 6):
                tx_list.extend([float(x_t), float(x_t), None, float(x_t), float(x_t), None])
                ty_list.extend([sy0 + 0.02 * ly, vy0 - 0.02 * ly, None, vy1 + 0.02 * ly, sy1 - 0.02 * ly, None])
            for y_t in np.linspace(vy0 + 0.06 * ly, vy1 - 0.06 * ly, 4):
                tx_list.extend([vx1 + 0.02 * lx, sx1 - 0.02 * lx, None])
                ty_list.extend([float(y_t), float(y_t), None])
            _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + vy0), vx1 - 0.06 * lx, 0.5 * (sy0 + vy0))
            _add_arrow(0.5 * (vx1 + sx1), vy0 + 0.05 * ly, 0.5 * (vx1 + sx1), vy1 - 0.05 * ly)
            _add_arrow(vx1 - 0.06 * lx, 0.5 * (vy1 + sy1), sx0 + 0.10 * lx, 0.5 * (vy1 + sy1))
        return

    # 4 & 5. THANG 2 VẾ CHỮ U & THANG BẢN GẤP KHÚC (ZICZAC — nét bậc đôi)
    is_zig = st_code == "ban_gap_khuc"
    n_treads = 7
    if sd == "Y":
        xm = 0.5 * (sx0 + sx1)
        g = min(0.08, 0.03 * lx)
        y_land = sy1 - 0.25 * ly
        tx_list.extend([sx0, sx1, None, xm - g, xm - g, None, xm + g, xm + g, None])
        ty_list.extend([y_land, y_land, None, sy0, y_land, None, sy0, y_land, None])
        for y_t in np.linspace(sy0 + 0.08 * ly, y_land - 0.06 * ly, n_treads):
            yf = float(y_t)
            tx_list.extend([sx0 + 0.03 * lx, xm - g, None, xm + g, sx1 - 0.03 * lx, None])
            ty_list.extend([yf, yf, None, yf, yf, None])
            if is_zig:
                yf2 = yf + 0.022 * ly
                tx_list.extend([sx0 + 0.03 * lx, xm - g, None, xm + g, sx1 - 0.03 * lx, None])
                ty_list.extend([yf2, yf2, None, yf2, yf2, None])
        _add_arrow(0.5 * (sx0 + xm - g), sy0 + 0.10 * ly, 0.5 * (sx0 + xm - g), y_land - 0.06 * ly)
        _add_arrow(0.5 * (xm + g + sx1), y_land - 0.06 * ly, 0.5 * (xm + g + sx1), sy0 + 0.10 * ly)
    else:
        ym = 0.5 * (sy0 + sy1)
        g = min(0.08, 0.03 * ly)
        x_land = sx1 - 0.25 * lx
        tx_list.extend([x_land, x_land, None, sx0, x_land, None, sx0, x_land, None])
        ty_list.extend([sy0, sy1, None, ym - g, ym - g, None, ym + g, ym + g, None])
        for x_t in np.linspace(sx0 + 0.08 * lx, x_land - 0.06 * lx, n_treads):
            xf = float(x_t)
            tx_list.extend([xf, xf, None, xf, xf, None])
            ty_list.extend([sy0 + 0.03 * ly, ym - g, None, ym + g, sy1 - 0.03 * ly, None])
            if is_zig:
                xf2 = xf + 0.022 * lx
                tx_list.extend([xf2, xf2, None, xf2, xf2, None])
                ty_list.extend([sy0 + 0.03 * ly, ym - g, None, ym + g, sy1 - 0.03 * ly, None])
        _add_arrow(sx0 + 0.10 * lx, 0.5 * (sy0 + ym - g), x_land - 0.06 * lx, 0.5 * (sy0 + ym - g))
        _add_arrow(x_land - 0.06 * lx, 0.5 * (ym + g + sy1), sx0 + 0.10 * lx, 0.5 * (ym + g + sy1))


def _append_partition_wall_lines(
    px_list: List[float | None],
    py_list: List[float | None],
    pt_list: List[str],
    info: ProjectInfo,
    story,
    x_coords: List[float],
    y_coords: List[float],
) -> None:
    """Gộp các đoạn tường ngăn xây trực tiếp trên bản sàn (story.slab_partition_walls) vào 1 trace."""
    for pw in getattr(story, "slab_partition_walls", None) or []:
        if pw.length_m <= 0 or pw.thickness_mm <= 0 or "-" not in str(pw.bay_key):
            continue
        parts = str(pw.bay_key).split("-")
        if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
            continue
        ix, iy = int(parts[0]), int(parts[1])
        if ix < 0 or ix >= len(info.grid.x_spans_m) or iy < 0 or iy >= len(info.grid.y_spans_m):
            continue
        bx0, bx1 = x_coords[ix], x_coords[ix + 1]
        by0, by1 = y_coords[iy], y_coords[iy + 1]
        off_r = min(0.85, max(0.15, float(getattr(pw, "offset_ratio", 0.5))))
        if str(getattr(pw, "orientation", "X")).upper() == "X":
            yp = by0 + off_r * (by1 - by0)
            dl = min(float(pw.length_m), max(0.35, (bx1 - bx0) - 0.24))
            xm = 0.5 * (bx0 + bx1)
            xs_p, ys_p = [xm - 0.5 * dl, xm + 0.5 * dl], [yp, yp]
        else:
            xp = bx0 + off_r * (bx1 - bx0)
            dl = min(float(pw.length_m), max(0.35, (by1 - by0) - 0.24))
            ym = 0.5 * (by0 + by1)
            xs_p, ys_p = [xp, xp], [ym - 0.5 * dl, ym + 0.5 * dl]
        ht = f"{pw.name} (trên sàn ô {pw.bay_key}): dày {pw.thickness_mm}mm, L={pw.length_m:.2f}m, H={pw.height_m:.2f}m"
        px_list.extend(xs_p + [None])
        py_list.extend(ys_p + [None])
        pt_list.extend([ht, ht, ""])


def _label_center_avoiding_stairwell(
    x0: float, y0: float, x1: float, y1: float,
    sw_rect: tuple[float, float, float, float] | None,
) -> tuple[float, float]:
    """Đặt tâm nhãn ô sàn lệch sang phần diện tích còn lại khi ô chứa cầu thang 1 phần."""
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if sw_rect is None:
        return cx, cy
    sx0, sy0, sx1, sy1 = sw_rect
    # Ưu tiên khoảng trống lớn hơn theo X hoặc Y
    rem_r = x1 - sx1
    rem_l = sx0 - x0
    rem_t = y1 - sy1
    rem_b = sy0 - y0
    best = max(rem_r, rem_l, rem_t, rem_b)
    if best <= 0.25:
        return cx, cy
    if best == rem_r:
        return 0.5 * (sx1 + x1), cy
    if best == rem_l:
        return 0.5 * (x0 + sx0), cy
    if best == rem_t:
        return cx, 0.5 * (sy1 + y1)
    return cx, 0.5 * (y0 + sy0)
