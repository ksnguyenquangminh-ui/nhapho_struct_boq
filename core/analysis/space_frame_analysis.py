"""Phân tích Khung không gian 3D toàn công trình (Facade tương thích ngược — 6 DOF/nút + Sàn cứng Diaphragm)."""

from __future__ import annotations

from typing import List, Optional

from core.analysis.building_analysis import FullBuildingAnalysis
from core.analysis.space_frame_setup import (  # noqa: F401
    _extract_beam_loads_from_2d,
    _prepare_space_frame_3d_context,
    _scale_pts,
)
from core.analysis.space_frame_solver_runner import _solve_space_frame_3d_and_envelopes
from core.loads.dead_live_load import SlabLayer
from models.project_model import ProjectInfo


def analyze_full_building_3d(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
    include_wind: bool = True,
    use_wall_layout: bool = True,
    rigid_diaphragm: bool = True,
    res2d_ref: Optional[FullBuildingAnalysis] = None,
    include_seismic: bool = False,
) -> FullBuildingAnalysis:
    """Phân tích toàn bộ hệ kết cấu bằng mô hình FEM Khung không gian 3D (6 bậc tự do/nút)."""
    ctx = _prepare_space_frame_3d_context(
        info=info,
        finishing_layers=finishing_layers,
        include_wind=include_wind,
        use_wall_layout=use_wall_layout,
        rigid_diaphragm=rigid_diaphragm,
        res2d_ref=res2d_ref,
        include_seismic=include_seismic,
    )
    return _solve_space_frame_3d_and_envelopes(ctx)


__all__ = [
    "_scale_pts",
    "_extract_beam_loads_from_2d",
    "analyze_full_building_3d",
]
