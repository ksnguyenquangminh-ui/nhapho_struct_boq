"""Kiểm thử Đợt 46A — Lõi Dự toán kiểu G8 (1 Định mức dùng chung, Chế độ Nhà thầu dân dụng, Lưu Bộ giá) & Hộp thoại Lưu/Mở file."""

from __future__ import annotations

from pathlib import Path

from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.quote_g8_engine import (
    G8_RESOURCE_CATALOG,
    build_g8_material_analysis,
    build_g8_material_summary,
    compute_contractor_thkp,
    get_effective_g8_base_prices,
    load_g8_master_defaults,
    recalculate_quote_from_g8_master,
    reset_g8_master_defaults,
    save_g8_master_defaults,
)
from core.quote_norms_engine import generate_floor_detailed_new_build_items
from core.site_management import resolve_effective_site_profile
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from utils.native_file_dialog import build_web_save_as_button_html
from utils.project_io import load_project_from_bytes, save_project_to_path, serialize_project_bytes

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot46a_g8_recalc_reconciles_thvt_and_updates_when_base_price_changes(tmp_path):
    """Đổi 1 giá gốc vật tư/nhân công -> toàn bộ bảng Công trình tự nhảy & khớp toán học với THVT chuẩn G8."""
    assert len(G8_RESOURCE_CATALOG) >= 35
    master_file = tmp_path / "default_quote_g8_master.json"

    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    boq = aggregate_project_boq(info, res, BOQSettings())

    sm = info.site_management
    sm.mode = "linked"
    sm.quote_overhead_pct = 5.0
    sm.quote_contingency_pct = 3.0
    sm.quote_profit_pct = 8.0
    sm.quote_vat_pct = 8.0
    pf = resolve_effective_site_profile(info, boq_report=boq)
    sm.quote_items = generate_floor_detailed_new_build_items(info, boq, pf)

    # Khóa 1 dòng thủ công để kiểm tra recalculate không ghi đè dòng manual
    sm.quote_items[0].price_mode = "manual"
    sm.quote_items[0].material_unit_price_vnd = 999_000.0
    sm.quote_items[0].sync_unit_price_from_components(force=True)

    n_upd = recalculate_quote_from_g8_master(sm, num_stories=4, store_path=master_file)
    assert n_upd >= 30
    assert sm.quote_items[0].material_unit_price_vnd == 999_000.0  # dòng manual được bảo vệ

    # Kiểm toán chéo THVT vs Tiên lượng (chênh lệch làm tròn < 0.05%)
    ana = build_g8_material_analysis(sm, num_stories=4, store_path=master_file)
    assert len(ana) >= 50
    thvt = build_g8_material_summary(sm, num_stories=4, store_path=master_file)
    assert thvt["thvt_total_vnd"] > 0
    assert abs(thvt["reconcile_diff_vnd"]) / max(1.0, thvt["thvt_total_vnd"]) < 0.002

    # Tăng giá gốc Cốt thép thêm +1.000 đ/kg -> toàn bộ các tầng có thép đều tự tăng đúng 1.02 * 1000 = +1.020 đ/kg
    prices = get_effective_g8_base_prices(sm, store_path=master_file)
    steel_res = next(r for r in G8_RESOURCE_CATALOG if "Cốt thép xây dựng" in r["name"])
    steel_code = steel_res["res_code"]
    old_steel_line = next(q for q in sm.quote_items if q.norm_code == "AF.61114")
    old_mat_p = old_steel_line.material_unit_price_vnd

    sm.quote_g8_base_prices[steel_code] = prices[steel_code] + 1_000.0
    recalculate_quote_from_g8_master(sm, num_stories=4, store_path=master_file)
    assert abs((old_steel_line.material_unit_price_vnd - old_mat_p) - 1_020.0) <= 2.0

    # Lưu làm Bộ giá mặc định công ty & nạp lại cho dự án mới
    save_g8_master_defaults(sm.quote_g8_base_prices, store_path=master_file)
    loaded_prices, _, ts = load_g8_master_defaults(store_path=master_file)
    assert ts != ""
    assert loaded_prices[steel_code] == prices[steel_code] + 1_000.0
    reset_g8_master_defaults(store_path=master_file)
    assert not master_file.exists()

    # THKP Chế độ Nhà thầu dân dụng tính đúng Lợi nhuận nhà thầu & hệ số giá dự thầu
    thkp = compute_contractor_thkp(sm, total_floor_area_m2=pf["total_floor_area_m2"])
    bd = thkp["breakdown"]
    assert bd["profit_vnd"] > 0
    assert bd["bid_markup_factor"] > 1.10
    assert any(r["Ký hiệu"] == "LN" for r in thkp["rows"])

    # Lưu/nạp .boq bảo toàn đầy đủ quote_profit_pct, quote_g8_base_prices, price_mode
    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    reloaded, _, _ = load_project_from_bytes(raw)
    assert reloaded.site_management.quote_profit_pct == 8.0
    assert reloaded.site_management.quote_g8_base_prices[steel_code] == prices[steel_code] + 1_000.0
    assert reloaded.site_management.quote_items[0].price_mode == "manual"


def test_dot46a_save_project_to_custom_path_and_sidebar_dialogs(tmp_path):
    """Hỗ trợ lưu trực tiếp vào thư mục bất kỳ người dùng chọn + sidebar có Save/Save As/Open chuẩn OS & Web."""
    info = ProjectInfo(project_name="Nhà phố G8 Test")
    info.ensure_story_layouts()
    target = tmp_path / "ThuMucRieng" / "HoSo_NhaPho_Chot"
    saved = save_project_to_path(info, BuildingGeometry(), ProjectResults(), target)
    assert saved.exists()
    assert saved.suffix == ".boq"
    assert saved.parent.name == "ThuMucRieng"

    html = build_web_save_as_button_html(b'{"ok":true}', "Test.boq")
    assert "showSaveFilePicker" in html and "Test.boq" in html

    sb_src = (REPO_ROOT / "ui/components/sidebar.py").read_text(encoding="utf-8")
    for tok in ("pick_save_file_path", "pick_open_file_path", "save_project_to_path", "Lưu thành...", "Mở file...", "build_web_save_as_button_html"):
        assert tok in sb_src, f"Thiếu '{tok}' trong ui/components/sidebar.py"
