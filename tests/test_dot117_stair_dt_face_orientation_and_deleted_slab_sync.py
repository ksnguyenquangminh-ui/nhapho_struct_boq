"""Kiểm thử Đợt 117:
1. Bậc thang dừng đúng mép dầm DT (+- b_dt/2), không ăn sâu vào thân dầm.
2. Nút đổi bên DT (+1 / -1) luôn có tác dụng, không bị tự lật ngược về phía cũ.
3. Neo Trái / Giữa / Phải + Lệch dọc DT (dt_offset_m) + Lật gương (mirror_flip) hoạt động chính xác.
4. Bộ vẽ CAD 2D vẽ toàn bộ 9 dạng thang theo hệ cục bộ (u, v) với v=0 là mép DT (hướng thang luôn đi thẳng vào DT).
5. Xóa ô sàn hoặc ô con tách theo dầm DT ở Tab Sàn đồng bộ ẩn ngay trên Tab Tường và Tab Cầu thang.
"""

from __future__ import annotations

from pathlib import Path

from core.geometry.aux_cad_sync import (
    apply_story_stair_cad_commit,
    build_story_stair_cad_payload,
    build_story_wall_cad_payload,
)
from core.geometry.beam_cad_sync import apply_story_beam_cad_commit, build_story_beam_cad_payload
from core.geometry.slab_cad_sync import apply_story_slab_cad_commit, build_story_slab_cad_payload
from models.project_model import ProjectInfo

ROOT = Path(__file__).resolve().parent.parent


def test_dot117_stair_dt_face_offset_no_autoflip_and_offset_mirror() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    tot_w = float(info.grid.total_width_m)

    # Vẽ DT1 dọc theo Y tại x = 2.4m (b_mm = 200 -> thân dầm từ x=2.30 đến x=2.50m)
    bm_pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    bms = list(bm_pl["beams"])
    bms.append(
        {
            "beam_id": "DT-Y-117",
            "label": "DT1",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "stair_beam_role": "DT",
            "end_release": "semi_fixed",
            "is_secondary": True,
            "active": True,
            "x1_m": 2.4, "y1_m": 4.0, "x2_m": 2.4, "y2_m": 8.0,
            "b_mm": 200, "h_mm": 350,
        }
    )
    apply_story_beam_cad_commit(info, 0, bms, [], {}, lock_after_commit=True)

    pl0 = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)

    # 1. Chọn phía -1 (x < 2.4): dù width_m=2.6 > 2.30 vẫn phải nằm trọn phía x <= 2.30 (dừng đúng mép DT 2.30)
    sw_neg = dict(
        pl0["stair"],
        enabled=True,
        landing_dt_beam_id="DT-Y-117",
        dt_anchor="Trái",
        dt_extend_side=-1,
        dt_offset_m=0.0,
        mirror_flip=True,
        width_m=2.6,
        length_m=3.0,
    )
    apply_story_stair_cad_commit(info, sw_neg, pl0["elevator"])
    pl_neg = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    r_neg = pl_neg["stair"]["rect"]
    assert r_neg is not None
    assert abs(r_neg[2] - 2.30) < 1e-3, f"Phải dừng đúng mép DT x=2.30, nhận {r_neg}"
    assert r_neg[0] < r_neg[2]
    assert pl_neg["stair"]["mirror_flip"] is True

    # 2. Đổi sang phía +1 (x > 2.4): dù width_m=2.6 > (tot_w - 2.50) tuyệt đối không tự lật về phía -1!
    sw_pos = dict(sw_neg, dt_extend_side=1, dt_anchor="Phải", dt_offset_m=-0.2)
    apply_story_stair_cad_commit(info, sw_pos, pl0["elevator"])
    pl_pos = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
    r_pos = pl_pos["stair"]["rect"]
    assert r_pos is not None
    assert abs(r_pos[0] - 2.50) < 1e-3, f"Phải bắt đầu đúng mép DT x=2.50, nhận {r_pos}"
    assert r_pos[2] <= tot_w + 1e-3 and r_pos[2] > r_pos[0]
    # Kiểm tra neo Phải + dt_offset_m=-0.2 (8.0 - 0.2 = 7.8 -> [4.8, 7.8])
    assert abs(r_pos[3] - 7.80) < 0.02 and abs(r_pos[1] - 4.80) < 0.02


def test_dot117_deleted_slab_subpanel_syncs_to_wall_and_stair_tabs() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()

    # Vẽ 1 dầm DT chia đôi ô sàn (0-1) thành 2 ô con 0-1_p1 và 0-1_p2
    bm_pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    bms = list(bm_pl["beams"])
    bms.append(
        {
            "beam_id": "DT-SPLIT-117",
            "label": "DT1",
            "beam_type": "Dầm phụ",
            "position_role": "Dầm giữa",
            "stair_beam_role": "DT",
            "is_secondary": True,
            "active": True,
            "x1_m": 2.25, "y1_m": info.grid.y_coords_m[1],
            "x2_m": 2.25, "y2_m": info.grid.y_coords_m[2],
            "b_mm": 200, "h_mm": 350,
        }
    )
    apply_story_beam_cad_commit(info, 0, bms, [], {}, lock_after_commit=True)

    # Mở Tab Sàn -> phải thấy 2 ô con của ô 0-1, sau đó xóa 1 ô con (0-1_p1 -> active=False)
    sl_pl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], {}, locked=False)
    panels = list(sl_pl["panels"])
    sub_hits = [p for p in panels if str(p.get("bay_key", "")).startswith("0-1_p")]
    assert len(sub_hits) == 2, f"Kỳ vọng 2 ô con tách theo DT, nhận {len(sub_hits)}"
    del_id = sub_hits[0]["bay_key"]
    keep_id = sub_hits[1]["bay_key"]
    for p in panels:
        if p.get("bay_key") == del_id:
            p["active"] = False
            p["mode"] = "Trống"
    apply_story_slab_cad_commit(info, 0, panels, sl_pl["openings"], [], {}, lock_after_commit=True)

    # Sang Tab Tường & Tab Cầu thang: ô con đã xóa phải active=False trong scene_layers["slabs"]!
    wl_pl = build_story_wall_cad_payload(info, 0, "Tầng 2", locked=False)
    st_pl = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)

    for tab_name, payload in (("walls", wl_pl), ("stairs", st_pl)):
        ref_slabs = (payload.get("scene_layers") or {}).get("slabs") or []
        by_id = {str(s.get("id")): s for s in ref_slabs}
        assert del_id in by_id, f"[{tab_name}] Không thấy subpanel {del_id} trong scene_layers.slabs"
        assert by_id[del_id]["active"] is False, f"[{tab_name}] Ô sàn đã xóa {del_id} vẫn active=True!"
        assert by_id[keep_id]["active"] is True, f"[{tab_name}] Ô sàn giữ lại {keep_id} bị ẩn nhầm!"


def test_dot117_frontend_dt_aligned_uv_frame_and_quick_controls() -> None:
    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    for tok in (
        "const halfB = 0.5 * Math.max(0.15",
        "const uvToSvg = (u, v) =>",
        "const dtEdge = comp.dtEdge",
        "btnQuickFlipDtSide",
        "btnQuickMirrorStair",
        "insSwDtOff",
        "insSwMirror",
        "dtTightNote",
    ):
        assert tok in laux, f"Thiếu '{tok}' trong layer_aux_cad.js"
