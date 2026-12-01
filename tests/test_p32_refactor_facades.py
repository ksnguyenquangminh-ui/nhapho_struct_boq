"""Kiểm thử hồi quy Đợt P3.2: Tách module model_3d_viewer, rebar_bbs_generator và word_report_exporter giữ facade 100%."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_p32_facade_and_submodule_line_budgets():
    facades = [
        "ui/components/model_3d_viewer.py",
        "core/rebar_bbs_generator.py",
        "exporters/word_report_exporter.py",
    ]
    submodules = [
        "ui/components/model_3d_primitives.py",
        "ui/components/model_3d_html.py",
        "core/rebar_bbs_substructure.py",
        "core/rebar_bbs_superstructure.py",
        "core/rebar_bbs_cutting_export.py",
        "exporters/word_report_primitives.py",
        "exporters/word_report_chapters.py",
    ]
    for rel in facades:
        p = ROOT / rel
        assert p.exists(), f"Missing facade: {rel}"
        n = len(p.read_text(encoding="utf-8").splitlines())
        assert n <= 520, f"Facade {rel} still too large: {n} lines"
    for rel in submodules:
        p = ROOT / rel
        assert p.exists(), f"Missing submodule: {rel}"
        n = len(p.read_text(encoding="utf-8").splitlines())
        assert n <= 1150, f"Submodule {rel} exceeds budget: {n} lines"


def test_p32_backward_compatible_exports_and_smoke():
    from core.rebar_bbs_cutting import optimize_rebar_cutting
    from core.rebar_bbs_generator import (
        export_bbs_cutting_excel_bytes,
        generate_project_bbs_items,
        plot_cutting_patterns_chart,
    )
    from exporters.word_report_exporter import (
        _clean_memo_to_plain_lines,
        export_analysis_audit_word_bytes,
        export_report_to_word_bytes,
    )
    from models.project_model import ProjectInfo
    from models.result_model import ProjectResults
    from ui.components.model_3d_viewer import (
        _build_scene_core,
        build_building_3d_model_with_catalog,
        build_interactive_3d_html,
        find_clicked_3d_element,
        plot_building_3d_model,
        render_building_3d_expander,
        render_building_3d_inline,
    )

    assert callable(render_building_3d_expander)
    assert callable(render_building_3d_inline)
    assert callable(export_analysis_audit_word_bytes)

    info = ProjectInfo()
    info.ensure_story_layouts()
    results = ProjectResults()

    # 1. Model 3D facade & primitives/HTML smoke
    fig, catalog, payload = _build_scene_core(info)
    assert len(catalog) > 0
    assert isinstance(payload, dict)
    fig2, catalog2 = build_building_3d_model_with_catalog(info)
    assert len(catalog2) == len(catalog)
    fig3 = plot_building_3d_model(info)
    assert len(fig3.data) > 0
    html = build_interactive_3d_html(fig2, catalog2, scene_payload=payload)
    assert "<canvas" in html or "THREE" in html
    hit = find_clicked_3d_element(catalog2, {"customdata": catalog2[0]["uid"]})
    assert hit is not None and hit["uid"] == catalog2[0]["uid"]

    # 2. BBS generator & cutting export smoke
    bbs_items = generate_project_bbs_items(info, results)
    assert isinstance(bbs_items, list)
    cut_res = optimize_rebar_cutting(bbs_items)
    excel_bytes = export_bbs_cutting_excel_bytes(info, bbs_items, cutting_result=cut_res)
    assert isinstance(excel_bytes, (bytes, bytearray)) and len(excel_bytes) > 500
    fig_cut = plot_cutting_patterns_chart([], "Ø16")
    assert fig_cut is not None

    # 3. Word report exporter facade & LaTeX cleaner smoke
    cleaned = _clean_memo_to_plain_lines(r"$$A_s = \frac{M}{0.9 \cdot R_s \cdot h_0}, \; \sqrt{a^2 + b^2}$$")
    assert cleaned and any("/" in ln and "√" in ln for ln in cleaned)
    docx_bytes = export_report_to_word_bytes(info, results)
    assert isinstance(docx_bytes, (bytes, bytearray)) and len(docx_bytes) > 1000
