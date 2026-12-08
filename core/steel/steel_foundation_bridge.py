"""Cầu nối liên thông Thiết kế Móng (Móng đơn / Móng cọc ép), Cổ móng & Đà kiềng cho Khung Zamil & Nhà phố Khung thép.

Tái sử dụng trực tiếp lõi tính toán móng BTCT chuẩn hóa theo TCVN 9362:2012, TCVN 10304:2014/2025 và TCVN 5574:2018.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from core.design.foundation_design import design_isolated_footing, design_pile_cap
from models.project_model import ProjectInfo

_REBAR_RS_MPA = {
    "CB300-V": 260.0,
    "CB400-V": 350.0,
    "CB500-V": 435.0,
}

_UNIT_WEIGHT_KG_M = {
    8: 0.395,
    10: 0.617,
    12: 0.888,
    14: 1.208,
    16: 1.578,
    18: 1.998,
    20: 2.466,
    22: 2.984,
    25: 3.853,
}


def _rebar_unit_kg_m(d_mm: int) -> float:
    return _UNIT_WEIGHT_KG_M.get(int(d_mm), round(0.006165 * (float(d_mm) ** 2), 3))


def _round_up_50(val_mm: float) -> int:
    return int(math.ceil(float(val_mm) / 50.0) * 50)


def _design_pedestal_and_tie_beam(
    N_comp_kN: float,
    V_res_kN: float,
    Mx_kNm: float,
    My_kNm: float,
    L_bp_mm: int,
    B_bp_mm: int,
    anchor_len_mm: int,
    Df_m: float,
    fnd_H_m: float,
    pedestal_above_gl_m: float,
    rebar_grade: str,
    tie_b_mm: int,
    tie_h_mm: int,
    tie_span_m: float,
    wall_q_kN_m: float,
) -> Dict[str, Any]:
    """Thiết kế Cổ móng BTCT khớp bản đế/bu-lông neo và Đà kiềng chịu lực xô ngang + tường bao."""
    Rs = _REBAR_RS_MPA.get(str(rebar_grade), 350.0)

    # 1. Cổ móng BTCT: dư tối thiểu 80mm mỗi phía quanh bản đế chân cột thép
    ped_L_mm = max(400, _round_up_50(L_bp_mm + 160))
    ped_B_mm = max(400, _round_up_50(B_bp_mm + 160))
    clear_L_mm = round(0.5 * (ped_L_mm - L_bp_mm), 1)
    clear_B_mm = round(0.5 * (ped_B_mm - B_bp_mm), 1)
    ped_geom_ok = (clear_L_mm >= 75.0) and (clear_B_mm >= 75.0)

    # Chiều cao cổ móng từ mặt trên đài/móng lên mặt dưới bản đế
    H_ped_m = round(max(0.50, Df_m - fnd_H_m + pedestal_above_gl_m), 3)
    avail_depth_mm = int(round((H_ped_m + fnd_H_m) * 1000.0))
    req_depth_mm = int(anchor_len_mm) + 120  # 120mm cho lớp bảo vệ + 2 lớp thép đáy đài
    anchor_embed_ok = avail_depth_mm >= req_depth_mm
    min_Df_suggest_m = round(max(Df_m, (req_depth_mm / 1000.0) - pedestal_above_gl_m + 0.05), 2)

    # Thép dọc cổ móng (TCVN 5574: hàm lượng tối thiểu 0.6% & kháng uốn lệch tâm)
    A_ped_mm2 = float(ped_L_mm * ped_B_mm)
    As_min_ped = 0.006 * A_ped_mm2
    M_res = math.hypot(Mx_kNm, My_kNm)
    z_ped = max(250.0, 0.78 * max(ped_L_mm, ped_B_mm))
    As_bend_ped = 2.0 * max(0.0, (M_res * 1e6) / (Rs * z_ped) - 0.15 * (N_comp_kN * 1e3) / Rs)
    As_req_ped = max(As_min_ped, As_bend_ped)

    ped_candidates = [(8, 16), (8, 18), (12, 16), (12, 18), (12, 20), (16, 20), (16, 22)]
    ped_n, ped_d = ped_candidates[-1]
    for n_try, d_try in ped_candidates:
        if n_try * math.pi * (d_try ** 2) / 4.0 >= As_req_ped:
            ped_n, ped_d = n_try, d_try
            break
    As_prov_ped = round(ped_n * math.pi * (ped_d ** 2) / 4.0, 1)

    pedestal = {
        "L_mm": ped_L_mm,
        "B_mm": ped_B_mm,
        "H_m": H_ped_m,
        "baseplate_clearance_mm": min(clear_L_mm, clear_B_mm),
        "geom_fit_ok": ped_geom_ok,
        "anchor_len_mm": int(anchor_len_mm),
        "avail_embed_mm": avail_depth_mm,
        "req_embed_mm": req_depth_mm,
        "anchor_embed_ok": anchor_embed_ok,
        "min_Df_suggest_m": min_Df_suggest_m,
        "rebar_count": ped_n,
        "rebar_diam_mm": ped_d,
        "rebar_label": f"{ped_n}Ø{ped_d} (As={As_prov_ped:.0f} mm²)",
        "stirrup_label": "Ø8a100 (đoạn neo) / a150",
        "ok": bool(ped_geom_ok and anchor_embed_ok),
    }

    # 2. Đà kiềng (chịu lực kéo/nén ngang chân cột + mô-men tường xây trên đà kiềng)
    b_t = max(200, int(tie_b_mm))
    h_t = max(300, int(tie_h_mm))
    T_tie_kN = round(max(float(V_res_kN), 0.10 * float(N_comp_kN)), 1)
    q_tie_kN_m = max(3.5, float(wall_q_kN_m)) + 1.1 * 25.0 * (b_t / 1000.0) * (h_t / 1000.0)
    M_tie_kNm = round(q_tie_kN_m * (max(2.5, float(tie_span_m)) ** 2) / 10.0, 1)

    h0_t = max(200.0, float(h_t) - 45.0)
    As_bend_tie = (M_tie_kNm * 1e6) / (0.88 * Rs * h0_t)
    As_tens_half = 0.5 * (T_tie_kN * 1e3) / Rs
    As_min_face = 0.0020 * b_t * h0_t
    As_req_face = max(As_min_face, As_bend_tie + As_tens_half)

    tie_candidates = [(2, 16), (3, 16), (3, 18), (3, 20), (4, 20), (4, 22)]
    t_n, t_d = tie_candidates[-1]
    for n_try, d_try in tie_candidates:
        if n_try * math.pi * (d_try ** 2) / 4.0 >= As_req_face:
            t_n, t_d = n_try, d_try
            break
    As_prov_face = t_n * math.pi * (t_d ** 2) / 4.0
    tie_dc = round(As_req_face / max(As_prov_face, 1.0), 3)

    tie_beam = {
        "b_mm": b_t,
        "h_mm": h_t,
        "span_m": round(float(tie_span_m), 2),
        "T_axial_kN": T_tie_kN,
        "M_design_kNm": M_tie_kNm,
        "n_bars_per_face": t_n,
        "bar_diam_mm": t_d,
        "rebar_label": f"Trên {t_n}Ø{t_d} + Dưới {t_n}Ø{t_d} • Đai Ø8a150",
        "dc": tie_dc,
        "ok": bool(tie_dc <= 1.0),
    }
    return {"pedestal": pedestal, "tie_beam": tie_beam}


def _design_steel_substructure_core(
    branch_label: str,
    foundation_id: str,
    axis_id: str,
    force_source: str,
    reactions: Dict[str, float],
    base_conn: Dict[str, Any],
    cfg: Any,
    num_footings: int,
    tie_total_length_m: float,
    tie_span_m: float,
    wall_q_kN_m: float,
) -> Dict[str, Any]:
    """Lõi thiết kế chung Móng + Cổ móng + Đà kiềng + BOQ phần ngầm cho 2 nhánh Nhà Thép."""
    N_comp = max(30.0, float(reactions["N_comp_kN"]))
    N_uplift = float(reactions["N_uplift_kN"])  # âm nếu có lực nhổ
    Vx = abs(float(reactions["Vx_kN"]))
    Vy = abs(float(reactions["Vy_kN"]))
    V_res = math.hypot(Vx, Vy)
    Mx = abs(float(reactions["Mx_kNm"]))
    My = abs(float(reactions["My_kNm"]))
    M_res = math.hypot(Mx, My)

    # Quy đổi tổ hợp tiêu chuẩn (SLS ≈ ULS / 1.22)
    N_std = round(N_comp / 1.22, 2)
    Mx_std = round(Mx / 1.22, 2)
    My_std = round(My / 1.22, 2)

    fnd_type = str(getattr(cfg, "foundation_type", "Móng đơn") or "Móng đơn")
    R0_kPa = max(60.0, float(getattr(cfg, "soil_R0_kPa", 180.0) or 180.0))
    Df_m = max(0.8, float(getattr(cfg, "foundation_Df_m", 1.50) or 1.50))
    ped_above_m = max(0.05, float(getattr(cfg, "pedestal_above_gl_m", 0.20) or 0.20))
    conc_grade = str(getattr(cfg, "foundation_concrete_grade", "B25") or "B25")
    rebar_grade = str(getattr(cfg, "foundation_rebar_grade", "CB400-V") or "CB400-V")

    L_bp_mm = int(base_conn.get("plate_L_mm", base_conn.get("L_bp_mm", 460)) or 460)
    B_bp_mm = int(base_conn.get("plate_B_mm", base_conn.get("B_bp_mm", 400)) or 400)
    anchor_len_mm = int(base_conn.get("anchor_len_mm", 600) or 600)
    col_h_mm = max(400, _round_up_50(L_bp_mm + 160))
    col_b_mm = max(400, _round_up_50(B_bp_mm + 160))

    # Gọi trực tiếp lõi thiết kế móng BTCT chuẩn hóa
    is_pile = "cọc" in fnd_type.lower()
    if is_pile:
        pile_sec = int(getattr(cfg, "pile_section_mm", 250) or 250)
        pile_cap = max(80.0, float(getattr(cfg, "pile_capacity_kN", 350.0) or 350.0))
        pile_len = max(4.0, float(getattr(cfg, "pile_length_m", 12.0) or 12.0))
        pile_up = max(20.0, float(getattr(cfg, "pile_uplift_capacity_kN", 100.0) or 100.0))
        pile_lat = max(10.0, float(getattr(cfg, "pile_lateral_capacity_kN", 40.0) or 40.0))
        N_min_for_pile = N_uplift if N_uplift < 0.0 else round(0.45 * N_comp, 2)
        fnd = design_pile_cap(
            foundation_id=foundation_id,
            axis_id=axis_id,
            N_std_kN=N_std,
            N_design_kN=N_comp,
            M_design_kNm=M_res,
            col_b_mm=col_b_mm,
            col_h_mm=col_h_mm,
            pile_section_mm=pile_sec,
            pile_capacity_kN=pile_cap,
            Df_m=Df_m,
            concrete_grade=conc_grade,
            rebar_grade=rebar_grade,
            pile_length_m=pile_len,
            Mx_design_kNm=Mx,
            My_design_kNm=My,
            N_min_design_kN=N_min_for_pile,
            H_design_kN=V_res,
            Hx_design_kN=Vx,
            Hy_design_kN=Vy,
            pile_uplift_capacity_kN=pile_up,
            pile_lateral_capacity_kN=pile_lat,
            auto_size_uplift_lateral=True,
        )
    else:
        fnd = design_isolated_footing(
            foundation_id=foundation_id,
            axis_id=axis_id,
            N_std_kN=N_std,
            N_design_kN=N_comp,
            M_design_kNm=M_res,
            col_b_mm=col_b_mm,
            col_h_mm=col_h_mm,
            R0_kPa=R0_kPa,
            Df_m=Df_m,
            concrete_grade=conc_grade,
            rebar_grade=rebar_grade,
            Mx_design_kNm=Mx,
            My_design_kNm=My,
            Mx_std_kNm=Mx_std,
            My_std_kNm=My_std,
        )

    # Thiết kế Cổ móng & Đà kiềng
    tie_b_mm = int(getattr(cfg, "tie_beam_b_mm", 250) or 250)
    tie_h_mm = int(getattr(cfg, "tie_beam_h_mm", 400) or 400)
    aux = _design_pedestal_and_tie_beam(
        N_comp_kN=N_comp,
        V_res_kN=V_res,
        Mx_kNm=Mx,
        My_kNm=My,
        L_bp_mm=L_bp_mm,
        B_bp_mm=B_bp_mm,
        anchor_len_mm=anchor_len_mm,
        Df_m=Df_m,
        fnd_H_m=float(fnd.H_m),
        pedestal_above_gl_m=ped_above_m,
        rebar_grade=rebar_grade,
        tie_b_mm=tie_b_mm,
        tie_h_mm=tie_h_mm,
        tie_span_m=tie_span_m,
        wall_q_kN_m=wall_q_kN_m,
    )
    ped = aux["pedestal"]
    tie = aux["tie_beam"]

    # Kiểm tra & tự mở rộng đối trọng chống nhổ gió bốc mái cho Móng đơn (nhà xưởng Zamil / nhà thép nhẹ)
    A_ped_m2 = (ped["L_mm"] / 1000.0) * (ped["B_mm"] / 1000.0)
    N_up_abs = abs(min(0.0, N_uplift))
    expanded_for_uplift = False

    if (not is_pile) and (N_up_abs > 1e-3):
        L_cur, B_cur, H_cur = float(fnd.L_m), float(fnd.B_m), float(fnd.H_m)
        while True:
            H_ped_cur = round(max(0.50, Df_m - H_cur + ped_above_m), 3)
            v_f = L_cur * B_cur * H_cur
            v_p = A_ped_m2 * H_ped_cur
            v_s = max(0.0, (L_cur * B_cur - A_ped_m2) * max(0.0, Df_m - H_cur))
            w_cur = 25.0 * (v_f + v_p) + 18.0 * v_s
            if w_cur >= 1.20 * N_up_abs or max(L_cur, B_cur) >= 3.6:
                break
            L_cur = round(L_cur + 0.1, 2)
            B_cur = round(B_cur + 0.1, 2)
            if max(L_cur, B_cur) >= 1.6 and H_cur < 0.45:
                H_cur = 0.45
            if max(L_cur, B_cur) >= 2.2 and H_cur < 0.50:
                H_cur = 0.50
            expanded_for_uplift = True

        if expanded_for_uplift:
            fnd.L_m, fnd.B_m, fnd.H_m = L_cur, B_cur, H_cur
            ped["H_m"] = round(max(0.50, Df_m - H_cur + ped_above_m), 3)
            ped["avail_embed_mm"] = int(round((ped["H_m"] + H_cur) * 1000.0))
            ped["anchor_embed_ok"] = ped["avail_embed_mm"] >= ped["req_embed_mm"]
            ped["ok"] = bool(ped["geom_fit_ok"] and ped["anchor_embed_ok"])
            # Bổ sung lưới thép lớp trên chịu mô-men âm do đất đắp + bản thân móng chống nhổ
            fnd.has_top_cage = True
            fnd.top_rebar_x_diam_mm = 12
            fnd.top_rebar_x_spacing_mm = 200
            fnd.top_rebar_x_label = "Ø12a200"
            fnd.top_rebar_y_diam_mm = 12
            fnd.top_rebar_y_spacing_mm = 200
            fnd.top_rebar_y_label = "Ø12a200"
            fnd.p_base_std_kPa = round(
                (N_std + 20.0 * L_cur * B_cur * Df_m) / max(L_cur * B_cur, 0.1)
                + (6.0 * Mx_std) / max(B_cur * (L_cur ** 2), 0.1)
                + (6.0 * My_std) / max(L_cur * (B_cur ** 2), 0.1),
                1,
            )

    V_foot_1 = float(fnd.L_m) * float(fnd.B_m) * float(fnd.H_m)
    V_ped_1 = A_ped_m2 * float(ped["H_m"])
    V_soil_over_1 = max(0.0, (float(fnd.L_m) * float(fnd.B_m) - A_ped_m2) * max(0.0, Df_m - float(fnd.H_m)))
    W_stab_kN = round(25.0 * (V_foot_1 + V_ped_1) + 18.0 * V_soil_over_1, 1)

    if is_pile:
        uplift_sf = round(float(fnd.P_uplift_allow_kN) / max(float(fnd.P_uplift_max_kN), 0.1), 2) if float(fnd.P_uplift_max_kN) > 0 else 9.99
        uplift_ok = bool(fnd.uplift_ok)
        sliding_ok = bool(fnd.lateral_ok)
        sliding_note = f"Cắt ngang cọc H_max={fnd.H_pile_max_kN:.1f} / [H]={fnd.H_pile_allow_kN:.1f} kN"
    else:
        uplift_sf = round(W_stab_kN / N_up_abs, 2) if N_up_abs > 1e-3 else 9.99
        uplift_ok = bool(fnd.uplift_ok and (uplift_sf >= 1.15))
        if expanded_for_uplift:
            fnd.note = (
                f"{fnd.note}; Tự mở rộng đối trọng chống nhổ ({fnd.L_m:.2f}×{fnd.B_m:.2f}×{fnd.H_m:.2f}m, "
                f"SF_nhổ={uplift_sf:.2f} ≥ 1.15) & bổ sung lưới thép trên Ø12a200"
            ).lstrip("; ")
        # Ma sát đáy móng + giằng cân bằng lực xô qua đà kiềng
        F_fric_kN = round(0.35 * (N_std + W_stab_kN), 1)
        sliding_ok = bool((F_fric_kN >= V_res) or tie["ok"])
        sliding_note = f"Ma sát đáy={F_fric_kN:.1f} kN + Đà kiềng cân bằng V={V_res:.1f} kN"

    fnd_core_ok = (str(fnd.overall_status) == "ĐẠT") and uplift_ok and sliding_ok
    overall_ok = bool(fnd_core_ok and ped["ok"] and tie["ok"])

    # Bóc tách khối lượng phần ngầm toàn công trình
    n_f = max(1, int(num_footings))
    L_tie_tot = round(max(0.0, float(tie_total_length_m)), 1)
    V_lean_m3 = round(
        n_f * (float(fnd.L_m) + 0.2) * (float(fnd.B_m) + 0.2) * 0.10
        + L_tie_tot * ((tie["b_mm"] / 1000.0) + 0.2) * 0.10,
        2,
    )
    V_conc_foot_ped_m3 = round(n_f * (V_foot_1 + V_ped_1), 2)
    V_conc_tie_m3 = round(L_tie_tot * (tie["b_mm"] / 1000.0) * (tie["h_mm"] / 1000.0), 2)
    V_conc_total_m3 = round(V_conc_foot_ped_m3 + V_conc_tie_m3, 2)
    V_excav_m3 = round(
        n_f * (float(fnd.L_m) + 0.6) * (float(fnd.B_m) + 0.6) * Df_m
        + L_tie_tot * ((tie["b_mm"] / 1000.0) + 0.4) * ((tie["h_mm"] / 1000.0) + 0.15),
        1,
    )

    # Ước tính khối lượng cốt thép phần ngầm (móng/đài + cổ móng + đà kiềng)
    nx_bot = int(math.ceil(float(fnd.B_m) / max(0.08, float(fnd.rebar_x_spacing_mm) / 1000.0))) + 1
    ny_bot = int(math.ceil(float(fnd.L_m) / max(0.08, float(fnd.rebar_y_spacing_mm) / 1000.0))) + 1
    kg_foot_1 = (
        nx_bot * (float(fnd.L_m) + 0.20) * _rebar_unit_kg_m(fnd.rebar_x_diam_mm)
        + ny_bot * (float(fnd.B_m) + 0.20) * _rebar_unit_kg_m(fnd.rebar_y_diam_mm)
    )
    if bool(getattr(fnd, "has_top_cage", False)) and int(getattr(fnd, "top_rebar_x_diam_mm", 0)) > 0:
        nx_top = int(math.ceil(float(fnd.B_m) / max(0.08, float(fnd.top_rebar_x_spacing_mm) / 1000.0))) + 1
        ny_top = int(math.ceil(float(fnd.L_m) / max(0.08, float(fnd.top_rebar_y_spacing_mm) / 1000.0))) + 1
        kg_foot_1 += (
            nx_top * (float(fnd.L_m) + 0.20) * _rebar_unit_kg_m(fnd.top_rebar_x_diam_mm)
            + ny_top * (float(fnd.B_m) + 0.20) * _rebar_unit_kg_m(fnd.top_rebar_y_diam_mm)
        )
    kg_ped_1 = (
        ped["rebar_count"] * (float(ped["H_m"]) + float(fnd.H_m) + 0.45) * _rebar_unit_kg_m(ped["rebar_diam_mm"])
        + (int(math.ceil(float(ped["H_m"]) / 0.12)) + 2) * 2.0 * ((ped["L_mm"] + ped["B_mm"]) / 1000.0 - 0.12) * _rebar_unit_kg_m(8)
    )
    kg_tie_total = (
        2.0 * tie["n_bars_per_face"] * L_tie_tot * 1.08 * _rebar_unit_kg_m(tie["bar_diam_mm"])
        + (int(math.ceil(L_tie_tot / 0.15)) + 1) * 2.0 * ((tie["b_mm"] + tie["h_mm"]) / 1000.0 - 0.10) * _rebar_unit_kg_m(8)
    )
    total_rebar_kg = round(n_f * (kg_foot_1 + kg_ped_1) + kg_tie_total, 1)
    total_pile_m = round(n_f * int(fnd.pile_count) * float(fnd.pile_length_m), 1) if is_pile else 0.0

    # Dòng BOQ phần ngầm đúng schema bảng BOQ Nhà thép
    fnd_boq_rows: List[Dict[str, Any]] = [
        {
            "Hạng mục": "Móng & Phần ngầm",
            "Mô tả cấu kiện": f"Đào đất hố móng & rãnh đà kiềng ({n_f} móng, Df={Df_m:.2f}m)",
            "ĐVT": "m³",
            "Khối lượng": V_excav_m3,
            "Ghi chú": f"{fnd.foundation_type} {fnd.L_m:.2f}×{fnd.B_m:.2f}×{fnd.H_m:.2f}m",
        },
        {
            "Hạng mục": "Móng & Phần ngầm",
            "Mô tả cấu kiện": "Bê tông lót móng & đà kiềng B7.5 dày 100 mm",
            "ĐVT": "m³",
            "Khối lượng": V_lean_m3,
            "Ghi chú": "Đổ lót đáy hố móng & đà kiềng",
        },
        {
            "Hạng mục": "Móng & Phần ngầm",
            "Mô tả cấu kiện": f"Bê tông Móng, Cổ móng ({ped['L_mm']}×{ped['B_mm']}) & Đà kiềng ({tie['b_mm']}×{tie['h_mm']}) — {conc_grade}",
            "ĐVT": "m³",
            "Khối lượng": V_conc_total_m3,
            "Ghi chú": f"Móng+Cổ={V_conc_foot_ped_m3:.2f}m³ • Đà kiềng={V_conc_tie_m3:.2f}m³ ({L_tie_tot:.1f}md)",
        },
        {
            "Hạng mục": "Móng & Phần ngầm",
            "Mô tả cấu kiện": f"Cốt thép Móng, Cổ móng & Đà kiềng ({rebar_grade})",
            "ĐVT": "kg",
            "Khối lượng": total_rebar_kg,
            "Ghi chú": f"Móng {fnd.rebar_x_label}/{fnd.rebar_y_label} • Cổ {ped['rebar_count']}Ø{ped['rebar_diam_mm']} • ĐK {tie['n_bars_per_face']}Ø{tie['bar_diam_mm']}×2",
        },
    ]
    if is_pile and total_pile_m > 0.0:
        fnd_boq_rows.append(
            {
                "Hạng mục": "Móng & Phần ngầm",
                "Mô tả cấu kiện": f"Cọc BTCT vuông {fnd.pile_section_mm}×{fnd.pile_section_mm} mm ({fnd.pile_count} cọc/đài × {n_f} đài)",
                "ĐVT": "md",
                "Khối lượng": total_pile_m,
                "Ghi chú": f"L={fnd.pile_length_m:.1f}m/cọc • P_tk={fnd.P_allow_pile_kN:.0f} kN • {fnd.pile_dowel_label}",
            }
        )

    issues: List[str] = []
    if str(fnd.overall_status) != "ĐẠT":
        issues.append(f"Móng không đạt: {fnd.note}")
    if not uplift_ok:
        issues.append(f"Chống nhổ gió bốc mái chưa đạt (SF={uplift_sf:.2f} < 1.15)")
    if not sliding_ok:
        issues.append(f"Chống trượt ngang chưa đạt ({sliding_note})")
    if not ped["geom_fit_ok"]:
        issues.append(f"Cổ móng quá sát mép bản đế (dư {ped['baseplate_clearance_mm']}mm < 75mm)")
    if not ped["anchor_embed_ok"]:
        issues.append(
            f"Chiều sâu ngàm bu-lông neo ({ped['req_embed_mm']}mm) > chiều cao cổ+đài ({ped['avail_embed_mm']}mm) — tăng Df ≥ {ped['min_Df_suggest_m']:.2f}m"
        )
    if not tie["ok"]:
        issues.append(f"Đà kiềng vượt khả năng chịu lực (D/C={tie['dc']:.3f})")

    return {
        "branch": branch_label,
        "force_source": force_source,
        "foundation_type": fnd.foundation_type,
        "num_footings": n_f,
        "tie_total_length_m": L_tie_tot,
        "reactions": {
            "N_comp_kN": round(N_comp, 1),
            "N_std_kN": N_std,
            "N_uplift_kN": round(N_uplift, 1),
            "Vx_kN": round(Vx, 1),
            "Vy_kN": round(Vy, 1),
            "V_res_kN": round(V_res, 1),
            "Mx_kNm": round(Mx, 1),
            "My_kNm": round(My, 1),
        },
        "footing": {
            "id": fnd.foundation_id,
            "L_m": float(fnd.L_m),
            "B_m": float(fnd.B_m),
            "H_m": float(fnd.H_m),
            "Df_m": float(fnd.Df_m),
            "p_base_std_kPa": float(fnd.p_base_std_kPa),
            "p_base_min_kPa": float(fnd.p_base_min_kPa),
            "R0_allow_kPa": float(fnd.R0_allow_kPa),
            "punch_ok": bool(fnd.punch_ok),
            "pile_count": int(fnd.pile_count),
            "pile_section_mm": int(fnd.pile_section_mm),
            "pile_length_m": float(fnd.pile_length_m),
            "P_max_pile_kN": float(fnd.P_max_pile_kN),
            "P_allow_pile_group_kN": float(fnd.P_allow_pile_group_kN),
            "P_uplift_max_kN": float(fnd.P_uplift_max_kN),
            "P_uplift_allow_kN": float(fnd.P_uplift_allow_kN),
            "rebar_x_label": str(fnd.rebar_x_label),
            "rebar_y_label": str(fnd.rebar_y_label),
            "top_rebar_x_label": str(fnd.top_rebar_x_label),
            "top_rebar_y_label": str(fnd.top_rebar_y_label),
            "pile_dowel_label": str(fnd.pile_dowel_label),
            "W_stab_kN": W_stab_kN,
            "uplift_sf": uplift_sf,
            "uplift_ok": uplift_ok,
            "sliding_ok": sliding_ok,
            "sliding_note": sliding_note,
            "status": "ĐẠT" if fnd_core_ok else "KHÔNG ĐẠT",
            "ok": fnd_core_ok,
            "note": str(fnd.note),
        },
        "pedestal": ped,
        "tie_beam": tie,
        "quantities": {
            "excavation_m3": V_excav_m3,
            "lean_concrete_m3": V_lean_m3,
            "concrete_total_m3": V_conc_total_m3,
            "concrete_foot_ped_m3": V_conc_foot_ped_m3,
            "concrete_tie_m3": V_conc_tie_m3,
            "rebar_total_kg": total_rebar_kg,
            "pile_total_m": total_pile_m,
        },
        "boq_rows": fnd_boq_rows,
        "issues": issues,
        "overall_ok": overall_ok,
        "status": "ĐẠT" if overall_ok else "KHÔNG ĐẠT",
    }


def design_zamil_foundation_system(
    info: ProjectInfo,
    fem: Dict[str, Any],
    base_conn: Dict[str, Any],
    fem_3d: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Liên thông thiết kế Móng, Cổ móng & Đà kiềng cho Nhà thép Khung Zamil (2D/3D)."""
    cfg = info.steel_zamil
    src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    if src == "3D" and isinstance(fem_3d, dict) and fem_3d.get("base_reactions_3d"):
        rows = list(fem_3d.get("base_reactions_3d", [])) + list(fem_3d.get("mid_base_reactions_3d", []))
        reactions = {
            "N_comp_kN": max((float(r.get("Rz_comp_kN", 0.0)) for r in rows), default=50.0),
            "N_uplift_kN": min((float(r.get("Rz_uplift_kN", 0.0)) for r in rows), default=0.0),
            "Vx_kN": max((abs(float(r.get("Rx_max_kN", 0.0))) for r in rows), default=0.0),
            "Vy_kN": max((abs(float(r.get("Ry_max_kN", 0.0))) for r in rows), default=0.0),
            "Mx_kNm": max((abs(float(r.get("My_max_kNm", 0.0))) for r in rows), default=0.0),
            "My_kNm": max((abs(float(r.get("Mx_max_kNm", 0.0))) for r in rows), default=0.0),
        }
    else:
        src = "2D"
        be_list = fem.get("base_envelope", []) or []
        reactions = {
            "N_comp_kN": max((float(r.get("N_comp_max_kN", 0.0)) for r in be_list), default=50.0),
            "N_uplift_kN": min((float(r.get("N_uplift_kN", 0.0)) for r in be_list), default=0.0),
            "Vx_kN": max((abs(float(r.get("Vx_max_kN", 0.0))) for r in be_list), default=0.0),
            "Vy_kN": 0.0,
            "Mx_kNm": max((abs(float(r.get("Mz_max_kNm", 0.0))) for r in be_list), default=0.0),
            "My_kNm": 0.0,
        }

    n_frames = max(2, int(cfg.num_bays) + 1)
    n_cols_per_frame = max(2, int(cfg.num_spans) + 1)
    num_footings = n_frames * n_cols_per_frame
    # Đà kiềng dọc 2 vách tường bao + đà kiềng ngang nối đối xứng 2 chân khung chống xô
    tie_total_m = 2.0 * float(cfg.total_length_m) + n_frames * float(cfg.total_width_m)

    return _design_steel_substructure_core(
        branch_label="Khung Zamil",
        foundation_id="MZ1",
        axis_id="Trục biên",
        force_source=src,
        reactions=reactions,
        base_conn=base_conn,
        cfg=cfg,
        num_footings=num_footings,
        tie_total_length_m=tie_total_m,
        tie_span_m=float(cfg.bay_spacing_m),
        wall_q_kN_m=8.0,
    )


def design_townhouse_steel_foundation_system(
    info: ProjectInfo,
    fem: Dict[str, Any],
    base_conn: Dict[str, Any],
    fem_3d: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Liên thông thiết kế Móng, Cổ móng & Đà kiềng cho Nhà phố Khung thép + Sàn Deck (2D/3D)."""
    cfg = info.steel_townhouse
    geom = fem["geom"]
    src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    if src == "3D" and isinstance(fem_3d, dict) and fem_3d.get("base_reactions_3d"):
        rows = fem_3d["base_reactions_3d"]
        reactions = {
            "N_comp_kN": max((float(r.get("Rz_comp_kN", 0.0)) for r in rows), default=50.0),
            "N_uplift_kN": min((float(r.get("Rz_uplift_kN", 0.0)) for r in rows), default=0.0),
            "Vx_kN": max((abs(float(r.get("Rx_max_kN", 0.0))) for r in rows), default=0.0),
            "Vy_kN": max((abs(float(r.get("Ry_max_kN", 0.0))) for r in rows), default=0.0),
            "Mx_kNm": max((abs(float(r.get("My_max_kNm", 0.0))) for r in rows), default=0.0),
            "My_kNm": max((abs(float(r.get("Mx_max_kNm", 0.0))) for r in rows), default=0.0),
        }
    else:
        src = "2D"
        be = fem["base_envelope_2way"]
        reactions = {
            "N_comp_kN": float(be.get("N_comp_max_kN", 50.0)),
            "N_uplift_kN": float(be.get("N_uplift_kN", 0.0)),
            "Vx_kN": abs(float(be.get("Vx_max_kN", 0.0))),
            "Vy_kN": abs(float(be.get("Vy_max_kN", 0.0))),
            "Mx_kNm": abs(float(be.get("Mx_max_kNm", 0.0))),
            "My_kNm": abs(float(be.get("My_max_kNm", 0.0))),
        }

    n_x = int(geom["num_bays_x"]) + 1
    n_y = int(geom["num_bays_y"]) + 1
    num_footings = n_x * n_y
    W_x = float(geom["width_x_m"])
    L_y = float(geom["total_length_y_m"])
    tie_total_m = n_y * W_x + n_x * L_y
    tie_span_m = max(W_x / max(1, int(geom["num_bays_x"])), float(cfg.bay_y_m))
    wall_q = float(getattr(cfg, "ext_wall_kN_m", 4.50) or 4.50) * 1.15

    return _design_steel_substructure_core(
        branch_label="Nhà phố Khung thép",
        foundation_id="MT1",
        axis_id="Trục chính",
        force_source=src,
        reactions=reactions,
        base_conn=base_conn,
        cfg=cfg,
        num_footings=num_footings,
        tie_total_length_m=tie_total_m,
        tie_span_m=tie_span_m,
        wall_q_kN_m=wall_q,
    )


def build_steel_foundation_report_rows(fnd_res: Optional[Dict[str, Any]]) -> tuple[str, List[List[str]]]:
    """Tạo đoạn tóm tắt và bảng 3 cấu kiện phần ngầm (Móng, Cổ móng, Đà kiềng) cho thuyết minh Word 12pt & PDF."""
    if not isinstance(fnd_res, dict) or "footing" not in fnd_res:
        return "", []
    f = fnd_res["footing"]
    p = fnd_res["pedestal"]
    t = fnd_res["tie_beam"]
    q = fnd_res["quantities"]
    r = fnd_res["reactions"]

    pile_note = f"; Tổng chiều dài cọc: {q['pile_total_m']:.1f} md" if q.get("pile_total_m", 0) > 0 else ""
    summary = (
        f"Liên thông thiết kế {fnd_res['foundation_type']} ({fnd_res['num_footings']} móng, nguồn nội lực {fnd_res['force_source']}) "
        f"với phản lực bao N={r['N_comp_kN']:.1f} kN, N_nhổ={r['N_uplift_kN']:.1f} kN, V={r['V_res_kN']:.1f} kN, "
        f"Mx/My={r['Mx_kNm']:.1f}/{r['My_kNm']:.1f} kN·m. Khối lượng phần ngầm: Đào đất {q['excavation_m3']:.1f} m³, "
        f"BT lót {q['lean_concrete_m3']:.2f} m³, BT kết cấu {q['concrete_total_m3']:.2f} m³, Cốt thép {q['rebar_total_kg']:,.1f} kg{pile_note}."
    )
    if f["pile_count"] > 0:
        f_spec = (
            f"{f['pile_count']} cọc □{f['pile_section_mm']} L={f['pile_length_m']:.1f}m; "
            f"P_max={f['P_max_pile_kN']:.1f}/{f['P_allow_pile_group_kN']:.1f} kN; Thép đài {f['rebar_x_label']}/{f['rebar_y_label']}"
        )
    else:
        f_spec = (
            f"p_tb={f['p_base_std_kPa']:.1f}/[R]={f['R0_allow_kPa']:.1f} kPa; SF_nhổ={f['uplift_sf']:.2f}; "
            f"Thép đáy {f['rebar_x_label']}/{f['rebar_y_label']}"
            + (f"; Thép trên {f['top_rebar_x_label']}" if f.get("top_rebar_x_label") else "")
        )
    rows = [
        [
            f"1. {fnd_res['foundation_type']} ({f['id']})",
            f"{f['L_m']:.2f}×{f['B_m']:.2f}×{f['H_m']:.2f}m (Df={f['Df_m']:.2f}m)",
            f_spec,
            f["status"],
        ],
        [
            "2. Cổ móng & Neo bu-lông",
            f"{p['L_mm']}×{p['B_mm']}mm; H={p['H_m']:.2f}m",
            f"Ngàm neo {p['req_embed_mm']}/{p['avail_embed_mm']}mm; Dư biên {p['baseplate_clearance_mm']:.0f}mm; {p['rebar_label']}",
            "ĐẠT" if p["ok"] else "KHÔNG ĐẠT",
        ],
        [
            "3. Đà kiềng giằng chân cột",
            f"{t['b_mm']}×{t['h_mm']}mm (L={fnd_res['tie_total_length_m']:.1f}md)",
            f"T={t['T_axial_kN']:.1f} kN; M={t['M_design_kNm']:.1f} kN·m; D/C={t['dc']:.3f}; {t['rebar_label']}",
            "ĐẠT" if t["ok"] else "KHÔNG ĐẠT",
        ],
    ]
    return summary, rows
