"""Tổ hợp tải trọng cơ bản theo TTGH1 (chịu lực) và TTGH2 (võng/nứt) - TCVN 2737:2023."""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class LoadCombination:
    code: str
    limit_state: str  # "TTGH1" | "TTGH2"
    description: str
    factors: Dict[str, float]  # Hệ số nhân cho TT, HT, GIO_TRAI, GIO_PHAI


def get_standard_combinations(gamma_n: float = 1.0) -> List[LoadCombination]:
    """
    Trả về bộ tổ hợp tải trọng tiêu chuẩn cho khung nhà phố dưới 7 tầng.
    Các hệ số tổ hợp: tải tạm thời chủ đạo psi_1 = 1.0, tải tạm thời thứ hai psi_2 = 0.9.
    """
    gn = round(gamma_n, 2)
    return [
        # --- TTGH1: TÍNH TOÁN BỀN (dùng tải trọng tính toán) ---
        LoadCombination(
            "ULS-1",
            "TTGH1",
            "Tĩnh tải + Hoạt tải toàn phần",
            {"TT": 1.0 * gn, "HT": 1.0 * gn, "GIO_TRAI": 0.0, "GIO_PHAI": 0.0},
        ),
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
            "Tĩnh tải + Gió trái (kiểm tra nhổ/lệch tâm lớn)",
            {"TT": 0.9 * gn, "HT": 0.0, "GIO_TRAI": 1.0 * gn, "GIO_PHAI": 0.0},
        ),
        LoadCombination(
            "ULS-7",
            "TTGH1",
            "Tĩnh tải + Gió phải (kiểm tra nhổ/lệch tâm lớn)",
            {"TT": 0.9 * gn, "HT": 0.0, "GIO_TRAI": 0.0, "GIO_PHAI": 1.0 * gn},
        ),
        # --- TTGH2: SỬ DỤNG / VÕNG / NỨT (dùng tải trọng tiêu chuẩn) ---
        LoadCombination(
            "SLS-1",
            "TTGH2",
            "Toàn phần tiêu chuẩn (Tĩnh tải tc + Hoạt tải tc)",
            {"TT_TC": 1.0, "HT_TC": 1.0, "GIO_TC": 0.0},
        ),
        LoadCombination(
            "SLS-2",
            "TTGH2",
            "Dài hạn tiêu chuẩn (Tĩnh tải tc + 0.35 Hoạt tải tc)",
            {"TT_TC": 1.0, "HT_TC": 0.35, "GIO_TC": 0.0},
        ),
        LoadCombination(
            "SLS-3",
            "TTGH2",
            "Kiểm tra chuyển vị đỉnh do gió (Tĩnh tải tc + Gió tc)",
            {"TT_TC": 1.0, "HT_TC": 0.0, "GIO_TC": 1.0},
        ),
    ]