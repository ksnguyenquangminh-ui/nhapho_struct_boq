"""Kiểm thử hồi quy Đợt 58B: Bộ giải Khung thép Không gian 3D (6 DOF/nút) & Đối chiếu 2D–3D cho Zamil và Nhà phố Thép."""

from __future__ import annotations

import ast
from pathlib import Path

from streamlit.testing.v1 import AppTest

from core.analysis.space_frame_solver_3d import FrameNode3D
from core.steel.steel_space_frame_3d import (
    SteelMember3D,
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
    solve_steel_space_frame_3d_batch,
)
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot58b_3d_cantilever_analytical_benchmark_6dof():
    """Kiểm chứng giải tích công-xôn 3D cho cả 4 thành phần: kéo dọc trục, uốn Z, uốn Y và xoắn St. Venant."""
    L = 4.0
    E_MPa = 200000.0
    nu = 0.25
    A, Iy, Iz, J = 0.01, 2.0e-4, 0.8e-4, 0.5e-4
    E = E_MPa * 1000.0
    G = E / (2.0 * (1.0 + nu))

    nodes = [
        FrameNode3D(id=0, x_m=0.0, y_m=0.0, z_m=0.0, restraints=(True,) * 6),
        FrameNode3D(id=1, x_m=L, y_m=0.0, z_m=0.0, restraints=(False,) * 6),
    ]
    members = [SteelMember3D("B1", "beam", "Cantilever", 0, 1, A, Iy, Iz, J, E_MPa=E_MPa, nu=nu)]

    Px, Py, Pz, Tx = 100.0, 20.0, 30.0, 15.0
    sol = solve_steel_space_frame_3d_batch(nodes, members, {"TIP": ({}, {1: (Px, Py, Pz, Tx, 0.0, 0.0)})})["TIP"]
    ux, uy, uz, rx, ry, rz = sol["displacements"][1]

    assert abs(ux - (Px * L) / (E * A)) < 1e-8
    assert abs(uy - (Py * (L ** 3)) / (3.0 * E * Iz)) < 1e-8
    assert abs(uz - (Pz * (L ** 3)) / (3.0 * E * Iy)) < 1e-8
    assert abs(rx - (Tx * L) / (G * J)) < 1e-8
    assert abs(ry - (-(Pz * (L ** 2)) / (2.0 * E * Iy))) < 1e-8
    assert abs(rz - ((Py * (L ** 2)) / (2.0 * E * Iz))) < 1e-8


def test_dot58b_zamil_and_townhouse_space_frame_3d_equilibrium_and_compare():
    """Khung không gian 3D Zamil & Nhà phố Thép bảo toàn cân bằng ΣFxyz=0 và tính đúng giằng X / nén uốn 2P."""
    info = ProjectInfo(project_name="Test 3D FEM 58B", wind_zone="II", terrain_category="B")
    info.steel_zamil = SteelZamilConfig(num_spans=1, span_m=24.0, eave_height_m=8.0, num_bays=6, bay_spacing_m=6.0)
    z3 = run_zamil_space_frame_3d(info)
    assert z3["equilibrium_ok"] is True
    assert z3["max_equilibrium_err_kN"] < 1e-2
    assert z3["brace_max_axial_kN"] > 5.0
    assert z3["drift_y_3d_mm"] > 0.0
    assert len(z3["compare_2d_3d"]) == 4

    info.steel_townhouse = SteelTownhouseConfig(num_stories=4, width_x_m=5.0, bay_y_m=4.5, num_bays_y=3)
    t3 = run_steel_townhouse_space_frame_3d(info)
    assert t3["equilibrium_ok"] is True
    assert t3["max_equilibrium_err_kN"] < 1e-2
    assert t3["col_N_max_3d_kN"] > 100.0
    assert t3["col_Mx_max_3d_kNm"] > 5.0 and t3["col_My_max_3d_kNm"] > 2.0
    assert len(t3["compare_2d_3d"]) == 4


def test_dot58b_e2e_step3_space_frame_3d_in_both_branches_and_help():
    """E2E: Mở Bước 3 Khung Zamil & Bước 3 Nhà phố Thép hiển thị mục 3.3 Không gian 3D sạch 0 lỗi & đủ help=."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "zm_s3_3d_combo_0" for s in at.selectbox)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_2_0").click().run(timeout=90.0)
    assert not at.exception
    assert any(s.key == "st_s3_3d_combo_0" for s in at.selectbox)

    widget_names = {"button", "selectbox", "radio", "number_input", "text_input", "checkbox"}
    for rel in ("ui/components/steel_zamil_step3_4.py", "ui/components/steel_townhouse_step3_4.py"):
        tree = ast.parse(Path(rel).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widget_names:
                kw_names = {kw.arg for kw in node.keywords}
                assert "help" in kw_names, f"{rel}:L{node.lineno} thiếu help="
