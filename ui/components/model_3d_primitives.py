"""Primitives dựng hình học BIM 3D (Hex8, hộp, bản dốc, danh mục cấu kiện & tra cứu click)."""

from __future__ import annotations

from ui.components.model_3d_geom_helpers import (  # noqa: F401
    _BOX_TRIS,
    _BOX_EDGES,
)
from ui.components.model_3d_geom_helpers import (  # noqa: F401
    _append_hex8,
    _append_box,
    _make_ramp_verts,
    _append_ramp,
    _make_mesh_trace,
    _register_element,
    find_clicked_3d_element,
)
from ui.components.model_3d_scene import (  # noqa: F401
    _build_scene_core,
)

__all__ = [
    "_BOX_TRIS",
    "_BOX_EDGES",
    "_append_hex8",
    "_append_box",
    "_make_ramp_verts",
    "_append_ramp",
    "_make_mesh_trace",
    "_register_element",
    "find_clicked_3d_element",
    "_build_scene_core",
]
