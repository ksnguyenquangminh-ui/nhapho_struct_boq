"""Kiểm thử hồi quy Đợt 98:
1. Dầm console & dầm môi ban công (BCBM-*) không bị kẹp tụt về lưới trục khi ensure_story_layouts() chạy & quay lại Tab 2. Dầm.
2. Dầm console căn phẳng mép ngoài trùng khít dầm biên phía trong (không nhảy ra ngoài biên), dầm môi phẳng ranh ngoài ban công.
3. Lệnh DIM AutoCAD (D + Enter) & 3 lớp Dim mặc định (Chi tiết - Trục - Tổng) tích hợp đồng bộ trên Cột, Dầm, Sàn.
"""

from __future__ import annotations

from pathlib import Path

from core.geometry.beam_cad_sync import build_story_beam_cad_payload
from core.geometry.layout_resolver import resolve_beam_placement
from core.geometry.slab_cad_sync import (
    BALCONY_BEAM_PREFIX,
    apply_story_slab_cad_commit,
    build_story_slab_cad_payload,
)
from models.project_model import ProjectInfo, StoryBeam

ROOT = Path(__file__).resolve().parent.parent


def test_dot98_balcony_beams_survive_ensure_story_layouts_and_align_flush_with_perimeter() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}
    W = round(float(info.grid.total_width_m), 3)
    L = round(float(info.grid.total_length_m), 3)

    pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    panels = list(pl["panels"])
    for p in panels:
        if p["bay_key"] == "BC-FRONT":
            p["active"] = True
            p["cantilever_m"] = 1.2
            p["bc_start_m"] = 0.0
            p["bc_length_m"] = W
            p["has_console_beams"] = True
            p["console_b_mm"] = 200
            p["console_h_mm"] = 350
            p["has_edge_beam"] = True
            p["edge_b_mm"] = 150
            p["edge_h_mm"] = 250
        elif p["bay_key"] == "BC-REAR":
            p["active"] = True
            p["cantilever_m"] = 1.0
            p["bc_start_m"] = 0.0
            p["bc_length_m"] = W
            p["has_console_beams"] = True
            p["console_b_mm"] = 200
            p["console_h_mm"] = 350
            p["has_edge_beam"] = True
            p["edge_b_mm"] = 150
            p["edge_h_mm"] = 250

    res = apply_story_slab_cad_commit(info, 0, panels, [], [], draft, lock_after_commit=True)
    assert res["balcony_beams_count"] == 0
    # Đợt 104A: Dầm console & dầm môi được vẽ độc lập ở Tab 2. Dầm và phải sống sót qua ensure_story_layouts()
    info.stories[0].beams.extend(
        [
            StoryBeam(f"{BALCONY_BEAM_PREFIX}Tr-C1", "DCX-Tr1", "Dầm console", 0.10, 0.0, 0.10, -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam(f"{BALCONY_BEAM_PREFIX}Tr-C2", "DCX-Tr2", "Dầm console", round(W - 0.10, 3), 0.0, round(W - 0.10, 3), -1.20, 200, 350, True, True, "Dầm giữa", end_release="cantilever"),
            StoryBeam(f"{BALCONY_BEAM_PREFIX}Tr-EDGE", "DM-Tr", "Dầm môi", 0.0, -1.125, W, -1.125, 150, 250, True, True, "Dầm giữa", end_release="pin_pin"),
            StoryBeam(f"{BALCONY_BEAM_PREFIX}S-EDGE", "DM-S", "Dầm môi", 0.0, round(L + 0.925, 3), W, round(L + 0.925, 3), 150, 250, True, True, "Dầm giữa", end_release="pin_pin"),
        ]
    )

    info.ensure_story_layouts()

    bm_pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    bcbms = {b["beam_id"]: b for b in bm_pl["beams"] if b["beam_id"].startswith(BALCONY_BEAM_PREFIX)}
    assert len(bcbms) == 4, "Dầm console/môi vẽ ở Tab 2. Dầm không được bị mất khi chạy ensure_story_layouts()"

    dcx_tr1 = bcbms["BCBM-Tr-C1"]
    dcx_tr2 = bcbms["BCBM-Tr-C2"]
    dm_tr = bcbms["BCBM-Tr-EDGE"]
    assert abs(dcx_tr1["x1_eff_m"] - 0.10) < 1e-3 and abs(dcx_tr1["x2_eff_m"] - 0.10) < 1e-3
    assert abs(dcx_tr1["y1_eff_m"] - 0.0) < 1e-3 and abs(dcx_tr1["y2_eff_m"] - (-1.20)) < 1e-3
    assert abs(dcx_tr2["x1_eff_m"] - (W - 0.10)) < 1e-3
    assert abs(dm_tr["y1_eff_m"] - (-1.125)) < 1e-3 and abs(dm_tr["y2_eff_m"] - (-1.125)) < 1e-3
    assert abs(dm_tr["length_m"] - W) < 1e-2

    pl_c1 = resolve_beam_placement(info, dcx_tr1["x1_m"], dcx_tr1["y1_m"], dcx_tr1["x2_m"], dcx_tr1["y2_m"], dcx_tr1["b_mm"], dcx_tr1["position_role"], is_secondary=True)
    pl_edge = resolve_beam_placement(info, dm_tr["x1_m"], dm_tr["y1_m"], dm_tr["x2_m"], dm_tr["y2_m"], dm_tr["b_mm"], dm_tr["position_role"], is_secondary=True)
    assert pl_c1["bbox_2d"][0] >= -1e-3 and pl_c1["bbox_2d"][2] <= W + 1e-3
    assert pl_edge["bbox_2d"][1] >= -1.20 - 1e-3 and pl_edge["bbox_2d"][3] <= 0.0 + 1e-3

    dm_s = bcbms["BCBM-S-EDGE"]
    assert abs(dm_s["y1_eff_m"] - (L + 0.925)) < 1e-3


def test_dot98_frontend_has_3layer_dims_and_autocad_d_enter_dim_tool() -> None:
    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    col_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_columns.js").read_text(encoding="utf-8")
    beam_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    slab_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")

    for tok in ("computeBeamRectBBox", "computePlanExtents", "renderGridAnd3LayerDimsSVG", "computeUserDimGeometry", "renderUserDimsSVG", "cad-dim-3layer", "user-dim-node", "if (includeUserDims)", 'bid.endsWith("-EDGE")'):
        assert tok in osnap_js, f"Thiếu '{tok}' trong cad_osnap_tools.js"
    assert "isBcBmForDim" in beam_js, "layer_beams.js phải bỏ hộp auto-dim lệch b/2 trên dầm ban công BCBM-*"

    for name, src in (("layer_columns.js", col_js), ("layer_beams.js", beam_js), ("layer_slabs.js", slab_js)):
        assert "renderGridAnd3LayerDimsSVG" in src, f"{name} chưa dùng 3 lớp Dim"
        assert "renderUserDimsSVG" in src, f"{name} chưa vẽ Dim tay AutoCAD"

    assert "const halfCb = (cbMm / 1000.0) * 0.5;" not in slab_js
    assert "const halfEb = Math.min(" not in slab_js

    for tok in ("btnToolDim", "3 Lớp Dim", 'state.cmdBuffer = kLow.toUpperCase()', 'cmd === "D"', 'state.tool === "dim"', "renderUserDimInspector", "computePlanExtents"):
        assert tok in index_html, f"Thiếu '{tok}' trong index.html"
