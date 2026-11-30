"""tests/test_phase3_layered_drawings.py"""

from models.substructure_model import (
    SubstructureBeamConfig,
    apply_tie_direction_preset,
    resolve_substructure_beams,
)
from utils.layered_plan_2d import (
    plot_layered_story_plan,
    plot_substructure_cad_tcvn,
)


def _sample_story_data():
    x_spans = [4.0, 4.5]
    y_spans = [4.5]
    columns = [
        {"name": "C1", "x_m": 0.0, "y_m": 0.0, "b_mm": 200, "h_mm": 300},
        {"name": "C2", "x_m": 4.0, "y_m": 0.0, "b_mm": 200, "h_mm": 350},
    ]
    beams = [
        {"name": "D1", "x1_m": 0.0, "y1_m": 0.0, "x2_m": 4.0, "y2_m": 0.0, "b_mm": 200, "h_mm": 350},
        {"name": "D2", "x1_m": 4.0, "y1_m": 0.0, "x2_m": 8.5, "y2_m": 0.0, "b_mm": 200, "h_mm": 400},
    ]
    slabs = [
        {"name": "S1", "x0_m": 0.0, "y0_m": 0.0, "x1_m": 4.0, "y1_m": 4.5, "thickness_mm": 120},
        {"name": "S2", "x0_m": 4.0, "y0_m": 0.0, "x1_m": 8.5, "y1_m": 4.5, "thickness_mm": 120},
    ]
    stair = {
        "name": "THANG-2VE",
        "x0_m": 4.2,
        "y0_m": 0.2,
        "x1_m": 6.8,
        "y1_m": 2.4,
        "thickness_mm": 120,
        "num_steps": 21,
        "flight_width_mm": 1000,
    }
    return x_spans, y_spans, columns, beams, slabs, stair


def _annotation_texts(fig) -> str:
    return " | ".join(str(a.text) for a in fig.layout.annotations)


def _trace_layers(fig) -> set:
    return {
        t.meta.get("layer")
        for t in fig.data
        if isinstance(t.meta, dict) and "layer" in t.meta
    }


def test_strict_layer_separation_for_four_story_tabs():
    x_spans, y_spans, columns, beams, slabs, stair = _sample_story_data()

    # 1. Tab Cột: chỉ có cột & lưới trục
    fig_col = plot_layered_story_plan("column_only", x_spans, y_spans, columns, beams, slabs, stair)
    txt_col = _annotation_texts(fig_col)
    assert "C1" in txt_col and "200x300" in txt_col
    assert "D1" not in txt_col and "S1" not in txt_col and "THANG-2VE" not in txt_col

    # 2. Tab Dầm: chỉ có dầm & kích thước dầm
    fig_beam = plot_layered_story_plan("beam_only", x_spans, y_spans, columns, beams, slabs, stair)
    txt_beam = _annotation_texts(fig_beam)
    assert "D1" in txt_beam and "200x350" in txt_beam
    assert "C1" not in txt_beam and "S1" not in txt_beam and "THANG-2VE" not in txt_beam

    # 3. Tab Sàn: chỉ có ô sàn & bề dày
    fig_slab = plot_layered_story_plan("slab_only", x_spans, y_spans, columns, beams, slabs, stair)
    txt_slab = _annotation_texts(fig_slab)
    assert "S1" in txt_slab and "h=120" in txt_slab
    assert "C1" not in txt_slab and "D1" not in txt_slab and "THANG-2VE" not in txt_slab

    # 4. Tab Cầu thang: vẫn vẽ khung dầm/sàn mờ định vị nhưng KHÔNG ghi nhãn dầm/sàn
    fig_stair = plot_layered_story_plan("stair_only", x_spans, y_spans, columns, beams, slabs, stair)
    txt_stair = _annotation_texts(fig_stair)
    layers_stair = _trace_layers(fig_stair)
    assert "context_beam" in layers_stair and "context_slab" in layers_stair
    assert ("THANG-2VE" in txt_stair or "Thang 2 vế" in txt_stair) and "21 bậc" in txt_stair
    assert "D1" not in txt_stair and "S1" not in txt_stair and "C1" not in txt_stair


def test_substructure_cad_drawing_respects_neck_height_zero_dedup():
    x_spans = [4.0, 4.5]
    y_spans = [4.5]
    cfg = SubstructureBeamConfig(tie_direction_mode="X")
    apply_tie_direction_preset(cfg, "X", x_spans, y_spans)

    foundations = [
        {"name": "M1", "x_m": 0.0, "y_m": 0.0, "bx_m": 1.4, "by_m": 1.4, "type": "single"},
        {"name": "M2", "x_m": 4.0, "y_m": 0.0, "bx_m": 1.6, "by_m": 1.6, "type": "pile"},
    ]

    # Cổ cột = 1.2m -> Có cả 4 Giằng móng (X) và 7 Đà kiềng (X+Y)
    res_neck = resolve_substructure_beams(cfg, neck_column_height_m=1.2, level1_z_m=0.0)
    fig_neck = plot_substructure_cad_tcvn(x_spans, y_spans, res_neck, foundations=foundations)
    tie_traces_1 = [t for t in fig_neck.data if isinstance(t.meta, dict) and t.meta.get("layer") == "tie_beam"]
    plinth_traces_1 = [t for t in fig_neck.data if isinstance(t.meta, dict) and t.meta.get("layer") == "plinth_beam"]
    assert len(tie_traces_1) == 4
    assert len(plinth_traces_1) == 7
    assert "-1.200" in _annotation_texts(fig_neck)

    # Cổ cột = 0.0m -> Tự động loại 4 đà kiềng phương X, chỉ còn 3 đà kiềng phương Y trên bản vẽ CAD
    res_zero = resolve_substructure_beams(cfg, neck_column_height_m=0.0, level1_z_m=0.0)
    fig_zero = plot_substructure_cad_tcvn(x_spans, y_spans, res_zero, foundations=foundations)
    tie_traces_2 = [t for t in fig_zero.data if isinstance(t.meta, dict) and t.meta.get("layer") == "tie_beam"]
    plinth_traces_2 = [t for t in fig_zero.data if isinstance(t.meta, dict) and t.meta.get("layer") == "plinth_beam"]
    assert len(tie_traces_2) == 4
    assert len(plinth_traces_2) == 3
    assert "Đã loại 4 đà kiềng trùng giằng móng" in _annotation_texts(fig_zero)
