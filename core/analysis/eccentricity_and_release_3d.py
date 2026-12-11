"""Lõi toán học FEM 3D chuẩn ETABS: Insertion Point (Rigid End Offset) & Static Condensation (End Releases) — Đợt 103A.

Thuần Python + NumPy (0 import streamlit, 0 import ui).
- Giữ nút khung giải tích thẳng hàng, trực giao trên lưới trục (không bẻ xéo thanh).
- Biến đổi lệch tâm cứng T_off (12x12) tự sinh đúng mô-men lệch tâm cột M = N*e và xoắn dầm biên T = V*e.
- Khử tĩnh học (Static Condensation) cho giải phóng liên kết đầu dầm (pin_pin, semi_fixed, fixed_fixed, cantilever).
"""

from __future__ import annotations

from typing import Sequence, Tuple

import numpy as np


def _rigid_arm_6x6(ecc_xyz_m: Tuple[float, float, float]) -> np.ndarray:
    """Ma trận liên kết cứng 6x6 biến đổi chuyển vị nút giải tích J sang đầu thanh thực P (r = X_P - X_J).

    u_P = u_J + theta_J x r = u_J + [0, ez, -ey; -ez, 0, ex; ey, -ex, 0] @ theta_J
    theta_P = theta_J
    """
    ex, ey, ez = float(ecc_xyz_m[0]), float(ecc_xyz_m[1]), float(ecc_xyz_m[2])
    B = np.eye(6, dtype=float)
    B[0, 4] = ez
    B[0, 5] = -ey
    B[1, 3] = -ez
    B[1, 5] = ex
    B[2, 3] = ey
    B[2, 4] = -ex
    return B


def build_rigid_offset_transform_3d(
    ecc_i_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ecc_j_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> np.ndarray:
    """Ma trận biến đổi lệch tâm cứng 12x12 T_off trong hệ tọa độ toàn cục (u_phys = T_off @ u_joint)."""
    T_off = np.zeros((12, 12), dtype=float)
    T_off[0:6, 0:6] = _rigid_arm_6x6(ecc_i_m)
    T_off[6:12, 6:12] = _rigid_arm_6x6(ecc_j_m)
    return T_off


def has_nonzero_eccentricity(
    ecc_i_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ecc_j_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    tol: float = 1e-6,
) -> bool:
    return any(abs(float(v)) > tol for v in (*ecc_i_m, *ecc_j_m))


def apply_rigid_offset_3d(
    k_glob: np.ndarray,
    f_fix_glob: np.ndarray,
    ecc_i_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    ecc_j_m: Tuple[float, float, float] = (0.0, 0.0, 0.0),
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Biến đổi ma trận độ cứng toàn cục & vector lực ngàm quy đổi về nút trục giải tích.

    Trả về (k_joint, f_fix_joint, T_off).
    """
    T_off = build_rigid_offset_transform_3d(ecc_i_m, ecc_j_m)
    k_joint = T_off.T @ k_glob @ T_off
    f_fix_joint = T_off.T @ f_fix_glob
    return k_joint, f_fix_joint, T_off


def resolve_release_dofs_from_mode(end_release: str) -> Tuple[Tuple[int, ...], float]:
    """Ánh xạ chế độ End Release sang (các chỉ số DOF xoay địa phương giải phóng, hệ số ngàm fixity_factor).

    Trong hệ địa phương 3D của space_frame_solver_3d:
    - DOF 4: xoay ry tại đầu i (uốn đứng trong mặt phẳng x'-z')
    - DOF 10: xoay ry tại đầu j
    """
    mode = str(end_release or "semi_fixed").strip().lower()
    if mode == "pin_pin":
        return (4, 10), 0.0
    if mode == "semi_fixed":
        return (4, 10), 0.50
    return (), 1.0


def condense_local_stiffness_and_fef_3d(
    k_loc: np.ndarray,
    f_fix_loc: np.ndarray,
    release_dofs: Sequence[int],
    fixity_factor: float = 0.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Khử tĩnh học (Static Condensation) ma trận độ cứng 12x12 và vector lực ngàm địa phương 12x1.

    - fixity_factor <= 0.0: khớp lý tưởng (M = 0 tuyệt đối tại các DOF giải phóng).
    - 0.0 < fixity_factor < 1.0: khớp đàn hồi bán ngàm nối tiếp lò xo xoay S = (alpha/(1-alpha)) * (0.5 * k_rr_diag),
      bảo toàn tính đối xứng và xác định dương của ma trận độ cứng.
    """
    rel = sorted({int(d) for d in release_dofs if 0 <= int(d) < 12})
    alpha = max(0.0, min(1.0, float(fixity_factor)))
    if not rel or alpha >= 1.0 - 1e-9:
        return k_loc.copy(), f_fix_loc.copy()

    kept = [d for d in range(12) if d not in rel]
    k_cc = k_loc[np.ix_(kept, kept)]
    k_cr = k_loc[np.ix_(kept, rel)]
    k_rc = k_loc[np.ix_(rel, kept)]
    k_rr = k_loc[np.ix_(rel, rel)]
    f_c = f_fix_loc[kept]
    f_r = f_fix_loc[rel]

    k_out = np.zeros((12, 12), dtype=float)
    f_out = np.zeros(12, dtype=float)

    if alpha <= 1e-9:
        # Khớp hoàn hảo M = 0 tại các bậc tự do rel
        X = np.linalg.solve(k_rr, k_rc)
        y = np.linalg.solve(k_rr, f_r)
        k_out[np.ix_(kept, kept)] = k_cc - k_cr @ X
        f_out[kept] = f_c - k_cr @ y
        return k_out, f_out

    # Bán ngàm đàn hồi: lò xo xoay S nối tiếp đầu thanh
    diag_ref = np.maximum(0.5 * np.diag(k_rr), 1e-6)
    s_vals = (alpha / (1.0 - alpha)) * diag_ref
    S = np.diag(s_vals)
    A = k_rr + S
    A_inv_krc = np.linalg.solve(A, k_rc)
    A_inv_S = np.linalg.solve(A, S)
    A_inv_fr = np.linalg.solve(A, f_r)

    k_out[np.ix_(kept, kept)] = k_cc - k_cr @ A_inv_krc
    k_out[np.ix_(kept, rel)] = k_cr @ A_inv_S
    k_out[np.ix_(rel, kept)] = S @ A_inv_krc
    k_out[np.ix_(rel, rel)] = S - S @ A_inv_S

    f_out[kept] = f_c - k_cr @ A_inv_fr
    f_out[rel] = S @ A_inv_fr
    return k_out, f_out
