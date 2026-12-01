"""
Lõi Thống kê chi tiết Cốt thép theo Số hiệu (BBS - Bar Bending Schedule),
sinh hình ảnh thanh thép SVG theo quy cách thi công Việt Nam và tối ưu cắt thép cây 11.7m.
"""

import base64
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

# Trọng lượng riêng tiêu chuẩn thép xây dựng theo TCVN 1651:2018 (kg/m)
REBAR_UNIT_WEIGHT_KG_M: Dict[int, float] = {
    6: 0.222,
    8: 0.395,
    10: 0.617,
    12: 0.888,
    14: 1.208,
    16: 1.578,
    18: 1.998,
    20: 2.466,
    22: 2.984,
    25: 3.853,
    28: 4.834,
    32: 6.313,
}

STANDARD_BAR_LENGTH_M = 11.70
COILED_MAX_DIAMETER_MM = 8


def get_rebar_unit_weight(diameter_mm: int) -> float:
    """Trả về trọng lượng riêng (kg/m) của thép đường kính d (mm) theo TCVN 1651:2018."""
    d = int(diameter_mm)
    return REBAR_UNIT_WEIGHT_KG_M.get(d, round(0.006165 * d * d, 3))


@dataclass
class RebarMarkItem:
    """Một dòng thống kê chi tiết ứng với 1 Số hiệu thanh thép (SH1, SH2...)."""

    mark: str                      # Số hiệu: SH1, SH2...
    component_group: str           # Nhóm cấu kiện: Móng / Cột / Dầm / Sàn / Cầu thang
    element_name: str              # Tên cấu kiện cụ thể: Dầm D1 (Lầu 1), Cột C1 (Trệt)...
    position_note: str             # Vị trí: Thép trên gối, Thép dưới nhịp, Đai đầu dầm...
    diameter_mm: int               # Đường kính d (mm)
    shape_code: str                # STRAIGHT | L_HOOK_1 | U_HOOK_2 | U_TOP_CAP | STIRRUP_135 | C_LINK_135 | STAIR_Z | Z_CHAIR
    dims_mm: Dict[str, int]        # Kích thước các đoạn (mm), vd: {"a": 4200, "b": 350, "c": 350}
    bar_length_mm: int             # Chiều dài khai triển 1 thanh L_ck (mm)
    bars_per_element: int          # Số thanh trong 1 cấu kiện
    element_count: int = 1         # Số lượng cấu kiện giống nhau
    source_tag: str = "Mặc định"   # "Người dùng chọn" | "Mặc định"
    steel_grade: str = "CB400-V"

    @property
    def total_bars(self) -> int:
        return max(0, int(self.bars_per_element) * int(self.element_count))

    @property
    def bar_length_m(self) -> float:
        return round(self.bar_length_mm / 1000.0, 3)

    @property
    def total_length_m(self) -> float:
        return round(self.bar_length_m * self.total_bars, 2)

    @property
    def unit_weight_kg_m(self) -> float:
        return get_rebar_unit_weight(self.diameter_mm)

    @property
    def total_weight_kg(self) -> float:
        return round(self.total_length_m * self.unit_weight_kg_m, 2)


def calc_developed_length_mm(shape_code: str, dims_mm: Dict[str, int], diameter_mm: int) -> int:
    """Tính chiều dài khai triển 1 thanh thép (mm) theo hình dáng uốn và móc neo TCVN 5574:2018."""
    d = max(6, int(diameter_mm))
    a = int(dims_mm.get("a", 0))
    b = int(dims_mm.get("b", 0))
    c = int(dims_mm.get("c", 0))
    hook_135 = max(10 * d, 75)

    if shape_code == "STRAIGHT":
        return max(100, a)
    if shape_code == "L_HOOK_1":
        return max(150, a + b)
    if shape_code in ("U_HOOK_2", "U_TOP_CAP", "STAIR_Z"):
        return max(200, a + b + c)
    if shape_code == "STIRRUP_135":
        return max(300, 2 * (a + b) + 2 * hook_135)
    if shape_code == "C_LINK_135":
        return max(200, a + 2 * hook_135)
    if shape_code == "Z_CHAIR":
        return max(250, a + 2 * b + 2 * c)
    return max(100, a + b + c)


def build_rebar_shape_svg(
    shape_code: str,
    dims_mm: Dict[str, int],
    diameter_mm: int,
    stroke_color: str = "#16a34a",
    text_color: str = "#0f172a",
    bg_color: str = "#ffffff",
) -> str:
    """Sinh chuỗi SVG mô tả hình dáng uốn thanh thép kèm kích thước các đoạn (mm)."""
    a = int(dims_mm.get("a", 0))
    b = int(dims_mm.get("b", 0))
    c = int(dims_mm.get("c", 0))
    hook = max(10 * int(diameter_mm), 75)

    body = ""
    if shape_code == "STRAIGHT":
        body = (
            f'<line x1="22" y1="36" x2="198" y2="36" stroke="{stroke_color}" stroke-width="3.2" stroke-linecap="round"/>'
            f'<text x="110" y="25" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
        )
    elif shape_code == "L_HOOK_1":
        body = (
            f'<polyline points="24,18 24,42 196,42" fill="none" stroke="{stroke_color}" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="112" y="34" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="30" y="25" text-anchor="start" font-size="10" font-weight="700" fill="{text_color}">{b}</text>'
        )
    elif shape_code == "U_HOOK_2":
        body = (
            f'<polyline points="26,18 26,44 194,44 194,18" fill="none" stroke="{stroke_color}" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="110" y="36" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="18" y="33" text-anchor="end" font-size="9.5" font-weight="700" fill="{text_color}">{b}</text>'
            f'<text x="202" y="33" text-anchor="start" font-size="9.5" font-weight="700" fill="{text_color}">{c}</text>'
        )
    elif shape_code == "U_TOP_CAP":
        body = (
            f'<polyline points="26,46 26,20 194,20 194,46" fill="none" stroke="{stroke_color}" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="110" y="14" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="18" y="38" text-anchor="end" font-size="9.5" font-weight="700" fill="{text_color}">{b}</text>'
            f'<text x="202" y="38" text-anchor="start" font-size="9.5" font-weight="700" fill="{text_color}">{c}</text>'
        )
    elif shape_code == "STIRRUP_135":
        body = (
            f'<rect x="64" y="15" width="92" height="34" rx="4" fill="none" stroke="{stroke_color}" stroke-width="2.8"/>'
            f'<line x1="66" y1="17" x2="77" y2="27" stroke="{stroke_color}" stroke-width="2.4" stroke-linecap="round"/>'
            f'<line x1="69" y1="15" x2="80" y2="25" stroke="{stroke_color}" stroke-width="2.4" stroke-linecap="round"/>'
            f'<text x="110" y="11" text-anchor="middle" font-size="10" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="163" y="36" text-anchor="start" font-size="10" font-weight="700" fill="{text_color}">{b}</text>'
            f'<text x="58" y="36" text-anchor="end" font-size="9" fill="#64748b">2×{hook}</text>'
        )
    elif shape_code == "C_LINK_135":
        body = (
            f'<polyline points="42,24 30,36 190,36 178,24" fill="none" stroke="{stroke_color}" stroke-width="3.0" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="110" y="29" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="110" y="51" text-anchor="middle" font-size="9" fill="#64748b">Móc 135°: 2×{hook}</text>'
        )
    elif shape_code == "STAIR_Z":
        body = (
            f'<polyline points="20,46 68,46 150,18 200,18" fill="none" stroke="{stroke_color}" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="44" y="40" text-anchor="middle" font-size="9.5" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="108" y="27" text-anchor="middle" font-size="10" font-weight="700" fill="{text_color}">{b}</text>'
            f'<text x="176" y="13" text-anchor="middle" font-size="9.5" font-weight="700" fill="{text_color}">{c}</text>'
        )
    elif shape_code == "Z_CHAIR":
        body = (
            f'<polyline points="26,46 58,46 72,18 148,18 162,46 194,46" fill="none" stroke="{stroke_color}" stroke-width="3.0" stroke-linejoin="round" stroke-linecap="round"/>'
            f'<text x="110" y="13" text-anchor="middle" font-size="10" font-weight="700" fill="{text_color}">{a}</text>'
            f'<text x="110" y="38" text-anchor="middle" font-size="9.5" fill="{text_color}">h={b} | chân={c}</text>'
        )
    else:
        body = (
            f'<line x1="22" y1="36" x2="198" y2="36" stroke="{stroke_color}" stroke-width="3.2"/>'
            f'<text x="110" y="25" text-anchor="middle" font-size="11" font-weight="700" fill="{text_color}">{a}</text>'
        )

    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="220" height="58" viewBox="0 0 220 58">'
        f'<rect width="220" height="58" rx="6" fill="{bg_color}" stroke="#cbd5e1" stroke-width="1"/>'
        f"{body}"
        "</svg>"
    )


def build_rebar_shape_data_uri(
    shape_code: str,
    dims_mm: Dict[str, int],
    diameter_mm: int,
    stroke_color: str = "#0d5c2f",
) -> str:
    """Chuyển hình ảnh thanh thép SVG sang Base64 Data URI để hiển thị trực tiếp trong st.dataframe ImageColumn."""
    svg = build_rebar_shape_svg(shape_code, dims_mm, diameter_mm, stroke_color=stroke_color)
    b64 = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return f"data:image/svg+xml;base64,{b64}"


def build_bbs_table_rows(items: List[RebarMarkItem]) -> List[Dict[str, Any]]:
    """Tạo danh sách dòng bảng thống kê chi tiết cốt thép theo từng số hiệu (có ảnh SVG)."""
    rows: List[Dict[str, Any]] = []
    for it in items:
        if it.total_bars <= 0:
            continue
        rows.append(
            {
                "Số hiệu": it.mark,
                "Nhóm CK": it.component_group,
                "Cấu kiện": it.element_name,
                "Vị trí": it.position_note,
                "Hình dáng & KT (mm)": build_rebar_shape_data_uri(it.shape_code, it.dims_mm, it.diameter_mm),
                "Đường kính": f"Ø{it.diameter_mm}",
                "Mác thép": it.steel_grade,
                "L 1 thanh (m)": it.bar_length_m,
                "SL / 1 CK": int(it.bars_per_element),
                "Số CK": int(it.element_count),
                "Tổng số thanh": it.total_bars,
                "Tổng dài (m)": it.total_length_m,
                "TL riêng (kg/m)": it.unit_weight_kg_m,
                "Tổng KL (kg)": it.total_weight_kg,
                "Nguồn chọn": it.source_tag,
            }
        )
    return rows


def summarize_bbs_by_diameter(items: List[RebarMarkItem]) -> List[Dict[str, Any]]:
    """Tổng hợp khối lượng thép thiết kế theo từng đường kính Ø6 → Ø25."""
    by_d: Dict[int, Dict[str, Any]] = {}
    for it in items:
        if it.total_bars <= 0:
            continue
        d = int(it.diameter_mm)
        if d not in by_d:
            by_d[d] = {
                "diameter_mm": d,
                "supply_type": "Thép cuộn" if d <= COILED_MAX_DIAMETER_MM else f"Thép cây ({STANDARD_BAR_LENGTH_M:.1f}m)",
                "total_bars": 0,
                "total_length_m": 0.0,
                "total_weight_kg": 0.0,
            }
        by_d[d]["total_bars"] += it.total_bars
        by_d[d]["total_length_m"] += it.total_length_m
        by_d[d]["total_weight_kg"] += it.total_weight_kg

    out: List[Dict[str, Any]] = []
    for d in sorted(by_d.keys()):
        r = by_d[d]
        out.append(
            {
                "Đường kính": f"Ø{d}",
                "Quy cách cung ứng": r["supply_type"],
                "Tổng số thanh": r["total_bars"],
                "Tổng chiều dài (m)": round(r["total_length_m"], 2),
                "TL riêng (kg/m)": get_rebar_unit_weight(d),
                "Khối lượng thiết kế (kg)": round(r["total_weight_kg"], 2),
            }
        )
    return out


def _split_long_bar_segments(
    mark: str,
    length_m: float,
    diameter_mm: int,
    stock_len_m: float,
    lap_multiplier: float,
) -> List[Tuple[str, float]]:
    """Nếu thanh dài hơn cây chuẩn 11.7m -> tự động tách đoạn kèm nối chồng L_lap = lap_multiplier * d."""
    if length_m <= stock_len_m + 1e-6:
        return [(mark, round(length_m, 3))]

    lap_m = round(max(0.30, lap_multiplier * diameter_mm / 1000.0), 2)
    usable_step = max(2.0, stock_len_m - lap_m)
    n_segs = max(2, int(math.ceil((length_m - lap_m) / usable_step)))
    total_with_laps = length_m + (n_segs - 1) * lap_m
    base_seg = round(total_with_laps / n_segs, 3)

    segs: List[Tuple[str, float]] = []
    rem = total_with_laps
    for i in range(n_segs):
        seg_l = round(rem, 3) if i == n_segs - 1 else min(stock_len_m, base_seg)
        segs.append((f"{mark}(nối {i + 1}/{n_segs})", round(seg_l, 3)))
        rem = max(0.0, rem - seg_l)
    return segs


def optimize_rebar_cutting(
    items: List[RebarMarkItem],
    stock_len_m: float = STANDARD_BAR_LENGTH_M,
    kerf_m: float = 0.005,
    lap_multiplier: float = 40.0,
    reusable_min_m: float = 1.0,
    coil_waste_pct: float = 1.5,
) -> Dict[str, Any]:
    """
    Tối ưu cắt thép ra detail thi công (Best-Fit Decreasing 1D Cutting Stock) cho từng đường kính:
    - Thép cuộn (d <= 8mm): tính theo cuộn + hệ số hao hụt cắt uốn cấu tạo.
    - Thép cây (d >= 10mm): gom nhóm tổ hợp cắt tối ưu trên cây chuẩn 11.7m, tính số cây cần mua,
      phần đề-xê tái sử dụng (>= reusable_min_m), phế liệu vụn (< reusable_min_m) và % hao hụt thực tế.
    """
    stock_len = max(6.0, float(stock_len_m))
    kerf = max(0.0, float(kerf_m))
    reusable_min = max(0.3, float(reusable_min_m))

    grouped_pieces: Dict[int, List[Tuple[str, float]]] = {}
    coiled_totals: Dict[int, Dict[str, float]] = {}
    lap_notes: List[str] = []

    for it in items:
        if it.total_bars <= 0 or it.bar_length_m <= 0:
            continue
        d = int(it.diameter_mm)
        if d <= COILED_MAX_DIAMETER_MM:
            if d not in coiled_totals:
                coiled_totals[d] = {"design_len_m": 0.0, "design_kg": 0.0, "bars": 0}
            coiled_totals[d]["design_len_m"] += it.total_length_m
            coiled_totals[d]["design_kg"] += it.total_weight_kg
            coiled_totals[d]["bars"] += it.total_bars
        else:
            segs = _split_long_bar_segments(it.mark, it.bar_length_m, d, stock_len, lap_multiplier)
            if len(segs) > 1:
                lap_m = round(max(0.30, lap_multiplier * d / 1000.0), 2)
                lap_notes.append(
                    f"{it.mark} (Ø{d}, L={it.bar_length_m:.2f}m > {stock_len:.1f}m): "
                    f"tách {len(segs)} đoạn, nối chồng L_lap = {lap_m:.2f}m ({int(lap_multiplier)}d)."
                )
            bucket = grouped_pieces.setdefault(d, [])
            for _ in range(it.total_bars):
                bucket.extend(segs)

    summary_rows: List[Dict[str, Any]] = []
    cutting_patterns: List[Dict[str, Any]] = []

    total_design_kg = 0.0
    total_purchase_kg = 0.0
    total_reusable_kg = 0.0
    total_scrap_kg = 0.0

    # 1. Thép cuộn (Ø6, Ø8)
    for d in sorted(coiled_totals.keys()):
        ct = coiled_totals[d]
        uw = get_rebar_unit_weight(d)
        des_len = round(ct["design_len_m"], 2)
        des_kg = round(ct["design_kg"], 2)
        pur_kg = round(des_kg * (1.0 + coil_waste_pct / 100.0), 2)
        scrap_kg = round(pur_kg - des_kg, 2)

        total_design_kg += des_kg
        total_purchase_kg += pur_kg
        total_scrap_kg += scrap_kg

        summary_rows.append(
            {
                "Đường kính": f"Ø{d}",
                "Quy cách": "Thép cuộn",
                "Số cây 11.7m cần mua": 0,
                "Tổng dài TK (m)": des_len,
                "KL thiết kế (kg)": des_kg,
                "KL cần mua (kg)": pur_kg,
                "Đề-xê tái dùng (kg)": 0.0,
                "Phế liệu cắt (kg)": scrap_kg,
                "Hao hụt tổng (%)": round(coil_waste_pct, 2),
            }
        )

    # 2. Thép cây chuẩn 11.7m (Ø10 → Ø32) bằng Best-Fit Decreasing
    for d in sorted(grouped_pieces.keys()):
        pieces = sorted(grouped_pieces[d], key=lambda x: (-x[1], x[0]))
        uw = get_rebar_unit_weight(d)

        # Mỗi bin: {"rem": float, "cuts": List[Tuple[str, float]]}
        bins: List[Dict[str, Any]] = []
        for mark, plen in pieces:
            best_idx = -1
            best_after = 1e9
            for bi, b in enumerate(bins):
                need = plen + (kerf if b["cuts"] else 0.0)
                if b["rem"] + 1e-6 >= need:
                    after = b["rem"] - need
                    if after < best_after:
                        best_after = after
                        best_idx = bi
            if best_idx >= 0:
                b = bins[best_idx]
                need = plen + (kerf if b["cuts"] else 0.0)
                b["rem"] = round(max(0.0, b["rem"] - need), 4)
                b["cuts"].append((mark, plen))
            else:
                bins.append(
                    {
                        "rem": round(max(0.0, stock_len - plen), 4),
                        "cuts": [(mark, plen)],
                    }
                )

        # Gom các cây có tổ hợp cắt giống hệt nhau thành 1 dòng Pattern để thợ dễ đọc
        pat_counter: Dict[Tuple[Tuple[str, float], ...], Dict[str, Any]] = {}
        reusable_len_m = 0.0
        scrap_len_m = 0.0
        design_len_m = round(sum(p[1] for p in pieces), 2)

        for b in bins:
            sig = tuple(sorted(b["cuts"], key=lambda x: (-x[1], x[0])))
            rem = round(b["rem"], 3)
            if rem >= reusable_min:
                reusable_len_m += rem
            else:
                scrap_len_m += rem
            if sig not in pat_counter:
                pat_counter[sig] = {"qty_stocks": 0, "cuts": list(sig), "rem_m": rem}
            pat_counter[sig]["qty_stocks"] += 1

        # Sắp xếp pattern theo số cây giảm dần
        pat_idx = 1
        for pat in sorted(pat_counter.values(), key=lambda x: (-x["qty_stocks"], x["rem_m"])):
            # Gom số lượng các thanh cùng số hiệu + chiều dài trong 1 cây
            cut_counts: Dict[Tuple[str, float], int] = {}
            for m_k, l_k in pat["cuts"]:
                cut_counts[(m_k, l_k)] = cut_counts.get((m_k, l_k), 0) + 1
            formula_parts = [
                f"{cnt}×{mk}({ln:.2f}m)"
                for (mk, ln), cnt in sorted(cut_counts.items(), key=lambda kv: (-kv[0][1], kv[0][0]))
            ]
            used_m = round(sum(ln for _, ln in pat["cuts"]), 2)
            rem_m = round(pat["rem_m"], 2)
            waste_pct_bar = round(100.0 * rem_m / stock_len, 1)
            rem_class = "♻️ Đề-xê tận dụng" if rem_m >= reusable_min else "🗑️ Phế liệu vụn"

            cutting_patterns.append(
                {
                    "Đường kính": f"Ø{d}",
                    "Tổ hợp cắt": f"P{d}-{pat_idx}",
                    "Số cây 11.7m": pat["qty_stocks"],
                    "Chi tiết cắt trên 1 cây 11.7m": " + ".join(formula_parts),
                    "Dài hữu ích / cây (m)": used_m,
                    "Phần dư / cây (m)": rem_m,
                    "Phân loại dư": rem_class,
                    "Tỷ lệ dư (%)": waste_pct_bar,
                    "_cuts_raw": list(pat["cuts"]),
                    "_rem_m": rem_m,
                    "_stock_len_m": stock_len,
                }
            )
            pat_idx += 1

        n_stocks = len(bins)
        pur_len_m = round(n_stocks * stock_len, 2)
        des_kg = round(design_len_m * uw, 2)
        pur_kg = round(pur_len_m * uw, 2)
        reus_kg = round(reusable_len_m * uw, 2)
        scrap_kg = round(max(0.0, pur_kg - des_kg - reus_kg), 2)
        waste_pct = round(100.0 * max(0.0, pur_kg - des_kg) / max(des_kg, 1e-6), 2)

        total_design_kg += des_kg
        total_purchase_kg += pur_kg
        total_reusable_kg += reus_kg
        total_scrap_kg += scrap_kg

        summary_rows.append(
            {
                "Đường kính": f"Ø{d}",
                "Quy cách": f"Thép cây {stock_len:.1f}m",
                "Số cây 11.7m cần mua": n_stocks,
                "Tổng dài TK (m)": design_len_m,
                "KL thiết kế (kg)": des_kg,
                "KL cần mua (kg)": pur_kg,
                "Đề-xê tái dùng (kg)": reus_kg,
                "Phế liệu cắt (kg)": scrap_kg,
                "Hao hụt tổng (%)": waste_pct,
            }
        )

    total_waste_kg = round(max(0.0, total_purchase_kg - total_design_kg), 2)
    overall_waste_pct = round(100.0 * total_waste_kg / max(total_design_kg, 1e-6), 2)
    net_scrap_pct = round(100.0 * total_scrap_kg / max(total_design_kg, 1e-6), 2)

    return {
        "stock_len_m": stock_len,
        "summary_rows": summary_rows,
        "cutting_patterns": cutting_patterns,
        "lap_notes": lap_notes,
        "totals": {
            "design_kg": round(total_design_kg, 2),
            "purchase_kg": round(total_purchase_kg, 2),
            "reusable_kg": round(total_reusable_kg, 2),
            "scrap_kg": round(total_scrap_kg, 2),
            "waste_kg": total_waste_kg,
            "overall_waste_pct": overall_waste_pct,
            "net_scrap_pct": net_scrap_pct,
        },
    }
