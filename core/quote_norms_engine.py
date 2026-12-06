"""Động cơ Báo giá Thi công Chuẩn Nhà thầu (Xây mới & Sửa chữa Cải tạo): Tách Vật tư/Nhân công/Máy, Định mức TT 12/2021 & Báo giá theo m²."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from models.project_model import ProjectInfo
from models.site_management_model import QuoteAreaItem, QuoteLineItem, SiteManagementData

QUOTE_PROJECT_TYPES: List[str] = [
    "Xây mới nhà phố",
    "Sửa chữa – Cải tạo",
]

QUOTE_PRICING_METHODS: List[str] = [
    "Chi tiết hạng mục (BOQ & Định mức)",
    "Trọn gói theo m² xây dựng",
]

ROUGH_PHASES: Tuple[str, ...] = (
    "Phần Thô",
    "Phá dỡ & Chuẩn bị",
    "Gia cố & Cải tạo",
)

QUOTE_PACKAGE_PRESETS: Dict[str, Dict[str, Any]] = {
    "Nhân công (không vật tư)": {
        "unit_price_vnd": 1_650_000.0,
        "scope_note": "Toàn bộ nhân công phần thô, xây tô, ốp lát, sơn nước, lắp đặt M&E hoàn thiện; Chủ đầu tư cung cấp toàn bộ vật tư.",
        "specs": "Đội thợ chính/phụ có giám sát kỹ thuật tại công trường; máy trộn, đầm dùi, giàn giáo cơ bản theo thỏa thuận.",
    },
    "Phần thô & Nhân công hoàn thiện": {
        "unit_price_vnd": 3_850_000.0,
        "scope_note": "Cung cấp toàn bộ vật tư phần thô (BT, thép, gạch, cát, đá, xi măng, dây điện/ống nước âm) + toàn bộ nhân công thô & hoàn thiện.",
        "specs": "Thép Việt Nhật/Hòa Phát CB400-V; BT thương phẩm B25; Xi măng Insee/Hà Tiên; Gạch Tuynel Bình Dương; Dây Cadivi; Ống Bình Minh.",
    },
    "Trọn gói — Phổ thông": {
        "unit_price_vnd": 5_600_000.0,
        "scope_note": "Chìa khóa trao tay đầy đủ phần thô + hoàn thiện tiêu chuẩn phổ thông, dọn vào ở ngay.",
        "specs": "Gạch lát 60×60 (~220k/m²); Sơn Maxilite/Nippon; Cửa nhôm hệ 700/Xingfa nội địa; TBVS Inax cơ bản; Đèn LED Duhal/Rạng Đông.",
    },
    "Trọn gói — Mức Khá": {
        "unit_price_vnd": 6_500_000.0,
        "scope_note": "Chìa khóa trao tay phân khúc nhà phố phổ biến nhất: vật tư hoàn thiện bền đẹp, thương hiệu uy tín.",
        "specs": "Gạch Porcelain 80×80 (~350k/m²); Sơn Dulux/Jotun; Cửa nhôm Xingfa nhập khẩu tem đỏ; Đá Granite tự nhiên; TBVS Toto/Inax; Điện Panasonic.",
    },
    "Trọn gói — Cao cấp": {
        "unit_price_vnd": 7_800_000.0,
        "scope_note": "Chìa khóa trao tay cao cấp: tối ưu thẩm mỹ, cách âm – chống nóng, thiết bị thương hiệu cao cấp.",
        "specs": "Gạch khổ lớn/Sàn gỗ cao cấp (~550k/m²); Sơn Dulux 5in1/Jotun Majestic; Nhôm kính hộp cách âm; Đá Vicostone/Marble; TBVS Toto/Kohler; Điện Schneider.",
    },
}

SITE_CONDITION_PRESETS: Dict[str, float] = {
    "Mặt tiền đường lớn (> 5m), thi công bình thường": 1.00,
    "Hẻm xe ba gác (2.5–4m), trung chuyển vật tư": 1.06,
    "Hẻm nhỏ (< 2.5m) / khu dân cư đông đúc": 1.12,
    "Cải tạo cuốn chiếu / nhà đang ở / thi công ngoài giờ": 1.18,
}

# ==============================================================================
# THƯ VIỆN 36 ĐỊNH MỨC THI CÔNG CHUẨN NHÀ PHỐ & SỬA CHỮA CẢI TẠO (TT 12/2021 + THỰC TẾ)
# resource tuple: (tên_tài_nguyên, đvt, hao_phí_trên_1_đvt_công_tác, loại: "Vật tư"|"Nhân công"|"Máy thi công")
# ==============================================================================
CONSTRUCTION_NORM_CATALOG: List[Dict[str, Any]] = [
    # --- I. MÓNG & PHẦN NGẦM ---
    {
        "norm_code": "AC.25112",
        "work_type": "new",
        "phase": "Phần Thô",
        "category": "Móng & Phần ngầm",
        "item_name": "Cung cấp & ép cọc BTCT đúc sẵn 250×250",
        "spec_note": "Cọc BTCT 250×250 (4Ø16), ép tải / ép neo đúng tải trọng thiết kế",
        "unit": "md",
        "boq_link_key": "pile",
        "material_unit_price_vnd": 215_000.0,
        "labor_unit_price_vnd": 45_000.0,
        "machine_unit_price_vnd": 65_000.0,
        "norm_summary": "1.02 md cọc BTCT + 0.08 công + 0.05 ca máy ép/md",
        "resources": [
            ("Cọc BTCT đúc sẵn 250×250", "md", 1.02, "Vật tư"),
            ("Nhân công ép cọc & hàn nối bản mã", "công", 0.08, "Nhân công"),
            ("Máy ép cọc thủy lực + cẩu phục vụ", "ca", 0.05, "Máy thi công"),
        ],
    },
    {
        "norm_code": "AB.11411",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Móng & Phần ngầm",
        "item_name": "Đào đất hố móng, đà kiềng, bể ngầm & vận chuyển đất thừa",
        "spec_note": "Đào máy kết hợp sửa thủ công đúng cao độ đáy móng + xúc đổ bãi",
        "unit": "m³",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 0.0,
        "labor_unit_price_vnd": 75_000.0,
        "machine_unit_price_vnd": 125_000.0,
        "norm_summary": "0.18 công sửa thủ công + 0.04 ca máy đào & xe ben/m³",
        "resources": [
            ("Nhân công sửa hố móng thủ công", "công", 0.18, "Nhân công"),
            ("Máy đào 0.3–0.5m³ & xe ben vận chuyển đất", "ca", 0.04, "Máy thi công"),
        ],
    },
    {
        "norm_code": "AF.11111",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Móng & Phần ngầm",
        "item_name": "Bê tông lót móng, đà kiềng đá 4×6 mác B7.5–B10 dày 100mm",
        "spec_note": "Trộn máy / thương phẩm mác 100#, đầm phẳng đáy móng",
        "unit": "m³",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 890_000.0,
        "labor_unit_price_vnd": 210_000.0,
        "machine_unit_price_vnd": 60_000.0,
        "norm_summary": "205 kg XM + 0.50 m³ cát + 0.90 m³ đá 4×6 + 0.45 công/m³",
        "resources": [
            ("Xi măng PCB40", "kg", 205.0, "Vật tư"),
            ("Cát vàng đổ bê tông", "m³", 0.50, "Vật tư"),
            ("Đá dăm 4×6", "m³", 0.90, "Vật tư"),
            ("Nhân công đổ & đầm bê tông lót", "công", 0.45, "Nhân công"),
        ],
    },
    # --- II. KẾT CẤU BTCT ---
    {
        "norm_code": "AF.11213",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Kết cấu BTCT",
        "item_name": "Bê tông kết cấu toàn khối (Móng, Cổ cột, Đà kiềng, Cột, Dầm, Sàn, Thang)",
        "spec_note": "Bê tông thương phẩm đúng mác thiết kế, bơm cần/bơm tĩnh + đầm dùi & bảo dưỡng 7 ngày",
        "unit": "m³",
        "boq_link_key": "concrete",
        "material_unit_price_vnd": 1_360_000.0,
        "labor_unit_price_vnd": 240_000.0,
        "machine_unit_price_vnd": 130_000.0,
        "norm_summary": "1.025 m³ BT thương phẩm + 0.48 công đầm hoàn thiện + bơm BT/m³",
        "resources": [
            ("Bê tông thương phẩm kết cấu", "m³", 1.025, "Vật tư"),
            ("Nhân công đổ, đầm & bảo dưỡng bê tông", "công", 0.48, "Nhân công"),
            ("Xe bơm bê tông & đầm dùi", "ca", 0.03, "Máy thi công"),
        ],
    },
    {
        "norm_code": "AF.61111",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Kết cấu BTCT",
        "item_name": "Cốt thép kết cấu các loại (Cung cấp, gia công uốn cắt & lắp dựng)",
        "spec_note": "Thép Việt Nhật / Hòa Phát đúng đường kính BBS + dây kẽm buộc + con kê BT",
        "unit": "kg",
        "boq_link_key": "rebar",
        "material_unit_price_vnd": 17_200.0,
        "labor_unit_price_vnd": 5_800.0,
        "machine_unit_price_vnd": 600.0,
        "norm_summary": "1.02 kg thép + 0.015 kg dây kẽm + 0.011 công sắt/kg",
        "resources": [
            ("Cốt thép xây dựng (theo BBS)", "kg", 1.02, "Vật tư"),
            ("Dây kẽm buộc 1mm & con kê BT", "kg", 0.015, "Vật tư"),
            ("Nhân công tổ cốt thép", "công", 0.011, "Nhân công"),
        ],
    },
    {
        "norm_code": "AF.81122",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Kết cấu BTCT",
        "item_name": "Ván khuôn phủ phim & hệ cây chống giàn giáo toàn công trình",
        "spec_note": "Ván phủ phim 18mm, xà gồ thép hộp, cây chống tăng, giàn giáo kiểm định",
        "unit": "m²",
        "boq_link_key": "formwork",
        "material_unit_price_vnd": 95_000.0,
        "labor_unit_price_vnd": 105_000.0,
        "machine_unit_price_vnd": 25_000.0,
        "norm_summary": "Luân chuyển ván phủ phim + cây chống + 0.20 công cốp pha/m²",
        "resources": [
            ("Ván khuôn phủ phim (khấu hao luân chuyển)", "m²", 0.25, "Vật tư"),
            ("Đinh, ty ren, dầu bôi trơn ván khuôn", "kg", 0.12, "Vật tư"),
            ("Nhân công tổ cốp pha & tháo dỡ", "công", 0.20, "Nhân công"),
        ],
    },
    # --- III. XÂY TÔ & CÁN NỀN ---
    {
        "norm_code": "AE.22213",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Xây tô & Cán nền",
        "item_name": "Xây tường bao gạch ống Tuynel dày 200mm (vữa XM M75)",
        "spec_note": "Gạch Tuynel 4 lỗ 8×8×18 loại 1, tưới ẩm, giằng tường & râu thép cột đầy đủ",
        "unit": "m²",
        "boq_link_key": "brick",
        "material_unit_price_vnd": 255_000.0,
        "labor_unit_price_vnd": 145_000.0,
        "machine_unit_price_vnd": 15_000.0,
        "norm_summary": "130 viên gạch + 24 kg XM + 0.052 m³ cát + 0.28 công/m²",
        "resources": [
            ("Gạch ống Tuynel 4 lỗ (8×8×18)", "viên", 130.0, "Vật tư"),
            ("Xi măng PCB40", "kg", 24.0, "Vật tư"),
            ("Cát xây tô hạt mịn", "m³", 0.052, "Vật tư"),
            ("Nhân công tổ thợ xây", "công", 0.28, "Nhân công"),
        ],
    },
    {
        "norm_code": "AE.22223",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Xây tô & Cán nền",
        "item_name": "Xây tường ngăn gạch ống Tuynel dày 100mm (vữa XM M75)",
        "spec_note": "Gạch Tuynel 4 lỗ loại 1, khoan cấy râu thép Ø6@500 liên kết cột",
        "unit": "m²",
        "boq_link_key": "brick",
        "material_unit_price_vnd": 135_000.0,
        "labor_unit_price_vnd": 95_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "65 viên gạch + 11.5 kg XM + 0.025 m³ cát + 0.18 công/m²",
        "resources": [
            ("Gạch ống Tuynel 4 lỗ (8×8×18)", "viên", 65.0, "Vật tư"),
            ("Xi măng PCB40", "kg", 11.5, "Vật tư"),
            ("Cát xây tô hạt mịn", "m³", 0.025, "Vật tư"),
            ("Nhân công tổ thợ xây", "công", 0.18, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.21223",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Xây tô & Cán nền",
        "item_name": "Tô trát tường trong & ngoài nhà dày 15mm (vữa XM M75)",
        "spec_note": "Đóng lưới mắt cáo chống nứt vị trí tiếp giáp BT–tường & rãnh điện nước",
        "unit": "m²",
        "boq_link_key": "brick",
        "material_unit_price_vnd": 48_000.0,
        "labor_unit_price_vnd": 92_000.0,
        "machine_unit_price_vnd": 8_000.0,
        "norm_summary": "6.5 kg XM + 0.018 m³ cát tô + lưới thép + 0.17 công/m²",
        "resources": [
            ("Xi măng PCB40", "kg", 6.5, "Vật tư"),
            ("Cát xây tô hạt mịn", "m³", 0.018, "Vật tư"),
            ("Nhân công tổ thợ tô trát", "công", 0.17, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.23212",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "Xây tô & Cán nền",
        "item_name": "Cán nền tạo phẳng & tạo dốc sàn WC/ban công dày 30–40mm",
        "spec_note": "Vữa xi măng M75 cán thước chuẩn laser, đánh dốc về phễu thu sàn",
        "unit": "m²",
        "boq_link_key": "brick",
        "material_unit_price_vnd": 62_000.0,
        "labor_unit_price_vnd": 68_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "11 kg XM + 0.038 m³ cát + 0.13 công/m²",
        "resources": [
            ("Xi măng PCB40", "kg", 11.0, "Vật tư"),
            ("Cát xây tô hạt mịn", "m³", 0.038, "Vật tư"),
            ("Nhân công cán nền", "công", 0.13, "Nhân công"),
        ],
    },
    # --- IV. HỆ THỐNG M&E ÂM THÔ ---
    {
        "norm_code": "BA.11101",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "M&E âm tường / sàn",
        "item_name": "Cung cấp & thi công hệ thống Điện âm tường/sàn (chưa gồm thiết bị)",
        "spec_note": "Dây Cadivi, ống luồn cứng Sino/Nanoco, đế âm, cáp mạng & ống đồng máy lạnh chờ",
        "unit": "m²",
        "boq_link_key": "me",
        "material_unit_price_vnd": 145_000.0,
        "labor_unit_price_vnd": 115_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "Dây điện + ống luồn + đế âm + 0.20 công điện/m² sàn",
        "resources": [
            ("Vật tư điện âm (Dây Cadivi, ống Sino, đế âm)", "m²", 1.0, "Vật tư"),
            ("Nhân công tổ M&E (điện)", "công", 0.20, "Nhân công"),
        ],
    },
    {
        "norm_code": "BB.11101",
        "work_type": "both",
        "phase": "Phần Thô",
        "category": "M&E âm tường / sàn",
        "item_name": "Cung cấp & thi công hệ thống Cấp thoát nước âm (PPR nóng lạnh & PVC)",
        "spec_note": "Ống cấp PPR Tiền Phong/Bình Minh, ống thoát PVC Bình Minh, thử áp lực 24h",
        "unit": "m²",
        "boq_link_key": "me",
        "material_unit_price_vnd": 95_000.0,
        "labor_unit_price_vnd": 85_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "Ống PPR/PVC + phụ kiện co nối + 0.15 công nước/m² sàn",
        "resources": [
            ("Vật tư cấp thoát nước (PPR nóng lạnh, PVC)", "m²", 1.0, "Vật tư"),
            ("Nhân công tổ M&E (nước)", "công", 0.15, "Nhân công"),
        ],
    },
    # --- V. PHẦN HOÀN THIỆN ---
    {
        "norm_code": "AK.91112",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Chống thấm",
        "item_name": "Chống thấm sàn WC, ban công, sân thượng & cổ ống xuyên sàn",
        "spec_note": "SikaTop Seal 107 / Kova CT-11A 2 lớp + lưới gia cố góc chân tường + ngâm thử 24h",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 165_000.0,
        "labor_unit_price_vnd": 95_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "3.5 kg hóa chất chống thấm 2 thành phần + lưới góc + 0.18 công/m²",
        "resources": [
            ("Hóa chất chống thấm 2 thành phần (Sika/Kova)", "kg", 3.5, "Vật tư"),
            ("Nhân công chống thấm", "công", 0.18, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.51222",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Ốp lát gạch",
        "item_name": "Lát gạch nền Porcelain 60×60 / 80×80 (bao gồm keo/vữa + chà ron)",
        "spec_note": "Gạch Porcelain mài cạnh loại 1, keo dán gạch Weber/Sika + ke cân bằng",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 335_000.0,
        "labor_unit_price_vnd": 145_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "1.05 m² gạch + 5 kg keo dán + ron + 0.26 công ốp lát/m²",
        "resources": [
            ("Gạch lát nền Porcelain loại 1", "m²", 1.05, "Vật tư"),
            ("Keo dán gạch & bột chà ron", "kg", 5.5, "Vật tư"),
            ("Nhân công tổ ốp lát", "công", 0.26, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.31222",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Ốp lát gạch",
        "item_name": "Ốp gạch tường WC, bếp (30×60 / 40×80) bằng keo dán gạch",
        "spec_note": "Gạch ceramic/porcelain loại 1, cắt mòi 45° cạnh cột góc đẹp",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 295_000.0,
        "labor_unit_price_vnd": 155_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "1.06 m² gạch ốp + 5 kg keo dán + 0.28 công ốp tường/m²",
        "resources": [
            ("Gạch ốp tường WC/Bếp loại 1", "m²", 1.06, "Vật tư"),
            ("Keo dán gạch & bột chà ron", "kg", 5.5, "Vật tư"),
            ("Nhân công tổ ốp lát", "công", 0.28, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.82112",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Sơn bả hoàn thiện",
        "item_name": "Bả matit 2 lớp & Sơn nước nội thất (1 lót kháng kiềm + 2 phủ)",
        "spec_note": "Bột trét Việt Mỹ/Dulux + Sơn Dulux/Jotun lau chùi hiệu quả, xả nhám phẳng đèn rọi",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 62_000.0,
        "labor_unit_price_vnd": 58_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "1.1 kg bột bả + 0.12L sơn lót + 0.22L sơn phủ + 0.11 công/m²",
        "resources": [
            ("Bột trét tường nội thất", "kg", 1.1, "Vật tư"),
            ("Sơn lót & Sơn phủ nội thất", "lít", 0.34, "Vật tư"),
            ("Nhân công tổ sơn nước", "công", 0.11, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.82212",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Sơn bả hoàn thiện",
        "item_name": "Bả matit & Sơn nước ngoại thất chống thấm (1 lót + 2 phủ)",
        "spec_note": "Bột trét ngoại thất + Sơn Dulux Weathershield / Jotun Jotashield + giàn giáo ngoài",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 88_000.0,
        "labor_unit_price_vnd": 72_000.0,
        "machine_unit_price_vnd": 15_000.0,
        "norm_summary": "1.2 kg bột ngoại thất + 0.36L sơn ngoại thất + 0.14 công + giáo/m²",
        "resources": [
            ("Bột trét tường ngoại thất", "kg", 1.2, "Vật tư"),
            ("Sơn lót & Sơn phủ ngoại thất", "lít", 0.36, "Vật tư"),
            ("Nhân công tổ sơn nước", "công", 0.14, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.71112",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Trần thạch cao",
        "item_name": "Trần thạch cao khung xương chìm chống ẩm (Vĩnh Tường + tấm Gyproc)",
        "spec_note": "Khung Vĩnh Tường BASI/Tika, tấm tiêu chuẩn/chống ẩm WC 9mm, xử lý mối nối",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 125_000.0,
        "labor_unit_price_vnd": 75_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "1.05 m² tấm + khung xương chìm + ty treo + 0.14 công/m²",
        "resources": [
            ("Tấm thạch cao & khung xương Vĩnh Tường", "m²", 1.05, "Vật tư"),
            ("Nhân công đóng trần thạch cao", "công", 0.14, "Nhân công"),
        ],
    },
    {
        "norm_code": "AK.54111",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Đá ốp lát",
        "item_name": "Ốp đá Granite cầu thang, tam cấp & mặt bếp (mài bóng bo cạnh)",
        "spec_note": "Đá Granite Kim Sa / Trắng Suối Lau dày 18–20mm, cổ bậc trắng, chỉ chống trượt",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 980_000.0,
        "labor_unit_price_vnd": 380_000.0,
        "machine_unit_price_vnd": 40_000.0,
        "norm_summary": "1.08 m² đá Granite + keo AB + 0.65 công thợ đá/m²",
        "resources": [
            ("Đá Granite tự nhiên dày 18–20mm", "m²", 1.08, "Vật tư"),
            ("Nhân công gia công & ốp đá", "công", 0.65, "Nhân công"),
        ],
    },
    {
        "norm_code": "AI.61112",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Cửa & Lan can",
        "item_name": "Cửa đi, cửa sổ nhôm Xingfa nhập khẩu hệ 55/93 + kính cường lực 8mm",
        "spec_note": "Nhôm Xingfa tem đỏ dày 1.4–2.0mm, phụ kiện Kinlong/Draho đồng bộ, keo silicone",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 1_850_000.0,
        "labor_unit_price_vnd": 350_000.0,
        "machine_unit_price_vnd": 50_000.0,
        "norm_summary": "Khung nhôm Xingfa + kính 8mm + phụ kiện + 0.55 công lắp/m²",
        "resources": [
            ("Hệ cửa nhôm Xingfa & kính cường lực", "m²", 1.0, "Vật tư"),
            ("Nhân công lắp dựng cửa nhôm kính", "công", 0.55, "Nhân công"),
        ],
    },
    {
        "norm_code": "AI.63112",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Cửa & Lan can",
        "item_name": "Lan can cầu thang & ban công (kính cường lực 10mm / sắt mỹ thuật + tay vịn)",
        "spec_note": "Kính cường lực 10mm trụ inox 304 / tay vịn gỗ căm xe hoặc sắt sơn tĩnh điện",
        "unit": "md",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 1_050_000.0,
        "labor_unit_price_vnd": 300_000.0,
        "machine_unit_price_vnd": 30_000.0,
        "norm_summary": "Kính 10mm + tay vịn + trụ inox 304 + 0.50 công/md",
        "resources": [
            ("Lan can kính 10mm & tay vịn", "md", 1.0, "Vật tư"),
            ("Nhân công lắp lan can", "công", 0.50, "Nhân công"),
        ],
    },
    {
        "norm_code": "BA.21102",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Thiết bị Điện & Vệ sinh",
        "item_name": "Cung cấp & lắp đặt thiết bị điện chiếu sáng, công tắc, ổ cắm, CB tủ điện",
        "spec_note": "Công tắc/ổ cắm Panasonic, đèn LED âm trần Rạng Đông/Panasonic, RCBO chống giật",
        "unit": "tầng",
        "boq_link_key": "me",
        "material_unit_price_vnd": 11_500_000.0,
        "labor_unit_price_vnd": 2_800_000.0,
        "machine_unit_price_vnd": 200_000.0,
        "norm_summary": "Trọn bộ công tắc, ổ cắm, đèn LED, CB + 4.5 công điện/tầng",
        "resources": [
            ("Bộ thiết bị điện chiếu sáng & tủ CB", "tầng", 1.0, "Vật tư"),
            ("Nhân công tổ M&E (điện)", "công", 4.5, "Nhân công"),
        ],
    },
    {
        "norm_code": "BB.21102",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Thiết bị Điện & Vệ sinh",
        "item_name": "Cung cấp & lắp đặt thiết bị vệ sinh trọn bộ (bồn cầu, lavabo, sen cây, gương)",
        "spec_note": "Toto / Inax chính hãng, phụ kiện inox 304, thử xả & kiểm tra rò rỉ",
        "unit": "phòng",
        "boq_link_key": "me",
        "material_unit_price_vnd": 12_800_000.0,
        "labor_unit_price_vnd": 2_200_000.0,
        "machine_unit_price_vnd": 200_000.0,
        "norm_summary": "1 bộ TBVS hoàn chỉnh + 3.5 công lắp đặt/phòng WC",
        "resources": [
            ("Bộ thiết bị vệ sinh (Toto/Inax)", "bộ", 1.0, "Vật tư"),
            ("Nhân công tổ M&E (nước)", "công", 3.5, "Nhân công"),
        ],
    },
    {
        "norm_code": "HT.99001",
        "work_type": "both",
        "phase": "Phần Hoàn Thiện",
        "category": "Vệ sinh & Bàn giao",
        "item_name": "Vệ sinh công nghiệp tổng thể, kiểm tra nghiệm thu & bàn giao nhà",
        "spec_note": "Tẩy sơn/xi măng, lau kính, hút bụi công nghiệp, chạy thử toàn bộ điện nước",
        "unit": "m²",
        "boq_link_key": "other",
        "material_unit_price_vnd": 6_000.0,
        "labor_unit_price_vnd": 24_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "Hóa chất tẩy rửa + máy hút công nghiệp + 0.05 công/m²",
        "resources": [
            ("Nhân công vệ sinh công nghiệp", "công", 0.05, "Nhân công"),
        ],
    },
    # --- VI. CHUYÊN BIỆT SỬA CHỮA – CẢI TẠO (SC.01 .. SC.12) ---
    {
        "norm_code": "SC.01",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Che chắn & Bảo vệ hiện trạng",
        "item_name": "Che chắn bụi, bọc bảo vệ nội thất/cầu thang/nền giữ lại & điện nước tạm",
        "spec_note": "Bạt sọc xanh cam, nilon, ván mỏng lót sàn, bao che mặt tiền chống rơi vãi",
        "unit": "m²",
        "boq_link_key": "other",
        "material_unit_price_vnd": 22_000.0,
        "labor_unit_price_vnd": 28_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "Bạt, nilon, băng keo, ván lót + 0.06 công/m²",
        "resources": [
            ("Vật tư che chắn bảo vệ hiện trạng", "m²", 1.0, "Vật tư"),
            ("Nhân công chuẩn bị & che chắn", "công", 0.06, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.02",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Phá dỡ cải tạo",
        "item_name": "Đục gạch nền & gạch ốp tường cũ (bao gồm dọn gom về vị trí tập kết)",
        "spec_note": "Đục máy kết hợp thủ công, tránh làm nứt tường/sàn kết cấu giữ lại",
        "unit": "m²",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 5_000.0,
        "labor_unit_price_vnd": 75_000.0,
        "machine_unit_price_vnd": 20_000.0,
        "norm_summary": "Bao tải + mũi đục + 0.16 công + máy đục điện/m²",
        "resources": [
            ("Nhân công đục phá & gom xà bần", "công", 0.16, "Nhân công"),
            ("Máy đục bê tông cầm tay", "ca", 0.04, "Máy thi công"),
        ],
    },
    {
        "norm_code": "SC.03",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Phá dỡ cải tạo",
        "item_name": "Đập phá tường gạch cũ 100–200mm (đã cắt rãnh chống rung tường kế cận)",
        "spec_note": "Cắt máy đường ranh trước khi đập, chống đỡ tạm vị trí lanh tô nếu cần",
        "unit": "m²",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 8_000.0,
        "labor_unit_price_vnd": 105_000.0,
        "machine_unit_price_vnd": 27_000.0,
        "norm_summary": "Lưỡi cắt + bao tải + 0.22 công + máy đục/m²",
        "resources": [
            ("Nhân công đục phá & gom xà bần", "công", 0.22, "Nhân công"),
            ("Máy cắt & máy đục cầm tay", "ca", 0.05, "Máy thi công"),
        ],
    },
    {
        "norm_code": "SC.04",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Phá dỡ cải tạo",
        "item_name": "Cắt đục sàn BTCT / ô cầu thang / đục lớp vữa tô cũ bị bong rộp",
        "spec_note": "Chống đỡ hệ cây chống tăng trước khi cắt bê tông, cắt sắt gọn đầu chờ",
        "unit": "m²",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 25_000.0,
        "labor_unit_price_vnd": 240_000.0,
        "machine_unit_price_vnd": 95_000.0,
        "norm_summary": "Lưỡi cắt bê tông + 0.45 công + máy cắt/đục lớn/m²",
        "resources": [
            ("Nhân công đục phá BTCT", "công", 0.45, "Nhân công"),
            ("Máy cắt bê tông & búa đục", "ca", 0.12, "Máy thi công"),
        ],
    },
    {
        "norm_code": "SC.05",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Phá dỡ cải tạo",
        "item_name": "Tháo dỡ trần thạch cao cũ, mái tôn cũ, cửa & thiết bị vệ sinh cũ",
        "spec_note": "Tháo dỡ cẩn thận phân loại vật tư giữ lại / phế liệu thanh lý",
        "unit": "m²",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 0.0,
        "labor_unit_price_vnd": 45_000.0,
        "machine_unit_price_vnd": 10_000.0,
        "norm_summary": "0.10 công tháo dỡ & phân loại/m²",
        "resources": [
            ("Nhân công tháo dỡ cải tạo", "công", 0.10, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.06",
        "work_type": "renovation",
        "phase": "Phá dỡ & Chuẩn bị",
        "category": "Vận chuyển xà bần",
        "item_name": "Đóng bao, bốc vác từ các tầng & vận chuyển đổ bỏ xà bần đúng nơi quy định",
        "spec_note": "Bao gồm bao tải, chuyển từ tầng cao xuống hẻm & xe tải/ba gác chở đổ bãi",
        "unit": "m³",
        "boq_link_key": "earthwork",
        "material_unit_price_vnd": 35_000.0,
        "labor_unit_price_vnd": 185_000.0,
        "machine_unit_price_vnd": 230_000.0,
        "norm_summary": "25 bao tải + 0.40 công bốc vác + cước xe đổ xà bần/m³",
        "resources": [
            ("Bao tải đóng xà bần", "cái", 25.0, "Vật tư"),
            ("Nhân công đóng bao & vận chuyển xà bần", "công", 0.40, "Nhân công"),
            ("Xe tải / ba gác chở đổ xà bần", "chuyến", 0.35, "Máy thi công"),
        ],
    },
    {
        "norm_code": "SC.07",
        "work_type": "renovation",
        "phase": "Gia cố & Cải tạo",
        "category": "Gia cố kết cấu",
        "item_name": "Khoan cấy thép chờ hóa chất Ramset G5 / Hilti RE-500 (Ø12–Ø18)",
        "spec_note": "Khoan sâu 10d–15d, thổi sạch bụi 3 lần, bơm keo cấy thép chuẩn hãng",
        "unit": "lỗ",
        "boq_link_key": "rebar",
        "material_unit_price_vnd": 65_000.0,
        "labor_unit_price_vnd": 45_000.0,
        "machine_unit_price_vnd": 15_000.0,
        "norm_summary": "Keo cấy thép + thép chờ + 0.08 công khoan cấy/lỗ",
        "resources": [
            ("Keo cấy thép Ramset/Hilti (quy đổi lỗ)", "lỗ", 1.0, "Vật tư"),
            ("Nhân công khoan cấy thép", "công", 0.08, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.08",
        "work_type": "renovation",
        "phase": "Gia cố & Cải tạo",
        "category": "Gia cố kết cấu",
        "item_name": "Cấy sàn giả / sàn Deck khung thép I150–I200 + tấm Cemboard 18mm (hoặc BT nhẹ)",
        "spec_note": "Hệ dầm chính thép I + xà gồ hộp 50×100 sơn chống rỉ 2 lớp + tấm Cemboard/BT dày 60mm",
        "unit": "m²",
        "boq_link_key": "concrete",
        "material_unit_price_vnd": 1_150_000.0,
        "labor_unit_price_vnd": 420_000.0,
        "machine_unit_price_vnd": 80_000.0,
        "norm_summary": "32 kg thép hình + 1.05 m² tấm sàn + 0.72 công cơ khí/m²",
        "resources": [
            ("Thép hình I & xà gồ hộp mạ kẽm", "kg", 32.0, "Vật tư"),
            ("Tấm Cemboard 18mm / tôn sàn deck", "m²", 1.05, "Vật tư"),
            ("Nhân công cơ khí lắp dựng sàn cải tạo", "công", 0.72, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.09",
        "work_type": "renovation",
        "phase": "Gia cố & Cải tạo",
        "category": "Chống thấm & Xử lý nứt",
        "item_name": "Xử lý nứt tường/sàn, đục rãnh bơm Epoxy/Sika & chống thấm ngược WC/sân thượng",
        "spec_note": "Mở rãnh chữ V, quét hồ dầu kết nối Latex, chống thấm tinh thể thẩm thấu 2–3 lớp",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 225_000.0,
        "labor_unit_price_vnd": 135_000.0,
        "machine_unit_price_vnd": 20_000.0,
        "norm_summary": "4.2 kg hóa chất chống thấm chuyên dụng + Latex + 0.25 công/m²",
        "resources": [
            ("Hóa chất chống thấm & phụ gia kết nối Latex", "kg", 4.2, "Vật tư"),
            ("Nhân công xử lý nứt & chống thấm", "công", 0.25, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.10",
        "work_type": "renovation",
        "phase": "Gia cố & Cải tạo",
        "category": "Xây tô cải tạo",
        "item_name": "Đục rãnh cải tạo & đi mới đường điện/nước âm tường (gồm trám vữa lưới chống nứt)",
        "spec_note": "Cắt máy rãnh gọn, thay mới dây Cadivi/ống PPR, đóng lưới thép trám phẳng",
        "unit": "md",
        "boq_link_key": "me",
        "material_unit_price_vnd": 75_000.0,
        "labor_unit_price_vnd": 85_000.0,
        "machine_unit_price_vnd": 15_000.0,
        "norm_summary": "Ống luồn/ống nước + dây + lưới chống nứt + 0.16 công/md",
        "resources": [
            ("Vật tư ống/dây M&E cải tạo", "md", 1.0, "Vật tư"),
            ("Nhân công tổ M&E (điện)", "công", 0.16, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.11",
        "work_type": "renovation",
        "phase": "Phần Hoàn Thiện",
        "category": "Sơn sửa cải tạo",
        "item_name": "Cạo sủi lớp sơn bong tróc, xử lý nấm mốc, dặm vá bột & sơn lại (1 lót + 2 phủ)",
        "spec_note": "Vệ sinh rong rêu, lăn lót kháng kiềm chống ố + 2 lớp phủ Dulux/Jotun",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 58_000.0,
        "labor_unit_price_vnd": 62_000.0,
        "machine_unit_price_vnd": 5_000.0,
        "norm_summary": "0.6 kg bột dặm vá + 0.34L sơn lót & phủ + 0.12 công/m²",
        "resources": [
            ("Bột trét dặm vá tường cũ", "kg", 0.6, "Vật tư"),
            ("Sơn lót & Sơn phủ nội thất", "lít", 0.34, "Vật tư"),
            ("Nhân công tổ sơn nước", "công", 0.12, "Nhân công"),
        ],
    },
    {
        "norm_code": "SC.12",
        "work_type": "renovation",
        "phase": "Gia cố & Cải tạo",
        "category": "Mái & Chống nóng",
        "item_name": "Lợp mới / thay mái tôn PU cách nhiệt khung xà gồ thép hộp mạ kẽm",
        "spec_note": "Tôn Hoa Sen/Đông Á dày 0.45mm chống nóng PU, xà gồ hộp 40×80 dày 1.4mm, bắn keo chống dột",
        "unit": "m²",
        "boq_link_key": "finish",
        "material_unit_price_vnd": 390_000.0,
        "labor_unit_price_vnd": 145_000.0,
        "machine_unit_price_vnd": 25_000.0,
        "norm_summary": "1.08 m² tôn PU + 8 kg xà gồ hộp + vít keo + 0.25 công/m²",
        "resources": [
            ("Tôn lạnh PU cách nhiệt 0.45mm", "m²", 1.08, "Vật tư"),
            ("Thép hộp mạ kẽm xà gồ mái", "kg", 8.0, "Vật tư"),
            ("Nhân công cơ khí lợp mái", "công", 0.25, "Nhân công"),
        ],
    },
]

NORM_BY_CODE: Dict[str, Dict[str, Any]] = {item["norm_code"]: item for item in CONSTRUCTION_NORM_CATALOG}


def build_quote_item_from_norm(
    norm_code: str,
    base_qty: float,
    multiplier: float = 1.0,
    line_id: str = "BG-01",
    source: str = "Định mức chuẩn",
    item_name_override: str = "",
    spec_note_override: str = "",
    phase_override: str = "",
) -> QuoteLineItem:
    """Tạo 1 dòng QuoteLineItem chuẩn tách sẵn Vật tư/Nhân công/Máy từ mã định mức."""
    spec = NORM_BY_CODE.get(norm_code)
    if spec is None:
        return QuoteLineItem(line_id=line_id, item_name=item_name_override or norm_code, base_qty=base_qty, multiplier=multiplier, source=source)
    return QuoteLineItem(
        line_id=line_id,
        phase=phase_override or str(spec["phase"]),
        category=str(spec["category"]),
        item_name=item_name_override or str(spec["item_name"]),
        spec_note=spec_note_override or str(spec["spec_note"]),
        unit=str(spec["unit"]),
        base_qty=round(max(0.0, float(base_qty or 0.0)), 2),
        multiplier=max(0.0, float(multiplier if multiplier is not None else 1.0)),
        material_unit_price_vnd=float(spec["material_unit_price_vnd"]),
        labor_unit_price_vnd=float(spec["labor_unit_price_vnd"]),
        machine_unit_price_vnd=float(spec["machine_unit_price_vnd"]),
        norm_code=str(spec["norm_code"]),
        norm_summary=str(spec["norm_summary"]),
        source=source,
        boq_link_key=str(spec["boq_link_key"]),
    )


def generate_detailed_new_build_rough_items(
    info: ProjectInfo,
    boq_report: Any,
    profile: Dict[str, Any],
    default_multiplier: float = 1.0,
) -> List[QuoteLineItem]:
    """Sinh trọn bộ 11–12 hạng mục Phần Thô chuẩn nhà thầu (tách Vật tư/Nhân công/Máy + Định mức)."""
    mult = max(0.0, float(default_multiplier if default_multiplier is not None else 1.0))
    area = max(10.0, float(profile.get("total_floor_area_m2", 250.0) or 250.0))
    n_st = max(1, int(profile.get("num_stories", 4) or 4))
    c_gr = str(profile.get("concrete_grade", "B25") or "B25")
    r_gr = str(profile.get("rebar_grade", "CB400-V") or "CB400-V")
    linked_boq = profile.get("mode") == "linked" and boq_report is not None

    if linked_boq:
        kpi = getattr(boq_report, "kpi", {}) or {}
        pile_md = round(float(profile.get("boq_pile_md", 0.0) or 0.0), 1)
        exc_m3 = round(float(kpi.get("total_excavation_m3", 0.0) or 0.0), 2)
        lean_m3 = round(float(kpi.get("total_lean_concrete_m3", 0.0) or 0.0), 2)
        conc_m3 = round(float(kpi.get("total_concrete_gross_m3", 0.0) or 0.0), 2)
        reb_kg = round(float(kpi.get("total_rebar_gross_kg", 0.0) or 0.0), 1)
        fw_m2 = round(float(kpi.get("total_formwork_gross_m2", 0.0) or 0.0), 2)
        src_boq = "BOQ Bước 5"
        src_est = "Ước tính diện tích"
    else:
        footprint = round(area / n_st, 1)
        pile_md = round(footprint * 2.2, 1) if "cọc" in str(profile.get("foundation_type", "")).lower() else 0.0
        exc_m3 = round(footprint * 1.15, 1)
        lean_m3 = round(footprint * 0.12, 2)
        conc_m3 = round(float(profile.get("boq_concrete_m3", 0.0) or 0.0) or (area * 0.28), 2)
        reb_kg = round(float(profile.get("boq_rebar_kg", 0.0) or 0.0) or (area * 36.0), 1)
        fw_m2 = round(area * 2.35, 1)
        src_boq = "Tự nhập"
        src_est = "Tự nhập"

    items: List[QuoteLineItem] = []
    seq = 1

    def _push(code: str, qty: float, src: str, name_ov: str = "", spec_ov: str = "") -> None:
        nonlocal seq
        items.append(
            build_quote_item_from_norm(
                code,
                base_qty=qty,
                multiplier=mult,
                line_id=f"THO-{seq:02d}",
                source=src,
                item_name_override=name_ov,
                spec_note_override=spec_ov,
                phase_override="Phần Thô",
            )
        )
        seq += 1

    if pile_md > 0.0:
        _push("AC.25112", pile_md, src_boq, spec_ov=f"{profile.get('foundation_type', 'Móng cọc ép')} — cọc 250×250")
    _push("AB.11411", exc_m3, src_boq)
    _push("AF.11111", lean_m3, src_boq)
    _push("AF.11213", conc_m3, src_boq, name_ov=f"Bê tông kết cấu toàn khối ({c_gr}) — Móng, Cột, Dầm, Sàn, Thang", spec_ov=f"Bê tông thương phẩm {c_gr}, bơm & đầm dùi đúng TCVN")
    _push("AF.61111", reb_kg, src_boq, name_ov=f"Cốt thép kết cấu ({r_gr}) — Cung cấp, gia công & lắp dựng", spec_ov=f"Thép Việt Nhật/Hòa Phát {r_gr} theo BBS Bước 5")
    _push("AF.81122", fw_m2, src_boq)
    _push("AE.22213", round(area * 0.85, 1), src_est)
    _push("AE.22223", round(area * 0.95, 1), src_est)
    _push("AK.21223", round(area * 3.10, 1), src_est)
    _push("AK.23212", round(area * 0.95, 1), src_est)
    _push("BA.11101", round(area, 1), src_est)
    _push("BB.11101", round(area, 1), src_est)
    return items


def generate_detailed_new_build_finishing_items(profile: Dict[str, Any]) -> List[QuoteLineItem]:
    """Sinh trọn bộ 12 hạng mục Phần Hoàn Thiện chuẩn nhà phố (tách Vật tư/Nhân công/Máy + Định mức)."""
    area = max(10.0, float(profile.get("total_floor_area_m2", 250.0) or 250.0))
    n_st = max(1, int(profile.get("num_stories", 4) or 4))
    n_wc = max(2, n_st + 1)
    plan = [
        ("AK.91112", round(area * 0.24, 1)),
        ("AK.51222", round(area * 0.92, 1)),
        ("AK.31222", round(n_wc * 22.0, 1)),
        ("AK.82112", round(area * 2.75, 1)),
        ("AK.82212", round(area * 0.45, 1)),
        ("AK.71112", round(area * 0.85, 1)),
        ("AK.54111", round(n_st * 13.5, 1)),
        ("AI.61112", round(area * 0.24, 1)),
        ("AI.63112", round(n_st * 9.5, 1)),
        ("BA.21102", float(n_st)),
        ("BB.21102", float(n_wc)),
        ("HT.99001", round(area, 1)),
    ]
    return [
        build_quote_item_from_norm(
            code,
            base_qty=qty,
            multiplier=1.0,
            line_id=f"HT-{idx:02d}",
            source="Định mức chuẩn",
            phase_override="Phần Hoàn Thiện",
        )
        for idx, (code, qty) in enumerate(plan, start=1)
    ]


def generate_renovation_quote_items(
    profile: Dict[str, Any],
    default_multiplier: float = 1.0,
) -> List[QuoteLineItem]:
    """Sinh bộ 19 hạng mục chuyên biệt cho Báo giá Thi công Sửa chữa – Cải tạo nhà phố."""
    area = max(15.0, float(profile.get("total_floor_area_m2", 180.0) or 180.0))
    n_st = max(1, int(profile.get("num_stories", 3) or 3))
    n_wc = max(1, n_st)
    mult = max(0.0, float(default_multiplier if default_multiplier is not None else 1.0))

    specs = [
        # Phá dỡ & Chuẩn bị
        ("SC.01", "PD-01", round(area, 1), "Phá dỡ & Chuẩn bị"),
        ("SC.02", "PD-02", round(area * 0.65, 1), "Phá dỡ & Chuẩn bị"),
        ("SC.03", "PD-03", round(area * 0.22, 1), "Phá dỡ & Chuẩn bị"),
        ("SC.04", "PD-04", round(max(6.0, area * 0.08), 1), "Phá dỡ & Chuẩn bị"),
        ("SC.05", "PD-05", round(area * 0.55, 1), "Phá dỡ & Chuẩn bị"),
        ("SC.06", "PD-06", round(max(8.0, area * 0.14), 1), "Phá dỡ & Chuẩn bị"),
        # Gia cố & Cải tạo (Phần thô cải tạo)
        ("SC.07", "CT-01", float(max(24, n_st * 16)), "Gia cố & Cải tạo"),
        ("SC.08", "CT-02", round(max(12.0, area * 0.15), 1), "Gia cố & Cải tạo"),
        ("SC.09", "CT-03", round(area * 0.22, 1), "Gia cố & Cải tạo"),
        ("AE.22223", "CT-04", round(area * 0.25, 1), "Gia cố & Cải tạo"),
        ("AK.21223", "CT-05", round(area * 0.75, 1), "Gia cố & Cải tạo"),
        ("AK.23212", "CT-06", round(area * 0.55, 1), "Gia cố & Cải tạo"),
        ("SC.10", "CT-07", round(area * 0.65, 1), "Gia cố & Cải tạo"),
        ("SC.12", "CT-08", round(area / n_st, 1), "Gia cố & Cải tạo"),
        # Hoàn thiện cải tạo
        ("AK.51222", "HT-01", round(area * 0.65, 1), "Phần Hoàn Thiện"),
        ("AK.31222", "HT-02", round(n_wc * 20.0, 1), "Phần Hoàn Thiện"),
        ("AK.71112", "HT-03", round(area * 0.60, 1), "Phần Hoàn Thiện"),
        ("SC.11", "HT-04", round(area * 2.40, 1), "Phần Hoàn Thiện"),
        ("BB.21102", "HT-05", float(n_wc), "Phần Hoàn Thiện"),
        ("HT.99001", "HT-06", round(area, 1), "Phần Hoàn Thiện"),
    ]
    return [
        build_quote_item_from_norm(
            code,
            base_qty=qty,
            multiplier=mult if phase != "Phần Hoàn Thiện" else 1.0,
            line_id=lid,
            source="Định mức cải tạo",
            phase_override=phase,
        )
        for code, lid, qty, phase in specs
    ]


def generate_default_m2_area_items(info: ProjectInfo, profile: Dict[str, Any]) -> List[QuoteAreaItem]:
    """Tự động sinh Bảng quy đổi diện tích xây dựng theo m² từ dữ liệu Bước 1 (hoặc hồ sơ độc lập)."""
    fnd_type = str(profile.get("foundation_type", "Móng cọc ép") or "Móng cọc ép")
    fnd_low = fnd_type.lower()
    if "băng" in fnd_low:
        fnd_pct = 50.0
    elif "cọc" in fnd_low:
        fnd_pct = 45.0
    else:
        fnd_pct = 35.0

    items: List[QuoteAreaItem] = []
    seq = 1

    def _add(part: str, length_m: float, width_m: float, raw_area: float, coeff: float, note: str) -> None:
        nonlocal seq
        items.append(
            QuoteAreaItem(
                area_id=f"DT-{seq:02d}",
                part_name=part,
                length_m=round(length_m, 2),
                width_m=round(width_m, 2),
                raw_area_m2=round(raw_area, 2),
                coeff_pct=coeff,
                note=note,
            )
        )
        seq += 1

    is_linked = profile.get("mode") == "linked" and getattr(info, "grid", None) is not None and bool(getattr(info, "stories", None))
    if is_linked:
        w = round(float(info.grid.total_width_m or 5.0), 2)
        l = round(float(info.grid.total_length_m or 15.0), 2)
        fp = round(w * l, 2)
        _add(f"Phần Móng ({fnd_type})", l, w, fp, fnd_pct, "Quy đổi theo hệ số móng chuẩn nhà phố")
        if bool(getattr(info, "basement", None) and getattr(info.basement, "enabled", False)):
            buried = float(getattr(info.basement, "buried_depth_m", 1.8) or 1.8)
            bs_pct = 170.0 if buried >= 1.5 else 135.0
            _add(f"Tầng hầm / Bán hầm (sâu {buried:.1f}m)", l, w, fp, bs_pct, "Độ sâu 1.5–2.0m tính 170%; bán hầm 135%")
        for idx, st_cfg in enumerate(info.stories):
            st_area = fp
            fc = max(0.0, float(getattr(st_cfg, "front_cantilever_m", 0.0) or 0.0))
            rc = max(0.0, float(getattr(st_cfg, "rear_cantilever_m", 0.0) or 0.0))
            lc = max(0.0, float(getattr(st_cfg, "left_cantilever_m", 0.0) or 0.0))
            rrc = max(0.0, float(getattr(st_cfg, "right_cantilever_m", 0.0) or 0.0))
            bc_area = round((fc + rc) * w + (lc + rrc) * l, 2)
            _add(st_cfg.name or f"Tầng {idx + 1}", l, w, st_area, 100.0, "Sàn sử dụng có mái che (100%)")
            if bc_area > 0.5:
                _add(f"Ban công {st_cfg.name or f'Tầng {idx + 1}'}", 0.0, 0.0, bc_area, 70.0, "Ban công hở quy đổi 70%")
        _add("Mái BTCT chống thấm & lát gạch", l, w, fp, 50.0, "Mái BTCT 50%; mái tôn 30%; mái ngói kèo thép 70%")
        return items

    n_st = max(1, int(profile.get("num_stories", 4) or 4))
    tot_a = max(20.0, float(profile.get("total_floor_area_m2", 240.0) or 240.0))
    fp = round(tot_a / n_st, 2)
    _add(f"Phần Móng ({fnd_type})", 0.0, 0.0, fp, fnd_pct, "Quy đổi theo hệ số móng chuẩn nhà phố")
    if bool(profile.get("has_basement", False)):
        _add("Tầng hầm / Bán hầm", 0.0, 0.0, fp, 150.0, "Hệ số tầng hầm phổ thông 150%")
    for i in range(1, n_st + 1):
        _add(f"Tầng {i}" + (" (Trệt)" if i == 1 else ""), 0.0, 0.0, fp, 100.0, "Sàn sử dụng có mái che (100%)")
    _add("Mái BTCT / Sân thượng", 0.0, 0.0, fp, 50.0, "Mái BTCT / Sân thượng không giàn lam (50%)")
    return items


def compute_m2_quote_summary(sm: SiteManagementData) -> Dict[str, Any]:
    """Tính tổng Báo giá theo m² xây dựng quy đổi (kèm hệ số điều kiện thi công, chiết khấu & VAT)."""
    area_items = list(getattr(sm, "quote_area_items", None) or [])
    raw_sum = round(sum(a.base_area_m2 for a in area_items), 2)
    conv_sum = round(sum(a.converted_area_m2 for a in area_items), 2)
    unit_p = max(0.0, float(getattr(sm, "quote_m2_unit_price_vnd", 6_500_000.0) or 0.0))
    cond_fac = max(0.5, float(getattr(sm, "quote_condition_factor", 1.0) or 1.0))

    base_total = round(conv_sum * unit_p, 0)
    adjusted_sub = round(base_total * cond_fac, 0)
    cond_extra = round(adjusted_sub - base_total, 0)
    disc = min(adjusted_sub, max(0.0, float(getattr(sm, "quote_discount_vnd", 0.0) or 0.0)))
    after_disc = max(0.0, adjusted_sub - disc)
    vat_pct = max(0.0, float(getattr(sm, "quote_vat_pct", 0.0) or 0.0))
    vat_vnd = round(after_disc * vat_pct / 100.0, 0)
    grand = round(after_disc + vat_vnd, 0)
    pkg = str(getattr(sm, "quote_package_tier", "Trọn gói — Mức Khá") or "Trọn gói — Mức Khá")
    pkg_meta = QUOTE_PACKAGE_PRESETS.get(pkg, {})

    return {
        "total_raw_area_m2": raw_sum,
        "total_converted_area_m2": conv_sum,
        "unit_price_vnd": unit_p,
        "condition_factor": cond_fac,
        "base_total_vnd": base_total,
        "condition_extra_vnd": cond_extra,
        "subtotal_vnd": adjusted_sub,
        "discount_vnd": round(disc, 0),
        "vat_vnd": vat_vnd,
        "grand_total_vnd": grand,
        "package_tier": pkg,
        "package_scope": str(pkg_meta.get("scope_note", "")),
        "package_specs": str(pkg_meta.get("specs", "")),
    }


def compute_detailed_quote_breakdown(
    sm: SiteManagementData,
    total_floor_area_m2: float = 0.0,
) -> Dict[str, Any]:
    """Tính tổng hợp Báo giá đầy đủ: tách Vật tư / Nhân công / Máy, Chi phí chung, Dự phòng, VAT & Đối chiếu m²."""
    items = list(getattr(sm, "quote_items", None) or [])
    rough_tot = sum(q.total_vnd for q in items if q.phase in ROUGH_PHASES)
    finish_tot = sum(q.total_vnd for q in items if q.phase not in ROUGH_PHASES)

    mat_tot = sum(q.material_total_vnd for q in items if q.has_split_prices)
    lab_tot = sum(q.labor_total_vnd for q in items if q.has_split_prices)
    mac_tot = sum(q.machine_total_vnd for q in items if q.has_split_prices)
    unsplit_tot = sum(q.total_vnd for q in items if not q.has_split_prices)

    phase_totals: Dict[str, float] = {}
    for q in items:
        ph = str(q.phase or "Phần Thô")
        phase_totals[ph] = round(phase_totals.get(ph, 0.0) + q.total_vnd, 0)

    direct_sub = round(rough_tot + finish_tot, 0)
    cond_fac = max(0.5, float(getattr(sm, "quote_condition_factor", 1.0) or 1.0))
    cond_extra = round(direct_sub * (cond_fac - 1.0), 0)
    after_cond = round(direct_sub + cond_extra, 0)

    ov_pct = max(0.0, float(getattr(sm, "quote_overhead_pct", 0.0) or 0.0))
    cont_pct = max(0.0, float(getattr(sm, "quote_contingency_pct", 0.0) or 0.0))
    ov_vnd = round(after_cond * ov_pct / 100.0, 0)
    cont_vnd = round(after_cond * cont_pct / 100.0, 0)

    sub_tot = round(after_cond + ov_vnd + cont_vnd, 0)
    disc = min(sub_tot, max(0.0, float(getattr(sm, "quote_discount_vnd", 0.0) or 0.0)))
    after_disc = max(0.0, sub_tot - disc)
    vat_pct = max(0.0, float(getattr(sm, "quote_vat_pct", 0.0) or 0.0))
    vat_vnd = round(after_disc * vat_pct / 100.0, 0)
    grand = round(after_disc + vat_vnd, 0)

    m2_sum = compute_m2_quote_summary(sm)
    active_method = str(getattr(sm, "quote_pricing_method", QUOTE_PRICING_METHODS[0]) or QUOTE_PRICING_METHODS[0])
    effective_grand = m2_sum["grand_total_vnd"] if active_method == QUOTE_PRICING_METHODS[1] and m2_sum["grand_total_vnd"] > 0 else grand

    area = max(0.0, float(total_floor_area_m2 or 0.0))
    if area <= 1e-6 and m2_sum["total_converted_area_m2"] > 0:
        area = m2_sum["total_converted_area_m2"]
    unit_m2 = round(effective_grand / area, 0) if area > 1e-6 else 0.0

    diff_m2_vnd = round(grand - m2_sum["grand_total_vnd"], 0) if m2_sum["grand_total_vnd"] > 0 else 0.0
    diff_m2_pct = round(diff_m2_vnd * 100.0 / m2_sum["grand_total_vnd"], 1) if m2_sum["grand_total_vnd"] > 0 else 0.0

    return {
        "rough_total_vnd": round(rough_tot, 0),
        "finish_total_vnd": round(finish_tot, 0),
        "material_total_vnd": round(mat_tot, 0),
        "labor_total_vnd": round(lab_tot, 0),
        "machine_total_vnd": round(mac_tot, 0),
        "unsplit_total_vnd": round(unsplit_tot, 0),
        "phase_totals": phase_totals,
        "direct_subtotal_vnd": direct_sub,
        "condition_factor": cond_fac,
        "condition_extra_vnd": cond_extra,
        "overhead_vnd": ov_vnd,
        "contingency_vnd": cont_vnd,
        "subtotal_vnd": sub_tot,
        "discount_vnd": round(disc, 0),
        "vat_vnd": vat_vnd,
        "boq_grand_total_vnd": grand,
        "grand_total_vnd": effective_grand,
        "unit_price_per_m2_vnd": unit_m2,
        "m2_summary": m2_sum,
        "diff_boq_vs_m2_vnd": diff_m2_vnd,
        "diff_boq_vs_m2_pct": diff_m2_pct,
        "pricing_method": active_method,
    }


def analyze_quote_resource_norms(sm: SiteManagementData) -> List[Dict[str, Any]]:
    """Tổng hợp hao phí Vật tư, Ngày công & Ca máy toàn công trình từ các dòng báo giá gắn định mức."""
    agg: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for q in getattr(sm, "quote_items", None) or []:
        if q.effective_qty <= 0 or not q.norm_code:
            continue
        spec = NORM_BY_CODE.get(q.norm_code)
        if not spec:
            continue
        for res_name, res_unit, per_unit, res_type in spec.get("resources", []):
            key = (res_type, res_name, res_unit)
            if key not in agg:
                agg[key] = {
                    "Nhóm hao phí": res_type,
                    "Tên vật tư / Nhân công / Máy": res_name,
                    "ĐVT": res_unit,
                    "Tổng hao phí": 0.0,
                    "Hạng mục phát sinh": [],
                }
            agg[key]["Tổng hao phí"] += q.effective_qty * float(per_unit)
            if q.line_id not in agg[key]["Hạng mục phát sinh"]:
                agg[key]["Hạng mục phát sinh"].append(q.line_id)

    order_map = {"Vật tư": 0, "Nhân công": 1, "Máy thi công": 2}
    rows: List[Dict[str, Any]] = []
    for rec in sorted(agg.values(), key=lambda r: (order_map.get(r["Nhóm hao phí"], 9), r["Tên vật tư / Nhân công / Máy"])):
        rows.append(
            {
                "Nhóm hao phí": rec["Nhóm hao phí"],
                "Tên vật tư / Nhân công / Máy": rec["Tên vật tư / Nhân công / Máy"],
                "ĐVT": rec["ĐVT"],
                "Tổng hao phí": round(float(rec["Tổng hao phí"]), 2),
                "Mã công tác liên quan": ", ".join(rec["Hạng mục phát sinh"][:6]) + ("..." if len(rec["Hạng mục phát sinh"]) > 6 else ""),
            }
        )
    return rows
