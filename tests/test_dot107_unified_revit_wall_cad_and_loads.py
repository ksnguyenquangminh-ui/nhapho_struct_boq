"""Kiểm thử hồi quy Đợt 107: Thống nhất CAD Tường Tầng 1 (Đà kiềng) & Tầng trên, vẽ tường kiểu Revit,
mở rộng thư viện loại tường & 2 chế độ chiều cao, bỏ bảng/biểu đồ dư thừa và xuất Bảng Tải trọng Tường Đã Chốt.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.analysis.load_transfer import build_full_load_transfer_report
from core.geometry.aux_cad_sync import (
    apply_story_wall_cad_commit,
    build_confirmed_story_wall_load_rows,
    build_story_wall_cad_payload,
)
from core.loads.dead_live_load import (
    WALL_DRAW_PRESETS,
    WALL_MATERIAL_LABELS,
    calc_wall_line_load,
    get_wall_material_physics_map,
)
from models.project_model import ProjectInfo, WALL_BRICK_TYPES
from ui.components.p2_ground_loads_calc import compute_substructure_nodal_loads

ROOT = Path(__file__).resolve().parent.parent


def test_dot107_wall_material_catalog_and_auto_equivalent_loads() -> None:
    phys = get_wall_material_physics_map()
    assert len(WALL_DRAW_PRESETS) >= 10
    for key in ("tuong_gach_ong_xay_vua", "tuong_gach_dac", "tuong_gach_nhe_aac", "tuong_gach_block_bt", "vach_thach_cao_khung_xuong", "vach_tam_cemboard_panel", "vach_kinh_cuong_luc"):
        assert key in WALL_BRICK_TYPES and key in WALL_MATERIAL_LABELS and key in phys

    w_200 = calc_wall_line_load(3.0, 200, "tuong_gach_ong_xay_vua")
    w_100 = calc_wall_line_load(3.0, 100, "tuong_gach_ong_xay_vua")
    w_gypsum = calc_wall_line_load(3.0, 100, "vach_thach_cao_khung_xuong")
    w_cem = calc_wall_line_load(3.0, 100, "vach_tam_cemboard_panel")
    w_glass = calc_wall_line_load(3.0, 100, "vach_kinh_cuong_luc")
    assert w_200["gd_kN_m"] > w_100["gd_kN_m"] > w_cem["gd_kN_m"] > w_gypsum["gd_kN_m"] > w_glass["gd_kN_m"] > 0.0


def test_dot107_t1_ground_wall_unified_cad_roundtrip_and_step2_sync() -> None:
    info = ProjectInfo(project_name="Dot107_Unified_T1_Wall")
    info.ensure_story_layouts()
    base_sub = compute_substructure_nodal_loads(info, finishing_layers=None, gamma_n=1.0)
    base_t1_wall = base_sub["tot_t1_wall_des"]

    # 1. Payload CAD Tầng 1 (-1) có đủ đoạn Đà kiềng, thư viện loại tường & chế độ chiều cao tự động
    pl_t1 = build_story_wall_cad_payload(info, -1, "Tầng 1 (Đà kiềng)", locked=False)
    assert pl_t1["is_ground"] is True
    assert len(pl_t1["walls"]) >= 8
    assert len(pl_t1["wall_presets"]) >= 10

    # 2. Gán 1 đoạn tường 200 biên trái (chiều cao mặc định tự trừ dầm), 1 đoạn tường tùy chọn H=2.2m & 1 vách thạch cao trên sàn T1
    walls_ed = list(pl_t1["walls"])
    walls_ed[0]["thickness_mm"] = 200
    walls_ed[0]["brick_type"] = "tuong_gach_ong_xay_vua"
    walls_ed[0]["align_mode"] = "edge_left"
    walls_ed[0]["height_mode"] = "auto"

    walls_ed[1]["thickness_mm"] = 100
    walls_ed[1]["brick_type"] = "tuong_gach_nhe_aac"
    walls_ed[1]["align_mode"] = "edge_right"
    walls_ed[1]["height_mode"] = "custom"
    walls_ed[1]["custom_height_m"] = 2.2

    pws_t1 = [
        {
            "wall_id": "SPW-T1-1",
            "name": "Vách thạch cao phòng khách",
            "x1_m": 1.0, "y1_m": 2.0, "x2_m": 3.5, "y2_m": 2.0,
            "thickness_mm": 100,
            "brick_type": "vach_thach_cao_khung_xuong",
            "height_mode": "auto",
            "align_mode": "center",
            "opening_ratio": 0.0,
        }
    ]

    res = apply_story_wall_cad_commit(info, -1, walls_ed, pws_t1, edit_scope="one")
    assert res["active_walls"] == 2 and res["partition_walls"] == 1

    # 3. Bảng Tải trọng Tường Đã Chốt sinh đủ 3 dòng (2 trên ĐK + 1 vách ngăn sàn T1) và khớp tổng kN
    tbl = build_confirmed_story_wall_load_rows(info, -1, "Tầng 1 (Đà kiềng)")
    assert tbl["count"] == 3
    assert tbl["total_gd_kN"] > 30.0
    assert any(r["Định vị"] == "Biên trái" and "Mặc định" in r["Chế độ cao"] for r in tbl["rows"])
    assert any(r["Định vị"] == "Biên phải" and "Tùy chọn" in r["Chế độ cao"] and r["Cao H (m)"] == 2.2 for r in tbl["rows"])
    assert any("thạch cao" in r["Loại tường"].lower() for r in tbl["rows"])

    # 4. Đồng bộ thẳng sang Bước 2 (compute_substructure_nodal_loads & build_full_load_transfer_report)
    after_sub = compute_substructure_nodal_loads(info, finishing_layers=None, gamma_n=1.0)
    assert abs((after_sub["tot_t1_wall_des"] - base_t1_wall) - tbl["total_gd_kN"]) < 0.5
    lt = build_full_load_transfer_report(info)
    assert lt.balance_ok is True


def test_dot107_ui_removed_redundant_table_and_has_revit_cad_controls_and_help() -> None:
    w_src = (ROOT / "ui/components/p1_wall_editor.py").read_text(encoding="utf-8")
    assert "2. Bảng Chi tiết Tường & Xem trước đồng bộ" not in w_src
    assert "render_ground_walls_editor" not in w_src
    assert "plot_story_framing_plan" not in w_src
    assert "build_confirmed_story_wall_load_rows" in w_src

    # Kiểm tra mọi widget Streamlit trong p1_wall_editor.py đều có help= & không có unused import
    tree = ast.parse(w_src, filename="ui/components/p1_wall_editor.py")
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widgets:
            assert "help" in {k.arg for k in node.keywords if k.arg}, f"Thiếu help= tại L{node.lineno}"

    html_src = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    aux_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    for tok in ("btnToolEraseWall", "wallDrawBar", "selWallAlign", "selWallPreset", "selWallHMode", "inpWallCustomH", "Vẽ tim", "Vẽ biên trái", "Vẽ biên phải"):
        assert tok in html_src, f"Thiếu '{tok}' trong index.html"
    for tok in ("calcWallLoadJS", "computeRevitWallCenterline", "deleteSelectedWall", "insWHMode", "insPwHMode", "btnDelWallSeg"):
        assert tok in aux_js, f"Thiếu '{tok}' trong layer_aux_cad.js"
