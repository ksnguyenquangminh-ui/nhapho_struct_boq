"""Kiểm thử Lượt 3A Giai đoạn 2: Che chắn gió hông nhà phố (Phương X) & Kiểm tra độ lệch tầng h_i/300 + H/500."""

from core.analysis.building_analysis import analyze_full_building
from core.loads.wind_load import calc_wind_loads_by_story
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def test_side_wind_shielding_affects_only_x_and_respects_neighbor_height():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)

    # 1. Trạng thái độc lập (mặc định)
    wx_ind = calc_wind_loads_by_story(info, direction="X")
    wy_ind = calc_wind_loads_by_story(info, direction="Y")
    tot_x_ind = sum(r.force_k_kN for r in wx_ind)
    tot_y_ind = sum(r.force_k_kN for r in wy_ind)

    # 2. Liền kề 1 bên (nhà bên cao 8.0m): Phương X giảm phần hút tầng dưới, Phương Y giữ 100%
    info.wind_side_exposure = "Liền kề 1 bên"
    info.wind_neighbor_height_m = 8.0
    wx_1 = calc_wind_loads_by_story(info, direction="X")
    wy_1 = calc_wind_loads_by_story(info, direction="Y")
    assert abs(sum(r.force_k_kN for r in wy_1) - tot_y_ind) < 1e-6
    assert sum(r.force_k_kN for r in wx_1) < tot_x_ind
    # Tầng 1 (z=3.8m) bị che 100% mặt hút nhưng mặt đẩy vẫn giữ 100%
    assert wx_1[0].wk_windward_kN_m2 == wx_ind[0].wk_windward_kN_m2
    assert wx_1[0].wk_leeward_kN_m2 == 0.0
    # Tầng mái (z=13.8m > 8.0m) vượt hẳn lên trên nhà kế bên -> chịu 100%
    assert wx_1[-1].force_k_kN == wx_ind[-1].force_k_kN

    # 3. Liền kề 2 bên (nhà bên cao 8.0m): Tầng 1 bị che cả 2 bên -> lực gió = 0, tầng mái vẫn 100%
    info.wind_side_exposure = "Liền kề 2 bên"
    wx_2 = calc_wind_loads_by_story(info, direction="X")
    assert sum(r.force_k_kN for r in wx_2) < sum(r.force_k_kN for r in wx_1)
    assert wx_2[0].force_k_kN == 0.0
    assert wx_2[-1].force_k_kN == wx_ind[-1].force_k_kN

    # 4. Lưu/đọc JSON giữ nguyên cấu hình che chắn gió hông
    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.wind_side_exposure == "Liền kề 2 bên"
    assert loaded.wind_neighbor_height_m == 8.0


def test_story_drift_checks_and_shielding_reduces_x_drift():
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    res_ind = analyze_full_building(info, include_wind=True)

    assert len(res_ind.story_drift_x) == info.num_stories
    assert len(res_ind.story_drift_y) == info.num_stories
    for st_cfg, dr in zip(info.stories, res_ind.story_drift_x):
        assert dr.story_name == st_cfg.name
        assert abs(dr.limit_mm - round(st_cfg.height_m * 1000.0 / 300.0, 2)) < 0.02
        assert dr.delta_ux_mm >= 0.0

    # Bật che chắn 2 bên (nhà bên 10m) -> chuyển vị đỉnh phương X phải giảm rõ rệt
    info.wind_side_exposure = "Liền kề 2 bên"
    info.wind_neighbor_height_m = 10.0
    res_sh = analyze_full_building(info, include_wind=True)
    assert res_sh.max_drift_x_mm < res_ind.max_drift_x_mm
    assert abs(res_sh.max_drift_y_mm - res_ind.max_drift_y_mm) < 0.05
