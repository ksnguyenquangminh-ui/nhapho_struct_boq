"""Dataclass mô hình phân tích khung 2D (FrameBuildConfig, Envelopes, Bundle) và hàm phân phối tải trọng."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple


@dataclass
class FrameBuildConfig:
    direction: str = "X"
    axis_index: int = 1
    slab_thickness_mm: int = 120
    beam_b_mm: int = 200
    beam_h_mm: int = 400
    col_b_mm: int = 200
    col_h_mm: int = 300
    wall_thickness_mm: int = 100
    wall_opening_ratio: float = 0.15
    perp_beam_wall_mm: int = 200
    include_wind: bool = True
    use_wall_layout: bool = True
    include_seismic: bool = False
    use_story_sections: bool = True  # Tự động lấy tiết diện từng dầm, cột từng tầng & chiều dày từng ô sàn từ Tab 1
    tie_beam_b_mm: int = 200
    tie_beam_h_mm: int = 350
    include_foundation_neck: bool = True


@dataclass
class BeamEnvelope:
    member_id: str
    story_name: str
    span_m: float
    b_mm: int
    h_mm: int
    M_left_neg_kNm: float
    M_right_neg_kNm: float
    M_mid_pos_kNm: float
    V_max_kN: float
    governing_combo: str
    beam_type: str = "Dầm chính"
    axis_label: str = ""
    base_label: str = ""
    active: bool = True
    M_left_pos_kNm: float = 0.0
    M_right_pos_kNm: float = 0.0
    T_max_kNm: float = 0.0


@dataclass
class ColumnEnvelope:
    member_id: str
    axis_label: str
    story_name: str
    height_m: float
    b_mm: int
    h_mm: int
    N_max_kN: float
    M_corr_Nmax_kNm: float
    M_max_kNm: float
    N_corr_Mmax_kN: float
    V_max_kN: float
    governing_combo: str
    # Bổ sung nội lực tách riêng 2 phương X & Y (mặc định 0 để tương thích ngược hoàn toàn)
    Mx_max_kNm: float = 0.0
    My_max_kNm: float = 0.0
    N_corr_Mx_kN: float = 0.0
    N_corr_My_kN: float = 0.0
    Vx_max_kN: float = 0.0
    Vy_max_kN: float = 0.0
    N_lt_kN: float = 0.0
    N_min_kN: float = 0.0
    M_corr_Nmin_kNm: float = 0.0


@dataclass
class StoryDriftCheck:
    story_name: str
    elevation_m: float
    story_height_m: float
    ux_top_mm: float
    delta_ux_mm: float
    limit_mm: float
    drift_ratio_inv: float
    ok: bool


@dataclass
class SupportReactionEnvelope:
    node_id: int
    axis_label: str
    N_max_kN: float
    M_max_kNm: float
    H_max_kN: float
    governing_combo: str
    # Bổ sung phản lực 2 phương (ULS & SLS) cho thiết kế Móng đồng bộ TCVN 9362 & 10304
    N_std_kN: float = 0.0
    Mx_max_kNm: float = 0.0
    My_max_kNm: float = 0.0
    Hx_max_kN: float = 0.0
    Hy_max_kN: float = 0.0
    Mx_std_kNm: float = 0.0
    My_std_kNm: float = 0.0
    N_lt_std_kN: float = 0.0
    N_lt_des_kN: float = 0.0
    N_min_kN: float = 0.0


@dataclass
class FrameAnalysisBundle:
    config: FrameBuildConfig
    nodes: List[FrameNode]
    members: List[FrameMember]
    combo_solutions: Dict[str, FrameSolution]
    beam_envelopes: List[BeamEnvelope]
    column_envelopes: List[ColumnEnvelope]
    support_envelopes: List[SupportReactionEnvelope]
    max_wind_drift_mm: float = 0.0
    drift_limit_mm: float = 0.0
    beam_load_details: List[Dict[str, Any]] = field(default_factory=list)
    combo_applied_loads: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    frame_title: str = ""
    sls_gravity_solution: FrameSolution | None = None
    basic_load_cases: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    neck_column_envelopes: List[ColumnEnvelope] = field(default_factory=list)
    tie_beam_envelopes: List[BeamEnvelope] = field(default_factory=list)
    foundation_neck_height_m: float = 0.0
    story_drift_checks: List[StoryDriftCheck] = field(default_factory=list)
    seismic_summary: Dict[str, Any] = field(default_factory=dict)

def _rect_overlap_area(
    ax0: float, ay0: float, ax1: float, ay1: float,
    bx0: float, by0: float, bx1: float, by1: float,
) -> float:
    return max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))


def _split_slab_load_to_beam_and_col(
    q_kN_m2: float, span_beam_m: float, perp_span_m: float
) -> Tuple[float, float]:
    """
    Quy đổi tải nửa ô sàn (span_beam_m × perp_span_m/2) sang:
    - udl_beam (kN/m): tải phân bố đều tương đương mô-men trên dầm (tách rõ sàn 1 phương r>2 & 2 phương r<=2).
    - p_col_each (kN): phần tải còn lại truyền qua dầm vuông góc vào mỗi đầu cột.
    Bảo toàn tuyệt đối: udl_beam * span_beam_m + 2 * p_col_each == 0.5 * q_kN_m2 * span_beam_m * perp_span_m.
    """
    if perp_span_m <= 1e-6 or span_beam_m <= 1e-6 or abs(q_kN_m2) <= 1e-9:
        return 0.0, 0.0

    half_total_load_kN = q_kN_m2 * span_beam_m * (perp_span_m / 2.0)
    l1, l2 = min(span_beam_m, perp_span_m), max(span_beam_m, perp_span_m)
    ratio = l2 / max(l1, 1e-6)

    if ratio > 2.0:
        if span_beam_m >= perp_span_m:
            udl_beam = q_kN_m2 * (perp_span_m / 2.0)
        else:
            udl_beam = 0.0
    elif span_beam_m <= perp_span_m:
        udl_beam = q_kN_m2 * span_beam_m / 3.0
    else:
        beta = perp_span_m / (2.0 * span_beam_m)
        udl_beam = (q_kN_m2 * perp_span_m / 2.0) * (1.0 - (4.0 / 3.0) * (beta ** 2))

    beam_applied_kN = udl_beam * span_beam_m
    remaining_kN = max(0.0, half_total_load_kN - beam_applied_kN)
    return round(udl_beam, 4), round(remaining_kN / 2.0, 4)


def _rebalance_non_negative_nodal(raw_vals: List[float]) -> List[float]:
    """Đảm bảo mọi lực nút hướng xuống >= 0 trong khi vẫn bảo toàn chính xác tổng lực của cả tầng."""
    if not raw_vals:
        return []
    total = sum(raw_vals)
    if total <= 0.0:
        return [0.0 for _ in raw_vals]
    if all(v >= 0.0 for v in raw_vals):
        return list(raw_vals)

    deficit = sum(-v for v in raw_vals if v < 0.0)
    pos_sum = sum(v for v in raw_vals if v > 0.0)
    if pos_sum <= 1e-9:
        return [0.0 for _ in raw_vals]

    out: List[float] = []
    for v in raw_vals:
        if v <= 0.0:
            out.append(0.0)
        else:
            out.append(max(0.0, v - deficit * (v / pos_sum)))
    return out



def _merge_member_point_loads(
    pts_a: List[Tuple[float, float]],
    f_a: float,
    pts_b: List[Tuple[float, float]],
    f_b: float,
) -> List[Tuple[float, float]]:
    """Gộp các lực tập trung cùng tọa độ a_m (sai số <= 1mm) trên 1 thanh dầm."""
    merged: List[List[float]] = []
    for pts, fac in ((pts_a, f_a), (pts_b, f_b)):
        if abs(fac) <= 1e-9 or not pts:
            continue
        for a_m, p_kN in pts:
            val = float(fac) * float(p_kN)
            if abs(val) <= 1e-9:
                continue
            found = False
            for item in merged:
                if abs(item[0] - float(a_m)) <= 1e-3:
                    item[1] += val
                    found = True
                    break
            if not found:
                merged.append([float(a_m), val])
    return [(round(a, 4), round(p, 4)) for a, p in sorted(merged, key=lambda t: t[0]) if abs(p) > 1e-6]
