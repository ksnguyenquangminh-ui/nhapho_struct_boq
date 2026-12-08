"""Phân tích Dao động riêng (Modal Analysis T1..T3), Cảnh báo Thông số Bất hợp lý (Sanity Guard)
và Bộ Gợi ý Tối ưu Tiết diện 1 chạm cho nhánh Thiết kế Nhà Thép (Khung Zamil & Nhà phố Khung thép)."""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.townhouse_geometry import build_steel_townhouse_geometry as build_townhouse_geometry
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from core.steel.zamil_geometry import build_zamil_geometry_summary, get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig


# ==============================================================================
# A. PHÂN TÍCH DAO ĐỘNG RIÊNG (MODAL ANALYSIS — [K]Φ = ω²[M]Φ)
# ==============================================================================
def _elem_stiffness_2d_global(E: float, A: float, I: float, x_i: float, y_i: float, x_j: float, y_j: float) -> np.ndarray:
    """Ma trận độ cứng phần tử khung phẳng 2D (6x6) trong hệ tọa độ tổng thể."""
    dx, dy = x_j - x_i, y_j - y_i
    L = max(math.hypot(dx, dy), 1e-6)
    c, s = dx / L, dy / L
    ea = E * A / L
    c1 = 12.0 * E * I / (L ** 3)
    c2 = 6.0 * E * I / (L ** 2)
    c3 = 4.0 * E * I / L
    c4 = 2.0 * E * I / L
    k_loc = np.array(
        [
            [ea, 0.0, 0.0, -ea, 0.0, 0.0],
            [0.0, c1, c2, 0.0, -c1, c2],
            [0.0, c2, c3, 0.0, -c2, c4],
            [-ea, 0.0, 0.0, ea, 0.0, 0.0],
            [0.0, -c1, -c2, 0.0, c1, -c2],
            [0.0, c2, c4, 0.0, -c2, c3],
        ],
        dtype=float,
    )
    T = np.array(
        [
            [c, s, 0.0, 0.0, 0.0, 0.0],
            [-s, c, 0.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0, c, s, 0.0],
            [0.0, 0.0, 0.0, -s, c, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 1.0],
        ],
        dtype=float,
    )
    return T.T @ k_loc @ T


def solve_shear_modal_eigen(K_lat: np.ndarray, M_diag: np.ndarray) -> Dict[str, Any]:
    """Giải bài toán trị riêng đối xứng [K_lat]Φ = ω²[M]Φ tìm chu kỳ T_k, tần số f_k, dạng dao động & % khối lượng tham gia."""
    K = 0.5 * (np.asarray(K_lat, dtype=float) + np.asarray(K_lat, dtype=float).T)
    m = np.asarray(M_diag, dtype=float).reshape(-1)
    n = len(m)
    if n == 0:
        return {"modes": [], "T1_s": 0.0, "f1_Hz": 0.0, "total_mass_ton": 0.0}

    m = np.maximum(m, 1e-6)
    inv_sqrt_m = 1.0 / np.sqrt(m)
    A = (inv_sqrt_m[:, None] * K) * inv_sqrt_m[None, :]
    A = 0.5 * (A + A.T)
    eigvals, eigvecs = np.linalg.eigh(A)
    eigvals = np.maximum(eigvals, 1e-12)

    m_tot = float(np.sum(m))
    ones = np.ones(n, dtype=float)
    modes: List[Dict[str, Any]] = []
    cum_pct = 0.0

    for k in range(n):
        omega = float(math.sqrt(eigvals[k]))
        freq = omega / (2.0 * math.pi)
        period = 1.0 / max(freq, 1e-9)
        phi = inv_sqrt_m * eigvecs[:, k]
        # Chuẩn hóa để đỉnh mái (hoặc giá trị tuyệt đối lớn nhất) mang dấu dương và biên độ = 1.0
        idx_max = int(np.argmax(np.abs(phi)))
        ref_val = phi[idx_max] if abs(phi[idx_max]) > 1e-12 else 1.0
        if phi[-1] < 0 and abs(phi[-1]) > 0.15 * abs(ref_val):
            phi = -phi
            ref_val = abs(ref_val)
        else:
            ref_val = abs(ref_val)
        phi_norm = phi / max(ref_val, 1e-12)

        num = float(np.dot(phi, m * ones))
        den = float(np.dot(phi, m * phi))
        m_eff = (num ** 2) / max(den, 1e-12)
        pct = (m_eff / max(m_tot, 1e-12)) * 100.0
        cum_pct += pct

        modes.append(
            {
                "mode": k + 1,
                "omega_rad_s": round(omega, 3),
                "freq_Hz": round(freq, 3),
                "period_s": round(period, 4),
                "eff_mass_ton": round(m_eff, 2),
                "mass_pct": round(pct, 2),
                "cum_mass_pct": round(min(100.0, cum_pct), 2),
                "shape": [round(float(v), 4) for v in phi_norm],
            }
        )

    return {
        "modes": modes,
        "T1_s": modes[0]["period_s"],
        "f1_Hz": modes[0]["freq_Hz"],
        "total_mass_ton": round(m_tot, 2),
    }


def _extract_condensed_lateral_stiffness(mesh: Dict[str, Any], stories: List[Dict[str, Any]]) -> np.ndarray:
    """Cô đặc tĩnh ma trận độ cứng FEM 2D thành ma trận độ cứng ngang tầng [K_lat] (kN/m, kích thước N×N)."""
    nodes = mesh["nodes"]
    members = mesh["members"]
    n_nodes = len(nodes)
    ndof = 3 * n_nodes
    K = np.zeros((ndof, ndof), dtype=float)

    for m in members:
        kg = _elem_stiffness_2d_global(m.E_kN_m2, m.area_m2, m.inertia_m4, m.x_i, m.y_i, m.x_j, m.y_j)
        dofs = [3 * m.node_i, 3 * m.node_i + 1, 3 * m.node_i + 2, 3 * m.node_j, 3 * m.node_j + 1, 3 * m.node_j + 2]
        K[np.ix_(dofs, dofs)] += kg

    free_dofs: List[int] = []
    for n in nodes:
        for d in range(3):
            if not n.restraints[d]:
                free_dofs.append(3 * n.id + d)
    free_idx = np.array(free_dofs, dtype=int)
    K_ff = K[np.ix_(free_idx, free_idx)]
    # Khử số học nhẹ phòng ma trận suy biến
    K_ff = 0.5 * (K_ff + K_ff.T)

    # Nhóm các nút tự do theo từng cao độ tầng z_top_m
    n_st = len(stories)
    story_nodes: List[List[int]] = []
    for st_o in stories:
        zt = float(st_o["z_top_m"])
        nids = [n.id for n in nodes if abs(n.y_m - zt) < 0.05]
        story_nodes.append(nids)

    dof_to_pos = {d: i for i, d in enumerate(free_dofs)}
    F_rhs = np.zeros((len(free_dofs), n_st), dtype=float)
    for j, nids in enumerate(story_nodes):
        if not nids:
            continue
        f_each = 1.0 / len(nids)
        for nid in nids:
            pos = dof_to_pos.get(3 * nid)
            if pos is not None:
                F_rhs[pos, j] = f_each

    U_sol = np.linalg.solve(K_ff, F_rhs)
    Flex = np.zeros((n_st, n_st), dtype=float)
    for i, nids in enumerate(story_nodes):
        if not nids:
            continue
        for j in range(n_st):
            vals = [U_sol[dof_to_pos[3 * nid], j] for nid in nids if (3 * nid) in dof_to_pos]
            Flex[i, j] = float(np.mean(vals)) if vals else 0.0

    Flex = 0.5 * (Flex + Flex.T)
    K_lat = np.linalg.inv(Flex)
    return 0.5 * (K_lat + K_lat.T)


def calc_dynamic_gust_factor_tcvn2737(
    f1_hz: float,
    height_m: float,
    width_m: float,
    terrain: str = "C",
    damping_ratio: float = 0.02,
) -> Dict[str, Any]:
    """Tính hệ số hiệu ứng giật gió động G_f theo TCVN 2737:2023 Mục 10.2.7 (f1 >= 1 Hz -> 0.85; f1 < 1 Hz -> tính động)."""
    f1 = max(0.15, float(f1_hz or 1.0))
    H = max(4.0, float(height_m or 12.0))
    B = max(3.0, float(width_m or 5.0))
    if f1 >= 1.0:
        return {
            "is_rigid": True,
            "recommended_Gf": 0.85,
            "resonant_R": 0.0,
            "note": f"f1 = {f1:.2f} Hz ≥ 1.0 Hz → Kết cấu cứng (TCVN 2737:2023 §10.2.7), dùng G_f = 0.85.",
        }
    t_key = str(terrain or "C").strip().upper()
    c_turb = {"A": 0.15, "B": 0.25, "C": 0.35}.get(t_key, 0.30)
    z_eq = max(4.5, 0.6 * H)
    Iz = c_turb * ((10.0 / z_eq) ** (1.0 / 6.0))
    Lz = 97.5 * ((z_eq / 10.0) ** 0.33)
    Q_sq = 1.0 / (1.0 + 0.63 * (((B + H) / max(Lz, 10.0)) ** 0.63))
    g_q = 3.4
    ln_v = max(2.3, math.log(max(3600.0 * f1, 10.0)))
    g_r = math.sqrt(2.0 * ln_v) + 0.577 / math.sqrt(2.0 * ln_v)
    Rn = (7.47 * (1.0 / f1)) / ((1.0 + 10.3 * (1.0 / f1)) ** (5.0 / 3.0))
    eta_h = max(0.2, 4.6 * f1 * H / 25.0)
    Rh = (1.0 / eta_h) - (1.0 / (2.0 * eta_h * eta_h)) * (1.0 - math.exp(-2.0 * eta_h))
    R_sq = max(0.0, (1.0 / max(damping_ratio, 0.01)) * Rn * Rh * 0.45)
    g_dyn = 0.925 * ((1.0 + 1.7 * Iz * math.sqrt(g_q * g_q * Q_sq + g_r * g_r * R_sq)) / (1.0 + 1.7 * 3.4 * Iz))
    g_rec = round(max(0.88, min(1.45, g_dyn)), 2)
    return {
        "is_rigid": False,
        "recommended_Gf": g_rec,
        "resonant_R": round(math.sqrt(R_sq), 3),
        "note": (
            f"f1 = {f1:.2f} Hz < 1.0 Hz → Kết cấu mềm nhạy cảm gió động (TCVN 2737:2023 §10.2.7). "
            f"Khuyến nghị nâng hệ số giật gió G_f ≥ {g_rec:.2f} (hoặc tăng độ cứng cột để kéo f1 ≥ 1.0 Hz)."
        ),
    }


def run_townhouse_modal_analysis(info: ProjectInfo, fem: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Chạy Phân tích Dao động riêng 2 phương X & Y cho Nhà phố Khung thép nhiều tầng (TCVN 2737:2023 & TCVN 9386)."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    geom = fem_r["geom"]
    stories = geom["stories"]
    n_st = len(stories)
    W_x = float(geom["width_x_m"])
    L_y = float(geom["total_length_y_m"])
    bal = float(geom["balcony_front_m"])
    area_typ = W_x * (L_y + bal)
    area_g1 = W_x * L_y
    h_slab_m = float(geom["slab_total_h_mm"]) / 1000.0

    # Trọng lượng bản thân sàn Deck + hoàn thiện + vách ngăn + thép + 50% hoạt tải (tổ hợp khối lượng động lực học)
    q_slab_k = h_slab_m * 24.5 + 0.12
    q_fin_k = float(getattr(cfg, "finish_load_kN_m2", getattr(cfg, "q_finish_kN_m2", 1.20)))
    q_part_k = float(getattr(cfg, "partition_load_kN_m2", getattr(cfg, "q_partition_kN_m2", 1.00)))
    q_live_typ = float(getattr(cfg, "live_load_floor_kN_m2", getattr(cfg, "live_load_kN_m2", 2.00)))
    q_live_roof = float(getattr(cfg, "live_load_roof_kN_m2", 0.75))
    q_wall_ext = float(getattr(cfg, "wall_ext_load_kN_m", 4.50))
    perim_m = 2.0 * (W_x + L_y)

    story_masses_bldg: List[float] = []
    story_weights_kN: List[float] = []
    for idx, st_o in enumerate(stories, 1):
        is_roof = idx == n_st
        area = area_g1 if idx == 1 else area_typ
        dl_s = area * (q_slab_k + (0.60 if is_roof else q_fin_k) + (0.0 if is_roof else q_part_k) + 0.45)
        wall_s = (0.35 if is_roof else 1.0) * q_wall_ext * perim_m
        ll_s = 0.5 * area * (q_live_roof if is_roof else q_live_typ)
        w_kN = dl_s + wall_s + ll_s
        story_weights_kN.append(round(w_kN, 1))
        story_masses_bldg.append(w_kN / 9.81)

    n_fr_x = int(geom["num_bays_y"]) + 1
    n_fr_y = int(geom["num_bays_x"]) + 1
    K_lat_x_1f = _extract_condensed_lateral_stiffness(fem_r["frame_X"]["mesh"], stories)
    K_lat_y_1f = _extract_condensed_lateral_stiffness(fem_r["frame_Y"]["mesh"], stories)

    # Tổng độ cứng ngang cả tòa nhà theo X và Y
    K_bldg_x = float(n_fr_x) * K_lat_x_1f
    K_bldg_y = float(n_fr_y) * K_lat_y_1f
    M_bldg = np.array(story_masses_bldg, dtype=float)

    res_x = solve_shear_modal_eigen(K_bldg_x, M_bldg)
    res_y = solve_shear_modal_eigen(K_bldg_y, M_bldg)

    H_tot = float(geom["total_height_m"])
    T1_emp = round(0.085 * (H_tot ** 0.75), 4)  # TCVN 9386 — khung thép chịu mô-men
    T1_gov = max(res_x["T1_s"], res_y["T1_s"])
    f1_min = min(res_x["f1_Hz"], res_y["f1_Hz"])
    is_rigid_wind = f1_min >= 1.0  # TCVN 2737:2023 Mục 10.2.7: f1 >= 1 Hz -> kết cấu cứng (Gf = 0.85)
    terrain_cat = str(getattr(info, "terrain_category", "C") or "C")
    gf_dyn = calc_dynamic_gust_factor_tcvn2737(f1_min, H_tot, W_x, terrain_cat)
    recommended_Gf = float(gf_dyn["recommended_Gf"])
    gf_applied = round(max(0.85, min(1.50, float(getattr(cfg, "wind_gust_Gf", 0.85) or 0.85))), 3)
    gf_ok = bool(gf_applied + 1e-6 >= recommended_Gf)
    wind_dyn_note = (
        f"Kết cấu CỨNG (f1_min = {f1_min:.2f} Hz ≥ 1.0 Hz) — Áp dụng Gf = 0.85 theo TCVN 2737:2023 Mục 10.2.7."
        if is_rigid_wind
        else f"Kết cấu MỀM (f1_min = {f1_min:.2f} Hz < 1.0 Hz) — Khuyến nghị tăng độ cứng cột/hệ giằng hoặc nâng Gf ≥ {recommended_Gf:.2f} (TCVN 2737:2023 §10.2.7)!"
    )

    return {
        "stories": [{"name": s["name"], "z_top_m": s["z_top_m"], "weight_kN": w, "mass_ton": round(m, 2)} for s, w, m in zip(stories, story_weights_kN, story_masses_bldg)],
        "X": res_x,
        "Y": res_y,
        "T1_X_s": res_x["T1_s"],
        "T1_Y_s": res_y["T1_s"],
        "f1_X_Hz": res_x["f1_Hz"],
        "f1_Y_Hz": res_y["f1_Hz"],
        "T1_gov_s": round(T1_gov, 4),
        "f1_min_Hz": round(f1_min, 3),
        "T1_emp_tcvn9386_s": T1_emp,
        "is_rigid_wind": is_rigid_wind,
        "recommended_Gf": recommended_Gf,
        "gf_applied": gf_applied,
        "gf_ok": gf_ok,
        "gust_dynamic_detail": gf_dyn,
        "wind_dyn_note": wind_dyn_note,
        "total_mass_ton": res_x["total_mass_ton"],
    }


# ==============================================================================
# B. CẢNH BÁO THÔNG SỐ BẤT HỢP LÝ TỨC THỜI (SANITY GUARD — BƯỚC 1)
# ==============================================================================
def check_zamil_sanity_guard(cfg: SteelZamilConfig, geom: Optional[Dict[str, Any]] = None) -> List[Dict[str, str]]:
    """Rà soát tức thời các thông số hình học & tiết diện Khung Zamil theo TCVN 5575:2024 & TCVN 2737:2023."""
    g = geom or build_zamil_geometry_summary(cfg)
    mat = get_steel_material_params(cfg.steel_grade)
    E, f = float(mat["E_MPa"]), float(mat["f_MPa"])
    lim_flange = 0.5 * math.sqrt(E / f)
    lim_web_nos = 3.2 * math.sqrt(E / f)
    items: List[Dict[str, str]] = []

    if cfg.col_h_top_mm < cfg.col_h_bot_mm:
        items.append({"severity": "error", "code": "ZM-01", "title": "Vát ngược chiều cao cột biên", "detail": f"Chiều cao vai cột ({cfg.col_h_top_mm} mm) nhỏ hơn chân cột ({cfg.col_h_bot_mm} mm) trái quy luật mô-men nách khung.", "fix": "Đặt h_vai ≥ h_chân (ví dụ chân 350–450 mm → vai 650–800 mm)."})
    if cfg.rafter_h_eave_mm < cfg.rafter_h_mid_mm or cfg.rafter_h_mid_mm < cfg.rafter_h_ridge_mm:
        items.append({"severity": "error", "code": "ZM-02", "title": "Vát ngược chiều cao kèo mái", "detail": f"Kèo hiện tại {cfg.rafter_h_eave_mm} → {cfg.rafter_h_mid_mm} → {cfg.rafter_h_ridge_mm} mm không giảm dần về đỉnh.", "fix": "Bố trí h_nách ≥ h_giữa ≥ h_đỉnh bám sát biểu đồ mô-men âm gối."})

    bo_col = 0.5 * (cfg.col_bf_mm - cfg.col_tw_mm) / max(cfg.col_tf_mm, 1)
    bo_raf = 0.5 * (cfg.rafter_bf_mm - cfg.rafter_tw_mm) / max(cfg.rafter_tf_mm, 1)
    if max(bo_col, bo_raf) > lim_flange:
        items.append({"severity": "warning", "code": "ZM-03", "title": "Bản cánh vượt độ mảnh cục bộ (TCVN 5575 Mục 9.4)", "detail": f"Tỷ số bo/tf = {max(bo_col, bo_raf):.1f} > giới hạn {lim_flange:.1f} ({cfg.steel_grade}).", "fix": "Tăng bề dày bản cánh tf thêm 2 mm hoặc giảm bề rộng cánh bf."})

    hw_max = max((cfg.col_h_top_mm - 2 * cfg.col_tf_mm) / max(cfg.col_tw_mm, 1), (cfg.rafter_h_eave_mm - 2 * cfg.rafter_tf_mm) / max(cfg.rafter_tw_mm, 1))
    if hw_max > 130.0:
        items.append({"severity": "error", "code": "ZM-04", "title": "Bản bụng quá mảnh (> 130)", "detail": f"Tỷ số hw/tw = {hw_max:.1f} rất dễ cong vênh khi hàn tự động và mất ổn định cắt.", "fix": "Tăng bề dày bản bụng tw lên 8–10 mm và bố trí sườn tăng cứng ngang."})
    elif hw_max > lim_web_nos:
        items.append({"severity": "warning", "code": "ZM-05", "title": "Bản bụng mảnh cần sườn tăng cứng ngang", "detail": f"Tỷ số hw/tw = {hw_max:.1f} > {lim_web_nos:.1f} (TCVN 5575 Mục 8.5).", "fix": "Bố trí sườn tăng cứng ngang a ≤ 1.5·hw hoặc tăng tw thêm 2 mm."})

    L_mm = float(cfg.span_m) * 1000.0
    if cfg.rafter_h_eave_mm < L_mm / 48.0:
        items.append({"severity": "warning", "code": "ZM-06", "title": "Tiết diện nách kèo khá mảnh so với khẩu độ", "detail": f"h_nách = {cfg.rafter_h_eave_mm} mm < L/48 = {L_mm/48:.0f} mm (khuyến nghị L/32..L/38).", "fix": f"Tăng h_nách lên khoảng {int(round((L_mm/35.0)/50.0)*50)} mm để đảm bảo độ võng đỉnh kèo."})

    if str(cfg.base_support) == "Khớp" and (float(cfg.eave_height_m) > 9.0 or (bool(cfg.crane_enabled) and float(cfg.crane_capacity_ton) >= 5.0)):
        items.append({"severity": "warning", "code": "ZM-07", "title": "Chân cột Khớp với nhà cao / có cầu trục", "detail": f"He = {cfg.eave_height_m:.1f} m, cầu trục={'Có' if cfg.crane_enabled else 'Không'} dễ trượt chuyển vị vai cột [H/100–H/180].", "fix": "Chuyển liên kết chân cột sang NGÀM để giảm ~45% chuyển vị ngang."})

    if float(cfg.roof_slope_pct) < 8.0:
        items.append({"severity": "warning", "code": "ZM-08", "title": "Độ dốc mái nhỏ hơn 8%", "detail": f"i = {cfg.roof_slope_pct:.1f}% dễ đọng nước và dột mí tôn công nghiệp.", "fix": "Nâng độ dốc mái lên 10% – 15% theo thực tế nhà xưởng."})
    if float(cfg.purlin_spacing_m) > 1.65:
        items.append({"severity": "warning", "code": "ZM-09", "title": "Bước xà gồ lớn (> 1.65 m)", "detail": f"Bước xà gồ {cfg.purlin_spacing_m:.2f} m dễ gây võng tôn lợp 0.45–0.50 mm khi bảo dưỡng.", "fix": "Giữ bước xà gồ trong khoảng 1.20 – 1.50 m."})

    if not items:
        items.append({"severity": "ok", "code": "ZM-OK", "title": "Thông số đầu vào hợp lý theo TCVN 5575:2024", "detail": f"Khẩu độ {cfg.span_m:.1f} m, độ mảnh cánh {max(bo_col, bo_raf):.1f} ≤ {lim_flange:.1f}, bụng {hw_max:.1f} ≤ {lim_web_nos:.1f}.", "fix": "Sẵn sàng sang Bước 2–3 để giải FEM."})
    return items


def check_townhouse_sanity_guard(cfg: SteelTownhouseConfig, geom: Optional[Dict[str, Any]] = None) -> List[Dict[str, str]]:
    """Rà soát tức thời các thông số hình học, thép hình & sàn Deck Nhà phố Khung thép tại Bước 1."""
    g = geom or build_townhouse_geometry(cfg)
    items: List[Dict[str, str]] = []

    ld = float(g["deck_span_m"])
    if ld > 2.85:
        items.append({"severity": "warning", "code": "TH-01", "title": "Nhịp tôn Sàn Deck vượt 2.85 m", "detail": f"Ld = {ld:.2f} m dễ trượt võng / bền Giai đoạn 1 (đổ bê tông ướt) nếu không chống giáo tạm.", "fix": "Tăng thêm 1 dầm phụ mỗi gian để đưa Ld ≤ 2.4–2.6 m, hoặc dùng tôn H75 dày 0.95–1.15 mm."})

    h_wave = 75 if "75" in str(cfg.deck_profile) else 50
    h_above = float(g["slab_total_h_mm"]) - h_wave
    if h_above < 50.0:
        items.append({"severity": "error", "code": "TH-02", "title": "Lớp bê tông trên đỉnh sóng Deck quá mỏng", "detail": f"Chiều dày BT trên đỉnh sóng = {h_above:.0f} mm < 50 mm tối thiểu (TCVN 5574 & chống cháy).", "fix": f"Tăng tổng dày sàn lên ít nhất {h_wave + 60} mm."})

    L_x_mm = float(g["width_x_m"]) * 1000.0
    h_mb = float(g["sec_mb"].h_mm)
    if L_x_mm / max(h_mb, 1.0) > 22.0:
        items.append({"severity": "warning", "code": "TH-03", "title": "Dầm chính khung X khá nông (Lx/h > 22)", "detail": f"Lx/h = {L_x_mm/h_mb:.1f} ({cfg.main_beam_profile} vượt nhịp {g['width_x_m']:.1f} m) dễ vượt giới hạn võng L/250.", "fix": "Nâng dầm chính lên 1 cấp tiết diện (h ≈ Lx/16..Lx/18) và bật Liên hợp đinh Stud."})

    if int(g["num_stories"]) >= 3 and str(cfg.base_support) == "Khớp":
        items.append({"severity": "warning", "code": "TH-04", "title": "Nhà ≥ 3 tầng dùng chân cột Khớp", "detail": f"Công trình {g['num_stories']} tầng chân Khớp có độ cứng ngang yếu, dễ vượt lệch tầng [h/300] & P-Δ.", "fix": "Chuyển liên kết chân cột sang NGÀM 2 phương (8 bu-lông neo cấp 8.8)."})

    if float(g["total_height_m"]) / max(float(g["width_x_m"]), 1.0) > 3.5 and float(g["sec_col"].h_mm) < 250.0:
        items.append({"severity": "warning", "code": "TH-05", "title": "Nhà phố cao & hẹp ngang dùng cột nhỏ", "detail": f"Tỷ lệ H/Wx = {g['total_height_m']/g['width_x_m']:.2f} với cột {cfg.col_profile} dễ vượt chuyển vị ngang X.", "fix": "Nâng cột lên tối thiểu H250×250 hoặc H300×300 / SHS250×10."})

    if not items:
        items.append({"severity": "ok", "code": "TH-OK", "title": "Thông số đầu vào hợp lý theo TCVN 5575:2024", "detail": f"Nhịp Deck Ld={ld:.2f} m, tỷ lệ dầm Lx/h={L_x_mm/h_mb:.1f}, lớp BT trên sóng {h_above:.0f} mm.", "fix": "Sẵn sàng sang Bước 2–3 để chạy FEM & Phân tích Dao động riêng."})
    return items


# ==============================================================================
# C. BỘ GỢI Ý & ÁP DỤNG TIẾT DIỆN TỐI ƯU 1 CHẠM (BƯỚC 4)
# ==============================================================================
def optimize_zamil_sections(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Quét thang tiết diện vát tìm phương án Khung Zamil nhẹ nhất ĐẠT 100% ULS + SLS + P-Δ (D/C kinh tế 0.70–0.90)."""
    cfg: SteelZamilConfig = info.steel_zamil
    fem_cur = fem or run_zamil_fem_analysis(info, cfg)
    des_cur = design or run_zamil_design_checks(info, fem_result=fem_cur, cfg=cfg)
    cur_kg = float(fem_cur["mesh"]["geom"]["frame_main_steel_kg"]) * int(fem_cur["mesh"]["geom"]["num_frames"])
    cur_dc = float(des_cur["max_dc_ratio"])
    cur_ok = bool(des_cur["overall_ok"] and fem_cur["serviceability"]["drift_ok"] and fem_cur["serviceability"]["defl_ok"] and (des_cur.get("p_delta") or {}).get("ok", True))

    def _round50(v: float, lo: int, hi: int) -> int:
        return int(max(lo, min(hi, round(v / 50.0) * 50)))

    # Tạo danh sách ứng viên từ mảnh hơn (-20%) tới khỏe hơn (+60%) dựa trên khẩu độ thực tế
    L = float(cfg.span_m)
    presets = [
        # (h_cb, h_ct, bf_c, tw_c, tf_c, h_re, h_rm, h_rr, bf_r, tw_r, tf_r)
        (_round50(L * 11, 250, 500), _round50(L * 22, 450, 900), 180, 6, 10, _round50(L * 22, 450, 900), _round50(L * 14, 300, 600), _round50(L * 12, 250, 550), 180, 6, 10),
        (_round50(L * 13, 300, 550), _round50(L * 25, 500, 950), 200, 6, 10, _round50(L * 25, 500, 950), _round50(L * 16, 350, 650), _round50(L * 14, 300, 600), 200, 6, 10),
        (_round50(L * 14, 300, 600), _round50(L * 28, 550, 1050), 220, 8, 12, _round50(L * 28, 550, 1050), _round50(L * 17, 350, 700), _round50(L * 15, 300, 650), 200, 6, 12),
        (_round50(L * 15, 350, 650), _round50(L * 31, 600, 1150), 250, 8, 14, _round50(L * 31, 600, 1150), _round50(L * 19, 400, 750), _round50(L * 16, 350, 700), 220, 8, 12),
        (_round50(L * 17, 400, 750), _round50(L * 35, 700, 1250), 280, 10, 16, _round50(L * 35, 700, 1250), _round50(L * 21, 450, 850), _round50(L * 18, 400, 750), 250, 8, 14),
        (_round50(L * 20, 450, 850), _round50(L * 40, 800, 1400), 300, 10, 18, _round50(L * 40, 800, 1400), _round50(L * 24, 500, 950), _round50(L * 20, 450, 850), 280, 10, 16),
        (_round50(L * 22, 500, 950), _round50(L * 45, 900, 1500), 320, 12, 20, _round50(L * 45, 900, 1500), _round50(L * 27, 550, 1050), _round50(L * 22, 500, 950), 300, 10, 18),
    ]

    best: Optional[Dict[str, Any]] = None
    best_fallback: Optional[Dict[str, Any]] = None

    for pr in presets:
        c_try = copy.deepcopy(cfg)
        (
            c_try.col_h_bot_mm, c_try.col_h_top_mm, c_try.col_bf_mm, c_try.col_tw_mm, c_try.col_tf_mm,
            c_try.rafter_h_eave_mm, c_try.rafter_h_mid_mm, c_try.rafter_h_ridge_mm, c_try.rafter_bf_mm, c_try.rafter_tw_mm, c_try.rafter_tf_mm,
        ) = pr
        f_try = run_zamil_fem_analysis(info, c_try)
        d_try = run_zamil_design_checks(info, fem_result=f_try, cfg=c_try, force_source="2D")
        srv_t = f_try["serviceability"]
        pd_ok = bool((d_try.get("p_delta") or {}).get("ok", True))
        ok_all = bool(d_try["overall_ok"] and srv_t["drift_ok"] and srv_t["defl_ok"] and pd_ok)
        kg_try = float(f_try["mesh"]["geom"]["frame_main_steel_kg"]) * int(f_try["mesh"]["geom"]["num_frames"])
        dc_try = float(d_try["max_dc_ratio"])

        cand = {
            "ok": ok_all,
            "kg": round(kg_try, 1),
            "dc": round(dc_try, 3),
            "drift_mm": srv_t["drift_max_mm"],
            "defl_mm": srv_t["defl_max_mm"],
            "params": {
                "col_h_bot_mm": c_try.col_h_bot_mm, "col_h_top_mm": c_try.col_h_top_mm, "col_bf_mm": c_try.col_bf_mm, "col_tw_mm": c_try.col_tw_mm, "col_tf_mm": c_try.col_tf_mm,
                "rafter_h_eave_mm": c_try.rafter_h_eave_mm, "rafter_h_mid_mm": c_try.rafter_h_mid_mm, "rafter_h_ridge_mm": c_try.rafter_h_ridge_mm, "rafter_bf_mm": c_try.rafter_bf_mm, "rafter_tw_mm": c_try.rafter_tw_mm, "rafter_tf_mm": c_try.rafter_tf_mm,
            },
            "col_label": f"H({c_try.col_h_bot_mm}→{c_try.col_h_top_mm})×{c_try.col_bf_mm}×{c_try.col_tw_mm}×{c_try.col_tf_mm}",
            "raf_label": f"H({c_try.rafter_h_eave_mm}→{c_try.rafter_h_mid_mm}→{c_try.rafter_h_ridge_mm})×{c_try.rafter_bf_mm}×{c_try.rafter_tw_mm}×{c_try.rafter_tf_mm}",
        }
        if ok_all and dc_try <= 0.94:
            if best is None or cand["kg"] < best["kg"]:
                best = cand
        if best_fallback is None or cand["dc"] < best_fallback["dc"]:
            best_fallback = cand

    chosen = best or best_fallback
    assert chosen is not None
    # Nếu phương án hiện tại đã đạt & nhẹ hơn phương án tìm được -> giữ hiện tại là tối ưu
    already_optimal = cur_ok and (0.68 <= cur_dc <= 0.94) and (cur_kg <= chosen["kg"] * 1.03)
    delta_kg = round(chosen["kg"] - cur_kg, 1)
    delta_pct = round((delta_kg / max(cur_kg, 1.0)) * 100.0, 1)

    return {
        "already_optimal": already_optimal,
        "found_passing": bool(chosen["ok"]),
        "cur_ok": cur_ok,
        "cur_dc": round(cur_dc, 3),
        "cur_kg": round(cur_kg, 1),
        "cur_col": f"H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}",
        "cur_raf": f"H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}",
        "opt_dc": chosen["dc"],
        "opt_kg": chosen["kg"],
        "opt_col": chosen["col_label"],
        "opt_raf": chosen["raf_label"],
        "opt_drift_mm": chosen["drift_mm"],
        "opt_defl_mm": chosen["defl_mm"],
        "delta_kg": delta_kg,
        "delta_pct": delta_pct,
        "opt_params": chosen["params"],
    }


def _discover_townhouse_profile_lists() -> Tuple[List[str], List[str]]:
    """Đọc chính xác danh mục cột (H/SHS) & dầm (I) hợp lệ từ core.steel.townhouse_geometry (lọc chặt regex)."""
    import re
    import core.steel.townhouse_geometry as tg

    re_col = re.compile(r"^(?:H|SHS)\d+x\d+")
    re_beam = re.compile(r"^I\d+x\d+")
    col_pool: Dict[str, Any] = {}
    beam_pool: Dict[str, Any] = {}

    for name, val in vars(tg).items():
        if name.startswith("__") or not isinstance(val, dict) or not val:
            continue
        for k, v in val.items():
            if not isinstance(k, str):
                continue
            if re_col.match(k):
                col_pool[k] = v
            elif re_beam.match(k):
                beam_pool[k] = v

    def _wt(entry: Any) -> float:
        if hasattr(entry, "weight_kg_m"):
            return float(entry.weight_kg_m)
        if isinstance(entry, dict):
            if "kg_m" in entry or "weight_kg_m" in entry:
                return float(entry.get("kg_m", entry.get("weight_kg_m", 50.0)))
            if "h_mm" in entry and "bf_mm" in entry:
                h, bf, tw, tf = float(entry["h_mm"]), float(entry["bf_mm"]), float(entry.get("tw_mm", 8)), float(entry.get("tf_mm", 12))
                return (2 * bf * tf + max(0.0, h - 2 * tf) * tw) * 7.85e-3
            if "b_mm" in entry and "t_mm" in entry:
                b, t = float(entry["b_mm"]), float(entry["t_mm"])
                return (b * b - max(0.0, b - 2 * t) ** 2) * 7.85e-3
        if isinstance(entry, (tuple, list)) and len(entry) >= 4:
            h, bf, tw, tf = float(entry[0]), float(entry[1]), float(entry[2]), float(entry[3])
            return (2 * bf * tf + max(0.0, h - 2 * tf) * tw) * 7.85e-3
        return 50.0

    cols = sorted(col_pool.keys(), key=lambda k: _wt(col_pool[k]))
    beams = sorted(beam_pool.keys(), key=lambda k: _wt(beam_pool[k]))
    if not cols:
        cols = ["H200x200x8x12", "H250x250x9x14", "H300x300x10x15", "H350x350x12x19", "H400x400x13x21", "SHS300x300x12", "SHS350x350x14"]
    if not beams:
        beams = ["I200x100x5.5x8", "I250x125x6x9", "I300x150x6.5x9", "I350x175x7x11", "I400x200x8x13"]
    return cols, beams


def optimize_townhouse_sections(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Quét danh mục thép hình H/SHS & I tìm tổ hợp (Cột, Dầm chính, Dầm dọc, Dầm phụ, Stud) nhẹ nhất ĐẠT 100% ULS + SLS + P-Δ."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    fem_cur = fem or run_steel_townhouse_fem(info, cfg)
    des_cur = design or run_steel_townhouse_design(info, fem_result=fem_cur, cfg=cfg)
    cur_g = fem_cur["geom"]

    def _est_frame_kg(g: Dict[str, Any]) -> float:
        n_st = int(g["num_stories"])
        n_bx, n_by = int(g["num_bays_x"]), int(g["num_bays_y"])
        sb_cnt = int(g.get("sec_beam_count_per_bay", 1))
        return round(
            int(g["n_cols_plan"]) * float(g["total_height_m"]) * g["sec_col"].weight_kg_m
            + n_st * (n_by + 1) * float(g["width_x_m"]) * g["sec_mb"].weight_kg_m
            + n_st * (n_bx + 1) * float(g["total_length_y_m"]) * g["sec_tb"].weight_kg_m
            + n_st * n_by * sb_cnt * float(g["width_x_m"]) * g["sec_sb"].weight_kg_m,
            1,
        )

    cur_kg = _est_frame_kg(cur_g)
    cur_dc = float(des_cur["max_dc_ratio"])
    srv_c = fem_cur["serviceability"]
    cur_ok = bool(des_cur["overall_ok"] and srv_c["drift_x_ok"] and srv_c["drift_y_ok"] and (des_cur.get("p_delta") or {}).get("ok", True))

    cols_cat, beams_cat = _discover_townhouse_profile_lists()

    # 1. Chọn dầm phụ Sàn Deck nhẹ nhất đạt bền + võng + stud + dao động bước chân AISC DG11
    chosen_sb = cfg.sec_beam_profile
    sb_cur = next((b for b in des_cur["beam_checks"] if "phụ" in str(b.get("label", "")).lower()), None)
    vib_cur_ok = bool((des_cur.get("footfall_vibration") or {}).get("ok", True))
    if (sb_cur is not None and not sb_cur.get("ok", True)) or (not vib_cur_ok):
        sb_strength_fallback = None
        for sb_try in beams_cat:
            c_sb = copy.deepcopy(cfg)
            c_sb.sec_beam_profile = sb_try
            f_sb = run_steel_townhouse_fem(info, c_sb)
            d_sb = run_steel_townhouse_design(info, fem_result=f_sb, cfg=c_sb, force_source="2D")
            sb_c = next((b for b in d_sb["beam_checks"] if "phụ" in str(b.get("label", "")).lower()), None)
            sb_ok_try = sb_c is None or bool(sb_c.get("ok", True))
            vib_ok_try = bool((d_sb.get("footfall_vibration") or {}).get("ok", True))
            if sb_ok_try and sb_strength_fallback is None:
                sb_strength_fallback = sb_try
            if sb_ok_try and vib_ok_try:
                chosen_sb = sb_try
                break
        else:
            if sb_strength_fallback is not None:
                chosen_sb = sb_strength_fallback

    # 2. Quét lưới (Cột H/SHS, Dầm chính I, Dầm dọc I) — nếu chỉ vướng stud_ok thì tự siết bước Stud
    best_econ: Optional[Dict[str, Any]] = None
    best_any_ok: Optional[Dict[str, Any]] = None
    best_fb: Optional[Dict[str, Any]] = None

    for c_prof in cols_cat:
        for b_idx, mb_prof in enumerate(beams_cat):
            tb_candidates = [beams_cat[max(0, b_idx - 1)]]
            if mb_prof not in tb_candidates:
                tb_candidates.append(mb_prof)
            for tb_prof in tb_candidates:
                c_try = copy.deepcopy(cfg)
                c_try.col_profile = c_prof
                c_try.main_beam_profile = mb_prof
                c_try.tie_beam_profile = tb_prof
                c_try.sec_beam_profile = chosen_sb
                f_try = run_steel_townhouse_fem(info, c_try)
                d_try = run_steel_townhouse_design(info, fem_result=f_try, cfg=c_try, force_source="2D")

                # Nếu dầm đạt bền/võng nhưng thiếu đinh Stud -> tự thử bước Stud dày hơn (150 -> 120 -> 100 mm)
                if c_try.is_composite and any((not b.get("stud_ok", True)) and b.get("max_dc", 9.0) <= 1.0 for b in d_try["beam_checks"]):
                    for sp_try in (150, 120, 100):
                        if sp_try < int(c_try.stud_spacing_mm):
                            c_try.stud_spacing_mm = sp_try
                            d_try = run_steel_townhouse_design(info, fem_result=f_try, cfg=c_try, force_source="2D")
                            if all(b.get("stud_ok", True) for b in d_try["beam_checks"]):
                                break

                srv_t = f_try["serviceability"]
                pd_ok = bool((d_try.get("p_delta") or {}).get("ok", True))
                seis_ok = bool((d_try.get("seismic") or {}).get("ok", True))
                vib_d = d_try.get("footfall_vibration") or {}
                vib_ok = bool(vib_d.get("ok", True))
                col_ok = all(r["ok"] for r in d_try["column_checks"])
                bm_ok = all(r["ok"] for r in d_try["beam_checks"])
                ok_frame = bool(col_ok and bm_ok and srv_t["drift_x_ok"] and srv_t["drift_y_ok"] and pd_ok and seis_ok)
                ok_all = bool(ok_frame and vib_ok)
                dc_frame = max(
                    max((r["dc_ratio"] for r in d_try["column_checks"]), default=0.0),
                    max((r["max_dc"] for r in d_try["beam_checks"]), default=0.0),
                )
                kg_try = _est_frame_kg(f_try["geom"])
                cand = {
                    "ok": ok_frame,
                    "ok_all": ok_all,
                    "seismic_ok": seis_ok,
                    "vib_ok": vib_ok,
                    "fn_Hz": float(vib_d.get("fn_Hz", 0.0) or 0.0),
                    "kg": kg_try,
                    "dc": round(dc_frame, 3),
                    "drift_x": srv_t["top_drift_x_mm"],
                    "drift_y": srv_t["top_drift_y_mm"],
                    "params": {
                        "col_profile": c_prof,
                        "main_beam_profile": mb_prof,
                        "tie_beam_profile": tb_prof,
                        "sec_beam_profile": chosen_sb,
                        "stud_spacing_mm": int(c_try.stud_spacing_mm),
                    },
                }
                if ok_frame:
                    if best_any_ok is None or (cand["ok_all"] and not best_any_ok.get("ok_all")) or (
                        cand["ok_all"] == best_any_ok.get("ok_all") and cand["kg"] < best_any_ok["kg"]
                    ):
                        best_any_ok = cand
                    if ok_all and dc_frame <= 0.95 and (best_econ is None or cand["kg"] < best_econ["kg"]):
                        best_econ = cand
                    if ok_all:
                        break
                if best_fb is None or cand["dc"] < best_fb["dc"]:
                    best_fb = cand

    chosen = best_econ or best_any_ok or best_fb
    assert chosen is not None
    already_optimal = cur_ok and (0.65 <= cur_dc <= 0.95) and (cur_kg <= chosen["kg"] * 1.03)
    delta_kg = round(chosen["kg"] - cur_kg, 1)
    delta_pct = round((delta_kg / max(cur_kg, 1.0)) * 100.0, 1)

    return {
        "already_optimal": already_optimal,
        "found_passing": bool(chosen["ok"]),
        "cur_ok": cur_ok,
        "cur_dc": round(cur_dc, 3),
        "cur_kg": cur_kg,
        "cur_col": cfg.col_profile,
        "cur_mb": cfg.main_beam_profile,
        "cur_tb": cfg.tie_beam_profile,
        "cur_sb": cfg.sec_beam_profile,
        "opt_dc": chosen["dc"],
        "opt_kg": chosen["kg"],
        "opt_col": chosen["params"]["col_profile"],
        "opt_mb": chosen["params"]["main_beam_profile"],
        "opt_tb": chosen["params"]["tie_beam_profile"],
        "opt_sb": chosen["params"]["sec_beam_profile"],
        "opt_stud_spacing_mm": chosen["params"]["stud_spacing_mm"],
        "opt_drift_x": chosen["drift_x"],
        "opt_drift_y": chosen["drift_y"],
        "delta_kg": delta_kg,
        "delta_pct": delta_pct,
        "opt_seismic_ok": bool(chosen.get("seismic_ok", True)),
        "opt_vib_ok": bool(chosen.get("vib_ok", True)),
        "opt_fn_Hz": float(chosen.get("fn_Hz", 0.0) or 0.0),
        "summary": (
            f"Cột {chosen['params']['col_profile']}, Dầm chính {chosen['params']['main_beam_profile']}, "
            f"Dầm dọc {chosen['params']['tie_beam_profile']}, Dầm phụ {chosen['params']['sec_beam_profile']} "
            f"(D/C={chosen['dc']}, fn={chosen.get('fn_Hz', 0.0):.2f} Hz)"
        ),
        "opt_params": chosen["params"],
    }
