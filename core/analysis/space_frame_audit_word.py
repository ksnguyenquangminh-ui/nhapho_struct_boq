"""Thuyết minh kiểm toán & xuất báo cáo Word cho mô hình Khung Không Gian 3D (tách từ space_frame_audit_report.py)."""

from __future__ import annotations

import io
from typing import Any, Dict, List, Optional

from core.analysis.space_frame_audit_report import (
    _get_nodes_and_members,
    _get_sf_model,
    build_3d_beam_hand_check,
    build_3d_column_hand_check,
    build_3d_joint_equilibrium_check,
    build_3d_members_audit_rows,
    build_3d_nodes_audit_rows,
    build_3d_stiffness_summary_rows,
    pick_default_3d_combo,
    pick_default_3d_wind_combo,
    pick_governing_3d_beam_id,
    pick_governing_3d_col_id,
)
from models.project_model import ProjectInfo


def build_space_frame_calc_memo(
    info: ProjectInfo,
    res3d: Any,
    combo_code: Optional[str] = None,
    beam_id: Optional[str] = None,
    col_id: Optional[str] = None,
    col_combo_code: Optional[str] = None,
) -> str:
    """Sinh toàn văn Thuyết minh Chi tiết Tính toán Nội lực Khung không gian 3D chuẩn Thẩm tra."""
    sf_model = _get_sf_model(res3d)
    sp = getattr(res3d, "space_frame_summary", None) or {}
    if not sf_model or not sf_model.get("combo_solutions"):
        return "Chưa có dữ liệu nghiệm Khung không gian 3D để lập thuyết minh chi tiết."

    c_main = combo_code if (combo_code and combo_code in sf_model["combo_solutions"]) else pick_default_3d_combo(sf_model, "ULS-1")
    c_col = col_combo_code if (col_combo_code and col_combo_code in sf_model["combo_solutions"]) else pick_default_3d_wind_combo(sf_model, c_main)
    b_id = beam_id or pick_governing_3d_beam_id(sf_model, c_main)
    c_id = col_id or pick_governing_3d_col_id(sf_model, c_col)

    b_hc = build_3d_beam_hand_check(sf_model, b_id, c_main) if b_id else {}
    c_hc = build_3d_column_hand_check(sf_model, c_id, c_col) if c_id else {}
    j_hc = build_3d_joint_equilibrium_check(sf_model, c_main)

    diaph_on = bool(sf_model.get("rigid_diaphragm", True))
    diaph_lvls = sf_model.get("diaphragm_levels") or []
    gamma_n = float(sf_model.get("gamma_n", 1.0))
    bm_kx = float(sp.get("basement_wall_springs_kx_kN_m", 0.0) or 0.0)
    bm_ky = float(sp.get("basement_wall_springs_ky_kN_m", 0.0) or 0.0)
    has_core = bool(sp.get("elevator_core_modeled", False))
    sol_main: FrameSolution3D = sf_model["combo_solutions"][c_main]

    lines: List[str] = [
        f"### THUYẾT MINH CHI TIẾT TÍNH TOÁN NỘI LỰC KHUNG KHÔNG GIAN 3D — {info.project_name}",
        "",
        "#### 1. Cơ sở lý thuyết, Mô hình Phần tử Hữu hạn 3D & Giả thiết tính toán",
        f"- **Quy mô mô hình không gian:** **{int(sp.get('n_nodes', 0))} nút**, **{int(sp.get('n_members', 0))} phần tử thanh 3D**, "
        f"**{int(sp.get('n_dofs', 0)):,} bậc tự do** (6 DOF/nút: $u_x, u_y, u_z, r_x, r_y, r_z$), giải **{int(sp.get('n_combos', 0))} tổ hợp TTGH1** + **3 tổ hợp TTGH2 (SLS)**.",
        "- **Phương pháp giải (Ma trận độ cứng trực tiếp 12×12 — Euler-Bernoulli 3D + Xoắn St. Venant):**",
        r"  - Mỗi phần tử thanh 3D có ma trận độ cứng cục bộ $\mathbf{k}_{\text{loc}}$ cỡ $12\times 12$ kết hợp độ cứng kéo/nén $EA/L$, độ cứng uốn 2 phương $EI_y, EI_z$ và độ cứng xoắn St. Venant $GJ/L$ với:",
        r"    $$J = a\,c^3\left(\frac{1}{3} - 0.21\frac{c}{a}\left(1 - \frac{c^4}{12a^4}\right)\right),\quad G = \frac{E_b}{2(1+\nu)},\quad \nu = 0.20$$",
        r"  - Chuyển hệ tọa độ cục bộ sang tổng thể qua ma trận xoay khối chéo $\mathbf{T} = \text{diag}(\mathbf{R},\mathbf{R},\mathbf{R},\mathbf{R})$: $\mathbf{K}_e = \mathbf{T}^T \mathbf{k}_{\text{loc}} \mathbf{T}$.",
        r"  - Hệ phương trình cân bằng tổng thể $\mathbf{K}\,\mathbf{U} = \mathbf{F}$ được giải trực tiếp; nội lực đầu thanh xác định chính xác theo $\mathbf{f}_{\text{loc}} = \mathbf{k}_{\text{loc}}(\mathbf{T}\mathbf{u}_e) + \mathbf{f}_{\text{ngàm}}$.",
        f"- **Liên kết Sàn cứng trong mặt phẳng (Rigid Diaphragm):** **{'BẬT' if diaph_on else 'TẮT'}**"
        + (
            rf" tại các cao trình tầng `{diaph_lvls}` (ràng buộc Master-Slave: $u_x = u_{{xm}} - (y - y_m)\theta_{{zm}}$, "
            r"$u_y = u_{ym} + (x - x_m)\theta_{zm}$, $\theta_z = \theta_{zm}$ — phân phối tải gió theo độ cứng thực từng trục & bắt hiệu ứng xoắn mặt bằng tương tự ETABS)."
            if diaph_on
            else " (các nút sàn tự do độc lập trong mặt phẳng ngang)."
        ),
        "- **Tổ hợp tải trọng chuẩn TCVN 2737:2023 (Điều 5.1 & Điều 7.1):** "
        + rf"Hệ số tầm quan trọng $\gamma_n = {gamma_n:.2f}$; tổ hợp hoạt tải ô sàn 3D (toàn phần, cách nhịp, bàn cờ X-Y-Z, cách tầng, kề gối `ULS-1a..1g`), "
        + r"tổ hợp gió 4 hướng ±X/±Y (`ULS-2/3`: $\text{TT} + 1.0\,\text{HT} + 0.9\,\text{Gió}$; `ULS-4/5`: $\text{TT} + 0.9\,\text{HT} + 1.0\,\text{Gió}$), "
        + r"tổ hợp kiểm tra nhổ/lật (`ULS-6/7`: $0.9\,\text{TT}_{tc} + 1.0\,\gamma_n\,\text{Gió}$) và kiểm tra chuyển vị SLS giảm độ cứng sau nứt ($0.5\,E_b I$ dầm, $0.7\,E_b I$ cột/vách).",
    ]
    if bm_kx > 0 or bm_ky > 0:
        lines.append(
            "- **Tương tác vách tầng hầm / bán hầm (Lò xo biên ngang):** Đã gán hệ lò xo cản ngang vách hầm tại cốt `±0.000` "
            + rf"($\Sigma K_x = {bm_kx:,.1f}$ kN/m, $\Sigma K_y = {bm_ky:,.1f}$ kN/m) và áp lực ngang đất/hoạt tải mặt đất."
        )
    if has_core:
        lines.append(
            "- **Lõi vách thang máy BTCT (`vach_btct`):** Đã mô hình thanh lõi tương đương liên kết vào Diaphragm các tầng "
            + rf"($I_x = {float(sp.get('elevator_core_Ix_m4', 0.0)):.4f}\text{{ m}}^4$, $I_y = {float(sp.get('elevator_core_Iy_m4', 0.0)):.4f}\text{{ m}}^4$)."
        )

    lines.extend(
        [
            "",
            f"#### 2. Kiểm chứng cân bằng tổng thể 3 phương & bảo toàn tải trọng ({c_main})",
            rf"- Tổng phản lực đứng tại chân ngàm: $\Sigma R_z = {sol_main.total_base_Rz_kN:,.2f}$ kN | "
            + rf"Phản lực ngang: $\Sigma R_x = {sol_main.total_base_Rx_kN:+.2f}$ kN, $\Sigma R_y = {sol_main.total_base_Ry_kN:+.2f}$ kN.",
            rf"- Sai số cân bằng ngoại lực – phản lực trên tổ hợp `{c_main}`: **$|\Delta F| = {sol_main.equilibrium_err_kN:.4f}$ kN** "
            + f"(lớn nhất trên toàn bộ tổ hợp 3D: **`{float(sp.get('max_equilibrium_err_kN', 0.0)):.4f}` kN** → **{'ĐẠT' if float(sp.get('max_equilibrium_err_kN', 0.0)) < 0.05 else 'CẦN KIỂM TRA'}**).",
            f"- Đối chiếu bảo toàn tổng tải trọng Bước 2 ↔ FEM 3D (`ULS-1`): "
            + f"Tab 2 = **`{float(getattr(res3d, 'total_lt_base_N_des_kN', 0.0)):,.2f}` kN**, "
            + f"FEM 3D = **`{float(sp.get('total_base_Rz_uls1_kN', 0.0)):,.2f}` kN** "
            + f"(sai lệch **`{float(getattr(res3d, 'lt_vs_fem_diff_pct', 0.0)):.3f}%`**).",
        ]
    )

    if b_hc:
        u_loc = b_hc["u_loc"]
        f_fix = b_hc["f_fix"]
        lines.extend(
            [
                "",
                f"#### 3. Phép thay số kiểm chứng tính tay 12×12 — Dầm 3D `{b_hc['beam_id']}` ({b_hc['story_name']} — Tổ hợp `{c_main}`)",
                rf"- **Hình học & Độ cứng:** Nút `{b_hc['node_i_label']}` → `{b_hc['node_j_label']}`, nhịp $L = {b_hc['L_m']:.2f}$ m, tiết diện ${b_hc['b_mm']}\times{b_hc['h_mm']}$ mm, "
                + f"$E_b = {b_hc['E_kN_m2']/1000:.0f}$ MPa, $G = {b_hc['G_kN_m2']/1000:.0f}$ MPa.",
                rf"  - $I_y = {b_hc['Iy_m4']*1e8:,.0f}\text{{ cm}}^4 \Rightarrow E I_y = {b_hc['EIy_kNm2']:,.1f}\text{{ kN\cdot m}}^2$ (uốn đứng); "
                + rf"$J = {b_hc['J_m4']*1e8:,.0f}\text{{ cm}}^4 \Rightarrow G J = {b_hc['GJ_kNm2']:,.1f}\text{{ kN\cdot m}}^2$ (xoắn St. Venant).",
                f"- **Tải trọng trên thanh:** Tải phân bố đều $w = {b_hc['w_kN_m']:.3f}$ kN/m"
                + (
                    f" + tải tập trung `{', '.join(f'{p:.2f} kN @ {a:.2f}m' for a, p in b_hc['point_loads'])}`"
                    if b_hc["point_loads"]
                    else ""
                )
                + rf" $\Rightarrow$ Lực ngàm cố định $f_{{\text{{ngàm}}, Vzi}} = {f_fix[2]:+.2f}$ kN, "
                + rf"$f_{{\text{{ngàm}}, Myi}} = {f_fix[4]:+.2f}$ kNm, $f_{{\text{{ngàm}}, Myj}} = {f_fix[10]:+.2f}$ kNm.",
                r"- **Chuyển vị đầu thanh trong hệ tọa độ địa phương ($\mathbf{u}_{\text{loc}} = \mathbf{T}\,\mathbf{u}_e$):**",
                f"  - Đầu $i$: $u'_z = {u_loc[2]*1000:+.4f}$ mm, $r'_y = {u_loc[4]*1000:+.5f}$ mrad, $r'_x = {u_loc[3]*1000:+.5f}$ mrad.",
                f"  - Đầu $j$: $u'_z = {u_loc[8]*1000:+.4f}$ mm, $r'_y = {u_loc[10]*1000:+.5f}$ mrad, $r'_x = {u_loc[9]*1000:+.5f}$ mrad.",
                r"- **Thay số trực tiếp $\mathbf{f}_{\text{loc}} = \mathbf{k}_{\text{loc}}\mathbf{u}_{\text{loc}} + \mathbf{f}_{\text{ngàm}}$:**",
                r"  - Mô-men gối trái $M_{\text{trái}} = M_{yi}$: "
                + " + ".join(f"$({val:+.3f})$" for _, _, _, val in b_hc["k_my_i_terms"])
                + f" + $({f_fix[4]:+.3f})$ = **`{b_hc['m_left_hand']:+.2f}` kNm** *(FEM 3D: `{b_hc['m_left_fem']:+.2f}` kNm)*.",
                r"  - Mô-men gối phải $M_{\text{phải}} = -M_{yj}$: $-\left["
                + " + ".join(f"({val:+.3f})" for _, _, _, val in b_hc["k_my_j_terms"])
                + rf" + ({f_fix[10]:+.3f})\right]$ = **`{b_hc['m_right_hand']:+.2f}` kNm** *(FEM 3D: `{b_hc['m_right_fem']:+.2f}` kNm)*.",
                f"  - Lực cắt 2 đầu: $V_{{zi}} = {b_hc['vz_i_hand']:+.2f}$ kN, $V_{{zj}} = {b_hc['vz_j_hand']:+.2f}$ kN "
                + f"*(FEM 3D: `{b_hc['vz_i_fem']:+.2f}` / `{b_hc['vz_j_fem']:+.2f}` kN)*.",
                rf"  - Mô-men xoắn không gian: $T = \dfrac{{GJ}}{{L}}|r'_{{xj}} - r'_{{xi}}| = \dfrac{{{b_hc['GJ_kNm2']:,.1f}}}{{{b_hc['L_m']:.2f}}}\times|{u_loc[9]-u_loc[3]:.6f}| = $ "
                + f"**`{b_hc['t_hand']:.3f}` kNm** *(FEM 3D: `{b_hc['t_fem']:.3f}` kNm)*.",
                "- **Kiểm chứng độc lập tĩnh học nhịp dầm:**",
                rf"  - Độ võng biểu đồ mô-men tại giữa nhịp: $M_0 = M(L/2) - \frac{{M_L + M_R}}{{2}} = {b_hc['m0_fem']:.3f}$ kNm vs Lý thuyết $= {b_hc['m0_theory']:.3f}$ kNm.",
                rf"  - Bước nhảy lực cắt: $\Delta V = V_{{zi}} - V_{{zj}} = {b_hc['dv_fem']:.2f}$ kN vs Tổng tải $\Sigma P_z = {b_hc['dv_theory']:.2f}$ kN "
                + f"→ **{'✅ KHỚP TUYỆT ĐỐI' if b_hc['ok'] else '⚠️ CẦN XEM LẠI'}** (sai số lớn nhất `{b_hc['max_err']:.4f}`).",
            ]
        )

    if c_hc:
        ui_g = c_hc["ui_glob"]
        uj_g = c_hc["uj_glob"]
        lines.extend(
            [
                "",
                f"#### 4. Phép thay số kiểm chứng tính tay 12×12 — Cột 3D `{c_hc['col_id']}` ({c_hc['story_name']} — Tổ hợp `{c_col}`)",
                rf"- **Hình học & Độ cứng 2 phương:** Nút chân `{c_hc['node_i_label']}` → đầu `{c_hc['node_j_label']}`, chiều cao $H = {c_hc['H_m']:.2f}$ m, "
                + rf"tiết diện ${c_hc['b_mm']}\times{c_hc['h_mm']}$ mm, $EA = {c_hc['EA_kN']/1000:.1f}$ MN, "
                + rf"$EI_y = {c_hc['EIy_kNm2']:,.1f}\text{{ kN\cdot m}}^2$ (uốn X), $EI_z = {c_hc['EIz_kNm2']:,.1f}\text{{ kN\cdot m}}^2$ (uốn Y), "
                + rf"$GJ = {c_hc['GJ_kNm2']:,.1f}\text{{ kN\cdot m}}^2$.",
                r"- **Chuyển vị tổng thể 2 đầu cột (từ nghiệm $\mathbf{U}$):**",
                f"  - Chân cột $i$: $u_x={ui_g[0]*1000:+.3f}$ mm, $u_y={ui_g[1]*1000:+.3f}$ mm, $u_z={ui_g[2]*1000:+.4f}$ mm | "
                + f"$r_x={ui_g[3]*1000:+.4f}$, $r_y={ui_g[4]*1000:+.4f}$, $r_z={ui_g[5]*1000:+.4f}$ mrad.",
                f"  - Đầu cột $j$: $u_x={uj_g[0]*1000:+.3f}$ mm, $u_y={uj_g[1]*1000:+.3f}$ mm, $u_z={uj_g[2]*1000:+.4f}$ mm | "
                + f"$r_x={uj_g[3]*1000:+.4f}$, $r_y={uj_g[4]*1000:+.4f}$, $r_z={uj_g[5]*1000:+.4f}$ mrad.",
                "- **Thay số trực tiếp ra nội lực nén lệch tâm xiên 2 phương:**",
                rf"  - Lực nén dọc trục: $N = \dfrac{{EA}}{{H}}(u_{{zi}} - u_{{zj}}) = \dfrac{{{c_hc['EA_kN']:,.0f}}}{{{c_hc['H_m']:.2f}}}\times({(ui_g[2]-uj_g[2])*1000:+.4f}\text{{ mm}}) = $ "
                + f"**`{c_hc['n_hand']:.2f}` kN** *(FEM 3D: `{c_hc['n_fem']:.2f}` kN)*.",
                rf"  - Uốn phương X (quanh $y'$): $M_{{x,\text{{chân}}}} = {c_hc['mx_bot_hand']:+.2f}$ kNm, $M_{{x,\text{{đầu}}}} = {c_hc['mx_top_hand']:+.2f}$ kNm, "
                + f"$V_x = {c_hc['vx_hand']:.2f}$ kN *(FEM 3D: `{c_hc['mx_bot_fem']:+.2f}` / `{c_hc['mx_top_fem']:+.2f}` kNm, $V_x = {c_hc['vx_fem']:.2f}$ kN)*.",
                rf"  - Uốn phương Y (quanh $z'$): $M_{{y,\text{{chân}}}} = {c_hc['my_bot_hand']:+.2f}$ kNm, $M_{{y,\text{{đầu}}}} = {c_hc['my_top_hand']:+.2f}$ kNm, "
                + f"$V_y = {c_hc['vy_hand']:.2f}$ kN *(FEM 3D: `{c_hc['my_bot_fem']:+.2f}` / `{c_hc['my_top_fem']:+.2f}` kNm, $V_y = {c_hc['vy_fem']:.2f}$ kN)*.",
                f"  - Mô-men xoắn thân cột: $T = {c_hc['t_hand']:.3f}$ kNm *(FEM 3D: `{c_hc['t_fem']:.3f}` kNm)*.",
                rf"  - Kiểm tra cân bằng đoạn cột ($|V\cdot H - (M_{{\text{{chân}}}}+M_{{\text{{đầu}}}})|$): $\Delta_X = {c_hc['eq_col_x']:.4f}$ kNm, $\Delta_Y = {c_hc['eq_col_y']:.4f}$ kNm "
                + f"→ **{'✅ KHỚP TUYỆT ĐỐI' if c_hc['ok'] else '⚠️ CẦN XEM LẠI'}**.",
            ]
        )

    if j_hc:
        lines.extend(
            [
                "",
                f"#### 5. Kiểm chứng cân bằng Nút khung không gian `{j_hc['node_label']}` (6 DOF — Tổ hợp `{c_main}`)",
                "- Sai số cân bằng các bậc tự do độc lập tại nút: "
                + rf"$|\Delta F_z| = {j_hc['err_Fz_kN']:.4f}$ kN, $|\Delta M_x| = {j_hc['err_Mx_kNm']:.4f}$ kNm, $|\Delta M_y| = {j_hc['err_My_kNm']:.4f}$ kNm "
                + f"→ **{'✅ ĐẠT CÂN BẰNG NÚT 3D' if j_hc['ok'] else '⚠️ KIỂM TRA'}**.",
            ]
        )
        if j_hc["is_diaphragm"]:
            lines.append(
                f"- *Ghi chú cơ học Rigid Diaphragm (Tầng L{j_hc['level_idx']}):* Lực màng ngang tại nút "
                + rf"($\Delta F_x = {j_hc['diaph_transfer_Fx_kN']:+.2f}$ kN, $\Delta F_y = {j_hc['diaph_transfer_Fy_kN']:+.2f}$ kN) "
                + "là lực tương tác truyền qua bản sàn cứng sang các trục khung khác trong cùng tầng (tổng cân bằng toàn tầng bằng 0, đúng nguyên lý Master-Slave của ETABS)."
            )

    from core.analysis.advanced_and_seismic_guides import (
        build_advanced_mechanics_memo_section,
        build_seismic_calc_memo_section,
    )

    _eq_memo_3d = build_seismic_calc_memo_section(info, full_building=res3d, mode="3D")
    if _eq_memo_3d:
        lines.append(_eq_memo_3d)
    _adv_memo_3d = build_advanced_mechanics_memo_section(info, full_building=res3d, mode="3D")
    if _adv_memo_3d:
        lines.append(_adv_memo_3d)

    return "\n".join(lines)


def export_space_frame_audit_word_bytes(
    info: ProjectInfo,
    res3d: Any,
    combo_code: Optional[str] = None,
    beam_id: Optional[str] = None,
    col_id: Optional[str] = None,
    col_combo_code: Optional[str] = None,
) -> bytes:
    """Xuất riêng file Word (.docx) Thuyết minh & Kiểm chứng Nội lực Khung không gian 3D chuẩn Thẩm tra."""
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    sf_model = _get_sf_model(res3d)
    c_main = combo_code if (combo_code and combo_code in (sf_model.get("combo_solutions") or {})) else pick_default_3d_combo(sf_model, "ULS-1")
    c_col = col_combo_code if (col_combo_code and col_combo_code in (sf_model.get("combo_solutions") or {})) else pick_default_3d_wind_combo(sf_model, c_main)
    b_id = beam_id or pick_governing_3d_beam_id(sf_model, c_main)
    c_id = col_id or pick_governing_3d_col_id(sf_model, c_col)

    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(1.8)
        sec.bottom_margin = Cm(1.8)
        sec.left_margin = Cm(2.0)
        sec.right_margin = Cm(1.6)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(10.5)

    def _add_p(text: str, size: float = 10.5, bold: bool = False, italic: bool = False, color=None, before: float = 2, after: float = 3):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        run = p.add_run(text)
        run.font.name = "Times New Roman"
        run.font.size = Pt(size)
        run.bold = bold
        run.italic = italic
        if color is not None:
            run.font.color.rgb = color
        return p

    def _add_tbl(headers: List[str], rows: List[List[Any]], font_sz: float = 8.2):
        if not rows:
            return
        tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.style = "Table Grid"
        hdr_cells = tbl.rows[0].cells
        for j, h in enumerate(headers):
            hdr_cells[j].text = ""
            p = hdr_cells[j].paragraphs[0]
            r = p.add_run(str(h))
            r.font.name = "Times New Roman"
            r.font.size = Pt(font_sz)
            r.bold = True
            r.font.color.rgb = RGBColor(255, 255, 255)
            tcPr = hdr_cells[j]._tc.get_or_add_tcPr()
            shd = OxmlElement("w:shd")
            shd.set(qn("w:fill"), "1E3A5F")
            tcPr.append(shd)
        for i, row in enumerate(rows, 1):
            cells = tbl.rows[i].cells
            for j, val in enumerate(row):
                cells[j].text = ""
                p = cells[j].paragraphs[0]
                r = p.add_run(str(val))
                r.font.name = "Times New Roman"
                r.font.size = Pt(font_sz)

    _add_p("HỒ SƠ THUYẾT MINH & KIỂM CHỨNG NỘI LỰC KHUNG KHÔNG GIAN 3D (CHUẨN THẨM TRA)", size=13.5, bold=True, color=RGBColor(20, 55, 100), after=4)
    _add_p(f"Công trình: {info.project_name} ({info.location}) | Chủ đầu tư: {info.client_name or '—'} | Kỹ sư: {info.engineer_name or '—'}", size=10.0, italic=True, after=6)

    memo_md = build_space_frame_calc_memo(info, res3d, combo_code=c_main, beam_id=b_id, col_id=c_id, col_combo_code=c_col)
    for raw_line in memo_md.splitlines():
        s = raw_line.strip()
        if not s:
            continue
        clean = s.replace("**", "").replace("`", "").replace("$$", "").replace("$", "")
        if s.startswith("#### "):
            _add_p(clean[5:].strip(), size=11.0, bold=True, color=RGBColor(20, 55, 100), before=6, after=3)
        elif s.startswith("### "):
            _add_p(clean[4:].strip(), size=12.0, bold=True, color=RGBColor(20, 55, 100), before=6, after=4)
        else:
            _add_p(clean, size=9.8, before=1, after=2)

    combo_rows = sf_model.get("combo_table") or []
    if combo_rows:
        _add_p("Bảng A. Danh mục Tổ hợp Tải trọng 3D & Kiểm soát cân bằng tổng thể (TCVN 2737:2023):", size=10.5, bold=True, before=8)
        _add_tbl(
            ["Mã TH", "TTGH", "Hệ số thành phần", "ΣRz (kN)", "ΣRx/ΣRy (kN)", "Δx/Δy (mm)", "Sai số ΣF"],
            [
                [
                    r["code"],
                    r["limit_state"],
                    r["factors"],
                    f"{r['total_Rz_kN']:.1f}",
                    f"{r['total_Rx_kN']:.1f} / {r['total_Ry_kN']:.1f}",
                    f"{r['max_drift_x_mm']:.2f} / {r['max_drift_y_mm']:.2f}",
                    f"{r['eq_err_kN']:.4f}",
                ]
                for r in combo_rows
            ],
            font_sz=7.8,
        )

    stiff_rows = build_3d_stiffness_summary_rows(sf_model)
    if stiff_rows:
        _add_p("Bảng B. Đặc trưng độ cứng hình học phần tử 3D đưa vào ma trận [K] 12×12:", size=10.5, bold=True, before=8)
        _add_tbl(
            ["Nhóm CK", "Tiết diện", "SL", "A (cm²)", "Iy (cm⁴)", "Iz (cm⁴)", "J (cm⁴)", "EIy (kNm²)", "GJ (kNm²)"],
            [
                [
                    r["Nhóm cấu kiện"],
                    r["Tiết diện b×h (mm)"],
                    r["Số thanh"],
                    r["A (cm²)"],
                    f"{r['Iy (cm⁴)']:.0f}",
                    f"{r['Iz (cm⁴)']:.0f}",
                    f"{r['J xoắn (cm⁴)']:.0f}",
                    f"{r['EIy (kN·m²)']:.0f}",
                    f"{r['GJ (kN·m²)']:.0f}",
                ]
                for r in stiff_rows
            ],
            font_sz=7.8,
        )

    j_hc = build_3d_joint_equilibrium_check(sf_model, c_main)
    if j_hc.get("rows"):
        _add_p(f"Bảng C. Kiểm chứng cân bằng 6 DOF tại Nút khung {j_hc['node_label']} ({c_main}):", size=10.5, bold=True, before=8)
        _add_tbl(
            ["Phần tử / Hạng mục", "Fx (kN)", "Fy (kN)", "Fz (kN)", "Mx (kNm)", "My (kNm)", "Mz (kNm)"],
            [
                [r["Phần tử giao nút"], r["Fx (kN)"], r["Fy (kN)"], r["Fz (kN)"], r["Mx (kNm)"], r["My (kNm)"], r["Mz (kNm)"]]
                for r in j_hc["rows"]
            ],
            font_sz=7.8,
        )

    n_rows = build_3d_nodes_audit_rows(sf_model, c_main)
    if n_rows:
        _add_p(f"Bảng D. Danh mục Nút 3D, Chuyển vị giải ra & Phản lực gối ({c_main}):", size=10.5, bold=True, before=8)
        _add_tbl(
            ["Nút", "(x,y,z) m", "Liên kết", "ux (mm)", "uy (mm)", "uz (mm)", "Phản lực Rx/Ry/Rz (kN)"],
            [
                [r["Nút"], r["Tọa độ (x,y,z) m"], r["Liên kết"], f"{r['ux (mm)']:+.3f}", f"{r['uy (mm)']:+.3f}", f"{r['uz (mm)']:+.3f}", r["Phản lực Rx/Ry/Rz (kN)"]]
                for r in n_rows[:80]
            ],
            font_sz=7.4,
        )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def append_space_frame_3d_word_section(
    doc: Any,
    info: ProjectInfo,
    building_analysis: Any,
    add_paragraph_fn: Any,
    add_memo_block_fn: Any,
    add_styled_table_fn: Any,
) -> None:
    """Chèn trọn bộ Thuyết minh chi tiết 3D, Bảng độ cứng 12×12 & Bảng tổ hợp 3D vào Chương 3 file Word."""
    sf_mod = _get_sf_model(building_analysis)
    if not sf_mod:
        return
    add_paragraph_fn(
        doc,
        "3.0.3D. Thuyết minh chi tiết Tính toán Nội lực Khung không gian 3D (Ma trận 12×12, Xoắn St. Venant & Kiểm chứng thay số):",
        size_pt=10.8,
        bold=True,
        space_before=6,
    )
    add_memo_block_fn(doc, build_space_frame_calc_memo(info, building_analysis))
    stiff_rows = build_3d_stiffness_summary_rows(sf_mod)
    if stiff_rows:
        add_paragraph_fn(
            doc,
            "Bảng 3.0.3Da. Đặc trưng độ cứng phần tử Khung không gian 3D đưa vào ma trận [K] 12×12:",
            size_pt=10.2,
            bold=True,
            space_before=4,
        )
        add_styled_table_fn(
            doc,
            ["Nhóm CK", "Tiết diện", "SL", "A (cm²)", "Iy (cm⁴)", "Iz (cm⁴)", "J (cm⁴)", "EIy (kNm²)", "GJ (kNm²)"],
            [
                [
                    r["Nhóm cấu kiện"],
                    r["Tiết diện b×h (mm)"],
                    str(r["Số thanh"]),
                    f"{r['A (cm²)']:.1f}",
                    f"{r['Iy (cm⁴)']:.0f}",
                    f"{r['Iz (cm⁴)']:.0f}",
                    f"{r['J xoắn (cm⁴)']:.0f}",
                    f"{r['EIy (kN·m²)']:.0f}",
                    f"{r['GJ (kN·m²)']:.0f}",
                ]
                for r in stiff_rows
            ],
            font_size=7.8,
        )
    ctbl_rows = sf_mod.get("combo_table") or []
    if ctbl_rows:
        add_paragraph_fn(
            doc,
            "Bảng 3.0.3Db. Tổng hợp Tổ hợp Tải trọng 3D & Kiểm soát cân bằng ΣF = 0 (TCVN 2737:2023):",
            size_pt=10.2,
            bold=True,
            space_before=4,
        )
        add_styled_table_fn(
            doc,
            ["Mã TH", "TTGH", "Hệ số thành phần", "ΣRz (kN)", "ΣRx/ΣRy (kN)", "Δx/Δy (mm)", "Sai số ΣF"],
            [
                [
                    r["code"],
                    r["limit_state"],
                    r["factors"],
                    f"{r['total_Rz_kN']:.1f}",
                    f"{r['total_Rx_kN']:.1f} / {r['total_Ry_kN']:.1f}",
                    f"{r['max_drift_x_mm']:.2f} / {r['max_drift_y_mm']:.2f}",
                    f"{r['eq_err_kN']:.4f}",
                ]
                for r in ctbl_rows
            ],
            font_size=7.6,
        )
