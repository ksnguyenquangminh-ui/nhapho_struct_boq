"""Kiểm thử Đợt 91C: Tích hợp Tab Dầm toàn chiều rộng (Bảng gộp trên → Khung CAD Dầm giữa → Chốt/Sửa & Bảng chốt dưới)."""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dot91c_beam_tab_layout_merged_table_cad_and_hygiene() -> None:
    bm_src = (ROOT / "ui/components/p1_beam_draw_panel.py").read_text(encoding="utf-8")
    iw_src = (ROOT / "ui/components/p1_input_workspace.py").read_text(encoding="utf-8")

    # 1. Tab Dầm chạy chế độ toàn chiều rộng trên-dưới
    assert 'elif active_sub == "beam":' in iw_src

    # 2. Đã gộp bảng sơ bộ kích thước vào bảng vẽ dầm phía trên & tích hợp Khung CAD + Chốt/Sửa + Bảng chốt dưới
    assert "🤖 Sơ bộ TCVN" in bm_src
    assert "render_struct_beam_cad_editor" in bm_src
    assert "btn_confirm_draw_beam_" in bm_src
    assert "btn_confirm_draw_beam_all_" in bm_src
    assert "btn_lock_beam_cad_" in bm_src
    assert "btn_unlock_beam_cad_" in bm_src
    assert "build_confirmed_story_beam_rows" in bm_src

    # 3. Đã thay form nhập tay dầm phụ cũ bằng vẽ trực tiếp trên CAD
    assert "btn_add_dp_" not in bm_src

    # 4. Hygiene: mọi widget trong p1_beam_draw_panel.py đều có help= & không có unused top-level import
    tree = ast.parse(bm_src, filename="ui/components/p1_beam_draw_panel.py")
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại p1_beam_draw_panel.py:L{node.lineno} (st.{node.func.attr})"

    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' tại p1_beam_draw_panel.py:L{node.lineno}"
