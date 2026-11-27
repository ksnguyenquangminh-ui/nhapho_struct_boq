"""Kiểm thử độc lập 9 điểm chuẩn hóa Bước 2 (Tải trọng sàn/tường/gió, Truyền tải 4 cấp & Đồng bộ ψ_n TCVN 2737:2023)."""

from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.loads.dead_live_load import get_default_finishing_presets
from core.loads.wind_load import calc_k_ze, calc_wind_loads_by_story
from models.project_model import ProjectInfo, get_wall_height_on_story_beam_m


def test_step2_wc_preset_gamma_f_and_wall_height_above_story():
    # 1. Preset WC: lớp tôn nền BT nhẹ / xà bần đổ tại chỗ phải dùng gamma_f = 1.3 (Bảng 1 TCVN 2737:2023)
    wc_layers = get_default_finishing_presets()["WC / Khu ướt (Chống thấm)"]
    fill_layer = [l for l in wc_layers if "xà bần" in l.name.lower() or "tôn nền" in l.name.lower()][0]
    assert fill_layer.gamma_f == 1.3

    # 2. Chiều cao tường trên dầm sàn tầng 0 (+3.8m = sàn Lầu 1) phải lấy theo H tầng trên (Lầu 1 = 3.4m) - h_dầm
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    h_w_s0 = get_wall_height_on_story_beam_m(info, 0, 400, is_perim=True, custom_height_m=0.0)
    assert abs(h_w_s0 - (info.stories[1].height_m - 0.4)) < 1e-6
    # Dầm sàn Lầu 1 (story[0]) mặc định phải có tường ngăn 100mm ở các trục giữa (không dùng preset ground=0mm)
    mid_walls_s0 = [w for w in info.stories[0].walls if w.direction == "X" and w.axis_label == "B"]
    assert mid_walls_s0 and all(w.thickness_mm == 100 for w in mid_walls_s0)

    # 3. Tầng mái: dầm biên lấy tường chắn mái parapet_height_m
    info.parapet_height_m = 1.2
    h_w_roof = get_wall_height_on_story_beam_m(info, len(info.stories) - 1, 400, is_perim=True, custom_height_m=0.0)
    assert abs(h_w_roof - 1.2) < 1e-6


def test_step2_psi_n_excludes_roof_and_syncs_tab2_to_fem_step3():
    # Nhà 4 tầng mặc định gồm 3 tầng sàn có mái (T1, T2, T3) + 1 tầng mái/sân thượng (T4, is_roof=True)
    info_off = ProjectInfo(use_live_load_reduction=False)
    info_off.ensure_story_layouts(force_reset=True)
    lt_off = build_full_load_transfer_report(info_off)

    info_on = ProjectInfo(use_live_load_reduction=True)
    info_on.ensure_story_layouts(force_reset=True)
    lt_on = build_full_load_transfer_report(info_on)

    # 1. Bảo toàn tuyệt đối 100% khi bật ψ_n
    assert lt_on.balance_ok
    assert lt_on.live_load_reduction_des_kN > 0.0
    assert lt_on.total_at_t1_cols_des_kN < lt_off.total_at_t1_cols_des_kN

    # 2. Tầng mái (s_idx = 3) và tầng áp mái (s_idx = 2, mới có 1 tầng có mái) KHÔNG được giảm hoạt tải (psi_n == 1.0)
    c_roof = [c for c in lt_on.column_story_items if c.story_index == 3]
    c_top_living = [c for c in lt_on.column_story_items if c.story_index == 2]
    c_t1 = [c for c in lt_on.column_story_items if c.story_index == 0]
    assert all(c.psi_n == 1.0 for c in c_roof)
    assert all(c.psi_n == 1.0 for c in c_top_living)
    assert all(0.5 <= c.psi_n < 1.0 for c in c_t1)

    # 3. Đồng bộ Bước 2 <-> Bước 3 FEM: tổng phản lực chân cột FEM (ULS-1) phải khớp Tab 2 sau giảm ψ_n (<= 1%),
    #    trong khi tải phân bố hoạt tải trên dầm (udl_HT) giữ nguyên 100%!
    full_on = analyze_full_building(info_on, include_wind=True, use_wall_layout=True)
    assert full_on.lt_vs_fem_diff_pct <= 1.0
    assert abs(full_on.total_lt_base_N_des_kN - lt_on.total_at_t1_cols_des_kN) < 0.2

    bx_off = analyze_townhouse_frame(info_off, FrameBuildConfig(direction="X", axis_index=1))
    bx_on = analyze_townhouse_frame(info_on, FrameBuildConfig(direction="X", axis_index=1))
    assert bx_off.basic_load_cases["HT"]["udls"] == bx_on.basic_load_cases["HT"]["udls"]


def test_step2_wind_includes_parapet_in_total_h_and_exposes_kh():
    info = ProjectInfo()
    info.ensure_story_layouts()
    rows_0 = calc_wind_loads_by_story(info, direction="Y", parapet_height_m=0.0)
    rows_12 = calc_wind_loads_by_story(info, direction="Y", parapet_height_m=1.2)
    assert rows_12[0].k_h == calc_k_ze(info.total_height_m + 1.2, info.terrain_category)
    assert rows_12[0].k_h >= rows_0[0].k_h
    assert rows_12[-1].force_d_kN > rows_0[-1].force_d_kN
