"""Kiểm thử Đợt 26A: Xuất AutoCAD .dxf đồng bộ tọa độ cột lệch biên, dầm biên & bỏ cột trống."""

import io
import ezdxf

from exporters.dxf_primitives import _draw_grid_plan
from exporters.dxf_sheets import _build_story_sheet_dxf_bytes, _draw_ground_tie_beam_plan_dxf
from models.project_model import GridSystem, ProjectInfo
from models.result_model import ProjectResults


def _extract_rebar_rects(msp):
    rects = []
    for e in msp.query('LWPOLYLINE[layer=="REBAR"]'):
        pts = list(e.get_points("xy"))
        if len(pts) >= 4:
            xs = [round(p[0], 1) for p in pts]
            ys = [round(p[1], 1) for p in pts]
            rects.append((min(xs), min(ys), max(xs), max(ys)))
    return rects


def test_dxf_grid_plan_and_story_sheet_respect_eccentric_and_inactive_columns():
    info = ProjectInfo(grid=GridSystem(x_spans_m=[4.0, 4.0], y_spans_m=[4.0, 4.0]))
    info.ensure_story_layouts()
    # Bỏ cột giữa 2-B -> chỉ còn 8/9 cột được vẽ trên mọi mặt bằng DXF
    info.column_layout["2-B"]["active"] = False
    res = ProjectResults()

    # 1. Mặt bằng tổng _draw_grid_plan
    doc1 = ezdxf.new("R2010")
    msp1 = doc1.modelspace()
    _draw_grid_plan(msp1, info, 200, 300)
    rects1 = _extract_rebar_rects(msp1)
    assert len(rects1) == 8
    # Cột góc 1-A phải ép phẳng biên (0.0, 0.0) -> (300.0, 200.0)
    assert (0.0, 0.0, 300.0, 200.0) in rects1
    # Không có cột nào nằm tại tâm (4000, 4000)
    assert all(not (3800.0 <= r[0] <= 4000.0 and 3800.0 <= r[1] <= 4000.0) for r in rects1)

    # 2. Mặt bằng đà kiềng _draw_ground_tie_beam_plan_dxf
    doc2 = ezdxf.new("R2010")
    msp2 = doc2.modelspace()
    _draw_ground_tie_beam_plan_dxf(msp2, 0.0, 0.0, info, res)
    rects2 = _extract_rebar_rects(msp2)
    assert len(rects2) == 8
    assert (0.0, 0.0, 300.0, 200.0) in rects2

    # 3. Tờ bản vẽ từng tầng KC-02
    raw_bytes = _build_story_sheet_dxf_bytes(info, res, story_index=0, sheet_code="KC-02", paper_size="A3")
    doc3 = ezdxf.read(io.StringIO(raw_bytes.decode("utf-8")))
    msp3 = doc3.modelspace()
    rects3 = _extract_rebar_rects(msp3)
    assert len(rects3) == 8
    assert (0.0, 0.0, 300.0, 200.0) in rects3
    texts3 = [e.dxf.text for e in msp3.query("TEXT")]
    assert any("C1-A" in t for t in texts3)
    assert all("C2-B" not in t for t in texts3)
