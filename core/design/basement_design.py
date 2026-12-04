"""
Thiết kế kết cấu Bán hầm / Tầng hầm BTCT chuẩn TCVN 5574:2018, TCVN 9362:2012 & TCVN 2737:2023:
1. Tường chắn đất BTCT chịu áp lực đất chủ động/nghỉ (K_a, K_0), hoạt tải mặt đất ngoài và áp lực nước ngầm:
   - Tích phân chính xác biểu đồ áp lực phân tầng 2 vùng (đất khô trên MNN & đất đẩy nổi + nước thủy tĩnh dưới MNN).
   - Giải dầm đứng 1m ngàm đáy – khớp đỉnh, trích xuất phản lực ngang gối đỉnh truyền vào sàn Tầng 1.
   - Xét lực nén dọc từ tường bao & sàn trệt truyền xuống vách hầm, kiểm tra cắt V_max <= Q_b, ứng suất nén
     sigma_c <= R_b và bề rộng khe nứt chống thấm a_crc <= 0.20 mm theo h0 chính xác từng đường kính thép.
2. Bản đáy chống thấm & Ổn định chống đẩy nổi (K_dn >= 1.15):
   - Đồng bộ trực tiếp tĩnh tải tiêu chuẩn & tải chân cột từ phần thân (FEM Bước 3 / Truyền tải Bước 2).
   - Kiểm tra đẩy nổi cả giai đoạn hoàn thiện và giai đoạn thi công phần hầm.
   - Kiểm tra bản đáy chịu tổ hợp bất lợi nhất giữa đẩy ngược thủy tĩnh, hoạt tải xe gara (4.0 kPa) và
     phản lực nền truyền từ công trình (kèm kiểm tra chọc thủng dưới chân cột theo TCVN 5574:2018 §8.1.4).
3. Bản Ram dốc xuống hầm tính thép theo mô-men uốn thực tế (tự trọng + hoạt tải xe con gara).
4. Tổng hợp khối lượng đào đất, BT lót, bê tông chống thấm, ván khuôn phục vụ đồng bộ BOQ ↔ BBS 11.7m.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Tuple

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
    # Trường kiểm toán bổ sung (có mặc định để tương thích ngược 100%)
    superstructure_dead_std_kN: float = 0.0
    superstructure_load_source: str = ""
    total_building_N_des_kN: float = 0.0
    max_col_N_des_kN: float = 0.0
    wall_axial_N_des_kN_m: float = 0.0
    wall_sigma_c_MPa: float = 0.0
    wall_R_top_des_kN_m: float = 0.0
    wall_p_surcharge_des_kPa: float = 0.0
    wall_p_earth_des_kPa: float = 0.0
    wall_p_water_des_kPa: float = 0.0
    wall_As_outer_req_mm2_m: float = 0.0
    wall_As_outer_prov_mm2_m: float = 0.0
    wall_As_inner_req_mm2_m: float = 0.0
    wall_As_inner_prov_mm2_m: float = 0.0
    slab_M_span_des_kNm_m: float = 0.0
    slab_As_req_mm2_m: float = 0.0
    slab_As_prov_mm2_m: float = 0.0
    slab_soil_pressure_des_kPa: float = 0.0
    slab_garage_live_kPa: float = 4.0
    slab_punch_F_kN: float = 0.0
    slab_punch_Fb_kN: float = 0.0
    slab_punch_ok: bool = True
    buoyancy_sf_construction: float = 99.0
    ramp_M_des_kNm_m: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _solve_propped_cantilever_wall_piecewise(
    H_span_m: float,
    h_soil_m: float,
    h_dry_m: float,
    p_rect_kPa: float,
    slope_dry_kPa_m: float,
    slope_wet_kPa_m: float,
    n_pts: int = 120,
) -> Tuple[float, float, float, float]:
    """
    Giải chính xác dầm đứng nhịp L = H_span_m: gối khớp tại đỉnh (x = 0, sàn Tầng 1), ngàm cứng tại đáy (x = L).
    Tải ngang tác dụng trên đoạn chôn đất [a, L] với a = max(0, L - h_soil_m), phân tầng 2 vùng đất khô / ngập nước:
      - z = x - a là độ sâu kể từ mặt đất tự nhiên:
      - 0 <= z <= h_dry: q(z) = p_rect + slope_dry * z
      - h_dry < z <= h_soil: q(z) = p_rect + slope_dry * h_dry + slope_wet * (z - h_dry)
    Trả về (M_ngam_day_abs, M_nhip_max_pos, V_ngam_day_abs, R_top_abs) đơn vị kN.m/m & kN/m.
    """
    L = max(1.2, float(H_span_m))
    hs = max(0.0, min(L, float(h_soil_m)))
    hd = max(0.0, min(hs, float(h_dry_m)))
    if hs <= 1e-4 or (p_rect_kPa <= 1e-6 and slope_dry_kPa_m <= 1e-6 and slope_wet_kPa_m <= 1e-6):
        return 0.0, 0.0, 0.0, 0.0

    a = L - hs
    dx = L / float(n_pts)
    xs = [i * dx for i in range(n_pts + 1)]

    def _q_load(x: float) -> float:
        if x < a - 1e-9:
            return 0.0
        z = max(0.0, min(hs, x - a))
        if z <= hd:
            return max(0.0, p_rect_kPa + slope_dry_kPa_m * z)
        return max(0.0, p_rect_kPa + slope_dry_kPa_m * hd + slope_wet_kPa_m * (z - hd))

    v_q = [0.0] * (n_pts + 1)
    m_q = [0.0] * (n_pts + 1)
    for i in range(1, n_pts + 1):
        q0 = _q_load(xs[i - 1])
        q1 = _q_load(xs[i])
        dv = 0.5 * (q0 + q1) * dx
        v_q[i] = v_q[i - 1] + dv
        dm = v_q[i - 1] * dx + (2.0 * q0 + q1) * (dx ** 2) / 6.0
        m_q[i] = m_q[i - 1] + dm

    # Nguyên lý lực ảo: delta_10 = int_0^L M_q(x)*x dx / EI, delta_11 = L^3/(3*EI) => R_A = (3/L^3)*int M_q(x)*x dx
    integ = 0.0
    for i in range(1, n_pts + 1):
        integ += 0.5 * (m_q[i - 1] * xs[i - 1] + m_q[i] * xs[i]) * dx

    R_A = (3.0 / (L ** 3)) * integ
    m_mid_pos = 0.0
    for i in range(n_pts + 1):
        mx = R_A * xs[i] - m_q[i]
        if mx > m_mid_pos:
            m_mid_pos = mx

    m_sup_abs = abs(R_A * L - m_q[-1])
    v_sup_abs = abs(v_q[-1] - R_A)
    return round(m_sup_abs, 2), round(m_mid_pos, 2), round(v_sup_abs, 2), round(abs(R_A), 2)


def _solve_propped_cantilever_wall(
    H_span_m: float,
    h_soil_m: float,
    p_rect_kPa: float,
    p_tri_max_kPa: float,
    n_pts: int = 80,
) -> Tuple[float, float, float]:
    """Hàm tương thích ngược cho trường hợp biểu đồ tam giác đơn (1 độ dốc tuyến tính)."""
    hs = max(1e-6, float(h_soil_m))
    slope = float(p_tri_max_kPa) / hs
    ms, mm, vs, _ = _solve_propped_cantilever_wall_piecewise(
        H_span_m, h_soil_m, h_soil_m, p_rect_kPa, slope, slope, n_pts=n_pts
    )
    return ms, mm, vs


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
) -> Tuple[int, int, float, float, str, bool, float, bool]:
    """
    Chọn lưới thép 1 mặt cho kết cấu vách/đáy hầm chống thấm (đặt 2 mặt => tổng mu >= 0.30%),
    tính h0 chính xác theo từng đường kính thanh d (h0 = t - c - d/2), ưu tiên phương án đạt cả ULS & a_crc <= 0.20mm.
    Trả về (d, s, As_req, As_prov, label, uls_ok, a_crc_long, crack_ok).
    """
    b_mm = 1000.0
    diams = [d for d in (10, 12, 14, 16, 18) if d >= min_diam]
    spacings = (200, 180, 150, 120, 100)

    h0_ref = max(100.0, float(thick_mm) - cover_mm - 0.5 * diams[0])
    am_ref = (abs(float(moment_des_kNm_m)) * 1e6) / max(Rb_MPa * b_mm * (h0_ref ** 2), 1.0)
    if am_ref > alpha_R:
        as_p = get_slab_rebar_area_mm2_per_m(18, 100)
        as_r = max((0.5 * Rb_MPa * b_mm * h0_ref) / max(Rs_MPa, 1.0), mu_min_per_face * b_mm * h0_ref)
        a_long, _ = _eval_watertight_crack(
            moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_p, 18, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
        )
        return 18, 100, round(as_r, 1), round(as_p, 1), "Ø18a100 (2 lớp - Tăng dày)", False, a_long, False

    uls_cands = []
    as_req_report = 0.0
    for d in diams:
        h0_d = max(100.0, float(thick_mm) - cover_mm - 0.5 * d)
        am_d = (abs(float(moment_des_kNm_m)) * 1e6) / max(Rb_MPa * b_mm * (h0_d ** 2), 1.0)
        if am_d > alpha_R:
            continue
        xi_d = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * am_d))
        as_req_d = max((xi_d * Rb_MPa * b_mm * h0_d) / max(Rs_MPa, 1.0), mu_min_per_face * b_mm * h0_d)
        if as_req_report <= 0.0:
            as_req_report = as_req_d
        for s in spacings:
            as_p = get_slab_rebar_area_mm2_per_m(d, s)
            if as_p >= as_req_d:
                w = REBAR_CATALOG[d].weight_kg_per_m * (1000.0 / s)
                uls_cands.append((w, d, s, as_req_d, as_p))
    uls_cands.sort(key=lambda x: (x[0], x[1]))

    best_fallback = None
    for _, d, s, as_r, as_p in uls_cands:
        a_long, cr_ok = _eval_watertight_crack(
            moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_p, d, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
        )
        if best_fallback is None:
            best_fallback = (d, s, round(as_r, 1), round(as_p, 1), f"Ø{d}a{s} (2 lớp)", True, a_long, cr_ok)
        if cr_ok:
            return d, s, round(as_r, 1), round(as_p, 1), f"Ø{d}a{s} (2 lớp)", True, a_long, True

    if best_fallback is not None:
        return best_fallback

    as_max = get_slab_rebar_area_mm2_per_m(18, 100)
    a_long_m, cr_ok_m = _eval_watertight_crack(
        moment_des_kNm_m, moment_std_kNm_m, thick_mm, as_max, 18, cover_mm, concrete_grade, rebar_grade, a_crc_limit_mm
    )
    return 18, 100, round(as_req_report, 1), round(as_max, 1), "Ø18a100 (2 lớp - Vượt)", False, a_long_m, cr_ok_m


def _extract_superstructure_loads_for_basement(
    info: ProjectInfo,
    W: float,
    L: float,
    full_res: Any = None,
    lt_report: Any = None,
) -> Tuple[float, float, float, str]:
    """
    Trích xuất tải trọng thực từ phần thân công trình truyền xuống tầng hầm:
    Trả về (G_dead_std_kN, N_total_des_kN, N_col_max_des_kN, source_label).
    Lưu ý: chỉ lấy thành phần TĨNH TẢI TIÊU CHUẨN (không kể hoạt tải) cho bài toán chống đẩy nổi.
    """
    n_stories = max(1, len(info.stories or []))
    area_fp = max(1.0, W * L)
    # Mặc định ước tính thiên an toàn cho giai đoạn độc lập (chưa có FEM/LT): 5.5 kN/m²/tầng tĩnh tải thô
    est_dead_std = 5.5 * n_stories * area_fp
    est_tot_des = 11.5 * n_stories * area_fp
    n_cols = max(4, len(info.grid.x_labels) * len(info.grid.y_labels))
    est_col_max = est_tot_des / max(2.0, n_cols * 0.65)

    # Ưu tiên 1: Nội lực chân cột thực từ FEM Bước 3 (2D hoặc 3D)
    if full_res is not None and getattr(full_res, "all_support_envelopes", None):
        sups = list(full_res.all_support_envelopes)
        tot_sls = sum(max(0.0, float(getattr(r, "N_std_kN", 0.0) or 0.0)) for r in sups)
        tot_uls = sum(max(0.0, float(getattr(r, "N_max_kN", 0.0) or 0.0)) for r in sups)
        max_col = max((max(0.0, float(getattr(r, "N_max_kN", 0.0) or 0.0)) for r in sups), default=est_col_max)
        # Trong tổ hợp SLS-1 = TT_tc + HT_tc, phần tĩnh tải tiêu chuẩn chiếm tối thiểu ~75%
        # (chiết giảm an toàn 0.78 cho tĩnh tải thường xuyên, giới hạn không nhỏ hơn est_dead_std*0.85)
        if tot_sls > 10.0:
            g_dead_std = max(0.85 * est_dead_std, 0.78 * tot_sls)
            mode_tag = str(getattr(full_res, "analysis_mode", "2D") or "2D").upper()
            return round(g_dead_std, 1), round(max(tot_uls, tot_sls * 1.15), 1), round(max_col, 1), f"Nội lực FEM Bước 3 ({mode_tag})"

    # Ưu tiên 2: Báo cáo Truyền tải 4 cấp Bước 2
    if lt_report is not None:
        tot_std = float(getattr(lt_report, "total_at_t1_cols_std_kN", 0.0) or 0.0)
        tot_des = float(getattr(lt_report, "total_at_t1_cols_des_kN", 0.0) or 0.0)
        if tot_std > 10.0:
            g_dead_std = max(0.85 * est_dead_std, 0.78 * tot_std)
            return round(g_dead_std, 1), round(max(tot_des, tot_std * 1.18), 1), round(est_col_max, 1), "Truyền tải 4 cấp Bước 2"

    return round(est_dead_std, 1), round(est_tot_des, 1), round(est_col_max, 1), "Ước tính sơ bộ theo quy mô tầng"


def design_basement_system(
    info: ProjectInfo,
    groundwater_depth_m: float | None = None,
    full_res: Any = None,
    lt_report: Any = None,
) -> BasementDesignResult:
    """Thiết kế đồng bộ Tường chắn đất BTCT + Bản đáy chống thấm & Đẩy nổi cho Bán hầm / Tầng hầm."""
    bm = info.basement
    conc = get_concrete(info.materials.concrete_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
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

    # 0. NỘI LỰC TỪ PHẦN THÂN CÔNG TRÌNH TRUYỀN XUỐNG HẦM
    g_super_dead_std, tot_bldg_N_des, max_col_N_des, load_src_lbl = _extract_superstructure_loads_for_basement(
        info, W, L, full_res=full_res, lt_report=lt_report
    )

    # 1. ÁP LỰC ĐẤT + HOẠT TẢI MẶT ĐẤT + NƯỚC NGẦM LÊN TƯỜNG CHẮN HẦM (PHÂN TẦNG CHÍNH XÁC 2 VÙNG)
    phi_rad = math.radians(phi_deg)
    Ka = math.tan(math.radians(45.0 - 0.5 * phi_deg)) ** 2
    K0 = max(Ka, 1.0 - math.sin(phi_rad))
    # Sàn Tầng 1 giằng đỉnh vách hầm hạn chế chuyển vị đỉnh => Ke = max(Ka, 0.85*K0)
    Ke = max(Ka, 0.85 * K0)

    h_soil = buried_d
    h_dry = min(h_soil, zw)
    h_w_wall = max(0.0, h_soil - zw)
    h_w_uplift = max(0.0, (h_soil + tb_m) - zw)
    gamma_sub = max(8.0, gamma_soil - gamma_w)

    # Hệ số vượt tải theo TCVN 2737:2023 (hoạt tải mặt đất 1.30, đất 1.15, nước ngầm 1.10)
    p_q_std = Ke * q_sur
    p_e_std = Ke * (gamma_soil * h_dry + gamma_sub * h_w_wall)
    p_w_std = gamma_w * h_w_wall
    p_std_max = p_q_std + p_e_std + p_w_std

    p_q_des = 1.30 * p_q_std
    p_e_des = 1.15 * p_e_std
    p_w_des = 1.10 * p_w_std
    p_des_max = p_q_des + p_e_des + p_w_des

    slope_dry_std = Ke * gamma_soil
    slope_wet_std = Ke * gamma_sub + gamma_w
    slope_dry_des = 1.15 * Ke * gamma_soil
    slope_wet_des = 1.15 * Ke * gamma_sub + 1.10 * gamma_w

    H_wall_span = clear_h + 0.5 * tb_m
    M_sup_des, M_mid_des, V_max_des, R_top_des = _solve_propped_cantilever_wall_piecewise(
        H_wall_span, h_soil, h_dry, p_rect_kPa=p_q_des, slope_dry_kPa_m=slope_dry_des, slope_wet_kPa_m=slope_wet_des
    )
    M_sup_std, M_mid_std, _, _ = _solve_propped_cantilever_wall_piecewise(
        H_wall_span, h_soil, h_dry, p_rect_kPa=p_q_std, slope_dry_kPa_m=slope_dry_std, slope_wet_kPa_m=slope_wet_std
    )

    # Lực nén dọc trên 1m vách hầm (tự trọng vách + tường bao tầng 1 + tải biên sàn trệt)
    perim_cl = 2.0 * (W + L)
    # Ước tính hợp lý phần tải tường bao + dải sàn biên 1.2m truyền trực tiếp vào đầu vách hầm
    wall_sw_des = 1.10 * 25.0 * tw_m * clear_h
    wall_above_des = 1.15 * 14.0  # tường bao tầng trệt + giằng biên
    slab_edge_des = 0.25 * (tot_bldg_N_des / max(perim_cl, 8.0))
    wall_axial_N_des = round(wall_sw_des + wall_above_des + min(slab_edge_des, 180.0), 1)
    wall_sigma_c = round((wall_axial_N_des * 1000.0) / max(1000.0 * tw_mm, 1.0), 2)
    wall_comp_ok = wall_sigma_c <= conc.Rb * 0.85

    # Kiểm tra cắt vách không cốt đai (TCVN 5574:2018 §8.1.3.1: Q_b,min = 0.5 * R_bt * b * h0)
    h0_wall_shear = max(120.0, float(tw_mm) - 46.0)
    wall_Qb_kN_m = round(0.5 * conc.Rbt * 1000.0 * h0_wall_shear / 1000.0, 2)
    wall_shear_ok = V_max_des <= wall_Qb_kN_m + 1e-4

    # Chọn thép đứng mặt ngoài (gối ngàm đáy, tiếp xúc đất/nước, c=40mm) & mặt trong (nhịp, c=30mm)
    dw_out, sw_out, as_out_req, as_out_prov, lbl_w_out, uls_w_out, a_crc_out, cr_w_out = _select_watertight_mesh(
        M_sup_des, M_sup_std, tw_mm, 40.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )
    dw_in, sw_in, as_in_req, as_in_prov, lbl_w_in, uls_w_in, a_crc_in, cr_w_in = _select_watertight_mesh(
        M_mid_des, M_mid_std, tw_mm, 30.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )
    wall_crack_a = round(max(a_crc_out, a_crc_in), 3)
    wall_crack_ok = bool(cr_w_out and cr_w_in and wall_crack_a <= 0.20 + 1e-4)

    # Thép ngang phân bố chống co ngót & chống thấm (>= 25% thép đứng ngoài, tối thiểu mu >= 0.12% mỗi mặt)
    h0_wall_eff = max(120.0, float(tw_mm) - 40.0 - 0.5 * dw_out)
    as_h_req = max(0.25 * as_out_prov, 0.0012 * 1000.0 * h0_wall_eff)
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

    # 2. KHỐI LƯỢNG BÊ TÔNG / ĐÀO ĐẤT & KIỂM TRA CHỐNG ĐẨY NỔI (HOÀN THIỆN + THI CÔNG THÔ)
    # Mép ngoài vách & bản đáy hầm nằm gọn đúng biên lưới trục nhà phố (W × L), bề dày vách ăn vào trong
    W_out = W
    L_out = L
    A_out = W_out * L_out
    perim_wall_eff = max(4.0, 2.0 * ((W - tw_m) + (L - tw_m)))

    v_wall_conc = round(perim_wall_eff * tw_m * clear_h, 2)
    v_bot_conc = round(A_out * tb_m, 2)

    has_ramp = bool(getattr(bm, "has_ramp", True))
    ramp_L = max(2.5, float(getattr(bm, "ramp_length_m", 5.5) or 5.5)) if has_ramp else 0.0
    ramp_W = max(2.0, float(getattr(bm, "ramp_width_m", 2.8) or 2.8)) if has_ramp else 0.0
    ramp_t_mm = max(150, int(getattr(bm, "ramp_slab_mm", 180) or 180))
    v_ramp_conc = round(ramp_L * ramp_W * (ramp_t_mm / 1000.0), 2) if has_ramp else 0.0
    tot_conc = round(v_wall_conc + v_bot_conc + v_ramp_conc, 2)

    h_exc = h_soil + tb_m + 0.10
    margin_m, k_slope = 0.50, 0.25
    a_b, b_b = W_out + 2.0 * margin_m, L_out + 2.0 * margin_m
    a_t, b_t = a_b + 2.0 * k_slope * h_exc, b_b + 2.0 * k_slope * h_exc
    a_m, b_m = 0.5 * (a_b + a_t), 0.5 * (b_b + b_t)
    v_exc = round((h_exc / 6.0) * (a_b * b_b + a_t * b_t + 4.0 * a_m * b_m), 2)
    v_lean = round((W_out + 0.20) * (L_out + 0.20) * 0.10, 2)
    v_outer_sub = round(A_out * (h_soil + tb_m), 2)

    fw_wall = 2.0 * perim_wall_eff * clear_h
    fw_bot_edge = 2.0 * (W_out + L_out) * tb_m
    fw_ramp = (ramp_L * ramp_W + 2.0 * ramp_L * (ramp_t_mm / 1000.0)) if has_ramp else 0.0
    tot_fw = round(fw_wall + fw_bot_edge + fw_ramp, 2)

    uplift_raw = gamma_w * h_w_uplift * A_out
    uplift_eff = uplift_raw * 0.35 if anti_method == "van_giam_ap" else uplift_raw

    g_wall_std = 25.0 * v_wall_conc
    g_bot_lean_std = 25.0 * v_bot_conc + 22.0 * v_lean
    g_basement = g_wall_std + g_bot_lean_std
    # Nếu nguồn tải đến từ FEM Bước 3 / Truyền tải Bước 2 (đã cộng trọng lượng 4 vách chắn biên từ p2_ground_loads),
    # tách phần vách đã có sẵn ra khỏi g_super_dead_std để tuyệt đối không cộng trùng chống đẩy nổi (thiên an toàn).
    _src_has_bm_wall = load_src_lbl != "Ước tính sơ bộ theo quy mô tầng"
    _g_super_dead_net = max(0.0, g_super_dead_std - 0.78 * g_wall_std) if _src_has_bm_wall else g_super_dead_std
    # Tĩnh tải phần thân (hệ số chiết giảm tin cậy 0.85 khi chống đẩy nổi)
    g_super_eff = 0.85 * _g_super_dead_net

    n_anchor_cfg = int(getattr(bm, "anchor_pile_count", 0) or 0)
    t_pile_kN = max(30.0, float(getattr(bm, "anchor_pile_tension_kN", 120.0) or 120.0))
    if anti_method == "coc_neo_chong_noi":
        n_anchors = n_anchor_cfg if n_anchor_cfg > 0 else max(4, len(info.grid.x_labels) * len(info.grid.y_labels))
        g_anchor = 0.85 * n_anchors * t_pile_kN
    else:
        n_anchors = 0
        g_anchor = 0.0

    g_resist = 0.90 * (g_basement + g_super_eff) + g_anchor
    g_resist_const = 0.90 * g_basement + g_anchor
    if uplift_eff <= 0.1:
        buoy_sf = 99.0
        buoy_sf_const = 99.0
        buoy_ok = True
    else:
        buoy_sf = round(g_resist / uplift_eff, 2)
        buoy_sf_const = round(g_resist_const / uplift_eff, 2)
        buoy_ok = buoy_sf >= 1.15 - 1e-4

    # 3. THIẾT KẾ BẢN ĐÁY CHỐNG THẤM (ĐẨY NGƯỢC THỦY TĨNH + HOẠT TẢI GARA + PHẢN LỰC NỀN + CHỌC THỦNG)
    lx_max = max(2.5, max(info.grid.x_spans_m or [4.5]))
    ly_max = max(2.5, max(info.grid.y_spans_m or [4.5]))
    l1 = min(lx_max, ly_max)
    l2 = max(lx_max, ly_max)
    r_asp = min(2.0, max(1.0, l2 / max(l1, 0.5)))
    # Sơ đồ 9 (bản kê 4 cạnh ngàm 4 biên): nội suy tuyến tính hệ số mô-men gối & nhịp theo r = l2/l1
    beta_sup = 0.0417 + (r_asp - 1.0) * (0.0833 - 0.0417)
    alpha_span = 0.0179 + (r_asp - 1.0) * (0.0417 - 0.0179)

    p_garage_live_std = 4.0  # TCVN 2737:2023 - Gara xe con <= 2.5 tấn
    p_garage_finish_std = 1.5
    p_garage_des = 1.30 * p_garage_live_std + 1.15 * p_garage_finish_std

    p_w_up_k = (gamma_w * h_w_uplift) * (0.35 if anti_method == "van_giam_ap" else 1.0)
    # TH1: Áp lực đẩy ngược ròng (nước ngầm đẩy lên - 0.9 tự trọng bản đáy)
    p_up_net_std = max(10.0, p_w_up_k - 25.0 * tb_m)
    # TCVN 2737:2023: nước ngầm bất lợi γf=1.10, tự trọng bản đáy có lợi γf=0.90 (tách riêng, không nhân 1.15 lên 0.90)
    p_up_net_des = max(12.0, max(0.0, 1.10 * p_w_up_k - 0.90 * 25.0 * tb_m), 1.20 * 10.0, p_garage_des)

    # TH2: Áp lực phản lực nền trung bình dưới bản đáy (khử cộng trùng vách biên nếu tot_bldg_N_des đã lấy từ FEM/LT)
    fnd_type = str(getattr(info.soil, "foundation_type", "Móng cọc ép") or "Móng cọc ép")
    _extra_bm_soil_des = 1.10 * (g_bot_lean_std if _src_has_bm_wall else g_basement)
    p_soil_avg_des = round((tot_bldg_N_des + _extra_bm_soil_des) / max(A_out, 1.0), 2)
    # Nếu là móng đơn/móng băng kết hợp bản đáy chống thấm thì bản đáy tiếp nhận phần phản lực đất phân phối lại (~25% p_soil)
    p_soil_slab_des = 0.25 * p_soil_avg_des if "cọc" not in fnd_type.lower() else 0.0
    p_slab_gov_des = max(p_up_net_des, p_soil_slab_des)
    p_slab_gov_std = max(p_up_net_std, p_soil_slab_des / 1.18)

    slab_M_des = round(beta_sup * p_slab_gov_des * (l1 ** 2), 2)
    slab_M_span_des = round(alpha_span * p_slab_gov_des * (l1 ** 2), 2)
    slab_M_std = round(beta_sup * p_slab_gov_std * (l1 ** 2), 2)

    ds_pick, ss_pick, as_slab_req, as_slab_prov, lbl_slab, uls_slab_ok, slab_a_crc, slab_cr_ok = _select_watertight_mesh(
        slab_M_des, slab_M_std, tb_mm, 40.0,
        info.materials.concrete_grade, rebar_use.name,
        conc.Rb, rebar_use.Rs, alpha_r, min_diam=12, mu_min_per_face=0.0015, a_crc_limit_mm=0.20,
    )

    # Kiểm tra chọc thủng bản đáy tại chân cột (ưu tiên tiết diện cột tầng hầm CH-... nhỏ nhất)
    _bm_secs_punch = [
        info.get_basement_column_section_mm(f"{xl}-{yl}")
        for xl in (info.grid.x_labels or [])
        for yl in (info.grid.y_labels or [])
    ] if hasattr(info, "get_basement_column_section_mm") else []
    if _bm_secs_punch:
        _min_sec = min(_bm_secs_punch, key=lambda bh: int(bh[0]) + int(bh[1]))
        col_b_m = max(0.20, float(_min_sec[0]) / 1000.0)
        col_h_m = max(0.20, float(_min_sec[1]) / 1000.0)
    else:
        col_b_m = max(0.20, float(info.preliminary.col_b_mm or 250) / 1000.0)
        col_h_m = max(0.20, float(info.preliminary.col_h_mm or 300) / 1000.0)
    h0_slab_m = max(0.15, (tb_mm - 40.0 - 0.5 * ds_pick) / 1000.0)
    u_m = 2.0 * ((col_b_m + h0_slab_m) + (col_h_m + h0_slab_m))
    # Lực gây chọc thủng ròng lên bản đáy (trừ phần lực đi trực tiếp vào đài móng/cọc dưới cột)
    punch_F_kN = round(max(0.0, p_slab_gov_des * max(0.0, (l1 * l2) - (col_b_m + 2 * h0_slab_m) * (col_h_m + 2 * h0_slab_m))), 1)
    punch_Fb_kN = round(conc.Rbt * 1000.0 * u_m * h0_slab_m, 1)
    punch_ok = punch_F_kN <= punch_Fb_kN + 1e-4

    # 4. THIẾT KẾ BẢN RAM DỐC (NẾU CÓ) THEO MÔ-MEN THỰC TẾ (TỰ TRỌNG + HOẠT TẢI XE CON 4.0 kPa)
    ramp_M_des = 0.0
    ramp_ok = True
    if has_ramp:
        q_ramp_des = 1.10 * 25.0 * (ramp_t_mm / 1000.0) + 1.20 * 1.5 + 1.30 * p_garage_live_std
        L_ramp_span = min(ramp_W, 3.2)  # bản ram dốc kê 2 dầm/vách dọc 2 bên chiều rộng ram
        ramp_M_des = round(q_ramp_des * (L_ramp_span ** 2) / 10.0, 2)
        ramp_M_std = round(ramp_M_des / 1.18, 2)
        _, _, _, _, ramp_rebar, uls_ramp_ok, _, cr_ramp_ok = _select_watertight_mesh(
            ramp_M_des, ramp_M_std, ramp_t_mm, 30.0,
            info.materials.concrete_grade, rebar_use.name,
            conc.Rb, rebar_use.Rs, alpha_r, min_diam=10, mu_min_per_face=0.0015, a_crc_limit_mm=0.25,
        )
        ramp_ok = bool(uls_ramp_ok and cr_ramp_ok)
    else:
        ramp_rebar = "Không có"

    all_ok = bool(
        uls_w_out
        and uls_w_in
        and wall_shear_ok
        and wall_comp_ok
        and wall_crack_ok
        and buoy_ok
        and uls_slab_ok
        and slab_cr_ok
        and punch_ok
        and ramp_ok
    )
    issues = []
    if not buoy_ok:
        issues.append(f"Đẩy nổi K_đn={buoy_sf} < 1.15 (cần cọc neo chống nổi / tăng dày bản đáy)")
    if not wall_shear_ok:
        issues.append(f"Cắt vách V={V_max_des} > Qb={wall_Qb_kN_m} kN/m (tăng dày vách)")
    if not wall_comp_ok:
        issues.append(f"Nén vách σ_c={wall_sigma_c} MPa vượt 0.85·Rb")
    if not wall_crack_ok:
        issues.append(f"Nứt vách a_crc={wall_crack_a:.3f} > 0.20 mm")
    if not slab_cr_ok:
        issues.append(f"Nứt đáy a_crc={slab_a_crc:.3f} > 0.20 mm")
    if not punch_ok:
        issues.append(f"Chọc thủng bản đáy F={punch_F_kN} > F_b={punch_Fb_kN} kN (tăng dày bản đáy / mũ cột)")
    if not (uls_w_out and uls_w_in and uls_slab_ok):
        issues.append("Vượt khả năng chịu uốn ULS (tăng dày vách/đáy)")
    if has_ramp and not ramp_ok:
        issues.append("Bản ram dốc không đạt ULS/nứt (tăng chiều dày bản ram)")
    if anti_method == "van_giam_ap":
        issues.append("Bắt buộc lắp van giảm áp + hố thu bơm chìm có bảo trì định kỳ")

    note_txt = (
        "Đạt ổn định chống đẩy nổi (K_đn >= 1.15), ULS uốn/cắt/chọc thủng và khe nứt chống thấm a_crc <= 0.20 mm; "
        "dùng bê tông chống thấm W8 + băng cản nước PVC Waterstop tại mạch ngừng chân vách."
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
        slab_net_up_des_kPa=round(p_slab_gov_des, 2),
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
        superstructure_dead_std_kN=g_super_dead_std,
        superstructure_load_source=load_src_lbl,
        total_building_N_des_kN=tot_bldg_N_des,
        max_col_N_des_kN=max_col_N_des,
        wall_axial_N_des_kN_m=wall_axial_N_des,
        wall_sigma_c_MPa=wall_sigma_c,
        wall_R_top_des_kN_m=R_top_des,
        wall_p_surcharge_des_kPa=round(p_q_des, 2),
        wall_p_earth_des_kPa=round(p_e_des, 2),
        wall_p_water_des_kPa=round(p_w_des, 2),
        wall_As_outer_req_mm2_m=as_out_req,
        wall_As_outer_prov_mm2_m=as_out_prov,
        wall_As_inner_req_mm2_m=as_in_req,
        wall_As_inner_prov_mm2_m=as_in_prov,
        slab_M_span_des_kNm_m=slab_M_span_des,
        slab_As_req_mm2_m=as_slab_req,
        slab_As_prov_mm2_m=as_slab_prov,
        slab_soil_pressure_des_kPa=p_soil_avg_des,
        slab_garage_live_kPa=p_garage_live_std,
        slab_punch_F_kN=punch_F_kN,
        slab_punch_Fb_kN=punch_Fb_kN,
        slab_punch_ok=punch_ok,
        buoyancy_sf_construction=buoy_sf_const,
        ramp_M_des_kNm_m=ramp_M_des,
    )
