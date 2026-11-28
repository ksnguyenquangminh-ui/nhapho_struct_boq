"""Kiểm thử Lượt 3B Giai đoạn 2: Gộp SLS dầm vào Bộ đề xuất Bước 4 & Cảnh báo neo thép đầu dầm vào cột biên mỏng."""

from core.design.advanced_tcvn_checks import check_beam_end_anchorage_tcvn5574, check_beam_sls_tcvn5574
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.step4_failure_advisor import collect_failed_elements


def test_step4_advisor_catches_beam_passing_uls_but_failing_sls():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    res = ProjectResults()

    # Dầm mảnh 200x300 nhịp lớn 6.5m: cố ý đặt ULS = ĐẠT nhưng mô-men tiêu chuẩn gây võng > L/250 & nứt > 0.30mm
    res.beam_results = [
        {
            "beam_id": "DC-A(1-2)-T1",
            "beam_type": "Dầm chính",
            "story_name": info.stories[0].name,
            "span_m": 6.5,
            "b_mm": 200,
            "h_mm": 300,
            "is_continuous": False,
            "overall_status": "✅ ĐẠT",
            "top_left": {"moment_kNm": 25.0, "main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 402.0, "ok": True},
            "bot_mid": {"moment_kNm": 95.0, "main_count": 3, "main_diam_mm": 18, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 763.0, "ok": True},
            "top_right": {"moment_kNm": 25.0, "main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_prov_mm2": 402.0, "ok": True},
            "shear": {"V_max_kN": 60.0, "Qu_capacity_kN": 120.0, "ok": True},
            "torsion": {"T_max_kNm": 0.0, "ok": True},
        }
    ]

    sls = check_beam_sls_tcvn5574(res.beam_results[0], info.materials.concrete_grade, info.materials.main_rebar_grade)
    assert sls["overall_ok"] is False

    failed = collect_failed_elements(info, res)
    assert len(failed) == 1
    item = failed[0]
    assert item["kind"] == "beam"
    assert item["element_id"] == "DC-A(1-2)-T1"
    assert "TTGH2" in item["reason"]
    assert item["recommended_size"] in ("200×350 mm", "200×400 mm")


def test_exterior_column_anchorage_warns_large_bar_in_200mm_column_and_passes_when_fixed():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    st0 = info.stories[0]
    # Đặt cột biên trục 1-A có tiết diện 200x300 (mặt dọc phương Y = 200mm, mặt ngang phương X = 300mm)
    st0.column_sections["1-A"] = [200, 300]

    # 1. Dầm dọc DD-1(A-B)-T1 (phương Y -> đâm vào cạnh 200mm của cột 1-A) dùng thép gối Ø20 -> PHẢI CẢNH BÁO
    bm_fail = {
        "beam_id": "DD-1(A-B)-T1",
        "beam_type": "Dầm dọc",
        "story_name": st0.name,
        "top_left": {"main_count": 2, "main_diam_mm": 20, "add_count": 1, "add_diam_mm": 20, "As_req_mm2": 800.0, "As_prov_mm2": 942.0, "rebar_label": "2Ø20+1Ø20"},
        "top_right": {"main_count": 2, "main_diam_mm": 16, "add_count": 0, "add_diam_mm": 0, "As_req_mm2": 320.0, "As_prov_mm2": 402.0, "rebar_label": "2Ø16"},
    }
    chk_fail = check_beam_end_anchorage_tcvn5574(info, [bm_fail])
    assert len(chk_fail) == 1
    assert chk_fail[0]["col_axis"] == "1-A"
    assert chk_fail[0]["h_col_dir_mm"] == 200
    assert chk_fail[0]["ok"] is False
    assert chk_fail[0]["d_max_rec_mm"] <= 16
    assert chk_fail[0]["col_min_rec_mm"] >= 250

    # 2. Hạ thép gối xuống Ø16 trên cùng cột 200mm -> ĐẠT (có yêu cầu bẻ móc 90°)
    bm_ok_d16 = dict(bm_fail)
    bm_ok_d16["top_left"] = {"main_count": 2, "main_diam_mm": 16, "add_count": 2, "add_diam_mm": 16, "As_req_mm2": 720.0, "As_prov_mm2": 804.0, "rebar_label": "2Ø16+2Ø16"}
    chk_ok_d16 = check_beam_end_anchorage_tcvn5574(info, [bm_ok_d16])
    assert len(chk_ok_d16) == 1
    assert chk_ok_d16[0]["ok"] is True
    assert chk_ok_d16[0]["hook_leg_mm"] > 0

    # 3. Giữ nguyên Ø20 nhưng nâng cột 1-A lên 250x300 (cạnh phương Y = 250mm) -> ĐẠT
    st0.column_sections["1-A"] = [250, 300]
    chk_ok_c250 = check_beam_end_anchorage_tcvn5574(info, [bm_fail])
    assert len(chk_ok_c250) == 1
    assert chk_ok_c250[0]["ok"] is True
