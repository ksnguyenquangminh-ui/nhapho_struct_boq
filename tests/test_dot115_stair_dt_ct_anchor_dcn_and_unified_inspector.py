"""Kiểm thử Đợt 115: Bỏ bảng Hình 1, gộp Thang máy vào Inspector Hình 2, neo DT/CT, cảnh báo thiếu DT/CT & chọn Có/Không DCN."""

from __future__ import annotations

from pathlib import Path

from core.analysis.load_transfer import build_full_load_transfer_report
from core.analysis.load_transfer_geometry import prioritize_stair_dt_ct_targets
from core.design.stair_design import design_staircase
from core.geometry.aux_cad_sync import apply_story_stair_cad_commit, build_story_stair_cad_payload
from core.geometry.beam_cad_sync import (
    apply_plinth_beam_cad_commit,
    apply_story_beam_cad_commit,
    build_plinth_beam_cad_payload,
    build_story_beam_cad_payload,
)
from core.loads.dead_live_load import calc_stairwell_plan_loads
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parent.parent


def test_dot115_dt_ct_anchor_warning_and_load_transfer_priority() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    tot_w = float(info.grid.total_width_m)

    # 1. Chưa vẽ DT/CT -> payload phải báo missing_dt=True, missing_ct=True
    pl_empty = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    assert pl_empty["stair_beam_status"]["missing_dt"] is True
    assert pl_empty["stair_beam_status"]["missing_ct"] is True

    # 2. Vẽ 1 Dầm chiếu tới DT1 ở Sàn Tầng 2 (y=6.0m) và 1 Dầm chân thang CT1 ở Đà kiềng
    bm_pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    bms = list(bm_pl["beams"])
    bms.append(
        {
            "beam_id": "DT-0-1-115",
            "label": "DT1",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "stair_beam_role": "DT",
            "end_release": "semi_fixed",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0, "y1_m": 6.0, "x2_m": tot_w, "y2_m": 6.0,
            "b_mm": 200, "h_mm": 350,
        }
    )
    apply_story_beam_cad_commit(info, 0, bms, [], {}, lock_after_commit=True)

    dk_pl = build_plinth_beam_cad_payload(info, locked=False)
    dks = list(dk_pl["beams"])
    dks.append(
        {
            "beam_id": "DK-CAD-CT-115",
            "label": "CT1",
            "beam_type": "Đà kiềng",
            "position_role": "Dầm giữa",
            "stair_beam_role": "CT",
            "is_secondary": True,
            "active": True,
            "x1_m": 0.0, "y1_m": 2.5, "x2_m": tot_w, "y2_m": 2.5,
            "b_mm": 200, "h_mm": 350,
        }
    )
    apply_plinth_beam_cad_commit(info, dks, lock_after_commit=True)

    # 3. Sang tab Cầu thang: tự nhận diện DT1 & CT1, không còn cảnh báo thiếu
    pl_ready = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    assert pl_ready["stair_beam_status"]["missing_dt"] is False
    assert pl_ready["stair_beam_status"]["missing_ct"] is False
    assert any(b["beam_id"] == "DT-0-1-115" for b in pl_ready["dt_beams"])
    assert any(b["beam_id"] == "DK-CAD-CT-115" for b in pl_ready["ct_beams"])

    # 4. Neo cầu thang Trái / Giữa / Phải trên DT1 + cấu hình Thang máy từ Inspector Hình 2
    w_st = min(2.4, tot_w)
    for anc, expected_x0 in (("Trái", 0.0), ("Giữa", 0.5 * (tot_w - w_st)), ("Phải", tot_w - w_st)):
        sw_ed = dict(
            pl_ready["stair"],
            enabled=True,
            landing_dt_beam_id="DT-0-1-115",
            foot_ct_beam_id="DK-CAD-CT-115",
            dt_anchor=anc,
            dt_extend_side=1,
            width_m=w_st,
            length_m=3.5,
            has_landing_beam=False,
        )
        ev_ed = dict(
            pl_ready["elevator"],
            enabled=True,
            capacity_kg=630,
            shaft_type="vach_btct",
            pit_depth_m=1.5,
            pit_wall_mm=250,
            pit_slab_mm=300,
            overhead_beam_h_mm=400,
        )
        apply_story_stair_cad_commit(info, sw_ed, ev_ed)
        assert info.stairwell.full_bay is False
        assert info.stairwell.has_landing_beam is False
        assert info.elevator.capacity_kg == 630 and info.elevator.shaft_type == "vach_btct"
        assert info.elevator.pit_wall_mm == 250 and info.elevator.overhead_beam_h_mm == 400
        pl_chk = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
        rect = pl_chk["stair"]["rect"]
        assert rect is not None
        assert abs(rect[0] - expected_x0) < 0.05
        # Mép ô bậc thang phải dừng đúng mép trong dầm DT (6.0 + b_dt/2 = 6.10 m), không ăn vào thân dầm
        assert abs(rect[1] - 6.10) < 0.02 or abs(rect[3] - 5.90) < 0.02

    # 5. Truyền tải ưu tiên trực tiếp vào DT1 & bảo toàn 100% diện tích
    active_ids = {b.beam_id for b in info.stories[0].beams if b.active}
    prio = prioritize_stair_dt_ct_targets(
        info.stories[0], (0.5 * (tot_w - w_st), 6.0, 0.5 * (tot_w + w_st), 9.5), active_ids,
        [("BX-A-0", 4.2, "X"), ("BX-B-0", 4.2, "X")],
        landing_dt_beam_id="DT-0-1-115",
    )
    assert abs(sum(a for _, a, _ in prio) - 8.4) < 1e-6
    assert any(eid == "DT-0-1-115" and a >= 4.19 for eid, a, _ in prio)

    lt = build_full_load_transfer_report(info)
    assert lt is not None


def test_dot115_no_dcn_option_and_ui_contracts() -> None:
    info = ProjectInfo()
    info.stairwell.enabled = True
    info.stairwell.stair_type_code = "2_ve_chu_U"

    info.stairwell.has_landing_beam = True
    ld_with = calc_stairwell_plan_loads(3.4, info.stairwell)
    res_with = design_staircase(
        "TH-1", "T1-T3", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130,
        "B25", "CB300-V", "CB400-V", "CB240-T",
        stair_type_code="2_ve_chu_U", has_landing_beam=True,
    )

    info.stairwell.has_landing_beam = False
    ld_no = calc_stairwell_plan_loads(3.4, info.stairwell)
    res_no = design_staircase(
        "TH-1", "T1-T3", 3.4, 21, 260.0, 1.1, 1.1, 2.4, 130,
        "B25", "CB300-V", "CB400-V", "CB240-T",
        stair_type_code="2_ve_chu_U", has_landing_beam=False,
    )

    assert ld_with["n_dcn"] == 1 and ld_no["n_dcn"] == 0
    assert ld_no["G_tot_d_kN"] < ld_with["G_tot_d_kN"]
    assert res_with.has_landing_beam is True and res_no.has_landing_beam is False
    assert res_no.landing_beam_size == "Không dùng DCN"
    assert res_no.M_span_kNm_m > res_with.M_span_kNm_m

    # Kiểm tra hợp đồng giao diện: bỏ bảng Hình 1, bỏ Chiếm trọn ô lưới, gộp Thang máy vào Hình 2
    p1_panel = (ROOT / "ui/components/p1_stair_draw_panel.py").read_text(encoding="utf-8")
    assert "2. Bảng Thông số Chi tiết Cầu thang" not in p1_panel
    assert "Quay về Tab Dầm vẽ DT / CT" in p1_panel

    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    assert "insSwFull" not in laux
    assert "Chiếm trọn ô lưới" not in laux
    for tok in (
        "btnInsTabStair",
        "btnInsTabElev",
        "insSwDtId",
        "insSwDtAnc",
        "insSwHasDcn",
        "insEvCap",
        "insEvShType",
        "insEvPitD",
        "AUD-STAIR-NODT",
        "AUD-STAIR-NOCT",
    ):
        assert tok in laux, f"Thiếu '{tok}' trong layer_aux_cad.js"
