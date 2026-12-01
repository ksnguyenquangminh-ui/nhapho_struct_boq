"""Kiểm thử hồi quy Đợt P3.3: Tách module load_transfer và beam_analysis giữ facade 100%."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_p33_facade_and_submodule_line_budgets():
    facades = [
        "core/analysis/load_transfer.py",
        "core/analysis/beam_analysis.py",
    ]
    submodules = [
        "core/analysis/load_transfer_geometry.py",
        "core/analysis/load_transfer_story_pass.py",
        "core/analysis/load_transfer_rollup.py",
        "core/analysis/frame_loads_helper.py",
        "core/analysis/frame_assembly_helper.py",
        "core/analysis/frame_envelopes_helper.py",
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


def test_p33_backward_compatible_exports_and_smoke():
    from core.analysis.beam_analysis import (
        BeamEnvelope,
        ColumnEnvelope,
        FrameAnalysisBundle,
        FrameBuildConfig,
        StoryDriftCheck,
        SupportReactionEnvelope,
        _merge_member_point_loads,
        _rebalance_non_negative_nodal,
        _rect_overlap_area as ba_rect_overlap,
        _split_slab_load_to_beam_and_col,
        analyze_townhouse_frame,
    )
    from core.analysis.load_transfer import (
        BeamLoadTransferItem,
        BuildingLoadTransferReport,
        ColumnBaseLoad,
        ColumnStoryTransferItem,
        FoundationTransferItem,
        SlabLoadTransferItem,
        _rect_overlap_area as lt_rect_overlap,
        _split_stairwell_region,
        build_bay_subpanels,
        build_full_load_transfer_report,
        classify_and_split_panel,
        compute_all_column_base_loads,
        ensure_layouts_preserving_walls,
        split_rect_panel_areas,
    )
    from models.project_model import ProjectInfo

    assert callable(split_rect_panel_areas)
    assert callable(classify_and_split_panel)
    assert callable(_split_stairwell_region)
    assert callable(build_bay_subpanels)
    assert callable(_merge_member_point_loads)
    assert callable(_rebalance_non_negative_nodal)
    assert callable(_split_slab_load_to_beam_and_col)
    assert abs(lt_rect_overlap(0.0, 0.0, 2.0, 2.0, 1.0, 1.0, 3.0, 3.0) - 1.0) < 1e-9
    assert abs(ba_rect_overlap(0.0, 0.0, 2.0, 2.0, 1.0, 1.0, 3.0, 3.0) - 1.0) < 1e-9

    info = ProjectInfo()
    ensure_layouts_preserving_walls(info)

    # 1. Load transfer 4-level facade & conservation smoke
    lt_rep = build_full_load_transfer_report(info)
    assert isinstance(lt_rep, BuildingLoadTransferReport)
    lt_dict = lt_rep.to_dict()
    assert isinstance(lt_dict, dict) and len(lt_dict) > 0
    for cls_expected in (
        SlabLoadTransferItem,
        BeamLoadTransferItem,
        ColumnStoryTransferItem,
        FoundationTransferItem,
    ):
        assert any(
            isinstance(v, list) and v and isinstance(v[0], cls_expected)
            for v in vars(lt_rep).values()
        ), f"Missing populated list of {cls_expected.__name__} in BuildingLoadTransferReport"

    base_loads = compute_all_column_base_loads(info)
    assert base_loads and isinstance(base_loads[0], ColumnBaseLoad)
    assert isinstance(base_loads[0].to_dict(), dict)

    # 2. 2D FEM frame analysis facade smoke
    cfg = FrameBuildConfig(direction="X", axis_index=0)
    bundle = analyze_townhouse_frame(info, cfg, lt_report=lt_rep)
    assert isinstance(bundle, FrameAnalysisBundle)
    for cls_expected in (
        BeamEnvelope,
        ColumnEnvelope,
        StoryDriftCheck,
        SupportReactionEnvelope,
    ):
        assert any(
            isinstance(v, list) and v and isinstance(v[0], cls_expected)
            for v in vars(bundle).values()
        ), f"Missing populated list of {cls_expected.__name__} in FrameAnalysisBundle"
