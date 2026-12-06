"""Thư viện Định mức Chuẩn Công ty (76+ công tác): Tìm kiếm không dấu đa từ khóa, Tính diễn giải KL an toàn, Checklist 2 chế độ & Đổi nhanh BT Thương phẩm ↔ Thủ công."""

from __future__ import annotations

import ast
import operator
import re
import unicodedata
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.quote_g8_engine import get_effective_g8_base_prices, recalculate_quote_from_g8_master
from core.quote_norms_engine import (
    CONSTRUCTION_NORM_CATALOG,
    NORM_BY_CODE,
    build_quote_item_from_norm,
)
from models.site_management_model import QuoteLineItem, SiteManagementData

# Từ điển viết tắt thi công phổ biến giúp gõ cực nhanh
_ABBREV_MAP: Dict[str, str] = {
    "bt": "be tong",
    "btct": "be tong",
    "tp": "thuong pham",
    "tc": "thu cong",
    "vk": "van khuon",
    "cp": "cop pha",
    "ct": "chong tham",
    "wc": "ve sinh",
    "dk": "da kieng",
    "gm": "giang mong",
    "me": "dien nuoc",
    "tbvs": "thiet bi ve sinh",
    "xb": "xa ban",
    "gt": "gach the",
    "go": "gach ong",
}

# Ánh xạ đổi nhanh 1 chạm giữa Bê tông Thương phẩm <-> Bê tông Trộn thủ công
_CONCRETE_SWAP_TO_MANUAL: Dict[str, str] = {
    "AF.11111": "NG-BTC-LOT",
    "AF.11211": "NG-BTC-M250",
    "AF.11212": "NG-BTC-COT",
    "AF.11213": "NG-BTC-DS",
    "AF.11214": "NG-BTC-DS",
    "AF.11215": "NG-BTC-DS",
    "NG-BTP-B20": "NG-BTC-M250",
    "NG-BTP-B225": "NG-BTC-DS300",
    "NG-BTP-B25": "NG-BTC-DS300",
    "NG-BTP-XA": "NG-BTC-M250",
}

_CONCRETE_SWAP_TO_COMMERCIAL: Dict[str, str] = {
    "NG-BTC-LOT": "AF.11111",
    "NG-BTC-M200": "NG-BTP-B20",
    "NG-BTC-M250": "NG-BTP-B20",
    "NG-BTC-COT": "NG-BTP-B225",
    "NG-BTC-DS": "NG-BTP-B225",
    "NG-BTC-DS300": "NG-BTP-B25",
    "NG-BTC-NEN": "NG-BTP-XA",
}

# 6 Bộ Báo giá Mẫu dạng Checklist chia rõ 2 chế độ: Xây mới nhà phố & Sửa chữa – Cải tạo
COMPANY_QUOTE_TEMPLATE_PACKS: Dict[str, Dict[str, Any]] = {
    "new_rough": {
        "label": "🏗️ Xây mới — Phần Thô đầy đủ (Móng, BTCT, Xây tô, M&E âm)",
        "project_type": "Xây mới nhà phố",
        "description": "Khung công tác Phần Thô chuẩn nhà phố (tích chọn bỏ bớt nếu không ép cọc hoặc đổi sang BT thủ công).",
        "items": [
            ("Móng & Phần ngầm", "AC.25112"),
            ("Móng & Phần ngầm", "NG-DM-DAPCOC"),
            ("Móng & Phần ngầm", "AB.11411"),
            ("Móng & Phần ngầm", "NG-DM-CAT"),
            ("Móng & Phần ngầm", "AF.11111"),
            ("Móng & Phần ngầm", "NG-DM-BEPHOT"),
            ("Móng & Phần ngầm", "NG-BTP-B225"),
            ("Phần Thân (BTCT)", "NG-BTC-COT"),
            ("Phần Thân (BTCT)", "NG-BTP-B25"),
            ("Phần Thân (BTCT)", "AF.61111"),
            ("Phần Thân (BTCT)", "AF.81122"),
            ("Xây tô & M&E âm", "AE.22213"),
            ("Xây tô & M&E âm", "AE.22223"),
            ("Xây tô & M&E âm", "NG-XT-THE100"),
            ("Xây tô & M&E âm", "NG-XT-LUOI"),
            ("Xây tô & M&E âm", "AK.21223"),
            ("Xây tô & M&E âm", "AK.23212"),
            ("Xây tô & M&E âm", "BA.11101"),
            ("Xây tô & M&E âm", "BB.11101"),
        ],
    },
    "new_turnkey": {
        "label": "🏠 Xây mới — Trọn gói (Chìa khóa trao tay: Thô + Hoàn thiện)",
        "project_type": "Xây mới nhà phố",
        "description": "Đầy đủ công tác từ Móng, Kết cấu BTCT, Xây tô đến Chống thấm, Ốp lát, Sơn bả, Thạch cao, Cửa & TBVS.",
        "items": [
            ("Móng & Phần ngầm", "AC.25112"),
            ("Móng & Phần ngầm", "AB.11411"),
            ("Móng & Phần ngầm", "AF.11111"),
            ("Móng & Phần ngầm", "NG-DM-BEPHOT"),
            ("Phần Thân (BTCT)", "NG-BTP-B225"),
            ("Phần Thân (BTCT)", "AF.61111"),
            ("Phần Thân (BTCT)", "AF.81122"),
            ("Xây tô & M&E âm", "AE.22213"),
            ("Xây tô & M&E âm", "AE.22223"),
            ("Xây tô & M&E âm", "AK.21223"),
            ("Xây tô & M&E âm", "AK.23212"),
            ("Xây tô & M&E âm", "BA.11101"),
            ("Xây tô & M&E âm", "BB.11101"),
            ("Hoàn thiện", "AK.91112"),
            ("Hoàn thiện", "NG-CT-COONG"),
            ("Hoàn thiện", "AK.51222"),
            ("Hoàn thiện", "AK.31222"),
            ("Hoàn thiện", "NG-OL-LEN"),
            ("Hoàn thiện", "NG-OL-DA"),
            ("Hoàn thiện", "AK.71112"),
            ("Hoàn thiện", "NG-ST-TCAM"),
            ("Hoàn thiện", "AK.82112"),
            ("Hoàn thiện", "AK.82212"),
            ("Hoàn thiện", "AI.61112"),
            ("Hoàn thiện", "NG-KH-CUAGO"),
            ("Hoàn thiện", "AI.63112"),
            ("Hoàn thiện", "BA.21102"),
            ("Hoàn thiện", "BB.21102"),
            ("Hoàn thiện", "HT.99001"),
        ],
    },
    "new_finishing_only": {
        "label": "🎨 Hoàn thiện nhà đã xây thô",
        "project_type": "Xây mới nhà phố",
        "description": "Dành cho công trình nhà phố/shophouse đã xong phần thô, chỉ lập báo giá hoàn thiện & lắp đặt thiết bị.",
        "items": [
            ("Chống thấm & Cán nền", "NG-CT-DOC"),
            ("Chống thấm & Cán nền", "AK.91112"),
            ("Chống thấm & Cán nền", "NG-CT-COONG"),
            ("Ốp lát & Đá", "AK.51222"),
            ("Ốp lát & Đá", "AK.31222"),
            ("Ốp lát & Đá", "NG-OL-LEN"),
            ("Ốp lát & Đá", "NG-OL-DA"),
            ("Trần & Sơn bả", "AK.71112"),
            ("Trần & Sơn bả", "NG-ST-TCAM"),
            ("Trần & Sơn bả", "AK.82112"),
            ("Trần & Sơn bả", "AK.82212"),
            ("Cửa, M&E & Bàn giao", "AI.61112"),
            ("Cửa, M&E & Bàn giao", "NG-KH-CUAGO"),
            ("Cửa, M&E & Bàn giao", "AI.63112"),
            ("Cửa, M&E & Bàn giao", "BA.21102"),
            ("Cửa, M&E & Bàn giao", "BB.21102"),
            ("Cửa, M&E & Bàn giao", "HT.99001"),
        ],
    },
    "reno_full": {
        "label": "🛠️ Sửa chữa – Cải tạo Trọn gói nhà phố",
        "project_type": "Sửa chữa – Cải tạo",
        "description": "Đầy đủ quy trình cải tạo: Che chắn, Phá dỡ, Vận chuyển xà bần, Nâng nền/Gia cố, Xây tô dặm vá & Hoàn thiện.",
        "items": [
            ("Phá dỡ & Chuẩn bị", "SC.01"),
            ("Phá dỡ & Chuẩn bị", "SC.02"),
            ("Phá dỡ & Chuẩn bị", "SC.03"),
            ("Phá dỡ & Chuẩn bị", "SC.04"),
            ("Phá dỡ & Chuẩn bị", "SC.06"),
            ("Gia cố & Cải tạo", "SC.07"),
            ("Gia cố & Cải tạo", "NG-SC-NANGNEN"),
            ("Gia cố & Cải tạo", "NG-BTC-DS"),
            ("Gia cố & Cải tạo", "AE.22223"),
            ("Gia cố & Cải tạo", "NG-SC-DAMVA"),
            ("Hoàn thiện cải tạo", "SC.09"),
            ("Hoàn thiện cải tạo", "SC.10"),
            ("Hoàn thiện cải tạo", "AK.51222"),
            ("Hoàn thiện cải tạo", "AK.31222"),
            ("Hoàn thiện cải tạo", "AK.71112"),
            ("Hoàn thiện cải tạo", "SC.11"),
            ("Hoàn thiện cải tạo", "AK.82112"),
            ("Hoàn thiện cải tạo", "HT.99001"),
        ],
    },
    "reno_wet_kitchen": {
        "label": "🚿 Cải tạo Khu vực WC – Bếp – Chống thấm",
        "project_type": "Sửa chữa – Cải tạo",
        "description": "Gói sửa chữa cục bộ khu ẩm ướt: đục gạch cũ, chống thấm 2 lớp + cổ ống, đi lại cấp thoát nước, ốp lát & lắp TBVS.",
        "items": [
            ("Phá dỡ WC/Bếp", "SC.01"),
            ("Phá dỡ WC/Bếp", "SC.03"),
            ("Phá dỡ WC/Bếp", "SC.06"),
            ("Chống thấm & M&E", "NG-CT-DOC"),
            ("Chống thấm & M&E", "NG-CT-COONG"),
            ("Chống thấm & M&E", "AK.91112"),
            ("Chống thấm & M&E", "SC.10"),
            ("Ốp lát & Thiết bị", "AK.51222"),
            ("Ốp lát & Thiết bị", "AK.31222"),
            ("Ốp lát & Thiết bị", "NG-ST-TCAM"),
            ("Ốp lát & Thiết bị", "BB.21102"),
        ],
    },
    "reno_facade_lift": {
        "label": "🧱 Cải tạo Mặt tiền – Nâng tầng (Sàn Deck / Thép hình)",
        "project_type": "Sửa chữa – Cải tạo",
        "description": "Gói nâng tầng nhẹ & làm mới mặt tiền: khoan cấy thép, gia cố thép hình, sàn deck/Cemboard, mái tôn PU, cửa nhôm & sơn ngoài.",
        "items": [
            ("Phá dỡ & Gia cố", "SC.05"),
            ("Phá dỡ & Gia cố", "SC.07"),
            ("Phá dỡ & Gia cố", "NG-SC-GIACO"),
            ("Phá dỡ & Gia cố", "SC.08"),
            ("Phá dỡ & Gia cố", "NG-BTC-COT"),
            ("Mặt tiền & Mái", "NG-KH-MAITON"),
            ("Mặt tiền & Mái", "NG-SC-DAMVA"),
            ("Mặt tiền & Mái", "AI.61112"),
            ("Mặt tiền & Mái", "NG-OL-DA"),
            ("Mặt tiền & Mái", "AK.82212"),
            ("Mặt tiền & Mái", "HT.99001"),
        ],
    },
}


def strip_vn_accents(text: str) -> str:
    """Bỏ dấu tiếng Việt và chuẩn hóa chữ thường để tìm kiếm cực nhanh như G8."""
    s = str(text or "").strip().lower()
    s = s.replace("đ", "d").replace("×", "x")
    nfd = unicodedata.normalize("NFD", s)
    cleaned = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", cleaned).strip()


def _expand_query_tokens(query: str) -> List[str]:
    norm_q = strip_vn_accents(query)
    if not norm_q:
        return []
    out: List[str] = []
    for tok in re.split(r"[\s,;/]+", norm_q):
        if not tok:
            continue
        expanded = _ABBREV_MAP.get(tok, tok)
        out.extend(expanded.split())
    return out


def get_norm_categories(work_type: str = "all") -> List[str]:
    """Trả về danh sách nhóm công tác hiện có trong Thư viện Công ty."""
    seen: List[str] = []
    for item in CONSTRUCTION_NORM_CATALOG:
        wt = str(item.get("work_type", "both"))
        if work_type == "new" and wt == "renovation":
            continue
        if work_type == "renovation" and wt == "new":
            continue
        cat = str(item.get("category", "Khác") or "Khác")
        if cat not in seen:
            seen.append(cat)
    return seen


def search_company_norms(
    query: str = "",
    *,
    work_type: str = "all",
    category: str = "Tất cả",
    concrete_mode: str = "all",
    limit: int = 80,
) -> List[Dict[str, Any]]:
    """
    Tìm kiếm thông minh trong Thư viện Định mức Công ty:
    - Không phân biệt dấu tiếng Việt, hỗ trợ nhiều từ khóa rời & từ viết tắt (bt, tc, tp, vk, ct, wc...).
    - Lọc theo chế độ Xây mới / Sửa chữa – Cải tạo, Nhóm công tác và loại Bê tông (Thương phẩm / Thủ công).
    """
    tokens = _expand_query_tokens(query)
    scored: List[Tuple[int, Dict[str, Any]]] = []

    for item in CONSTRUCTION_NORM_CATALOG:
        wt = str(item.get("work_type", "both"))
        if work_type == "new" and wt == "renovation":
            continue
        if work_type == "renovation" and wt == "new":
            continue

        cat = str(item.get("category", "") or "")
        if category and category != "Tất cả" and cat != category:
            continue

        code = str(item.get("norm_code", "") or "")
        if concrete_mode == "manual" and not code.startswith("NG-BTC-"):
            continue
        if concrete_mode == "commercial" and not (code.startswith("NG-BTP-") or code.startswith("AF.1121")):
            continue

        haystack = strip_vn_accents(
            f"{code} {item.get('item_name', '')} {cat} {item.get('phase', '')} {item.get('spec_note', '')} {item.get('unit', '')}"
        )
        if tokens and not all(t in haystack for t in tokens):
            continue

        score = 0
        code_norm = strip_vn_accents(code)
        name_norm = strip_vn_accents(str(item.get("item_name", "")))
        if tokens:
            if any(code_norm.startswith(t) for t in tokens):
                score += 40
            score += sum(12 for t in tokens if t in name_norm)
        # Ưu tiên đúng loại hình công trình hiện hành lên đầu
        if work_type == "renovation" and wt == "renovation":
            score += 10
        elif work_type == "new" and wt == "new":
            score += 5
        if code.startswith("NG-"):
            score += 3
        scored.append((score, item))

    scored.sort(key=lambda pair: (-pair[0], str(pair[1].get("category", "")), str(pair[1].get("norm_code", ""))))
    return [it for _, it in scored[: max(1, int(limit))]]


_SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}
_SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BIN_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Div) and abs(right) < 1e-12:
            raise ZeroDivisionError("Chia cho 0")
        return float(_SAFE_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return float(_SAFE_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand)))
    raise ValueError("Biểu thức chứa phép toán không hợp lệ")


def eval_qty_formula(expr: str) -> Tuple[Optional[float], str]:
    """
    Tính an toàn biểu thức Diễn giải khối lượng (VD: '2*(4.5+12)*3.4 - 3*1.2*2.2').
    - Hỗ trợ bỏ ghi chú đặt trong ngoặc vuông `[Tầng 1]` hoặc trước dấu `:` (`Tường trục A: 4.5*3.4`).
    - Hỗ trợ dấu `×`, `x` (giữa 2 số), `÷`, dấu `=` ở đầu.
    - Trả về (giá_trị_làm_tròn_3_số | None, thông_báo_lỗi_hoặc_rỗng).
    """
    raw = str(expr or "").strip()
    if not raw:
        return None, ""
    # Bỏ phần nhãn ghi chú trước dấu ':' nếu có
    if ":" in raw:
        raw = raw.rsplit(":", 1)[-1].strip()
    # Bỏ ghi chú trong ngoặc vuông [...]
    raw = re.sub(r"\[[^\]]*\]", "", raw).strip()
    if raw.startswith("="):
        raw = raw[1:].strip()
    if not raw:
        return None, ""

    cleaned = raw.replace("×", "*").replace("÷", "/").replace(",", ".")
    cleaned = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", "*", cleaned)
    if not re.fullmatch(r"[0-9.\s+\-*/()]+", cleaned):
        return None, "Chỉ hỗ trợ số và phép toán + - * / ( )"
    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _eval_ast_node(tree)
        return round(max(0.0, float(val)), 3), ""
    except ZeroDivisionError:
        return None, "Lỗi chia cho 0"
    except Exception:
        return None, "Cú pháp biểu thức chưa hợp lệ"


def get_template_packs_for_project_type(project_type: str) -> List[Tuple[str, Dict[str, Any]]]:
    """Trả về danh sách bộ mẫu ưu tiên đúng loại hình (Xây mới / Sửa chữa – Cải tạo) lên đầu."""
    ptype = str(project_type or "Xây mới nhà phố")
    primary = [(k, v) for k, v in COMPANY_QUOTE_TEMPLATE_PACKS.items() if v["project_type"] == ptype]
    secondary = [(k, v) for k, v in COMPANY_QUOTE_TEMPLATE_PACKS.items() if v["project_type"] != ptype]
    return primary + secondary


def build_items_from_template_selection(
    pack_key: str,
    selected_norm_codes: Sequence[str],
    sm: SiteManagementData,
    *,
    default_floor_zone: str = "",
) -> List[QuoteLineItem]:
    """Tạo danh sách QuoteLineItem từ các công tác người dùng đã tích chọn trong Bộ Báo giá Mẫu."""
    pack = COMPANY_QUOTE_TEMPLATE_PACKS.get(pack_key)
    if not pack:
        return []
    wanted = set(selected_norm_codes)
    existing_n = len(sm.quote_items or [])
    created: List[QuoteLineItem] = []
    for zone_name, norm_code in pack["items"]:
        if norm_code not in wanted or norm_code not in NORM_BY_CODE:
            continue
        existing_n += 1
        q = build_quote_item_from_norm(
            norm_code=norm_code,
            base_qty=0.0,
            multiplier=1.0,
            line_id=f"BG-{existing_n:02d}",
            source="Thư viện Công ty",
            floor_zone=default_floor_zone or zone_name,
        )
        created.append(q)
    if created:
        sm.quote_items.extend(created)
        recalculate_quote_from_g8_master(sm, respect_manual=True)
    return created


def get_concrete_swap_target(norm_code: str) -> Tuple[Optional[str], str]:
    """Kiểm tra dòng công tác có hỗ trợ đổi nhanh Thương phẩm <-> Thủ công không."""
    code = str(norm_code or "").strip()
    if code in _CONCRETE_SWAP_TO_MANUAL:
        return _CONCRETE_SWAP_TO_MANUAL[code], "manual"
    if code in _CONCRETE_SWAP_TO_COMMERCIAL:
        return _CONCRETE_SWAP_TO_COMMERCIAL[code], "commercial"
    return None, ""


def toggle_concrete_norm_mode(item: QuoteLineItem, sm: SiteManagementData) -> Tuple[bool, str]:
    """Đổi 1 chạm giữa Bê tông Thương phẩm và Bê tông Trộn thủ công, tự chiết tính lại từ Bảng Giá Gốc G8."""
    target_code, target_mode = get_concrete_swap_target(item.norm_code)
    if not target_code or target_code not in NORM_BY_CODE:
        return False, "Công tác này không thuộc nhóm Bê tông hỗ trợ chuyển đổi nhanh."
    spec = NORM_BY_CODE[target_code]
    item.norm_code = target_code
    item.item_name = str(spec["item_name"])
    item.spec_note = str(spec.get("spec_note", "") or "")
    item.category = str(spec.get("category", item.category) or item.category)
    item.norm_summary = str(spec.get("norm_summary", "") or "")
    item.price_mode = "auto_g8"
    item.material_unit_price_vnd = float(spec.get("material_unit_price_vnd", 0.0) or 0.0)
    item.labor_unit_price_vnd = float(spec.get("labor_unit_price_vnd", 0.0) or 0.0)
    item.machine_unit_price_vnd = float(spec.get("machine_unit_price_vnd", 0.0) or 0.0)
    item.sync_unit_price_from_components(force=True)
    recalculate_quote_from_g8_master(sm, respect_manual=True)
    mode_lbl = "Bê tông Trộn thủ công" if target_mode == "manual" else "Bê tông Thương phẩm"
    return True, f"Đã chuyển sang {mode_lbl} ({target_code})."


def compute_norm_preview_unit_price(norm_code: str, sm: SiteManagementData) -> Tuple[float, float, float, float]:
    """Tính nhanh đơn giá sống (VL, NC, Máy, Tổng) của 1 mã định mức theo Bảng Giá Gốc G8 hiện hành."""
    spec = NORM_BY_CODE.get(norm_code)
    if not spec:
        return 0.0, 0.0, 0.0, 0.0
    from core.quote_g8_engine import get_effective_norm_resources

    base_prices = get_effective_g8_base_prices(sm)
    res_rows = get_effective_norm_resources(norm_code, sm)
    mat = lab = mac = 0.0
    for r in res_rows:
        rc = str(r.get("res_code", ""))
        qty = float(r.get("qty", 0.0) or 0.0)
        up = float(base_prices.get(rc, r.get("default_price_vnd", 0.0)) or 0.0)
        rt = str(r.get("res_type", "Vật tư"))
        if rt == "Nhân công":
            lab += qty * up
        elif rt == "Máy thi công":
            mac += qty * up
        else:
            mat += qty * up
    mat, lab, mac = round(mat, 0), round(lab, 0), round(mac, 0)
    return mat, lab, mac, round(mat + lab + mac, 0)
