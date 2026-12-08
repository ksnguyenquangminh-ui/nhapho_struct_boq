"""Lõi khóa cache & bộ đệm thuần Python (functools.lru_cache) cho FEM 2D/3D nhánh Nhà Thép.

Tầng core/ không phụ thuộc Streamlit (bộ đệm tầng giao diện được đặt tại ui/steel_cache.py).
"""

from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Dict, Tuple

from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_fem import run_zamil_fem_analysis
from models.project_model import ProjectInfo


def _steel_cache_key_json(info: ProjectInfo, submode: str) -> str:
    """Sinh chuỗi JSON khóa chuẩn chỉ chứa các tham số ảnh hưởng tới bài toán FEM 2D/3D Nhà Thép."""
    d = info.to_dict()
    payload = {
        "submode": submode,
        "location": d.get("location"),
        "wind_zone": d.get("wind_zone"),
        "terrain_category": d.get("terrain_category"),
        "building_grade": d.get("building_grade"),
        "building_grade_mode": d.get("building_grade_mode"),
        "steel_cfg": d.get("steel_zamil") if submode == "zamil" else d.get("steel_townhouse"),
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)


def solve_zamil_from_key_json(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Giải tuần tự FEM 2D & 3D Khung Zamil từ chuỗi khóa JSON thuần (không phụ thuộc UI)."""
    raw = json.loads(key_json)
    info = ProjectInfo.from_dict(
        {
            "location": raw["location"],
            "wind_zone": raw["wind_zone"],
            "terrain_category": raw["terrain_category"],
            "building_grade": raw["building_grade"],
            "building_grade_mode": raw["building_grade_mode"],
            "steel_zamil": raw["steel_cfg"],
        }
    )
    fem_2d = run_zamil_fem_analysis(info, info.steel_zamil)
    fem_3d = run_zamil_space_frame_3d(info, info.steel_zamil, fem_2d=fem_2d)
    return fem_2d, fem_3d


def solve_townhouse_from_key_json(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Giải tuần tự FEM 2D & 3D Nhà phố Khung thép từ chuỗi khóa JSON thuần (không phụ thuộc UI)."""
    raw = json.loads(key_json)
    info = ProjectInfo.from_dict(
        {
            "location": raw["location"],
            "wind_zone": raw["wind_zone"],
            "terrain_category": raw["terrain_category"],
            "building_grade": raw["building_grade"],
            "building_grade_mode": raw["building_grade_mode"],
            "steel_townhouse": raw["steel_cfg"],
        }
    )
    fem_2d = run_steel_townhouse_fem(info, info.steel_townhouse)
    fem_3d = run_steel_townhouse_space_frame_3d(info, info.steel_townhouse, fem_2d=fem_2d)
    return fem_2d, fem_3d


@lru_cache(maxsize=16)
def _cached_solve_zamil(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    return solve_zamil_from_key_json(key_json)


@lru_cache(maxsize=16)
def _cached_solve_townhouse(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    return solve_townhouse_from_key_json(key_json)


def clear_steel_core_cache() -> None:
    """Xóa bộ đệm lru_cache thuần Python của nhánh Nhà Thép."""
    _cached_solve_zamil.cache_clear()
    _cached_solve_townhouse.cache_clear()


def get_cached_zamil_analysis(info: ProjectInfo) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Trả về (fem_2d, fem_3d) Khung Zamil từ lru_cache thuần Python (0 cảnh báo Streamlit runtime)."""
    return _cached_solve_zamil(_steel_cache_key_json(info, "zamil"))


def get_cached_townhouse_analysis(info: ProjectInfo) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Trả về (fem_2d, fem_3d) Nhà phố Khung thép từ lru_cache thuần Python (0 cảnh báo Streamlit runtime)."""
    return _cached_solve_townhouse(_steel_cache_key_json(info, "townhouse"))
