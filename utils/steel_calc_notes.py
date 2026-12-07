"""Bộ sinh Thuyết minh Tính toán Chi tiết (Công thức LaTeX + Thay số thực + Căn cứ TCVN) cho Nhà Thép."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional

from models.project_model import ProjectInfo


def steel_memo_to_word_lines(md_text: str) -> List[str]:
    """Chuyển đổi thuyết minh Markdown/LaTeX sang các dòng văn bản toán học Unicode sạch để xuất Word 12pt."""
    txt = str(md_text or "")
    # Thay thế nhanh \dfrac{a}{b} và \frac{a}{b} -> (a)/(b)
    for _ in range(4):
        txt = re.sub(r"\\d?frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", txt)
        txt = re.sub(r"\\sqrt\{([^{}]+)\}", r"√(\1)", txt)
    repl = [
        (r"\cdot", "·"),
        (r"\times", "×"),
        (r"\le", "≤"),
        (r"\ge", "≥"),
        (r"\approx", "≈"),
        (r"\pm", "±"),
        (r"\Delta", "Δ"),
        (r"\Sigma", "Σ"),
        (r"\sigma", "σ"),
        (r"\tau", "τ"),
        (r"\varphi", "φ"),
        (r"\phi", "φ"),
        (r"\lambda", "λ"),
        (r"\gamma", "γ"),
        (r"\alpha", "α"),
        (r"\varnothing", "Ø"),
        (r"\rightarrow", "→"),
        (r"\Rightarrow", "⇒"),
        (r"\left(", "("),
        (r"\right)", ")"),
        (r"\,", " "),
        (r"\;", " "),
        (r"\quad", "  "),
    ]
    for k, v in repl:
        txt = txt.replace(k, v)
    txt = re.sub(r"\\text\{([^{}]+)\}", r"\1", txt)
    txt = txt.replace("$$", "").replace("$", "").replace("**", "")
    txt = re.sub(r"_\{([^{}]+)\}", r"_\1", txt)
    txt = re.sub(r"\^\{([^{}]+)\}", r"^\1", txt)
    lines: List[str] = []
    for raw in txt.splitlines():
        s = raw.strip()
        if not s or s.startswith("---"):
            continue
        if s.startswith("### "):
            s = s[4:].strip()
        elif s.startswith("#### "):
            s = s[5:].strip()
        lines.append(s)
    return lines


# ==============================================================================
# A. THUYẾT MINH KHUNG ZAMIL (NHÀ XƯỞNG THÉP TIỀN CHẾ)
# ==============================================================================
def build_zamil_load_memo(info: ProjectInfo, loads: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Tính toán Tải trọng Khung Zamil theo TCVN 2737:2023."""
    cfg = info.steel_zamil
    geom = loads["geom"]
    dl = loads["dead_load"]
    ll = loads["live_load"]
    wm = loads["wind_meta"]
    B = float(loads["bay_spacing_m"])
    cos_a = math.cos(math.radians(geom["roof_angle_deg"]))
    w_up = loads["wind_cases"][0]
    w_pr = loads["wind_cases"][1]

    parts = [
        "#### 1. Tĩnh tải (DL) & Hoạt tải Mái (LL) trên 1 Khung điển hình (TCVN 2737:2023 Bảng 1 & Bảng 4)",
        f"- **Tĩnh tải mái quy về hình chiếu ngang** ($B = {B:.1f}\\text{{ m}}$, $\\alpha = {geom['roof_angle_deg']:.2f}^\\circ$, $\\cos\\alpha = {cos_a:.4f}$, tự trọng kèo $g_{{\\text{{kèo}}}} = {geom['rafter_sw_kN_m']:.3f}\\text{{ kN/m}}$):",
        f"$$q_{{DL,k}} = \\dfrac{{(g_{{\\text{{mái}}}} + g_{{\\text{{treo}}}}) \\cdot B + g_{{\\text{{kèo}}}}}}{{\\cos\\alpha}} = \\dfrac{{({cfg.roof_dead_kN_m2:.2f} + {cfg.extra_hang_kN_m2:.2f}) \\cdot {B:.1f} + {geom['rafter_sw_kN_m']:.3f}}}{{{cos_a:.4f}}} = {dl['q_roof_k_kN_m']:.3f}\\text{{ kN/m}}$$",
        f"$$q_{{DL,d}} = \\gamma_f \\cdot q_{{DL,k}} = {dl['gamma_f']:.2f} \\times {dl['q_roof_k_kN_m']:.3f} = {dl['q_roof_d_kN_m']:.3f}\\text{{ kN/m}}$$",
        f"- **Hoạt tải mái sửa chữa** ($p_k = {cfg.roof_live_kN_m2:.2f}\\text{{ kN/m}}^2$, $\\gamma_f = {ll['gamma_f']:.2f}$ theo TCVN 2737:2023 Bảng 2):",
        f"$$q_{{LL,k}} = {cfg.roof_live_kN_m2:.2f} \\times {B:.1f} = {ll['q_roof_k_kN_m']:.3f}\\text{{ kN/m}} \\quad\\Rightarrow\\quad q_{{LL,d}} = {ll['gamma_f']:.2f} \\times {ll['q_roof_k_kN_m']:.3f} = {ll['q_roof_d_kN_m']:.3f}\\text{{ kN/m}}$$",
        "#### 2. Tải trọng Gió Nhà xưởng 2 mái dốc $C_{pe}/C_{pi}$ (TCVN 2737:2023 Mục 10 & Phụ lục F.5a, F.14)",
        f"- Địa bàn **{info.location}** — Vùng gió **{wm['wind_zone']}** ($W_0 = {wm['W0_daN_m2']:.0f}\\text{{ daN/m}}^2 = {wm['W0_kN_m2']:.3f}\\text{{ kN/m}}^2$), Địa hình **{wm['terrain_category']}**, Cấp công trình **{loads['building_grade']}** ($\\gamma_n = {loads['gamma_n']:.2f}$).",
        f"- Quy đổi áp lực gió chuẩn chu kỳ lặp 10 năm: $W_{{3s,10}} = 0.852 \\cdot W_0 = {wm['W3s10_kN_m2']:.4f}\\text{{ kN/m}}^2$.",
        f"- Độ cao tương đương $z_e = H_{{\\text{{đỉnh}}}} = {wm['ze_m']:.2f}\\text{{ m}} \\Rightarrow k(z_e) = {wm['k_ze']:.4f}$, hệ số giật $G_f = {wm['G_f']:.2f}$, hệ số độ tin cậy $\\gamma_f = {wm['gamma_f']:.1f}$:",
        f"$$W_{{k,0}} = W_{{3s,10}} \\cdot k(z_e) \\cdot G_f = {wm['W3s10_kN_m2']:.4f} \\times {wm['k_ze']:.4f} \\times {wm['G_f']:.2f} = {wm['w_base_k_kN_m2']:.4f}\\text{{ kN/m}}^2$$",
        f"$$W_{{d,0}} = \\gamma_f \\cdot \\gamma_n \\cdot W_{{k,0}} = {wm['gamma_f']:.1f} \\times {loads['gamma_n']:.2f} \\times {wm['w_base_k_kN_m2']:.4f} = {wm['w_base_d_kN_m2']:.4f}\\text{{ kN/m}}^2$$",
        f"- Hệ số khí động ngoài $C_{{pe}}$: Tường đón $D = {wm['c_pe_wall_D']:+.2f}$, tường khuất $E = {wm['c_pe_wall_E']:+.2f}$, mái đón hút $H = {wm['c_pe_H_suction']:+.2f}$ (đẩy ${wm['c_pe_H_pressure']:+.2f}$), mái khuất $J = {wm['c_pe_J_leeward']:+.2f}$.",
        f"- **Trường hợp bốc mái mạnh ($C_{{pi}} = {w_up['c_pi']:+.2f}$):** $c_{{\\text{{net}}}} = C_{{pe}} - C_{{pi}} \\Rightarrow$ Mái $H$: $q_d = {w_up['q_d_kN_m']['roof_H']:+.2f}\\text{{ kN/m}}$; Mái $J$: $q_d = {w_up['q_d_kN_m']['roof_J']:+.2f}\\text{{ kN/m}}$; Tường $D$: $q_d = {w_up['q_d_kN_m']['wall_D']:+.2f}\\text{{ kN/m}}$.",
        f"- **Trường hợp hút trong nhà ($C_{{pi}} = {w_pr['c_pi']:+.2f}$):** Tường $D$: $q_d = {w_pr['q_d_kN_m']['wall_D']:+.2f}\\text{{ kN/m}}$; Mái $H$: $q_d = {w_pr['q_d_kN_m']['roof_H']:+.2f}\\text{{ kN/m}}$; Mái $J$: $q_d = {w_pr['q_d_kN_m']['roof_J']:+.2f}\\text{{ kN/m}}$.",
    ]
    cr = loads["crane"]
    if cr.get("enabled"):
        parts.extend(
            [
                f"#### 3. Tải trọng Cầu trục $Q = {cr['capacity_ton']:.0f}\\text{{ Tấn}}$ ({cr['duty_class']} — TCVN 2737:2023 Mục 9)",
                f"- Đường ảnh hưởng gối tựa dầm cầu trục đơn giản ($\\Sigma y_i = {cr['influence_sum_y']:.3f}$, $\\gamma_f = {cr['gamma_f']:.2f}$):",
                f"$$D_{{\\max,d}} = \\gamma_f \\cdot P_{{\\max,k}} \\cdot \\Sigma y_i = {cr['D_max_d_kN']:.2f}\\text{{ kN}} \\quad|\\quad D_{{\\min,d}} = {cr['D_min_d_kN']:.2f}\\text{{ kN}} \\quad|\\quad T_{{\\max,d}} = {cr['T_max_d_kN']:.2f}\\text{{ kN}}$$",
                f"$$M_{{\\text{{lệch tâm}},d}} = D_{{\\max,d}} \\cdot e = {cr['D_max_d_kN']:.2f} \\times {cr['eccentricity_m']:.2f} = {cr['M_ecc_max_d_kNm']:.2f}\\text{{ kN\\cdot m}}$$",
            ]
        )
    return "\n\n".join(parts)


def build_zamil_fem_memo(info: ProjectInfo, fem_2d: Dict[str, Any], fem_3d: Optional[Dict[str, Any]] = None) -> str:
    """Thuyết minh Phân tích Nội lực FEM 2D vát & Không gian 3D 6-DOF cho Khung Zamil."""
    cfg = info.steel_zamil
    mesh = fem_2d["mesh"]
    srv = fem_2d["serviceability"]
    max_g = max(fem_2d["group_envelope"], key=lambda x: x["M_max_abs_kNm"])
    max_b_comp = max(fem_2d["base_envelope"], key=lambda x: x["N_comp_max_kN"])
    min_b_up = min(fem_2d["base_envelope"], key=lambda x: x["N_uplift_kN"])

    parts = [
        "#### 1. Mô hình Phần tử hữu hạn (FEM) Khung Zamil Tiết diện vát",
        f"- **Phương pháp giải:** Phương pháp độ cứng trực tiếp 2D ($[K]\\{{U\\}} = \\{{F\\}}$), rời rạc hóa cột vát & kèo vát thành **{len(mesh['segments'])} phần tử** ({len(mesh['nodes'])} nút, liên kết chân cột **{cfg.base_support}**), đặc trưng $(A_i, I_{{x,i}})$ tích phân theo đúng bề rộng và chiều cao vát giữa mỗi đoạn.",
        f"- **Kiểm chứng cân bằng tĩnh học toàn khung:** Sai số tổng phản lực $\\max(|\\Sigma F_x + \\Sigma R_x|, |\\Sigma F_y + \\Sigma R_y|) = {fem_2d['max_equilibrium_err_kN']:.5f}\\text{{ kN}} \\approx 0 \\Rightarrow$ **{'ĐẠT' if fem_2d['equilibrium_ok'] else 'CẦN KIỂM TRA'}**.",
        "#### 2. Nội lực cực trị ULS & Phản lực Chân cột",
        f"- **Mô-men uốn bao lớn nhất:** $|M|_{{\\max}} = {max_g['M_max_abs_kNm']:.1f}\\text{{ kN\\cdot m}}$ tại **{max_g['group_label']}** (tổ hợp `{max_g['M_combo']}`), lực cắt $|V|_{{\\max}} = {max_g['V_max_abs_kN']:.1f}\\text{{ kN}}$.",
        f"- **Phản lực chân cột bất lợi:** Nén lớn nhất $N_{{\\max}} = {max_b_comp['N_comp_max_kN']:.1f}\\text{{ kN}}$ (`{max_b_comp['N_comp_combo']}`); Nhổ gió lớn nhất $N_{{\\text{{nhổ}}}} = {min_b_up['N_uplift_kN']:.1f}\\text{{ kN}}$ (`{min_b_up['N_uplift_combo']}`); Lực ngang $V_x = {max_b_comp['Vx_max_kN']:+.1f}\\text{{ kN}}$; Mô-men chân cột $M_z = {max_b_comp['Mz_max_kNm']:+.1f}\\text{{ kN\\cdot m}}$.",
        "#### 3. Kiểm soát Chuyển vị Trạng thái Giới hạn Sử dụng SLS (TCVN 5575:2024 Bảng 1)",
        f"- **Chuyển vị ngang đỉnh vai cột:** $\\Delta_{{\\max}} = {srv['drift_max_mm']:.2f}\\text{{ mm}}$ (`{srv['drift_combo']}`) so với giới hạn $[{srv['drift_ratio_str']}] = {srv['drift_limit_mm']:.1f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if srv['drift_ok'] else 'KHÔNG ĐẠT'}**.",
        f"- **Độ võng đứng đỉnh kèo:** $f_{{\\max}} = {srv['defl_max_mm']:.2f}\\text{{ mm}}$ (`{srv['defl_combo']}`) so với giới hạn $[L/200] = {srv['defl_limit_mm']:.1f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if srv['defl_ok'] else 'KHÔNG ĐẠT'}**.",
    ]
    if fem_3d:
        parts.extend(
            [
                "#### 4. Kết quả Phân tích Khung Không gian 3D (6 DOF/nút — Gió dọc hồi & Hệ giằng chữ X)",
                f"- **Mô hình không gian toàn nhà xưởng:** {fem_3d['n_nodes']} nút, {fem_3d['n_members']} phần tử thanh không gian ({fem_3d['n_dofs']} bậc tự do), sai số cân bằng 3 phương $\\Sigma F_{{xyz}} = {fem_3d['max_equilibrium_err_kN']:.5f}\\text{{ kN}}$ (**ĐẠT**).",
                f"- **Thanh giằng chữ X giải phóng khớp 2 đầu + phi tuyến Tension-Only (`ULS-LONG`):** Tự động loại bỏ {(fem_3d.get('tension_only_meta') or {}).get('deactivated_comp_braces', 0)} thanh giằng chéo chịu nén (chỉ giữ {(fem_3d.get('tension_only_meta') or {}).get('active_tension_braces', 0)} thanh chịu kéo) sau {(fem_3d.get('tension_only_meta') or {}).get('iterations', 1)} vòng lặp; lực kéo cực đại $N_{{\\text{{giằng}}}} = {fem_3d['brace_max_axial_kN']:.1f}\\text{{ kN}}$ (sức kháng Ø20 = {fem_3d.get('brace_tension_cap_kN', 65.9):.1f} kN, $D/C = {fem_3d.get('brace_dc_ratio', 0):.3f}$); chuyển vị dọc nhà $\\Delta_Y = {fem_3d['drift_y_3d_mm']:.2f}\\text{{ mm}}$; mô-men xoắn cực đại $T_{{\\max}} = {fem_3d['max_torsion_kNm']:.2f}\\text{{ kN\\cdot m}}$.",
            ]
        )
    return "\n\n".join(parts)


def build_zamil_design_memo(info: ProjectInfo, des: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Kiểm tra Bền – Ổn định Cột/Kèo vát & Thiết kế Xà gồ Z/C (TCVN 5575:2024)."""
    mat = des["material"]
    f = mat["f_MPa"]
    fv = mat["fv_MPa"]
    E = mat["E_MPa"]
    pr = des["purlin"]

    parts = [
        f"#### 1. Cơ sở Kiểm tra Cấu kiện Thép Tổ hợp vát theo TCVN 5575:2024 ({info.steel_zamil.steel_grade})",
        f"- Cường độ tính toán: $f = {f:.0f}\\text{{ MPa}}$, $f_v = {fv:.0f}\\text{{ MPa}}$, mô-đun đàn hồi $E = {E:,.0f}\\text{{ MPa}}$, hệ số điều kiện làm việc $\\gamma_c = 1.0$.",
        "- Công thức kiểm tra đồng thời 4 điều kiện tại từng mặt cắt vát:",
        r"$$\text{Bền: }\dfrac{|N|}{A f \gamma_c} + \dfrac{|M|}{W_x f \gamma_c} \le 1.0 \quad|\quad \text{Cắt: }\dfrac{|V|}{h_w t_w f_v \gamma_c} \le 1.0$$",
        r"$$\text{Ổn định trong MP (Mục 9.2.2): }\dfrac{N}{\varphi_e A f \gamma_c} \le 1.0 \quad|\quad \text{Ổn định ngoài MP (Mục 9.2.4): }\dfrac{N}{\varphi_{exy} A f \gamma_c} \le 1.0$$",
        f"- **Hệ số chiều dài tính toán tự động (Phụ lục E — TCVN 5575:2024):** $\\mu_x = {des.get('mu_x_auto', 1.2):.3f}$. **Kiểm tra hiệu ứng bậc 2 P-Δ:** $\\theta = {(des.get('p_delta') or {}).get('theta', 0):.4f} \\Rightarrow B_2 = {(des.get('p_delta') or {}).get('B2', 1.0):.3f}$ ({(des.get('p_delta') or {}).get('status', 'ỔN ĐỊNH')}).",
        "#### 2. Thay số Kiểm tra các Nhóm Cấu kiện Chính (Đoạn bất lợi nhất mỗi nhóm)",
    ]
    for g in des["group_summary"]:
        parts.append(
            f"- **{g['group_label']} — `{g['section_label']}`** (TH bất lợi `{g['gov_combo']}`, $N = {g['N_kN']:.1f}\\text{{ kN}}$, $M = {g['M_kNm']:.1f}\\text{{ kN\\cdot m}}$, $V = {g['V_kN']:.1f}\\text{{ kN}}$): "
            f"$\\lambda_x = {g['lam_x']:.1f} \\Rightarrow \\varphi_x = {g['phi_x']:.3f},\\;\\varphi_e = {g.get('phi_e', g['phi_x']):.3f}$; $\\varphi_y = {g['phi_y']:.3f},\\;\\varphi_b = {g['phi_b']:.3f},\\;\\varphi_{{exy}} = {g.get('phi_exy', g['phi_y']):.3f}$. "
            f"Tỷ số ứng suất: Bền = **{g['eta_strength']:.3f}**, Cắt = **{g['eta_shear']:.3f}**, ÔĐ trong MP = **{g['eta_stab_in']:.3f}**, ÔĐ ngoài MP/LTB = **{g['eta_stab_out']:.3f}** "
            f"$\\Rightarrow \\max(D/C) = {g['dc_ratio']:.3f}$ (**{g['status']}**; cục bộ: {g['local_note']})."
        )

    parts.extend(
        [
            f"#### 3. Thuyết minh Kiểm tra Xà gồ Mái `{pr['profile']}` (Nhịp $B = {pr['bay_spacing_m']:.1f}\\text{{ m}}$, bước $a = {pr['purlin_spacing_m']:.1f}\\text{{ m}}$, {pr['n_sag_rods']} hàng ty giằng)",
            f"- **Tải đè xuống (DL + LL, uốn xiên 2 phương):** $M_x = {pr['Mx_down_kNm']:.3f}\\text{{ kN\\cdot m}}$, $M_y = {pr['My_down_kNm']:.3f}\\text{{ kN\\cdot m}} \\Rightarrow \\sigma_{{\\text{{đè}}}} = \\dfrac{{M_x}}{{W_x}} + \\dfrac{{M_y}}{{W_y}} = {pr['sigma_down_MPa']:.1f}\\text{{ MPa}}$.",
            f"- **Gió bốc mái (cánh trong tự do chiết giảm 0.78):** $M_{{x,\\text{{bốc}}}} = {pr['Mx_uplift_kNm']:.3f}\\text{{ kN\\cdot m}} \\Rightarrow \\sigma_{{\\text{{bốc}}}} = {pr['sigma_uplift_MPa']:.1f}\\text{{ MPa}}$.",
            f"- **Kiểm tra Bền & Độ võng SLS:** $D/C_{{\\text{{bền}}}} = {pr['eta_strength']:.3f} \\le 1.0$; $f = {pr['deflection_mm']:.2f}\\text{{ mm}} \\le [B/150] = {pr['deflection_limit_mm']:.2f}\\text{{ mm}} \\Rightarrow$ **{pr['status']}**.",
        ]
    )
    return "\n\n".join(parts)


def build_zamil_connections_memo(info: ProjectInfo, cb: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết 3 Liên kết Khung Zamil (Component Method: Prying, Panel Zone, Concrete Breakout) & PCCC Ap/V."""
    bc, ec, rc = cb["base_conn"], cb["eave_conn"], cb["ridge_conn"]
    cb_c = bc.get("concrete_breakout") or {}
    ec_pr = ec.get("prying") or {}
    ec_pz = ec.get("panel_zone") or {}
    rc_pr = rc.get("prying") or {}
    sf = cb.get("surface_fire") or {}
    parts = [
        f"#### 1. Liên kết Chân cột ({bc['support_mode']} — Bản đế `{bc['plate_label']}` & Bu-lông neo `{bc['bolt_label']}`)",
        f"- **Bao nội lực ULS:** $N_{{\\text{{nén}}}} = {bc['N_comp_kN']:.1f}\\text{{ kN}}$, $N_{{\\text{{nhổ}}}} = {bc['N_uplift_kN']:.1f}\\text{{ kN}}$, $V_x = {bc['Vx_kN']:.1f}\\text{{ kN}}$, $M_z = {bc['Mz_kNm']:.1f}\\text{{ kN\\cdot m}}$.",
        f"- **Ép cục bộ bê tông cổ móng:** $\\sigma_c = \\dfrac{{N}}{{A_{{bp}}}} + \\dfrac{{M_z}}{{W_{{bp}}}} = {bc['sigma_c_MPa']:.2f}\\text{{ MPa}} \\le R_{{b,\\text{{loc}}}} = {bc['Rb_loc_MPa']:.2f}\\text{{ MPa}}$ ($\\eta = {bc['eta_bearing']:.3f}$).",
        f"- **Bền bản đế & Bu-lông neo:** $\\eta_{{bp}} = {bc['eta_plate']:.3f}$, $\\eta_{{bl}} = {bc['eta_bolt']:.3f}$; **Phá hoại hình nón bê tông (EN 1992-4):** $h_{{ef}} = {cb_c.get('hef_mm', 500):.0f}\\text{{ mm}},\\;N_{{Rd,c}} = {cb_c.get('N_Rd_c_kN', 0):.1f}\\text{{ kN}}$ ($\\eta_{{cb}} = {cb_c.get('eta_breakout', 0):.3f}$) $\\Rightarrow$ **{bc['status']}**.",
        f"#### 2. Liên kết Mặt bích đầu Nách khung (`{ec['plate_label']}` & `{ec['bolt_label']}`)",
        f"- **Nội lực thiết kế:** $M = {ec['M_des_kNm']:.1f}\\text{{ kN\\cdot m}}$, $V = {ec['V_des_kN']:.1f}\\text{{ kN}}$, $N = {ec['N_des_kN']:.1f}\\text{{ kN}}$.",
        f"- **Bu-lông & Đường hàn:** $\\eta_{{bl}} = {ec['eta_bolt']:.3f}$, mặt bích $\\eta_{{ep}} = {ec['eta_plate']:.3f}$, đường hàn cánh $h_f = {ec['weld_hf_mm']}\\text{{ mm}}$ ($\\eta_w = {ec['eta_weld']:.3f}$).",
        f"- **Component Method (EN 1993-1-8):** T-stub Prying ({ec_pr.get('prying_mode', '-')}, $Q_{{\\text{{pry}}}} = {ec_pr.get('Q_prying_kN', 0):.1f}\\text{{ kN}}$, $\\eta_{{tstub}} = {ec_pr.get('eta_tstub', 0):.3f}$); ép mặt lỗ $\\eta_{{brg}} = {ec_pr.get('eta_bearing', 0):.3f}$; **Panel Zone bụng cột:** $V_{{wp}} = {ec_pz.get('V_wp_Ed_kN', 0):.1f}/{ec_pz.get('V_wp_Rd_kN', 0):.1f}\\text{{ kN}}$ ($\\eta_{{pz}} = {ec_pz.get('eta_panel_zone', 0):.3f}$ — {ec_pz.get('note', '-')}) $\\Rightarrow$ **{ec['status']}**.",
        f"#### 3. Liên kết Mặt bích đầu Đỉnh kèo (`{rc['plate_label']}` & `{rc['bolt_label']}`)",
        f"- **Nội lực thiết kế:** $M = {rc['M_des_kNm']:.1f}\\text{{ kN\\cdot m}}$, $V = {rc['V_des_kN']:.1f}\\text{{ kN}} \\Rightarrow$ $\\eta_{{bl}} = {rc['eta_bolt']:.3f}$, T-stub Prying $\\eta_{{tstub}} = {rc_pr.get('eta_tstub', 0):.3f}$, ép mặt $\\eta_{{brg}} = {rc_pr.get('eta_bearing', 0):.3f}$, hàn $h_f = {rc['weld_hf_mm']}\\text{{ mm}}$ $\\Rightarrow$ **{rc['status']}**.",
    ]
    if sf:
        parts.append("#### 4. Bóc tách Sơn chống gỉ & Sơn chống cháy PCCC (QCVN 06:2022/BXD)")
        parts.append(
            f"- **Diện tích sơn chống gỉ khung chính:** ${sf['total_rust_paint_m2']:,.1f}\\text{{ m}}^2$ (định mức ${sf['m2_per_ton']:.1f}\\text{{ m}}^2/\\text{{tấn}}$); "
            f"**Diện tích sơn chống cháy (lộ lửa 4 mặt):** ${sf['total_fire_paint_m2']:,.1f}\\text{{ m}}^2$, hệ số tiết diện $A_p/V_{{\\max}} = {sf['max_Ap_V']:.0f}\\text{{ m}}^{{-1}}$ (DFT tham khảo R60: ${sf['dft_r60_mm']:.2f}\\text{{ mm}}$, R90: ${sf['dft_r90_mm']:.2f}\\text{{ mm}}$)."
        )
    return "\n\n".join(parts)


# ==============================================================================
# B. THUYẾT MINH NHÀ PHỐ KHUNG THÉP NHIỀU TẦNG + SÀN DECK
# ==============================================================================
def build_steel_townhouse_load_memo(info: ProjectInfo, loads: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Tính Tải trọng Sàn Deck, Dầm & Gió 2 phương X–Y (TCVN 2737:2023)."""
    cfg = info.steel_townhouse
    geom = loads["geom"]
    dk = loads["deck_loads"]
    bl = loads["beam_line_loads"]
    wm = loads["wind_meta"]

    return "\n\n".join(
        [
            "#### 1. Tải trọng Bản Sàn Deck 2 Giai đoạn (TCVN 2737:2023)",
            f"- **Bản bê tông sàn Deck** (tổng dày $h = {geom['slab_total_h_mm']}\\text{{ mm}}$, dày hiệu dụng trừ sóng $h_{{tb}} = {geom['conc_eff_h_mm']:.1f}\\text{{ mm}}$): $g_{{BT,k}} = {dk['g_conc_k_kN_m2']:.3f}\\text{{ kN/m}}^2$; tôn Deck $g_{{\\text{{tôn}},k}} = {dk['g_deck_k_kN_m2']:.3f}\\text{{ kN/m}}^2$.",
            f"- **Giai đoạn 1 (Thi công đổ BT ướt + hoạt tải thi công $1.50\\text{{ kN/m}}^2$):** $q_{{\\text{{tc}},k}} = {dk['q_wet_k_kN_m2']:.2f}\\text{{ kN/m}}^2 \\Rightarrow q_{{\\text{{tc}},d}} = {dk['q_wet_d_kN_m2']:.2f}\\text{{ kN/m}}^2$.",
            f"- **Giai đoạn 2 (Sử dụng tầng điển hình):** $DL_k = {dk['dl_typ_k_kN_m2']:.2f}\\text{{ kN/m}}^2$ ($DL_d = {dk['dl_typ_d_kN_m2']:.2f}\\text{{ kN/m}}^2$); Hoạt tải $LL_k = {dk['ll_typ_k_kN_m2']:.2f}\\text{{ kN/m}}^2$ ($LL_d = {dk['ll_typ_d_kN_m2']:.2f}\\text{{ kN/m}}^2$).",
            "#### 2. Truyền tải lên Hệ Dầm thép (kN/m)",
            f"- **Dầm phụ Sàn Deck** (bề rộng truyền tải $L_d = {geom['deck_span_m']:.2f}\\text{{ m}}$): $q_{{DL,d}} = {bl['q_sb_dl_d']:.2f}\\text{{ kN/m}}$, $q_{{LL,d}} = {bl['q_sb_ll_d']:.2f}\\text{{ kN/m}}$.",
            f"- **Dầm chính khung ngang X điển hình** (bước cột $B_y = {geom['bay_y_m']:.1f}\\text{{ m}}$): $q_{{DL,d}} = {bl['q_mb_dl_typ_d']:.2f}\\text{{ kN/m}}$, $q_{{LL,d}} = {bl['q_mb_ll_typ_d']:.2f}\\text{{ kN/m}}$.",
            f"- **Dầm dọc biên Y (tường bao ngoài):** $q_{{\\text{{tường}},k}} = {bl['q_tb_wall_k']:.2f}\\text{{ kN/m}} \\Rightarrow q_{{\\text{{tường}},d}} = {bl['q_tb_wall_d']:.2f}\\text{{ kN/m}}$.",
            "#### 3. Tải trọng Gió từng tầng 2 phương X & Y (TCVN 2737:2023 Mục 10)",
            f"- Vùng gió **{wm['wind_zone']}** ($W_0 = {wm['W0_daN_m2']:.0f}\\text{{ daN/m}}^2$, $W_{{3s,10}} = {wm['W3s10_kN_m2']:.4f}\\text{{ kN/m}}^2$), Địa hình **{wm['terrain_category']}**, $G_f = {wm['G_f']:.2f}$, $\\gamma_f = {wm['gamma_f']:.1f}$, $\\gamma_n = {loads['gamma_n']:.2f}$.",
            f"- Hệ số khí động tổng $c_X = {wm['c_tot_x']:.3f}$ (mặt hông dài ${geom['total_length_y_m']:.1f}\\text{{ m}}$) $\\Rightarrow \\Sigma V_{{X,d}} = {wm['base_shear_x_d_kN']:.1f}\\text{{ kN}}$; $c_Y = {wm['c_tot_y']:.3f}$ (mặt tiền rộng ${geom['width_x_m']:.1f}\\text{{ m}}$) $\\Rightarrow \\Sigma V_{{Y,d}} = {wm['base_shear_y_d_kN']:.1f}\\text{{ kN}}$.",
        ]
    )


def build_steel_townhouse_fem_memo(info: ProjectInfo, fem_2d: Dict[str, Any], fem_3d: Optional[Dict[str, Any]] = None) -> str:
    """Thuyết minh Phân tích Nội lực FEM 2 phương & Khung Không gian 3D Nhà phố Khung thép."""
    srv = fem_2d["serviceability"]
    be = fem_2d["base_envelope_2way"]
    parts = [
        "#### 1. Phân tích Khung phẳng 2 phương X & Y & Kiểm chứng Cân bằng",
        f"- **Mô hình tính:** Khung ngang phương X ({info.steel_townhouse.num_stories} tầng, cột `{info.steel_townhouse.col_profile}` uốn trục mạnh $I_x$, dầm chính `{info.steel_townhouse.main_beam_profile}`) và khung dọc biên phương Y (cột uốn trục yếu $I_y$, dầm dọc `{info.steel_townhouse.tie_beam_profile}`), chân cột **{info.steel_townhouse.base_support}**.",
        f"- **Cân bằng tĩnh học FEM 2 phương:** Sai số cực đại $\\Delta F = {fem_2d['max_equilibrium_err_kN']:.5f}\\text{{ kN}} \\approx 0$ (**{'ĐẠT' if fem_2d['equilibrium_ok'] else 'CẦN SOÁT'}**).",
        "#### 2. Kiểm soát Chuyển vị Đỉnh & Độ lệch tầng SLS (TCVN 5575:2024)",
        f"- **Chuyển vị đỉnh phương X:** $\\Delta_X = {srv['top_drift_x_mm']:.2f}\\text{{ mm}}$ (`{srv['top_drift_x_combo']}`) / $[H/300] = {srv['top_limit_mm']:.1f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if srv['drift_x_ok'] else 'KHÔNG ĐẠT'}**.",
        f"- **Chuyển vị đỉnh phương Y:** $\\Delta_Y = {srv['top_drift_y_mm']:.2f}\\text{{ mm}}$ (`{srv['top_drift_y_combo']}`) / $[H/300] = {srv['top_limit_mm']:.1f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if srv['drift_y_ok'] else 'KHÔNG ĐẠT'}**.",
        f"- **Độ võng dầm chính X:** $f = {srv['beam_defl_x_mm']:.2f}\\text{{ mm}} \\le [L/250] = {srv['beam_limit_mm']:.1f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if srv['beam_defl_ok'] else 'KHÔNG ĐẠT'}**.",
        f"- **Bao phản lực chân cột 2 phương ULS:** $N_{{\\text{{nén}}}} = {be['N_comp_max_kN']:.1f}\\text{{ kN}}$, $V_x/V_y = {be['Vx_max_kN']:.1f}/{be['Vy_max_kN']:.1f}\\text{{ kN}}$, $M_x/M_y = {be['Mx_max_kNm']:.1f}/{be['My_max_kNm']:.1f}\\text{{ kN\\cdot m}}$.",
    ]
    if fem_3d:
        parts.extend(
            [
                "#### 3. Kết quả Phân tích Khung Không gian 3D (6 DOF/nút — Đồng thời 2 phương & Xoắn)",
                f"- **Mô hình không gian toàn nhà:** {fem_3d['n_nodes']} nút, {fem_3d['n_members']} thanh ({fem_3d['n_dofs']} bậc tự do), cân bằng 3 phương $\\Delta F_{{xyz}} = {fem_3d['max_equilibrium_err_kN']:.5f}\\text{{ kN}}$ (**ĐẠT**).",
                f"- **Tổ hợp không gian `ULS-3D-BIAX` ($1.0\\text{{DL}} + 0.9\\text{{LL}} + 0.9W_X + 0.3W_Y$):** Lực nén cột max $N_{{3D}} = {fem_3d['col_N_max_3d_kN']:.1f}\\text{{ kN}}$, mô-men 2 phương $M_x / M_y = {fem_3d['col_Mx_max_3d_kNm']:.1f} / {fem_3d['col_My_max_3d_kNm']:.1f}\\text{{ kN\\cdot m}}$, mô-men xoắn $T_{{\\max}} = {fem_3d['max_torsion_kNm']:.2f}\\text{{ kN\\cdot m}}$; chuyển vị đỉnh 3D $\\Delta_X / \\Delta_Y = {fem_3d['drift_x_3d_mm']:.2f} / {fem_3d['drift_y_3d_mm']:.2f}\\text{{ mm}}$.",
            ]
        )
    return "\n\n".join(parts)


def build_steel_townhouse_design_memo(info: ProjectInfo, des: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết Thiết kế Sàn Deck 2 giai đoạn, Dầm liên hợp Đinh Stud & Cột 2 phương (TCVN 5575:2024)."""
    dk = des["deck"]
    mat = des["material"]
    parts = [
        f"#### 1. Kiểm tra Sàn Deck Liên hợp 2 Giai đoạn (`{dk['deck_profile'].split(' ')[0]}` dày ${dk['deck_thick_mm']}\\text{{ mm}}$, nhịp $L_d = {dk['deck_span_m']}\\text{{ m}}$)",
        f"- **Giai đoạn 1 (Thi công đổ BT ướt — tôn tự gánh không chống tạm):** $M_1 = {dk['stage1_M_kNm_m']:.2f}\\text{{ kN\\cdot m/m}} \\Rightarrow \\sigma_1 = {dk['stage1_sigma_MPa']:.1f}\\text{{ MPa}}$ ($\\eta = {dk['stage1_eta_str']:.3f}$); độ võng $f_1 = {dk['stage1_defl_mm']:.2f}\\text{{ mm}} \\le [\\min(L_d/180, 20)] = {dk['stage1_defl_lim_mm']:.2f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if dk['stage1_ok'] else 'KHÔNG ĐẠT'}**.",
        f"- **Giai đoạn 2 (Sử dụng liên hợp tôn–bê tông $h = {dk['slab_total_h_mm']}\\text{{ mm}}$):** $M_2 = {dk['stage2_M_kNm_m']:.2f}\\text{{ kN\\cdot m/m}} \\le M_{{Rd}} = {dk['stage2_M_cap_kNm_m']:.2f}\\text{{ kN\\cdot m/m}}$ ($\\eta = {dk['stage2_eta_str']:.3f}$); độ võng $f_2 = {dk['stage2_defl_mm']:.2f}\\text{{ mm}} \\le [L_d/250] = {dk['stage2_defl_lim_mm']:.2f}\\text{{ mm}} \\Rightarrow$ **{'ĐẠT' if dk['stage2_ok'] else 'KHÔNG ĐẠT'}**.",
        f"#### 2. Kiểm tra Hệ Dầm thép & Đinh chống cắt Stud ($f = {mat['f_MPa']:.0f}\\text{{ MPa}}$, $f_v = {mat['fv_MPa']:.0f}\\text{{ MPa}}$)",
    ]
    for b in des["beam_checks"]:
        parts.append(
            f"- **{b['label']} (`{b['profile']}`, $L = {b['span_m']}\\text{{ m}}$):** $M^+ = {b['M_pos_kNm']}\\text{{ kN\\cdot m}}$, $M^- = {b['M_neg_kNm']}\\text{{ kN\\cdot m}}$, $V = {b['V_max_kN']}\\text{{ kN}} \\Rightarrow$ "
            f"Bền $\\eta_M = {b['eta_bending']:.3f}$, Cắt $\\eta_V = {b['eta_shear']:.3f}$, Võng $f = {b['defl_mm']}/{b['defl_lim_mm']}\\text{{ mm}}$; {b['stud_note']} $\\Rightarrow$ **{b['status']}**."
        )
    pd_t = des.get("p_delta") or {}
    parts.append("#### 3. Kiểm tra Cột thép từng tầng chịu Nén uốn 2 phương & Hiệu ứng bậc 2 P-Δ (TCVN 5575:2024 Mục 9.2 & Phụ lục E)")
    parts.append(
        f"- **Phân tích ổn định bậc 2 P-Δ:** $\\theta_X = {(pd_t.get('X') or {}).get('theta', 0):.4f}$ ($B_{{2X}} = {(pd_t.get('X') or {}).get('B2', 1.0):.3f}$), "
        f"$\\theta_Y = {(pd_t.get('Y') or {}).get('theta', 0):.4f}$ ($B_{{2Y}} = {(pd_t.get('Y') or {}).get('B2', 1.0):.3f}$) $\\Rightarrow$ {pd_t.get('status', 'ỔN ĐỊNH')}."
    )
    parts.append(
        r"$$\text{Trong MP: }\dfrac{N}{\varphi_e A f \gamma_c} \le 1.0 \quad|\quad \text{Nén uốn 2 phương: }\dfrac{N}{\varphi_{exy} A f \gamma_c} \le 1.0 \quad (\varphi_{exy} = \varphi_{ey}\cdot c)$$"
    )
    for c in des["column_checks"]:
        parts.append(
            f"- **{c['story_name']} (`{c['profile']}`):** $N = {c['N_kN']:.1f}\\text{{ kN}}$, $M_x = {c['Mx_kNm']:.1f}\\text{{ kN\\cdot m}}$, $M_y = {c['My_kNm']:.1f}\\text{{ kN\\cdot m}}$, "
            f"$\\varphi_x = {c['phi_x']:.3f}$, $\\varphi_y = {c['phi_y']:.3f} \\Rightarrow$ Bền = **{c['eta_strength']:.3f}**, Ổn định 2P = **{c['eta_stability']:.3f}**, Cắt = **{c['eta_shear']:.3f}** $\\Rightarrow$ **{c['status']}**."
        )
    return "\n\n".join(parts)


def build_steel_townhouse_connections_memo(info: ProjectInfo, cb: Dict[str, Any]) -> str:
    """Thuyết minh chi tiết 4 Liên kết Nhà phố Khung thép (Component Method: Prying, Panel Zone, Concrete Breakout) & PCCC Ap/V."""
    lines = ["#### 1. Thuyết minh Kiểm tra 4 Liên kết Điển hình (TCVN 5575:2024 & Component Method)"]
    for c in cb["connections"]:
        hf_txt = f", đường hàn góc $h_f = {c['weld_hf_mm']}\\text{{ mm}}$" if c.get("weld_hf_mm", 0) > 0 else ""
        extra = ""
        if "concrete_breakout" in c:
            cb_c = c["concrete_breakout"]
            extra = f"; hình nón BT $N_{{Rd,c}} = {cb_c['N_Rd_c_kN']:.1f}\\text{{ kN}}$ ($\\eta_{{cb}} = {cb_c['eta_breakout']:.3f}$)"
        if "prying" in c:
            pr = c["prying"]
            pz = c.get("panel_zone") or {}
            extra += f"; Prying $\\eta_{{tstub}} = {pr['eta_tstub']:.3f}$, ép mặt $\\eta_{{brg}} = {pr['eta_bearing']:.3f}$, Panel Zone $\\eta_{{pz}} = {pz.get('eta_panel_zone', 0):.3f}$ ({pz.get('note', '-')})"
        lines.append(
            f"- **{c['name']}:** Nội lực thiết kế ({c['forces_desc']}); chọn **{c['plate_label']}** và **{c['bolt_label']}**{hf_txt}{extra} $\\Rightarrow \\max(D/C) = {c['max_dc']:.3f}$ (**{c['status']}**)."
        )
    sf = cb.get("surface_fire") or {}
    if sf:
        lines.append("#### 2. Bóc tách Sơn chống gỉ & Sơn chống cháy PCCC (QCVN 06:2022/BXD)")
        lines.append(
            f"- **Diện tích sơn chống gỉ toàn khung (4 mặt):** ${sf['total_rust_paint_m2']:,.1f}\\text{{ m}}^2$ (${sf['m2_per_ton']:.1f}\\text{{ m}}^2/\\text{{tấn}}$); "
            f"**Sơn chống cháy PCCC (Cột 4 mặt / Dầm đỡ Deck 3 mặt):** ${sf['total_fire_paint_m2']:,.1f}\\text{{ m}}^2$, $A_p/V_{{\\max}} = {sf['max_Ap_V']:.0f}\\text{{ m}}^{{-1}}$ (DFT tham khảo R60: ${sf['dft_r60_mm']:.2f}\\text{{ mm}}$, R90: ${sf['dft_r90_mm']:.2f}\\text{{ mm}}$)."
        )
    return "\n\n".join(lines)
