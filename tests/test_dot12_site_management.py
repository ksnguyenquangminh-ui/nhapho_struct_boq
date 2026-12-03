"""Kiểm thử Đợt 12: Phân hệ Quản Lý & Nghiệm Thu (2 chế độ, Nhật ký/Chấm công/Vật tư vs BOQ, Nghiệm thu, Hợp đồng & Xuất hồ sơ)."""

from app import STEP_MODULE_MAP
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.site_management import (
    evaluate_concrete_sample_status,
    generate_default_acceptance_records,
    generate_default_payment_milestones,
    get_min_warranty_months_by_grade,
    resolve_effective_site_profile,
    summarize_site_management,
)
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_contract_payment_word_bytes,
    export_site_diary_word_bytes,
    export_site_management_excel_bytes,
    export_site_management_zip_bytes,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.site_management_model import (
    ConcreteTestSample,
    ContractAddendum,
    DailyDiaryEntry,
    DailyLaborEntry,
    DailyMaterialEntry,
)
from ui.components.sidebar import STEPS, get_workflow_step_statuses


def test_dot12_navigation_label_position_and_mapping():
    """Quản Lý & Nghiệm Thu nằm cuối Bước 6, không đánh số 'Bước 7', có ánh xạ module và trạng thái riêng."""
    assert len(STEPS) == 7
    assert STEPS[6] == "Quản Lý & Nghiệm Thu"
    assert not STEPS[6].startswith("7")
    assert STEP_MODULE_MAP[STEPS[6]] == "ui.pages.p7_site_management"

    st_map = get_workflow_step_statuses({"project_info": ProjectInfo(), "results": ProjectResults()})
    assert STEPS[6] in st_map


def test_dot12_standalone_mode_warranty_and_acceptance_generation():
    """Chế độ quản lý trực tiếp công trình mới dùng bảng thông tin riêng, tự sinh biên bản chuẩn NĐ 06/2021."""
    assert get_min_warranty_months_by_grade("Cấp III") == 12
    assert get_min_warranty_months_by_grade("Cấp IV") == 12
    assert get_min_warranty_months_by_grade("Cấp II") == 24

    info = ProjectInfo()
    info.site_management.mode = "standalone"
    st_i = info.site_management.standalone_info
    st_i.project_name = "Nhà phố anh Hùng - Quận 7"
    st_i.building_grade = "Cấp II"
    st_i.num_stories = 5
    st_i.foundation_type = "Móng cọc ép"
    st_i.has_basement = True
    st_i.has_elevator = True
    st_i.has_transfer_beam = True
    st_i.est_concrete_m3 = 100.0
    st_i.est_rebar_kg = 12000.0

    pf = resolve_effective_site_profile(info)
    assert pf["mode"] == "standalone"
    assert pf["project_name"] == "Nhà phố anh Hùng - Quận 7"
    assert pf["min_warranty_months"] == 24

    recs = generate_default_acceptance_records(pf)
    titles = " ".join(r.title for r in recs)
    assert "ép cọc" in titles.lower()
    assert "tầng hầm" in titles.lower()
    assert "hố pit thang máy" in titles.lower()
    assert "dầm chuyển" in titles.lower()
    assert any(r.category == "Nghiệm thu hoàn thành" for r in recs)


def test_dot12_diary_labor_material_boq_reconciliation_contract_and_exports():
    """Kiểm tra chấm nhân công, vật tư nhập ngày đối chiếu BOQ, mẫu nén R7/R28, hợp đồng/phát sinh, JSON & xuất Word/Excel/ZIP."""
    info = ProjectInfo()
    info.site_management.mode = "standalone"
    info.site_management.standalone_info.est_concrete_m3 = 20.0
    info.site_management.standalone_info.est_rebar_kg = 2000.0
    pf = resolve_effective_site_profile(info)
    sm = info.site_management
    sm.acceptance_records = generate_default_acceptance_records(pf)
    sm.acceptance_records[0].status = "Đạt"
    sm.contract.original_value_vnd = 1_500_000_000.0
    sm.addenda = [
        ContractAddendum(addendum_no="PL-01", description="Đổ thêm sân thượng", change_type="Phát sinh tăng", amount_vnd=120_000_000.0, status="Đã duyệt"),
        ContractAddendum(addendum_no="PL-02", description="Giảm hạng mục cổng", change_type="Phát sinh giảm", amount_vnd=20_000_000.0, status="Đã duyệt"),
    ]
    sm.payment_milestones = generate_default_payment_milestones(pf, 1_600_000_000.0)
    sm.payment_milestones[0].amount_paid_vnd = 240_000_000.0
    sm.payment_milestones[0].status = "Đã thanh toán"

    sm.diary_entries = [
        DailyDiaryEntry(
            entry_id="NK-001",
            date="2026-12-03",
            story_zone="Phần Móng & Ngầm",
            work_summary="Đổ bê tông móng cọc & giằng móng",
            progress_pct=18.0,
            labor_entries=[
                DailyLaborEntry(team_name="Tổ cốt thép (sắt)", worker_role="Thợ chính", headcount=5, day_factor=1.0, unit_wage_vnd=600_000.0),
                DailyLaborEntry(team_name="Tổ đổ bê tông", worker_role="Thợ phụ", headcount=4, day_factor=0.5, unit_wage_vnd=450_000.0),
            ],
            material_entries=[
                DailyMaterialEntry(material_group="Bê tông thương phẩm", material_name="BT B25", spec_code="B25", unit="m³", quantity=22.0, unit_price_vnd=1_450_000.0, qc_status="Đạt"),
                DailyMaterialEntry(material_group="Thép xây dựng", material_name="Thép Ø16 CB400-V", spec_code="Ø16", unit="kg", quantity=1500.0, unit_price_vnd=16_500.0, qc_status="Đạt"),
                DailyMaterialEntry(material_group="Thép xây dựng", material_name="Thép kém chất lượng", spec_code="Ø16", unit="kg", quantity=500.0, unit_price_vnd=16_500.0, qc_status="Từ chối trả về"),
            ],
        )
    ]
    smp_ok = ConcreteTestSample(sample_code="M-01", concrete_grade="B25", r28_mpa=33.5)
    smp_fail = ConcreteTestSample(sample_code="M-02", concrete_grade="B25", r28_mpa=29.0)
    assert evaluate_concrete_sample_status(smp_ok) == "Đạt"
    assert evaluate_concrete_sample_status(smp_fail) == "Không đạt"
    sm.concrete_samples = [smp_ok, smp_fail]

    # Lưu/nạp JSON giữ trọn dữ liệu Bước Quản Lý & Nghiệm Thu
    reloaded = ProjectInfo.from_dict(info.to_dict())
    summ = summarize_site_management(reloaded)
    assert summ["total_man_days"] == 7.0
    assert summ["total_labor_cost_vnd"] == 5 * 600_000.0 + 2 * 450_000.0
    assert summ["actual_concrete_m3"] == 22.0
    assert summ["actual_rebar_kg"] == 1500.0  # Lô "Từ chối trả về" bị loại khỏi lũy kế
    assert any("Vượt BOQ" in r["Cảnh báo"] for r in summ["boq_compare_rows"])  # 22/20 = 110% > 105%
    assert summ["revised_contract_vnd"] == 1_600_000_000.0
    assert summ["receivable_vnd"] == 1_360_000_000.0

    # Xuất đủ 4 định dạng hồ sơ (Word Nhật ký, Word Nghiệm thu, Word Hợp đồng, Excel 6 sheet & ZIP)
    b_diary = export_site_diary_word_bytes(reloaded)
    b_acc = export_acceptance_dossier_word_bytes(reloaded)
    b_ct = export_contract_payment_word_bytes(reloaded)
    b_xlsx = export_site_management_excel_bytes(reloaded)
    b_zip = export_site_management_zip_bytes(reloaded, slug="TestSite")
    assert len(b_diary) > 5000 and len(b_acc) > 8000 and len(b_ct) > 5000
    assert len(b_xlsx) > 5000 and len(b_zip) > 15000
