"""
Bộ kiểm tra lại cốt thép do người dùng tự chọn theo TCVN 5574:2018 cho 5 nhóm cấu kiện:
Bản sàn, Dầm, Cột, Móng và Cầu thang.
- Tự động sao lưu kết quả mặc định hệ thống vào '_auto_snapshot' để đối chiếu & khôi phục.
- Cập nhật trực tiếp cấu trúc kết quả hiệu lực để BOQ (Bước 5), BBS và Hồ sơ (Bước 6)
  tự động thống kê theo thép người dùng chọn; cấu kiện chưa chọn dùng mặc định hệ thống.
"""

import copy
import math
import re
from typing import Any, Dict, List, Optional, Tuple

_CONCRETE_FALLBACK: Dict[str, Tuple[float, float, float]] = {
    "B15": (8.5, 0.75, 24000.0),
    "B20": (11.5, 0.90, 27500.0),
    "B25": (14.5, 1.05, 30000.0),
    "B30": (17.0, 1.15, 32500.0),
    "B35": (19.5, 1.30, 34500.0),
    "B40": (22.0, 1.40, 36000.0),
}

_REBAR_FALLBACK: Dict[str, Tuple[float, float, float, float]] = {
    "CB240-T": (210.0, 210.0, 170.0, 200000.0),
    "CB300-T": (260.0, 260.0, 210.0, 200000.0),
    "CB300-V": (260.0, 260.0, 210.0, 200000.0),
    "CB400-V": (350.0, 350.0, 280.0, 200000.0),
    "CB500-V": (435.0, 400.0, 300.0, 200000.0),
}

SLAB_DIAMS = [6, 8, 10, 12, 14]
SLAB_SPACINGS = [80, 100, 120, 125, 150, 175, 200, 250]
BEAM_DIAMS = [12, 14, 16, 18, 20, 22, 25]
COL_DIAMS = [12, 14, 16, 18, 20, 22, 25]
STIRRUP_DIAMS = [6, 8, 10]
STIRRUP_SPACINGS = [75, 100, 125, 150, 175, 200, 250, 300]
FND_DIAMS = [10, 12, 14, 16, 18, 20]
FND_SPACINGS = [100, 120, 125, 150, 175, 200]


def _get_mat_props(concrete_grade: str, rebar_grade: str, stirrup_grade: str = "CB240-T") -> Dict[str, float]:
    rb, rbt, eb = _CONCRETE_FALLBACK.get(concrete_grade, (14.5, 1.05, 30000.0))
    rs, rsc, rsw_main, es = _REBAR_FALLBACK.get(rebar_grade, (350.0, 350.0, 280.0, 200000.0))
    _, _, rsw, _ = _REBAR_FALLBACK.get(stirrup_grade, (210.0, 210.0, 170.0, 200000.0))

    # Ưu tiên lấy đúng từ config vật liệu của dự án nếu có
    for mod_path in ("config.materials", "config.material_standards"):
        try:
            mod = __import__(mod_path, fromlist=["get_concrete", "get_rebar"])
            c_obj = mod.get_concrete(concrete_grade)
            r_obj = mod.get_rebar(rebar_grade)
            s_obj = mod.get_rebar(stirrup_grade)
            rb, rbt, eb = float(c_obj.Rb), float(c_obj.Rbt), float(c_obj.Eb)
            rs, rsc, es = float(r_obj.Rs), float(r_obj.Rsc), float(r_obj.Es)
            rsw = float(s_obj.Rsw)
            break
        except Exception:
            pass

    xi_r = round(0.8 / (1.0 + (rs / es) / 0.0035), 4)
    alpha_r = round(xi_r * (1.0 - 0.5 * xi_r), 4)
    return {
        "Rb": rb,
        "Rbt": rbt,
        "Eb": eb,
        "Rs": rs,
        "Rsc": rsc,
        "Rsw": rsw if rsw > 0 else rsw_main,
        "Es": es,
        "xi_R": xi_r,
        "alpha_R": alpha_r,
    }


def bar_area_mm2(diam_mm: int, count: int = 1) -> float:
    return round(max(0, int(count)) * math.pi * (float(diam_mm) ** 2) / 4.0, 2)


def mesh_area_mm2_m(diam_mm: int, spacing_mm: int) -> float:
    s = max(50.0, float(spacing_mm))
    return round((1000.0 / s) * math.pi * (float(diam_mm) ** 2) / 4.0, 2)


def parse_mesh_label(label: str, default_d: int = 10, default_s: int = 150) -> Tuple[int, int]:
    """Tách (đường kính d, bước thép a) từ nhãn kiểu 'Ø10a150', 'd12@200', 'Φ8a150'."""
    m = re.search(r"(\d+)\s*[a@]\s*(\d+)", str(label or ""))
    if m:
        return int(m.group(1)), int(m.group(2))
    return int(default_d), int(default_s)


def parse_stirrup_label(label: str, default_d: int = 8, default_s1: int = 100, default_s2: int = 200) -> Tuple[int, int, int]:
    """Tách (d_đai, a_đầu, a_giữa) từ nhãn kiểu 'Ø8a100/200' hoặc 'Ø6a150'."""
    txt = str(label or "")
    m2 = re.search(r"(\d+)\s*[a@]\s*(\d+)\s*/\s*(\d+)", txt)
    if m2:
        return int(m2.group(1)), int(m2.group(2)), int(m2.group(3))
    m1 = re.search(r"(\d+)\s*[a@]\s*(\d+)", txt)
    if m1:
        s = int(m1.group(2))
        return int(m1.group(1)), s, s
    return int(default_d), int(default_s1), int(default_s2)


def parse_bars_label(label: str, default_n: int = 2, default_d: int = 16) -> Tuple[int, int, int, int]:
    """Tách (n1, d1, n2, d2) từ nhãn kiểu '2Ø16 + 2Ø16' hoặc '4Ø18'."""
    matches = re.findall(r"(\d+)\s*[ØΦdD]\s*(\d+)", str(label or ""))
    if len(matches) >= 2:
        return int(matches[0][0]), int(matches[0][1]), int(matches[1][0]), int(matches[1][1])
    if len(matches) == 1:
        return int(matches[0][0]), int(matches[0][1]), 0, 0
    return int(default_n), int(default_d), 0, 0


def format_beam_bar_label(n1: int, d1: int, n2: int = 0, d2: int = 0) -> str:
    if n2 > 0 and d2 > 0:
        return f"{int(n1)}Ø{int(d1)} + {int(n2)}Ø{int(d2)}"
    return f"{int(n1)}Ø{int(d1)}"


def _get_first_float(d: Dict[str, Any], keys: Tuple[str, ...], default: float = 0.0) -> float:
    for k in keys:
        if k in d and d[k] is not None:
            try:
                return float(d[k])
            except Exception:
                pass
    return float(default)


def _ensure_auto_snapshot(r: Dict[str, Any]) -> None:
    if "_auto_snapshot" not in r:
        snap = {k: copy.deepcopy(v) for k, v in r.items() if k not in ("_auto_snapshot", "user_check_report", "rebar_source")}
        r["_auto_snapshot"] = snap


def restore_element_default(r: Dict[str, Any]) -> bool:
    """Khôi phục cấu kiện về phương án cốt thép mặc định do hệ thống tự tính."""
    snap = r.get("_auto_snapshot")
    if not isinstance(snap, dict):
        return False
    r.clear()
    r.update(copy.deepcopy(snap))
    r["rebar_source"] = "Mặc định"
    return True


def _flexural_capacity_kNm(b_mm: float, h0_mm: float, As_mm2: float, Rb: float, Rs: float, xi_R: float) -> Tuple[float, float, float]:
    """Tính khả năng chịu uốn Mu (kNm), chiều cao vùng nén tương đối xi và hàm lượng thép mu (%)."""
    if b_mm <= 0 or h0_mm <= 0 or As_mm2 <= 0:
        return 0.0, 0.0, 0.0
    xi = (Rs * As_mm2) / (Rb * b_mm * h0_mm)
    xi_eff = min(xi, xi_R)
    Mu = (Rb * b_mm * (h0_mm ** 2) * xi_eff * (1.0 - 0.5 * xi_eff)) / 1e6
    mu_pct = 100.0 * As_mm2 / (b_mm * h0_mm)
    return round(Mu, 2), round(xi, 4), round(mu_pct, 3)


# ==============================================================================
# 1. KIỂM TRA LẠI CỐT THÉP BẢN SÀN
# ==============================================================================
def verify_and_apply_slab_rebar(
    r: Dict[str, Any],
    choices: Dict[str, Tuple[int, int]],
    concrete_grade: str,
    rebar_grade: str,
) -> Dict[str, Any]:
    """
    choices = {
        "bot_short": (d_mm, s_mm),
        "bot_long": (d_mm, s_mm),
        "top_short": (d_mm, s_mm),
        "top_long": (d_mm, s_mm),
    }
    """
    _ensure_auto_snapshot(r)
    mat = _get_mat_props(concrete_grade, rebar_grade)
    h_mm = float(r.get("thickness_mm", 120))
    a_cov = 20.0 if h_mm <= 120 else 25.0
    h0 = max(50.0, h_mm - a_cov)
    max_s_allow = min(200, int(round(1.5 * h_mm)))
    mu_min = 0.10

    zone_names = {
        "bot_short": "Thép dưới nhịp L1",
        "bot_long": "Thép dưới nhịp L2",
        "top_short": "Thép mũ gối L1",
        "top_long": "Thép mũ gối L2",
    }

    checks: List[Dict[str, Any]] = []
    all_ok = True
    notes: List[str] = []

    for z_key, z_lbl in zone_names.items():
        if z_key not in choices or not isinstance(r.get(z_key), dict):
            continue
        d_mm, s_mm = int(choices[z_key][0]), int(choices[z_key][1])
        z_dict = r[z_key]
        As_req = _get_first_float(z_dict, ("As_req_mm2_m", "As_req_mm2", "as_req_mm2", "As_req"), 0.0)
        M_req = _get_first_float(z_dict, ("M_kNm", "M_design_kNm", "moment_kNm"), 0.0)
        if M_req <= 0 and As_req > 0:
            M_req = round((mat["Rs"] * As_req * 0.9 * h0) / 1e6, 2)

        As_prov = mesh_area_mm2_m(d_mm, s_mm)
        Mu, xi, mu_pct = _flexural_capacity_kNm(1000.0, h0, As_prov, mat["Rb"], mat["Rs"], mat["xi_R"])

        issues: List[str] = []
        if As_req > 0 and As_prov < As_req - 1e-3:
            issues.append(f"As chọn ({As_prov:.0f}) < As yc ({As_req:.0f} mm²/m)")
        if M_req > 0 and Mu < M_req - 1e-3:
            issues.append(f"Mu ({Mu:.2f}) < M ({M_req:.2f} kNm/m)")
        if xi > mat["xi_R"]:
            issues.append(f"ξ ({xi:.3f}) > ξR ({mat['xi_R']:.3f})")
        if mu_pct < mu_min:
            issues.append(f"μ ({mu_pct:.2f}%) < μ_min ({mu_min:.2f}%)")
        if s_mm > max_s_allow:
            issues.append(f"Bước a={s_mm} > max({max_s_allow} mm)")

        z_ok = len(issues) == 0
        if not z_ok:
            all_ok = False
            notes.append(f"{z_lbl}: {'; '.join(issues)}")

        sf = round(Mu / M_req, 2) if M_req > 1e-3 else (round(As_prov / As_req, 2) if As_req > 1e-3 else 9.99)
        lbl = f"Ø{d_mm}a{s_mm}"

        z_dict["label"] = lbl
        z_dict["diam_mm"] = d_mm
        z_dict["spacing_mm"] = s_mm
        z_dict["As_prov_mm2"] = As_prov
        z_dict["As_prov_mm2_m"] = As_prov
        for k_alias in ("diameter_mm", "bar_diam_mm"):
            if k_alias in z_dict:
                z_dict[k_alias] = d_mm
        for k_alias in ("as_prov_mm2", "As_selected_mm2"):
            if k_alias in z_dict:
                z_dict[k_alias] = As_prov

        checks.append(
            {
                "Vị trí": z_lbl,
                "Thép chọn": lbl,
                "As yc (mm²/m)": round(As_req, 1),
                "As chọn (mm²/m)": round(As_prov, 1),
                "M / Mu (kNm/m)": f"{M_req:.2f} / {Mu:.2f}",
                "μ (%)": mu_pct,
                "Hệ số AT": sf,
                "Kết quả": "✅ ĐẠT" if z_ok else "❌ KHÔNG ĐẠT",
                "Ghi chú": "Đạt TCVN 5574:2018" if z_ok else "; ".join(issues),
            }
        )

    # Giữ nguyên kiểm tra võng đã có
    defl_ok = float(r.get("est_deflection_mm", 0.0)) <= float(r.get("allow_deflection_mm", 999.0)) + 1e-6
    overall_ok = all_ok and defl_ok
    r["overall_status"] = "ĐẠT" if overall_ok else "KHÔNG ĐẠT"
    r["rebar_source"] = "Người dùng chọn"
    report = {
        "overall_ok": overall_ok,
        "defl_ok": defl_ok,
        "checks": checks,
        "notes": notes,
    }
    r["user_check_report"] = report
    return report


# ==============================================================================
# 2. KIỂM TRA LẠI CỐT THÉP DẦM
# ==============================================================================
def verify_and_apply_beam_rebar(
    r: Dict[str, Any],
    top_left_cfg: Tuple[int, int, int, int],
    bot_mid_cfg: Tuple[int, int, int, int],
    top_right_cfg: Tuple[int, int, int, int],
    shear_cfg: Tuple[int, int, int, int],
    concrete_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
) -> Dict[str, Any]:
    """
    top_left_cfg / bot_mid_cfg / top_right_cfg: (main_count, main_diam_mm, add_count, add_diam_mm)
    shear_cfg: (stirrup_diam_mm, n_legs, s_support_mm, s_mid_mm)
    """
    _ensure_auto_snapshot(r)
    mat = _get_mat_props(concrete_grade, main_rebar_grade, stirrup_rebar_grade)
    b_mm = float(r.get("b_mm", 200))
    h_mm = float(r.get("h_mm", 400))
    dw_mm, n_legs, s_sup, s_mid = int(shear_cfg[0]), max(2, int(shear_cfg[1])), int(shear_cfg[2]), int(shear_cfg[3])

    zone_map = [
        ("top_left", "Thép trên Gối trái", top_left_cfg),
        ("bot_mid", "Thép dưới Nhịp", bot_mid_cfg),
        ("top_right", "Thép trên Gối phải", top_right_cfg),
    ]

    checks: List[Dict[str, Any]] = []
    notes: List[str] = []
    all_ok = True

    for z_key, z_lbl, (n1, d1, n2, d2) in zone_map:
        z_dict = r[z_key]
        n1, d1, n2, d2 = int(n1), int(d1), int(n2), int(d2) if int(n2) > 0 else 0
        As_req = _get_first_float(z_dict, ("As_req_mm2", "as_req_mm2"), 0.0)
        M_req = abs(_get_first_float(z_dict, ("M_kNm", "M_design_kNm", "moment_kNm"), 0.0))

        # Ước lượng khoảng cách trọng tâm cốt thép a0 theo 1 lớp hay 2 lớp
        a0 = 50.0 if (n2 > 0 or n1 >= 5) else 35.0
        h0 = max(100.0, h_mm - a0)
        if M_req <= 0 and As_req > 0:
            M_req = round((mat["Rs"] * As_req * 0.88 * h0) / 1e6, 2)

        As_prov = round(bar_area_mm2(d1, n1) + bar_area_mm2(d2, n2), 1)
        Mu, xi, mu_pct = _flexural_capacity_kNm(b_mm, h0, As_prov, mat["Rb"], mat["Rs"], mat["xi_R"])

        # Kiểm tra khoảng hở thông thủy lớp 1 theo TCVN 5574:2018 §10.3.2
        c_cov = 25.0
        min_gap_req = max(float(d1), 25.0 if z_key == "bot_mid" else 30.0)
        clear_gap = (b_mm - 2.0 * c_cov - 2.0 * dw_mm - n1 * d1) / max(1, n1 - 1) if n1 > 1 else 999.0

        issues: List[str] = []
        if As_req > 0 and As_prov < As_req - 1e-3:
            issues.append(f"As chọn ({As_prov:.0f}) < As yc ({As_req:.0f} mm²)")
        if M_req > 0 and Mu < M_req - 1e-3:
            issues.append(f"Mu ({Mu:.1f}) < M ({M_req:.1f} kNm)")
        if xi > mat["xi_R"]:
            issues.append(f"ξ ({xi:.3f}) > ξR ({mat['xi_R']:.3f}) — nguy cơ phá hoại giòn")
        if mu_pct < 0.10:
            issues.append(f"μ ({mu_pct:.2f}%) < μ_min (0.10%)")
        if mu_pct > 2.50:
            issues.append(f"μ ({mu_pct:.2f}%) > 2.5% (cốt thép quá dày)")
        if n1 > 1 and clear_gap < min_gap_req - 0.5:
            issues.append(f"Hở thông thủy {clear_gap:.0f}mm < {min_gap_req:.0f}mm")

        z_ok = len(issues) == 0
        if not z_ok:
            all_ok = False
            notes.append(f"{z_lbl}: {'; '.join(issues)}")

        lbl = format_beam_bar_label(n1, d1, n2, d2)
        z_dict["main_count"] = n1
        z_dict["main_diam_mm"] = d1
        z_dict["add_count"] = n2
        z_dict["add_diam_mm"] = d2
        z_dict["As_prov_mm2"] = As_prov
        z_dict["rebar_label"] = lbl
        if "mu_pct" in z_dict:
            z_dict["mu_pct"] = mu_pct
        if "status" in z_dict:
            z_dict["status"] = "ĐẠT" if z_ok else "KHÔNG ĐẠT"

        sf = round(Mu / M_req, 2) if M_req > 1e-3 else (round(As_prov / As_req, 2) if As_req > 1e-3 else 9.99)
        checks.append(
            {
                "Vị trí": z_lbl,
                "Thép chọn": lbl,
                "As yc / chọn (mm²)": f"{As_req:.0f} / {As_prov:.0f}",
                "Nội lực / Khả năng": f"M={M_req:.1f} / Mu={Mu:.1f} kNm",
                "μ (%) / ξ": f"{mu_pct:.2f}% / {xi:.3f}",
                "Hệ số AT": sf,
                "Kết quả": "✅ ĐẠT" if z_ok else "❌ KHÔNG ĐẠT",
                "Ghi chú": f"Hở {clear_gap:.0f}mm • Đạt" if z_ok else "; ".join(issues),
            }
        )

    # Kiểm tra chịu cắt (TCVN 5574:2018 §8.1.3)
    sh = r["shear"]
    V_max = abs(_get_first_float(sh, ("V_max_kN", "Q_max_kN"), 0.0))
    h0_sh = max(100.0, h_mm - 40.0)
    A_sw = bar_area_mm2(dw_mm, n_legs)
    q_sw = (mat["Rsw"] * A_sw) / max(50.0, float(s_sup))  # N/mm
    C_opt = math.sqrt((1.5 * mat["Rbt"] * b_mm * (h0_sh ** 2)) / max(0.75 * q_sw, 1e-6))
    C_use = min(2.0 * h0_sh, max(h0_sh, C_opt))
    Q_b_N = min(2.5 * mat["Rbt"] * b_mm * h0_sh, max(0.5 * mat["Rbt"] * b_mm * h0_sh, (1.5 * mat["Rbt"] * b_mm * (h0_sh ** 2)) / C_use))
    Q_sw_N = 0.75 * q_sw * C_use
    Qu_kN = round((Q_b_N + Q_sw_N) / 1000.0, 2)
    Q_crush_kN = round((0.3 * mat["Rb"] * b_mm * h0_sh) / 1000.0, 2)

    s_sup_max = min(int(round(0.5 * h_mm)), 150 if h_mm <= 450 else 200)
    s_mid_max = min(int(round(0.75 * h_mm)), 300)
    sh_issues: List[str] = []
    if V_max > Qu_kN + 1e-3:
        sh_issues.append(f"V_max ({V_max:.1f}) > Qu ({Qu_kN:.1f} kN)")
    if V_max > Q_crush_kN + 1e-3:
        sh_issues.append(f"V_max ({V_max:.1f}) > 0.3·Rb·b·h₀ ({Q_crush_kN:.1f} kN) — vỡ dải nén nghiêng")
    if s_sup > s_sup_max:
        sh_issues.append(f"Bước đai đầu {s_sup} > max({s_sup_max} mm)")
    if s_mid > s_mid_max:
        sh_issues.append(f"Bước đai giữa {s_mid} > max({s_mid_max} mm)")

    sh_ok = len(sh_issues) == 0
    if not sh_ok:
        all_ok = False
        notes.append(f"Thép đai cắt: {'; '.join(sh_issues)}")

    sh_lbl = f"Ø{dw_mm}a{s_sup}/{s_mid}" if s_sup != s_mid else f"Ø{dw_mm}a{s_sup}"
    if n_legs > 2:
        sh_lbl = f"{sh_lbl} ({n_legs} nhánh)"
    sh["label"] = sh_lbl
    sh["Qu_capacity_kN"] = Qu_kN
    sh["stirrup_diam_mm"] = dw_mm
    sh["n_legs"] = n_legs
    sh["spacing_support_mm"] = s_sup
    sh["spacing_mid_mm"] = s_mid
    if "status" in sh:
        sh["status"] = "ĐẠT" if sh_ok else "KHÔNG ĐẠT"

    checks.append(
        {
            "Vị trí": "Thép đai chịu cắt",
            "Thép chọn": sh_lbl,
            "As yc / chọn (mm²)": f"{n_legs} nhánh Ø{dw_mm}",
            "Nội lực / Khả năng": f"V={V_max:.1f} / Qu={Qu_kN:.1f} kN",
            "μ (%) / ξ": f"Qb={Q_b_N/1000:.1f} + Qsw={Q_sw_N/1000:.1f}",
            "Hệ số AT": round(Qu_kN / max(V_max, 0.1), 2),
            "Kết quả": "✅ ĐẠT" if sh_ok else "❌ KHÔNG ĐẠT",
            "Ghi chú": "Đạt chịu cắt TCVN 5574" if sh_ok else "; ".join(sh_issues),
        }
    )

    r["overall_status"] = "ĐẠT" if all_ok else "KHÔNG ĐẠT"
    r["rebar_source"] = "Người dùng chọn"
    report = {"overall_ok": all_ok, "checks": checks, "notes": notes}
    r["user_check_report"] = report
    return report


# ==============================================================================
# 3. KIỂM TRA LẠI CỐT THÉP CỘT (NÉN LỆCH TÂM ĐỐI XỨNG)
# ==============================================================================
def verify_and_apply_column_rebar(
    r: Dict[str, Any],
    rebar_count: int,
    rebar_diam_mm: int,
    stirrup_diam_mm: int,
    s_end_mm: int,
    s_mid_mm: int,
    concrete_grade: str,
    main_rebar_grade: str,
) -> Dict[str, Any]:
    _ensure_auto_snapshot(r)
    mat = _get_mat_props(concrete_grade, main_rebar_grade)
    b_mm = float(r.get("b_mm", 200))
    h_mm = float(r.get("h_mm", 300))
    # Xác định kích thước tiết diện theo phương khống chế
    gov_y = "Phương Y" in str(r.get("governing_dir", ""))
    b_calc, h_calc = (h_mm, b_mm) if gov_y else (b_mm, h_mm)
    a_c = 40.0
    h0 = max(100.0, h_calc - a_c)

    n_bar = max(4, int(rebar_count))
    d_bar = int(rebar_diam_mm)
    dw = int(stirrup_diam_mm)
    s1, s2 = int(s_end_mm), int(s_mid_mm)

    As_req = _get_first_float(r, ("As_total_req_mm2", "As_req_mm2"), 0.0)
    As_prov = bar_area_mm2(d_bar, n_bar)
    As_one = As_prov / 2.0
    mu_pct = round(100.0 * As_prov / (b_mm * h_mm), 3)

    N_kN = abs(float(r.get("N_design_kN", 0.0) or 0.0))
    M_kNm = abs(float(r.get("M_design_kNm", 0.0) or 0.0))
    eta = max(1.0, float(r.get("eta_factor", 1.0) or 1.0))

    # Kiểm tra khả năng chịu nén lệch tâm đối xứng TCVN 5574:2018 §8.1.2.4
    H_mm = max(2200.0, float(r.get("height_m", 3.4) or 3.4) * 1000.0)
    ea_mm = max(H_mm / 600.0, h_calc / 30.0, 10.0)
    e0_mm = max((M_kNm * 1e6) / max(N_kN * 1e3, 1.0), ea_mm)
    e_mm = eta * e0_mm + 0.5 * h_calc - a_c
    M_dem_kNm = round((N_kN * e_mm) / 1000.0, 2)

    x_1 = (N_kN * 1000.0) / (mat["Rb"] * b_calc)
    if x_1 <= mat["xi_R"] * h0:
        if x_1 < 2.0 * a_c:
            M_cap_kNm = (mat["Rs"] * As_one * (h0 - a_c)) / 1e6
        else:
            M_cap_kNm = (mat["Rb"] * b_calc * x_1 * (h0 - 0.5 * x_1) + mat["Rsc"] * As_one * (h0 - a_c)) / 1e6
    else:
        xi_r = mat["xi_R"]
        denom = mat["Rb"] * b_calc + (2.0 * mat["Rs"] * As_one) / max((1.0 - xi_r) * h0, 1.0)
        x_2 = min(h0, (N_kN * 1000.0 + mat["Rs"] * As_one * ((1.0 + xi_r) / max(1.0 - xi_r, 0.1)) - mat["Rsc"] * As_one) / max(denom, 1.0))
        M_cap_kNm = (mat["Rb"] * b_calc * x_2 * (h0 - 0.5 * x_2) + mat["Rsc"] * As_one * (h0 - a_c)) / 1e6
    M_cap_kNm = round(max(1.0, M_cap_kNm), 2)

    dc_moment = M_dem_kNm / M_cap_kNm if M_dem_kNm > 0 else 0.0
    dc_as = As_req / max(As_prov, 1.0) if As_req > 0 else 0.0
    dc_ratio = round(max(dc_moment, dc_as), 3)

    issues: List[str] = []
    if As_req > 0 and As_prov < As_req - 1e-3:
        issues.append(f"As chọn ({As_prov:.0f}) < As yc ({As_req:.0f} mm²)")
    if dc_moment > 1.005:
        issues.append(f"N·e ({M_dem_kNm:.1f}) > M_gh ({M_cap_kNm:.1f} kNm)")
    if n_bar % 2 != 0:
        issues.append("Số thanh cột đối xứng nên là số chẵn (4, 6, 8, 10, 12)")
    if d_bar < 12:
        issues.append("Đường kính thép dọc cột < Ø12 (TCVN 5574)")
    if mu_pct < 0.40:
        issues.append(f"μ ({mu_pct:.2f}%) < μ_min (0.40%)")
    if mu_pct > 5.00:
        issues.append(f"μ ({mu_pct:.2f}%) > 5.0% (vượt ngưỡng kinh tế/cấu tạo)")

    dw_min = max(6, math.ceil(0.25 * d_bar))
    s_max_col = min(15 * d_bar, 500)
    if dw < dw_min:
        issues.append(f"Đai Ø{dw} < max(6, 0.25d) = Ø{dw_min}")
    if s2 > s_max_col:
        issues.append(f"Bước đai giữa {s2} > min(15d, 500) = {s_max_col} mm")

    ok = len(issues) == 0
    r["rebar_count"] = n_bar
    r["rebar_diam_mm"] = d_bar
    r["rebar_label"] = f"{n_bar}Ø{d_bar}"
    r["As_total_prov_mm2"] = As_prov
    r["mu_total_pct"] = mu_pct
    r["stirrup_label"] = f"Ø{dw}a{s1}/{s2}" if s1 != s2 else f"Ø{dw}a{s1}"
    r["overall_status"] = "ĐẠT" if ok else "KHÔNG ĐẠT"
    r["rebar_source"] = "Người dùng chọn"

    report = {
        "overall_ok": ok,
        "dc_ratio": dc_ratio,
        "M_dem_kNm": M_dem_kNm,
        "M_cap_kNm": M_cap_kNm,
        "mu_pct": mu_pct,
        "issues": issues,
        "checks": [
            {
                "Hạng mục kiểm tra": "Cốt thép dọc chịu nén lệch tâm",
                "Thép chọn": r["rebar_label"],
                "Yêu cầu": f"As ≥ {As_req:.0f} mm² | N·e = {M_dem_kNm:.1f} kNm",
                "Thực tế": f"As = {As_prov:.0f} mm² | M_gh = {M_cap_kNm:.1f} kNm (D/C = {dc_ratio:.2f})",
                "Kết quả": "✅ ĐẠT" if (As_prov >= As_req - 1e-3 and dc_moment <= 1.005) else "❌ KHÔNG ĐẠT",
            },
            {
                "Hạng mục kiểm tra": "Hàm lượng & Cốt thép đai cột",
                "Thép chọn": f"μ = {mu_pct:.2f}% | Đai {r['stirrup_label']}",
                "Yêu cầu": f"0.40% ≤ μ ≤ 5.0% | Ø ≥ {dw_min}, a ≤ {s_max_col} mm",
                "Thực tế": f"Ø{dw}a{s1}/{s2} ({'Hợp lệ' if not issues else '; '.join(issues)})",
                "Kết quả": "✅ ĐẠT" if ok else "❌ KHÔNG ĐẠT",
            },
        ],
    }
    r["user_check_report"] = report
    return report


# ==============================================================================
# 4. KIỂM TRA LẠI CỐT THÉP MÓNG
# ==============================================================================
def verify_and_apply_foundation_rebar(
    r: Dict[str, Any],
    dx_mm: int,
    sx_mm: int,
    dy_mm: int,
    sy_mm: int,
    concrete_grade: str,
    rebar_grade: str,
    beam_top_cfg: Optional[Tuple[int, int]] = None,
    beam_bot_cfg: Optional[Tuple[int, int]] = None,
    beam_stirrup_cfg: Optional[Tuple[int, int]] = None,
) -> Dict[str, Any]:
    _ensure_auto_snapshot(r)
    mat = _get_mat_props(concrete_grade, rebar_grade)
    h_mm = max(250.0, float(r.get("H_m", 0.5) or 0.5) * 1000.0)
    h0 = max(180.0, h_mm - 60.0)

    As_x_req = _get_first_float(r, ("As_x_req_mm2_m", "As_x_req_mm2", "as_x_req_mm2"), 0.0)
    As_y_req = _get_first_float(r, ("As_y_req_mm2_m", "As_y_req_mm2", "as_y_req_mm2"), 0.0)
    # Nếu dict cũ không tách As_req -> lấy mốc từ phương án mặc định trước khi sửa
    snap = r.get("_auto_snapshot", {})
    if As_x_req <= 0:
        d0x, s0x = parse_mesh_label(snap.get("rebar_x_label", "Ø12a150"), 12, 150)
        As_x_req = round(0.85 * mesh_area_mm2_m(d0x, s0x), 1)
    if As_y_req <= 0:
        d0y, s0y = parse_mesh_label(snap.get("rebar_y_label", "Ø12a150"), 12, 150)
        As_y_req = round(0.85 * mesh_area_mm2_m(d0y, s0y), 1)

    As_x_prov = mesh_area_mm2_m(dx_mm, sx_mm)
    As_y_prov = mesh_area_mm2_m(dy_mm, sy_mm)
    Mux, xix, mux = _flexural_capacity_kNm(1000.0, h0, As_x_prov, mat["Rb"], mat["Rs"], mat["xi_R"])
    Muy, xiy, muy = _flexural_capacity_kNm(1000.0, h0, As_y_prov, mat["Rb"], mat["Rs"], mat["xi_R"])

    checks: List[Dict[str, Any]] = []
    issues: List[str] = []

    for axis_lbl, d_v, s_v, req_v, prov_v, mu_cap, mu_p in [
        ("Thép đáy phương X", dx_mm, sx_mm, As_x_req, As_x_prov, Mux, mux),
        ("Thép đáy phương Y", dy_mm, sy_mm, As_y_req, As_y_prov, Muy, muy),
    ]:
        loc_iss = []
        if prov_v < req_v - 1e-3:
            loc_iss.append(f"As chọn ({prov_v:.0f}) < As yc ({req_v:.0f} mm²/m)")
        if d_v < 10:
            loc_iss.append("Đường kính thép móng < Ø10")
        if s_v > 200:
            loc_iss.append("Bước thép móng > 200 mm")
        if mu_p < 0.10:
            loc_iss.append(f"μ ({mu_p:.2f}%) < 0.10%")
        issues.extend([f"{axis_lbl}: {x}" for x in loc_iss])
        checks.append(
            {
                "Hạng mục": axis_lbl,
                "Thép chọn": f"Ø{d_v}a{s_v}",
                "As yc / chọn (mm²/m)": f"{req_v:.0f} / {prov_v:.0f}",
                "Mu (kNm/m)": mu_cap,
                "μ (%)": mu_p,
                "Kết quả": "✅ ĐẠT" if not loc_iss else "❌ KHÔNG ĐẠT",
                "Ghi chú": "Đạt TCVN 5574" if not loc_iss else "; ".join(loc_iss),
            }
        )

    r["rebar_x_label"] = f"Ø{dx_mm}a{sx_mm}"
    r["rebar_y_label"] = f"Ø{dy_mm}a{sy_mm}"
    if "As_x_prov_mm2" in r:
        r["As_x_prov_mm2"] = As_x_prov
    r["As_x_prov_mm2"] = As_x_prov
    r["As_y_prov_mm2"] = As_y_prov
    r["As_x_prov_mm2_m"] = As_x_prov
    r["As_y_prov_mm2_m"] = As_y_prov

    if r.get("foundation_type") == "Móng băng" and beam_top_cfg and beam_bot_cfg and beam_stirrup_cfg:
        nt, dt = int(beam_top_cfg[0]), int(beam_top_cfg[1])
        nb, db = int(beam_bot_cfg[0]), int(beam_bot_cfg[1])
        dw, sw = int(beam_stirrup_cfg[0]), int(beam_stirrup_cfg[1])
        r["extra_beam_rebar"] = f"Trên {nt}Ø{dt} | Dưới {nb}Ø{db} | Đai Ø{dw}a{sw}"
        checks.append(
            {
                "Hạng mục": "Dầm móng băng",
                "Thép chọn": r["extra_beam_rebar"],
                "As yc / chọn (mm²/m)": f"Trên {bar_area_mm2(dt, nt):.0f} / Dưới {bar_area_mm2(db, nb):.0f} mm²",
                "Mu (kNm/m)": 0.0,
                "μ (%)": 0.0,
                "Kết quả": "✅ ĐẠT" if (nt >= 2 and nb >= 2 and dt >= 14 and db >= 14) else "❌ KHÔNG ĐẠT",
                "Ghi chú": "Cấu tạo dầm móng băng (≥ Ø14)",
            }
        )
        if dt < 14 or db < 14:
            issues.append("Dầm móng băng: thép dọc nên ≥ Ø14")

    # Giữ nguyên điều kiện nền / cọc / chọc thủng
    punch_ok = float(r.get("punch_force_kN", 0.0)) <= float(r.get("punch_capacity_kN", 1e9)) + 1e-3
    geo_ok = True
    if r.get("foundation_type") == "Móng cọc ép":
        geo_ok = float(r.get("P_max_pile_kN", 0.0)) <= float(r.get("P_allow_pile_kN", 1e9)) + 1e-3
    else:
        geo_ok = float(r.get("p_base_std_kPa", 0.0)) <= float(r.get("R0_allow_kPa", 1e9)) + 1e-3

    overall_ok = (len(issues) == 0) and punch_ok and geo_ok
    r["overall_status"] = "ĐẠT" if overall_ok else "KHÔNG ĐẠT"
    r["rebar_source"] = "Người dùng chọn"
    report = {"overall_ok": overall_ok, "checks": checks, "issues": issues}
    r["user_check_report"] = report
    return report


# ==============================================================================
# 5. KIỂM TRA LẠI CỐT THÉP CẦU THANG
# ==============================================================================
def verify_and_apply_stair_rebar(
    r: Dict[str, Any],
    bot_cfg: Tuple[int, int],
    top_cfg: Tuple[int, int],
    dist_cfg: Tuple[int, int],
    concrete_grade: str,
    rebar_grade: str,
) -> Dict[str, Any]:
    _ensure_auto_snapshot(r)
    mat = _get_mat_props(concrete_grade, rebar_grade)
    waist_mm = float(r.get("waist_mm", r.get("waist_thickness_mm", 130)) or 130)
    h0 = max(70.0, waist_mm - 22.0)

    snap = r.get("_auto_snapshot", {})
    As_bot_req = _get_first_float(r, ("As_bot_req_mm2", "As_main_req_mm2"), 0.0)
    As_top_req = _get_first_float(r, ("As_top_req_mm2", "As_sup_req_mm2"), 0.0)
    if As_bot_req <= 0:
        d0, s0 = parse_mesh_label(snap.get("main_bot_label", "Ø10a150"), 10, 150)
        As_bot_req = round(0.85 * mesh_area_mm2_m(d0, s0), 1)
    if As_top_req <= 0:
        d0, s0 = parse_mesh_label(snap.get("top_sup_label", "Ø10a150"), 10, 150)
        As_top_req = round(0.85 * mesh_area_mm2_m(d0, s0), 1)

    db, sb = int(bot_cfg[0]), int(bot_cfg[1])
    dt, st_s = int(top_cfg[0]), int(top_cfg[1])
    dd, sd = int(dist_cfg[0]), int(dist_cfg[1])

    As_bot = mesh_area_mm2_m(db, sb)
    As_top = mesh_area_mm2_m(dt, st_s)
    As_dist = mesh_area_mm2_m(dd, sd)

    Mub, _, mub = _flexural_capacity_kNm(1000.0, h0, As_bot, mat["Rb"], mat["Rs"], mat["xi_R"])
    Mut, _, mut = _flexural_capacity_kNm(1000.0, h0, As_top, mat["Rb"], mat["Rs"], mat["xi_R"])

    issues: List[str] = []
    if As_bot < As_bot_req - 1e-3:
        issues.append(f"Thép dưới ({As_bot:.0f}) < As yc ({As_bot_req:.0f} mm²/m)")
    if As_top < As_top_req - 1e-3:
        issues.append(f"Thép mũ gối ({As_top:.0f}) < As yc ({As_top_req:.0f} mm²/m)")
    if As_dist < 0.20 * As_bot:
        issues.append(f"Thép phân bố ({As_dist:.0f}) < 20% thép chịu lực ({0.2*As_bot:.0f} mm²/m)")
    if sb > 200 or st_s > 200:
        issues.append("Bước thép chịu lực bản thang > 200 mm")

    r["main_bot_label"] = f"Ø{db}a{sb}"
    r["top_sup_label"] = f"Ø{dt}a{st_s}"
    r["dist_rebar_label"] = f"Ø{dd}a{sd}"
    defl_ok = float(r.get("est_deflection_mm", 0.0)) <= float(r.get("allow_deflection_mm", 999.0)) + 1e-6
    ok = (len(issues) == 0) and defl_ok
    r["overall_status"] = "ĐẠT" if ok else "KHÔNG ĐẠT"
    r["rebar_source"] = "Người dùng chọn"

    checks = [
        {"Vị trí": "Thép chịu lực lớp dưới", "Thép chọn": r["main_bot_label"], "As yc / chọn (mm²/m)": f"{As_bot_req:.0f} / {As_bot:.0f}", "Mu (kNm/m)": Mub, "Kết quả": "✅ ĐẠT" if As_bot >= As_bot_req - 1e-3 else "❌ KHÔNG ĐẠT"},
        {"Vị trí": "Thép mũ gối trên", "Thép chọn": r["top_sup_label"], "As yc / chọn (mm²/m)": f"{As_top_req:.0f} / {As_top:.0f}", "Mu (kNm/m)": Mut, "Kết quả": "✅ ĐẠT" if As_top >= As_top_req - 1e-3 else "❌ KHÔNG ĐẠT"},
        {"Vị trí": "Thép phân bố ngang bậc", "Thép chọn": r["dist_rebar_label"], "As yc / chọn (mm²/m)": f"≥{0.2*As_bot:.0f} / {As_dist:.0f}", "Mu (kNm/m)": 0.0, "Kết quả": "✅ ĐẠT" if As_dist >= 0.2 * As_bot else "❌ KHÔNG ĐẠT"},
    ]
    report = {"overall_ok": ok, "checks": checks, "issues": issues}
    r["user_check_report"] = report
    return report
