"""Kiểm thử Đợt 49A: Thư viện Định mức Chuẩn Công ty (BT Thương phẩm + Thủ công), Tìm kiếm không dấu, Diễn giải KL & Checklist 2 chế độ."""

from __future__ import annotations

from core.quote_company_library import (
    COMPANY_QUOTE_TEMPLATE_PACKS,
    build_items_from_template_selection,
    compute_norm_preview_unit_price,
    eval_qty_formula,
    get_template_packs_for_project_type,
    search_company_norms,
    toggle_concrete_norm_mode,
)
from core.quote_g8_engine import G8_RESOURCE_CATALOG, get_factory_g8_base_prices
from core.quote_norms_engine import CONSTRUCTION_NORM_CATALOG, NORM_BY_CODE, build_quote_item_from_norm
from models.site_management_model import QuoteLineItem, SiteManagementData


def test_dot49a_company_catalog_has_both_commercial_and_manual_concrete() -> None:
    """Thư viện Công ty có >= 75 định mức, đầy đủ Bê tông Thương phẩm & Trộn thủ công có giá gốc G8 hợp lệ."""
    assert len(CONSTRUCTION_NORM_CATALOG) >= 75
    for code in ("NG-BTC-LOT", "NG-BTC-M200", "NG-BTC-M250", "NG-BTC-COT", "NG-BTC-DS", "NG-BTP-B20", "NG-BTP-B225", "NG-BTP-B25"):
        assert code in NORM_BY_CODE

    sm = SiteManagementData()
    assert len(G8_RESOURCE_CATALOG) > 40
    prices = get_factory_g8_base_prices()
    assert all(v > 0 for v in prices.values())

    # Đơn giá sống của BT thủ công & BT thương phẩm đều > 1 triệu đ/m³
    for code in ("NG-BTC-DS", "NG-BTP-B225"):
        mat, lab, mac, tot = compute_norm_preview_unit_price(code, sm)
        assert mat > 0 and lab > 0 and tot > 1_000_000.0


def test_dot49a_smart_accent_insensitive_search_and_abbreviations() -> None:
    """Tìm kiếm không dấu, đa từ khóa & hiểu từ viết tắt thi công (bt, tc, tp, ct, wc...)."""
    res_btc = search_company_norms("bt cot tc")
    assert any(r["norm_code"] == "NG-BTC-COT" for r in res_btc)

    res_btp = search_company_norms("bt tp b25")
    assert any(r["norm_code"] == "NG-BTP-B25" for r in res_btp)

    res_reno = search_company_norms("nang nen", work_type="renovation")
    assert any(r["norm_code"] == "NG-SC-NANGNEN" for r in res_reno)


def test_dot49a_safe_qty_formula_evaluator() -> None:
    """Bộ tính Diễn giải KL tính đúng biểu thức toán học, hỗ trợ nhãn & chặn mã độc."""
    val, err = eval_qty_formula("Tường trục A: 2*(4.5+12)*3.4 - 3*1.2*2.2")
    assert err == ""
    assert abs((val or 0.0) - round(2 * (4.5 + 12) * 3.4 - 3 * 1.2 * 2.2, 3)) < 1e-6

    val2, err2 = eval_qty_formula("=4,5 x 3,2 [Tầng 1]")
    assert err2 == ""
    assert abs((val2 or 0.0) - 14.4) < 1e-6

    bad_val, bad_err = eval_qty_formula("__import__('os').system('dir')")
    assert bad_val is None and bad_err != ""


def test_dot49a_template_checklists_two_modes_and_concrete_swap() -> None:
    """Checklist 2 chế độ Xây mới / Cải tạo và đổi nhanh 1 chạm BT Thương phẩm <-> Thủ công."""
    packs_new = get_template_packs_for_project_type("Xây mới nhà phố")
    assert packs_new[0][1]["project_type"] == "Xây mới nhà phố"

    packs_reno = get_template_packs_for_project_type("Sửa chữa – Cải tạo")
    assert packs_reno[0][1]["project_type"] == "Sửa chữa – Cải tạo"

    sm = SiteManagementData()
    added = build_items_from_template_selection("new_rough", ["NG-BTP-B225", "AE.22213"], sm)
    assert len(added) == 2
    assert added[0].base_qty == 0.0
    assert added[0].unit_price_vnd > 1_000_000.0

    # Đổi 1 chạm từ Thương phẩm (NG-BTP-B225) -> Thủ công (NG-BTC-DS300) -> lại Thương phẩm (NG-BTP-B25)
    ok1, msg1 = toggle_concrete_norm_mode(added[0], sm)
    assert ok1 is True and added[0].norm_code == "NG-BTC-DS300"
    ok2, msg2 = toggle_concrete_norm_mode(added[0], sm)
    assert ok2 is True and added[0].norm_code == "NG-BTP-B25"

    # Kiểm tra serialization qty_formula
    q = QuoteLineItem(line_id="BG-99", item_name="Test", qty_formula="4*3.5", base_qty=14.0)
    q2 = QuoteLineItem.from_dict(q.__dict__)
    assert q2.qty_formula == "4*3.5"
