"""Kiểm thử hồi quy Đợt 111: Đồng bộ tuyệt đối hình học Cột–Dầm–Sàn–Tường–Phần ngầm–3D–FEM 2D/3D–DXF khi đổi nhịp lưới."""

from __future__ import annotations

from pathlib import Path

from core.analysis.space_frame_setup import _prepare_space_frame_3d_context
from core.cad.plan_detailing_specs import build_beam_plan_spec
from core.geometry.aux_cad_sync import build_story_wall_cad_payload
from core.geometry.beam_cad_sync import build_plinth_beam_cad_payload, build_story_beam_cad_payload
from core.geometry.layout_resolver import (
    BEAM_POS_EDGE,
    BEAM_POS_INNER,
    COLUMN_ROLE_EDGE,
    COLUMN_ROLE_INNER,
    resolve_beam_placement,
    sync_column_layout_with_grid,
    sync_story_column_layout,
)
from core.geometry.slab_cad_sync import build_story_slab_cad_payload
from core.geometry.unified_cad_scene import build_unified_level_scene
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config
from ui.components.model_3d_scene import _build_scene_core

ROOT = Path(__file__).resolve().parent.parent


def test_dot111_grid_resize_zero_drift_across_all_cad_tabs_3d_fem_and_dxf() -> None:
    # 1. Khởi tạo dự án mặc định 1 nhịp X=[4.5], đồng bộ đầy đủ cột, dầm, phần ngầm
    info = ProjectInfo()
    info.ensure_story_layouts()
    sync_column_layout_with_grid(info, mutate=True)
    sync_story_column_layout(info, 0, mutate=True)
    get_or_sync_substructure_config(info)

    # 2. Mở rộng lưới sang 2 nhịp X=[3.0, 3.0] -> Trục 2 (x=3.0m) chuyển từ biên phải thành TRỤC GIỮA
    info.grid.x_spans_m = [3.0, 3.0]
    info.ensure_story_layouts(force_reset=False)
    info.use_eccentric_fem_coords = True

    # 2a. Cột trên trục giữa 2: 2-B..D phải đồng tâm (dx=0, dy=0), 2-A & 2-E chỉ ép Y (dx=0)
    cmap0 = sync_story_column_layout(info, 0, mutate=True)
    assert cmap0["2-B"]["role"] == COLUMN_ROLE_INNER
    assert cmap0["2-B"]["edge_x"] == 0 and cmap0["2-B"]["edge_y"] == 0
    assert cmap0["2-A"]["role"] == COLUMN_ROLE_EDGE and cmap0["2-A"]["edge_x"] == 0 and cmap0["2-A"]["edge_y"] == 1
    assert cmap0["2-E"]["role"] == COLUMN_ROLE_EDGE and cmap0["2-E"]["edge_x"] == 0 and cmap0["2-E"]["edge_y"] == -1

    # 2b. Dầm thân trục 2: phải tự về Dầm giữa & eff_x == 3.0000m trên TẤT CẢ các Tab CAD
    pl_bm = build_story_beam_cad_payload(info, 0, "Tầng 1", [], {}, locked=False)
    pl_sl = build_story_slab_cad_payload(info, 0, "Tầng 1", [], {}, locked=False)
    pl_wl = build_story_wall_cad_payload(info, 0, "Tầng 1", locked=False)
    sc_ov = build_unified_level_scene(info, 0, mode="overview")

    ax2_bm = [b for b in pl_bm["beams"] if abs(b["x1_m"] - 3.0) < 1e-3 and abs(b["x2_m"] - 3.0) < 1e-3]
    ax2_sl = [b for b in pl_sl["support_beams"] if abs(b.get("x1_raw_m", b["x1_m"]) - 3.0) < 1e-3 and abs(b.get("x2_raw_m", b["x2_m"]) - 3.0) < 1e-3]
    ax2_wl = [b for b in pl_wl["support_beams"] if abs(b.get("x1_raw_m", b["x1_m"]) - 3.0) < 1e-3 and abs(b.get("x2_raw_m", b["x2_m"]) - 3.0) < 1e-3]
    ax2_ov = [b for b in sc_ov["scene_layers"]["beams"] if abs(b.get("x1_raw_m", b["x1_m"]) - 3.0) < 1e-3 and abs(b.get("x2_raw_m", b["x2_m"]) - 3.0) < 1e-3]
    assert len(ax2_bm) == len(ax2_sl) == len(ax2_wl) == len(ax2_ov) >= 4
    for b in ax2_bm:
        assert b["position_role"] == BEAM_POS_INNER
        assert abs(b["x1_eff_m"] - 3.0) < 1e-6 and abs(b["x2_eff_m"] - 3.0) < 1e-6
    for lst in (ax2_sl, ax2_ov):
        for b in lst:
            assert b["position_role"] == BEAM_POS_INNER
            assert abs(b["x1_m"] - 3.0) < 1e-6 and abs(b["x2_m"] - 3.0) < 1e-6
    for b in ax2_wl:
        if "position_role" in b:
            assert b["position_role"] == BEAM_POS_INNER
        assert abs(b["x1_m"] - 3.0) < 1e-6 and abs(b["x2_m"] - 3.0) < 1e-6

    # 2c. Đà kiềng & Sàn Tầng 1 cốt ±0.000: trục 2 đồng tâm tuyệt đối
    pl_dk = build_plinth_beam_cad_payload(info, locked=False)
    pl_sl_g = build_story_slab_cad_payload(info, -1, "Sàn Tầng 1", [], {}, locked=False)
    ax2_dk = [b for b in pl_dk["beams"] if abs(b["x1_m"] - 3.0) < 1e-3 and abs(b["x2_m"] - 3.0) < 1e-3]
    ax2_sl_g = [b for b in pl_sl_g["support_beams"] if abs(b.get("x1_raw_m", b["x1_m"]) - 3.0) < 1e-3 and abs(b.get("x2_raw_m", b["x2_m"]) - 3.0) < 1e-3]
    assert len(ax2_dk) >= 4 and len(ax2_sl_g) >= 4
    for b in ax2_dk:
        assert b["position_role"] == BEAM_POS_INNER and abs(b["x1_eff_m"] - 3.0) < 1e-6
    for b in ax2_sl_g:
        assert b["position_role"] == BEAM_POS_INNER and abs(b["x1_m"] - 3.0) < 1e-6

    # 2d. Bảo vệ cấp lõi resolve_beam_placement kể cả khi caller truyền nhầm BEAM_POS_EDGE cho dầm giữa
    pl_guard = resolve_beam_placement(info, 3.0, 0.0, 3.0, 4.2, b_mm=200, position_role=BEAM_POS_EDGE)
    assert pl_guard["position_role"] == BEAM_POS_INNER and abs(pl_guard["dx_off_m"]) < 1e-6

    # 2e. Xuất bản vẽ DXF: dầm trục 2 phải cân đúng x=3000mm (x0=2900, x1=3100 với b=200)
    dxf_spec = build_beam_plan_spec(info, story_index=0)
    dxf_ax2 = [bm for bm in dxf_spec.beams if bm.orientation == "Y" and abs(0.5 * (bm.x0_mm + bm.x1_mm) - 3000.0) < 150.0]
    assert len(dxf_ax2) >= 4
    for bm in dxf_ax2:
        assert abs(0.5 * (bm.x0_mm + bm.x1_mm) - 3000.0) < 1e-3

    # 2f. Mô hình 3D SSOT: dầm trục 2 trong catalog 3D có tâm X = 3.000m
    _, cat_3d, _ = _build_scene_core(info, dark_bg=True)
    bm3d_ax2 = [
        el for el in cat_3d
        if el.get("group") == "beam" and abs(0.5 * (el["bbox"][0] + el["bbox"][3]) - 3.0) < 0.15
        and (el["bbox"][4] - el["bbox"][1]) > 1.0
    ]
    assert len(bm3d_ax2) >= 4
    for el in bm3d_ax2:
        assert abs(0.5 * (el["bbox"][0] + el["bbox"][3]) - 3.0) < 1e-3

    # 2g. FEM 3D Rigid Offset: dầm & cột giữa trên trục 2 không mang lệch tâm X giả, dầm biên trục 1 vẫn có Rigid Offset
    ctx_3d = _prepare_space_frame_3d_context(info, include_wind=False)
    node_by_id = ctx_3d.get("node_by_id") or {
        n.id: n for n in (ctx_3d.get("solve_nodes") or ctx_3d.get("nodes") or [])
    }
    members_3d = ctx_3d.get("solve_members") or ctx_3d.get("members") or []
    assert int(ctx_3d.get("ecc_3d_applied_count") or 0) > 0

    ax2_fem_beams = [
        m for m in members_3d
        if m.member_type == "beam"
        and abs(node_by_id[m.node_i].x_m - 3.0) < 1e-3
        and abs(node_by_id[m.node_j].x_m - 3.0) < 1e-3
    ]
    assert len(ax2_fem_beams) >= 4
    for m in ax2_fem_beams:
        assert abs(m.ecc_i_m[0]) < 1e-5 and abs(m.ecc_j_m[0]) < 1e-5

    max_y = float(info.grid.total_length_m)
    ax2_inner_cols = [
        m for m in members_3d
        if m.member_type == "column"
        and abs(node_by_id[m.node_i].x_m - 3.0) < 1e-3
        and 0.1 < node_by_id[m.node_i].y_m < (max_y - 0.1)
    ]
    assert len(ax2_inner_cols) >= 3
    for m in ax2_inner_cols:
        assert abs(m.ecc_i_m[0]) < 1e-5 and abs(m.ecc_i_m[1]) < 1e-5

    ax1_edge_beams = [
        m for m in members_3d
        if m.member_type == "beam"
        and str(m.id).startswith("DD-1")
        and abs(node_by_id[m.node_i].x_m - node_by_id[m.node_j].x_m) < 1e-3
        and node_by_id[m.node_i].x_m < 0.5
    ]
    assert len(ax1_edge_beams) >= 4
    for m in ax1_edge_beams:
        phys_x = node_by_id[m.node_i].x_m + m.ecc_i_m[0]
        assert abs(phys_x - (m.b_mm / 2000.0)) < 1e-4

    # 3. Thu gọn lưới ngược về 1 nhịp X=[4.5] -> Trục 2 phải tự quay lại thành Dầm biên & ép biên đúng!
    info.grid.x_spans_m = [4.5]
    info.ensure_story_layouts(force_reset=False)
    pl_bm_shrunk = build_story_beam_cad_payload(info, 0, "Tầng 1", [], {}, locked=False)
    ax2_shrunk = [b for b in pl_bm_shrunk["beams"] if abs(b["x1_m"] - 4.5) < 1e-3 and abs(b["x2_m"] - 4.5) < 1e-3]
    assert len(ax2_shrunk) >= 4
    for b in ax2_shrunk:
        assert b["position_role"] == BEAM_POS_EDGE
        assert abs(b["x1_eff_m"] - (4.5 - b["b_mm"] / 2000.0)) < 1e-4


def test_dot111_frontend_unified_ref_beam_renderer_and_boundary_guard() -> None:
    lbm = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    lsl = (ROOT / "ui/components/struct_cad_editor/frontend/layer_slabs.js").read_text(encoding="utf-8")
    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    uni = (ROOT / "ui/components/struct_cad_editor/frontend/layer_unified_scene.js").read_text(encoding="utf-8")

    assert "const tolEdge = 1e-3;" in lbm
    assert "drawRefBeamsSVG: _drawRefBeams" in uni and "drawRefColumnsSVG: _drawRefColumns" in uni
    assert "StructUnifiedScene.drawRefBeamsSVG" in lsl and "StructUnifiedScene.drawRefColumnsSVG" in lsl
    assert "StructUnifiedScene.drawRefBeamsSVG" in laux and "StructUnifiedScene.drawRefColumnsSVG" in laux
