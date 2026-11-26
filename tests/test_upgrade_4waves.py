"""Bộ pytest kiểm chứng trọn bộ nâng cấp 4 đợt (TCVN 5574:2018 & TCVN 2737:2023)."""

import io

import ezdxf
from docx import Document

from core.analysis.building_analysis import analyze_full_building
from core.analysis.load_transfer import build_full_load_transfer_report
from core.boq.boq_aggregator import aggregate_project_boq
from core.loads.dead_live_load import (
    calc_live_load_reduction_psi_n,
    calc_wall_line_load,
)
from exporters.dxf_sketch_exporter import export_sketches_to_dxf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import (
    ProjectInfo,
    SlabLoadConfig,
    SlabPartitionWall,
    SpecialLoadItem,
    StoryBeam,
)
from models.result_model import ProjectResults
from utils.plotting import (
    plot_load_transfer_plan,
    plot_load_transfer_sankey,
    plot_story_framing_plan,
    plot_story_plan,
)


def _make_rich_project() -> ProjectInfo:
    """Tạo dự án nhà phố 4 tầng kích hoạt đầy đủ tính năng mới của 4 đợt nâng cấp."""
    info = ProjectInfo(
        project_name="Nhà phố 4 tầng Full Upgrade",
        location="TP. Hồ Chí Minh",
        wind_gf=0.92,
        parapet_height_m=1.2,
        balcony_railing_kN_m=2.0,
    )
    info.ensure_story_layouts()

    # 1. Ban công mặt tiền tầng 2 & 3
    info.stories[1].front_cantilever_m = 1.2
    info.stories[2].front_cantilever_m = 1.2

    # 2. Cấu hình ô cầu thang bộ chiếm một phần ô (0-1) từ T1 đến T3
    info.stairwell.enabled = True
    info.stairwell.bay_ix = 0
    info.stairwell.bay_iy = 1
    info.stairwell.full_bay = False
    info.stairwell.width_m = 2.2
    info.stairwell.length_m = 4.0
    info.stairwell.anchor = "Trái"
    info.stairwell.span_direction = "Y"
    info.stairwell.start_story_index = 0
    info.stairwell.end_story_index = 2

    # 3. Thêm dầm phụ DP1 vào ô (0-2) tầng Lầu 1 và gắn tường gạch nhẹ AAC trên DP1
    info.stories[1].beams.append(
        StoryBeam(
            beam_id="DP-1-1",
            label="DP1",
            beam_type="Dầm phụ",
            x1_m=0.0,
            y1_m=10.45,
            x2_m=4.5,
            y2_m=10.45,
            b_mm=200,
            h_mm=300,
            active=True,
            is_secondary=True,
        )
    )
    info.ensure_story_layouts()
    for w in info.stories[1].walls:
        if w.beam_id == "DP-1-1":
            w.thickness_mm = 100
            w.brick_type = "tuong_gach_nhe_aac"
            w.opening_ratio = 0.10
            w.custom_height_m = 2.8

    # 4. Tải riêng ô sàn WC (Preset riêng + tải bổ sung + ghi đè qk) và tường ngăn trên sàn
    info.stories[1].bay_loads["0-0"] = SlabLoadConfig(
        finishing_preset="WC / Khu ướt (Chống thấm)",
        extra_dead_kN_m2=0.8,
        partition_equiv_kN_m2=0.5,
        qk_override_kN_m2=2.5,
    )
    info.stories[1].slab_partition_walls.append(
        SlabPartitionWall(
            wall_id="SPW-1-1",
            bay_key="0-3",
            name="Tường ngăn phòng ngủ",
            length_m=3.0,
            height_m=3.1,
            thickness_mm=100,
            opening_ratio=0.15,
            brick_type="tuong_gach_ong_xay_vua",
        )
    )

    # 5. Tải đặc biệt (Bồn nước mái)
    info.special_loads.append(
        SpecialLoadItem(
            load_id="SP-ROOF-1",
            name="Bồn nước Inox 2000L",
            story_index=3,
            bay_key="0-0",
            gk_kN=22.0,
            qk_kN=2.0,
        )
    )
    return info


def test_wall_materials_aac_and_lightweight_partition():
    """Kiểm chứng tải đường tường gạch nhẹ AAC và vách nhẹ thạch cao/kính nhẹ hơn gạch đặc."""
    w_dac = calc_wall_line_load(3.0, 100, "tuong_gach_dac", opening_ratio=0.0)
    w_aac = calc_wall_line_load(3.0, 100, "tuong_gach_nhe_aac", opening_ratio=0.0)
    w_dry = calc_wall_line_load(3.0, 100, "vach_thach_cao_kinh", opening_ratio=0.0)

    assert w_dac["gd_kN_m"] > w_aac["gd_kN_m"] > w_dry["gd_kN_m"] > 0.0
    assert abs(w_dry["gk_kN_m"] - (0.1 * 3.5 * 3.0)) < 0.01


def test_stairwell_full_and_partial_bay_conservation():
    """Kiểm chứng truyền tải 4 cấp bảo toàn 100% cho cả cầu thang toàn ô và một phần ô."""
    # Trường hợp 1: Cầu thang chiếm trọn ô (full_bay=True)
    info_full = ProjectInfo()
    info_full.ensure_story_layouts()
    info_full.stairwell.enabled = True
    info_full.stairwell.bay_ix = 0
    info_full.stairwell.bay_iy = 1
    info_full.stairwell.full_bay = True
    info_full.stairwell.start_story_index = 0
    info_full.stairwell.end_story_index = 2

    rep_full = build_full_load_transfer_report(info_full)
    assert rep_full.balance_ok
    stair_items = [s for s in rep_full.slab_items if s.sub_type == "Cầu thang"]
    assert len(stair_items) == 3
    assert not any(
        s.story_index in (0, 1, 2) and s.bay_key == "0-1" and s.sub_type != "Cầu thang"
        for s in rep_full.slab_items
    )

    # Trường hợp 2: Cầu thang chiếm một phần ô (full_bay=False) -> tự tách diện tích thang + sàn còn lại
    info_part = ProjectInfo()
    info_part.ensure_story_layouts()
    info_part.stairwell.enabled = True
    info_part.stairwell.bay_ix = 0
    info_part.stairwell.bay_iy = 1
    info_part.stairwell.full_bay = False
    info_part.stairwell.width_m = 2.2
    info_part.stairwell.length_m = 4.0
    info_part.stairwell.span_direction = "X"
    info_part.stairwell.start_story_index = 0
    info_part.stairwell.end_story_index = 1

    rep_part = build_full_load_transfer_report(info_part)
    assert rep_part.balance_ok
    bay_items_t2 = [s for s in rep_part.slab_items if s.story_index == 1 and s.bay_key == "0-1"]
    assert len(bay_items_t2) == 2
    assert abs(sum(s.area_m2 for s in bay_items_t2) - (4.5 * 4.0)) < 0.05


def test_full_upgrade_load_transfer_and_fem_sync():
    """Kiểm chứng bảo toàn tải 4 cấp và sai lệch đối chiếu Tab 2 ↔ FEM <= 1% với đủ tính năng mới."""
    info = _make_rich_project()
    rep = build_full_load_transfer_report(info)

    assert rep.balance_ok
    assert rep.balance_err_std_kN <= 0.1
    assert rep.balance_err_des_kN <= 0.1
    assert rep.source_totals_des_kN.get("Tường ngăn trên sàn", 0.0) > 0.0
    assert rep.source_totals_des_kN.get("Lan can & Tải đặc biệt", 0.0) > 0.0
    assert len(rep.special_load_items) == 1

    # Dầm phụ DP1 có tường gạch AAC truyền vào tải tường
    dp_lt = next(b for b in rep.beam_items if b.story_index == 1 and b.beam_id == "DP-1-1")
    assert dp_lt.g_wall_des_kN_m > 0.0

    # Giải toàn bộ khung X, khung Y & dầm phụ -> kiểm tra đối chiếu chéo Tab 2 ↔ FEM
    full_res = analyze_full_building(info, include_wind=True, use_wall_layout=True)
    assert full_res.lt_vs_fem_diff_pct <= 1.0
    assert any(d["beam_id"].startswith("DP1") and d["g_wall_kN_m"] > 0.0 for d in full_res.secondary_beam_loads)


def test_live_load_reduction_psi_n_conservation():
    """Kiểm chứng bật giảm hoạt tải theo số tầng ψ_n giảm lực nén móng nhưng vẫn bảo toàn 100% cân bằng."""
    assert calc_live_load_reduction_psi_n(1, 18.0) == 1.0
    assert 0.50 <= calc_live_load_reduction_psi_n(4, 18.0) < 1.0

    info = _make_rich_project()
    info.use_live_load_reduction = False
    rep_full = build_full_load_transfer_report(info)

    info.use_live_load_reduction = True
    rep_red = build_full_load_transfer_report(info)

    assert rep_red.balance_ok
    assert rep_red.live_load_reduction_applied is True
    assert rep_red.live_load_reduction_des_kN > 0.0
    assert rep_red.total_at_foundations_des_kN < rep_full.total_at_foundations_des_kN
    assert abs(
        rep_red.total_source_des_kN - (rep_red.total_at_foundations_des_kN + rep_red.live_load_reduction_des_kN)
    ) <= 0.1
    t1_cols = [c for c in rep_red.column_story_items if c.story_index == 0]
    assert all(0.50 <= c.psi_n < 1.0 for c in t1_cols)


def test_serialization_plotting_and_word_dxf_exporters():
    """Kiểm chứng JSON round-trip, vẽ mặt bằng/Sankey và xuất Word/DXF chứa đầy đủ đối tượng nâng cấp."""
    info = _make_rich_project()
    restored = ProjectInfo.from_dict(info.to_dict())

    assert restored.wind_gf == 0.92
    assert restored.parapet_height_m == 1.2
    assert restored.balcony_railing_kN_m == 2.0
    assert restored.stairwell.enabled is True
    assert restored.stairwell.full_bay is False
    assert len(restored.special_loads) == 1
    assert "0-0" in restored.stories[1].bay_loads
    assert len(restored.stories[1].slab_partition_walls) == 1

    rep = build_full_load_transfer_report(restored)
    assert plot_story_plan(restored, story_index=1) is not None
    assert plot_story_framing_plan(restored, story_index=1, show_walls=True) is not None
    assert plot_load_transfer_sankey(rep) is not None
    assert plot_load_transfer_plan(restored, rep, story_index=1) is not None

    results = ProjectResults()
    boq = aggregate_project_boq(restored, results)
    word_bytes = export_report_to_word_bytes(restored, results, boq)
    doc = Document(io.BytesIO(word_bytes))
    doc_text = "\n".join(p.text for p in doc.paragraphs)
    for tbl in doc.tables:
        for row in tbl.rows:
            doc_text += "\n" + " ".join(c.text for c in row.cells)
    assert "Bồn nước Inox 2000L" in doc_text
    assert "0.92" in doc_text

    dxf_bytes = export_sketches_to_dxf_bytes(restored, results)
    dxf_doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    assert "STAIR" in dxf_doc.layers
    assert "SEC_BEAM" in dxf_doc.layers
    layers_used = {ent.dxf.layer for ent in dxf_doc.modelspace()}
    assert "STAIR" in layers_used
    assert "SEC_BEAM" in layers_used