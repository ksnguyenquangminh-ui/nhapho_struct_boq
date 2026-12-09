"""Kiểm thử Đợt 90C: Tích hợp Tab Cột toàn chiều rộng (Bảng gộp trên → Khung CAD giữa → Chốt/Sửa & Bảng chốt dưới)."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dot90c_column_tab_layout_merged_table_and_no_manual_planted_form() -> None:
    col_src = (ROOT / "ui/components/p1_col_draw_panel.py").read_text(encoding="utf-8")
    iw_src = (ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")

    # 1. Tab Cột chạy chế độ toàn chiều rộng trên-dưới
    assert 'elif active_sub == "col":' in iw_src

    # 2. Đã gộp bảng sơ bộ kích thước vào bảng vẽ cột phía trên & tích hợp Khung CAD + Chốt/Sửa + Bảng chốt dưới
    assert "🤖 Sơ bộ TCVN" in col_src
    assert "render_struct_column_cad_editor" in col_src
    assert "btn_confirm_draw_col_" in col_src
    assert "btn_confirm_draw_col_all_" in col_src
    assert "btn_lock_col_cad_" in col_src
    assert "btn_unlock_col_cad_" in col_src
    assert "build_confirmed_story_column_rows" in col_src

    # 3. Đã bỏ phần nhập tay Cột cấy / Dầm chuyển cũ bên dưới
    assert "pc_btn_add_" not in col_src
    assert "Thêm Cột cấy trên Dầm chuyển" not in col_src

    # 4. Hygiene: mọi widget trong p1_col_draw_panel.py đều có help= & không có unused top-level import
    tree = ast.parse(col_src, filename="ui/components/p1_col_draw_panel.py")
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại p1_col_draw_panel.py:L{node.lineno} (st.{node.func.attr})"

    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' tại p1_col_draw_panel.py:L{node.lineno}"
