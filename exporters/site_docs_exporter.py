"""Bộ xuất Hồ sơ Quản Lý & Nghiệm Thu Công trình (Word .docx & Excel .xlsx) chuẩn NĐ 06/2021, TT 10/2021, NĐ 37/2015, TT 02/2023."""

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

from core.site_management import (
    CONCRETE_CUBE_R28_MPA,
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


def export_site_diary_word_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất Sổ Nhật ký Thi công Xây dựng (.docx) chuẩn Phụ lục IIa NĐ 06/2021/NĐ-CP kèm Chấm công & Vật tư nhập ngày."""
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
            ["Tổng hợp lũy kế hiện trường", f"{summ['total_diary_days']} ngày nhật ký | {summ['total_man_days']:.1f} công ({_fmt_vnd(summ['total_labor_cost_vnd'])} đ) | Vật tư: {_fmt_vnd(summ['total_material_cost_vnd'])} đ"],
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
                _add_paragraph(doc, "a) Bảng chấm nhân công trong ngày:", size_pt=9.5, bold=True, space_before=4, space_after=2)
                _add_styled_table(
                    doc,
                    ["Tổ đội", "Bậc thợ", "Số người", "Hệ số công", "Tổng công", "Đơn giá (đ)", "Thành tiền (đ)", "Vị trí/Ghi chú"],
                    [
                        [lb.team_name, lb.worker_role, str(lb.headcount), f"{lb.day_factor:.1f}", f"{lb.man_days:.1f}", _fmt_vnd(lb.unit_wage_vnd), _fmt_vnd(lb.total_cost_vnd), lb.work_zone or lb.note]
                        for lb in entry.labor_entries
                    ],
                    font_size=8.4,
                )
            if entry.material_entries:
                _add_paragraph(doc, "b) Bảng vật tư nhập công trường trong ngày:", size_pt=9.5, bold=True, space_before=4, space_after=2)
                _add_styled_table(
                    doc,
                    ["Nhóm vật tư", "Tên & Quy cách", "ĐVT", "SL", "Đơn giá (đ)", "Thành tiền (đ)", "NCC / Số phiếu", "CO/CQ & QC"],
                    [
                        [
                            mt.material_group,
                            f"{mt.material_name} ({mt.spec_code})" if mt.spec_code else mt.material_name,
                            mt.unit,
                            f"{mt.quantity:g}",
                            _fmt_vnd(mt.unit_price_vnd),
                            _fmt_vnd(mt.total_cost_vnd),
                            f"{mt.supplier} / {mt.delivery_note_no}".strip(" /"),
                            f"{'Có CO/CQ' if mt.has_co_cq else 'Chưa CO/CQ'} — {mt.qc_status}",
                        ]
                        for mt in entry.material_entries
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
        ["Số BB", "Phân loại", "Giai đoạn", "Nội dung nghiệm thu", "Tiêu chuẩn căn cứ", "Ngày NT", "Trạng thái"],
        [
            [r.record_no, r.category, r.stage, r.title, r.standard_ref, _fmt_vn_date(r.inspect_date, False), r.status]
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
            ["Tình hình thanh toán & Chi phí hiện trường", f"Đã thu: {_fmt_vnd(summ['total_paid_in_vnd'])} đ | Còn phải thu: {_fmt_vnd(summ['receivable_vnd'])} đ | Tổng chi công trường (NC+VT): {_fmt_vnd(summ['total_site_spend_vnd'])} đ"],
        ],
        font_size=9.0,
    )

    _add_paragraph(doc, "1. BẢNG TỔNG HỢP PHỤ LỤC PHÁT SINH TĂNG / GIẢM", size_pt=10.8, bold=True, space_before=8, space_after=3)
    _add_styled_table(
        doc,
        ["Số PL", "Ngày", "Nội dung phát sinh", "Loại", "Giá trị (VNĐ)", "Nguyên nhân", "Trạng thái"],
        [
            [a.addendum_no, a.date, a.description, a.change_type, f"{a.signed_amount_vnd:+,.0f}", a.reason, a.status]
            for a in sm.addenda
        ]
        or [["—", "—", "Không có phụ lục phát sinh", "—", "0", "—", "—"]],
        font_size=8.6,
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


def export_site_management_excel_bytes(info: ProjectInfo, boq_report: Any = None) -> bytes:
    """Xuất file Excel (.xlsx) 6 sheet tổng hợp Nhật ký, Chấm công, Vật tư vs BOQ, Nghiệm thu & Hợp đồng."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]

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
            ["Tổng số ngày nhật ký đã ghi", summ["total_diary_days"], f"Tiến độ hiện tại: {summ['latest_progress_pct']:.0f}%"],
            ["Tổng ngày công nhân công", summ["total_man_days"], "công"],
            ["Tổng chi phí nhân công lũy kế", summ["total_labor_cost_vnd"], "VNĐ"],
            ["Tổng chi phí vật tư nhập lũy kế", summ["total_material_cost_vnd"], "VNĐ"],
            ["Tổng chi công trường (NC + VT)", summ["total_site_spend_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng gốc", summ["original_contract_vnd"], sm.contract.contract_no],
            ["Phụ lục phát sinh đã duyệt", summ["approved_addenda_vnd"], "VNĐ"],
            ["Giá trị Hợp đồng sau điều chỉnh", summ["revised_contract_vnd"], "VNĐ"],
            ["Tổng tiền đã thu của Chủ đầu tư", summ["total_paid_in_vnd"], "VNĐ"],
            ["Công nợ còn phải thu", summ["receivable_vnd"], "VNĐ"],
            ["Dòng tiền ròng hiện tại (Thu − Chi)", summ["net_cashflow_vnd"], f"Biên lợi nhuận tạm tính: {summ['est_margin_pct']:.1f}%"],
            ["Tiến độ Hồ sơ nghiệm thu", f"{summ['acceptance_passed']}/{summ['acceptance_total']} ĐẠT ({summ['acceptance_pct']:.1f}%)", "NĐ 06/2021/NĐ-CP"],
        ],
    )

    ws2 = wb.create_sheet("2_NhatKy_ThiCong")
    _style_sheet(
        ws2,
        ["Ngày", "Vị trí / Tầng", "Thời tiết Sáng/Chiều", "Mưa dừng (h)", "Nội dung thi công", "Máy móc", "ATLĐ / VSMT", "Ý kiến TVGS/CĐT", "Tiến độ (%)"],
        [
            [e.date, e.story_zone, f"{e.weather_am} / {e.weather_pm}", e.rain_stop_hours, e.work_summary, e.equipment_used, e.safety_hse_note, f"{e.supervisor_comment} {e.client_comment}".strip(), e.progress_pct]
            for e in sorted(sm.diary_entries, key=lambda x: x.date)
        ],
    )

    ws3 = wb.create_sheet("3_ChamCong_NhanCong")
    labor_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for lb in e.labor_entries:
            labor_rows.append([e.date, lb.team_name, lb.worker_role, lb.headcount, lb.day_factor, lb.man_days, lb.unit_wage_vnd, lb.total_cost_vnd, lb.work_zone or e.story_zone, lb.note])
    _style_sheet(
        ws3,
        ["Ngày", "Tổ đội", "Bậc thợ", "Số người", "Hệ số công", "Tổng công", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Vị trí", "Ghi chú"],
        labor_rows,
    )

    ws4 = wb.create_sheet("4_VatTu_DoiChieuBOQ")
    mat_rows = []
    for e in sorted(sm.diary_entries, key=lambda x: x.date):
        for mt in e.material_entries:
            mat_rows.append([e.date, mt.material_group, mt.material_name, mt.spec_code, mt.unit, mt.quantity, mt.unit_price_vnd, mt.total_cost_vnd, mt.supplier, mt.delivery_note_no, "Có" if mt.has_co_cq else "Chưa", mt.qc_status])
    _style_sheet(
        ws4,
        ["Ngày", "Nhóm vật tư", "Tên vật tư", "Quy cách", "ĐVT", "SL", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Nhà cung cấp", "Số phiếu", "CO/CQ", "Trạng thái QC"],
        mat_rows,
    )
    if summ["boq_compare_rows"]:
        ws4.append([])
        ws4.append(["ĐỐI CHIẾU VẬT TƯ THỰC NHẬP VS DỰ TOÁN / BOQ BƯỚC 5"])
        ws4.cell(row=ws4.max_row, column=1).font = bold_font
        ws4.append(["Hạng mục vật tư", "ĐVT", "Dự toán / BOQ", "Thực nhập lũy kế", "Còn lại", "Tỷ lệ (%)", "Cảnh báo"])
        for br in summ["boq_compare_rows"]:
            ws4.append([br["Hạng mục vật tư"], br["Đơn vị"], br["Dự toán / BOQ"], br["Thực nhập lũy kế"], br["Còn lại / Chênh lệch"], br["Tỷ lệ thực nhập (%)"], br["Cảnh báo"]])

    ws5 = wb.create_sheet("5_NghiemThu_MauTN")
    _style_sheet(
        ws5,
        ["Số BB", "Phân loại", "Giai đoạn", "Nội dung biên bản nghiệm thu", "Tiêu chuẩn", "Ngày NT", "Trạng thái", "Kết luận"],
        [[r.record_no, r.category, r.stage, r.title, r.standard_ref, r.inspect_date, r.status, r.conclusion] for r in sm.acceptance_records],
    )

    ws6 = wb.create_sheet("6_HopDong_ThanhToan")
    _style_sheet(
        ws6,
        ["Đợt", "Nội dung đợt thanh toán", "Mốc nghiệm thu", "% HĐ", "Giá trị đợt (VNĐ)", "Đã thanh toán (VNĐ)", "Ngày TT", "Trạng thái"],
        [[m.stage_no, m.milestone_name, m.linked_acceptance, m.pct_contract, m.amount_due_vnd, m.amount_paid_vnd, m.paid_date, m.status] for m in sm.payment_milestones],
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
    """Đóng gói trọn bộ 4 hồ sơ Quản Lý & Nghiệm Thu thành 1 file ZIP (tái sử dụng bytes đã tạo để tránh xuất trùng 2 lần)."""
    stamp = datetime.now().strftime("%Y%m%d")
    pb = prebuilt or {}
    b_diary = pb.get("diary") or export_site_diary_word_bytes(info, boq_report=boq_report)
    b_acc = pb.get("acc") or export_acceptance_dossier_word_bytes(info, boq_report=boq_report)
    b_ct = pb.get("ct") or export_contract_payment_word_bytes(info, boq_report=boq_report)
    b_xlsx = pb.get("xlsx") or export_site_management_excel_bytes(info, boq_report=boq_report)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"01_SoNhatKyThiCong_{slug}_{stamp}.docx", b_diary)
        zf.writestr(f"02_HoSoNghiemThu_{slug}_{stamp}.docx", b_acc)
        zf.writestr(f"03_QuanLyHopDong_ThanhToan_{slug}_{stamp}.docx", b_ct)
        zf.writestr(f"04_BangTongHop_ChamCong_VatTu_HopDong_{slug}_{stamp}.xlsx", b_xlsx)
    return buf.getvalue()
