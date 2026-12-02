"""Phụ mục Thuyết minh Tải trọng Động đất (TCVN 9386:2012) & Dao động riêng 3D cho báo cáo Word."""

from __future__ import annotations

from typing import Any, Callable, List


def append_seismic_word_section(
    doc: Any,
    info: Any,
    effective_layers: List[Any],
    building_analysis: Any,
    add_paragraph_fn: Callable[..., Any],
    add_styled_table_fn: Callable[..., Any],
) -> None:
    """Chèn mục 2.1c Tải trọng Động đất & Modal 3D vào Chương 2 Word khi dự án bật tính Động đất."""
    eq_cfg = getattr(info, "seismic", None)
    eq_active = bool(
        (eq_cfg is not None and getattr(eq_cfg, "enabled", False))
        or (building_analysis is not None and getattr(building_analysis, "include_seismic", False))
    )
    if not eq_active:
        return

    from core.loads.seismic_load import calc_seismic_loads_by_story

    modal = getattr(building_analysis, "modal_analysis", None) or {}
    t1_x_ov = modal.get("T1_X_s") if modal.get("ok") else None
    t1_y_ov = modal.get("T1_Y_s") if modal.get("ok") else None
    phi_x_ov = modal.get("phi1_X") if modal.get("ok") else None
    phi_y_ov = modal.get("phi1_Y") if modal.get("ok") else None
    eq_x = calc_seismic_loads_by_story(info, direction="X", finishing_layers=effective_layers, T1_override_s=t1_x_ov, mode_shape_override=phi_x_ov)
    eq_y = calc_seismic_loads_by_story(info, direction="Y", finishing_layers=effective_layers, T1_override_s=t1_y_ov, mode_shape_override=phi_y_ov)

    add_paragraph_fn(
        doc,
        "2.1c. Tải trọng Động đất theo TCVN 9386:2012 (Phổ phản ứng thiết kế & Lực cắt đáy)",
        size_pt=11.0,
        bold=True,
        space_before=6,
    )
    add_paragraph_fn(
        doc,
        f"Địa bàn: {eq_x.region_key} | a_gR = {eq_x.agR_g:.4f}g, γ_I = {eq_x.gamma_I:.2f} → a_g = {eq_x.ag_g:.4f}g ({eq_x.ag_m_s2:.3f} m/s²) | "
        f"Nền đất loại {eq_x.ground_type} (S={eq_x.S:.2f}, T_B={eq_x.TB:.2f}s, T_C={eq_x.TC:.2f}s, T_D={eq_x.TD:.2f}s) | "
        f"Cấp dẻo {eq_x.ductility_class} (q = {eq_x.q_factor:.2f}) | Mức độ: {eq_x.seismic_level}.",
        size_pt=9.5,
        space_after=3,
    )
    add_paragraph_fn(
        doc,
        f"Tổng trọng lượng hữu hiệu tham gia động đất W = {eq_x.total_weight_kN:,.1f} kN (m = {eq_x.total_mass_t:,.1f} tấn) | "
        f"Phương X: T₁ = {eq_x.T1_used_s:.3f}s, S_d(T₁) = {eq_x.Sd_T1_g:.4f}g, F_bX = {eq_x.base_shear_Fb_kN:,.1f} kN ({eq_x.base_shear_ratio_pct:.2f}%W) | "
        f"Phương Y: T₁ = {eq_y.T1_used_s:.3f}s, S_d(T₁) = {eq_y.Sd_T1_g:.4f}g, F_bY = {eq_y.base_shear_Fb_kN:,.1f} kN ({eq_y.base_shear_ratio_pct:.2f}%W).",
        size_pt=9.5,
        space_after=4,
    )

    eq_rows = []
    for rx, ry in zip(eq_x.story_rows, eq_y.story_rows):
        eq_rows.append(
            [
                rx.story_name,
                f"+{rx.elevation_m:.2f}",
                f"{rx.weight_kN:,.1f}",
                f"{rx.mass_t:,.1f}",
                f"{rx.force_kN:,.1f}",
                f"{rx.story_shear_kN:,.1f}",
                f"{ry.force_kN:,.1f}",
                f"{ry.story_shear_kN:,.1f}",
            ]
        )
    add_styled_table_fn(
        doc,
        ["Tầng", "z (m)", "W_i (kN)", "m_i (tấn)", "F_iX (kN)", "V_iX (kN)", "F_iY (kN)", "V_iY (kN)"],
        eq_rows,
        font_size=8.8,
    )

    if modal.get("ok") and modal.get("modes"):
        add_paragraph_fn(
            doc,
            f"Bảng 2.1d. Kết quả Phân tích Dao động riêng 3D (Modal Eigenvalue — ΣUX={modal.get('sum_UX_pct', 0):.1f}%, ΣUY={modal.get('sum_UY_pct', 0):.1f}%):",
            size_pt=10.0,
            bold=True,
            space_before=5,
        )
        m_rows = [
            [
                f"Mode {m['mode']}",
                f"{m['T_s']:.4f}",
                f"{m['freq_Hz']:.3f}",
                f"{m['UX_pct']:.1f}%",
                f"{m['UY_pct']:.1f}%",
                f"{m['RZ_pct']:.1f}%",
                str(m["dominant"]),
            ]
            for m in modal["modes"][:6]
        ]
        add_styled_table_fn(
            doc,
            ["Mode", "Chu kỳ T (s)", "Tần số f (Hz)", "UX (%)", "UY (%)", "Xoắn RZ (%)", "Dạng ưu thế"],
            m_rows,
            font_size=8.8,
        )

    eq_sm = getattr(building_analysis, "seismic_summary", None) or {}
    if eq_sm.get("enabled"):
        add_paragraph_fn(
            doc,
            f"Kiểm tra chuyển vị lệch tầng động đất (§4.4.3.2) & P-Δ (§4.4.2.2): "
            f"max(d_r·ν/h) = {float(eq_sm.get('max_dr_nu_ratio', 0.0)):.4f} / [{float(eq_sm.get('limit_ratio', 0.005)):.4f}] "
            f"({'ĐẠT' if eq_sm.get('drift_ok', True) else 'KHÔNG ĐẠT'}) | "
            f"max θ_PΔ = {float(eq_sm.get('max_theta', 0.0)):.4f} ({'ĐẠT' if eq_sm.get('pdelta_ok', True) else 'KHÔNG ĐẠT'}).",
            size_pt=9.5,
            italic=True,
            space_after=4,
        )
