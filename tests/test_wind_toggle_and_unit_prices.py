"""Unit tests cho:
1. Bỏ tick Kể đến tải trọng gió -> tự động loại bỏ toàn bộ tổ hợp gió (ULS-2..7, SLS-3, GIO_TRAI/PHAI) khỏi phân tích & tổng hợp nội lực.
2. Bảng đơn giá vật liệu chi tiết (gồm từng đường kính cốt thép Ø6..Ø25, mác BT, cỡ cọc, ván khuôn 4 nhóm, đào/đắp/vận chuyển) & tự động lưu mặc định JSON.
"""

import io
import openpyxl

from core.analysis.building_analysis import analyze_full_building
from core.boq import BOQSettings
from core.boq.bbs_cost_sync import (
    calc_structural_cost_estimate,
    export_cost_estimate_excel_bytes,
    get_default_unit_prices,
)
from core.boq.boq_aggregator import aggregate_project_boq
from core.boq.unit_price_store import (
    MASTER_UNIT_PRICE_CATALOG,
    load_saved_unit_price_book,
    reset_saved_unit_price_book,
    save_unit_price_book,
    update_saved_unit_prices,
)
from core.loads.load_combinations import WIND_COMBO_CODES, get_standard_combinations
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_get_standard_combinations_excludes_wind_when_disabled():
    c_on = get_standard_combinations(1.0, include_live_patterns=True, include_wind=True)
    c_off = get_standard_combinations(1.0, include_live_patterns=True, include_wind=False)

    codes_on = {c.code for c in c_on}
    codes_off = {c.code for c in c_off}

    for wc in WIND_COMBO_CODES:
        assert wc in codes_on
        assert wc not in codes_off

    assert "ULS-1" in codes_off
    assert "SLS-1" in codes_off
    assert "SLS-2" in codes_off
    for c in c_off:
        assert "GIO_TRAI" not in c.factors
        assert "GIO_PHAI" not in c.factors
        assert "GIO_TC" not in c.factors


def test_analyze_full_building_without_wind_removes_wind_from_all_envelopes():
    info = ProjectInfo()
    full_no_wind = analyze_full_building(info=info, include_wind=False, use_wall_layout=True)

    assert full_no_wind.frame_bundles
    wind_uls = {"ULS-2", "ULS-3", "ULS-4", "ULS-5", "ULS-6", "ULS-7"}
    for fb in full_no_wind.frame_bundles.values():
        assert set(fb.combo_solutions.keys()).isdisjoint(wind_uls)
        assert set(fb.combo_applied_loads.keys()).isdisjoint(wind_uls)
        assert "GIO_TRAI" not in fb.basic_load_cases
        assert "GIO_PHAI" not in fb.basic_load_cases
        assert fb.max_wind_drift_mm == 0.0

    for bm in full_no_wind.all_beam_envelopes:
        assert all(wc not in bm.governing_combo for wc in wind_uls)
    for col in full_no_wind.all_column_envelopes:
        assert all(wc not in col.governing_combo for wc in wind_uls)
    for sup in full_no_wind.all_support_envelopes:
        assert all(wc not in sup.governing_combo for wc in wind_uls)


def test_unit_price_store_auto_persist_and_reset(tmp_path):
    store_file = str(tmp_path / "default_unit_prices.json")

    book0, ts0 = load_saved_unit_price_book(store_path=store_file)
    assert ts0 is None
    assert len(book0) == len(MASTER_UNIT_PRICE_CATALOG)
    # Đủ toàn bộ 10 đường kính cốt thép chuẩn Ø6..Ø25
    for d in (6, 8, 10, 12, 14, 16, 18, 20, 22, 25):
        assert f"rebar_d{d}" in book0

    # Cập nhật đơn giá từng loại vật liệu & từng đường kính thép -> tự lưu vào file
    book1, ts1 = update_saved_unit_prices(
        {
            "rebar_d8": 25_100,
            "rebar_d16": 26_700,
            "rebar_d20": 27_900,
            "concrete_B25": 1_990_000,
            "formwork_beam_slab": 245_000,
        },
        store_path=store_file,
    )
    assert ts1 is not None
    assert book1["rebar_d8"]["unit_price_vnd"] == 25_100
    assert book1["rebar_d16"]["unit_price_vnd"] == 26_700
    assert book1["rebar_d20"]["unit_price_vnd"] == 27_900
    assert book1["concrete_B25"]["unit_price_vnd"] == 1_990_000

    # Reload từ đĩa phải giữ đúng đơn giá người dùng đã nhập
    book2, ts2 = load_saved_unit_price_book(store_path=store_file)
    assert ts2 == ts1
    assert book2["rebar_d8"]["unit_price_vnd"] == 25_100
    assert book2["rebar_d16"]["unit_price_vnd"] == 26_700
    assert book2["rebar_d20"]["unit_price_vnd"] == 27_900
    assert book2["concrete_B25"]["unit_price_vnd"] == 1_990_000
    assert book2["formwork_beam_slab"]["unit_price_vnd"] == 245_000

    # Reset về giá gốc tham chiếu
    book3, ts3 = reset_saved_unit_price_book(store_path=store_file)
    assert ts3 is not None
    assert book3["rebar_d16"]["unit_price_vnd"] == 23_800


def test_detailed_cost_estimate_per_rebar_diameter_and_excel_export(tmp_path):
    info = ProjectInfo()
    results = ProjectResults()
    report = aggregate_project_boq(info, results, BOQSettings())

    store_file = str(tmp_path / "prices.json")
    book, _ = update_saved_unit_prices(
        {"rebar_d8": 30_000, "rebar_d16": 35_000, "concrete_B25": 2_000_000},
        store_path=store_file,
    )

    prices = get_default_unit_prices(info, report=report, price_book=book)
    cost = calc_structural_cost_estimate(info, report, prices)

    row_by_k = {r["key"]: r for r in cost["rows"]}
    # Tổng khối lượng cốt thép trong bảng khái toán phải khớp 100% KPI BOQ
    rebar_cost_kg = round(sum(r["Khối lượng"] for r in cost["rows"] if r["key"].startswith("rebar_d")), 1)
    assert abs(rebar_cost_kg - float(report.kpi["total_rebar_gross_kg"])) <= 0.2

    # Tổng khối lượng ván khuôn 4 nhóm phải khớp 100% KPI BOQ
    fw_cost_m2 = round(sum(r["Khối lượng"] for r in cost["rows"] if r["key"].startswith("formwork_")), 2)
    assert abs(fw_cost_m2 - float(report.kpi["total_formwork_gross_m2"])) <= 0.05

    # Đơn giá riêng cho từng đường kính thép & mác BT được áp dụng chính xác
    assert row_by_k[f"concrete_{info.materials.concrete_grade}"]["Đơn giá (VNĐ)"] == 2_000_000
    if "rebar_d8" in row_by_k:
        assert row_by_k["rebar_d8"]["Đơn giá (VNĐ)"] == 30_000
    if "rebar_d16" in row_by_k:
        assert row_by_k["rebar_d16"]["Đơn giá (VNĐ)"] == 35_000

    # Xuất Excel gồm Sheet Khái toán + Sheet Bảng đơn giá vật liệu mặc định
    xlsx = export_cost_estimate_excel_bytes(info, cost, scenarios=None, price_book=book)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx))
    assert "1_KhaiToan_KetCau" in wb.sheetnames
    assert "2_BangDonGia_VatLieu" in wb.sheetnames
