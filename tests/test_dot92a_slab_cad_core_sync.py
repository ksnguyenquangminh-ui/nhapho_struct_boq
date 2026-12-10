"""Kiểm thử Đợt 92A: Lõi CAD Sàn tương tác — bản 1/2 phương, cảnh báo h < Sơ bộ, ban công, lỗ mở, Sàn Tầng 1 & đồng bộ Tab Sơ bộ."""

from __future__ import annotations

from core.geometry.slab_cad_sync import (
    apply_story_slab_cad_commit,
    build_confirmed_story_slab_rows,
    build_story_slab_cad_payload,
    classify_slab_working_mode,
    evaluate_slab_thickness_warning,
)
from models.project_model import ProjectInfo
from ui.components.p1_overview_helpers import build_overview_slab_rows


def test_dot92a_slab_cad_working_mode_warnings_openings_and_roundtrip() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    # 1. Phân loại bản 2 phương / 1 phương / Console & cảnh báo bề dày < Sơ bộ
    assert classify_slab_working_mode(4.5, 4.2)["work_code"] == "2_way"
    assert classify_slab_working_mode(2.0, 5.0)["work_code"] == "1_way_x"
    assert classify_slab_working_mode(1.2, 4.5, is_cantilever=True)["work_code"] == "cantilever"

    warn_thin = evaluate_slab_thickness_warning(90, 120, 4.2, is_cantilever=False)
    assert warn_thin["is_smaller"] is True
    assert "mỏng hơn chuẩn" in warn_thin["message"] or "nhỏ hơn sơ bộ" in warn_thin["message"]

    # 2. Chốt Sàn Tầng 2 (`story_index=0`): bật Ban công trước 1.2m, hạ h ô 0-0 xuống 100mm (< SB 120mm), vẽ 1 lỗ mở 1.2x1.5m
    pl0 = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    assert len(pl0["support_columns"]) >= 10
    assert len(pl0["support_beams"]) >= 10

    panels = list(pl0["panels"])
    p00 = next(p for p in panels if p["bay_key"] == "0-0")
    p00["h_mm"] = 100
    p00["func_label"] = "WC / Nhà tắm"
    p_bc = next(p for p in panels if p["bay_key"] == "BC-FRONT")
    p_bc["active"] = True
    p_bc["cantilever_m"] = 1.2
    p_bc["h_mm"] = 120

    ops = [{"name": "GT-1", "x0_m": 1.0, "y0_m": 5.0, "x1_m": 2.2, "y1_m": 6.5}]
    res0 = apply_story_slab_cad_commit(info, 0, panels, ops, [], draft, lock_after_commit=True)
    assert res0["opening_count"] == 1
    assert res0["small_count"] >= 1
    assert info.is_slab_cad_locked(0) is True
    assert info.stories[0].front_cantilever_m == 1.2
    assert info.stories[0].bay_functions["0-0"] == "wc"
    # Lỗ mở lưu đủ cả x0_m..y1_m lẫn bay_key + width_m/length_m
    op_saved = info.stories[0].slab_openings[0]
    assert op_saved["width_m"] == 1.2 and op_saved["length_m"] == 1.5
    assert "bay_key" in op_saved and "x0_m" in op_saved

    rows0 = build_confirmed_story_slab_rows(info, 0, "Sàn Tầng 2", [], draft)
    assert any(r["Mã ô"] == "BC-FRONT" and r["Làm việc"] == "Bản Console" for r in rows0)
    assert any(r["Mã ô"] == "0-0" and "< Sơ bộ" in r["Đánh giá"] for r in rows0)

    # 3. Chốt Sàn Tầng 1 (`story_index=-1`) & kiểm tra đồng bộ sang Tab Sơ bộ toàn nhà
    pl_g = build_story_slab_cad_payload(info, -1, "Sàn Tầng 1", [], draft, locked=False)
    res_g = apply_story_slab_cad_commit(info, -1, pl_g["panels"], [], [], draft, lock_after_commit=True)
    assert res_g["active_panels"] >= 4
    assert info.is_slab_cad_locked(-1) is True

    ov_rows = build_overview_slab_rows(info, [], draft)
    assert any(r["Tầng"] == "Sàn Tầng 1" for r in ov_rows)

    # 4. Lưu & nạp lại ProjectInfo bảo toàn slab_cad_locked_by_story
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.is_slab_cad_locked(0) is True
    assert reloaded.is_slab_cad_locked(-1) is True
