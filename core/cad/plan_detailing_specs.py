"""Tầng SSOT hình học Mặt bằng & Chi tiết Móng (mbt1.pdf, m.pdf), Mặt bằng Dầm (mbd.pdf) và Mặt bằng Thép Sàn (3.pdf, s.pdf).

Cả Bản vẽ xem trước Bước 4 (Plotly) và Bộ xuất AutoCAD DXF (Bước 6) đều dùng chung các Spec này để khớp 1-1 tuyệt đối:
- Mặt bằng Móng – Giằng móng – Đà kiềng + Mặt cắt Gối & Nhịp Đà kiềng.
- Chi tiết từng nhóm Móng (M1, M2, M3...) gồm lưới cọc, BT lót 100, thép đáy/trên, cổ cột & đoạn nối thép 650mm.
- Mặt bằng Bố trí Dầm từng tầng theo đúng căn biên SSOT, ban công 4 phía, ô cầu thang/thang máy/giếng trời.
- Mặt bằng Thép Sàn tách rõ Lớp Dưới & Lớp Trên, nhận diện sàn nhấn WC (-0.050), ban công 4 phía và gia cường lỗ mở 2Ø12.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.design.rebar_user_check import parse_mesh_label, parse_stirrup_label
from core.geometry.layout_resolver import resolve_beam_placement, resolve_column_placement
from models.project_model import (
    ProjectInfo,
    get_effective_tie_beam_dims,
    get_story_slab_level_name,
    make_column_axis_id,
    make_slab_panel_id,
)
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. CẤU TRÚC DỮ LIỆU SSOT CHO MÓNG, MẶT BẰNG DẦM & MẶT BẰNG THÉP SÀN
# ==============================================================================
@dataclass
class FoundationTypeSpec:
    type_code: str                  # "M1", "M2", "M3"...
    foundation_type: str            # "Móng cọc ép", "Móng đơn", "Móng băng"
    L_mm: int
    B_mm: int
    H_mm: int
    lean_thick_mm: int
    lean_extend_mm: int
    pile_count: int
    pile_section_mm: int
    pile_embed_mm: int
    pile_offsets_mm: List[Tuple[float, float]]  # Tọa độ tâm cọc tương đối so với tâm đài (mm)
    col_b_mm: int
    col_h_mm: int
    col_rebar_count: int
    col_rebar_diam_mm: int
    col_stirrup_label: str
    splice_zone_mm: int
    bot_rebar_x_label: str          # "Ø12a120"
    bot_rebar_y_label: str          # "Ø12a120"
    top_rebar_x_label: str          # "Ø10a200" hoặc "Ø12a240"
    top_rebar_y_label: str
    elev_bottom_m: float            # VD: -0.850
    elev_ground_m: float            # VD: -0.050
    neck_height_mm: int
    axis_ids: List[str] = field(default_factory=list)


@dataclass
class FoundationPlanInstanceSpec:
    axis_id: str
    type_code: str
    foundation_type: str
    cx_mm: float
    cy_mm: float
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    L_mm: int
    B_mm: int
    col_x0_mm: float
    col_y0_mm: float
    col_x1_mm: float
    col_y1_mm: float
    pile_centers_mm: List[Tuple[float, float]]
    pile_section_mm: int


@dataclass
class TieBeamPlanItemSpec:
    name: str                       # "GM1", "GM2", "DKD1", "DKT"...
    role: str                       # "GM" (giằng móng) hoặc "DK" (đà kiềng)
    b_mm: int
    h_mm: int
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    orientation: str                # "X" hoặc "Y"


@dataclass
class TieBeamSectionSpec:
    title: str                      # "MC GỐI DKD1 (200x300)" hoặc "MC NHỊP DKD1 (200x300)"
    is_support: bool
    b_mm: int
    h_mm: int
    elevation_m: float              # -0.050 hoặc -0.100
    top_count: int
    top_diam_mm: int
    bot_count: int
    bot_diam_mm: int
    stirrup_label: str              # "Ø8a150" (gối) / "Ø8a200" (nhịp)


@dataclass
class FoundationPlanSheetSpec:
    x_coords_mm: List[float]
    y_coords_mm: List[float]
    x_labels: List[str]
    y_labels: List[str]
    concrete_grade: str
    lean_concrete_grade: str
    instances: List[FoundationPlanInstanceSpec]
    foundation_types: List[FoundationTypeSpec]
    tie_beams: List[TieBeamPlanItemSpec]
    tie_beam_sections: List[TieBeamSectionSpec]


@dataclass
class BeamPlanItemSpec:
    label: str                      # "DN1", "DD1", "DP1"...
    b_mm: int
    h_mm: int
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    orientation: str                # "X" hoặc "Y"
    is_secondary: bool


@dataclass
class OpeningRectSpec:
    kind: str                       # "stairwell", "elevator", "void", "slab_opening"
    label: str
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    has_edge_rebar_2d12: bool = False


@dataclass
class BalconyRectSpec:
    side: str                       # "front", "rear", "left", "right"
    label: str                      # "BC-Trước", "BC-Sau", "BC-Trái", "BC-Phải"
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    h_mm: int
    top_rebar_label: str
    bot_rebar_label: str
    cantilever_mm: int


@dataclass
class BeamPlanSheetSpec:
    story_index: int
    story_name: str
    slab_level_name: str
    elevation_m: float
    x_coords_mm: List[float]
    y_coords_mm: List[float]
    x_labels: List[str]
    y_labels: List[str]
    beams: List[BeamPlanItemSpec]
    columns: List[Tuple[str, float, float, float, float]]  # (axis_id, x0, y0, x1, y1)
    openings: List[OpeningRectSpec]
    balconies: List[BalconyRectSpec]


@dataclass
class SlabPanelDetailSpec:
    bay_ix: int
    bay_iy: int
    panel_id: str
    mode: str                       # "Sàn chính", "Sân thượng", "WC", ...
    is_wc_recessed: bool
    h_mm: int
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    bot_x_label: str
    bot_y_label: str
    top_x_label: str
    top_y_label: str
    top_x_as: float
    top_y_as: float


@dataclass
class SlabTopCapSpec:
    orientation: str                # "X" (ngang qua dầm dọc) hoặc "Y" (dọc qua dầm ngang)
    x_start_mm: float
    y_start_mm: float
    x_end_mm: float
    y_end_mm: float
    support_coord_mm: float
    overhang_left_mm: int
    overhang_right_mm: int
    rebar_label: str
    is_continuous: bool


@dataclass
class SlabPlanSheetSpec:
    story_index: int
    story_name: str
    slab_level_name: str
    elevation_m: float
    concrete_grade: str
    slab_h_default_mm: int
    x_coords_mm: List[float]
    y_coords_mm: List[float]
    x_labels: List[str]
    y_labels: List[str]
    columns: List[Tuple[str, float, float, float, float]]
    beams: List[BeamPlanItemSpec]
    panels: List[SlabPanelDetailSpec]
    top_caps: List[SlabTopCapSpec]
    openings: List[OpeningRectSpec]
    balconies: List[BalconyRectSpec]
    has_stair_dowels: bool
    stair_dowel_rect_mm: Optional[Tuple[float, float, float, float]] = None


# ==============================================================================
# 2. HÀM PHỤ TRỢ HÌNH HỌC (CỌC, LỖ MỞ, BAN CÔNG 4 PHÍA)
# ==============================================================================
def _round_up_50(val_mm: float, min_mm: int = 600) -> int:
    raw = max(float(min_mm), float(val_mm))
    return int(math.ceil(raw / 50.0) * 50)


def _compute_pile_offsets_mm(n_piles: int, pile_sec_mm: int) -> List[Tuple[float, float]]:
    """Sinh tọa độ tâm cọc (dx, dy) tương đối so với tâm đài (bước cọc chuẩn 3D)."""
    n_p = max(1, int(n_piles or 1))
    s = 3.0 * float(max(200, int(pile_sec_mm or 250)))
    if n_p == 1:
        return [(0.0, 0.0)]
    if n_p == 2:
        return [(-s * 0.5, 0.0), (s * 0.5, 0.0)]
    if n_p == 3:
        h_tri = s * math.sqrt(3.0) * 0.5
        return [(-s * 0.5, -h_tri / 3.0), (s * 0.5, -h_tri / 3.0), (0.0, 2.0 * h_tri / 3.0)]
    if n_p == 4:
        return [(-s * 0.5, -s * 0.5), (s * 0.5, -s * 0.5), (-s * 0.5, s * 0.5), (s * 0.5, s * 0.5)]
    if n_p == 5:
        return [(-s * 0.5, -s * 0.5), (s * 0.5, -s * 0.5), (-s * 0.5, s * 0.5), (s * 0.5, s * 0.5), (0.0, 0.0)]
    if n_p == 6:
        return [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s * 0.5, s * 0.5)]
    if n_p == 7:
        return [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, s)] + [(0.0, 0.0)]
    if n_p == 8:
        return [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, 0.0, s) if not (gx == 0.0 and gy == 0.0)]
    return [(gx, gy) for gx in (-s, 0.0, s) for gy in (-s, 0.0, s)][:n_p]


def _extract_balconies_4_sides(
    info: ProjectInfo,
    story: Any,
    res_map: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[BalconyRectSpec]:
    """Trích đầy đủ Ban công 4 phía (Trước / Sau / Trái / Phải) của 1 tầng (mm)."""
    w_mm = round(float(info.grid.total_width_m) * 1000.0, 1)
    l_mm = round(float(info.grid.total_length_m) * 1000.0, 1)
    h_def = int(getattr(info.preliminary, "slab_h_mm", 120) or 120)
    rm = res_map or {}
    out: List[BalconyRectSpec] = []

    side_defs = [
        ("front", "BC-Trước", "front_cantilever_m", "front_cantilever_h_mm", ("BC-Truoc", "BC-FRONT")),
        ("rear", "BC-Sau", "rear_cantilever_m", "rear_cantilever_h_mm", ("BC-Sau", "BC-REAR")),
        ("left", "BC-Trái", "left_cantilever_m", "left_cantilever_h_mm", ("BC-Trai", "BC-LEFT")),
        ("right", "BC-Phải", "right_cantilever_m", "right_cantilever_h_mm", ("BC-Phai", "BC-RIGHT")),
    ]
    for side, lbl, attr_len, attr_h, keys in side_defs:
        c_m = float(getattr(story, attr_len, 0.0) or 0.0)
        if c_m <= 0.05:
            continue
        c_mm = int(round(c_m * 1000.0))
        rec = next((rm[k] for k in keys if k in rm), None)
        h_bc = int(rec.get("thickness_mm", h_def)) if rec else int(getattr(story, attr_h, h_def) or h_def)
        top_lbl = str((rec.get("top_short") or {}).get("label", "Ø10a150")) if rec else "Ø10a150"
        bot_lbl = str((rec.get("bot_short") or {}).get("label", "Ø8a200")) if rec else "Ø8a200"

        if side == "front":
            rect = (0.0, -float(c_mm), w_mm, 0.0)
        elif side == "rear":
            rect = (0.0, l_mm, w_mm, l_mm + float(c_mm))
        elif side == "left":
            rect = (-float(c_mm), 0.0, 0.0, l_mm)
        else:
            rect = (w_mm, 0.0, w_mm + float(c_mm), l_mm)

        out.append(
            BalconyRectSpec(
                side=side,
                label=lbl,
                x0_mm=rect[0],
                y0_mm=rect[1],
                x1_mm=rect[2],
                y1_mm=rect[3],
                h_mm=h_bc,
                top_rebar_label=top_lbl,
                bot_rebar_label=bot_lbl,
                cantilever_mm=c_mm,
            )
        )
    return out


def _extract_story_openings_mm(info: ProjectInfo, s_idx: int) -> List[OpeningRectSpec]:
    """Trích toàn bộ lỗ mở trên mặt bằng tầng s_idx: Cầu thang, Thang máy, Ô trống & Lỗ mở giếng trời bán phần."""
    story = info.stories[s_idx]
    x_coords = [round(float(v) * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [round(float(v) * 1000.0, 1) for v in info.grid.y_coords_m]
    out: List[OpeningRectSpec] = []

    # 1. Ô trống / Cầu thang từng ô
    for ix in range(len(info.grid.x_spans_m)):
        for iy in range(len(info.grid.y_spans_m)):
            mode = info.get_bay_mode(story, ix, iy)
            sw_geom = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
            sw_rect = sw_geom.get("sw_rect")
            if sw_rect is not None:
                out.append(
                    OpeningRectSpec(
                        kind="stairwell",
                        label="CẦU THANG",
                        x0_mm=round(float(sw_rect[0]) * 1000.0, 1),
                        y0_mm=round(float(sw_rect[1]) * 1000.0, 1),
                        x1_mm=round(float(sw_rect[2]) * 1000.0, 1),
                        y1_mm=round(float(sw_rect[3]) * 1000.0, 1),
                        has_edge_rebar_2d12=bool(sw_geom.get("free_edges")),
                    )
                )
            elif mode in ("Trống", "Cầu thang"):
                out.append(
                    OpeningRectSpec(
                        kind="stairwell" if mode == "Cầu thang" else "void",
                        label="CẦU THANG" if mode == "Cầu thang" else "THÔNG TẦNG",
                        x0_mm=x_coords[ix],
                        y0_mm=y_coords[iy],
                        x1_mm=x_coords[ix + 1],
                        y1_mm=y_coords[iy + 1],
                        has_edge_rebar_2d12=False,
                    )
                )

    # 2. Giếng thang máy (nếu bật)
    if getattr(info, "elevator", None) is not None and info.elevator.enabled:
        try:
            ev_r = info.get_elevator_rect_in_bay(s_idx)
            if ev_r is not None:
                out.append(
                    OpeningRectSpec(
                        kind="elevator",
                        label=f"THANG MÁY {info.elevator.capacity_kg}KG",
                        x0_mm=round(float(ev_r[0]) * 1000.0, 1),
                        y0_mm=round(float(ev_r[1]) * 1000.0, 1),
                        x1_mm=round(float(ev_r[2]) * 1000.0, 1),
                        y1_mm=round(float(ev_r[3]) * 1000.0, 1),
                        has_edge_rebar_2d12=False,
                    )
                )
        except Exception as exc:
            logger.debug("Không lấy được tọa độ giếng thang máy tầng %s: %s", s_idx, exc)

    # 3. Lỗ mở giếng trời bán phần (story.slab_openings)
    raw_ops = getattr(story, "slab_openings", None) or []
    for idx_op, op in enumerate(raw_ops):
        try:
            if isinstance(op, dict):
                if op.get("enabled", True) is False:
                    continue
                if all(k in op for k in ("x0_m", "y0_m", "x1_m", "y1_m")):
                    r_mm = (float(op["x0_m"]) * 1000.0, float(op["y0_m"]) * 1000.0, float(op["x1_m"]) * 1000.0, float(op["y1_m"]) * 1000.0)
                else:
                    b_ix = int(op.get("bay_ix", 0))
                    b_iy = int(op.get("bay_iy", 0))
                    ox0 = x_coords[min(b_ix, len(x_coords) - 2)] + float(op.get("offset_x_m", 0.3) or 0.3) * 1000.0
                    oy0 = y_coords[min(b_iy, len(y_coords) - 2)] + float(op.get("offset_y_m", 0.3) or 0.3) * 1000.0
                    ow = max(400.0, float(op.get("width_m", op.get("lx_m", 1.0)) or 1.0) * 1000.0)
                    ol = max(400.0, float(op.get("length_m", op.get("ly_m", 1.0)) or 1.0) * 1000.0)
                    r_mm = (ox0, oy0, ox0 + ow, oy0 + ol)
                op_lbl = str(op.get("label", op.get("name", f"GIẾNG TRỜI {idx_op + 1}")) or "GIẾNG TRỜI")
            else:
                if getattr(op, "enabled", True) is False:
                    continue
                if hasattr(op, "x0_m") and hasattr(op, "x1_m"):
                    r_mm = (float(op.x0_m) * 1000.0, float(op.y0_m) * 1000.0, float(op.x1_m) * 1000.0, float(op.y1_m) * 1000.0)
                else:
                    b_ix = int(getattr(op, "bay_ix", 0))
                    b_iy = int(getattr(op, "bay_iy", 0))
                    ox0 = x_coords[min(b_ix, len(x_coords) - 2)] + float(getattr(op, "offset_x_m", 0.3) or 0.3) * 1000.0
                    oy0 = y_coords[min(b_iy, len(y_coords) - 2)] + float(getattr(op, "offset_y_m", 0.3) or 0.3) * 1000.0
                    ow = max(400.0, float(getattr(op, "width_m", getattr(op, "lx_m", 1.0)) or 1.0) * 1000.0)
                    ol = max(400.0, float(getattr(op, "length_m", getattr(op, "ly_m", 1.0)) or 1.0) * 1000.0)
                    r_mm = (ox0, oy0, ox0 + ow, oy0 + ol)
                op_lbl = str(getattr(op, "label", getattr(op, "name", f"GIẾNG TRỜI {idx_op + 1}")) or "GIẾNG TRỜI")

            if r_mm[2] - r_mm[0] >= 150.0 and r_mm[3] - r_mm[1] >= 150.0:
                out.append(
                    OpeningRectSpec(
                        kind="slab_opening",
                        label=op_lbl.upper(),
                        x0_mm=round(r_mm[0], 1),
                        y0_mm=round(r_mm[1], 1),
                        x1_mm=round(r_mm[2], 1),
                        y1_mm=round(r_mm[3], 1),
                        has_edge_rebar_2d12=True,
                    )
                )
        except Exception as exc:
            logger.debug("Bỏ qua lỗ mở sàn #%s không hợp lệ: %s", idx_op, exc)
    return out


# ==============================================================================
# 3. BUILD SPEC MẶT BẰNG & CHI TIẾT MÓNG – GIẰNG MÓNG – ĐÀ KIỀNG (mbt1.pdf & m.pdf)
# ==============================================================================
def build_foundation_plan_spec(
    info: ProjectInfo,
    results: ProjectResults,
) -> FoundationPlanSheetSpec:
    """Dựng Spec SSOT cho Mặt bằng Móng – Giằng móng – Đà kiềng & Chi tiết từng loại Móng M1, M2..."""
    info.ensure_story_layouts()
    t1 = info.stories[0] if info.stories else None
    x_coords = [round(float(v) * 1000.0, 1) for v in info.grid.x_coords_m]
    y_coords = [round(float(v) * 1000.0, 1) for v in info.grid.y_coords_m]

    # Map axis_id -> kết quả thiết kế móng & cột T1
    fnd_by_ax: Dict[str, Dict[str, Any]] = {}
    for f in results.foundation_results or []:
        ax = str(f.get("axis_id", "") or "").strip()
        if ax:
            fnd_by_ax[ax] = f
    col_t1_by_ax: Dict[str, Dict[str, Any]] = {}
    if t1 is not None:
        for c in results.column_results or []:
            if str(c.get("story_name", "")) == t1.name:
                ax = str(c.get("axis_label", "") or "").strip()
                if ax:
                    col_t1_by_ax[ax] = c

    default_f = (results.foundation_results[0] if results.foundation_results else {}) or {}
    neck_h_m = float(getattr(info.soil, "foundation_neck_height_m", 0.8) or 0.8)
    neck_h_mm = int(round(max(0.25, neck_h_m) * 1000.0))

    sig_to_type: Dict[Any, FoundationTypeSpec] = {}
    instances: List[FoundationPlanInstanceSpec] = []
    m_seq = 1

    _has_bm_fnd = bool(getattr(getattr(info, "basement", None), "enabled", False))
    _fnd_sidx = -1 if _has_bm_fnd else 0
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=_fnd_sidx):
                continue

            if _has_bm_fnd and hasattr(info, "get_basement_column_section_mm"):
                cb, ch = info.get_basement_column_section_mm(ax)
            elif t1 is not None and hasattr(info, "get_oriented_column_section_mm"):
                cb, ch = info.get_oriented_column_section_mm(t1, ax, story_index=0)
            elif t1 is not None:
                cb, ch = info.get_column_section_mm(t1, ax)
            else:
                cb, ch = int(info.preliminary.col_b_mm or 200), int(info.preliminary.col_h_mm or 250)

            pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=_fnd_sidx)
            cx0_mm = round(float(pl_c["x0_m"]) * 1000.0, 1)
            cy0_mm = round(float(pl_c["y0_m"]) * 1000.0, 1)
            cx1_mm = round(float(pl_c["x1_m"]) * 1000.0, 1)
            cy1_mm = round(float(pl_c["y1_m"]) * 1000.0, 1)
            ccx, ccy = 0.5 * (cx0_mm + cx1_mm), 0.5 * (cy0_mm + cy1_mm)

            frec = fnd_by_ax.get(ax) or default_f
            ftype = str(frec.get("foundation_type", info.soil.foundation_type or "Móng cọc ép"))
            L_mm = int(round(max(0.6, float(frec.get("L_m", 1.4) or 1.4)) * 1000.0))
            B_mm = int(round(max(0.6, float(frec.get("B_m", 1.2) or 1.2)) * 1000.0))
            H_mm = int(round(max(0.35, float(frec.get("H_m", 0.6) or 0.6)) * 1000.0))
            is_pile = "cọc" in ftype.lower()
            p_cnt = int(frec.get("pile_count", 2) or 2) if is_pile else 0
            p_sec = int(frec.get("pile_section_mm", info.soil.pile_section_mm or 250) or 250) if is_pile else 0
            rx_lbl = str(frec.get("rebar_x_label", "Ø12a150") or "Ø12a150")
            ry_lbl = str(frec.get("rebar_y_label", "Ø12a150") or "Ø12a150")
            tx_lbl = str(frec.get("top_rebar_x_label", "Ø10a200") or "Ø10a200")
            ty_lbl = str(frec.get("top_rebar_y_label", "Ø10a200") or "Ø10a200")

            crec = col_t1_by_ax.get(ax) or {}
            c_cnt = int(crec.get("rebar_count", 4) or 4)
            c_d = int(crec.get("rebar_diam_mm", 16) or 16)
            sd_c, s1_c, _ = parse_stirrup_label(str(crec.get("stirrup_label", "Ø8a150")), 8, 150, 200)

            sig = (ftype, L_mm, B_mm, H_mm, p_cnt, p_sec, rx_lbl, ry_lbl)
            if sig not in sig_to_type:
                t_code = f"M{m_seq}"
                m_seq += 1
                elev_gnd = -0.050
                elev_bot = round(elev_gnd - (H_mm + max(0, neck_h_mm - H_mm)) / 1000.0, 3)
                if elev_bot > elev_gnd - H_mm / 1000.0:
                    elev_bot = round(elev_gnd - H_mm / 1000.0, 3)
                sig_to_type[sig] = FoundationTypeSpec(
                    type_code=t_code,
                    foundation_type=ftype,
                    L_mm=L_mm,
                    B_mm=B_mm,
                    H_mm=H_mm,
                    lean_thick_mm=100,
                    lean_extend_mm=100,
                    pile_count=p_cnt,
                    pile_section_mm=p_sec,
                    pile_embed_mm=100,
                    pile_offsets_mm=_compute_pile_offsets_mm(p_cnt, p_sec) if is_pile else [],
                    col_b_mm=int(cb),
                    col_h_mm=int(ch),
                    col_rebar_count=c_cnt,
                    col_rebar_diam_mm=c_d,
                    col_stirrup_label=f"Ø{sd_c}a{s1_c}",
                    splice_zone_mm=max(650, 40 * c_d),
                    bot_rebar_x_label=rx_lbl,
                    bot_rebar_y_label=ry_lbl,
                    top_rebar_x_label=tx_lbl,
                    top_rebar_y_label=ty_lbl,
                    elev_bottom_m=elev_bot,
                    elev_ground_m=elev_gnd,
                    neck_height_mm=neck_h_mm,
                )
            ft_spec = sig_to_type[sig]
            ft_spec.axis_ids.append(ax)

            # Ép đài móng nằm gọn trong ranh đất [0..max_x, 0..max_y] khi là móng biên
            w_tot = x_coords[-1] if x_coords else 4000.0
            l_tot = y_coords[-1] if y_coords else 12000.0
            fx0 = max(0.0, min(w_tot - float(B_mm), ccx - float(B_mm) * 0.5))
            fy0 = max(0.0, min(l_tot - float(L_mm), ccy - float(L_mm) * 0.5))
            if float(B_mm) >= w_tot:
                fx0 = ccx - float(B_mm) * 0.5
            if float(L_mm) >= l_tot:
                fy0 = ccy - float(L_mm) * 0.5
            fx1, fy1 = fx0 + float(B_mm), fy0 + float(L_mm)
            fcx, fcy = 0.5 * (fx0 + fx1), 0.5 * (fy0 + fy1)

            # Xoay lưới cọc bám theo cạnh dài của đài trên mặt bằng
            p_centers = [(fcx + py, fcy + px) if L_mm >= B_mm else (fcx + px, fcy + py) for (px, py) in ft_spec.pile_offsets_mm]
            instances.append(
                FoundationPlanInstanceSpec(
                    axis_id=ax,
                    type_code=ft_spec.type_code,
                    foundation_type=ftype,
                    cx_mm=fcx,
                    cy_mm=fcy,
                    x0_mm=fx0,
                    y0_mm=fy0,
                    x1_mm=fx1,
                    y1_mm=fy1,
                    L_mm=L_mm,
                    B_mm=B_mm,
                    col_x0_mm=cx0_mm,
                    col_y0_mm=cy0_mm,
                    col_x1_mm=cx1_mm,
                    col_y1_mm=cy1_mm,
                    pile_centers_mm=p_centers,
                    pile_section_mm=p_sec,
                )
            )

    # Tuyến Giằng móng (GM) & Đà kiềng (DK)
    tie_beams: List[TieBeamPlanItemSpec] = []
    dk_b, dk_h = get_effective_tie_beam_dims(info)
    try:
        from models.substructure_model import (
            get_or_sync_substructure_config,
            resolve_substructure_beams,
            sync_foundation_depth_with_neck,
        )

        sub_cfg = get_or_sync_substructure_config(info)
        nh = sync_foundation_depth_with_neck(info)
        res_sub = resolve_substructure_beams(sub_cfg, neck_column_height_m=nh, level1_z_m=0.0)
        seen_tb = set()
        for sg in list(res_sub.active_plinth_beams) + list(res_sub.active_tie_beams):
            k_tb = (sg.edge_key, str(sg.name))
            if k_tb in seen_tb:
                continue
            seen_tb.add(k_tb)
            dx_o = float(getattr(sg, "dx_off_m", 0.0) or 0.0) * 1000.0
            dy_o = float(getattr(sg, "dy_off_m", 0.0) or 0.0) * 1000.0
            sx1 = float(sg.x1_m) * 1000.0 + dx_o
            sy1 = float(sg.y1_m) * 1000.0 + dy_o
            sx2 = float(sg.x2_m) * 1000.0 + dx_o
            sy2 = float(sg.y2_m) * 1000.0 + dy_o
            orient = "X" if abs(sy2 - sy1) <= 1.0 else "Y"
            hw = max(90.0, float(sg.b_mm) * 0.5)
            if orient == "X":
                bx0, bx1 = min(sx1, sx2), max(sx1, sx2)
                by0, by1 = sy1 - hw, sy1 + hw
            else:
                bx0, bx1 = sx1 - hw, sx1 + hw
                by0, by1 = min(sy1, sy2), max(sy1, sy2)
            role = "DK" if str(sg.name).upper().startswith("DK") else "GM"
            tie_beams.append(
                TieBeamPlanItemSpec(
                    name=str(sg.name),
                    role=role,
                    b_mm=int(sg.b_mm),
                    h_mm=int(sg.h_mm),
                    x0_mm=bx0,
                    y0_mm=by0,
                    x1_mm=bx1,
                    y1_mm=by1,
                    orientation=orient,
                )
            )
    except Exception as exc:
        logger.debug("Dùng fallback lưới trục cho giằng móng / đà kiềng: %s", exc)

    if not tie_beams and bool(getattr(info.soil, "tie_beam_enabled", True)):
        hw = max(90.0, float(dk_b) * 0.5)
        for iy, yc in enumerate(y_coords):
            tie_beams.append(TieBeamPlanItemSpec(f"GM{iy + 1}", "GM", dk_b, dk_h, x_coords[0], yc - hw, x_coords[-1], yc + hw, "X"))
        for ix, xc in enumerate(x_coords):
            tie_beams.append(TieBeamPlanItemSpec(f"DKD{ix + 1}", "DK", dk_b, dk_h, xc - hw, y_coords[0], xc + hw, y_coords[-1], "Y"))

    # Mặt cắt Gối & Nhịp Đà kiềng / Giằng móng (chuẩn mbt1.pdf: MC GỐI & MC NHỊP TL 1/25)
    tb_sections: List[TieBeamSectionSpec] = []
    tb_res = list(getattr(results, "tie_beam_results", None) or [])
    if tb_res:
        s0 = tb_res[0]
        b_dk = int(s0.get("b_mm", dk_b) or dk_b)
        h_dk = int(s0.get("h_mm", dk_h) or dk_h)
        tl = s0.get("top_left") or {}
        bm = s0.get("bot_mid") or {}
        sd, s_sup, s_mid = parse_stirrup_label(str((s0.get("shear") or {}).get("label", "Ø8a150/200")), 8, 150, 200)
        t_sup_n = max(2, int(tl.get("main_count", 2) or 2) + int(tl.get("add_count", 0) or 0))
        t_sup_d = int(tl.get("main_diam_mm", 16) or 16)
        b_sup_n = max(2, int(bm.get("main_count", 2) or 2))
        b_sup_d = int(bm.get("main_diam_mm", 16) or 16)
        b_mid_n = max(2, b_sup_n + int(bm.get("add_count", 0) or 0))
        t_mid_n = max(2, int(tl.get("main_count", 2) or 2))
        tb_sections.extend(
            [
                TieBeamSectionSpec(f"MC GỐI DKD1 ({b_dk}x{h_dk})", True, b_dk, h_dk, -0.050, t_sup_n, t_sup_d, b_sup_n, b_sup_d, f"Ø{sd}a{s_sup}"),
                TieBeamSectionSpec(f"MC NHỊP DKD1 ({b_dk}x{h_dk})", False, b_dk, h_dk, -0.050, t_mid_n, t_sup_d, b_mid_n, b_sup_d, f"Ø{sd}a{s_mid}"),
            ]
        )
    else:
        dk_d = int(getattr(info.soil, "tie_beam_rebar_diam_mm", 16) or 16)
        dk_n_half = max(2, int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4) // 2)
        tb_sections.extend(
            [
                TieBeamSectionSpec(f"MC GỐI DKD1 ({dk_b}x{dk_h})", True, dk_b, dk_h, -0.050, max(3, dk_n_half), dk_d, dk_n_half, dk_d, "Ø8a150"),
                TieBeamSectionSpec(f"MC NHỊP DKD1 ({dk_b}x{dk_h})", False, dk_b, dk_h, -0.050, dk_n_half, dk_d, max(3, dk_n_half), dk_d, "Ø8a200"),
            ]
        )

    # Nếu có Giằng móng tiết diện khác Đà kiềng -> bổ sung thêm cặp MC Gối/Nhịp cho GM (giống DKD1 + DKD1a ở mbt1.pdf)
    gm_diff = next((tb for tb in tie_beams if tb.role == "GM" and (tb.b_mm != tb_sections[0].b_mm or tb.h_mm != tb_sections[0].h_mm)), None)
    if gm_diff is not None:
        tb_sections.extend(
            [
                TieBeamSectionSpec(f"MC GỐI {gm_diff.name} ({gm_diff.b_mm}x{gm_diff.h_mm})", True, gm_diff.b_mm, gm_diff.h_mm, -0.100, tb_sections[0].top_count, tb_sections[0].top_diam_mm, tb_sections[0].bot_count, tb_sections[0].bot_diam_mm, tb_sections[0].stirrup_label),
                TieBeamSectionSpec(f"MC NHỊP {gm_diff.name} ({gm_diff.b_mm}x{gm_diff.h_mm})", False, gm_diff.b_mm, gm_diff.h_mm, -0.100, tb_sections[1].top_count, tb_sections[1].top_diam_mm, tb_sections[1].bot_count, tb_sections[1].bot_diam_mm, tb_sections[1].stirrup_label),
            ]
        )

    return FoundationPlanSheetSpec(
        x_coords_mm=x_coords,
        y_coords_mm=y_coords,
        x_labels=[str(v) for v in info.grid.x_labels],
        y_labels=[str(v) for v in info.grid.y_labels],
        concrete_grade=str(info.materials.concrete_grade or "B25"),
        lean_concrete_grade=str(info.materials.lean_concrete_grade or "B10"),
        instances=instances,
        foundation_types=list(sig_to_type.values()),
        tie_beams=tie_beams,
        tie_beam_sections=tb_sections,
    )


# ==============================================================================
# 4. BUILD SPEC MẶT BẰNG BỐ TRÍ DẦM TỪNG TẦNG (mbd.pdf)
# ==============================================================================
def build_beam_plan_spec(
    info: ProjectInfo,
    story_index: int = 0,
) -> BeamPlanSheetSpec:
    """Dựng Spec SSOT Mặt bằng Bố trí Dầm 1 tầng (căn biên SSOT, cột tô đặc, lỗ mở & ban công 4 phía)."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    slab_lvl = get_story_slab_level_name(info.stories, s_idx)
    elev_m = round(sum(float(info.stories[k].height_m) for k in range(s_idx + 1)), 3)

    beams: List[BeamPlanItemSpec] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        pl_b = resolve_beam_placement(
            info,
            float(bm.x1_m),
            float(bm.y1_m),
            float(bm.x2_m),
            float(bm.y2_m),
            b_mm=int(bm.b_mm or 200),
            position_role=str(getattr(bm, "position_role", "") or ""),
            is_secondary=bool(bm.is_secondary),
        )
        bx0, by0, bx1, by1 = [round(float(v) * 1000.0, 1) for v in pl_b["bbox_2d"]]
        beams.append(
            BeamPlanItemSpec(
                label=str(bm.label),
                b_mm=int(bm.b_mm or 200),
                h_mm=int(bm.h_mm or 350),
                x0_mm=bx0,
                y0_mm=by0,
                x1_mm=bx1,
                y1_mm=by1,
                orientation=str(pl_b["orientation"]),
                is_secondary=bool(bm.is_secondary),
            )
        )

    columns: List[Tuple[str, float, float, float, float]] = []
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                continue
            if hasattr(info, "get_oriented_column_section_mm"):
                cb, ch = info.get_oriented_column_section_mm(story, ax, story_index=s_idx)
            else:
                cb, ch = info.get_column_section_mm(story, ax)
            pl_c = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=s_idx)
            columns.append(
                (
                    ax,
                    round(float(pl_c["x0_m"]) * 1000.0, 1),
                    round(float(pl_c["y0_m"]) * 1000.0, 1),
                    round(float(pl_c["x1_m"]) * 1000.0, 1),
                    round(float(pl_c["y1_m"]) * 1000.0, 1),
                )
            )

    return BeamPlanSheetSpec(
        story_index=s_idx,
        story_name=story.name,
        slab_level_name=slab_lvl,
        elevation_m=elev_m,
        x_coords_mm=[round(float(v) * 1000.0, 1) for v in info.grid.x_coords_m],
        y_coords_mm=[round(float(v) * 1000.0, 1) for v in info.grid.y_coords_m],
        x_labels=[str(v) for v in info.grid.x_labels],
        y_labels=[str(v) for v in info.grid.y_labels],
        beams=beams,
        columns=columns,
        openings=_extract_story_openings_mm(info, s_idx),
        balconies=_extract_balconies_4_sides(info, story, res_map=None),
    )


# ==============================================================================
# 5. BUILD SPEC MẶT BẰNG THÉP SÀN TÁCH LỚP DƯỚI & LỚP TRÊN (3.pdf & s.pdf)
# ==============================================================================
def _pick_stronger_mesh(lbl_a: str, as_a: float, lbl_b: str, as_b: float) -> str:
    if as_a > 0.0 or as_b > 0.0:
        return lbl_a if as_a >= as_b else lbl_b
    da, sa = parse_mesh_label(lbl_a, 10, 150)
    db, sb = parse_mesh_label(lbl_b, 10, 150)
    return lbl_a if (da * da / max(sa, 50.0)) >= (db * db / max(sb, 50.0)) else lbl_b


def build_slab_plan_spec(
    info: ProjectInfo,
    slab_results: Sequence[Dict[str, Any]],
    story_index: int = 0,
) -> SlabPlanSheetSpec:
    """Dựng Spec SSOT Mặt bằng Thép Sàn 1 tầng cho cả tờ Lớp Dưới (3.pdf) & Lớp Trên (s.pdf)."""
    bp = build_beam_plan_spec(info, story_index=story_index)
    s_idx = bp.story_index
    story = info.stories[s_idx]

    res_map: Dict[str, Dict[str, Any]] = {}
    for r in slab_results or []:
        if str(r.get("story_name", "")) == bp.slab_level_name:
            res_map[str(r.get("panel_id", ""))] = r
    if not res_map:
        for r in slab_results or []:
            if str(r.get("story_name", "")) == story.name:
                res_map[str(r.get("panel_id", ""))] = r

    panels: List[SlabPanelDetailSpec] = []
    panel_by_bay: Dict[Tuple[int, int], SlabPanelDetailSpec] = {}
    main_cnt, roof_cnt = 0, 0

    for ix, lx_m in enumerate(info.grid.x_spans_m):
        for iy, ly_m in enumerate(info.grid.y_spans_m):
            mode = info.get_bay_mode(story, ix, iy)
            sw_geom = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
            if sw_geom.get("is_full_opening") or float(sw_geom.get("net_area_m2", 0.0)) <= 1e-6 or mode in ("Trống", "Cầu thang"):
                continue

            if mode == "Sân thượng":
                roof_cnt += 1
                pid = make_slab_panel_id(mode, roof_cnt)
            else:
                main_cnt += 1
                pid = make_slab_panel_id(mode, main_cnt)

            rec = res_map.get(pid)
            bs_lbl = str((rec.get("bot_short") or {}).get("label", "Ø10a150")) if rec else "Ø10a150"
            bl_lbl = str((rec.get("bot_long") or {}).get("label", "Ø10a200")) if rec else "Ø10a200"
            ts_lbl = str((rec.get("top_short") or {}).get("label", "Ø10a150")) if rec else "Ø10a150"
            tl_lbl = str((rec.get("top_long") or {}).get("label", "Ø10a200")) if rec else "Ø10a200"
            h_s = int(rec.get("thickness_mm", info.get_bay_thickness_mm(story, ix, iy))) if rec else int(info.get_bay_thickness_mm(story, ix, iy))

            rem_r = sw_geom.get("rem_rect")
            if rem_r is not None:
                px0, py0, px1, py1 = [round(float(v) * 1000.0, 1) for v in rem_r]
            else:
                px0, py0 = bp.x_coords_mm[ix], bp.y_coords_mm[iy]
                px1, py1 = bp.x_coords_mm[ix + 1], bp.y_coords_mm[iy + 1]

            x_is_short = (px1 - px0) <= (py1 - py0)
            is_wc = ("wc" in mode.lower()) or ("vệ sinh" in mode.lower()) or (min(lx_m, ly_m) <= 1.85 and max(lx_m, ly_m) >= 3.2)

            p_spec = SlabPanelDetailSpec(
                bay_ix=ix,
                bay_iy=iy,
                panel_id=pid,
                mode=mode,
                is_wc_recessed=is_wc,
                h_mm=h_s,
                x0_mm=px0,
                y0_mm=py0,
                x1_mm=px1,
                y1_mm=py1,
                bot_x_label=bs_lbl if x_is_short else bl_lbl,
                bot_y_label=bl_lbl if x_is_short else bs_lbl,
                top_x_label=ts_lbl if x_is_short else tl_lbl,
                top_y_label=tl_lbl if x_is_short else ts_lbl,
                top_x_as=float(((rec["top_short"] if x_is_short else rec["top_long"]).get("As_prov_mm2_m", 0.0))) if rec else 0.0,
                top_y_as=float(((rec["top_long"] if x_is_short else rec["top_short"]).get("As_prov_mm2_m", 0.0))) if rec else 0.0,
            )
            panels.append(p_spec)
            panel_by_bay[(ix, iy)] = p_spec

    # Sinh thanh mũ gối lớp trên L/4 (cả phương X lẫn phương Y, vắt liên tục qua gối giữa)
    top_caps: List[SlabTopCapSpec] = []
    # Phương X (nằm trên các dầm dọc tại x_coords_mm[ix_ax])
    for iy in range(len(info.grid.y_spans_m)):
        for ix_ax, xc in enumerate(bp.x_coords_mm):
            p_l = panel_by_bay.get((ix_ax - 1, iy))
            p_r = panel_by_bay.get((ix_ax, iy))
            if not p_l and not p_r:
                continue
            ov_l = _round_up_50((p_l.x1_mm - p_l.x0_mm) * 0.25) if p_l else 0
            ov_r = _round_up_50((p_r.x1_mm - p_r.x0_mm) * 0.25) if p_r else 0
            y_ref = 0.5 * ((p_l.y0_mm + p_l.y1_mm) if p_l else (p_r.y0_mm + p_r.y1_mm))
            lbl = (
                _pick_stronger_mesh(p_l.top_x_label, p_l.top_x_as, p_r.top_x_label, p_r.top_x_as)
                if (p_l and p_r)
                else (p_l.top_x_label if p_l else p_r.top_x_label)
            )
            top_caps.append(
                SlabTopCapSpec(
                    orientation="X",
                    x_start_mm=xc - float(ov_l),
                    y_start_mm=y_ref,
                    x_end_mm=xc + float(ov_r),
                    y_end_mm=y_ref,
                    support_coord_mm=xc,
                    overhang_left_mm=ov_l,
                    overhang_right_mm=ov_r,
                    rebar_label=lbl,
                    is_continuous=bool(p_l and p_r),
                )
            )

    # Phương Y (nằm trên các dầm ngang tại y_coords_mm[iy_ax])
    for ix in range(len(info.grid.x_spans_m)):
        for iy_ax, yc in enumerate(bp.y_coords_mm):
            p_b = panel_by_bay.get((ix, iy_ax - 1))
            p_t = panel_by_bay.get((ix, iy_ax))
            if not p_b and not p_t:
                continue
            ov_b = _round_up_50((p_b.y1_mm - p_b.y0_mm) * 0.25) if p_b else 0
            ov_t = _round_up_50((p_t.y1_mm - p_t.y0_mm) * 0.25) if p_t else 0
            x_ref = 0.5 * ((p_b.x0_mm + p_b.x1_mm) if p_b else (p_t.x0_mm + p_t.x1_mm))
            lbl = (
                _pick_stronger_mesh(p_b.top_y_label, p_b.top_y_as, p_t.top_y_label, p_t.top_y_as)
                if (p_b and p_t)
                else (p_b.top_y_label if p_b else p_t.top_y_label)
            )
            top_caps.append(
                SlabTopCapSpec(
                    orientation="Y",
                    x_start_mm=x_ref,
                    y_start_mm=yc - float(ov_b),
                    x_end_mm=x_ref,
                    y_end_mm=yc + float(ov_t),
                    support_coord_mm=yc,
                    overhang_left_mm=ov_b,
                    overhang_right_mm=ov_t,
                    rebar_label=lbl,
                    is_continuous=bool(p_b and p_t),
                )
            )

    stair_op = next((op for op in bp.openings if op.kind == "stairwell"), None)
    balconies = _extract_balconies_4_sides(info, story, res_map=res_map)

    return SlabPlanSheetSpec(
        story_index=s_idx,
        story_name=story.name,
        slab_level_name=bp.slab_level_name,
        elevation_m=bp.elevation_m,
        concrete_grade=str(info.materials.concrete_grade or "B25"),
        slab_h_default_mm=int(getattr(info.preliminary, "slab_h_mm", 120) or 120),
        x_coords_mm=bp.x_coords_mm,
        y_coords_mm=bp.y_coords_mm,
        x_labels=bp.x_labels,
        y_labels=bp.y_labels,
        columns=bp.columns,
        beams=bp.beams,
        panels=panels,
        top_caps=top_caps,
        openings=bp.openings,
        balconies=balconies,
        has_stair_dowels=stair_op is not None,
        stair_dowel_rect_mm=(stair_op.x0_mm, stair_op.y0_mm, stair_op.x1_mm, stair_op.y1_mm) if stair_op else None,
    )
