"""Truyền tải thực bản sàn ban công & tải lan can lên Dầm console (DCX) và Dầm môi (DM) chuẩn ETABS — Đợt 106.

Dùng chung 1 nguồn tính toán duy nhất cho Bước 3 (2D độc lập & 3D 6-DOF):
- Không có DCX trên phía ban công: giữ nguyên 100% tải về dầm khung biên (bản console thuần).
- Có DCX + DM (ô bản đỡ 4 cạnh): chia tải 45° (1 phương / 2 phương) lên dầm biên trong, DM và các DCX;
  100% tải lan can đặt lên DM (3D tự truyền phản lực đầu DM vào đầu mút DCX).
- Chỉ có DCX, không có DM (ô bản đỡ 3 cạnh): chia tải 3 cạnh lên dầm biên trong và các DCX;
  tải lan can đặt thành tải tập trung đầu mút lên từng DCX.
- Xuất chính xác phần tải & mô-men lật đã dịch chuyển để khử trùng trên dầm khung biên & nút cột 3D (bảo toàn 100%).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.analysis.load_transfer_geometry import classify_and_split_panel
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    resolve_finishing_layers_for_preset,
)
from models.project_model import ProjectInfo, StoryConfig, make_beam_full_id


def _is_console_beam(bm: Any) -> bool:
    bt = str(getattr(bm, "beam_type", "") or "").lower()
    rel = str(getattr(bm, "end_release", "") or "").lower()
    lbl = str(getattr(bm, "label", "") or "").upper()
    return ("console" in bt) or (rel == "cantilever") or lbl.startswith("DCX")


def _is_edge_beam(bm: Any) -> bool:
    bt = str(getattr(bm, "beam_type", "") or "").lower()
    lbl = str(getattr(bm, "label", "") or "").upper()
    bid = str(getattr(bm, "beam_id", "") or "").upper()
    return ("môi" in bt) or ("moi" in bt) or lbl.startswith("DM") or bid.endswith("-EDGE")


def _calc_balcony_side_unit_loads(
    info: ProjectInfo,
    story: StoryConfig,
    bc_key: str,
    bc_h: int,
    finishing_layers: Optional[List[SlabLayer]] = None,
) -> Dict[str, float]:
    """Đơn vị tải sàn ban công (chưa nhân gamma_n) + tải lan can mép ngoài đồng bộ Step 2."""
    custom_presets = info.finishing_presets or {}
    bc_cfg = info.get_bay_load_config(story, bc_key)
    bc_fin = resolve_finishing_layers_for_preset(
        bc_cfg.finishing_preset, custom_presets=custom_presets, fallback_layers=finishing_layers
    )
    bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
    bc_qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
    sl = calc_slab_loads(
        bc_h,
        bc_usage,
        bc_fin,
        partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
        extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
        qk_override_kN_m2=bc_qk_ov,
    )
    rail_std = max(0.0, float(getattr(info, "balcony_railing_kN_m", 0.0) or 0.0))
    rail_des = rail_std * 1.1
    return {
        "slab_gk": float(sl["self_gk"] + sl["finish_gk"] + sl["partition_gk"] + sl["extra_gk"]),
        "slab_gd": float(sl["self_gd"] + sl["finish_gd"] + sl["partition_gd"] + sl["extra_gd"]),
        "slab_qk": float(sl["qk"]),
        "slab_qd": float(sl["qd"]),
        "rail_std": rail_std,
        "rail_des": rail_des,
    }


def _empty_beam_entry(beam_id: str, full_id: str, role: str, bc_key: str) -> Dict[str, Any]:
    return {
        "beam_id": beam_id,
        "full_id": full_id,
        "role": role,
        "bc_key": bc_key,
        "g_slab_des_kN_m": 0.0,
        "g_slab_std_kN_m": 0.0,
        "g_rail_des_kN_m": 0.0,
        "g_rail_std_kN_m": 0.0,
        "q_slab_des_kN_m": 0.0,
        "q_slab_std_kN_m": 0.0,
        # Tải tập trung đầu mút thực đặt lên 3D (chỉ dùng khi KHÔNG có Dầm môi DM -> tải lan can về đầu console)
        "tip_p_dead_des_kN": 0.0,
        "tip_p_dead_std_kN": 0.0,
        "tip_p_live_des_kN": 0.0,
        "tip_p_live_std_kN": 0.0,
        # Phản lực đầu mút từ DM dành riêng cho kiểm tra 2D độc lập (3D tự tính qua ma trận độ cứng)
        "dm_2d_tip_dead_des_kN": 0.0,
        "dm_2d_tip_live_des_kN": 0.0,
        "desc": "",
    }


def compute_story_balcony_beam_loads(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    finishing_layers: Optional[List[SlabLayer]] = None,
) -> Dict[str, Any]:
    """Tính phân phối tải bản sàn ban công & lan can cho toàn bộ DCX / DM hoạt động của 1 tầng.

    Trả về:
    - by_beam_id: dict[story_beam.beam_id] -> tải phân bổ trên thanh (chưa nhân gamma_n)
    - by_full_id: dict[make_beam_full_id(bm.label, s_idx)] -> cùng bản ghi
    - side_deductions: list các phía ban công cần khử trùng UDL & mô-men công-xôn trên dầm/nút biên 3D
    """
    W = float(info.grid.total_width_m)
    L_tot = float(info.grid.total_length_m)
    sec_beams = [
        b for b in (getattr(story, "beams", None) or [])
        if getattr(b, "active", True) and getattr(b, "is_secondary", False) and float(b.length_m) >= 0.25
    ]

    by_beam_id: Dict[str, Dict[str, Any]] = {}
    by_full_id: Dict[str, Dict[str, Any]] = {}
    side_deductions: List[Dict[str, Any]] = []

    if not sec_beams:
        return {"by_beam_id": by_beam_id, "by_full_id": by_full_id, "side_deductions": side_deductions}

    side_specs = [
        ("BC-FRONT", float(getattr(story, "front_cantilever_m", 0.0) or 0.0), int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), W, "X", 0, +1.0, 3),
        ("BC-REAR", float(getattr(story, "rear_cantilever_m", 0.0) or 0.0), int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), W, "X", len(info.grid.y_coords_m) - 1, -1.0, 3),
        ("BC-LEFT", float(getattr(story, "left_cantilever_m", 0.0) or 0.0), int(getattr(story, "left_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), L_tot, "Y", 0, -1.0, 4),
        ("BC-RIGHT", float(getattr(story, "right_cantilever_m", 0.0) or 0.0), int(getattr(story, "right_cantilever_h_mm", info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm), L_tot, "Y", len(info.grid.x_coords_m) - 1, +1.0, 4),
    ]

    for bc_key, v_bc, bc_h, host_len, host_dir, edge_axis_idx, mom_sign, mom_slot in side_specs:
        if v_bc <= 0.05:
            continue

        consoles: List[Tuple[float, Any]] = []
        edges: List[Tuple[float, float, Any]] = []

        for bm in sec_beams:
            x1, y1, x2, y2 = float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m)
            dx, dy = abs(x2 - x1), abs(y2 - y1)
            on_side = False
            if bc_key == "BC-FRONT":
                on_side = (min(y1, y2) < -0.15) and (max(y1, y2) <= 0.35)
                is_perp = dy > dx
                pos_c = 0.5 * (x1 + x2)
                e0, e1 = min(x1, x2), max(x1, x2)
            elif bc_key == "BC-REAR":
                on_side = (max(y1, y2) > L_tot + 0.15) and (min(y1, y2) >= L_tot - 0.35)
                is_perp = dy > dx
                pos_c = 0.5 * (x1 + x2)
                e0, e1 = min(x1, x2), max(x1, x2)
            elif bc_key == "BC-LEFT":
                on_side = (min(x1, x2) < -0.15) and (max(x1, x2) <= 0.35)
                is_perp = dx > dy
                pos_c = 0.5 * (y1 + y2)
                e0, e1 = min(y1, y2), max(y1, y2)
            else:  # BC-RIGHT
                on_side = (max(x1, x2) > W + 0.15) and (min(x1, x2) >= W - 0.35)
                is_perp = dx > dy
                pos_c = 0.5 * (y1 + y2)
                e0, e1 = min(y1, y2), max(y1, y2)

            if not on_side:
                continue
            if is_perp and _is_console_beam(bm):
                consoles.append((pos_c, bm))
            elif (not is_perp) and (_is_edge_beam(bm) or not _is_console_beam(bm)):
                edges.append((e0, e1, bm))

        if len(consoles) < 2:
            # Cần ít nhất 2 dầm console tạo ô đỡ ban công; nếu < 2 giữ cơ chế bản console thuần
            continue

        consoles.sort(key=lambda item: item[0])
        u = _calc_balcony_side_unit_loads(info, story, bc_key, bc_h, finishing_layers)

        # Tạo các dải biên độ [s_a, s_b] giữa từng cặp dầm console kế tiếp (nới sát biên nếu console ép biên <= 0.35m)
        bay_bounds: List[Tuple[float, float, Any, Any]] = []
        n_c = len(consoles)
        for idx_c in range(n_c - 1):
            sa = consoles[idx_c][0]
            sb = consoles[idx_c + 1][0]
            if idx_c == 0 and sa <= 0.35:
                sa = 0.0
            if idx_c == n_c - 2 and (host_len - sb) <= 0.35:
                sb = host_len
            if sb - sa >= 0.30:
                bay_bounds.append((sa, sb, consoles[idx_c][1], consoles[idx_c + 1][1]))

        if not bay_bounds:
            continue

        def _get_entry(bm_obj: Any, role: str) -> Dict[str, Any]:
            fid = make_beam_full_id(bm_obj.label, s_idx)
            if bm_obj.beam_id not in by_beam_id:
                rec = _empty_beam_entry(bm_obj.beam_id, fid, role, bc_key)
                by_beam_id[bm_obj.beam_id] = rec
                by_full_id[fid] = rec
            return by_beam_id[bm_obj.beam_id]

        moved_dead_des_kN = 0.0
        moved_dead_std_kN = 0.0
        moved_live_des_kN = 0.0
        moved_live_std_kN = 0.0
        moved_mom_dead_des_kNm = 0.0
        moved_mom_dead_std_kNm = 0.0
        moved_mom_live_des_kNm = 0.0
        moved_mom_live_std_kNm = 0.0
        side_sec_full_ids: List[str] = []

        for sa, sb, bm_l, bm_r in bay_bounds:
            L_bay = sb - sa
            # Tìm Dầm môi DM phủ nhịp [sa, sb]
            dm_match: Optional[Any] = None
            best_ov = 0.0
            for e0, e1, e_bm in edges:
                ov = max(0.0, min(sb, e1) - max(sa, e0))
                if ov > best_ov and ov >= 0.55 * L_bay:
                    best_ov = ov
                    dm_match = e_bm

            rec_l = _get_entry(bm_l, "console")
            rec_r = _get_entry(bm_r, "console")
            for fid_c in (rec_l["full_id"], rec_r["full_id"]):
                if fid_c not in side_sec_full_ids:
                    side_sec_full_ids.append(fid_c)

            L_cl = max(float(bm_l.length_m), 0.3)
            L_cr = max(float(bm_r.length_m), 0.3)

            if dm_match is not None:
                # Ô bản ban công đỡ 4 cạnh: dầm biên trong + DM ngoài + 2 DCX hai bên
                _, _a_in, a_out, a_left, a_right = classify_and_split_panel(
                    L_bay, v_bc, bot_ok=True, top_ok=True, left_ok=True, right_ok=True
                )
                rec_dm = _get_entry(dm_match, "edge")
                if rec_dm["full_id"] not in side_sec_full_ids:
                    side_sec_full_ids.append(rec_dm["full_id"])
                L_dm = max(float(dm_match.length_m), 0.3)

                # Tải bản sàn & lan can trên DM
                rec_dm["g_slab_des_kN_m"] += (u["slab_gd"] * a_out) / L_dm
                rec_dm["g_slab_std_kN_m"] += (u["slab_gk"] * a_out) / L_dm
                rec_dm["g_rail_des_kN_m"] += (u["rail_des"] * L_bay) / L_dm
                rec_dm["g_rail_std_kN_m"] += (u["rail_std"] * L_bay) / L_dm
                rec_dm["q_slab_des_kN_m"] += (u["slab_qd"] * a_out) / L_dm
                rec_dm["q_slab_std_kN_m"] += (u["slab_qk"] * a_out) / L_dm
                rec_dm["desc"] = f"Ban công {bc_key} (v={v_bc:.2f}m, ô 4 cạnh + lan can)"

                # Tải bản sàn trực tiếp trên 2 DCX (khi 2 phương: tam giác 2 bên)
                rec_l["g_slab_des_kN_m"] += (u["slab_gd"] * a_left) / L_cl
                rec_l["g_slab_std_kN_m"] += (u["slab_gk"] * a_left) / L_cl
                rec_l["q_slab_des_kN_m"] += (u["slab_qd"] * a_left) / L_cl
                rec_l["q_slab_std_kN_m"] += (u["slab_qk"] * a_left) / L_cl
                rec_l["desc"] = f"Ban công {bc_key} (v={v_bc:.2f}m, đỡ đầu DM)"

                rec_r["g_slab_des_kN_m"] += (u["slab_gd"] * a_right) / L_cr
                rec_r["g_slab_std_kN_m"] += (u["slab_gk"] * a_right) / L_cr
                rec_r["q_slab_des_kN_m"] += (u["slab_qd"] * a_right) / L_cr
                rec_r["q_slab_std_kN_m"] += (u["slab_qk"] * a_right) / L_cr
                rec_r["desc"] = f"Ban công {bc_key} (v={v_bc:.2f}m, đỡ đầu DM)"

                # Phản lực đầu DM truyền sang đầu mút DCX cho tính 2D độc lập (gồm tự trọng DM + tải sàn + lan can trên DM)
                dm_self_des = (int(dm_match.b_mm) / 1000.0) * (int(dm_match.h_mm) / 1000.0) * 25.0 * 1.1
                dm_bay_dead_des = dm_self_des * L_bay + u["slab_gd"] * a_out + u["rail_des"] * L_bay
                dm_bay_live_des = u["slab_qd"] * a_out
                rec_l["dm_2d_tip_dead_des_kN"] += 0.5 * dm_bay_dead_des
                rec_l["dm_2d_tip_live_des_kN"] += 0.5 * dm_bay_live_des
                rec_r["dm_2d_tip_dead_des_kN"] += 0.5 * dm_bay_dead_des
                rec_r["dm_2d_tip_live_des_kN"] += 0.5 * dm_bay_live_des

                a_moved = a_out + a_left + a_right
                moved_dead_des_kN += u["slab_gd"] * a_moved + u["rail_des"] * L_bay
                moved_dead_std_kN += u["slab_gk"] * a_moved + u["rail_std"] * L_bay
                moved_live_des_kN += u["slab_qd"] * a_moved
                moved_live_std_kN += u["slab_qk"] * a_moved

                # Mô-men lật quanh trục biên do phần tải chuyển sang DM (tại y=v) và DCX (tại y=v/2)
                lever_area = a_out * v_bc + (a_left + a_right) * (0.5 * v_bc)
                moved_mom_dead_des_kNm += u["slab_gd"] * lever_area + u["rail_des"] * L_bay * v_bc
                moved_mom_dead_std_kNm += u["slab_gk"] * lever_area + u["rail_std"] * L_bay * v_bc
                moved_mom_live_des_kNm += u["slab_qd"] * lever_area
                moved_mom_live_std_kNm += u["slab_qk"] * lever_area
            else:
                # Ô bản ban công đỡ 3 cạnh (không có Dầm môi DM): chia tải lên dầm biên trong + 2 DCX, lan can về đầu mút DCX
                _, _a_in, _, a_left, a_right = classify_and_split_panel(
                    L_bay, v_bc, bot_ok=True, top_ok=False, left_ok=True, right_ok=True
                )
                rec_l["g_slab_des_kN_m"] += (u["slab_gd"] * a_left) / L_cl
                rec_l["g_slab_std_kN_m"] += (u["slab_gk"] * a_left) / L_cl
                rec_l["q_slab_des_kN_m"] += (u["slab_qd"] * a_left) / L_cl
                rec_l["q_slab_std_kN_m"] += (u["slab_qk"] * a_left) / L_cl
                rec_l["tip_p_dead_des_kN"] += 0.5 * u["rail_des"] * L_bay
                rec_l["tip_p_dead_std_kN"] += 0.5 * u["rail_std"] * L_bay
                rec_l["desc"] = f"Ban công {bc_key} (v={v_bc:.2f}m, ô 3 cạnh không DM)"

                rec_r["g_slab_des_kN_m"] += (u["slab_gd"] * a_right) / L_cr
                rec_r["g_slab_std_kN_m"] += (u["slab_gk"] * a_right) / L_cr
                rec_r["q_slab_des_kN_m"] += (u["slab_qd"] * a_right) / L_cr
                rec_r["q_slab_std_kN_m"] += (u["slab_qk"] * a_right) / L_cr
                rec_r["tip_p_dead_des_kN"] += 0.5 * u["rail_des"] * L_bay
                rec_r["tip_p_dead_std_kN"] += 0.5 * u["rail_std"] * L_bay
                rec_r["desc"] = f"Ban công {bc_key} (v={v_bc:.2f}m, ô 3 cạnh không DM)"

                a_moved = a_left + a_right
                moved_dead_des_kN += u["slab_gd"] * a_moved + u["rail_des"] * L_bay
                moved_dead_std_kN += u["slab_gk"] * a_moved + u["rail_std"] * L_bay
                moved_live_des_kN += u["slab_qd"] * a_moved
                moved_live_std_kN += u["slab_qk"] * a_moved

                lever_area = a_moved * (0.5 * v_bc)
                moved_mom_dead_des_kNm += u["slab_gd"] * lever_area + u["rail_des"] * L_bay * v_bc
                moved_mom_dead_std_kNm += u["slab_gk"] * lever_area + u["rail_std"] * L_bay * v_bc
                moved_mom_live_des_kNm += u["slab_qd"] * lever_area
                moved_mom_live_std_kNm += u["slab_qk"] * lever_area

        side_deductions.append(
            {
                "story_index": s_idx,
                "bc_key": bc_key,
                "v_bc": v_bc,
                "host_dir": host_dir,
                "edge_axis_idx": edge_axis_idx,
                "mom_sign": mom_sign,
                "mom_slot": mom_slot,
                "moved_dead_des_kN": moved_dead_des_kN,
                "moved_dead_std_kN": moved_dead_std_kN,
                "moved_live_des_kN": moved_live_des_kN,
                "moved_live_std_kN": moved_live_std_kN,
                "moved_mom_dead_des_kNm": moved_mom_dead_des_kNm,
                "moved_mom_dead_std_kNm": moved_mom_dead_std_kNm,
                "moved_mom_live_des_kNm": moved_mom_live_des_kNm,
                "moved_mom_live_std_kNm": moved_mom_live_std_kNm,
                "sec_full_ids": side_sec_full_ids,
            }
        )

    return {
        "by_beam_id": by_beam_id,
        "by_full_id": by_full_id,
        "side_deductions": side_deductions,
    }
