"""Kiểm thử Đợt 13: Sửa lỗi TypeError tab bar + Tinh chỉnh Quản Lý & Nghiệm Thu + E2E AppTest đủ 4 tab."""

import io
from pathlib import Path
from types import SimpleNamespace
import zipfile

from docx import Document
from streamlit.testing.v1 import AppTest

from core.boq import BOQLineItem
from core.site_management import (
    generate_default_acceptance_records,
    normalize_rebar_spec_code,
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
from models.site_management_model import (
    ConcreteTestSample,
    DailyDiaryEntry,
    DailyMaterialEntry,
)


def test_dot13_rebar_spec_normalization_and_pile_md_boq_reconciliation():
    """Chuẩn hóa '16'/'d16'/'phi 16' -> 'Ø16' & đối chiếu cả Cọc BTCT (md) với BOQ Bước 5."""
    assert normalize_rebar_spec_code("16") == "Ø16"
    assert normalize_rebar_spec_code("d18") == "Ø18"
    assert normalize_rebar_spec_code("phi 12") == "Ø12"
    assert normalize_rebar_spec_code("", "Thép cây Ø20 CB400-V") == "Ø20"

    info = ProjectInfo()
    info.site_management.mode = "linked"
    info.site_management.diary_entries = [
        DailyDiaryEntry(
            entry_id="NK-01",
            date="2026-12-03",
            material_entries=[
                DailyMaterialEntry(material_group="Cọc BTCT", material_name="Cọc ép 250x250", spec_code="250x250", unit="md", quantity=340.0, unit_price_vnd=260_000.0),
                DailyMaterialEntry(material_group="Thép xây dựng", material_name="Thép cây", spec_code="phi 16", unit="kg", quantity=1200.0, unit_price_vnd=16_500.0),
            ],
        )
    ]
    fake_boq = SimpleNamespace(
        earthwork_items=[
            BOQLineItem("Đào đắp & BT lót", "Phần Móng", "Ép cọc BTCT 250×250", "md", 312.0, 0.0, 312.0, "")
        ],
        rebar_by_diameter_gross={"Ø16": 2000.0},
        kpi={"total_concrete_gross_m3": 80.0, "total_rebar_gross_kg": 10000.0},
    )
    summ = summarize_site_management(info, boq_report=fake_boq)
    assert summ["actual_pile_md"] == 340.0
    pile_rows = [r for r in summ["boq_compare_rows"] if "Cọc BTCT" in r["Hạng mục vật tư"]]
    assert pile_rows and "Vượt BOQ" in pile_rows[0]["Cảnh báo"]
    d16_rows = [r for r in summ["boq_compare_rows"] if "Ø16" in r["Hạng mục vật tư"]]
    assert d16_rows and d16_rows[0]["Thực nhập lũy kế"] == 1200.0


def test_dot13_vn_date_format_phuluc_vib_and_zip_prebuilt_reuse():
    """Word xuất đúng ngày hành chính Việt Nam, có Phụ lục VIb NĐ 06/2021 và ZIP tái sử dụng bytes."""
    info = ProjectInfo()
    info.site_management.mode = "standalone"
    info.site_management.standalone_info.permit_number = "123/GPXD-2026"
    pf = resolve_effective_site_profile(info)
    sm = info.site_management
    sm.acceptance_records = generate_default_acceptance_records(pf)
    sm.acceptance_records[0].inspect_date = "2026-12-03"
    sm.acceptance_records[0].status = "Đạt"
    sm.concrete_samples = [ConcreteTestSample(sample_code="M-01", cast_date="2026-11-01", concrete_grade="B25", r7_mpa=24.0, r28_mpa=33.2, report_no="LAS-88")]
    sm.diary_entries = [DailyDiaryEntry(entry_id="NK-01", date="2026-12-03", client_comment="Chủ đầu tư đồng ý tiến độ")]
    sm.contract.sign_date = "2026-10-15"
    sm.contract.party_a_id = "079090001234"
    sm.contract.party_b_tax_id = "0312345678"

    b_acc = export_acceptance_dossier_word_bytes(info)
    doc_acc = Document(io.BytesIO(b_acc))
    acc_text = "\n".join(p.text for p in doc_acc.paragraphs)
    assert "ngày 03 tháng 12 năm 2026" in acc_text
    assert "PHỤ LỤC VIb" in acc_text

    b_diary = export_site_diary_word_bytes(info)
    b_ct = export_contract_payment_word_bytes(info)
    b_xlsx = export_site_management_excel_bytes(info)
    b_zip = export_site_management_zip_bytes(
        info, slug="Dot13", prebuilt={"diary": b_diary, "acc": b_acc, "ct": b_ct, "xlsx": b_xlsx}
    )
    with zipfile.ZipFile(io.BytesIO(b_zip), "r") as zf:
        assert len(zf.namelist()) == 7


def test_dot13_e2e_apptest_site_management_gate_and_4_tabs():
    """E2E AppTest: mở Quản Lý & Nghiệm Thu -> cổng 2 lựa chọn -> tạo nhật ký -> lướt đủ 4 tab không lỗi TypeError."""
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=60).run()
    assert not at.exception, f"App startup exception: {at.exception}"

    # 1. Click Quản Lý & Nghiệm Thu trên thanh ngang (luôn mở khóa)
    nav_btn = next(b for b in at.button if b.key == "top_nav_step_6")
    assert not nav_btn.disabled
    nav_btn.click().run()
    assert not at.exception, f"Nav click exception: {at.exception}"

    # 2. Bấm lựa chọn 2 (Sau 6 bước) -> hiện nút quay lại Bước 1
    btn_linked = next(b for b in at.button if b.key == "p7_gate_btn_linked_0")
    btn_linked.click().run()
    assert not at.exception
    assert any(b.key == "p7_gate_btn_back_step1_0" for b in at.button)

    # 3. Bấm lựa chọn 1 (Quản lý trực tiếp công trình mới) -> vào thẳng giao diện + thanh 4 tab không TypeError
    btn_standalone = next(b for b in at.button if b.key == "p7_gate_btn_standalone_0")
    btn_standalone.click().run()
    assert not at.exception, f"Standalone render exception: {at.exception}"
    assert any(t.key == "p7_st_name_0" for t in at.text_input)

    # 4. Tab 1 (Báo giá & Hợp đồng) hiển thị nút lưu Hợp đồng & đồng bộ Báo giá
    assert any(b.key == "p7_ct_save_btn_0" for b in at.button)

    # 5. Chuyển sang Tab 2 (Vật tư – NC & Nhật ký) và mở 1 trang nhật ký ngày mới
    tab_diary = next(b for b in at.button if b.key == "p7_active_tab_0_btn_1")
    tab_diary.click().run()
    assert not at.exception, f"Tab 2 Diary exception: {at.exception}"
    btn_add_day = next(b for b in at.button if b.key == "p7_btn_add_diary_0")
    btn_add_day.click().run()
    assert not at.exception, f"Diary add exception: {at.exception}"

    # 6. Lướt qua Tab 3 (Nghiệm thu + nút Lưu), Tab 4 (Phát sinh & TT), Tab 5 (Phân tích & Biểu đồ), Tab 6 (Xuất hồ sơ)
    for idx, expected_key in ((2, "p7_acc_save_0_0"), (3, "p7_recalc_pay_0"), (4, None), (5, None)):
        tab_btn = next(b for b in at.button if b.key == f"p7_active_tab_0_btn_{idx}")
        tab_btn.click().run()
        assert not at.exception, f"Exception on tab #{idx + 1}: {at.exception}"
        if expected_key is not None:
            assert any(b.key == expected_key for b in at.button), f"Tab #{idx + 1} không render nút {expected_key}"
