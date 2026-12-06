"""Kiểm thử Đợt 44B — Giao diện Báo giá Chuyên nghiệp (tách VT/NC/Máy, Định mức, Báo giá m² & Cải tạo)."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot44b_quote_pro_panel_wiring_and_sections():
    pro_src = (REPO_ROOT / "ui/components/p7_quote_pro_panel.py").read_text(encoding="utf-8")
    tab_src = (REPO_ROOT / "ui/components/p7_quote_contract_tab.py").read_text(encoding="utf-8")

    assert "render_professional_quote_panel(" in tab_src
    for tok in (
        "p7_q_ptype_",
        "p7_q_pmethod_",
        "p7_q_init_newbuild_",
        "p7_q_init_reno_",
        "ĐG Vật tư",
        "ĐG Nhân công",
        "ĐG Máy",
        "A2. Báo giá theo m² xây dựng",
        "A3. Tổng hợp Định mức Vật tư & Ngày công",
        "p7_q_ov_",
        "p7_q_cont_",
        "p7_q_sync_to_ct_",
    ):
        assert tok in pro_src, f"Thiếu thành phần '{tok}' trong p7_quote_pro_panel.py"


def test_dot44b_quote_pro_panel_has_zero_unused_top_imports():
    rel = "ui/components/p7_quote_pro_panel.py"
    src = (REPO_ROOT / rel).read_text(encoding="utf-8")
    tree = ast.parse(src, filename=rel)
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
    }
    for node in tree.body:
        if not isinstance(node, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            continue
        for a in node.names:
            bound = a.asname or a.name.split(".")[0]
            assert bound in used, f"Unused import '{bound}' trong {rel}:L{node.lineno}"
