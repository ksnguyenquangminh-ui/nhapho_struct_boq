"""Xuất Hợp đồng Thi công Xây dựng Nhà phố chuẩn Pháp lý (NĐ 37/2015, NĐ 50/2021, TT 02/2023) & Hệ thống TCVN (.docx)."""

from __future__ import annotations

import io
from datetime import datetime, timedelta
from typing import Any, List

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor

from core.site_management import summarize_site_management
from exporters.word_branding import apply_word_branding_header_footer, resolve_effective_branding
from exporters.word_report_primitives import _add_paragraph, _add_styled_table, _set_run_font
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData

_VN_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def _read_triple_vn(n: int, full_hundreds: bool) -> str:
    tr = n // 100
    ch = (n % 100) // 10
    dv = n % 10
    parts: List[str] = []
    if tr > 0 or full_hundreds:
        parts.append(f"{_VN_DIGITS[tr]} trăm")
        if ch == 0 and dv > 0:
            parts.append("lẻ")
    if ch == 1:
        parts.append("mười")
    elif ch > 1:
        parts.append(f"{_VN_DIGITS[ch]} mươi")
    if dv > 0:
        if dv == 1 and ch > 1:
            parts.append("mốt")
        elif dv == 5 and ch >= 1:
            parts.append("lăm")
        elif dv == 4 and ch > 1:
            parts.append("tư")
        else:
            parts.append(_VN_DIGITS[dv])
    return " ".join(parts).strip()


def vnd_to_vietnamese_words(amount: float) -> str:
    """Chuyển số tiền VNĐ sang chuỗi tiếng Việt chuẩn văn bản hợp đồng (VD: Một tỷ hai trăm triệu đồng chẵn)."""
    n = int(round(max(0.0, float(amount or 0.0))))
    if n == 0:
        return "Không đồng"
    units = ["", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ"]
    groups: List[int] = []
    while n > 0:
        groups.append(n % 1000)
        n //= 1000
    parts: List[str] = []
    highest = len(groups) - 1
    for i in range(highest, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        full_h = (i < highest) and (g < 100)
        seg = _read_triple_vn(g, full_hundreds=full_h)
        u = units[i] if i < len(units) else ""
        parts.append(f"{seg} {u}".strip())
    text = " ".join(parts).strip()
    if not text:
        return "Không đồng"
    return text[0].upper() + text[1:] + " đồng chẵn"


def _fmt_vnd(v: float) -> str:
    return f"{float(v or 0.0):,.0f}"


def _fmt_vn_date(date_str: str, long_form: bool = True) -> str:
    s = str(date_str or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return f"ngày {dt.day:02d} tháng {dt.month:02d} năm {dt.year}" if long_form else dt.strftime("%d/%m/%Y")
        except Exception:
            continue
    now = datetime.now()
    return f"ngày {now.day:02d} tháng {now.month:02d} năm {now.year}" if long_form else now.strftime("%d/%m/%Y")


def _calc_end_date_str(start_str: str, duration_days: int) -> str:
    s = str(start_str or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            dt = datetime.strptime(s, fmt) + timedelta(days=max(1, int(duration_days or 1)))
            return dt.strftime("%d/%m/%Y")
        except Exception:
            continue
    return (datetime.now() + timedelta(days=max(1, int(duration_days or 1)))).strftime("%d/%m/%Y")


def _new_contract_doc() -> Document:
    doc = Document()
    for sec in doc.sections:
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(1.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12.0)
    return doc


def _add_article_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    _set_run_font(r, size_pt=11.0, bold=True, color=RGBColor(0x0F, 0x2C, 0x59))


def _add_clause(doc: Document, text: str, bold_prefix: str = "", indent_cm: float = 0.0) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_before = Pt(1.5)
    p.paragraph_format.space_after = Pt(2.5)
    p.paragraph_format.line_spacing = 1.18
    if indent_cm > 0:
        p.paragraph_format.left_indent = Cm(indent_cm)
    if bold_prefix:
        r0 = p.add_run(bold_prefix)
        _set_run_font(r0, size_pt=10.5, bold=True)
    r1 = p.add_run(text)
    _set_run_font(r1, size_pt=10.5, bold=False)


def export_construction_contract_word_bytes(
    info: ProjectInfo,
    boq_report: Any = None,
) -> bytes:
    """
    Xuất bản Hợp đồng Thi công Xây dựng Nhà phố hoàn chỉnh (.docx) chuẩn Pháp lý Việt Nam & Hệ thống TCVN,
    sẵn sàng in ký đóng dấu giữa Chủ đầu tư (Bên A) và Nhà thầu (Bên B), kèm Phụ lục Báo giá & Tiến độ thanh toán.
    """
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    ct = sm.contract

    doc = _new_contract_doc()
    apply_word_branding_header_footer(doc, resolve_effective_branding(info.site_management), fallback_company_name=str(info.site_management.standalone_info.contractor_name or ""))

    # Quốc hiệu & Tiêu ngữ chuẩn Nghị định 30/2020/NĐ-CP
    _add_paragraph(doc, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", size_pt=11.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=1)
    _add_paragraph(doc, "Độc lập - Tự do - Hạnh phúc", size_pt=11.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=2)
    _add_paragraph(doc, "———————***———————", size_pt=10.0, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=0, space_after=6)

    p_no = doc.add_paragraph()
    p_no.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_no.paragraph_format.space_after = Pt(2)
    _set_run_font(p_no.add_run(f"Số: {ct.contract_no}"), size_pt=10.5, italic=True)

    _add_paragraph(
        doc,
        "HỢP ĐỒNG THI CÔNG XÂY DỰNG CÔNG TRÌNH NHÀ Ở RIÊNG LẺ",
        size_pt=13.5,
        bold=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=4,
        space_after=2,
        color=RGBColor(0x0F, 0x2C, 0x59),
    )
    _add_paragraph(
        doc,
        f"(Hình thức: {ct.contract_type})",
        size_pt=10.5,
        italic=True,
        align=WD_ALIGN_PARAGRAPH.CENTER,
        space_before=0,
        space_after=6,
    )

    # Căn cứ pháp lý & tiêu chuẩn
    legal_bases = [
        "Căn cứ Bộ luật Dân sự số 91/2015/QH13 ngày 24/11/2015 của Quốc hội nước CHXHCN Việt Nam;",
        "Căn cứ Luật Xây dựng số 50/2014/QH13 và Luật số 62/2020/QH14 sửa đổi, bổ sung một số điều của Luật Xây dựng;",
        "Căn cứ Nghị định số 37/2015/NĐ-CP và Nghị định số 50/2021/NĐ-CP của Chính phủ quy định chi tiết về hợp đồng xây dựng;",
        "Căn cứ Thông tư số 02/2023/TT-BXD của Bộ Xây dựng hướng dẫn một số nội dung về hợp đồng xây dựng;",
        "Căn cứ Nghị định số 06/2021/NĐ-CP của Chính phủ về quản lý chất lượng, thi công xây dựng và bảo trì công trình xây dựng;",
        "Căn cứ Hồ sơ thiết kế kỹ thuật thi công, Giấy phép xây dựng, Bảng báo giá được hai bên thống nhất và nhu cầu, năng lực thực tế của hai bên.",
    ]
    for lb in legal_bases:
        p_lb = doc.add_paragraph()
        p_lb.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_lb.paragraph_format.space_before = Pt(0.5)
        p_lb.paragraph_format.space_after = Pt(1.5)
        p_lb.paragraph_format.left_indent = Cm(0.4)
        _set_run_font(p_lb.add_run(f"- {lb}"), size_pt=10.0, italic=True)

    _add_clause(
        doc,
        f"Hôm nay, {_fmt_vn_date(ct.sign_date, True)}, tại {pf['location']}, chúng tôi gồm các bên dưới đây tự nguyện thỏa thuận ký kết Hợp đồng thi công xây dựng với các điều khoản cụ thể sau:",
    )

    # ĐIỀU 1: CÁC BÊN KÝ KẾT
    _add_article_heading(doc, "ĐIỀU 1. THÔNG TIN CÁC BÊN KÝ KẾT HỢP ĐỒNG")
    _add_styled_table(
        doc,
        ["Nội dung", "BÊN A (CHỦ ĐẦU TƯ / BÊN GIAO THẦU)", "BÊN B (NHÀ THẦU THI CÔNG / BÊN NHẬN THẦU)"],
        [
            ["Tên đơn vị / Cá nhân", ct.party_a_name or pf["client_name"] or "................................................", ct.party_b_name],
            ["Người đại diện", ct.party_a_rep or pf["client_name"] or "................................................", ct.party_b_rep],
            ["CCCD / Mã số thuế", ct.party_a_id or "................................................", ct.party_b_tax_id or "................................................"],
            ["Địa chỉ liên hệ / Trụ sở", getattr(ct, "party_a_address", "") or pf["address"] or pf["location"], getattr(ct, "party_b_address", "") or pf["location"]],
            ["Số điện thoại liên hệ", getattr(ct, "party_a_phone", "") or "................................................", getattr(ct, "party_b_phone", "") or "................................................"],
            ["Tài khoản thanh toán", "Theo thỏa thuận chuyển khoản / tiền mặt", ct.bank_account_note or "Theo thông báo tài khoản chính thức của Bên B"],
        ],
        font_size=9.5,
    )

    # ĐIỀU 2: ĐỐI TƯỢNG & PHẠM VI CÔNG VIỆC
    _add_article_heading(doc, "ĐIỀU 2. ĐỐI TƯỢNG HỢP ĐỒNG, QUY MÔ CÔNG TRÌNH & PHẠM VI CÔNG VIỆC")
    is_turnkey = "trọn gói" in str(ct.contract_type or "").lower()
    _add_clause(
        doc,
        f"Bên A giao cho Bên B tổ chức thi công xây dựng công trình «{pf['project_name']}» tại địa chỉ: {pf['address']}. "
        f"Giấy phép xây dựng số: {pf['permit_number'] or 'Theo GPXD được cấp'}. "
        f"Quy mô xây dựng: {pf['num_stories']} tầng ({pf['building_grade']}), tổng diện tích sàn xây dựng khoảng {pf['total_floor_area_m2']:.1f} m², "
        f"hệ kết cấu móng: {pf['foundation_type']}, bê tông kết cấu chính {pf['concrete_grade']}, cốt thép chính {pf['rebar_grade']}.",
        bold_prefix="2.1. Quy mô & Đặc điểm công trình: ",
    )
    if is_turnkey:
        scope_txt = (
            "Bên B cung cấp toàn bộ vật tư Phần Thô, vật tư Phần Hoàn Thiện (theo Bảng chủng loại vật tư & Phụ lục 01 đính kèm) "
            "và toàn bộ nhân công, máy móc thiết bị thi công hoàn chỉnh công trình từ phần móng, khung BTCT, xây tô, chống thấm, "
            "lắp đặt hệ thống điện – cấp thoát nước (M&E), ốp lát, sơn nước, lắp đặt thiết bị vệ sinh và bàn giao đưa vào sử dụng."
        )
    else:
        scope_txt = (
            "Bên B cung cấp 100% vật tư Phần Thô (cát, đá, xi măng, sắt thép, bê tông, gạch xây, dây điện âm tường, ống cấp thoát nước âm, "
            "chống thấm cơ bản, vật tư phụ giáo chống/cốp pha) và toàn bộ nhân công thực hiện Phần Thô cùng Nhân công Phần Hoàn Thiện "
            "(ốp lát gạch, sơn nước, lắp đặt thiết bị vệ sinh, bóng đèn công tắc cơ bản). Vật tư hoàn thiện bề mặt do Bên A cung cấp đúng tiến độ."
        )
    _add_clause(doc, scope_txt, bold_prefix="2.2. Phạm vi công việc giao nhận thầu: ")
    _add_clause(
        doc,
        "Trừ trường hợp có thỏa thuận khác bằng Phụ lục, đơn giá hợp đồng chưa bao gồm: chi phí ép cọc/gia cố nền ngoài dự toán, "
        "thang máy, nội thất rời (tủ bếp, giường, tủ âm tường), máy lạnh, rèm cửa, lệ phí xin phép/hoàn công nhà nước.",
        bold_prefix="2.3. Các hạng mục không bao gồm (nếu không kê trong Phụ lục 01): ",
    )

    # ĐIỀU 3: QUY CHUẨN, TIÊU CHUẨN KỸ THUẬT TCVN & CAM KẾT VẬT TƯ
    _add_article_heading(doc, "ĐIỀU 3. QUY CHUẨN, TIÊU CHUẨN KỸ THUẬT (TCVN) & CAM KẾT CHỦNG LOẠI VẬT TƯ")
    _add_clause(
        doc,
        "Bên B cam kết tổ chức thi công, kiểm tra và nghiệm thu tuân thủ đầy đủ bản vẽ thiết kế được duyệt và hệ thống Quy chuẩn – Tiêu chuẩn kỹ thuật Việt Nam hiện hành:",
        bold_prefix="3.1. Hệ thống Quy chuẩn & TCVN áp dụng bắt buộc: ",
    )
    is_pile = "cọc" in str(pf["foundation_type"]).lower()
    tcvn_rows = [
        ["TCVN 5574:2018", "Thiết kế kết cấu bê tông và bê tông cốt thép (lớp bảo vệ, chiều dài neo/nối chồng ≥ 40d, đai 135°)"],
        ["TCVN 4453:1995", "Kết cấu bê tông và BTCT toàn khối — Quy phạm thi công và nghiệm thu (cốp pha, cốt thép, đổ & bảo dưỡng BT)"],
        ["TCVN 9361:2012", "Công tác nền móng — Thi công và nghiệm thu (đào hố móng, kiểm tra cao độ, bê tông lót đáy móng)"],
    ]
    if is_pile:
        tcvn_rows.append(["TCVN 9394:2012", "Đóng và ép cọc — Thi công và nghiệm thu (kiểm tra tải ép P_min/P_max, độ thẳng đứng & hàn nối cọc)"])
    tcvn_rows.extend(
        [
            ["TCVN 4085:2011", "Kết cấu gạch đá — Quy phạm thi công và nghiệm thu (mạch vữa no, câu sắt râu tường cột, giằng tường)"],
            ["TCVN 9377-1,2,3:2012", "Công tác hoàn thiện trong xây dựng — Thi công và nghiệm thu (trát tường, lát nền, ốp gạch, sơn bả)"],
            ["TCVN 9206/9207 & 4513", "Thiết kế, lắp đặt hệ thống điện, tiếp địa an toàn & cấp thoát nước bên trong công trình nhà ở"],
            ["QCVN 18:2021/BXD", "Quy chuẩn kỹ thuật quốc gia về An toàn trong thi công xây dựng (giàn giáo, lưới bao che, điện thi công)"],
        ]
    )
    _add_styled_table(doc, ["Mã Tiêu chuẩn / Quy chuẩn", "Nội dung kỹ thuật kiểm soát ngoài công trường"], tcvn_rows, font_size=9.0)

    _add_clause(
        doc,
        f"Bê tông kết cấu đạt mác thiết kế {pf['concrete_grade']} (lấy mẫu nén kiểm định R7/R28 tại phòng thí nghiệm hợp chuẩn LAS-XD); "
        f"cốt thép xây dựng đạt chuẩn TCVN 1651:2018 mác {pf['rebar_grade']} đúng đường kính bản vẽ; gạch, xi măng, cát đá sạch không lẫn tạp chất; "
        "mọi vật tư trước khi đưa vào sử dụng phải được Bên A/Tư vấn giám sát kiểm tra xác nhận trong Nhật ký thi công.",
        bold_prefix="3.2. Cam kết chất lượng & chủng loại vật tư: ",
    )

    # ĐIỀU 4: GIÁ TRỊ HỢP ĐỒNG
    _add_article_heading(doc, "ĐIỀU 4. GIÁ TRỊ HỢP ĐỒNG & NGUYÊN TẮC TÍNH GIÁ")
    val_orig = float(summ["original_contract_vnd"])
    vat_txt = "đã bao gồm thuế GTGT (VAT)" if ct.vat_included else "chưa bao gồm thuế GTGT (VAT)"
    _add_clause(
        doc,
        f"Tổng giá trị Hợp đồng tạm tính / trọn gói ({vat_txt}) là: {_fmt_vnd(val_orig)} VNĐ "
        f"(Bằng chữ: {vnd_to_vietnamese_words(val_orig)}).",
        bold_prefix="4.1. Tổng giá trị Hợp đồng: ",
    )
    from core.quote_norms_engine import compute_detailed_quote_breakdown

    active_quote_items = [q for q in (sm.quote_items or []) if getattr(q, "included", True)]
    q_bd = compute_detailed_quote_breakdown(
        sm,
        total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0),
    )
    q_rough_vnd = round(float(q_bd.get("rough_total_vnd", 0.0) or 0.0), 0)
    q_finish_vnd = round(float(q_bd.get("finish_total_vnd", 0.0) or 0.0), 0)
    q_dir_vnd = round(float(q_bd.get("direct_subtotal_vnd", 0.0) or 0.0), 0)
    q_cond_fac = float(q_bd.get("condition_factor", 1.0) or 1.0)
    q_cond_adj_vnd = round(q_dir_vnd * (q_cond_fac - 1.0), 0)
    q_ov_vnd = round(float(q_bd.get("overhead_vnd", 0.0) or 0.0), 0)
    q_cont_vnd = round(float(q_bd.get("contingency_vnd", 0.0) or 0.0), 0)
    q_prof_vnd = round(float(q_bd.get("profit_vnd", q_bd.get("contractor_profit_vnd", 0.0)) or 0.0), 0)
    q_disc_vnd = round(float(q_bd.get("discount_vnd", sm.quote_discount_vnd or 0.0) or 0.0), 0)
    q_vat_vnd = round(float(q_bd.get("vat_vnd", 0.0) or 0.0), 0)
    q_grand_vnd = round(float(q_bd.get("grand_total_vnd", 0.0) or 0.0), 0)

    if active_quote_items:
        diff_ct_q = round(val_orig - q_grand_vnd, 0)
        recon_note = (
            f" Tổng cộng Phụ lục 01 = {_fmt_vnd(q_grand_vnd)} VNĐ (khớp 100% giá trị Hợp đồng tại Điều 4.1)."
            if abs(diff_ct_q) < 1000.0
            else f" Tổng cộng Phụ lục 01 = {_fmt_vnd(q_grand_vnd)} VNĐ (chênh {diff_ct_q:+,.0f} VNĐ so với Điều 4.1 theo thỏa thuận làm tròn / chốt trọn gói giữa hai bên; hai bên thống nhất lấy giá trị tại Điều 4.1 làm căn cứ thanh toán chính thức)."
        )
        extra_thkp_parts = []
        if abs(q_cond_adj_vnd) >= 1.0:
            extra_thkp_parts.append(f"Đ/c điều kiện thi công (×{q_cond_fac:.2f}) = {_fmt_vnd(q_cond_adj_vnd)} VNĐ")
        if q_ov_vnd > 0:
            extra_thkp_parts.append(f"Chi phí chung ({sm.quote_overhead_pct:.1f}%) = {_fmt_vnd(q_ov_vnd)} VNĐ")
        if q_cont_vnd > 0:
            extra_thkp_parts.append(f"Dự phòng ({sm.quote_contingency_pct:.1f}%) = {_fmt_vnd(q_cont_vnd)} VNĐ")
        if q_prof_vnd > 0:
            extra_thkp_parts.append(f"Lợi nhuận nhà thầu ({sm.quote_profit_pct:.1f}%) = {_fmt_vnd(q_prof_vnd)} VNĐ")
        thkp_mid = ("; " + "; ".join(extra_thkp_parts)) if extra_thkp_parts else ""
        _add_clause(
            doc,
            f"Cơ cấu theo Bảng Báo giá chi tiết đính kèm Phụ lục 01 ({len(active_quote_items)} hạng mục hiệu lực): "
            f"Phần Thô = {_fmt_vnd(q_rough_vnd)} VNĐ; Phần Hoàn Thiện & khác = {_fmt_vnd(q_finish_vnd)} VNĐ{thkp_mid}; "
            f"Chiết khấu = {_fmt_vnd(q_disc_vnd)} VNĐ; Thuế VAT ({sm.quote_vat_pct:.1f}%) = {_fmt_vnd(q_vat_vnd)} VNĐ.{recon_note}",
            bold_prefix="4.2. Cơ cấu giá trị Phần Thô & Phần Hoàn Thiện: ",
        )
    _add_clause(
        doc,
        "Đơn giá hợp đồng là đơn giá cố định trong suốt thời gian thực hiện hợp đồng đối với các hạng mục không thay đổi thiết kế; "
        "chỉ điều chỉnh khi có khối lượng phát sinh tăng/giảm được hai bên ký xác nhận bằng Phụ lục Hợp đồng theo Điều 8.",
        bold_prefix="4.3. Nguyên tắc cố định giá: ",
    )

    # ĐIỀU 5: THỜI GIAN & TIẾN ĐỘ THI CÔNG
    _add_article_heading(doc, "ĐIỀU 5. THỜI GIAN, TIẾN ĐỘ THI CÔNG & ĐIỀU KIỆN GIA HẠN")
    end_dt_str = _calc_end_date_str(ct.start_date, ct.duration_days)
    _add_clause(
        doc,
        f"Tổng thời gian thi công là {ct.duration_days} ngày lịch, dự kiến khởi công từ ngày {_fmt_vn_date(ct.start_date, False)} "
        f"và hoàn thành bàn giao vào ngày {end_dt_str} (không bao gồm thời gian nghỉ Lễ, Tết cổ truyền theo quy định Nhà nước).",
        bold_prefix="5.1. Thời hạn thực hiện: ",
    )
    _add_clause(
        doc,
        "Tiến độ thi công được gia hạn tương ứng số ngày gián đoạn thực tế (ghi nhận trong Nhật ký thi công) khi xảy ra: "
        "(a) Thiên tai, mưa bão lớn kéo dài không thể đổ bê tông/xây tô; (b) Bên A chậm bàn giao mặt bằng, chậm cung cấp vật tư hoàn thiện hoặc chậm thanh toán quá 05 ngày làm việc; "
        "(c) Thay đổi thiết kế/phát sinh khối lượng theo yêu cầu Bên A; (d) Tạm dừng do yêu cầu của cơ quan quản lý nhà nước không phải lỗi của Bên B.",
        bold_prefix="5.2. Điều kiện gia hạn tiến độ: ",
    )

    # ĐIỀU 6: PHƯƠNG THỨC & TIẾN ĐỘ THANH TOÁN
    _add_article_heading(doc, "ĐIỀU 6. PHƯƠNG THỨC & TIẾN ĐỘ THANH TOÁN")
    _add_clause(
        doc,
        f"Thanh toán bằng đồng Việt Nam (VNĐ) qua chuyển khoản ngân hàng hoặc tiền mặt có phiếu thu hợp lệ. "
        f"Mức tạm ứng ngay khi ký hợp đồng: {ct.advance_pct:.1f}% giá trị hợp đồng; tỷ lệ giữ lại bảo hành: {ct.retention_pct:.1f}% giá trị quyết toán. "
        "Bên A có trách nhiệm thanh toán trong vòng 03–05 ngày làm việc kể từ ngày hai bên ký Biên bản nghiệm thu giai đoạn và Hồ sơ đề nghị thanh toán của Bên B.",
        bold_prefix="6.1. Nguyên tắc thanh toán: ",
    )
    pay_rows = [
        [
            m.stage_no,
            m.milestone_name,
            m.linked_acceptance,
            f"{m.pct_contract:.1f}%",
            f"{_fmt_vnd(m.amount_due_vnd)} đ",
        ]
        for m in (sm.payment_milestones or [])
    ] or [["Đợt 1", "Tạm ứng ngay khi ký Hợp đồng", "Hợp đồng đã ký", f"{ct.advance_pct:.1f}%", f"{_fmt_vnd(val_orig * ct.advance_pct / 100.0)} đ"]]
    _add_styled_table(
        doc,
        ["Đợt", "Nội dung đợt thanh toán", "Điều kiện / Mốc nghiệm thu", "Tỷ lệ (%)", "Giá trị dự kiến"],
        pay_rows,
        font_size=9.0,
    )

    # ĐIỀU 7: QUẢN LÝ CHẤT LƯỢNG, NHẬT KÝ & NGHIỆM THU
    _add_article_heading(doc, "ĐIỀU 7. QUẢN LÝ CHẤT LƯỢNG, NHẬT KÝ THI CÔNG & NGHIỆM THU (NĐ 06/2021/NĐ-CP)")
    _add_clause(
        doc,
        "Bên B mở Sổ Nhật ký thi công công trình tại hiện trường (Phụ lục IIa NĐ 06/2021/NĐ-CP) ghi chép đầy đủ thời tiết, nhân lực, vật tư nhập, "
        "công việc thi công hàng ngày và các ý kiến chỉ đạo của Bên A / Tư vấn giám sát.",
        bold_prefix="7.1. Nhật ký thi công: ",
    )
    _add_clause(
        doc,
        "Trước khi thực hiện các công tác bị che khuất (hố móng, cốt thép móng – cột – dầm – sàn, hệ thống ống nước/điện âm tường, thử áp lực đường ống, ngâm nước chống thấm 48 giờ), "
        "Bên B phải thông báo trước tối thiểu 24 giờ để Bên A tiến hành kiểm tra và ký Biên bản nghiệm thu chuyển bước thi công. "
        "Mỗi mẻ đổ bê tông kết cấu chính phải đúc tối thiểu 01 tổ mẫu nén kiểm định R7/R28 tại đơn vị LAS-XD.",
        bold_prefix="7.2. Trình tự nghiệm thu công việc & nén mẫu bê tông: ",
    )

    # ĐIỀU 8: KHỐI LƯỢNG PHÁT SINH & PHỤ LỤC HỢP ĐỒNG
    _add_article_heading(doc, "ĐIỀU 8. QUY ĐỊNH VỀ KHỐI LƯỢNG PHÁT SINH TĂNG / GIẢM")
    _add_clause(
        doc,
        "Mọi thay đổi thiết kế, bổ sung hoặc cắt giảm hạng mục so với bản vẽ và Bảng báo giá ban đầu phải được hai bên lập Bảng dự toán phát sinh và ký Phụ lục Hợp đồng "
        "trước khi Bên B tổ chức thi công. Đơn giá phát sinh áp dụng theo đơn giá đã ký trong Phụ lục 01; đối với công tác mới chưa có đơn giá, hai bên thống nhất theo mặt bằng thị trường tại thời điểm phát sinh.",
    )

    # ĐIỀU 9 & ĐIỀU 10: QUYỀN VÀ NGHĨA VỤ CỦA HAI BÊN
    _add_article_heading(doc, "ĐIỀU 9. QUYỀN VÀ NGHĨA VỤ CỦA BÊN A (CHỦ ĐẦU TƯ)")
    for idx_a, txt_a in enumerate(
        [
            "Bàn giao mặt bằng sạch, mốc ranh giới đất, cao độ chuẩn, hồ sơ thiết kế được duyệt và nguồn cấp điện, nước phục vụ thi công (chi phí điện nước thi công do Bên B chi trả trừ khi có thỏa thuận khác).",
            "Cử người đại diện hoặc Tư vấn giám sát kiểm tra chất lượng, vật tư, nghiệm thu kịp thời các giai đoạn chuyển bước trong vòng 24 giờ kể từ khi Bên B thông báo.",
            "Cung cấp vật tư hoàn thiện (đối với hợp đồng Phần Thô) kịp thời trước tối thiểu 05 ngày để không làm gián đoạn tiến độ.",
            "Thực hiện tạm ứng, thanh toán và quyết toán đầy đủ, đúng hạn theo Điều 6 của Hợp đồng.",
            "Có quyền yêu cầu Bên B tạm dừng thi công hoặc khắc phục ngay bằng chi phí của Bên B nếu phát hiện vật tư sai cam kết hoặc thi công sai bản vẽ thiết kế, sai TCVN.",
        ],
        1,
    ):
        _add_clause(doc, txt_a, bold_prefix=f"9.{idx_a}. ", indent_cm=0.3)

    _add_article_heading(doc, "ĐIỀU 10. QUYỀN VÀ NGHĨA VỤ CỦA BÊN B (NHÀ THẦU THI CÔNG)")
    for idx_b, txt_b in enumerate(
        [
            "Cử Chỉ huy trưởng công trình có năng lực chuyên môn trực tiếp điều hành hiện trường, tổ chức thi công đúng bản vẽ thiết kế, đúng hệ thống TCVN nêu tại Điều 3 và đảm bảo tiến độ Điều 5.",
            "Cung ứng vật tư đúng chủng loại, xuất xứ đã cam kết; bảo quản vật tư, thiết bị tại công trường; tự chịu trách nhiệm pháp lý về hợp đồng lao động và bảo hiểm cho công nhân của Bên B.",
            "Lập hồ sơ quản lý chất lượng, biên bản nghiệm thu từng giai đoạn, bản vẽ hoàn công (khi có thay đổi thực tế) và bàn giao toàn bộ hồ sơ khi nghiệm thu hoàn thành công trình.",
            "Có quyền từ chối thực hiện các yêu cầu thay đổi làm mất an toàn kết cấu chịu lực hoặc vi phạm Giấy phép xây dựng, và có quyền tạm ngừng thi công nếu Bên A chậm thanh toán quá 10 ngày làm việc sau khi đã có thông báo nhắc nợ bằng văn bản.",
        ],
        1,
    ):
        _add_clause(doc, txt_b, bold_prefix=f"10.{idx_b}. ", indent_cm=0.3)

    # ĐIỀU 11: AN TOÀN LAO ĐỘNG & BẢO VỆ CÔNG TRÌNH LIỀN KỀ NHÀ PHỐ
    _add_article_heading(doc, "ĐIỀU 11. AN TOÀN LAO ĐỘNG, PCCC, VỆ SINH MÔI TRƯỜNG & CÔNG TRÌNH LIỀN KỀ")
    _add_clause(
        doc,
        "Bên B chịu trách nhiệm tổ chức che chắn lưới bao che toàn bộ mặt tiền và các mặt tiếp giáp, trang bị bảo hộ lao động, áp-tô-mát chống giật điện thi công, bình chữa cháy PCCC "
        "và vệ sinh đường phố xung quanh theo QCVN 18:2021/BXD. Trước khi khởi công đào móng / ép cọc, hai bên phối hợp lập biên bản khảo sát và chụp ảnh hiện trạng các công trình liền kề sát ranh; "
        "Bên B có trách nhiệm áp dụng biện pháp chống sạt lở, che chắn khe hở giáp ranh và bồi thường khắc phục nếu gây hư hại do lỗi biện pháp thi công của Bên B.",
    )

    # ĐIỀU 12: BẢO HÀNH CÔNG TRÌNH
    _add_article_heading(doc, "ĐIỀU 12. BẢO HÀNH CÔNG TRÌNH (ĐIỀU 28 NĐ 06/2021/NĐ-CP)")
    _add_clause(
        doc,
        f"Thời hạn bảo hành tổng thể (chống thấm, hoàn thiện, M&E): {ct.warranty_months} tháng (đảm bảo tối thiểu {pf['min_warranty_months']} tháng đối với {pf['building_grade']}); "
        f"thời hạn bảo hành riêng đối với kết cấu chịu lực chính: {ct.warranty_structure_months} tháng kể từ ngày ký Biên bản nghiệm thu bàn giao công trình đưa vào sử dụng. "
        f"Tiền giữ lại bảo hành bằng {ct.retention_pct:.1f}% giá trị quyết toán sẽ được Bên A hoàn trả đầy đủ cho Bên B trong vòng 07 ngày sau khi hết thời hạn bảo hành tổng thể.",
    )
    _add_clause(
        doc,
        "Trong thời hạn bảo hành, khi nhận được thông báo sự cố do lỗi thi công, Bên B có trách nhiệm cử kỹ thuật kiểm tra trong vòng 48 giờ và khắc phục dứt điểm bằng chi phí của Bên B. "
        "Không áp dụng bảo hành đối với hư hỏng do thiên tai, hỏa hoạn, sử dụng sai công năng hoặc tự ý đục phá cải tạo kết cấu không có sự đồng ý của Bên B.",
    )

    # ĐIỀU 13: THƯỞNG, PHẠT VI PHẠM & CHẤM DỨT HỢP ĐỒNG
    _add_article_heading(doc, "ĐIỀU 13. PHẠT VI PHẠM HỢP ĐỒNG & CHẤM DỨT HỢP ĐỒNG")
    _add_clause(
        doc,
        "Trường hợp Bên B chậm tiến độ do lỗi chủ quan của Bên B quá 10 ngày so với tiến độ đã gia hạn hợp lệ, Bên B chịu phạt 0,1% giá trị phần khối lượng bị chậm cho mỗi ngày chậm (tổng mức phạt không vượt quá 8% giá trị phần hợp đồng vi phạm theo quy định pháp luật). "
        "Trường hợp Bên A chậm thanh toán quá 07 ngày làm việc kể từ ngày nhận đủ hồ sơ nghiệm thu hợp lệ, Bên A chịu lãi suất chậm trả bằng 0,05%/ngày trên số tiền chậm thanh toán và tiến độ thi công được tự động gia hạn tương ứng.",
    )
    if str(ct.special_terms or "").strip():
        _add_clause(doc, str(ct.special_terms).strip(), bold_prefix="Điều khoản thỏa thuận riêng: ")

    # ĐIỀU 14: BẤT KHẢ KHÁNG, TRANH CHẤP & HIỆU LỰC
    _add_article_heading(doc, "ĐIỀU 14. BẤT KHẢ KHÁNG, GIẢI QUYẾT TRANH CHẤP & HIỆU LỰC THI HÀNH")
    _add_clause(
        doc,
        "Hai bên cam kết thực hiện nghiêm túc các điều khoản đã ký. Mọi tranh chấp phát sinh trước hết được giải quyết thông qua thương lượng hòa giải trên tinh thần thiện chí. "
        "Trường hợp không thể thương lượng trong vòng 30 ngày, tranh chấp sẽ được đưa ra Tòa án nhân dân có thẩm quyền tại nơi có công trình giải quyết theo pháp luật Việt Nam.",
    )
    _add_clause(
        doc,
        "Hợp đồng này có hiệu lực kể từ ngày hai bên ký tên (và đóng dấu nếu có) và tự động thanh lý khi hai bên hoàn tất nghĩa vụ bàn giao, quyết toán và bảo hành công trình. "
        "Hợp đồng được lập thành 02 (hai) bản gốc có giá trị pháp lý như nhau, mỗi bên giữ 01 (một) bản để thực hiện.",
    )

    # Chữ ký hai bên
    _add_paragraph(
        doc,
        f"\n{pf['location']}, {_fmt_vn_date(ct.sign_date, True)}",
        size_pt=10.0,
        italic=True,
        align=WD_ALIGN_PARAGRAPH.RIGHT,
        space_before=8,
    )
    _add_styled_table(
        doc,
        ["ĐẠI DIỆN BÊN A (CHỦ ĐẦU TƯ)", "ĐẠI DIỆN BÊN B (NHÀ THẦU THI CÔNG)"],
        [
            [
                f"(Ký, ghi rõ họ tên)\n\n\n\n{ct.party_a_rep or ct.party_a_name or pf['client_name'] or '................................'}",
                f"(Ký tên, đóng dấu)\n\n\n\n{ct.party_b_rep}\n{ct.party_b_name}",
            ]
        ],
        font_size=9.5,
    )

    # PHỤ LỤC 01: TÓM TẮT BẢNG BÁO GIÁ ĐÍNH KÈM HỢP ĐỒNG (lọc mục hiệu lực, nhóm theo HM/Tầng & kèm Diễn giải KL)
    if active_quote_items:
        doc.add_page_break()
        _add_paragraph(
            doc,
            f"PHỤ LỤC 01 — BẢNG BÁO GIÁ & CHỦNG LOẠI VẬT TƯ ĐÍNH KÈM HỢP ĐỒNG SỐ {ct.contract_no}",
            size_pt=11.5,
            bold=True,
            align=WD_ALIGN_PARAGRAPH.CENTER,
            space_before=0,
            space_after=6,
            color=RGBColor(0x0F, 0x2C, 0x59),
        )
        q_rows = []
        zones_order = list(dict.fromkeys(str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") for q in active_quote_items))
        for fz in zones_order:
            z_items = [q for q in active_quote_items if (str(getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà") == fz)]
            for q in z_items:
                qty_f = str(getattr(q, "qty_formula", "") or "").strip()
                item_desc = f"{q.item_name}\nDiễn giải KL: {qty_f}" if qty_f else q.item_name
                q_rows.append(
                    [
                        q.line_id,
                        f"{fz}\n({q.phase})" if q.phase else fz,
                        item_desc,
                        q.unit,
                        f"{q.effective_qty:,.2f}",
                        _fmt_vnd(q.effective_unit_price_vnd),
                        _fmt_vnd(q.total_vnd),
                        q.spec_note or "Đạt TCVN",
                    ]
                )
            if len(zones_order) > 1:
                z_tot = round(sum(q.total_vnd for q in z_items), 0)
                q_rows.append(["", fz, f"Cộng {fz} ({len(z_items)} mục)", "", "", "", _fmt_vnd(z_tot), ""])

        q_rows.append(["", "T", "Cộng Chi phí trực tiếp (VL + NC + Máy)", "", "", "", _fmt_vnd(q_dir_vnd), ""])
        if abs(q_cond_adj_vnd) >= 1.0:
            q_rows.append(["", "ĐK", f"Điều chỉnh điều kiện thi công (×{q_cond_fac:.2f})", "", "", "", _fmt_vnd(q_cond_adj_vnd), sm.quote_condition_label])
        if q_ov_vnd > 0:
            q_rows.append(["", "C", f"Chi phí chung & Quản lý công trường ({sm.quote_overhead_pct:.1f}%)", "", "", "", _fmt_vnd(q_ov_vnd), ""])
        if q_cont_vnd > 0:
            q_rows.append(["", "DP", f"Chi phí Dự phòng phát sinh ({sm.quote_contingency_pct:.1f}%)", "", "", "", _fmt_vnd(q_cont_vnd), ""])
        if q_prof_vnd > 0:
            q_rows.append(["", "LN", f"Lợi nhuận nhà thầu dự kiến ({sm.quote_profit_pct:.1f}%)", "", "", "", _fmt_vnd(q_prof_vnd), ""])
        if q_disc_vnd > 0:
            q_rows.append(["", "CK", "Chiết khấu / Giảm giá cho Chủ đầu tư", "", "", "", f"-{_fmt_vnd(q_disc_vnd)}", ""])
        if q_vat_vnd > 0:
            q_rows.append(["", "VAT", f"Thuế Giá trị gia tăng ({sm.quote_vat_pct:.1f}%)", "", "", "", _fmt_vnd(q_vat_vnd), ""])
        q_rows.append(["", "TỔNG", "Tổng cộng sau Chiết khấu & VAT", "", "", "", _fmt_vnd(q_grand_vnd), f"Bằng chữ: {vnd_to_vietnamese_words(q_grand_vnd)}"])
        _add_styled_table(
            doc,
            ["Mã", "Tầng / HM & GĐ", "Hạng mục công việc", "ĐVT", "KL áp dụng", "Đơn giá (đ)", "Thành tiền (đ)", "Quy cách / TCVN"],
            q_rows,
            font_size=8.0,
        )

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
