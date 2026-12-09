"""tests/test_ux_hover_lock_cad.py
Kiểm thử hồi quy 3 yêu cầu UX & Bản vẽ CAD:
1. Bỏ toàn bộ nút/cột ✨ Soi ở các tab Cột, Dầm, Sàn, Cầu thang; hover gần cấu kiện hiện đầy đủ thông số.
2. Quay lại xem tab đã mở khóa (kể cả sau khi Áp dụng Tab 6 hoặc đổi loại móng ở Phần ngầm) vẫn giữ mở khóa;
   chỉ khi sửa bất kỳ thông số nào mới chuyển dirty và khóa lại các tab phía sau.
3. Nhãn dầm tách hẳn khỏi nét dầm, không có nền che đứt nét, có cột định vị giao trục chuẩn AutoCAD TCVN.
"""

from pathlib import Path

from core.design.preliminary_sizing import calc_preliminary_sizing, apply_detailed_preliminary_to_project
from core.loads.dead_live_load import get_default_finishing_layers
from core.workflow_state import (
    commit_node,
    evaluate_node_status,
    is_node_confirmed,
    is_p1_subtab_unlocked,
    is_p1_top_tab_unlocked,
    is_step_unlocked,
)
from models.project_model import ProjectInfo
from ui.components.p1_layered_adapter import build_layered_plan_for_subtab, build_subtab_payload
from ui.pages.p1_project_setup import _build_p1_project_info_payload


def test_no_soi_controls_in_p1_project_setup():
    txt = Path("ui/pages/p1_project_setup.py").read_text(encoding="utf-8")
    assert "✨ Soi" not in txt


def test_hover_hit_layers_and_cad_beam_label_offset():
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stairwell.enabled = True

    for subtab in ("col", "beam", "slab", "stair"):
        fig = build_layered_plan_for_subtab(
            info=info,
            story_index=0,
            subtab_id=subtab,
            floor_label="Tầng 2",
        )
        assert fig.layout.hovermode == "closest"
        assert (fig.layout.hoverdistance or 0) >= 24
        hit_traces = [
            t for t in fig.data
            if isinstance(t.meta, dict) and t.meta.get("layer") == "hover_hit"
        ]
        assert len(hit_traces) == 1
        assert len(hit_traces[0].x) > 0
        assert all(bool(s) for s in hit_traces[0].text)

    # Kiểm tra riêng bản vẽ Dầm chuẩn AutoCAD TCVN
    fig_beam = build_layered_plan_for_subtab(
        info=info,
        story_index=0,
        subtab_id="beam",
        floor_label="Tầng 2",
    )
    layers_beam = {
        t.meta.get("layer") for t in fig_beam.data
        if isinstance(t.meta, dict) and "layer" in t.meta
    }
    assert "beam" in layers_beam
    assert "context_column" in layers_beam
    assert "dim_tick" in layers_beam

    # Kiểm tra nhãn dầm không còn nền che đứt nét và tách hẳn ra ngoài thân dầm
    beam_annos = [a for a in fig_beam.layout.annotations if "(" in str(a.text) and "x" in str(a.text)]
    assert len(beam_annos) >= 2
    for a in beam_annos:
        assert a.bgcolor in (None, "rgba(0,0,0,0)")
        if a.textangle == -90:
            assert (a.xshift or 0) <= -10
        else:
            assert a.yanchor == "bottom"
            assert (a.yshift or 0) >= 5


def test_revisiting_confirmed_tabs_stays_unlocked_until_edited():
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    k_ecc = 1.25
    store = {}

    # 1. Xác nhận Tab 1.1 (Thông tin dự án)
    p_info = _build_p1_project_info_payload(info)
    commit_node("step1_project_info", p_info, store=store)
    assert is_p1_top_tab_unlocked("inputs", store=store) is True

    # 2. Tạo bản nháp sơ bộ và sửa thử kích thước trong draft (giống người dùng thao tác thực tế)
    report = calc_preliminary_sizing(info, layers, k_ecc)
    all_det = report.detailed_elements
    draft = {el.uid: (int(el.rec_b_mm), int(el.rec_h_mm)) for el in all_det}
    first_beam = next(el for el in all_det if el.category == "Dầm")
    draft[first_beam.uid] = (200, 450)
    first_col = next(el for el in all_det if el.category == "Cột")
    draft[first_col.uid] = (250, 350)

    # 3. Xác nhận tuần tự 5 sub-tab: col -> beam -> slab -> stair -> substructure
    for sid in ("col", "beam", "slab", "wall", "stair", "substructure"):
        assert is_p1_subtab_unlocked(sid, store=store) is True
        if sid == "substructure":
            # Đổi loại móng ở Tab 5 Phần ngầm (không được phép làm khóa Tab 1.1!)
            info.soil.foundation_type = "Móng cọc ép"
        pl = build_subtab_payload(sid, info, draft, all_det, k_ecc)
        commit_node(f"step1_{sid}", pl, store=store)

    # 4. Sang Tab 6 nhấn Áp dụng toàn bộ cấu kiện (ghi đè draft vào info.stories)
    apply_detailed_preliminary_to_project(info, draft, report)
    report_after = calc_preliminary_sizing(info, layers, k_ecc)
    all_det_after = report_after.detailed_elements
    pl_ov = build_subtab_payload("overview_3d", info, draft, all_det_after, k_ecc)
    commit_node("step1_overview_3d", pl_ov, store=store)
    assert is_step_unlocked("step2", store=store) is True

    # 5. Quay lại xem TẤT CẢ các tab từ 1.1 -> 1.2 (col..overview_3d) mà KHÔNG sửa gì -> PHẢI GIỮ MỞ KHÓA!
    assert evaluate_node_status("step1_project_info", _build_p1_project_info_payload(info), store=store) == "confirmed"
    for sid in ("col", "beam", "slab", "wall", "stair", "substructure", "overview_3d"):
        pl_revisit = build_subtab_payload(sid, info, draft, all_det_after, k_ecc)
        assert evaluate_node_status(f"step1_{sid}", pl_revisit, store=store) == "confirmed", f"Tab {sid} bi khoa oan!"
        assert is_node_confirmed(f"step1_{sid}", store=store) is True
    assert is_step_unlocked("step2", store=store) is True

    # 6. Sửa 1 thông số bất kỳ trong Tab Dầm -> PHẢI chuyển dirty và khóa ngay các tab phía sau!
    draft[first_beam.uid] = (250, 500)
    pl_beam_edited = build_subtab_payload("beam", info, draft, all_det_after, k_ecc)
    assert evaluate_node_status("step1_beam", pl_beam_edited, store=store) == "dirty"
    assert is_p1_subtab_unlocked("slab", store=store) is False
    assert is_step_unlocked("step2", store=store) is False
