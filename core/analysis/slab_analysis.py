"""Phân tích nội lực ô sàn 1 phương, 2 phương và sàn công xôn (ban công)."""

from dataclasses import dataclass
from typing import Dict, List, Tuple

# Bảng tra hệ số mô men đàn hồi ô sàn 2 phương (v = 0.2) theo tỷ số r = l2 / l1
# Mỗi dòng: (r, alpha1_nhip_ngan, alpha2_nhip_dai, beta1_goi_ngan, beta2_goi_dai)
TWO_WAY_COEFF_TABLES: Dict[str, List[Tuple[float, float, float, float, float]]] = {
    "4_khop": [
        (1.0, 0.044, 0.044, 0.000, 0.000),
        (1.2, 0.062, 0.043, 0.000, 0.000),
        (1.4, 0.077, 0.039, 0.000, 0.000),
        (1.6, 0.090, 0.035, 0.000, 0.000),
        (1.8, 0.099, 0.032, 0.000, 0.000),
        (2.0, 0.107, 0.029, 0.000, 0.000),
    ],
    "4_ngam": [
        (1.0, 0.024, 0.024, 0.051, 0.051),
        (1.2, 0.032, 0.022, 0.064, 0.055),
        (1.4, 0.037, 0.019, 0.073, 0.057),
        (1.6, 0.040, 0.016, 0.078, 0.057),
        (1.8, 0.041, 0.014, 0.081, 0.057),
        (2.0, 0.042, 0.012, 0.083, 0.057),
    ],
    "3_ngam_1_khop": [
        (1.0, 0.028, 0.026, 0.058, 0.054),
        (1.2, 0.035, 0.024, 0.069, 0.057),
        (1.4, 0.039, 0.020, 0.076, 0.058),
        (1.6, 0.041, 0.017, 0.080, 0.058),
        (1.8, 0.042, 0.014, 0.082, 0.058),
        (2.0, 0.042, 0.012, 0.083, 0.058),
    ],
    "2_ngam_ke": [
        (1.0, 0.036, 0.036, 0.069, 0.069),
        (1.2, 0.047, 0.031, 0.085, 0.071),
        (1.4, 0.055, 0.027, 0.097, 0.072),
        (1.6, 0.061, 0.023, 0.105, 0.072),
        (1.8, 0.065, 0.020, 0.111, 0.072),
        (2.0, 0.068, 0.018, 0.115, 0.072),
    ],
}

EDGE_CONDITION_LABELS: Dict[str, str] = {
    "4_ngam": "4 cạnh ngàm (Ô giữa)",
    "3_ngam_1_khop": "3 cạnh ngàm, 1 cạnh khớp (Ô biên)",
    "2_ngam_ke": "2 cạnh kề ngàm, 2 cạnh khớp (Ô góc)",
    "4_khop": "4 cạnh kê tự do (Khớp)",
    "cong_xon": "Công xôn / Ban công (Ngàm 1 đầu theo cạnh Lx)",
}


@dataclass
class SlabInternalForces:
    slab_type: str       # "Sàn 2 phương" | "Sàn 1 phương" | "Sàn công xôn"
    l1_m: float          # Nhịp ngắn (hoặc nhịp vươn công xôn)
    l2_m: float          # Nhịp dài
    aspect_ratio: float  # r = l2 / l1
    M1_span_kNm_m: float # Mô men dương nhịp phương ngắn l1 (kN.m/m)
    M2_span_kNm_m: float # Mô men dương nhịp phương dài l2 (kN.m/m)
    MI_sup_kNm_m: float  # Độ lớn mô men âm gối phương ngắn l1 (kN.m/m)
    MII_sup_kNm_m: float # Độ lớn mô men âm gối phương dài l2 (kN.m/m)
    V_max_kN_m: float    # Lực cắt lớn nhất tại gối (kN/m)


def _interpolate_two_way(
    edge_condition: str, ratio: float
) -> Tuple[float, float, float, float]:
    table = TWO_WAY_COEFF_TABLES.get(edge_condition, TWO_WAY_COEFF_TABLES["4_ngam"])
    r = max(1.0, min(2.0, ratio))

    for i in range(len(table) - 1):
        r0, a10, a20, b10, b20 = table[i]
        r1, a11, a21, b11, b21 = table[i + 1]
        if r0 <= r <= r1:
            t = (r - r0) / (r1 - r0) if r1 > r0 else 0.0
            return (
                a10 + t * (a11 - a10),
                a20 + t * (a21 - a20),
                b10 + t * (b11 - b10),
                b20 + t * (b21 - b20),
            )
    _, a1, a2, b1, b2 = table[-1]
    return a1, a2, b1, b2


def analyze_slab_panel(
    lx_m: float,
    ly_m: float,
    q_design_kN_m2: float,
    edge_condition: str = "4_ngam",
    cantilever_edge_line_load_kN_m: float = 0.0,
) -> SlabInternalForces:
    """
    Tính mô men uốn (kN.m/m) và lực cắt (kN/m) trên dải bản rộng 1m.
    - Với công xôn: lx_m là nhịp vươn tự do, ly_m là chiều dài dải ban công.
    """
    if lx_m <= 0 or ly_m <= 0:
        raise ValueError("Kích thước ô sàn Lx, Ly phải lớn hơn 0.")

    # 1. Sàn công xôn (ban công, ô văng)
    if edge_condition == "cong_xon":
        l_cant = lx_m
        m_sup = round(
            0.5 * q_design_kN_m2 * (l_cant ** 2) + cantilever_edge_line_load_kN_m * l_cant,
            3,
        )
        v_max = round(q_design_kN_m2 * l_cant + cantilever_edge_line_load_kN_m, 3)
        return SlabInternalForces(
            slab_type="Sàn công xôn",
            l1_m=l_cant,
            l2_m=ly_m,
            aspect_ratio=round(ly_m / l_cant, 2),
            M1_span_kNm_m=0.0,
            M2_span_kNm_m=0.0,
            MI_sup_kNm_m=m_sup,
            MII_sup_kNm_m=0.0,
            V_max_kN_m=v_max,
        )

    l1 = min(lx_m, ly_m)
    l2 = max(lx_m, ly_m)
    ratio = round(l2 / l1, 2)

    # 2. Bản làm việc 1 phương (l2 / l1 > 2.0)
    if ratio > 2.0:
        if edge_condition == "4_khop":
            a1, b1 = 1.0 / 8.0, 0.0
        elif edge_condition in ("2_ngam_ke", "3_ngam_1_khop"):
            # Ô biên/góc có cạnh khớp: sơ đồ 1 đầu ngàm - 1 đầu khớp theo phương ngắn (M_nhịp = ql²/14.2, M_gối = ql²/8)
            a1, b1 = 1.0 / 14.2, 1.0 / 8.0
        else:  # 4_ngam: kể hoạt tải cách nhịp trên bản liên tục (M_nhịp = ql²/16, M_gối = ql²/12)
            a1, b1 = 1.0 / 16.0, 1.0 / 12.0

        m1 = round(a1 * q_design_kN_m2 * (l1 ** 2), 3)
        m_i = round(b1 * q_design_kN_m2 * (l1 ** 2), 3)
        v_max = round(0.5 * q_design_kN_m2 * l1, 3)
        return SlabInternalForces(
            slab_type="Sàn 1 phương",
            l1_m=l1,
            l2_m=l2,
            aspect_ratio=ratio,
            M1_span_kNm_m=m1,
            M2_span_kNm_m=0.0,
            MI_sup_kNm_m=m_i,
            MII_sup_kNm_m=0.0,
            V_max_kN_m=v_max,
        )

    # 3. Bản làm việc 2 phương (1.0 <= l2 / l1 <= 2.0)
    a1, a2, b1, b2 = _interpolate_two_way(edge_condition, ratio)
    m1 = round(a1 * q_design_kN_m2 * (l1 ** 2), 3)
    m2 = round(a2 * q_design_kN_m2 * (l1 ** 2), 3)
    m_i = round(b1 * q_design_kN_m2 * (l1 ** 2), 3)
    m_ii = round(b2 * q_design_kN_m2 * (l1 ** 2), 3)
    v_max = round(0.5 * q_design_kN_m2 * l1 * (1.0 - 0.5 / ratio), 3)

    return SlabInternalForces(
        slab_type="Sàn 2 phương",
        l1_m=l1,
        l2_m=l2,
        aspect_ratio=ratio,
        M1_span_kNm_m=m1,
        M2_span_kNm_m=m2,
        MI_sup_kNm_m=m_i,
        MII_sup_kNm_m=m_ii,
        V_max_kN_m=v_max,
    )