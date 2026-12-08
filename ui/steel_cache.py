"""Bộ đệm tầng UI (@st.cache_data) cho lõi phân tích FEM 2D & 3D nhánh Nhà Thép."""

from __future__ import annotations

from typing import Any, Dict, Tuple

import streamlit as st

from core.steel.steel_cache import (
    _steel_cache_key_json,
    solve_townhouse_from_key_json,
    solve_zamil_from_key_json,
)
from models.project_model import ProjectInfo


@st.cache_data(show_spinner=False, max_entries=16)
def _ui_cached_solve_zamil(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    return solve_zamil_from_key_json(key_json)


@st.cache_data(show_spinner=False, max_entries=16)
def _ui_cached_solve_townhouse(key_json: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    return solve_townhouse_from_key_json(key_json)


def clear_steel_ui_cache() -> None:
    """Xóa bộ đệm @st.cache_data của nhánh Nhà Thép ở tầng UI."""
    _ui_cached_solve_zamil.clear()
    _ui_cached_solve_townhouse.clear()


def get_cached_zamil_analysis(info: ProjectInfo) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Trả về (fem_2d, fem_3d) Khung Zamil qua @st.cache_data ở tầng UI."""
    return _ui_cached_solve_zamil(_steel_cache_key_json(info, "zamil"))


def get_cached_townhouse_analysis(info: ProjectInfo) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Trả về (fem_2d, fem_3d) Nhà phố Khung thép qua @st.cache_data ở tầng UI."""
    return _ui_cached_solve_townhouse(_steel_cache_key_json(info, "townhouse"))
