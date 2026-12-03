"""
core/design/structural_optimization_suite.py
Bộ công cụ tối ưu hóa kết cấu nhà phố thực chiến chuẩn TCVN 5574:2018 & TCVN 9386:2012:
1. Tối ưu tiết diện 2 chiều (Value Engineering — phát hiện dư thừa & tính tiền tiết kiệm VNĐ).
2. Móng lệch tâm giáp ranh nhà phố: Dầm giằng cân bằng (Strap Beam) & Móng hợp khối (Combined Footing).
3. Kiểm tra Lực cắt lõi nút khung & Cột khỏe - Dầm yếu DCM theo chính thép bố trí thực tế Bước 4.
4. Kiểm tra Võng dài hạn Ban công công-xôn & Tính cốt thép gia cường lỗ mở sàn.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from config.materials import get_concrete, get_rebar
from config.rebar_catalog import get_rebar_area_mm2
from core.design.beam_design import design_beam
from core.design.rebar_user_check import _calc_flexural_capacity_kNm, _get_mat_params
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


# ==============================================================================
# 1. TỐI ƯU HÓA TIẾT DIỆN 2 CHIỀU (VALUE ENGINEERING)
# ==============================================================================
def analyze_two_way_value_engineering(
    info: ProjectInfo,
    results: ProjectResults,
    concrete_price_vnd_m3: float = 1_550_000.0,
    formwork_price_vnd_m2: float = 210_000.0,
) -> Dict[str, Any]:
    """
    Quét toàn bộ Dầm, Cột, Móng Bước 4 theo 2 chiều:
    - Chiều thiếu (Under-design): cấu kiện KHÔNG ĐẠT hoặc hàm lượng thép vượt vùng kinh tế.
    - Chiều dư (Over-design): cấu kiện có hệ số tận dụng thấp (< 35%) hoặc tiết diện quá lớn so với nội lực,
      đề xuất tiết diện tinh gọn hơn (theo bước 50 mm, bảo đảm yêu cầu cấu tạo tối thiểu TCVN) và tính tiền tiết kiệm.
    """
    under_items: List[Dict[str, Any]] = []
    over_items: List[Dict[str, Any]] = []
    total_conc_saved_m3 = 0.0
    total_fw_saved_m2 = 0.0
    total_vnd_saved = 0.0

    # 1. Dầm khung
    for bm in (results.beam_results or []):
        bid = str(bm.get("beam_id", ""))
        st = str(bm.get("story_name", ""))
        b = int(bm.get("b_mm", 200) or 200)
        h = int(bm.get("h_mm", 400) or 400)
        L = max(1.0, float(bm.get("span_m", 4.0) or 4.0))
        status = str(bm.get("overall_status", "ĐẠT"))
        mu_max = max(
            float((bm.get("top_left") or {}).get("mu_pct", 0.0) or 0.0),
            float((bm.get("bot_mid") or {}).get("mu_pct", 0.0) or 0.0),
            float((bm.get("top_right") or {}).get("mu_pct", 0.0) or 0.0),
        )
        m_max = max(
            abs(float((bm.get("top_left") or {}).get("moment_kNm", 0.0) or 0.0)),
            abs(float((bm.get("bot_mid") or {}).get("moment_kNm", 0.0) or 0.0)),
            abs(float((bm.get("top_right") or {}).get("moment_kNm", 0.0) or 0.0)),
        )
        as_req_max = max(
            float((bm.get("top_left") or {}).get("As_req_mm2", 0.0) or 0.0),
            float((bm.get("bot_mid") or {}).get("As_req_mm2", 0.0) or 0.0),
            float((bm.get("top_right") or {}).get("As_req_mm2", 0.0) or 0.0),
        )
        as_prov_max = max(
            float((bm.get("top_left") or {}).get("As_prov_mm2", 1.0) or 1.0),
            float((bm.get("bot_mid") or {}).get("As_prov_mm2", 1.0) or 1.0),
            float((bm.get("top_right") or {}).get("As_prov_mm2", 1.0) or 1.0),
        )
        util_pct = round(100.0 * as_req_max / max(as_prov_max, 1.0), 1)

        if status != "ĐẠT" or mu_max > 1.8:
            under_items.append(
                {
                    "Loại": "Dầm",
                    "Mã CK": f"{bid} ({st})",
                    "Tiết diện hiện tại": f"{b}×{h}",
                    "Chỉ số": f"μ={mu_max:.2f}% | {status}",
                    "Đề xuất tối ưu": f"Tăng chiều cao h → {b}×{h + 50} mm (giảm mật độ thép & chống võng)",
                }
            )
        else:
            # Kiểm tra khả năng tinh gọn h (giữ h >= max(300, L/14))
            h_min_geo = max(300, int(math.ceil((L * 1000.0 / 14.0) / 50.0) * 50))
            if h >= h_min_geo + 50 and mu_max <= 0.55 and util_pct <= 60.0 and m_max < 45.0:
                h_new = h - 50
                dv_conc = (b / 1000.0) * (0.05) * L
                da_fw = 2.0 * 0.05 * L
                sav = round(dv_conc * concrete_price_vnd_m3 + da_fw * formwork_price_vnd_m2, 0)
                total_conc_saved_m3 += dv_conc
                total_fw_saved_m2 += da_fw
                total_vnd_saved += sav
                over_items.append(
                    {
                        "Loại": "Dầm",
                        "Mã CK": f"{bid} ({st})",
                        "Tiết diện hiện tại": f"{b}×{h}",
                        "Mức tận dụng / μ": f"μ={mu_max:.2f}% | As_yc/As={util_pct:.0f}%",
                        "Đề xuất tinh gọn": f"Giảm còn {b}×{h_new} mm (vẫn thỏa L/14)",
                        "Tiết kiệm dự kiến (VNĐ)": int(sav),
                    }
                )

    # 2. Cột khung
    for col in (results.column_results or []):
        cid = str(col.get("col_id", ""))
        st = str(col.get("story_name", ""))
        b = int(col.get("b_mm", 200) or 200)
        h = int(col.get("h_mm", 300) or 300)
        H_m = max(2.2, float(col.get("height_m", 3.4) or 3.4))
        status = str(col.get("overall_status", "ĐẠT"))
        mu = float(col.get("mu_total_pct", 0.0) or 0.0)
        n_des = abs(float(col.get("N_design_kN", 0.0) or 0.0))
        conc = get_concrete(info.materials.concrete_grade)
        axial_ratio = n_des * 1000.0 / max(conc.Rb * b * h, 1.0)

        if "KHÔNG ĐẠT" in status or mu > 3.0:
            under_items.append(
                {
                    "Loại": "Cột",
                    "Mã CK": f"{cid} ({st})",
                    "Tiết diện hiện tại": f"{b}×{h}",
                    "Chỉ số": f"μ={mu:.2f}% | ν={axial_ratio:.2f} | {status}",
                    "Đề xuất tối ưu": f"Tăng tiết diện → {b}×{h + 50} mm để đưa μ về vùng kinh tế 1.0%–2.5%",
                }
            )
        elif b >= 250 and h >= 350 and axial_ratio < 0.25 and mu <= 0.85:
            h_new = h - 50
            dv_conc = (b / 1000.0) * 0.05 * H_m
            da_fw = 2.0 * 0.05 * H_m
            sav = round(dv_conc * concrete_price_vnd_m3 + da_fw * formwork_price_vnd_m2, 0)
            total_conc_saved_m3 += dv_conc
            total_fw_saved_m2 += da_fw
            total_vnd_saved += sav
            over_items.append(
                {
                    "Loại": "Cột",
                    "Mã CK": f"{cid} ({st})",
                    "Tiết diện hiện tại": f"{b}×{h}",
                    "Mức tận dụng / μ": f"ν={axial_ratio:.2f} | μ={mu:.2f}%",
                    "Đề xuất tinh gọn": f"Giật cấp giảm còn {b}×{h_new} mm (kiểm tra liên tục từ trên xuống)",
                    "Tiết kiệm dự kiến (VNĐ)": int(sav),
                }
            )

    return {
        "under_designed_rows": under_items,
        "over_designed_rows": over_items,
        "total_concrete_saved_m3": round(total_conc_saved_m3, 2),
        "total_formwork_saved_m2": round(total_fw_saved_m2, 2),
        "estimated_savings_vnd": round(total_vnd_saved, 0),
    }


# ==============================================================================
# 2. MÓNG LỆCH TÂM GIÁP RANH NHÀ PHỐ (STRAP BEAM & COMBINED FOOTING)
# ==============================================================================
def design_boundary_strap_beam(
    N_edge_kN: float,
    N_inner_kN: float,
    axis_span_m: float,
    edge_footing_L_m: float,
    edge_col_h_mm: int,
    strap_b_mm: int,
    strap_h_mm: int,
    concrete_grade: str = "B25",
    main_rebar_grade: str = "CB400-V",
    stirrup_rebar_grade: str = "CB240-T",
    soil_R0_kPa: float | None = None,
    edge_footing_B_m: float | None = None,
) -> Dict[str, Any]:
    """
    Tính Dầm giằng cân bằng (Strap Beam) khử lệch tâm cho móng biên sát ranh đất — hợp nhất dùng chung 100% lõi
    `design_eccentric_footing_and_strap_beam` (core/design/foundation_settlement_eccentric.py) với QC-07.
    """
    from core.design.foundation_settlement_eccentric import design_eccentric_footing_and_strap_beam

    L_ax = max(1.5, float(axis_span_m))
    L_f = max(0.8, float(edge_footing_L_m))
    B_f = max(0.8, float(edge_footing_B_m)) if edge_footing_B_m is not None else max(1.0, L_f)
    h_c_m = max(0.18, float(edge_col_h_mm) / 1000.0)
    e_m = max(0.05, 0.5 * L_f - 0.5 * h_c_m)

    N1 = max(10.0, float(N_edge_kN))
    N2 = max(10.0, float(N_inner_kN))

    tmp_info = ProjectInfo()
    tmp_info.materials.concrete_grade = concrete_grade
    tmp_info.materials.main_rebar_grade = main_rebar_grade
    tmp_info.materials.stirrup_rebar_grade = stirrup_rebar_grade
    if soil_R0_kPa is not None and float(soil_R0_kPa) > 0:
        tmp_info.soil.soil_bearing_R0_kPa = float(soil_R0_kPa)

    found_rec: Dict[str, Any] = {
        "foundation_id": "M-BIEN-RANH",
        "foundation_type": "Móng đơn",
        "L_m": L_f,
        "B_m": B_f,
        "Df_m": 1.5,
        "N_design_kN": N1,
        "N_std_kN": round(N1 / 1.15, 1),
    }
    if soil_R0_kPa is not None and float(soil_R0_kPa) > 0:
        found_rec["R0_base_kPa"] = float(soil_R0_kPa)

    core_res = design_eccentric_footing_and_strap_beam(
        info=tmp_info,
        found_rec=found_rec,
        eccentricity_m=e_m,
        strap_span_m=L_ax,
        strap_b_mm=int(strap_b_mm),
        strap_h_mm=int(strap_h_mm),
        inner_col_N_min_kN=round(N2 / 1.15, 1),
    )

    M_strap_neg_kNm = round(float(core_res.get("M_strap_top_kNm", 0.0) or 0.0), 2)
    Mu_strap_kNm = round(float(core_res.get("Mu_strap_kNm", 0.0) or 0.0), 2)
    V_strap_kN = round(float(core_res.get("V_strap_kN", 0.0) or 0.0), 2)
    R_edge_soil_kN = round(float(core_res.get("R_A_des_kN", 0.0) or 0.0), 1)
    delta_R_uplift_kN = round(float(core_res.get("dN_inner_des_kN", 0.0) or 0.0), 1)
    R_inner_net_kN = round(N2 - delta_R_uplift_kN, 1)

    uplift_ok = bool(core_res.get("uplift_ok", True))
    beam_ok = (
        bool(core_res.get("section_flex_ok", True))
        and bool(core_res.get("duct_ok", True))
        and (Mu_strap_kNm >= M_strap_neg_kNm - 0.1)
        and bool(core_res.get("shear_ok", True))
        and uplift_ok
    )
    soil_ok = bool(core_res.get("with_strap_ok", True))
    # Khi caller truyền sức chịu tải nền R0 thực tế -> kiểm định cả đáy móng; ngược lại đánh giá riêng Dầm giằng + Chống nhổ
    ok = (beam_ok and soil_ok) if soil_R0_kPa is not None else beam_ok

    top_lbl = str(core_res.get("top_rebar_label") or "3Ø16")
    bot_lbl = str(core_res.get("bot_rebar_label") or "2Ø16")
    stir_lbl = str(core_res.get("stirrup_label") or "Ø8a150/200")
    soil_desc = str(core_res.get("with_strap_desc") or "")
    fail_reasons = list(core_res.get("fail_reasons") or [])

    return {
        "engine": "unified_foundation_settlement_eccentric",
        "eccentricity_m": round(e_m, 3),
        "R_edge_soil_kN": R_edge_soil_kN,
        "delta_R_uplift_kN": delta_R_uplift_kN,
        "R_inner_net_kN": R_inner_net_kN,
        "uplift_ok": uplift_ok,
        "beam_ok": beam_ok,
        "footing_soil_ok": soil_ok,
        "with_strap_desc": soil_desc,
        "M_strap_neg_kNm": M_strap_neg_kNm,
        "Mu_strap_kNm": Mu_strap_kNm,
        "V_strap_kN": V_strap_kN,
        "top_rebar_label": top_lbl,
        "bot_rebar_label": bot_lbl,
        "stirrup_label": stir_lbl,
        "fail_reasons": fail_reasons,
        "overall_status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "note": (
            f"Giằng cân bằng {strap_b_mm}×{strap_h_mm} (lõi chung QC-07) khử lệch tâm e={e_m:.2f}m: "
            f"Thép TRÊN {top_lbl}, Dưới {bot_lbl}, Đai {stir_lbl}."
            if ok
            else ("; ".join(fail_reasons) or "Cần tăng tiết diện dầm giằng cân bằng hoặc mở rộng đáy móng biên.")
        ),
    }

def check_and_design_combined_footing(
    N1_std_kN: float,
    N2_std_kN: float,
    axis_span_m: float,
    R_net_kPa: float,
    footing_H_m: float = 0.65,
    concrete_grade: str = "B25",
    main_rebar_grade: str = "CB400-V",
) -> Dict[str, Any]:
    """
    Tính nhanh Móng hợp khối chữ nhật cho 2 cột kế cận (cột 1 sát ranh đất, cột 2 bên trong):
    - Xác định vị trí hợp lực x_R từ tâm cột 1 -> Chiều dài móng cân tâm L_comb = 2*(x_R + c1/2).
    - Tính bề rộng B_comb sao cho p_tb <= R_net, tính mô-men âm giữa 2 cột và chọn lưới thép trên/dưới.
    """
    N1 = max(10.0, float(N1_std_kN))
    N2 = max(10.0, float(N2_std_kN))
    N_tot = N1 + N2
    L_ax = max(1.2, float(axis_span_m))
    x_R = (N2 * L_ax) / N_tot
    c1_half = 0.15
    L_comb = max(L_ax + 0.6, round(2.0 * (x_R + c1_half), 1))
    R_allow = max(60.0, float(R_net_kPa))
    B_req = (N_tot / R_allow) / L_comb
    B_comb = max(1.0, math.ceil(B_req * 10.0) / 10.0)
    p_std = round(N_tot / (L_comb * B_comb), 1)
    q_des_line = 1.2 * p_std * B_comb  # kN/m dọc theo chiều dài L_comb

    # Mô-men âm lớn nhất giữa 2 cột (căng thớ trên) & mô-men dương ngang cánh móng
    x_zero_v = (1.2 * N1) / max(q_des_line, 1.0)
    M_neg_kNm = round(abs(1.2 * N1 * max(0.0, x_zero_v - c1_half) - 0.5 * q_des_line * (x_zero_v ** 2)), 2)
    wing_m = max(0.15, 0.5 * (B_comb - 0.30))
    M_trans_kNm_m = round(0.5 * (1.2 * p_std) * (wing_m ** 2), 2)

    mat = _get_mat_params(concrete_grade, main_rebar_grade)
    h0_mm = max(250.0, float(footing_H_m) * 1000.0 - 65.0)
    # Diện tích thép dọc trên mỗi mét bề rộng B_comb
    m_long_per_m = M_neg_kNm / max(B_comb, 0.5)
    as_long_mm2_m = round((m_long_per_m * 1e6) / (0.9 * h0_mm * mat["Rs"]), 1)
    as_min_mm2_m = round(0.001 * 1000.0 * h0_mm, 1)
    as_long_req = max(as_long_mm2_m, as_min_mm2_m)
    as_trans_req = max(round((M_trans_kNm_m * 1e6) / (0.9 * h0_mm * mat["Rs"]), 1), as_min_mm2_m)

    def _pick_mesh(as_r: float) -> str:
        for d in (12, 14, 16, 18):
            for s in (200, 150, 120, 100):
                area = (1000.0 / s) * get_rebar_area_mm2(d, 1)
                if area >= as_r:
                    return f"Ø{d}a{s}"
        return "Ø18a100"

    ok = p_std <= R_allow + 1e-3
    return {
        "L_comb_m": round(L_comb, 2),
        "B_comb_m": round(B_comb, 2),
        "H_comb_m": round(footing_H_m, 2),
        "p_std_kPa": p_std,
        "R_net_kPa": round(R_allow, 1),
        "M_neg_between_cols_kNm": M_neg_kNm,
        "M_trans_wing_kNm_m": M_trans_kNm_m,
        "top_long_rebar": _pick_mesh(as_long_req),
        "bot_trans_rebar": _pick_mesh(as_trans_req),
        "overall_status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "note": f"Móng hợp khối {L_comb:.2f}×{B_comb:.2f}×H{footing_H_m:.2f}m: p={p_std}/{R_allow:.1f} kPa, Thép trên dọc {_pick_mesh(as_long_req)}, Thép đáy ngang {_pick_mesh(as_trans_req)}.",
    }


# ==============================================================================
# 3. KIỂM TRA LỰC CẮT LÕI NÚT KHUNG & CỘT KHỎE - DẦM YẾU DCM THEO THÉP THỰC TẾ
# ==============================================================================
def check_beam_column_joint_dcm_actual(
    info: ProjectInfo,
    results: ProjectResults,
    gamma_rd: float = 1.20,
) -> Dict[str, Any]:
    """
    Kiểm tra trực tiếp từ chính số thanh thép ĐÃ BỐ TRÍ (kể cả thép người dùng chọn ở Bước 4) cho nút khung điển hình:
    1) Cột khỏe - Dầm yếu (TCVN 9386:2012 §4.4.2.3): ΣM_Rc >= 1.3 * ΣM_Rb.
    2) Lực cắt ngang lõi nút khung (TCVN 9386:2012 §5.5.3.3): V_jhd = γ_Rd * (As_top + As_bot) * f_yd - V_c <= V_j,max.
    3) Kiểm tra bước đai đầu cột/đầu dầm khóa cấu tạo DCM (<= 100 mm).
    """
    if not results.beam_results or not results.column_results:
        return {"checked": False, "rows": [], "all_ok": True, "summary": "Chưa đủ dữ liệu Dầm & Cột Bước 4."}

    mat = _get_mat_params(info.materials.concrete_grade, info.materials.main_rebar_grade, info.materials.stirrup_rebar_grade)
    Rb, Rs, Rsw, xi_R = mat["Rb"], mat["Rs"], mat["Rsw"], mat["xi_R"]

    # Lấy cột điển hình chịu lực lớn nhất & dầm lớn nhất trên từng tầng để kiểm tra nút khung đại diện
    rows: List[Dict[str, Any]] = []
    all_ok = True
    story_names = [s.name for s in (info.stories or [])]
    for st in story_names:
        st_beams = [b for b in results.beam_results if str(b.get("story_name", "")) == st]
        st_cols = [c for c in results.column_results if str(c.get("story_name", "")) == st]
        if not st_beams or not st_cols:
            continue
        bm = max(st_beams, key=lambda x: float((x.get("top_left") or {}).get("As_prov_mm2", 0.0) or 0.0))
        col = max(st_cols, key=lambda x: float(x.get("As_total_prov_mm2", 0.0) or 0.0))

        # Khả năng chịu uốn thực tế của Dầm (gối trên + dưới)
        b_b = float(bm.get("b_mm", 200) or 200)
        h_b = float(bm.get("h_mm", 400) or 400)
        h0_b = float((bm.get("top_left") or {}).get("h0_eff_mm", 0.0) or (h_b - 42.0))
        as_b_top = float((bm.get("top_left") or {}).get("As_prov_mm2", 400.0) or 400.0)
        as_b_bot = float((bm.get("bot_mid") or {}).get("As_prov_mm2", 400.0) or 400.0)
        m_rb_neg, _, _ = _calc_flexural_capacity_kNm(as_b_top, b_b, h0_b, Rb, Rs, xi_R)
        m_rb_pos, _, _ = _calc_flexural_capacity_kNm(as_b_bot, b_b, h0_b, Rb, Rs, xi_R)
        sum_mrb = round(m_rb_neg + m_rb_pos, 2)  # Nút giữa 2 dầm 2 phía ngược chiều khi động đất

        # Khả năng chịu uốn thực tế của Cột (trên + dưới nút, xét đóng góp lực nén N_Ed thực tế)
        b_c = float(col.get("b_mm", 200) or 200)
        h_c = float(col.get("h_mm", 300) or 300)
        h0_c = float(col.get("h0_eff_mm", 0.0) or (h_c - 40.0))
        as_c_tot = float(col.get("As_total_prov_mm2", 800.0) or 800.0)
        n_ed_kN = max(0.0, float(col.get("N_design_kN", 0.0) or 0.0))
        # M_Rc xấp xỉ thiên về an toàn (bê tông nén + cốt thép đối xứng)
        x_c = min(xi_R * h0_c, (n_ed_kN * 1000.0) / max(Rb * b_c, 1.0))
        m_rc_one = (Rb * b_c * x_c * (h0_c - 0.5 * x_c) + Rs * (0.5 * as_c_tot) * (h0_c - 40.0)) / 1e6
        sum_mrc = round(2.0 * m_rc_one, 2)  # Cột trên + cột dưới nút
        scwb_ratio = round(sum_mrc / max(sum_mrb, 1.0), 2)
        scwb_ok = scwb_ratio >= 1.30 - 1e-6

        # Lực cắt ngang lõi nút khung V_jhd vs giới hạn nén chéo bê tông lõi nút (0.25 * Rb * bj * hj)
        H_col_m = max(2.6, float(col.get("height_m", 3.4) or 3.4))
        v_col_kN = sum_mrb / H_col_m
        v_jhd_kN = round(max(0.0, gamma_rd * (as_b_top + as_b_bot) * Rs / 1000.0 - v_col_kN), 1)
        b_j = min(b_c, b_b + 0.5 * h_c)
        v_jmax_kN = round(0.25 * Rb * b_j * h_c / 1000.0, 1)
        joint_shear_ok = v_jhd_kN <= v_jmax_kN + 1e-3

        # Kiểm tra bước đai đầu cột khóa cấu tạo DCM (<= 100mm)
        s_sup_col = int(col.get("stirrup_s_sup_mm", 100) or 100)
        dcm_hoop_ok = s_sup_col <= 100

        row_ok = scwb_ok and joint_shear_ok and dcm_hoop_ok
        if not row_ok:
            all_ok = False
        rows.append(
            {
                "Tầng": st,
                "Nút đại diện": f"{col.get('col_id')} ↔ {bm.get('beam_id')}",
                "ΣM_Rc / ΣM_Rb": f"{sum_mrc:.1f} / {sum_mrb:.1f} (tỷ số {scwb_ratio:.2f} ≥ 1.30)",
                "Cột khỏe-Dầm yếu": "✅ Đạt" if scwb_ok else "❌ Cần tăng thép/tiết diện cột",
                "V_jhd / V_j,max (kN)": f"{v_jhd_kN:.1f} / {v_jmax_kN:.1f}",
                "Cắt lõi nút": "✅ Đạt" if joint_shear_ok else "❌ Nén vỡ lõi nút — tăng cột",
                "Đai khóa DCM": "✅ ≤a100" if dcm_hoop_ok else f"⚠️ Đai đầu cột a{s_sup_col}>100",
                "Kết luận": "✅ ĐẠT" if row_ok else "⚠️ CẦN XỬ LÝ",
            }
        )

    return {
        "checked": True,
        "rows": rows,
        "all_ok": all_ok,
        "summary": (
            f"✅ Đạt kiểm tra nút khung DCM trên {len(rows)}/{len(rows)} tầng theo thép thực tế Bước 4."
            if all_ok
            else "⚠️ Có tầng chưa đạt tỷ số Cột khỏe–Dầm yếu (≥ 1.30) hoặc lực cắt lõi nút — xem bảng chi tiết."
        ),
    }


# ==============================================================================
# 4. VÕNG DÀI HẠN BAN CÔNG CÔNG-XÔN & THÉP GIA CƯỜNG LỖ MỞ SÀN
# ==============================================================================
def check_cantilever_long_term_deflection(
    cantilever_L_m: float,
    slab_h_mm: int,
    q_sls_total_kN_m2: float,
    q_sls_long_kN_m2: float,
    top_rebar_diam_mm: int = 10,
    top_rebar_spacing_mm: int = 120,
    concrete_grade: str = "B25",
    rebar_grade: str = "CB400-V",
    edge_beam_torsion_rot_rad: float = 0.0004,
) -> Dict[str, Any]:
    """
    Kiểm tra võng dài hạn bản ban công công-xôn theo TCVN 5574:2018 §8.2.3:
    - Kể đến nứt bê tông, hệ số từ biến dài hạn φ_b,cr ≈ 2.2 (giảm Eb1 = Eb / (1 + φ_b,cr)),
      và độ xoay gối dầm biên (f_rot = θ_beam * L_c).
    - Giới hạn võng ban công: [f] = (2 * L_c) / 200 = L_c / 100 (hoặc khắt khe hơn L_c / 150 khi có cửa kính).
    """
    L_c = max(0.3, float(cantilever_L_m))
    L_mm = L_c * 1000.0
    h = max(100.0, float(slab_h_mm))
    conc = get_concrete(concrete_grade)
    reb = get_rebar(rebar_grade)
    Eb = float(conc.Eb)
    Es = float(reb.Es)
    Rbt_ser = float(conc.Rbt) * 1.5

    as_top = (1000.0 / max(50, int(top_rebar_spacing_mm))) * get_rebar_area_mm2(int(top_rebar_diam_mm), 1)
    h0 = max(60.0, h - 20.0 - 0.5 * top_rebar_diam_mm)
    m_tot_kNm = 0.5 * float(q_sls_total_kN_m2) * (L_c ** 2)
    m_long_kNm = 0.5 * float(q_sls_long_kN_m2) * (L_c ** 2)

    I_gross = 1000.0 * (h ** 3) / 12.0
    W_pl = 1.3 * (1000.0 * (h ** 2) / 6.0)
    M_crc_kNm = Rbt_ser * W_pl / 1e6

    # Độ cứng ngắn hạn & dài hạn (xét từ biến φ_b,cr = 2.2)
    alpha_short = Es / max(0.85 * Eb, 1.0)
    alpha_long = Es / max(Eb / 3.2, 1.0)

    def _eff_D(m_kNm: float, alpha_e: float, eb_eff: float) -> float:
        if m_kNm <= M_crc_kNm:
            return 0.85 * eb_eff * I_gross
        rho = as_top / (1000.0 * h0)
        k_n = math.sqrt((alpha_e * rho) ** 2 + 2.0 * alpha_e * rho) - alpha_e * rho
        I_cr = 1000.0 * ((k_n * h0) ** 3) / 3.0 + alpha_e * as_top * ((h0 - k_n * h0) ** 2)
        ratio = min(1.0, (M_crc_kNm / max(m_kNm, 1e-6)) ** 3)
        I_eff = min(I_gross, ratio * I_gross + (1.0 - ratio) * I_cr)
        return eb_eff * I_eff

    D_short = _eff_D(m_tot_kNm, alpha_short, 0.85 * Eb)
    D_long = _eff_D(m_long_kNm, alpha_long, Eb / 3.2)

    # Võng công-xôn f = q * L^4 / (8 * D)
    f_short_mm = (max(0.0, q_sls_total_kN_m2 - q_sls_long_kN_m2) * (L_mm ** 4) / 1000.0) / (8.0 * max(D_short, 1.0))
    f_long_mm = (q_sls_long_kN_m2 * (L_mm ** 4) / 1000.0) / (8.0 * max(D_long, 1.0))
    f_rot_mm = float(edge_beam_torsion_rot_rad) * L_mm
    f_total_mm = round(f_short_mm + f_long_mm + f_rot_mm, 2)
    f_allow_mm = round(L_mm / 150.0, 2)  # Khống chế chặt chống nứt tường/lan can kính ban công

    ok = f_total_mm <= f_allow_mm + 1e-6
    return {
        "cantilever_L_m": L_c,
        "slab_h_mm": int(slab_h_mm),
        "M_sls_total_kNm_m": round(m_tot_kNm, 2),
        "M_crc_kNm_m": round(M_crc_kNm, 2),
        "cracked": m_tot_kNm > M_crc_kNm,
        "f_short_mm": round(f_short_mm, 2),
        "f_long_creep_mm": round(f_long_mm, 2),
        "f_beam_rot_mm": round(f_rot_mm, 2),
        "f_total_mm": f_total_mm,
        "f_allow_mm": f_allow_mm,
        "ok": ok,
        "note": (
            f"Võng dài hạn ban công L={L_c:.2f}m: f={f_total_mm:.2f}mm ≤ [f]={f_allow_mm:.2f}mm (ĐẠT)."
            if ok
            else f"Võng dài hạn ban công f={f_total_mm:.2f}mm > [f]={f_allow_mm:.2f}mm — tăng dày bản ban công lên {int(slab_h_mm)+20}mm hoặc tăng thép mũ."
        ),
    }


def design_slab_opening_trimmer_rebar(
    opening_lx_m: float,
    opening_ly_m: float,
    slab_bot_diam_mm: int = 10,
    slab_bot_spacing_mm: int = 150,
    slab_top_diam_mm: int = 10,
    slab_top_spacing_mm: int = 150,
) -> Dict[str, Any]:
    """
    Tính cốt thép gia cường xung quanh lỗ mở sàn (cầu thang/giếng trời/hộp gen) theo quy tắc bù 100% diện tích thép bị cắt đứt:
    - Mỗi mép song song phương X phải bù >= 50% tổng diện tích thép phương X bị cắt qua chiều rộng opening_ly_m (tối thiểu 2Ø12 mỗi lớp).
    - Mỗi góc lỗ mở bố trí thêm 2 thanh chéo góc 45° dài >= 1.2m (tối thiểu 2Ø12).
    """
    as_bot_m = (1000.0 / max(50, int(slab_bot_spacing_mm))) * get_rebar_area_mm2(int(slab_bot_diam_mm), 1)
    as_top_m = (1000.0 / max(50, int(slab_top_spacing_mm))) * get_rebar_area_mm2(int(slab_top_diam_mm), 1)

    as_cut_x_bot = as_bot_m * max(0.2, float(opening_ly_m))
    as_cut_y_bot = as_bot_m * max(0.2, float(opening_lx_m))
    as_cut_x_top = as_top_m * max(0.2, float(opening_ly_m))
    as_cut_y_top = as_top_m * max(0.2, float(opening_lx_m))

    def _pick_edge_bars(as_each_side: float) -> str:
        need = max(as_each_side, get_rebar_area_mm2(12, 2))
        for d in (12, 14, 16, 18):
            for n in (2, 3, 4):
                if get_rebar_area_mm2(d, n) >= need:
                    return f"{n}Ø{d}"
        return "4Ø18"

    edge_x_bot = _pick_edge_bars(0.5 * as_cut_x_bot)
    edge_y_bot = _pick_edge_bars(0.5 * as_cut_y_bot)
    edge_x_top = _pick_edge_bars(0.5 * as_cut_x_top)
    edge_y_top = _pick_edge_bars(0.5 * as_cut_y_top)

    return {
        "opening_size_m": f"{opening_lx_m:.2f} × {opening_ly_m:.2f} m",
        "As_cut_X_bot_mm2": round(as_cut_x_bot, 1),
        "As_cut_Y_bot_mm2": round(as_cut_y_bot, 1),
        "trimmer_edge_X_bot": edge_x_bot,
        "trimmer_edge_X_top": edge_x_top,
        "trimmer_edge_Y_bot": edge_y_bot,
        "trimmer_edge_Y_top": edge_y_top,
        "corner_diag_45": "2Ø12 (L=1200mm mỗi góc, 2 lớp trên/dưới)",
        "anchor_extension_mm": 600,
        "note": f"Mỗi mép lỗ mở gia cường dưới {edge_x_bot}/{edge_y_bot}, trên {edge_x_top}/{edge_y_top}, kéo neo quá mép lỗ ≥ 600mm + chéo góc 45° 2Ø12.",
    }
