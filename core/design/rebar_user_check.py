"""
Lõi kiểm tra lại cốt thép theo TCVN 5574:2018 khi người dùng tự chọn thép
(Sàn, Dầm, Cột, Móng, Cầu thang) & cơ chế lưu/khôi phục phương án mặc định hệ thống.
"""

import copy
import math
import re
from typing import Any, Dict, List, Optional, Tuple

from core.design.rebar_spacing_check import check_beam_rebar_layout_tcvn, check_column_rebar_layout_tcvn

_CONCRETE_FALLBACK: Dict[str, Tuple[float, float]] = {
    "B15": (8.5, 0.75),
    "B20": (11.5, 0.90),
    "B25": (14.5, 1.05),
    "B30": (17.0, 1.15),
    "B35": (19.5, 1.30),
    "B40": (22.0, 1.40),
}

_REBAR_FALLBACK: Dict[str, Tuple[float, float, float, float]] = {
    "CB240-T": (210.0, 210.0, 170.0, 0.615),
    "CB300-T": (260.0, 260.0, 210.0, 0.583),
    "CB300-V": (260.0, 260.0, 210.0, 0.583),
    "CB400-V": (350.0, 350.0, 280.0, 0.533),
    "CB500-V": (435.0, 400.0, 300.0, 0.493),
}

STANDARD_BAR_DIAMS = [6, 8, 10, 12, 14, 16, 18, 20, 22, 25]
SLAB_BAR_DIAMS = [8, 10, 12, 14]
STIRRUP_DIAMS = [6, 8, 10]
STANDARD_SPACINGS_MM = [100, 120, 125, 150, 175, 200, 250]


def _get_mat_params(concrete_grade: str, rebar_grade: str, stirrup_grade: str = "CB240-T") -> Dict[str, float]:
    """Lấy Rb, Rbt, Rs, Rsc, Rsw, xi_R từ config dự án (có fallback chuẩn TCVN 5574:2018)."""
    Rb, Rbt = _CONCRETE_FALLBACK.get(concrete_grade, (14.5, 1.05))
    Rs, Rsc, Rsw_main, xi_R = _REBAR_FALLBACK.get(rebar_grade, (350.0, 350.0, 280.0, 0.533))
    _, _, Rsw, _ = _REBAR_FALLBACK.get(stirrup_grade, (210.0, 210.0, 170.0, 0.615))

    for mod_path in ("config.material_standards", "config.materials"):
        try:
            mod = __import__(mod_path, fromlist=["get_concrete", "get_rebar", "calc_xi_R"])
            c_obj = mod.get_concrete(concrete_grade)
            r_obj = mod.get_rebar(rebar_grade)
            st_obj = mod.get_rebar(stirrup_grade)
            Rb, Rbt = float(c_obj.Rb), float(c_obj.Rbt)
            Rs, Rsc = float(r_obj.Rs), float(r_obj.Rsc)
            Rsw = float(st_obj.Rsw)
            if hasattr(mod, "calc_xi_R"):
                xi_R = float(mod.calc_xi_R(rebar_grade))
            break
        except Exception:
            continue

    alpha_R = round(xi_R * (1.0 - 0.5 * xi_R), 4)
    return {
        "Rb": Rb,
        "Rbt": Rbt,
        "Rs": Rs,
        "Rsc": Rsc,
        "Rsw": Rsw,
        "xi_R": xi_R,
        "alpha_R": alpha_R,
    }


def bar_area_mm2(count: int, diam_mm: int) -> float:
    return round(max(0, int(count)) * math.pi * (int(diam_mm) ** 2) / 4.0, 1)


def mesh_area_mm2_per_m(diam_mm: int, spacing_mm: int) -> float:
    s = max(50, int(spacing_mm))
    return round((1000.0 / s) * math.pi * (int(diam_mm) ** 2) / 4.0, 1)


def parse_mesh_label(label: str, default_d: int = 10, default_s: int = 150) -> Tuple[int, int]:
    """Đọc nhãn dạng 'Ø10a150' hoặc 'd10@150' -> (10, 150)."""
    m = re.search(r"(\d+)\s*[a@]\s*(\d+)", str(label or ""), flags=re.IGNORECASE)
    if m:
        return int(m.group(1)), int(m.group(2))
    return default_d, default_s


def parse_stirrup_label(label: str, default_d: int = 8, default_s1: int = 100, default_s2: int = 200) -> Tuple[int, int, int]:
    """Đọc nhãn đai dạng 'Ø8a100/200' hoặc 'Ø8a150' -> (d, s_sup, s_mid)."""
    txt = str(label or "")
    m2 = re.search(r"(\d+)\s*[a@]\s*(\d+)\s*/\s*(\d+)", txt, flags=re.IGNORECASE)
    if m2:
        return int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
    m1 = re.search(r"(\d+)\s*[a@]\s*(\d+)", txt, flags=re.IGNORECASE)
    if m1:
        s = int(m1.group(2))
        return int(m1.group(1)), s, s
    return default_d, default_s1, default_s2


def parse_bars_label(label: str, default_n: int = 2, default_d: int = 16) -> Tuple[int, int, int, int]:
    """Tach (n1, d1, n2, d2) tu nhan kieu '2Ø16 + 2Ø16' hoac '4Ø18'."""
    matches = re.findall(r"(\d+)\s*[ØøΦφϕdD]\s*(\d+)", str(label or ""))
    if len(matches) >= 2:
        return int(matches[0][0]), int(matches[0][1]), int(matches[1][0]), int(matches[1][1])
    if len(matches) == 1:
        return int(matches[0][0]), int(matches[0][1]), 0, 0
    return int(default_n), int(default_d), 0, 0


def format_beam_bars_label(main_cnt: int, main_d: int, add_cnt: int = 0, add_d: int = 0) -> str:
    base = f"{int(main_cnt)}Ø{int(main_d)}"
    if int(add_cnt) > 0 and int(add_d) > 0:
        return f"{base} + {int(add_cnt)}Ø{int(add_d)}"
    return base


def _calc_flexural_capacity_kNm(As_mm2: float, b_mm: float, h0_mm: float, Rb: float, Rs: float, xi_R: float) -> Tuple[float, float, bool]:
    """Tính mô-men chịu uốn giới hạn Mu (kNm), xi = x/h0 và cờ phá hoại dẻo (xi <= xi_R)."""
    if As_mm2 <= 0 or b_mm <= 0 or h0_mm <= 0:
        return 0.0, 0.0, False
    x = (Rs * As_mm2) / (Rb * b_mm)
    xi = x / h0_mm
    is_ductile = xi <= xi_R + 1e-4
    x_eff = min(x, xi_R * h0_mm)
    Mu_Nmm = Rb * b_mm * x_eff * (h0_mm - 0.5 * x_eff)
    return round(Mu_Nmm / 1e6, 2), round(xi, 3), is_ductile


def ensure_auto_backup(record: Dict[str, Any]) -> None:
    """Lưu nguyên trạng kết quả mặc định của hệ thống vào '_auto_default' trước khi người dùng sửa."""
    if "_auto_default" not in record:
        snap = {k: copy.deepcopy(v) for k, v in record.items() if k not in ("_auto_default", "user_check_report")}
        record["_auto_default"] = snap


def restore_auto_default(record: Dict[str, Any]) -> bool:
    """Khôi phục cấu kiện về đúng kết quả cốt thép mặc định ban đầu do hệ thống tự tính."""
    backup = record.get("_auto_default")
    if not isinstance(backup, dict):
        record["rebar_source"] = "🤖 Mặc định"
        record.pop("user_check_report", None)
        return False
    snap = copy.deepcopy(backup)
    record.clear()
    record.update(snap)
    record["rebar_source"] = "🤖 Mặc định"
    return True


def is_user_overridden(record: Dict[str, Any]) -> bool:
    return str(record.get("rebar_source", "")).startswith("✍️")


# ==============================================================================
# 1. KIỂM TRA LẠI CỐT THÉP BẢN SÀN
# ==============================================================================
def apply_user_slab_override(
    record: Dict[str, Any],
    zones_choice: Dict[str, Tuple[int, int]],
    concrete_grade: str,
    rebar_grade: str,
) -> Dict[str, Any]:
    """
    zones_choice: {"bot_short": (d, s), "bot_long": (d, s), "top_short": (d, s), "top_long": (d, s)}.
    Cập nhật trực tiếp vào record và trả về báo cáo kiểm tra chi tiết theo TCVN 5574:2018.
    """
    ensure_auto_backup(record)
    mat = _get_mat_params(concrete_grade, rebar_grade)
    h_mm = float(record.get("thickness_mm", 120))
    b_mm = 1000.0
    mu_min_pct = 0.10

    zone_names = {
        "bot_short": "Thép dưới phương ngắn (L1)",
        "bot_long": "Thép dưới phương dài (L2)",
        "top_short": "Thép mũ gối phương ngắn (L1)",
        "top_long": "Thép mũ gối phương dài (L2)",
    }

    checks: List[Dict[str, Any]] = []
    all_ok = True

    for z_key, (d_mm, s_mm) in zones_choice.items():
        z_dict = record.get(z_key)
        if not isinstance(z_dict, dict):
            continue
        d_i = int(d_mm)
        s_i = int(s_mm)
        as_prov = mesh_area_mm2_per_m(d_i, s_i)
        as_req = float(z_dict.get("As_req_mm2_m", z_dict.get("As_req_mm2", 0.0)) or 0.0)
        m_des = abs(float(z_dict.get("M_kNm", z_dict.get("moment_kNm", 0.0)) or 0.0))

        # Chiều cao làm việc lớp 1 (phương ngắn) và lớp 2 (phương dài)
        a_cov = (20.0 + d_i / 2.0) if "short" in z_key else (20.0 + d_i * 1.5)
        h0 = max(45.0, h_mm - a_cov)
        mu_cap, xi, ductile = _calc_flexural_capacity_kNm(as_prov, b_mm, h0, mat["Rb"], mat["Rs"], mat["xi_R"])
        mu_pct = round(100.0 * as_prov / (b_mm * h0), 3)

        issues: List[str] = []
        if as_prov + 1e-3 < as_req:
            issues.append(f"As chọn ({as_prov:.0f}) < As yc ({as_req:.0f} mm²/m)")
        if m_des > 0.05 and mu_cap + 1e-3 < m_des:
            issues.append(f"Mu ({mu_cap:.2f}) < M ({m_des:.2f} kNm/m)")
        if not ductile:
            issues.append(f"ξ={xi:.3f} > ξR={mat['xi_R']:.3f} (dư thép giòn)")
        if mu_pct < mu_min_pct and as_req > 0:
            issues.append(f"μ={mu_pct:.2f}% < μ_min=0.10%")
        if s_i > 200:
            issues.append(f"Bước a={s_i}mm > 200mm (TCVN 5574)")

        ok = len(issues) == 0
        if not ok:
            all_ok = False

        z_dict["diam_mm"] = d_i
        z_dict["spacing_mm"] = s_i
        z_dict["As_prov_mm2"] = as_prov
        z_dict["As_prov_mm2_m"] = as_prov
        z_dict["label"] = f"Ø{d_i}a{s_i}"
        z_dict["Mu_kNm"] = mu_cap

        ratio_as = round(as_prov / as_req, 2) if as_req > 1e-3 else 9.99
        checks.append(
            {
                "Vị trí": zone_names.get(z_key, z_key),
                "Thép chọn": f"Ø{d_i}a{s_i}",
                "As yc / chọn (mm²/m)": f"{as_req:.0f} / {as_prov:.0f}",
                "Tỷ số As": f"{ratio_as:.2f}" if as_req > 0 else "Cấu tạo",
                "Mu (kNm/m)": mu_cap,
                "μ (%)": mu_pct,
                "Kết quả": "✅ ĐẠT" if ok else f"❌ KHÔNG ĐẠT ({'; '.join(issues)})",
            }
        )

    # Giữ điều kiện võng từ kết quả gốc
    defl_ok = float(record.get("est_deflection_mm", 0.0)) <= float(record.get("allow_deflection_mm", 999.0)) + 1e-6
    overall = "ĐẠT" if (all_ok and defl_ok) else "KHÔNG ĐẠT"
    record["overall_status"] = overall
    record["rebar_source"] = "✍️ Người dùng chọn"
    report = {
        "passed": overall == "ĐẠT",
        "overall_status": overall,
        "checks": checks,
        "note": "Đã kiểm tra lại theo TCVN 5574:2018 (uốn, hàm lượng tối thiểu, bước thép cấu tạo & độ võng).",
    }
    record["user_check_report"] = report
    return report


# ==============================================================================
# 2. KIỂM TRA LẠI CỐT THÉP DẦM (UỐN + CẮT + KHE HỞ THÔNG THỦY)
# ==============================================================================
def apply_user_beam_override(
    record: Dict[str, Any],
    top_left: Tuple[int, int, int, int],    # (main_cnt, main_d, add_cnt, add_d)
    bot_mid: Tuple[int, int, int, int],
    top_right: Tuple[int, int, int, int],
    stirrup_d: int,
    stirrup_s_sup: int,
    stirrup_s_mid: int,
    n_legs: int,
    concrete_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
) -> Dict[str, Any]:
    """Kiểm tra lại dầm chịu uốn (3 tiết diện) + chịu cắt + khoảng hở thông thủy theo TCVN 5574:2018."""
    ensure_auto_backup(record)
    mat = _get_mat_params(concrete_grade, main_rebar_grade, stirrup_rebar_grade)
    b_mm = float(record.get("b_mm", 200))
    h_mm = float(record.get("h_mm", 400))
    mu_min_pct = 0.10
    mu_max_pct = round(100.0 * mat["xi_R"] * mat["Rb"] / mat["Rs"], 2)

    checks: List[Dict[str, Any]] = []
    all_ok = True

    flex_map = [
        ("top_left", "Thép trên Gối trái", top_left, 30.0),
        ("bot_mid", "Thép dưới Giữa nhịp", bot_mid, 25.0),
        ("top_right", "Thép trên Gối phải", top_right, 30.0),
    ]

    for key, title, (mc, md, ac, ad), min_clear in flex_map:
        z = record.get(key, {})
        mc_i, md_i = max(2, int(mc)), int(md)
        ac_i, ad_i = max(0, int(ac)), (int(ad) if int(ac) > 0 else 0)
        as_prov = round(bar_area_mm2(mc_i, md_i) + bar_area_mm2(ac_i, ad_i), 1)
        as_req = float(z.get("As_req_mm2", 0.0) or 0.0)
        m_des = abs(float(z.get("moment_kNm", z.get("M_kNm", z.get("M_design_kNm", 0.0))) or 0.0))

        # Kiểm tra khe hở thông thủy t0 & tự tách 2 lớp tính chính xác trọng tâm a_tt, h0 thực tế (TCVN 5574:2018 §10.3.1)
        is_top_z = key in ("top_left", "top_right")
        lay_u = check_beam_rebar_layout_tcvn(
            int(b_mm), int(h_mm), mc_i, md_i, ac_i, ad_i, stirrup_diam_mm=int(stirrup_d), is_top=is_top_z
        )
        h0 = lay_u.h0_eff_mm
        mu_cap, xi, ductile = _calc_flexural_capacity_kNm(as_prov, b_mm, h0, mat["Rb"], mat["Rs"], mat["xi_R"])
        mu_pct = round(100.0 * as_prov / (b_mm * h0), 2)
        clear_gap = lay_u.clear_spacing_l1_mm

        issues: List[str] = []
        if as_prov + 1e-3 < as_req:
            issues.append(f"As chọn ({as_prov:.0f}) < As yc ({as_req:.0f} mm²)")
        if m_des > 0.1 and mu_cap + 1e-3 < m_des:
            issues.append(f"Mu ({mu_cap:.1f}) < M ({m_des:.1f} kNm, h0={h0:.0f}mm)")
        if not ductile:
            issues.append(f"ξ={xi:.3f} > ξR={mat['xi_R']:.3f}")
        if mu_pct < mu_min_pct:
            issues.append(f"μ={mu_pct:.2f}% < 0.10%")
        if not lay_u.spacing_ok:
            issues.append(lay_u.note)

        ok = len(issues) == 0
        if not ok:
            all_ok = False

        base_lbl = format_beam_bars_label(mc_i, md_i, ac_i, ad_i)
        if lay_u.layers_used == 2 and "2 lớp" not in base_lbl:
            base_lbl = f"{base_lbl} (2 lớp)"
        z["main_count"] = mc_i
        z["main_diam_mm"] = md_i
        z["add_count"] = ac_i
        z["add_diam_mm"] = ad_i
        z["As_prov_mm2"] = as_prov
        z["rebar_label"] = base_lbl
        z["add_in_layer1"] = (lay_u.layers_used == 1)
        z["h0_eff_mm"] = h0
        z["clear_spacing_mm"] = clear_gap
        z["rebar_layers"] = lay_u.layers_used
        z["spacing_ok"] = lay_u.spacing_ok
        z["Mu_kNm"] = mu_cap
        z["mu_pct"] = mu_pct
        record[key] = z

        split_tag = f" | 2 lớp h0={h0:.0f}mm" if lay_u.layers_used == 2 else ""
        checks.append(
            {
                "Vị trí": title,
                "Thép chọn": z["rebar_label"],
                "As yc / chọn (mm²)": f"{as_req:.0f} / {as_prov:.0f}",
                "Khả năng chịu lực": f"Mu = {mu_cap:.1f} kNm",
                "μ (%) / Khe hở": f"{mu_pct:.2f}% | t={clear_gap:.0f}mm{split_tag}",
                "Kết quả": ("✅ ĐẠT (tự tách 2 lớp)" if lay_u.auto_split_2layers else "✅ ĐẠT") if ok else f"❌ KHÔNG ĐẠT ({'; '.join(issues)})",
            }
        )

    # Kiểm tra chịu cắt (TCVN 5574:2018 Mục 8.1.3.3)
    sh = record.get("shear", {})
    v_max = abs(float(sh.get("V_max_kN", 0.0) or 0.0))
    h0_sh = max(100.0, h_mm - 40.0)
    asw = bar_area_mm2(max(2, int(n_legs)), int(stirrup_d))
    s_sup = max(50, int(stirrup_s_sup))
    s_mid = max(50, int(stirrup_s_mid))

    q_sw = mat["Rsw"] * asw / s_sup  # N/mm
    # Chiều dài hình chiếu tiết diện nghiêng bất lợi nhất C trong [h0, 2*h0]
    mb = 1.5 * mat["Rbt"] * b_mm * (h0_sh ** 2)
    c_opt = math.sqrt(mb / max(0.75 * q_sw, 1e-6))
    c_eff = max(h0_sh, min(2.0 * h0_sh, c_opt))
    Qb_N = min(2.5 * mat["Rbt"] * b_mm * h0_sh, max(0.5 * mat["Rbt"] * b_mm * h0_sh, mb / c_eff))
    Qsw_N = 0.75 * q_sw * min(c_eff, 2.0 * h0_sh)
    Q_strut_max_N = 0.3 * mat["Rb"] * b_mm * h0_sh
    Qu_kN = round(min(Qb_N + Qsw_N, Q_strut_max_N) / 1000.0, 1)

    s_sup_max = min(int(h_mm / 2), 150) if h_mm <= 450 else min(int(h_mm / 3), 300)
    s_mid_max = min(int(0.75 * h_mm), 500)
    sh_issues: List[str] = []
    if Qu_kN + 0.1 < v_max:
        sh_issues.append(f"Qu ({Qu_kN:.1f}) < V_max ({v_max:.1f} kN)")
    if s_sup > s_sup_max:
        sh_issues.append(f"Bước đai gối {s_sup}mm > {s_sup_max}mm")
    if s_mid > s_mid_max:
        sh_issues.append(f"Bước đai nhịp {s_mid}mm > {s_mid_max}mm")

    # Kiểm tra lại tương tác cắt–xoắn đồng thời khi dầm chịu xoắn đáng kể (TCVN 5574:2018 §8.1.4)
    tor_dict = record.get("torsion") if isinstance(record.get("torsion"), dict) else None
    torsion_ok = bool(tor_dict.get("ok", True)) if tor_dict is not None else True
    if tor_dict is not None and bool(tor_dict.get("needs_torsion_rebar", False)):
        t_val = abs(float(tor_dict.get("T_max_kNm", 0.0) or 0.0))
        crush_r = float(tor_dict.get("crush_ratio", 0.0) or 0.0)
        b1_t = max(80.0, b_mm - 2.0 * 29.0)
        h1_t = max(120.0, h_mm - 2.0 * 29.0)
        u1_t = 2.0 * (b1_t + h1_t)
        s_t_max = max(100, min(int(u1_t / 8.0), 150))
        asw1_t_per_mm = (t_val * 1e6) / (1.8 * b1_t * h1_t * max(mat["Rsw"], 1.0))
        a1_sel = bar_area_mm2(1, int(stirrup_d))
        rem_a1 = (a1_sel / float(s_sup)) - asw1_t_per_mm
        tor_issues: List[str] = []
        if crush_r > 1.0 + 1e-4:
            tor_issues.append(f"Nén vỡ cắt–xoắn (T/T0+V/Q0={crush_r:.2f} > 1.0)")
        if s_sup > s_t_max:
            tor_issues.append(f"Bước đai kín xoắn {s_sup}mm > {s_t_max}mm")
        if rem_a1 < 0.0:
            tor_issues.append(f"Đai Ø{int(stirrup_d)}a{s_sup} không đủ chịu xoắn T={t_val:.1f} kNm")
        else:
            qb_min_t = 0.5 * mat["Rbt"] * b_mm * h0_sh / 1000.0
            if v_max > qb_min_t:
                q_sw_rem = mat["Rsw"] * max(2, int(n_legs)) * rem_a1
                c_opt_t = math.sqrt(mb / max(0.75 * q_sw_rem, 1e-6))
                c_eff_t = max(h0_sh, min(2.0 * h0_sh, c_opt_t))
                qb_t = min(2.5 * mat["Rbt"] * b_mm * h0_sh, max(0.5 * mat["Rbt"] * b_mm * h0_sh, mb / c_eff_t))
                qu_rem = round(min(qb_t + 0.75 * q_sw_rem * c_eff_t, Q_strut_max_N) / 1000.0, 1)
                if qu_rem + 0.1 < v_max:
                    tor_issues.append(f"Cắt+xoắn đồng thời: Qu_còn={qu_rem:.1f} < V={v_max:.1f} kN")
        torsion_ok = len(tor_issues) == 0
        tor_dict["ok"] = torsion_ok
        if tor_issues:
            sh_issues.extend(tor_issues)

    sh_ok = len(sh_issues) == 0
    if not sh_ok:
        all_ok = False

    st_lbl = f"Ø{int(stirrup_d)}a{s_sup}/{s_mid}" if s_sup != s_mid else f"Ø{int(stirrup_d)}a{s_sup}"
    if int(n_legs) > 2:
        st_lbl = f"{int(n_legs)}nh-{st_lbl}"
    if tor_dict is not None and bool(tor_dict.get("needs_torsion_rebar", False)):
        tor_dict["stirrup_label_combined"] = f"{st_lbl} (đai kín 135°)" if torsion_ok else f"{st_lbl} (KHÔNG ĐẠT)"

    sh["diam_mm"] = int(stirrup_d)
    sh["stirrup_diam_mm"] = int(stirrup_d)
    sh["s_sup_mm"] = s_sup
    sh["s_support_mm"] = s_sup
    sh["s_mid_mm"] = s_mid
    sh["s_midspan_mm"] = s_mid
    sh["n_legs"] = int(n_legs)
    sh["legs"] = int(n_legs)
    sh["label"] = st_lbl
    sh["Qu_capacity_kN"] = Qu_kN
    sh["ok"] = sh_ok
    record["shear"] = sh

    checks.append(
        {
            "Vị trí": "Cốt đai chịu cắt" + (" & xoắn" if (tor_dict and tor_dict.get("needs_torsion_rebar")) else ""),
            "Thép chọn": st_lbl,
            "As yc / chọn (mm²)": f"{int(n_legs)} nhánh Ø{int(stirrup_d)}",
            "Khả năng chịu lực": f"V={v_max:.1f} / Qu={Qu_kN:.1f} kN",
            "μ (%) / Khe hở": f"s_max gối={s_sup_max}mm",
            "Kết quả": "✅ ĐẠT" if sh_ok else f"❌ KHÔNG ĐẠT ({'; '.join(sh_issues)})",
        }
    )
    overall = "ĐẠT" if (all_ok and torsion_ok) else "KHÔNG ĐẠT"
    record["overall_status"] = overall
    record["rebar_source"] = "✍️ Người dùng chọn"
    report = {
        "passed": all_ok and torsion_ok,
        "overall_status": overall,
        "checks": checks,
        "note": f"Kiểm tra uốn, cắt & khe hở thông thủy theo TCVN 5574:2018 (μ_max ≈ {mu_max_pct:.2f}%).",
    }
    record["user_check_report"] = report
    return report


# ==============================================================================
# 3. KIỂM TRA LẠI CỐT THÉP CỘT (NÉN LỆCH TÂM + HÀM LƯỢNG + ĐAI CẤU TẠO)
# ==============================================================================
def apply_user_column_override(
    record: Dict[str, Any],
    rebar_count: int,
    rebar_diam_mm: int,
    stirrup_d: int,
    stirrup_s_sup: int,
    stirrup_s_mid: int,
    concrete_grade: str,
    main_rebar_grade: str,
) -> Dict[str, Any]:
    """Kiểm tra lại cột chịu nén lệch tâm, hàm lượng cốt thép dọc (0.4%–6.0%) & đai cấu tạo theo TCVN 5574:2018."""
    ensure_auto_backup(record)
    mat = _get_mat_params(concrete_grade, main_rebar_grade)
    b_mm = float(record.get("b_mm", 220))
    h_mm = float(record.get("h_mm", 300))
    cnt = max(4, int(rebar_count))
    d_i = int(rebar_diam_mm)
    as_prov = bar_area_mm2(cnt, d_i)
    as_req = float(record.get("As_total_req_mm2", 0.0) or 0.0)
    n_raw_kN = float(record.get("N_design_kN", 0.0) or 0.0)
    is_tension_col = n_raw_kN < -1e-3
    n_des_kN = abs(n_raw_kN)
    m_des_kNm = abs(float(record.get("M_design_kNm", 0.0) or 0.0))
    eta = 1.0 if is_tension_col else max(1.0, float(record.get("eta_factor", 1.0) or 1.0))

    mu_pct = round(100.0 * as_prov / max(b_mm * h_mm, 1.0), 2)
    Nu_axial_kN = round((mat["Rb"] * b_mm * h_mm + mat["Rsc"] * as_prov) / 1000.0, 1)
    Nt_axial_kN = round((mat["Rs"] * as_prov) / 1000.0, 1)
    gov_y = "Phương Y" in str(record.get("governing_dir", ""))
    b_calc, h_calc = (h_mm, b_mm) if gov_y else (b_mm, h_mm)
    H_mm = max(2200.0, float(record.get("height_m", 3.4) or 3.4) * 1000.0)
    col_lay_u = check_column_rebar_layout_tcvn(int(b_mm), int(h_mm), cnt, d_i, stirrup_diam_mm=int(stirrup_d))
    a_c = col_lay_u.a_eff_mm
    h0 = max(100.0, h_calc - a_c)
    as_one_side = 0.5 * as_prov
    Mu_pure_kNm, _, _ = _calc_flexural_capacity_kNm(as_one_side, b_calc, h0, mat["Rb"], mat["Rs"], mat["xi_R"])

    ea_mm = max(H_mm / 600.0, h_calc / 30.0, 10.0)
    e0_mm = max((m_des_kNm * 1e6) / max(n_des_kN * 1e3, 1.0), ea_mm) if n_des_kN > 1e-3 else ea_mm
    e_mm = eta * e0_mm + 0.5 * h_calc - a_c
    M_dem_kNm = round((n_des_kN * e_mm) / 1000.0, 2)
    if is_tension_col:
        # Kéo lệch tâm §8.1.2.3 TCVN 5574:2018 (không có bê tông chịu kéo)
        M_cap_kNm = round(max(1.0, (mat["Rs"] * as_one_side * (h0 - a_c)) / 1e6), 2)
        dc_axial = n_des_kN / max(Nt_axial_kN, 1.0)
    else:
        x_1 = (n_des_kN * 1000.0) / max(mat["Rb"] * b_calc, 1.0)
        if x_1 <= mat["xi_R"] * h0:
            if x_1 < 2.0 * a_c:
                M_cap_kNm = (mat["Rs"] * as_one_side * (h0 - a_c)) / 1e6
            else:
                M_cap_kNm = (mat["Rb"] * b_calc * x_1 * (h0 - 0.5 * x_1) + mat["Rsc"] * as_one_side * (h0 - a_c)) / 1e6
        else:
            xi_r = mat["xi_R"]
            denom = mat["Rb"] * b_calc + (2.0 * mat["Rs"] * as_one_side) / max((1.0 - xi_r) * h0, 1.0)
            x_2 = min(h0, (n_des_kN * 1000.0 + mat["Rs"] * as_one_side * ((1.0 + xi_r) / max(1.0 - xi_r, 0.1)) - mat["Rsc"] * as_one_side) / max(denom, 1.0))
            M_cap_kNm = (mat["Rb"] * b_calc * x_2 * (h0 - 0.5 * x_2) + mat["Rsc"] * as_one_side * (h0 - a_c)) / 1e6
        M_cap_kNm = round(max(1.0, M_cap_kNm), 2)
        dc_axial = n_des_kN / max(Nu_axial_kN, 1.0)

    dc_as = as_req / max(as_prov, 1.0) if as_req > 0 else 0.0
    dc_moment = M_dem_kNm / M_cap_kNm if M_dem_kNm > 0 else 0.0
    dc_ratio = round(max(dc_as, dc_axial, dc_moment), 3)

    s_sup = max(50, int(stirrup_s_sup))
    s_mid = max(50, int(stirrup_s_mid))
    s_mid_max = min(15 * d_i, 400, int(min(b_mm, h_mm)))
    s_sup_max = min(10 * d_i, 200)

    long_issues: List[str] = []
    if as_prov + 1e-3 < as_req:
        long_issues.append(f"As chọn ({as_prov:.0f}) < As yc ({as_req:.0f} mm²)")
    if mu_pct < 0.40:
        long_issues.append(f"μ={mu_pct:.2f}% < 0.40% (tối thiểu)")
    if mu_pct > 6.00:
        long_issues.append(f"μ={mu_pct:.2f}% > 6.00% (vượt tối đa)")
    if cnt % 2 != 0:
        long_issues.append("Số thanh thép dọc cột nên là số chẵn đối xứng")
    if d_i < 12:
        long_issues.append("Đường kính thép dọc cột phải ≥ Ø12")
    if not col_lay_u.spacing_ok:
        long_issues.append(col_lay_u.note)
    if dc_axial > 1.0:
        if is_tension_col:
            long_issues.append(f"Kéo N_t ({n_des_kN:.0f}) > N_t0 ({Nt_axial_kN:.0f} kN)")
        else:
            long_issues.append(f"N_tt ({n_des_kN:.0f}) > Nu ({Nu_axial_kN:.0f} kN)")
    if dc_moment > 1.005:
        long_issues.append(f"N·e ({M_dem_kNm:.1f}) > M_gh ({M_cap_kNm:.1f} kNm)")
    # Đối chiếu thêm tương tác lệch tâm xiên 2 phương (khi có Mx & My)
    if abs(float(record.get("Mx_max_kNm", 0.0) or 0.0)) > 1e-3 and abs(float(record.get("My_max_kNm", 0.0) or 0.0)) > 1e-3:
        from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574
        _tr_col = dict(record)
        _tr_col["rebar_count"] = cnt
        _tr_col["rebar_diam_mm"] = d_i
        _bx_ov = check_column_biaxial_tcvn5574(_tr_col, concrete_grade, main_rebar_grade)
        if not bool(_bx_ov.get("ok", True)):
            long_issues.append(f"Lệch tâm xiên 2P không đạt (D/C={_bx_ov.get('dc_bresler', 0):.2f} > 1.00)")

    st_issues: List[str] = []
    if int(stirrup_d) < max(6, int(math.ceil(0.25 * d_i))):
        st_issues.append(f"Øđai < max(6, d/4 = {0.25 * d_i:.1f}mm)")
    if s_sup > s_sup_max:
        st_issues.append(f"Bước đai đầu cột {s_sup}mm > {s_sup_max}mm")
    if s_mid > s_mid_max:
        st_issues.append(f"Bước đai giữa cột {s_mid}mm > {s_mid_max}mm")

    all_ok = (len(long_issues) == 0) and (len(st_issues) == 0)
    st_lbl = f"Ø{int(stirrup_d)}a{s_sup}/{s_mid}" if s_sup != s_mid else f"Ø{int(stirrup_d)}a{s_sup}"

    record["rebar_count"] = cnt
    record["rebar_diam_mm"] = d_i
    record["rebar_label"] = f"{cnt}Ø{d_i}"
    record["As_total_prov_mm2"] = as_prov
    record["mu_total_pct"] = mu_pct
    record["stirrup_label"] = st_lbl
    record["stirrup_diam_mm"] = int(stirrup_d)
    record["stirrup_s_sup_mm"] = s_sup
    record["stirrup_s_mid_mm"] = s_mid
    record["clear_spacing_mm"] = col_lay_u.min_clear_mm
    record["spacing_ok"] = col_lay_u.spacing_ok
    record["h0_eff_mm"] = col_lay_u.h0_x_mm
    record["overall_status"] = "ĐẠT" if all_ok else "KHÔNG ĐẠT"
    record["rebar_source"] = "✍️ Người dùng chọn"

    checks = [
        {
            "Hạng mục": "Thép dọc cột",
            "Thép chọn": f"{cnt}Ø{d_i}",
            "As yc / chọn (mm²)": f"{as_req:.0f} / {as_prov:.0f}",
            "Thông số kiểm tra": f"μ={mu_pct:.2f}% | D/C={dc_ratio:.2f} | η·M={eta*m_des_kNm:.1f} kNm",
            "Kết quả": "✅ ĐẠT" if not long_issues else f"❌ KHÔNG ĐẠT ({'; '.join(long_issues)})",
        },
        {
            "Hạng mục": "Thép đai cột",
            "Thép chọn": st_lbl,
            "As yc / chọn (mm²)": f"Ø{int(stirrup_d)}",
            "Thông số kiểm tra": f"s_đầu ≤ {s_sup_max}mm | s_giữa ≤ {s_mid_max}mm",
            "Kết quả": "✅ ĐẠT" if not st_issues else f"❌ KHÔNG ĐẠT ({'; '.join(st_issues)})",
        },
    ]

    report = {
        "passed": all_ok,
        "overall_status": record["overall_status"],
        "dc_ratio": dc_ratio,
        "Nu_axial_kN": Nu_axial_kN,
        "Mu_pure_kNm": Mu_pure_kNm,
        "checks": checks,
        "note": "Đã kiểm tra nén lệch tâm, hàm lượng cốt thép dọc (0.4%–6.0%) và điều kiện đai cấu tạo TCVN 5574:2018.",
    }
    record["user_check_report"] = report
    return report


# ==============================================================================
# 4. KIỂM TRA LẠI CỐT THÉP MÓNG (ĐƠN / BĂNG / ĐÀI CỌC)
# ==============================================================================
def apply_user_foundation_override(
    record: Dict[str, Any],
    dx_mm: int,
    sx_mm: int,
    dy_mm: int,
    sy_mm: int,
    concrete_grade: str,
    rebar_grade: str,
    extra_beam_rebar: Optional[str] = None,
) -> Dict[str, Any]:
    """Kiểm tra lại thép đáy phương X, Y (và dầm móng băng nếu có) theo TCVN 5574:2018."""
    ensure_auto_backup(record)
    mat = _get_mat_params(concrete_grade, rebar_grade)
    h_mm = float(record.get("H_m", 0.5) or 0.5) * 1000.0
    h0 = max(200.0, h_mm - 55.0)
    mu_min_pct = 0.10

    asx_prov = mesh_area_mm2_per_m(dx_mm, sx_mm)
    asy_prov = mesh_area_mm2_per_m(dy_mm, sy_mm)
    asx_req = float(record.get("As_x_req_mm2_m", record.get("As_x_req_mm2", record.get("As_req_x_mm2_m", 0.0))) or 0.0)
    asy_req = float(record.get("As_y_req_mm2_m", record.get("As_y_req_mm2", record.get("As_req_y_mm2_m", 0.0))) or 0.0)
    mx_des = abs(float(record.get("Mx_kNm_m", record.get("M_x_kNm", 0.0)) or 0.0))
    my_des = abs(float(record.get("My_kNm_m", record.get("M_y_kNm", 0.0)) or 0.0))

    # Nếu kết quả gốc chưa lưu As_req tường minh -> ước ngược tối thiểu từ cốt thép mặc định ban đầu
    auto_bk = record.get("_auto_default", {})
    if asx_req <= 0.0:
        ad, as_s = parse_mesh_label(auto_bk.get("rebar_x_label", ""), 12, 150)
        asx_req = round(0.85 * mesh_area_mm2_per_m(ad, as_s), 1)
    if asy_req <= 0.0:
        ad, as_s = parse_mesh_label(auto_bk.get("rebar_y_label", ""), 12, 150)
        asy_req = round(0.85 * mesh_area_mm2_per_m(ad, as_s), 1)

    checks: List[Dict[str, Any]] = []
    all_ok = True

    for label_dir, d_i, s_i, as_p, as_r, m_d in (
        ("Thép đáy phương X", int(dx_mm), int(sx_mm), asx_prov, asx_req, mx_des),
        ("Thép đáy phương Y", int(dy_mm), int(sy_mm), asy_prov, asy_req, my_des),
    ):
        mu_cap, xi, ductile = _calc_flexural_capacity_kNm(as_p, 1000.0, h0, mat["Rb"], mat["Rs"], mat["xi_R"])
        mu_pct = round(100.0 * as_p / (1000.0 * h0), 3)
        issues: List[str] = []
        if as_p + 1e-3 < as_r:
            issues.append(f"As chọn ({as_p:.0f}) < As yc ({as_r:.0f} mm²/m)")
        if m_d > 0.1 and mu_cap + 1e-3 < m_d:
            issues.append(f"Mu ({mu_cap:.1f}) < M ({m_d:.1f} kNm/m)")
        if not ductile:
            issues.append(f"ξ={xi:.3f} > ξR")
        if mu_pct < mu_min_pct:
            issues.append(f"μ={mu_pct:.2f}% < 0.10%")
        if d_i < 10:
            issues.append("Đường kính thép móng nên ≥ Ø10")
        if s_i > 200:
            issues.append(f"Bước a={s_i}mm > 200mm")
        ok = len(issues) == 0
        if not ok:
            all_ok = False
        checks.append(
            {
                "Vị trí": label_dir,
                "Thép chọn": f"Ø{d_i}a{s_i}",
                "As yc / chọn (mm²/m)": f"{as_r:.0f} / {as_p:.0f}",
                "Mu (kNm/m)": mu_cap,
                "μ (%)": mu_pct,
                "Kết quả": "✅ ĐẠT" if ok else f"❌ KHÔNG ĐẠT ({'; '.join(issues)})",
            }
        )

    # Giữ nguyên kiểm tra nền đất / cọc & chọc thủng
    punch_ok = float(record.get("punch_force_kN", 0.0)) <= float(record.get("punch_capacity_kN", 1e9)) + 1e-3
    if record.get("foundation_type") == "Móng cọc ép":
        soil_ok = float(record.get("P_max_pile_kN", 0.0)) <= float(record.get("P_allow_pile_kN", 1e9)) + 1e-3
    else:
        soil_ok = float(record.get("p_base_std_kPa", 0.0)) <= float(record.get("R0_allow_kPa", 1e9)) + 1e-3

    record["rebar_x_label"] = f"Ø{int(dx_mm)}a{int(sx_mm)}"
    record["rebar_y_label"] = f"Ø{int(dy_mm)}a{int(sy_mm)}"
    record["rebar_x_diam_mm"] = int(dx_mm)
    record["rebar_x_spacing_mm"] = int(sx_mm)
    record["rebar_y_diam_mm"] = int(dy_mm)
    record["rebar_y_spacing_mm"] = int(sy_mm)
    record["As_x_prov_mm2"] = asx_prov
    record["As_y_prov_mm2"] = asy_prov
    record["As_x_prov_mm2_m"] = asx_prov
    record["As_y_prov_mm2_m"] = asy_prov
    if extra_beam_rebar is not None and extra_beam_rebar.strip():
        record["extra_beam_rebar"] = extra_beam_rebar.strip()

    overall = "ĐẠT" if (all_ok and punch_ok and soil_ok) else "KHÔNG ĐẠT"
    record["overall_status"] = overall
    record["rebar_source"] = "✍️ Người dùng chọn"
    report = {
        "passed": overall == "ĐẠT",
        "overall_status": overall,
        "checks": checks,
        "note": "Đã kiểm tra lại thép chịu uốn đáy móng X–Y kết hợp điều kiện áp lực đất/cọc & chọc thủng.",
    }
    record["user_check_report"] = report
    return report


# ==============================================================================
# 5. KIỂM TRA LẠI CỐT THÉP CẦU THANG
# ==============================================================================
def apply_user_stair_override(
    record: Dict[str, Any],
    bot_d: int,
    bot_s: int,
    top_d: int,
    top_s: int,
    dist_d: int,
    dist_s: int,
    concrete_grade: str,
    rebar_grade: str,
) -> Dict[str, Any]:
    """Kiểm tra lại thép bản thang (lớp dưới, mũ gối, phân bố) theo TCVN 5574:2018."""
    ensure_auto_backup(record)
    mat = _get_mat_params(concrete_grade, rebar_grade)
    h_mm = float(record.get("waist_mm", record.get("waist_thickness_mm", 120)) or 120)
    h0 = max(65.0, h_mm - 25.0)

    auto_bk = record.get("_auto_default", {})
    as_bot_req = float(record.get("As_bot_req_mm2_m", 0.0) or 0.0)
    as_top_req = float(record.get("As_top_req_mm2_m", 0.0) or 0.0)
    if as_bot_req <= 0.0:
        d0, s0 = parse_mesh_label(auto_bk.get("main_bot_label", ""), 10, 120)
        as_bot_req = round(0.85 * mesh_area_mm2_per_m(d0, s0), 1)
    if as_top_req <= 0.0:
        d0, s0 = parse_mesh_label(auto_bk.get("top_sup_label", ""), 10, 150)
        as_top_req = round(0.85 * mesh_area_mm2_per_m(d0, s0), 1)

    checks: List[Dict[str, Any]] = []
    all_ok = True
    for name, d_i, s_i, as_r in (
        ("Thép chịu lực lớp dưới bản thang", int(bot_d), int(bot_s), as_bot_req),
        ("Thép mũ gối chiếu nghỉ / chiếu tới", int(top_d), int(top_s), as_top_req),
        ("Thép phân bố ngang bản thang", int(dist_d), int(dist_s), round(0.20 * as_bot_req, 1)),
    ):
        as_p = mesh_area_mm2_per_m(d_i, s_i)
        mu_cap, xi, ductile = _calc_flexural_capacity_kNm(as_p, 1000.0, h0, mat["Rb"], mat["Rs"], mat["xi_R"])
        issues: List[str] = []
        if as_p + 1e-3 < as_r:
            issues.append(f"As chọn ({as_p:.0f}) < As yc ({as_r:.0f} mm²/m)")
        if not ductile:
            issues.append(f"ξ={xi:.3f} > ξR")
        if s_i > 250:
            issues.append(f"Bước a={s_i}mm > 250mm")
        ok = len(issues) == 0
        if not ok:
            all_ok = False
        checks.append(
            {
                "Vị trí": name,
                "Thép chọn": f"Ø{d_i}a{s_i}",
                "As yc / chọn (mm²/m)": f"{as_r:.0f} / {as_p:.0f}",
                "Mu (kNm/m)": mu_cap,
                "Kết quả": "✅ ĐẠT" if ok else f"❌ KHÔNG ĐẠT ({'; '.join(issues)})",
            }
        )

    defl_ok = float(record.get("est_deflection_mm", 0.0)) <= float(record.get("allow_deflection_mm", 999.0)) + 1e-6
    record["main_bot_label"] = f"Ø{int(bot_d)}a{int(bot_s)}"
    record["top_sup_label"] = f"Ø{int(top_d)}a{int(top_s)}"
    record["dist_rebar_label"] = f"Ø{int(dist_d)}a{int(dist_s)}"
    record["overall_status"] = "ĐẠT" if (all_ok and defl_ok) else "KHÔNG ĐẠT"
    record["rebar_source"] = "✍️ Người dùng chọn"

    report = {
        "passed": record["overall_status"] == "ĐẠT",
        "overall_status": record["overall_status"],
        "checks": checks,
        "note": "Đã kiểm tra lại thép bản thang (dưới, mũ gối, phân bố) và điều kiện võng theo TCVN 5574:2018.",
    }
    record["user_check_report"] = report
    return report
