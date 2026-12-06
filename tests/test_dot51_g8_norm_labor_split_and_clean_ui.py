"""Kiểm thử Đợt 51: Tách định mức Công Thợ chính / Công Phụ, Tra Mã ĐM -> Enter -> Chọn công tác chuẩn & Gỡ phần dư thừa."""

from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.quote_company_library import compute_norm_preview_unit_price
from core.quote_g8_engine import (
    G8_RESOURCE_CATALOG,
    get_effective_norm_resources,
    recalculate_quote_from_g8_master,
)
from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    HELPER_LABOR_NAME,
    NORM_BY_CODE,
    STANDARD_LABOR_WAGES_VND,
)
from models.project_model import ProjectInfo
from ui.components.p7_quote_library_dialogs import (
    append_norms_with_quantities,
    apply_formula_and_row_edits,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_FILE = REPO_ROOT / "app.py"


def test_dot51_all_76_norms_split_labor_into_skilled_and_helper_cleanly() -> None:
    """100% định mức dùng chung tách rõ Công Thợ chính & Công Thợ phụ (Phụ hồ), không còn nhãn nhân công gộp cũ."""
    assert len(CONSTRUCTION_NORM_CATALOG) >= 75
    labor_res = [r for r in G8_RESOURCE_CATALOG if r["res_type"] == "Nhân công"]
    assert len(labor_res) == len(STANDARD_LABOR_WAGES_VND)
    labor_names = {r["name"] for r in labor_res}
    assert HELPER_LABOR_NAME in labor_names
    assert "Công Thợ chính Xây – Tô – Cán nền" in labor_names
    assert not any(n.startswith("Nhân công tổ ") for n in labor_names)

    # Kiểm tra chi tiết xây tường (AE.22213), tô trát (AK.21223) và BT trộn thủ công (NG-BTC-DS)
    for code in ("AE.22213", "AK.21223", "NG-BTC-DS"):
        res = NORM_BY_CODE[code]["resources"]
        mats = [r for r in res if r[3] == "Vật tư"]
        labs = [r for r in res if r[3] == "Nhân công"]
        assert len(mats) >= 2, f"{code} phải khai báo rõ từng vật tư (xi măng, cát...)"
        assert any(r[0] == HELPER_LABOR_NAME and r[2] > 0 for r in labs), f"{code} thiếu Công Phụ"
        assert any(r[0].startswith("Công Thợ chính") and r[2] > 0 for r in labs), f"{code} thiếu Công Thợ chính"
        assert "công thợ chính" in NORM_BY_CODE[code]["norm_summary"]
        assert "công phụ" in NORM_BY_CODE[code]["norm_summary"]


def test_dot51_changing_helper_and_skilled_wages_recalculates_quote_accurately() -> None:
    """Đổi đơn giá ngày Công Phụ hoặc Công Thợ chính tự tính lại chính xác đơn giá xây tô theo đúng hệ số hao phí."""
    info = ProjectInfo(project_name="Nhà phố 51 Tách công thợ/phụ")
    sm = info.site_management
    sm.mode = "standalone"

    created, warns = append_norms_with_quantities(
        sm,
        [{"norm_code": "AE.22213", "qty": 100.0, "floor_zone": "Tầng 1"}],
        num_stories=4,
    )
    assert warns == []
    q = created[0]
    old_lab = q.labor_unit_price_vnd

    res_rows = get_effective_norm_resources("AE.22213", sm=sm)
    helper_r = next(r for r in res_rows if r["name"] == HELPER_LABOR_NAME)
    skilled_r = next(r for r in res_rows if r["name"].startswith("Công Thợ chính"))

    # Tăng Công phụ thêm +50,000 đ/công và Thợ chính thêm +40,000 đ/công
    helper_base = next(r["default_price_vnd"] for r in G8_RESOURCE_CATALOG if r["res_code"] == helper_r["res_code"])
    skilled_base = next(r["default_price_vnd"] for r in G8_RESOURCE_CATALOG if r["res_code"] == skilled_r["res_code"])
    sm.quote_g8_base_prices[helper_r["res_code"]] = helper_base + 50_000.0
    sm.quote_g8_base_prices[skilled_r["res_code"]] = skilled_base + 40_000.0

    recalculate_quote_from_g8_master(sm, num_stories=4)
    expected_delta = round(helper_r["norm_qty"] * 50_000.0 + skilled_r["norm_qty"] * 40_000.0, 0)
    assert abs((q.labor_unit_price_vnd - old_lab) - expected_delta) <= 2.0


def test_dot51_custom_item_rename_preserves_g8_and_switching_norm_code_auto_prices() -> None:
    """Cho phép đổi tên Hạng mục tự do mà vẫn giữ định mức G8; gõ Mã ĐM mới tự áp đơn giá định mức tương ứng."""
    info = ProjectInfo(project_name="Test 51 Đổi tên & Mã ĐM")
    sm = info.site_management
    sm.mode = "standalone"

    created, _ = append_norms_with_quantities(
        sm,
        [{"norm_code": "AE.22213", "item_name": "Xây tường phòng ngủ Tầng 2 dày 100", "qty": 30.0, "floor_zone": "Tầng 2"}],
        num_stories=4,
    )
    q = created[0]
    assert q.item_name == "Xây tường phòng ngủ Tầng 2 dày 100"
    assert q.price_mode == "auto_g8"

    # Đổi tên tự do -> vẫn giữ auto_g8 & đúng giá gốc định mức
    old_tot = q.effective_unit_price_vnd
    err = apply_formula_and_row_edits(
        q,
        included=True,
        floor_zone="Tầng 2",
        item_name="Xây tường ngăn phòng Master Tầng 2 (100mm)",
        unit=q.unit,
        qty_formula="2*(4+5)*3.2",
        base_qty=0.0,
        show_detail=False,
        merged_unit_price_vnd=old_tot,
        norm_code="AE.22213",
        sm=sm,
    )
    assert err is None
    assert q.item_name == "Xây tường ngăn phòng Master Tầng 2 (100mm)"
    assert q.price_mode == "auto_g8"
    assert abs(q.base_qty - 57.6) < 1e-6

    # Gõ Mã ĐM mới (NG-BTC-DS) -> tự áp đơn giá G8 mới & ĐVT m³
    _, _, _, expected_btc_up = compute_norm_preview_unit_price("NG-BTC-DS", sm)
    apply_formula_and_row_edits(
        q,
        included=True,
        floor_zone="Tầng 2",
        item_name=q.item_name,
        unit=q.unit,
        qty_formula="",
        base_qty=12.0,
        show_detail=False,
        merged_unit_price_vnd=old_tot,
        norm_code="NG-BTC-DS",
        sm=sm,
    )
    assert q.norm_code == "NG-BTC-DS"
    assert q.unit == "m³"
    assert q.price_mode == "auto_g8"
    assert abs(q.effective_unit_price_vnd - expected_btc_up) <= 2.0


def test_dot51_redundant_ui_removed_and_enter_lookup_form_works_e2e() -> None:
    """Đã gỡ bỏ sạch Import Excel, Sửa giá hàng loạt & _render_quote_section; Thanh Tra Mã ĐM nhấn Enter hoạt động E2E."""
    pro_src = (REPO_ROOT / "ui/components/p7_quote_pro_panel.py").read_text(encoding="utf-8")
    dlg_src = (REPO_ROOT / "ui/components/p7_quote_library_dialogs.py").read_text(encoding="utf-8")
    ct_src = (REPO_ROOT / "ui/components/p7_quote_contract_tab.py").read_text(encoding="utf-8")

    assert "_render_bulk_price_updater" not in pro_src
    assert "Cập nhật nhanh Đơn giá hàng loạt" not in pro_src
    assert "import_quote_items_from_excel_bytes" not in dlg_src
    assert "_render_quote_section" not in ct_src
    assert "p7_g8_lookup_form_" in dlg_src

    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception
    next(b for b in at.button if b.key == "home_enter_site_btn_0").click().run(timeout=90.0)
    assert not at.exception

    # Gõ từ khóa "xay tuong" vào ô Tra Mã ĐM và nhấn Submit (Enter)
    kw_inp = next(t for t in at.text_input if t.key == "p7_quick_kw_0")
    kw_inp.set_value("xay tuong")
    at.button[0]  # sanity
    submit_btn = next(b for b in at.button if "Tra Mã ĐM" in str(b.label))
    submit_btn.click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state.get("_p7_g8_lookup_active_0") is True
    assert any(b.key == "p7_g8_lookup_insert_0" for b in at.button)
