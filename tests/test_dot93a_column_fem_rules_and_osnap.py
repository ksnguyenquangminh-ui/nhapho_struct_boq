"""Kiểm thử Đợt 93A: Phân tích 6 trường hợp mô hình nội lực FEM cho cột chính lệch lưới / cột vẽ mới & bộ công cụ OSNAP/Move/Copy/Cảm ứng."""

from __future__ import annotations

from pathlib import Path

from core.geometry.column_cad_sync import (
    analyze_column_fem_modeling,
    apply_story_column_cad_commit,
    build_confirmed_story_column_rows,
    build_story_column_cad_payload,
)
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parents[1]


def test_dot93a_column_fem_modeling_six_cases_and_confirmed_table() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    # 1. Cột chính đúng nút lưới -> ok
    r_ok = analyze_column_fem_modeling(info, "grid", "1-A", 0.0, 0.0, 0.0, 0.0, False, 0)
    assert r_ok["fem_status"] == "ok" and r_ok["needs_fem_warning"] is False

    # 2. Cột chính dịch <= 150mm -> eccentric (cộng M=N*e)
    r_ecc = analyze_column_fem_modeling(info, "grid", "1-A", 0.10, 0.0, 0.10, 0.0, False, 0)
    assert r_ecc["fem_status"] == "eccentric" and r_ecc["needs_fem_warning"] is True
    assert "lệch tâm" in r_ecc["fem_warning"]

    # 3. Cột chính bị kéo rời nút lưới > 150mm -> off_grid_main (cảnh báo sai lệch nhịp & mô-men)
    r_off = analyze_column_fem_modeling(info, "grid", "1-A", 0.60, 0.0, 0.60, 0.0, False, 0)
    assert r_off["fem_status"] == "off_grid_main" and r_off["needs_fem_warning"] is True
    assert "CẢNH BÁO NỘI LỰC" in r_off["fem_warning"]

    # 4. Cột cấy trên đường trục dầm (y=0 trên trục A) -> planted_on_beam
    r_pb = analyze_column_fem_modeling(info, "custom", "", 2.0, 0.05, 0.0, 0.0, True, 1)
    assert r_pb["fem_status"] == "planted_on_beam"
    assert "lực tập trung" in r_pb["fem_warning"]

    # 5. Cột cấy lọt lòng giữa ô sàn (không dính trục dầm nào) -> planted_on_slab (nguy cơ chọc thủng sàn)
    r_ps = analyze_column_fem_modeling(info, "custom", "", 2.2, 2.1, 0.0, 0.0, True, 1)
    assert r_ps["fem_status"] == "planted_on_slab"
    assert "CHỌC THỦNG SÀN" in r_ps["fem_warning"]

    # 6. Cột vẽ mới ngoài lưới ở Tầng 1 (đi xuống móng) -> off_grid_ground
    r_og = analyze_column_fem_modeling(info, "custom", "", 2.2, 2.1, 0.0, 0.0, False, 0)
    assert r_og["fem_status"] == "off_grid_ground"
    assert "KHÔNG tự sinh đài móng riêng" in r_og["fem_warning"]

    # 7. Kiểm tra cột "Mô hình nội lực FEM" xuất hiện trong Bảng Cột Đã Chốt
    pl0 = build_story_column_cad_payload(info, 0, "Tầng 1", [], draft, locked=False)
    cols = pl0["columns"]
    cols[0]["move_dx_m"] = 0.45
    apply_story_column_cad_commit(info, 0, cols, [], draft, lock_after_commit=True)
    rows = build_confirmed_story_column_rows(info, 0, "Tầng 1", [], draft)
    assert any("Mô hình nội lực FEM" in r and "Rời lưới" in r["Mô hình nội lực FEM"] for r in rows)


def test_dot93a_osnap_touch_and_layer_columns_assets() -> None:
    osnap_src = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    col_js = (ROOT / "ui/components/struct_cad_editor/frontend/layer_columns.js").read_text(encoding="utf-8")

    for tok in ("computeOsnap", "applyOrtho", "renderOsnapMarkerSVG", "renderTransformPreviewSVG", "bindTouchHandlers", "touchstart"):
        assert tok in osnap_src
    for tok in ("analyzeColFemJS", "off_grid_main", "planted_on_slab", "RỜI LƯỚI!", "CẤY GIỮA SÀN"):
        assert tok in col_js
