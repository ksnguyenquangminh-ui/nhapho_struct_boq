"""Kiểm thử Đợt 91A: Lõi CAD Dầm tương tác — phân loại gối tựa, cảnh báo < Sơ bộ, chốt/sửa & đồng bộ Tab Sơ bộ toàn nhà."""

from __future__ import annotations

from core.geometry.beam_cad_sync import (
    apply_story_beam_cad_commit,
    build_confirmed_story_beam_rows,
    build_story_beam_cad_payload,
    evaluate_beam_size_warning,
)
from models.project_model import ProjectInfo
from ui.components.p1_overview_helpers import build_overview_beam_rows


def test_dot91a_beam_cad_support_size_warning_commit_and_roundtrip() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    draft = {}

    pl0 = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    assert len(pl0["support_columns"]) >= 10
    assert len(pl0["beams"]) >= 10
    assert all(b["support_label"] == "Gối Cột–Cột" for b in pl0["beams"] if b["active"])

    # 1. Hạ kích thước 1 dầm chính xuống nhỏ hơn sơ bộ -> phải báo < Sơ bộ
    beams_ed = list(pl0["beams"])
    b0 = beams_ed[0]
    b0["b_mm"] = 200
    b0["h_mm"] = 250  # nhỏ hơn sơ bộ 400mm

    # 2. Vẽ thêm 1 dầm phụ gối lên 2 dầm dọc (từ trục 1 x=0 sang trục 2 x=4.5 tại y=2.1m)
    beams_ed.append(
        {
            "beam_id": "DP-CAD-1",
            "label": "DP1",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0,
            "y1_m": 2.1,
            "x2_m": float(info.grid.total_width_m),
            "y2_m": 2.1,
            "b_mm": 200,
            "h_mm": 350,
        }
    )

    # 3. Vẽ thêm 1 dầm lơ lửng giữa ô sàn (không chạm cột hay dầm nào) -> phải cảnh báo Không có gối tựa
    beams_ed.append(
        {
            "beam_id": "DP-FLOAT-1",
            "label": "DP-LO",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "is_secondary": True,
            "active": True,
            "x1_m": 1.2,
            "y1_m": 5.5,
            "x2_m": 3.0,
            "y2_m": 5.5,
            "b_mm": 200,
            "h_mm": 300,
        }
    )

    res = apply_story_beam_cad_commit(info, 0, beams_ed, [], draft, lock_after_commit=True)
    assert res["custom_active"] == 2
    assert res["floating_count"] == 1
    assert res["small_count"] >= 1
    assert info.is_beam_cad_locked(0) is True

    # 4. Kiểm tra Bảng chốt Dầm tầng & Tab Sơ bộ toàn nhà
    rows_c = build_confirmed_story_beam_rows(info, 0, "Sàn Tầng 2", [], draft)
    r_dp1 = next(r for r in rows_c if r["Ký hiệu"] == "DP1")
    assert "Dầm–Dầm" in r_dp1["Liên kết gối"]
    r_fl = next(r for r in rows_c if r["Ký hiệu"] == "DP-LO")
    assert "Không có gối tựa" in r_fl["Liên kết gối"]

    ov_rows = build_overview_beam_rows(info, [], draft)
    assert any(r["Ký hiệu"] == "DP1" for r in ov_rows)

    # 5. Kiểm tra đánh giá cảnh báo < Sơ bộ trực tiếp
    w_small = evaluate_beam_size_warning(200, 250, 200, 400, length_m=4.5, is_secondary=False)
    assert w_small["is_smaller"] is True
    assert "nhỏ hơn sơ bộ" in w_small["message"]

    # 6. Lưu & nạp lại ProjectInfo bảo toàn beam_cad_locked_by_story và dầm vẽ thêm
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.is_beam_cad_locked(0) is True
    assert any(b.beam_id == "DP-CAD-1" for b in reloaded.stories[0].beams)
