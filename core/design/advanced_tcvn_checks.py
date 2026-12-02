"""
Kiểm tra nâng cao theo TCVN 5574:2018 & TCVN 2737:2023:
1. Dầm BTCT ở TTGH2: Bề rộng khe nứt (a_crc <= 0.30 mm) & Độ võng dài hạn (f <= [f]).
2. Cột BTCT chịu nén lệch tâm xiên 2 phương (N - Mx - My) & Biểu đồ tương tác N-M.
"""

import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from core.design.rebar_user_check import _get_mat_params, bar_area_mm2

# Bảng tra cường độ TTGH2 (MPa) & mô-đun đàn hồi Eb (MPa) theo TCVN 5574:2018 (Bảng 6, 9)
_CONC_SLS_TABLE: Dict[str, Tuple[float, float, float]] = {
    "B15": (11.0, 1.10, 24000.0),
    "B20": (15.0, 1.35, 27500.0),
    "B22.5": (16.5, 1.45, 28750.0),
    "B25": (18.5, 1.55, 30000.0),
    "B30": (22.0, 1.75, 32500.0),
    "B35": (25.5, 1.95, 34500.0),
    "B40": (29.0, 2.10, 36000.0),
}

_ES_MPA = 200000.0


def _get_conc_sls(concrete_grade: str) -> Tuple[float, float, float]:
    """Trả về (Rb_ser, Rbt_ser, Eb) đơn vị MPa — ưu tiên đồng bộ trực tiếp từ config/materials.py."""
    try:
        from config.materials import get_concrete
        c = get_concrete(concrete_grade)
        return float(c.Rbn), float(c.Rbtn), float(c.Eb)
    except Exception:
        return _CONC_SLS_TABLE.get(concrete_grade, (18.5, 1.55, 30000.0))


# ==============================================================================
# 1. KIỂM TRA TTGH2 CHO DẦM BTCT: KHE NỨT a_crc & ĐỘ VÕNG DÀI HẠN f
# ==============================================================================
def _calc_section_crack_and_curv(
    M_ser_kNm: float,
    M_long_kNm: float,
    b_mm: float,
    h_mm: float,
    As_mm2: float,
    As_comp_mm2: float,
    diam_mm: int,
    rebar_grade: str,
    Rb_ser: float,
    Rbt_ser: float,
    Eb: float,
    a_cov_mm: float = 40.0,
) -> Dict[str, Any]:
    """
    Tính M_crc, bề rộng khe nứt a_crc (ngắn hạn & dài hạn) và độ cong toàn phần
    (1/r) = (1/r)_1 - (1/r)_2 + (1/r)_3 theo Công thức (155)–(160) — TCVN 5574:2018 (§8.2.2 & §8.2.3).
    """
    h0 = max(100.0, h_mm - a_cov_mm)
    a_p = 38.0
    m_ser = abs(float(M_ser_kNm))
    m_long = abs(float(M_long_kNm))
    as_t = max(100.0, float(As_mm2))
    as_c = max(0.0, float(As_comp_mm2))
    d_s = max(10, int(diam_mm or 16))

    # Tiết diện quy đổi trước khi nứt (TCVN 5574:2018 §8.2.2.2)
    alpha_s = _ES_MPA / max(Eb, 10000.0)
    A_red = b_mm * h_mm + alpha_s * (as_t + as_c)
    S_red = b_mm * h_mm * (0.5 * h_mm) + alpha_s * (as_t * h0 + as_c * a_p)
    y_c = S_red / A_red
    y_t = max(50.0, h_mm - y_c)
    I_red = (
        b_mm * (h_mm ** 3) / 12.0
        + b_mm * h_mm * ((0.5 * h_mm - y_c) ** 2)
        + alpha_s * as_t * ((h0 - y_c) ** 2)
        + alpha_s * as_c * ((y_c - a_p) ** 2)
    )
    W_red = I_red / y_t
    W_pl = 1.3 * W_red  # Tiết diện chữ nhật: gamma = 1.3
    M_crc_kNm = round((Rbt_ser * W_pl) / 1e6, 2)

    phi_b_cr = 2.0
    Eb1_short = 0.85 * Eb
    Eb1_long = Eb / (1.0 + phi_b_cr)
    D_uncr_short = Eb1_short * I_red
    D_uncr_long = Eb1_long * I_red

    if m_ser <= M_crc_kNm + 1e-4 or m_ser <= 0.05:
        curv_1 = (m_ser * 1e6) / max(D_uncr_short, 1.0)
        curv_2 = (m_long * 1e6) / max(D_uncr_short, 1.0)
        curv_3 = (m_long * 1e6) / max(D_uncr_long, 1.0)
        curv_tot = max(curv_3, curv_1 - curv_2 + curv_3)
        D_eff_eq = (m_ser * 1e6) / max(curv_tot, 1e-12) if m_ser > 0.05 else D_uncr_long
        return {
            "cracked": False,
            "M_ser_kNm": round(m_ser, 2),
            "M_crc_kNm": M_crc_kNm,
            "sigma_s_MPa": 0.0,
            "l_s_mm": 0.0,
            "psi_s": 0.0,
            "a_crc_short_mm": 0.0,
            "a_crc_long_mm": 0.0,
            "curv_long_1_mm": curv_tot,
            "D_eff_kNm2": round(min(D_uncr_short, D_eff_eq) / 1e9, 1),
        }

    def _solve_cracked_D(eb_eff: float, psi_s_val: float) -> Tuple[float, float]:
        """Độ cứng chống uốn tiết diện đã nứt theo §8.2.3.2 (Es_red = Es/psi_s, KHÔNG chia bê tông cho psi_s)."""
        es_red = _ES_MPA / max(0.20, min(1.0, psi_s_val))
        a_eff = es_red / max(eb_eff, 5000.0)
        Aq = 0.5 * b_mm
        Bq = a_eff * (as_t + as_c)
        Cq = -a_eff * (as_t * h0 + as_c * a_p)
        xm = (-Bq + math.sqrt(max(0.0, Bq * Bq - 4.0 * Aq * Cq))) / (2.0 * Aq)
        xm = max(0.10 * h0, min(0.75 * h0, xm))
        I_cr_red = (
            b_mm * (xm ** 3) / 3.0
            + a_eff * as_t * ((h0 - xm) ** 2)
            + a_eff * as_c * ((xm - a_p) ** 2)
        )
        return xm, eb_eff * I_cr_red

    # Trục trung hòa quy đổi để tính ứng suất thép kiểm tra nứt (Eb1 = Eb / (1 + phi_b,cr))
    x_m, _ = _solve_cracked_D(Eb1_long, 1.0)
    z_s = max(0.5 * h0, h0 - x_m / 3.0)
    sigma_s_tot = (m_ser * 1e6) / (as_t * z_s)
    sigma_s_long = (m_long * 1e6) / (as_t * z_s)

    psi_s_tot = max(0.20, min(1.0, 1.0 - 0.8 * (M_crc_kNm / max(m_ser, 1e-6))))
    psi_s_long = max(0.20, min(1.0, 1.0 - 0.8 * (M_crc_kNm / max(m_long, 1e-6)))) if m_long > M_crc_kNm else 0.35

    h_bt = min(max(2.0 * a_cov_mm, h_mm - x_m), 0.5 * h_mm)
    A_bt = b_mm * h_bt
    l_s_raw = 0.5 * (A_bt / as_t) * d_s
    l_s = max(100.0, 10.0 * d_s, min(400.0, 40.0 * d_s, l_s_raw))

    phi_2 = 0.8 if str(rebar_grade).endswith("-T") else 0.5
    phi_3 = 1.0

    a_1 = 1.0 * phi_2 * phi_3 * psi_s_tot * (sigma_s_tot / _ES_MPA) * l_s
    a_2 = 1.0 * phi_2 * phi_3 * psi_s_long * (sigma_s_long / _ES_MPA) * l_s
    a_3 = 1.4 * phi_2 * phi_3 * psi_s_long * (sigma_s_long / _ES_MPA) * l_s

    a_crc_long = max(0.0, a_3)
    a_crc_short = max(0.0, a_1 - a_2 + a_3)

    # Độ cong toàn phần (Công thức 155 TCVN 5574:2018): (1/r) = (1/r)_1 - (1/r)_2 + (1/r)_3
    _, D1_cr = _solve_cracked_D(Eb1_short, psi_s_tot)
    D1 = min(D_uncr_short, max(0.15 * D_uncr_short, D1_cr))
    curv_1 = (m_ser * 1e6) / max(D1, 1.0)

    if m_long <= M_crc_kNm + 1e-4:
        curv_2 = (m_long * 1e6) / max(D_uncr_short, 1.0)
        curv_3 = (m_long * 1e6) / max(D_uncr_long, 1.0)
    else:
        _, D2_cr = _solve_cracked_D(Eb1_short, psi_s_long)
        _, D3_cr = _solve_cracked_D(Eb1_long, psi_s_long)
        D2 = min(D_uncr_short, max(0.15 * D_uncr_short, D2_cr))
        D3 = min(D_uncr_long, max(0.15 * D_uncr_long, D3_cr))
        curv_2 = (m_long * 1e6) / max(D2, 1.0)
        curv_3 = (m_long * 1e6) / max(D3, 1.0)

    curv_total = max(curv_3, curv_1 - curv_2 + curv_3)
    D_eff = (m_ser * 1e6) / max(curv_total, 1e-12)

    return {
        "cracked": True,
        "M_ser_kNm": round(m_ser, 2),
        "M_crc_kNm": M_crc_kNm,
        "sigma_s_MPa": round(sigma_s_tot, 1),
        "l_s_mm": round(l_s, 0),
        "psi_s": round(psi_s_tot, 3),
        "a_crc_short_mm": round(a_crc_short, 3),
        "a_crc_long_mm": round(a_crc_long, 3),
        "curv_long_1_mm": curv_total,
        "D_eff_kNm2": round(D_eff / 1e9, 1),
    }



def check_beam_sls_tcvn5574(
    beam_rec: Dict[str, Any],
    concrete_grade: str,
    main_rebar_grade: str,
    gamma_f_avg: float = 1.20,
    long_term_ratio: float = 0.85,
    gamma_n: float = 1.0,
) -> Dict[str, Any]:
    """
    Kiểm tra đầy đủ TTGH2 cho 1 nhịp dầm theo TCVN 5574:2018 & Phụ lục G — TCVN 2737:2023:
    - Bề rộng khe nứt dài hạn (<= 0.30 mm) & ngắn hạn (<= 0.40 mm) tại Nhịp & Gối bất lợi.
    - Độ võng dài hạn f <= [f] = L / 250 (nhà ở có tường ngăn/trát).
    """
    Rb_ser, Rbt_ser, Eb = _get_conc_sls(concrete_grade)
    b_mm = float(beam_rec.get("b_mm", 200))
    h_mm = float(beam_rec.get("h_mm", 400))
    L_m = max(1.0, float(beam_rec.get("span_m", 4.0) or 4.0))
    L_mm = L_m * 1000.0
    is_cont = bool(beam_rec.get("is_continuous", False))

    tl = beam_rec.get("top_left", {})
    bm = beam_rec.get("bot_mid", {})
    tr = beam_rec.get("top_right", {})

    m_tl_u = abs(float(tl.get("moment_kNm", tl.get("M_kNm", 0.0)) or 0.0))
    m_tr_u = abs(float(tr.get("moment_kNm", tr.get("M_kNm", 0.0)) or 0.0))
    m_mid_u = abs(float(bm.get("moment_kNm", bm.get("M_kNm", 0.0)) or 0.0))

    # Gối bất lợi nhất (trái hoặc phải)
    sup_z = tl if m_tl_u >= m_tr_u else tr
    sup_name = "Gối trái" if m_tl_u >= m_tr_u else "Gối phải"
    m_sup_u = max(m_tl_u, m_tr_u)

    as_mid_t = float(bm.get("As_prov_mm2", 0.0) or bar_area_mm2(bm.get("main_count", 2), bm.get("main_diam_mm", 16)))
    as_top_main = bar_area_mm2(tl.get("main_count", 2), tl.get("main_diam_mm", 16))
    as_sup_t = float(sup_z.get("As_prov_mm2", 0.0) or as_top_main)
    as_bot_main = bar_area_mm2(bm.get("main_count", 2), bm.get("main_diam_mm", 16))

    d_mid = max(int(bm.get("main_diam_mm", 16)), int(bm.get("add_diam_mm", 0)))
    d_sup = max(int(sup_z.get("main_diam_mm", 16)), int(sup_z.get("add_diam_mm", 0)))

    # Quy đổi mô-men TTGH1 -> TTGH2 (khử cả γ_f và γ_n vì TTGH2 không nhân hệ số tầm quan trọng)
    gf = max(1.05, float(gamma_f_avg)) * max(0.5, float(gamma_n or 1.0))
    lt_r = max(0.65, min(1.0, float(long_term_ratio)))

    mid_res = _calc_section_crack_and_curv(
        M_ser_kNm=m_mid_u / gf,
        M_long_kNm=(m_mid_u / gf) * lt_r,
        b_mm=b_mm,
        h_mm=h_mm,
        As_mm2=as_mid_t,
        As_comp_mm2=as_top_main,
        diam_mm=d_mid,
        rebar_grade=main_rebar_grade,
        Rb_ser=Rb_ser,
        Rbt_ser=Rbt_ser,
        Eb=Eb,
        a_cov_mm=40.0 if int(bm.get("add_count", 0)) == 0 else 52.0,
    )
    sup_res = _calc_section_crack_and_curv(
        M_ser_kNm=m_sup_u / gf,
        M_long_kNm=(m_sup_u / gf) * lt_r,
        b_mm=b_mm,
        h_mm=h_mm,
        As_mm2=as_sup_t,
        As_comp_mm2=as_bot_main,
        diam_mm=d_sup,
        rebar_grade=main_rebar_grade,
        Rb_ser=Rb_ser,
        Rbt_ser=Rbt_ser,
        Eb=Eb,
        a_cov_mm=42.0 if int(sup_z.get("add_count", 0)) == 0 else 55.0,
    )

    # Độ võng dài hạn f theo tích phân độ cong (TCVN 5574:2018 §8.2.3.1)
    # Với dầm liên tục hoặc dầm có mô-men âm 2 gối đáng kể -> giảm hệ số võng từ 5/48 xuống 1/12 (0.083)
    s_coeff = (1.0 / 12.0) if is_cont else ((1.0 / 10.5) if (m_tl_u > 0.3 * m_mid_u and m_tr_u > 0.3 * m_mid_u) else (5.0 / 48.0))
    # Độ cong hiệu dụng giữa nhịp xét thêm ảnh hưởng giảm độ cứng ở gối nếu gối nứt mạnh
    curv_eff = max(mid_res["curv_long_1_mm"], 0.45 * sup_res["curv_long_1_mm"])
    f_long_mm = round(s_coeff * (L_mm ** 2) * curv_eff, 2)
    f_allow_mm = round(L_mm / 250.0, 2)  # Giới hạn chống nứt tường ngăn (Phụ lục G — TCVN 2737:2023)

    a_long_max = max(mid_res["a_crc_long_mm"], sup_res["a_crc_long_mm"])
    a_short_max = max(mid_res["a_crc_short_mm"], sup_res["a_crc_short_mm"])
    crack_ok = (a_long_max <= 0.30 + 1e-4) and (a_short_max <= 0.40 + 1e-4)
    defl_ok = f_long_mm <= f_allow_mm + 1e-4
    overall_ok = crack_ok and defl_ok

    memo_lines = [
        f"**Thuyết minh kiểm tra TTGH2 (Nứt & Võng dài hạn) — Dầm `{beam_rec.get('beam_id', '')}` ({int(b_mm)}×{int(h_mm)} mm, $L = {L_m:.2f}\\text{{ m}}$)**",
        f"1. **Vật liệu TTGH2 ({concrete_grade} / {main_rebar_grade}):** $R_{{b,ser}} = {Rb_ser}\\text{{ MPa}}$, $R_{{bt,ser}} = {Rbt_ser}\\text{{ MPa}}$, $E_b = {Eb:,.0f}\\text{{ MPa}}$, $E_s = {_ES_MPA:,.0f}\\text{{ MPa}}$; hệ số quy đổi TTGH1→TTGH2 $\\gamma_{{f,tb}} = {gf:.2f}$ (dài hạn {int(lt_r * 100)}%).",
        f"2. **Kiểm tra khe nứt tại Giữa nhịp ($M_{{ser}}^+ = {mid_res['M_ser_kNm']:.2f}\\text{{ kN·m}}$, $M_{{crc}} = {mid_res['M_crc_kNm']:.2f}\\text{{ kN·m}}$):** "
        + (
            f"Đã nứt ($M_{{ser}} > M_{{crc}}$) $\\Rightarrow \\sigma_s = {mid_res['sigma_s_MPa']:.1f}\\text{{ MPa}}$, $\\psi_s = {mid_res['psi_s']:.3f}$, $l_s = {mid_res['l_s_mm']:.0f}\\text{{ mm}}$ "
            f"$\\Rightarrow a_{{crc,\\text{{dài hạn}}}} = {mid_res['a_crc_long_mm']:.3f}\\text{{ mm}} \\le 0.30\\text{{ mm}}$, $a_{{crc,\\text{{ngắn hạn}}}} = {mid_res['a_crc_short_mm']:.3f}\\text{{ mm}} \\le 0.40\\text{{ mm}}$."
            if mid_res["cracked"]
            else "Chưa xuất hiện khe nứt ($M_{ser} \\le M_{crc} \\Rightarrow a_{crc} = 0.000\\text{ mm}$)."
        ),
        f"3. **Kiểm tra khe nứt tại {sup_name} ($M_{{ser}}^- = {sup_res['M_ser_kNm']:.2f}\\text{{ kN·m}}$, $M_{{crc}} = {sup_res['M_crc_kNm']:.2f}\\text{{ kN·m}}$):** "
        + (
            f"Đã nứt $\\Rightarrow \\sigma_s = {sup_res['sigma_s_MPa']:.1f}\\text{{ MPa}}$, $\\psi_s = {sup_res['psi_s']:.3f}$, $l_s = {sup_res['l_s_mm']:.0f}\\text{{ mm}}$ "
            f"$\\Rightarrow a_{{crc,\\text{{dài hạn}}}} = {sup_res['a_crc_long_mm']:.3f}\\text{{ mm}} \\le 0.30\\text{{ mm}}$, $a_{{crc,\\text{{ngắn hạn}}}} = {sup_res['a_crc_short_mm']:.3f}\\text{{ mm}} \\le 0.40\\text{{ mm}}$."
            if sup_res["cracked"]
            else "Chưa xuất hiện khe nứt ($M_{ser} \\le M_{crc} \\Rightarrow a_{crc} = 0.000\\text{ mm}$)."
        ),
        f"4. **Kiểm tra độ võng dài hạn (Phụ lục G — TCVN 2737:2023):** "
        f"Sơ đồ **{'Dầm liên tục' if is_cont else 'Dầm đơn'}** ($s_m = {s_coeff:.4f}$), độ cứng uốn dài hạn hiệu dụng $D_{{eff}} = {mid_res['D_eff_kNm2']:,.1f}\\text{{ kN·m}}^2$ "
        f"$\\Rightarrow f = {f_long_mm:.2f}\\text{{ mm}} {'\\le' if defl_ok else '>'} [f] = L/250 = {f_allow_mm:.2f}\\text{{ mm}}$ "
        f"$\\Rightarrow$ **{'✅ ĐẠT TTGH2' if overall_ok else '❌ KHÔNG ĐẠT TTGH2 (nên tăng chiều cao h hoặc tăng thép)'}**.",
    ]

    return {
        "beam_id": beam_rec.get("beam_id", ""),
        "story_name": beam_rec.get("story_name", ""),
        "L_m": L_m,
        "section": f"{int(b_mm)}×{int(h_mm)}",
        "mid": mid_res,
        "sup": sup_res,
        "sup_name": sup_name,
        "a_crc_long_max_mm": round(a_long_max, 3),
        "a_crc_short_max_mm": round(a_short_max, 3),
        "a_crc_allow_long_mm": 0.30,
        "a_crc_allow_short_mm": 0.40,
        "f_long_mm": f_long_mm,
        "f_allow_mm": f_allow_mm,
        "crack_ok": crack_ok,
        "defl_ok": defl_ok,
        "overall_ok": overall_ok,
        "status_label": "✅ ĐẠT" if overall_ok else "❌ KHÔNG ĐẠT",
        "memo_md": "\n".join(memo_lines),
    }


def _calc_strip_1m_crack_tcvn5574(
    M_ser_kNm_m: float,
    M_long_kNm_m: float,
    h_mm: float,
    As_mm2_m: float,
    diam_mm: int,
    rebar_grade: str,
    Rb_ser: float,
    Rbt_ser: float,
    Eb: float,
    a_cov_mm: float = 20.0,
) -> Dict[str, Any]:
    """Tính M_crc và bề rộng vết nứt a_crc (dài hạn/ngắn hạn) cho dải bản rộng b = 1000 mm (TCVN 5574:2018 §8.2.2)."""
    b_mm = 1000.0
    h_val = max(60.0, float(h_mm))
    a_cov = max(12.0, min(0.40 * h_val, float(a_cov_mm)))
    h0 = max(40.0, h_val - a_cov)
    m_ser = abs(float(M_ser_kNm_m))
    m_long = abs(float(M_long_kNm_m))
    as_t = max(80.0, float(As_mm2_m))
    d_s = max(6, int(diam_mm or 8))

    alpha_s = _ES_MPA / max(Eb, 10000.0)
    A_red = b_mm * h_val + alpha_s * as_t
    S_red = b_mm * h_val * (0.5 * h_val) + alpha_s * as_t * h0
    y_c = S_red / max(A_red, 1.0)
    y_t = max(25.0, h_val - y_c)
    I_red = (
        b_mm * (h_val ** 3) / 12.0
        + b_mm * h_val * ((0.5 * h_val - y_c) ** 2)
        + alpha_s * as_t * ((h0 - y_c) ** 2)
    )
    W_pl = 1.3 * (I_red / y_t)
    M_crc = round((Rbt_ser * W_pl) / 1e6, 3)

    Eb1_short = 0.85 * Eb
    Eb1_long = Eb / (1.0 + 2.0)  # phi_b,cr = 2.0 (TCVN 5574:2018 §8.2.3.2)
    D_uncr_short = Eb1_short * I_red
    D_uncr_long = Eb1_long * I_red

    if m_ser <= M_crc + 1e-4 or m_ser <= 0.05:
        c1 = (m_ser * 1e6) / max(D_uncr_short, 1.0)
        c2 = (m_long * 1e6) / max(D_uncr_short, 1.0)
        c3 = (m_long * 1e6) / max(D_uncr_long, 1.0)
        c_tot = max(c3, c1 - c2 + c3)
        d_eff_nmm2 = (m_ser * 1e6) / max(c_tot, 1e-12) if m_ser > 0.05 else D_uncr_long
        d_eff_nmm2 = min(D_uncr_short, max(D_uncr_long, d_eff_nmm2))
        return {
            "cracked": False,
            "M_ser_kNm_m": round(m_ser, 3),
            "M_crc_kNm_m": M_crc,
            "sigma_s_MPa": 0.0,
            "l_s_mm": 0.0,
            "psi_s": 0.0,
            "a_crc_long_mm": 0.0,
            "a_crc_short_mm": 0.0,
            "curv_long_1_mm": c_tot,
            "D_eff_Nmm2": d_eff_nmm2,
            "D_eff_kNm2": round(d_eff_nmm2 / 1e9, 2),
        }

    def _slab_cracked_D(eb_eff: float, psi_v: float) -> Tuple[float, float]:
        es_red = _ES_MPA / max(0.20, min(1.0, psi_v))
        a_e = es_red / max(eb_eff, 5000.0)
        Aq_l = 0.5 * b_mm
        Bq_l = a_e * as_t
        Cq_l = -a_e * as_t * h0
        xm_l = (-Bq_l + math.sqrt(max(0.0, Bq_l * Bq_l - 4.0 * Aq_l * Cq_l))) / (2.0 * Aq_l)
        xm_l = max(0.08 * h0, min(0.75 * h0, xm_l))
        I_cr = b_mm * (xm_l ** 3) / 3.0 + a_e * as_t * ((h0 - xm_l) ** 2)
        return xm_l, eb_eff * I_cr

    x_m, _ = _slab_cracked_D(Eb1_long, 1.0)
    z_s = max(0.50 * h0, h0 - x_m / 3.0)

    sigma_s_tot = (m_ser * 1e6) / (as_t * z_s)
    sigma_s_long = (m_long * 1e6) / (as_t * z_s)
    psi_s_tot = max(0.20, min(1.0, 1.0 - 0.8 * (M_crc / max(m_ser, 1e-6))))
    psi_s_long = max(0.20, min(1.0, 1.0 - 0.8 * (M_crc / max(m_long, 1e-6)))) if m_long > M_crc else 0.35

    h_bt = min(max(2.0 * a_cov, h_val - x_m), 0.5 * h_val)
    A_bt = b_mm * h_bt
    l_s_raw = 0.5 * (A_bt / as_t) * d_s
    l_s = max(100.0, 10.0 * d_s, min(400.0, 40.0 * d_s, l_s_raw))

    phi_2 = 0.8 if str(rebar_grade).endswith("-T") else 0.5
    phi_3 = 1.0
    a_1 = 1.0 * phi_2 * phi_3 * psi_s_tot * (sigma_s_tot / _ES_MPA) * l_s
    a_2 = 1.0 * phi_2 * phi_3 * psi_s_long * (sigma_s_long / _ES_MPA) * l_s
    a_3 = 1.4 * phi_2 * phi_3 * psi_s_long * (sigma_s_long / _ES_MPA) * l_s

    a_crc_long = max(0.0, a_3)
    a_crc_short = max(0.0, a_1 - a_2 + a_3)

    # Độ cong dài hạn sau nứt theo Công thức (155) TCVN 5574:2018 (§8.2.3)
    _, D1_cr = _slab_cracked_D(Eb1_short, psi_s_tot)
    D1 = min(D_uncr_short, max(0.12 * D_uncr_short, D1_cr))
    c1 = (m_ser * 1e6) / max(D1, 1.0)
    if m_long <= M_crc + 1e-4:
        c2 = (m_long * 1e6) / max(D_uncr_short, 1.0)
        c3 = (m_long * 1e6) / max(D_uncr_long, 1.0)
    else:
        _, D2_cr = _slab_cracked_D(Eb1_short, psi_s_long)
        _, D3_cr = _slab_cracked_D(Eb1_long, psi_s_long)
        D2 = min(D_uncr_short, max(0.12 * D_uncr_short, D2_cr))
        D3 = min(D_uncr_long, max(0.12 * D_uncr_long, D3_cr))
        c2 = (m_long * 1e6) / max(D2, 1.0)
        c3 = (m_long * 1e6) / max(D3, 1.0)
    c_tot = max(c3, c1 - c2 + c3)
    d_eff_nmm2 = min(D_uncr_short, max(0.10 * D_uncr_short, (m_ser * 1e6) / max(c_tot, 1e-12)))

    return {
        "cracked": True,
        "M_ser_kNm_m": round(m_ser, 3),
        "M_crc_kNm_m": M_crc,
        "sigma_s_MPa": round(sigma_s_tot, 1),
        "l_s_mm": round(l_s, 0),
        "psi_s": round(psi_s_tot, 3),
        "a_crc_long_mm": round(a_crc_long, 3),
        "a_crc_short_mm": round(a_crc_short, 3),
        "curv_long_1_mm": c_tot,
        "D_eff_Nmm2": d_eff_nmm2,
        "D_eff_kNm2": round(d_eff_nmm2 / 1e9, 2),
    }


def check_slab_crack_tcvn5574(
    thickness_mm: int,
    concrete_grade: str,
    rebar_grade: str,
    zones: List[Dict[str, Any]],
    gamma_f_avg: float = 1.18,
    long_term_ratio: float = 0.82,
    a_crc_allow_long_mm: float = 0.30,
    a_crc_allow_short_mm: float = 0.40,
) -> Dict[str, Any]:
    """Kiểm tra bề rộng khe nứt a_crc (ngắn hạn & dài hạn) cho các dải mô-men của Bản sàn (TCVN 5574:2018 §8.2.2)."""
    Rb_ser, Rbt_ser, Eb = _get_conc_sls(concrete_grade)
    gf = max(1.05, float(gamma_f_avg or 1.18))
    lt_r = max(0.60, min(0.95, float(long_term_ratio or 0.82)))

    zone_results: Dict[str, Dict[str, Any]] = {}
    worst_long = 0.0
    worst_short = 0.0
    worst_zone = "Chưa nứt"
    m_crc_ref = 0.0

    for z in zones:
        z_name = str(z.get("name", "Dải sàn"))
        m_u = abs(float(z.get("moment_kNm_m", 0.0) or 0.0))
        as_p = float(z.get("As_prov_mm2_m", 0.0) or 0.0)
        d_mm = int(z.get("diameter_mm", 8) or 8)
        a_cov = float(z.get("a_cov_mm", 20.0) or 20.0)
        res = _calc_strip_1m_crack_tcvn5574(
            M_ser_kNm_m=m_u / gf,
            M_long_kNm_m=(m_u / gf) * lt_r,
            h_mm=float(thickness_mm),
            As_mm2_m=as_p,
            diam_mm=d_mm,
            rebar_grade=rebar_grade,
            Rb_ser=Rb_ser,
            Rbt_ser=Rbt_ser,
            Eb=Eb,
            a_cov_mm=a_cov,
        )
        zone_results[z_name] = res
        if m_crc_ref <= 0.0 or (res['M_crc_kNm_m'] > 0.0 and res['M_crc_kNm_m'] < m_crc_ref):
            m_crc_ref = res['M_crc_kNm_m']
        if (res['a_crc_long_mm'], res['a_crc_short_mm']) > (worst_long, worst_short):
            worst_long = res['a_crc_long_mm']
            worst_short = res['a_crc_short_mm']
            worst_zone = z_name if res['cracked'] else 'Chưa nứt'

    crack_ok = (worst_long <= a_crc_allow_long_mm + 1e-4) and (worst_short <= a_crc_allow_short_mm + 1e-4)
    return {
        "M_crc_kNm_m": round(m_crc_ref, 3),
        "a_crc_long_mm": round(worst_long, 3),
        "a_crc_short_mm": round(worst_short, 3),
        "a_crc_allow_long_mm": round(float(a_crc_allow_long_mm), 2),
        "a_crc_allow_short_mm": round(float(a_crc_allow_short_mm), 2),
        "crack_ok": bool(crack_ok),
        "governing_zone": worst_zone,
        "zones": zone_results,
    }


def check_stair_crack_tcvn5574(
    eff_waist_mm: int,
    concrete_grade: str,
    rebar_grade: str,
    M_span_kNm_m: float,
    M_sup_kNm_m: float,
    bot_diam_mm: int,
    bot_as_mm2_m: float,
    top_diam_mm: int,
    top_as_mm2_m: float,
    gamma_f_avg: float = 1.20,
    long_term_ratio: float = 0.80,
    a_cov_mm: float = 21.0,
) -> Dict[str, Any]:
    """Kiểm tra bề rộng khe nứt a_crc (ngắn hạn & dài hạn) cho Bản thang bộ (TCVN 5574:2018 §8.2.2)."""
    return check_slab_crack_tcvn5574(
        thickness_mm=int(eff_waist_mm),
        concrete_grade=concrete_grade,
        rebar_grade=rebar_grade,
        zones=[
            {"name": "Nhịp bản thang", "moment_kNm_m": M_span_kNm_m, "As_prov_mm2_m": bot_as_mm2_m, "diameter_mm": bot_diam_mm, "a_cov_mm": a_cov_mm},
            {"name": "Gối bản thang", "moment_kNm_m": M_sup_kNm_m, "As_prov_mm2_m": top_as_mm2_m, "diameter_mm": top_diam_mm, "a_cov_mm": a_cov_mm},
        ],
        gamma_f_avg=gamma_f_avg,
        long_term_ratio=long_term_ratio,
    )


def check_beam_end_anchorage_tcvn5574(
    info: Any,
    beam_results: List[Dict[str, Any]],
    col_cover_mm: float = 35.0,
) -> List[Dict[str, Any]]:
    """
    Kiểm tra điều kiện neo cốt thép chịu kéo gối dầm vào Cột biên theo TCVN 5574:2018 (Mục 10.3.2 & 10.3.3):
    - Tính chiều dài neo cơ sở l_0,an = (Rs * d) / (4 * eta1 * eta2 * Rbt) và chiều dài neo yêu cầu l_an.
    - Đối chiếu chiều sâu cột dọc phương dầm (h_col theo phương X; b_col theo phương Y) sau khi trừ lớp bảo vệ + đai cột.
    - Cảnh báo khi thanh đường kính lớn (Ø18–Ø25) neo vào cột biên mỏng (VD: 200mm) không đủ đoạn thẳng ngang trước móc 90°.
    """
    import math as _math
    import re as _re
    from config.materials import get_concrete as _get_conc, get_rebar as _get_reb
    from models.project_model import make_beam_full_id as _mk_bid, make_column_axis_id as _mk_cax

    if not beam_results or info is None or not getattr(info, "stories", None):
        return []

    conc = _get_conc(info.materials.concrete_grade)
    reb = _get_reb(info.materials.main_rebar_grade)
    rbt_mpa = max(float(conc.Rbt), 0.5)
    rs_mpa = max(float(reb.Rs), 170.0)
    eta_1 = 1.5 if "240" in str(info.materials.main_rebar_grade) else 2.5

    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    nx_spans = len(info.grid.x_spans_m)
    ny_spans = len(info.grid.y_spans_m)
    story_by_name = {st.name: (idx, st) for idx, st in enumerate(info.stories)}

    # Bản đồ nhanh các dầm lưới đang bật theo từng tầng để nhận diện chính xác đầu gối biên
    beam_lookup: Dict[Tuple[int, str], Any] = {}
    active_spans: Dict[Tuple[int, str, str], set] = {}
    for s_idx, st_cfg in enumerate(info.stories):
        for bm in (st_cfg.beams or []):
            if not getattr(bm, "active", True):
                continue
            b_dir = str(getattr(bm, "direction", "")).upper()
            if b_dir not in ("X", "Y"):
                continue
            full_id = _mk_bid(bm.label, s_idx)
            beam_lookup[(s_idx, full_id)] = bm
            active_spans.setdefault((s_idx, b_dir, str(bm.axis_label)), set()).add(int(bm.span_index))

    def _zone_max_diam(zone: Dict[str, Any]) -> int:
        d_main = int(zone.get("main_diam_mm", 0) or 0)
        d_add = int(zone.get("add_diam_mm", 0) or 0) if int(zone.get("add_count", 0) or 0) > 0 else 0
        return max(d_main, d_add)

    def _max_safe_diam(l_horiz: float) -> int:
        best = 12
        for d_cand in (12, 14, 16, 18, 20, 22, 25):
            r_bond_c = eta_1 * (1.0 if d_cand <= 32 else 0.9) * rbt_mpa
            l0_c = (rs_mpa * d_cand) / (4.0 * max(r_bond_c, 0.5))
            if max(10.0 * d_cand, 0.30 * l0_c) <= l_horiz + 1e-6:
                best = d_cand
        return best

    checks: List[Dict[str, Any]] = []
    for r in beam_results:
        bid = str(r.get("beam_id", "") or "")
        b_type = str(r.get("beam_type", "") or "")
        if "Dầm phụ" in b_type or bid.upper().startswith("DP"):
            continue

        st_name = str(r.get("story_name", "") or "")
        st_pair = story_by_name.get(st_name)
        if st_pair is None:
            continue
        s_idx, st_cfg = st_pair

        end_specs: List[Tuple[str, str, str, Dict[str, Any]]] = []  # (end_lbl, col_ax, beam_dir, zone_dict)
        bm_obj = beam_lookup.get((s_idx, bid))
        if bm_obj is not None:
            b_dir = str(bm_obj.direction).upper()
            ax_l = str(bm_obj.axis_label)
            sp_i = int(bm_obj.span_index)
            act_set = active_spans.get((s_idx, b_dir, ax_l), set())
            if b_dir == "X" and 0 <= sp_i < nx_spans:
                if sp_i == 0 or (sp_i - 1) not in act_set:
                    end_specs.append(("Gối trái", _mk_cax(x_labels[sp_i], ax_l), "X", r.get("top_left") or {}))
                if sp_i == nx_spans - 1 or (sp_i + 1) not in act_set:
                    end_specs.append(("Gối phải", _mk_cax(x_labels[sp_i + 1], ax_l), "X", r.get("top_right") or {}))
            elif b_dir == "Y" and 0 <= sp_i < ny_spans:
                if sp_i == 0 or (sp_i - 1) not in act_set:
                    end_specs.append(("Gối trái", _mk_cax(ax_l, y_labels[sp_i]), "Y", r.get("top_left") or {}))
                if sp_i == ny_spans - 1 or (sp_i + 1) not in act_set:
                    end_specs.append(("Gối phải", _mk_cax(ax_l, y_labels[sp_i + 1]), "Y", r.get("top_right") or {}))
        else:
            m_id = _re.match(r"^(DC|DD)-([^\(]+)\(([^-]+)-([^\)]+)\)", bid)
            if m_id:
                pfx, perp_lbl, lbl_i, lbl_j = m_id.groups()
                if pfx == "DC":
                    if lbl_i == x_labels[0]:
                        end_specs.append(("Gối trái", _mk_cax(lbl_i, perp_lbl), "X", r.get("top_left") or {}))
                    if lbl_j == x_labels[-1]:
                        end_specs.append(("Gối phải", _mk_cax(lbl_j, perp_lbl), "X", r.get("top_right") or {}))
                else:
                    if lbl_i == y_labels[0]:
                        end_specs.append(("Gối trái", _mk_cax(perp_lbl, lbl_i), "Y", r.get("top_left") or {}))
                    if lbl_j == y_labels[-1]:
                        end_specs.append(("Gối phải", _mk_cax(perp_lbl, lbl_j), "Y", r.get("top_right") or {}))

        for end_lbl, col_ax, b_dir, zone in end_specs:
            d_mm = _zone_max_diam(zone)
            if d_mm <= 0:
                continue
            cb_c, ch_c = info.get_column_section_mm(st_cfg, col_ax)
            # Quy ước đồng bộ FEM: khung X lấy chiều cao cột h_canon; khung Y lấy bề rộng cột b_canon
            h_col_dir = int(ch_c if b_dir == "X" else cb_c)
            l_horiz = max(0.0, float(h_col_dir) - float(col_cover_mm))

            eta_2 = 1.0 if d_mm <= 32 else 0.9
            r_bond = eta_1 * eta_2 * rbt_mpa
            l0_an = (rs_mpa * d_mm) / (4.0 * max(r_bond, 0.5))

            as_req = float(zone.get("As_req_mm2", 0.0) or 0.0)
            as_prov = float(zone.get("As_prov_mm2", 0.0) or 0.0)
            as_ratio = min(1.0, max(0.5, as_req / as_prov)) if (as_req > 0 and as_prov > 0) else 1.0
            lan_req = max(0.3 * l0_an, 10.0 * d_mm, 200.0, l0_an * as_ratio)
            lan_req_10 = int(_math.ceil(lan_req / 10.0) * 10)

            l_horiz_min = max(10.0 * d_mm, 0.30 * l0_an)
            straight_ok = l_horiz >= lan_req - 1e-6
            hook_horiz_ok = l_horiz >= l_horiz_min - 1e-6
            hook_leg_mm = 0 if straight_ok else int(_math.ceil(max(12.0 * d_mm, lan_req - l_horiz) / 10.0) * 10)

            d_rec = _max_safe_diam(l_horiz)
            col_min_rec = int(_math.ceil((l_horiz_min + float(col_cover_mm)) / 50.0) * 50)
            if hook_horiz_ok:
                status_txt = "✅ Đạt neo thẳng" if straight_ok else "✅ Đạt (bẻ móc 90°)"
                note_txt = (
                    "Đủ chiều dài neo thẳng trong lõi cột."
                    if straight_ok
                    else f"Bẻ móc 90° xuống cột đoạn đứng ≥ {hook_leg_mm} mm (tổng neo l_an = {lan_req_10} mm)."
                )
            else:
                status_txt = "⚠️ Cột mỏng — Chật neo"
                note_txt = (
                    f"Mặt cột {h_col_dir} mm (l_ngang = {int(l_horiz)} mm < {int(round(l_horiz_min))} mm) quá chật để neo Ø{d_mm} "
                    f"(l_an = {lan_req_10} mm). Khuyến nghị hạ xuống ≤ Ø{d_rec} tăng số thanh, hoặc tăng chiều cột phương {b_dir} lên ≥ {col_min_rec} mm."
                )

            checks.append(
                {
                    "beam_id": bid,
                    "story_name": st_name,
                    "end_label": end_lbl,
                    "col_axis": col_ax,
                    "beam_dir": b_dir,
                    "col_section": f"{cb_c}×{ch_c}",
                    "h_col_dir_mm": h_col_dir,
                    "rebar_diam_mm": d_mm,
                    "rebar_label": str(zone.get("rebar_label", f"Ø{d_mm}")),
                    "l0_an_mm": int(round(l0_an)),
                    "l_an_mm": lan_req_10,
                    "l_horiz_mm": int(round(l_horiz)),
                    "l_horiz_min_mm": int(round(l_horiz_min)),
                    "hook_leg_mm": hook_leg_mm,
                    "straight_ok": straight_ok,
                    "ok": hook_horiz_ok,
                    "d_max_rec_mm": d_rec,
                    "col_min_rec_mm": col_min_rec,
                    "status_label": status_txt,
                    "recommendation": note_txt,
                }
            )

    return checks


# ==============================================================================
# 2. KIỂM TRA CỘT NÉN LỆCH TÂM XIÊN 2 PHƯƠNG (N - Mx - My) & BIỂU ĐỒ TƯƠNG TÁC N-M
# ==============================================================================
def _column_bar_coords(b_mm: float, h_mm: float, rebar_count: int, cover_a: float = 40.0) -> List[Tuple[float, float]]:
    """
    Trả về tọa độ (x_in_b, y_in_h) đối xứng trên chu vi tiết diện cột b × h (mm).
    - x_in_b ∈ [a, b - a] (phương uốn Y).
    - y_in_h ∈ [a, h - a] (phương uốn X).
    """
    cnt = max(4, int(rebar_count))
    ax = min(cover_a, 0.25 * b_mm)
    ay = min(cover_a, 0.25 * h_mm)
    x0, x1 = ax, b_mm - ax
    y0, y1 = ay, h_mm - ay

    pts: List[Tuple[float, float]] = [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]
    rem = cnt - 4
    if rem <= 0:
        return pts

    # Phân bổ số thanh trung gian còn lại ưu tiên cạnh dài trước, giữ đối xứng 2 trục
    n_h_side = 0
    n_b_side = 0
    while rem >= 2:
        if h_mm >= b_mm:
            if n_h_side <= n_b_side + (1 if h_mm > 1.2 * b_mm else 0):
                n_h_side += 1
            else:
                n_b_side += 1
        else:
            if n_b_side <= n_h_side + (1 if b_mm > 1.2 * h_mm else 0):
                n_b_side += 1
            else:
                n_h_side += 1
        rem -= 2

    if n_h_side > 0:
        ys = np.linspace(y0, y1, n_h_side + 2)[1:-1]
        for yv in ys:
            pts.append((x0, float(yv)))
            pts.append((x1, float(yv)))
    if n_b_side > 0:
        xs = np.linspace(x0, x1, n_b_side + 2)[1:-1]
        for xv in xs:
            pts.append((float(xv), y0))
            pts.append((float(xv), y1))
    return pts


def _compute_uniaxial_nm_curve(
    width_mm: float,
    depth_mm: float,
    bar_depths_mm: List[float],
    bar_area_each_mm2: float,
    Rb: float,
    Rs: float,
    Rsc: float,
) -> Tuple[List[float], List[float], float, float]:
    """
    Dựng đường cong tương tác N - M (đơn vị: M_kNm, N_kN) bằng phương pháp tương thích biến dạng
    TCVN 5574:2018 (ε_b2 = 0.0035, khối ứng suất chữ nhật tương đương ω = 0.80, Es = 200,000 MPa).
    """
    eps_cu = 0.0035
    omega = 0.80
    as_tot = len(bar_depths_mm) * bar_area_each_mm2

    N_u0 = round((Rb * width_mm * depth_mm + Rsc * as_tot) / 1000.0, 2)
    N_t0 = round((-Rs * as_tot) / 1000.0, 2)

    m_pts: List[float] = [0.0]
    n_pts: List[float] = [N_u0]

    # Quét chiều cao trục trung hòa x từ lớn (nén lệch tâm bé) về nhỏ (uốn thuần & kéo lệch tâm)
    x_ratios = np.concatenate(
        [
            np.geomspace(2.8, 0.35, 36),
            np.linspace(0.34, 0.04, 24),
        ]
    )

    for xr in x_ratios:
        x = float(xr) * depth_mm
        x_eff = min(omega * x, depth_mm)
        N_c = Rb * width_mm * x_eff
        M_c = N_c * (0.5 * depth_mm - 0.5 * x_eff)

        N_s = 0.0
        M_s = 0.0
        for y_bar in bar_depths_mm:
            eps_s = eps_cu * (x - y_bar) / max(x, 1e-6)
            sig_s = max(-Rs, min(Rsc, _ES_MPA * eps_s))
            f_s = bar_area_each_mm2 * sig_s
            N_s += f_s
            M_s += f_s * (0.5 * depth_mm - y_bar)

        n_kN = (N_c + N_s) / 1000.0
        m_kNm = max(0.0, (M_c + M_s) / 1e6)
        n_pts.append(round(n_kN, 2))
        m_pts.append(round(m_kNm, 2))

    m_pts.append(0.0)
    n_pts.append(N_t0)
    return m_pts, n_pts, N_u0, N_t0


def _interp_mu_at_n(m_pts: List[float], n_pts: List[float], N_target: float) -> float:
    """Nội suy khả năng chịu uốn M_u(N_target) dọc đường cong tương tác N-M."""
    if not m_pts or len(m_pts) < 2:
        return 0.0
    if N_target > max(n_pts) + 1e-3 or N_target < min(n_pts) - 1e-3:
        return 0.0

    best_m = 0.0
    for i in range(len(n_pts) - 1):
        n1, n2 = n_pts[i], n_pts[i + 1]
        m1, m2 = m_pts[i], m_pts[i + 1]
        if (n1 >= N_target >= n2) or (n2 >= N_target >= n1):
            if abs(n1 - n2) <= 1e-6:
                m_val = max(m1, m2)
            else:
                t = (N_target - n1) / (n2 - n1)
                m_val = m1 + t * (m2 - m1)
            best_m = max(best_m, m_val)
    return round(best_m, 2)


def check_column_biaxial_tcvn5574(
    col_rec: Dict[str, Any],
    concrete_grade: str,
    main_rebar_grade: str,
) -> Dict[str, Any]:
    """
    Kiểm tra cột BTCT chịu nén lệch tâm xiên 2 phương (N - Mx - My) theo TCVN 5574:2018 & công thức Bresler:
    - Tính đường cong tương tác N-Mx và N-My từ đúng bố trí thép dọc cột.
    - Tính ĐỘC LẬP hệ số uốn dọc η_x (theo cạnh h) và η_y (theo cạnh b) theo §8.1.2.4.4 TCVN 5574:2018.
    - Kiểm tra hệ số sử dụng xiên D/C = [(Mx_tt / Mux)^α + (My_tt / Muy)^α]^(1/α) <= 1.0.
    """
    mat = _get_mat_params(concrete_grade, main_rebar_grade)
    Rb, Rs, Rsc = mat["Rb"], mat["Rs"], mat["Rsc"]
    _, _, Eb = _get_conc_sls(concrete_grade)

    b_mm = float(col_rec.get("b_mm", 220))
    h_mm = float(col_rec.get("h_mm", 300))
    H_m = max(2.2, float(col_rec.get("height_m", 3.4) or 3.4))
    cnt = max(4, int(col_rec.get("rebar_count", 4)))
    d_mm = int(col_rec.get("rebar_diam_mm", 16))
    a_each = bar_area_mm2(1, d_mm)
    as_tot = cnt * a_each

    # Giữ nguyên dấu lực dọc (N_d < 0 là cột chịu kéo/nhổ lệch tâm)
    N_d = float(col_rec.get("N_design_kN", 0.0) or 0.0)
    Mx_raw = abs(float(col_rec.get("Mx_max_kNm", col_rec.get("M_design_kNm", 0.0)) or 0.0))
    My_raw = abs(float(col_rec.get("My_max_kNm", 0.0) or 0.0))
    eta_rec = max(1.0, float(col_rec.get("eta_factor", 1.0) or 1.0))
    psi_len = max(0.7, min(1.5, float(col_rec.get("psi_length_factor", 0.8) or 0.8)))
    l0_mm = psi_len * H_m * 1000.0

    pts = _column_bar_coords(b_mm, h_mm, cnt, cover_a=40.0)

    def _calc_eta_dir(m_kNm: float, b_w: float, h_d: float, bar_depths: List[float]) -> float:
        lam = l0_mm / max(0.288 * h_d, 1.0)
        if lam <= 14.0 or N_d <= 1e-3:
            return 1.0
        ea_d = max(l0_mm / 600.0, h_d / 30.0, 10.0)
        e0_d = max((m_kNm * 1e6) / max(N_d * 1e3, 1.0), ea_d)
        delta_e_min = max(0.15, 0.5 - 0.01 * (l0_mm / max(h_d, 1.0)) - 0.01 * Rb)
        delta_e = max(delta_e_min, min(1.5, e0_d / h_d))
        phi_l = 1.5  # Đồng bộ với column_design._calc_eta_factor (TCVN 5574:2018 §8.1.2.4.3)
        kb = 0.15 / (phi_l * (0.3 + delta_e))
        I_c = b_w * (h_d ** 3) / 12.0
        I_s = sum(a_each * ((y_i - 0.5 * h_d) ** 2) for y_i in bar_depths)
        D_st = kb * Eb * I_c + 0.7 * _ES_MPA * I_s
        N_cr_kN = (math.pi ** 2 * D_st) / (l0_mm ** 2) / 1000.0
        if N_d >= 0.85 * N_cr_kN:
            return 9.99
        return round(max(1.0, 1.0 / (1.0 - N_d / N_cr_kN)), 3)

    gov_dir_str = str(col_rec.get("governing_dir", ""))
    gov_is_x = "Phương X" in gov_dir_str
    gov_is_y = "Phương Y" in gov_dir_str
    eta_x = max(_calc_eta_dir(Mx_raw, b_mm, h_mm, [p[1] for p in pts]), eta_rec if gov_is_x else 1.0)
    eta_y = max(_calc_eta_dir(My_raw, h_mm, b_mm, [p[0] for p in pts]), eta_rec if gov_is_y else 1.0)

    # Độ lệch tâm ngẫu nhiên độc lập 2 phương (TCVN 5574:2018 §8.1.2.4)
    ea_x_m = max(H_m / 600.0, (h_mm / 1000.0) / 30.0, 0.010)
    ea_y_m = max(H_m / 600.0, (b_mm / 1000.0) / 30.0, 0.010)
    Mx_design = round(eta_x * max(Mx_raw, abs(N_d) * ea_x_m), 2)
    My_design = round(eta_y * max(My_raw, abs(N_d) * ea_y_m), 2)
    mx_curve, nx_curve, N_u0, N_t0 = _compute_uniaxial_nm_curve(
        width_mm=b_mm,
        depth_mm=h_mm,
        bar_depths_mm=[p[1] for p in pts],
        bar_area_each_mm2=a_each,
        Rb=Rb,
        Rs=Rs,
        Rsc=Rsc,
    )
    my_curve, ny_curve, _, _ = _compute_uniaxial_nm_curve(
        width_mm=h_mm,
        depth_mm=b_mm,
        bar_depths_mm=[p[0] for p in pts],
        bar_area_each_mm2=a_each,
        Rb=Rb,
        Rs=Rs,
        Rsc=Rsc,
    )

    Mux_N = _interp_mu_at_n(mx_curve, nx_curve, N_d)
    Muy_N = _interp_mu_at_n(my_curve, ny_curve, N_d)
    nu_axial = round((max(0.0, N_d) * 1000.0) / max(Rb * b_mm * h_mm, 1.0), 3)
    n_ratio = max(0.0, N_d) / max(N_u0, 1.0)

    alpha_b = round(max(1.15, min(1.55, 1.0 + 0.6 * n_ratio)), 2)

    rx = Mx_design / max(Mux_N, 1e-3) if Mux_N > 1e-3 else (9.99 if Mx_design > 0.05 else 0.0)
    ry = My_design / max(Muy_N, 1e-3) if Muy_N > 1e-3 else (9.99 if My_design > 0.05 else 0.0)

    buckling_fail = (eta_x >= 9.0) or (eta_y >= 9.0)
    if N_d > N_u0:
        dc_bresler = round(N_d / max(N_u0, 1.0), 3)
    elif N_d < N_t0:
        dc_bresler = round(abs(N_d) / max(abs(N_t0), 1.0), 3)
    elif buckling_fail:
        dc_bresler = 9.99
    else:
        dc_bresler = round(((rx ** alpha_b) + (ry ** alpha_b)) ** (1.0 / alpha_b), 3)
    dc_linear = round(rx + ry, 3)

    ok_biaxial = (not buckling_fail) and (N_t0 - 1e-4 <= N_d <= N_u0 + 1e-4) and (dc_bresler <= 1.0 + 1e-4)
    seismic_nu_ok = nu_axial <= 0.65 + 1e-4

    memo_lines = [
        f"**Thuyết minh kiểm tra Cột nén lệch tâm xiên 2 phương ($N - M_x - M_y$) — Cột `{col_rec.get('col_id', '')}` ({int(b_mm)}×{int(h_mm)} mm, {cnt}Ø{d_mm})**",
        f"1. **Vật liệu & Cốt thép thực tế:** {concrete_grade} ($R_b = {Rb}\\text{{ MPa}}$), {main_rebar_grade} ($R_s = {Rs}\\text{{ MPa}}, R_{{sc}} = {Rsc}\\text{{ MPa}}$); bố trí **{cnt}Ø{d_mm}** ($A_{{s,\\text{{tổng}}}} = {as_tot:.1f}\\text{{ mm}}^2$, $N_{{u0}} = {N_u0:,.1f}\\text{{ kN}}$).",
        f"2. **Nội lực thiết kế đồng thời 2 phương (kể $e_a$ và uốn dọc độc lập $\\eta_x = {eta_x:.3f}, \\eta_y = {eta_y:.3f}$):**",
        f"   - Lực nén dọc $N_d = {N_d:.1f}\\text{{ kN}}$ ($N_d / N_{{u0}} = {n_ratio:.2f}$, hệ số nén quy đổi $\\nu = \\frac{{N_d}}{{R_b b h}} = {nu_axial:.3f}$ {'≤ 0.65 — Đạt độ dẻo DCM' if seismic_nu_ok else '> 0.65 — Nén cao'}).",
        f"   - Phương X (uốn theo $h={int(h_mm)}$ mm, $\\eta_x={eta_x:.3f}$): $M_{{x,tt}} = \\eta_x \\cdot \\max(M_x, N_d e_{{ax}}) = {Mx_design:.2f}\\text{{ kN·m}}$ vs $M_{{ux}}(N_d) = {Mux_N:.2f}\\text{{ kN·m}}$ ($r_x = {rx:.3f}$).",
        f"   - Phương Y (uốn theo $b={int(b_mm)}$ mm, $\\eta_y={eta_y:.3f}$): $M_{{y,tt}} = \\eta_y \\cdot \\max(M_y, N_d e_{{ay}}) = {My_design:.2f}\\text{{ kN·m}}$ vs $M_{{uy}}(N_d) = {Muy_N:.2f}\\text{{ kN·m}}$ ($r_y = {ry:.3f}$).",
        f"3. **Kiểm tra tương tác lệch tâm xiên 2 phương (Bresler / TCVN 5574:2018 §8.1.2.6, $\\alpha_b = {alpha_b}$):**",
        f"   - $D/C_{{\\text{{xiên}}}} = \\left[\\left(\\frac{{{Mx_design:.2f}}}{{{max(Mux_N, 0.01):.2f}}}\\right)^{{{alpha_b}}} + \\left(\\frac{{{My_design:.2f}}}{{{max(Muy_N, 0.01):.2f}}}\\right)^{{{alpha_b}}}\\right]^{{1/{alpha_b}}} = \\mathbf{{{dc_bresler:.3f}}} {'\\le' if ok_biaxial else '>'} 1.00$ "
        f"(tổng tuyến tính $r_x + r_y = {dc_linear:.3f}$) $\\Rightarrow$ **{'✅ ĐẠT LỆCH TÂM XIÊN' if ok_biaxial else '❌ KHÔNG ĐẠT — CẦN TĂNG THÉP HOẶC TIẾT DIỆN CỘT'}**.",
    ]

    return {
        "col_id": col_rec.get("col_id", ""),
        "story_name": col_rec.get("story_name", ""),
        "section": f"{int(b_mm)}×{int(h_mm)}",
        "rebar_label": f"{cnt}Ø{d_mm}",
        "N_d_kN": round(N_d, 1),
        "N_u0_kN": N_u0,
        "N_t0_kN": N_t0,
        "N_nu065_kN": round(0.65 * Rb * b_mm * h_mm / 1000.0, 1),
        "nu_axial": nu_axial,
        "eta_x": eta_x,
        "eta_y": eta_y,
        "Mx_design_kNm": Mx_design,
        "My_design_kNm": My_design,
        "Mux_N_kNm": Mux_N,
        "Muy_N_kNm": Muy_N,
        "rx": round(rx, 3),
        "ry": round(ry, 3),
        "alpha_b": alpha_b,
        "dc_bresler": dc_bresler,
        "dc_linear": dc_linear,
        "ok": ok_biaxial,
        "status_label": "✅ ĐẠT" if ok_biaxial else "❌ KHÔNG ĐẠT",
        "mx_curve": mx_curve,
        "nx_curve": nx_curve,
        "my_curve": my_curve,
        "ny_curve": ny_curve,
        "memo_md": "\n".join(memo_lines),
    }



def plot_column_nm_interaction_2d(
    biaxial_res: Dict[str, Any],
    dark_bg: bool = True,
) -> go.Figure:
    """Vẽ cặp Biểu đồ tương tác N - Mx và N - My của Cột BTCT kèm điểm nội lực thiết kế & ngưỡng ν = 0.65."""
    bg_c = "#0B1120" if dark_bg else "#FFFFFF"
    plot_c = "#0F172A" if dark_bg else "#F8FAFC"
    txt_c = "#F8FAFC" if dark_bg else "#0F172A"
    grid_c = "#1E293B" if dark_bg else "#E2E8F0"
    curve_x_c = "#38BDF8" if dark_bg else "#1D4ED8"
    curve_y_c = "#4ADE80" if dark_bg else "#15803D"
    pt_c = "#22C55E" if biaxial_res["ok"] else "#EF4444"
    nu_c = "#F59E0B"

    fig = make_subplots(
        rows=1,
        cols=2,
        shared_yaxes=True,
        horizontal_spacing=0.08,
        subplot_titles=(
            f"Tương tác N – Mx (uốn phương h) | Mux(N)={biaxial_res['Mux_N_kNm']:.1f} kNm",
            f"Tương tác N – My (uốn phương b) | Muy(N)={biaxial_res['Muy_N_kNm']:.1f} kNm",
        ),
    )

    # Subplot 1: N - Mx
    fig.add_trace(
        go.Scatter(
            x=biaxial_res["mx_curve"],
            y=biaxial_res["nx_curve"],
            mode="lines",
            fill="tozerox",
            fillcolor="rgba(56, 189, 248, 0.14)",
            line=dict(color=curve_x_c, width=2.6),
            name="Đường cong sức kháng N–Mx",
            hovertemplate="Mx = %{x:.1f} kNm<br>N = %{y:.1f} kN<extra></extra>",
        ),
        row=1,
        col=1,
    )
    fig.add_trace(
        go.Scatter(
            x=[biaxial_res["Mx_design_kNm"]],
            y=[biaxial_res["N_d_kN"]],
            mode="markers+text",
            marker=dict(size=12, color=pt_c, symbol="diamond", line=dict(color="#FFFFFF", width=1.6)),
            text=[f"({biaxial_res['Mx_design_kNm']:.1f}, {biaxial_res['N_d_kN']:.0f})"],
            textposition="top right",
            textfont=dict(size=10, color=pt_c),
            name=f"Điểm thiết kế (D/C xiên = {biaxial_res['dc_bresler']:.2f})",
        ),
        row=1,
        col=1,
    )

    # Subplot 2: N - My
    fig.add_trace(
        go.Scatter(
            x=biaxial_res["my_curve"],
            y=biaxial_res["ny_curve"],
            mode="lines",
            fill="tozerox",
            fillcolor="rgba(74, 222, 128, 0.14)",
            line=dict(color=curve_y_c, width=2.6),
            name="Đường cong sức kháng N–My",
            hovertemplate="My = %{x:.1f} kNm<br>N = %{y:.1f} kN<extra></extra>",
        ),
        row=1,
        col=2,
    )
    fig.add_trace(
        go.Scatter(
            x=[biaxial_res["My_design_kNm"]],
            y=[biaxial_res["N_d_kN"]],
            mode="markers+text",
            marker=dict(size=12, color=pt_c, symbol="diamond", line=dict(color="#FFFFFF", width=1.6)),
            text=[f"({biaxial_res['My_design_kNm']:.1f}, {biaxial_res['N_d_kN']:.0f})"],
            textposition="top right",
            textfont=dict(size=10, color=pt_c),
            showlegend=False,
        ),
        row=1,
        col=2,
    )

    # Đường giới hạn nén dọc kháng chấn ν = 0.65 (TCVN 9386-1:2025)
    n_065 = biaxial_res["N_nu065_kN"]
    for col_i in (1, 2):
        fig.add_hline(
            y=n_065,
            line_dash="dash",
            line_color=nu_c,
            line_width=1.4,
            annotation_text=f"ν=0.65 ({n_065:.0f} kN)" if col_i == 1 else "",
            annotation_font=dict(size=9.5, color=nu_c),
            row=1,
            col=col_i,
        )
        fig.add_hline(y=0.0, line_color=grid_c, line_width=1.0, row=1, col=col_i)

    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=(
                f"Biểu đồ Tương tác N–M Cột {biaxial_res['col_id']} ({biaxial_res['section']} mm, {biaxial_res['rebar_label']}) — "
                f"D/C xiên = {biaxial_res['dc_bresler']:.3f} ({biaxial_res['status_label']})"
            ),
            font=dict(size=13.5, color=txt_c),
            x=0.02,
        ),
        paper_bgcolor=bg_c,
        plot_bgcolor=plot_c,
        font=dict(color=txt_c, size=11),
        height=430,
        margin=dict(l=46, r=24, t=64, b=46),
        legend=dict(orientation="h", yanchor="bottom", y=-0.20, xanchor="center", x=0.5, font=dict(size=10.5, color=txt_c)),
    )
    fig.update_xaxes(title_text="Mx (kN·m)", gridcolor=grid_c, zerolinecolor=grid_c, row=1, col=1)
    fig.update_xaxes(title_text="My (kN·m)", gridcolor=grid_c, zerolinecolor=grid_c, row=1, col=2)
    fig.update_yaxes(title_text="Lực dọc N (kN, nén > 0)", gridcolor=grid_c, zerolinecolor=grid_c, row=1, col=1)
    fig.update_yaxes(gridcolor=grid_c, zerolinecolor=grid_c, row=1, col=2)
    for ann in fig.layout.annotations:
        if ann.font and ann.font.color is None:
            ann.font.color = txt_c
    return fig
