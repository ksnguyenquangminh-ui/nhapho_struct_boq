"""Kiểm thử hồi quy Đợt 40 — Thuyết minh Tải sàn/Đặc biệt/Tường, Vẽ tường Solid đặc, Gió 2 nhà kế bên, Sơ đồ Gió kết hợp & Import Audit."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

from core.design.section_upsizer import apply_urban_wind_preset
from core.loads.wind_load import calc_wind_loads_by_story, resolve_neighbor_heights_m
from models.project_model import ProjectInfo, get_story_slab_level_name
from ui.components.p2_load_guides_and_wind_viz import plot_wind_context_and_distribution_diagram
from utils.plotting_plans_story import plot_story_framing_plan

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot40_wall_plan_renders_solid_filled_polygons():
    """Bản vẽ mặt bằng tường (show_walls=True) phải vẽ tường dạng polygon solid (fill='toself') phân biệt hẳn với dầm."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig = plot_story_framing_plan(info, story_index=0, show_walls=True, dark_bg=True)
    solid_wall_traces = [
        tr for tr in fig.data
        if "Tường" in str(getattr(tr, "name", "") or "") and getattr(tr, "fill", None) == "toself"
    ]
    assert solid_wall_traces, "Không tìm thấy trace tường tô solid (fill='toself') trên bản vẽ tường"


def test_dot40_asymmetric_left_right_neighbor_heights_wind_x():
    """Liền kề 2 bên hỗ trợ chiều cao nhà bên Trái và Phải độc lập; lấy bao bất lợi +X / -X; Phương Y giữ 100%."""
    info = ProjectInfo()
    info.ensure_story_layouts()

    wy_base = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="Y"))
    wx_base = sum(r.force_d_kN for r in calc_wind_loads_by_story(info, direction="X"))

    apply_urban_wind_preset(info, "terraced_2")
    hl, hr = resolve_neighbor_heights_m(info)
    assert hl > 0.0 and hr == hl

    info.wind_neighbor_left_height_m = 10.0
    info.wind_neighbor_right_height_m = 4.0
    assert resolve_neighbor_heights_m(info) == (10.0, 4.0)

    wx_asym = calc_wind_loads_by_story(info, direction="X")
    wy_asym = calc_wind_loads_by_story(info, direction="Y")
    assert sum(r.force_d_kN for r in wy_asym) == pytest.approx(wy_base, abs=1e-3)
    assert 0.0 < sum(r.force_d_kN for r in wx_asym) < wx_base
    assert any("T=10.0m / P=4.0m" in r.shielded_note for r in wx_asym)

    apply_urban_wind_preset(info, "independent")
    assert resolve_neighbor_heights_m(info) == (0.0, 0.0)


def test_dot40_combined_wind_context_and_distribution_figure_xy():
    """Bản vẽ gió kết hợp (Mặt bằng bối cảnh + Mặt đứng phân bố lực gió) hoạt động cho cả Phương X và Phương Y."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    apply_urban_wind_preset(info, "terraced_2")
    info.wind_neighbor_left_height_m = 9.0
    info.wind_neighbor_right_height_m = 5.5

    for wdir in ("Y", "X"):
        w_rows = calc_wind_loads_by_story(info, direction=wdir)
        entries = [
            (f"{get_story_slab_level_name(info.stories, i)}", get_story_slab_level_name(info.stories, i), r)
            for i, r in enumerate(w_rows)
        ]
        fig = plot_wind_context_and_distribution_diagram(info, entries, wind_dir=wdir, dark_bg=True)
        assert fig is not None and len(fig.data) >= 3
        ann_texts = " ".join(str(a.text or "") for a in fig.layout.annotations)
        assert "NHÀ CHÍNH" in ann_texts
        assert "kN" in ann_texts


def test_dot40_step2_ui_has_guides_and_replaces_old_wind_bar():
    """Giao diện Bước 2 gắn đủ 3 thuyết minh (Tải sàn, Đặc biệt, Tường), vá preset gió và bỏ biểu đồ bar rời."""
    sw_src = (REPO_ROOT / "ui/components/p2_slab_wall_tabs.py").read_text(encoding="utf-8")
    assert "render_slab_load_guide_and_live_table(" in sw_src
    assert "render_special_load_guide(" in sw_src
    assert "render_wall_load_guide(" in sw_src

    tw_src = (REPO_ROOT / "ui/components/p2_transfer_wind_tabs.py").read_text(encoding="utf-8")
    assert "p2_wind_ctx_rev_" in tw_src
    assert "p2_wind_nb_hl_" in tw_src and "p2_wind_nb_hr_" in tw_src
    assert "plot_wind_context_and_distribution_diagram(" in tw_src
    assert "wind_bar_{ver}" not in tw_src


def test_dot40_zero_broken_internal_imports_across_repo():
    """Quét AST toàn bộ câu lệnh from ... import ... nội bộ (kể cả trong thân hàm) bảo đảm 0 ImportError ẩn."""
    internal_pkgs = ("config", "core", "exporters", "models", "ui", "utils")
    mod_cache = {}
    broken = []
    for pyf in sorted(REPO_ROOT.rglob("*.py")):
        if any(part in ("venv", ".venv", "__pycache__", ".git", "tests") for part in pyf.parts):
            continue
        rel = pyf.relative_to(REPO_ROOT).as_posix()
        tree = ast.parse(pyf.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or not node.module or node.level != 0:
                continue
            if node.module.split(".")[0] not in internal_pkgs:
                continue
            mod = mod_cache.get(node.module)
            if mod is None:
                mod = importlib.import_module(node.module)
                mod_cache[node.module] = mod
            for alias in node.names:
                if alias.name == "*" or hasattr(mod, alias.name):
                    continue
                try:
                    importlib.import_module(f"{node.module}.{alias.name}")
                except Exception:
                    broken.append(f"{rel}:L{node.lineno} -> '{alias.name}' not in '{node.module}'")
    assert broken == [], f"Phát hiện lỗi ImportError nội bộ ẩn: {broken}"
