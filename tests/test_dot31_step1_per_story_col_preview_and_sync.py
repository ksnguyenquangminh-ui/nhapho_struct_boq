"""Bộ kiểm định Đợt 31: Neo cuộn Tầng hầm Bước 1, Cột độc lập từng tầng, Xem sáng Preview trước Xác nhận & Đồng bộ toàn tuyến Bước 1 -> 6."""

from pathlib import Path

from core.analysis.building_analysis import analyze_full_building as analyze_building_2d_frames
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d as analyze_building_space_frame_3d
from core.boq import BOQSettings, get_story_columns_detailed as get_story_columns_boq
from core.cad.detailing_specs import build_column_story_sheet_spec
from core.cad.plan_detailing_specs import build_beam_plan_spec
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.model_3d_scene import _build_scene_core as build_3d_scene_fn
from ui.components.p1_layered_adapter import build_layered_plan_for_subtab
from utils.overview_cad_2d import plot_overview_elevation_cad_2d, plot_overview_plan_cad_2d


def test_dot31_req1_basement_checkbox_keeps_viewport_anchored():
    src = Path("ui/pages/p1_project_setup.py").read_text(encoding="utf-8")
    assert 'id="nhapho-basement-panel-anchor"' in src
    assert 'st.session_state["_p1_scroll_to_basement"] = True' in src
    assert 'st.session_state.pop("_need_scroll_top", None)' in src
    assert "nhapho-scroll-bm:" in src
    assert "anc.scrollIntoView(" in src


def test_dot31_req2_per_story_column_independence_floating_check_and_json_roundtrip():
    info = ProjectInfo(project_name="Nhà Phố Đợt 31")
    info.ensure_story_layouts()
    assert len(info.stories) == 4

    # Bỏ cột 1-B và 2-B CHỈ ở Tầng 4 (Sân thượng, story_index=3)
    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-B"]["active"] = False
    lay_t4["2-B"]["active"] = False
    info.set_column_draw_confirmed(3, True)

    assert info.is_column_active("1-B", story_index=3) is False
    assert info.is_column_active("2-B", story_index=3) is False
    for s_lo in (0, 1, 2):
        assert info.is_column_active("1-B", story_index=s_lo) is True
        assert info.is_column_active("2-B", story_index=s_lo) is True

    # Bỏ cột ở tầng trên cùng là hợp lệ -> không phát sinh cột lơ lửng
    assert info.find_floating_columns() == []
    assert info.is_column_draw_confirmed(3) is True
    assert info.is_column_draw_confirmed(2) is False

    # Bảo toàn qua JSON save/load
    info_rt = ProjectInfo.from_dict(info.to_dict())
    assert info_rt.is_column_active("1-B", story_index=3) is False
    assert info_rt.is_column_active("1-B", story_index=0) is True
    assert info_rt.is_column_draw_confirmed(3) is True

    # Phát hiện cột lơ lửng nếu bỏ cột Tầng 1 trong khi Tầng 2 vẫn giữ cột
    lay_t1 = info.get_story_column_layout(0)
    lay_t1["1-A"]["active"] = False
    floating = info.find_floating_columns()
    assert any(x["axis_id"] == "1-A" and x["lower_story_index"] == 0 and x["upper_story_index"] == 1 for x in floating)


def test_dot31_req3_preview_highlight_before_confirm_and_blank_when_untouched():
    info = ProjectInfo(project_name="Nhà Phố Preview 31")
    info.ensure_story_layouts()

    # 1. Chưa xác nhận & chưa vào khung vẽ -> bản vẽ trống chỉ có hệ lưới trục
    fig_empty = build_layered_plan_for_subtab(
        info=info, story_index=3, subtab_id="col", floor_label="Tầng 4", show_cols=False, live_preview=None
    )
    assert not any((getattr(tr, "meta", None) or {}).get("layer") == "column" for tr in fig_empty.data)

    # 2. Chưa xác nhận NHƯNG đang đánh dấu vị trí trên bảng vẽ -> sáng nổi vàng nét đứt
    live_map = info.get_story_column_layout(3)
    live_map["1-B"]["active"] = False
    fig_pv = build_layered_plan_for_subtab(
        info=info,
        story_index=3,
        subtab_id="col",
        floor_label="Tầng 4",
        show_cols=False,
        live_preview={"story_idx": 3, "enabled": True, "live_map": live_map},
    )
    col_traces = [tr for tr in fig_pv.data if (getattr(tr, "meta", None) or {}).get("layer") == "column"]
    assert len(col_traces) == 1
    assert col_traces[0].line.color == "#FFD43B"
    assert "XEM SÁNG" in str(fig_pv.layout.title.text or "")
    assert not any("C-1-B" in str(a.text or "") for a in fig_pv.layout.annotations)

    # 3. Preview sáng cho Dầm và Sàn
    live_bm = {b.beam_id: {"label": b.label, "beam_type": b.beam_type, "position_role": b.position_role, "active": b.active} for b in info.stories[0].beams}
    fig_bm_pv = build_layered_plan_for_subtab(
        info=info, story_index=0, subtab_id="beam", floor_label="Tầng 2", show_beams=False,
        live_preview={"story_idx": 0, "enabled": True, "live_map": live_bm},
    )
    assert any((getattr(tr, "meta", None) or {}).get("layer") == "beam" for tr in fig_bm_pv.data)

    live_sl_modes = dict(info.stories[0].bay_modes)
    fig_sl_pv = build_layered_plan_for_subtab(
        info=info, story_index=0, subtab_id="slab", floor_label="Tầng 2", show_slabs=False,
        live_preview={"story_idx": 0, "enabled": True, "bay_modes": live_sl_modes, "cantilevers": {}},
    )
    assert any((getattr(tr, "meta", None) or {}).get("layer") == "slab" for tr in fig_sl_pv.data)


def test_dot31_req4_full_system_sync_with_roof_column_removed():
    info = ProjectInfo(project_name="Nhà Phố Đồng Bộ 31")
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    # Bỏ cột 1-B chỉ ở Tầng 4 (Sân thượng — story_index=3), giữ nguyên ở Tầng 1..3
    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-B"]["active"] = False

    # 1. Bước 1: Sơ bộ tiết diện
    prelim = calc_preliminary_sizing(info, finishing_layers=layers)
    col_uids = {el.uid for el in prelim.detailed_elements if el.category == "Cột"}
    assert "COL:3:1-B" not in col_uids
    assert "COL:0:1-B" in col_uids

    # 2. Bước 2: Truyền tải 4 cấp & Bảo toàn 100% lực
    lt = build_full_load_transfer_report(info, finishing_layers=layers)
    t4_axes = {c.axis_id for c in lt.column_story_items if c.story_index == 3}
    t1_axes = {c.axis_id for c in lt.column_story_items if c.story_index == 0}
    assert "1-B" not in t4_axes
    assert "1-B" in t1_axes
    assert abs(float(lt.total_source_des_kN) - float(lt.total_at_foundations_des_kN)) < 1.5

    # 3. Bước 3: FEM 2D & FEM 3D
    res_2d = analyze_building_2d_frames(info, finishing_layers=layers)
    c_ids_2d = {c.member_id for c in res_2d.all_column_envelopes}
    assert "C1-B-T4" not in c_ids_2d
    assert "C1-B-T1" in c_ids_2d

    res_3d = analyze_building_space_frame_3d(info, finishing_layers=layers)
    c_ids_3d = {c.member_id for c in res_3d.all_column_envelopes}
    assert "C1-B-T4" not in c_ids_3d
    assert "C1-B-T1" in c_ids_3d

    # 4. Bước 5: BOQ cột từng tầng
    results = ProjectResults()
    boq_t4 = get_story_columns_boq(info, info.stories[3], 3, results, BOQSettings())
    boq_t1 = get_story_columns_boq(info, info.stories[0], 0, results, BOQSettings())
    assert not any("1-B" in str(c.get("axis") or c.get("axis_id") or c.get("axis_label") or c.get("col_id") or "") for c in boq_t4)
    assert any("1-B" in str(c.get("axis") or c.get("axis_id") or c.get("axis_label") or c.get("col_id") or "") for c in boq_t1)

    # 5. Bước 6: 3D Scene, Bản vẽ 2D tổng hợp & AutoCAD DXF Specs
    scene = build_3d_scene_fn(info)
    if isinstance(scene, dict) and "catalog" in scene:
        cat_obj = scene["catalog"]
        cat_vals = cat_obj.values() if isinstance(cat_obj, dict) else cat_obj
        cat_uids = {item.get("uid") for item in cat_vals if isinstance(item, dict)}
        assert "COL-1-B-S4" not in cat_uids
        assert "COL-1-B-S1" in cat_uids
    else:
        assert scene is not None

    fig_ov_p = plot_overview_plan_cad_2d(info, floor_key="story_3")
    fig_ov_e = plot_overview_elevation_cad_2d(info, cut_direction="Y", axis_label="1")
    assert len(fig_ov_p.data) >= 1 and len(fig_ov_e.data) >= 1

    dxf_col_t4 = build_column_story_sheet_spec(info, [], story_index=3)
    dxf_col_t1 = build_column_story_sheet_spec(info, [], story_index=0)
    assert not any(p.axis_id == "1-B" for p in dxf_col_t4.plan_items)
    assert any(p.axis_id == "1-B" for p in dxf_col_t1.plan_items)

    dxf_bm_t4 = build_beam_plan_spec(info, story_index=3)
    assert not any(ax == "1-B" for ax, *_ in dxf_bm_t4.columns)
