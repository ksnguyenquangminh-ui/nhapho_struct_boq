"""Kiểm thử Đợt 95: Đem Đà kiềng + chọn Cos cao độ sang Tab Dầm, dời nhãn tên dầm ra ngoài thân dầm, gỡ thuyết minh & thêm hướng dẫn sơ bộ Đà kiềng."""

from __future__ import annotations

from pathlib import Path

from core.geometry.beam_cad_sync import (
    apply_plinth_beam_cad_commit,
    build_confirmed_plinth_beam_rows,
    build_plinth_beam_cad_payload,
    get_plinth_elevation_m,
    set_plinth_elevation_m,
)
from models.project_model import ProjectInfo
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams

ROOT = Path(__file__).resolve().parents[1]


def test_dot95_plinth_in_beam_tab_elevation_and_cad_roundtrip() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()

    # 1. Mặc định cos cao độ Đà kiềng = ±0.000 m (bằng cos chân Tầng 1)
    assert abs(get_plinth_elevation_m(info) - 0.0) < 1e-6

    # 2. Đổi cos cao độ Đà kiềng sang -0.100 m -> đồng bộ thẳng sang SubstructureBeamConfig & ResolvedSubstructure
    assert abs(set_plinth_elevation_m(info, -0.10) - (-0.10)) < 1e-6
    cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=1.0)
    assert abs(resolved.z_plinth_m - (-0.10)) < 1e-6
    assert resolved.same_elevation is False

    # 3. Payload CAD Đà kiềng + vẽ thêm 1 đoạn ĐK phụ + chốt bản vẽ
    pl = build_plinth_beam_cad_payload(info, locked=False)
    assert pl["is_plinth"] is True
    assert len(pl["beams"]) >= 10
    beams_ed = list(pl["beams"])
    beams_ed.append(
        {
            "beam_id": "DK-CAD-1",
            "label": "DKP1",
            "beam_type": "Đà kiềng",
            "position_role": "Dầm giữa",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0, "y1_m": 2.1, "x2_m": float(info.grid.total_width_m), "y2_m": 2.1,
            "b_mm": 200, "h_mm": 350,
        }
    )
    res = apply_plinth_beam_cad_commit(info, beams_ed, lock_after_commit=True)
    assert res["custom_active"] == 1
    assert info.is_beam_cad_locked(-1) is True

    rows = build_confirmed_plinth_beam_rows(info)
    assert any(r["Ký hiệu"] == "DKP1" and r["Cao độ (Cos)"] == "-0.100 m" for r in rows)


def test_dot95_ui_beam_labels_outside_no_memo_and_plinth_guide() -> None:
    js_bm = (ROOT / "ui/components/struct_cad_editor/frontend/layer_beams.js").read_text(encoding="utf-8")
    bm_panel = (ROOT / "ui/components/p1_beam_draw_panel.py").read_text(encoding="utf-8")
    guide_py = (ROOT / "ui/components/p1_prelim_guides.py").read_text(encoding="utf-8")
    sub_tab = (ROOT / "ui/components/p1_substructure_tab.py").read_text(encoding="utf-8")
    wp_py = (ROOT / "ui/components/p1_workspace_panels.py").read_text(encoding="utf-8")

    # 1. Nhãn tên dầm đã dời ra ngoài thân dầm (offPx) và vẽ ở lớp riêng labelParts
    assert "labelParts" in js_bm
    assert "const offPx = wPx * 0.5 + pillH * 0.5" in js_bm

    # 2. Đã bỏ bảng thuyết minh ở cuối Tab Dầm
    assert "Thuyết minh Căn biên Dầm" not in bm_panel

    # 3. Đã thêm mục Sơ bộ Đà kiềng vào Hướng dẫn sơ bộ Dầm (TCVN)
    assert "Đà kiềng (Cốt ±0.000 m" in guide_py
    assert "Hướng dẫn sơ bộ Dầm & Đà kiềng (TCVN)" in guide_py

    # 4. Tab Dầm bắt đầu từ Đà kiềng + có chọn Cos cao độ; Tab Phần ngầm không còn sub-tab Đà kiềng trùng lặp
    assert "Cos cao độ Đà kiềng" in wp_py
    assert 'sub_sections = ["fnd", "tie"]' in sub_tab
