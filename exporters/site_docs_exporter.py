"""Bộ xuất Hồ sơ Quản Lý & Nghiệm Thu Công trình (Word .docx & Excel .xlsx 10 sheet) chuẩn NĐ 06/2021, TT 10/2021, NĐ 37/2015, TT 02/2023."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from typing import Any, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.site_analytics import build_site_comparison_analytics
from exporters.site_contract_word_exporter import export_construction_contract_word_bytes
from core.site_management import (
    CONCRETE_CUBE_R28_MPA,
    compute_quote_totals,
    evaluate_concrete_sample_status,
    summarize_site_management,
)
from exporters.word_report_primitives import _add_paragraph, _add_styled_table
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData


def _new_vn_doc() -> Document:
    doc = Document()
    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(10.0)
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.8)
    return doc


def _add_national_header(doc: Document, title: str, subtitle: str = "") -> None:
    _add_paragraph(
        doc,
        "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n----------------",
        size_pt=10.5,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_after=6,
    )
    _add_paragraph(doc, title, size_pt=13.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=4, space_after=3)
    if subtitle:
        _add_paragraph(doc, subtitle, size_pt=9.5, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f}"


def _fmt_vn_date(date_str: str, long_form: bool = True) -> str:
    """Định dạng ngày chuẩn thể thức văn bản hành chính Việt Nam."""
    raw = str(date_str or "").strip()
    if not raw:
        return "ngày .... tháng .... năm 20...." if long_form else "—"
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            dt = datetime.strptime(raw[:10], fmt)
            return f"ngày {dt.day:02d} tháng {dt.month:02d} năm {dt.year}" if long_form else dt.strftime("%d/%m/%Y")
        except ValueError:
            continue
    return raw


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
                if show_split:
                    extra_parts = []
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


def export_site_diary_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Sổ Nhật ký Thi công Xây dựng (.docx) chuẩn Phụ lục IIa NĐ 06/2021/NĐ-CP kèm Chấm công, Vật tư & Thầu phụ."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    doc = _new_vn_doc()
    _add_national_header(
        doc,
        "SỔ NHẬT KÝ THI CÔNG XÂY DỰNG CÔNG TRÌNH",
        "(Lập theo Phụ lục IIa — Nghị định 06/2021/NĐ-CP & Nghị định 35/2023/NĐ-CP)",
    )
    _add_styled_table(
        doc,
        ["Thông tin công trình", "Nội dung chi tiết"],
        [
            ["Tên công trình", pf["project_name"]],
            ["Địa điểm xây dựng", f"{pf['address']} ({pf['location']})"],
            ["Quy mô & Cấp công trình", f"{pf['num_stories']} tầng | {pf['total_floor_area_m2']:.1f} m² | {pf['building_grade']} (TT 34/2026/TT-BXD)"],
            ["Chủ đầu tư", pf["client_name"] or "—"],
            ["Nhà thầu thi công / Chỉ huy trưởng", f"{pf['contractor_name']} — {pf['site_manager_name']}"],
            ["Tư vấn giám sát (TVGS)", pf["supervisor_name"] or "Chủ đầu tư trực tiếp giám sát"],
            ["Số Giấy phép xây dựng / Hợp đồng", f"GPXD: {pf['permit_number'] or '—'} | HĐ: {sm.contract.contract_no}"],
            ["Tổng hợp lũy kế hiện trường", f"{summ['total_diary_days']} ngày nhật ký | {summ['total_man_days']:.1f} công ({_fmt_vnd(summ['total_labor_cost_vnd'])} đ) | Vật tư: {_fmt_vnd(summ['total_material_cost_vnd'])} đ | Thầu phụ/CP chung: {_fmt_vnd(summ['total_subcontract_cost_vnd'])} đ"],
        ],
        font_size=9.2,
    )

    if not sm.diary_entries:
        _add_paragraph(doc, "Chưa có trang nhật ký thi công nào được ghi nhận.", size_pt=10.0, italic=True, space_before=8)
    else:
        for idx, entry in enumerate(sorted(sm.diary_entries, key=lambda x: x.date), 1):
            _add_paragraph(
                doc,
                f"NGÀY THỨ {idx:02d} — {_fmt_vn_date(entry.date, True).upper()} | Hạng mục/Vị trí: {entry.story_zone} | Tiến độ: {entry.progress_pct:.0f}%",
                size_pt=10.5,
                bold=True,
                space_before=10,
                space_after=3,
            )
            _add_styled_table(
                doc,
                ["Mục ghi chép (Phụ lục IIa NĐ 06/2021)", "Diễn biến thực tế tại công trường"],
                [
                    ["Thời tiết & Nhiệt độ", f"Sáng: {entry.weather_am} | Chiều: {entry.weather_pm} | Nhiệt độ: {entry.temp_c} | Ngừng mưa: {entry.rain_stop_hours:.1f} giờ"],
                    ["Nội dung công việc thi công trong ngày", entry.work_summary or "—"],
                    ["Máy móc, thiết bị thi công huy động", entry.equipment_used or "—"],
                    ["An toàn lao động & Vệ sinh môi trường", entry.safety_hse_note or "—"],
                    ["Tình hình chất lượng / Sự cố / Khắc phục", entry.quality_issue_note or "—"],
                    ["Ý kiến TVGS / Chủ đầu tư", f"TVGS: {entry.supervisor_comment or 'Không có'} | CĐT: {entry.client_comment or 'Không có'}"],
                ],
                font_size=8.8,
            )
            if entry.labor_entries:
                _add_paragraph(doc, "a) Bảng chấm nhân công trong ngày (đơn giá theo đúng mốc ngày):", size_pt=9.5, bold=True, space_before=4, space_after=2)
                _add_styled_table(
                    doc,
                    ["Nhân công / Tổ đội", "Vai trò", "Phần", "SL", "HS", "Tổng công", "Đơn giá (đ)", "Thành tiền (đ)", "Ghi chú"],
                    [
                        [
                            f"{lb.worker_name} ({lb.team_name})" if lb.worker_name else lb.team_name,
                            lb.worker_role,
                            lb.work_phase,
                            str(lb.headcount),
                            f"{lb.day_factor:.2f}",
                            f"{lb.man_days:.2f}",
                            _fmt_vnd(lb.unit_wage_vnd),
                            _fmt_vnd(lb.total_cost_vnd),
                            lb.work_zone or lb.note,
                        ]
                        for lb in entry.labor_entries
                    ],
                    font_size=8.2,
                )
            if entry.material_entries:
                _add_paragraph(doc, "b) Bảng vật tư nhập công trường trong ngày (đơn giá theo đúng mốc ngày):", size_pt=9.5, bold=True, space_before=4, space_after=2)
                _add_styled_table(
                    doc,
                    ["Phần", "Nhóm vật tư", "Tên & Quy cách", "ĐVT", "SL", "Đơn giá (đ)", "Thành tiền (đ)", "NCC / Phiếu", "CO/CQ & QC"],
                    [
                        [
                            mt.work_phase,
                            mt.material_group,
                            f"{mt.material_name} ({mt.spec_code})" if mt.spec_code else mt.material_name,
                            mt.unit,
                            f"{mt.quantity:g}",
                            _fmt_vnd(mt.unit_price_vnd),
                            _fmt_vnd(mt.total_cost_vnd),
                            f"{mt.supplier} / {mt.delivery_note_no}".strip(" /"),
                            f"{'CO/CQ' if mt.has_co_cq else 'Thiếu'} — {mt.qc_status}",
                        ]
                        for mt in entry.material_entries
                    ],
                    font_size=8.1,
                )

    if sm.subcontract_expenses:
        _add_paragraph(doc, "PHỤ LỤC NHẬT KÝ: CHI PHÍ THẦU PHỤ / KHOÁN GỌN & CHI PHÍ CHUNG CÔNG TRƯỜNG", size_pt=10.2, bold=True, space_before=8, space_after=3)
        _add_styled_table(
            doc,
            ["Mã", "Ngày", "Phần", "Loại chi phí", "Nội dung", "Đơn vị", "Số tiền (đ)", "Thanh toán"],
            [
                [s.entry_id, _fmt_vn_date(s.date, False), s.work_phase, s.expense_group, s.description, s.vendor_name or "—", _fmt_vnd(s.amount_vnd), s.payment_status]
                for s in sm.subcontract_expenses
            ],
            font_size=8.3,
        )

    _add_styled_table(
        doc,
        ["ĐẠI DIỆN NHÀ THẦU (CHỈ HUY TRƯỞNG)", "TƯ VẤN GIÁM SÁT", "ĐẠI DIỆN CHỦ ĐẦU TƯ"],
        [[f"\n\n\n{pf['site_manager_name']}", f"\n\n\n{pf['supervisor_name'] or '(Ký, ghi rõ họ tên)'}", f"\n\n\n{pf['client_name'] or '(Ký, ghi rõ họ tên)'}"]],
        font_size=9.2,
    )
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_acceptance_dossier_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Bộ Hồ sơ Biên bản Nghiệm thu Công trình nhà dân dụng (.docx) chuẩn NĐ 06/2021 & TT 10/2021."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    doc = _new_vn_doc()
    _add_national_header(
        doc,
        "BỘ HỒ SƠ NGHIỆM THU CÔNG TRÌNH XÂY DỰNG DÂN DỤNG",
        "(Áp dụng Nghị định 06/2021/NĐ-CP, Nghị định 35/2023/NĐ-CP, TT 10/2021/TT-BXD, TT 34/2026/TT-BXD & TCVN 4453:1995)",
    )
    _add_paragraph(
        doc,
        f"Công trình: {pf['project_name']} | Địa điểm: {pf['address']} | Quy mô: {pf['num_stories']} tầng ({pf['building_grade']}) | "
        f"Kết cấu: {pf['foundation_type']}, BT {pf['concrete_grade']}, Thép {pf['rebar_grade']}.",
        size_pt=9.8,
        bold=True,
        space_after=6,
    )

    _add_paragraph(doc, "PHẦN I. DANH MỤC TỔNG HỢP BIÊN BẢN NGHIỆM THU CÔNG TRÌNH", size_pt=11.0, bold=True, space_before=4, space_after=4)
    _add_styled_table(
        doc,
        ["Số BB", "Phân loại", "Giai đoạn", "Nội dung nghiệm thu", "Ngày KH", "Ngày NT", "Trạng thái"],
        [
            [r.record_no, r.category, r.stage, r.title, _fmt_vn_date(r.planned_date, False), _fmt_vn_date(r.inspect_date, False), r.status]
            for r in sm.acceptance_records
        ]
        or [["—", "—", "—", "Chưa khởi tạo danh mục nghiệm thu", "—", "—", "—"]],
        font_size=8.4,
    )

    if sm.concrete_samples:
        _add_paragraph(doc, "PHẦN II. SỔ THEO DÕI LẤY MẪU THÍ NGHIỆM NÉN BÊ TÔNG (TCVN 4453:1995 & TCVN 3118:2022)", size_pt=11.0, bold=True, space_before=8, space_after=4)
        _add_styled_table(
            doc,
            ["Mã mẫu", "Ngày đổ", "Cấu kiện", "Mác BT", "KL (m³)", "Độ sụt (cm)", "R7 (MPa)", "R28 (MPa)", "R28 yc", "Đánh giá"],
            [
                [
                    s.sample_code,
                    _fmt_vn_date(s.cast_date, False),
                    s.element_name,
                    s.concrete_grade,
                    f"{s.volume_m3:.1f}",
                    s.slump_cm,
                    f"{s.r7_mpa:.1f}" if s.r7_mpa > 0 else "—",
                    f"{s.r28_mpa:.1f}" if s.r28_mpa > 0 else "—",
                    f"{CONCRETE_CUBE_R28_MPA.get(s.concrete_grade.upper(), 32.1):.1f}",
                    evaluate_concrete_sample_status(s),
                ]
                for s in sm.concrete_samples
            ],
            font_size=8.4,
        )

    _add_paragraph(doc, "PHẦN III. CHI TIẾT CÁC BIÊN BẢN NGHIỆM THU", size_pt=11.0, bold=True, space_before=10, space_after=4)
    for rec in sm.acceptance_records:
        doc.add_page_break()
        _add_national_header(
            doc,
            f"BIÊN BẢN {rec.category.upper()}",
            f"Số: {rec.record_no}  •  Lập {_fmt_vn_date(rec.inspect_date, True)}",
        )
        _add_paragraph(doc, f"1. Công trình: {pf['project_name']} — Địa điểm: {pf['address']}.", size_pt=9.8)
        _add_paragraph(doc, f"2. Đối tượng nghiệm thu: {rec.title} (Vị trí/Phạm vi: {rec.location_zone or rec.stage}).", size_pt=9.8, bold=True)
        _add_paragraph(doc, "3. Thành phần trực tiếp nghiệm thu:", size_pt=9.8, bold=True, space_before=4)
        _add_paragraph(doc, f"   - Đại diện Chủ đầu tư: {pf['client_name'] or '................................................'}", size_pt=9.5)
        _add_paragraph(doc, f"   - Đại diện Tư vấn giám sát: {pf['supervisor_name'] or '................................................'}", size_pt=9.5)
        _add_paragraph(doc, f"   - Đại diện Nhà thầu thi công ({pf['contractor_name']}): {pf['site_manager_name']}", size_pt=9.5)
        _add_paragraph(doc, f"4. Căn cứ nghiệm thu & Tiêu chuẩn kỹ thuật áp dụng: {rec.standard_ref}.", size_pt=9.8, space_before=4)
        _add_paragraph(doc, f"5. Nội dung kiểm tra đánh giá chất lượng: {rec.check_criteria}", size_pt=9.8)
        _add_paragraph(doc, f"6. Hồ sơ tài liệu kèm theo: {rec.attachments_note}", size_pt=9.5, italic=True)
        _add_paragraph(
            doc,
            f"7. Kết luận nghiệm thu ({rec.status}): {rec.conclusion}",
            size_pt=10.0,
            bold=True,
            space_before=4,
            space_after=8,
        )
        _add_styled_table(
            doc,
            ["CHỦ ĐẦU TƯ\n(Ký, ghi rõ họ tên)", "TƯ VẤN GIÁM SÁT\n(Ký, ghi rõ họ tên)", "NHÀ THẦU THI CÔNG\n(Ký, ghi rõ họ tên)"],
            [[f"\n\n\n{pf['client_name'] or ''}", f"\n\n\n{pf['supervisor_name'] or ''}", f"\n\n\n{pf['site_manager_name']}"]],
            font_size=9.2,
        )

    doc.add_page_break()
    _add_paragraph(
        doc,
        "PHẦN IV. DANH MỤC HỒ SƠ HOÀN THÀNH CÔNG TRÌNH BÀN GIAO (PHỤ LỤC VIb — NĐ 06/2021/NĐ-CP)",
        size_pt=11.0,
        bold=True,
        space_before=4,
        space_after=4,
    )
    _add_styled_table(
        doc,
        ["TT", "Tên tài liệu hồ sơ hoàn thành công trình", "Đơn vị lập / Lưu trữ", "Tình trạng"],
        [
            ["1", f"Giấy phép xây dựng (Số: {pf['permit_number'] or '—'}) & Hồ sơ pháp lý liên quan", "Chủ đầu tư", "Bản sao / Bản chính"],
            ["2", "Hồ sơ thiết kế bản vẽ thi công & Thuyết minh tính toán kết cấu (Bước 1–6)", pf["design_consultant_name"], "Đã phê duyệt"],
            ["3", f"Sổ Nhật ký thi công xây dựng công trình ({summ['total_diary_days']} ngày ghi chép)", pf["contractor_name"], "Đầy đủ chữ ký"],
            ["4", f"Bộ Biên bản nghiệm thu vật liệu, công việc, giai đoạn & hoàn thành ({summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT)", "CĐT – TVGS – Nhà thầu", "Lưu hồ sơ bàn giao"],
            ["5", f"Chứng chỉ CO/CQ vật liệu & Phiếu kết quả thí nghiệm nén BT/kéo thép LAS-XD ({len(sm.concrete_samples)} tổ mẫu)", "Phòng LAS-XD", "Kèm phiếu gốc"],
            ["6", "Bản vẽ hoàn công kiến trúc, kết cấu & sơ đồ hệ thống Điện – Nước âm tường/sàn", pf["contractor_name"], "Ký xác nhận 3 bên"],
            ["7", f"Hợp đồng ({sm.contract.contract_no}), Phụ lục phát sinh, Quyết toán & Phiếu bảo hành ({sm.contract.warranty_months} tháng)", "Chủ đầu tư & Nhà thầu", "Đã đối chiếu"],
        ],
        font_size=8.6,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_contract_payment_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Hồ sơ Quản lý Hợp đồng, Phụ lục phát sinh & Tổng hợp Thanh toán (.docx) chuẩn TT 02/2023/TT-BXD."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    ct = sm.contract

    doc = _new_vn_doc()
    _add_national_header(
        doc,
        "HỒ SƠ QUẢN LÝ HỢP ĐỒNG, PHÁT SINH & THANH TOÁN CÔNG TRÌNH",
        "(Tuân thủ NĐ 37/2015/NĐ-CP, NĐ 50/2021/NĐ-CP, TT 02/2023/TT-BXD & Điều 28 NĐ 06/2021/NĐ-CP)",
    )
    _add_styled_table(
        doc,
        ["Điều khoản Hợp đồng", "Thông tin ghi nhận"],
        [
            ["Số Hợp đồng / Ngày ký", f"{ct.contract_no} (Ký {_fmt_vn_date(ct.sign_date, True)})"],
            ["Công trình / Địa điểm", f"{pf['project_name']} — {pf['address']}"],
            ["Bên A (Chủ đầu tư)", f"{ct.party_a_name or pf['client_name'] or '—'} | Đại diện: {ct.party_a_rep or '—'} | CCCD/MST: {ct.party_a_id or '—'}"],
            ["Bên B (Nhà thầu thi công)", f"{ct.party_b_name} | Đại diện: {ct.party_b_rep} | MST: {ct.party_b_tax_id or '—'}"],
            ["Tài khoản thanh toán", ct.bank_account_note or "Theo thỏa thuận hợp đồng"],
            ["Hình thức hợp đồng", f"{ct.contract_type} ({'Đã gồm VAT' if ct.vat_included else 'Chưa gồm VAT'})"],
            ["Thời gian thi công", f"Khởi công {_fmt_vn_date(ct.start_date, False)} — Thời hạn {ct.duration_days} ngày"],
            ["Giá trị Hợp đồng gốc", f"{_fmt_vnd(summ['original_contract_vnd'])} VNĐ"],
            ["Tổng Phụ lục phát sinh đã duyệt", f"{summ['approved_addenda_vnd']:+,.0f} VNĐ"],
            ["Giá trị Hợp đồng sau điều chỉnh", f"{_fmt_vnd(summ['revised_contract_vnd'])} VNĐ"],
            ["Tạm ứng / Giữ lại bảo hành", f"Tạm ứng {ct.advance_pct:.1f}% | Giữ lại bảo hành {ct.retention_pct:.1f}%"],
            ["Thời hạn bảo hành (Điều 28 NĐ 06/2021)", f"Tổng thể {ct.warranty_months} tháng (tối thiểu {pf['min_warranty_months']} tháng cho {pf['building_grade']}) | Kết cấu {ct.warranty_structure_months} tháng"],
            ["Tình hình thanh toán & Chi phí hiện trường", f"Đã thu: {_fmt_vnd(summ['total_paid_in_vnd'])} đ | Còn phải thu: {_fmt_vnd(summ['receivable_vnd'])} đ | Tổng chi công trường (VT+NC+TP): {_fmt_vnd(summ['total_site_spend_vnd'])} đ"],
        ],
        font_size=9.0,
    )

    _add_paragraph(doc, "1. BẢNG TỔNG HỢP PHỤ LỤC PHÁT SINH TĂNG / GIẢM", size_pt=10.8, bold=True, space_before=8, space_after=3)
    _add_styled_table(
        doc,
        ["Số PL", "Ngày", "Phần", "Nội dung phát sinh", "Loại", "Giá trị (VNĐ)", "Nguyên nhân", "Trạng thái"],
        [
            [a.addendum_no, a.date, a.work_phase, a.description, a.change_type, f"{a.signed_amount_vnd:+,.0f}", a.reason, a.status]
            for a in sm.addenda
        ]
        or [["—", "—", "—", "Không có phụ lục phát sinh", "—", "0", "—", "—"]],
        font_size=8.4,
    )

    _add_paragraph(doc, "2. BẢNG THEO DÕI TIẾN ĐỘ THANH TOÁN THEO ĐỢT & MỐC NGHIỆM THU", size_pt=10.8, bold=True, space_before=8, space_after=3)
    _add_styled_table(
        doc,
        ["Đợt", "Nội dung đợt thanh toán", "Mốc nghiệm thu gắn kèm", "% HĐ", "Giá trị đợt (đ)", "Đã thanh toán (đ)", "Ngày TT", "Trạng thái"],
        [
            [
                m.stage_no,
                m.milestone_name,
                m.linked_acceptance,
                f"{m.pct_contract:.1f}%",
                _fmt_vnd(m.amount_due_vnd),
                _fmt_vnd(m.amount_paid_vnd),
                m.paid_date or "—",
                m.status,
            ]
            for m in sm.payment_milestones
        ]
        or [["—", "Chưa lập lịch thanh toán", "—", "0%", "0", "0", "—", "—"]],
        font_size=8.4,
    )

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
        ["ĐẠI DIỆN BÊN A (CHỦ ĐẦU TƯ)", "ĐẠI DIỆN BÊN B (NHÀ THẦU THI CÔNG)"],
        [[f"\n\n\n{ct.party_a_rep or pf['client_name'] or '(Ký, ghi rõ họ tên)'}", f"\n\n\n{ct.party_b_rep}"]],
        font_size=9.5,
    )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_comparison_analytics_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Báo cáo Phân tích & So sánh Thi công Thực tế vs Báo giá Công trình (.docx)."""
    ana = build_site_comparison_analytics(info, boq_report=boq_report)
    summ = ana["summary"]
    pf = summ["profile"]
    kpi = ana["kpi"]

    doc = _new_vn_doc()
    _add_national_header(
        doc,
        "BÁO CÁO PHÂN TÍCH & SO SÁNH THI CÔNG THỰC TẾ VS BÁO GIÁ",
        "(Kiểm soát Lãi/Lỗ Phần Thô – Hoàn Thiện, Phân rã Trượt giá/Khối lượng, Dòng tiền & Tiến độ)",
    )
    _add_styled_table(
        doc,
        ["Chỉ tiêu quản trị dự án", "Giá trị", "Nhận định"],
        [
            ["Công trình", pf["project_name"], f"{pf['num_stories']} tầng — {pf['total_floor_area_m2']:.1f} m²"],
            ["Tổng Báo giá sau VAT/CK", f"{_fmt_vnd(kpi['quote_grand_total_vnd'])} VNĐ", f"HĐ gốc: {_fmt_vnd(summ['original_contract_vnd'])} đ"],
            ["Doanh thu mốc (sau Phụ lục duyệt)", f"{_fmt_vnd(kpi['benchmark_revenue_vnd'])} VNĐ", f"Phát sinh duyệt: {summ['approved_addenda_vnd']:+,.0f} đ"],
            ["Tổng Thực chi (Vật tư + NC + Thầu phụ)", f"{_fmt_vnd(kpi['total_actual_spend_vnd'])} VNĐ", f"Phần Thô {_fmt_vnd(kpi['actual_rough_vnd'])} đ | Hoàn thiện {_fmt_vnd(kpi['actual_finish_vnd'])} đ"],
            ["Lãi / Lỗ gộp dự kiến", f"{kpi['gross_profit_vnd']:+,.0f} VNĐ", f"Biên lợi nhuận gộp: {kpi['gross_margin_pct']:.1f}%"],
            ["Dòng tiền ròng (Đã thu − Thực chi)", f"{kpi['net_cashflow_vnd']:+,.0f} VNĐ", f"Đã thu CĐT: {_fmt_vnd(kpi['total_paid_in_vnd'])} đ | Công nợ NCC/TP: {_fmt_vnd(kpi['unpaid_vendor_vnd'])} đ"],
        ],
        font_size=9.0,
    )

    _add_paragraph(doc, "1. CHẨN ĐOÁN NHANH CÁC VẤN ĐỀ GIỮA BÁO GIÁ & THỰC TẾ", size_pt=10.8, bold=True, space_before=8, space_after=3)
    for msg in ana["diagnostic_alerts"]:
        _add_paragraph(doc, f"• {msg}", size_pt=9.4, space_after=2)

    _add_paragraph(doc, "2. SO SÁNH PHẦN THÔ — PHẦN HOÀN THIỆN — TỔNG HỢP", size_pt=10.8, bold=True, space_before=8, space_after=3)
    _add_styled_table(
        doc,
        ["Giai đoạn", "Báo giá gốc", "Phát sinh", "Doanh thu ĐC", "VT Thực chi", "NC Thực chi", "Thầu phụ", "Tổng chi", "Lãi/Lỗ gộp", "Đánh giá"],
        [
            [
                r["Giai đoạn"],
                _fmt_vnd(r["Báo giá gốc (VNĐ)"]),
                _fmt_vnd(r["Phát sinh duyệt (VNĐ)"]),
                _fmt_vnd(r["Doanh thu điều chỉnh (VNĐ)"]),
                _fmt_vnd(r["Thực chi Vật tư (VNĐ)"]),
                _fmt_vnd(r["Thực chi Nhân công (VNĐ)"]),
                _fmt_vnd(r["Thầu phụ & CP chung (VNĐ)"]),
                _fmt_vnd(r["Tổng Thực chi (VNĐ)"]),
                f"{r['Lãi / Lỗ gộp (VNĐ)']:+,.0f}",
                r["Đánh giá"],
            ]
            for r in ana["phase_comparison_rows"]
        ],
        font_size=7.8,
    )

    _add_paragraph(doc, "3. PHÂN TÍCH CHÊNH LỆCH HẠNG MỤC (TÁCH TRƯỢT GIÁ VS HAO HỤT KHỐI LƯỢNG)", size_pt=10.8, bold=True, space_before=8, space_after=3)
    _add_styled_table(
        doc,
        ["Hạng mục", "ĐVT", "KL BG", "KL Thực", "Báo giá (đ)", "Thực chi (đ)", "Lệch Trượt giá", "Lệch Khối lượng", "Tổng chênh lệch", "Chẩn đoán"],
        [
            [
                r["Hạng mục"],
                r["ĐVT"],
                f"{r['KL Báo giá']:,.1f}",
                f"{r['KL Thực tế']:,.1f}",
                _fmt_vnd(r["Báo giá (VNĐ)"]),
                _fmt_vnd(r["Thực chi (VNĐ)"]),
                f"{r['Lệch do Trượt giá (VNĐ)']:+,.0f}",
                f"{r['Lệch do Khối lượng (VNĐ)']:+,.0f}",
                f"{r['Chênh lệch Tổng (Thực−BG)']:+,.0f}",
                r["Chẩn đoán"],
            ]
            for r in ana["item_variance_rows"]
        ]
        or [["—", "—", "0", "0", "0", "0", "0", "0", "0", "Chưa có dữ liệu đối chiếu"]],
        font_size=7.8,
    )

    if ana["schedule_rows"]:
        _add_paragraph(doc, "4. ĐỐI CHIẾU TIẾN ĐỘ CÁC MỐC NGHIỆM THU", size_pt=10.8, bold=True, space_before=8, space_after=3)
        _add_styled_table(
            doc,
            ["Số BB", "Giai đoạn", "Hạng mục nghiệm thu", "Ngày KH", "Ngày NT", "Lệch (ngày)", "Đánh giá"],
            [
                [r["Số BB"], r["Giai đoạn"], r["Hạng mục nghiệm thu"], r["Ngày kế hoạch"], r["Ngày thực tế"], str(r["Chênh lệch (ngày)"]), r["Đánh giá tiến độ"]]
                for r in ana["schedule_rows"]
            ],
            font_size=8.2,
        )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_site_management_excel_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất file Excel (.xlsx) 10 sheet tổng hợp Báo giá, Lịch sử giá theo ngày, Nhật ký, Chấm công, Vật tư, Thầu phụ, Nghiệm thu, Hợp đồng & Phân tích So sánh."""
    sm: SiteManagementData = info.site_management
    ana = build_site_comparison_analytics(info, boq_report=boq_report)
    summ = ana["summary"]
    pf = summ["profile"]
    qt = ana["quote_totals"]

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    hdr_font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Arial", size=9.5)
    bold_font = Font(name="Arial", size=10, bold=True)
    thin = Side(style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_sheet(ws, headers: List[str], rows: List[List[Any]]) -> None:
        ws.append(headers)
        for col_i in range(1, len(headers) + 1):
            c = ws.cell(row=1, column=col_i)
            c.fill = hdr_fill
            c.font = hdr_font
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        for r in rows:
            ws.append(r)
        for row_i in range(2, ws.max_row + 1):
            for col_i in range(1, len(headers) + 1):
                c = ws.cell(row=row_i, column=col_i)
                c.font = body_font
                c.border = border
                c.alignment = Alignment(vertical="center", wrap_text=True)
        for col_i in range(1, len(headers) + 1):
            w_max = max(len(str(ws.cell(row=r, column=col_i).value or "")) for r in range(1, ws.max_row + 1))
            ws.column_dimensions[get_column_letter(col_i)].width = min(46, max(12, w_max + 4))

    ws1 = wb.active
    ws1.title = "1_TongHop_DongTien"
    _style_sheet(
        ws1,
        ["Chỉ tiêu quản lý công trình", "Giá trị", "Đơn vị / Ghi chú"],
        [
            ["Tên công trình", pf["project_name"], pf["mode_label"]],
            ["Địa điểm & Quy mô", f"{pf['address']} ({pf['num_stories']} tầng, {pf['total_floor_area_m2']} m²)", pf["building_grade"]],
            ["Báo giá Phần Thô", qt["rough_total_vnd"], "VNĐ"],
            ["Báo giá Phần Hoàn Thiện", qt["finish_total_vnd"], "VNĐ"],
            ["Tổng Báo giá sau VAT/CK", qt["grand_total_vnd"], f"BQ {qt['unit_price_per_m2_vnd']:,.0f} đ/m²"],
            ["Tổng số ngày nhật ký đã ghi", summ["total_diary_days"], f"Tiến độ hiện tại: {summ['latest_progress_pct']:.0f}%"],
            ["Tổng ngày công nhân công", summ["total_man_days"], "công"],
            ["Tổng chi phí nhân công lũy kế", summ["total_labor_cost_vnd"], "VNĐ"],
            ["Tổng chi phí vật tư nhập lũy kế", summ["total_material_cost_vnd"], "VNĐ"],
            ["Tổng chi phí Thầu phụ & CP chung", summ["total_subcontract_cost_vnd"], "VNĐ"],
            ["Tổng chi công trường (VT + NC + TP)", summ["total_site_spend_vnd"], "VNĐ"],
            ["Công nợ NCC / Thầu phụ chưa trả", summ["unpaid_vendor_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng gốc", summ["original_contract_vnd"], sm.contract.contract_no],
            ["Phụ lục phát sinh đã duyệt", summ["approved_addenda_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng sau điều chỉnh", summ["revised_contract_vnd"], "VNĐ"],
            ["Tổng tiền đã thu của Chủ đầu tư", summ["total_paid_in_vnd"], "VNĐ"],
            ["Công nợ còn phải thu CĐT", summ["receivable_vnd"], "VNĐ"],
            ["Lãi / Lỗ gộp dự kiến (Doanh thu − Chi)", ana["kpi"]["gross_profit_vnd"], f"Biên LN gộp: {ana['kpi']['gross_margin_pct']:.1f}%"],
            ["Dòng tiền ròng hiện tại (Thu − Chi)", summ["net_cashflow_vnd"], "VNĐ"],
            ["Tiến độ Hồ sơ nghiệm thu", f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT ({summ['acceptance_pct']:.1f}%)", "NĐ 06/2021/NĐ-CP"],
        ],
    )

    from core.quote_g8_engine import (
        G8_RESOURCE_CATALOG,
        build_g8_material_analysis,
        build_g8_material_summary,
        get_effective_g8_base_prices,
    )
    from core.quote_norms_engine import (
        compute_m2_quote_summary,
        generate_default_m2_area_items,
    )

    # Sheet 2: Tiên lượng Công trình với công thức Excel sống chuẩn G8
    q_list = list(sm.quote_items or [])
    ws2 = wb.create_sheet("2_BaoGia_Tho_HoanThien")
    ws2_rows = []
    for idx_q, q in enumerate(q_list, start=2):
        ws2_rows.append(
            [
                q.line_id,
                getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà",
                q.phase,
                q.norm_code,
                q.category,
                q.item_name,
                q.norm_summary or q.spec_note,
                q.unit,
                q.effective_qty,
                q.material_unit_price_vnd,
                q.labor_unit_price_vnd,
                q.machine_unit_price_vnd,
                f"=J{idx_q}+K{idx_q}+L{idx_q}",
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*J{idx_q},0),0)',
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*K{idx_q},0),0)',
                f'=IF(R{idx_q}="Có",ROUND(I{idx_q}*L{idx_q},0),0)',
                f"=N{idx_q}+O{idx_q}+P{idx_q}",
                "Có" if getattr(q, "included", True) else "Bỏ chọn",
                q.multiplier,
                "Khoán tay" if getattr(q, "price_mode", "auto_g8") == "manual" else "G8 tự động",
            ]
        )
    last_q_row = max(2, len(q_list) + 1)
    tot_q_row = len(q_list) + 2
    if q_list:
        ws2_rows.append(
            [
                "TỔNG", "", "", "", "", "CỘNG CHI PHÍ TRỰC TIẾP (T = VL + NC + M)", "", "", "",
                "", "", "", "",
                f"=SUM(N2:N{last_q_row})",
                f"=SUM(O2:O{last_q_row})",
                f"=SUM(P2:P{last_q_row})",
                f"=SUM(Q2:Q{last_q_row})",
                "", "", "",
            ]
        )
    _style_sheet(
        ws2,
        [
            "Mã", "Tầng / Khu vực", "Giai đoạn", "Mã ĐM", "Nhóm", "Hạng mục báo giá", "Định mức / Quy cách",
            "ĐVT", "KL tính giá",
            "ĐG Vật tư (VNĐ)", "ĐG Nhân công (VNĐ)", "ĐG Máy (VNĐ)", "Tổng ĐG (VNĐ)",
            "TT Vật tư (VNĐ)", "TT Nhân công (VNĐ)", "TT Máy (VNĐ)", "Thành tiền (VNĐ)",
            "Tính giá", "Hệ số", "Kiểu giá",
        ],
        ws2_rows,
    )
    for r_i in range(2, ws2.max_row + 1):
        ws2.cell(r_i, 9).number_format = "#,##0.00"
        for c_i in range(10, 18):
            ws2.cell(r_i, c_i).number_format = "#,##0"

    # Sheet 2b: Báo giá theo m² xây dựng với công thức sống
    area_items_xl = list(getattr(sm, "quote_area_items", None) or []) or generate_default_m2_area_items(info, pf)
    m2_up_xl = max(0.0, float(getattr(sm, "quote_m2_unit_price_vnd", 6_500_000.0) or 0.0))
    m2_sum_xl = compute_m2_quote_summary(sm)
    ws2b = wb.create_sheet("2b_BaoGia_Theo_m2")
    ws2b_rows = [
        [
            a.area_id, a.part_name, a.length_m, a.width_m, a.base_area_m2, a.coeff_pct,
            f"=ROUND(E{r_i}*F{r_i}/100,2)", m2_up_xl, f"=ROUND(G{r_i}*H{r_i},0)", a.note,
        ]
        for r_i, a in enumerate(area_items_xl, start=2)
    ]
    last_m2_r = max(2, len(area_items_xl) + 1)
    ws2b_rows.append(
        [
            "TỔNG", f"Gói: {m2_sum_xl['package_tier']} (HSĐK ×{m2_sum_xl['condition_factor']:.2f})",
            0.0, 0.0, f"=SUM(E2:E{last_m2_r})", 0.0,
            f"=SUM(G2:G{last_m2_r})", m2_up_xl, f"=ROUND(SUM(I2:I{last_m2_r})*{m2_sum_xl['condition_factor']:.4f},0)",
            sm.quote_condition_label,
        ]
    )
    _style_sheet(
        ws2b,
        ["Mã", "Hạng mục diện tích", "Dài (m)", "Rộng (m)", "DT thực (m²)", "Hệ số (%)", "DT quy đổi (m²)", "Đơn giá m² (VNĐ)", "Thành tiền (VNĐ)", "Ghi chú"],
        ws2b_rows,
    )
    for r_i in range(2, ws2b.max_row + 1):
        ws2b.cell(r_i, 5).number_format = "#,##0.00"
        ws2b.cell(r_i, 7).number_format = "#,##0.00"
        ws2b.cell(r_i, 8).number_format = "#,##0"
        ws2b.cell(r_i, 9).number_format = "#,##0"

    # Sheet 2c: Tổng hợp Vật tư – Nhân công – Máy (THVT chuẩn G8, liên kết sống sang 2d_GiaGoc_G8)
    n_st_xl = int(pf.get("num_stories", 4) or 4)
    thvt_xl = build_g8_material_summary(sm, num_stories=n_st_xl)
    ws2c = wb.create_sheet("2c_DinhMuc_VatTu_Cong")
    ws2c_rows = [
        [
            r["Mã TN"],
            r["Nhóm"],
            r["Tên Vật tư / Nhân công / Máy"],
            r["ĐVT"],
            r["Tổng khối lượng"],
            f"=INDEX('2d_GiaGoc_G8'!$E$2:$E$200,MATCH(A{r_i},'2d_GiaGoc_G8'!$A$2:$A$200,0))",
            f"=ROUND(E{r_i}*F{r_i},0)",
        ]
        for r_i, r in enumerate(thvt_xl["rows"], start=2)
    ]
    if thvt_xl["rows"]:
        last_c_r = len(thvt_xl["rows"]) + 1
        ws2c_rows.append(["TỔNG", "", "TỔNG HỢP VẬT TƯ – NHÂN CÔNG – MÁY (THVT)", "", "", "", f"=SUM(G2:G{last_c_r})"])
    _style_sheet(
        ws2c,
        ["Mã TN", "Nhóm hao phí", "Tên vật tư / Nhân công / Máy", "ĐVT", "Tổng hao phí", "Giá gốc (VNĐ)", "Thành tiền (VNĐ)"],
        ws2c_rows,
    )
    for r_i in range(2, ws2c.max_row + 1):
        ws2c.cell(r_i, 5).number_format = "#,##0.00"
        ws2c.cell(r_i, 6).number_format = "#,##0"
        ws2c.cell(r_i, 7).number_format = "#,##0"

    # Sheet 2d: Bảng Giá gốc Vật tư – Nhân công – Máy chuẩn G8
    eff_bp_xl = get_effective_g8_base_prices(sm)
    ws2d = wb.create_sheet("2d_GiaGoc_G8")
    _style_sheet(
        ws2d,
        ["Mã TN", "Nhóm", "Tên Vật tư / Nhân công / Máy", "ĐVT", "Giá gốc (VNĐ)"],
        [
            [r["res_code"], r["res_type"], r["name"], r["unit"], int(round(eff_bp_xl.get(r["res_code"], r["default_price_vnd"])))]
            for r in G8_RESOURCE_CATALOG
        ],
    )
    for r_i in range(2, ws2d.max_row + 1):
        ws2d.cell(r_i, 5).number_format = "#,##0"

    # Sheet 2e: Phân tích Vật tư (Chiết tính từng công tác kiểu G8, công thức sống)
    ana_g8_xl = build_g8_material_analysis(sm, num_stories=n_st_xl)
    ws2e = wb.create_sheet("2e_PhanTich_VT_G8")
    _style_sheet(
        ws2e,
        ["Mã CV", "Tầng", "Mã ĐM", "Tên công tác", "KL công tác", "Mã TN", "Nhóm", "Tên Vật tư / NC / Máy", "ĐVT", "ĐM / 1 ĐVT", "Tổng hao phí", "Giá gốc (VNĐ)", "Thành tiền (VNĐ)"],
        [
            [
                r["Mã CV"], r["Tầng"], r["Mã ĐM"], r["Tên công tác"], r["KL công tác"],
                r["Mã tài nguyên"], r["Nhóm"], r["Tên Vật tư / Nhân công / Máy"], r["ĐVT"],
                r["Định mức / 1 ĐVT"],
                f"=ROUND(E{r_i}*J{r_i},3)",
                f"=INDEX('2d_GiaGoc_G8'!$E$2:$E$200,MATCH(F{r_i},'2d_GiaGoc_G8'!$A$2:$A$200,0))",
                f"=ROUND(K{r_i}*L{r_i},0)",
            ]
            for r_i, r in enumerate(ana_g8_xl, start=2)
        ],
    )
    for r_i in range(2, ws2e.max_row + 1):
        ws2e.cell(r_i, 12).number_format = "#,##0"
        ws2e.cell(r_i, 13).number_format = "#,##0"

    # Sheet 2f: Tổng hợp Kinh phí (THKP — Chế độ Nhà thầu dân dụng, 100% công thức sống liên kết từ Sheet 2)
    ws2f = wb.create_sheet("2f_THKP_NhaThau_G8")
    cf_xl = max(0.5, float(getattr(sm, "quote_condition_factor", 1.0) or 1.0))
    ov_xl = max(0.0, float(getattr(sm, "quote_overhead_pct", 0.0) or 0.0))
    ct_xl = max(0.0, float(getattr(sm, "quote_contingency_pct", 0.0) or 0.0))
    pr_xl = max(0.0, float(getattr(sm, "quote_profit_pct", 0.0) or 0.0))
    dc_xl = max(0.0, float(getattr(sm, "quote_discount_vnd", 0.0) or 0.0))
    vt_xl = max(0.0, float(getattr(sm, "quote_vat_pct", 0.0) or 0.0))
    vl_ref = f"='2_BaoGia_Tho_HoanThien'!N{tot_q_row}" if q_list else 0
    nc_ref = f"='2_BaoGia_Tho_HoanThien'!O{tot_q_row}" if q_list else 0
    mc_ref = f"='2_BaoGia_Tho_HoanThien'!P{tot_q_row}" if q_list else 0
    _style_sheet(
        ws2f,
        ["Ký hiệu", "Khoản mục chi phí (Chế độ Nhà thầu dân dụng)", "Tỷ lệ / Hệ số", "Giá trị (VNĐ)"],
        [
            ["VL", "Chi phí Vật liệu trực tiếp", "", vl_ref],
            ["NC", "Chi phí Nhân công trực tiếp", "", nc_ref],
            ["M", "Chi phí Máy thi công & Phụ trợ", "", mc_ref],
            ["T", "CỘNG CHI PHÍ TRỰC TIẾP (VL + NC + M)", "", "=SUM(D2:D4)"],
            ["ĐK", f"Điều chỉnh điều kiện thi công ({sm.quote_condition_label})", cf_xl, "=ROUND(D5*(C6-1),0)"],
            ["C", "Chi phí chung & Quản lý công trường (%)", ov_xl / 100.0, "=ROUND((D5+D6)*C7,0)"],
            ["DP", "Chi phí Dự phòng phát sinh (%)", ct_xl / 100.0, "=ROUND((D5+D6)*C8,0)"],
            ["LN", "Lợi nhuận nhà thầu dự kiến (%)", pr_xl / 100.0, "=ROUND((D5+D6+D7+D8)*C9,0)"],
            ["Gtt", "Cộng giá trị trước thuế & chiết khấu", "", "=D5+D6+D7+D8+D9"],
            ["CK", "Chiết khấu / Giảm giá cho Chủ đầu tư", "", -dc_xl],
            ["VAT", "Thuế Giá trị gia tăng (VAT %)", vt_xl / 100.0, "=ROUND(MAX(0,D10+D11)*C12,0)"],
            ["G", "TỔNG GIÁ TRỊ DỰ TOÁN / BÁO GIÁ (BOQ G8)", "", "=MAX(0,D10+D11)+D12"],
        ],
    )
    for r_i in range(2, ws2f.max_row + 1):
        ws2f.cell(r_i, 4).number_format = "#,##0"
    for r_pct in (7, 8, 9, 12):
        ws2f.cell(r_pct, 3).number_format = "0.0%"

    ws3 = wb.create_sheet("3_DanhMuc_LichSuGia")
    _style_sheet(
        ws3,
        ["Nhóm", "Tên đối tượng", "Ngày hiệu lực", "Đơn giá / Lương (VNĐ)", "Ghi chú"],
        [
            [r["Nhóm"], r["Tên đối tượng"], r["Ngày hiệu lực"], r["Đơn giá (VNĐ)"], r["Ghi chú"]]
            for r in ana["price_history_rows"]
        ],
    )

    ws4 = wb.create_sheet("4_NhatKy_ThiCong")
    _style_sheet(
        ws4,
        ["Ngày", "Vị trí / Tầng", "Thời tiết Sáng/Chiều", "Mưa dừng (h)", "Nội dung thi công", "Máy móc", "ATLĐ / VSMT", "Ý kiến TVGS/CĐT", "Tiến độ (%)"],
        [
            [e.date, e.story_zone, f"{e.weather_am} / {e.weather_pm}", e.rain_stop_hours, e.work_summary, e.equipment_used, e.safety_hse_note, f"{e.supervisor_comment} {e.client_comment}".strip(), e.progress_pct]
            for e in sorted(sm.diary_entries, key=lambda x: x.date)
        ],
    )

    ws5 = wb.create_sheet("5_ChamCong_NhanCong")
    labor_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for lb in e.labor_entries:
            labor_rows.append([e.date, lb.worker_name or "—", lb.team_name, lb.worker_role, lb.work_phase, lb.headcount, lb.day_factor, lb.man_days, lb.unit_wage_vnd, lb.total_cost_vnd, lb.work_zone or e.story_zone, lb.note])
    _style_sheet(
        ws5,
        ["Ngày", "Tên nhân công", "Tổ đội", "Bậc thợ", "Giai đoạn", "Số người", "Hệ số công", "Tổng công", "Đơn giá ngày (VNĐ)", "Thành tiền (VNĐ)", "Vị trí", "Ghi chú"],
        labor_rows,
    )

    ws6 = wb.create_sheet("6_VatTu_DoiChieuBOQ")
    mat_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for mt in e.material_entries:
            mat_rows.append([e.date, mt.work_phase, mt.material_group, mt.material_name, mt.spec_code, mt.unit, mt.quantity, mt.unit_price_vnd, mt.total_cost_vnd, mt.supplier, mt.delivery_note_no, mt.payment_status, "Có" if mt.has_co_cq else "Chưa", mt.qc_status])
    _style_sheet(
        ws6,
        ["Ngày", "Giai đoạn", "Nhóm vật tư", "Tên vật tư", "Quy cách", "ĐVT", "SL", "Đơn giá ngày (VNĐ)", "Thành tiền (VNĐ)", "Nhà cung cấp", "Số phiếu", "TT NCC", "CO/CQ", "QC"],
        mat_rows,
    )
    if summ["boq_compare_rows"]:
        ws6.append([])
        ws6.append(["ĐỐI CHIẾU VẬT TƯ THỰC NHẬP VS DỰ TOÁN / BOQ BƯỚC 5"])
        ws6.cell(row=ws6.max_row, column=1).font = bold_font
        ws6.append(["Hạng mục vật tư", "ĐVT", "Dự toán / BOQ", "Thực nhập lũy kế", "Còn lại", "Tỷ lệ (%)", "Cảnh báo"])
        for br in summ["boq_compare_rows"]:
            ws6.append([br["Hạng mục vật tư"], br["Đơn vị"], br["Dự toán / BOQ"], br["Thực nhập lũy kế"], br["Còn lại / Chênh lệch"], br["Tỷ lệ thực nhập (%)"], br["Cảnh báo"]])

    ws7 = wb.create_sheet("7_ThauPhu_ChiPhiChung")
    _style_sheet(
        ws7,
        ["Mã", "Ngày", "Giai đoạn", "Loại chi phí", "Nội dung", "Đơn vị", "Số tiền (VNĐ)", "Thanh toán"],
        [[s.entry_id, s.date, s.work_phase, s.expense_group, s.description, s.vendor_name, s.amount_vnd, s.payment_status] for s in (sm.subcontract_expenses or [])],
    )

    ws8 = wb.create_sheet("8_NghiemThu_MauTN")
    _style_sheet(
        ws8,
        ["Số BB", "Phân loại", "Giai đoạn", "Nội dung biên bản nghiệm thu", "Tiêu chuẩn", "Ngày KH", "Ngày NT", "Trạng thái", "Kết luận"],
        [[r.record_no, r.category, r.stage, r.title, r.standard_ref, r.planned_date, r.inspect_date, r.status, r.conclusion] for r in sm.acceptance_records],
    )

    ws9 = wb.create_sheet("9_HopDong_PhatSinh_TT")
    _style_sheet(
        ws9,
        ["Đợt", "Nội dung đợt thanh toán", "Mốc nghiệm thu", "% HĐ", "Giá trị đợt (VNĐ)", "Đã thanh toán (VNĐ)", "Ngày TT", "Trạng thái"],
        [[m.stage_no, m.milestone_name, m.linked_acceptance, m.pct_contract, m.amount_due_vnd, m.amount_paid_vnd, m.paid_date, m.status] for m in sm.payment_milestones],
    )

    ws10 = wb.create_sheet("10_PhanTich_SoSanh")
    _style_sheet(
        ws10,
        ["Hạng mục", "Giai đoạn", "ĐVT", "KL Báo giá", "KL Thực tế", "ĐG Báo giá", "ĐG BQ Thực tế", "Báo giá (VNĐ)", "Thực chi (VNĐ)", "Lệch Trượt giá", "Lệch Khối lượng", "Tổng Chênh lệch (Thực−BG)", "Chẩn đoán"],
        [
            [
                r["Hạng mục"],
                r["Giai đoạn"],
                r["ĐVT"],
                r["KL Báo giá"],
                r["KL Thực tế"],
                r["ĐG Báo giá (VNĐ)"],
                r["ĐG BQ Thực tế (VNĐ)"],
                r["Báo giá (VNĐ)"],
                r["Thực chi (VNĐ)"],
                r["Lệch do Trượt giá (VNĐ)"],
                r["Lệch do Khối lượng (VNĐ)"],
                r["Chênh lệch Tổng (Thực−BG)"],
                r["Chẩn đoán"],
            ]
            for r in ana["item_variance_rows"]
        ],
    )

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_site_management_zip_bytes(
    info: ProjectInfo,
    boq_report: Any = None,
    slug: str = "CongTrinh",
    prebuilt: dict[str, bytes] | None = None,
) -> bytes:
    """Đóng gói trọn bộ 6 hồ sơ Quản Lý & Nghiệm Thu thành 1 file ZIP (tái sử dụng bytes đã tạo để tránh xuất trùng 2 lần)."""
    stamp = datetime.now().strftime("%Y%m%d")
    pb = prebuilt or {}
    b_contract = pb.get("contract_doc") or export_construction_contract_word_bytes(info, boq_report=boq_report)
    b_quote = pb.get("quote") or export_quotation_word_bytes(info, boq_report=boq_report)
    b_diary = pb.get("diary") or export_site_diary_word_bytes(info, boq_report=boq_report)
    b_acc = pb.get("acc") or export_acceptance_dossier_word_bytes(info, boq_report=boq_report)
    b_ct = pb.get("ct") or export_contract_payment_word_bytes(info, boq_report=boq_report)
    b_ana = pb.get("ana") or export_comparison_analytics_word_bytes(info, boq_report=boq_report)
    b_xlsx = pb.get("xlsx") or export_site_management_excel_bytes(info, boq_report=boq_report)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"00_HopDongThiCong_NhaPho_ChuanTCVN_{slug}_{stamp}.docx", b_contract)
        zf.writestr(f"01_BangBaoGia_Tho_HoanThien_{slug}_{stamp}.docx", b_quote)
        zf.writestr(f"02_SoNhatKyThiCong_{slug}_{stamp}.docx", b_diary)
        zf.writestr(f"03_HoSoNghiemThu_{slug}_{stamp}.docx", b_acc)
        zf.writestr(f"04_QuanLyHopDong_ThanhToan_{slug}_{stamp}.docx", b_ct)
        zf.writestr(f"05_BaoCaoPhanTich_SoSanh_{slug}_{stamp}.docx", b_ana)
        zf.writestr(f"06_BangTongHop_QuanLyCongTrinh_10Sheet_{slug}_{stamp}.xlsx", b_xlsx)
    return buf.getvalue()
