"""Kiểm thử Đợt 15: Nâng cấp toàn diện Quản Lý & Nghiệm Thu (Lịch sử giá theo ngày, Lưu biên bản, 6 tab, Báo giá Thô/HT & Phân tích So sánh)."""

import io
import zipfile
from pathlib import Path

from docx import Document
from openpyxl import load_workbook

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.site_analytics import build_site_comparison_analytics
from core.site_management import (
    compute_quote_totals,
    generate_default_acceptance_records,
    generate_default_finishing_quote_items,
    generate_default_material_catalog,
    generate_default_worker_roster,
    generate_rough_quote_items,
    recalculate_entries_by_price_history,
    resolve_effective_site_profile,
    resolve_price_on_date,
    summarize_site_management,
    upsert_price_history,
)
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_comparison_analytics_word_bytes,
    export_quotation_word_bytes,
    export_site_management_excel_bytes,
    export_site_management_zip_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.site_management_model import (
    ContractAddendum,
    DailyDiaryEntry,
    DailyLaborEntry,
    DailyMaterialEntry,
    MaterialCatalogItem,
    PaymentMilestone,
    PriceHistoryPoint,
    SubcontractExpenseEntry,
    WorkerProfile,
)


def test_dot15_time_phased_material_and_worker_pricing():
    """Đơn giá vật tư & lương nhân công thay đổi theo ngày: trước ngày D giữ giá cũ, từ ngày D áp giá mới (không nhân đồng loạt)."""
    info = ProjectInfo()
    sm = info.site_management
    sm.mode = "standalone"

    steel = MaterialCatalogItem(
        item_id="VT-01",
        material_group="Thép xây dựng",
        work_phase="Phần Thô",
        material_name="Thép cây Ø16 CB400-V",
        spec_code="Ø16",
        unit="kg",
        price_history=[PriceHistoryPoint(effective_date="2026-03-01", unit_price_vnd=16_000.0, note="Giá đợt 1")],
    )
    steel.price_history = upsert_price_history(steel.price_history, "2026-03-15", 18_500.0, "Tăng giá thép đợt 2")

    worker = WorkerProfile(
        worker_id="NC-01",
        full_name="Nguyễn Văn Hùng",
        team_name="Tổ cốt thép (sắt)",
        worker_role="Thợ chính",
        work_phase="Phần Thô",
        wage_history=[PriceHistoryPoint(effective_date="2026-03-01", unit_price_vnd=550_000.0, note="Lương tháng 3 đầu")],
    )
    worker.wage_history = upsert_price_history(worker.wage_history, "2026-03-15", 620_000.0, "Tăng lương tay nghề")

    sm.material_catalog = [steel]
    sm.worker_roster = [worker]

    # Trước ngày đổi giá (2026-03-10) dùng giá cũ; từ ngày đổi giá (2026-03-15 & 2026-03-20) dùng giá mới
    assert resolve_price_on_date(steel.price_history, "2026-03-10") == 16_000.0
    assert resolve_price_on_date(steel.price_history, "2026-03-15") == 18_500.0
    assert resolve_price_on_date(steel.price_history, "2026-03-20") == 18_500.0

    assert resolve_price_on_date(worker.wage_history, "2026-03-10") == 550_000.0
    assert resolve_price_on_date(worker.wage_history, "2026-03-15") == 620_000.0

    sm.diary_entries = [
        DailyDiaryEntry(
            entry_id="NK-001",
            date="2026-03-10",
            labor_entries=[
                DailyLaborEntry(
                    team_name=worker.team_name,
                    worker_role=worker.worker_role,
                    headcount=1,
                    day_factor=1.0,
                    unit_wage_vnd=resolve_price_on_date(worker.wage_history, "2026-03-10"),
                    worker_id=worker.worker_id,
                    worker_name=worker.full_name,
                    work_phase="Phần Thô",
                )
            ],
            material_entries=[
                DailyMaterialEntry(
                    material_group=steel.material_group,
                    material_name=steel.material_name,
                    spec_code="Ø16",
                    unit="kg",
                    quantity=1000.0,
                    unit_price_vnd=resolve_price_on_date(steel.price_history, "2026-03-10"),
                    catalog_item_id=steel.item_id,
                    work_phase="Phần Thô",
                )
            ],
        ),
        DailyDiaryEntry(
            entry_id="NK-002",
            date="2026-03-20",
            labor_entries=[
                DailyLaborEntry(
                    team_name=worker.team_name,
                    worker_role=worker.worker_role,
                    headcount=1,
                    day_factor=1.0,
                    unit_wage_vnd=resolve_price_on_date(worker.wage_history, "2026-03-20"),
                    worker_id=worker.worker_id,
                    worker_name=worker.full_name,
                    work_phase="Phần Thô",
                )
            ],
            material_entries=[
                DailyMaterialEntry(
                    material_group=steel.material_group,
                    material_name=steel.material_name,
                    spec_code="Ø16",
                    unit="kg",
                    quantity=1000.0,
                    unit_price_vnd=resolve_price_on_date(steel.price_history, "2026-03-20"),
                    catalog_item_id=steel.item_id,
                    work_phase="Phần Thô",
                )
            ],
        ),
    ]

    # Kể cả khi thêm mốc giá mới ngày 2026-04-01 và chạy recalculate, 2 ngày tháng 3 vẫn giữ ĐÚNG giá của từng ngày
    steel.price_history = upsert_price_history(steel.price_history, "2026-04-01", 21_000.0, "Đợt 3")
    recalculate_entries_by_price_history(sm)

    summ = summarize_site_management(info)
    assert summ["total_labor_cost_vnd"] == 550_000.0 + 620_000.0
    assert summ["total_material_cost_vnd"] == 1000.0 * 16_000.0 + 1000.0 * 18_500.0


def test_dot15_quote_linked_boq_multiplier_and_standalone_modes():
    """Báo giá chia 2 phần Thô/Hoàn thiện: linked lấy tự động từ BOQ Bước 5 × Hệ số nhân; standalone cho tự nhập."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    boq = aggregate_project_boq(info, res, BOQSettings())

    # 1. Chế độ linked (sau 6 bước)
    info.site_management.mode = "linked"
    pf_lk = resolve_effective_site_profile(info, boq_report=boq)
    rough_lk = generate_rough_quote_items(info, boq, pf_lk, default_multiplier=1.10)
    finish_lk = generate_default_finishing_quote_items(pf_lk)

    conc_line = next(q for q in rough_lk if q.boq_link_key == "concrete")
    reb_line = next(q for q in rough_lk if q.boq_link_key == "rebar")
    assert conc_line.source == "BOQ Bước 5"
    assert abs(conc_line.base_qty - round(boq.kpi["total_concrete_gross_m3"], 2)) < 0.05
    assert abs(conc_line.effective_qty - round(conc_line.base_qty * 1.10, 3)) < 0.05
    assert reb_line.base_qty > 0 and reb_line.multiplier == 1.10

    info.site_management.quote_items = rough_lk + finish_lk
    qt = compute_quote_totals(info.site_management, total_floor_area_m2=pf_lk["total_floor_area_m2"])
    assert qt["rough_total_vnd"] > 0 and qt["finish_total_vnd"] > 0
    assert qt["grand_total_vnd"] == qt["rough_total_vnd"] + qt["finish_total_vnd"]

    # 2. Chế độ standalone (công trình mới)
    info2 = ProjectInfo()
    info2.site_management.mode = "standalone"
    pf_st = resolve_effective_site_profile(info2, boq_report=None)
    rough_st = generate_rough_quote_items(info2, None, pf_st, default_multiplier=1.0)
    assert all(q.source == "Tự nhập" for q in rough_st)


def test_dot15_acceptance_save_persistence_analytics_variance_and_6_exports():
    """Kiểm chứng lưu thông tin Biên bản xuất đúng Word, Phân tích tách Trượt giá vs Khối lượng, 6 tab UI & 6 file ZIP."""
    # Kiểm tra thứ tự 6 tab & nút Lưu biên bản trong mã nguồn UI
    root = Path(__file__).resolve().parent.parent
    p7_src = (root / "ui/pages/p7_site_management.py").read_text(encoding="utf-8")
    idx_q = p7_src.index("1. Báo giá & Hợp đồng")
    idx_d = p7_src.index("2. Vật tư – NC & Nhật ký")
    idx_a = p7_src.index("3. Hồ sơ Nghiệm thu")
    idx_p = p7_src.index("4. Phát sinh & Thanh toán")
    idx_an = p7_src.index("5. Phân tích & So sánh")
    idx_ex = p7_src.index("6. Xuất Hồ sơ")
    assert idx_q < idx_d < idx_a < idx_p < idx_an < idx_ex

    acc_ui_src = (root / "ui/components/p7_acceptance_contract_tabs.py").read_text(encoding="utf-8")
    assert "Lưu cập nhật Biên bản" in acc_ui_src

    # Dựng kịch bản thực tế có cả trượt giá + hao hụt khối lượng + thầu phụ + lưu biên bản nghiệm thu
    info = ProjectInfo()
    sm = info.site_management
    sm.mode = "standalone"
    sm.standalone_info.project_name = "Nhà phố 4 tầng Đợt 15"
    sm.standalone_info.est_concrete_m3 = 50.0
    sm.standalone_info.est_rebar_kg = 5000.0
    pf = resolve_effective_site_profile(info)

    sm.material_catalog = generate_default_material_catalog(pf, "2026-04-01")
    sm.worker_roster = generate_default_worker_roster("2026-04-01")
    sm.quote_items = generate_rough_quote_items(info, None, pf, default_multiplier=1.0) + generate_default_finishing_quote_items(pf)
    # Gán cụ thể Bê tông báo giá: 50 m³ × 1.500.000 đ = 75.000.000 đ
    c_quote = next(q for q in sm.quote_items if q.boq_link_key == "concrete")
    c_quote.base_qty = 50.0
    c_quote.multiplier = 1.0
    c_quote.unit_price_vnd = 1_500_000.0

    # Thực nhập Bê tông: 55 m³ × 1.600.000 đ = 88.000.000 đ
    # -> Lệch trượt giá = (1.6tr - 1.5tr)*55 = +5.500.000; Lệch khối lượng = (55 - 50)*1.5tr = +7.500.000; Tổng lệch = +13.000.000
    sm.diary_entries = [
        DailyDiaryEntry(
            entry_id="NK-001",
            date="2026-04-10",
            work_summary="Đổ bê tông sàn Tầng 2",
            progress_pct=45.0,
            labor_entries=[
                DailyLaborEntry(team_name="Tổ đổ bê tông", worker_role="Thợ chính", headcount=5, day_factor=1.0, unit_wage_vnd=600_000.0, work_phase="Phần Thô")
            ],
            material_entries=[
                DailyMaterialEntry(
                    material_group="Bê tông thương phẩm",
                    material_name="BT B25",
                    spec_code="B25",
                    unit="m³",
                    quantity=55.0,
                    unit_price_vnd=1_600_000.0,
                    work_phase="Phần Thô",
                    payment_status="Công nợ chưa trả",
                )
            ],
        )
    ]
    sm.subcontract_expenses = [
        SubcontractExpenseEntry(
            entry_id="TP-01",
            date="2026-04-10",
            work_phase="Phần Thô",
            expense_group="Máy móc, Ca bơm BT & Vận chuyển",
            description="Ca bơm cần 42m đổ sàn Tầng 2",
            vendor_name="Bê tông Hùng Vương",
            amount_vnd=6_500_000.0,
            payment_status="Đã thanh toán",
        )
    ]
    sm.acceptance_records = generate_default_acceptance_records(pf)
    rec0 = sm.acceptance_records[0]
    rec0.planned_date = "2026-04-08"
    rec0.inspect_date = "2026-04-10"
    rec0.status = "Đạt"
    rec0.location_zone = "Kho sắt Trục A-B"
    rec0.check_criteria = "Kiểm tra thực tế đúng đường kính Ø16 Hòa Phát có phiếu LAS-XD số 88/2026."
    rec0.conclusion = "Đạt 100%, cho phép cắt uốn đại trà."
    sm.addenda = [ContractAddendum(addendum_no="PL-01", description="Mở rộng ban công", change_type="Phát sinh tăng", work_phase="Phần Thô", amount_vnd=30_000_000.0, status="Đã duyệt")]
    sm.payment_milestones = [PaymentMilestone(stage_no="Đợt 1", milestone_name="Tạm ứng", pct_contract=20.0, amount_due_vnd=200_000_000.0, amount_paid_vnd=200_000_000.0, paid_date="2026-04-05", status="Đã thanh toán")]

    # Lưu/nạp JSON giữ trọn 100% trường Đợt 15
    reloaded = ProjectInfo.from_dict(info.to_dict())
    ana = build_site_comparison_analytics(reloaded)

    conc_var = next(r for r in ana["item_variance_rows"] if r["Hạng mục"] == "Bê tông kết cấu")
    assert conc_var["Lệch do Trượt giá (VNĐ)"] == 5_500_000.0
    assert conc_var["Lệch do Khối lượng (VNĐ)"] == 7_500_000.0
    assert conc_var["Chênh lệch Tổng (Thực−BG)"] == 13_000_000.0
    assert ana["kpi"]["unpaid_vendor_vnd"] == 88_000_000.0
    assert ana["kpi"]["delayed_milestones"] == 1  # 2026-04-10 trễ 2 ngày so với 2026-04-08

    # Xuất Word Nghiệm thu chứa chính xác nội dung đã lưu của Biên bản NT-VL-01
    b_acc = export_acceptance_dossier_word_bytes(reloaded)
    doc_acc = Document(io.BytesIO(b_acc))
    acc_txt = "\n".join(p.text for p in doc_acc.paragraphs)
    assert "Kho sắt Trục A-B" in acc_txt
    assert "LAS-XD số 88/2026" in acc_txt
    assert "cho phép cắt uốn đại trà" in acc_txt

    # Xuất Word Báo giá, Word Phân tích, Excel 10 sheet & ZIP 6 file
    b_quote = export_quotation_word_bytes(reloaded)
    b_ana = export_comparison_analytics_word_bytes(reloaded)
    b_xlsx = export_site_management_excel_bytes(reloaded)
    b_zip = export_site_management_zip_bytes(reloaded, slug="TestDot15")

    assert "BẢNG BÁO GIÁ" in "\n".join(p.text for p in Document(io.BytesIO(b_quote)).paragraphs)
    assert "PHÂN TÍCH & SO SÁNH" in "\n".join(p.text for p in Document(io.BytesIO(b_ana)).paragraphs)

    wb = load_workbook(io.BytesIO(b_xlsx))
    assert len(wb.sheetnames) >= 12
    assert "2_BaoGia_Tho_HoanThien" in wb.sheetnames
    assert "3_DanhMuc_LichSuGia" in wb.sheetnames
    assert "10_PhanTich_SoSanh" in wb.sheetnames

    with zipfile.ZipFile(io.BytesIO(b_zip), "r") as zf:
        assert len(zf.namelist()) == 7
