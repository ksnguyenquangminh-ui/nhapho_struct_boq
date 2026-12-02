"""Tổ hợp tải trọng cơ bản & chất hoạt tải bất lợi (cách nhịp, bàn cờ, cách tầng, kề gối) theo TCVN 2737:2023."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class LoadCombination:
    code: str
    limit_state: str  # "TTGH1" | "TTGH2"
    description: str
    factors: Dict[str, float]  # Hệ số nhân cho TT, HT (toàn phần / cách nhịp / bàn cờ / cách tầng / kề gối), GIO_TRAI, GIO_PHAI


PATTERN_LIVE_COMBO_CODES = ("ULS-1a", "ULS-1b", "ULS-1c", "ULS-1d", "ULS-1e", "ULS-1f", "ULS-1g")
WIND_COMBO_CODES = ("ULS-2", "ULS-3", "ULS-4", "ULS-5", "ULS-6", "ULS-7", "SLS-3")
SEISMIC_COMBO_CODES = ("EQ-1", "EQ-2")


def get_standard_combinations(
    gamma_n: float = 1.0,
    include_live_patterns: bool = True,
    include_wind: bool = True,
    include_seismic: bool = False,
    psi_2: float = 0.30,
) -> List[LoadCombination]:
    """
    Trả về bộ tổ hợp tải trọng đầy đủ cho khung nhà phố dưới 7 tầng theo Điều 7 — TCVN 2737:2023:
    - TTGH1 (cơ bản): ULS-1 (toàn phần); khi include_wind=True bổ sung ULS-2..5 (psi_1=1.0, psi_2=0.9) và ULS-6..7 (0.9 TT_tc + Gió).
    - TTGH1 (chất hoạt tải bất lợi khung nhiều tầng / nhiều nhịp):
      + ULS-1a / ULS-1b: Hoạt tải cách nhịp (Nhịp lẻ / Nhịp chẵn — khung ≥ 2 nhịp).
      + ULS-1c / ULS-1d: Hoạt tải bàn cờ — Cách nhịp & cách tầng xen kẽ (khung ≥ 2 nhịp, ≥ 2 tầng).
      + ULS-1e / ULS-1f: Hoạt tải cách tầng — Tầng lẻ / Tầng chẵn (cả khung X 1 nhịp & khung Y nhiều nhịp).
      + ULS-1g: Hoạt tải 2 nhịp kề từng gối giữa (tối đa M⁻ gối — khung ≥ 3 nhịp).
    - TTGH2 (sử dụng): SLS-1, SLS-2; khi include_wind=True bổ sung SLS-3.
    """
    gn = round(gamma_n, 2)
    uls1_factors: Dict[str, float] = (
        {"TT": 1.0 * gn, "HT": 1.0 * gn, "GIO_TRAI": 0.0, "GIO_PHAI": 0.0}
        if include_wind
        else {"TT": 1.0 * gn, "HT": 1.0 * gn}
    )
    combos: List[LoadCombination] = [
        # --- TTGH1: TÍNH TOÁN BỀN (tải trọng tính toán) ---
        LoadCombination(
            "ULS-1",
            "TTGH1",
            "Tĩnh tải + Hoạt tải toàn phần (N_max cột & móng)",
            uls1_factors,
        ),
    ]

    if include_live_patterns:
        combos.extend(
            [
                LoadCombination(
                    "ULS-1a",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải cách nhịp — Nhịp lẻ (1, 3, 5... | khung ≥ 2 nhịp)",
                    {"TT": 1.0 * gn, "HT_NHIP_LE": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1b",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải cách nhịp — Nhịp chẵn (2, 4, 6... | khung ≥ 2 nhịp)",
                    {"TT": 1.0 * gn, "HT_NHIP_CHAN": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1c",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải bàn cờ (1) — Cách nhịp & cách tầng xen kẽ",
                    {"TT": 1.0 * gn, "HT_BAN_CO_1": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1d",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải bàn cờ (2) — Cách nhịp & cách tầng đảo pha",
                    {"TT": 1.0 * gn, "HT_BAN_CO_2": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1e",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải cách tầng — Tầng lẻ (T1, T3, T5... | cả khung X & Y)",
                    {"TT": 1.0 * gn, "HT_TANG_LE": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1f",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải cách tầng — Tầng chẵn (T2, T4, T6... | cả khung X & Y)",
                    {"TT": 1.0 * gn, "HT_TANG_CHAN": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-1g",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải 2 nhịp kề từng gối giữa (tối đa M⁻ gối | khung ≥ 3 nhịp)",
                    {"TT": 1.0 * gn, "HT_KE_GOI": 1.0 * gn},
                ),
            ]
        )

    if include_wind:
        combos.extend(
            [
                LoadCombination(
                    "ULS-2",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải (chủ đạo) + 0.9 Gió trái",
                    {"TT": 1.0 * gn, "HT": 1.0 * gn, "GIO_TRAI": 0.9 * gn, "GIO_PHAI": 0.0},
                ),
                LoadCombination(
                    "ULS-3",
                    "TTGH1",
                    "Tĩnh tải + Hoạt tải (chủ đạo) + 0.9 Gió phải",
                    {"TT": 1.0 * gn, "HT": 1.0 * gn, "GIO_TRAI": 0.0, "GIO_PHAI": 0.9 * gn},
                ),
                LoadCombination(
                    "ULS-4",
                    "TTGH1",
                    "Tĩnh tải + 0.9 Hoạt tải + Gió trái (chủ đạo)",
                    {"TT": 1.0 * gn, "HT": 0.9 * gn, "GIO_TRAI": 1.0 * gn, "GIO_PHAI": 0.0},
                ),
                LoadCombination(
                    "ULS-5",
                    "TTGH1",
                    "Tĩnh tải + 0.9 Hoạt tải + Gió phải (chủ đạo)",
                    {"TT": 1.0 * gn, "HT": 0.9 * gn, "GIO_TRAI": 0.0, "GIO_PHAI": 1.0 * gn},
                ),
                LoadCombination(
                    "ULS-6",
                    "TTGH1",
                    "0.9 Tĩnh tải tc + Gió trái (kiểm tra nhổ/lật/lệch tâm lớn)",
                    {"TT": 0.9, "HT": 0.0, "GIO_TRAI": 1.0 * gn, "GIO_PHAI": 0.0},
                ),
                LoadCombination(
                    "ULS-7",
                    "TTGH1",
                    "0.9 Tĩnh tải tc + Gió phải (kiểm tra nhổ/lật/lệch tâm lớn)",
                    {"TT": 0.9, "HT": 0.0, "GIO_TRAI": 0.0, "GIO_PHAI": 1.0 * gn},
                ),
            ]
        )

    if include_seismic:
        p2 = round(max(0.0, float(psi_2)), 2)
        combos.extend(
            [
                LoadCombination(
                    "EQ-1",
                    "TTGH1",
                    f"Tổ hợp đặc biệt Động đất (+): 1.0·TT_tc + {p2:.2f}·HT_tc + 1.0·ĐĐ (TCVN 9386:2012 §3.2.4)",
                    {"TT_TC": 1.0, "HT_TC": p2, "EQ_POS": 1.0, "EQ_NEG": 0.0},
                ),
                LoadCombination(
                    "EQ-2",
                    "TTGH1",
                    f"Tổ hợp đặc biệt Động đất (−): 1.0·TT_tc + {p2:.2f}·HT_tc − 1.0·ĐĐ (TCVN 9386:2012 §3.2.4)",
                    {"TT_TC": 1.0, "HT_TC": p2, "EQ_POS": 0.0, "EQ_NEG": 1.0},
                ),
            ]
        )

    # --- TTGH2: SỬ DỤNG / VÕNG / NỨT (tải trọng tiêu chuẩn) ---
    sls1_factors = {"TT_TC": 1.0, "HT_TC": 1.0, "GIO_TC": 0.0} if include_wind else {"TT_TC": 1.0, "HT_TC": 1.0}
    sls2_factors = {"TT_TC": 1.0, "HT_TC": 0.35, "GIO_TC": 0.0} if include_wind else {"TT_TC": 1.0, "HT_TC": 0.35}
    combos.extend(
        [
            LoadCombination(
                "SLS-1",
                "TTGH2",
                "Toàn phần tiêu chuẩn (Tĩnh tải tc + Hoạt tải tc)",
                sls1_factors,
            ),
            LoadCombination(
                "SLS-2",
                "TTGH2",
                "Dài hạn tiêu chuẩn (Tĩnh tải tc + 0.35 Hoạt tải tc)",
                sls2_factors,
            ),
        ]
    )
    if include_wind:
        combos.append(
            LoadCombination(
                "SLS-3",
                "TTGH2",
                "Kiểm tra chuyển vị đỉnh & áp lực móng do gió (Tĩnh tải tc + Gió tc)",
                {"TT_TC": 1.0, "HT_TC": 0.0, "GIO_TC": 1.0},
            )
        )
    return combos
