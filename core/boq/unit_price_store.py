"""Quản lý Danh mục Đơn giá Vật liệu & Nhân công chi tiết (lưu mặc định bền vững ra JSON)."""

from __future__ import annotations

import copy
import json
import logging
import os
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_UNIT_PRICE_STORE_PATH = os.path.join(_REPO_ROOT, "data", "default_unit_prices.json")

PRICE_GROUP_ORDER: List[str] = [
    "Đào đắp & Nền móng",
    "Bê tông Lót & Kết cấu",
    "Cọc ép BTCT",
    "Cốt thép (theo đường kính)",
    "Ván khuôn & Hệ chống",
    "Kết cấu Thép, Sàn Deck & Sơn PCCC",
]

# Bộ đơn giá chuẩn gốc tham chiếu thị trường xây dựng dân dụng Việt Nam (VNĐ)
MASTER_UNIT_PRICE_CATALOG: List[Dict[str, Any]] = [
    # --- 1. Đào đắp & Nền móng ---
    {
        "key": "excavation",
        "group": "Đào đắp & Nền móng",
        "item": "Đào đất hố móng, rãnh đà kiềng & bể ngầm",
        "unit": "m³",
        "unit_price_vnd": 180_000,
        "note": "Đào máy kết hợp sửa thủ công đáy móng",
    },
    {
        "key": "backfill",
        "group": "Đào đắp & Nền móng",
        "item": "Đắp đất hoàn trả hố móng (đầm chặt)",
        "unit": "m³",
        "unit_price_vnd": 95_000,
        "note": "San lấp & đầm cóc từng lớp theo quy định",
    },
    {
        "key": "disposal",
        "group": "Đào đắp & Nền móng",
        "item": "Vận chuyển đất thừa đổ bãi",
        "unit": "m³",
        "unit_price_vnd": 145_000,
        "note": "Xúc lên xe & vận chuyển ra bãi thải",
    },
    # --- 2. Bê tông Lót & Bê tông Kết cấu theo từng Mác ---
    {
        "key": "lean_concrete_B7.5",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông lót B7.5 (M100 — đá 4×6/1×2)",
        "unit": "m³",
        "unit_price_vnd": 1_150_000,
        "note": "Vật tư + nhân công đổ đầm dày 100mm",
    },
    {
        "key": "lean_concrete_B10",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông lót B10 (M150 — đá 1×2)",
        "unit": "m³",
        "unit_price_vnd": 1_250_000,
        "note": "Vật tư + nhân công đổ đầm dày 100mm",
    },
    {
        "key": "concrete_B15",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B15 (M200)",
        "unit": "m³",
        "unit_price_vnd": 1_670_000,
        "note": "BT tươi ~1,350,000 + bơm/nhân công đổ ~320,000",
    },
    {
        "key": "concrete_B20",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B20 (M250)",
        "unit": "m³",
        "unit_price_vnd": 1_770_000,
        "note": "BT tươi ~1,450,000 + bơm/nhân công đổ ~320,000",
    },
    {
        "key": "concrete_B25",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B25 (M300)",
        "unit": "m³",
        "unit_price_vnd": 1_870_000,
        "note": "BT tươi ~1,550,000 + bơm/nhân công đổ ~320,000",
    },
    {
        "key": "concrete_B30",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B30 (M350)",
        "unit": "m³",
        "unit_price_vnd": 2_000_000,
        "note": "BT tươi ~1,680,000 + bơm/nhân công đổ ~320,000",
    },
    {
        "key": "concrete_B35",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B35 (M400)",
        "unit": "m³",
        "unit_price_vnd": 2_140_000,
        "note": "BT tươi ~1,820,000 + bơm/nhân công đổ ~320,000",
    },
    {
        "key": "concrete_B40",
        "group": "Bê tông Lót & Kết cấu",
        "item": "Bê tông kết cấu thương phẩm B40 (M500)",
        "unit": "m³",
        "unit_price_vnd": 2_280_000,
        "note": "BT tươi ~1,960,000 + bơm/nhân công đổ ~320,000",
    },
    # --- 3. Cọc ép BTCT theo tiết diện ---
    {
        "key": "pile_200",
        "group": "Cọc ép BTCT",
        "item": "Cọc ép BTCT 200×200 mm (cung cấp + ép tải/neo)",
        "unit": "md",
        "unit_price_vnd": 320_000,
        "note": "Đơn giá trọn gói theo mét dài cọc ép",
    },
    {
        "key": "pile_250",
        "group": "Cọc ép BTCT",
        "item": "Cọc ép BTCT 250×250 mm (cung cấp + ép tải/neo)",
        "unit": "md",
        "unit_price_vnd": 380_000,
        "note": "Đơn giá trọn gói theo mét dài cọc ép",
    },
    {
        "key": "pile_300",
        "group": "Cọc ép BTCT",
        "item": "Cọc ép BTCT 300×300 mm (cung cấp + ép tải/neo)",
        "unit": "md",
        "unit_price_vnd": 480_000,
        "note": "Đơn giá trọn gói theo mét dài cọc ép",
    },
    # --- 4. Cốt thép chi tiết theo từng đường kính (Ø6 -> Ø25) ---
    {
        "key": "rebar_d6",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cuộn Ø6 (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 22_500,
        "note": "Thép đai dầm, cột, lanh tô, cấu tạo",
    },
    {
        "key": "rebar_d8",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cuộn Ø8 (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 22_500,
        "note": "Thép đai, thép sàn/cấu tạo cuộn",
    },
    {
        "key": "rebar_d10",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø10 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 23_200,
        "note": "Thép sàn, cầu thang, cấu tạo dầm",
    },
    {
        "key": "rebar_d12",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø12 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 23_400,
        "note": "Thép sàn chịu lực, móng, thang, giá dầm",
    },
    {
        "key": "rebar_d14",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø14 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 23_600,
        "note": "Thép chủ móng, dầm phụ, đà kiềng",
    },
    {
        "key": "rebar_d16",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø16 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 23_800,
        "note": "Thép chủ dầm, cột, móng, đà kiềng",
    },
    {
        "key": "rebar_d18",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø18 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 24_000,
        "note": "Thép chủ dầm chính, cột chịu lực",
    },
    {
        "key": "rebar_d20",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø20 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 24_200,
        "note": "Thép chủ dầm nhịp lớn, cột tầng dưới",
    },
    {
        "key": "rebar_d22",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø22 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 24_500,
        "note": "Thép chủ dầm nhịp lớn, cột chịu tải nặng",
    },
    {
        "key": "rebar_d25",
        "group": "Cốt thép (theo đường kính)",
        "item": "Cốt thép cây Ø25 — 11.7m (vật tư + gia công lắp dựng)",
        "unit": "kg",
        "unit_price_vnd": 24_800,
        "note": "Thép chủ dầm/cột tải trọng đặc biệt lớn",
    },
    # --- 5. Ván khuôn & Hệ chống đỡ theo từng bộ phận ---
    {
        "key": "formwork_foundation",
        "group": "Ván khuôn & Hệ chống",
        "item": "Ván khuôn Móng, Cổ cột & Đà kiềng (vật tư + nhân công)",
        "unit": "m²",
        "unit_price_vnd": 195_000,
        "note": "Ván khuôn thành móng, cổ móng, 2 thành đà kiềng",
    },
    {
        "key": "formwork_column",
        "group": "Ván khuôn & Hệ chống",
        "item": "Ván khuôn Cột tầng (phủ phim + gông cột + nhân công)",
        "unit": "m²",
        "unit_price_vnd": 225_000,
        "note": "Ván khuôn cột các tầng từ Tầng 1 lên Mái",
    },
    {
        "key": "formwork_beam_slab",
        "group": "Ván khuôn & Hệ chống",
        "item": "Ván khuôn Dầm, Sàn & Ban công (phủ phim + hệ cây chống)",
        "unit": "m²",
        "unit_price_vnd": 215_000,
        "note": "Đáy/thành dầm, đáy sàn, ban công & hệ giàn giáo chống",
    },
    {
        "key": "formwork_stair_aux",
        "group": "Ván khuôn & Hệ chống",
        "item": "Ván khuôn Cầu thang bộ, Lanh tô & Bể ngầm",
        "unit": "m²",
        "unit_price_vnd": 240_000,
        "note": "Cấu kiện hình học phức tạp, thành bậc & bể ngầm",
    },
    # --- 6. Kết cấu Thép, Sàn Deck & Sơn PCCC (Khung Zamil & Nhà phố Khung thép) ---
    {
        "key": "steel_main_frame",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Khung thép chính (Cột, Kèo, Dầm chính/phụ H-I tổ hợp)",
        "unit": "kg",
        "unit_price_vnd": 41_000,
        "note": "Vật tư thép + gia công CNC + lắp dựng hoàn thiện",
    },
    {
        "key": "steel_plates_stiffeners",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Bản đế, mặt bích nút khung, bản ốp & sườn tăng cứng",
        "unit": "kg",
        "unit_price_vnd": 43_000,
        "note": "Cắt CNC, khoan lỗ & hàn tổ hợp tại xưởng",
    },
    {
        "key": "steel_secondary_purlin",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Xà gồ C/Z mạ kẽm & kết cấu phụ nhà thép",
        "unit": "kg",
        "unit_price_vnd": 36_000,
        "note": "Vật tư + lắp dựng trên mái/vách",
    },
    {
        "key": "steel_bracing",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Hệ giằng chữ X, thanh chống dọc & ty giằng xà gồ",
        "unit": "kg",
        "unit_price_vnd": 35_000,
        "note": "Thép tròn/cáp/ống giằng kèm tăng-đơ",
    },
    {
        "key": "steel_anchor_bolt",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Bu-lông neo chân cột bẻ móc/chữ J (kèm tán & long-đền)",
        "unit": "bộ",
        "unit_price_vnd": 95_000,
        "note": "Cấp bền 5.6 / 8.8 đặt sẵn trong cổ móng",
    },
    {
        "key": "steel_hs_bolt",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Bu-lông cường độ cao nút khung / liên kết xà gồ",
        "unit": "bộ",
        "unit_price_vnd": 32_000,
        "note": "Cấp bền 8.8 / 10.9 siết đủ lực",
    },
    {
        "key": "steel_stud",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Đinh chống cắt liên hợp Stud (hàn hồ quang trên dầm)",
        "unit": "cái",
        "unit_price_vnd": 18_000,
        "note": "Bao gồm vòng gốm & nhân công bắn đinh",
    },
    {
        "key": "steel_deck_sheet",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Tôn sàn Deck mạ kẽm (H50W1000 / H75W900)",
        "unit": "m²",
        "unit_price_vnd": 265_000,
        "note": "Cung cấp & lắp đặt hoàn thiện trên hệ dầm thép",
    },
    {
        "key": "steel_roof_sheet",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Tôn lợp mái 5 sóng / seamlock (vật tư + lắp dựng)",
        "unit": "m²",
        "unit_price_vnd": 215_000,
        "note": "Kèm vít bắn tôn & phụ kiện úp nóc",
    },
    {
        "key": "steel_wall_sheet",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Tôn thưng vách nhà xưởng (vật tư + lắp dựng)",
        "unit": "m²",
        "unit_price_vnd": 195_000,
        "note": "Vách biên & 2 đầu hồi",
    },
    {
        "key": "steel_rust_paint",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Sơn chống gỉ Epoxy/Alkyd kết cấu thép (2 lót + 2 phủ)",
        "unit": "m²",
        "unit_price_vnd": 95_000,
        "note": "Làm sạch bề mặt Sa2.0–2.5 & sơn hoàn thiện",
    },
    {
        "key": "steel_fire_paint",
        "group": "Kết cấu Thép, Sàn Deck & Sơn PCCC",
        "item": "Sơn chống cháy PCCC kết cấu thép (QCVN 06:2022)",
        "unit": "m²",
        "unit_price_vnd": 360_000,
        "note": "Định mức tham khảo R60–R90 theo hệ số tiết diện Ap/V",
    },
]

_MASTER_BY_KEY: Dict[str, Dict[str, Any]] = {it["key"]: it for it in MASTER_UNIT_PRICE_CATALOG}


def get_factory_unit_price_book() -> Dict[str, Dict[str, Any]]:
    """Trả về bản sao mới của bảng đơn giá gốc tham chiếu (key -> dict)."""
    return {it["key"]: copy.deepcopy(it) for it in MASTER_UNIT_PRICE_CATALOG}


def load_saved_unit_price_book(
    store_path: Optional[str] = None,
) -> Tuple[Dict[str, Dict[str, Any]], Optional[str]]:
    """
    Nạp bảng đơn giá mặc định đã lưu từ JSON (merge với bảng chuẩn gốc để không thiếu mã mới).
    Trả về (price_book_by_key, updated_at_str_or_None).
    """
    path = store_path or DEFAULT_UNIT_PRICE_STORE_PATH
    book = get_factory_unit_price_book()
    updated_at: Optional[str] = None

    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if isinstance(payload, dict):
                updated_at = payload.get("updated_at")
                raw_prices = payload.get("prices", payload)
                if isinstance(raw_prices, dict):
                    for k, val in raw_prices.items():
                        if k not in book:
                            continue
                        if isinstance(val, dict):
                            p = val.get("unit_price_vnd", book[k]["unit_price_vnd"])
                            book[k]["unit_price_vnd"] = max(0, int(round(float(p))))
                            if "note" in val and isinstance(val["note"], str):
                                book[k]["note"] = val["note"]
                        elif isinstance(val, (int, float)):
                            book[k]["unit_price_vnd"] = max(0, int(round(float(val))))
        except Exception as exc:
            # Nếu file JSON hỏng, ghi cảnh báo và tự động hồi về bảng gốc an toàn
            logger.warning("Không thể đọc file đơn giá '%s' (%s); hồi về bảng đơn giá mặc định.", path, exc)
    return book, updated_at


def save_unit_price_book(
    price_book: Dict[str, Dict[str, Any]],
    store_path: Optional[str] = None,
) -> str:
    """Lưu bảng đơn giá vật liệu mặc định ra file JSON bền vững (tự động chỉ lưu phiên nếu PUBLIC_WEB_MODE=1)."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if store_path is None and str(os.environ.get("PUBLIC_WEB_MODE", "")).strip().lower() in ("1", "true", "yes"):
        return ts
    path = store_path or DEFAULT_UNIT_PRICE_STORE_PATH
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    serialized: Dict[str, Dict[str, Any]] = {}
    for it in MASTER_UNIT_PRICE_CATALOG:
        k = it["key"]
        src = price_book.get(k, it)
        serialized[k] = {
            "unit_price_vnd": max(0, int(round(float(src.get("unit_price_vnd", it["unit_price_vnd"]))))),
            "note": str(src.get("note", it.get("note", ""))),
        }
    payload = {
        "schema_version": 1,
        "updated_at": ts,
        "prices": serialized,
    }
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)
    return ts


def update_saved_unit_prices(
    updates: Dict[str, int],
    store_path: Optional[str] = None,
) -> Tuple[Dict[str, Dict[str, Any]], str]:
    """Cập nhật một phần hoặc toàn bộ đơn giá theo key và tự động lưu ngay vào file mặc định."""
    book, _ = load_saved_unit_price_book(store_path=store_path)
    for k, v in updates.items():
        if k in book:
            book[k]["unit_price_vnd"] = max(0, int(round(float(v))))
    ts = save_unit_price_book(book, store_path=store_path)
    return book, ts


def reset_saved_unit_price_book(
    store_path: Optional[str] = None,
) -> Tuple[Dict[str, Dict[str, Any]], str]:
    """Khôi phục bộ đơn giá gốc tham chiếu và ghi đè lại file mặc định."""
    book = get_factory_unit_price_book()
    ts = save_unit_price_book(book, store_path=store_path)
    return book, ts


def get_ordered_price_catalog_rows(price_book: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Trả về danh sách dòng chuẩn theo thứ tự nhóm vật liệu để hiển thị lên UI / Excel."""
    rows: List[Dict[str, Any]] = []
    for base in MASTER_UNIT_PRICE_CATALOG:
        k = base["key"]
        cur = price_book.get(k, base)
        rows.append(
            {
                "key": k,
                "group": base["group"],
                "item": base["item"],
                "unit": base["unit"],
                "unit_price_vnd": int(round(float(cur.get("unit_price_vnd", base["unit_price_vnd"])))),
                "note": str(cur.get("note", base.get("note", ""))),
            }
        )
    return rows
def resolve_steel_boq_price_key(category: str, desc: str, unit: str) -> Optional[str]:
    """Ánh xạ dòng BOQ Khung Zamil / Nhà phố Khung thép về mã đơn giá chuẩn trong MASTER_UNIT_PRICE_CATALOG."""
    cat_l = str(category or "").lower()
    desc_l = str(desc or "").lower()
    u_l = str(unit or "").strip().lower()

    if "chống cháy" in cat_l or "chống cháy" in desc_l:
        return "steel_fire_paint"
    if "chống gỉ" in cat_l or "chống gỉ" in desc_l:
        return "steel_rust_paint"
    if "đào đất" in desc_l or "hố móng" in desc_l:
        return "excavation"
    if "bê tông lót" in desc_l:
        return "lean_concrete_B10" if "b10" in desc_l else "lean_concrete_B7.5"
    if "cọc btct" in desc_l or "cọc vuông" in desc_l or (u_l == "md" and "móng" in cat_l):
        if "200" in desc_l:
            return "pile_200"
        if "300" in desc_l or "350" in desc_l:
            return "pile_300"
        return "pile_250"
    if "bê tông" in cat_l or "bê tông" in desc_l:
        for grade in ("b40", "b35", "b30", "b25", "b20", "b15"):
            if grade in desc_l:
                return f"concrete_{grade.upper()}"
        return "concrete_B25"
    if "lưới thép" in desc_l:
        return "rebar_d8"
    if "cốt thép" in desc_l:
        return "rebar_d16"
    if "bản đế" in desc_l or "mặt bích" in desc_l or "sườn tăng cứng" in desc_l or "gân tăng cứng" in desc_l:
        return "steel_plates_stiffeners"
    if "bu-lông neo" in desc_l or "neo chân cột" in desc_l:
        return "steel_anchor_bolt"
    if "bu-lông" in cat_l or "bu-lông" in desc_l:
        return "steel_hs_bolt"
    if "stud" in cat_l or "stud" in desc_l or "đinh chống cắt" in desc_l:
        return "steel_stud"
    if "sàn deck" in cat_l or "tôn deck" in desc_l or "tôn sàn deck" in desc_l:
        return "steel_deck_sheet"
    if "tôn lợp mái" in desc_l or "tôn mái" in desc_l or ("tôn" in cat_l and "mái" in desc_l):
        return "steel_roof_sheet"
    if "tôn thưng vách" in desc_l or "tôn vách" in desc_l or ("tôn" in cat_l and "vách" in desc_l):
        return "steel_wall_sheet"
    if "giằng" in desc_l or "ty giằng" in desc_l:
        return "steel_bracing"
    if "xà gồ" in desc_l or "kết cấu phụ" in cat_l:
        return "steel_secondary_purlin"
    if "cột" in desc_l or "kèo" in desc_l or "dầm" in desc_l or "khung chính" in cat_l or "khung thép" in cat_l or "thép" in cat_l:
        return "steel_main_frame"
    return None
