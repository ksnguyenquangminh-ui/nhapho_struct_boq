"""
Thiết kế kết cấu Bán hầm / Tầng hầm BTCT chuẩn TCVN 5574:2018, TCVN 9362:2012 & TCVN 2737:2023:
1. Tường chắn đất BTCT chịu áp lực đất chủ động/nghỉ (K_a, K_0), hoạt tải mặt đất ngoài và áp lực nước ngầm.
   - Giải dầm đứng 1m ngàm đáy – khớp đỉnh (tích phân tương thích biến dạng cho cả bán hầm & hầm chìm).
   - Thiết kế cốt thép 2 lớp 2 phương, kiểm tra lực cắt V_max <= Q_b và bề rộng khe nứt chống thấm a_crc <= 0.20 mm.
2. Bản đáy chống thấm & Ổn định chống đẩy nổi (K_dn >= 1.15):
   - Hỗ trợ 3 giải pháp chống nổi: Tự trọng kết cấu / Cọc neo chống nổi / Van giảm áp.
   - Tính bản đáy chịu áp lực đẩy ngược ròng theo ô lưới cột lớn nhất + kiểm tra nứt a_crc <= 0.20 mm.
3. Tổng hợp khối lượng đào đất, BT lót, bê tông chống thấm, ván khuôn phục vụ đồng bộ BOQ ↔ BBS 11.7m.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Tuple

from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_slab_rebar_area_mm2_per_m
from core.design.advanced_tcvn_checks import check_slab_crack_tcvn5574
from models.project_model import ProjectInfo


BASEMENT_MODE_LABELS = {
    "ban_ham": "Bán hầm (nổi 1 phần)",
    "ham_chim": "Tầng hầm chìm hoàn toàn",
}

ANTI_UPLIFT_LABELS = {
    "tu_trong_ket_cau": "Tự trọng kết cấu (Bản đáy dày + tĩnh tải thân)",
    "coc_neo_chong_noi": "Cọc neo chống đẩy nổi (Chịu nhổ)",
    "van_giam_ap": "Van giảm áp & hố thu bơm chìm (Khống chế áp lực nước)",
}


@dataclass
class BasementDesignResult:
    basement_id: str
    kind: str
    mode: str
    mode_label: str
    plan_W_m: float
    plan_L_m: float
    clear_height_m: float
    buried_depth_m: float
    above_ground_m: float
    wall_thick_mm: int
    bottom_slab_mm: int
    surcharge_q_kPa: float
    soil_phi_deg: float
    soil_gamma_kN_m3: float
    water_table_depth_m: float
    water_head_wall_m: float
    water_head_uplift_m: float
    anti_uplift_method: str
    anti_uplift_label: str
    # Áp lực & Nội lực tường chắn
    Ka: float
    K0: float
    Ke_used: float
    p_wall_std_max_kPa: float
    p_wall_des_max_kPa: float
    wall_M_sup_des_kNm_m: float
    wall_M_mid_des_kNm_m: float
    wall_M_sup_std_kNm_m: float
    wall_M_mid_std_kNm_m: float
    wall_V_max_des_kN_m: float
    wall_Qb_kN_m: float
    wall_shear_ok: bool
    wall_rebar_v_outer: str
    wall_rebar_v_inner: str
    wall_rebar_h: str
    wall_crack_a_crc_mm: float
    wall_crack_ok: bool
    # Ổn định đẩy nổi & Bản đáy chống thấm
    uplift_force_kN: float
    resisting_weight_kN: float
    anchor_pile_count: int
    anchor_resisting_kN: float
    buoyancy_sf: float
    buoyancy_ok: bool
    slab_span_lx_m: float
    slab_span_ly_m: float
    slab_net_up_des_kPa: float
    slab_M_des_kNm_m: float
    slab_M_std_kNm_m: float
    slab_rebar_label: str
    slab_crack_a_crc_mm: float
    slab_crack_ok: bool
    # Ram dốc
    has_ramp: bool
    ramp_length_m: float
    ramp_width_m: float
    ramp_slab_mm: int
    ramp_rebar_label: str
    # Khối lượng đồng bộ BOQ
    excavation_m3: float
    lean_concrete_m3: float
    outer_submerged_vol_m3: float
    wall_concrete_m3: float
    bottom_concrete_m3: float
    ramp_concrete_m3: float
    total_concrete_m3: float
    total_formwork_m2: float
    overall_status: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _solve_propped_cantilever_wall(
    H_span_m: float,
    h_soil_m: float,
    p_rect_kPa: float,
    p_tri_max_kPa: float,
    n_pts: int = 80,
) -> Tuple[float, float, float]:
    """
    Giải dầm đứng nhịp L = H_span_m: gối khớp tại đỉnh (x = 0), ngàm cứng tại đáy (x = L).
    Tải ngang tác dụng trên đoạn chôn đất [a, L] với a = max(0, L - h_soil_m):
      q(x) = p_rect + p_tri_max * (x - a) / (L - a)  cho x in [a, L].
    Trả về (M_ngam_day_abs, M_nhip_max_pos, V_ngam_day_abs) đơn vị kN.m/m & kN/m.
    """
    L = max(1.2, float(H_span_m))
    hs = max(0.0, min(L, float(h_soil_m)))
    if hs <= 1e-4 or (p_rect_kPa <= 1e-6 and p_tri_max_kPa <= 1e-6):
        return 0.0, 0.0, 0.0

    a = L - hs
    # Phản lực khớp đỉnh R_A từ điều kiện chuyển vị ngang tại x=0 bằng 0 (nguyên lý lực ảo trên công-xôn ngàm đáy):
    # delta_10 = int_0^L M_q(x) * x dx / EI ; delta_11 = L^3 / (3 EI) => R_A = (3 / L^3) * int_0^L M_q(x) * x dx
    # Trong đó M_q(x) là mô-men tại tiết diện x của tải trên đoạn [a, x] (dương cùng chiều lực đẩy vào trong).
    dx = L / float(n_pts)
    xs = [i * dx for i in range(n_pts + 1)]

    def _q_load(x: float) -> float:
        if x < a - 1e-9:
            return 0.0
        frac = (x - a) / max(hs, 1e-6)
        return max(0.0, p_rect_kPa + p_tri_max_kPa * max(0.0, min(1.0, frac)))

    # Tích phân chính xác hình thang để lấy M_q(x) và V_q(x) trên công-xôn ngàm tại x=L
    v_q = [0.0] * (n_pts + 1)
    m_q = [0.0] * (n_pts + 1)
    for i in range(1, n_pts + 1):
        q0 = _q_load(xs[i - 1])
        q1 = _q_load(xs[i])
        dv = 0.5 * (q0 + q1) * dx
        v_q[i] = v_q[i - 1] + dv
        # Mô-men tăng thêm trên bước dx: V_q(x_{i-1})*dx + trọng tâm hình thang tải trên đoạn dx
        dm = v_q[i - 1] * dx + (2.0 * q0 + q1) * (dx ** 2) / 6.0
        m_q[i] = m_q[i - 1] + dm

    # Tích phân Simpson/hình thang int_0^L M_q(x) * x dx
    integ = 0.0
    for i in range(1, n_pts + 1):
        f0 = m_q[i - 1] * xs[i - 1]
        f1 = m_q[i] * xs[i]
        integ += 0.5 * (f0 + f1) * dx

    R_A = (3.0 / (L ** 3)) * integ
    # Mô-men thực tế dọc vách: M(x) = R_A * x - M_q(x)
    #   M > 0: căng mặt trong (giữa nhịp); M < 0: căng mặt ngoài tiếp xúc đất (gối ngàm đáy)
    m_mid_pos = 0.0
    for i in range(n_pts + 1):
        mx = R_A * xs[i] - m_q[i]
        if mx > m_mid_pos:
            m_mid_pos = mx

    m_sup_abs = abs(R_A * L - m_q[-1])
    v_sup_abs = abs(v_q[-1] - R_A)
    return round(m_sup_abs, 2), round(m_mid_pos, 2), round(v_sup_abs, 2)


def _eval_watertight_crack(
    moment_des_kNm_m: float,
    moment_std_kNm_m: float,
    thick_mm: int,
    as_prov_mm2_m: float,
    diam_mm: int,
    cover_mm: float,
    concrete_grade: str,
    rebar_grade: str,
    a_crc_limit_mm: float = 0.20,
) -> Tuple[float, bool]:
    """Gọi check_slab_crack_tcvn5574 đúng chữ ký zones=[...] và trích (a_crc_long_mm, crack_ok)."""
    m_des = abs(float(moment_des_kNm_m))
    m_std = abs(float(moment_std_kNm_m))
    gf_use = max(1.05, min(1.35, m_des / m_std)) if (m_des > 1e-6 and m_std > 1e-6) else 1.18
    cr = check_slab_crack_tcvn5574(
        thickness_mm=int(thick_mm),
        concrete_grade=concrete_grade,
        rebar_grade=rebar_grade,
        zones=[
            {
                "name": "Tiết diện hầm chống thấm",
                "moment_kNm_m": max(m_des, m_std * gf_use),
                "As_prov_mm2_m": float(as_prov_mm2_m),
                "diameter_mm": int(diam_mm),
                "a_cov_mm": float(cover_mm + 0.5 * diam_mm),
            }
        ],
        gamma_f_avg=gf_use,
        long_term_ratio=0.85,
        a_crc_allow_long_mm=a_crc_limit_mm,
        a_crc_allow_short_mm=a_crc_limit_mm + 0.05,
    )
    a_long = None
    for k in ("a_crc_long_mm", "a_crc_long_max_mm", "max_a_crc_long_mm"):
        if k in cr:
            a_long = float(cr[k])
            break
    if a_long is None:
        zs = cr.get("zones") or []
        if zs and isinstance(zs[0], dict):
            a_long = max(float(z.get("a_crc_long_mm", 0.0)) for z in zs)
        else:
            raise KeyError(f"Không tìm thấy khóa a_crc trong kết quả check_slab_crack_tcvn5574: {sorted(cr.keys())}")
    cr_ok = bool(cr.get("crack_ok", cr.get("ok", a_long <= a_crc_limit_mm + 1e-4)))
    return a_long, cr_ok


def _select_watertight_mesh(
    moment_des_kNm_m: float,
    moment_std_kNm_m: float,
    thick_mm: int,
    cover_mm: float,
    concrete_grade: str,
    rebar_grade: str,
    Rb_MPa: float,
    Rs_MPa: float,
    alpha_R: float,
    min_diam: int = 12,
    mu_min_per_face: float = 0.0015,
    a_crc_limit_mm: float = 0.20,
) -> Tuple[int, int, float, str, bool, float, bool]:
    """
    Chọn lưới thép 1 mặt cho kết cấu vách/đáy hầm chống thấm (đặt 2 mặt => tổng mu >= 0.30%),
    tự động ưu tiên phương án vừa đạt ULS vừa đạt khe nứt chống thấm a_crc <= 0.20 mm.
    """
    b_mm = 1000.0
    h0 = max(100.0, float(thick_mm) - cover_mm - 6.0)
    as_min = mu_min_per_face * b_mm * h0
    am = (abs(float(moment_des_kNm_m)) * 1e6) / max(Rb_MPa * b_mm * (h0 ** 2), 1.0)
    if am > alpha_R:
        as_p = get_slab_rebar_area_mm2_per_m(18, 100)
        a_long, _ = _eval_watertight_crack(
            moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_p, 18, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
        )
        return 18, 100, as_p, "Ø18a100 (2 lớp - Tăng dày)", False, a_long, False

    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * am))
    as_req = max((xi * Rb_MPa * b_mm * h0) / max(Rs_MPa, 1.0), as_min)

    diams = [d for d in (10, 12, 14, 16, 18) if d >= min_diam]
    spacings = (200, 180, 150, 120, 100)

    uls_cands = []
    for d in diams:
        for s in spacings:
            as_p = get_slab_rebar_area_mm2_per_m(d, s)
            if as_p >= as_req:
                w = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                uls_cands.append((w, d, s, as_p))
    uls_cands.sort(key=lambda x: (x[0], x[1]))

    best_fallback = None
    for _, d, s, as_p in uls_cands:
        a_long, cr_ok = _eval_watertight_crack(
            moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_p, d, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
        )
        if best_fallback is None:
            best_fallback = (d, s, as_p, f"Ø{d}a{s} (2 lớp)", True, a_long, cr_ok)
        if cr_ok:
            return d, s, as_p, f"Ø{d}a{s} (2 lớp)", True, a_long, True

    if best_fallback is not None:
        return best_fallback

    as_max = get_slab_rebar_area_mm2_per_m(18, 100)
    a_long_m, cr_ok_m = _eval_watertight_crack(
        moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_max, 18, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
    )
    return 18, 100, as_max, "Ø18a100 (2 lớp - Vượt)", False, a_long_m, cr_ok_m


def design_basement_system(
    info: ProjectInfo,
    groundwater_depth_m: float | None = None,
) -> BasementDesignResult:
    """Thiết kế đồng bộ Tường chắn đất BTCT + Bản đáy chống thấm & Đẩy nổi cho Bán hầm / Tầng hầm."""
    bm = info.basement
    conc = get_concrete(info.materials.concrete_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    # Ưu tiên dùng thép thanh vằn chịu lực (CB300-V/CB400-V) cho vách & bản đáy hầm
    rebar_use = r_main if r_main.Rs >= r_slab.Rs else r_slab
    alpha_r = calc_alpha_R(rebar_use.name)

    mode = str(getattr(bm, "mode", "ban_ham") or "ban_ham")
    if mode not in BASEMENT_MODE_LABELS:
        mode = "ban_ham"
    anti_method = str(getattr(bm, "anti_uplift_method", "tu_trong_ket_cau") or "tu_trong_ket_cau")
    if anti_method not in ANTI_UPLIFT_LABELS:
        anti_method = "tu_trong_ket_cau"

    W = max(3.0, float(info.grid.total_width_m or 4.5))
    L = max(4.0, float(info.grid.total_length_m or 16.0))
    clear_h = max(1.8, min(4.2, float(getattr(bm, "clear_height_m", 2.4) or 2.4)))
    raw_buried = max(0.8, float(getattr(bm, "buried_depth_m", 1.6) or 1.6))
    if mode == "ham_chim":
        buried_d = max(raw_buried, clear_h)
        above_g = 0.0
    else:
        buried_d = min(raw_buried, clear_h)
        above_g = round(max(0.0, clear_h - buried_d), 2)

    tw_mm = max(200, int(getattr(bm, "wall_thick_mm", 250) or 250))
    tb_mm = max(250, int(getattr(bm, "bottom_slab_mm", 300) or 300))
    tw_m = tw_mm / 1000.0
    tb_m = tb_mm / 1000.0

    q_sur = max(0.0, float(getattr(bm, "surcharge_q_kPa", 10.0) or 10.0))
    phi_deg = max(10.0, min(42.0, float(getattr(bm, "soil_phi_deg", 24.0) or 24.0)))
    gamma_soil = max(15.0, float(getattr(info.soil, "soil_gamma_avg_kN_m3", 18.5) or 18.5))
    gamma_w = 9.81

    if groundwater_depth_m is not None:
        zw = max(0.0, float(groundwater_depth_m))
    else:
        bm_zw = float(getattr(bm, "water_table_depth_m", -1.0))
        zw = max(0.0, float(getattr(info.soil, "groundwater_depth_m", 3.0) or 3.0)) if bm_zw < 0.0 else max(0.0, bm_zw)

    # 1. ÁP LỰC ĐẤT + HOẠT TẢI MẶT ĐẤT + NƯỚC NGẦM LÊN TƯỜNG CHẮN HẦM
    phi_rad = math.radians(phi_deg)
    Ka = math.tan(math.radians(45.0 - 0.5 * phi_deg)) ** 2
    K0 = max(Ka, 1.0 - math.sin(phi_rad))
    # Sàn Tầng 1 giằng đỉnh vách hầm làm hạn chế chuyển vị ngang => lấy Ke = max(Ka, 0.85*K0)
    Ke = max(Ka, 0.85 * K0)

    h_soil = buried_d
    h_dry = min(h_soil, zw)
    h_w_wall = max(0.0, h_soil - zw)
    h_w_uplift = max(0.0, (h_soil + tb_m) - zw)
    gamma_sub = max(8.0, gamma_soil - gamma_w)

    p_q_std = Ke * q_sur
    p_e_std = Ke * (gamma_soil * h_dry + gamma_sub * h_w_wall)
    p_w_std = gamma_w * h_w_wall
    p_std_max = p_q_std + p_e_std + p_w_std

    p_q_des = 1.30 * p_q_std
    p_e_des = 1.15 * p_e_std
    p_w_des = 1.10 * p_w_std
    p_des_max = p_q_des + p_e_des + p_w_des

    H_wall_span = clear_h + 0.5 * tb_m
    M_sup_des, M_mid_des, V_max_des = _solve_propped_cantilever_wall(
        H_wall_span, h_soil, p_rect_kPa=p_q_des, p_tri_max_kPa=(p_e_des + p_w_des)
    )
    M_sup_std, M_mid_std, _ = _solve_propped_cantilever_wall(
        H_wall_span, h_soil, p_rect_kPa=p_q_std, p_tri_max_kPa=(p_e_std + p_w_std)
    )

    # Kiểm tra cắt vách không cốt đai (TCVN 5574:2018 §8.1.3.1: Q_b = 0.5 * R_bt * b * h0)
    h0_wall = max(120.0, float(tw_mm) - 46.0)
    wall_Qb_kN_m = round(0.5 * conc.Rbt * 1000.0 * h0_wall / 1000.0, 2)
    wall_shear_ok = V_max_des <= wall_Qb_kN_m + 1e-4

    # Chọn thép đứng mặt ngoài (gối ngàm đáy, tiếp xúc đất/nước, c=40mm) & mặt trong (nhịp, c=30mm)
    dw_out, sw_out, as_out, lbl_w_out, uls_w_out, a_crc_out, cr_w_out = _select_watertight_mesh(
        M_sup_des, M_sup_std, tw_mm, 40.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )
    dw_in, sw_in, _, lbl_w_in, uls_w_in, a_crc_in, cr_w_in = _select_watertight_mesh(
        M_mid_des, M_mid_std, tw_mm, 30.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )
    wall_crack_a = round(max(a_crc_out, a_crc_in), 3)
    wall_crack_ok = bool(cr_w_out and cr_w_in and wall_crack_a <= 0.20 + 1e-4)

    # Thép ngang phân bố chống co ngót & chống thấm (>= 25% thép đứng, tối thiểu Ø10a180 mỗi lớp)
    as_h_req = max(0.25 * as_out, 0.0012 * 1000.0 * h0_wall)
    dh_pick, sh_pick = 10, 180
    found_h = False
    for d_h in (10, 12, 14):
        for s_h in (200, 180, 150, 120):
            if get_slab_rebar_area_mm2_per_m(d_h, s_h) >= as_h_req:
                dh_pick, sh_pick = d_h, s_h
                found_h = True
                break
        if found_h:
            break
    lbl_w_h = f"Ø{dh_pick}a{sh_pick} (2 lớp)"

    # 2. KHỐI LƯỢNG BÊ TÔNG / ĐÀO ĐẤT & KIỂM TRA CHỐNG ĐẨY NỔI
    W_out = W + 2.0 * tw_m
    L_out = L + 2.0 * tw_m
    A_out = W_out * L_out
    perim_cl = 2.0 * (W + L)

    v_wall_conc = round(perim_cl * tw_m * clear_h, 2)
    v_bot_conc = round(A_out * tb_m, 2)

    has_ramp = bool(getattr(bm, "has_ramp", True))
    ramp_L = max(2.5, float(getattr(bm, "ramp_length_m", 5.5) or 5.5)) if has_ramp else 0.0
    ramp_W = max(2.0, float(getattr(bm, "ramp_width_m", 2.8) or 2.8)) if has_ramp else 0.0
    ramp_t_mm = max(150, int(getattr(bm, "ramp_slab_mm", 180) or 180))
    v_ramp_conc = round(ramp_L * ramp_W * (ramp_t_mm / 1000.0), 2) if has_ramp else 0.0
    tot_conc = round(v_wall_conc + v_bot_conc + v_ramp_conc, 2)

    # Đào đất hố hầm (mở rộng mép thi công 0.5m, mái dốc k=0.25) & BT lót 100mm
    h_exc = h_soil + tb_m + 0.10
    margin_m, k_slope = 0.50, 0.25
    a_b, b_b = W_out + 2.0 * margin_m, L_out + 2.0 * margin_m
    a_t, b_t = a_b + 2.0 * k_slope * h_exc, b_b + 2.0 * k_slope * h_exc
    a_m, b_m = 0.5 * (a_b + a_t), 0.5 * (b_b + b_t)
    v_exc = round((h_exc / 6.0) * (a_b * b_b + a_t * b_t + 4.0 * a_m * b_m), 2)
    v_lean = round((W_out + 0.20) * (L_out + 0.20) * 0.10, 2)
    v_outer_sub = round(A_out * (h_soil + tb_m), 2)

    # Ván khuôn: 2 mặt vách hầm + thành ngoài bản đáy + đáy & 2 thành ram dốc
    fw_wall = 2.0 * perim_cl * clear_h
    fw_bot_edge = 2.0 * (W_out + L_out) * tb_m
    fw_ramp = (ramp_L * ramp_W + 2.0 * ramp_L * (ramp_t_mm / 1000.0)) if has_ramp else 0.0
    tot_fw = round(fw_wall + fw_bot_edge + fw_ramp, 2)

    # Lực đẩy nổi & Lực giữ chống nổi
    uplift_raw = gamma_w * h_w_uplift * A_out
    uplift_eff = uplift_raw * 0.35 if anti_method == "van_giam_ap" else uplift_raw

    g_basement = 25.0 * (v_wall_conc + v_bot_conc) + 22.0 * v_lean
    n_stories = max(1, len(info.stories or []))
    # Tĩnh tải phần thân tối thiểu giai đoạn thô (~5.5 kN/m2/tầng, hệ số chiết giảm an toàn 0.85)
    g_super_min = 0.85 * 5.5 * n_stories * (W * L)

    n_anchor_cfg = int(getattr(bm, "anchor_pile_count", 0) or 0)
    t_pile_kN = max(30.0, float(getattr(bm, "anchor_pile_tension_kN", 120.0) or 120.0))
    if anti_method == "coc_neo_chong_noi":
        n_anchors = n_anchor_cfg if n_anchor_cfg > 0 else max(4, len(info.grid.x_labels) * len(info.grid.y_labels))
        g_anchor = 0.85 * n_anchors * t_pile_kN
    else:
        n_anchors = 0
        g_anchor = 0.0

    g_resist = 0.90 * (g_basement + g_super_min) + g_anchor
    if uplift_eff <= 0.1:
        buoy_sf = 99.0
        buoy_ok = True
    else:
        buoy_sf = round(g_resist / uplift_eff, 2)
        buoy_ok = buoy_sf >= 1.15 - 1e-4

    # 3. THIẾT KẾ BẢN ĐÁY CHỐNG THẤM CHỊU ÁP LỰC ĐẨY NGƯỢC RÒNG
    lx_max = max(2.5, max(info.grid.x_spans_m or [4.5]))
    ly_max = max(2.5, max(info.grid.y_spans_m or [4.5]))
    l1 = min(lx_max, ly_max)
    l2 = max(lx_max, ly_max)
    r_asp = min(2.0, max(1.0, l2 / max(l1, 0.5)))
    # Hệ số mô-men bản kê 4 cạnh ngàm 4 biên (Sơ đồ 9 — nội suy theo r = l2/l1 in [1.0, 2.0])
    beta_sup = 0.0417 + (r_asp - 1.0) * (0.0833 - 0.0417)

    p_w_up_k = (gamma_w * h_w_uplift) * (0.35 if anti_method == "van_giam_ap" else 1.0)
    p_up_net_std = max(10.0, p_w_up_k - 25.0 * tb_m)
    p_up_net_des = max(12.0, 1.15 * max(0.0, p_w_up_k - 0.90 * 25.0 * tb_m), 1.20 * 10.0)

    slab_M_des = round(beta_sup * p_up_net_des * (l1 ** 2), 2)
    slab_M_std = round(beta_sup * p_up_net_std * (l1 ** 2), 2)

    _, _, _, lbl_slab, uls_slab_ok, slab_a_crc, slab_cr_ok = _select_watertight_mesh(
        slab_M_des, slab_M_std, tb_mm, 40.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )

    ramp_rebar = "Ø12a150 (2 lớp)" if has_ramp else "Không có"

    all_ok = bool(uls_w_out and uls_w_in and wall_shear_ok and wall_crack_ok and buoy_ok and uls_slab_ok and slab_cr_ok)
    issues = []
    if not buoy_ok:
        issues.append(f"Đẩy nổi K_đn={buoy_sf} < 1.15 (cần cọc neo chống nổi / tăng dày bản đáy)")
    if not wall_shear_ok:
        issues.append(f"Cắt vách V={V_max_des} > Qb={wall_Qb_kN_m} kN/m (tăng dày vách)")
    if not wall_crack_ok:
        issues.append(f"Nứt vách a_crc={wall_crack_a:.3f} > 0.20 mm")
    if not slab_cr_ok:
        issues.append(f"Nứt đáy a_crc={slab_a_crc:.3f} > 0.20 mm")
    if not (uls_w_out and uls_w_in and uls_slab_ok):
        issues.append("Vượt khả năng chịu uốn ULS (tăng dày vách/đáy)")
    if anti_method == "van_giam_ap":
        issues.append("Bắt buộc lắp van giảm áp + hố thu bơm chìm có bảo trì định kỳ")

    note_txt = (
        "Đạt ổn định chống đẩy nổi (K_đn >= 1.15), ULS uốn/cắt và khe nứt chống thấm a_crc <= 0.20 mm; dùng bê tông chống thấm W8 + băng cản nước mạch ngừng PVC."
        if not issues
        else "; ".join(issues)
    )

    return BasementDesignResult(
        basement_id="HAM-BTCT-1",
        kind="basement",
        mode=mode,
        mode_label=BASEMENT_MODE_LABELS[mode],
        plan_W_m=round(W, 2),
        plan_L_m=round(L, 2),
        clear_height_m=round(clear_h, 2),
        buried_depth_m=round(buried_d, 2),
        above_ground_m=round(above_g, 2),
        wall_thick_mm=tw_mm,
        bottom_slab_mm=tb_mm,
        surcharge_q_kPa=round(q_sur, 1),
        soil_phi_deg=round(phi_deg, 1),
        soil_gamma_kN_m3=round(gamma_soil, 1),
        water_table_depth_m=round(zw, 2),
        water_head_wall_m=round(h_w_wall, 2),
        water_head_uplift_m=round(h_w_uplift, 2),
        anti_uplift_method=anti_method,
        anti_uplift_label=ANTI_UPLIFT_LABELS[anti_method],
        Ka=round(Ka, 3),
        K0=round(K0, 3),
        Ke_used=round(Ke, 3),
        p_wall_std_max_kPa=round(p_std_max, 2),
        p_wall_des_max_kPa=round(p_des_max, 2),
        wall_M_sup_des_kNm_m=M_sup_des,
        wall_M_mid_des_kNm_m=M_mid_des,
        wall_M_sup_std_kNm_m=M_sup_std,
        wall_M_mid_std_kNm_m=M_mid_std,
        wall_V_max_des_kN_m=V_max_des,
        wall_Qb_kN_m=wall_Qb_kN_m,
        wall_shear_ok=wall_shear_ok,
        wall_rebar_v_outer=lbl_w_out,
        wall_rebar_v_inner=lbl_w_in,
        wall_rebar_h=lbl_w_h,
        wall_crack_a_crc_mm=wall_crack_a,
        wall_crack_ok=wall_crack_ok,
        uplift_force_kN=round(uplift_eff, 1),
        resisting_weight_kN=round(g_resist, 1),
        anchor_pile_count=n_anchors,
        anchor_resisting_kN=round(g_anchor, 1),
        buoyancy_sf=buoy_sf,
        buoyancy_ok=buoy_ok,
        slab_span_lx_m=round(l1, 2),
        slab_span_ly_m=round(l2, 2),
        slab_net_up_des_kPa=round(p_up_net_des, 2),
        slab_M_des_kNm_m=slab_M_des,
        slab_M_std_kNm_m=slab_M_std,
        slab_rebar_label=lbl_slab,
        slab_crack_a_crc_mm=round(slab_a_crc, 3),
        slab_crack_ok=bool(slab_cr_ok and slab_a_crc <= 0.20 + 1e-4),
        has_ramp=has_ramp,
        ramp_length_m=round(ramp_L, 2),
        ramp_width_m=round(ramp_W, 2),
        ramp_slab_mm=ramp_t_mm,
        ramp_rebar_label=ramp_rebar,
        excavation_m3=v_exc,
        lean_concrete_m3=v_lean,
        outer_submerged_vol_m3=v_outer_sub,
        wall_concrete_m3=v_wall_conc,
        bottom_concrete_m3=v_bot_conc,
        ramp_concrete_m3=v_ramp_conc,
        total_concrete_m3=tot_conc,
        total_formwork_m2=tot_fw,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note=note_txt,
    )
