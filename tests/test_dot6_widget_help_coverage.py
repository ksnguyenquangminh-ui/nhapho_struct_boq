"""Kiểm thử phủ 100% ghi chú help= hướng dẫn chọn theo TCVN trên toàn bộ widget nhập liệu Bước 1–6 (Đợt 6.3)."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INPUT_CALLS = {
    "number_input",
    "selectbox",
    "multiselect",
    "radio",
    "checkbox",
    "toggle",
    "slider",
    "select_slider",
    "text_input",
    "text_area",
    "date_input",
    "time_input",
}


def test_dot6_all_active_ui_input_widgets_have_help_tooltip() -> None:
    """100% widget nhập liệu trong ui/ phải có tham số help= giải thích rõ ràng."""
    missing = []
    total = 0
    for p in sorted((ROOT / "ui").rglob("*.py")):
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in INPUT_CALLS:
                total += 1
                help_kw = next((kw for kw in node.keywords if kw.arg == "help"), None)
                if help_kw is None:
                    missing.append(f"{p.relative_to(ROOT)}:{node.lineno} ({node.func.attr})")
                elif isinstance(help_kw.value, ast.Constant) and not str(help_kw.value.value or "").strip():
                    missing.append(f"{p.relative_to(ROOT)}:{node.lineno} (empty help=)")
    assert total >= 300
    assert not missing, f"Phát hiện {len(missing)} widget thiếu help=: {missing[:15]}"
