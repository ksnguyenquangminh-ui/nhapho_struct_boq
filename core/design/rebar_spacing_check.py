"""
core/design/rebar_spacing_check.py
Kiểm tra khoảng hở thông thủy cốt thép t0 chống kẹt đá bê tông, tự động tách 2 lớp thép đối xứng
và tính chính xác trọng tâm nhóm thép a_tt & chiều cao làm việc thực tế h0_eff cho Dầm và Cột
theo TCVN 5574:2018 Mục 10.3.1 & 10.3.8.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM


def _bar_area(n: int, d_mm: int) -> float:
    return max(0, int(n)) * math.pi * (max(0, int(d_mm)) ** 2) / 4.0


@dataclass
class BeamRebarLayoutCheck:
    """Kết quả kiểm tra khoảng hở thông thủy, phân lớp thép và chiều cao làm việc thực tế h0 cho tiết diện Dầm."""

    b_mm: int
    h_mm: int
    is_top: bool
    layers_used: int
    layer1_count: int
    layer1_diam_mm: int
    layer2_count: int
    layer2_diam_mm: int
    clear_spacing_l1_mm: float
    clear_spacing_l2_mm: float
    min_clear_req_mm: float
    vertical_clear_mm: float
    a_eff_mm: float
    h0_eff_mm: float
    spacing_ok: bool
    auto_split_2layers: bool
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ColumnRebarLayoutCheck:
    """Kết quả kiểm tra khoảng hở thông thủy cốt thép dọc chu vi Cột & chiều cao làm việc thực tế h0x, h0y."""

    b_mm: int
    h_mm: int
    n_bars: int
    diam_mm: int
    clear_spacing_b_mm: float
    clear_spacing_h_mm: float
    min_clear_mm: float
    min_clear_req_mm: float
    a_eff_mm: float
    h0_x_mm: float
    h0_y_mm: float
    spacing_ok: bool
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def check_beam_rebar_layout_tcvn(
    b_mm: int,
    h_mm: int,
    main_count: int,
    main_diam_mm: int,
    add_count: int = 0,
    add_diam_mm: int = 0,
    stirrup_diam_mm: int = 8,
    is_top: bool = False,
    cover_mm: float | None = None,
) -> BeamRebarLayoutCheck:
    """
    Kiểm tra khoảng hở thông thủy t0 & tự tách 2 lớp thép dầm theo TCVN 5574:2018 §10.3.1:
    - Thép lớp dưới: t0 >= max(25 mm, d_max); khoảng hở đứng giữa 2 lớp tv >= max(25 mm, d_max).
    - Thép lớp trên: t0 >= max(30 mm, d_max); khoảng hở đứng giữa 2 lớp tv >= max(30 mm, d_max).
    - Tính chính xác trọng tâm nhóm thép a_tt = (As1*a1 + As2*a2) / (As1 + As2) -> h0_eff = h - a_tt.
    """
    b = max(100, int(b_mm))
    h = max(150, int(h_mm))
    cov = float(cover_mm if cover_mm is not None else MIN_CONCRETE_COVER_MM["beam"])
    d_st = max(6, int(stirrup_diam_mm or 8))
    avail_w = float(b) - 2.0 * (cov + d_st)

    mc = max(2, int(main_count or 2))
    md = max(10, int(main_diam_mm or 14))
    ac = max(0, int(add_count or 0))
    ad = max(0, int(add_diam_mm or 0)) if ac > 0 else 0

    d_max = max(md, ad)
    min_req = float(max(30, d_max) if is_top else max(25, d_max))

    # 1. Thử xếp toàn bộ (mc + ac) thanh trên HÀNG 1
    n_tot = mc + ac
    sum_d_all = mc * md + ac * ad
    clear_all = (avail_w - sum_d_all) / max(1, n_tot - 1)
    if clear_all >= min_req - 1e-6:
        # 1 lớp đạt chuẩn: tính a_eff theo trung bình diện tích (nếu d_main != d_add)
        a1_m = cov + d_st + 0.5 * md
        if ac > 0 and ad > 0:
            as_m = _bar_area(mc, md)
            as_a = _bar_area(ac, ad)
            a1_a = cov + d_st + 0.5 * ad
            a_eff = (as_m * a1_m + as_a * a1_a) / max(as_m + as_a, 1e-6)
        else:
            a_eff = a1_m
        h0_eff = max(60.0, float(h) - a_eff)
        return BeamRebarLayoutCheck(
            b_mm=b,
            h_mm=h,
            is_top=is_top,
            layers_used=1,
            layer1_count=n_tot,
            layer1_diam_mm=md,
            layer2_count=0,
            layer2_diam_mm=0,
            clear_spacing_l1_mm=round(clear_all, 1),
            clear_spacing_l2_mm=0.0,
            min_clear_req_mm=min_req,
            vertical_clear_mm=0.0,
            a_eff_mm=round(a_eff, 1),
            h0_eff_mm=round(h0_eff, 1),
            spacing_ok=True,
            auto_split_2layers=False,
            note=f"1 lớp đạt khe hở t0={clear_all:.1f}mm ≥ {min_req:.0f}mm (h0={h0_eff:.0f}mm)",
        )

    # 2. Không đủ khe hở xếp chung 1 hàng -> Tách sang 2 lớp thép đối xứng
    if ac > 0 and ad > 0:
        n1, d1 = mc, md
        n2, d2 = ac, ad
    else:
        # Người dùng / hệ thống chọn nhiều thanh cùng đường kính (VD: 4Ø20 trên b=200) -> tách tối ưu Hàng 1 & Hàng 2
        n1 = max(2, int(math.ceil(mc / 2.0)))
        n2 = max(0, mc - n1)
        # Nếu n1 vẫn chưa đủ khe hở (VD 5Ø20 -> 3+2 mà 3Ø20 kẹt trên b=200) thử giảm n1 nếu hợp lệ
        while n1 > 2 and ((avail_w - n1 * md) / max(1, n1 - 1) < min_req - 1e-6) and (n2 + 1 <= n1 - 1):
            n1 -= 1
            n2 += 1
        d1, d2 = md, md

    clear_l1 = (avail_w - n1 * d1) / max(1, n1 - 1)
    clear_l2 = (avail_w - n2 * d2) / max(1, n2 - 1) if n2 >= 2 else avail_w
    tv_mm = min_req  # Khoảng hở đứng giữa mép 2 lớp theo TCVN 5574:2018 §10.3.1

    a1 = cov + d_st + 0.5 * d1
    a2 = cov + d_st + float(d1) + tv_mm + 0.5 * d2
    as1 = _bar_area(n1, d1)
    as2 = _bar_area(n2, d2)
    a_eff = (as1 * a1 + as2 * a2) / max(as1 + as2, 1e-6) if n2 > 0 else a1
    h0_eff = max(60.0, float(h) - a_eff)

    # Kiểm tra cả 2 lớp: Hàng 1 đủ t0, Hàng 2 đối xứng >= 2 thanh (nếu n2 > 0) và đủ t0, h0 không giảm quá sâu
    l1_ok = clear_l1 >= min_req - 1e-6
    l2_ok = (n2 == 0) or (n2 >= 2 and n2 <= n1 and clear_l2 >= min_req - 1e-6)
    h0_ok = h0_eff >= max(80.0, 0.55 * h)
    ok_2l = l1_ok and l2_ok and h0_ok

    if ok_2l:
        note = (
            f"Tự tách 2 lớp ({n1}Ø{d1} + {n2}Ø{d2}, t0={clear_l1:.1f}mm ≥ {min_req:.0f}mm) "
            f"→ a_tt={a_eff:.1f}mm, h0={h0_eff:.1f}mm"
        )
    else:
        reasons = []
        if not l1_ok:
            reasons.append(f"Hàng 1 kẹt đá t0={clear_l1:.1f}mm < {min_req:.0f}mm")
        if not l2_ok:
            if n2 == 1:
                reasons.append("Hàng 2 có 1 thanh lẻ (không đối xứng sát nhánh đai)")
            else:
                reasons.append(f"Hàng 2 kẹt đá t0={clear_l2:.1f}mm < {min_req:.0f}mm")
        if not h0_ok:
            reasons.append(f"h0={h0_eff:.0f}mm quá nhỏ so với chiều cao dầm")
        note = "KHÔNG ĐẠT khe hở chống kẹt đá: " + "; ".join(reasons)

    return BeamRebarLayoutCheck(
        b_mm=b,
        h_mm=h,
        is_top=is_top,
        layers_used=2 if n2 > 0 else 1,
        layer1_count=n1,
        layer1_diam_mm=d1,
        layer2_count=n2,
        layer2_diam_mm=d2,
        clear_spacing_l1_mm=round(clear_l1, 1),
        clear_spacing_l2_mm=round(clear_l2, 1) if n2 >= 2 else 0.0,
        min_clear_req_mm=min_req,
        vertical_clear_mm=tv_mm if n2 > 0 else 0.0,
        a_eff_mm=round(a_eff, 1),
        h0_eff_mm=round(h0_eff, 1),
        spacing_ok=ok_2l,
        auto_split_2layers=(ac == 0 and n2 > 0),
        note=note,
    )


def check_column_rebar_layout_tcvn(
    b_mm: int,
    h_mm: int,
    n_bars: int,
    diam_mm: int,
    stirrup_diam_mm: int = 8,
    cover_mm: float | None = None,
) -> ColumnRebarLayoutCheck:
    """
    Kiểm tra khoảng hở thông thủy t0 giữa các thanh thép dọc chu vi Cột (TCVN 5574:2018 §10.3.1):
    - Khoảng hở tối thiểu chống kẹt đá cốt liệu 1×2: t0 >= max(30 mm, d).
    - Khuyến nghị thi công thuận lợi đầm dùi: t0 >= 50 mm.
    - Đồng thời tính chính xác a_eff = c + d_đai + d/2 -> h0_x = h - a_eff, h0_y = b - a_eff.
    """
    b = max(150, int(b_mm))
    h = max(150, int(h_mm))
    n = max(4, int(n_bars or 4))
    d = max(12, int(diam_mm or 14))
    d_st = max(6, int(stirrup_diam_mm or 8))
    cov = float(cover_mm if cover_mm is not None else MIN_CONCRETE_COVER_MM["column"])

    # Phân bố thanh trung gian giống quy tắc mặt cắt CAD / 3D
    rem = max(0, n - 4)
    n_h_mid, n_b_mid = 0, 0
    while rem >= 2:
        if n_h_mid <= n_b_mid + (1 if h >= 1.2 * b else 0):
            n_h_mid += 1
        else:
            n_b_mid += 1
        rem -= 2

    n_along_h = 2 + n_h_mid
    n_along_b = 2 + n_b_mid

    avail_h = float(h) - 2.0 * (cov + d_st)
    avail_b = float(b) - 2.0 * (cov + d_st)
    clear_h = (avail_h - n_along_h * d) / max(1, n_along_h - 1)
    clear_b = (avail_b - n_along_b * d) / max(1, n_along_b - 1)
    min_clear = min(clear_h, clear_b)

    req_clear = float(max(30, d))
    a_eff = cov + d_st + 0.5 * d
    h0_x = max(80.0, float(h) - a_eff)
    h0_y = max(80.0, float(b) - a_eff)
    ok = min_clear >= req_clear - 1e-6

    if not ok:
        note = f"Kẹt đá cốt thép cột: t0={min_clear:.1f}mm < {req_clear:.0f}mm (TCVN 5574 §10.3.1) — tăng tiết diện hoặc giảm số thanh"
    elif min_clear < 50.0:
        note = f"Đạt tối thiểu TCVN (t0={min_clear:.1f}mm ≥ {req_clear:.0f}mm, đầm kỹ đầu cột vì < 50mm)"
    else:
        note = f"Đạt chuẩn thông thủy cột (t0={min_clear:.1f}mm ≥ 50mm)"

    return ColumnRebarLayoutCheck(
        b_mm=b,
        h_mm=h,
        n_bars=n,
        diam_mm=d,
        clear_spacing_b_mm=round(clear_b, 1),
        clear_spacing_h_mm=round(clear_h, 1),
        min_clear_mm=round(min_clear, 1),
        min_clear_req_mm=req_clear,
        a_eff_mm=round(a_eff, 1),
        h0_x_mm=round(h0_x, 1),
        h0_y_mm=round(h0_y, 1),
        spacing_ok=ok,
        note=note,
    )
