"""Kiểm thử hồi quy Đợt 38 — Đồng bộ Bước 5 (BOQ & BBS 11.7m): 4 ban công, lỗ mở, hầm W×L, công-xôn & Code Hygiene."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from core.boq import (
    BOQSettings,
    get_effective_foundations,
    get_story_slab_opening_free_edges,
)
from core.boq.formwork_boq import calc_formwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from core.design.basement_design import design_basement_system
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo, get_story_slab_level_name, make_column_axis_id
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot38_formwork_includes_bc_left_right_and_opening_edges():
    """Ván khuôn sàn phải cộng đủ thành biên cho BC-LEFT, BC-RIGHT và thành lỗ mở giếng trời."""
    info_base = ProjectInfo()
    info_base.ensure_story_layouts()
    fw_base = calc_formwork_boq(info_base, ProjectResults(), BOQSettings())
    lvl1 = get_story_slab_level_name(info_base.stories, 1)
    tot_base = sum(it.net_qty for it in fw_base if it.story_name == lvl1 and "Đáy sàn" in it.element_name)

    info_side = ProjectInfo()
    info_side.ensure_story_layouts()
    st1 = info_side.stories[1]
    st1.left_cantilever_m, st1.left_cantilever_h_mm = 1.0, 140
    st1.right_cantilever_m, st1.right_cantilever_h_mm = 0.8, 130
    fw_side = calc_formwork_boq(info_side, ProjectResults(), BOQSettings())
    tot_side = sum(it.net_qty for it in fw_side if it.story_name == lvl1 and "Đáy sàn" in it.element_name)

    # Diện tích đáy 2 BC hông + thành biên 2 BC hông
    L_tot = info_side.grid.total_length_m
    expected_bottom = (1.0 + 0.8) * L_tot
    expected_edges = (2.0 * 1.0 + L_tot) * 0.14 + (2.0 * 0.8 + L_tot) * 0.13
    assert (tot_side - tot_base) == pytest.approx(expected_bottom + expected_edges, abs=0.05)

    # Thêm lỗ mở 1.2 x 1.5 m -> trừ 1.80 m² đáy nhưng cộng thành bo 2*(1.2+1.5)*h_sàn
    info_op = ProjectInfo()
    info_op.ensure_story_layouts()
    info_op.stories[1].slab_openings = [{"bay_key": "0-0", "width_m": 1.2, "length_m": 1.5, "label": "Giếng trời"}]
    fw_op = calc_formwork_boq(info_op, ProjectResults(), BOQSettings())
    tot_op = sum(it.net_qty for it in fw_op if it.story_name == lvl1 and "Đáy sàn" in it.element_name)
    h_s = info_op.preliminary.slab_h_mm / 1000.0
    expected_delta_op = -1.2 * 1.5 + 2.0 * (1.2 + 1.5) * h_s
    assert (tot_op - tot_base) == pytest.approx(expected_delta_op, abs=0.05)


def test_dot38_effective_foundations_respect_story_index():
    """get_effective_foundations phải lọc theo story_index chân móng (0 hoặc -1 khi có hầm)."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    # Tắt 1 cột chỉ ở tầng trên cùng -> móng vẫn đủ toàn bộ trục
    mid_ax = make_column_axis_id(info.grid.x_labels[0], info.grid.y_labels[1])
    info.stories[-1].column_layout[mid_ax] = {"active": False}
    fnds = get_effective_foundations(info, ProjectResults())
    assert len(fnds) == len(info.grid.x_labels) * len(info.grid.y_labels)

    # Bật Tầng hầm và tắt riêng 1 cột ở tầng hầm (-1) -> móng giảm đúng 1 vị trí
    info_bm = ProjectInfo()
    info_bm.basement.enabled = True
    info_bm.ensure_story_layouts()
    info_bm.basement.column_layout[mid_ax] = {"active": False}
    fnds_bm = get_effective_foundations(info_bm, ProjectResults())
    assert len(fnds_bm) == len(info_bm.grid.x_labels) * len(info_bm.grid.y_labels) - 1


def test_dot38_slab_openings_add_trimmer_edges_and_rebar():
    """Lỗ mở giếng trời (slab_openings) phải sinh 4 cạnh gia cường 2Ø12 trong BOQ cốt thép."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    edges_0 = get_story_slab_opening_free_edges(info, info.stories[1], 1)

    info.stories[1].slab_openings = [{"bay_key": "0-0", "width_m": 1.2, "length_m": 1.5, "label": "Giếng trời"}]
    edges_1 = get_story_slab_opening_free_edges(info, info.stories[1], 1)
    assert len(edges_1) == len(edges_0) + 4
    op_edges = [e for e in edges_1 if e.get("source") == "slab_opening"]
    assert round(sum(float(e["length_m"]) for e in op_edges), 2) == pytest.approx(2.0 * (1.2 + 1.5), abs=0.01)


def test_dot38_cantilever_beam_bbs_anchors_back_1_5_Lcs():
    """Dầm công-xôn trong BBS 11.7m phải gắn nhãn [Dầm công-xôn] và neo ngược thép trên >= 1.5 L_cs."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    results = ProjectResults()
    results.beam_results = [
        {
            "beam_id": "DCS-T2",
            "story_name": info.stories[1].name,
            "axis_label": "Trục 1",
            "b_mm": 200,
            "h_mm": 400,
            "span_m": 2.0,
            "effective_span_m": 2.0,
            "is_cantilever": True,
            "topology_role": "cantilever",
            "is_continuous": False,
            "top_left": {"main_count": 3, "main_diam_mm": 18, "add_count": 2, "add_diam_mm": 16},
            "bot_mid": {"main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0},
            "top_right": {"main_count": 3, "main_diam_mm": 18, "add_count": 0, "add_diam_mm": 0},
            "shear": {"label": "Ø8a100/150", "diam_mm": 8, "s_sup_mm": 100, "s_mid_mm": 150, "n_legs": 2},
        }
    ]
    marks = generate_project_bbs_items(info, results)
    cant_marks = [m for m in marks if "[Dầm công-xôn]" in str(m.element_name)]
    assert len(cant_marks) >= 4
    top_main = next(m for m in cant_marks if "neo ngược ≥1.5L_cs" in str(m.position_note) and m.diameter_mm == 18)
    # 2000mm vươn + 1.5*2000mm neo ngược = 5000mm đoạn thẳng + 2 móc
    assert float(top_main.bar_length_m) >= 5.0


def test_dot38_basement_bbs_and_boq_rebar_match_grid_footprint():
    """Thép vách/đáy hầm trong BBS 11.7m và BOQ phải cắt theo biên W × L (không cộng dư +2*tw)."""
    info = ProjectInfo()
    info.basement.enabled = True
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    info.ensure_story_layouts()
    bm_res = design_basement_system(info)
    results = ProjectResults()
    results.aux_results = [bm_res.to_dict()]

    marks = generate_project_bbs_items(info, results)
    w_mm = int(round(info.grid.total_width_m * 1000))
    slab_w = next(m for m in marks if "Thép bản đáy phương W" in str(m.position_note))
    # Đoạn thẳng a = W - 80mm, móc 2*220mm => cắt = (W - 80 + 440)/1000 (nhỏ hơn W + 2*tw + 440 cũ)
    expected_max_m = (w_mm + 400) / 1000.0
    assert float(slab_w.bar_length_m) <= expected_max_m + 0.05

    rb_items, _ = calc_rebar_boq(info, results, BOQSettings())
    assert any("Bán hầm" in it.element_name or "Tầng hầm" in it.element_name for it in rb_items)


def test_dot38_step5_code_hygiene_no_unused_imports():
    """bbs_cost_sync.py, grouping_and_sync.py, p5_boq.py phải sạch import thừa."""
    targets = [
        REPO_ROOT / "core/boq/bbs_cost_sync.py",
        REPO_ROOT / "core/boq/grouping_and_sync.py",
        REPO_ROOT / "ui/pages/p5_boq.py",
    ]
    for path in targets:
        src = path.read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src, filename=str(path))
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        unused = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for al in node.names:
                    nm = al.asname or al.name.split(".")[0]
                    if nm not in used and "noqa: F401" not in lines[node.lineno - 1]:
                        unused.append((node.lineno, nm))
            elif isinstance(node, ast.ImportFrom):
                if node.module == "__future__":
                    continue
                for al in node.names:
                    if al.name == "*":
                        continue
                    nm = al.asname or al.name
                    if nm not in used:
                        aln = getattr(al, "lineno", node.lineno)
                        if "noqa: F401" not in lines[aln - 1] and "noqa: F401" not in lines[node.lineno - 1]:
                            unused.append((aln, nm))
        assert unused == [], f"{path.name} còn import thừa: {unused}"
