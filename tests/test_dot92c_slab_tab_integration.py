"""Kiểm thử Đợt 92C: Tích hợp Tab Sàn toàn chiều rộng (Bảng gộp trên → Khung CAD Sàn giữa → Chốt/Sửa & Bảng chốt dưới)."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dot92c_slab_tab_layout_merged_table_cad_and_hygiene() -> None:
    sl_src = (ROOT / "ui/components/p1_slab_draw_panel.py").read_text(encoding="utf-8")
    iw_src = (ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")

    # 1. Tab Sàn chạy chế độ toàn chiều rộng trên-dưới
    assert 'elif active_sub == "slab":' in iw_src

    # 2. Gộp bảng sơ bộ bề dày vào bảng vẽ sàn phía trên (cả Tầng 1 và Tầng 2+) & tích hợp CAD + Chốt/Sửa + Bảng chốt dưới
    assert "🤖 Sơ bộ TCVN" in sl_src
    assert "render_struct_slab_cad_editor" in sl_src
    assert "btn_confirm_gslab_only_" in sl_src
    assert "btn_confirm_gslab_all_" in sl_src
    assert "btn_confirm_draw_slab_" in sl_src
    assert "btn_confirm_draw_slab_all_" in sl_src
    assert "btn_lock_slab_cad_" in sl_src
    assert "btn_unlock_slab_cad_" in sl_src
    assert "build_confirmed_story_slab_rows" in sl_src

    # 3. Đã bỏ form nhập tay lỗ mở cũ để vẽ trực tiếp trên CAD
    assert "btn_add_op_" not in sl_src

    # 4. Hygiene: mọi widget trong p1_slab_draw_panel.py đều có help= & không có unused top-level import
    tree = ast.parse(sl_src, filename="ui/components/p1_slab_draw_panel.py")
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại p1_slab_draw_panel.py:L{node.lineno} (st.{node.func.attr})"

    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' tại p1_slab_draw_panel.py:L{node.lineno}"
