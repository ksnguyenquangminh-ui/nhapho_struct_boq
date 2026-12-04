"""Kiểm thử Đợt 27: Vá 3 lỗi sau Đợt 26, nâng cấp Tab 1 (xoay cột, nhịp vượt dầm, BC 4 phía, lỗ mở) & đóng gọn mọi thuyết minh."""

import ast
from pathlib import Path

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.design.stair_design import design_staircase
from core.geometry.layout_resolver import (
    get_effective_continuous_beam_span_m,
    resolve_column_placement,
)
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import GridSystem, ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams
from ui.components.foundation_plan_2d import ensure_foundation_layout
from ui.components.p1_substructure_tab import _build_cad_foundations_from_layout
from utils.calc_notes import build_beam_span_and_cantilever_memo, build_column_eccentric_layout_memo
from utils.layered_plan_substructure import plot_substructure_elevation_2d
from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d

ROOT = Path(__file__).resolve().parent.parent


def test_substructure_elevation_keeps_edge_and_corner_foundations():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    layout = ensure_foundation_layout(info)
    fnds_cad, _, _ = _build_cad_foundations_from_layout(info, layout)
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=1.0)

    fig_ex = plot_substructure_elevation_2d(
        info.grid.x_spans_m, info.grid.y_spans_m, resolved, fnds_cad,
        cut_direction="X", cut_axis_label="A",
        x_labels=info.grid.x_labels, y_labels=info.grid.y_labels,
    )
    fnd_traces = [tr for tr in fig_ex.data if isinstance(tr.meta, dict) and tr.meta.get("layer") == "foundation"]
    assert len(fnd_traces) == 2


def test_column_rotation_90_explicit_edge_and_bridged_beam_prelim():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.column_layout["1-A"]["orientation_deg"] = 90
    pl = resolve_column_placement(info, "1-A", b_mm=200, h_mm=300, use_eccentric=True)
    assert abs(pl["dim_x_m"] - 0.20) < 1e-4 and abs(pl["dim_y_m"] - 0.30) < 1e-4
    assert pl["x0_m"] == 0.0 and pl["y0_m"] == 0.0

    info.column_layout["2-B"]["active"] = False
    bm_b0 = next(b for b in info.stories[0].beams if b.beam_id == "BX-B-0")
    eff_l, is_br = get_effective_continuous_beam_span_m(info, bm_b0)
    assert is_br is True and abs(eff_l - 8.0) < 1e-3

    rep = calc_preliminary_sizing(info)
    el_b0 = next(el for el in rep.detailed_elements if el.uid == "BEAM:0:BX-B-0")
    assert "Vượt nhịp" in el_b0.auto_input_summary
    assert el_b0.rec_h_mm >= 700

    assert "TCVN 5574:2018" in build_column_eccentric_layout_memo(info)
    assert "vượt nhịp" in build_beam_span_and_cantilever_memo(info).lower()


def test_4side_balconies_opening_winder_options_and_ecc_3d_short_span():
    layers = get_default_finishing_layers()
    info = ProjectInfo(grid=GridSystem(x_spans_m=[1.6, 3.4], y_spans_m=[3.8, 3.8]))
    info.stories = info.stories[:2]
    info.stories[-1].is_roof = True
    info.use_eccentric_fem_coords = True
    info.ensure_story_layouts()
    info.stories[0].left_cantilever_m = 1.2
    info.stories[0].right_cantilever_m = 1.0
    info.stories[0].slab_openings = [{"bay_key": "1-0", "width_m": 1.0, "length_m": 1.2, "name": "GT-1"}]

    area_s0 = info.get_story_area_m2(info.stories[0])
    assert abs(area_s0 - 53.52) < 0.05

    st_r = design_staircase(
        "TH-1", "Tầng 1", 3.6, 21, 260.0, 1.0, 1.0, 3.6, 140,
        "B25", "CB300-V", "CB400-V", "CB240-T",
        stair_type_code="3_ve_chu_U_1cn_chia_bac",
        winder_landing_pos="Trên",
        winder_steps_per_landing=3,
    )
    assert "CN Trên" in st_r.step_detail_note and "3 bậc chéo" in st_r.step_detail_note

    info.elevator.enabled = True
    info.elevator.inside_stair_u3 = False
    info.elevator.bay_ix = 1
    info.elevator.bay_iy = 0
    info.elevator.anchor = "Phải"
    ev_r = info.get_elevator_rect_in_bay(0)
    assert ev_r is not None and abs(ev_r[2] - 4.90) < 0.05

    res2d = analyze_full_building(info, finishing_layers=layers)
    res3d = analyze_full_building_3d(info, finishing_layers=layers, res2d_ref=res2d)
    assert res3d.space_frame_summary["max_equilibrium_err_kN"] < 1.0

    fig_w = plot_overview_plan_cad_2d(info, floor_key="story_0", dark_bg=False)
    fig_e = plot_overview_elevation_cad_2d(info, cut_direction="X", axis_label="A", dark_bg=False)
    assert fig_w.layout.paper_bgcolor == "#FFFFFF"
    assert fig_e.layout.paper_bgcolor == "#FFFFFF"


def test_all_memo_expanders_in_ui_are_collapsed_by_default():
    memo_kws = ("thuyết minh", "hướng dẫn", "bảng tra", "giải thích", "cơ sở lý thuyết", "quy trình", "sổ tay")
    offenders = []
    for py_p in sorted((ROOT / "ui").rglob("*.py")):
        tree = ast.parse(py_p.read_text(encoding="utf-8"), filename=str(py_p))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "expander" and node.args:
                t_parts = [sub.value for sub in ast.walk(node.args[0]) if isinstance(sub, ast.Constant) and isinstance(sub.value, str)]
                if not any(kw in " ".join(t_parts).lower() for kw in memo_kws):
                    continue
                for kw in node.keywords:
                    if kw.arg == "expanded" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        offenders.append(f"{py_p.relative_to(ROOT).as_posix()}:L{node.lineno}")
    assert offenders == [], f"Cac expander thuyet minh van dang expanded=True: {offenders}"
