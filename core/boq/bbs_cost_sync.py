"""
Lõi hợp nhất khối lượng cốt thép BOQ <-> Bảng Số hiệu thép (BBS) & Cắt thép 11.7m,
tính Khái toán Chi phí phần thô (VNĐ) theo đơn giá vật liệu chi tiết (gồm từng đường kính cốt thép)
và xuất Excel Báo giá + Bảng đơn giá vật liệu + So sánh Phương án.
"""

import io
import re
from typing import Any, Dict, List, Optional, Tuple

from config.rebar_catalog import REBAR_CATALOG, STANDARD_DIAMETERS
from core.boq import BOQSettings
from core.boq.boq_aggregator import BOQReport
from core.boq.unit_price_store import (
    get_factory_unit_price_book,
    get_ordered_price_catalog_rows,
    load_saved_unit_price_book,
)
from core.rebar_bbs_cutting import COILED_MAX_DIAMETER_MM, optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

_CONC_PRICE_MAP: Dict[str, int] = {
    "B15": 1_350_000,
    "B20": 1_450_000,
    "B25": 1_550_000,
    "B30": 1_680_000,
    "B35": 1_820_000,
    "B40": 1_960_000,
}

_PILE_PRICE_MAP: Dict[int, int] = {
    200: 320_000,
    250: 380_000,
    300: 480_000,
}


def sync_boq_report_with_bbs(
    info: ProjectInfo,
    results: ProjectResults,
    report: BOQReport,
    settings: Optional[BOQSettings] = None,
) -> Dict[str, Any]:
    """
    Đồng bộ 100% bảng đặt hàng cốt thép theo đường kính, KPI tổng cốt thép trong BOQReport
    và results.boq_summary theo đúng Bảng Số hiệu thép (BBS) + Tối ưu cắt thép cây 11.7m.
    """
    cfg = settings or BOQSettings()
    bbs_items = generate_project_bbs_items(
        info,
        results,
        tie_beam_b_mm=int(cfg.tie_beam_b_mm),
        tie_beam_h_mm=int(cfg.tie_beam_h_mm),
        tie_beam_d_mm=int(cfg.tie_beam_rebar_diam_mm),
        num_lintels_per_floor=int(cfg.num_lintels_per_floor),
    )
    if not bbs_items:
        return {
            "synced": False,
            "reason": "Chưa có dữ liệu thiết kế cốt thép Bước 4 để sinh BBS.",
        }

    cut_res = optimize_rebar_cutting(bbs_items)
    tots = cut_res["totals"]
    old_gross_kg = float(report.kpi.get("total_rebar_gross_kg", 0.0) or 0.0)
    new_net_kg = float(tots["design_kg"])
    new_gross_kg = float(tots["purchase_kg"])

    new_diam_table: List[Dict[str, Any]] = []
    rebar_by_d: Dict[str, float] = {}
    for row in cut_res.get("summary_rows", []):
        d_lbl = str(row["Đường kính"])
        d_mm = int(d_lbl.replace("Ø", ""))
        des_kg = float(row.get("KL thiết kế (kg)", row["KL cần mua (kg)"]))
        pur_kg = float(row["KL cần mua (kg)"])
        des_len = float(row["Tổng dài TK (m)"])
        n_stocks = int(row["Số cây 11.7m cần mua"])
        unit_w = REBAR_CATALOG[d_mm].weight_kg_per_m if d_mm in REBAR_CATALOG else round(0.0061654 * (d_mm ** 2), 3)

        if d_mm <= COILED_MAX_DIAMETER_MM:
            kind_lbl = f"Thép cuộn ({info.materials.stirrup_rebar_grade})"
            order_lbl = f"{pur_kg:,.1f} kg (cuộn)"
        else:
            grade_lbl = info.materials.slab_rebar_grade if d_mm <= 10 else info.materials.main_rebar_grade
            kind_lbl = f"Thép cây 11.7m ({grade_lbl})"
            order_lbl = f"{n_stocks:,} cây 11.7m"

        share_pct = round(100.0 * pur_kg / max(new_gross_kg, 1e-6), 1)
        new_diam_table.append(
            {
                "Đường kính": d_lbl,
                "Loại thép": kind_lbl,
                "Trọng lượng riêng (kg/m)": unit_w,
                "Tổng chiều dài (m)": round(des_len, 1),
                "Quy đổi đặt hàng": order_lbl,
                "Khối lượng tịnh (kg)": round(des_kg, 1),
                "Khối lượng tổng (kg)": round(pur_kg, 1),
                "Tỷ trọng (%)": share_pct,
            }
        )
        rebar_by_d[d_lbl] = round(pur_kg, 1)

    report.rebar_diameter_table = new_diam_table
    report.rebar_by_diameter_kg = dict(rebar_by_d)

    # Đồng bộ bảng chi tiết cấu kiện (report.rebar_items) khớp 100% tổng KL đặt mua BBS 11.7m
    if report.rebar_items:
        old_sum_net = sum(float(it.net_qty or 0.0) for it in report.rebar_items)
        old_sum_gross = sum(float(it.gross_qty or 0.0) for it in report.rebar_items)
        if old_sum_net > 1e-3 and old_sum_gross > 1e-3:
            sc_net = new_net_kg / old_sum_net
            sc_gross = new_gross_kg / old_sum_gross
            for it in report.rebar_items:
                it.net_qty = round(float(it.net_qty or 0.0) * sc_net, 1)
                it.gross_qty = round(float(it.gross_qty or 0.0) * sc_gross, 1)
                it.waste_pct = round(((it.gross_qty / max(it.net_qty, 1e-6)) - 1.0) * 100.0, 2)
                base_note = str(it.formula_note or "").split(" [Đồng bộ BBS 11.7m")[0]
                it.formula_note = f"{base_note} [Đồng bộ BBS 11.7m: k_tịnh={sc_net:.3f}, k_mua={sc_gross:.3f}]"

    # Cập nhật KPI tổng hợp BOQ khớp 100% với BBS & Cắt thép 11.7m
    floor_area = max(float(report.kpi.get("total_floor_area_m2", info.total_floor_area_m2) or 1.0), 1.0)
    conc_gross = max(float(report.kpi.get("total_concrete_gross_m3", 0.0) or 0.0), 0.1)
    report.kpi["total_rebar_net_kg"] = round(new_net_kg, 1)
    report.kpi["total_rebar_gross_kg"] = round(new_gross_kg, 1)
    report.kpi["rebar_kg_per_m2"] = round(new_gross_kg / floor_area, 1)
    report.kpi["rebar_kg_per_m3_conc"] = round(new_gross_kg / conc_gross, 1)

    # Bù sai số làm tròn 0.1 kg vào hạng mục lớn nhất để sum(rebar_items) khớp tuyệt đối new_gross_kg
    if report.rebar_items:
        _cur_g_sum = round(sum(float(it.gross_qty or 0.0) for it in report.rebar_items), 1)
        _diff_g = round(new_gross_kg - _cur_g_sum, 1)
        if abs(_diff_g) >= 0.1:
            _biggest = max(report.rebar_items, key=lambda x: float(x.gross_qty or 0.0))
            _biggest.gross_qty = round(max(0.0, float(_biggest.gross_qty or 0.0) + _diff_g), 1)
            _biggest.waste_pct = round(((_biggest.gross_qty / max(_biggest.net_qty, 1e-6)) - 1.0) * 100.0, 2)

    # Tổng hợp lại cột Cốt thép theo tầng trực tiếp từ report.rebar_items (khớp 100% theo từng tầng)
    if report.story_summary_table and report.rebar_items:
        _rebar_by_lvl: Dict[str, float] = {}
        for _it in report.rebar_items:
            _rebar_by_lvl[_it.story_name] = round(_rebar_by_lvl.get(_it.story_name, 0.0) + float(_it.gross_qty or 0.0), 1)
        for r in report.story_summary_table:
            lvl_k = str(r.get("Hạng mục / Tầng", ""))
            new_r_kg = round(_rebar_by_lvl.get(lvl_k, 0.0), 1)
            c_m3 = float(r.get("Bê tông (m³)", 0.0) or 0.0)
            r["Cốt thép (kg)"] = new_r_kg
            r["Hàm lượng thép (kg/m³ BT)"] = round(new_r_kg / c_m3, 1) if c_m3 > 1e-3 else 0.0

    # Đồng bộ vào results.boq_summary để lưu kèm file JSON dự án
    results.boq_summary.total_rebar_kg = round(new_gross_kg, 1)
    results.boq_summary.rebar_by_diameter_kg = rebar_by_d

    return {
        "synced": True,
        "n_marks": len(bbs_items),
        "old_boq_kg": round(old_gross_kg, 1),
        "new_bbs_net_kg": round(new_net_kg, 1),
        "new_bbs_purchase_kg": round(new_gross_kg, 1),
        "diff_kg": round(new_gross_kg - old_gross_kg, 1),
        "overall_waste_pct": float(tots["overall_waste_pct"]),
        "reusable_kg": float(tots["reusable_kg"]),
    }


def _extract_rebar_qty_by_diameter(report: BOQReport) -> Tuple[Dict[int, float], Dict[int, str]]:
    """Trích khối lượng đặt mua (kg) và nhãn quy đổi đặt hàng theo từng đường kính cốt thép (mm)."""
    qty_by_d: Dict[int, float] = {}
    order_note_by_d: Dict[int, str] = {}
    for r in report.rebar_diameter_table or []:
        d_txt = str(r.get("Đường kính", "")).replace("Ø", "").strip()
        if not d_txt.isdigit():
            continue
        d_mm = int(d_txt)
        val = round(float(r.get("Khối lượng tổng (kg)", 0.0) or 0.0), 1)
        if val > 0:
            qty_by_d[d_mm] = round(qty_by_d.get(d_mm, 0.0) + val, 1)
            ord_lbl = str(r.get("Quy đổi đặt hàng", "") or "").strip()
            if ord_lbl:
                order_note_by_d[d_mm] = ord_lbl
    if not qty_by_d and report.rebar_by_diameter_kg:
        for d_lbl, kg in report.rebar_by_diameter_kg.items():
            d_txt = str(d_lbl).replace("Ø", "").strip()
            if d_txt.isdigit() and float(kg or 0.0) > 0:
                qty_by_d[int(d_txt)] = round(float(kg), 1)
    return qty_by_d, order_note_by_d


def _split_formwork_groups_m2(report: BOQReport) -> Dict[str, float]:
    """Phân bổ khối lượng ván khuôn tổng (m²) thành 4 nhóm cấu kiện khớp 100% tổng BOQ."""
    buckets: Dict[str, float] = {
        "formwork_foundation": 0.0,
        "formwork_column": 0.0,
        "formwork_beam_slab": 0.0,
        "formwork_stair_aux": 0.0,
    }
    for it in report.formwork_items or []:
        q = float(it.gross_qty or 0.0)
        if q <= 0:
            continue
        el = str(it.element_name or "").lower()
        st = str(it.story_name or "").lower()
        if "bể" in el or "thang" in el or "lanh tô" in el or "cầu thang" in st:
            buckets["formwork_stair_aux"] += q
        elif "phần móng" in st or "đà kiềng" in el or "cổ cột" in el or "móng" in el:
            buckets["formwork_foundation"] += q
        elif "cột" in el:
            buckets["formwork_column"] += q
        else:
            buckets["formwork_beam_slab"] += q

    tot_kpi = round(float(report.kpi.get("total_formwork_gross_m2", 0.0) or 0.0), 2)
    rounded = {k: round(v, 2) for k, v in buckets.items()}
    sum_b = round(sum(rounded.values()), 2)
    if sum_b <= 1e-4 and tot_kpi > 0:
        rounded["formwork_beam_slab"] = tot_kpi
    elif tot_kpi > 0 and abs(tot_kpi - sum_b) >= 0.01:
        # Bù sai số làm tròn nhỏ vào nhóm có khối lượng lớn nhất để khớp tuyệt đối KPI
        max_k = max(rounded, key=lambda k: rounded[k])
        rounded[max_k] = round(max(0.0, rounded[max_k] + (tot_kpi - sum_b)), 2)
    return rounded


def _split_rebar_small_large_kg(report: BOQReport) -> tuple[float, float]:
    """Tách tổng khối lượng thép <= Ø8 và >= Ø10 từ bảng tổng hợp đường kính (tương thích ngược)."""
    small_kg = 0.0
    large_kg = 0.0
    for r in report.rebar_diameter_table or []:
        d_txt = str(r.get("Đường kính", "")).replace("Ø", "").strip()
        val = float(r.get("Khối lượng tổng (kg)", 0.0) or 0.0)
        if d_txt.isdigit() and int(d_txt) <= COILED_MAX_DIAMETER_MM:
            small_kg += val
        else:
            large_kg += val
    if small_kg + large_kg <= 1e-3:
        tot = float(report.kpi.get("total_rebar_gross_kg", 0.0) or 0.0)
        return round(tot * 0.18, 1), round(tot * 0.82, 1)
    return round(small_kg, 1), round(large_kg, 1)


def get_default_unit_prices(
    info: ProjectInfo,
    report: Optional[BOQReport] = None,
    price_book: Optional[Dict[str, Dict[str, Any]]] = None,
    use_saved_defaults: bool = True,
    store_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Sinh danh sách đơn giá vật liệu & nhân công chi tiết cho bảng khái toán của công trình hiện tại
    (bao gồm chi tiết từng đường kính cốt thép Ø6..Ø25, đúng mác BT, cỡ cọc, đào/đắp/vận chuyển đất & 4 nhóm ván khuôn).
    Tự động nạp từ file đơn giá mặc định người dùng đã lưu (`data/default_unit_prices.json`).
    """
    if price_book is not None:
        book = price_book
    elif use_saved_defaults:
        book, _ = load_saved_unit_price_book(store_path=store_path)
    else:
        book = get_factory_unit_price_book()

    def _p(key: str, fallback: int) -> int:
        return int(round(float(book.get(key, {}).get("unit_price_vnd", fallback))))

    def _note(key: str, fallback: str) -> str:
        return str(book.get(key, {}).get("note", fallback))

    conc_grade = str(info.materials.concrete_grade or "B25")
    conc_key = f"concrete_{conc_grade}"
    conc_fallback = _CONC_PRICE_MAP.get(conc_grade, 1_550_000) + 320_000

    lean_grade = str(info.materials.lean_concrete_grade or "B7.5")
    lean_key = f"lean_concrete_{lean_grade}"
    lean_fallback = 1_150_000 if lean_grade == "B7.5" else 1_250_000

    pile_sec = int(info.soil.pile_section_mm or 250)
    pile_key = f"pile_{pile_sec}"
    pile_fallback = _PILE_PRICE_MAP.get(pile_sec, 380_000)

    items: List[Dict[str, Any]] = [
        {
            "key": "excavation",
            "group": "Đào đắp & Nền móng",
            "item": "Đào đất hố móng, rãnh đà kiềng & bể ngầm",
            "unit": "m³",
            "unit_price_vnd": _p("excavation", 180_000),
            "note": _note("excavation", "Đào máy kết hợp sửa thủ công đáy móng"),
        },
        {
            "key": "backfill",
            "group": "Đào đắp & Nền móng",
            "item": "Đắp đất hoàn trả hố móng (đầm chặt)",
            "unit": "m³",
            "unit_price_vnd": _p("backfill", 95_000),
            "note": _note("backfill", "San lấp & đầm cóc từng lớp"),
        },
        {
            "key": "disposal",
            "group": "Đào đắp & Nền móng",
            "item": "Vận chuyển đất thừa đổ bãi",
            "unit": "m³",
            "unit_price_vnd": _p("disposal", 145_000),
            "note": _note("disposal", "Xúc lên xe & vận chuyển ra bãi thải"),
        },
        {
            "key": lean_key,
            "group": "Bê tông Lót & Kết cấu",
            "item": f"Bê tông lót móng & đà kiềng ({lean_grade})",
            "unit": "m³",
            "unit_price_vnd": _p(lean_key, lean_fallback),
            "note": _note(lean_key, "Vật tư + nhân công đổ đầm dày 100mm"),
        },
        {
            "key": pile_key,
            "group": "Cọc ép BTCT",
            "item": f"Cọc ép BTCT {pile_sec}×{pile_sec} mm (cung cấp + ép tải/neo)",
            "unit": "md",
            "unit_price_vnd": _p(pile_key, pile_fallback),
            "note": _note(pile_key, "Áp dụng khi chọn giải pháp Móng cọc ép"),
        },
        {
            "key": conc_key,
            "group": "Bê tông Lót & Kết cấu",
            "item": f"Bê tông kết cấu thương phẩm {conc_grade} (gồm bơm & nhân công đổ)",
            "unit": "m³",
            "unit_price_vnd": _p(conc_key, conc_fallback),
            "note": _note(conc_key, f"BT thương phẩm {conc_grade} + bơm/nhân công đổ"),
        },
    ]

    # Cốt thép chi tiết theo từng đường kính
    if report is not None:
        qty_by_d, order_note_by_d = _extract_rebar_qty_by_diameter(report)
        diam_list = sorted(qty_by_d.keys()) if qty_by_d else list(STANDARD_DIAMETERS)
    else:
        order_note_by_d = {}
        diam_list = list(STANDARD_DIAMETERS)

    for d_mm in diam_list:
        rk = f"rebar_d{d_mm}"
        if d_mm <= COILED_MAX_DIAMETER_MM:
            grade_lbl = info.materials.stirrup_rebar_grade
            kind_txt = f"Cốt thép cuộn Ø{d_mm} ({grade_lbl} — vật tư + gia công lắp dựng)"
            default_p = 22_500
        else:
            grade_lbl = info.materials.slab_rebar_grade if d_mm <= 10 else info.materials.main_rebar_grade
            kind_txt = f"Cốt thép cây Ø{d_mm} ({grade_lbl} — 11.7m, vật tư + gia công lắp dựng)"
            default_p = 23_200 + max(0, (d_mm - 10) * 100)
        base_note = _note(rk, "Theo Bảng thống kê cốt thép BBS 11.7m")
        ord_txt = order_note_by_d.get(d_mm, "")
        full_note = f"Đặt hàng: {ord_txt} | {base_note}" if ord_txt else base_note
        items.append(
            {
                "key": rk,
                "group": "Cốt thép (theo đường kính)",
                "item": kind_txt,
                "unit": "kg",
                "unit_price_vnd": _p(rk, default_p),
                "note": full_note,
            }
        )

    # Ván khuôn chi tiết 4 nhóm bộ phận
    items.extend(
        [
            {
                "key": "formwork_foundation",
                "group": "Ván khuôn & Hệ chống",
                "item": "Ván khuôn Móng, Cổ cột & Đà kiềng (vật tư + nhân công)",
                "unit": "m²",
                "unit_price_vnd": _p("formwork_foundation", 195_000),
                "note": _note("formwork_foundation", "Thành móng, cổ cột & 2 thành đà kiềng"),
            },
            {
                "key": "formwork_column",
                "group": "Ván khuôn & Hệ chống",
                "item": "Ván khuôn Cột tầng (phủ phim + gông cột + nhân công)",
                "unit": "m²",
                "unit_price_vnd": _p("formwork_column", 225_000),
                "note": _note("formwork_column", "Cột các tầng từ Tầng 1 lên Mái"),
            },
            {
                "key": "formwork_beam_slab",
                "group": "Ván khuôn & Hệ chống",
                "item": "Ván khuôn Dầm, Sàn & Ban công (phủ phim + hệ cây chống)",
                "unit": "m²",
                "unit_price_vnd": _p("formwork_beam_slab", 215_000),
                "note": _note("formwork_beam_slab", "Đáy/thành dầm, đáy sàn, ban công & cây chống"),
            },
            {
                "key": "formwork_stair_aux",
                "group": "Ván khuôn & Hệ chống",
                "item": "Ván khuôn Cầu thang bộ, Lanh tô & Bể ngầm",
                "unit": "m²",
                "unit_price_vnd": _p("formwork_stair_aux", 240_000),
                "note": _note("formwork_stair_aux", "Thang bộ, lanh tô cửa & bể ngầm"),
            },
        ]
    )
    return items


def _infer_group_from_key(k: str) -> str:
    if k in ("excavation", "backfill", "disposal"):
        return "Đào đắp & Nền móng"
    if k.startswith("pile"):
        return "Cọc ép BTCT"
    if k.startswith("concrete") or k.startswith("lean_concrete"):
        return "Bê tông Lót & Kết cấu"
    if k.startswith("rebar"):
        return "Cốt thép (theo đường kính)"
    if k.startswith("formwork"):
        return "Ván khuôn & Hệ chống"
    return "Khác"


def calc_structural_cost_estimate(
    info: ProjectInfo,
    report: BOQReport,
    unit_prices: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Tính bảng khái toán chi phí kết cấu phần thô từ BOQReport + bảng đơn giá chi tiết.
    Hỗ trợ đầy đủ cả bảng chi tiết mới (từng đường kính Ø6..Ø25, mác BT, cỡ cọc, đào/đắp/vận chuyển, 4 nhóm ván khuôn)
    lẫn bảng đơn giá gọn cũ (`rebar_small`, `rebar_large`, `concrete`, `lean_concrete`, `pile`, `formwork`).
    """
    kpi = report.kpi
    ew = report.earthwork_summary or {}
    reb_s_kg, reb_l_kg = _split_rebar_small_large_kg(report)
    rebar_by_d, _ = _extract_rebar_qty_by_diameter(report)
    fw_groups = _split_formwork_groups_m2(report)

    conc_grade = str(info.materials.concrete_grade or "B25")
    lean_grade = str(info.materials.lean_concrete_grade or "B7.5")
    pile_sec = int(info.soil.pile_section_mm or 250)

    exc_m3 = round(float(kpi.get("total_excavation_m3", ew.get("total_excavation_m3", 0.0)) or 0.0), 2)
    backfill_m3 = round(float(ew.get("total_backfill_m3", 0.0) or 0.0), 2)
    disposal_m3 = round(float(ew.get("total_disposal_m3", 0.0) or 0.0), 2)
    lean_m3 = round(float(kpi.get("total_lean_concrete_m3", 0.0) or 0.0), 2)
    pile_m = round(float(kpi.get("total_pile_length_m", 0.0) or 0.0), 1)
    conc_m3 = round(float(kpi.get("total_concrete_gross_m3", 0.0) or 0.0), 2)
    fw_tot_m2 = round(float(kpi.get("total_formwork_gross_m2", 0.0) or 0.0), 1)

    qty_map: Dict[str, float] = {
        "excavation": exc_m3,
        "backfill": backfill_m3,
        "disposal": disposal_m3,
        "lean_concrete": lean_m3,
        f"lean_concrete_{lean_grade}": lean_m3,
        "pile": pile_m,
        f"pile_{pile_sec}": pile_m,
        "concrete": conc_m3,
        f"concrete_{conc_grade}": conc_m3,
        "rebar_small": reb_s_kg,
        "rebar_large": reb_l_kg,
        "formwork": fw_tot_m2,
        **fw_groups,
    }
    for d_mm, kg in rebar_by_d.items():
        qty_map[f"rebar_d{d_mm}"] = kg

    rows: List[Dict[str, Any]] = []
    total_vnd = 0.0
    group_totals: Dict[str, int] = {}

    for up in unit_prices:
        k = str(up["key"])
        qty = float(qty_map.get(k, 0.0))
        if qty == 0.0 and k.startswith("concrete_") and k != f"concrete_{conc_grade}":
            qty = 0.0
        price = max(0.0, float(up.get("unit_price_vnd", 0.0) or 0.0))
        amount = round(qty * price, 0)
        total_vnd += amount
        grp = str(up.get("group") or _infer_group_from_key(k))
        group_totals[grp] = group_totals.get(grp, 0) + int(amount)
        rows.append(
            {
                "key": k,
                "Nhóm vật liệu": grp,
                "Hạng mục công việc": str(up["item"]),
                "ĐVT": str(up["unit"]),
                "Khối lượng": qty,
                "Đơn giá (VNĐ)": int(round(price)),
                "Thành tiền (VNĐ)": int(amount),
                "Ghi chú": str(up.get("note", "")),
            }
        )

    for r in rows:
        r["Tỷ trọng (%)"] = round(100.0 * r["Thành tiền (VNĐ)"] / max(total_vnd, 1.0), 1)

    floor_area = max(float(kpi.get("total_floor_area_m2", info.total_floor_area_m2) or 1.0), 1.0)
    cost_per_m2 = round(total_vnd / floor_area, 0)

    return {
        "rows": rows,
        "group_totals": group_totals,
        "total_vnd": int(round(total_vnd)),
        "total_million_vnd": round(total_vnd / 1_000_000.0, 2),
        "cost_per_m2_vnd": int(cost_per_m2),
        "cost_per_m2_million": round(cost_per_m2 / 1_000_000.0, 2),
        "floor_area_m2": round(floor_area, 1),
    }


def build_scenario_snapshot(
    name: str,
    info: ProjectInfo,
    report: BOQReport,
    cost_res: Dict[str, Any],
) -> Dict[str, Any]:
    """Tạo bản chụp gọn của 1 phương án kết cấu để so sánh song song."""
    kpi = report.kpi
    return {
        "Phương án": name.strip() or f"{info.soil.foundation_type} - {info.materials.concrete_grade}",
        "Bê tông / Thép": f"{info.materials.concrete_grade} / {info.materials.main_rebar_grade}",
        "Giải pháp móng": info.soil.foundation_type,
        "S sàn (m²)": round(float(kpi.get("total_floor_area_m2", info.total_floor_area_m2)), 1),
        "Bê tông (m³)": round(float(kpi.get("total_concrete_gross_m3", 0.0)), 2),
        "Cốt thép (kg)": round(float(kpi.get("total_rebar_gross_kg", 0.0)), 1),
        "Định mức thép (kg/m²)": round(float(kpi.get("rebar_kg_per_m2", 0.0)), 1),
        "Ván khuôn (m²)": round(float(kpi.get("total_formwork_gross_m2", 0.0)), 1),
        "Cọc ép (md)": round(float(kpi.get("total_pile_length_m", 0.0)), 0),
        "Tổng chi phí (triệu VNĐ)": cost_res["total_million_vnd"],
        "Đơn giá KC (triệu/m²)": cost_res["cost_per_m2_million"],
        "_total_vnd": cost_res["total_vnd"],
    }


def export_cost_estimate_excel_bytes(
    info: ProjectInfo,
    cost_res: Dict[str, Any],
    scenarios: Optional[List[Dict[str, Any]]] = None,
    price_book: Optional[Dict[str, Dict[str, Any]]] = None,
) -> bytes:
    """Xuất file Excel Báo giá Khái toán Kết cấu phần thô, Bảng đơn giá vật liệu mặc định & So sánh Phương án."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "1_KhaiToan_KetCau"

    hdr_fill = PatternFill("solid", fgColor="0D5C2F")
    tot_fill = PatternFill("solid", fgColor="E6F4EC")
    hdr_font = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Times New Roman", size=13, bold=True, color="0D5C2F")
    body_font = Font(name="Times New Roman", size=10.5)
    bold_font = Font(name="Times New Roman", size=10.5, bold=True)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    ws.merge_cells("A1:H1")
    ws["A1"] = "BẢNG KHÁI TOÁN CHI PHÍ KẾT CẤU PHẦN THÔ CHI TIẾT (THAM CHIẾU CHỦ ĐẦU TƯ)"
    ws["A1"].font = title_font
    ws["A2"] = (
        f"Công trình: {info.project_name} | Địa điểm: {info.location} | "
        f"Quy mô: {info.num_stories} tầng ({cost_res['floor_area_m2']} m² sàn) | "
        f"BT {info.materials.concrete_grade} | {info.soil.foundation_type}"
    )
    ws["A2"].font = Font(name="Times New Roman", size=10, italic=True)

    headers = ["STT", "Nhóm vật liệu", "Hạng mục công việc", "ĐVT", "Khối lượng", "Đơn giá (VNĐ)", "Thành tiền (VNĐ)", "Tỷ trọng (%)"]
    hdr_row = 4
    for ci, h in enumerate(headers, start=1):
        c = ws.cell(hdr_row, ci, h)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws.row_dimensions[hdr_row].height = 26

    cur_r = hdr_row + 1
    tot_row = hdr_row + 1 + len(cost_res["rows"])
    for idx, r in enumerate(cost_res["rows"], start=1):
        ws.cell(cur_r, 1, idx).alignment = Alignment(horizontal="center")
        ws.cell(cur_r, 2, r.get("Nhóm vật liệu", ""))
        ws.cell(cur_r, 3, r["Hạng mục công việc"])
        ws.cell(cur_r, 4, r["ĐVT"]).alignment = Alignment(horizontal="center")
        c_q = ws.cell(cur_r, 5, r["Khối lượng"])
        c_p = ws.cell(cur_r, 6, r["Đơn giá (VNĐ)"])
        c_a = ws.cell(cur_r, 7, f"=ROUND(E{cur_r}*F{cur_r},0)")
        c_pct = ws.cell(cur_r, 8, f"=IF($G${tot_row}>0,ROUND(G{cur_r}/$G${tot_row}*100,1),0)")

        c_q.number_format = "#,##0.00"
        c_p.number_format = "#,##0"
        c_a.number_format = "#,##0"
        c_pct.number_format = "0.0"

        for ci in range(1, 9):
            cell = ws.cell(cur_r, ci)
            cell.font = body_font
            cell.border = border
        cur_r += 1

    # Dòng tổng cộng & đơn giá m² sàn
    ws.cell(cur_r, 3, "TỔNG CHI PHÍ KẾT CẤU PHẦN THÔ (VNĐ)").font = bold_font
    c_tot = ws.cell(cur_r, 7, f"=SUM(G{hdr_row + 1}:G{cur_r - 1})")
    c_tot.font = bold_font
    c_tot.number_format = "#,##0"
    ws.cell(cur_r, 8, 100.0).font = bold_font
    for ci in range(1, 9):
        ws.cell(cur_r, ci).fill = tot_fill
        ws.cell(cur_r, ci).border = border

    cur_r += 1
    ws.cell(cur_r, 3, f"SUẤT ĐẦU TƯ KẾT CẤU / m² SÀN ({cost_res['floor_area_m2']} m²)").font = bold_font
    c_m2 = ws.cell(cur_r, 7, f"=ROUND(G{cur_r - 1}/{cost_res['floor_area_m2']},0)")
    c_m2.font = bold_font
    c_m2.number_format = "#,##0"
    ws.cell(cur_r, 4, "VNĐ/m²").font = bold_font
    for ci in range(1, 9):
        ws.cell(cur_r, ci).border = border

    widths = [7, 24, 48, 10, 14, 18, 22, 14]
    for ci, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(ci)].width = w

    # Sheet 2: Bảng Đơn giá vật liệu chi tiết
    if price_book is not None:
        ws_p = wb.create_sheet("2_BangDonGia_VatLieu")
        ws_p.merge_cells("A1:F1")
        ws_p["A1"] = "BẢNG ĐƠN GIÁ VẬT LIỆU & NHÂN CÔNG CHI TIẾT (MẶC ĐỊNH ĐÃ LƯU)"
        ws_p["A1"].font = title_font
        p_headers = ["STT", "Nhóm vật liệu", "Loại vật liệu / Công tác", "ĐVT", "Đơn giá (VNĐ)", "Ghi chú"]
        for ci, h in enumerate(p_headers, start=1):
            c = ws_p.cell(3, ci, h)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        for ri, row_p in enumerate(get_ordered_price_catalog_rows(price_book), start=4):
            ws_p.cell(ri, 1, ri - 3).alignment = Alignment(horizontal="center")
            ws_p.cell(ri, 2, row_p["group"])
            ws_p.cell(ri, 3, row_p["item"])
            ws_p.cell(ri, 4, row_p["unit"]).alignment = Alignment(horizontal="center")
            cp = ws_p.cell(ri, 5, int(row_p["unit_price_vnd"]))
            cp.number_format = "#,##0"
            ws_p.cell(ri, 6, row_p["note"])
            for ci in range(1, 7):
                ws_p.cell(ri, ci).font = body_font
                ws_p.cell(ri, ci).border = border
        for ci, w in enumerate([7, 26, 48, 10, 18, 42], start=1):
            ws_p.column_dimensions[get_column_letter(ci)].width = w

    # Sheet tiếp theo: So sánh phương án (nếu đã lưu >= 1 phương án)
    if scenarios:
        ws2 = wb.create_sheet("3_SoSanh_PhuongAn" if price_book is not None else "2_SoSanh_PhuongAn")
        ws2.merge_cells("A1:K1")
        ws2["A1"] = "BẢNG SO SÁNH CÁC PHƯƠNG ÁN KẾT CẤU"
        ws2["A1"].font = title_font
        cols2 = [k for k in scenarios[0].keys() if not k.startswith("_")]
        for ci, h in enumerate(cols2, start=1):
            c = ws2.cell(3, ci, h)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        for ri, sc in enumerate(scenarios, start=4):
            for ci, col_k in enumerate(cols2, start=1):
                c = ws2.cell(ri, ci, sc[col_k])
                c.font = body_font
                c.border = border
        for ci, h in enumerate(cols2, start=1):
            ws2.column_dimensions[get_column_letter(ci)].width = max(14, len(str(h)) + 4)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
