"""Mục 3.4 Thuyết minh Word (.docx): Chi tiết Cấu tạo & Triển khai Thép các Cấu kiện Phức tạp.

Dùng chung 100% SSOT `build_complex_detailing_specs` với tờ bản vẽ AutoCAD A3 `dxf_sheet_complex_details.py`
và tuân thủ sàn cỡ chữ chuẩn 12pt (Đợt 52) cùng ký hiệu cốt thép TCVN 6084:2012.
"""

from __future__ import annotations

from typing import Any, Callable

from core.cad.complex_detailing_specs import build_complex_detailing_specs


def append_complex_detailing_word_section(
    doc: Any,
    info: Any,
    results: Any,
    add_paragraph_fn: Callable[..., Any],
    add_styled_table_fn: Callable[..., Any],
) -> None:
    """Chèn mục 3.4 vào Thuyết minh Word đồng bộ 100% với tờ CAD Chi tiết Cấu tạo Phức tạp."""
    spec = build_complex_detailing_specs(info, results)
    sb = spec.strap_beam
    cs = spec.column_splice
    cj = spec.corner_or_joint

    add_paragraph_fn(
        doc,
        "3.4. Thuyết minh Triển khai Cốt thép & Chi tiết Cấu tạo Phức tạp (TCVN 5574:2018 • TCVN 9386:2012 • TCVN 6084:2012)",
        size_pt=12.0,
        bold=True,
        space_before=8,
        space_after=4,
    )
    add_paragraph_fn(
        doc,
        f"Toàn bộ quy cách neo, nối cốt thép và chi tiết cấu tạo dưới đây được đồng bộ trực tiếp với tờ bản vẽ "
        f"«CHI TIẾT CẤU TẠO PHỨC TẠP (TL 1/25)» trong hồ sơ CAD (.dxf); vật liệu bê tông {spec.concrete_grade}, "
        f"cốt thép chủ {spec.main_rebar_grade} và cốt thép đai {spec.stirrup_rebar_grade}.",
        size_pt=12.0,
        space_after=4,
    )

    # 3.4.1. Móng biên lệch tâm & Dầm giằng cân bằng (Strap Beam)
    add_paragraph_fn(
        doc,
        f"3.4.1. Móng biên lệch tâm {sb.foundation_id} ({sb.axis_id}) & Dầm giằng cân bằng (Strap Beam):",
        size_pt=12.0,
        bold=True,
        space_before=4,
    )
    add_paragraph_fn(
        doc,
        f"• Cơ sở bố trí: {sb.reason_note}. Độ lệch tâm ranh đất e = {sb.eccentricity_m:.2f} m, nhịp nối sang cột trong L = {sb.strap_span_m:.2f} m.\n"
        f"• Đối chiếu KHÔNG có đà kiềng gánh lệch tâm: {sb.no_strap_desc} ({'Đạt' if sb.no_strap_ok else 'Không đạt — cần bố trí đà kiềng gánh lệch tâm'}).\n"
        f"• Khi CÓ Dầm giằng cân bằng {sb.strap_b_mm}×{sb.strap_h_mm} mm: phản lực đáy móng biên đều R_A,tt = {sb.R_A_des_kN:.1f} kN "
        f"({sb.with_strap_desc}), lực giảm tải cột trong ΔN_B = {sb.dN_inner_des_kN:.1f} kN "
        f"(chống nhổ: {'ĐẠT' if sb.uplift_ok else 'KHÔNG ĐẠT'}). Cốt thép chủ lớp TRÊN chịu mô-men âm M⁻ = {sb.M_strap_top_kNm:.2f} kN·m.",
        size_pt=12.0,
        space_after=3,
    )
    add_styled_table_fn(
        doc,
        ["Cấu kiện", "Tiết diện (mm)", "M⁻ căng trên (kNm)", "V_cắt (kN)", "Thép TRÊN (chịu kéo)", "Thép DƯỚI", "Thép ĐAI", "Kết luận"],
        [
            [
                f"Dầm giằng {sb.foundation_id} ({sb.axis_id})",
                f"{sb.strap_b_mm}×{sb.strap_h_mm}",
                f"{sb.M_strap_top_kNm:.2f}",
                f"{sb.V_strap_kN:.1f}",
                sb.top_rebar_label,
                sb.bot_rebar_label,
                sb.stirrup_label,
                sb.status_label,
            ]
        ],
        font_size=12.0,
    )

    # 3.4.2. Mối nối thép cột, bẻ cổ chai & vùng dồn đai nút khung
    add_paragraph_fn(
        doc,
        f"3.4.2. Quy định Mối nối Cốt thép Cột ({cs.col_id}: {cs.b_mm}×{cs.h_mm} mm), Bẻ cổ chai & Vùng dồn đai nút khung:",
        size_pt=12.0,
        bold=True,
        space_before=6,
    )
    add_styled_table_fn(
        doc,
        ["Hạng mục cấu tạo cột", "Thông số triển khai (SSOT)", "Căn cứ tiêu chuẩn & lưu ý thi công"],
        [
            ["Cốt thép dọc điển hình", f"{cs.rebar_label} ({cs.rebar_grade})", "TCVN 5574:2018 & TCVN 6084:2012"],
            ["Chiều dài nối chồng L_lap", f"{cs.lap_length_mm} mm (≥ 40Ø)", f"Nối so le ≤ {cs.max_splice_ratio_pct}% tại 1 mặt cắt; khoảng dịch mối nối ≥ {cs.stagger_offset_mm} mm"],
            ["Vùng dồn đai chân/đầu cột l_c", f"{cs.confine_zone_mm} mm", f"max(h_c, H/6, 500 mm); bước đai {cs.stirrup_label} và giữ nguyên đai trong lõi nút khung"],
            ["Độ dốc uốn bẻ cổ chai", cs.bottleneck_slope, "Uốn trong phạm vi chiều cao dầm khi giật cấp tiết diện cột tầng trên"],
        ],
        font_size=12.0,
    )

    # 3.4.3. Chi tiết gia cường lỗ mở sàn
    add_paragraph_fn(
        doc,
        "3.4.3. Gia cường Cốt thép Lỗ mở Sàn (Giếng trời, Thông tầng & Hộp kỹ thuật MEP):",
        size_pt=12.0,
        bold=True,
        space_before=6,
    )
    add_styled_table_fn(
        doc,
        ["Tầng", "Lỗ mở", "Kích thước (mm)", "Phân loại", "Thép mép", "Thép góc 45°", "Neo L_a (mm)"],
        [
            [
                op.story_name,
                op.label,
                f"{op.width_mm}×{op.length_mm}",
                op.category,
                op.edge_rebar_label,
                op.diag_rebar_label,
                f"≥ {op.anchor_len_mm}",
            ]
            for op in spec.openings
        ],
        font_size=12.0,
    )

    # 3.4.4. Chi tiết Góc Vách Hầm – PVC Waterstop hoặc Nút khung Dầm–Cột biên
    if cj is not None:
        add_paragraph_fn(
            doc,
            f"3.4.4. {cj.title.title()}:",
            size_pt=12.0,
            bold=True,
            space_before=6,
        )
        if cj.mode == "basement":
            add_styled_table_fn(
                doc,
                ["Thông số cấu tạo vách & bản đáy hầm", "Giá trị thiết kế"],
                [
                    ["Chiều dày vách hầm / Bản đáy hầm", f"{cj.wall_thick_mm} mm / {cj.slab_thick_mm} mm ({cj.waterproof_grade})"],
                    ["Cốt thép vách / bản đáy (2 lớp)", f"Vách: {cj.wall_rebar_label} | Đáy: {cj.slab_rebar_label}"],
                    ["Mạch ngừng & Băng cản nước", f"Đặt mạch ngừng cao +{cj.waterstop_height_mm} mm trên mặt bản đáy; lắp PVC Waterstop V200 chính giữa vách"],
                    ["Chiều dài neo chữ L góc vách – đáy", f"≥ {cj.corner_anchor_mm} mm (≥ 40Ø)"],
                ],
                font_size=12.0,
            )
        else:
            add_styled_table_fn(
                doc,
                ["Thông số cấu tạo nút khung biên", "Giá trị thiết kế"],
                [
                    ["Tiết diện Dầm biên / Cột biên", f"Dầm {cj.beam_b_mm}×{cj.beam_h_mm} mm / Cột {cj.col_b_mm}×{cj.col_h_mm} mm"],
                    ["Thép chủ trên / dưới dầm neo vào cột", f"Trên: {cj.top_rebar_label} | Dưới: {cj.bot_rebar_label}"],
                    ["Chiều dài neo bẻ móc 90°", f"≥ {cj.corner_anchor_mm} mm (≥ 40Ø, đoạn bẻ thẳng ≥ 15Ø)"],
                    ["Cốt đai trong lõi nút khung", cj.joint_stirrup_label],
                ],
                font_size=12.0,
            )
        add_paragraph_fn(doc, f"Lưu ý thi công: {cj.note}", size_pt=12.0, italic=True, space_after=4)
