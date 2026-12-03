"""Bộ sinh Bảng Thống Kê Thép chi tiết theo số hiệu (SH1, SH2...) đồng bộ 100% với Bước 4 (Facade tương thích ngược)."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from core.rebar_bbs_cutting import (
    STANDARD_BAR_LENGTH_M,
    RebarMarkItem,
    calc_developed_length_mm,
)
from core.rebar_bbs_cutting_export import (
    export_bbs_cutting_excel_bytes,
    plot_cutting_patterns_chart,
)
from core.rebar_bbs_substructure import (
    _append_substructure_bbs_items,
    _extract_n_diam,
    _is_top_story,
    _story_height_mm,
    _with_lap_40d,
)
from core.rebar_bbs_superstructure import _append_superstructure_and_aux_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)

__all__ = [
    "STANDARD_BAR_LENGTH_M",
    "_with_lap_40d",
    "_extract_n_diam",
    "_is_top_story",
    "_story_height_mm",
    "generate_project_bbs_items",
    "plot_cutting_patterns_chart",
    "export_bbs_cutting_excel_bytes",
]


def generate_project_bbs_items(
    info: ProjectInfo,
    results: ProjectResults,
    tie_beam_b_mm: int = 200,
    tie_beam_h_mm: int = 350,
    tie_beam_d_mm: int = 16,
    num_lintels_per_floor: int = 4,
) -> List[RebarMarkItem]:
    """
    Sinh toàn bộ danh sách thanh thép chi tiết theo số hiệu (SH1, SH2...) cho toàn công trình.
    Tự động đọc trực tiếp phương án hiệu lực (ưu tiên thép người dùng chọn, chưa chọn lấy mặc định).
    """
    items: List[RebarMarkItem] = []
    seq = 1
    g_main = info.materials.main_rebar_grade
    g_slab = info.materials.slab_rebar_grade
    g_stir = info.materials.stirrup_rebar_grade

    def _add(
        group: str,
        elem: str,
        pos: str,
        d_mm: int,
        shape: str,
        dims: Dict[str, int],
        bars_per_el: int,
        el_count: int = 1,
        src: str = "🤖 Mặc định",
        grade: Optional[str] = None,
    ) -> None:
        nonlocal seq
        if bars_per_el <= 0 or el_count <= 0:
            return
        d_i = max(6, int(d_mm))
        steel_g = grade or (g_stir if d_i <= 8 else g_main)
        l_dev = calc_developed_length_mm(shape, dims, d_i)
        items.append(
            RebarMarkItem(
                mark=f"SH{seq}",
                component_group=group,
                element_name=elem,
                position_note=pos,
                diameter_mm=d_i,
                shape_code=shape,
                dims_mm=dims,
                bar_length_mm=l_dev,
                bars_per_element=int(bars_per_el),
                element_count=int(el_count),
                source_tag=src,
                steel_grade=steel_g,
            )
        )
        seq += 1

    ground_col_map: Dict[str, Tuple[int, int, str]] = {}
    ground_story = info.stories[0].name if info.stories else ""
    for c in results.column_results:
        if c.get("story_name") == ground_story:
            ax = str(c.get("axis_label", "")).strip()
            if ax:
                ground_col_map[ax] = (
                    int(c.get("rebar_count", 4)),
                    int(c.get("rebar_diam_mm", 16)),
                    str(c.get("rebar_source", "🤖 Mặc định")),
                )

    _append_substructure_bbs_items(
        info=info,
        results=results,
        _add=_add,
        ground_col_map=ground_col_map,
        ground_story=ground_story,
        g_main=g_main,
        g_slab=g_slab,
        g_stir=g_stir,
        tie_beam_b_mm=tie_beam_b_mm,
        tie_beam_h_mm=tie_beam_h_mm,
        tie_beam_d_mm=tie_beam_d_mm,
        logger=logger,
    )
    _append_superstructure_and_aux_bbs_items(
        info=info,
        results=results,
        _add=_add,
        g_main=g_main,
        g_slab=g_slab,
        g_stir=g_stir,
        logger=logger,
        num_lintels_per_floor=num_lintels_per_floor,
    )
    return items
