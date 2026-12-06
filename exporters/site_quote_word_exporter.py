"""Xuất Bảng Báo Giá Thi Công Chi Tiết theo Tầng & Cấu kiện (.docx) — Xây mới & Cải tạo, G8 & Bảng m²."""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any, List

from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm

from core.site_management import compute_quote_totals, summarize_site_management
from exporters.site_docs_common import _add_national_header, _fmt_vnd, _new_vn_doc
from exporters.word_branding import (
    append_quote_terms_block,
    apply_word_branding_header_footer,
    resolve_effective_branding,
)
from exporters.word_report_primitives import _add_paragraph, _add_styled_table
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData


def export_quotation_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Bảng Báo Giá Thi Công Chi Tiết theo Tầng & Cấu kiện (.docx): Xây mới & Cải tạo, tùy chọn tách/gộp VT–NC–Máy & Bảng m²."""
    from core.quote_norms_engine import (
        QUOTE_PACKAGE_PRESETS,
        QUOTE_PRICING_METHODS,
        QUOTE_PROJECT_TYPES,
        analyze_quote_resource_norms,
        generate_default_m2_area_items,
    )

    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    qt = compute_quote_totals(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))
    show_split = bool(getattr(sm, "quote_show_split_in_export", True))

    is_reno = str(getattr(sm, "quote_project_type", QUOTE_PROJECT_TYPES[0]) or QUOTE_PROJECT_TYPES[0]) == QUOTE_PROJECT_TYPES[1]
    doc_title = (
        "BẢNG BÁO GIÁ THI CÔNG SỬA CHỮA – CẢI TẠO CÔNG TRÌNH"
        if is_reno
        else "BẢNG BÁO GIÁ THI CÔNG XÂY DỰNG CÔNG TRÌNH"
    )
    sub_hdr = (
        "(Chi tiết từng Tầng & Cấu kiện • Tách bạch Đơn giá Vật tư – Nhân công – Máy • Kèm Định mức TT 12/2021 & Quy đổi m²)"
        if show_split
        else "(Chi tiết từng Tầng & Cấu kiện • Báo giá Đơn giá trọn gói từng hạng mục gửi Chủ đầu tư • Kèm Quy đổi m²)"
    )
    doc = _new_vn_doc()
    if show_split:
        for _sec in doc.sections:
            _sec.orientation = WD_ORIENT.LANDSCAPE
            _sec.page_width = Cm(29.7)
            _sec.page_height = Cm(21.0)
            _sec.left_margin = Cm(1.5)
            _sec.right_margin = Cm(1.5)
            _sec.top_margin = Cm(1.6)
            _sec.bottom_margin = Cm(1.6)
    eff_branding = resolve_effective_branding(sm)
    apply_word_branding_header_footer(doc, eff_branding, fallback_company_name=str(pf.get("contractor_name", "") or ""))
    _add_national_header(doc, doc_title, sub_hdr)
    _add_styled_table(
        doc,
        ["Thông tin công trình", "Chi tiết báo giá"],
        [
            ["Tên công trình", pf["project_name"]],
            ["Địa điểm xây dựng", f"{pf['address']} ({pf['location']})"],
            ["Chủ đầu tư", pf["client_name"] or "—"],
            ["Đơn vị lập báo giá", f"{pf['contractor_name']} — {pf['site_manager_name']}"],
            ["Loại hình & Phương thức", f"{sm.quote_project_type} | {sm.quote_pricing_method}"],
            ["Quy mô & Diện tích sàn", f"{pf['num_stories']} tầng | {pf['total_floor_area_m2']:.1f} m² | {pf['foundation_type']} | BT {pf['concrete_grade']}, Thép {pf['rebar_grade']}"],
            ["Điều kiện mặt bằng / thi công", f"{sm.quote_condition_label} (Hệ số ×{qt['condition_factor']:.2f})"],
            ["Nguồn khối lượng Phần Thô", "Đồng bộ BOQ Bước 5 chi tiết từng tầng–cấu kiện" if pf["mode"] == "linked" else "Lập theo hồ sơ công trình & thư viện định mức chuẩn"],
        ],
        font_size=8.8,
    )

    all_items = [q for q in (sm.quote_items or []) if getattr(q, "included", True)]
    base_order = (
        ["Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo", "Phần Thô", "Phần Hoàn Thiện"]
        if is_reno
        else ["Phần Thô", "Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo", "Phần Hoàn Thiện"]
    )
    present_phases = [ph for ph in base_order if any(q.phase == ph for q in all_items)]
    for q in all_items:
        if q.phase and q.phase not in present_phases:
            present_phases.append(q.phase)
    if not present_phases:
        present_phases = ["Phần Thô", "Phần Hoàn Thiện"]

    roman = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII"]
    sec_idx = 0
    for ph in present_phases:
        ph_items = [q for q in all_items if q.phase == ph]
        ph_mat = sum(q.material_total_vnd for q in ph_items)
        ph_lab = sum(q.labor_total_vnd for q in ph_items)
        ph_mac = sum(q.machine_total_vnd for q in ph_items)
        ph_tot = sum(q.total_vnd for q in ph_items)
        r_lbl = roman[sec_idx] if sec_idx < len(roman) else str(sec_idx + 1)
        sec_idx += 1

        ph_hdr = (
            f"PHẦN {r_lbl}. {ph.upper()} (Tổng: {_fmt_vnd(ph_tot)} VNĐ — VT: {_fmt_vnd(ph_mat)} | NC: {_fmt_vnd(ph_lab)} | Máy: {_fmt_vnd(ph_mac)})"
            if show_split
            else f"PHẦN {r_lbl}. {ph.upper()} (Tổng: {_fmt_vnd(ph_tot)} VNĐ)"
        )
        _add_paragraph(doc, ph_hdr, size_pt=10.2, bold=True, space_before=8, space_after=3)

        # Nhóm dòng theo từng Tầng / Khu vực & thêm dòng Cộng từng tầng
        zones_in_ph = list(dict.fromkeys(str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") for q in ph_items))
        ph_rows: List[List[str]] = []
        for fz in zones_in_ph:
            z_items = [q for q in ph_items if (getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == fz]
            z_tot = sum(q.total_vnd for q in z_items)
            for q in z_items:
                desc = q.item_name
                qty_f = str(getattr(q, "qty_formula", "") or "").strip()
                if show_split:
                    extra_parts = []
                    if qty_f:
                        extra_parts.append(f"Diễn giải KL: {qty_f}")
                    if q.spec_note:
                        extra_parts.append(f"QC: {q.spec_note}")
                    if q.norm_summary:
                        extra_parts.append(f"ĐM: {q.norm_summary}")
                    if extra_parts:
                        desc = f"{desc}\n" + " | ".join(extra_parts)
                    ph_rows.append(
                        [
                            q.line_id,
                            f"{fz}\n({q.norm_code})" if q.norm_code else fz,
                            desc,
                            q.unit,
                            f"{q.effective_qty:,.2f}",
                            _fmt_vnd(q.material_unit_price_vnd),
                            _fmt_vnd(q.labor_unit_price_vnd),
                            _fmt_vnd(q.machine_unit_price_vnd),
                            _fmt_vnd(q.effective_unit_price_vnd),
                            _fmt_vnd(q.total_vnd),
                        ]
                    )
                else:
                    if q.spec_note:
                        desc = f"{desc} ({q.spec_note})"
                    if qty_f:
                        desc = f"{desc}\nDiễn giải KL: {qty_f}"
                    ph_rows.append(
                        [
                            q.line_id,
                            fz,
                            desc,
                            q.unit,
                            f"{q.effective_qty:,.2f}",
                            _fmt_vnd(q.effective_unit_price_vnd),
                            _fmt_vnd(q.total_vnd),
                        ]
                    )
            if len(zones_in_ph) > 1:
                if show_split:
                    ph_rows.append(["", "", f"Cộng {fz} ({len(z_items)} mục)", "", "", "", "", "", "", _fmt_vnd(z_tot)])
                else:
                    ph_rows.append(["", "", f"Cộng {fz} ({len(z_items)} mục)", "", "", "", _fmt_vnd(z_tot)])

        if show_split:
            _add_styled_table(
                doc,
                ["Mã", "Tầng / Mã ĐM", "Hạng mục công tác / Quy cách & Định mức", "ĐVT", "KL", "ĐG Vật tư", "ĐG Nhân công", "ĐG Máy", "Tổng ĐG", "Thành tiền"],
                ph_rows or [["—", "—", f"Chưa có hạng mục {ph}", "—", "0", "0", "0", "0", "0", "0"]],
                font_size=7.3,
            )
        else:
            _add_styled_table(
                doc,
                ["Mã", "Tầng / Khu vực", "Hạng mục công tác & Quy cách", "ĐVT", "KL", "Đơn giá (đ)", "Thành tiền (đ)"],
                ph_rows or [["—", "—", f"Chưa có hạng mục {ph}", "—", "0", "0", "0"]],
                font_size=8.2,
            )

    # Bảng tổng hợp theo từng Tầng / Khu vực (nếu có nhiều hơn 1 tầng)
    floor_totals = qt.get("floor_totals") or {}
    if len(floor_totals) > 1:
        r_fl = roman[sec_idx] if sec_idx < len(roman) else str(sec_idx + 1)
        sec_idx += 1
        _add_paragraph(doc, f"PHẦN {r_fl}. TỔNG HỢP CHI PHÍ TRỰC TIẾP THEO TỪNG TẦNG / KHU VỰC", size_pt=10.2, bold=True, space_before=8, space_after=3)
        tot_dir = max(1.0, float(qt.get("direct_subtotal_vnd", 1.0) or 1.0))
        fl_rows = []
        for fz, val in floor_totals.items():
            z_its = [q for q in all_items if (getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == fz]
            fl_rows.append(
                [
                    fz,
                    str(len(z_its)),
                    _fmt_vnd(sum(q.material_total_vnd for q in z_its)),
                    _fmt_vnd(sum(q.labor_total_vnd + q.machine_total_vnd for q in z_its)),
                    _fmt_vnd(val),
                    f"{val * 100.0 / tot_dir:.1f}%",
                ]
            )
        _add_styled_table(
            doc,
            ["Tầng / Khu vực", "Số mục", "Vật tư (đ)", "Nhân công & Máy (đ)", "Tổng cộng (đ)", "Tỷ trọng"],
            fl_rows,
            font_size=8.2,
        )

    # Bảng Báo giá theo m² xây dựng quy đổi
    area_items = list(getattr(sm, "quote_area_items", None) or []) or generate_default_m2_area_items(info, pf)
    m2_up = max(0.0, float(getattr(sm, "quote_m2_unit_price_vnd", 6_500_000.0) or 0.0))
    m2_raw = round(sum(a.base_area_m2 for a in area_items), 2)
    m2_conv = round(sum(a.converted_area_m2 for a in area_items), 2)
    m2_base = round(m2_conv * m2_up, 0)
    m2_adj = round(m2_base * qt["condition_factor"], 0)
    m2_disc = min(m2_adj, max(0.0, float(sm.quote_discount_vnd or 0.0)))
    m2_vat = round(max(0.0, m2_adj - m2_disc) * max(0.0, float(sm.quote_vat_pct or 0.0)) / 100.0, 0)
    m2_grand = round(max(0.0, m2_adj - m2_disc) + m2_vat, 0)
    pkg_tier = str(getattr(sm, "quote_package_tier", "Trọn gói — Mức Khá") or "Trọn gói — Mức Khá")
    pkg_meta = QUOTE_PACKAGE_PRESETS.get(pkg_tier, {})

    r_m2 = roman[sec_idx] if sec_idx < len(roman) else str(sec_idx + 1)
    sec_idx += 1
    _add_paragraph(
        doc,
        f"PHẦN {r_m2}. BẢNG BÁO GIÁ THEO m² XÂY DỰNG QUY ĐỔI — GÓI «{pkg_tier}» ({_fmt_vnd(m2_up)} đ/m²)",
        size_pt=10.2,
        bold=True,
        space_before=8,
        space_after=3,
    )
    if pkg_meta:
        _add_paragraph(
            doc,
            f"Phạm vi gói: {pkg_meta.get('scope_note', '')} | Vật tư cam kết: {pkg_meta.get('specs', '')}",
            size_pt=8.4,
            italic=True,
            space_after=3,
        )
    m2_rows = [
        [
            a.area_id,
            a.part_name,
            f"{a.base_area_m2:,.2f}",
            f"{a.coeff_pct:.0f}%",
            f"{a.converted_area_m2:,.2f}",
            _fmt_vnd(round(a.converted_area_m2 * m2_up, 0)),
            a.note or "—",
        ]
        for a in area_items
    ]
    m2_rows.append(
        [
            "TỔNG",
            f"Tổng diện tích quy đổi × {_fmt_vnd(m2_up)} đ/m² (HSĐK ×{qt['condition_factor']:.2f}, sau CK/VAT)",
            f"{m2_raw:,.2f}",
            "—",
            f"{m2_conv:,.2f}",
            _fmt_vnd(m2_grand),
            f"Gói {pkg_tier}",
        ]
    )
    _add_styled_table(
        doc,
        ["Mã", "Hạng mục diện tích", "DT thực (m²)", "Hệ số (%)", "DT quy đổi (m²)", "Thành tiền (đ)", "Ghi chú"],
        m2_rows,
        font_size=8.0,
    )

    # Bảng Tổng hợp giá trị Báo giá
    r_sum = roman[sec_idx] if sec_idx < len(roman) else str(sec_idx + 1)
    sec_idx += 1
    _add_paragraph(doc, f"PHẦN {r_sum}. TỔNG HỢP GIÁ TRỊ BÁO GIÁ & CƠ CẤU CHI PHÍ", size_pt=10.4, bold=True, space_before=8, space_after=3)
    sum_rows = []
    if show_split:
        sum_rows.extend(
            [
                ["1. Cơ cấu Vật tư (BOQ chi tiết)", _fmt_vnd(qt["material_total_vnd"]), "Vật tư chính & phụ theo định mức"],
                ["2. Cơ cấu Nhân công (BOQ chi tiết)", _fmt_vnd(qt["labor_total_vnd"]), "Nhân công trực tiếp thi công"],
                ["3. Cơ cấu Máy thi công & Phụ trợ", _fmt_vnd(qt["machine_total_vnd"]), "Bơm BT, ép cọc, máy đào/đục, xe xà bần"],
            ]
        )
    sum_rows.extend(
        [
            ["Cộng chi phí trực tiếp (BOQ)", _fmt_vnd(qt["direct_subtotal_vnd"]), f"{len(all_items)} hạng mục chi tiết"],
            [f"Điều chỉnh điều kiện thi công (×{qt['condition_factor']:.2f})", _fmt_vnd(qt["condition_extra_vnd"]), sm.quote_condition_label],
            [f"Chi phí chung & Quản lý ({sm.quote_overhead_pct:.1f}%)", _fmt_vnd(qt["overhead_vnd"]), "Chỉ huy công trường, điện nước tạm, ATLĐ"],
            [f"Dự phòng phát sinh ({sm.quote_contingency_pct:.1f}%)", _fmt_vnd(qt["contingency_vnd"]), "Dự phòng kỹ thuật & trượt giá"],
            [f"Lợi nhuận nhà thầu ({float(getattr(sm, 'quote_profit_pct', 0.0) or 0.0):.1f}%)", _fmt_vnd(qt.get("profit_vnd", 0.0)), "Chế độ Nhà thầu dân dụng"],
            ["Chiết khấu / Giảm giá thương mại", f"-{_fmt_vnd(qt['discount_vnd'])}", "Ưu đãi Chủ đầu tư"],
            [f"Thuế VAT ({sm.quote_vat_pct:.1f}%)", _fmt_vnd(qt["vat_vnd"]), "Theo thỏa thuận hợp đồng"],
            ["TỔNG BÁO GIÁ CHI TIẾT (BOQ)", _fmt_vnd(qt["boq_grand_total_vnd"]), "Tổng cộng chi tiết sau thuế/chiết khấu"],
            [f"TỔNG BÁO GIÁ THEO m² ({pkg_tier})", _fmt_vnd(m2_grand), f"{m2_conv:,.1f} m² quy đổi × {_fmt_vnd(m2_up)} đ/m²"],
            [
                f"GIÁ TRỊ BÁO GIÁ CHỐT HIỆU LỰC ({'THEO m²' if sm.quote_pricing_method == QUOTE_PRICING_METHODS[1] else 'THEO BOQ CHI TIẾT'})",
                _fmt_vnd(qt["grand_total_vnd"]),
                f"Đơn giá BQ: {_fmt_vnd(qt['unit_price_per_m2_vnd'])} đ/m² sàn",
            ],
        ]
    )
    _add_styled_table(doc, ["Khoản mục tổng hợp", "Giá trị (VNĐ)", "Ghi chú"], sum_rows, font_size=8.8)

    # Phụ lục tổng hợp hao phí vật tư & ngày công theo định mức (khi bật tách chi tiết)
    res_rows = analyze_quote_resource_norms(sm)
    if res_rows and show_split:
        r_res = roman[sec_idx] if sec_idx < len(roman) else str(sec_idx + 1)
        _add_paragraph(
            doc,
            f"PHẦN {r_res}. PHỤ LỤC TỔNG HỢP HAO PHÍ VẬT TƯ, NGÀY CÔNG & CA MÁY THEO ĐỊNH MỨC",
            size_pt=10.0,
            bold=True,
            space_before=8,
            space_after=3,
        )
        _add_styled_table(
            doc,
            ["Nhóm hao phí", "Tên vật tư / Nhân công / Máy", "ĐVT", "Tổng hao phí", "Mã công tác liên quan"],
            [
                [
                    r["Nhóm hao phí"],
                    r["Tên vật tư / Nhân công / Máy"],
                    r["ĐVT"],
                    f"{float(r['Tổng hao phí']):,.2f}",
                    r["Mã công tác liên quan"],
                ]
                for r in res_rows
            ],
            font_size=7.8,
        )

    append_quote_terms_block(doc, eff_branding)

    _add_paragraph(
        doc,
        f"\n{pf['location']}, ngày {datetime.now().strftime('%d')} tháng {datetime.now().strftime('%m')} năm {datetime.now().strftime('%Y')}",
        size_pt=9.5,
        italic=True,
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        space_before=8,
    )
    _add_styled_table(
        doc,
        ["XÁC NHẬN CỦA CHỦ ĐẦU TƯ", "ĐẠI DIỆN ĐƠN VỊ BÁO GIÁ / NHÀ THẦU"],
        [[f"\n\n\n{pf['client_name'] or '(Ký, ghi rõ họ tên)'}", f"\n\n\n{sm.contract.party_b_rep}"]],
        font_size=9.5,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
