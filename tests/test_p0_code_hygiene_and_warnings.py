"""Kiểm thử hồi quy P0.1 & P0.2: khử UTF-8 BOM, khử except...pass im lặng và cảnh báo xuất Word."""

import ast
import inspect
import io
import logging
import os
from pathlib import Path

from docx import Document

from core.boq import unit_price_store
from exporters import word_report_exporter
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

REPO_ROOT = Path(__file__).resolve().parent.parent
EXCLUDE_DIRS = {"_archive_backups", "venv", ".venv", ".git", "__pycache__", ".pytest_cache"}


def _iter_repo_py_files():
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in sorted(filenames):
            if fn.endswith(".py") and not fn.startswith("_tmp_"):
                p = Path(dirpath) / fn
                yield p.relative_to(REPO_ROOT).as_posix(), p


def _is_silent_pass(body) -> bool:
    meaningful = [
        stmt
        for stmt in body
        if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str))
    ]
    return len(meaningful) == 1 and isinstance(meaningful[0], ast.Pass)


def test_zero_utf8_bom_across_repository():
    bom_files = []
    for rel, p in _iter_repo_py_files():
        raw = p.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            bom_files.append(rel)
        # Kiểm tra parse trực tiếp bằng utf-8 thuần (không utf-8-sig)
        ast.parse(raw.decode("utf-8"), filename=rel)
    assert bom_files == [], f"Phát hiện file dính UTF-8 BOM: {bom_files}"


def test_zero_silent_except_pass_in_production():
    hits = []
    for rel, p in _iter_repo_py_files():
        if rel.startswith("tests/"):
            continue
        tree = ast.parse(p.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                for h in node.handlers:
                    if _is_silent_pass(h.body):
                        hits.append(f"{rel}:L{h.lineno}")
    assert hits == [], f"Phát hiện khối except...pass im lặng trong mã sản phẩm: {hits}"


def test_word_report_exporter_surfaces_warnings_on_figure_failure(monkeypatch, caplog):
    def _boom(_info):
        raise RuntimeError("synthetic figure render error")

    monkeypatch.setattr(word_report_exporter, "render_structural_plan_png", _boom)

    info = ProjectInfo()
    results = ProjectResults()
    warnings_list: list[str] = []

    with caplog.at_level(logging.WARNING, logger="exporters.word_report_exporter"):
        docx_bytes = word_report_exporter.export_report_to_word_bytes(
            info,
            results,
            warnings_out=warnings_list,
        )

    assert isinstance(docx_bytes, (bytes, bytearray)) and len(docx_bytes) > 1000
    assert any("Hình 1.1" in w and "synthetic figure render error" in w for w in warnings_list)
    assert any("Hình 1.1" in rec.message for rec in caplog.records)

    doc = Document(io.BytesIO(docx_bytes))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "[Cảnh báo xuất hồ sơ]" in full_text
    assert "Hình 1.1" in full_text


def test_unit_price_store_logs_warning_on_corrupt_json(tmp_path, caplog):
    bad_json = tmp_path / "broken_prices.json"
    bad_json.write_text("{not valid json!!!", encoding="utf-8")

    sig = inspect.signature(unit_price_store.load_saved_unit_price_book)
    with caplog.at_level(logging.WARNING, logger="core.boq.unit_price_store"):
        if "path" in sig.parameters:
            book, updated_at = unit_price_store.load_saved_unit_price_book(path=str(bad_json))
        else:
            book, updated_at = unit_price_store.load_saved_unit_price_book(str(bad_json))

    assert isinstance(book, dict) and len(book) > 0
    assert updated_at is None
    assert any("Không thể đọc file đơn giá" in rec.message for rec in caplog.records)
