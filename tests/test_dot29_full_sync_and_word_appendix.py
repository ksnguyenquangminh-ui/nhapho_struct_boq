"""Kiểm thử Đợt 29: Xoay cột 90° vào FEM 2D/3D, Ban công 4 phía + Lỗ mở GT, Cân bằng gối sàn & Phụ lục Word."""

import io
from docx import Document

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq import get_story_slabs_detailed
from core.design.column_design import design_column
from core.design.slab_continuity import apply_continuous_slab_support_balancing, build_slab_continuity_memo
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import get_default_finishing_layers
import inspect
from exporters.word_report_exporter import export_report_to_word_bytes as _export_word_fn
from models.geometry_model import SlabPanel
from models.project_model import GridSystem, ProjectInfo
from models.result_model import ProjectResults
from ui.components.p4_design_helpers import _autogenerate_slabs_with_keys, _calc_beam_balcony_torsion_kNm


def test_column_rotation_90_changes_fem_2d_and_3d_stiffness_and_drift():
    layers = get_default_finishing_layers()
    info0 = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info0.stories = info0.stories[:2]
    info0.stories[-1].is_roof = True
    info0.preliminary.col_b_mm = 200
    info0.preliminary.col_h_mm = 400
    info0.ensure_story_layouts()

    info90 = ProjectInfo.from_dict(info0.to_dict())
    for ax in info90.column_layout:
        info90.column_layout[ax]["orientation_deg"] = 90

    r2_0 = analyze_full_building(info0, finishing_layers=layers, include_wind=True)
    r2_90 = analyze_full_building(info90, finishing_layers=layers, include_wind=True)
    assert r2_90.max_drift_x_mm > r2_0.max_drift_x_mm * 1.4
    assert r2_90.max_drift_y_mm < r2_0.max_drift_y_mm * 0.7

    r3_0 = analyze_full_building_3d(info0, finishing_layers=layers, include_wind=True, res2d_ref=r2_0)
    r3_90 = analyze_full_building_3d(info90, finishing_layers=layers, include_wind=True, res2d_ref=r2_90)
    assert r3_90.max_drift_x_mm > r3_0.max_drift_x_mm * 1.4
    assert r3_90.max_drift_y_mm < r3_0.max_drift_y_mm * 0.7
    assert r3_90.space_frame_summary["max_equilibrium_err_kN"] < 1.0


def test_4side_balconies_and_skylight_opening_full_sync_step2_to_step5():
    layers = get_default_finishing_layers()
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.5], y_spans_m=[4.0, 4.0]))
    info.stories = info.stories[:2]
    info.stories[-1].is_roof = True
    info.ensure_story_layouts()
    info.stories[0].left_cantilever_m = 1.2
    info.stories[0].right_cantilever_m = 1.0
    info.stories[0].slab_openings = [{"bay_key": "0-0", "width_m": 1.2, "length_m": 1.5, "name": "GT-1"}]

    lt = build_full_load_transfer_report(info, finishing_layers=layers)
    assert lt.balance_ok is True
    bc_ids = {s.panel_id for s in lt.slab_items if s.sub_type == "Ban công"}
    assert any("BC-Trai" in x for x in bc_ids)
    assert any("BC-Phai" in x for x in bc_ids)

    r2 = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    r3 = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, res2d_ref=r2)
    assert r3.space_frame_summary["max_equilibrium_err_kN"] < 1.0
    assert r3.lt_vs_fem_diff_pct < 1.0

    slabs_p4, _ = _autogenerate_slabs_with_keys(info)
    p4_ids = {s.id for s in slabs_p4}
    assert "BC-Trai" in p4_ids and "BC-Phai" in p4_ids

    bm_dd_left = next(b for b in r2.all_beam_envelopes if b.story_name == info.stories[0].name and b.axis_label == "Trục 1")
    t_left, ctx_left = _calc_beam_balcony_torsion_kNm(info, bm_dd_left, layers)
    assert t_left > 1.0 and "hông trái" in ctx_left

    boq_slabs, _ = get_story_slabs_detailed(info, info.stories[0], ProjectResults())
    assert any(p["panel_id"] == "BC-Trai" for p in boq_slabs)
    assert any(p["panel_id"] == "BC-Phai" for p in boq_slabs)
    bay00 = next(p for p in boq_slabs if p.get("bay_key") == "0-0")
    assert bay00["unsubtracted_void_m2"] >= 1.79


def test_continuous_slab_support_balancing_and_word_report_appendices():
    layers = get_default_finishing_layers()
    info = ProjectInfo(grid=GridSystem(x_spans_m=[5.4, 2.0], y_spans_m=[5.4]))
    info.stories = info.stories[:2]
    info.stories[-1].is_roof = True
    info.ensure_story_layouts()

    p_big = SlabPanel("S1", "Tầng 2", 5.4, 5.4, 140, "A1_PHONG_O", "3_ngam_1_khop")
    p_small = SlabPanel("S2", "Tầng 2", 2.0, 5.4, 140, "A1_PHONG_O", "3_ngam_1_khop")
    r_big = design_slab_panel(p_big, "B25", "CB300-V", layers).to_dict()
    r_small = design_slab_panel(p_small, "B25", "CB300-V", layers).to_dict()
    r_big["bay_key"] = "0-0"
    r_small["bay_key"] = "1-0"

    as_k = next(k for k in ("As_prov_mm2_m", "As_prov_mm2", "As_prov") if k in r_small["top_short"])
    as_before = r_small["top_short"][as_k]
    upgrades = apply_continuous_slab_support_balancing(info, [r_big, r_small])
    assert len(upgrades) >= 1
    assert r_small.get("continuity_balanced") is True
    assert r_small["top_short"][as_k] > as_before
    memo_sc = build_slab_continuity_memo(info, [r_big, r_small])
    assert "TCVN 5574:2018" in memo_sc

    r2 = analyze_full_building(info, finishing_layers=layers, include_wind=True)
    res = ProjectResults()
    res.slab_results = [r_big, r_small]
    c_env = r2.all_column_envelopes[0]
    cr = design_column(
        c_env.member_id, c_env.story_name, c_env.height_m, c_env.b_mm, c_env.h_mm,
        [(max(c_env.N_max_kN, 250.0), max(c_env.M_max_kNm, 35.0))], "B25", "CB400-V",
    ).to_dict()
    cr["Mx_max_kNm"] = max(c_env.Mx_max_kNm, 35.0)
    cr["My_max_kNm"] = max(c_env.My_max_kNm, 20.0)
    res.column_results = [cr]

    _w_params = set(inspect.signature(_export_word_fn).parameters.keys())
    _w_kwargs = {}
    for _k, _v in (
        ("frame_bundle", next(iter(r2.frame_bundles.values()))),
        ("building_analysis", r2),
        ("finishing_layers", layers),
        ("slab_layers", layers),
    ):
        if _k in _w_params:
            _w_kwargs[_k] = _v
    _w_out = _export_word_fn(info, res, **_w_kwargs)
    doc_bytes = _w_out[0] if isinstance(_w_out, tuple) else _w_out
    doc = Document(io.BytesIO(doc_bytes))
    full_txt = "\n".join(p.text for p in doc.paragraphs)
    assert "Bảng 3.0.2" in full_txt and "Verification Manual" in full_txt
    assert "Tích phân Thớ Phi tuyến" in full_txt or "8.1.2.7" in full_txt
    assert "Cân bằng Mô-men gối Bản sàn liên tục" in full_txt
