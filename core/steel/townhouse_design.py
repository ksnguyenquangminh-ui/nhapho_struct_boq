"""Thiết kế Sàn Deck 2 giai đoạn, Dầm liên hợp Đinh chống cắt Stud & Cột thép nén uốn 2 phương (TCVN 5575:2024)."""

from __future__ import annotations

import math
from typing import Any, Dict, List

from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.steel_advanced_mechanics import (
    calc_mu_multistory_sway_tcvn5575,
    calc_p_delta_stability,
    calc_phi_exy_tcvn5575,
)
from core.steel.zamil_design import _calc_phi_b_ltb, _calc_phi_buckling_tcvn5575
from core.steel.zamil_geometry import ISectionProps, get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig

# Cường độ nén tính toán Rb & mô-đun đàn hồi Eb bê tông sàn Deck (TCVN 5574:2018)
CONCRETE_DECK_PROPS: Dict[str, Dict[str, float]] = {
    "B20": {"Rb_MPa": 11.5, "fck_MPa": 16.0, "Eb_MPa": 27500.0},
    "B25": {"Rb_MPa": 14.5, "fck_MPa": 20.0, "Eb_MPa": 30000.0},
    "B30": {"Rb_MPa": 17.0, "fck_MPa": 24.0, "Eb_MPa": 32500.0},
}


def design_steel_deck_slab(cfg: SteelTownhouseConfig, loads: Dict[str, Any]) -> Dict[str, Any]:
    """Kiểm tra Sàn Deck liên hợp ở cả 2 giai đoạn: (1) Thi công đổ BT ướt không chống tạm; (2) Sử dụng liên hợp."""
    geom = loads["geom"]
    dk = loads["deck_loads"]
    meta = geom["deck_meta"]
    conc = CONCRETE_DECK_PROPS.get(cfg.concrete_grade, CONCRETE_DECK_PROPS["B25"])

    Ld_m = float(geom["deck_span_m"])
    Ld_mm = Ld_m * 1000.0
    t_mm = float(cfg.deck_thick_mm)
    E_s = 206000.0
    f_deck = float(meta["fy_MPa"]) * 0.90  # 270 MPa cho thép tôn mạ kẽm G300

    # Đặc trưng tiết diện tôn Deck trên 1m rộng
    Ix_deck_mm4 = float(meta["Ix_cm4_m_per_mm"]) * t_mm * 1e4
    Wx_deck_mm3 = float(meta["Wx_cm3_m_per_mm"]) * t_mm * 1e3

    # Liên tục qua >= 2 nhịp nếu có dầm phụ chia nhịp
    is_cont = int(cfg.sec_beam_count_per_bay) >= 1
    m_coef = 10.0 if is_cont else 8.0
    d_coef = (3.0 / 384.0) if is_cont else (5.0 / 384.0)

    # --- GIAI ĐOẠN 1: THI CÔNG ĐỔ BÊ TÔNG ƯỚT (TÔN TỰ GÁNH) ---
    M1_d_kNm = dk["q_wet_d_kN_m2"] * (Ld_m ** 2) / m_coef
    sig1_MPa = (M1_d_kNm * 1e6) / max(Wx_deck_mm3, 1.0)
    eta1_str = sig1_MPa / f_deck

    q1_k_N_mm = dk["q_wet_k_kN_m2"]  # kN/m2 trên 1m rộng = N/mm
    f1_mm = d_coef * q1_k_N_mm * (Ld_mm ** 4) / max(E_s * Ix_deck_mm4, 1.0)
    f1_lim_mm = min(20.0, Ld_mm / 180.0)
    eta1_defl = f1_mm / max(f1_lim_mm, 1.0)
    stage1_ok = (eta1_str <= 1.0) and (eta1_defl <= 1.0)

    # --- GIAI ĐOẠN 2: SỬ DỤNG (SÀN LIÊN HỢP TÔN DECK + BÊ TÔNG) ---
    q2_d = dk["dl_typ_d_kN_m2"] + dk["ll_typ_d_kN_m2"]
    q2_k = dk["dl_typ_k_kN_m2"] + dk["ll_typ_k_kN_m2"]
    M2_d_kNm = q2_d * (Ld_m ** 2) / m_coef

    h_s = float(geom["slab_total_h_mm"])
    h_rib = float(meta["rib_h_mm"])
    d_eff = max(60.0, h_s - 0.5 * h_rib)
    # Diện tích tiết diện tôn Deck trên 1m rộng (hệ số trải phẳng sóng ~1.25)
    Ap_mm2 = 1250.0 * t_mm
    N_p_N = Ap_mm2 * f_deck
    x_comp = min(h_s - h_rib, N_p_N / max(conc["Rb_MPa"] * 1000.0, 1.0))
    z_arm = max(40.0, d_eff - 0.5 * x_comp)
    M2_cap_kNm = (0.85 * N_p_N * z_arm) / 1e6  # 0.85 xét tương tác bám dính dập nổi tôn Deck
    eta2_str = M2_d_kNm / max(M2_cap_kNm, 0.1)

    # Độ võng giai đoạn sử dụng (mô-men quán tính liên hợp trung bình nứt/chưa nứt)
    h_eff = float(geom["conc_eff_h_mm"])
    I_comp_mm4 = 0.65 * (1000.0 * (h_eff ** 3) / 12.0)
    f2_mm = d_coef * q2_k * (Ld_mm ** 4) / max(conc["Eb_MPa"] * I_comp_mm4, 1.0)
    f2_lim_mm = Ld_mm / 250.0
    eta2_defl = f2_mm / max(f2_lim_mm, 1.0)
    stage2_ok = (eta2_str <= 1.0) and (eta2_defl <= 1.0)

    ok = stage1_ok and stage2_ok
    return {
        "deck_profile": cfg.deck_profile,
        "deck_thick_mm": t_mm,
        "slab_total_h_mm": int(h_s),
        "deck_span_m": round(Ld_m, 2),
        "is_continuous": is_cont,
        "mesh_rebar": cfg.mesh_rebar,
        "stage1_M_kNm_m": round(M1_d_kNm, 2),
        "stage1_sigma_MPa": round(sig1_MPa, 1),
        "stage1_eta_str": round(eta1_str, 3),
        "stage1_defl_mm": round(f1_mm, 2),
        "stage1_defl_lim_mm": round(f1_lim_mm, 2),
        "stage1_eta_defl": round(eta1_defl, 3),
        "stage1_ok": stage1_ok,
        "stage2_M_kNm_m": round(M2_d_kNm, 2),
        "stage2_M_cap_kNm_m": round(M2_cap_kNm, 2),
        "stage2_eta_str": round(eta2_str, 3),
        "stage2_defl_mm": round(f2_mm, 2),
        "stage2_defl_lim_mm": round(f2_lim_mm, 2),
        "stage2_eta_defl": round(eta2_defl, 3),
        "stage2_ok": stage2_ok,
        "max_dc": round(max(eta1_str, eta1_defl, eta2_str, eta2_defl), 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def _check_steel_beam(
    label: str,
    profile_name: str,
    sec: ISectionProps,
    span_m: float,
    M_pos_kNm: float,
    M_neg_kNm: float,
    V_max_kN: float,
    defl_sls_mm: float,
    cfg: SteelTownhouseConfig,
    mat: Dict[str, float],
    allow_composite: bool,
) -> Dict[str, Any]:
    """Kiểm tra Dầm thép (có hoặc không liên hợp Sàn Deck + Đinh chống cắt Stud) theo TCVN 5575:2024."""
    f = float(mat["f_MPa"])
    fv = float(mat["fv_MPa"])
    E = float(mat["E_MPa"])
    conc = CONCRETE_DECK_PROPS.get(cfg.concrete_grade, CONCRETE_DECK_PROPS["B25"])

    Wx_mm3 = sec.Wx_cm3 * 1000.0
    Aw_mm2 = sec.hw_mm * sec.tw_mm

    # Khi bật liên hợp đinh chống cắt Stud, mô-men dương chịu uốn hưởng hệ số tăng mô-đun liên hợp an toàn (<= 1.32x)
    comp_active = bool(allow_composite and cfg.is_composite)
    h_c_above_rib = max(50.0, float(cfg.slab_total_h_mm) - 50.0)
    b_eff_mm = min(span_m * 1000.0 / 4.0, 1500.0)
    if comp_active:
        n_mod = E / conc["Eb_MPa"]
        A_s = sec.area_cm2 * 100.0
        A_c_tr = (b_eff_mm * h_c_above_rib) / n_mod
        dist_z = 0.5 * sec.h_mm + 50.0 + 0.5 * h_c_above_rib
        y_na = (A_c_tr * dist_z) / max(A_s + A_c_tr, 1.0)
        I_comp = (sec.Ix_cm4 * 1e4) + A_s * (y_na ** 2) + A_c_tr * ((dist_z - y_na) ** 2)
        Wx_eff_pos = min(1.32 * Wx_mm3, I_comp / max(0.5 * sec.h_mm + y_na, 1.0))
        defl_eff_mm = round(defl_sls_mm / min(1.45, max(1.0, I_comp / max(sec.Ix_cm4 * 1e4, 1.0))), 2)
    else:
        Wx_eff_pos = Wx_mm3
        defl_eff_mm = round(defl_sls_mm, 2)

    # Cánh trên gắn sàn Deck -> ổn định tổng thể phi_b = 1.0 với M dương; M âm kiểm tra với đoạn cánh dưới tự do ~ 0.35*L
    phi_b_neg = _calc_phi_b_ltb(sec.h_mm, sec.bf_mm, sec.tw_mm, sec.tf_mm, max(1.0, 0.35 * span_m), E, f)
    eta_m_pos = (abs(M_pos_kNm) * 1e6) / max(Wx_eff_pos * f, 1.0)
    eta_m_neg = (abs(M_neg_kNm) * 1e6) / max(phi_b_neg * Wx_mm3 * f, 1.0)
    eta_bending = max(eta_m_pos, eta_m_neg)
    eta_shear = (abs(V_max_kN) * 1e3) / max(Aw_mm2 * fv, 1.0)

    defl_lim_mm = round((span_m * 1000.0) / 250.0, 2)
    eta_defl = defl_eff_mm / max(defl_lim_mm, 1.0)

    # Tính đinh chống cắt Stud Ø16/Ø19 trên mỗi nửa nhịp khi liên hợp
    stud_note = "Không liên hợp (thép trần)"
    stud_ok = True
    n_studs_per_beam = 0
    if comp_active:
        d_st = float(cfg.stud_diam_mm)
        fu_st = 450.0
        p_rd_steel = 0.8 * fu_st * (math.pi * d_st * d_st / 4.0) / 1.25 / 1e3
        p_rd_conc = 0.29 * (d_st ** 2) * math.sqrt(conc["fck_MPa"] * conc["Eb_MPa"]) / 1.25 / 1e3
        P_rd_kN = min(p_rd_steel, p_rd_conc)
        # Lực trượt ngang cần truyền cho liên hợp bán phần (>= 50% sức kháng cánh thép)
        V_l_kN = min(0.55 * (sec.area_cm2 * 100.0 * f) / 1e3, 0.85 * conc["Rb_MPa"] * b_eff_mm * h_c_above_rib / 1e3)
        n_req_half = max(4, int(math.ceil(V_l_kN / max(P_rd_kN, 10.0))))
        n_prov_half = max(2, int(math.floor((0.5 * span_m * 1000.0) / max(float(cfg.stud_spacing_mm), 100.0))))
        n_studs_per_beam = 2 * max(n_req_half, n_prov_half)
        stud_ok = n_prov_half >= n_req_half
        stud_note = f"Stud Ø{int(d_st)}×{cfg.stud_height_mm} a{cfg.stud_spacing_mm} ({n_prov_half}/{n_req_half} đinh/nửa nhịp, PRd={P_rd_kN:.1f} kN)"

    max_dc = max(eta_bending, eta_shear, eta_defl)
    ok = (max_dc <= 1.0) and stud_ok
    return {
        "label": label,
        "profile": profile_name,
        "span_m": round(span_m, 2),
        "M_pos_kNm": round(abs(M_pos_kNm), 1),
        "M_neg_kNm": round(abs(M_neg_kNm), 1),
        "V_max_kN": round(abs(V_max_kN), 1),
        "eta_bending": round(eta_bending, 3),
        "eta_shear": round(eta_shear, 3),
        "defl_mm": defl_eff_mm,
        "defl_lim_mm": defl_lim_mm,
        "eta_defl": round(eta_defl, 3),
        "stud_note": stud_note,
        "stud_ok": stud_ok,
        "n_studs_per_beam": n_studs_per_beam,
        "max_dc": round(max_dc, 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def _calc_townhouse_p_delta_2way(fem: Dict[str, Any]) -> Dict[str, Any]:
    """Tính chỉ số ổn định bậc 2 P-Δ (θ_X, θ_Y) & hệ số khuếch đại B2 cho khung thép nhiều tầng 2 phương."""
    geom = fem["geom"]
    uls_x = [c for c in fem["frame_X"]["combo_solutions"].values() if c.state == "ULS"]
    uls_y = [c for c in fem["frame_Y"]["combo_solutions"].values() if c.state == "ULS"]
    wx_c = next((c for c in uls_x if c.combo_code == "ULS-2"), uls_x[0])
    wy_c = next((c for c in uls_y if c.combo_code == "ULS-4"), uls_y[0])

    P_x = sum(max(0.0, wx_c.reactions[nid][1]) for nid in wx_c.reactions)
    V_x = sum(abs(wx_c.reactions[nid][0]) for nid in wx_c.reactions)
    pd_x = calc_p_delta_stability(P_x, max(V_x, 1.0), wx_c.top_drift_mm, geom["total_height_m"], label="Khung X (Gió hông)")

    n_fr_x = geom["num_bays_y"] + 1
    n_fr_y = geom["num_bays_x"] + 1
    P_tot_bldg = P_x * max(1.0, n_fr_x - 0.5)
    P_y = P_tot_bldg / max(n_fr_y, 1)
    V_y = sum(abs(wy_c.reactions[nid][0]) for nid in wy_c.reactions)
    pd_y = calc_p_delta_stability(P_y, max(V_y, 1.0), wy_c.top_drift_mm, geom["total_height_m"], label="Khung Y (Gió mặt tiền)")

    B2_gov = max(pd_x["B2"], pd_y["B2"])
    theta_gov = max(pd_x["theta"], pd_y["theta"])
    return {
        "X": pd_x,
        "Y": pd_y,
        "theta_max": round(theta_gov, 4),
        "B2_max": round(B2_gov, 3),
        "amplified": bool(pd_x["amplified"] or pd_y["amplified"]),
        "ok": bool(pd_x["ok"] and pd_y["ok"]),
        "status": pd_x["status"] if pd_x["theta"] >= pd_y["theta"] else pd_y["status"],
    }


def _check_biaxial_columns_by_story(
    cfg: SteelTownhouseConfig,
    fem: Dict[str, Any],
    mat: Dict[str, float],
    B2_x: float = 1.0,
    B2_y: float = 1.0,
) -> List[Dict[str, Any]]:
    """Kiểm tra Cột thép từng tầng chịu nén uốn đồng thời 2 phương X & Y theo TCVN 5575:2024."""
    geom = fem["geom"]
    sec = geom["sec_col"]
    f = float(mat["f_MPa"])
    fv = float(mat["fv_MPa"])
    E = float(mat["E_MPa"])

    A_mm2 = sec.area_cm2 * 100.0
    Wx_mm3 = sec.Wx_cm3 * 1000.0
    Wy_mm3 = sec.Wy_cm3 * 1000.0
    Aw_mm2 = sec.hw_mm * sec.tw_mm
    ix_mm = sec.ix_cm * 10.0
    iy_mm = sec.iy_cm * 10.0

    uls_x = [c for c in fem["frame_X"]["combo_solutions"].values() if c.state == "ULS"]
    uls_y = [c for c in fem["frame_Y"]["combo_solutions"].values() if c.state == "ULS"]

    lim_flange = round(0.5 * math.sqrt(E / f), 1)
    lim_web = round(3.2 * math.sqrt(E / f), 1)
    local_ok = (sec.slenderness_flange <= lim_flange) and (sec.slenderness_web <= lim_web)

    is_box_col = str(cfg.col_profile).startswith("SHS")
    sec_mb, sec_tb = geom["sec_mb"], geom["sec_tb"]
    n_st = geom["num_stories"]
    rows: List[Dict[str, Any]] = []
    for st_obj in geom["stories"]:
        s_idx = st_obj["index"]
        h_m = float(st_obj["height_m"])
        h_mm = h_m * 1000.0
        k_cx = sec.Ix_cm4 / h_m
        k_cy = sec.Iy_cm4 / h_m
        k_bx = sec_mb.Ix_cm4 / max(float(geom["span_x_m"]), 1.0)
        k_by = sec_tb.Ix_cm4 / max(float(geom["bay_y_m"]), 1.0)
        c_mult_top = 1.0 if s_idx == n_st else 2.0
        G_top_x = (c_mult_top * k_cx) / max(k_bx, 1.0)
        G_top_y = (c_mult_top * k_cy) / max(k_by, 1.0)
        if s_idx == 1:
            G_bot_x = 0.15 if cfg.base_support == "Ngàm" else 10.0
            G_bot_y = 0.15 if cfg.base_support == "Ngàm" else 10.0
        else:
            G_bot_x = (2.0 * k_cx) / max(k_bx, 1.0)
            G_bot_y = (2.0 * k_cy) / max(k_by, 1.0)

        mu_x = calc_mu_multistory_sway_tcvn5575(G_bot_x, G_top_x)
        mu_y = calc_mu_multistory_sway_tcvn5575(G_bot_y, G_top_y)
        lam_x = (mu_x * h_mm) / max(ix_mm, 1.0)
        lam_y = (mu_y * h_mm) / max(iy_mm, 1.0)
        phi_x = _calc_phi_buckling_tcvn5575(lam_x * math.sqrt(f / E), curve="b")
        phi_y = _calc_phi_buckling_tcvn5575(lam_y * math.sqrt(f / E), curve="b")
        phi_b = _calc_phi_b_ltb(sec.h_mm, sec.bf_mm, sec.tw_mm, sec.tf_mm, h_m, E, f)

        # Lấy bao nội lực bất lợi nhất trong tầng từ khung X và khung Y
        col_x_mems = [m.mem_id for m in fem["frame_X"]["mesh"]["members"] if m.role == "column" and m.story_index == s_idx]
        col_y_mems = [m.mem_id for m in fem["frame_Y"]["mesh"]["members"] if m.role == "column" and m.story_index == s_idx]

        N_max = 0.0
        Mx_max = 0.0
        Vx_max = 0.0
        gov_cx = ""
        for cr in uls_x:
            for mid in col_x_mems:
                mf = cr.member_forces[mid]
                if mf.N_comp_max_kN > N_max:
                    N_max = mf.N_comp_max_kN
                if mf.M_max_abs_kNm > Mx_max:
                    Mx_max = mf.M_max_abs_kNm
                    gov_cx = cr.combo_code
                Vx_max = max(Vx_max, mf.V_max_abs_kN)

        My_max = 0.0
        Vy_max = 0.0
        for cr in uls_y:
            for mid in col_y_mems:
                mf = cr.member_forces[mid]
                N_max = max(N_max, mf.N_comp_max_kN)
                My_max = max(My_max, mf.M_max_abs_kNm)
                Vy_max = max(Vy_max, mf.V_max_abs_kN)

        Mx_amp = Mx_max * B2_x
        My_amp = My_max * B2_y
        eta_str = (N_max * 1e3) / (A_mm2 * f) + (Mx_amp * 1e6) / (Wx_mm3 * f) + 0.6 * (My_amp * 1e6) / (Wy_mm3 * f)
        eta_str_alt = (N_max * 1e3) / (A_mm2 * f) + 0.6 * (Mx_amp * 1e6) / (Wx_mm3 * f) + (My_amp * 1e6) / (Wy_mm3 * f)
        eta_strength = max(eta_str, eta_str_alt)

        exy_1 = calc_phi_exy_tcvn5575(N_max, Mx_amp, 0.6 * My_amp, sec, lam_x, lam_y, phi_y, phi_b, E, f, is_box=is_box_col)
        exy_2 = calc_phi_exy_tcvn5575(N_max, 0.6 * Mx_amp, My_amp, sec, lam_x, lam_y, phi_y, phi_b, E, f, is_box=is_box_col)
        eta_stab = max(exy_1["eta_stab_in_tcvn"], exy_1["eta_stab_out_tcvn"], exy_2["eta_stab_in_tcvn"], exy_2["eta_stab_out_tcvn"])
        phi_exy_gov = min(exy_1["phi_exy"], exy_2["phi_exy"])
        phi_e_gov = min(exy_1["phi_e_x"], exy_2["phi_e_x"])
        eta_shear = (max(Vx_max, Vy_max) * 1e3) / max(Aw_mm2 * fv, 1.0)

        dc = max(eta_strength, eta_stab, eta_shear)
        ok = (dc <= 1.0) and local_ok
        rows.append(
            {
                "story_index": s_idx,
                "story_name": st_obj["name"],
                "profile": cfg.col_profile,
                "gov_combo": gov_cx or "ULS-1",
                "N_kN": round(N_max, 1),
                "Mx_kNm": round(Mx_amp, 1),
                "My_kNm": round(My_amp, 1),
                "mu_x": mu_x,
                "mu_y": mu_y,
                "lam_x": round(lam_x, 1),
                "lam_y": round(lam_y, 1),
                "phi_x": phi_x,
                "phi_y": phi_y,
                "phi_b": phi_b,
                "phi_e": round(phi_e_gov, 3),
                "phi_exy": round(phi_exy_gov, 3),
                "eta_strength": round(eta_strength, 3),
                "eta_stability": round(eta_stab, 3),
                "eta_shear": round(eta_shear, 3),
                "local_ok": local_ok,
                "dc_ratio": round(dc, 3),
                "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
                "ok": ok,
            }
        )
    return rows


def run_steel_townhouse_design(
    info: ProjectInfo,
    fem_result: Dict[str, Any] | None = None,
    cfg: SteelTownhouseConfig | None = None,
    force_source: str | None = None,
    fem_3d: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    """Chạy trọn bộ Thiết kế Bước 4 theo nguồn nội lực 2D hoặc Khung Không gian 3D (6 DOF)."""
    scfg = cfg or getattr(info, "steel_townhouse", None) or SteelTownhouseConfig()
    src = str(force_source or getattr(scfg, "analysis_force_source", "2D") or "2D").upper()
    if src not in ("2D", "3D"):
        src = "2D"
    fem = fem_result or run_steel_townhouse_fem(info, scfg)
    f3d = None
    if src == "3D":
        from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
        f3d = fem_3d or run_steel_townhouse_space_frame_3d(info, scfg, fem_2d=fem)
    geom = fem["geom"]
    loads = fem["loads"]
    mat = get_steel_material_params(scfg.steel_grade)

    # 1. Sàn Deck 2 giai đoạn
    deck = design_steel_deck_slab(scfg, loads)

    # 2. Dầm phụ Deck (dầm đơn giản nhịp span_x_m)
    bl = loads["beam_line_loads"]
    Lx = geom["span_x_m"]
    q_sb_d = bl["q_sb_dl_d"] + bl["q_sb_ll_d"]
    q_sb_k = bl["q_sb_dl_k"] + bl["q_sb_ll_k"]
    M_sb = q_sb_d * (Lx ** 2) / 8.0
    V_sb = q_sb_d * Lx / 2.0
    f_sb_mm = (5.0 / 384.0) * q_sb_k * ((Lx * 1000.0) ** 4) / max(mat["E_MPa"] * geom["sec_sb"].Ix_cm4 * 1e4, 1.0)
    sec_beam_chk = _check_steel_beam(
        "Dầm phụ Sàn Deck",
        scfg.sec_beam_profile,
        geom["sec_sb"],
        Lx,
        M_sb,
        0.0,
        V_sb,
        f_sb_mm,
        scfg,
        mat,
        allow_composite=True,
    )

    # 3. Dầm chính khung ngang X (lấy bao từ FEM 2D hoặc Không gian 3D)
    if f3d is not None:
        mb_m_pos = f3d["mb_env_3d"]["M_pos_kNm"]
        mb_m_neg = f3d["mb_env_3d"]["M_neg_kNm"]
        mb_v_max = f3d["mb_env_3d"]["V_max_kN"]
    else:
        uls_x = [c for c in fem["frame_X"]["combo_solutions"].values() if c.state == "ULS"]
        mb_mems = [m.mem_id for m in fem["frame_X"]["mesh"]["members"] if m.role == "beam"]
        mb_m_pos = max((max(0.0, cr.member_forces[mid].M_mid_kNm) for cr in uls_x for mid in mb_mems), default=0.0)
        mb_m_neg = max((max(abs(min(0.0, cr.member_forces[mid].M_i_kNm)), abs(min(0.0, cr.member_forces[mid].M_j_kNm))) for cr in uls_x for mid in mb_mems), default=0.0)
        mb_v_max = max((cr.member_forces[mid].V_max_abs_kN for cr in uls_x for mid in mb_mems), default=0.0)
    main_beam_chk = _check_steel_beam(
        "Dầm chính khung ngang X",
        scfg.main_beam_profile,
        geom["sec_mb"],
        Lx,
        mb_m_pos,
        mb_m_neg,
        mb_v_max,
        fem["serviceability"]["beam_defl_x_mm"],
        scfg,
        mat,
        allow_composite=True,
    )

    # 4. Dầm dọc biên Y (từ FEM 2D Y hoặc Không gian 3D)
    sls_y = [c for c in fem["frame_Y"]["combo_solutions"].values() if c.state == "SLS"]
    tb_defl = max((cr.max_beam_deflection_mm for cr in sls_y), default=0.0)
    if f3d is not None:
        tb_m_pos = f3d["tb_env_3d"]["M_pos_kNm"]
        tb_m_neg = f3d["tb_env_3d"]["M_neg_kNm"]
        tb_v_max = f3d["tb_env_3d"]["V_max_kN"]
    else:
        uls_y = [c for c in fem["frame_Y"]["combo_solutions"].values() if c.state == "ULS"]
        tb_mems = [m.mem_id for m in fem["frame_Y"]["mesh"]["members"] if m.role == "beam"]
        tb_m_pos = max((max(0.0, cr.member_forces[mid].M_mid_kNm) for cr in uls_y for mid in tb_mems), default=0.0)
        tb_m_neg = max((max(abs(min(0.0, cr.member_forces[mid].M_i_kNm)), abs(min(0.0, cr.member_forces[mid].M_j_kNm))) for cr in uls_y for mid in tb_mems), default=0.0)
        tb_v_max = max((cr.member_forces[mid].V_max_abs_kN for cr in uls_y for mid in tb_mems), default=0.0)
    tie_beam_chk = _check_steel_beam(
        "Dầm dọc khung biên Y",
        scfg.tie_beam_profile,
        geom["sec_tb"],
        geom["bay_y_m"],
        tb_m_pos,
        tb_m_neg,
        tb_v_max,
        tb_defl,
        scfg,
        mat,
        allow_composite=False,
    )

    beam_checks = [main_beam_chk, tie_beam_chk, sec_beam_chk]

    # 5. Phân tích P-Δ 2 phương & Kiểm tra Cột thép 2 phương từng tầng theo TCVN 5575:2024 Mục 9.2 (φ_e, φ_exy)
    p_delta_2w = _calc_townhouse_p_delta_2way(fem)
    B2_x, B2_y = float(p_delta_2w["X"]["B2"]), float(p_delta_2w["Y"]["B2"])
    col_checks = _check_biaxial_columns_by_story(scfg, fem, mat, B2_x=B2_x, B2_y=B2_y)
    if f3d is not None:
        sec_c = geom["sec_col"]
        is_box_c = str(scfg.col_profile).startswith("SHS")
        A_mm2, Wx_mm3, Wy_mm3, Aw_mm2 = sec_c.area_cm2 * 100.0, sec_c.Wx_cm3 * 1000.0, sec_c.Wy_cm3 * 1000.0, sec_c.hw_mm * sec_c.tw_mm
        f_m, fv_m, E_m = float(mat["f_MPa"]), float(mat["fv_MPa"]), float(mat["E_MPa"])
        for c_row in col_checks:
            c3 = f3d["col_env_by_story"].get(c_row["story_index"])
            if not c3:
                continue
            N_3 = c3["N_kN"]
            Mx_3 = round(c3["Mx_kNm"] * B2_x, 1)
            My_3 = round(c3["My_kNm"] * B2_y, 1)
            V_3 = c3["V_kN"]
            e_str = max(
                (N_3 * 1e3) / (A_mm2 * f_m) + (Mx_3 * 1e6) / (Wx_mm3 * f_m) + 0.6 * (My_3 * 1e6) / (Wy_mm3 * f_m),
                (N_3 * 1e3) / (A_mm2 * f_m) + 0.6 * (Mx_3 * 1e6) / (Wx_mm3 * f_m) + (My_3 * 1e6) / (Wy_mm3 * f_m),
            )
            exy_3 = calc_phi_exy_tcvn5575(N_3, Mx_3, My_3, sec_c, c_row["lam_x"], c_row["lam_y"], c_row["phi_y"], c_row["phi_b"], E_m, f_m, is_box=is_box_c)
            e_stb = max(exy_3["eta_stab_in_tcvn"], exy_3["eta_stab_out_tcvn"])
            e_shr = (V_3 * 1e3) / max(Aw_mm2 * fv_m, 1.0)
            dc_3 = max(e_str, e_stb, e_shr)
            c_row["gov_combo"] = f"{c3['gov_combo']} (3D)"
            c_row["N_kN"] = N_3
            c_row["Mx_kNm"] = Mx_3
            c_row["My_kNm"] = My_3
            c_row["phi_e"] = round(exy_3["phi_e_x"], 3)
            c_row["phi_exy"] = round(exy_3["phi_exy"], 3)
            c_row["eta_strength"] = round(e_str, 3)
            c_row["eta_stability"] = round(e_stb, 3)
            c_row["eta_shear"] = round(e_shr, 3)
            c_row["dc_ratio"] = round(dc_3, 3)
            c_row["ok"] = (dc_3 <= 1.0) and c_row["local_ok"]
            c_row["status"] = "ĐẠT" if c_row["ok"] else "KHÔNG ĐẠT"

    srv = fem["serviceability"]
    max_dc = max(
        [deck["max_dc"]]
        + [b["max_dc"] for b in beam_checks]
        + [c["dc_ratio"] for c in col_checks],
        default=0.0,
    )
    all_ok = (
        deck["ok"]
        and all(b["ok"] for b in beam_checks)
        and all(c["ok"] for c in col_checks)
        and srv["drift_x_ok"]
        and srv["drift_y_ok"]
    )

    advice: List[str] = []
    if not srv["drift_x_ok"] or not srv["drift_y_ok"]:
        advice.append("Chuyển vị ngang/độ lệch tầng vượt H/300 — nên tăng tiết diện cột H hoặc chọn chân cột «Ngàm» tại Bước 1.")
    if not deck["ok"]:
        advice.append("Sàn Deck chưa đạt ở giai đoạn thi công hoặc sử dụng — tăng chiều dày tôn Deck (0.95→1.15 mm) hoặc thêm dầm phụ chia nhỏ nhịp Deck.")
    for b in beam_checks:
        if not b["ok"]:
            advice.append(f"{b['label']} ({b['profile']}) chưa đạt (D/C={b['max_dc']:.2f}) — chọn tiết diện dầm I lớn hơn 1 cấp hoặc bật liên hợp đinh Stud.")
    for c in col_checks:
        if not c["ok"]:
            advice.append(f"Cột {c['story_name']} ({c['profile']}) chưa đạt nén uốn 2 phương (D/C={c['dc_ratio']:.2f}) — tăng tiết diện cột H/SHS.")

    if not p_delta_2w["ok"]:
        advice.append(f"Chỉ số ổn định bậc 2 P-Δ vượt 0.25 (θ_max={p_delta_2w['theta_max']:.3f}) — bắt buộc tăng kích thước cột H hoặc bố trí hệ giằng cứng!")

    # Đợt 70B: Dao động bước chân Sàn Deck, Lỗ mở cầu thang/thang máy & Động đất TCVN 9386:2012
    from core.steel.townhouse_seismic_vibration import (
        calc_townhouse_openings_and_elevator,
        calc_townhouse_seismic_tcvn9386,
        check_townhouse_deck_footfall_vibration,
    )
    footfall_vib = check_townhouse_deck_footfall_vibration(scfg, fem["loads"])
    openings = calc_townhouse_openings_and_elevator(scfg, fem["geom"], fem["loads"])
    seismic = calc_townhouse_seismic_tcvn9386(info, fem)
    if not footfall_vib["ok"]:
        advice.append(footfall_vib["note"])
    if openings["enabled"] and not openings["ok"]:
        advice.append(
            f"Lỗ mở cầu thang/thang máy ({openings['opening_ratio_pct']}% diện tích sàn) vượt giới hạn sàn cứng 25% hoặc dầm viền quá tải — cần gia cường hệ giằng mặt bằng."
        )
    if seismic["enabled"] and not seismic["overall_ok"]:
        advice.append(f"Kiểm tra Động đất TCVN 9386 chưa đạt lệch tầng/P-Δ ({seismic['note']}) — cần tăng độ cứng khung hoặc thêm hệ giằng.")

    return {
        "force_source": src,
        "p_delta": p_delta_2w,
        "material": mat,
        "deck": deck,
        "beam_checks": beam_checks,
        "column_checks": col_checks,
        "footfall_vibration": footfall_vib,
        "openings": openings,
        "seismic": seismic,
        "max_dc_ratio": round(max_dc, 3),
        "overall_ok": all_ok,
        "overall_status": "ĐẠT" if all_ok else "CẦN ĐIỀU CHỈNH",
        "advice": advice,
    }
