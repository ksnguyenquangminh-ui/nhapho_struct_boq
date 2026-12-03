"""Kiểm thử Đợt 23: Lọc cột active ở Sơ bộ, vẽ 2D lệch biên Cột/Dầm, Thang 3 vế chia bậc & Thang máy lồng tâm."""

from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.dead_live_load import calc_stairwell_plan_loads
from models.project_model import GridSystem, ProjectInfo
from ui.components.p1_layered_adapter import build_layered_plan_for_subtab


def test_preliminary_sizing_respects_inactive_columns():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    # Tắt 1 cột giữa 2-B -> chỉ còn 8/9 cột được sơ bộ kích thước và móng
    info.column_layout["2-B"]["active"] = False

    rep = calc_preliminary_sizing(info)
    t1_cols = [el for el in rep.detailed_elements if el.category == "Cột" and el.story_index == 0]
    fnds = [el for el in rep.detailed_elements if el.category == "Móng"]

    assert len(t1_cols) == 8
    assert all("2-B" not in el.element_id for el in t1_cols)
    assert len(fnds) == 8
    assert all("2-B" not in el.element_id for el in fnds)


def test_layered_2d_plan_draws_eccentric_columns_and_beams_and_stair_elevator():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    info.column_layout["2-C"]["active"] = False

    fig_col = build_layered_plan_for_subtab(info, 0, "col", "Tầng 1", show_cols=True)
    # Chỉ vẽ 5 cột đang bật (loại bỏ 2-C)
    ann_txts = " ".join(str(a.text) for a in fig_col.layout.annotations)
    assert "C-1-A" in ann_txts
    assert "C-2-C" not in ann_txts

    # Khi show_cols=False (chưa bấm Xác nhận vẽ cột) -> chỉ hiện lưới trục
    fig_col_empty = build_layered_plan_for_subtab(info, 0, "col", "Tầng 1", show_cols=False)
    assert all("C-1-A" not in str(a.text) for a in fig_col_empty.layout.annotations)

    # Thang 3 vế chia bậc + Thang máy lồng tâm
    info.stairwell.enabled = True
    info.stairwell.stair_type_code = "3_ve_chu_U_2cn_chia_bac"
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1
    info.stairwell.full_bay = True
    info.elevator.enabled = True
    info.elevator.inside_stair_u3 = True
    auto_ev = info.get_auto_elevator_shaft_dims()
    assert auto_ev["auto_applied"] is True
    info.elevator.shaft_w_m = auto_ev["shaft_w_m"]
    info.elevator.shaft_l_m = auto_ev["shaft_l_m"]

    st_ld = calc_stairwell_plan_loads(3.4, info.stairwell, well_area_m2=18.0, well_span_dcn_m=4.5)
    assert "2 chiếu nghỉ đều chia bậc" in st_ld["stair_type_name"]
    assert st_ld["P_des_kN"] > 0.0

    fig_st = build_layered_plan_for_subtab(info, 0, "stair", "Tầng 2")
    st_ann = " ".join(str(a.text) for a in fig_st.layout.annotations)
    assert "2 CN chia bậc" in st_ann
    assert "THANG MÁY" in st_ann
