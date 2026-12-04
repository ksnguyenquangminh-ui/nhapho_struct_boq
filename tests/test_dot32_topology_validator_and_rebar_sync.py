"""Bộ kiểm định Đợt 32: Kiểm định Tô-pô Cột–Dầm–Sàn (bắt lỗi lơ lửng, cho phép công-xôn & vượt nhịp) và đồng bộ cốt thép Bước 4."""

from core.design.slab_design import design_slab_panel
from core.geometry.topology_validator import validate_project_topology, validate_story_topology
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from ui.components.p4_design_helpers import _autogenerate_slabs_with_keys


def test_dot32_floating_beams_and_slab_detected_as_errors():
    info = ProjectInfo(project_name="Test Lơ Lửng 32")
    info.grid.x_spans_m = [4.0]
    info.grid.y_spans_m = [4.0, 4.0]
    info.ensure_story_layouts()

    # Tầng 4: bỏ cả 2 cột trục C (1-C, 2-C) và tắt 2 dầm dọc nối từ trục B sang trục C
    # Nhưng vẫn để dầm ngang trục C (BX-C-0) và ô sàn 0-1 bật -> tạo cụm dầm & sàn lơ lửng 0 gối cột!
    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-C"]["active"] = False
    lay_t4["2-C"]["active"] = False
    for bm in info.stories[3].beams:
        if bm.beam_id in ("BY-1-1", "BY-2-1"):
            bm.active = False

    rep = validate_story_topology(info, 3)
    assert rep.has_errors is True
    assert rep.beam_roles["BX-C-0"].role == "floating"
    assert any("BX-C-0" in e for e in rep.errors)


def test_dot32_valid_cantilever_beam_and_cantilever_slab_allowed_and_synced_step4():
    info = ProjectInfo(project_name="Test Công-Xôn 32")
    info.grid.x_spans_m = [4.0]
    info.grid.y_spans_m = [4.0, 1.5]
    info.ensure_story_layouts()

    # Tầng 4: bỏ 2 cột đầu mút trục C (1-C, 2-C), giữ 2 dầm dọc BY-1-1 & BY-2-1 vươn 1.5m (dầm công-xôn hợp lệ!)
    lay_t4 = info.get_story_column_layout(3)
    lay_t4["1-C"]["active"] = False
    lay_t4["2-C"]["active"] = False
    rep_cs = validate_story_topology(info, 3)
    assert rep_cs.has_errors is False
    assert rep_cs.beam_roles["BY-1-1"].is_cantilever is True
    assert rep_cs.beam_roles["BY-2-1"].is_cantilever is True

    # Tiếp theo: tắt luôn 2 dầm dọc & dầm ngoài trục C -> ô sàn (0-1) chỉ còn đúng 1 cạnh đỡ trục B (1.5m <= 2.0m) -> Sàn công-xôn hợp lệ!
    for bm in info.stories[3].beams:
        if bm.beam_id in ("BY-1-1", "BY-2-1", "BX-C-0"):
            bm.active = False
    rep_sl = validate_story_topology(info, 3)
    assert rep_sl.has_errors is False
    assert rep_sl.slab_roles["0-1"].role == "cantilever_slab"
    assert rep_sl.slab_roles["0-1"].edge_condition_override == "cong_xon"

    # Kiểm tra đồng bộ Bước 4: _autogenerate_slabs_with_keys tự gán edge_condition="cong_xon" cho ô sàn 0-1 trên Tầng Mái
    slabs, kmap = _autogenerate_slabs_with_keys(info)
    target_sl = next(
        p for p in slabs
        if kmap.get((p.story_name, p.id), (-1, "", 0))[0] == 3 and kmap.get((p.story_name, p.id), (-1, "", 0))[1] == "0-1"
    )
    assert target_sl.edge_condition == "cong_xon"
    res_sl = design_slab_panel(target_sl, "B25", "CB300-V", get_default_finishing_layers())
    assert res_sl.top_short.moment_kNm_m > 0.0


def test_dot32_bridging_beam_across_removed_middle_column():
    info = ProjectInfo(project_name="Test Vượt Nhịp 32")
    info.grid.x_spans_m = [3.5, 3.5]
    info.grid.y_spans_m = [4.0]
    info.ensure_story_layouts()

    # Bỏ cột giữa 2-A ở Tầng 4 -> dầm BX-A-0 & BX-A-1 trở thành dầm vượt nhịp 7.0m hợp lệ
    info.get_story_column_layout(3)["2-A"]["active"] = False
    rep = validate_story_topology(info, 3)
    assert rep.has_errors is False
    assert rep.beam_roles["BX-A-0"].role == "bridging"
    assert abs(rep.beam_roles["BX-A-0"].effective_span_m - 7.0) < 1e-3

    # Kiểm tra cột lơ lửng cấp toàn dự án (bỏ cột 2-A ở Tầng 1 nhưng giữ ở Tầng 2)
    info.get_story_column_layout(0)["2-A"]["active"] = False
    proj_rep = validate_project_topology(info)
    assert proj_rep.has_errors is True
    assert any("Cột lơ lửng" in e for e in proj_rep.errors)
