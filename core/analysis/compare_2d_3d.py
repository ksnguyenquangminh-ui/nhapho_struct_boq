"""Đối chiếu định lượng Khung phẳng (2D) vs Khung không gian (3D), giải thích sai khác & khuyến nghị phương án."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List

from core.analysis.building_analysis import FullBuildingAnalysis
from models.project_model import ProjectInfo


@dataclass
class ComparisonNote:
    category: str          # "Chuyển vị ngang" | "Nội lực Dầm" | "Nội lực Cột" | "Phản lực Móng" | "Xoắn không gian"
    severity: str          # "info" | "warning" | "highlight"
    headline: str
    delta_summary: str
    engineering_reason: str


@dataclass
class Frame2Dvs3DComparison:
    kpi_rows: List[Dict[str, Any]]
    beam_rows: List[Dict[str, Any]]
    column_rows: List[Dict[str, Any]]
    support_rows: List[Dict[str, Any]]
    notes: List[ComparisonNote] = field(default_factory=list)
    recommended_mode: str = "3D"        # "2D" | "3D"
    recommendation_title: str = ""
    recommendation_reasons: List[str] = field(default_factory=list)
    when_to_use_2d: List[str] = field(default_factory=list)
    when_to_use_3d: List[str] = field(default_factory=list)


def _pct_diff(v3d: float, v2d: float) -> float:
    if abs(v2d) <= 1e-6:
        return 0.0 if abs(v3d) <= 1e-6 else 100.0
    return round((v3d - v2d) / abs(v2d) * 100.0, 2)


def compare_2d_vs_3d_analysis(
    info: ProjectInfo,
    res2d: FullBuildingAnalysis,
    res3d: FullBuildingAnalysis,
) -> Frame2Dvs3DComparison:
    """So sánh chi tiết kết quả 2D vs 3D và sinh giải thích kỹ thuật theo đúng hình học công trình."""
    # 1. Bảng KPI tổng quan
    max_m_bm_2d = max((max(b.M_left_neg_kNm, b.M_right_neg_kNm, b.M_mid_pos_kNm) for b in res2d.all_beam_envelopes), default=0.0)
    max_m_bm_3d = max((max(b.M_left_neg_kNm, b.M_right_neg_kNm, b.M_mid_pos_kNm) for b in res3d.all_beam_envelopes), default=0.0)
    max_v_bm_2d = max((b.V_max_kN for b in res2d.all_beam_envelopes), default=0.0)
    max_v_bm_3d = max((b.V_max_kN for b in res3d.all_beam_envelopes), default=0.0)

    max_n_col_2d = max((c.N_max_kN for c in res2d.all_column_envelopes), default=0.0)
    max_n_col_3d = max((c.N_max_kN for c in res3d.all_column_envelopes), default=0.0)
    max_m_col_2d = max((c.M_max_kNm for c in res2d.all_column_envelopes), default=0.0)
    max_m_col_3d = max((c.M_max_kNm for c in res3d.all_column_envelopes), default=0.0)

    max_n_sup_2d = max((r.N_max_kN for r in res2d.all_support_envelopes), default=0.0)
    max_n_sup_3d = max((r.N_max_kN for r in res3d.all_support_envelopes), default=0.0)
    max_m_sup_2d = max((r.M_max_kNm for r in res2d.all_support_envelopes), default=0.0)
    max_m_sup_3d = max((r.M_max_kNm for r in res3d.all_support_envelopes), default=0.0)

    kpi_rows = [
        {
            "Chỉ tiêu": "Tổng phản lực đứng đáy ULS-1 (kN)",
            "Khung phẳng 2D": round(res2d.total_fem_base_N_uls1_x_kN, 2),
            "Khung không gian 3D": round(res3d.total_fem_base_N_uls1_x_kN, 2),
            "Chênh lệch (3D - 2D)": round(res3d.total_fem_base_N_uls1_x_kN - res2d.total_fem_base_N_uls1_x_kN, 2),
            "Sai khác (%)": _pct_diff(res3d.total_fem_base_N_uls1_x_kN, res2d.total_fem_base_N_uls1_x_kN),
        },
        {
            "Chỉ tiêu": "Chuyển vị đỉnh phương X — Δx (mm)",
            "Khung phẳng 2D": round(res2d.max_drift_x_mm, 2),
            "Khung không gian 3D": round(res3d.max_drift_x_mm, 2),
            "Chênh lệch (3D - 2D)": round(res3d.max_drift_x_mm - res2d.max_drift_x_mm, 2),
            "Sai khác (%)": _pct_diff(res3d.max_drift_x_mm, res2d.max_drift_x_mm),
        },
        {
            "Chỉ tiêu": "Chuyển vị đỉnh phương Y — Δy (mm)",
            "Khung phẳng 2D": round(res2d.max_drift_y_mm, 2),
            "Khung không gian 3D": round(res3d.max_drift_y_mm, 2),
            "Chênh lệch (3D - 2D)": round(res3d.max_drift_y_mm - res2d.max_drift_y_mm, 2),
            "Sai khác (%)": _pct_diff(res3d.max_drift_y_mm, res2d.max_drift_y_mm),
        },
        {
            "Chỉ tiêu": "Mô-men lớn nhất Dầm — M_max (kNm)",
            "Khung phẳng 2D": round(max_m_bm_2d, 2),
            "Khung không gian 3D": round(max_m_bm_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_m_bm_3d - max_m_bm_2d, 2),
            "Sai khác (%)": _pct_diff(max_m_bm_3d, max_m_bm_2d),
        },
        {
            "Chỉ tiêu": "Lực cắt lớn nhất Dầm — V_max (kN)",
            "Khung phẳng 2D": round(max_v_bm_2d, 2),
            "Khung không gian 3D": round(max_v_bm_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_v_bm_3d - max_v_bm_2d, 2),
            "Sai khác (%)": _pct_diff(max_v_bm_3d, max_v_bm_2d),
        },
        {
            "Chỉ tiêu": "Lực dọc lớn nhất Cột — N_max (kN)",
            "Khung phẳng 2D": round(max_n_col_2d, 2),
            "Khung không gian 3D": round(max_n_col_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_n_col_3d - max_n_col_2d, 2),
            "Sai khác (%)": _pct_diff(max_n_col_3d, max_n_col_2d),
        },
        {
            "Chỉ tiêu": "Mô-men lớn nhất Cột — M_max (kNm)",
            "Khung phẳng 2D": round(max_m_col_2d, 2),
            "Khung không gian 3D": round(max_m_col_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_m_col_3d - max_m_col_2d, 2),
            "Sai khác (%)": _pct_diff(max_m_col_3d, max_m_col_2d),
        },
        {
            "Chỉ tiêu": "Lực nén lớn nhất Móng — N_base,max (kN)",
            "Khung phẳng 2D": round(max_n_sup_2d, 2),
            "Khung không gian 3D": round(max_n_sup_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_n_sup_3d - max_n_sup_2d, 2),
            "Sai khác (%)": _pct_diff(max_n_sup_3d, max_n_sup_2d),
        },
        {
            "Chỉ tiêu": "Mô-men lớn nhất Móng — M_base,max (kNm)",
            "Khung phẳng 2D": round(max_m_sup_2d, 2),
            "Khung không gian 3D": round(max_m_sup_3d, 2),
            "Chênh lệch (3D - 2D)": round(max_m_sup_3d - max_m_sup_2d, 2),
            "Sai khác (%)": _pct_diff(max_m_sup_3d, max_m_sup_2d),
        },
    ]

    # 2. So sánh chi tiết từng Dầm (DC + DD)
    b3_map = {b.member_id: b for b in res3d.all_beam_envelopes}
    t3_map = res3d.beam_torsion_kNm or {}
    beam_rows: List[Dict[str, Any]] = []
    for b2 in res2d.all_beam_envelopes:
        if b2.beam_type == "Dầm phụ":
            continue
        b3 = b3_map.get(b2.member_id)
        if b3 is None:
            continue
        m_goi_2 = max(b2.M_left_neg_kNm, b2.M_right_neg_kNm)
        m_goi_3 = max(b3.M_left_neg_kNm, b3.M_right_neg_kNm)
        beam_rows.append(
            {
                "Mã dầm": b2.member_id,
                "Tầng": b2.story_name,
                "Loại": b2.beam_type,
                "M_gối 2D (kNm)": round(m_goi_2, 2),
                "M_gối 3D (kNm)": round(m_goi_3, 2),
                "ΔM_gối (%)": _pct_diff(m_goi_3, m_goi_2),
                "M_nhịp 2D (kNm)": round(b2.M_mid_pos_kNm, 2),
                "M_nhịp 3D (kNm)": round(b3.M_mid_pos_kNm, 2),
                "ΔM_nhịp (%)": _pct_diff(b3.M_mid_pos_kNm, b2.M_mid_pos_kNm),
                "V_max 2D (kN)": round(b2.V_max_kN, 2),
                "V_max 3D (kN)": round(b3.V_max_kN, 2),
                "T_3D (kNm)": round(float(t3_map.get(b2.member_id, 0.0)), 2),
            }
        )

    # 3. So sánh chi tiết từng Cột
    c3_map = {c.member_id: c for c in res3d.all_column_envelopes}
    column_rows: List[Dict[str, Any]] = []
    for c2 in res2d.all_column_envelopes:
        c3 = c3_map.get(c2.member_id)
        if c3 is None:
            continue
        column_rows.append(
            {
                "Mã cột": c2.member_id,
                "Tầng": c2.story_name,
                "Trục": c2.axis_label,
                "N_max 2D (kN)": round(c2.N_max_kN, 2),
                "N_max 3D (kN)": round(c3.N_max_kN, 2),
                "ΔN (%)": _pct_diff(c3.N_max_kN, c2.N_max_kN),
                "Mx 2D (kNm)": round(c2.Mx_max_kNm, 2),
                "Mx 3D (kNm)": round(c3.Mx_max_kNm, 2),
                "My 2D (kNm)": round(c2.My_max_kNm, 2),
                "My 3D (kNm)": round(c3.My_max_kNm, 2),
                "ΔM_max (%)": _pct_diff(c3.M_max_kNm, c2.M_max_kNm),
            }
        )

    # 4. So sánh chi tiết Phản lực Móng
    s3_map = {r.axis_label: r for r in res3d.all_support_envelopes}
    support_rows: List[Dict[str, Any]] = []
    for r2 in res2d.all_support_envelopes:
        r3 = s3_map.get(r2.axis_label)
        if r3 is None:
            continue
        support_rows.append(
            {
                "Trục móng": r2.axis_label,
                "N_max 2D (kN)": round(r2.N_max_kN, 2),
                "N_max 3D (kN)": round(r3.N_max_kN, 2),
                "ΔN_móng (%)": _pct_diff(r3.N_max_kN, r2.N_max_kN),
                "N_std 2D (kN)": round(r2.N_std_kN, 2),
                "N_std 3D (kN)": round(r3.N_std_kN, 2),
                "M_max 2D (kNm)": round(r2.M_max_kNm, 2),
                "M_max 3D (kNm)": round(r3.M_max_kNm, 2),
                "ΔM_móng (%)": _pct_diff(r3.M_max_kNm, r2.M_max_kNm),
            }
        )

    # 5. Phân tích & giải thích kỹ thuật những chỗ sai khác
    notes: List[ComparisonNote] = []
    dx_pct = _pct_diff(res3d.max_drift_x_mm, res2d.max_drift_x_mm)
    dy_pct = _pct_diff(res3d.max_drift_y_mm, res2d.max_drift_y_mm)
    sp_sum = res3d.space_frame_summary or {}
    t_rx = float(sp_sum.get("torsion_ratio_x", 1.0) or 1.0)
    t_ry = float(sp_sum.get("torsion_ratio_y", 1.0) or 1.0)
    max_t_bm = float(sp_sum.get("max_beam_torsion_kNm", 0.0) or 0.0)

    notes.append(
        ComparisonNote(
            category="Chuyển vị ngang & Sàn cứng (Diaphragm)",
            severity="warning" if (abs(dx_pct) >= 10.0 or abs(dy_pct) >= 10.0 or max(t_rx, t_ry) > 1.15) else "info",
            headline=f"Chuyển vị đỉnh 3D so với 2D: phương X lệch {dx_pct:+.1f}%, phương Y lệch {dy_pct:+.1f}% (xoắn tầng max = {max(t_rx, t_ry):.2f}).",
            delta_summary=f"Δx: {res2d.max_drift_x_mm:.2f} → {res3d.max_drift_x_mm:.2f} mm | Δy: {res2d.max_drift_y_mm:.2f} → {res3d.max_drift_y_mm:.2f} mm",
            engineering_reason=(
                "Trong khung phẳng 2D, mỗi trục khung chịu phần gió chia theo diện đón gió độc lập nên trục biên/trục có ô thang trống dễ bị chuyển vị lớn hơn thực tế. "
                "Trong khung không gian 3D có sàn cứng (Rigid Diaphragm), bản sàn BTCT liên kết tất cả các trục khung cùng chuyển vị ngang và tự động phân phối lại lực gió theo ĐỘ CỨNG THỰC từng trục, đồng thời kể đến hiệu ứng xoắn mặt bằng khi độ cứng không đối xứng."
            ),
        )
    )

    max_abs_d_bm = max((abs(r["ΔM_gối (%)"]) for r in beam_rows), default=0.0)
    notes.append(
        ComparisonNote(
            category="Nội lực Dầm (Phân phối lại mô-men & Xoắn)",
            severity="highlight" if (max_abs_d_bm >= 8.0 or max_t_bm >= 2.0) else "info",
            headline=f"Mô-men gối dầm lệch lớn nhất {max_abs_d_bm:.1f}%; mô-men xoắn không gian lớn nhất T_3D = {max_t_bm:.2f} kNm.",
            delta_summary=f"M_dầm max: {max_m_bm_2d:.1f} (2D) vs {max_m_bm_3d:.1f} kNm (3D)",
            engineering_reason=(
                "Ở khung phẳng 2D, đầu cột chỉ nhận độ cứng chống xoay từ dầm trong 1 phương, và độ co ngắn dọc trục cột ở hai phương X/Y không tương thích nhau. "
                "Ở khung không gian 3D, nút khung làm việc đồng thời cả hai phương (dầm vuông góc tham gia chống xoay qua độ cứng xoắn GJ/L và cân bằng biến dạng đứng tại nút cột), làm thay đổi tỷ lệ mô-men gối/nhịp ở các dầm biên, dầm cạnh ô thang hoặc nhịp chênh lệch lớn."
            ),
        )
    )

    max_abs_d_col_n = max((abs(r["ΔN (%)"]) for r in column_rows), default=0.0)
    max_abs_d_col_m = max((abs(r["ΔM_max (%)"]) for r in column_rows), default=0.0)
    notes.append(
        ComparisonNote(
            category="Nội lực Cột (Nén lệch tâm xiên & Biến dạng dọc trục)",
            severity="warning" if (max_abs_d_col_n >= 8.0 or max_abs_d_col_m >= 12.0) else "info",
            headline=f"Lực dọc cột lệch tối đa {max_abs_d_col_n:.1f}%, mô-men cột lệch tối đa {max_abs_d_col_m:.1f}%.",
            delta_summary=f"N_cột max: {max_n_col_2d:.1f} vs {max_n_col_3d:.1f} kN | M_cột max: {max_m_col_2d:.1f} vs {max_m_col_3d:.1f} kNm",
            engineering_reason=(
                "Khung phẳng 2D tính riêng khung X và khung Y rồi lấy bao (max Mx, max My) độc lập, có xu hướng thiên an toàn nhẹ ở mô-men ghép nhưng có thể bỏ qua phân phối lại lực dọc giữa cột biên và cột giữa khi chịu tải lệch hoặc gió ngang. "
                "Khung 3D giải ra đồng thời (N, Mx, My) trong từng tổ hợp thực, phản ánh sát hiện tượng tăng lực nén cột góc/cột biên khi có gió và tương tác độ cứng hai phương."
            ),
        )
    )

    max_abs_d_sup_n = max((abs(r["ΔN_móng (%)"]) for r in support_rows), default=0.0)
    notes.append(
        ComparisonNote(
            category="Phản lực chân cột & Móng",
            severity="highlight" if max_abs_d_sup_n >= 8.0 else "info",
            headline=f"Tổng tải đứng đáy bảo toàn khớp (lệch {_pct_diff(res3d.total_fem_base_N_uls1_x_kN, res2d.total_fem_base_N_uls1_x_kN):+.2f}%), lực từng chân cột lệch tối đa {max_abs_d_sup_n:.1f}%.",
            delta_summary=f"N_móng max: {max_n_sup_2d:.1f} (2D) vs {max_n_sup_3d:.1f} kN (3D)",
            engineering_reason=(
                "Tổng tải trọng công trình truyền xuống móng của 2D và 3D là như nhau (đều bảo toàn theo Truyền tải Tab 2). "
                "Tuy nhiên phân bổ lực giữa từng trục móng trong 3D thực tế hơn do hệ khung không gian 2 phương và hệ đà kiềng/giằng móng cùng san sẻ nội lực, đặc biệt tại các móng biên hoặc gần ô cầu thang/ban công."
            ),
        )
    )

    # 6. Khuyến nghị nên chọn phương án nào cho công trình hiện tại
    from core.geometry.topology_validator import validate_project_topology as _val_cmp_topo

    _cmp_topo = _val_cmp_topo(info)
    _has_cant_or_lock_beam = any(
        (br.is_cantilever or br.role == "bridging")
        for sr in _cmp_topo.story_reports
        for br in sr.beam_roles.values()
    )
    _col_sets_by_st = [
        set(info.get_active_column_axes(story_index=si)) if hasattr(info, "get_active_column_axes") else set()
        for si in range(len(info.stories))
    ]
    _has_per_story_col_var = len({frozenset(s) for s in _col_sets_by_st if s}) > 1
    _has_basement_cmp = bool(getattr(info, "basement", None) and getattr(info.basement, "enabled", False))
    has_asymmetry = (
        bool(info.stairwell.enabled)
        or bool(getattr(info, "elevator", None) and info.elevator.enabled)
        or bool(getattr(info, "planted_columns", None))
        or _has_basement_cmp
        or _has_per_story_col_var
        or _has_cant_or_lock_beam
        or (max(t_rx, t_ry) > 1.08)
        or any(
            float(getattr(s, "front_cantilever_m", 0.0) or 0.0) > 0.0
            or float(getattr(s, "rear_cantilever_m", 0.0) or 0.0) > 0.0
            or float(getattr(s, "left_cantilever_m", 0.0) or 0.0) > 0.0
            or float(getattr(s, "right_cantilever_m", 0.0) or 0.0) > 0.0
            for s in info.stories
        )
    )
    high_rise_townhouse = info.num_stories >= 4 or info.total_height_m >= 12.0
    big_diff = (abs(dx_pct) >= 10.0) or (max_abs_d_col_m >= 12.0) or (max_abs_d_bm >= 10.0)

    rec_reasons: List[str] = []
    if has_asymmetry or high_rise_townhouse or big_diff:
        rec_mode = "3D"
        rec_title = "Khuyến nghị chọn: KHUNG KHÔNG GIAN (3D) cho bước Thiết kế Cốt thép tiếp theo"
        if high_rise_townhouse:
            rec_reasons.append(f"Công trình cao {info.num_stories} tầng (H = {info.total_height_m:.1f} m): hiệu ứng làm việc không gian 2 phương và phân phối tải gió theo độ cứng thực của sàn cứng (Diaphragm) ảnh hưởng rõ đến chuyển vị đỉnh và mô-men cột.")
        if has_asymmetry:
            rec_reasons.append("Mặt bằng có yếu tố bất đối xứng độ cứng/tải trọng (ô cầu thang, thang máy, ban công vươn hoặc dầm chuyển/cột cấy) → mô hình 3D phản ánh sát thực phân phối lại nội lực & xoắn tầng.")
        if big_diff:
            rec_reasons.append(f"Chênh lệch nội lực/chuyển vị giữa 2D và 3D ở mức đáng kể (Δchuyển vị {max(abs(dx_pct), abs(dy_pct)):.1f}%, ΔM_cột {max_abs_d_col_m:.1f}%, ΔM_dầm {max_abs_d_bm:.1f}%) → chọn 3D giúp thiết kế tối ưu và chuẩn xác hơn (tương đương ETABS/SAP2000).")
        if not res2d.drift_x_ok and res3d.drift_x_ok:
            rec_reasons.append("Khung 2D báo vượt chuyển vị đỉnh phương X do không có sàn cứng chia tải gió, trong khi mô hình 3D ĐẠT chuẩn H/500 theo thực tế sàn BTCT toàn khối.")
    else:
        rec_mode = "2D"
        rec_title = "Có thể chọn KHUNG PHẲNG (2D) (đơn giản, thiên an toàn) hoặc KHUNG KHÔNG GIAN (3D) (sát thực tế)"
        rec_reasons.append(f"Nhà thấp tầng ({info.num_stories} tầng), mặt bằng đối xứng đều, sai khác nội lực 2D vs 3D nhỏ (< 10%).")
        rec_reasons.append("Khung phẳng 2D có ưu điểm dễ kiểm tra tính tay, minh bạch từng trục khung trên hồ sơ thuyết minh và thiên về an toàn nhẹ.")

    when_2d = [
        "Nhà phố thấp tầng (1–3 tầng), lưới cột đều, đối xứng, ít ô trống lớn.",
        "Khi cần thuyết minh kiểm tra tính tay từng trục khung ngang X / dọc Y rõ ràng cho chủ đầu tư hoặc thẩm tra nhanh.",
        "Khi muốn chọn phương án thiên an toàn nhẹ ở các trục biên chịu gió độc lập.",
    ]
    when_3d = [
        "Nhà phố từ 4 tầng trở lên, nhà mặt tiền hẹp chịu gió mạnh hoặc có kiểm tra chuyển vị đỉnh H/500 chặt chẽ.",
        "Mặt bằng có ô cầu thang trống, giếng thang máy, ban công vươn, cột giật cấp không đều hoặc cột cấy/dầm chuyển.",
        "Khi cần phản ánh đúng sự làm việc đồng thời của sàn cứng BTCT (Rigid Diaphragm), uốn xiên 2 phương (N, Mx, My) và mô-men xoắn dầm biên (T) tương đương phần mềm ETABS.",
    ]

    return Frame2Dvs3DComparison(
        kpi_rows=kpi_rows,
        beam_rows=beam_rows,
        column_rows=column_rows,
        support_rows=support_rows,
        notes=notes,
        recommended_mode=rec_mode,
        recommendation_title=rec_title,
        recommendation_reasons=rec_reasons,
        when_to_use_2d=when_2d,
        when_to_use_3d=when_3d,
    )
