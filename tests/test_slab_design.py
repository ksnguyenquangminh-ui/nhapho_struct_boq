"""Unit test kiểm chứng module tải trọng và thiết kế cốt thép sàn."""

from core.design.slab_design import design_slab_panel
from core.loads.wind_load import calc_wind_loads_by_story
from models.geometry_model import SlabPanel
from models.project_model import ProjectInfo


def test_two_way_slab_design_passes():
    panel = SlabPanel(
        id="S1",
        story_name="Lầu 1",
        lx_m=4.0,
        ly_m=4.5,
        thickness_mm=120,
        usage="A1_PHONG_O",
        edge_condition="4_ngam",
    )
    res = design_slab_panel(panel, concrete_grade="B25", rebar_grade="CB300-V")
    assert res.slab_type == "Sàn 2 phương"
    assert res.forces.M1_span_kNm_m > 0
    assert res.forces.MI_sup_kNm_m > res.forces.M1_span_kNm_m
    assert res.bot_short.ok and res.top_short.ok
    assert res.overall_status == "ĐẠT"


def test_cantilever_balcony_slab():
    balcony = SlabPanel(
        id="BC1",
        story_name="Lầu 1",
        lx_m=1.2,
        ly_m=4.5,
        thickness_mm=120,
        usage="A1_BAN_CONG",
        edge_condition="cong_xon",
    )
    res = design_slab_panel(
        balcony,
        concrete_grade="B25",
        rebar_grade="CB300-V",
        cantilever_edge_line_load_kN_m=2.5,
    )
    assert res.slab_type == "Sàn công xôn"
    assert res.forces.MI_sup_kNm_m > 5.0
    assert res.top_short.ok


def test_wind_load_calculation():
    info = ProjectInfo()
    wind_rows = calc_wind_loads_by_story(info, direction="Y")
    assert len(wind_rows) == info.num_stories
    assert all(r.force_d_kN > 0 for r in wind_rows)