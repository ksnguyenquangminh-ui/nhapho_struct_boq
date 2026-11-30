"""Kiem thu hop nhat parser cot thep vao core.design.rebar_user_check va loai bo rebar_verifier."""

import importlib.util

from core import bbs_builder
from core.design.rebar_user_check import (
    parse_bars_label,
    parse_mesh_label,
    parse_stirrup_label,
)


def test_rebar_verifier_removed_and_bbs_uses_rebar_user_check():
    assert importlib.util.find_spec("core.design.rebar_verifier") is None
    assert bbs_builder.parse_bars_label is parse_bars_label
    assert bbs_builder.parse_mesh_label is parse_mesh_label
    assert bbs_builder.parse_stirrup_label is parse_stirrup_label


def test_parse_bars_mesh_stirrup_labels():
    assert parse_bars_label("2Ø16 + 2Ø18") == (2, 16, 2, 18)
    assert parse_bars_label("4Φ20") == (4, 20, 0, 0)
    assert parse_bars_label("3d14+1D12") == (3, 14, 1, 12)
    assert parse_bars_label("", default_n=3, default_d=18) == (3, 18, 0, 0)

    assert parse_mesh_label("Ø10a150") == (10, 150)
    assert parse_mesh_label("d12@200") == (12, 200)

    assert parse_stirrup_label("Ø8a100/200") == (8, 100, 200)
    assert parse_stirrup_label("Ø6a150") == (6, 150, 150)
