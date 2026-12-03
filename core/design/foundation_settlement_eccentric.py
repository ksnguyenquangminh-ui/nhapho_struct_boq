"""
Kiểm tra Lún cộng tầng (TCVN 9362:2012 — Phụ lục C & E) và
Móng lệch tâm biên theo ranh đất + Thiết kế Đà kiềng gánh lệch tâm (Strap Beam — TCVN 5574:2018).
"""

import math
from typing import Any, Dict, List, Optional, Tuple

import plotly.graph_objects as go

from core.design.rebar_user_check import (
    _calc_flexural_capacity_kNm,
    _get_mat_params,
    bar_area_mm2,
)
from core.geotech_soil import TCVN9362_SOIL_PRESETS
from models.project_model import ProjectInfo


def boussinesq_k0_center(L_m: float, B_m: float, z_m: float) -> float:
    """
    Hệ số tắt dần ứng suất phụ thêm K0 tại tâm diện tích chữ nhật L × B ở độ sâu z
    (nguyên lý tích phân Boussinesq — khớp Bảng C.1, Phụ lục C, TCVN 9362:2012).
    """
    if z_m <= 1e-6:
        return 1.0
    m = max(L_m, 0.05) / (2.0 * z_m)
    n = max(B_m, 0.05) / (2.0 * z_m)
    m2, n2 = m * m, n * n
    sq = math.sqrt(m2 + n2 + 1.0)
    term1 = (2.0 * m * n * sq / (m2 + n2 + m2 * n2 + 1.0)) * ((m2 + n2 + 2.0) / (m2 + n2 + 1.0))
    term2 = math.atan2(2.0 * m * n * sq, m2 + n2 + 1.0 - m2 * n2)
    return max(0.0, min(1.0, (term1 + term2) / math.pi))


def _build_soil_profile(info: ProjectInfo) -> Tuple[List[Dict[str, float]], float, str]:
    """Trả về (danh sách lớp địa tầng chuẩn hóa, mực nước ngầm m, mô tả nguồn địa chất)."""
    soil = info.soil
    gwl = float(getattr(soil, "groundwater_depth_m", 3.0) or 3.0)
    mode = getattr(soil, "soil_input_mode", "quick_tcvn")

    if mode == "geotech_report" and getattr(soil, "soil_layers", None):
        out: List[Dict[str, float]] = []
        z_top = 0.0
        for idx, ly in enumerate(soil.soil_layers):
            h = max(0.2, float(ly.get("thickness_m", 3.0) or 3.0))
            out.append(
                {
                    "name": str(ly.get("name", f"Lớp {idx + 1}")),
                    "z_top": z_top,
                    "z_bot": z_top + h,
                    "gamma": max(12.0, float(ly.get("gamma_kN_m3", 18.5) or 18.5)),
                    "phi": max(0.0, float(ly.get("phi_deg", 14.0) or 14.0)),
                    "E0": max(1.5, float(ly.get("E0_MPa", 10.0) or 10.0)),
                }
            )
            z_top += h
        # Kéo dài lớp cuối cùng xuống sâu để không bị thiếu tầng chịu nén
        if out:
            out[-1]["z_bot"] = max(out[-1]["z_bot"], 45.0)
        return out, gwl, f"Hồ sơ địa chất chi tiết ({len(out)} lớp)"

    pkey = getattr(soil, "soil_preset_key", "ASET_DEO_MEM")
    pr = TCVN9362_SOIL_PRESETS.get(pkey, next(iter(TCVN9362_SOIL_PRESETS.values())))
    out = [
        {
            "name": pr["label"].split(" (")[0],
            "z_top": 0.0,
            "z_bot": 45.0,
            "gamma": float(pr.get("gamma", 18.5)),
            "phi": float(pr.get("phi", 14.0)),
            "E0": max(2.0, float(pr.get("E0", 10.0))),
        }
    ]
    return out, gwl, f"Chọn nhanh TCVN 9362:2012 ({out[0]['name']}, E₀={out[0]['E0']} MPa)"


def _soil_at_depth(profile: List[Dict[str, float]], z: float) -> Dict[str, float]:
    for ly in profile:
        if ly["z_top"] - 1e-6 <= z <= ly["z_bot"] + 1e-6:
            return ly
    return profile[-1]


def _effective_gamma(gamma_nat: float, z_mid: float, gwl_m: float) -> float:
    return max(5.0, gamma_nat - 10.0) if z_mid > gwl_m else gamma_nat


def calc_foundation_settlement_tcvn9362(
    info: ProjectInfo,
    found_rec: Dict[str, Any],
    s_allow_mm: float = 80.0,
) -> Dict[str, Any]:
    """
    Tính độ lún ổn định S (mm) theo phương pháp cộng lún từng lớp (TCVN 9362:2012 §4.6.28):
    - Móng đơn / Móng băng: tính trực tiếp từ đáy móng Df.
    - Móng cọc ép: quy đổi khối móng quy ước tại mũi cọc (Df + Lp, mở rộng góc φ_tb/4).
    """
    profile, gwl, src_desc = _build_soil_profile(info)
    ftype = str(found_rec.get("foundation_type", info.soil.foundation_type))
    L_m = max(0.6, float(found_rec.get("L_m", 1.6) or 1.6))
    B_m = max(0.6, float(found_rec.get("B_m", 1.4) or 1.4))
    Df_m = max(0.6, float(found_rec.get("Df_m", info.soil.foundation_depth_m) or 1.5))
    N_std = max(10.0, float(found_rec.get("N_std_kN", 0.0) or float(found_rec.get("N_design_kN", 200.0)) / 1.2))

    # Tích phân ứng suất bản thân sigma_zg từ mặt đất đến cao độ tính lún z_base
    if ftype == "Móng cọc ép":
        Lp_m = max(4.0, float(found_rec.get("pile_length_m", getattr(info.soil, "pile_length_m", 12.0)) or 12.0))
        z_base = Df_m + Lp_m
        # Góc ma sát trong trung bình dọc thân cọc
        from core.design.foundation_design import _pile_layout

        phi_samples = [_soil_at_depth(profile, Df_m + Lp_m * f)["phi"] for f in (0.15, 0.4, 0.65, 0.9)]
        phi_tb = sum(phi_samples) / len(phi_samples)
        spread = 2.0 * Lp_m * math.tan(math.radians(phi_tb / 4.0))
        # TCVN 10304:2025 §7.4.3: kích thước khối móng quy ước mở rộng góc φ_tb/4 từ mép ngoài hàng cọc
        n_p_s = int(found_rec.get("pile_count", 0) or 0)
        d_p_m = max(0.20, float(found_rec.get("pile_section_mm", getattr(info.soil, "pile_section_mm", 250)) or 250) / 1000.0)
        if n_p_s >= 2:
            _, _, p_coords = _pile_layout(n_p_s, d_p_m)
            l_outer = (max(x for x, _ in p_coords) - min(x for x, _ in p_coords)) + d_p_m
            b_outer = (max(y for _, y in p_coords) - min(y for _, y in p_coords)) + d_p_m
        else:
            edge_m = max(0.25, d_p_m)
            l_outer = max(d_p_m, L_m - 2.0 * edge_m + d_p_m)
            b_outer = max(d_p_m, B_m - 2.0 * edge_m + d_p_m)
        L_eff = round(l_outer + spread, 2)
        B_eff = round(b_outer + spread, 2)
        model_note = (
            f"Khối móng quy ước mũi cọc TCVN 10304 §7.4.3 (mép ngoài hàng cọc {l_outer:.2f}×{b_outer:.2f}m, "
            f"D_qu = {z_base:.1f}m, L_qu×B_qu = {L_eff:.2f}×{B_eff:.2f}m, φ_tb/4 = {phi_tb/4.0:.1f}°)"
        )
    else:
        z_base = Df_m
        L_eff, B_eff = L_m, B_m
        model_note = f"Móng nông trực tiếp tại đáy Df = {z_base:.2f}m (L×B = {L_eff:.2f}×{B_eff:.2f}m)"

    # Tính sigma_zg0 tại z_base theo từng bước 0.2m
    sigma_zg0 = 0.0
    z_walk = 0.0
    while z_walk < z_base - 1e-6:
        dz = min(0.2, z_base - z_walk)
        zm = z_walk + 0.5 * dz
        ly = _soil_at_depth(profile, zm)
        sigma_zg0 += _effective_gamma(ly["gamma"], zm, gwl) * dz
        z_walk += dz

    gamma_tb_above = 20.0  # Dung trọng trung bình khối bê tông móng + đất đắp (TCVN 9362:2012)
    if ftype == "Móng cọc ép":
        # Trọng lượng khối móng quy ước gần bằng sigma_zg0 => áp lực gây lún p_gl ≈ N_std / (L_qu * B_qu)
        p_tc = sigma_zg0 + N_std / max(L_eff * B_eff, 0.5)
        p_gl = max(5.0, N_std / max(L_eff * B_eff, 0.5))
    else:
        p_tc = N_std / max(L_eff * B_eff, 0.36) + gamma_tb_above * Df_m
        p_gl = max(5.0, p_tc - sigma_zg0)

    # Phân lớp tính lún cộng tầng (h_i <= min(0.4*B_eff, 0.40m))
    beta = 0.8
    dz_step = max(0.20, min(0.40, 0.4 * min(L_eff, B_eff)))
    max_ha = max(3.5 * min(L_eff, B_eff), 12.0)

    rows: List[Dict[str, Any]] = []
    z_rel = 0.0
    sigma_zg_cur = sigma_zg0
    S_total_mm = 0.0
    Ha_m = 0.0

    for idx_i in range(1, 80):
        dz = dz_step
        z_mid_rel = z_rel + 0.5 * dz
        z_mid_abs = z_base + z_mid_rel
        ly = _soil_at_depth(profile, z_mid_abs)
        g_eff = _effective_gamma(ly["gamma"], z_mid_abs, gwl)

        sigma_zg_mid = sigma_zg_cur + g_eff * (0.5 * dz)
        sigma_zg_bot = sigma_zg_cur + g_eff * dz
        k0 = boussinesq_k0_center(L_eff, B_eff, z_mid_rel)
        sigma_zp = k0 * p_gl

        # Điều kiện dừng tầng chịu nén tích cực Ha (TCVN 9362:2012 §4.6.31)
        stop_ratio = 0.10 if ly["E0"] < 5.0 else 0.20
        if idx_i > 1 and (sigma_zp <= stop_ratio * sigma_zg_mid or z_rel >= max_ha):
            break

        ds_mm = beta * (sigma_zp * dz) / max(ly["E0"], 1.0)
        S_total_mm += ds_mm
        Ha_m = z_rel + dz

        rows.append(
            {
                "Lớp i": idx_i,
                "z dưới móng (m)": f"{z_rel:.2f} → {z_rel + dz:.2f}",
                "z_mid (m)": round(z_mid_rel, 2),
                "Đất nền": ly["name"],
                "h_i (m)": round(dz, 2),
                "E₀ (MPa)": round(ly["E0"], 1),
                "K₀": round(k0, 3),
                "σ_zg (kPa)": round(sigma_zg_mid, 1),
                "σ_zp (kPa)": round(sigma_zp, 1),
                "0.2·σ_zg (kPa)": round(stop_ratio * sigma_zg_mid, 1),
                "ΔS_i (mm)": round(ds_mm, 2),
            }
        )
        z_rel += dz
        sigma_zg_cur = sigma_zg_bot

    S_total_mm = round(S_total_mm, 2)
    Ha_m = round(Ha_m, 2)
    ok = S_total_mm <= s_allow_mm + 1e-4

    memo_lines = [
        f"**Thuyết minh Tính lún cộng tầng (TCVN 9362:2012 §4.6.28) — Móng `{found_rec.get('foundation_id', '')}` ({found_rec.get('axis_id', '')})**",
        f"1. **Mô hình & Nguồn địa chất:** {model_note}. Nguồn: {src_desc} (MNN = {gwl:.1f} m).",
        f"2. **Áp lực gây lún tại đáy tính lún ($z = {z_base:.2f}\\text{{ m}}$):** "
        f"$N_{{tc}} = {N_std:.1f}\\text{{ kN}}$; $\\sigma_{{zg,0}} = {sigma_zg0:.1f}\\text{{ kPa}}$; "
        f"$p_{{tc}} = {p_tc:.1f}\\text{{ kPa}} \\Rightarrow p_{{gl}} = p_{{tc}} - \\sigma_{{zg,0}} = {p_gl:.1f}\\text{{ kPa}}$.",
        f"3. **Cộng lún từng lớp ($S = \\beta \\sum \\frac{{\\sigma_{{zp,i}} h_i}}{{E_{{0,i}}}}$, $\\beta = 0.8$):** "
        f"Chiều sâu tầng chịu nén tích cực $H_a = {Ha_m:.2f}\\text{{ m}}$ ({len(rows)} lớp phân tố, dừng khi $\\sigma_{{zp}} \\le 0.2\\,\\sigma_{{zg}}$).",
        f"4. **Kết luận kiểm tra lún (Phụ lục E — TCVN 9362:2012):** "
        f"$S = \\mathbf{{{S_total_mm:.2f}\\text{{ mm}}}} {'\\le' if ok else '>'} [S] = {s_allow_mm:.0f}\\text{{ mm}}$ "
        f"$\\Rightarrow$ **{'✅ ĐẠT ĐIỀU KIỆN LÚN' if ok else '❌ VƯỢT GIỚI HẠN LÚN — CẦN MỞ RỘNG ĐÁY MÓNG HOẶC TĂNG CHIỀU DÀI CỌC'}**.",
    ]

    return {
        "foundation_id": found_rec.get("foundation_id", ""),
        "axis_id": found_rec.get("axis_id", ""),
        "foundation_type": ftype,
        "L_eff_m": L_eff,
        "B_eff_m": B_eff,
        "z_base_m": round(z_base, 2),
        "sigma_zg0_kPa": round(sigma_zg0, 1),
        "p_gl_kPa": round(p_gl, 1),
        "Ha_m": Ha_m,
        "S_total_mm": S_total_mm,
        "S_allow_mm": float(s_allow_mm),
        "ok": ok,
        "status_label": "✅ ĐẠT" if ok else "❌ VƯỢT [S]",
        "layer_rows": rows,
        "memo_md": "\n".join(memo_lines),
    }


def plot_settlement_stress_profile_2d(settle_res: Dict[str, Any], dark_bg: bool = True) -> go.Figure:
    """Vẽ biểu đồ tắt dần ứng suất phụ thêm σ_zp(z) & ứng suất bản thân 0.2·σ_zg(z) theo độ sâu dưới đáy móng."""
    rows = settle_res.get("layer_rows", [])
    bg_c = "#0B1120" if dark_bg else "#FFFFFF"
    plot_c = "#0F172A" if dark_bg else "#F8FAFC"
    txt_c = "#F8FAFC" if dark_bg else "#0F172A"
    grid_c = "#1E293B" if dark_bg else "#E2E8F0"

    zs = [0.0] + [r["z_mid (m)"] for r in rows]
    zp = [settle_res["p_gl_kPa"]] + [r["σ_zp (kPa)"] for r in rows]
    zg02 = [0.2 * settle_res["sigma_zg0_kPa"]] + [r["0.2·σ_zg (kPa)"] for r in rows]
    zg = [settle_res["sigma_zg0_kPa"]] + [r["σ_zg (kPa)"] for r in rows]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=zp, y=zs, mode="lines+markers",
            line=dict(color="#F43F5E", width=2.8),
            fill="tozerox", fillcolor="rgba(244, 63, 94, 0.14)",
            name="Ứng suất gây lún σ_zp(z)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=zg02, y=zs, mode="lines",
            line=dict(color="#F59E0B", width=2.2, dash="dash"),
            name="Ngưỡng tắt lún 0.2·σ_zg(z)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=zg, y=zs, mode="lines",
            line=dict(color="#38BDF8" if dark_bg else "#0284C7", width=1.8, dash="dot"),
            name="Ứng suất bản thân σ_zg(z)",
        )
    )
    fig.add_hline(
        y=settle_res["Ha_m"],
        line_dash="dashdot",
        line_color="#22C55E",
        annotation_text=f"Giới hạn H_a = {settle_res['Ha_m']:.2f} m | S = {settle_res['S_total_mm']:.1f} mm",
        annotation_font=dict(size=10, color="#22C55E"),
    )

    fig.update_layout(
        dragmode="pan",
        title=dict(
            text=f"Phân bố Ứng suất nền theo chiều sâu — Móng {settle_res['foundation_id']} (S = {settle_res['S_total_mm']:.1f} / {settle_res['S_allow_mm']:.0f} mm)",
            font=dict(size=13, color=txt_c),
            x=0.02,
        ),
        paper_bgcolor=bg_c,
        plot_bgcolor=plot_c,
        font=dict(color=txt_c, size=11),
        height=390,
        margin=dict(l=52, r=24, t=50, b=46),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(size=10, color=txt_c)),
    )
    fig.update_xaxes(title_text="Ứng suất đất nền σ (kPa)", gridcolor=grid_c, zerolinecolor=grid_c)
    fig.update_yaxes(title_text="Độ sâu z dưới đáy móng (m)", autorange="reversed", gridcolor=grid_c, zerolinecolor=grid_c)
    return fig


# ==============================================================================
# 2. MÓNG LỆCH TÂM BIÊN THEO RANH ĐẤT & THIẾT KẾ ĐÀ KIỀNG GÁNH LỆCH TÂM (STRAP BEAM)
# ==============================================================================
def infer_default_edge_eccentricity_m(info: ProjectInfo, found_rec: Dict[str, Any]) -> Tuple[float, float, str]:
    """
    Tự động nhận diện độ lệch tâm mặc định e (m) & nhịp nối sang cột trong L_đk (m) cho móng biên nhà phố:
    - Nếu là trục biên X (nhà phố giáp ranh 2 bên): dịch tâm móng vào trong e = (B_móng - c_cột)/2.
    - Nếu người dùng đã khai báo offset trên Mặt bằng Móng 2D (info.soil), ưu tiên đọc trực tiếp giá trị đó.
    """
    ax = str(found_rec.get("axis_id", "")).strip()
    L_m = float(found_rec.get("L_m", 1.5) or 1.5)
    B_m = float(found_rec.get("B_m", 1.5) or 1.5)
    col_c = max(0.20, float(info.preliminary.col_h_mm or 250) / 1000.0)
    span_x = float(info.grid.x_spans_m[0]) if info.grid.x_spans_m else 4.5
    span_y = float(info.grid.y_spans_m[0]) if info.grid.y_spans_m else 4.0

    # Đọc offset tùy chỉnh từ Mặt bằng Móng 2D nếu có lưu trên info.soil
    flay = getattr(info.soil, "foundation_layout", None) or {}
    if isinstance(flay, dict) and isinstance(flay.get("items"), list):
        for _it in flay["items"]:
            if isinstance(_it, dict) and str(_it.get("axis", "")).strip() == ax:
                e_it = max(abs(float(_it.get("ecc_x_m", 0.0) or 0.0)), abs(float(_it.get("ecc_y_m", 0.0) or 0.0)))
                if e_it > 0.01:
                    return round(e_it, 2), round(span_x, 2), f"Đồng bộ trực tiếp độ lệch tâm từ vị trí cột {ax} ({_it.get('col_role', 'Cột biên')})"
    custom_map = flay.get("offsets") if isinstance(flay, dict) else None
    if not custom_map:
        custom_map = getattr(info.soil, "foundation_plan_offsets", None) or getattr(info.soil, "footing_offsets", None)
    if isinstance(custom_map, dict) and ax in custom_map:
        val = custom_map[ax]
        if isinstance(val, (tuple, list)) and len(val) >= 2:
            e_saved = max(abs(float(val[0])), abs(float(val[1])))
            if e_saved > 0.01:
                return round(e_saved, 2), round(span_x, 2), f"Lấy từ dịch chuyển ranh đất Mặt bằng Móng 2D (trục {ax})"

    # Nhận diện trục biên nhà phố theo lưới trục X (trục đầu hoặc trục cuối)
    x_first = info.grid.x_labels[0] if info.grid.x_labels else "1"
    x_last = info.grid.x_labels[-1] if info.grid.x_labels else "2"
    ax_parts = [p.strip() for p in ax.replace("Trục", "").split("-")]
    is_edge_x = bool(ax_parts and ax_parts[0] in (x_first, x_last))

    if is_edge_x:
        e_auto = max(0.15, round(0.5 * (min(L_m, B_m) - col_c), 2))
        return e_auto, round(span_x, 2), f"Cột biên ranh đất (trục {ax}) — dịch tâm móng vào trong không lấn ranh"
    return 0.0, round(min(span_x, span_y), 2), f"Cột giữa (trục {ax}) — móng đặt đúng tâm (có thể nhập e > 0 để kiểm tra thử)"


def design_eccentric_footing_and_strap_beam(
    info: ProjectInfo,
    found_rec: Dict[str, Any],
    eccentricity_m: float,
    strap_span_m: float,
    strap_b_mm: int = 250,
    strap_h_mm: int = 500,
    inner_col_N_min_kN: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Kiểm tra móng lệch tâm biên (Không đà kiềng vs Có đà kiềng gánh lệch tâm) và thiết kế cốt thép
    Đà kiềng gánh lệch tâm (Strap Beam) chịu mô-men âm căng thớ trên theo TCVN 5574:2018.
    """
    mat = _get_mat_params(
        info.materials.concrete_grade,
        info.materials.main_rebar_grade,
        info.materials.stirrup_rebar_grade,
    )
    Rb, Rbt, Rs, Rsw, xi_R = mat["Rb"], mat["Rbt"], mat["Rs"], mat["Rsw"], mat["xi_R"]

    ftype = str(found_rec.get("foundation_type", info.soil.foundation_type))
    L_m = max(0.8, float(found_rec.get("L_m", 1.6) or 1.6))
    B_m = max(0.8, float(found_rec.get("B_m", 1.4) or 1.4))
    Df_m = max(0.8, float(found_rec.get("Df_m", info.soil.foundation_depth_m) or 1.5))
    N_std = max(10.0, float(found_rec.get("N_std_kN", 0.0) or float(found_rec.get("N_design_kN", 200.0)) / 1.2))
    N_des = max(12.0, float(found_rec.get("N_design_kN", N_std * 1.2) or N_std * 1.2))
    # Khử nhân kép 1.2/1.5 khi found_rec từ design_isolated_footing (lưu R0_allow_kPa = 1.2*R0 hoặc 1.5*R0),
    # đồng thời vẫn tôn trọng giá trị R0 tùy chỉnh nếu người dùng/bộ test truyền riêng
    _soil_r0_base = float(getattr(getattr(info, "soil", None), "soil_bearing_R0_kPa", 0.0) or 0.0)
    _rec_r0_base = float(found_rec.get("R0_base_kPa", 0.0) or 0.0)
    _rec_r0_allow = float(found_rec.get("R0_allow_kPa", 0.0) or 0.0)
    if _rec_r0_base > 1e-3:
        R0_allow = _rec_r0_base
    elif _rec_r0_allow > 1e-3:
        if _soil_r0_base > 1e-3 and (
            abs(_rec_r0_allow - 1.2 * _soil_r0_base) <= 0.25
            or abs(_rec_r0_allow - 1.5 * _soil_r0_base) <= 0.25
        ):
            R0_allow = _soil_r0_base
        else:
            R0_allow = _rec_r0_allow
    else:
        R0_allow = _soil_r0_base if _soil_r0_base > 1e-3 else 150.0
    gamma_tb = 20.0  # Dung trọng trung bình khối bê tông móng + đất đắp (TCVN 9362:2012)

    e = max(0.0, min(float(eccentricity_m), 0.48 * max(L_m, B_m)))
    L_strap = max(1.8, float(strap_span_m))
    b_sb = max(180, int(strap_b_mm))
    h_sb = max(300, int(strap_h_mm))
    h0_sb = max(200.0, float(h_sb) - 48.0)  # Lớp bảo vệ đáy tiếp xúc đất / BT lót lớn hơn

    # 1. ĐỐI CHIẾU TRƯỜNG HỢP 1: KHÔNG CÓ ĐÀ KIỀNG GÁNH LỆCH TÂM
    L_ecc_dir = max(L_m, B_m)
    B_perp = min(L_m, B_m)
    no_strap_ok = True
    no_strap_desc = ""
    if ftype == "Móng cọc ép":
        n_p = max(1, int(found_rec.get("pile_count", 2) or 2))
        d_p_m = max(0.20, float(found_rec.get("pile_section_mm", 250) or 250) / 1000.0)
        p_allow = float(found_rec.get("P_allow_pile_kN", info.soil.pile_capacity_kN) or 350.0)
        x_p = 1.5 * d_p_m
        sum_x2 = max(0.25, n_p * (x_p ** 2))
        p_max_no_strap = round((N_des * 1.08) / n_p + (N_des * e * x_p) / sum_x2, 1)
        no_strap_ok = p_max_no_strap <= p_allow + 1e-3
        no_strap_desc = f"Cọc chịu max = {p_max_no_strap:.1f} kN / P_tk = {p_allow:.1f} kN"
    else:
        if e <= L_ecc_dir / 6.0 + 1e-4:
            p_max_ns = (N_std / (L_ecc_dir * B_perp)) * (1.0 + 6.0 * e / L_ecc_dir) + gamma_tb * Df_m
            p_min_ns = (N_std / (L_ecc_dir * B_perp)) * (1.0 - 6.0 * e / L_ecc_dir) + gamma_tb * Df_m
            lift_off = False
        else:
            c_tri = max(0.15, 0.5 * L_ecc_dir - e)
            p_max_ns = (2.0 * N_std) / (3.0 * B_perp * c_tri) + gamma_tb * Df_m
            p_min_ns = 0.0
            lift_off = True
        no_strap_ok = (not lift_off) and (p_max_ns <= 1.2 * R0_allow + 1e-3)
        no_strap_desc = (
            f"p_max = {p_max_ns:.1f} kPa / 1.2R₀ = {1.2 * R0_allow:.1f} kPa"
            + (" (⚠️ TÁCH ĐÁY MÓNG e > L/6!)" if lift_off else f" (p_min = {p_min_ns:.1f} kPa)")
        )

    # 2. TRƯỜNG HỢP 2: CÓ ĐÀ KIỀNG GÁNH LỆCH TÂM (STRAP BEAM) NỐI SANG CỘT TRONG
    arm_inner = max(0.8, L_strap - e)
    R_A_des = round(N_des * (L_strap / arm_inner), 1)
    R_A_std = round(N_std * (L_strap / arm_inner), 1)
    dN_inner_des = round(R_A_des - N_des, 1)

    # Kiểm tra áp lực / tải cọc tại móng biên sau khi có đà kiềng phân bố đều
    if ftype == "Móng cọc ép":
        n_p = max(1, int(found_rec.get("pile_count", 2) or 2))
        p_allow = float(found_rec.get("P_allow_pile_kN", info.soil.pile_capacity_kN) or 350.0)
        p_with_strap = round((R_A_des * 1.08) / n_p, 1)
        footing_with_strap_ok = p_with_strap <= p_allow + 1e-3
        with_strap_desc = f"Phản lực cọc đều = {p_with_strap:.1f} kN / P_tk = {p_allow:.1f} kN"
    else:
        p_with_strap = round(R_A_std / (L_ecc_dir * B_perp) + gamma_tb * Df_m, 1)
        footing_with_strap_ok = p_with_strap <= R0_allow + 1e-3
        with_strap_desc = f"Áp lực đáy đều p_tc = {p_with_strap:.1f} kPa / R₀ = {R0_allow:.1f} kPa"

    # Kiểm tra ổn định chống nhổ cột trong (đồng nhất trạng thái giới hạn: ULS khi truyền N_min_ULS, SLS khi suy từ N_std)
    dN_inner_std = round(R_A_std - N_std, 1)
    if inner_col_N_min_kN is not None:
        n_in_check = float(inner_col_N_min_kN)
        uplift_ok = n_in_check >= 1.2 * dN_inner_des
    else:
        n_in_check = max(N_std * 0.85, 80.0)
        uplift_ok = n_in_check >= 1.2 * dN_inner_std

    # Nội lực & Thiết kế cốt thép Đà kiềng gánh lệch tâm (TCVN 5574:2018)
    g_self_des = round(1.1 * (b_sb / 1000.0) * (h_sb / 1000.0) * 25.0, 2)
    M_strap_top_kNm = round(N_des * e + (g_self_des * (L_strap ** 2)) / 12.0, 2)
    V_strap_kN = round(dN_inner_des + 0.5 * g_self_des * L_strap, 1)

    alpha_m = (M_strap_top_kNm * 1e6) / max(Rb * b_sb * (h0_sb ** 2), 1.0)
    alpha_R = xi_R * (1.0 - 0.5 * xi_R)
    section_flex_ok = alpha_m <= alpha_R
    xi = (1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * min(alpha_m, 0.499)))) if section_flex_ok else xi_R
    As_top_calc = round((xi * Rb * b_sb * h0_sb) / max(Rs, 1.0), 1)
    As_min = round(0.0015 * b_sb * h0_sb, 1)  # Tối thiểu 0.15% cho đà kiềng nền móng
    As_top_req = max(As_top_calc, As_min)

    # Chọn tổ hợp thép lớp TRÊN (chịu kéo chính!) gọn đẹp
    top_pick = (3, 18)
    for d_c in (16, 18, 20, 22, 25):
        for n_c in (2, 3, 4, 5, 6):
            if bar_area_mm2(n_c, d_c) >= As_top_req:
                top_pick = (n_c, d_c)
                break
        else:
            continue
        break
    As_top_prov = bar_area_mm2(*top_pick)
    Mu_strap, _, duct_sb = _calc_flexural_capacity_kNm(As_top_prov, b_sb, h0_sb, Rb, Rs, xi_R)

    # Thép lớp DƯỚI (>= 2Ø16 và >= 0.4 * As_top_req)
    As_bot_req = max(As_min, 0.4 * As_top_req)
    bot_pick = (2, 16)
    for d_c in (16, 18, 20):
        for n_c in (2, 3, 4):
            if bar_area_mm2(n_c, d_c) >= As_bot_req:
                bot_pick = (n_c, d_c)
                break
        else:
            continue
        break

    # Kiểm tra cắt & chọn cốt đai đà kiềng đúng Mục 8.1.3.3 TCVN 5574:2018 (tối ưu C trong [h0, 2h0])
    Q_crush = round(0.3 * Rb * b_sb * h0_sb / 1000.0, 1)
    s_sup_max = min(int(0.5 * h_sb), 150 if h_sb <= 450 else 200)

    def _strap_shear_cap(dw_mm: int, sw_mm: int) -> float:
        asw = bar_area_mm2(2, dw_mm)
        q_sw = (Rsw * asw) / max(50.0, float(sw_mm))
        mb = 1.5 * Rbt * b_sb * (h0_sb ** 2)
        c_opt = math.sqrt(mb / max(0.75 * q_sw, 1e-6))
        c_eff = max(h0_sb, min(2.0 * h0_sb, c_opt))
        q_b = min(2.5 * Rbt * b_sb * h0_sb, max(0.5 * Rbt * b_sb * h0_sb, mb / c_eff))
        q_s = 0.75 * q_sw * c_eff
        return round(min(q_b + q_s, 0.3 * Rb * b_sb * h0_sb) / 1000.0, 1)

    d_st, s_st = 10, 100
    Qu_cap = _strap_shear_cap(d_st, s_st)
    for d_try, s_try in ((8, 200), (8, 150), (8, 100), (10, 150), (10, 100)):
        if s_try > s_sup_max:
            continue
        q_u = _strap_shear_cap(d_try, s_try)
        d_st, s_st, Qu_cap = d_try, s_try, q_u
        if q_u >= V_strap_kN:
            break

    shear_ok = (V_strap_kN <= Q_crush) and (V_strap_kN <= Qu_cap)
    strap_ok = section_flex_ok and duct_sb and (Mu_strap >= M_strap_top_kNm - 0.1) and shear_ok and footing_with_strap_ok and uplift_ok

    fail_reasons: List[str] = []
    if not section_flex_ok:
        fail_reasons.append(f"Thiếu chiều cao chịu uốn (α_m = {alpha_m:.3f} > α_R = {alpha_R:.3f})")
    elif not duct_sb:
        fail_reasons.append("Thép chọn vượt giới hạn phá hoại dẻo (ξ > ξ_R) — cần tăng tiết diện b×h")
    if Mu_strap < M_strap_top_kNm - 0.1:
        fail_reasons.append(f"M_u = {Mu_strap:.1f} < M⁻ = {M_strap_top_kNm:.1f} kNm")
    if not shear_ok:
        fail_reasons.append(f"Thiếu khả năng chịu cắt (V = {V_strap_kN:.1f} > Q_u = {Qu_cap:.1f} kN)")
    if not footing_with_strap_ok:
        fail_reasons.append(f"Đáy móng/cọc quá tải sau gánh lệch tâm ({with_strap_desc})")
    if not uplift_ok:
        fail_reasons.append(f"Chưa đạt chống nhổ cột trong (N_min = {n_in_check:.1f} < 1.2·ΔN = {1.2 * dN_inner_des:.1f} kN)")

    memo_lines = [
        f"**Thuyết minh Móng lệch tâm biên & Đà kiềng gánh lệch tâm — Móng `{found_rec.get('foundation_id', '')}` ({found_rec.get('axis_id', '')})**",
        f"1. **Thông số lệch tâm ranh đất:** $N_{{tc}} = {N_std:.1f}\\text{{ kN}}$, $N_{{tt}} = {N_des:.1f}\\text{{ kN}}$, độ lệch tâm $e = {e:.2f}\\text{{ m}}$, nhịp nối sang cột trong $L_{{\\text{{đk}}}} = {L_strap:.2f}\\text{{ m}}$.",
        f"2. **Đối chiếu nếu KHÔNG làm đà kiềng gánh lệch tâm:** {no_strap_desc} $\\Rightarrow$ **{'Đạt' if no_strap_ok else '❌ KHÔNG ĐẠT — BẮT BUỘC LÀM ĐÀ KIỀNG GÁNH LỆCH TÂM'}**.",
        f"3. **Cân bằng lực khi CÓ Đà kiềng gánh lệch tâm ($b \\times h = {b_sb} \\times {h_sb}\\text{{ mm}}$):**",
        f"   - Phản lực đáy móng biên (phân bố đều): $R_{{A,tt}} = N_{{tt}} \\cdot \\frac{{L_{{\\text{{đk}}}}}}{{L_{{\\text{{đk}}}} - e}} = {N_des:.1f} \\times \\frac{{{L_strap:.2f}}}{{{arm_inner:.2f}}} = {R_A_des:.1f}\\text{{ kN}}$ ({with_strap_desc}).",
        f"   - Lực giảm tải tại cột trong: $\\Delta N_B = R_{{A,tt}} - N_{{tt}} = {dN_inner_des:.1f}\\text{{ kN}}$ (kiểm tra chống nhổ: $N_{{B,\\min}} = {n_in_check:.1f} \\ge 1.2\\Delta N_B = {1.2 * dN_inner_des:.1f}\\text{{ kN}} \\Rightarrow$ **{'ĐẠT' if uplift_ok else 'KHÔNG ĐẠT'}**).",
        f"4. **Thiết kế cốt thép Đà kiềng gánh lệch tâm (căng thớ TRÊN — TCVN 5574:2018):**",
        f"   - Mô-men âm tính toán (căng thớ trên): $M_{{\\text{{đk}}}}^- = N_{{tt}} \\cdot e + \\frac{{g_{{bt}} L_{{\\text{{đk}}}}^2}}{{12}} = {M_strap_top_kNm:.2f}\\text{{ kN·m}}$; Lực cắt $V_{{\\text{{đk}}}} = {V_strap_kN:.1f}\\text{{ kN}}$.",
        f"   - $\\alpha_m = {alpha_m:.4f} \\le \\alpha_R = {alpha_R:.3f} \\Rightarrow A_{{s,\\text{{trên,yc}}}} = {As_top_req:.1f}\\text{{ mm}}^2$ $\\Rightarrow$ Chọn **Thép TRÊN: {top_pick[0]}Ø{top_pick[1]}** ($A_{{s,bt}} = {As_top_prov:.1f}\\text{{ mm}}^2$, $M_u = {Mu_strap:.1f}\\text{{ kN·m}}$); **Thép DƯỚI: {bot_pick[0]}Ø{bot_pick[1]}**; **Thép ĐAI: Ø{d_st}a{s_st}/200** ($Q_u = {Qu_cap:.1f} \\ge V = {V_strap_kN:.1f}\\text{{ kN}}$).",
        f"5. **Kết luận:** **{'✅ ĐẠT — ĐỦ KHẢ NĂNG GÁNH LỆCH TÂM RANH ĐẤT' if strap_ok else '❌ CHƯA ĐẠT — CẦN TĂNG TIẾT DIỆN ĐÀ KIỀNG HOẶC MỞ RỘNG MÓNG'}**.",
    ]

    return {
        "foundation_id": found_rec.get("foundation_id", ""),
        "axis_id": found_rec.get("axis_id", ""),
        "eccentricity_m": round(e, 2),
        "strap_span_m": round(L_strap, 2),
        "strap_section": f"{b_sb}×{h_sb}",
        "no_strap_ok": no_strap_ok,
        "no_strap_desc": no_strap_desc,
        "with_strap_ok": footing_with_strap_ok,
        "with_strap_desc": with_strap_desc,
        "R_A_des_kN": R_A_des,
        "dN_inner_des_kN": dN_inner_des,
        "uplift_ok": uplift_ok,
        "M_strap_top_kNm": M_strap_top_kNm,
        "V_strap_kN": V_strap_kN,
        "top_rebar_label": f"{top_pick[0]}Ø{top_pick[1]}",
        "bot_rebar_label": f"{bot_pick[0]}Ø{bot_pick[1]}",
        "stirrup_label": f"Ø{d_st}a{s_st}/200",
        "Mu_strap_kNm": round(Mu_strap, 1),
        "Qu_strap_kN": Qu_cap,
        "strap_ok": strap_ok,
        "section_flex_ok": section_flex_ok,
        "duct_ok": duct_sb,
        "shear_ok": shear_ok,
        "alpha_m": round(alpha_m, 4),
        "alpha_R": round(alpha_R, 4),
        "fail_reasons": fail_reasons,
        "status_label": "✅ ĐẠT" if strap_ok else "❌ KHÔNG ĐẠT",
        "memo_md": "\n".join(memo_lines),
    }


def suggest_eccentric_strap_upgrades(
    info: ProjectInfo,
    found_rec: Dict[str, Any],
    eccentricity_m: float,
    strap_span_m: float,
    cur_b_mm: int,
    cur_h_mm: int,
    inner_col_N_min_kN: Optional[float] = None,
    max_options: int = 6,
) -> List[Dict[str, Any]]:
    """
    Tự động dò tìm các tiết diện Giằng móng (b × h) lớn hơn tiết diện hiện tại
    đạt đồng thời uốn, cắt, điều kiện phá hoại dẻo (ξ ≤ ξ_R) theo TCVN 5574:2018.
    Sắp xếp theo diện tích tiết diện tăng dần (kinh tế nhất xếp đầu tiên).
    """
    b_cands = [200, 220, 250, 300, 350, 400]
    h_cands = [400, 450, 500, 550, 600, 650, 700, 800]

    pairs: List[Tuple[int, int]] = []
    for b in b_cands:
        if b < int(cur_b_mm):
            continue
        for h in h_cands:
            if h < int(cur_h_mm):
                continue
            if b == int(cur_b_mm) and h == int(cur_h_mm):
                continue
            if h < b:
                continue
            pairs.append((b, h))

    # Ưu tiên tiết diện kinh tế (b*h nhỏ nhất), cùng diện tích ưu tiên h lớn hơn (tăng độ cứng uốn)
    pairs.sort(key=lambda bh: (bh[0] * bh[1], -bh[1], bh[0]))

    valid: List[Dict[str, Any]] = []
    for b, h in pairs:
        res = design_eccentric_footing_and_strap_beam(
            info=info,
            found_rec=found_rec,
            eccentricity_m=eccentricity_m,
            strap_span_m=strap_span_m,
            strap_b_mm=b,
            strap_h_mm=h,
            inner_col_N_min_kN=inner_col_N_min_kN,
        )
        # Xét đạt điều kiện tiết diện dầm giằng (uốn + dẻo + cắt)
        beam_ok = bool(res["section_flex_ok"] and res["duct_ok"] and res["shear_ok"] and (res["Mu_strap_kNm"] >= res["M_strap_top_kNm"] - 0.1))
        if beam_ok:
            valid.append(
                {
                    "b_mm": b,
                    "h_mm": h,
                    "section": f"{b}×{h}",
                    "strap_ok": bool(res["strap_ok"]),
                    "top_rebar": res["top_rebar_label"],
                    "bot_rebar": res["bot_rebar_label"],
                    "stirrup": res["stirrup_label"],
                    "Mu_kNm": res["Mu_strap_kNm"],
                    "M_kNm": res["M_strap_top_kNm"],
                    "Qu_kN": res["Qu_strap_kN"],
                    "label": (
                        f"{b}×{h} mm ("
                        + ("✅ Đạt" if res["strap_ok"] else "✅ Đạt tiết diện GM")
                        + f" — Thép trên {res['top_rebar_label']}, Mu={res['Mu_strap_kNm']:.1f} kNm)"
                    ),
                }
            )
            if len(valid) >= max_options:
                break
    return valid


def suggest_settlement_stiffening_upgrades(
    cur_tie_b_mm: int,
    cur_tie_h_mm: int,
    cur_plinth_b_mm: int,
    cur_plinth_h_mm: int,
) -> Dict[str, List[Tuple[int, int]]]:
    """Đề xuất các phương án tăng độ cứng Giằng móng (GM) & Đà kiềng (ĐK) để giảm độ lún lệch ΔS/L."""
    def _build_opts(cb: int, ch: int, b_pool: List[int], h_pool: List[int]) -> List[Tuple[int, int]]:
        out: List[Tuple[int, int]] = []
        for b in b_pool:
            if b < cb:
                continue
            for h in h_pool:
                if h <= ch and b <= cb:
                    continue
                if h < ch + 50 and b == cb:
                    continue
                if h < max(400, ch):
                    continue
                out.append((b, h))
        out.sort(key=lambda bh: (bh[0] * bh[1], -bh[1]))
        return out[:6]

    return {
        "tie": _build_opts(int(cur_tie_b_mm), int(cur_tie_h_mm), [200, 220, 250, 300, 350], [400, 450, 500, 550, 600, 700]),
        "plinth": _build_opts(int(cur_plinth_b_mm), int(cur_plinth_h_mm), [200, 220, 250, 300], [400, 450, 500, 550, 600]),
    }
