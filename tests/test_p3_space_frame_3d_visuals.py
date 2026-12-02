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


def test_space_frame_3d_slab_panel_live_load_purity_complementarity_and_solver_match() -> None:
    """Kiểm toán chất hoạt tải 3D theo ô sàn: không lẫn tĩnh tải, không lực nút âm, bù trừ 100% và khớp bộ giải FEM."""
    import math

    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    res3d = analyze_full_building_3d(
        info, finishing_layers=layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True
    )
    sf = res3d.space_frame_model
    blc = sf["basic_load_cases"]
    sols = sf["combo_solutions"]
    node_map = {n.id: n for n in sf["nodes"]}
    len_map = {
        m.id: math.sqrt(
            (node_map[m.node_j].x_m - node_map[m.node_i].x_m) ** 2
            + (node_map[m.node_j].y_m - node_map[m.node_i].y_m) ** 2
            + (node_map[m.node_j].z_m - node_map[m.node_i].z_m) ** 2
        )
        for m in sf["members"]
        if m.member_type == "beam"
    }

    def _case_total_fz(case_key: str) -> float:
        c = blc[case_key]
        w_sum = sum(float(v) * len_map.get(mid, 0.0) for mid, v in (c.get("udls") or {}).items())
        p_sum = sum(float(pv) for plist in (c.get("points") or {}).values() for _, pv in plist)
        n_sum = sum(-float(vec[2]) for vec in (c.get("nodal") or {}).values())
        return w_sum + p_sum + n_sum

    # 1. Không có lực nút nhổ hướng lên trên bất kỳ trường hợp hoạt tải nào
    for k in ("HT", "HT_CACH_NHIP_LE", "HT_CACH_NHIP_CHAN", "HT_BAN_CO_1", "HT_BAN_CO_2", "HT_CACH_TANG_LE", "HT_CACH_TANG_CHAN", "HT_KE_GOI"):
        assert len(blc[k].get("active_panels") or []) > 0
        for nid, vec in (blc[k].get("nodal") or {}).items():
            assert float(vec[2]) <= 1e-6, f"Phát hiện lực nút nhổ hướng lên ở {k} nút {nid}: Fz={vec[2]}"

    # 2. Tỷ số HT / HT_STD == 1.30 (sạch 100% hoạt tải, không lẫn tĩnh tải)
    tot_ht = _case_total_fz("HT")
    tot_ht_std = _case_total_fz("HT_STD")
    assert math.isclose(tot_ht / max(tot_ht_std, 1e-6), 1.30, rel_tol=1e-2)

    # 3. Tính bù trừ chính xác trên từng thanh dầm: (Lẻ + Chẵn == Toàn phần), (Bàn cờ 1 + 2 == Toàn phần), (Tầng lẻ + chẵn == Toàn phần)
    for k1, k2 in (("HT_CACH_NHIP_LE", "HT_CACH_NHIP_CHAN"), ("HT_BAN_CO_1", "HT_BAN_CO_2"), ("HT_CACH_TANG_LE", "HT_CACH_TANG_CHAN")):
        for mid in len_map:
            v_sum = float(blc[k1]["udls"].get(mid, 0.0)) + float(blc[k2]["udls"].get(mid, 0.0))
            v_full = float(blc["HT"]["udls"].get(mid, 0.0))
            assert math.isclose(v_sum, v_full, abs_tol=1e-3), f"{k1}+{k2} != HT tại {mid}: {v_sum} vs {v_full}"

    # 4. Sơ đồ hiển thị khớp 100% với phản lực đáy của bộ giải FEM 3D
    tot_tt = _case_total_fz("TT")
    for c_code, ht_key in (
        ("ULS-1", "HT"),
        ("ULS-1a", "HT_CACH_NHIP_LE"),
        ("ULS-1b", "HT_CACH_NHIP_CHAN"),
        ("ULS-1c", "HT_BAN_CO_1"),
        ("ULS-1d", "HT_BAN_CO_2"),
        ("ULS-1e", "HT_CACH_TANG_LE"),
        ("ULS-1f", "HT_CACH_TANG_CHAN"),
        ("ULS-1g", "HT_KE_GOI"),
    ):
        expected_rz = tot_tt + _case_total_fz(ht_key)
        actual_rz = float(sols[c_code].total_base_Rz_kN)
        assert math.isclose(actual_rz, expected_rz, abs_tol=0.15), f"Lệch Sơ đồ vs FEM tại {c_code}: {actual_rz} vs {expected_rz}"

    # 5. Đồ họa 3D vẽ được cả ô sàn Mesh3d & tải dầm cho mẫu bàn cờ / cách nhịp
    fig_bc1 = plot_space_frame_load_3d(info, sf, load_case="HT_BAN_CO_1", dark_bg=True)
    assert any(tr.type == "mesh3d" for tr in fig_bc1.data)

