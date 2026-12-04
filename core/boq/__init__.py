from models.project_model import get_story_slab_level_name
"""Cấu trúc dữ liệu dùng chung và bộ trích xuất cấu kiện chi tiết đồng bộ 100% (Tab 1 -> Tab 4) cho BOQ."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from config.boq_norms import DEFAULT_WASTE_FACTORS
from core.analysis.load_transfer import ensure_layouts_preserving_walls
from models.project_model import (
    ProjectInfo,
    StoryConfig,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_foundation_id,
)
from models.result_model import ProjectResults

def _resolve_designed_slab_results_for_story(
    info: ProjectInfo,
    story_idx: int,
    story_name: str,
    results: ProjectResults,
) -> List[Dict[str, Any]]:
    """Khớp kết quả thiết kế sàn Bước 4 theo chuẩn mặt bằng (Tầng 2..Tầng Mái), tương thích ngược file cũ."""
    if not results.slab_results:
        return []
    slab_lvl = (
        get_story_slab_level_name(info.stories, story_idx)
        if 0 <= story_idx < len(info.stories)
        else story_name
    )
    uses_roof_lvl = any(s.get("story_name") == "Tầng Mái" for s in results.slab_results)
    target_name = slab_lvl if (uses_roof_lvl and slab_lvl) else story_name
    matched = [s for s in results.slab_results if s.get("story_name") == target_name]
    if not matched and target_name != story_name:
        matched = [s for s in results.slab_results if s.get("story_name") == story_name]
    return matched



@dataclass
class BOQSettings:
    # Hệ số hao hụt (%)
    waste_concrete_pct: float = DEFAULT_WASTE_FACTORS["concrete_pct"]
    waste_rebar_small_pct: float = DEFAULT_WASTE_FACTORS["rebar_small_d_le_10_pct"]
    waste_rebar_large_pct: float = DEFAULT_WASTE_FACTORS["rebar_large_d_gt_10_pct"]
    waste_formwork_pct: float = DEFAULT_WASTE_FACTORS["formwork_pct"]
    # Thông số thi công móng & đà kiềng
    excavation_margin_m: float = 0.30      # Mở rộng mép hố đào mỗi bên để ghép ván khuôn (m)
    excavation_slope_k: float = 0.25       # Hệ số mái dốc ta-luy (0 nếu ép cừ/vách đứng)
    lean_concrete_thick_m: float = 0.10    # Chiều dày bê tông lót B7.5 (m)
    lean_concrete_extend_m: float = 0.10   # Mở rộng BT lót mỗi bên so với đáy móng (m)
    tie_beam_b_mm: int = 200               # Tiết diện đà kiềng b (mm)
    tie_beam_h_mm: int = 350               # Tiết diện đà kiềng h (mm)
    tie_beam_rebar_count: int = 4          # Thép dọc đà kiềng (mặc định 4Ø16)
    tie_beam_rebar_diam_mm: int = 16
    # Thông số mặc định dự phòng nếu người dùng chưa chạy Bước 3/4
    default_slab_h_mm: int = 120
    default_beam_b_mm: int = 200
    default_beam_h_mm: int = 400
    default_col_b_mm: int = 200
    default_col_h_mm: int = 300
    num_lintels_per_floor: int = 4         # Số lượng lanh tô ước tính mỗi tầng nếu đã thiết kế lanh tô


@dataclass
class BOQLineItem:
    category: str       # "Đào đắp & BT lót" | "Bê tông" | "Cốt thép" | "Ván khuôn"
    story_name: str     # "Phần Móng" | "Tầng Trệt" | "Lầu 1" | ...
    element_name: str   # Tên cấu kiện chi tiết
    unit: str           # "m³" | "m²" | "kg" | "md"
    net_qty: float      # Khối lượng tịnh (chưa hao hụt)
    waste_pct: float    # % hao hụt
    gross_qty: float    # Khối lượng tổng (đã gồm hao hụt)
    formula_note: str   # Diễn giải công thức đo bóc để kỹ sư kiểm tra chéo

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def get_grid_counts_and_lengths(info: ProjectInfo) -> Dict[str, Any]:
    """Trích xuất số lượng giao trục cột và tổng chiều dài lưới dầm phương X, Y."""
    nx_axes = len(info.grid.x_labels)
    ny_axes = len(info.grid.y_labels)
    n_cols = nx_axes * ny_axes
    n_x_beams = ny_axes * len(info.grid.x_spans_m)
    n_y_beams = nx_axes * len(info.grid.y_spans_m)
    total_x_beam_m = round(ny_axes * info.grid.total_width_m, 3)
    total_y_beam_m = round(nx_axes * info.grid.total_length_m, 3)
    return {
        "nx_axes": nx_axes,
        "ny_axes": ny_axes,
        "n_cols": n_cols,
        "n_x_beams": n_x_beams,
        "n_y_beams": n_y_beams,
        "total_x_beam_m": total_x_beam_m,
        "total_y_beam_m": total_y_beam_m,
        "total_beam_center_m": round(total_x_beam_m + total_y_beam_m, 3),
    }


def get_story_column_spec(
    story_name: str, results: ProjectResults, settings: BOQSettings
) -> Dict[str, Any]:
    """Lấy kích thước & thép cột đại diện cho 1 tầng (tương thích ngược & dùng làm dự phòng)."""
    matches = [c for c in results.column_results if c.get("story_name") == story_name]
    if matches:
        gov = max(matches, key=lambda x: x.get("As_total_prov_mm2", 0.0))
        return {
            "b_mm": int(gov.get("b_mm", settings.default_col_b_mm)),
            "h_mm": int(gov.get("h_mm", settings.default_col_h_mm)),
            "rebar_count": int(gov.get("rebar_count", 4)) or 4,
            "rebar_diam_mm": int(gov.get("rebar_diam_mm", 16)) or 16,
            "stirrup_label": gov.get("stirrup_label", "Ø8a100/200"),
            "from_design": True,
        }
    return {
        "b_mm": settings.default_col_b_mm,
        "h_mm": settings.default_col_h_mm,
        "rebar_count": 4,
        "rebar_diam_mm": 16,
        "stirrup_label": "Ø8a100/200",
        "from_design": False,
    }


def get_story_beam_spec(
    story_name: str, results: ProjectResults, settings: BOQSettings
) -> Dict[str, Any]:
    """Lấy kích thước & thép dầm đại diện cho 1 tầng (tương thích ngược & dùng làm dự phòng)."""
    matches = [b for b in results.beam_results if b.get("story_name") == story_name]
    if matches:
        gov = max(
            matches,
            key=lambda x: x.get("top_left", {}).get("As_prov_mm2", 0.0)
            + x.get("bot_mid", {}).get("As_prov_mm2", 0.0),
        )
        return {
            "b_mm": int(gov.get("b_mm", settings.default_beam_b_mm)),
            "h_mm": int(gov.get("h_mm", settings.default_beam_h_mm)),
            "top_main_n": int(gov["top_left"].get("main_count", 2)) or 2,
            "top_main_d": int(gov["top_left"].get("main_diam_mm", 16)) or 16,
            "top_add_n": int(
                max(gov["top_left"].get("add_count", 0), gov["top_right"].get("add_count", 0))
            ),
            "top_add_d": int(
                max(gov["top_left"].get("add_diam_mm", 0), gov["top_right"].get("add_diam_mm", 0))
            ),
            "bot_main_n": int(gov["bot_mid"].get("main_count", 2)) or 2,
            "bot_main_d": int(gov["bot_mid"].get("main_diam_mm", 16)) or 16,
            "bot_add_n": int(gov["bot_mid"].get("add_count", 0)),
            "bot_add_d": int(gov["bot_mid"].get("add_diam_mm", 0)),
            "stirrup_d": int(gov["shear"].get("diam_mm") or gov["shear"].get("stirrup_diam_mm") or 8) or 8,
            "stirrup_legs": int(gov["shear"].get("n_legs") or gov["shear"].get("legs") or 2) or 2,
            "s_sup_mm": int(gov["shear"].get("s_sup_mm") or gov["shear"].get("spacing_support_mm") or gov["shear"].get("s_support_mm") or 150) or 150,
            "s_mid_mm": int(gov["shear"].get("s_mid_mm") or gov["shear"].get("spacing_mid_mm") or gov["shear"].get("s_midspan_mm") or 200) or 200,
            "from_design": True,
        }
    return {
        "b_mm": settings.default_beam_b_mm,
        "h_mm": settings.default_beam_h_mm,
        "top_main_n": 2,
        "top_main_d": 16,
        "top_add_n": 1,
        "top_add_d": 16,
        "bot_main_n": 2,
        "bot_main_d": 16,
        "bot_add_n": 1,
        "bot_add_d": 16,
        "stirrup_d": 8,
        "stirrup_legs": 2,
        "s_sup_mm": 150,
        "s_mid_mm": 200,
        "from_design": False,
    }


def get_story_slab_thickness_mm(
    story_name: str,
    results: ProjectResults,
    settings: BOQSettings,
    info: ProjectInfo | None = None,
) -> int:
    """Lấy chiều dày sàn trung bình của 1 tầng (ưu tiên kết quả Bước 4, sau đó chiều dày từng ô Tab 1)."""
    _st_idx = next((i for i, _st in enumerate(info.stories) if _st.name == story_name), -1)
    panels = _resolve_designed_slab_results_for_story(info, _st_idx, story_name, results)
    if panels:
        return int(round(sum(p["thickness_mm"] for p in panels) / len(panels)))
    if info is not None:
        ensure_layouts_preserving_walls(info)
        for story in info.stories:
            if story.name == story_name:
                hs_vals = [
                    info.get_bay_thickness_mm(story, ix, iy)
                    for ix in range(len(info.grid.x_spans_m))
                    for iy in range(len(info.grid.y_spans_m))
                    if info.get_bay_mode(story, ix, iy) != "Trống"
                ]
                if hs_vals:
                    return int(round(sum(hs_vals) / len(hs_vals)))
                return int(info.preliminary.slab_h_mm)
    return settings.default_slab_h_mm


def get_story_columns_detailed(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    results: ProjectResults,
    settings: BOQSettings,
) -> List[Dict[str, Any]]:
    """
    Trả về danh sách chi tiết TỪNG cột của tầng s_idx (đồng bộ tiết diện giật cấp Tab 1
    và cốt thép thiết kế riêng từng trục từ Bước 4).
    """
    ensure_layouts_preserving_walls(info)
    fallback = get_story_column_spec(story.name, results, settings)
    by_col_id = {c.get("col_id"): c for c in results.column_results if c.get("story_name") == story.name}
    by_axis = {c.get("axis_label"): c for c in results.column_results if c.get("story_name") == story.name and c.get("axis_label")}

    out: List[Dict[str, Any]] = []
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                continue
            cid = make_column_full_id(xl, yl, s_idx)
            matched = by_col_id.get(cid) or by_axis.get(ax)

            b_info, h_info = info.get_oriented_column_section_mm(story, ax, story_index=s_idx)
            if matched is not None:
                b_mm = int(matched.get("b_mm", b_info))
                h_mm = int(matched.get("h_mm", h_info))
                rebar_cnt = int(matched.get("rebar_count", fallback["rebar_count"])) or 4
                rebar_d = int(matched.get("rebar_diam_mm", fallback["rebar_diam_mm"])) or 16
                stir_lbl = matched.get("stirrup_label", fallback["stirrup_label"])
                from_des = True
            else:
                b_mm, h_mm = int(b_info), int(h_info)
                rebar_cnt = fallback["rebar_count"]
                rebar_d = fallback["rebar_diam_mm"]
                stir_lbl = fallback["stirrup_label"]
                from_des = False

            out.append(
                {
                    "col_id": cid,
                    "axis_id": ax,
                    "b_mm": b_mm,
                    "h_mm": h_mm,
                    "rebar_count": rebar_cnt,
                    "rebar_diam_mm": rebar_d,
                    "stirrup_label": stir_lbl,
                    "from_design": from_des,
                }
            )
    return out


def get_story_beams_detailed(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    results: ProjectResults,
    settings: BOQSettings,
) -> List[Dict[str, Any]]:
    """
    Trả về danh sách chi tiết TOÀN BỘ đoạn dầm đang bật (DC + DD + DP, loại bỏ dầm active=False)
    của tầng s_idx kèm chiều dài thông thủy (đã trừ giao cột/dầm) và thép thiết kế riêng từng đoạn.
    """
    ensure_layouts_preserving_walls(info)
    fallback = get_story_beam_spec(story.name, results, settings)
    cols = get_story_columns_detailed(info, story, s_idx, results, settings)
    col_by_ax = {c["axis_id"]: c for c in cols}
    res_by_id = {b.get("beam_id"): b for b in results.beam_results if b.get("story_name") == story.name}

    x_labels = info.grid.x_labels
    y_labels = info.grid.y_labels
    sup_beam_w_m = info.preliminary.main_beam_b_mm / 1000.0

    out: List[Dict[str, Any]] = []
    for bm in story.beams:
        if not bm.active:
            continue
        span_m = float(bm.length_m)
        if span_m <= 1e-4:
            continue

        full_id = make_beam_full_id(bm.label, s_idx)
        matched = res_by_id.get(full_id)

        b_mm = int(matched.get("b_mm", bm.b_mm)) if matched else int(bm.b_mm)
        h_mm = int(matched.get("h_mm", bm.h_mm)) if matched else int(bm.h_mm)

        # Tính chiều dài thông thủy trừ giao cột 2 đầu (dầm lưới) hoặc trừ dầm đỡ 2 đầu (dầm phụ DP)
        deduct_m = 0.0
        if not bm.is_secondary:
            parts = bm.beam_id.split("-")
            if len(parts) == 3 and parts[0] in ("BX", "BY"):
                axis_lbl = parts[1]
                try:
                    sp_idx = int(parts[2])
                except ValueError:
                    sp_idx = -1
                if parts[0] == "BX" and 0 <= sp_idx < len(x_labels) - 1:
                    ax_i = make_column_axis_id(x_labels[sp_idx], axis_lbl)
                    ax_j = make_column_axis_id(x_labels[sp_idx + 1], axis_lbl)
                    ci = col_by_ax.get(ax_i)
                    cj = col_by_ax.get(ax_j)
                    deduct_m = 0.5 * ((ci["h_mm"] if ci else info.preliminary.col_h_mm) + (cj["h_mm"] if cj else info.preliminary.col_h_mm)) / 1000.0
                elif parts[0] == "BY" and 0 <= sp_idx < len(y_labels) - 1:
                    ax_i = make_column_axis_id(axis_lbl, y_labels[sp_idx])
                    ax_j = make_column_axis_id(axis_lbl, y_labels[sp_idx + 1])
                    ci = col_by_ax.get(ax_i)
                    cj = col_by_ax.get(ax_j)
                    deduct_m = 0.5 * ((ci["b_mm"] if ci else info.preliminary.col_b_mm) + (cj["b_mm"] if cj else info.preliminary.col_b_mm)) / 1000.0
        else:
            deduct_m = sup_beam_w_m

        net_len_m = max(0.0, span_m - deduct_m)

        if matched is not None:
            top_l = matched.get("top_left", {})
            top_r = matched.get("top_right", {})
            bot_m = matched.get("bot_mid", {})
            sh = matched.get("shear", {})
            rebar_info = {
                "top_main_n": int(top_l.get("main_count", 2)) or 2,
                "top_main_d": int(top_l.get("main_diam_mm", 16)) or 16,
                "top_add_n": int(max(top_l.get("add_count", 0), top_r.get("add_count", 0))),
                "top_add_d": int(max(top_l.get("add_diam_mm", 0), top_r.get("add_diam_mm", 0))),
                "bot_main_n": int(bot_m.get("main_count", 2)) or 2,
                "bot_main_d": int(bot_m.get("main_diam_mm", 16)) or 16,
                "bot_add_n": int(bot_m.get("add_count", 0)),
                "bot_add_d": int(bot_m.get("add_diam_mm", 0)),
                "stirrup_d": int(sh.get("diam_mm") or sh.get("stirrup_diam_mm") or 8) or 8,
                "stirrup_legs": int(sh.get("n_legs") or sh.get("legs") or 2) or 2,
                "s_sup_mm": int(sh.get("s_sup_mm") or sh.get("spacing_support_mm") or sh.get("s_support_mm") or 150) or 150,
                "s_mid_mm": int(sh.get("s_mid_mm") or sh.get("spacing_mid_mm") or sh.get("s_midspan_mm") or 200) or 200,
                "from_design": True,
            }
        elif bm.is_secondary:
            rebar_info = {
                "top_main_n": 2,
                "top_main_d": 14,
                "top_add_n": 0,
                "top_add_d": 0,
                "bot_main_n": 2,
                "bot_main_d": 14,
                "bot_add_n": 0,
                "bot_add_d": 0,
                "stirrup_d": 8,
                "stirrup_legs": 2,
                "s_sup_mm": 150,
                "s_mid_mm": 200,
                "from_design": False,
            }
        else:
            rebar_info = {
                "top_main_n": fallback["top_main_n"],
                "top_main_d": fallback["top_main_d"],
                "top_add_n": fallback["top_add_n"],
                "top_add_d": fallback["top_add_d"],
                "bot_main_n": fallback["bot_main_n"],
                "bot_main_d": fallback["bot_main_d"],
                "bot_add_n": fallback["bot_add_n"],
                "bot_add_d": fallback["bot_add_d"],
                "stirrup_d": fallback["stirrup_d"],
                "stirrup_legs": fallback["stirrup_legs"],
                "s_sup_mm": fallback["s_sup_mm"],
                "s_mid_mm": fallback["s_mid_mm"],
                "from_design": False,
            }

        out.append(
            {
                "beam_id": full_id,
                "raw_beam_id": bm.beam_id,
                "beam_type": bm.beam_type,
                "is_secondary": bool(bm.is_secondary),
                "span_m": span_m,
                "net_len_m": net_len_m,
                "b_mm": b_mm,
                "h_mm": h_mm,
                **rebar_info,
            }
        )
    return out


def get_story_slabs_detailed(
    info: ProjectInfo,
    story: StoryConfig,
    results: ProjectResults,
) -> Tuple[List[Dict[str, Any]], bool]:
    """
    Trả về (danh sách ô sàn + ban công của tầng, cờ from_design):
    - Nếu đã chạy Tab Sàn Bước 4: dùng trực tiếp danh sách thiết kế `results.slab_results`.
    - Nếu chưa chạy Bước 4: đọc chính xác các ô đang bật (bỏ qua ô Trống) + ban công trước/sau & chiều dày riêng từ Tab 1.
    """
    ensure_layouts_preserving_walls(info)
    _st_idx_d = next((i for i, st_c in enumerate(info.stories) if st_c is story or st_c.name == story.name), -1)
    designed = _resolve_designed_slab_results_for_story(info, _st_idx_d, story.name, results)
    if designed:
        return designed, True

    panels: List[Dict[str, Any]] = []
    pre_hs = int(info.preliminary.slab_h_mm)
    s_idx = next((i for i, st_c in enumerate(info.stories) if st_c is story or st_c.name == story.name), -1)
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            mode = info.get_bay_mode(story, ix, iy)
            sw_geom = (
                info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
                if s_idx >= 0
                else {
                    "is_full_opening": mode in ("Trống", "Cầu thang"),
                    "design_lx_m": float(lx),
                    "design_ly_m": float(ly),
                    "sw_area_m2": 0.0,
                    "opening_deducted_in_dims": False,
                    "unsubtracted_void_m2": 0.0,
                    "free_edges": [],
                }
            )
            if sw_geom["is_full_opening"] or mode in ("Trống", "Cầu thang"):
                continue
            panels.append(
                {
                    "panel_id": f"Bay-{ix}-{iy}",
                    "bay_key": f"{ix}-{iy}",
                    "story_name": story.name,
                    "lx_m": round(float(sw_geom["design_lx_m"]), 3),
                    "ly_m": round(float(sw_geom["design_ly_m"]), 3),
                    "thickness_mm": info.get_bay_thickness_mm(story, ix, iy),
                    "edge_condition": "4_ngam",
                    "stair_opening_area_m2": round(float(sw_geom["sw_area_m2"]), 3),
                    "opening_deducted_in_dims": bool(sw_geom["opening_deducted_in_dims"]),
                    "unsubtracted_void_m2": round(
                        float(sw_geom["unsubtracted_void_m2"])
                        + sum(
                            max(0.0, float(op.get("width_m", 0.0) or 0.0)) * max(0.0, float(op.get("length_m", 0.0) or 0.0))
                            for op in (getattr(story, "slab_openings", None) or [])
                            if isinstance(op, dict) and str(op.get("bay_key", "")) == f"{ix}-{iy}"
                        ),
                        3,
                    ),
                    "opening_free_edges": list(sw_geom["free_edges"]),
                }
            )
    if story.front_cantilever_m > 0:
        panels.append(
            {
                "panel_id": "BC-Truoc",
                "story_name": story.name,
                "lx_m": float(story.front_cantilever_m),
                "ly_m": float(info.grid.total_width_m),
                "thickness_mm": int(getattr(story, "front_cantilever_h_mm", pre_hs)),
                "edge_condition": "cong_xon",
            }
        )
    if story.rear_cantilever_m > 0:
        panels.append(
            {
                "panel_id": "BC-Sau",
                "story_name": story.name,
                "lx_m": float(story.rear_cantilever_m),
                "ly_m": float(info.grid.total_width_m),
                "thickness_mm": int(getattr(story, "rear_cantilever_h_mm", pre_hs)),
                "edge_condition": "cong_xon",
            }
        )
    for _sa, _ha, _pid in (
        ("left_cantilever_m", "left_cantilever_h_mm", "BC-Trai"),
        ("right_cantilever_m", "right_cantilever_h_mm", "BC-Phai"),
    ):
        _sv = float(getattr(story, _sa, 0.0) or 0.0)
        if _sv > 0.01:
            panels.append(
                {
                    "panel_id": _pid,
                    "story_name": story.name,
                    "lx_m": _sv,
                    "ly_m": float(info.grid.total_length_m),
                    "thickness_mm": int(getattr(story, _ha, pre_hs) or pre_hs),
                    "edge_condition": "cong_xon",
                }
            )
    return panels, False


def get_story_slab_unsubtracted_void_details(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    slabs_st: List[Dict[str, Any]],
) -> Tuple[float, float, float]:
    """
    Trả về (unsubtracted_void_area_m2, unsubtracted_void_vol_m3, total_stair_void_m2)
    đảm bảo CHỐNG TRỪ KÉP giữa Bước 4 và BOQ Bê tông/Ván khuôn:
    - Nếu kích thước lx_m×ly_m của ô sàn đã trừ lỗ thang (opening_deducted_in_dims=True),
      unsubtracted_void_area_m2 = 0.0 (chỉ giữ total_stair_void_m2 để hiển thị ghi chú).
    - Nếu lỗ thang khoét góc (chưa trừ vào lx_m×ly_m) hoặc dữ liệu cũ, trừ đúng phần chưa trừ
      với đúng chiều dày h_s của ô sàn chứa lỗ thang.
    """
    if not slabs_st or s_idx < 0 or s_idx >= len(info.stories):
        return 0.0, 0.0, 0.0

    has_meta = any("opening_deducted_in_dims" in p or "unsubtracted_void_m2" in p for p in slabs_st)
    if has_meta:
        void_area = 0.0
        void_vol = 0.0
        tot_sw = 0.0
        for p in slabs_st:
            tot_sw += float(p.get("stair_opening_area_m2", 0.0) or 0.0)
            uv = float(p.get("unsubtracted_void_m2", 0.0) or 0.0)
            if uv > 1e-6:
                void_area += uv
                void_vol += uv * (float(p.get("thickness_mm", info.preliminary.slab_h_mm)) / 1000.0)
        return round(void_area, 4), round(void_vol, 5), round(tot_sw, 4)

    # Fallback tương thích ngược cho dữ liệu slab_results cũ không có metadata lỗ mở
    if info.is_stairwell_on_story(s_idx) and not info.stairwell.full_bay:
        sw_g = info.analyze_bay_stairwell_geometry(s_idx, info.stairwell.bay_ix, info.stairwell.bay_iy)
        sw_area = float(sw_g["sw_area_m2"])
        if sw_area > 1e-6 and not sw_g["is_full_opening"]:
            h_bay_m = info.get_bay_thickness_mm(story, info.stairwell.bay_ix, info.stairwell.bay_iy) / 1000.0
            return round(sw_area, 4), round(sw_area * h_bay_m, 5), round(sw_area, 4)
    return 0.0, 0.0, 0.0


def get_story_slab_opening_free_edges(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
) -> List[Dict[str, Any]]:
    """Trả về danh sách các mép lỗ mở cầu thang cắt qua bản sàn cần gia cường 2Ø12 tại tầng s_idx."""
    if s_idx < 0 or s_idx >= len(info.stories):
        return []
    edges: List[Dict[str, Any]] = []
    for ix in range(len(info.grid.x_spans_m)):
        for iy in range(len(info.grid.y_spans_m)):
            sw_g = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
            if not sw_g["is_full_opening"] and sw_g["free_edges"]:
                for fe in sw_g["free_edges"]:
                    item = dict(fe)
                    item["bay_key"] = f"{ix}-{iy}"
                    edges.append(item)
    for op in (getattr(story, "slab_openings", None) or []):
        if not isinstance(op, dict):
            continue
        op_w = float(op.get("width_m", 0.0) or 0.0)
        op_l = float(op.get("length_m", 0.0) or 0.0)
        bk = str(op.get("bay_key", "") or "")
        if op_w > 0.05 and op_l > 0.05:
            edges.append({"axis": "X", "length_m": op_w, "bay_key": bk, "source": "slab_opening"})
            edges.append({"axis": "X", "length_m": op_w, "bay_key": bk, "source": "slab_opening"})
            edges.append({"axis": "Y", "length_m": op_l, "bay_key": bk, "source": "slab_opening"})
            edges.append({"axis": "Y", "length_m": op_l, "bay_key": bk, "source": "slab_opening"})
    return edges


def get_tie_beam_lengths(
    info: ProjectInfo,
    t1_cols: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Tính chính xác chiều dài tim và chiều dài thông thủy (trừ đúng giao cổ cột từng nhịp) của Đà kiềng:
    - Với Móng băng (chạy dọc phương Y): chỉ tính đà kiềng giằng theo phương X, không cộng trùng dầm móng băng phương Y.
    - Với Móng đơn / Móng cọc ép: tính đầy đủ lưới đà kiềng 2 phương X & Y.
    """
    col_by_ax = {c["axis_id"]: c for c in t1_cols}
    x_labels, y_labels = info.grid.x_labels, info.grid.y_labels
    def_b = info.preliminary.col_b_mm
    def_h = info.preliminary.col_h_mm

    center_x, net_x = 0.0, 0.0
    for yl in y_labels:
        for ix, sp_x in enumerate(info.grid.x_spans_m):
            ax_l = make_column_axis_id(x_labels[ix], yl)
            ax_r = make_column_axis_id(x_labels[ix + 1], yl)
            cl = col_by_ax.get(ax_l)
            cr = col_by_ax.get(ax_r)
            ded = 0.5 * ((cl["h_mm"] if cl else def_h) + (cr["h_mm"] if cr else def_h)) / 1000.0
            center_x += sp_x
            net_x += max(0.0, sp_x - ded)

    include_y = info.soil.foundation_type != "Móng băng"
    center_y, net_y = 0.0, 0.0
    if include_y:
        for xl in x_labels:
            for iy, sp_y in enumerate(info.grid.y_spans_m):
                ax_b = make_column_axis_id(xl, y_labels[iy])
                ax_t = make_column_axis_id(xl, y_labels[iy + 1])
                cb = col_by_ax.get(ax_b)
                ct = col_by_ax.get(ax_t)
                ded = 0.5 * ((cb["b_mm"] if cb else def_b) + (ct["b_mm"] if ct else def_b)) / 1000.0
                center_y += sp_y
                net_y += max(0.0, sp_y - ded)

    return {
        "center_len_m": round(center_x + center_y, 3),
        "net_len_m": round(net_x + net_y, 3),
        "center_x_m": round(center_x, 3),
        "center_y_m": round(center_y, 3),
        "include_y": include_y,
        "mode_note": (
            "2 phương X & Y (đã trừ giao cổ cột)"
            if include_y
            else "Chỉ phương X — giằng giữa các dải Móng băng phương Y (không trùng dầm móng)"
        ),
    }


def get_effective_foundations(info: ProjectInfo, results: ProjectResults) -> List[Dict[str, Any]]:
    """
    Trả về danh sách móng đã thiết kế ở Bước 4, hoặc tự dựng từ kích thước sơ bộ người dùng
    đã chốt tại Tab 1.6 (`info.foundation_prelim_dims`) nếu chưa chạy Bước 4.
    """
    if results.foundation_results:
        return results.foundation_results

    df = info.soil.foundation_depth_m
    ftype = info.soil.foundation_type
    _fnd_base_si = -1 if bool(getattr(getattr(info, "basement", None), "enabled", False)) else 0

    if ftype == "Móng băng":
        out = []
        for lbl in info.grid.x_labels:
            if hasattr(info, "is_column_active") and not any(
                info.is_column_active(make_column_axis_id(lbl, yl), story_index=_fnd_base_si)
                for yl in info.grid.y_labels
            ):
                continue
            f_id = make_foundation_id(ftype, lbl)
            saved = info.foundation_prelim_dims.get(f_id)
            b_m = round(saved[0] / 1000.0, 2) if (saved and len(saved) >= 2 and saved[0] >= 500) else 1.4
            h_m = round(saved[1] / 1000.0, 2) if (saved and len(saved) >= 2 and saved[1] >= 250) else 0.45
            out.append(
                {
                    "foundation_id": f_id,
                    "foundation_type": "Móng băng",
                    "L_m": round(info.grid.total_length_m + 0.4, 2),
                    "B_m": b_m,
                    "H_m": h_m,
                    "Df_m": df,
                    "beam_b_mm": 300,
                    "beam_h_mm": max(600, int(round(h_m * 1000.0)) + 200),
                    "pile_count": 0,
                    "pile_section_mm": 0,
                    "pile_length_m": 0.0,
                    "rebar_x_diam_mm": 12,
                    "rebar_x_spacing_mm": 150,
                    "rebar_y_diam_mm": 10,
                    "rebar_y_spacing_mm": 200,
                }
            )
        return out

    if ftype == "Móng cọc ép":
        d_p = max(0.20, info.soil.pile_section_mm / 1000.0)
        out = []
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=_fnd_base_si):
                    continue
                f_id = make_foundation_id(ftype, ax)
                saved = info.foundation_prelim_dims.get(f_id)
                n_piles = int(saved[0]) if (saved and len(saved) >= 2 and saved[0] >= 1) else 3
                h_m = round(saved[1] / 1000.0, 2) if (saved and len(saved) >= 2 and saved[1] >= 400) else 0.7
                if n_piles <= 2:
                    l_m, b_m = round(max(1.2, 4.6 * d_p), 2), round(max(0.8, 2.4 * d_p), 2)
                elif n_piles <= 4:
                    side = round(max(1.3, 4.8 * d_p), 2)
                    l_m, b_m = side, side
                else:
                    l_m, b_m = round(max(1.8, 6.8 * d_p), 2), round(max(1.4, 4.8 * d_p), 2)
                out.append(
                    {
                        "foundation_id": f_id,
                        "foundation_type": "Móng cọc ép",
                        "L_m": l_m,
                        "B_m": b_m,
                        "H_m": h_m,
                        "Df_m": df,
                        "beam_b_mm": 0,
                        "beam_h_mm": 0,
                        "pile_count": n_piles,
                        "pile_section_mm": info.soil.pile_section_mm,
                        "pile_length_m": float(getattr(info.soil, "pile_length_m", 12.0) or 12.0),
                        "rebar_x_diam_mm": 14,
                        "rebar_x_spacing_mm": 150,
                        "rebar_y_diam_mm": 14,
                        "rebar_y_spacing_mm": 150,
                    }
                )
        return out

    out = []
    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=_fnd_base_si):
                continue
            f_id = make_foundation_id(ftype, ax)
            saved = info.foundation_prelim_dims.get(f_id)
            b_m = round(saved[0] / 1000.0, 2) if (saved and len(saved) >= 2 and saved[0] >= 500) else 1.4
            l_m = round(saved[1] / 1000.0, 2) if (saved and len(saved) >= 2 and saved[1] >= 500) else 1.6
            out.append(
                {
                    "foundation_id": f_id,
                    "foundation_type": "Móng đơn",
                    "L_m": l_m,
                    "B_m": b_m,
                    "H_m": 0.45,
                    "Df_m": df,
                    "beam_b_mm": 0,
                    "beam_h_mm": 0,
                    "pile_count": 0,
                    "pile_section_mm": 0,
                    "pile_length_m": 0.0,
                    "rebar_x_diam_mm": 12,
                    "rebar_x_spacing_mm": 150,
                    "rebar_y_diam_mm": 12,
                    "rebar_y_spacing_mm": 150,
                }
            )
    return out


def apply_waste(net_qty: float, waste_pct: float) -> Tuple[float, float]:
    n = round(max(0.0, net_qty), 3)
    g = round(n * (1.0 + waste_pct / 100.0), 3)
    return n, g


def get_effective_neck_height_m(info: ProjectInfo, avg_H_found: float = 0.5) -> float:
    """Chiều cao đốt cột phần ngầm hiệu lực (m): Cột Tầng hầm (clear_height_m) khi bật hầm, hoặc Cổ móng khi không hầm."""
    bm = getattr(info, "basement", None)
    if bm is not None and bool(getattr(bm, "enabled", False)):
        if hasattr(info, "get_basement_elevations"):
            return max(1.8, round(float(info.get_basement_elevations().get("fem_sub_col_height_m", 2.40) or 2.40), 2))
        return max(1.8, round(float(getattr(bm, "clear_height_m", 2.40) or 2.40), 2))
    raw_neck = getattr(getattr(info, "soil", None), "foundation_neck_height_m", None)
    if raw_neck is not None:
        return max(0.0, round(float(raw_neck), 2))
    return max(0.3, round(float(info.soil.foundation_depth_m) - float(avg_H_found), 2))


def get_sub_columns_detailed(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings,
) -> Tuple[List[Dict[str, Any]], bool, str]:
    """
    Trích xuất danh sách chi tiết Cột Tầng hầm / Bán hầm (CH-...) khi bật hầm, hoặc Cổ móng (CM-...) khi không hầm.
    Trả về: (list_cols, is_basement, role_label).
    Ưu tiên tiết diện CH-... từ Tab 1 và cốt thép thực thiết kế từ results.neck_column_results Bước 4.
    """
    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    bm_lbl = ("Bán hầm" if str(getattr(bm, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if has_bm else "Cổ cột"

    t1_cols = (
        get_story_columns_detailed(info, info.stories[0], 0, results, settings)
        if info.stories
        else []
    )
    nk_res_map: Dict[str, Dict[str, Any]] = {}
    for nk in getattr(results, "neck_column_results", None) or []:
        ax_k = str(nk.get("axis_label", "") or "")
        if ax_k:
            nk_res_map[ax_k] = nk

    out: List[Dict[str, Any]] = []
    for c in t1_cols:
        ax = str(c["axis_id"])
        rec = dict(c)
        if has_bm and hasattr(info, "get_basement_column_section_mm"):
            cb, ch = info.get_basement_column_section_mm(ax)
            rec["b_mm"] = int(cb)
            rec["h_mm"] = int(ch)
        nk_r = nk_res_map.get(ax)
        if nk_r is not None:
            if has_bm and int(nk_r.get("b_mm", 0) or 0) > 0 and int(nk_r.get("h_mm", 0) or 0) > 0:
                rec["b_mm"] = int(nk_r["b_mm"])
                rec["h_mm"] = int(nk_r["h_mm"])
            nk_cnt = int(nk_r.get("rebar_count", 0) or 0)
            nk_d = int(nk_r.get("rebar_diam_mm", 0) or 0)
            if nk_cnt >= 4 and nk_d >= 12:
                rec["rebar_count"] = nk_cnt
                rec["rebar_diam_mm"] = nk_d
            if nk_r.get("stirrup_label"):
                rec["stirrup_label"] = str(nk_r["stirrup_label"])
        out.append(rec)
    return out, has_bm, bm_lbl


def get_substructure_boq_details(
    info: ProjectInfo,
    t1_cols: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Trích xuất chi tiết chiều dài, thể tích bê tông & diện tích ván khuôn 2 thành
    cho từng đoạn Giằng móng (active_tie_beams) và Đà kiềng (active_plinth_beams)
    đã khử trùng theo H_cổ từ substructure_v2.
    """
    soil_lay = getattr(getattr(info, "soil", None), "foundation_layout", None)
    if not isinstance(soil_lay, dict) or not isinstance(soil_lay.get("substructure_v2"), dict):
        return {"has_v2": False}

    from ui.components.p2_ground_loads import _nearest_grid_axis_id, resolve_substructure_for_project

    resolved = resolve_substructure_for_project(info)
    col_by_ax = {c["axis_id"]: c for c in t1_cols}
    def_b = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
    def_h = int(getattr(info.preliminary, "col_h_mm", 300) or 300)

    def _calc_group(segs: List[Any]) -> Dict[str, Any]:
        c_len = 0.0
        n_len = 0.0
        vol_m3 = 0.0
        fw_m2 = 0.0
        sec_set = set()
        detailed: List[Dict[str, Any]] = []
        for seg in segs:
            L_c = float(seg.length_m)
            b_mm = int(seg.b_mm)
            h_mm = int(seg.h_mm)
            ax1 = _nearest_grid_axis_id(info, seg.x1_m, seg.y1_m)
            ax2 = _nearest_grid_axis_id(info, seg.x2_m, seg.y2_m)
            c1 = col_by_ax.get(ax1)
            c2 = col_by_ax.get(ax2)
            if str(seg.axis_dir).upper() == "X":
                ded = 0.5 * ((c1["h_mm"] if c1 else def_h) + (c2["h_mm"] if c2 else def_h)) / 1000.0
            else:
                ded = 0.5 * ((c1["b_mm"] if c1 else def_b) + (c2["b_mm"] if c2 else def_b)) / 1000.0
            L_net = max(0.0, L_c - ded)
            c_len += L_c
            n_len += L_net
            vol_m3 += L_net * (b_mm / 1000.0) * (h_mm / 1000.0)
            fw_m2 += 2.0 * (h_mm / 1000.0) * L_net
            sec_set.add(f"{b_mm}×{h_mm}")
            detailed.append(
                {
                    "name": seg.name,
                    "axis_dir": str(seg.axis_dir).upper(),
                    "b_mm": b_mm,
                    "h_mm": h_mm,
                    "center_len_m": round(L_c, 3),
                    "net_len_m": round(L_net, 3),
                }
            )
        return {
            "count": len(segs),
            "center_len_m": round(c_len, 3),
            "net_len_m": round(n_len, 3),
            "concrete_m3": round(vol_m3, 4),
            "formwork_m2": round(fw_m2, 3),
            "sections": sorted(sec_set),
            "segments": detailed,
        }

    return {
        "has_v2": True,
        "neck_h_m": float(resolved.neck_column_height_m),
        "same_elevation": bool(resolved.same_elevation),
        "suppressed_plinth_count": len(resolved.suppressed_plinth_beams),
        "tie": _calc_group(resolved.active_tie_beams),
        "plinth": _calc_group(resolved.active_plinth_beams),
    }


def get_ground_slab_boq_details(info: ProjectInfo) -> Dict[str, Any]:
    """
    Trích xuất thông số bóc tách BOQ cho Sàn Tầng 1 (cốt ±0.000) từ ground_floor_slab.
    - Sàn BTCT trên đà kiềng (chịu lực): tính BTCT + ván khuôn đáy + cốt thép 2 lớp Ø10a150.
    - Sàn nền BTCT cấu tạo trên nền đầm chặt: tính BTCT + 0 m² ván khuôn đáy + 1 lớp Ø8a200.
    - Nền lát trên đất đầm chặt (không đổ BTCT): không cộng BTCT / ván khuôn / thép sàn.
    """
    bm_gs = getattr(info, "basement", None)
    has_bm_gs = bool(bm_gs is not None and getattr(bm_gs, "enabled", False))
    soil_lay = getattr(getattr(info, "soil", None), "foundation_layout", None)
    if not has_bm_gs and (not isinstance(soil_lay, dict) or not isinstance(soil_lay.get("ground_floor_slab"), dict)):
        return {"has_ground_slab": False}

    from ui.components.p1_ground_slab import GROUND_SLAB_SYSTEM_OPTIONS, get_or_sync_ground_slab

    gcfg = get_or_sync_ground_slab(info)
    sys_name = str(gcfg.get("system", GROUND_SLAB_SYSTEM_OPTIONS[0]))
    if sys_name == GROUND_SLAB_SYSTEM_OPTIONS[2]:
        return {
            "has_ground_slab": True,
            "has_concrete": False,
            "is_structural": False,
            "system": sys_name,
            "area_m2": 0.0,
            "concrete_m3": 0.0,
            "formwork_m2": 0.0,
            "active_bays": 0,
            "thicknesses_mm": [],
        }

    is_struct = (sys_name == GROUND_SLAB_SYSTEM_OPTIONS[0])
    bay_modes = gcfg.get("bay_modes") or {}
    bay_hs = gcfg.get("bay_thickness_mm") or {}
    def_h = int(gcfg.get("default_h_mm", 100) or 100)

    area_m2 = 0.0
    vol_m3 = 0.0
    active_bays = 0
    th_set = set()
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bk = f"{ix}-{iy}"
            if str(bay_modes.get(bk, "Sàn chính")) == "Trống":
                continue
            h_mm = int(bay_hs.get(bk, def_h) or def_h)
            a_bay = float(lx) * float(ly)
            area_m2 += a_bay
            vol_m3 += a_bay * (h_mm / 1000.0)
            active_bays += 1
            th_set.add(h_mm)

    return {
        "has_ground_slab": True,
        "has_concrete": active_bays > 0 and vol_m3 > 1e-6,
        "is_structural": is_struct,
        "system": sys_name,
        "area_m2": round(area_m2, 3),
        "concrete_m3": round(vol_m3, 4),
        "formwork_m2": round(area_m2, 3) if is_struct else 0.0,
        "active_bays": active_bays,
        "thicknesses_mm": sorted(th_set),
    }
