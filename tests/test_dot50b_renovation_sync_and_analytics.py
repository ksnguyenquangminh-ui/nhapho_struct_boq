"""Kiểm thử Đợt 50B: Đồng bộ chế độ Sửa chữa – Cải tạo xuyên suốt Vật tư, Nghiệm thu, Thanh toán & Kiểm toán Phân tích Thực chi."""

from __future__ import annotations

from core.project_profile import sync_shared_profile_to_site_management
from core.site_analytics import build_site_comparison_analytics
from core.site_management import (
    generate_default_acceptance_records,
    generate_default_material_catalog,
    generate_default_payment_milestones,
    is_renovation_site_profile,
    resolve_effective_site_profile,
)
from exporters.site_docs_exporter import (
    export_acceptance_dossier_word_bytes,
    export_comparison_analytics_word_bytes,
    export_site_management_excel_bytes,
)
from models.project_model import ProjectInfo
from ui.components.p7_quote_library_dialogs import append_norms_with_quantities


def test_dot50b_renovation_mode_generates_tailored_materials_acceptance_and_milestones() -> None:
    """Chế độ Sửa chữa – Cải tạo sinh đúng Danh mục vật tư, Biên bản nghiệm thu và Lịch thanh toán cải tạo (không có Cọc/Móng)."""
    info = ProjectInfo(project_name="Cải tạo nhà 3 tầng Phú Thọ Hòa", project_type="Sửa chữa – Cải tạo")
    sm = info.site_management
    sm.mode = "standalone"
    sync_shared_profile_to_site_management(info, sync_scale=True)

    pf = resolve_effective_site_profile(info)
    assert pf["project_type"] == "Sửa chữa – Cải tạo"
    assert is_renovation_site_profile(pf) is True

    mats = generate_default_material_catalog(pf, base_date="2026-05-01")
    assert len(mats) == 15
    mat_names = " ".join(m.material_name.lower() for m in mats)
    assert "cọc btct" not in mat_names
    assert "keo cấy thép" in mat_names

    accs = generate_default_acceptance_records(pf)
    assert len(accs) == 10
    acc_txt = " ".join(f"{a.stage} {a.title}".lower() for a in accs)
    assert "ép cọc" not in acc_txt
    assert "phá dỡ" in acc_txt
    assert "khoan cấy thép" in acc_txt

    ms = generate_default_payment_milestones(pf, 450_000_000.0, advance_pct=20.0, retention_pct=5.0)
    assert len(ms) == 6
    assert abs(sum(m.pct_contract for m in ms) - 100.0) < 1e-6
    ms_txt = " ".join(m.milestone_name.lower() for m in ms)
    assert "phần móng" not in ms_txt
    assert "phá dỡ" in ms_txt

    sm.material_catalog = mats
    sm.acceptance_records = accs
    sm.payment_milestones = ms
    assert len(export_acceptance_dossier_word_bytes(info)) > 10_000
    assert len(export_site_management_excel_bytes(info)) > 10_000


def test_dot50b_analytics_excludes_unchecked_quote_items_and_handles_empty_or_renovation_quote() -> None:
    """Phân tích Báo giá vs Thực chi bỏ qua dòng bỏ tích (included=False), nhận nhóm cải tạo và an toàn khi báo giá trống."""
    info_empty = ProjectInfo(project_name="Cải tạo khởi đầu trống", project_type="Sửa chữa – Cải tạo")
    info_empty.site_management.mode = "standalone"
    sync_shared_profile_to_site_management(info_empty, sync_scale=True)
    ana_empty = build_site_comparison_analytics(info_empty)
    assert ana_empty["kpi"]["quote_grand_total_vnd"] == 0.0
    assert len(export_comparison_analytics_word_bytes(info_empty)) > 5_000

    info = ProjectInfo(project_name="Cải tạo 50B Phân tích", project_type="Sửa chữa – Cải tạo")
    sm = info.site_management
    sm.mode = "standalone"
    sync_shared_profile_to_site_management(info, sync_scale=True)

    created, warns = append_norms_with_quantities(
        sm,
        [
            {"norm_code": "NG-BTP-B225", "qty": 10.0, "floor_zone": "Tầng 1"},
            {"norm_code": "NG-BTP-B225", "qty": 50.0, "floor_zone": "Tầng 2"},
        ],
        num_stories=3,
    )
    assert warns == []
    assert len(created) == 2
    created[1].included = False

    ana = build_site_comparison_analytics(info)
    conc_row = next(r for r in ana["item_variance_rows"] if r["Hạng mục"] == "Bê tông kết cấu")
    assert abs(float(conc_row["KL Báo giá"]) - 10.0) < 1e-6
    assert abs(float(conc_row["Báo giá (VNĐ)"]) - float(created[0].total_vnd)) < 10.0
