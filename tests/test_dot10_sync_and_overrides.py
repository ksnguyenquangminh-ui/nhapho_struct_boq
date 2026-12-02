"""Bộ kiểm chuẩn Đợt 10: Dầm liên tục (không đội thép & giữ M+ gối), Override cắt-xoắn/kéo, Đồng bộ đầu gọi & Thuyết minh."""

from pathlib import Path

from core.design.beam_design import design_beam
from core.design.continuous_beam_design import _select_unified_continuous_bars, apply_continuous_beam_design_rules
from core.design.foundation_design import design_strip_footing
from core.design.rebar_user_check import apply_user_beam_override, apply_user_column_override, bar_area_mm2
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.wind_load import calc_wind_loads_by_story
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo
from utils.calc_notes import build_load_calc_memo, build_slab_calc_memo


def test_dot10_continuous_beam_no_over_sizing_and_preserves_pos_support():
    """Không ghép mù 3Ø16 + 2Ø22 thành 3Ø22; giữ đủ thép chạy suốt lớp dưới chịu M+ gối đảo dấu."""
    c_u, d_u = _select_unified_continuous_bars(200.0, [(3, 16), (2, 22)], is_top=True)
    # 2Ø22 = 760.3 mm² > 3Ø16 = 603.2 mm² -> chọn nhẹ hơn hẳn 3Ø22 (1140.4 mm²)
    assert bar_area_mm2(c_u, d_u) < 950.0
    assert bar_area_mm2(c_u, d_u) >= bar_area_mm2(2, 22) - 1.0

    info = ProjectInfo()
    info.ensure_story_layouts()
    x0 = info.grid.x_labels[0]
    y0, y1, y2 = info.grid.y_labels[0], info.grid.y_labels[1], info.grid.y_labels[2]
    b1 = design_beam(
        f"DD-{x0}({y0}-{y1})-T1", info.stories[0].name, info.grid.y_spans_m[0], 200, 400,
        55.0, 25.0, 75.0, 90.0, "B25", "CB400-V", "CB240-T",
        T_max_kNm=8.0, M_left_pos_kNm=55.0, M_right_pos_kNm=10.0,
    ).to_dict()
    b1["beam_type"] = "Dầm dọc"
    b1["axis_label"] = f"Trục {x0}"
    b2 = design_beam(
        f"DD-{x0}({y1}-{y2})-T1", info.stories[0].name, info.grid.y_spans_m[1], 200, 400,
        70.0, 35.0, 50.0, 85.0, "B25", "CB400-V", "CB240-T",
    ).to_dict()
    b2["beam_type"] = "Dầm dọc"
    b2["axis_label"] = f"Trục {x0}"
    apply_continuous_beam_design_rules(info, [b1, b2])
    # Thép chạy suốt dưới (main) phải đủ chịu M_left_pos=55 kNm (~460 mm²)
    as_bot_main = bar_area_mm2(b1["bot_mid"]["main_count"], b1["bot_mid"]["main_diam_mm"])
    assert as_bot_main >= 450.0


def test_dot10_rebar_override_beam_torsion_and_column_tension():
    """Override đai dầm xoắn yếu phải bị chặn cắt-xoắn; override cột kéo N<0 không được ép thành nén."""
    # 1. Dầm chịu xoắn T=8 kNm (đạt ở đai tự chọn) -> hạ đai xuống Ø8a200/200 phải báo FAIL
    bm = design_beam("DC-T", "Tầng 1", 4.5, 220, 400, 55.0, 40.0, 55.0, 75.0, "B25", "CB400-V", "CB240-T", T_max_kNm=8.0).to_dict()
    assert bm["torsion"]["needs_torsion_rebar"] is True
    assert bm["torsion"]["ok"] is True
    rep_weak = apply_user_beam_override(bm, (2, 18, 2, 16), (2, 18, 0, 16), (2, 18, 2, 16), 8, 200, 200, 2, "B25", "CB400-V", "CB240-T")
    assert rep_weak["passed"] is False
    assert bm["shear"]["ok"] is False
    assert bm["shear"]["s_support_mm"] == 200
    assert bm["torsion"]["ok"] is False

    # 2. Cột chịu kéo vượt N_t0 khi ghi đè 4Ø16 dù đặt As_total_req giả thấp vẫn phải báo KHÔNG ĐẠT kéo
    col = {
        "col_id": "C-TENS-OV", "story_name": "Tầng 1", "b_mm": 200, "h_mm": 300, "height_m": 3.4,
        "N_design_kN": -380.0, "M_design_kNm": 15.0, "Mx_max_kNm": 15.0, "My_max_kNm": 10.0,
        "rebar_count": 4, "rebar_diam_mm": 16, "As_total_req_mm2": 500.0, "As_total_prov_mm2": 804.2,
        "stirrup_label": "Ø8a100/200", "eta_factor": 1.0, "overall_status": "ĐẠT",
    }
    rep_col = apply_user_column_override(col, 4, 16, 8, 100, 200, "B25", "CB400-V")
    assert rep_col["passed"] is False
    assert col["overall_status"] == "KHÔNG ĐẠT"
    assert any("Kéo" in c["Kết quả"] for c in rep_col["checks"])


def test_dot10_calc_notes_live_gamma_f_and_slab_deff_and_stair_deff():
    """Thuyết minh tải trọng in đúng γ_f=1.3 & k(h), thuyết minh sàn in D_eff, bản thang dùng §8.2.3."""
    info = ProjectInfo()
    layers = get_default_finishing_layers()
    wx = calc_wind_loads_by_story(info, "X")
    memo_ld = build_load_calc_memo(info, layers, wx, wind_dir="X")
    assert "2.60" in memo_ld and "3.90" in memo_ld
    assert "2.40" not in memo_ld and "3.60" not in memo_ld
    assert "k(h)" in memo_ld

    p = SlabPanel(id="S1", story_name="T2", lx_m=3.8, ly_m=4.2, thickness_mm=120, usage="A1_PHONG_O", edge_condition="4_ngam")
    r_s = design_slab_panel(p, "B25", "CB300-V").to_dict()
    memo_s = build_slab_calc_memo(info, r_s)
    assert "8.2.3" in memo_s and "D_{\\text{eff}}" in memo_s

    st_ok = design_staircase("TH-1", "T1", 3.4, 21, 260, 1.1, 1.1, 2.4, 130, "B25", "CB300-V", "CB400-V", "CB240-T")
    st_thin = design_staircase("TH-2", "T1", 3.6, 23, 270, 1.1, 1.2, 2.6, 100, "B20", "CB300-V", "CB400-V", "CB240-T")
    assert st_ok.deflection_ok is True
    assert st_thin.est_deflection_mm > st_ok.est_deflection_mm * 2.0


def test_dot10_strip_footing_iterative_wing_and_caller_sync():
    """Móng băng tự tăng chiều dày cánh đạt cắt; các đầu gọi UI/Exporters đã truyền đủ gamma_n, full_res, boq_settings."""
    sf = design_strip_footing("MB-1", "Trục A", 15.0, 4.0, 2600.0, 3200.0, 120.0, 1.5, "B25", "CB400-V", "CB240-T")
    assert sf.punch_ok is True
    assert sf.p_base_std_kPa <= 120.0 + 1e-3

    root = Path(__file__).resolve().parent.parent
    assert "gamma_n=_gn_bm_sls" in (root / "ui/components/p4_slab_beam_tabs.py").read_text(encoding="utf-8")
    assert "gamma_n=_gn_adv" in (root / "ui/components/step4_failure_advisor.py").read_text(encoding="utf-8")
    assert "full_res=full_res" in (root / "ui/components/p4_column_tab.py").read_text(encoding="utf-8")
    assert "boq_settings=boq_cfg" in (root / "ui/pages/p6_export.py").read_text(encoding="utf-8")
    assert "boq_settings=boq_settings" in (root / "exporters/word_report_exporter.py").read_text(encoding="utf-8")
