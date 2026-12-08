"""Kiểm thử hồi quy Đợt 72 (72-1 & 72-3):
1. So sánh nhanh Phương án Nhà phố BTCT vs Nhà phố Khung thép trên cùng lô đất (Rz, tiến độ, chi phí từ unit_price_store.py).
2. Gia cố PUBLIC_WEB_MODE=1: giới hạn kích thước bài toán & dọn bộ nhớ phiên tự động đa người dùng.
3. Vệ sinh mã nguồn: 0 UTF-8 BOM, 0 except...pass im lặng, 100% widget UI mới có help=.
"""

from __future__ import annotations

import ast
import math
from pathlib import Path

import pytest

from core.public_web_guard import (
    PUBLIC_WEB_LIMITS,
    assert_public_web_size_ok,
    get_effective_cache_max_entries,
    is_public_web_mode,
    validate_public_web_problem_size,
)
from core.rc_vs_steel_comparator import (
    QuickCompareInput,
    compare_btct_vs_steel_townhouse,
    estimate_structure_schedule_days,
)
from models.project_model import ProjectInfo, StoryConfig
from utils.perf_cache import evict_session_memory_for_public_web

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot72_quick_compare_btct_vs_steel_townhouse_same_lot():
    """So sánh song song BTCT vs Nhà phố Khung thép trên cùng lô đất 5x13.5m 4 tầng phải đồng bộ Rz, tiến độ và chi phí."""
    inp = QuickCompareInput(
        project_name="Nhà phố 5x13.5m 4T",
        width_x_m=5.0,
        length_y_m=13.5,
        num_stories=4,
        balcony_front_m=1.2,
        wind_zone="II",
        terrain_category="C",
        foundation_type="Móng cọc ép",
        soil_R0_kPa=120.0,
        pile_capacity_kN=380.0,
        vat_pct=8.0,
    )
    res = compare_btct_vs_steel_townhouse(inp)

    sum_rc = res["btct"]
    sum_st = res["steel_townhouse"]
    assert sum_rc.branch_code == "btct"
    assert sum_st.branch_code == "steel_townhouse"
    assert abs(sum_rc.floor_area_m2 - sum_st.floor_area_m2) / max(sum_rc.floor_area_m2, 1.0) <= 0.05
    assert sum_rc.total_base_Rz_kN > 0.0 and sum_st.total_base_Rz_kN > 0.0
    assert math.isfinite(res["deltas"]["rz_reduction_pct"])
    assert sum_rc.cost_grand_total_vnd > 0 and sum_st.cost_grand_total_vnd > 0
    assert res["schedule"]["steel_townhouse"]["total_days"] < res["schedule"]["btct"]["total_days"]
    assert res["deltas"]["days_saved"] > 0
    assert len(res["comparison_rows"]) == 2
    assert "Tiến độ phần thô (ngày)" in res["comparison_rows"][0]
    assert len(res["recommendations"]) >= 3

    # Kiểm chứng tiến độ móng cọc lâu hơn móng đơn trên cùng quy mô
    s_pile = estimate_structure_schedule_days("btct", 4, 67.5, "Móng cọc ép")
    s_iso = estimate_structure_schedule_days("btct", 4, 67.5, "Móng đơn")
    assert s_pile["total_days"] > s_iso["total_days"]


def test_dot72_public_web_mode_problem_size_limits_and_session_eviction(monkeypatch):
    """PUBLIC_WEB_MODE=1 chặn bài toán vượt trần, thu hẹp cache và dọn sạch bộ nhớ nhánh/phiên bản cũ."""
    monkeypatch.delenv("PUBLIC_WEB_MODE", raising=False)
    assert is_public_web_mode() is False
    assert get_effective_cache_max_entries(32) == 32

    monkeypatch.setenv("PUBLIC_WEB_MODE", "1")
    assert is_public_web_mode() is True
    assert get_effective_cache_max_entries(32) == PUBLIC_WEB_LIMITS["max_session_cache_entries"]

    # Bài toán mặc định hợp lệ
    p_ok = ProjectInfo(project_name="Default OK Web")
    p_ok.ensure_story_layouts()
    chk_ok = validate_public_web_problem_size(p_ok, branch="auto")
    assert chk_ok["ok"] is True

    # Bài toán vượt trần cả BTCT (8 tầng, 5x7 nhịp) lẫn Zamil (50m, 18 gian)
    p_big = ProjectInfo(project_name="Oversized Web")
    p_big.stories = [StoryConfig(name=f"Tầng {i+1}", height_m=3.3) for i in range(8)]
    p_big.grid.x_spans_m = [4.0] * 5
    p_big.grid.y_spans_m = [4.0] * 7
    p_big.steel_zamil.span_m = 50.0
    p_big.steel_zamil.num_bays = 18
    p_big.steel_townhouse.num_stories = 7
    chk_big = validate_public_web_problem_size(p_big, branch="auto")
    assert chk_big["ok"] is False
    assert len(chk_big["violations"]) >= 5
    with pytest.raises(ValueError, match="PUBLIC_WEB_MODE=1"):
        assert_public_web_size_ok(p_big, branch="auto")

    # Dọn bộ nhớ phiên khi chuyển sang nhánh Thép (xóa cache BTCT & version cũ)
    fake_state = {
        "project_version": 3,
        "_render_run_id": 12,
        "building_analysis": {"heavy": True},
        "frame_bundle": {"heavy": True},
        "_p6_export_cache_bundle": b"12345",
        "_zamil_fem_cache_1": {"old": True},
        "_zamil_fem_cache_3": {"current": True},
        "_home_rc_vs_steel_result_2": {"old_cmp": True},
    }
    ev = evict_session_memory_for_public_web(fake_state, active_branch="design_steel", active_step="1. Thông Số")
    assert ev["public_web_mode"] is True
    assert ev["gc_ran"] is True
    assert "building_analysis" not in fake_state
    assert "frame_bundle" not in fake_state
    assert "_p6_export_cache_bundle" not in fake_state
    assert "_zamil_fem_cache_1" not in fake_state
    assert "_home_rc_vs_steel_result_2" not in fake_state
    assert "_zamil_fem_cache_3" in fake_state


def test_dot72_new_modules_hygiene_and_widget_help():
    """Toàn bộ tệp mới Đợt 72 không BOM, không except...pass im lặng và 100% widget UI có help=."""
    files = [
        "core/rc_vs_steel_comparator.py",
        "core/public_web_guard.py",
        "ui/components/p0_quick_compare_panel.py",
        "ui/pages/p0_project_profile.py",
        "utils/perf_cache.py",
        "app.py",
    ]
    widget_funcs = {"number_input", "selectbox", "button", "text_input", "checkbox", "radio", "slider", "metric"}
    for rel in files:
        raw = (REPO_ROOT / rel).read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"Phát hiện UTF-8 BOM ở {rel}"
        tree = ast.parse(raw.decode("utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.ExceptHandler):
                assert not (len(node.body) == 1 and isinstance(node.body[0], ast.Pass)), f"Silent except...pass ở {rel}:{node.lineno}"
            if rel == "ui/components/p0_quick_compare_panel.py" and isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute) and node.func.attr in widget_funcs:
                    kw_names = {kw.arg for kw in node.keywords}
                    assert "help" in kw_names, f"Widget st.{node.func.attr} thiếu help= tại {rel}:{node.lineno}"
