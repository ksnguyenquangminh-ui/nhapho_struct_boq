"""Bộ xuất Hồ sơ Quản Lý & Nghiệm Thu Công trình (Word .docx & Excel .xlsx 10 sheet) chuẩn NĐ 06/2021, TT 10/2021, NĐ 37/2015, TT 02/2023."""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from typing import Any

from docx.enum.text import WD_ALIGN_PARAGRAPH

from core.site_analytics import build_site_comparison_analytics
from exporters.site_contract_word_exporter import export_construction_contract_word_bytes
from core.site_management import (
    CONCRETE_CUBE_R28_MPA,
    evaluate_concrete_sample_status,
    summarize_site_management,
)
from exporters.word_branding import (
    apply_word_branding_header_footer,
    resolve_effective_branding,
)
from exporters.word_report_primitives import (
    _add_paragraph,
    _add_styled_table,
)
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData
from exporters.site_docs_common import (
    _add_national_header,
    _fmt_vn_date,
    _fmt_vnd,
    _new_vn_doc,
)
from exporters.site_excel_exporter import export_site_management_excel_bytes
from exporters.site_quote_word_exporter import export_quotation_word_bytes


def export_site_diary_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Sổ Nhật ký Thi công Xây dựng (.docx) chuẩn Phụ lục IIa NĐ 06/2021/NĐ-CP kèm Chấm công, Vật tư & Thầu phụ."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

    doc = _new_vn_doc()
    apply_word_branding_header_footer(doc, resolve_effective_branding(info.site_management), fallback_company_name=str(pf.get("contractor_name", "") or ""))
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
    apply_word_branding_header_footer(doc, resolve_effective_branding(info.site_management), fallback_company_name=str(pf.get("contractor_name", "") or ""))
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
    apply_word_branding_header_footer(doc, resolve_effective_branding(info.site_management), fallback_company_name=str(pf.get("contractor_name", "") or ""))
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
