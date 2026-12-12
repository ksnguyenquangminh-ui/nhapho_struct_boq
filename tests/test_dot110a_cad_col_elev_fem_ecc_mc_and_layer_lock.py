"""Kiểm thử hồi quy Đợt 110A:
1. Cao độ ràng buộc chân/đỉnh & chiều cao cột trong payload + Inspector.
2. Chỉ cột có ép biên mới ghi "đã tính lệch tâm ép biên"; cột giữa đồng tâm không ghi; liệt kê rõ đặc tính FEM 2D/3D.
3. Lệnh tắt Move (M + Enter) & Copy (C + Enter) kiểu AutoCAD/Revit (rê hướng + nhập chiều dài mm + Enter).
4. Bảng Layers chỉ xem (khóa tích tắt/mở) ở mọi tab chỉnh sửa, chỉ cho tắt/mở tại Tab Sơ bộ toàn nhà (overview).
"""

from __future__ import annotations

from pathlib import Path

from core.geometry.column_cad_sync import build_story_column_cad_payload
from core.geometry.layout_resolver import sync_story_column_layout
from models.project_model import GridSystem, ProjectInfo

ROOT = Path(__file__).resolve().parent.parent


def test_dot110a_column_elevations_and_conditional_edge_eccentricity_fem_notes() -> None:
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.use_eccentric_fem_coords = True
    # Xoay cột giữa 2-B 90 độ để kiểm chứng ghi chú đặc tính hoán đổi Ix <-> Iy
    info.stories[1].column_layout = sync_story_column_layout(info, 1, mutate=True)
    info.stories[1].column_layout["2-B"]["orientation_deg"] = 90

    pl_s0 = build_story_column_cad_payload(info, 0, "Tầng 1", [], {}, locked=False)
    assert abs(pl_s0["z_base_m"] - 0.0) < 1e-4
    assert abs(pl_s0["z_top_m"] - float(info.stories[0].height_m)) < 1e-4
    assert abs(pl_s0["story_height_m"] - float(info.stories[0].height_m)) < 1e-4
    assert "±0.000" in pl_s0["base_level_label"]

    pl_s1 = build_story_column_cad_payload(info, 1, "Tầng 2", [], {}, locked=False)
    expected_z0 = round(float(info.stories[0].height_m), 3)
    expected_z1 = round(expected_z0 + float(info.stories[1].height_m), 3)
    assert abs(pl_s1["z_base_m"] - expected_z0) < 1e-4
    assert abs(pl_s1["z_top_m"] - expected_z1) < 1e-4
    assert abs(pl_s1["story_height_m"] - float(info.stories[1].height_m)) < 1e-4

    by_ax = {c["axis_id"]: c for c in pl_s1["columns"] if c["kind"] == "grid"}
    # Cột góc 1-A (ép biên) -> phải có cờ has_edge_eccentricity & ghi chú đã tính lệch tâm ép biên + Rigid Offset
    c_edge = by_ax["1-A"]
    assert c_edge["has_edge_eccentricity"] is True
    assert "đã tính lệch tâm ép biên" in c_edge["fem_warning"]
    assert any("Rigid Offset" in f for f in c_edge["fem_features"])

    # Cột giữa 2-B (đồng tâm, không ép biên, xoay 90 độ) -> KHÔNG được ghi "lệch tâm ép biên", nhưng PHẢI ghi rõ hoán đổi Ix <-> Iy
    c_mid = by_ax["2-B"]
    assert c_mid["has_edge_eccentricity"] is False
    assert "lệch tâm ép biên" not in c_mid["fem_warning"]
    assert any("Ix ↔ Iy" in f for f in c_mid["fem_features"])


def test_dot110a_frontend_col_elevation_mc_enter_direct_distance_and_layer_lock() -> None:
    html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    col_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_columns.js").read_text(encoding="utf-8")
    uni_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_unified_scene.js").read_text(encoding="utf-8")
    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")

    # 1. Cao độ chân/đỉnh & đặc tính FEM trong Inspector Cột
    for tok in ("Ràng buộc cao độ cột", "Chân cột:", "Đỉnh cột:", "Chiều cao cột:", "Mô hình nội lực 2D / 3D:", "state.baseLevelLabel", "state.topLevelLabel"):
        assert tok in html, f"Thiếu '{tok}' trong index.html"

    # 2. Chỉ cột có ép biên mới ghi "đã tính lệch tâm ép biên"
    assert "hasEdgeEcc" in col_js
    assert "đã tính lệch tâm ép biên" in col_js
    assert "Ix ↔ Iy" in col_js
    assert "(đã xét lệch tâm ép biên)" not in col_js

    # 3. Lệnh tắt M + Enter & C + Enter + Direct Distance Preview
    for tok in ('cmd === "M"', 'cmd === "MOVE"', 'cmd === "C"', 'cmd === "COPY"', 'cmd === "MA"', 'kLow === "m"', 'kLow === "c"'):
        assert tok in html, f"Thiếu '{tok}' trong index.html"
    assert "parseDynamicInputVectorM(state.dynInput, state.xformBase" in osnap_js

    # 4. Bảng Layer chỉ cho tắt/mở ở Tab Sơ bộ toàn nhà (overview)
    for tok in ("canToggleLayersInMode", 'state.mode === "overview"', "Trạng thái Layer (Chỉ xem)", "Tab Sơ bộ toàn nhà"):
        assert tok in uni_js, f"Thiếu '{tok}' trong layer_unified_scene.js"
