"""Kiểm thử đồng bộ lỗ mở cầu thang (trọn ô, bán phần hành lang & khoét góc) xuyên suốt Bước 4, BOQ, BBS, 2D & DXF."""

import io
import ezdxf

from core.boq import BOQSettings
from core.boq.concrete_boq import calc_concrete_boq
from core.boq.formwork_boq import calc_formwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from core.design.slab_design import design_slab_panel
from core.design.stair_design import design_staircase
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from models.project_model import ProjectInfo, get_story_slab_level_name
from models.result_model import ProjectResults
from ui.components.p4_design_helpers import _autogenerate_slabs_with_keys
from ui.components.rebar_drawings_slab import (
    plot_slab_cross_section_x_2d,
    plot_slab_rebar_plan_2d,
)


def _build_slab_results_like_step4(info: ProjectInfo) -> ProjectResults:
    slabs, bay_key_map = _autogenerate_slabs_with_keys(info)
    res = ProjectResults()
    for p in slabs:
        d = design_slab_panel(p, info.materials.concrete_grade, info.materials.slab_rebar_grade).to_dict()
        d["full_panel_id"] = d["panel_id"]
        mapped = bay_key_map.get((p.story_name, p.id))
        if mapped is not None:
            s_idx, b_key, eff_area = mapped
            d["bay_key"] = b_key
            d["net_area_m2"] = round(eff_area, 3)
            if "-" in b_key and not b_key.startswith("BC"):
                ix, iy = [int(v) for v in b_key.split("-", 1)]
                g = info.analyze_bay_stairwell_geometry(s_idx, ix, iy)
                d["stair_opening_area_m2"] = round(float(g["sw_area_m2"]), 3)
                d["opening_deducted_in_dims"] = bool(g["opening_deducted_in_dims"])
                d["unsubtracted_void_m2"] = round(float(g["unsubtracted_void_m2"]), 3)
                if g["sw_rect"] is not None:
                    d["stair_opening_rect_m"] = [round(float(v), 3) for v in g["sw_rect"]]
                    d["opening_free_edges"] = list(g["free_edges"])
        res.slab_results.append(d)
    if info.stairwell.enabled:
        res.stair_results = [
            design_staircase(
                "THANG-1", "Trệt -> Mái", 3.4, 21, 260.0, 1.1, 1.1, 2.2, 130, "B25", "CB300-V", "CB400-V", "CB240-T"
            ).to_dict()
        ]
    return res


def _segment_strictly_enters_rect(x0, y0, x1, y1, rect, eps=0.05) -> bool:
    """Kiểm tra đoạn thẳng (x0,y0)-(x1,y1) có đi xuyên vào vùng trong của rect (rx0,ry0,rx1,ry1) không."""
    rx0, ry0, rx1, ry1 = rect[0] + eps, rect[1] + eps, rect[2] - eps, rect[3] - eps
    if rx0 >= rx1 or ry0 >= ry1:
        return False
    for k in range(21):
        t = k / 20.0
        px = x0 + t * (x1 - x0)
        py = y0 + t * (y1 - y0)
        if rx0 < px < rx1 and ry0 < py < ry1:
            return True
    return False


def _extract_trace_segments(trace):
    xs, ys = list(trace.x or []), list(trace.y or [])
    segs = []
    for i in range(len(xs) - 1):
        if xs[i] is None or xs[i + 1] is None or ys[i] is None or ys[i + 1] is None:
            continue
        segs.append((float(xs[i]), float(ys[i]), float(xs[i + 1]), float(ys[i + 1])))
    return segs


def test_partial_strip_stairwell_sync_design_boq_bbs_2d_dxf():
    """Ô thang bán phần chạy suốt chiều Y (neo Phải như ô S2): trừ đúng, không trừ kép, 2D & DXF không đè lỗ."""
    info_base = ProjectInfo()
    info_base.stairwell.enabled = False
    info_base.ensure_story_layouts()
    res_base = _build_slab_results_like_step4(info_base)

    info = ProjectInfo()
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1
    info.stairwell.full_bay = False
    info.stairwell.width_m = 2.2
    info.stairwell.length_m = float(info.grid.y_spans_m[1])
    info.stairwell.anchor = "Phải"
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 1
    info.ensure_story_layouts()

    # 1. Bước 4 tự cắt kích thước ô S2 về đúng phần hành lang còn lại
    res = _build_slab_results_like_step4(info)
    lvl0 = get_story_slab_level_name(info.stories, 0)
    s2 = next(r for r in res.slab_results if r["story_name"] == lvl0 and r.get("bay_key") == "0-1")
    expected_rem_lx = round(float(info.grid.x_spans_m[0]) - 2.2, 2)
    assert abs(float(s2["lx_m"]) - expected_rem_lx) < 0.02
    assert s2["opening_deducted_in_dims"] is True
    assert float(s2["unsubtracted_void_m2"]) == 0.0
    assert len(s2["opening_free_edges"]) == 1

    # 2. BOQ Bê tông & Ván khuôn KHÔNG trừ kép (trước và sau khi chạy Bước 4 phải khớp nhau)
    cfg = BOQSettings()
    res_empty = ProjectResults()
    c_no_des, _ = calc_concrete_boq(info, res_empty, cfg)
    c_des, _ = calc_concrete_boq(info, res, cfg)
    c_base, _ = calc_concrete_boq(info_base, res_base, cfg)
    v_slab_no_des = next(it.net_qty for it in c_no_des if it.story_name == lvl0 and "Bản sàn" in it.element_name)
    v_slab_des = next(it.net_qty for it in c_des if it.story_name == lvl0 and "Bản sàn" in it.element_name)
    v_slab_base = next(it.net_qty for it in c_base if it.story_name == lvl0 and "Bản sàn" in it.element_name)
    assert abs(v_slab_des - v_slab_no_des) < 0.05
    assert v_slab_des < v_slab_base - 0.5

    fw_no_des = calc_formwork_boq(info, res_empty, cfg)
    fw_des = calc_formwork_boq(info, res, cfg)
    fw_s_no = next(it.net_qty for it in fw_no_des if it.story_name == lvl0 and "Đáy sàn" in it.element_name)
    fw_s_des = next(it.net_qty for it in fw_des if it.story_name == lvl0 and "Đáy sàn" in it.element_name)
    assert abs(fw_s_des - fw_s_no) < 0.1

    # 3. BOQ Thép sàn phải giảm so với khi không có lỗ thang + có ghi chú GC mép 2Ø12
    rb_base, _ = calc_rebar_boq(info_base, res_base, cfg)
    rb_sw, _ = calc_rebar_boq(info, res, cfg)
    kg_base = next(it.net_qty for it in rb_base if it.story_name == lvl0 and "Bản sàn" in it.element_name)
    it_sw = next(it for it in rb_sw if it.story_name == lvl0 and "Bản sàn" in it.element_name)
    assert it_sw.net_qty < kg_base
    assert "GC mép lỗ thang 2Ø12" in it_sw.formula_note

    # 4. BBS có dòng thép gia cường mép lỗ thang 2Ø12 và tổng thép sàn nhỏ hơn phương án không lỗ
    bbs_base = generate_project_bbs_items(info_base, res_base)
    bbs_sw = generate_project_bbs_items(info, res)
    gc_items = [b for b in bbs_sw if "gia cường mép lỗ thang" in b.position_note.lower()]
    assert len(gc_items) == 2
    assert all(b.diameter_mm == 12 and b.bars_per_element == 2 for b in gc_items)
    slab_kg_base = sum(b.total_weight_kg for b in bbs_base if b.component_group == "Bản sàn" and lvl0 in b.element_name)
    slab_kg_sw = sum(b.total_weight_kg for b in bbs_sw if b.component_group == "Bản sàn" and lvl0 in b.element_name)
    assert slab_kg_sw < slab_kg_base

    # 5. Bản vẽ 2D mặt bằng thép sàn: 0 thanh ①② và 0 thanh mũ ③④ đâm xuyên vào vùng lỗ thang sw_rect
    sw_rect = info.get_stairwell_rect_in_bay(0, 0, 1)
    assert sw_rect is not None
    fig_plan = plot_slab_rebar_plan_2d(info, res.slab_results, story_idx=0, dark_bg=True)
    for tr in fig_plan.data:
        nm = str(getattr(tr, "name", "") or "")
        if "Thép lớp dưới" in nm or "Thép lớp trên" in nm:
            for seg in _extract_trace_segments(tr):
                assert not _segment_strictly_enters_rect(*seg, sw_rect), f"Thanh thep {nm} dam xuyen lo thang: {seg}"
    s2_ann = next(a for a in fig_plan.layout.annotations if "<b>S2</b>" in str(a.text or ""))
    assert not (sw_rect[0] < float(s2_ann.x) < sw_rect[2] and sw_rect[1] < float(s2_ann.y) < sw_rect[3])

    # 6. Mặt cắt 2D & DXF hợp lệ
    fig_sec = plot_slab_cross_section_x_2d(info, res.slab_results, story_idx=0, bay_iy=1, dark_bg=True)
    assert len(fig_sec.data) > 0
    dxf_bytes = export_sketches_to_dxf_bytes(info, res)
    assert isinstance(dxf_bytes, (bytes, bytearray)) and len(dxf_bytes) > 1000
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8", errors="ignore")))
    assert len(list(doc.modelspace())) > 50
    assert b"O THANG" in dxf_bytes


def test_corner_l_shaped_stairwell_and_full_bay_stairwell():
    """Ô thang khoét góc chữ L trừ đúng diện tích lỗ (không trừ kép) và có 2 mép GC 2Ø12; ô thang trọn ô bỏ hẳn sàn."""
    # A. Khoét góc chữ L
    info_l = ProjectInfo()
    info_l.stairwell.enabled = True
    info_l.stairwell.bay_ix = 0
    info_l.stairwell.bay_iy = 1
    info_l.stairwell.full_bay = False
    info_l.stairwell.width_m = 2.0
    info_l.stairwell.length_m = 2.2
    info_l.stairwell.anchor = "Phải"
    info_l.stairwell.start_story_index = 0
    info_l.stairwell.end_story_index = 0
    info_l.ensure_story_layouts()

    res_l = _build_slab_results_like_step4(info_l)
    lvl0 = get_story_slab_level_name(info_l.stories, 0)
    s2_l = next(r for r in res_l.slab_results if r["story_name"] == lvl0 and r.get("bay_key") == "0-1")
    assert s2_l["opening_deducted_in_dims"] is False
    assert abs(float(s2_l["unsubtracted_void_m2"]) - 4.4) < 0.05
    assert len(s2_l["opening_free_edges"]) == 2

    sw_rect_l = info_l.get_stairwell_rect_in_bay(0, 0, 1)
    fig_l = plot_slab_rebar_plan_2d(info_l, res_l.slab_results, story_idx=0, dark_bg=False)
    for tr in fig_l.data:
        nm = str(getattr(tr, "name", "") or "")
        if "Thép lớp dưới" in nm or "Thép lớp trên" in nm:
            for seg in _extract_trace_segments(tr):
                assert not _segment_strictly_enters_rect(*seg, sw_rect_l), f"Thanh thep {nm} dam xuyen lo goc: {seg}"

    # B. Ô thang trọn ô (full_bay=True)
    info_f = ProjectInfo()
    info_f.stairwell.enabled = True
    info_f.stairwell.bay_ix = 0
    info_f.stairwell.bay_iy = 1
    info_f.stairwell.full_bay = True
    info_f.stairwell.start_story_index = 0
    info_f.stairwell.end_story_index = 0
    info_f.ensure_story_layouts()
    res_f = _build_slab_results_like_step4(info_f)
    assert all(r.get("bay_key") != "0-1" for r in res_f.slab_results if r["story_name"] == lvl0)
    sw_rect_f = info_f.get_stairwell_rect_in_bay(0, 0, 1)
    fig_f = plot_slab_rebar_plan_2d(info_f, res_f.slab_results, story_idx=0, dark_bg=True)
    for tr in fig_f.data:
        nm = str(getattr(tr, "name", "") or "")
        if "Thép lớp dưới" in nm or "Thép lớp trên" in nm:
            for seg in _extract_trace_segments(tr):
                assert not _segment_strictly_enters_rect(*seg, sw_rect_f), f"Full-bay thang van ve thep san: {seg}"
