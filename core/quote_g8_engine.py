"""Lõi Dự toán kiểu G8 — 1 Bộ Định mức Xây dựng Dùng chung (Chế độ Nhà thầu dân dụng): Giá gốc VT/NC/Máy, Lưu mặc định, Chiết tính, THVT & THKP."""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    NORM_BY_CODE,
    STANDARD_LABOR_WAGES_VND,
    _labor_uplift_for_zone,
    compute_detailed_quote_breakdown,
)
from models.site_management_model import QuoteLineItem, SiteManagementData

logger = logging.getLogger(__name__)

_REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_G8_MASTER_PATH = _REPO_ROOT / "data" / "default_quote_g8_master.json"

# Bảng giá gốc chuẩn thị trường xây dựng dân dụng Việt Nam (VNĐ / ĐVT tài nguyên)
_FACTORY_RESOURCE_PRICE_BY_NAME: Dict[str, float] = {
    # --- VẬT TƯ ---
    "Cọc BTCT đúc sẵn 250×250": 210_000.0,
    "Xi măng PCB40": 1_900.0,
    "Cát vàng đổ bê tông": 520_000.0,
    "Đá dăm 4×6": 390_000.0,
    "Đá dăm 1×2 đổ bê tông": 460_000.0,
    "Cát san lấp nền": 280_000.0,
    "Bê tông thương phẩm kết cấu": 1_330_000.0,
    "Bê tông thương phẩm B20 (M250)": 1_260_000.0,
    "Bê tông thương phẩm B22.5 (M300)": 1_340_000.0,
    "Bê tông thương phẩm B25 (M350)": 1_430_000.0,
    "Cốt thép xây dựng (theo BBS)": 16_600.0,
    "Dây kẽm buộc 1mm & con kê BT": 28_000.0,
    "Ván khuôn phủ phim (khấu hao luân chuyển)": 360_000.0,
    "Đinh, ty ren, dầu bôi trơn ván khuôn": 45_000.0,
    "Gạch ống Tuynel 4 lỗ (8×8×18)": 1_450.0,
    "Gạch thẻ đặc Tuynel (4×8×18)": 1_650.0,
    "Lưới thép chống nứt mắt cáo": 22_000.0,
    "Cát xây tô hạt mịn": 420_000.0,
    "Vật tư điện âm (Dây Cadivi, ống Sino, đế âm)": 145_000.0,
    "Vật tư cấp thoát nước (PPR nóng lạnh, PVC)": 95_000.0,
    "Hóa chất chống thấm 2 thành phần (Sika/Kova)": 48_000.0,
    "Gạch lát nền Porcelain loại 1": 290_000.0,
    "Gạch ốp tường WC/Bếp loại 1": 250_000.0,
    "Keo dán gạch & bột chà ron": 6_000.0,
    "Bột trét tường nội thất": 12_000.0,
    "Sơn lót & Sơn phủ nội thất": 145_000.0,
    "Bột trét tường ngoại thất": 15_000.0,
    "Sơn lót & Sơn phủ ngoại thất": 195_000.0,
    "Tấm thạch cao & khung xương Vĩnh Tường": 120_000.0,
    "Tấm thạch cao chống ẩm & khung Vĩnh Tường": 148_000.0,
    "Đá Granite tự nhiên dày 18–20mm": 910_000.0,
    "Hệ cửa nhôm Xingfa & kính cường lực": 1_850_000.0,
    "Cửa gỗ công nghiệp / nhựa Composite hoàn thiện": 1_950_000.0,
    "Vật tư xây bể phốt 3 ngăn & ống chờ": 6_800_000.0,
    "Vật tư xử lý cổ ống (Sika Grout & thanh trương nở)": 115_000.0,
    "Lan can kính 10mm & tay vịn": 1_050_000.0,
    "Bộ thiết bị điện chiếu sáng & tủ CB": 11_500_000.0,
    "Bộ thiết bị vệ sinh (Toto/Inax)": 12_800_000.0,
    "Vật tư che chắn bảo vệ hiện trạng": 22_000.0,
    "Bao tải đóng xà bần": 1_400.0,
    "Keo cấy thép Ramset/Hilti (quy đổi lỗ)": 65_000.0,
    "Thép hình I & xà gồ hộp mạ kẽm": 24_500.0,
    "Tấm Cemboard 18mm / tôn sàn deck": 350_000.0,
    "Hóa chất chống thấm & phụ gia kết nối Latex": 54_000.0,
    "Vật tư ống/dây M&E cải tạo": 75_000.0,
    "Bột trét dặm vá tường cũ": 14_000.0,
    "Tôn lạnh PU cách nhiệt 0.45mm": 215_000.0,
    "Thép hộp mạ kẽm xà gồ mái": 20_000.0,
    # --- NHÂN CÔNG (đ/công) ---
    "Nhân công ép cọc & hàn nối bản mã": 560_000.0,
    "Nhân công sửa hố móng thủ công": 430_000.0,
    "Nhân công đổ & đầm bê tông lót": 470_000.0,
    "Nhân công đổ, đầm & bảo dưỡng bê tông": 500_000.0,
    "Nhân công đổ & đầm bê tông móng": 500_000.0,
    "Nhân công đổ & đầm bê tông cột": 500_000.0,
    "Nhân công đổ & đầm bê tông dầm sàn": 500_000.0,
    "Nhân công đổ bê tông cầu thang/vách": 510_000.0,
    "Nhân công tổ cốt thép": 530_000.0,
    "Nhân công tổ cốp pha & tháo dỡ": 525_000.0,
    "Nhân công tổ thợ xây": 520_000.0,
    "Nhân công tổ thợ tô trát": 540_000.0,
    "Nhân công cán nền": 520_000.0,
    "Nhân công tổ M&E (điện)": 580_000.0,
    "Nhân công tổ M&E (nước)": 570_000.0,
    "Nhân công chống thấm": 530_000.0,
    "Nhân công tổ ốp lát": 555_000.0,
    "Nhân công tổ sơn nước": 525_000.0,
    "Nhân công đóng trần thạch cao": 535_000.0,
    "Nhân công gia công & ốp đá": 585_000.0,
    "Nhân công lắp dựng cửa nhôm kính": 630_000.0,
    "Nhân công lắp lan can": 600_000.0,
    "Nhân công vệ sinh công nghiệp": 480_000.0,
    "Nhân công chuẩn bị & che chắn": 465_000.0,
    "Nhân công đục phá & gom xà bần": 470_000.0,
    "Nhân công đục phá BTCT": 530_000.0,
    "Nhân công tháo dỡ cải tạo": 450_000.0,
    "Nhân công đóng bao & vận chuyển xà bần": 460_000.0,
    "Nhân công khoan cấy thép": 560_000.0,
    "Nhân công cơ khí lắp dựng sàn cải tạo": 585_000.0,
    "Nhân công xử lý nứt & chống thấm": 540_000.0,
    "Nhân công cơ khí lợp mái": 580_000.0,
    # --- MÁY THI CÔNG (đ/ca hoặc đ/chuyến) ---
    "Máy ép cọc thủy lực + cẩu phục vụ": 1_300_000.0,
    "Máy đào 0.3–0.5m³ & xe ben vận chuyển đất": 3_125_000.0,
    "Xe bơm bê tông & đầm dùi": 4_400_000.0,
    "Máy trộn bê tông 250L & đầm dùi": 650_000.0,
    "Đầm cóc / đầm bàn đầm chặt nền": 550_000.0,
    "Máy đục bê tông cầm tay": 500_000.0,
    "Máy cắt & máy đục cầm tay": 540_000.0,
    "Máy cắt bê tông & búa đục": 790_000.0,
    "Xe tải / ba gác chở đổ xà bần": 650_000.0,
    **STANDARD_LABOR_WAGES_VND,
}


def _build_master_resource_registry() -> Tuple[List[Dict[str, Any]], Dict[Tuple[str, str, str], str]]:
    """Tạo danh mục tài nguyên gốc duy nhất (VL-xx, NC-xx, M-xx) phủ 100% 48 định mức dùng chung."""
    prefix_map = {"Vật tư": "VL", "Nhân công": "NC", "Máy thi công": "M"}
    order_map = {"Vật tư": 0, "Nhân công": 1, "Máy thi công": 2}
    seen: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for norm in CONSTRUCTION_NORM_CATALOG:
        for res_name, res_unit, _qty, res_type in norm.get("resources", []):
            key = (res_type, res_name, res_unit)
            if key not in seen:
                fallback = 500_000.0 if res_type == "Nhân công" else (1_000_000.0 if res_type == "Máy thi công" else 50_000.0)
                seen[key] = {
                    "res_type": res_type,
                    "name": res_name,
                    "unit": res_unit,
                    "default_price_vnd": float(_FACTORY_RESOURCE_PRICE_BY_NAME.get(res_name, fallback)),
                }

    counts = {"VL": 0, "NC": 0, "M": 0}
    catalog: List[Dict[str, Any]] = []
    key_to_code: Dict[Tuple[str, str, str], str] = {}
    for key in sorted(seen.keys(), key=lambda k: (order_map.get(k[0], 9), k[1])):
        rec = seen[key]
        pref = prefix_map.get(rec["res_type"], "KH")
        counts[pref] = counts.get(pref, 0) + 1
        code = f"{pref}-{counts[pref]:02d}"
        key_to_code[key] = code
        catalog.append(
            {
                "res_code": code,
                "res_type": rec["res_type"],
                "name": rec["name"],
                "unit": rec["unit"],
                "default_price_vnd": rec["default_price_vnd"],
            }
        )
    return catalog, key_to_code


G8_RESOURCE_CATALOG, _RES_KEY_TO_CODE = _build_master_resource_registry()
G8_RESOURCE_BY_CODE: Dict[str, Dict[str, Any]] = {r["res_code"]: r for r in G8_RESOURCE_CATALOG}


def get_factory_g8_base_prices() -> Dict[str, float]:
    """Trả về bộ Giá gốc mặc định ban đầu (VNĐ / ĐVT tài nguyên)."""
    return {r["res_code"]: float(r["default_price_vnd"]) for r in G8_RESOURCE_CATALOG}


def load_g8_master_defaults(store_path: Optional[Path | str] = None) -> Tuple[Dict[str, float], Dict[str, List[Dict[str, Any]]], str]:
    """
    Nạp Bộ Giá gốc & Định mức dùng chung mặc định công ty đã lưu (`data/default_quote_g8_master.json`).
    Trả về: (base_prices, custom_norms, updated_at_str).
    """
    base_prices = get_factory_g8_base_prices()
    custom_norms: Dict[str, List[Dict[str, Any]]] = {}
    updated_at = ""
    p = Path(store_path) if store_path else DEFAULT_G8_MASTER_PATH
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k, v in (raw.get("base_prices") or {}).items():
                    if str(k) in base_prices:
                        base_prices[str(k)] = max(0.0, float(v or 0.0))
                if isinstance(raw.get("custom_norms"), dict):
                    custom_norms = dict(raw["custom_norms"])
                updated_at = str(raw.get("updated_at", "") or "")
        except Exception as exc:
            logger.warning("Không đọc được file bộ giá G8 mặc định (%s): %s", p, exc)
    return base_prices, custom_norms, updated_at


def save_g8_master_defaults(
    base_prices: Dict[str, float],
    custom_norms: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    store_path: Optional[Path | str] = None,
) -> Path:
    """Lưu Bộ Giá gốc & Định mức dùng chung hiện tại làm chuẩn mặc định cho mọi dự án mới."""
    p = Path(store_path) if store_path else DEFAULT_G8_MASTER_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    clean_prices = get_factory_g8_base_prices()
    for k, v in (base_prices or {}).items():
        if str(k) in clean_prices:
            clean_prices[str(k)] = round(max(0.0, float(v or 0.0)), 0)
    payload = {
        "format": "nhapho_g8_master_defaults",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "base_prices": clean_prices,
        "custom_norms": dict(custom_norms or {}),
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def reset_g8_master_defaults(store_path: Optional[Path | str] = None) -> None:
    """Xóa file bộ giá mặc định tùy chỉnh để quay về bộ giá gốc xuất xưởng."""
    p = Path(store_path) if store_path else DEFAULT_G8_MASTER_PATH
    if p.exists():
        p.unlink()


def get_effective_g8_base_prices(
    sm: SiteManagementData,
    store_path: Optional[Path | str] = None,
) -> Dict[str, float]:
    """Hợp nhất Bộ Giá gốc hiệu lực: Giá gốc xuất xưởng → Mặc định công ty → Ghi đè riêng của dự án."""
    prices, _, _ = load_g8_master_defaults(store_path=store_path)
    for k, v in (getattr(sm, "quote_g8_base_prices", None) or {}).items():
        if str(k) in prices:
            prices[str(k)] = max(0.0, float(v or 0.0))
    return prices


def get_effective_norm_resources(
    norm_code: str,
    sm: Optional[SiteManagementData] = None,
    store_path: Optional[Path | str] = None,
) -> List[Dict[str, Any]]:
    """
    Trả về danh sách hao phí định mức [{res_code, res_type, name, unit, norm_qty}] của 1 mã công tác.
    Ưu tiên: custom_norms trên dự án → custom_norms mặc định công ty → Bộ Định mức dùng chung gốc.
    """
    _, default_custom, _ = load_g8_master_defaults(store_path=store_path)
    proj_custom = getattr(sm, "quote_g8_custom_norms", None) or {}
    if norm_code in proj_custom and isinstance(proj_custom[norm_code], list):
        return [dict(r) for r in proj_custom[norm_code] if isinstance(r, dict)]
    if norm_code in default_custom and isinstance(default_custom[norm_code], list):
        return [dict(r) for r in default_custom[norm_code] if isinstance(r, dict)]

    spec = NORM_BY_CODE.get(norm_code)
    if not spec:
        return []
    out: List[Dict[str, Any]] = []
    for res_name, res_unit, per_unit, res_type in spec.get("resources", []):
        rc = _RES_KEY_TO_CODE[(res_type, res_name, res_unit)]
        out.append(
            {
                "res_code": rc,
                "res_type": res_type,
                "name": res_name,
                "unit": res_unit,
                "norm_qty": float(per_unit),
            }
        )
    return out


def compute_g8_unit_prices_for_norm(
    norm_code: str,
    base_prices: Dict[str, float],
    sm: Optional[SiteManagementData] = None,
    labor_uplift_factor: float = 1.0,
    store_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Chiết tính đơn giá VL / NC / M cho 1 công tác = ∑(Hao phí định mức × Giá gốc)."""
    resources = get_effective_norm_resources(norm_code, sm=sm, store_path=store_path)
    vl = 0.0
    nc = 0.0
    mac = 0.0
    lines: List[Dict[str, Any]] = []
    uplift = max(0.5, float(labor_uplift_factor or 1.0))

    for r in resources:
        rc = str(r["res_code"])
        rtype = str(r["res_type"])
        nqty = max(0.0, float(r.get("norm_qty", 0.0) or 0.0))
        eff_nqty = nqty * uplift if rtype == "Nhân công" else nqty
        uprice = max(0.0, float(base_prices.get(rc, G8_RESOURCE_BY_CODE.get(rc, {}).get("default_price_vnd", 0.0)) or 0.0))
        cost = eff_nqty * uprice
        if rtype == "Vật tư":
            vl += cost
        elif rtype == "Nhân công":
            nc += cost
        else:
            mac += cost
        lines.append(
            {
                "res_code": rc,
                "res_type": rtype,
                "name": r["name"],
                "unit": r["unit"],
                "norm_qty": round(eff_nqty, 4),
                "base_price_vnd": round(uprice, 0),
                "unit_cost_vnd": round(cost, 0),
            }
        )

    return {
        "material_unit_price_vnd": round(vl, 0),
        "labor_unit_price_vnd": round(nc, 0),
        "machine_unit_price_vnd": round(mac, 0),
        "total_unit_price_vnd": round(vl + nc + mac, 0),
        "breakdown_lines": lines,
    }


def recalculate_quote_from_g8_master(
    sm: SiteManagementData,
    num_stories: int = 4,
    include_manual: bool = False,
    store_path: Optional[Path | str] = None,
) -> int:
    """
    Tính lại toàn bộ Đơn giá VT/NC/Máy cho tất cả các công tác trong bảng Tiên lượng theo Bảng Giá gốc & 1 Định mức dùng chung.
    Giữ nguyên các dòng có `price_mode == 'manual'` trừ khi `include_manual=True`.
    """
    prices = get_effective_g8_base_prices(sm, store_path=store_path)
    hf_pct = float(getattr(sm, "quote_high_floor_pct", 0.0) or 0.0)
    updated = 0
    for q in getattr(sm, "quote_items", None) or []:
        if not q.norm_code or q.norm_code not in NORM_BY_CODE:
            continue
        if not include_manual and getattr(q, "price_mode", "auto_g8") == "manual":
            continue
        uplift = _labor_uplift_for_zone(getattr(q, "floor_zone", ""), hf_pct, num_stories=num_stories)
        calc = compute_g8_unit_prices_for_norm(
            q.norm_code,
            prices,
            sm=sm,
            labor_uplift_factor=uplift,
            store_path=store_path,
        )
        q.material_unit_price_vnd = calc["material_unit_price_vnd"]
        q.labor_unit_price_vnd = calc["labor_unit_price_vnd"]
        q.machine_unit_price_vnd = calc["machine_unit_price_vnd"]
        q.sync_unit_price_from_components(force=True)
        q.price_mode = "auto_g8"
        updated += 1
    return updated


def build_g8_material_analysis(
    sm: SiteManagementData,
    num_stories: int = 4,
    include_manual: bool = False,
    store_path: Optional[Path | str] = None,
) -> List[Dict[str, Any]]:
    """Tạo bảng Phân tích Vật tư (Chiết tính từng công tác kiểu G8) cho các hạng mục tính theo định mức G8."""
    prices = get_effective_g8_base_prices(sm, store_path=store_path)
    hf_pct = float(getattr(sm, "quote_high_floor_pct", 0.0) or 0.0)
    rows: List[Dict[str, Any]] = []

    for q in getattr(sm, "quote_items", None) or []:
        if not getattr(q, "included", True) or q.effective_qty <= 0 or not q.norm_code or q.norm_code not in NORM_BY_CODE:
            continue
        if not include_manual and getattr(q, "price_mode", "auto_g8") == "manual":
            continue
        uplift = _labor_uplift_for_zone(getattr(q, "floor_zone", ""), hf_pct, num_stories=num_stories)
        calc = compute_g8_unit_prices_for_norm(q.norm_code, prices, sm=sm, labor_uplift_factor=uplift, store_path=store_path)
        for ln in calc["breakdown_lines"]:
            tot_res_qty = round(q.effective_qty * float(ln["norm_qty"]), 3)
            tot_res_vnd = round(tot_res_qty * float(ln["base_price_vnd"]), 0)
            rows.append(
                {
                    "Mã CV": q.line_id,
                    "Tầng": getattr(q, "floor_zone", "Toàn nhà") or "Toàn nhà",
                    "Mã ĐM": q.norm_code,
                    "Tên công tác": q.item_name,
                    "KL công tác": round(q.effective_qty, 2),
                    "Mã tài nguyên": ln["res_code"],
                    "Nhóm": ln["res_type"],
                    "Tên Vật tư / Nhân công / Máy": ln["name"],
                    "ĐVT": ln["unit"],
                    "Định mức / 1 ĐVT": ln["norm_qty"],
                    "Tổng hao phí": tot_res_qty,
                    "Giá gốc (đ)": int(ln["base_price_vnd"]),
                    "Thành tiền (đ)": int(tot_res_vnd),
                }
            )
    return rows


def build_g8_material_summary(
    sm: SiteManagementData,
    num_stories: int = 4,
    store_path: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """
    Tạo bảng Tổng hợp Vật tư – Nhân công – Máy (THVT chuẩn G8) kèm kiểm toán chéo với Bảng Công trình.
    """
    analysis_rows = build_g8_material_analysis(sm, num_stories=num_stories, store_path=store_path)
    agg: Dict[str, Dict[str, Any]] = {}
    for r in analysis_rows:
        rc = str(r["Mã tài nguyên"])
        if rc not in agg:
            agg[rc] = {
                "Mã TN": rc,
                "Nhóm": r["Nhóm"],
                "Tên Vật tư / Nhân công / Máy": r["Tên Vật tư / Nhân công / Máy"],
                "ĐVT": r["ĐVT"],
                "Tổng khối lượng": 0.0,
                "Giá gốc (đ)": int(r["Giá gốc (đ)"]),
                "Thành tiền (đ)": 0.0,
            }
        agg[rc]["Tổng khối lượng"] += float(r["Tổng hao phí"])
        agg[rc]["Thành tiền (đ)"] += float(r["Thành tiền (đ)"])

    order_map = {"Vật tư": 0, "Nhân công": 1, "Máy thi công": 2}
    summary_rows: List[Dict[str, Any]] = []
    tot_vl = tot_nc = tot_m = 0.0
    for rec in sorted(agg.values(), key=lambda x: (order_map.get(x["Nhóm"], 9), x["Mã TN"])):
        qty_r = round(float(rec["Tổng khối lượng"]), 2)
        val_r = round(float(rec["Tổng khối lượng"]) * float(rec["Giá gốc (đ)"]), 0)
        if rec["Nhóm"] == "Vật tư":
            tot_vl += val_r
        elif rec["Nhóm"] == "Nhân công":
            tot_nc += val_r
        else:
            tot_m += val_r
        summary_rows.append(
            {
                "Mã TN": rec["Mã TN"],
                "Nhóm": rec["Nhóm"],
                "Tên Vật tư / Nhân công / Máy": rec["Tên Vật tư / Nhân công / Máy"],
                "ĐVT": rec["ĐVT"],
                "Tổng khối lượng": qty_r,
                "Giá gốc (đ)": rec["Giá gốc (đ)"],
                "Thành tiền (đ)": int(val_r),
            }
        )

    thvt_total = round(tot_vl + tot_nc + tot_m, 0)
    included_items = [q for q in (getattr(sm, "quote_items", None) or []) if getattr(q, "included", True)]
    auto_items_total = round(
        sum(
            q.total_vnd
            for q in included_items
            if q.norm_code in NORM_BY_CODE and getattr(q, "price_mode", "auto_g8") != "manual"
        ),
        0,
    )
    manual_items_total = round(
        sum(
            q.total_vnd
            for q in included_items
            if not (q.norm_code in NORM_BY_CODE and getattr(q, "price_mode", "auto_g8") != "manual")
        ),
        0,
    )
    return {
        "rows": summary_rows,
        "total_vl_vnd": round(tot_vl, 0),
        "total_nc_vnd": round(tot_nc, 0),
        "total_m_vnd": round(tot_m, 0),
        "thvt_total_vnd": thvt_total,
        "auto_work_total_vnd": auto_items_total,
        "manual_work_total_vnd": manual_items_total,
        "direct_work_total_vnd": round(auto_items_total + manual_items_total, 0),
        "reconcile_diff_vnd": round(thvt_total - auto_items_total, 0),
    }


def compute_contractor_thkp(
    sm: SiteManagementData,
    total_floor_area_m2: float = 0.0,
) -> Dict[str, Any]:
    """
    Bảng Tổng hợp Kinh phí (THKP) — Chế độ Nhà thầu dân dụng chuẩn G8:
    VL + NC + M -> Điều kiện mặt bằng -> Chi phí quản lý/chung -> Dự phòng -> Lợi nhuận nhà thầu -> Chiết khấu -> VAT.
    """
    bd = compute_detailed_quote_breakdown(sm, total_floor_area_m2=total_floor_area_m2)
    rows = [
        {"Ký hiệu": "VL", "Khoản mục chi phí": "Chi phí Vật liệu trực tiếp", "Cách tính / Tỷ lệ": "∑(KL × ĐG Vật tư)", "Giá trị (VNĐ)": int(bd["material_total_vnd"])},
        {"Ký hiệu": "NC", "Khoản mục chi phí": "Chi phí Nhân công trực tiếp", "Cách tính / Tỷ lệ": "∑(KL × ĐG Nhân công)", "Giá trị (VNĐ)": int(bd["labor_total_vnd"])},
        {"Ký hiệu": "M", "Khoản mục chi phí": "Chi phí Máy thi công & Phụ trợ", "Cách tính / Tỷ lệ": "∑(KL × ĐG Máy)", "Giá trị (VNĐ)": int(bd["machine_total_vnd"])},
        {"Ký hiệu": "T", "Khoản mục chi phí": "CỘNG CHI PHÍ TRỰC TIẾP", "Cách tính / Tỷ lệ": "VL + NC + M", "Giá trị (VNĐ)": int(bd["direct_subtotal_vnd"])},
        {"Ký hiệu": "ĐK", "Khoản mục chi phí": f"Điều chỉnh điều kiện thi công ({sm.quote_condition_label})", "Cách tính / Tỷ lệ": f"T × ({bd['condition_factor']:.2f} − 1)", "Giá trị (VNĐ)": int(bd["condition_extra_vnd"])},
        {"Ký hiệu": "C", "Khoản mục chi phí": "Chi phí chung & Quản lý công trường", "Cách tính / Tỷ lệ": f"{float(sm.quote_overhead_pct or 0.0):.1f}% × (T + ĐK)", "Giá trị (VNĐ)": int(bd["overhead_vnd"])},
        {"Ký hiệu": "DP", "Khoản mục chi phí": "Chi phí Dự phòng phát sinh", "Cách tính / Tỷ lệ": f"{float(sm.quote_contingency_pct or 0.0):.1f}% × (T + ĐK)", "Giá trị (VNĐ)": int(bd["contingency_vnd"])},
        {"Ký hiệu": "LN", "Khoản mục chi phí": "Lợi nhuận nhà thầu dự kiến", "Cách tính / Tỷ lệ": f"{float(getattr(sm, 'quote_profit_pct', 0.0) or 0.0):.1f}% × (T + ĐK + C + DP)", "Giá trị (VNĐ)": int(bd["profit_vnd"])},
        {"Ký hiệu": "Gtt", "Khoản mục chi phí": "Cộng giá trị trước thuế & chiết khấu", "Cách tính / Tỷ lệ": "T + ĐK + C + DP + LN", "Giá trị (VNĐ)": int(bd["subtotal_vnd"])},
        {"Ký hiệu": "CK", "Khoản mục chi phí": "Chiết khấu / Giảm giá cho Chủ đầu tư", "Cách tính / Tỷ lệ": "Giảm trừ trực tiếp", "Giá trị (VNĐ)": -int(bd["discount_vnd"])},
        {"Ký hiệu": "VAT", "Khoản mục chi phí": "Thuế Giá trị gia tăng (VAT)", "Cách tính / Tỷ lệ": f"{float(sm.quote_vat_pct or 0.0):.1f}% × (Gtt − CK)", "Giá trị (VNĐ)": int(bd["vat_vnd"])},
        {"Ký hiệu": "G", "Khoản mục chi phí": "TỔNG GIÁ TRỊ DỰ TOÁN / BÁO GIÁ (BOQ)", "Cách tính / Tỷ lệ": f"Hệ số giá dự thầu: ×{bd['bid_markup_factor']:.3f}", "Giá trị (VNĐ)": int(bd["boq_grand_total_vnd"])},
    ]
    return {
        "rows": rows,
        "breakdown": bd,
    }
DEFAULT_BRANDING_PATH = _REPO_ROOT / "data" / "default_contractor_branding.json"
G8_PRICE_PACK_EXT = ".g8price"


def load_default_contractor_branding(
    store_path: Optional[Path | str] = None,
) -> Tuple[Dict[str, Any], str]:
    """Nạp cấu hình Thương hiệu Nhà thầu mặc định công ty đã lưu (`data/default_contractor_branding.json`)."""
    p = Path(store_path) if store_path else DEFAULT_BRANDING_PATH
    if not p.exists():
        return {}, ""
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            branding_d = raw.get("branding") if isinstance(raw.get("branding"), dict) else raw
            updated_at = str(raw.get("updated_at", "") or "")
            return dict(branding_d), updated_at
    except Exception as exc:
        logger.warning("Không đọc được file thương hiệu nhà thầu mặc định (%s): %s", p, exc)
    return {}, ""


def save_default_contractor_branding(
    branding_dict: Dict[str, Any],
    store_path: Optional[Path | str] = None,
) -> Path:
    """Lưu cấu hình Thương hiệu Nhà thầu (Logo, tên công ty, tài khoản, điều khoản) làm chuẩn mặc định công ty."""
    p = Path(store_path) if store_path else DEFAULT_BRANDING_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": "nhapho_contractor_branding_defaults",
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "branding": dict(branding_dict or {}),
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def reset_default_contractor_branding(store_path: Optional[Path | str] = None) -> None:
    """Xóa file thương hiệu nhà thầu mặc định tùy chỉnh."""
    p = Path(store_path) if store_path else DEFAULT_BRANDING_PATH
    if p.exists():
        p.unlink()


def serialize_g8_price_pack_bytes(
    base_prices: Dict[str, float],
    custom_norms: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    branding_dict: Optional[Dict[str, Any]] = None,
    pack_name: str = "BoGia_DinhMuc_CongTy",
) -> bytes:
    """Đóng gói Bộ Giá gốc VT–NC–Máy + Định mức dùng chung + Thương hiệu Nhà thầu thành tệp `.g8price` (dùng bền trên Cloud/chuyển máy)."""
    clean_prices = get_factory_g8_base_prices()
    for k, v in (base_prices or {}).items():
        if str(k) in clean_prices:
            clean_prices[str(k)] = round(max(0.0, float(v or 0.0)), 0)
    payload: Dict[str, Any] = {
        "format": "nhapho_g8_price_pack",
        "version": "1.0",
        "pack_name": str(pack_name or "BoGia_DinhMuc_CongTy"),
        "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "base_prices": clean_prices,
        "custom_norms": dict(custom_norms or {}),
    }
    if isinstance(branding_dict, dict) and branding_dict:
        payload["branding"] = dict(branding_dict)
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def parse_g8_price_pack_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    """Đọc & kiểm chứng tệp `.g8price` (hoặc JSON bộ giá G8) trả về `base_prices`, `custom_norms`, `branding`."""
    try:
        raw = json.loads(raw_bytes.decode("utf-8-sig"))
    except Exception as exc:
        raise ValueError(f"Tệp bộ giá .g8price không phải định dạng JSON UTF-8 hợp lệ: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Cấu trúc tệp .g8price không hợp lệ (cần đối tượng JSON).")

    raw_prices = raw.get("base_prices")
    if not isinstance(raw_prices, dict) or not raw_prices:
        raise ValueError("Tệp .g8price không chứa bảng `base_prices` hợp lệ.")

    valid_codes = set(G8_RESOURCE_BY_CODE.keys())
    clean_prices: Dict[str, float] = {}
    for k, v in raw_prices.items():
        sk = str(k)
        if sk in valid_codes:
            clean_prices[sk] = round(max(0.0, float(v or 0.0)), 0)
    if not clean_prices:
        raise ValueError("Không có mã tài nguyên G8 hợp lệ nào trong tệp .g8price.")

    raw_norms = raw.get("custom_norms")
    clean_norms: Dict[str, List[Dict[str, Any]]] = {}
    if isinstance(raw_norms, dict):
        for ncode, rlist in raw_norms.items():
            if str(ncode) in NORM_BY_CODE and isinstance(rlist, list):
                clean_norms[str(ncode)] = [dict(x) for x in rlist if isinstance(x, dict)]

    branding_d = dict(raw["branding"]) if isinstance(raw.get("branding"), dict) else None
    return {
        "pack_name": str(raw.get("pack_name", "") or ""),
        "exported_at": str(raw.get("exported_at", "") or ""),
        "base_prices": clean_prices,
        "custom_norms": clean_norms,
        "branding": branding_d,
    }
