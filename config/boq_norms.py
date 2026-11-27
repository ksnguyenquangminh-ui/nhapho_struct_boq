"""Hệ số nối chồng, móc neo, lớp bảo vệ và quy tắc bóc tách khối lượng."""

# Chiều dày lớp bê tông bảo vệ tối thiểu a0 (mm) theo TCVN 5574:2018 (Bảng 19)
MIN_CONCRETE_COVER_MM = {
    "slab": 20,          # Sàn, cầu thang (trong nhà)
    "beam": 25,          # Dầm (trong nhà)
    "column": 25,        # Cột (trong nhà)
    "slab_outdoor": 30,  # Ban công, sân thượng, mái ngoài trời (Bảng 19 TCVN 5574:2018)
    "beam_outdoor": 30,  # Dầm biên ngoài trời (Bảng 19 TCVN 5574:2018)
    "column_outdoor": 30,  # Cột ngoài trời (Bảng 19 TCVN 5574:2018)
    "foundation_with_lean": 40,   # Móng có bê tông lót
    "foundation_no_lean": 70,     # Móng đổ trực tiếp trên đất
}

# Quy tắc cấu tạo nối chồng & neo thép dùng cho bóc tách BOQ (bội số đường kính d)
REBAR_DETAILING_NORMS = {
    "stock_bar_length_m": 11.7,    # Chiều dài cây thép thương mại tiêu chuẩn (m)
    "lap_tension_factor": 40,      # Chiều dài nối chồng vùng kéo: 40d
    "lap_compression_factor": 30,  # Chiều dài nối chồng vùng nén: 30d
    "anchor_length_factor": 35,    # Chiều dài neo tiêu chuẩn: 35d
    "stirrup_hook_factor": 10,     # Chiều dài mỗi đầu móc đai 135 độ: 10d (tối thiểu 75mm)
    "stirrup_hook_min_mm": 75,
}

# Hệ số hao hụt thi công mặc định (%) - người dùng có thể hiệu chỉnh trong UI
DEFAULT_WASTE_FACTORS = {
    "concrete_pct": 2.5,
    "rebar_small_d_le_10_pct": 2.0,
    "rebar_large_d_gt_10_pct": 3.0,
    "formwork_pct": 5.0,
}