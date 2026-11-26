"""Danh mục chuẩn hóa tập trung toàn bộ Luật, Nghị định, Thông tư, QCVN và TCVN áp dụng trong nhapho_struct_boq (cập nhật 2026)."""

from typing import Any, Dict, List

from config.load_standards import IMPORTANCE_FACTORS, WIND_ZONES_W0_DAN_M2
from models.project_model import ProjectInfo, classify_building_grade_tt34


def get_project_standards_registry(
    info: ProjectInfo,
    k_ecc: float = 1.25,
) -> List[Dict[str, str]]:
    """Trả về danh mục đầy đủ 17 văn bản Luật, Nghị định, Thông tư, QCVN & TCVN đang áp dụng cho dự án."""
    auto_grade, _, _ = classify_building_grade_tt34(info)
    raw_grade = getattr(info, "building_grade", "Tự động theo quy mô")
    eff_grade = auto_grade if raw_grade == "Tự động theo quy mô" else raw_grade

    imp_cls = getattr(info, "importance_class", "C2")
    gamma_n = float(IMPORTANCE_FACTORS.get(imp_cls, 1.0))
    wind_zone = getattr(info, "wind_zone", "II")
    terrain = getattr(info, "terrain_category", "B")
    w0_val = WIND_ZONES_W0_DAN_M2.get(wind_zone, 95)

    mat = info.materials
    soil = info.soil
    is_pile = soil.foundation_type == "Móng cọc ép"
    fnd_summary = (
        f"Cọc {soil.pile_section_mm}×{soil.pile_section_mm} • P_tk = {soil.pile_capacity_kN:.0f} kN"
        if is_pile
        else f"{soil.foundation_type} • R = {soil.soil_bearing_R0_kPa:.0f} kPa • Df = {soil.foundation_depth_m:.1f}m"
    )
    is_geotech = getattr(soil, "soil_input_mode", "quick_tcvn") == "geotech_report"

    return [
        # --- NHÓM 1: LUẬT, NGHỊ ĐỊNH & THÔNG TƯ PHÁP LÝ (HIỆU LỰC 01/07/2026) ---
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Thông tư 34/2026/TT-BXD",
            "Tên văn bản / Tiêu chuẩn": "Quy định chi tiết về cấp công trình xây dựng phục vụ quản lý hoạt động xây dựng (thay thế TT 06/2021/TT-BXD, hiệu lực 01/07/2026)",
            "Phạm vi áp dụng trong hệ thống": "Phân cấp tự động nhà ở riêng lẻ (Phụ lục II — Bảng 2 — Mục 2.1.1) theo chiều cao H, số tầng cao, tổng S sàn & nhịp; phục vụ GPXD, chứng chỉ hành nghề, bảo hành & thẩm định (Bước 1, 6).",
            "Đang áp dụng cho dự án": f"{eff_grade} ({info.num_stories} tầng • H={info.total_height_m:.2f}m • S={info.total_floor_area_m2:,.1f}m²)",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Luật Xây dựng 135/2025/QH15",
            "Tên văn bản / Tiêu chuẩn": "Luật Xây dựng năm 2025 (hiệu lực 01/07/2026, thay thế Luật Xây dựng 50/2014/QH13 & 62/2020/QH14)",
            "Phạm vi áp dụng trong hệ thống": "Căn cứ pháp lý gốc về hoạt động thiết kế xây dựng, tuân thủ QCVN/TCVN, thẩm tra thiết kế và điều kiện cấp/miễn GPXD nhà ở riêng lẻ (< 7 tầng, < 500 m²).",
            "Đang áp dụng cho dự án": f"Nhà ở riêng lẻ {info.num_stories} tầng (< 7 tầng)",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Nghị định 207/2026/NĐ-CP",
            "Tên văn bản / Tiêu chuẩn": "Quy định chi tiết Luật Xây dựng về quản lý chất lượng, thi công xây dựng và bảo trì công trình (thay thế NĐ 06/2021/NĐ-CP)",
            "Phạm vi áp dụng trong hệ thống": "Quản lý chất lượng khảo sát, thiết kế, nghiệm thu, bảo hành, bảo trì và quy định riêng đối với xây dựng nhà ở riêng lẻ (hiệu lực 01/07/2026).",
            "Đang áp dụng cho dự án": f"Hồ sơ kỹ thuật & quản lý chất lượng ({eff_grade})",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Nghị định 217/2026/NĐ-CP",
            "Tên văn bản / Tiêu chuẩn": "Quy định chi tiết Luật Xây dựng về quản lý hoạt động xây dựng (hiệu lực 01/07/2026)",
            "Phạm vi áp dụng trong hệ thống": "Trình tự lập/thẩm định/thẩm tra thiết kế xây dựng, cấp giấy phép xây dựng và yêu cầu ứng dụng công nghệ số / BIM theo cấp công trình.",
            "Đang áp dụng cho dự án": f"Hồ sơ thiết kế kết cấu ({info.location})",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Nghị định 212/2026/NĐ-CP",
            "Tên văn bản / Tiêu chuẩn": "Quy định về điều kiện năng lực hoạt động xây dựng, Hệ thống thông tin & CSDL quốc gia về hoạt động xây dựng (hiệu lực 01/07/2026)",
            "Phạm vi áp dụng trong hệ thống": "Đối chiếu điều kiện chứng chỉ hành nghề chủ nhiệm/chủ trì thiết kế và thẩm tra kết cấu tương ứng cấp công trình theo TT 34/2026/TT-BXD.",
            "Đang áp dụng cho dự án": f"Kỹ sư: {info.engineer_name} ({eff_grade})",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "Nghị định 206/2026/NĐ-CP",
            "Tên văn bản / Tiêu chuẩn": "Quy định chi tiết về quản lý chi phí đầu tư xây dựng (hiệu lực 01/07/2026)",
            "Phạm vi áp dụng trong hệ thống": "Cơ sở pháp lý lập bảng tổng hợp khối lượng (BOQ), dự toán xây dựng và quản lý định mức vật liệu tham chiếu ở Bước 5–6.",
            "Đang áp dụng cho dự án": "Tham chiếu lập BOQ & khối lượng dự toán",
        },
        {
            "Nhóm": "1. Pháp lý & Phân cấp",
            "Ký hiệu": "TT 12/2021/TT-BXD (VBHN 36/2026)",
            "Tên văn bản / Tiêu chuẩn": "Định mức xây dựng — sửa đổi bổ sung bởi TT 09/2024, TT 08/2025 & TT 60/2025/TT-BXD (VBHN 36/VBHN-BXD)",
            "Phạm vi áp dụng trong hệ thống": "Định mức sử dụng & hao hụt vật liệu (bê tông, cốt thép ≤Ø10 & >Ø10, ván khuôn) và phương pháp bóc tách khối lượng BOQ (Bước 5–6).",
            "Đang áp dụng cho dự án": "Bóc tách BOQ, bảng BBS & hao hụt cắt thép 11.7m",
        },
        # --- NHÓM 2: QUY CHUẨN KỸ THUẬT QUỐC GIA (BẮT BUỘC) ---
        {
            "Nhóm": "2. Quy chuẩn (QCVN)",
            "Ký hiệu": "QCVN 03:2022/BXD",
            "Tên văn bản / Tiêu chuẩn": "Quy chuẩn kỹ thuật quốc gia về Phân cấp công trình phục vụ thiết kế xây dựng",
            "Phạm vi áp dụng trong hệ thống": "Phân định Cấp hậu quả công trình (C1, C2, C3) làm căn cứ chọn hệ số tầm quan trọng γ_n trong TCVN 2737:2023 và TCVN 10304:2025 (Bước 2–4).",
            "Đang áp dụng cho dự án": f"Cấp hậu quả {imp_cls} (γ_n = {gamma_n})",
        },
        {
            "Nhóm": "2. Quy chuẩn (QCVN)",
            "Ký hiệu": "QCVN 02:2022/BXD",
            "Tên văn bản / Tiêu chuẩn": "Quy chuẩn kỹ thuật quốc gia về Số liệu điều kiện tự nhiên dùng trong xây dựng",
            "Phạm vi áp dụng trong hệ thống": "Phân vùng áp lực gió cơ sở W₀ theo địa bàn hành chính & phân dạng địa hình (A, B, C) phục vụ tính tải trọng gió 2 phương X–Y (Bước 2).",
            "Đang áp dụng cho dự án": f"Vùng gió {wind_zone} (W₀={w0_val} daN/m²) • Địa hình {terrain}",
        },
        # --- NHÓM 3: TIÊU CHUẨN THIẾT KẾ NHÀ Ở, TẢI TRỌNG & KẾT CẤU ---
        {
            "Nhóm": "3. Thiết kế Kết cấu",
            "Ký hiệu": "TCVN 13967:2024",
            "Tên văn bản / Tiêu chuẩn": "Nhà ở riêng lẻ — Yêu cầu chung về thiết kế",
            "Phạm vi áp dụng trong hệ thống": "Quy định kỹ thuật chung cho nhà ở riêng lẻ dưới 7 tầng: cách tính số tầng, tầng tum ≤ 30%, tầng lửng, chiều cao thông thủy phòng & cấu tạo thang (Bước 1, 4).",
            "Đang áp dụng cho dự án": f"Nhà phố {info.num_stories} tầng • H = {info.total_height_m:.2f}m",
        },
        {
            "Nhóm": "3. Thiết kế Kết cấu",
            "Ký hiệu": "TCVN 2737:2023",
            "Tên văn bản / Tiêu chuẩn": "Tải trọng và tác động — Tiêu chuẩn thiết kế",
            "Phạm vi áp dụng trong hệ thống": "Tĩnh tải, hoạt tải Bảng 4, hệ số tin cậy γ_f, giảm hoạt tải theo số tầng ψ_n (§8.3.3), tải gió X–Y và 7 tổ hợp nội lực TTGH1/TTGH2 (Bước 2–3).",
            "Đang áp dụng cho dự án": f"γ_n = {gamma_n} • Gió vùng {wind_zone} • 7 tổ hợp ULS/SLS",
        },
        {
            "Nhóm": "3. Thiết kế Kết cấu",
            "Ký hiệu": "TCVN 5574:2018",
            "Tên văn bản / Tiêu chuẩn": "Thiết kế kết cấu bê tông và bê tông cốt thép",
            "Phạm vi áp dụng trong hệ thống": "Thông số Rb, Rbt, Eb, Rs, Rsc, Rsw; sơ bộ tiết diện; tính & kiểm tra lại cốt thép uốn, cắt, nén lệch tâm 2 phương, chọc thủng, võng, neo/nối & khe hở thông thủy (Bước 1–4).",
            "Đang áp dụng cho dự án": f"BT {mat.concrete_grade} • Chính {mat.main_rebar_grade} • Sàn {mat.slab_rebar_grade} • Đai {mat.stirrup_rebar_grade}",
        },
        {
            "Nhóm": "3. Thiết kế Kết cấu",
            "Ký hiệu": "TCVN 9386-1 & 5:2025",
            "Tên văn bản / Tiêu chuẩn": "Thiết kế kết cấu chịu động đất — Phần 1 (Quy định cho nhà) & Phần 5 (Nền móng, địa kỹ thuật) — thay thế TCVN 9386:2012",
            "Phạm vi áp dụng trong hệ thống": "Khống chế lực nén quy đổi cột ν = 1/k ≤ 0.65 (cấp dẻo trung bình DCM), vùng rải đai dày 2 đầu cột/dầm & vị trí nối chồng thép ngoài vùng khớp dẻo (Bước 1, 4).",
            "Đang áp dụng cho dự án": f"Hệ số k sơ bộ cột = {float(k_ecc):.2f} (ν = {1.0 / max(float(k_ecc), 0.1):.2f})",
        },
        {
            "Nhóm": "3. Thiết kế Kết cấu",
            "Ký hiệu": "TCVN 1651-1 & 2:2018",
            "Tên văn bản / Tiêu chuẩn": "Thép cốt bê tông — Phần 1: Thép thanh tròn trơn & Phần 2: Thép thanh vằn",
            "Phạm vi áp dụng trong hệ thống": "Mác thép CB240-T ÷ CB500-V, trọng lượng riêng tiêu chuẩn (kg/m), phân loại thép cuộn (≤ Ø8) và tối ưu cắt thép cây thương mại 11.7m (Bước 4–5).",
            "Đang áp dụng cho dự án": "Thép cuộn Ø6–Ø8 • Thép cây chuẩn 11.7m (≥ Ø10)",
        },
        # --- NHÓM 4: ĐỊA CHẤT, NỀN MÓNG & THI CÔNG – NGHIỆM THU ---
        {
            "Nhóm": "4. Địa chất, Móng & Thi công",
            "Ký hiệu": "TCVN 9362:2012",
            "Tên văn bản / Tiêu chuẩn": "Thiết kế nền nhà và công trình",
            "Phạm vi áp dụng trong hệ thống": "Tra nhanh cường độ quy ước R₀ (Phụ lục B), tính cường độ nền R từ hồ sơ địa chất (Công thức 15 — Mục 4.6.9), kiểm tra áp lực đáy móng đơn & móng băng (Bước 1, 4).",
            "Đang áp dụng cho dự án": fnd_summary if not is_pile else f"Tham chiếu địa tầng (R = {soil.soil_bearing_R0_kPa:.0f} kPa)",
        },
        {
            "Nhóm": "4. Địa chất, Móng & Thi công",
            "Ký hiệu": "TCVN 10304:2025",
            "Tên văn bản / Tiêu chuẩn": "Thiết kế móng cọc (thay thế TCVN 10304:2014)",
            "Phạm vi áp dụng trong hệ thống": "Xác định sức chịu tải 1 cọc P_tk theo vật liệu, đất nền SPT N₃₀ (Phụ lục D), hệ số γ_n theo QCVN 03:2022, sơ bộ số cọc & thiết kế đài cọc (Bước 1, 4).",
            "Đang áp dụng cho dự án": fnd_summary if is_pile else "Sẵn sàng khi chuyển sang Móng cọc ép",
        },
        {
            "Nhóm": "4. Địa chất, Móng & Thi công",
            "Ký hiệu": "TCVN 9351, 9393, 9394 & 4453",
            "Tên văn bản / Tiêu chuẩn": "TCVN 9351:2012 (Thí nghiệm SPT) • TCVN 9394:2012 (Thi công ép cọc) • TCVN 9393:2012 (Thử nén tĩnh cọc) • TCVN 4453:1995 (Thi công BTCT toàn khối)",
            "Phạm vi áp dụng trong hệ thống": "Đầu vào SPT N₃₀ hồ sơ địa chất, ghi chú lực ép cọc P_ép,min/max, lớp bê tông bảo vệ, móc đai 135°, nối chồng thép & nghiệm thu thi công (Bước 1, 4, 5).",
            "Đang áp dụng cho dự án": f"{'Hồ sơ SPT chi tiết' if is_geotech else 'Chọn nhanh địa chất'} • Bảo vệ & móc đai 135°",
        },
    ]
