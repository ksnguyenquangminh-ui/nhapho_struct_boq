"""Kiểm tra TTGH2 (khe nứt & độ võng dài hạn) cho Dầm, Sàn và Cầu thang theo TCVN 5574:2018."""

import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from core.design.rebar_user_check import _get_mat_params, bar_area_mm2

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
    - Độ võng dài hạn f <= [f] = L / 250 (dầm thường/vượt nhịp dùng nhịp thực effective_span_m)
      và [f] = 2·L_cs / 250 (dầm công-xôn theo Phụ lục G — TCVN 2737:2023).
    """
    Rb_ser, Rbt_ser, Eb = _get_conc_sls(concrete_grade)
    b_mm = float(beam_rec.get("b_mm", 200))
    h_mm = float(beam_rec.get("h_mm", 400))
    is_cant = bool(beam_rec.get("is_cantilever", False)) or (
        str(beam_rec.get("topology_role", "") or "").strip().lower() == "cantilever"
    )
    raw_span_m = float(beam_rec.get("span_m", 0.0) or 0.0)
    eff_span_m = float(beam_rec.get("effective_span_m", 0.0) or 0.0)
    is_bridging = (not is_cant) and (eff_span_m > raw_span_m + 1e-4)
    if is_cant:
        L_m = max(0.3, eff_span_m if eff_span_m > 1e-4 else (raw_span_m if raw_span_m > 1e-4 else 1.5))
    else:
        L_m = max(1.0, max(raw_span_m, eff_span_m) if (raw_span_m > 1e-4 or eff_span_m > 1e-4) else 4.0)
    L_mm = L_m * 1000.0
    is_cont = bool(beam_rec.get("is_continuous", False)) and (not is_cant)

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

    # Độ võng dài hạn f theo tích phân độ cong (TCVN 5574:2018 §8.2.3.1 & TCVN 2737:2023 Phụ lục G)
    if is_cant:
        # Dầm công-xôn: võng chi phối bởi độ cong gối ngàm (s_m = 1/4 = 0.25 cho tải phân bố đều);
        # nhịp tính toán cho độ võng giới hạn lấy 2·L_cs theo TCVN 2737:2023 Phụ lục G (Bảng G.1).
        s_coeff = 0.25
        curv_eff = max(sup_res["curv_long_1_mm"], 0.35 * mid_res["curv_long_1_mm"])
        f_long_mm = round(s_coeff * (L_mm ** 2) * curv_eff, 2)
        f_allow_mm = round((2.0 * L_mm) / 250.0, 2)
        scheme_label = "Dầm công-xôn"
        f_allow_formula = "2L_cs/250"
        d_eff_display = sup_res["D_eff_kNm2"]
        span_sym = "L_{cs}"
    else:
        # Với dầm liên tục hoặc dầm có mô-men âm 2 gối đáng kể -> giảm hệ số võng từ 5/48 xuống 1/12 (0.083)
        s_coeff = (1.0 / 12.0) if is_cont else ((1.0 / 10.5) if (m_tl_u > 0.3 * m_mid_u and m_tr_u > 0.3 * m_mid_u) else (5.0 / 48.0))
        # Độ cong hiệu dụng giữa nhịp xét thêm ảnh hưởng giảm độ cứng ở gối nếu gối nứt mạnh
        curv_eff = max(mid_res["curv_long_1_mm"], 0.45 * sup_res["curv_long_1_mm"])
        f_long_mm = round(s_coeff * (L_mm ** 2) * curv_eff, 2)
        f_allow_mm = round(L_mm / 250.0, 2)  # Giới hạn chống nứt tường ngăn (Phụ lục G — TCVN 2737:2023)
        scheme_label = "Dầm liên tục" if is_cont else ("Dầm vượt nhịp" if is_bridging else "Dầm đơn")
        f_allow_formula = "L/250"
        d_eff_display = mid_res["D_eff_kNm2"]
        span_sym = "L_{eff}" if is_bridging else "L"

    a_long_max = max(mid_res["a_crc_long_mm"], sup_res["a_crc_long_mm"])
    a_short_max = max(mid_res["a_crc_short_mm"], sup_res["a_crc_short_mm"])
    crack_ok = (a_long_max <= 0.30 + 1e-4) and (a_short_max <= 0.40 + 1e-4)
    defl_ok = f_long_mm <= f_allow_mm + 1e-4
    overall_ok = crack_ok and defl_ok

    memo_lines = [
        f"**Thuyết minh kiểm tra TTGH2 (Nứt & Võng dài hạn) — Dầm `{beam_rec.get('beam_id', '')}` ({int(b_mm)}×{int(h_mm)} mm, ${span_sym} = {L_m:.2f}\\text{{ m}}$)**",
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
        f"Sơ đồ **{scheme_label}** ($s_m = {s_coeff:.4f}$), độ cứng uốn dài hạn hiệu dụng $D_{{eff}} = {d_eff_display:,.1f}\\text{{ kN·m}}^2$ "
        f"$\\Rightarrow f = {f_long_mm:.2f}\\text{{ mm}} {'\\le' if defl_ok else '>'} [f] = {f_allow_formula} = {f_allow_mm:.2f}\\text{{ mm}}$ "
        f"$\\Rightarrow$ **{'✅ ĐẠT TTGH2' if overall_ok else '❌ KHÔNG ĐẠT TTGH2 (nên tăng chiều cao h hoặc tăng thép)'}**.",
    ]

    return {
        "beam_id": beam_rec.get("beam_id", ""),
        "story_name": beam_rec.get("story_name", ""),
        "L_m": round(L_m, 3),
        "effective_span_m": round(L_m, 3),
        "is_cantilever": is_cant,
        "f_allow_formula": f_allow_formula,
        "section": f"{int(b_mm)}×{int(h_mm)}",
        "mid": mid_res,
        "sup": sup_res,
        "sup_name": sup_name,
        "a_crc_long_max_mm": round(a_long_max, 3),
        "a_crc_short_max_mm": round(a_short_max, 3),
        "a_crc_allow_long_mm": 0.30,
        "a_crc_allow_short_mm": 0.40,
        "f_long_mm": f_long_mm,
        "f_total_mm": f_long_mm,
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

