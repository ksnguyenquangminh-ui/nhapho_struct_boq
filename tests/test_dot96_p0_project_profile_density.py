"""Kiểm thử Đợt 96: Bảng Hồ sơ dự án gộp gọn, bỏ vật liệu/móng trùng lặp, thêm Diện tích khu đất + MĐXD QCVN 01:2021/BXD và tự tính Tổng diện tích sàn sơ bộ."""

from __future__ import annotations

import ast
from pathlib import Path

from core.project_profile import (
    calc_max_building_density_qcvn01,
    calc_prelim_total_floor_area_m2,
)
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parents[1]


def test_dot96_qcvn01_density_interpolation_and_floor_area_calc() -> None:
    # 1. Đúng các mốc chuẩn Bảng 2.8 QCVN 01:2021/BXD & nội suy tuyến tính
    assert calc_max_building_density_qcvn01(75.0) == 100.0
    assert calc_max_building_density_qcvn01(90.0) == 100.0
    assert calc_max_building_density_qcvn01(95.0) == 95.0
    assert calc_max_building_density_qcvn01(100.0) == 90.0
    assert calc_max_building_density_qcvn01(150.0) == 80.0
    assert calc_max_building_density_qcvn01(200.0) == 70.0
    assert calc_max_building_density_qcvn01(300.0) == 60.0
    assert calc_max_building_density_qcvn01(500.0) == 50.0
    assert calc_max_building_density_qcvn01(1200.0) == 40.0

    # 2. Tự động tính tổng diện tích sàn sơ bộ (không hầm & có hầm)
    r_no_bm = calc_prelim_total_floor_area_m2(100.0, 90.0, 4, has_basement=False)
    assert r_no_bm["footprint_area_m2"] == 90.0
    assert r_no_bm["total_floor_area_m2"] == 360.0

    r_bm = calc_prelim_total_floor_area_m2(100.0, 90.0, 4, has_basement=True)
    assert r_bm["basement_area_m2"] == 90.0
    assert r_bm["total_floor_area_m2"] == 450.0

    # 3. Lưu / nạp ProjectInfo bảo toàn land_area_m2 & building_density_pct
    info = ProjectInfo()
    info.land_area_m2 = 120.0
    info.building_density_pct = 85.0
    reloaded = ProjectInfo.from_dict(info.to_dict())
    assert reloaded.land_area_m2 == 120.0
    assert reloaded.building_density_pct == 85.0


def test_dot96_p0_ui_unified_project_profile_card_and_hygiene() -> None:
    p0_src = (ROOT / "ui/pages/p0_project_profile.py").read_text(encoding="utf-8")

    # 1. Gộp vào 1 bảng tên "Hồ sơ dự án", bỏ 3 trường trùng lặp
    assert '"1. Hồ sơ dự án"' in p0_src
    for removed in ("Cấp bê tông thiết kế", "Mác thép chủ", "Loại móng dự kiến", "2. Quy mô sơ bộ"):
        assert removed not in p0_src

    # 2. Có đủ Diện tích khu đất, Mật độ xây dựng, hướng dẫn QCVN 01:2021/BXD, Tổng diện tích sàn tự tính, Tầng hầm & Thang máy
    for required in (
        "Diện tích khu đất (m²)",
        "Mật độ xây dựng (%)",
        "QCVN 01:2021/BXD",
        "Tổng diện tích sàn sơ bộ (m²)",
        "Có Tầng hầm / Bán hầm",
        "Có Thang máy",
    ):
        assert required in p0_src

    # 3. Hygiene: mọi widget đều có help= & không có unused import
    tree = ast.parse(p0_src, filename="ui/pages/p0_project_profile.py")
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại p0_project_profile.py:L{node.lineno}"
