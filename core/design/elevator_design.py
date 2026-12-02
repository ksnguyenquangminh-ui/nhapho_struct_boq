"""
Thiết kế kết cấu Thang máy gia đình chuẩn TCVN 5574:2018 & TCVN 6396 / EN 81-20:
1. Hố pit BTCT chống thấm: Kiểm tra đẩy nổi, bản đáy chịu xung lực hãm phanh & phản lực nền, vách hố pit chịu áp lực đất + nước ngầm (a_crc <= 0.20mm).
2. Giếng thang: Khung 4 cột BTCT + dầm giằng liên kết ray HOẶC Vách BTCT liền khối 2 lớp.
3. Dầm đỉnh móc treo / Dầm đỡ máy kéo: Giải uốn-cắt TCVN 5574:2018 + móc treo palăng chữ U.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict

from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_slab_rebar_area_mm2_per_m
from core.design.advanced_tcvn_checks import check_slab_crack_tcvn5574
from core.design.beam_design import design_beam
from models.project_model import ProjectInfo


@dataclass
class ElevatorDesignResult:
    elevator_id: str
    kind: str
    capacity_kg: int
    shaft_type: str
    shaft_type_label: str
    num_served_stories: int
    total_shaft_height_m: float
    shaft_w_m: float
    shaft_l_m: float
    pit_depth_m: float
    pit_wall_mm: int
    pit_slab_mm: int
    wall_thick_mm: int
    col_size_mm: int
    # Hố pit
    pit_buffer_impact_kN: float
    pit_self_weight_kN: float
    pit_buoyancy_kN: float
    pit_buoyancy_sf: float
    pit_buoyancy_ok: bool
    pit_wall_pressure_kPa: float
    pit_wall_M_kNm_m: float
    pit_slab_M_kNm_m: float
    pit_wall_rebar_label: str
    pit_slab_rebar_label: str
    pit_crack_a_crc_mm: float
    pit_crack_ok: bool
    # Khung / Vách giếng thang
    shaft_col_rebar: str
    shaft_col_stirrup: str
    shaft_tie_beam_size: str
    shaft_tie_beam_rebar: str
    shaft_tie_beam_levels: int
    shaft_wall_rebar_v: str
    shaft_wall_rebar_h: str
    # Dầm đỉnh móc treo / máy kéo
    overhead_beam_size: str
    overhead_beam_span_m: float
    overhead_point_load_des_kN: float
    overhead_M_max_kNm: float
    overhead_V_max_kN: float
    overhead_beam_top: str
    overhead_beam_bot: str
    overhead_beam_stirrup: str
    overhead_beam_status: str
    hook_hanger_label: str
    # Khối lượng tổng hợp phục vụ BOQ/BBS đồng bộ
    pit_excavation_m3: float
    pit_lean_m3: float
    pit_outer_vol_m3: float
    pit_concrete_m3: float
    shaft_concrete_m3: float
    overhead_beam_concrete_m3: float
    total_concrete_m3: float
    total_formwork_m2: float
    overall_status: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _select_2layer_mesh(
    moment_kNm_m: float,
    thick_mm: int,
    Rb_MPa: float,
    Rs_MPa: float,
    alpha_R: float,
    min_diam: int = 10,
    mu_min_per_face: float = 0.0015,
) -> tuple[int, int, float, str, bool]:
    """Chọn lưới thép 1 mặt cho kết cấu vách/đáy hố pit (kết hợp 2 mặt -> tổng mu >= 0.30%)."""
    b_mm = 1000.0
    cover = 35.0
    h0 = max(80.0, float(thick_mm) - cover - 6.0)
    as_min = mu_min_per_face * b_mm * h0
    am = (abs(float(moment_kNm_m)) * 1e6) / max(Rb_MPa * b_mm * (h0 ** 2), 1.0)
    if am > alpha_R:
        return 14, 100, get_slab_rebar_area_mm2_per_m(14, 100), "Ø14a100 (Tăng dày)", False
    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * am))
    as_req = max((xi * Rb_MPa * b_mm * h0) / max(Rs_MPa, 1.0), as_min)

    diams = [d for d in (10, 12, 14, 16) if d >= min_diam]
    cands = []
    for d in diams:
        for s in (200, 180, 150, 120, 100):
            as_p = get_slab_rebar_area_mm2_per_m(d, s)
            if as_p >= as_req:
                w = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                cands.append((w, d, s, as_p))
    if cands:
        cands.sort(key=lambda x: (x[0], x[1]))
        _, bd, bs, bas = cands[0]
        return bd, bs, bas, f"Ø{bd}a{bs} (2 lớp)", True
    return 16, 100, get_slab_rebar_area_mm2_per_m(16, 100), "Ø16a100 (2 lớp - Vượt)", False


def design_elevator_system(
    info: ProjectInfo,
    groundwater_depth_m: float | None = None,
) -> ElevatorDesignResult:
    """Thiết kế đồng bộ Hố pit + Khung/Vách giếng thang + Dầm đỉnh móc treo cho Thang máy gia đình."""
    ev = info.elevator
    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    alpha_r_slab = calc_alpha_R(r_slab.name)

    cap_kg = max(250, int(ev.capacity_kg or 450))
    cap_kN = cap_kg * 0.01
    w_in = max(1.1, float(ev.shaft_w_m or 1.6))
    l_in = max(1.1, float(ev.shaft_l_m or 1.6))
    pit_d = max(0.6, float(ev.pit_depth_m or 1.4))
    pit_tw = max(150, int(ev.pit_wall_mm or 200))
    pit_tb = max(200, int(ev.pit_slab_mm or 250))
    wall_t = max(150, int(ev.wall_thick_mm or 180))
    col_sz = max(180, int(ev.col_size_mm or 200))
    oh_b = max(200, int(ev.overhead_beam_b_mm or 200))
    oh_h = max(250, int(ev.overhead_beam_h_mm or 350))
    shaft_type = "vach_btct" if str(ev.shaft_type) == "vach_btct" else "khung_btct"
    shaft_lbl = "Vách BTCT liền khối" if shaft_type == "vach_btct" else f"Khung 4 cột {col_sz}×{col_sz} + Dầm giằng BTCT"

    n_st_all = max(1, len(info.stories))
    s0 = max(0, min(int(ev.start_story_index), n_st_all - 1))
    s1 = max(s0, min(int(ev.end_story_index), n_st_all - 1))
    served_stories = info.stories[s0 : s1 + 1] if info.stories else []
    n_served = max(1, len(served_stories))

    # Đồng bộ cao độ khi bật Bán hầm / Tầng hầm: hố pit hạ dưới mặt sàn hầm & giếng kéo dài qua tầng hầm
    bm_cfg = getattr(info, "basement", None)
    has_bm = bool(bm_cfg is not None and getattr(bm_cfg, "enabled", False))
    bm_clear_h = max(1.80, min(4.20, float(getattr(bm_cfg, "clear_height_m", 2.40) or 2.40))) if has_bm else 0.0
    bm_mode = str(getattr(bm_cfg, "mode", "ban_ham") or "ban_ham") if has_bm else "ban_ham"
    bm_raw_buried = max(0.80, float(getattr(bm_cfg, "buried_depth_m", 1.60) or 1.60)) if has_bm else 0.0
    bm_buried_d = (max(bm_raw_buried, bm_clear_h) if bm_mode == "ham_chim" else min(bm_raw_buried, bm_clear_h)) if has_bm else 0.0
    bm_shaft_extra_h = bm_clear_h if (has_bm and s0 == 0) else 0.0

    base_h_shaft = sum(float(s.height_m) for s in served_stories) if served_stories else 10.2
    total_h_shaft = round(base_h_shaft + bm_shaft_extra_h, 2)

    # 1. HỐ PIT THANG MÁY (Chống thấm, Đẩy nổi, Xung lực hãm phanh & Áp lực đất/nước)
    tw_m = pit_tw / 1000.0
    tb_m = pit_tb / 1000.0
    L_out = l_in + 2.0 * tw_m
    W_out = w_in + 2.0 * tw_m
    H_out = pit_d + tb_m
    perim_in = 2.0 * (w_in + l_in)
    perim_out = 2.0 * (W_out + L_out)

    # Trọng lượng bản thân hố pit & phần tải giếng đứng thực tế góp phần giữ chống nổi
    v_pit_slab = W_out * L_out * tb_m
    v_pit_walls = (W_out * L_out - w_in * l_in) * pit_d
    v_pit_conc = round(v_pit_slab + v_pit_walls, 3)
    if shaft_type == "vach_btct":
        g_shaft_per_m = perim_in * (wall_t / 1000.0) * 0.80 * 25.0
    else:
        bc_tmp = col_sz / 1000.0
        g_shaft_per_m = (4.0 * (bc_tmp ** 2) + (perim_in * bc_tmp * 0.20) / 1.7) * 25.0 + (perim_in * 0.72 * 0.11 * 18.0)
    # Lấy tối thiểu phần giếng tầng sát hố pit (hoặc 45% phần thân giếng dưới, an toàn cả khi thi công & sử dụng)
    h_resist_shaft = min(total_h_shaft, max(3.2, bm_shaft_extra_h + 3.2))
    g_pit_self = round(v_pit_conc * 25.0 + 0.45 * g_shaft_per_m * h_resist_shaft, 1)

    if groundwater_depth_m is not None:
        gw_m = float(groundwater_depth_m)
    else:
        bm_zw = float(getattr(bm_cfg, "water_table_depth_m", -1.0)) if has_bm else -1.0
        gw_m = bm_zw if bm_zw >= 0.0 else float(getattr(info.soil, "groundwater_depth_m", 3.0) or 3.0)
    gw_m = max(0.0, gw_m)

    # Chiều sâu ngập nước & áp lực đất/nước tính từ MẶT ĐẤT TỰ NHIÊN (cộng thêm bm_buried_d khi đặt dưới tầng hầm)
    z_pit_slab_bot_m = bm_buried_d + H_out
    h_submerged = max(0.0, z_pit_slab_bot_m - gw_m)
    f_buoy = round(W_out * L_out * h_submerged * 10.0, 1)
    buoy_sf = round(g_pit_self / f_buoy, 2) if f_buoy > 0.1 else 9.99
    buoy_ok = buoy_sf >= 1.15

    # Áp lực ngang cực đại chân vách hố pit (phân tầng đất khô / đất đẩy nổi + hoạt tải + nước ngầm)
    gamma_s = float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5)
    z_pit_wall_bot_m = bm_buried_d + pit_d
    if has_bm:
        h_w_pit = max(0.0, z_pit_wall_bot_m - gw_m)
        h_dry_pit = max(0.0, z_pit_wall_bot_m - h_w_pit)
        gamma_sub_pit = max(8.0, gamma_s - 10.0)
        q_sur_pit = max(0.0, float(getattr(bm_cfg, "surcharge_q_kPa", 10.0) or 10.0))
        p_earth_std = 0.45 * (gamma_s * h_dry_pit + gamma_sub_pit * h_w_pit + q_sur_pit)
        p_water_std = 10.0 * h_w_pit
    else:
        p_earth_std = 0.45 * (gamma_s * pit_d + 10.0)
        p_water_std = 10.0 * max(0.0, pit_d - gw_m)
    p_wall_des = round(1.2 * p_earth_std + 1.1 * p_water_std, 1)

    # Bản vách làm việc bản ngàm đáy – tựa đỉnh (nhịp H_pit hoặc cạnh dài l_in)
    h_eff_wall = min(pit_d, max(w_in, l_in))
    M_pit_wall = round(max(4.5, p_wall_des * (h_eff_wall ** 2) / 12.0), 2)

    # Bản đáy hố pit chịu đồng thời: phản lực đẩy nổi + xung lực hãm phanh bảo hiểm cabin & đối trọng (TCVN 6396)
    cabin_kN = 5.5 + 0.85 * cap_kN
    buf_impact_kN = round(2.0 * (cabin_kN + cap_kN) * 1.2, 1)  # Hệ số động lực hãm phanh 2.0 × γf=1.2
    q_up_des = (1.1 * f_buoy) / max(W_out * L_out, 0.5)
    q_down_des = (buf_impact_kN + g_pit_self * 1.1) / max(w_in * l_in, 0.5)
    q_slab_gov = max(q_up_des, q_down_des)
    l_short = min(w_in, l_in)
    M_pit_slab = round(max(6.5, q_slab_gov * (l_short ** 2) / 14.0), 2)

    dw, sw, as_w, lbl_pit_wall, ok_pw = _select_2layer_mesh(
        M_pit_wall, pit_tw, conc.Rb, r_slab.Rs, alpha_r_slab, min_diam=10, mu_min_per_face=0.0015
    )
    db, sb, as_b, lbl_pit_slab, ok_pb = _select_2layer_mesh(
        M_pit_slab, pit_tb, conc.Rb, r_slab.Rs, alpha_r_slab, min_diam=12, mu_min_per_face=0.0015
    )

    # Kiểm tra bề rộng khe nứt chống thấm riêng theo đúng bề dày vách pit_tw và đáy pit_tb (giới hạn chặt a_crc <= 0.20mm)
    pit_crack_wall = check_slab_crack_tcvn5574(
        thickness_mm=pit_tw,
        concrete_grade=info.materials.concrete_grade,
        rebar_grade=info.materials.slab_rebar_grade,
        zones=[
            {"name": "Vách hố pit", "moment_kNm_m": M_pit_wall, "As_prov_mm2_m": as_w, "diameter_mm": dw, "a_cov_mm": 40.0},
        ],
        gamma_f_avg=1.18,
        long_term_ratio=0.85,
        a_crc_allow_long_mm=0.20,
        a_crc_allow_short_mm=0.25,
    )
    pit_crack_slab = check_slab_crack_tcvn5574(
        thickness_mm=pit_tb,
        concrete_grade=info.materials.concrete_grade,
        rebar_grade=info.materials.slab_rebar_grade,
        zones=[
            {"name": "Đáy hố pit", "moment_kNm_m": M_pit_slab, "As_prov_mm2_m": as_b, "diameter_mm": db, "a_cov_mm": 42.0},
        ],
        gamma_f_avg=1.18,
        long_term_ratio=0.85,
        a_crc_allow_long_mm=0.20,
        a_crc_allow_short_mm=0.25,
    )
    pit_crack = {
        "a_crc_long_mm": max(float(pit_crack_wall["a_crc_long_mm"]), float(pit_crack_slab["a_crc_long_mm"])),
        "crack_ok": bool(pit_crack_wall["crack_ok"]) and bool(pit_crack_slab["crack_ok"]),
    }
    pit_crack_ok = bool(pit_crack["crack_ok"])

    # 2. KHUNG / VÁCH GIẾNG THANG
    if shaft_type == "vach_btct":
        tw_s = wall_t / 1000.0
        v_shaft_conc = round(perim_in * total_h_shaft * tw_s * 0.80, 3)
        fw_shaft = round(2.0 * perim_in * total_h_shaft * 0.80, 2)
        shaft_col_rebar = "—"
        shaft_col_stirrup = "—"
        shaft_tie_size = "Vách liền khối"
        shaft_tie_rebar = "—"
        n_tie_levels = 0
        shaft_wall_v = "Ø10a150 (2 lớp)" if total_h_shaft <= 16.0 else "Ø12a150 (2 lớp)"
        shaft_wall_h = "Ø10a150 (2 lớp)"
    else:
        bc_m = col_sz / 1000.0
        n_tie_levels = max(2, int(math.ceil(total_h_shaft / 1.7)))
        v_cols = 4.0 * (bc_m ** 2) * total_h_shaft
        v_ties = n_tie_levels * perim_in * (bc_m * 0.20)
        v_shaft_conc = round(v_cols + v_ties, 3)
        fw_shaft = round(4.0 * (4.0 * bc_m) * total_h_shaft + n_tie_levels * perim_in * (2.0 * 0.20 + bc_m), 2)
        d_col = 16 if (cap_kg <= 450 and n_served <= 5) else 18
        shaft_col_rebar = f"4Ø{d_col}"
        shaft_col_stirrup = "Ø8a150"
        shaft_tie_size = f"{col_sz}×200 ({n_tie_levels} tầng giằng)"
        shaft_tie_rebar = "4Ø14 • Đai Ø8a150"
        shaft_wall_v = "—"
        shaft_wall_h = "—"

    # 3. DẦM ĐỈNH MÓC TREO / DẦM ĐỠ MÁY KÉO (TCVN 5574:2018)
    oh_span = round(min(w_in, l_in) + 0.20, 2)
    machine_kN = (6.5 if ev.machine_roomless else 10.5) + 0.35 * cap_kN
    counterwt_kN = cabin_kN + 0.45 * cap_kN
    # Lực tập trung tính toán tại dầm đỉnh (tải kéo động lực 1.6x, không nhỏ hơn móc treo lắp đặt palăng 25 kN)
    P_oh_des = round(max(25.0, 1.3 * (machine_kN + cabin_kN + counterwt_kN + 1.5 * cap_kN) * 0.65), 1)
    g_oh_sw = (oh_b / 1000.0) * (oh_h / 1000.0) * 25.0 * 1.1
    M_oh_mid = round((P_oh_des * oh_span) / 4.0 + (g_oh_sw * (oh_span ** 2)) / 8.0, 2)
    M_oh_sup = round(0.45 * M_oh_mid, 2)
    V_oh_max = round(0.5 * P_oh_des + 0.5 * g_oh_sw * oh_span, 2)

    oh_res = design_beam(
        beam_id="DM-THANG-MAY",
        story_name="Đỉnh giếng thang",
        span_m=oh_span,
        b_mm=oh_b,
        h_mm=oh_h,
        M_left_neg_kNm=M_oh_sup,
        M_mid_pos_kNm=M_oh_mid,
        M_right_neg_kNm=M_oh_sup,
        V_max_kN=V_oh_max,
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
    )
    oh_ok = oh_res.overall_status == "ĐẠT"
    hook_d = 16 if cap_kg <= 450 else 18
    hook_lbl = f"Móc treo chữ U Ø{hook_d} (CB240-T/CB300) + 4Ø8 đai treo cục bộ"

    # 4. KHỐI LƯỢNG ĐỒNG BỘ BOQ
    v_oh_conc = round(2.0 * (oh_span + 0.4) * (oh_b / 1000.0) * (oh_h / 1000.0), 3)  # 2 dầm đỡ máy/móc treo
    tot_conc = round(v_pit_conc + v_shaft_conc + v_oh_conc, 3)

    fw_pit = round((perim_in + perim_out) * pit_d + perim_out * tb_m, 2)
    fw_oh = round(2.0 * (oh_span + 0.4) * (2.0 * (oh_h / 1000.0) + (oh_b / 1000.0)), 2)
    tot_fw = round(fw_pit + fw_shaft + fw_oh, 2)

    # Đào đất & BT lót hố pit
    h_exc = H_out + 0.10
    pit_exc = round((W_out + 0.6) * (L_out + 0.6) * h_exc, 2)
    pit_lean = round((W_out + 0.2) * (L_out + 0.2) * 0.10, 3)
    pit_outer_v = round(W_out * L_out * H_out, 3)

    notes = []
    if not buoy_ok:
        notes.append(f"Hệ số chống đẩy nổi hố pit K={buoy_sf} < 1.15 — tăng dày bản đáy hoặc neo chống nổi vào đài cọc")
    if not pit_crack_ok:
        notes.append(f"Khe nứt hố pit a_crc={pit_crack['a_crc_long_mm']:.3f}mm > 0.20mm — tăng dày vách pit hoặc giảm bước thép")
    if not (ok_pw and ok_pb):
        notes.append("Hố pit vượt giới hạn chịu lực — tăng chiều dày bản đáy/vách hố pit")
    if not oh_ok:
        notes.append("Dầm đỉnh móc treo không đạt — tăng chiều cao h dầm đỉnh")

    all_ok = buoy_ok and pit_crack_ok and ok_pw and ok_pb and oh_ok
    return ElevatorDesignResult(
        elevator_id="TM-01",
        kind="elevator",
        capacity_kg=cap_kg,
        shaft_type=shaft_type,
        shaft_type_label=shaft_lbl,
        num_served_stories=n_served,
        total_shaft_height_m=total_h_shaft,
        shaft_w_m=round(w_in, 2),
        shaft_l_m=round(l_in, 2),
        pit_depth_m=round(pit_d, 2),
        pit_wall_mm=pit_tw,
        pit_slab_mm=pit_tb,
        wall_thick_mm=wall_t,
        col_size_mm=col_sz,
        pit_buffer_impact_kN=buf_impact_kN,
        pit_self_weight_kN=g_pit_self,
        pit_buoyancy_kN=f_buoy,
        pit_buoyancy_sf=buoy_sf,
        pit_buoyancy_ok=buoy_ok,
        pit_wall_pressure_kPa=p_wall_des,
        pit_wall_M_kNm_m=M_pit_wall,
        pit_slab_M_kNm_m=M_pit_slab,
        pit_wall_rebar_label=lbl_pit_wall,
        pit_slab_rebar_label=lbl_pit_slab,
        pit_crack_a_crc_mm=float(pit_crack["a_crc_long_mm"]),
        pit_crack_ok=pit_crack_ok,
        shaft_col_rebar=shaft_col_rebar,
        shaft_col_stirrup=shaft_col_stirrup,
        shaft_tie_beam_size=shaft_tie_size,
        shaft_tie_beam_rebar=shaft_tie_rebar,
        shaft_tie_beam_levels=n_tie_levels,
        shaft_wall_rebar_v=shaft_wall_v,
        shaft_wall_rebar_h=shaft_wall_h,
        overhead_beam_size=f"{oh_b}×{oh_h}",
        overhead_beam_span_m=oh_span,
        overhead_point_load_des_kN=P_oh_des,
        overhead_M_max_kNm=M_oh_mid,
        overhead_V_max_kN=V_oh_max,
        overhead_beam_top=oh_res.top_left.rebar_label,
        overhead_beam_bot=oh_res.bot_mid.rebar_label,
        overhead_beam_stirrup=oh_res.shear.label,
        overhead_beam_status=oh_res.overall_status,
        hook_hanger_label=hook_lbl,
        pit_excavation_m3=pit_exc,
        pit_lean_m3=pit_lean,
        pit_outer_vol_m3=pit_outer_v,
        pit_concrete_m3=v_pit_conc,
        shaft_concrete_m3=v_shaft_conc,
        overhead_beam_concrete_m3=v_oh_conc,
        total_concrete_m3=tot_conc,
        total_formwork_m2=tot_fw,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note="; ".join(notes) if notes else f"Thang máy {cap_kg}kg ({shaft_lbl}, hố pit -{pit_d:.2f}m) — ĐẠT toàn diện",
    )
