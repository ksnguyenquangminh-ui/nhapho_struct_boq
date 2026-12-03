"""Phụ mục Thuyết minh các tính năng Cơ học Kết cấu Nâng cao (Timoshenko/Nút cứng, RSA-CQC, Ổn định Lật/Trượt) cho Word."""

from __future__ import annotations

from typing import Any, Callable


def append_advanced_mechanics_word_section(
    doc: Any,
    info: Any,
    building_analysis: Any,
    add_paragraph_fn: Callable[..., Any],
    add_styled_table_fn: Callable[..., Any],
) -> None:
    """Chèn phụ mục 3.0d vào báo cáo Word nếu người dùng đã bật bất kỳ tính năng nâng cao nào."""
    if building_analysis is None:
        return
    adv_opts = getattr(building_analysis, "advanced_options", None) or {}
    en_tim = bool(adv_opts.get("enable_timoshenko_rigid_zones", False))
    rsa_res = getattr(building_analysis, "rsa_analysis", None) or {}
    stab_res = getattr(building_analysis, "stability_summary", None) or {}
    if not (en_tim or rsa_res.get("ok") or stab_res.get("enabled")):
        return

    add_paragraph_fn(
        doc,
        "3.0d. Các phân tích Cơ học Kết cấu Nâng cao đã kích hoạt (TCVN 5574:2018 • 2737:2023 • 9386:2012 • 9362:2012 • 10304:2025)",
        size_pt=10.5,
        bold=True,
        space_before=6,
    )

    if en_tim:
        rz_f = float(adv_opts.get("rigid_zone_factor", 0.50) or 0.50)
        add_paragraph_fn(
            doc,
            f"• Biến dạng cắt Timoshenko & Vùng nút cứng (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1): "
            f"Đã áp dụng tham số biến dạng cắt Φ = 12·E·I / (κ·G·A·L₀²) với κ = 5/6, ν = 0.20 và hệ số vùng nút cứng đầu thanh ρ_rz = {rz_f:.2f} "
            f"(chiều dài tịnh L₀ = L − a_i − a_j, khống chế a_i + a_j ≤ 0.45·L) vào toàn bộ ma trận độ cứng FEM.",
            size_pt=9.3,
            space_after=3,
        )

    if rsa_res.get("ok"):
        add_paragraph_fn(
            doc,
            f"• Phân tích Phổ phản ứng đa Mode RSA – {rsa_res.get('rule', 'CQC')} (TCVN 9386:2012 §4.3.3.3, cản nhớt ζ = {float(rsa_res.get('damping_zeta', 0.05)):.2f}): "
            f"Xét {rsa_res.get('n_modes_used', 0)} mode (ΣM_eff,X = {rsa_res.get('sum_UX_pct', 0):.1f}%, ΣM_eff,Y = {rsa_res.get('sum_UY_pct', 0):.1f}%). "
            f"Lực cắt đáy sau chuẩn hóa chặn dưới ≥ 85% F_b: V_RSA,X = {rsa_res.get('Vb_RSA_X_scaled_kN', 0):.1f} kN (scale ×{rsa_res.get('scale_factor_X', 1.0):.2f}), "
            f"V_RSA,Y = {rsa_res.get('Vb_RSA_Y_scaled_kN', 0):.1f} kN (scale ×{rsa_res.get('scale_factor_Y', 1.0):.2f}).",
            size_pt=9.3,
            space_after=3,
        )
        if rsa_res.get("story_rows"):
            add_styled_table_fn(
                doc,
                ["Tầng", "V_RSA X (kN)", "V_ELF X (kN)", "Lệch X", "V_RSA Y (kN)", "V_ELF Y (kN)", "Lệch Y"],
                [
                    [
                        str(r["story_name"]),
                        f"{r['V_RSA_X_kN']:.1f}",
                        f"{r['V_ELF_X_kN']:.1f}",
                        f"{r['diff_X_pct']:+.1f}%",
                        f"{r['V_RSA_Y_kN']:.1f}",
                        f"{r['V_ELF_Y_kN']:.1f}",
                        f"{r['diff_Y_pct']:+.1f}%",
                    ]
                    for r in rsa_res["story_rows"]
                ],
                font_size=8.6,
            )

    if stab_res.get("enabled"):
        add_paragraph_fn(
            doc,
            f"• Kiểm tra Ổn định Chống lật & Chống trượt tổng thể (TCVN 2737:2023 §5.1, TCVN 9362:2012 §4.6.20, TCVN 10304:2025, TCVN 9386:2012 §4.4.2): "
            f"Tổng tĩnh tải giữ ổn định G_k = {stab_res.get('G_dead_std_kN', 0):,.1f} kN (hệ số 0.90), chiều sâu ngàm Df_eff = {stab_res.get('Df_eff_m', 0):.2f} m; "
            f"sức kháng trượt: {stab_res.get('slide_basis', '')}. "
            f"Kết quả: min K_lật = {stab_res.get('min_K_overturn', 0):.2f}, min K_trượt = {stab_res.get('min_K_slide', 0):.2f} → "
            f"{'ĐẠT' if stab_res.get('ok') else 'KHÔNG ĐẠT'}.",
            size_pt=9.3,
            space_after=3,
        )
        if stab_res.get("cases"):
            add_styled_table_fn(
                doc,
                ["Trường hợp tải", "Phương", "V_đáy (kN)", "M_lật (kNm)", "M_giữ (kNm)", "K_lật/[GH]", "K_trượt/[GH]", "TCVN", "KL"],
                [
                    [
                        str(c["load_case"]),
                        str(c["direction"]),
                        f"{c['V_base_kN']:.1f}",
                        f"{c['M_overturn_kNm']:,.1f}",
                        f"{c['M_resist_kNm']:,.1f}",
                        f"{c['K_overturn']:.2f}/{c['K_overturn_lim']:.2f}",
                        f"{c['K_slide']:.2f}/{c['K_slide_lim']:.2f}",
                        str(c["standard_ref"]),
                        "ĐẠT" if c["ok"] else "KHÔNG ĐẠT",
                    ]
                    for c in stab_res["cases"]
                ],
                font_size=8.4,
            )
