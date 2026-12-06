"""Kiểm thử Đợt 49B: Báo giá Đơn lẻ khởi đầu trống, Thanh Gõ Nhanh + @st.dialog, Bảng 2 chế độ + Diễn giải KL, Quản lý HM/THM, Soi ĐM tại chỗ & Xuất Word/Excel."""

from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from core.project_profile import WORKSPACE_BRANCH_SITE, sync_shared_profile_to_site_management
from core.quote_company_library import (
    build_items_from_template_selection,
    get_template_packs_for_project_type,
)
from exporters.site_docs_exporter import (
    export_quotation_word_bytes,
    export_site_management_excel_bytes,
)
from models.project_model import ProjectInfo
from ui.components.p7_quote_library_dialogs import (
    append_norms_with_quantities,
    apply_formula_and_row_edits,
    bulk_swap_concrete_mode,
    rename_or_add_floor_zone_group,
    reset_inline_norm_override,
    save_inline_norm_override,
)
from ui.pages.p7_site_management import _ensure_initial_templates

REPO_ROOT = Path(__file__).resolve().parent.parent
APP_FILE = REPO_ROOT / "app.py"


def _docx_text(raw_bytes: bytes) -> str:
    doc = Document(io.BytesIO(raw_bytes))
    chunks = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                chunks.append(cell.text)
    return "\n".join(chunks)


def test_dot49b_standalone_starts_empty_while_linked_auto_populates() -> None:
    """Nhánh Quản lý Đơn lẻ (standalone) khởi đầu trống hoàn toàn; chế độ linked (7 bước) vẫn tự sinh mẫu."""
    info_st = ProjectInfo(project_name="Cải tạo nhà 3 tầng", project_type="Sửa chữa – Cải tạo")
    info_st.site_management.mode = "standalone"
    sync_shared_profile_to_site_management(info_st, sync_scale=True)
    _ensure_initial_templates(info_st, boq_report=None)
    assert info_st.site_management.quote_items == []
    assert info_st.site_management.quote_project_type == "Sửa chữa – Cải tạo"

    # Xuất Word & Excel ở trạng thái trống không bị lỗi
    w_empty = export_quotation_word_bytes(info_st)
    x_empty = export_site_management_excel_bytes(info_st)
    assert len(w_empty) > 5_000
    assert len(x_empty) > 5_000

    # Chế độ linked (7 bước) vẫn tự sinh công tác khởi tạo
    info_lk = ProjectInfo(project_name="Nhà phố 4 tầng 7 bước")
    info_lk.site_management.mode = "linked"
    _ensure_initial_templates(info_lk, boq_report=None)
    assert len(info_lk.site_management.quote_items) > 0


def test_dot49b_multi_insert_formula_edits_hm_rename_inline_norm_and_concrete_swap() -> None:
    """Chèn nhiều định mức có Diễn giải KL, sửa 2 chế độ bảng, đổi tên HM, tùy biến định mức tại chỗ & đổi 1 chạm BT."""
    info = ProjectInfo(project_name="Nhà phố 49B")
    sm = info.site_management
    sm.mode = "standalone"

    created, warns = append_norms_with_quantities(
        sm,
        [
            {"norm_code": "NG-BTP-B225", "qty_formula": "5*12*0.12", "floor_zone": "HM 1 — Sàn Tầng 1"},
            {"norm_code": "AE.22213", "qty_formula": "2*(4.5+12)*3.4 - 3*1.2*2.2", "floor_zone": "HM 1 — Sàn Tầng 1"},
        ],
        num_stories=4,
    )
    assert warns == []
    assert len(created) == 2
    assert abs(created[0].base_qty - 7.2) < 1e-6
    assert abs(created[1].base_qty - 104.28) < 1e-6
    assert created[0].total_vnd > 0 and created[1].total_vnd > 0

    # Sửa trong chế độ Gọn 9 cột: đổi Diễn giải KL & đổi Đơn giá gộp -> tỷ lệ VL/NC/Máy khớp tổng đơn giá và chuyển Khoán tay
    wall_q = created[1]
    err = apply_formula_and_row_edits(
        wall_q,
        included=True,
        floor_zone="HM 1 — Sàn Tầng 1",
        item_name=wall_q.item_name,
        unit=wall_q.unit,
        qty_formula="2*(5+10)*3.2",
        base_qty=0.0,
        show_detail=False,
        merged_unit_price_vnd=450_000.0,
    )
    assert err is None
    assert abs(wall_q.base_qty - 96.0) < 1e-6
    assert wall_q.price_mode == "manual"
    assert abs(wall_q.effective_unit_price_vnd - 450_000.0) < 1.0

    # Đổi tên Hạng mục (HM / THM) hàng loạt
    n_ren = rename_or_add_floor_zone_group(sm, "HM 1 — Sàn Tầng 1", "HM 1 — Kết cấu & Xây Tầng 1")
    assert n_ren == 2
    assert all(q.floor_zone == "HM 1 — Kết cấu & Xây Tầng 1" for q in sm.quote_items)

    # Đổi 1 chạm toàn bộ Bê tông Thương phẩm -> Bê tông Trộn thủ công -> quay lại Thương phẩm
    n_sw1 = bulk_swap_concrete_mode(sm, "manual", num_stories=4)
    assert n_sw1 == 1
    assert sm.quote_items[0].norm_code.startswith("NG-BTC-")

    # Tùy biến định mức tại chỗ & khôi phục chuẩn Công ty
    orig_up = sm.quote_items[0].effective_unit_price_vnd
    from core.quote_g8_engine import get_effective_norm_resources

    res_list = get_effective_norm_resources(sm.quote_items[0].norm_code, sm=sm)
    tweaked = [dict(r, norm_qty=float(r["norm_qty"]) * 1.15) for r in res_list]
    save_inline_norm_override(sm, sm.quote_items[0].norm_code, tweaked, num_stories=4)
    assert sm.quote_items[0].effective_unit_price_vnd > orig_up

    reset_inline_norm_override(sm, sm.quote_items[0].norm_code, num_stories=4)
    assert abs(sm.quote_items[0].effective_unit_price_vnd - orig_up) < 10.0

    n_sw2 = bulk_swap_concrete_mode(sm, "commercial", num_stories=4)
    assert n_sw2 == 1
    assert sm.quote_items[0].norm_code.startswith("NG-BTP-")


def test_dot49b_word_and_excel_sync_qty_formula_and_live_excel_cells() -> None:
    """Word in kèm Diễn giải KL; Excel có cột 21 Diễn giải KL và công thức tính KL sống ở cột I (giữ nguyên A..T)."""
    info = ProjectInfo(project_name="Cải tạo WC & Bếp 49B", project_type="Sửa chữa – Cải tạo")
    sm = info.site_management
    sm.mode = "standalone"
    sync_shared_profile_to_site_management(info, sync_scale=True)

    reno_packs = get_template_packs_for_project_type("Sửa chữa – Cải tạo")
    pack_key, pack_spec = reno_packs[0]
    picked_codes = list(dict.fromkeys(code for _, code in pack_spec["items"]))[:2]
    added = build_items_from_template_selection(pack_key, picked_codes, sm)
    assert len(added) >= 2
    added[0].qty_formula = "2*(2.4+1.8)*2.6"
    added[0].base_qty = 21.84
    added[1].base_qty = 12.0

    # Word (cả chế độ tách VT/NC/Máy và chế độ gộp 1 cột Đơn giá) đều hiển thị Diễn giải KL
    sm.quote_show_split_in_export = True
    w_split = _docx_text(export_quotation_word_bytes(info))
    assert "Diễn giải KL: 2*(2.4+1.8)*2.6" in w_split

    sm.quote_show_split_in_export = False
    w_merged = _docx_text(export_quotation_word_bytes(info))
    assert "Diễn giải KL: 2*(2.4+1.8)*2.6" in w_merged

    # Excel có cột 21 = Diễn giải KL, cột I dòng có công thức viết công thức sống =ROUND((...)*S2,4)
    wb = load_workbook(io.BytesIO(export_site_management_excel_bytes(info)), data_only=False)
    ws2 = wb["2_BaoGia_Tho_HoanThien"]
    assert ws2.cell(1, 21).value == "Diễn giải KL"
    assert ws2["U2"].value == "2*(2.4+1.8)*2.6"
    assert str(ws2["I2"].value) == "=ROUND((2*(2.4+1.8)*2.6)*S2,4)"
    assert ws2["I3"].value == 12.0
    # Bảo toàn nguyên vẹn công thức G8 cốt lõi
    assert str(ws2["M2"].value) == "=J2+K2+L2"
    assert str(ws2["Q2"].value) == "=N2+O2+P2"


def test_dot49b_e2e_standalone_branch_boots_empty_with_quick_bar_and_dialogs() -> None:
    """E2E: Vào Nhánh Quản lý Đơn lẻ -> Bảng báo giá trống, hiển thị đủ Thanh Gõ Nhanh & nút mở 2 hộp thoại."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_site_btn_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_SITE
    assert at.session_state["project_info"].site_management.quote_items == []
    assert any(b.key == "p7_empty_open_tpl_0" for b in at.button)
    assert any(b.key == "p7_empty_open_lib_0" for b in at.button)
    assert any(t.key == "p7_quick_kw_0" for t in at.text_input)

    # Mo thuc te hop thoai Bo Bao gia Mau (Checklist)
    next(b for b in at.button if b.key == "p7_empty_open_tpl_0").click().run(timeout=90.0)
    assert not at.exception, f"Template dialog exception: {at.exception}"
    assert any(s.key == "p7_dlg_tpl_pack_0" for s in at.selectbox)
    next(b for b in at.button if b.key == "p7_dlg_tpl_close_0").click().run(timeout=90.0)
    assert not at.exception

    # Mo thuc te hop thoai Tra Dinh muc Cong ty
    next(b for b in at.button if b.key == "p7_empty_open_lib_0").click().run(timeout=90.0)
    assert not at.exception, f"Library dialog exception: {at.exception}"
    assert any(t.key == "p7_dlg_lib_kw_0" for t in at.text_input)
