"""Kiểm thử hồi quy Đợt 64: Bản vẽ Shop Drawing Chế tạo CNC (.dxf 3 tờ SH-01..SH-03) & 8 Bài toán Kiểm chuẩn Độ chính xác."""

from __future__ import annotations

import ast
import io
import zipfile
from pathlib import Path

import ezdxf
from streamlit.testing.v1 import AppTest

from core.steel.steel_accuracy_benchmark import run_full_accuracy_verification_suite
from exporters.steel_shop_drawing_dxf import (
    RHO_STEEL_KG_MM3,
    build_townhouse_shop_drawing_data,
    build_zamil_shop_drawing_data,
    export_townhouse_shop_drawing_dxf_bytes,
    export_zamil_shop_drawing_dxf_bytes,
)
from exporters.steel_townhouse_exporters import export_steel_townhouse_zip_bundle
from exporters.steel_zamil_exporters import export_zamil_zip_bundle
from models.project_model import ProjectInfo

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot64_accuracy_verification_suite_all_8_benchmarks_pass():
    """Tất cả 8 bài toán kiểm chuẩn giải tích độc lập (18 chỉ tiêu định lượng) phải đạt sai số dưới ngưỡng quy định."""
    rep = run_full_accuracy_verification_suite()
    assert rep["total_checks"] >= 16
    assert rep["all_passed"] is True, f"Các mục không đạt: {[r for r in rep['rows'] if not r['passed']]}"
    assert rep["max_rel_err_pct"] < 0.50


def test_dot64_shop_drawing_dxf_cnc_geometry_and_5file_zip():
    """Shop Drawing CNC (.dxf) có đủ 3 tờ SH-01..SH-03, phông Tahoma, lỗ tròn CNC hợp lệ & gói ZIP đủ 5 tệp."""
    info = ProjectInfo(project_name="Nhà Xưởng & Phố Thép 64", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")

    z_sd = build_zamil_shop_drawing_data(info)
    assert len(z_sd["plates"]) == 3 and len(z_sd["bom_rows"]) >= 9
    for p in z_sd["plates"]:
        assert p["spacing_ok"] is True
        assert abs(p["unit_wt_kg"] - round(p["L_mm"] * p["B_mm"] * p["t_mm"] * RHO_STEEL_KG_MM3, 2)) <= 0.02

    z_dxf_bytes = export_zamil_shop_drawing_dxf_bytes(info)
    z_doc = ezdxf.read(io.StringIO(z_dxf_bytes.decode("utf-8")))
    assert "VN_TAHOMA" in z_doc.styles
    z_msp = z_doc.modelspace()
    z_texts = " ".join(e.dxf.text for e in z_msp.query("TEXT"))
    assert "SH-01" in z_texts and "SH-02" in z_texts and "SH-03" in z_texts
    assert len(list(z_msp.query("CIRCLE"))) >= 20

    t_sd = build_townhouse_shop_drawing_data(info)
    assert len(t_sd["plates"]) == 4 and len(t_sd["bom_rows"]) >= 8
    for p in t_sd["plates"]:
        assert p["spacing_ok"] is True

    t_dxf_bytes = export_townhouse_shop_drawing_dxf_bytes(info)
    t_doc = ezdxf.read(io.StringIO(t_dxf_bytes.decode("utf-8")))
    assert "VN_TAHOMA" in t_doc.styles
    t_msp = t_doc.modelspace()
    t_texts = " ".join(e.dxf.text for e in t_msp.query("TEXT"))
    assert "SH-01" in t_texts and "SH-02" in t_texts and "SH-03" in t_texts
    assert len(list(t_msp.query("CIRCLE"))) >= 22

    for bundle in (export_zamil_zip_bundle(info), export_steel_townhouse_zip_bundle(info)):
        assert len(bundle["shop_dxf_bytes"]) > 10000
        with zipfile.ZipFile(io.BytesIO(bundle["zip_bytes"]), "r") as zf:
            names = zf.namelist()
            assert len(names) == 5
            assert any("ShopDrawing_CheTao_CNC" in n and n.endswith(".dxf") for n in names)


def test_dot64_e2e_step6_shop_drawing_preview_and_widget_help():
    """E2E: Bước 6 cả 2 nhánh Nhà Thép có expander xem trước tọa độ khoan lỗ CNC + nút tải Shop Drawing + 100% help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Shop Drawing" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_5_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Shop Drawing" in e.label for e in at.expander)

    widget_names = {"button", "download_button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step5_6.py", "ui/components/steel_townhouse_step5_6.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
