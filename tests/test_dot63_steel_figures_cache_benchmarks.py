"""Kiểm thử hồi quy Đợt 63:
1. Đối chuẩn độc lập lời giải FEM 3D với công thức giải tích / SAP2000 & ETABS (sai số < 1%).
2. Nhúng ảnh PNG biểu đồ 2D–3D & sơ đồ D/C vào cả Thuyết minh Word 12pt (.docx) và PDF A4 (.pdf).
3. Kiểm chứng tốc độ Cache @st.cache_data cho FEM 2D & Không gian 3D Nhà Thép.
"""

from __future__ import annotations

import io
import math
import time

import docx

from core.analysis.space_frame_solver_3d import FrameNode3D
from core.steel.steel_cache import get_cached_townhouse_analysis, get_cached_zamil_analysis
from core.steel.steel_space_frame_3d import (
    SteelMember3D,
    solve_steel_space_frame_3d_batch,
    solve_tension_only_3d_combo,
)
from exporters.steel_pdf_exporter import export_steel_townhouse_pdf_bytes, export_zamil_pdf_bytes
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from exporters.steel_zamil_exporters import export_zamil_word_bytes
from models.project_model import ProjectInfo


def test_dot63_benchmark_sap2000_2hinged_portal_frame_exact():
    """Đối chuẩn SAP2000 / Kleinlogel: Khung cổng 2 khớp (L=12m, H=6m) chịu tải đứng đều q=20 kN/m & tải ngang P=40 kN."""
    L, H, q, P = 12.0, 6.0, 20.0, 40.0
    E_MPa = 200000.0
    A, Iy, Iz, J = 1.0, 1.0e-3, 1.0e-3, 1.0e-3
    pin = (True, True, True, False, False, False)

    nodes = [
        FrameNode3D(0, 0.0, 0.0, 0.0, restraints=pin),
        FrameNode3D(1, 0.0, 0.0, H, restraints=(False, True, False, True, False, True)),
        FrameNode3D(2, L, 0.0, H, restraints=(False, True, False, True, False, True)),
        FrameNode3D(3, L, 0.0, 0.0, restraints=pin),
    ]
    members = [
        SteelMember3D("C_L", "column", "Col L", 0, 1, A, Iy, Iz, J, E_MPa=E_MPa),
        SteelMember3D("BM", "main_beam", "Beam", 1, 2, A, Iy, Iz, J, E_MPa=E_MPa),
        SteelMember3D("C_R", "column", "Col R", 3, 2, A, Iy, Iz, J, E_MPa=E_MPa),
    ]

    sol = solve_steel_space_frame_3d_batch(
        nodes,
        members,
        {
            "GRAV": ({"BM": (0.0, 0.0, -q)}, {}),
            "LAT": ({}, {1: (P, 0.0, 0.0, 0.0, 0.0, 0.0)}),
        },
    )

    k_stiff = H / L
    H_exact = (q * L ** 2) / (4.0 * H * (2.0 * k_stiff + 3.0))
    rx_0 = abs(sol["GRAV"]["reactions"][0][0])
    rz_0 = abs(sol["GRAV"]["reactions"][0][2])
    m_eave = abs(sol["GRAV"]["member_forces"]["BM"]["My_i"])
    assert abs(rx_0 - H_exact) / H_exact < 0.005
    assert abs(rz_0 - 0.5 * q * L) / (0.5 * q * L) < 0.001
    assert abs(m_eave - H_exact * H) / (H_exact * H) < 0.005

    rx_lat = abs(sol["LAT"]["reactions"][0][0])
    rz_lat = abs(sol["LAT"]["reactions"][3][2])
    m_lat = abs(sol["LAT"]["member_forces"]["BM"]["My_i"])
    assert abs(rx_lat - 0.5 * P) / (0.5 * P) < 0.005
    assert abs(rz_lat - P * H / L) / (P * H / L) < 0.005
    assert abs(m_lat - 0.5 * P * H) / (0.5 * P * H) < 0.005


def test_dot63_benchmark_etabs_3d_2story_shear_frame_and_tension_only_brace():
    """Đối chuẩn ETABS: Khung không gian 3D 2 tầng (chuyển vị & mô-men cột) + Giằng chéo Tension-Only."""
    H = 3.5
    L = 4.0
    E_MPa = 206000.0
    E_kN_m2 = E_MPa * 1000.0
    Ic = 2.0e-4
    # A cột lớn để tách thuần túy biến dạng cắt–uốn khung chuẩn ETABS
    p_col = (5.0, Ic, Ic, 1.0e-4)
    p_bm = (5.0, 1000.0 * Ic, 1000.0 * Ic, 0.1)

    nodes = []
    gid = {}
    for lvl in range(3):
        for ix, x in enumerate((0.0, L)):
            for iy, y in enumerate((0.0, L)):
                nid = len(nodes)
                nodes.append(FrameNode3D(nid, x, y, lvl * H, restraints=(True,) * 6 if lvl == 0 else (False,) * 6))
                gid[(ix, iy, lvl)] = nid

    members = []
    for lvl in (1, 2):
        for ix in (0, 1):
            for iy in (0, 1):
                members.append(SteelMember3D(f"C{ix}{iy}_{lvl}", "column", "C", gid[(ix, iy, lvl - 1)], gid[(ix, iy, lvl)], *p_col, E_MPa=E_MPa))
        for iy in (0, 1):
            members.append(SteelMember3D(f"BX{iy}_{lvl}", "main_beam", "BX", gid[(0, iy, lvl)], gid[(1, iy, lvl)], *p_bm, E_MPa=E_MPa))
        for ix in (0, 1):
            members.append(SteelMember3D(f"BY{ix}_{lvl}", "tie_beam", "BY", gid[(ix, 0, lvl)], gid[(ix, 1, lvl)], *p_bm, E_MPa=E_MPa))

    F_roof = 100.0
    nl = {gid[(ix, iy, 2)]: (F_roof / 4.0, 0.0, 0.0, 0.0, 0.0, 0.0) for ix in (0, 1) for iy in (0, 1)}
    sol = solve_steel_space_frame_3d_batch(nodes, members, {"FX": ({}, nl)})["FX"]

    K_story = 4.0 * (12.0 * E_kN_m2 * Ic) / (H ** 3)
    ux_roof_exact = 2.0 * F_roof / K_story
    ux_roof_fem = sol["displacements"][gid[(0, 0, 2)]][0]
    m_base_exact = (F_roof / 4.0) * H * 0.5
    m_base_fem = abs(sol["reactions"][gid[(0, 0, 0)]][4])
    assert abs(ux_roof_fem - ux_roof_exact) / ux_roof_exact < 0.01
    assert abs(m_base_fem - m_base_exact) / m_base_exact < 0.01

    # Benchmark 3: Khung giằng X phi tuyến Tension-Only (lực kéo thanh giằng = P / cos(alpha))
    Hb, Lb, P_lat = 4.0, 6.0, 100.0
    cos_a = Lb / math.hypot(Lb, Hb)
    bnodes = [
        FrameNode3D(0, 0.0, 0.0, 0.0, restraints=(True, True, True, True, True, True)),
        FrameNode3D(1, Lb, 0.0, 0.0, restraints=(True, True, True, True, True, True)),
        FrameNode3D(2, 0.0, 0.0, Hb, restraints=(False, True, False, True, True, True)),
        FrameNode3D(3, Lb, 0.0, Hb, restraints=(False, True, False, True, True, True)),
    ]
    bmems = [
        SteelMember3D("CL", "strut", "C", 0, 2, 0.01, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("CR", "strut", "C", 1, 3, 0.01, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("TOP", "strut", "Top", 2, 3, 0.01, 1e-6, 1e-6, 1e-6, E_MPa=E_MPa),
        SteelMember3D("BR_TENS", "brace", "Diag1", 0, 3, 0.001, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
        SteelMember3D("BR_COMP", "brace", "Diag2", 1, 2, 0.001, 1e-9, 1e-9, 1e-9, E_MPa=E_MPa),
    ]
    c_res, meta = solve_tension_only_3d_combo(bnodes, bmems, {}, {2: (P_lat, 0.0, 0.0, 0.0, 0.0, 0.0)}, "TO", "ULS", "Tension-Only")
    assert meta["deactivated_comp_braces"] == 1
    assert abs(c_res["member_forces"]["BR_COMP"]["N_i"]) < 0.05
    n_tens = abs(c_res["member_forces"]["BR_TENS"]["N_i"])
    assert abs(n_tens - (P_lat / cos_a)) / (P_lat / cos_a) < 0.01


def test_dot63_embedded_png_figures_in_word_pdf_and_cache_speed():
    """Word 12pt (.docx) nhúng đủ >= 2 ảnh PNG, PDF A4 hợp lệ & Cache FEM 3D trả kết quả tức thì."""
    info = ProjectInfo(project_name="Dự án Thép Đợt 63", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")

    z_doc = docx.Document(io.BytesIO(export_zamil_word_bytes(info)))
    assert len(z_doc.inline_shapes) >= 2
    t_doc = docx.Document(io.BytesIO(export_steel_townhouse_word_bytes(info)))
    assert len(t_doc.inline_shapes) >= 2

    z_pdf = export_zamil_pdf_bytes(info)
    t_pdf = export_steel_townhouse_pdf_bytes(info)
    assert z_pdf.startswith(b"%PDF-") and len(z_pdf) > 20000
    assert t_pdf.startswith(b"%PDF-") and len(t_pdf) > 20000

    _ = get_cached_zamil_analysis(info)
    t0 = time.perf_counter()
    f2_c, f3_c = get_cached_zamil_analysis(info)
    assert f2_c["equilibrium_ok"] and f3_c["equilibrium_ok"] and (time.perf_counter() - t0) < 0.15

    _ = get_cached_townhouse_analysis(info)
    t1 = time.perf_counter()
    tf2, tf3 = get_cached_townhouse_analysis(info)
    assert tf2["equilibrium_ok"] and tf3["equilibrium_ok"] and (time.perf_counter() - t1) < 0.15
