"""Thiết kế Liên kết (Chân cột, Nách khung, Đỉnh kèo) theo TCVN 5575:2024 & Bóc tách BOQ Khung Zamil."""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from core.steel.zamil_design import PURLIN_CATALOG, run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_zamil_model import SteelZamilConfig

# Tiết diện tinh & cường độ tính toán bu-lông theo TCVN 5575:2024 (Bảng 6)
BOLT_NET_AREA_MM2: Dict[int, float] = {
    16: 157.0,
    20: 245.0,
    22: 303.0,
    24: 353.0,
    27: 459.0,
    30: 561.0,
    36: 817.0,
}

ANCHOR_BOLT_GRADES: Dict[str, Dict[str, float]] = {
    "Cấp 5.6 (Thép CT3/C45)": {"ftb_MPa": 195.0, "fvb_MPa": 190.0},
    "Cấp 8.8 (Bu-lông neo CĐC)": {"ftb_MPa": 320.0, "fvb_MPa": 300.0},
}

HS_BOLT_GRADES: Dict[str, Dict[str, float]] = {
    "Cấp 8.8 (TCVN 5575)": {"ftb_MPa": 400.0, "fvb_MPa": 320.0},
    "Cấp 10.9 (Cường độ cao)": {"ftb_MPa": 500.0, "fvb_MPa": 400.0},
}


def _max_cnc_rows_for_plate(L_mm: int, d_bolt_mm: int, is_baseplate: bool = False) -> int:
    """Số hàng bu-lông tối đa dọc chiều dài L_mm đảm bảo khoảng cách lỗ CNC Bảng 38 TCVN 5575:2024."""
    d0 = d_bolt_mm + (3 if is_baseplate else 2)
    e_min_req = 1.5 * d0
    p_min_req = 2.5 * d0
    e_y = int(max(math.ceil(e_min_req / 5.0) * 5, min(60, int(round(L_mm * 0.14 / 5.0) * 5))))
    e_y = min(e_y, max(25, (L_mm // 2) - 10))
    usable = L_mm - 2.0 * e_y
    if usable < p_min_req:
        return 2
    return max(2, int(math.floor(usable / p_min_req)) + 1)


def _cnc_width_ok_2cols(B_mm: int, d_bolt_mm: int, is_baseplate: bool = False) -> bool:
    """Kiểm tra bề rộng bản mã B_mm đủ đặt 2 dãy bu-lông theo Bảng 38 TCVN 5575:2024."""
    d0 = d_bolt_mm + (3 if is_baseplate else 2)
    e_min_req = 1.5 * d0
    p_min_req = 2.5 * d0
    e_x = int(max(math.ceil(e_min_req / 5.0) * 5, min(55, int(round(B_mm * 0.22 / 5.0) * 5))))
    e_x = min(e_x, max(25, (B_mm // 2) - 10))
    return (e_x >= e_min_req - 0.1) and ((B_mm - 2.0 * e_x) >= p_min_req - 0.1)


def design_baseplate_connection(
    cfg: SteelZamilConfig,
    fem: Dict[str, Any],
    anchor_grade: str = "Cấp 5.6 (Thép CT3/C45)",
    pedestal_concrete_Rb_MPa: float = 14.5,
) -> Dict[str, Any]:
    """Thiết kế liên kết Chân cột (Bản đế, Gân tăng cứng & Bu-lông neo) theo bao phản lực ULS."""
    base_env = fem["base_envelope"]
    N_comp = max((float(b["N_comp_max_kN"]) for b in base_env), default=50.0)
    N_uplift = abs(min((float(b["N_uplift_kN"]) for b in base_env), default=0.0))
    Vx_max = max((abs(float(b["Vx_max_kN"])) for b in base_env), default=15.0)
    Mz_max = max((abs(float(b["Mz_max_kNm"])) for b in base_env), default=0.0)

    is_fixed = str(cfg.base_support) == "Ngàm"
    mat = get_steel_material_params(cfg.steel_grade)
    f_steel = float(mat["f_MPa"])

    # 1. Kích thước bản đế (mm) phủ qua tiết diện chân cột
    h_c = int(cfg.col_h_bot_mm)
    bf_c = int(cfg.col_bf_mm)
    L_bp = int(math.ceil((h_c + (240 if is_fixed else 140)) / 20.0) * 20)
    B_bp = int(math.ceil((bf_c + 140) / 20.0) * 20)
    Rb_loc = round(1.35 * pedestal_concrete_Rb_MPa, 2)

    def _calc_plate_metrics(L_val: int, B_val: int, max_t: int) -> Tuple[float, float, int, float]:
        A_val = float(L_val * B_val)
        W_val = float(B_val * (L_val ** 2) / 6.0)
        sig = (N_comp * 1e3) / A_val + (Mz_max * 1e6) / W_val
        e_bear = sig / Rb_loc
        c_cant = max(0.5 * (B_val - bf_c), 0.5 * (L_val - h_c), 70.0)
        m_pl = 0.5 * sig * (c_cant ** 2)
        t_rq = math.sqrt((6.0 * m_pl) / max(f_steel, 100.0))
        t_val = max(16 if is_fixed else 14, int(math.ceil(t_rq / 2.0) * 2))
        t_val = min(max_t, t_val)
        e_pl = (6.0 * m_pl) / (f_steel * (t_val ** 2))
        return sig, e_bear, t_val, e_pl

    sigma_c_max, eta_bearing, t_bp, eta_plate = _calc_plate_metrics(L_bp, B_bp, max_t=36)
    while eta_bearing > 1.0 and L_bp < h_c + 600:
        L_bp += 40
        B_bp += 20
        sigma_c_max, eta_bearing, t_bp, eta_plate = _calc_plate_metrics(L_bp, B_bp, max_t=48)
    if eta_plate > 1.0:
        sigma_c_max, eta_bearing, t_bp, eta_plate = _calc_plate_metrics(L_bp, B_bp, max_t=48)

    from core.steel.steel_connections_fire_boq import check_anchor_concrete_breakout

    def _eval_anchor(n_b: int, d_val: int, g_name: str, extra_len: int = 0) -> Dict[str, Any]:
        ab_loc = ANCHOR_BOLT_GRADES.get(g_name, ANCHOR_BOLT_GRADES["Cấp 5.6 (Thép CT3/C45)"])
        n_tens = max(n_b // 2, 1)
        lever_m = max(0.25, (L_bp - 100.0) / 1000.0)
        T_from_M = (Mz_max / lever_m) if is_fixed else 0.0
        T_b = max(N_uplift / n_b, (N_uplift * 0.5 + T_from_M) / n_tens)
        V_b = Vx_max / n_b
        Abn = BOLT_NET_AREA_MM2[d_val]
        Nt_cap = (Abn * ab_loc["ftb_MPa"] * 0.85) / 1e3
        Nv_cap = (Abn * ab_loc["fvb_MPa"] * 0.85) / 1e3
        e_b = math.hypot(T_b / max(Nt_cap, 1.0), V_b / max(Nv_cap, 1.0))
        a_len = max(600, int(math.ceil((28 * d_val) / 50.0) * 50)) + extra_len
        cb_c = check_anchor_concrete_breakout(T_b * n_tens, n_tens, a_len, L_bp, B_bp, fck_MPa=20.0)
        return {
            "n_bolts": n_b,
            "d": d_val,
            "grade": g_name,
            "T_b": T_b,
            "V_b": V_b,
            "eta_bolt": e_b,
            "anchor_len_mm": a_len,
            "cb_cone": cb_c,
            "ok": (e_b <= 1.0) and cb_c["ok"],
        }

    # 3. Giữ nguyên bậc chuẩn (4 khớp / 8 ngàm, M20..M30) cho các ca thông thường
    base_n_bolts = 8 if is_fixed else 4
    best = _eval_anchor(base_n_bolts, 20, anchor_grade)
    for d in (20, 22, 24, 27, 30):
        cand = _eval_anchor(base_n_bolts, d, anchor_grade)
        best = cand
        if cand["eta_bolt"] <= 0.90:
            break

    # 3b. Thang hội tụ cho khung nhịp lớn / tải nhổ-cắt cực đoan nếu bậc chuẩn chưa đạt
    if not best["ok"]:
        alt_grade = "Cấp 8.8 (Bu-lông neo CĐC)"
        grade_seq = [anchor_grade] if anchor_grade == alt_grade else [anchor_grade, alt_grade]
        n_seq = [n for n in (base_n_bolts, base_n_bolts + 2, base_n_bolts + 4, 12) if n >= base_n_bolts and n <= 12]
        n_seq = list(dict.fromkeys(n_seq))
        found_ok = False
        for g_try in grade_seq:
            for n_try in n_seq:
                for d_try in (24, 27, 30, 36):
                    if not _cnc_width_ok_2cols(B_bp, d_try, is_baseplate=True):
                        continue
                    if (n_try // 2) > _max_cnc_rows_for_plate(L_bp, d_try, is_baseplate=True):
                        continue
                    cand = _eval_anchor(n_try, d_try, g_try)
                    if cand["eta_bolt"] <= 1.0 and not cand["cb_cone"]["ok"]:
                        for extra in range(50, 650, 50):
                            cand = _eval_anchor(n_try, d_try, g_try, extra_len=extra)
                            if cand["cb_cone"]["ok"]:
                                break
                    if cand["ok"]:
                        best = cand
                        found_ok = True
                        break
                    if max(cand["eta_bolt"], cand["cb_cone"]["eta_breakout"]) < max(best["eta_bolt"], best["cb_cone"]["eta_breakout"]):
                        best = cand
                if found_ok:
                    break
            if found_ok:
                break

    n_bolts = int(best["n_bolts"])
    chosen_d = int(best["d"])
    eff_anchor_grade = str(best["grade"])
    T_per_bolt_kN = float(best["T_b"])
    V_per_bolt_kN = float(best["V_b"])
    eta_bolt = float(best["eta_bolt"])
    anchor_len_mm = int(best["anchor_len_mm"])
    cb_cone = best["cb_cone"]

    shear_key_needed = Vx_max > (0.35 * max(N_comp * 0.4, 1.0) + n_bolts * 25.0)
    weld_hf_mm = max(6, min(14, int(round(0.75 * max(cfg.col_tw_mm, cfg.col_tf_mm)))))

    ok = (eta_bearing <= 1.0) and (eta_plate <= 1.0) and (eta_bolt <= 1.0) and cb_cone["ok"]
    return {
        "name": "Liên kết Chân cột (Bản đế & Bu-lông neo)",
        "support_mode": cfg.base_support,
        "N_comp_kN": round(N_comp, 1),
        "N_uplift_kN": round(N_uplift, 1),
        "Vx_kN": round(Vx_max, 1),
        "Mz_kNm": round(Mz_max, 1),
        "plate_L_mm": L_bp,
        "plate_B_mm": B_bp,
        "plate_t_mm": t_bp,
        "plate_label": f"PL {L_bp}×{B_bp}×{t_bp} mm",
        "sigma_c_MPa": round(sigma_c_max, 2),
        "Rb_loc_MPa": Rb_loc,
        "eta_bearing": round(eta_bearing, 3),
        "eta_plate": round(eta_plate, 3),
        "anchor_grade": eff_anchor_grade,
        "bolt_qty": n_bolts,
        "bolt_diam_mm": chosen_d,
        "bolt_label": f"{n_bolts}Ø{chosen_d} (L={anchor_len_mm}mm, {eff_anchor_grade.split(' ')[1]})",
        "anchor_len_mm": anchor_len_mm,
        "T_per_bolt_kN": round(T_per_bolt_kN, 1),
        "V_per_bolt_kN": round(V_per_bolt_kN, 1),
        "eta_bolt": round(eta_bolt, 3),
        "weld_hf_mm": weld_hf_mm,
        "shear_key_needed": shear_key_needed,
        "stiffener_note": "Gân tăng cứng dày 10mm hai bên cánh & bụng" if is_fixed else "Gân tăng cứng dày 8–10mm tại 2 cánh",
        "concrete_breakout": cb_cone,
        "max_dc": round(max(eta_bearing, eta_plate, eta_bolt, cb_cone["eta_breakout"]), 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def _design_endplate_moment_joint(
    name: str,
    M_kNm: float,
    V_kN: float,
    N_kN: float,
    h_sec_mm: int,
    bf_sec_mm: int,
    tw_mm: int,
    tf_mm: int,
    steel_grade: str,
    hs_grade: str,
    is_eave: bool,
) -> Dict[str, Any]:
    """Thiết kế liên kết mặt bích đầu + bu-lông cường độ cao (Nách khung hoặc Đỉnh kèo) theo TCVN 5575:2024."""
    mat = get_steel_material_params(steel_grade)
    f_steel = float(mat["f_MPa"])
    f_wf = 180.0  # Đường hàn góc que hàn E42/E50 (f_wf = 180 MPa theo TCVN 5575)

    # Kích thước mặt bích đầu mở rộng 2 phía cánh để đặt hàng bu-lông ngoài cánh
    L_ep = int(math.ceil((h_sec_mm + (200 if is_eave else 160)) / 20.0) * 20)
    B_ep = int(math.ceil((bf_sec_mm + 40) / 10.0) * 10)

    # Đường hàn góc liên kết cánh chịu lực kéo N_flange = M / (h - tf)
    N_flange_kN = abs(M_kNm) / max((h_sec_mm - tf_mm) / 1000.0, 0.15)
    lw_flange_mm = 2.0 * (bf_sec_mm - 10.0) + 2.0 * (bf_sec_mm - tw_mm - 20.0)
    hf_req = (N_flange_kN * 1e3) / max(0.7 * f_wf * lw_flange_mm, 1.0)
    weld_hf = max(6, min(20, int(math.ceil(max(hf_req, 0.7 * tf_mm)))))
    eta_weld = (N_flange_kN * 1e3) / max(0.7 * weld_hf * f_wf * lw_flange_mm, 1.0)

    from core.steel.steel_connections_fire_boq import check_endplate_prying_and_bearing

    def _eval_joint(n_r: int, d_val: int, g_name: str, max_t_ep: int = 36) -> Dict[str, Any]:
        hb_loc = HS_BOLT_GRADES.get(g_name, HS_BOLT_GRADES["Cấp 8.8 (TCVN 5575)"])
        n_b = 2 * n_r
        y_rows_mm: List[float] = []
        if n_r >= 4:
            y_top_out = float(h_sec_mm) + 45.0
            y_top_in = float(h_sec_mm) - 55.0
            y_bot_in = 55.0
            y_rows_mm.append(y_top_out)
            y_rows_mm.append(y_top_in)
            mid_cnt = n_r - 3
            for k in range(1, mid_cnt + 1):
                frac = k / (mid_cnt + 1)
                y_rows_mm.append(y_top_in - frac * (y_top_in - y_bot_in))
            y_rows_mm.append(y_bot_in)

        sum_2y2_m2 = sum(2.0 * ((y / 1000.0) ** 2) for y in y_rows_mm)
        y_max_m = max(y_rows_mm) / 1000.0
        T_max = max(0.0, (abs(M_kNm) * y_max_m) / max(sum_2y2_m2, 1e-4) - (max(0.0, N_kN) / n_b))
        V_b = abs(V_kN) / n_b

        Abn = BOLT_NET_AREA_MM2[d_val]
        Nt_cap = (Abn * hb_loc["ftb_MPa"] * 0.90) / 1e3
        Nv_cap = (Abn * hb_loc["fvb_MPa"] * 0.90) / 1e3
        e_b = math.hypot(T_max / max(Nt_cap, 1.0), V_b / max(Nv_cap, 1.0))

        m_ep_mm = 45.0
        b_eff_mm = min(float(B_ep), max(120.0, 3.0 * d_val + 60.0))
        M_ep_Nmm = (2.0 * T_max * 1e3) * m_ep_mm / 4.0
        t_ep_req = math.sqrt((6.0 * M_ep_Nmm) / max(b_eff_mm * f_steel, 1.0))
        t_ep_val = max(16 if is_eave else 14, int(math.ceil(t_ep_req / 2.0) * 2))
        t_ep_val = min(min(32, max_t_ep), t_ep_val)
        e_ep = (6.0 * M_ep_Nmm) / (b_eff_mm * f_steel * (t_ep_val ** 2))

        prying = check_endplate_prying_and_bearing(
            T_max, V_b, d_val, t_ep_val, f_steel, hb_loc["ftb_MPa"], Abn, B_ep
        )
        while (not prying["ok"] or e_ep > 1.0) and t_ep_val < max_t_ep:
            t_ep_val += 2
            e_ep = (6.0 * M_ep_Nmm) / (b_eff_mm * f_steel * (t_ep_val ** 2))
            prying = check_endplate_prying_and_bearing(
                T_max, V_b, d_val, t_ep_val, f_steel, hb_loc["ftb_MPa"], Abn, B_ep
            )

        dc_max = max(e_b, e_ep, eta_weld, prying["eta_tstub"], prying["eta_bearing"])
        cand_ok = (e_b <= 1.0) and (e_ep <= 1.0) and (eta_weld <= 1.0) and prying["ok"]
        return {
            "n_rows": n_r,
            "n_bolts": n_b,
            "d": d_val,
            "grade": g_name,
            "T_max": T_max,
            "V_b": V_b,
            "eta_bolt": e_b,
            "t_ep": t_ep_val,
            "eta_ep": e_ep,
            "prying": prying,
            "max_dc": dc_max,
            "ok": cand_ok,
        }

    # Bậc 1 (chuẩn mặc định — giữ 100% tương thích các khung thông thường)
    n_rows_base = 6 if (is_eave and h_sec_mm >= 650) else (5 if is_eave else 4)
    chosen = _eval_joint(n_rows_base, 20, hs_grade, max_t_ep=36)
    for d in (20, 22, 24, 27, 30):
        cand = _eval_joint(n_rows_base, d, hs_grade, max_t_ep=36)
        chosen = cand
        if cand["eta_bolt"] <= 0.88:
            break

    # Bậc 2–4 (chỉ kích hoạt cho khung nhịp lớn / mô-men cực đoan khi bậc 1 chưa ĐẠT)
    if not chosen["ok"]:
        grade_109 = "Cấp 10.9 (Cường độ cao)"
        search_tiers: List[Tuple[str, Tuple[int, ...], int]] = [
            (hs_grade, (24, 27, 30), n_rows_base + 1),
        ]
        if hs_grade != grade_109:
            search_tiers.append((grade_109, (24, 27, 30), n_rows_base))
        search_tiers.append((grade_109, (36,), n_rows_base))

        first_passing: Dict[str, Any] | None = None
        for g_try, d_list, r_start in search_tiers:
            for d_try in d_list:
                if not _cnc_width_ok_2cols(B_ep, d_try, is_baseplate=False):
                    continue
                max_r_cnc = min(12, _max_cnc_rows_for_plate(L_ep, d_try, is_baseplate=False))
                if r_start > max_r_cnc:
                    continue
                for r_try in range(r_start, max_r_cnc + 1):
                    cand = _eval_joint(r_try, d_try, g_try, max_t_ep=44)
                    if cand["max_dc"] < chosen["max_dc"]:
                        chosen = cand
                    if cand["ok"]:
                        if first_passing is None:
                            first_passing = cand
                        if cand["eta_bolt"] <= 0.92:
                            chosen = cand
                            first_passing = cand
                            break
                if first_passing is not None and first_passing["eta_bolt"] <= 0.92:
                    break
            if first_passing is not None:
                chosen = first_passing
                break

    n_rows = int(chosen["n_rows"])
    n_bolts = int(chosen["n_bolts"])
    chosen_d = int(chosen["d"])
    eff_hs_grade = str(chosen["grade"])
    T_max_bolt_kN = float(chosen["T_max"])
    V_per_bolt_kN = float(chosen["V_b"])
    eta_bolt = float(chosen["eta_bolt"])
    t_ep = int(chosen["t_ep"])
    eta_ep = float(chosen["eta_ep"])
    prying_res = chosen["prying"]
    ok = bool(chosen["ok"])

    return {
        "name": name,
        "M_des_kNm": round(abs(M_kNm), 1),
        "V_des_kN": round(abs(V_kN), 1),
        "N_des_kN": round(N_kN, 1),
        "plate_L_mm": L_ep,
        "plate_B_mm": B_ep,
        "plate_t_mm": t_ep,
        "plate_label": f"PL {L_ep}×{B_ep}×{t_ep} mm (mỗi bên)",
        "hs_grade": eff_hs_grade,
        "bolt_qty": n_bolts,
        "bolt_rows": n_rows,
        "bolt_diam_mm": chosen_d,
        "bolt_label": f"{n_bolts}-M{chosen_d} ({eff_hs_grade.split(' ')[1]})",
        "T_max_bolt_kN": round(T_max_bolt_kN, 1),
        "V_per_bolt_kN": round(V_per_bolt_kN, 1),
        "eta_bolt": round(eta_bolt, 3),
        "eta_plate": round(eta_ep, 3),
        "weld_hf_mm": weld_hf,
        "eta_weld": round(eta_weld, 3),
        "prying": prying_res,
        "max_dc": round(max(eta_bolt, eta_ep, eta_weld, prying_res["eta_tstub"], prying_res["eta_bearing"]), 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def build_zamil_connections_and_boq(
    info: ProjectInfo,
    fem_result: Dict[str, Any] | None = None,
    design_result: Dict[str, Any] | None = None,
    anchor_grade: str = "Cấp 5.6 (Thép CT3/C45)",
    hs_grade: str = "Cấp 8.8 (TCVN 5575)",
) -> Dict[str, Any]:
    """Chạy thiết kế trọn bộ 3 liên kết điển hình & bóc tách khối lượng Thép – Tôn – Bu-lông toàn nhà xưởng."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem = fem_result or run_zamil_fem_analysis(info, cfg)
    des = design_result or run_zamil_design_checks(info, fem_result=fem, cfg=cfg)
    geom = fem["mesh"]["geom"]

    # 1. Lấy nội lực bao tại chân cột, nách khung (R1) và đỉnh kèo (R2) theo nguồn 2D hoặc 3D
    src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    if src == "3D":
        from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
        f3d = run_zamil_space_frame_3d(info, cfg, fem_2d=fem)
        g3 = f3d["group_envelope_3d"]
        m_eave = max(g3.get("R1_L", {}).get("M_max_abs_kNm", 0.0), g3.get("R1_R", {}).get("M_max_abs_kNm", 0.0))
        v_eave = max(g3.get("R1_L", {}).get("V_max_abs_kN", 0.0), g3.get("R1_R", {}).get("V_max_abs_kN", 0.0))
        n_eave = max(g3.get("R1_L", {}).get("N_comp_max_kN", 0.0), g3.get("R1_R", {}).get("N_comp_max_kN", 0.0))
        m_ridge = max(g3.get("R2_L", {}).get("M_max_abs_kNm", 0.0), g3.get("R2_R", {}).get("M_max_abs_kNm", 0.0))
        v_ridge = max(g3.get("R2_L", {}).get("V_max_abs_kN", 0.0), g3.get("R2_R", {}).get("V_max_abs_kN", 0.0))
        n_ridge = max(g3.get("R2_L", {}).get("N_comp_max_kN", 0.0), g3.get("R2_R", {}).get("N_comp_max_kN", 0.0))
        fem_for_base = {
            **fem,
            "base_envelope": [
                {
                    "N_comp_max_kN": r["Rz_comp_kN"],
                    "N_uplift_kN": r["Rz_uplift_kN"],
                    "Vx_max_kN": math.hypot(r["Rx_max_kN"], r["Ry_max_kN"]),
                    "Mz_max_kNm": math.hypot(r["My_max_kNm"], r["Mx_max_kNm"]),
                }
                for r in f3d["mid_base_reactions_3d"]
            ],
        }
        base_conn = design_baseplate_connection(cfg, fem_for_base, anchor_grade=anchor_grade)
    else:
        grp_map = {g["group_code"]: g for g in fem["group_envelope"]}
        m_eave = max(grp_map.get("R1_L", {}).get("M_max_abs_kNm", 0.0), grp_map.get("R1_R", {}).get("M_max_abs_kNm", 0.0))
        v_eave = max(grp_map.get("R1_L", {}).get("V_max_abs_kN", 0.0), grp_map.get("R1_R", {}).get("V_max_abs_kN", 0.0))
        n_eave = max(grp_map.get("R1_L", {}).get("N_comp_max_kN", 0.0), grp_map.get("R1_R", {}).get("N_comp_max_kN", 0.0))
        m_ridge = max(grp_map.get("R2_L", {}).get("M_max_abs_kNm", 0.0), grp_map.get("R2_R", {}).get("M_max_abs_kNm", 0.0))
        v_ridge = max(grp_map.get("R2_L", {}).get("V_max_abs_kN", 0.0), grp_map.get("R2_R", {}).get("V_max_abs_kN", 0.0))
        n_ridge = max(grp_map.get("R2_L", {}).get("N_comp_max_kN", 0.0), grp_map.get("R2_R", {}).get("N_comp_max_kN", 0.0))
        base_conn = design_baseplate_connection(cfg, fem, anchor_grade=anchor_grade)
    eave_conn = _design_endplate_moment_joint(
        "Liên kết Nách khung (Cột biên – Kèo vát R1)",
        m_eave, v_eave, n_eave,
        cfg.rafter_h_eave_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
        cfg.steel_grade, hs_grade, is_eave=True,
    )
    ridge_conn = _design_endplate_moment_joint(
        "Liên kết Đỉnh kèo (Nối bích đầu R2 – R2)",
        m_ridge, v_ridge, n_ridge,
        cfg.rafter_h_ridge_mm, cfg.rafter_bf_mm, cfg.rafter_tw_mm, cfg.rafter_tf_mm,
        cfg.steel_grade, hs_grade, is_eave=False,
    )
    connections = [base_conn, eave_conn, ridge_conn]

    # 2. Bóc tách khối lượng Thép, Bu-lông & Tôn lợp toàn nhà xưởng
    n_frames = int(geom["num_frames"])
    n_bays = max(1, int(cfg.num_bays))
    n_sp = int(geom["num_spans"])
    L_tot = float(geom["total_length_m"])
    W_tot = float(geom["total_width_m"])
    He = float(geom["eave_height_m"])
    Hr = float(geom["ridge_height_m"])
    half_slope = float(geom["half_rafter_slope_m"])
    sec_list = geom["sections"]

    # Thép khung chính (phân tách Cột & Kèo dựa trên tích phân tiết diện vát)
    col_wt_m = 0.5 * (sec_list[0].weight_kg_m + sec_list[1].weight_kg_m)
    col_edge_1f_kg = 2.0 * col_wt_m * He
    col_mid_1f_kg = (sec_list[5].weight_kg_m * He) if (n_sp == 2 and len(sec_list) > 5) else 0.0
    rafter_1f_kg = max(0.0, float(geom["frame_main_steel_kg"]) - col_edge_1f_kg - col_mid_1f_kg)

    total_col_kg = round((col_edge_1f_kg + col_mid_1f_kg) * n_frames, 1)
    total_rafter_kg = round(rafter_1f_kg * n_frames, 1)

    # Bản đế, mặt bích đầu, bản mã & sườn tăng cứng (tính theo bản đế/mặt bích thật + ~8% gân tăng cứng)
    rho = 7.85e-6  # kg / mm³
    n_cols_per_frame = 2 + (1 if n_sp == 2 else 0)
    bp_wt_1 = base_conn["plate_L_mm"] * base_conn["plate_B_mm"] * base_conn["plate_t_mm"] * rho
    ep_eave_wt_1 = 2.0 * eave_conn["plate_L_mm"] * eave_conn["plate_B_mm"] * eave_conn["plate_t_mm"] * rho
    ep_ridge_wt_1 = 2.0 * ridge_conn["plate_L_mm"] * ridge_conn["plate_B_mm"] * ridge_conn["plate_t_mm"] * rho
    plates_and_stiff_kg = round(
        n_frames * (n_cols_per_frame * bp_wt_1 + (2 * n_sp) * ep_eave_wt_1 + n_sp * ep_ridge_wt_1)
        + 0.08 * (total_col_kg + total_rafter_kg),
        1,
    )
    main_steel_total_kg = round(total_col_kg + total_rafter_kg + plates_and_stiff_kg, 1)

    # Kết cấu phụ: Xà gồ mái + Xà gồ vách + Ty giằng + Giằng mái/cột X + Thanh chống dọc
    p_cat = PURLIN_CATALOG.get(cfg.purlin_profile, PURLIN_CATALOG["Z200x72x20x2.0"])
    n_roof_purlin_lines = 2 * n_sp * (int(math.ceil(half_slope / max(float(cfg.purlin_spacing_m), 0.8))) + 1)
    roof_purlin_len_m = round(n_roof_purlin_lines * L_tot * 1.06, 1)  # +6% đoạn chập gối Z
    roof_purlin_kg = round(roof_purlin_len_m * p_cat["kg_m"], 1)

    n_wall_girt_lines = 2 * int(math.ceil(max(He - 1.2, 2.0) / 1.5))
    wall_girt_len_m = round((n_wall_girt_lines * L_tot + 2 * int(math.ceil(He / 1.5)) * W_tot) * 1.04, 1)
    wall_girt_kg = round(wall_girt_len_m * (p_cat["kg_m"] * 0.82), 1)

    # Giằng mái chữ X, giằng cột, thanh chống dọc (khoang đầu, cuối & khoang giữa nếu >= 7 gian)
    n_brace_bays = 3 if n_bays >= 7 else (2 if n_bays >= 2 else 1)
    diag_roof_len = math.hypot(float(cfg.bay_spacing_m), 6.0)
    n_roof_x_pairs = n_brace_bays * n_sp * 4
    bracing_kg = round(n_roof_x_pairs * 2.0 * diag_roof_len * 2.47 + n_brace_bays * 4.0 * math.hypot(float(cfg.bay_spacing_m), He) * 2.47 + (2 * n_sp + 1) * L_tot * 7.5, 1)

    # Ty giằng xà gồ Ø12 (0.888 kg/m)
    n_sag_per_bay = 1 if cfg.bay_spacing_m <= 6.5 else 2
    sag_rod_kg = round(n_bays * n_sag_per_bay * (2.0 * n_sp * half_slope + 2.0 * He) * 0.888, 1)
    secondary_steel_total_kg = round(roof_purlin_kg + wall_girt_kg + bracing_kg + sag_rod_kg, 1)

    # Bu-lông
    qty_anchor_bolts = n_frames * n_cols_per_frame * base_conn["bolt_qty"]
    qty_hs_bolts = n_frames * ((2 * n_sp) * eave_conn["bolt_qty"] + n_sp * ridge_conn["bolt_qty"])
    qty_purlin_bolts = int(n_frames * (n_roof_purlin_lines + n_wall_girt_lines) * 4)

    # Tôn lợp mái & Tôn vách bao che (trừ tường xây gạch chân 1.2m dọc 2 biên)
    roof_sheet_m2 = round(float(geom["roof_area_m2"]) * 1.05, 1)
    side_wall_m2 = 2.0 * L_tot * max(He - 1.2, 2.0)
    gable_wall_m2 = 2.0 * (W_tot * max(He - 1.2, 2.0) + n_sp * 0.5 * float(cfg.span_m) * (Hr - He))
    wall_sheet_m2 = round((side_wall_m2 + gable_wall_m2) * 1.05, 1)

    total_steel_kg = round(main_steel_total_kg + secondary_steel_total_kg, 1)
    floor_area = max(float(geom["floor_area_m2"]), 1.0)

    boq_rows: List[Dict[str, Any]] = [
        {"STT": 1, "Hạng mục": "Khung chính", "Mô tả cấu kiện": f"Cột biên C1 & Cột giữa tổ hợp ({cfg.steel_grade})", "ĐVT": "kg", "Khối lượng": total_col_kg, "Ghi chú": f"{n_frames} khung, H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}"},
        {"STT": 2, "Hạng mục": "Khung chính", "Mô tả cấu kiện": f"Kèo mái vát R1–R2 tổ hợp ({cfg.steel_grade})", "ĐVT": "kg", "Khối lượng": total_rafter_kg, "Ghi chú": f"Nách {cfg.haunch_len_m:.1f}m, H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})"},
        {"STT": 3, "Hạng mục": "Khung chính", "Mô tả cấu kiện": "Bản đế, mặt bích đầu, bản mã & sườn tăng cứng", "ĐVT": "kg", "Khối lượng": plates_and_stiff_kg, "Ghi chú": f"Đế {base_conn['plate_label']}, Bích nách t={eave_conn['plate_t_mm']}mm"},
        {"STT": 4, "Hạng mục": "Kết cấu phụ", "Mô tả cấu kiện": f"Xà gồ mái mạ kẽm {cfg.purlin_profile} (a={cfg.purlin_spacing_m}m)", "ĐVT": "kg", "Khối lượng": roof_purlin_kg, "Ghi chú": f"Tổng chiều dài ~{roof_purlin_len_m:,.1f} m (đã cộng chập gối)"},
        {"STT": 5, "Hạng mục": "Kết cấu phụ", "Mô tả cấu kiện": "Xà gồ vách mạ kẽm (2 biên & 2 đầu hồi)", "ĐVT": "kg", "Khối lượng": wall_girt_kg, "Ghi chú": f"Tổng chiều dài ~{wall_girt_len_m:,.1f} m"},
        {"STT": 6, "Hạng mục": "Kết cấu phụ", "Mô tả cấu kiện": "Hệ giằng mái chữ X, giằng cột & thanh chống dọc", "ĐVT": "kg", "Khối lượng": bracing_kg, "Ghi chú": f"{n_brace_bays} khoang giằng chuẩn"},
        {"STT": 7, "Hạng mục": "Kết cấu phụ", "Mô tả cấu kiện": "Ty giằng xà gồ Ø12 chống võng", "ĐVT": "kg", "Khối lượng": sag_rod_kg, "Ghi chú": f"{n_sag_per_bay} hàng ty giằng / gian"},
        {"STT": 8, "Hạng mục": "Bu-lông", "Mô tả cấu kiện": f"Bu-lông neo chân cột {base_conn['bolt_label']}", "ĐVT": "bộ", "Khối lượng": qty_anchor_bolts, "Ghi chú": f"{n_frames * n_cols_per_frame} chân cột"},
        {"STT": 9, "Hạng mục": "Bu-lông", "Mô tả cấu kiện": f"Bu-lông cường độ cao Nách & Đỉnh ({eave_conn['hs_grade'].split(' ')[1] if eave_conn['hs_grade'] == ridge_conn['hs_grade'] else eave_conn['hs_grade'].split(' ')[1] + '/' + ridge_conn['hs_grade'].split(' ')[1]})", "ĐVT": "bộ", "Khối lượng": qty_hs_bolts, "Ghi chú": f"Nách {eave_conn['bolt_label']}, Đỉnh {ridge_conn['bolt_label']}"},
        {"STT": 10, "Hạng mục": "Bu-lông", "Mô tả cấu kiện": "Bu-lông liên kết xà gồ M12×35 mạ kẽm", "ĐVT": "bộ", "Khối lượng": qty_purlin_bolts, "Ghi chú": "4 bộ/vị trí bát xà gồ"},
        {"STT": 11, "Hạng mục": "Bao che", "Mô tả cấu kiện": "Tôn lợp mái 5 sóng dày 0.45mm (đã cộng 5% chồng mí)", "ĐVT": "m²", "Khối lượng": roof_sheet_m2, "Ghi chú": f"Diện tích mái phẳng {geom['roof_area_m2']:,.1f} m²"},
        {"STT": 12, "Hạng mục": "Bao che", "Mô tả cấu kiện": "Tôn thưng vách dày 0.45mm (trên tường xây cao 1.2m)", "ĐVT": "m²", "Khối lượng": wall_sheet_m2, "Ghi chú": "2 vách biên + 2 đầu hồi"},
    ]

    all_conn_ok = all(c["ok"] for c in connections)
    # Đợt 62: Panel Zone Shear nút nách khung & BOQ Sơn chống gỉ / Sơn chống cháy PCCC (Ap/V)
    from core.steel.steel_connections_fire_boq import (
        calc_zamil_surface_and_fire_boq,
        check_panel_zone_shear,
    )
    mat_pz = get_steel_material_params(cfg.steel_grade)
    eave_conn["panel_zone"] = check_panel_zone_shear(
        m_eave, cfg.rafter_h_eave_mm, cfg.rafter_tf_mm, v_eave,
        cfg.col_h_top_mm, cfg.col_tw_mm, cfg.col_bf_mm, cfg.col_tf_mm,
        float(mat_pz["fv_MPa"]), float(mat_pz["f_MPa"]),
    )
    surface_fire = calc_zamil_surface_and_fire_boq(cfg, geom, plates_and_stiff_kg=plates_and_stiff_kg)
    next_stt = len(boq_rows) + 1
    boq_rows.append({"STT": next_stt, "Hạng mục": "Sơn chống gỉ", "Mô tả cấu kiện": "Sơn chống gỉ Alkyd/Epoxy khung thép chính (2 lớp lót + 2 lớp phủ)", "ĐVT": "m²", "Khối lượng": surface_fire["total_rust_paint_m2"], "Ghi chú": f"Chu vi thực 4 mặt • TB {surface_fire['m2_per_ton']:.1f} m²/tấn"})
    boq_rows.append({"STT": next_stt + 1, "Hạng mục": "Sơn chống cháy", "Mô tả cấu kiện": f"Sơn chống cháy PCCC khung chính (QCVN 06:2022, Ap/V max={surface_fire['max_Ap_V']:.0f} m⁻¹)", "ĐVT": "m²", "Khối lượng": surface_fire["total_fire_paint_m2"], "Ghi chú": f"DFT tham khảo R60: {surface_fire['dft_r60_mm']:.2f}mm • R90: {surface_fire['dft_r90_mm']:.2f}mm"})

    _ret_payload = {
        "force_source": src,
        "base_conn": base_conn,
        "eave_conn": eave_conn,
        "ridge_conn": ridge_conn,
        "connections": connections,
        "all_connections_ok": all_conn_ok,
        "boq_rows": boq_rows,
        "kpi": {
            "main_steel_kg": main_steel_total_kg,
            "secondary_steel_kg": secondary_steel_total_kg,
            "total_steel_kg": total_steel_kg,
            "total_steel_ton": round(total_steel_kg / 1000.0, 2),
            "main_kg_per_m2": round(main_steel_total_kg / floor_area, 1),
            "secondary_kg_per_m2": round(secondary_steel_total_kg / floor_area, 1),
            "total_kg_per_m2": round(total_steel_kg / floor_area, 1),
            "qty_anchor_bolts": qty_anchor_bolts,
            "qty_hs_bolts": qty_hs_bolts,
            "roof_sheet_m2": roof_sheet_m2,
            "wall_sheet_m2": wall_sheet_m2,
        },
        "fem": fem,
        "design": des,
    }
    # Đợt 70A: Liên thông Thiết kế Móng, Cổ móng & Đà kiềng + cộng dồn BOQ phần ngầm
    from core.steel.steel_foundation_bridge import design_zamil_foundation_system
    _f3d_fnd = locals().get("fem_3d_used") or locals().get("f3d") or locals().get("fem_3d")
    if src == "3D" and _f3d_fnd is None:
        from core.steel.steel_space_frame_3d import run_zamil_space_frame_3d
        _f3d_fnd = run_zamil_space_frame_3d(info, cfg, fem_2d=fem)
    foundation = design_zamil_foundation_system(info, fem, base_conn, fem_3d=_f3d_fnd)
    if bool(getattr(cfg, "include_foundation_in_boq", True)):
        _stt_fnd = len(boq_rows) + 1
        for _idx_f, _row_f in enumerate(foundation["boq_rows"]):
            boq_rows.append({"STT": _stt_fnd + _idx_f, **_row_f})

    _ret_payload["surface_fire"] = surface_fire
    _ret_payload["foundation"] = foundation
    _ret_payload["kpi"]["rust_paint_m2"] = surface_fire["total_rust_paint_m2"]
    _ret_payload["kpi"]["fire_paint_m2"] = surface_fire["total_fire_paint_m2"]
    _ret_payload["kpi"]["max_Ap_V"] = surface_fire["max_Ap_V"]
    _ret_payload["kpi"]["fnd_concrete_m3"] = foundation["quantities"]["concrete_total_m3"]
    _ret_payload["kpi"]["fnd_rebar_kg"] = foundation["quantities"]["rebar_total_kg"]
    _ret_payload["kpi"]["fnd_pile_m"] = foundation["quantities"]["pile_total_m"]
    return _ret_payload
