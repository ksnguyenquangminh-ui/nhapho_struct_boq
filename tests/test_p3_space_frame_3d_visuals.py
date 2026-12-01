"""Kiểm thử mô hình sơ đồ tính 3D, sơ đồ truyền tải 3D, bảng tổ hợp 3D & biểu đồ nội lực M-Q-N-T 3D."""

from __future__ import annotations

from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from utils.plotting_3d_frame import (
    build_preview_space_frame_geometry,
    plot_space_frame_diagram_3d,
    plot_space_frame_geometry_3d,
    plot_space_frame_load_3d,
)


def test_space_frame_3d_geometry_loads_combos_and_mqnt_diagrams() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    # 1. Xem trước sơ đồ tính 3D trước khi giải
    pv = build_preview_space_frame_geometry(info, rigid_diaphragm=True)
    fig_pv = plot_space_frame_geometry_3d(info, pv, dark_bg=True)
    assert len(fig_pv.data) >= 4

    # 2. Giải 3D toàn nhà & kiểm tra space_frame_model đầy đủ
    res3d = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True)
    sf = res3d.space_frame_model
    assert sf and len(sf["nodes"]) > 0 and len(sf["members"]) > 0
    assert {
        "TT", "HT", "HT_CACH_NHIP_LE", "HT_CACH_NHIP_CHAN",
        "HT_BAN_CO_1", "HT_BAN_CO_2", "HT_CACH_TANG_LE", "HT_CACH_TANG_CHAN",
        "HT_KE_GOI", "ULS-1", "GIO_X+", "GIO_Y+",
    }.issubset(set(sf["basic_load_cases"].keys()))
    assert {"ULS-1a", "ULS-1b", "ULS-1c", "ULS-1d", "ULS-1e", "ULS-1f", "ULS-1g"}.issubset(set(sf["uls_combo_codes"]))
    assert len(sf["combo_table"]) >= 16
    assert all(float(r["eq_err_kN"]) <= 0.5 for r in sf["combo_table"])

    # 3. Sơ đồ tính 3D & Sơ đồ truyền tải 3D cho từng loại tải
    fig_geom = plot_space_frame_geometry_3d(info, sf, dark_bg=True)
    assert len(fig_geom.data) >= 5
    for lc in ("TT", "HT", "ULS-1", "GIO_X+", "GIO_Y+"):
        fig_ld = plot_space_frame_load_3d(info, sf, load_case=lc, dark_bg=True)
        assert len(fig_ld.data) >= 2

    # 4. Biểu đồ nội lực 3D (M, V, N, T) cho cả BAO và tổ hợp riêng + lọc theo trục/tầng
    for dtype in ("M", "V", "N", "T"):
        fig_env, rows_env = plot_space_frame_diagram_3d(info, sf, combo_code="BAO", diagram_type=dtype, scope_filter="Toàn nhà 3D")
        assert len(fig_env.data) >= 3
        assert len(rows_env) == len(sf["members"])

    fig_c, rows_c = plot_space_frame_diagram_3d(
        info, sf, combo_code="ULS-4X", diagram_type="M", scope_filter=f"Khung X — Trục {info.grid.y_labels[0]}"
    )
    assert len(fig_c.data) >= 2
    assert 0 < len(rows_c) < len(sf["members"])
