"""Kiểm thử hồi quy Đợt 41 (Chốt V1.0) — JSON round-trip Gió 2 nhà bên, khóa áp dụng Tab 6, 2D only_drawn kín, Ban công 4 phía + Giếng trời, Tường T1 SOLID & Thuyết minh Gió."""

from __future__ import annotations

import ast
from pathlib import Path

from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.p2_ground_loads import (
    _get_datum_wall_support_segments,
    _plot_ground_walls_plan_2d,
    apply_default_t1_wall_preset,
    get_or_sync_ground_wall_configs,
)
from utils.calc_notes import build_load_calc_memo
from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d
from utils.plotting_plans_story import plot_story_framing_plan
from utils.project_io import load_project_from_bytes, serialize_project_bytes

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot41_json_roundtrip_preserves_dual_neighbor_wind_fields():
    """Lưu & mở lại file JSON phải bảo toàn trọn vẹn H_trái, H_phải và phía che 1 bên của Gió Phương X."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.wind_side_exposure = "Liền kề 2 bên"
    info.wind_neighbor_height_m = 7.5
    info.wind_neighbor_left_height_m = 10.5
    info.wind_neighbor_right_height_m = 4.5
    info.wind_neighbor_one_side = "right"

    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.wind_neighbor_left_height_m == 10.5
    assert loaded.wind_neighbor_right_height_m == 4.5
    assert loaded.wind_neighbor_one_side == "right"


def test_dot41_overview_2d_only_drawn_is_airtight_and_supports_4_balconies_and_openings():
    """2D Tab 6 khi only_drawn=True không vẽ cấu kiện chưa vẽ ở ground & elevation; khi đã vẽ có đủ BC 4 phía & Giếng trời."""
    info = ProjectInfo()
    info.ensure_story_layouts()

    fig_g0 = plot_overview_plan_cad_2d(info, floor_key="ground", only_drawn=True)
    ann_g0 = " ".join(str(a.text or "") for a in fig_g0.layout.annotations)
    assert "C-1-A" not in ann_g0 and "S1-T1" not in ann_g0

    fig_e0 = plot_overview_elevation_cad_2d(info, cut_direction="X", only_drawn=True)
    s_max_x = float(info.grid.total_width_m)
    struct_traces = [
        tr for tr in fig_e0.data
        if getattr(tr, "fill", None) == "toself"
        and any(v is not None and float(v) <= s_max_x + 0.3 for v in (getattr(tr, "x", None) or []))
    ]
    assert struct_traces == [], "Elevation only_drawn=True không được vẽ khối cấu kiện nào trong vùng khung khi chưa vẽ"
    hover_all = " ".join(
        str(t)
        for tr in fig_e0.data
        for t in (getattr(tr, "text", None) or getattr(tr, "hovertext", None) or [])
        if t
    )
    assert not any(k in hover_all for k in ("Cột C", "Móng ", "DC", "DD"))

    st0 = info.stories[0]
    st0.front_cantilever_m = 1.1
    st0.rear_cantilever_m = 0.8
    st0.left_cantilever_m = 0.9
    st0.right_cantilever_m = 0.7
    st0.slab_openings = [{"label": "GIẾNG TRỜI 1", "x0_m": 1.0, "y0_m": 1.0, "x1_m": 2.0, "y1_m": 2.2}]
    info.slab_draw_confirmed["0"] = True

    fig_ov = plot_overview_plan_cad_2d(info, floor_key="story_0", only_drawn=True)
    ann_ov = " ".join(str(a.text or "") for a in fig_ov.layout.annotations)
    for tok in ("BC-Trước", "BC-Sau", "BC-Trái", "BC-Phải", "GIẾNG TRỜI 1"):
        assert tok in ann_ov, f"Thiếu '{tok}' trên plot_overview_plan_cad_2d"

    fig_st = plot_story_framing_plan(info, story_index=0, show_walls=False)
    ann_st = " ".join(str(a.text or "") for a in fig_st.layout.annotations)
    for tok in ("BC trái", "BC phải", "GIẾNG TRỜI 1"):
        assert tok in ann_st, f"Thiếu '{tok}' trên plot_story_framing_plan"


def test_dot41_ground_walls_plan_renders_solid_polygons():
    """Bản vẽ Tường Tầng 1 trên Đà kiềng/GM phải vẽ đoạn có tường dạng polygon SOLID đặc (fill='toself')."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    apply_default_t1_wall_preset(info, clear_all=False)
    segs = _get_datum_wall_support_segments(info)
    w_cfgs = get_or_sync_ground_wall_configs(info)
    fig = _plot_ground_walls_plan_2d(info, segs, w_cfgs, set(), dark_bg=True)
    solid_traces = [tr for tr in fig.data if getattr(tr, "fill", None) == "toself"]
    assert len(solid_traces) >= 2, "Tường Tầng 1 phải vẽ bằng polygon solid (fill='toself')"


def test_dot41_wind_memo_includes_dual_neighbor_context_and_tab6_apply_gate():
    """Thuyết minh gió ghi rõ H_trái / H_phải khi có che chắn Phương X; Tab 6 khóa áp dụng khi chưa đủ cấu kiện."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.wind_side_exposure = "Liền kề 2 bên"
    info.wind_neighbor_left_height_m = 9.0
    info.wind_neighbor_right_height_m = 5.0
    w_rows = calc_wind_loads_by_story(info, direction="X")
    memo = build_load_calc_memo(info, get_default_finishing_layers(), w_rows, wind_dir="X")
    assert "9.0" in memo and "5.0" in memo and "Liền kề 2 bên" in memo

    p1w_src = (REPO_ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")
    assert "evaluate_overview_apply_readiness(" in p1w_src
    assert "disabled=not ov_can_apply" in p1w_src
    assert "apply_overview_drawn_elements_to_project(" in p1w_src


def test_dot41_cleaned_step12_files_have_zero_unused_top_imports():
    """13 file Bước 1–2 & Hình học vừa dọn không còn top-level import thừa."""
    checked = [
        "ui/components/p1_body_subtabs.py",
        "ui/components/p1_input_workspace.py",
        "ui/components/p1_geotech_foundation.py",
        "ui/components/p2_slab_wall_tabs.py",
        "ui/components/p2_transfer_wind_tabs.py",
        "ui/components/p2_ground_loads.py",
        "ui/components/p2_pro_widgets.py",
        "ui/components/p2_basement_tab.py",
        "utils/overview_cad_2d.py",
        "utils/plotting_plans_story.py",
        "utils/calc_notes.py",
        "core/geometry/layout_resolver.py",
        "core/geometry/topology_validator.py",
    ]
    for rel in checked:
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=rel)
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
        }
        lines = src.splitlines()
        for node in tree.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            block = "\n".join(lines[node.lineno - 1 : (node.end_lineno or node.lineno)])
            if "noqa" in block:
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' còn sót ở {rel}:L{node.lineno}"
