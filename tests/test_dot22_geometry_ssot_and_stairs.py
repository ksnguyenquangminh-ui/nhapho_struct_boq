"""Kiểm thử Đợt 22: Lõi hình học lệch tâm SSOT, lưới trục thuần & 2 dạng cầu thang 3 vế chia bậc."""

from core.design.stair_design import STAIR_TYPE_OPTIONS, design_staircase
from core.geometry.layout_resolver import (
    BEAM_POS_EDGE,
    BEAM_POS_INNER,
    COLUMN_ROLE_CORNER,
    COLUMN_ROLE_EDGE,
    COLUMN_ROLE_INNER,
    compute_auto_elevator_shaft_in_stair3,
    resolve_beam_placement,
    resolve_column_placement,
    resolve_footing_eccentricity_from_column,
    resolve_substructure_beam_placement,
    sync_column_layout_with_grid,
)
from models.project_model import GridSystem, ProjectInfo
from utils.plotting_plans import plot_master_grid_plan


def test_column_layout_auto_roles_and_eccentric_coords():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    cmap = sync_column_layout_with_grid(info)

    assert len(cmap) == 9
    assert cmap["1-A"]["role"] == COLUMN_ROLE_CORNER
    assert cmap["3-C"]["role"] == COLUMN_ROLE_CORNER
    assert cmap["2-A"]["role"] == COLUMN_ROLE_EDGE
    assert cmap["1-B"]["role"] == COLUMN_ROLE_EDGE
    assert cmap["2-B"]["role"] == COLUMN_ROLE_INNER

    # Cột góc trái-dưới 1-A (b=200 dọc Y, h=300 dọc X): mép ngoài phẳng đúng (0, 0)
    c_1a = resolve_column_placement(info, "1-A", b_mm=200, h_mm=300)
    assert c_1a["x0_m"] == 0.0 and c_1a["x1_m"] == 0.3
    assert c_1a["y0_m"] == 0.0 and c_1a["y1_m"] == 0.2
    assert c_1a["x_center_m"] == 0.15 and c_1a["y_center_m"] == 0.1

    # Cột biên trái 1-B (x=0, y=4.0): ép biên X trái, tâm trùng trục Y
    c_1b = resolve_column_placement(info, "1-B", b_mm=200, h_mm=300)
    assert c_1b["x0_m"] == 0.0 and c_1b["x1_m"] == 0.3
    assert c_1b["y_center_m"] == 4.0

    # Cột giữa 2-B (x=4.0, y=4.0): đồng tâm
    c_2b = resolve_column_placement(info, "2-B", b_mm=200, h_mm=300)
    assert c_2b["x_center_m"] == 4.0 and c_2b["y_center_m"] == 4.0


def test_beam_and_substructure_edge_alignment():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()

    # Dầm biên trái dọc Y (x=0): mép ngoài trùng x=0, tim dịch vào +0.10m
    bm_edge = resolve_beam_placement(info, 0.0, 0.0, 0.0, 4.0, b_mm=200, position_role=BEAM_POS_EDGE)
    assert bm_edge["x1_m"] == 0.1 and bm_edge["bbox_2d"][0] == 0.0 and bm_edge["bbox_2d"][2] == 0.2

    # Dầm giữa ngang X (y=4.0): tim trùng y=4.0
    bm_in = resolve_beam_placement(info, 0.0, 4.0, 4.5, 4.0, b_mm=200, position_role=BEAM_POS_INNER)
    assert bm_in["y1_m"] == 4.0

    # Giằng móng nối 2 cột biên trái 1-A và 1-B -> tự ép biên trái
    sb_left = resolve_substructure_beam_placement(info, "Y", "1-A", "1-B", 0.0, 0.0, 0.0, 4.0, b_mm=200)
    assert sb_left["position_role"] == BEAM_POS_EDGE
    assert sb_left["x1_m"] == 0.1


def test_footing_auto_align_from_column_and_concentric():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()

    # Móng 1.4x1.4m tại cột góc 1-A (b=200, h=300): mép móng phẳng biên (0, 0)
    f_auto = resolve_footing_eccentricity_from_column(info, "1-A", 1.4, 1.4, 200, 300, concentric=False)
    assert f_auto["x0_m"] == 0.0 and f_auto["y0_m"] == 0.0
    assert abs(f_auto["ecc_x_m"] - 0.55) < 1e-4  # 0.70 - 0.15
    assert abs(f_auto["ecc_y_m"] - 0.60) < 1e-4  # 0.70 - 0.10

    # Đặt đồng tâm -> tâm móng trùng tâm cột thực
    f_conc = resolve_footing_eccentricity_from_column(info, "1-A", 1.4, 1.4, 200, 300, concentric=True)
    assert f_conc["ecc_x_m"] == 0.0 and f_conc["ecc_y_m"] == 0.0
    assert f_conc["x_fnd_m"] == f_conc["x_col_m"]


def test_stair_3ve_winder_types_and_auto_elevator_dims():
    assert "3_ve_chu_U_2cn_chia_bac" in STAIR_TYPE_OPTIONS
    assert "3_ve_chu_U_1cn_chia_bac" in STAIR_TYPE_OPTIONS

    for st_code in ("3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
        res = design_staircase(
            stair_id="THANG-1",
            story_name="Tầng 1",
            story_height_m=3.6,
            total_steps=21,
            step_tread_mm=260.0,
            flight_width_m=1.0,
            landing_width_m=1.0,
            stairwell_width_m=3.8,
            waist_thickness_mm=140,
            concrete_grade="B25",
            slab_rebar_grade="CB300-V",
            main_rebar_grade="CB400-V",
            stirrup_rebar_grade="CB240-T",
            stair_type_code=st_code,
        )
        assert res.num_flights == 3
        assert res.num_landings == 2
        assert res.overall_status in ("ĐẠT", "KHÔNG ĐẠT")

    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.stairwell.enabled = True
    info.stairwell.stair_type_code = "3_ve_chu_U_2cn_chia_bac"
    info.stairwell.full_bay = True
    info.stairwell.flight_width_m = 1.0
    info.stairwell.landing_width_m = 1.0
    info.elevator.enabled = True
    info.elevator.inside_stair_u3 = True
    auto_ev = compute_auto_elevator_shaft_in_stair3(info)
    assert auto_ev["auto_applied"] is True
    assert auto_ev["feasible"] is True
    assert auto_ev["shaft_w_m"] > 1.5 and auto_ev["shaft_l_m"] > 1.5


def test_master_grid_plan_has_no_column_shapes():
    info = ProjectInfo()
    info.ensure_story_layouts()
    fig = plot_master_grid_plan(info, dark_bg=True)
    # Chỉ có 1 khung bao lưới (không vẽ các hình chữ nhật tiết diện cột)
    rect_shapes = [s for s in fig.layout.shapes if getattr(s, "type", "") == "rect"]
    assert len(rect_shapes) == 1
    assert all("Cột" not in str(tr.name or "") for tr in fig.data)
