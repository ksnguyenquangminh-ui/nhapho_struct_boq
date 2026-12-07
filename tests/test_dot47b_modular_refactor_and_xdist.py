"""Kiểm thử Đợt 47B (cập nhật Đợt 55) — Tách gọn sidebar.py, tương thích ngược facade & cấu hình chạy test song song."""

from __future__ import annotations

import ast
from pathlib import Path

from ui.components.sidebar import (
    STEPS,
    _compute_sigs_light,
    get_workflow_step_statuses,
    inject_click_to_activate_charts,
    render_scroll_to_top_if_needed,
    render_scroll_top_anchor,
    render_sidebar,
    request_scroll_to_top,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot47b_refactored_modules_exist_and_line_counts_reduced():
    """Các module điều hướng tách gọn tồn tại và sidebar.py dưới ngưỡng 900 dòng."""
    new_modules = [
        "ui/components/viewport_scroll.py",
        "ui/components/workflow_status.py",
    ]
    for rel in new_modules:
        p = REPO_ROOT / rel
        assert p.exists(), f"Thiếu module mới: {rel}"
        assert len(p.read_text(encoding="utf-8").splitlines()) >= 20

    sb_lines = len((REPO_ROOT / "ui/components/sidebar.py").read_text(encoding="utf-8").splitlines())
    assert sb_lines < 900, f"ui/components/sidebar.py vẫn quá dài ({sb_lines} dòng)"

    for fn in (
        request_scroll_to_top,
        render_scroll_top_anchor,
        render_scroll_to_top_if_needed,
        _compute_sigs_light,
        get_workflow_step_statuses,
        inject_click_to_activate_charts,
        render_sidebar,
    ):
        assert callable(fn)
    assert len(STEPS) == 6


def test_dot47b_new_modules_have_zero_unused_imports_and_xdist_files_ready():
    """Các module điều hướng sạch 100% import thừa và đã có cấu hình pytest-xdist chạy nhanh."""
    checked = [
        "ui/components/viewport_scroll.py",
        "ui/components/workflow_status.py",
        "ui/components/sidebar.py",
    ]
    for rel in checked:
        src = (REPO_ROOT / rel).read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src, filename=rel)
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | {
            n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)
        }
        for node in tree.body:
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                continue
            block = "\n".join(lines[node.lineno - 1 : (node.end_lineno or node.lineno)])
            if "noqa" in block:
                continue
            for a in node.names:
                bound = a.asname or a.name.split(".")[0]
                assert bound in used, f"Unused import '{bound}' trong {rel}:L{node.lineno}"

    dev_req = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    assert "pytest-xdist" in dev_req
    fast_ps1 = (REPO_ROOT / "scripts/run_tests_fast.ps1").read_text(encoding="utf-8")
    assert "-n $Workers" in fast_ps1 and "OPENBLAS_NUM_THREADS" in fast_ps1
