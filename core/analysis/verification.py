"""Kiểm chứng độc lập 6 lớp độ chuẩn xác bộ giải khung FEM 2D (Benchmark giải tích + 5 định lý cân bằng)."""

from dataclasses import asdict, dataclass
from typing import Any, Dict, List

import numpy as np

from core.analysis.frame_solver import (
    FrameMember,
    FrameNode,
    _fixed_end_forces_local,
    _fixed_end_forces_point_local,
    _local_stiffness_matrix,
    _transformation_matrix,
    solve_frame_2d,
)


@dataclass
class SolverBenchmarkCheck:
    code: str                  # "B1", "B2", "B3", "B4a", "B4b"
    case_name: str             # Tên bài toán chuẩn giải tích
    metric_name: str           # Đại lượng đối chiếu (M_ngàm, f_giữa, Δ_đỉnh...)
    formula_ref: str           # Công thức nghiệm đóng Sức bền VL / Cơ học KC
    theory_val: float          # Giá trị giải tích chính xác
    fem_val: float             # Giá trị tính từ solve_frame_2d
    unit: str                  # Đơn vị (kN·m, kN, mm, mrad)
    rel_err_pct: float         # Sai số tương đối (%)
    tol_pct: float             # Ngưỡng cho phép (%)
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class GlobalEquilibriumCheck:
    combo_code: str
    applied_Fx_kN: float       # Tổng lực ngang tác dụng (+ phải)
    reaction_Rx_kN: float      # Tổng phản lực ngang tại ngàm
    err_Fx_kN: float           # Sai số cân bằng phương X (phải ≈ 0)
    applied_Fy_down_kN: float  # Tổng tải đứng hướng xuống (kN)
    reaction_Ry_up_kN: float   # Tổng phản lực đứng hướng lên tại chân cột (kN)
    err_Fy_kN: float           # Sai số cân bằng phương Y (phải ≈ 0)
    applied_MO_kNm: float      # Tổng mô men ngoại lực quanh gốc tọa độ (0,0)
    reaction_MO_kNm: float     # Tổng mô men phản lực quanh gốc tọa độ (0,0)
    err_MO_kNm: float          # Sai số cân bằng mô men tổng thể (phải ≈ 0)
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class JointEquilibriumCheck:
    node_id: int
    node_label: str
    x_m: float
    y_m: float
    ext_Fx_kN: float           # Ngoại lực nút Fx (kN)
    sum_Fx_mem_kN: float       # Tổng lực đầu thanh theo X quy tụ tại nút
    err_Fx_kN: float
    ext_Fy_kN: float           # Ngoại lực nút Fy (kN)
    sum_Fy_mem_kN: float       # Tổng lực đầu thanh theo Y quy tụ tại nút
    err_Fy_kN: float
    ext_Mz_kNm: float          # Ngoại mô men nút Mz (kN·m)
    sum_Mz_mem_kNm: float      # Tổng mô men đầu thanh quy tụ tại nút
    err_Mz_kNm: float
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class BeamStaticCheck:
    beam_id: str
    story_name: str
    L_m: float
    w_kN_m: float
    M_i_kNm: float
    M_mid_kNm: float
    M_j_kNm: float
    M0_fem_kNm: float          # M(L/2) - (Mi + Mj)/2 rút từ biểu đồ FEM
    M0_theory_kNm: float       # w * L^2 / 8 theo giải tích tĩnh học
    err_M_kNm: float           # Sai số mô men (phải ≈ 0)
    dV_fem_kN: float           # Vi - Vj từ FEM
    dV_theory_kN: float        # w * L theo giải tích
    err_V_kN: float            # Sai số lực cắt (phải ≈ 0)
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StoryAxialCheck:
    story_name: str
    elevation_top_m: float
    sum_load_above_kN: float   # Tổng tải đứng thực tế đặt từ tầng này lên mái
    sum_col_N_kN: float        # Tổng lực dọc nén của tất cả các cột thuộc tầng này
    err_N_kN: float            # Sai số cân bằng cắt ngang tầng (phải ≈ 0)
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class StoryShearCheck:
    combo_code: str
    story_name: str
    elevation_top_m: float
    sum_wind_above_kN: float   # Tổng lực ngang (gió) đặt từ tầng này lên mái
    sum_col_V_kN: float        # Tổng lực cắt ngang của tất cả các cột thuộc tầng này
    err_V_kN: float            # Sai số cân bằng lực cắt tầng (phải ≈ 0)
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _make_benchmark_row(
    code: str,
    case_name: str,
    metric_name: str,
    formula_ref: str,
    theory_val: float,
    fem_val: float,
    unit: str,
    tol_pct: float = 0.05,
) -> SolverBenchmarkCheck:
    denom = max(abs(theory_val), 1e-6)
    rel_err = abs(fem_val - theory_val) / denom * 100.0
    return SolverBenchmarkCheck(
        code=code,
        case_name=case_name,
        metric_name=metric_name,
        formula_ref=formula_ref,
        theory_val=round(theory_val, 4),
        fem_val=round(fem_val, 4),
        unit=unit,
        rel_err_pct=round(rel_err, 4),
        tol_pct=tol_pct,
        ok=(rel_err <= tol_pct),
    )


def run_solver_benchmarks() -> List[SolverBenchmarkCheck]:
    """
    Lớp 1 — Kiểm chứng độc lập nhân giải `solve_frame_2d` bằng 5 bài toán chuẩn giải tích kinh điển:
    - B1: Dầm 2 đầu ngàm chịu tải phân bố đều (mô men gối, nhịp, lực cắt & độ võng giữa nhịp).
    - B2: Cột công-xôn chịu lực ngang tại đỉnh (mô men chân, chuyển vị ngang & góc xoay đỉnh).
    - B3: Dầm liên tục 2 nhịp không đều — Phương trình 3 mô men Clapeyron (M_B & phản lực R_B).
    - B4a: Khung cổng 1 tầng chân ngàm chịu tải đứng đều — Công thức Kleinlogel.
    - B4b: Khung cổng 1 tầng chân ngàm chịu lực ngang đỉnh — Công thức Kleinlogel (nội lực & chuyển vị).
    """
    checks: List[SolverBenchmarkCheck] = []
    E_MPa = 30000.0
    E_kN_m2 = E_MPa * 1000.0

    # --- B1: Dầm 2 đầu ngàm tải phân bố đều w = 30 kN/m, L = 6.0 m (2 phần tử để lấy trực tiếp võng giữa nhịp) ---
    L1, w1 = 6.0, 30.0
    b1, h1 = 250, 500
    I1 = (b1 / 1000.0) * ((h1 / 1000.0) ** 3) / 12.0
    nodes_b1 = [
        FrameNode(0, 0.0, 0.0, "A", (True, True, True)),
        FrameNode(1, L1 / 2.0, 0.0, "M", (False, False, False)),
        FrameNode(2, L1, 0.0, "B", (True, True, True)),
    ]
    mems_b1 = [
        FrameMember("B1-1", 0, 1, "beam", "Bench", b1, h1, E_MPa, w1),
        FrameMember("B1-2", 1, 2, "beam", "Bench", b1, h1, E_MPa, w1),
    ]
    sol_b1 = solve_frame_2d(nodes_b1, mems_b1, {0: (0.0, 0.0, 0.0), 1: (0.0, 0.0, 0.0), 2: (0.0, 0.0, 0.0)}, combo_code="B1")
    f1_th_mm = (w1 * (L1 ** 4) / (384.0 * E_kN_m2 * I1)) * 1000.0
    f1_fem_mm = abs(sol_b1.displacements[1][1]) * 1000.0
    checks.extend(
        [
            _make_benchmark_row("B1", "Dầm 2 đầu ngàm (L=6m, w=30)", "Mô men ngàm M⁻", "-wL²/12", -w1 * L1 * L1 / 12.0, sol_b1.member_forces["B1-1"].M_i_kNm, "kN·m", 0.05),
            _make_benchmark_row("B1", "Dầm 2 đầu ngàm (L=6m, w=30)", "Mô men giữa nhịp M⁺", "wL²/24", w1 * L1 * L1 / 24.0, sol_b1.member_forces["B1-1"].M_j_kNm, "kN·m", 0.05),
            _make_benchmark_row("B1", "Dầm 2 đầu ngàm (L=6m, w=30)", "Lực cắt gối V", "wL/2", w1 * L1 / 2.0, sol_b1.member_forces["B1-1"].V_i_kN, "kN", 0.05),
            _make_benchmark_row("B1", "Dầm 2 đầu ngàm (L=6m, w=30)", "Độ võng giữa nhịp f", "wL⁴/(384EI)", f1_th_mm, f1_fem_mm, "mm", 0.05),
        ]
    )

    # --- B2: Cột công-xôn chân ngàm chịu lực ngang P = 25 kN tại đỉnh H = 4.0 m ---
    H2, P2 = 4.0, 25.0
    b2, h2 = 300, 300
    I2 = (b2 / 1000.0) * ((h2 / 1000.0) ** 3) / 12.0
    nodes_b2 = [
        FrameNode(0, 0.0, 0.0, "Gốc", (True, True, True)),
        FrameNode(1, 0.0, H2, "Đỉnh", (False, False, False)),
    ]
    mems_b2 = [FrameMember("C2-1", 0, 1, "column", "Bench", b2, h2, E_MPa, 0.0)]
    sol_b2 = solve_frame_2d(nodes_b2, mems_b2, {0: (0.0, 0.0, 0.0), 1: (P2, 0.0, 0.0)}, combo_code="B2")
    d2_th_mm = (P2 * (H2 ** 3) / (3.0 * E_kN_m2 * I2)) * 1000.0
    d2_fem_mm = sol_b2.displacements[1][0] * 1000.0
    th2_th_mrad = (P2 * (H2 ** 2) / (2.0 * E_kN_m2 * I2)) * 1000.0
    th2_fem_mrad = abs(sol_b2.displacements[1][2]) * 1000.0
    checks.extend(
        [
            _make_benchmark_row("B2", "Cột công-xôn (H=4m, P=25kN)", "Mô men chân cột |M|", "P·H", P2 * H2, abs(sol_b2.member_forces["C2-1"].M_i_kNm), "kN·m", 0.05),
            _make_benchmark_row("B2", "Cột công-xôn (H=4m, P=25kN)", "Chuyển vị ngang đỉnh Δ", "PH³/(3EI)", d2_th_mm, d2_fem_mm, "mm", 0.05),
            _make_benchmark_row("B2", "Cột công-xôn (H=4m, P=25kN)", "Góc xoay đỉnh |θ|", "PH²/(2EI)", th2_th_mrad, th2_fem_mrad, "mrad", 0.05),
        ]
    )

    # --- B3: Dầm liên tục 2 nhịp không đều (L1=4m w1=24, L2=6m w2=36) — Phương trình 3 mô men Clapeyron ---
    L3a, w3a = 4.0, 24.0
    L3b, w3b = 6.0, 36.0
    nodes_b3 = [
        FrameNode(0, 0.0, 0.0, "A", (True, True, False)),
        FrameNode(1, L3a, 0.0, "B", (False, True, False)),
        FrameNode(2, L3a + L3b, 0.0, "C", (False, True, False)),
    ]
    mems_b3 = [
        FrameMember("B3-1", 0, 1, "beam", "Bench", 200, 400, E_MPa, w3a),
        FrameMember("B3-2", 1, 2, "beam", "Bench", 200, 400, E_MPa, w3b),
    ]
    sol_b3 = solve_frame_2d(nodes_b3, mems_b3, {0: (0.0, 0.0, 0.0), 1: (0.0, 0.0, 0.0), 2: (0.0, 0.0, 0.0)}, combo_code="B3")
    mb_th = -(w3a * (L3a ** 3) + w3b * (L3b ** 3)) / (8.0 * (L3a + L3b))
    rb_th = 0.5 * w3a * L3a + 0.5 * w3b * L3b - mb_th * (1.0 / L3a + 1.0 / L3b)
    checks.extend(
        [
            _make_benchmark_row("B3", "Dầm liên tục 2 nhịp (Clapeyron)", "Mô men gối giữa M_B", "-(w₁L₁³+w₂L₂³)/8(L₁+L₂)", mb_th, sol_b3.member_forces["B3-1"].M_j_kNm, "kN·m", 0.05),
            _make_benchmark_row("B3", "Dầm liên tục 2 nhịp (Clapeyron)", "Phản lực gối giữa R_B", "V₀B - M_B(1/L₁+1/L₂)", rb_th, sol_b3.reactions[1][1], "kN", 0.05),
        ]
    )

    # --- B4: Khung cổng 1 tầng chân ngàm (L=5.0m, H=3.5m, Dầm 200x400, Cột 200x300) — Kleinlogel ---
    L4, H4 = 5.0, 3.5
    Ib4 = 0.2 * (0.4 ** 3) / 12.0
    Ic4 = 0.2 * (0.3 ** 3) / 12.0
    k4 = (Ib4 * H4) / (Ic4 * L4)
    nodes_b4 = [
        FrameNode(0, 0.0, 0.0, "A", (True, True, True)),
        FrameNode(1, L4, 0.0, "D", (True, True, True)),
        FrameNode(2, 0.0, H4, "B", (False, False, False)),
        FrameNode(3, L4, H4, "C", (False, False, False)),
    ]
    mems_b4 = [
        FrameMember("C4-L", 0, 2, "column", "Bench", 200, 300, E_MPa, 0.0),
        FrameMember("C4-R", 1, 3, "column", "Bench", 200, 300, E_MPa, 0.0),
        FrameMember("B4-T", 2, 3, "beam", "Bench", 200, 400, E_MPa, 0.0),
    ]

    # B4a: Tải đứng đều w = 25 kN/m trên xà ngang (sai số nhỏ < 1% do FEM có kể biến dạng dọc trục EA)
    w4 = 25.0
    sol_b4a = solve_frame_2d(
        nodes_b4,
        mems_b4,
        {i: (0.0, 0.0, 0.0) for i in range(4)},
        member_udls={"C4-L": 0.0, "C4-R": 0.0, "B4-T": w4},
        combo_code="B4a",
    )
    m_node_4a_th = -w4 * (L4 ** 2) / (6.0 * (k4 + 2.0))
    m_mid_4a_th = w4 * (L4 ** 2) / 8.0 + m_node_4a_th
    checks.extend(
        [
            _make_benchmark_row("B4a", "Khung cổng chân ngàm (Tải đứng, Kleinlogel)", "Mô men nút dầm M_B", "-wL²/[6(k+2)]", m_node_4a_th, sol_b4a.member_forces["B4-T"].M_i_kNm, "kN·m", 1.0),
            _make_benchmark_row("B4a", "Khung cổng chân ngàm (Tải đứng, Kleinlogel)", "Mô men giữa nhịp M⁺", "wL²/8 - |M_B|", m_mid_4a_th, sol_b4a.member_forces["B4-T"].M_max_pos_kNm, "kN·m", 1.0),
        ]
    )

    # B4b: Tải ngang P = 20 kN (chia đều P/2 mỗi nút đỉnh để triệt tiêu nén dọc xà ngang)
    P4 = 20.0
    sol_b4b = solve_frame_2d(
        nodes_b4,
        mems_b4,
        {0: (0.0, 0.0, 0.0), 1: (0.0, 0.0, 0.0), 2: (0.5 * P4, 0.0, 0.0), 3: (0.5 * P4, 0.0, 0.0)},
        member_udls={"C4-L": 0.0, "C4-R": 0.0, "B4-T": 0.0},
        combo_code="B4b",
    )
    m_bot_4b_th = (0.5 * P4 * H4) * (1.0 + 3.0 * k4) / (1.0 + 6.0 * k4)
    m_top_4b_th = (0.5 * P4 * H4) * (3.0 * k4) / (1.0 + 6.0 * k4)
    d_4b_th_mm = (P4 * (H4 ** 3) / (12.0 * E_kN_m2 * Ic4)) * ((2.0 + 3.0 * k4) / (1.0 + 6.0 * k4)) * 1000.0
    checks.extend(
        [
            _make_benchmark_row("B4b", "Khung cổng chân ngàm (Tải ngang, Kleinlogel)", "Mô men chân cột |M_A|", "(PH/2)·(1+3k)/(1+6k)", m_bot_4b_th, abs(sol_b4b.member_forces["C4-L"].M_i_kNm), "kN·m", 1.0),
            _make_benchmark_row("B4b", "Khung cổng chân ngàm (Tải ngang, Kleinlogel)", "Mô men nút dầm |M_B|", "(PH/2)·3k/(1+6k)", m_top_4b_th, abs(sol_b4b.member_forces["B4-T"].M_i_kNm), "kN·m", 1.0),
            _make_benchmark_row("B4b", "Khung cổng chân ngàm (Tải ngang, Kleinlogel)", "Chuyển vị ngang đỉnh Δ", "(PH³/12EIc)·(2+3k)/(1+6k)", d_4b_th_mm, sol_b4b.displacements[2][0] * 1000.0, "mm", 1.0),
        ]
    )

    return checks


def verify_global_equilibrium_all_combos(bundle, include_sls: bool = False) -> List[GlobalEquilibriumCheck]:
    """Lớp 2 — Kiểm tra 3 phương trình cân bằng tĩnh học (ΣFx=0, ΣFy=0, ΣMo=0) cho toàn bộ các tổ hợp đã giải."""
    node_map = {n.id: n for n in bundle.nodes}
    checks: List[GlobalEquilibriumCheck] = []

    combo_items = list(bundle.combo_solutions.items())
    if include_sls and getattr(bundle, "sls_gravity_solution", None) is not None:
        sls_sol = bundle.sls_gravity_solution
        if "SLS-1" in bundle.combo_applied_loads:
            combo_items.append(("SLS-1", sls_sol))

    for code, sol in combo_items:
        applied = bundle.combo_applied_loads.get(code, {})
        udls: Dict[str, float] = applied.get("udls", {})
        nodal: Dict[int, tuple[float, float, float]] = applied.get("nodal", {})
        point_loads: Dict[str, List[tuple[float, float]]] = applied.get("point_loads", {})

        sum_fx_load = 0.0
        sum_fy_load = 0.0  # Quy ước hệ trục tổng thể (+Y lên trên)
        sum_mo_load = 0.0

        # 1. Cộng tải tập trung tại nút (bao gồm cả mô men công-xôn ban công mz)
        for nid, (fx, fy, mz) in nodal.items():
            n = node_map[nid]
            sum_fx_load += fx
            sum_fy_load += fy
            sum_mo_load += n.x_m * fy - n.y_m * fx + mz

        # 2. Cộng tải phân bố đều thẳng đứng hướng xuống (-Y) trên các phần tử
        for m in bundle.members:
            w = float(udls.get(m.id, 0.0))
            if abs(w) <= 1e-9:
                continue
            ni, nj = node_map[m.node_i], node_map[m.node_j]
            L = ((nj.x_m - ni.x_m) ** 2 + (nj.y_m - ni.y_m) ** 2) ** 0.5
            xm = 0.5 * (ni.x_m + nj.x_m)
            fy_m = -w * L
            sum_fy_load += fy_m
            sum_mo_load += xm * fy_m

        # 2b. Cộng tải tập trung trên thanh (phản lực đầu dầm phụ DP)
        for m in bundle.members:
            pts = point_loads.get(m.id, [])
            if not pts:
                continue
            ni, nj = node_map[m.node_i], node_map[m.node_j]
            dx_p = nj.x_m - ni.x_m
            dy_p = nj.y_m - ni.y_m
            L_p = (dx_p ** 2 + dy_p ** 2) ** 0.5
            if L_p <= 1e-9:
                continue
            for a_m, p_down in pts:
                if abs(p_down) <= 1e-9 or not (0.0 < float(a_m) < L_p):
                    continue
                xp = ni.x_m + (float(a_m) / L_p) * dx_p
                fy_p = -float(p_down)
                sum_fy_load += fy_p
                sum_mo_load += xp * fy_p

        # 3. Cộng toàn bộ phản lực tại các nút ngàm chân cột & gối lò xo vách hầm (nếu có)
        sum_rx = 0.0
        sum_ry = 0.0
        sum_mo_react = 0.0
        for nid, (rx, ry, mz) in sol.reactions.items():
            n = node_map[nid]
            sum_rx += rx
            sum_ry += ry
            sum_mo_react += n.x_m * ry - n.y_m * rx + mz
        for nid, (rx_s, ry_s, mz_s) in (getattr(sol, "spring_reactions", None) or {}).items():
            if nid in node_map:
                n = node_map[nid]
                sum_rx += rx_s
                sum_ry += ry_s
                sum_mo_react += n.x_m * ry_s - n.y_m * rx_s + mz_s

        err_fx = round(sum_fx_load + sum_rx, 3)
        err_fy = round(sum_fy_load + sum_ry, 3)
        err_mo = round(sum_mo_load + sum_mo_react, 2)
        is_ok = (abs(err_fx) <= 0.15) and (abs(err_fy) <= 0.15) and (abs(err_mo) <= 0.8)

        checks.append(
            GlobalEquilibriumCheck(
                combo_code=code,
                applied_Fx_kN=round(sum_fx_load, 2),
                reaction_Rx_kN=round(sum_rx, 2),
                err_Fx_kN=err_fx,
                applied_Fy_down_kN=round(-sum_fy_load, 2),
                reaction_Ry_up_kN=round(sum_ry, 2),
                err_Fy_kN=err_fy,
                applied_MO_kNm=round(sum_mo_load, 2),
                reaction_MO_kNm=round(sum_mo_react, 2),
                err_MO_kNm=err_mo,
                ok=is_ok,
            )
        )
    return checks


def verify_joint_equilibrium(bundle, combo_code: str = "ULS-1") -> List[JointEquilibriumCheck]:
    """
    Lớp 3 — Kiểm chứng cân bằng tại TỪNG NÚT TỰ DO của khung (ΣFx_thanh = Fx_nút, ΣFy_thanh = Fy_nút, ΣMz_thanh = Mz_nút).
    Tính trực tiếp từ nghiệm chuyển vị FEM & ma trận độ cứng phần tử để đạt độ chính xác số học cao nhất.
    """
    node_map = {n.id: n for n in bundle.nodes}
    sol = bundle.combo_solutions[combo_code]
    applied = bundle.combo_applied_loads.get(combo_code, {})
    udls: Dict[str, float] = applied.get("udls", {})
    nodal: Dict[int, tuple[float, float, float]] = applied.get("nodal", {})
    point_loads: Dict[str, List[tuple[float, float]]] = applied.get("point_loads", {})

    accum: Dict[int, List[float]] = {n.id: [0.0, 0.0, 0.0] for n in bundle.nodes}

    for m in bundle.members:
        ni, nj = node_map[m.node_i], node_map[m.node_j]
        dx = nj.x_m - ni.x_m
        dy = nj.y_m - ni.y_m
        L = float(np.hypot(dx, dy))
        if L <= 1e-9:
            continue
        c, s = dx / L, dy / L
        _use_tim = bool(getattr(m, "use_timoshenko", False))
        _ri = float(getattr(m, "rigid_i_m", 0.0) or 0.0)
        _rj = float(getattr(m, "rigid_j_m", 0.0) or 0.0)
        if _use_tim or _ri > 1e-9 or _rj > 1e-9:
            from core.analysis.advanced_fem_mechanics import (
                fixed_end_point_2d_timoshenko_rigid,
                fixed_end_udl_2d_rigid,
                local_stiffness_2d_timoshenko,
            )
            _g_kN_m2 = m.E_kN_m2 / (2.0 * (1.0 + float(getattr(m, "nu", 0.20) or 0.20)))
            k_loc, _ai_eff, _aj_eff, _, _phi_eff = local_stiffness_2d_timoshenko(
                m.E_kN_m2, _g_kN_m2, m.area_m2, m.inertia_m4, L,
                use_timoshenko=_use_tim, rigid_i_m=_ri, rigid_j_m=_rj,
            )
        else:
            k_loc = _local_stiffness_matrix(m.E_kN_m2, m.area_m2, m.inertia_m4, L)
            _ai_eff, _aj_eff, _phi_eff = 0.0, 0.0, 0.0
        T = _transformation_matrix(c, s)

        ui = sol.displacements[m.node_i]
        uj = sol.displacements[m.node_j]
        u_e = np.array([ui[0], ui[1], ui[2], uj[0], uj[1], uj[2]], dtype=float)

        w_down = float(udls.get(m.id, 0.0))
        if _ai_eff > 1e-9 or _aj_eff > 1e-9:
            f_fix_loc = fixed_end_udl_2d_rigid(w_down * c, -w_down * s, L, _ai_eff, _aj_eff)
        else:
            f_fix_loc = _fixed_end_forces_local(w_down * c, -w_down * s, L)
        for a_m, p_down in point_loads.get(m.id, []):
            if abs(p_down) <= 1e-9 or not (0.0 < float(a_m) < L):
                continue
            if _use_tim or _ai_eff > 1e-9 or _aj_eff > 1e-9:
                f_fix_loc = f_fix_loc + fixed_end_point_2d_timoshenko_rigid(
                    float(p_down) * c, -float(p_down) * s, float(a_m), L,
                    _ai_eff, _aj_eff, phi=_phi_eff,
                )
            else:
                f_fix_loc = f_fix_loc + _fixed_end_forces_point_local(
                    float(p_down) * c, -float(p_down) * s, float(a_m), L
                )
        f_glob = T.T @ (k_loc @ (T @ u_e) + f_fix_loc)

        accum[m.node_i][0] += float(f_glob[0])
        accum[m.node_i][1] += float(f_glob[1])
        accum[m.node_i][2] += float(f_glob[2])
        accum[m.node_j][0] += float(f_glob[3])
        accum[m.node_j][1] += float(f_glob[4])
        accum[m.node_j][2] += float(f_glob[5])

    checks: List[JointEquilibriumCheck] = []
    for n in bundle.nodes:
        if any(n.restraints):
            continue
        ext_fx, ext_fy, ext_mz = nodal.get(n.id, (0.0, 0.0, 0.0))
        sfx, sfy, smz = accum[n.id]
        efx = round(sfx - ext_fx, 4)
        efy = round(sfy - ext_fy, 4)
        emz = round(smz - ext_mz, 4)
        checks.append(
            JointEquilibriumCheck(
                node_id=n.id,
                node_label=n.label or f"N{n.id}",
                x_m=round(n.x_m, 2),
                y_m=round(n.y_m, 2),
                ext_Fx_kN=round(ext_fx, 2),
                sum_Fx_mem_kN=round(sfx, 2),
                err_Fx_kN=efx,
                ext_Fy_kN=round(ext_fy, 2),
                sum_Fy_mem_kN=round(sfy, 2),
                err_Fy_kN=efy,
                ext_Mz_kNm=round(ext_mz, 2),
                sum_Mz_mem_kNm=round(smz, 2),
                err_Mz_kNm=emz,
                ok=(abs(efx) <= 0.01 and abs(efy) <= 0.01 and abs(emz) <= 0.01),
            )
        )
    return checks


def verify_beam_statics(bundle, combo_code: str = "ULS-1") -> List[BeamStaticCheck]:
    """
    Lớp 4 — Kiểm chứng từng nhịp dầm bằng đồng nhất thức tĩnh học chính xác:
    - Mô men: M(L/2) - (M_trái + M_phải)/2 == w * L^2 / 8
    - Lực cắt: V_trái - V_phải == w * L
    """
    sol = bundle.combo_solutions[combo_code]
    applied_bs = bundle.combo_applied_loads.get(combo_code, {})
    udls = applied_bs.get("udls", {})
    point_loads = applied_bs.get("point_loads", {})
    checks: List[BeamStaticCheck] = []

    for m in bundle.members:
        if m.member_type != "beam":
            continue
        mf = sol.member_forces[m.id]
        w = float(udls.get(m.id, 0.0))
        L = mf.length_m
        pts = [(float(a), float(p)) for a, p in point_loads.get(m.id, []) if abs(p) > 1e-9 and 0.0 < float(a) < L]

        m_i = mf.M_pts[0]
        m_mid = float(np.interp(0.5 * L, mf.x_pts, mf.M_pts))
        m_j = mf.M_pts[-1]

        m0_fem = round(m_mid - 0.5 * (m_i + m_j), 3)
        m0_pts = sum(p * min(a, L - a) / 2.0 for a, p in pts)
        m0_th = round(w * (L ** 2) / 8.0 + m0_pts, 3)
        err_m = round(m0_fem - m0_th, 3)

        dv_fem = round(mf.V_i_kN - mf.V_j_kN, 2)
        dv_th = round(w * L + sum(p for _, p in pts), 2)
        err_v = round(dv_fem - dv_th, 2)

        checks.append(
            BeamStaticCheck(
                beam_id=m.id,
                story_name=m.story_name,
                L_m=L,
                w_kN_m=round(w, 3),
                M_i_kNm=round(m_i, 2),
                M_mid_kNm=round(m_mid, 2),
                M_j_kNm=round(m_j, 2),
                M0_fem_kNm=m0_fem,
                M0_theory_kNm=m0_th,
                err_M_kNm=err_m,
                dV_fem_kN=dv_fem,
                dV_theory_kN=dv_th,
                err_V_kN=err_v,
                ok=(abs(err_m) <= 0.05) and (abs(err_v) <= 0.08),
            )
        )
    return checks


def verify_story_axial_equilibrium(bundle, combo_code: str = "ULS-1") -> List[StoryAxialCheck]:
    """Lớp 5a — Kiểm tra mặt cắt ngang từng tầng: Tổng lực nén các cột tầng k == Tổng tải đứng từ tầng k lên mái."""
    node_map = {n.id: n for n in bundle.nodes}
    sol = bundle.combo_solutions[combo_code]
    applied = bundle.combo_applied_loads.get(combo_code, {})
    udls: Dict[str, float] = applied.get("udls", {})
    nodal: Dict[int, tuple[float, float, float]] = applied.get("nodal", {})
    point_loads: Dict[str, List[tuple[float, float]]] = applied.get("point_loads", {})

    story_order: List[tuple[str, float]] = []
    seen = set()
    for m in bundle.members:
        if m.member_type == "column" and m.story_name not in seen:
            seen.add(m.story_name)
            y_top = max(node_map[m.node_i].y_m, node_map[m.node_j].y_m)
            story_order.append((m.story_name, y_top))
    story_order.sort(key=lambda x: x[1])

    checks: List[StoryAxialCheck] = []
    for st_name, y_cut_top in story_order:
        cols_story = [m for m in bundle.members if m.member_type == "column" and m.story_name == st_name]
        sum_col_n = sum(sol.member_forces[c.id].N_i_kN for c in cols_story)

        sum_down = 0.0
        for nid, (_, fy, _) in nodal.items():
            if node_map[nid].y_m >= y_cut_top - 1e-4:
                sum_down += -fy
        for m in bundle.members:
            if m.member_type == "beam":
                y_beam = node_map[m.node_i].y_m
                if y_beam >= y_cut_top - 1e-4:
                    L = sol.member_forces[m.id].length_m
                    sum_down += float(udls.get(m.id, 0.0)) * L
                    sum_down += sum(
                        float(p) for a, p in point_loads.get(m.id, []) if abs(p) > 1e-9 and 0.0 < float(a) < L
                    )

        err_n = round(sum_col_n - sum_down, 2)
        checks.append(
            StoryAxialCheck(
                story_name=st_name,
                elevation_top_m=round(y_cut_top, 2),
                sum_load_above_kN=round(sum_down, 2),
                sum_col_N_kN=round(sum_col_n, 2),
                err_N_kN=err_n,
                ok=abs(err_n) <= 0.2,
            )
        )
    return checks


def pick_wind_audit_combo(bundle) -> str:
    """Chọn tổ hợp có tải ngang gió lớn nhất trong bundle (mặc định trả về tổ hợp đầu tiên nếu không có gió)."""
    best_code = next(iter(bundle.combo_solutions.keys()), "ULS-1")
    best_fx = -1.0
    for code in bundle.combo_solutions:
        nodal = bundle.combo_applied_loads.get(code, {}).get("nodal", {})
        tot_fx = abs(sum(fx for fx, _, _ in nodal.values()))
        if tot_fx > best_fx:
            best_fx = tot_fx
            best_code = code
    return best_code


def verify_story_shear_equilibrium(bundle, combo_code: str | None = None) -> List[StoryShearCheck]:
    """Lớp 5b — Kiểm tra mặt cắt ngang lực cắt gió từng tầng: Tổng lực cắt các cột tầng k == Tổng lực gió từ tầng k lên mái."""
    use_code = combo_code if (combo_code and combo_code in bundle.combo_solutions) else pick_wind_audit_combo(bundle)
    node_map = {n.id: n for n in bundle.nodes}
    sol = bundle.combo_solutions[use_code]
    nodal: Dict[int, tuple[float, float, float]] = bundle.combo_applied_loads.get(use_code, {}).get("nodal", {})

    story_order: List[tuple[str, float]] = []
    seen = set()
    for m in bundle.members:
        if m.member_type == "column" and m.story_name not in seen:
            seen.add(m.story_name)
            y_top = max(node_map[m.node_i].y_m, node_map[m.node_j].y_m)
            story_order.append((m.story_name, y_top))
    story_order.sort(key=lambda x: x[1])

    checks: List[StoryShearCheck] = []
    for st_name, y_cut_top in story_order:
        cols_story = [m for m in bundle.members if m.member_type == "column" and m.story_name == st_name]
        sum_col_v = 0.0
        for c in cols_story:
            # Với cột dựng đứng từ dưới lên (node_j cao hơn node_i), lực cắt ngang giữ cân bằng phần trên là +V_i
            sign_dir = 1.0 if node_map[c.node_j].y_m >= node_map[c.node_i].y_m else -1.0
            sum_col_v += sign_dir * sol.member_forces[c.id].V_i_kN

        sum_fx_above = sum(
            fx for nid, (fx, _, _) in nodal.items() if node_map[nid].y_m >= y_cut_top - 1e-4
        )
        err_v = round(sum_col_v - sum_fx_above, 2)
        checks.append(
            StoryShearCheck(
                combo_code=use_code,
                story_name=st_name,
                elevation_top_m=round(y_cut_top, 2),
                sum_wind_above_kN=round(sum_fx_above, 2),
                sum_col_V_kN=round(sum_col_v, 2),
                err_V_kN=err_v,
                ok=abs(err_v) <= 0.15,
            )
        )
    return checks