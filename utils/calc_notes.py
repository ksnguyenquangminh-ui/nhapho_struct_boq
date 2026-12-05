"""Sinh thuyết minh tính toán chi tiết chuẩn thẩm tra kèm bảng giải thích ký hiệu & ý nghĩa thông số."""

import math
from typing import Any, Dict, List

from config.load_standards import (
    IMPORTANCE_FACTORS,
    WIND_CONVERSION_20Y_TO_10Y,
    WIND_GAMMA_F,
    WIND_ZONES_W0_DAN_M2,
)
from config.materials import calc_alpha_R, calc_xi_R, get_concrete, get_rebar
from core.analysis.beam_analysis import FrameAnalysisBundle
from core.loads.dead_live_load import SlabLayer, calc_slab_loads
from core.loads.wind_load import StoryWindLoad
from models.project_model import ProjectInfo


def build_preliminary_glossary_memo() -> str:
    """Giải thích các ký hiệu & thông số dùng trong bước Chọn sơ bộ kích thước kết cấu."""
    lines = [
        "**Giải thích ký hiệu & ý nghĩa thông số (Chọn sơ bộ tiết diện):**",
        "- $h_s$ (mm): Chiều dày bản sàn BTCT; $l_1, l_2$ (m): Nhịp cạnh ngắn và cạnh dài của ô sàn; $r = l_2 / l_1$: Tỷ số cạnh xác định sàn làm việc 2 phương ($r \\le 2$) hay 1 phương ($r > 2$).",
        "- $D, m$: Hệ số tải trọng và hệ số kinh nghiệm khống chế độ võng bản sàn (nhà ở $D = 1.0$; sàn 2 phương $m = 40 \\div 45$, sàn 1 phương $m = 30 \\div 35$).",
        "- $L_x, L_y$ (m): Nhịp lớn nhất của dầm khung chính (phương X) và dầm khung dọc/phụ (phương Y); $b, h$ (mm): Bề rộng và chiều cao tiết diện dầm hoặc cột.",
        "- $N_{tc}, N_{tt}$ (kN): Tổng lực nén tiêu chuẩn và lực nén tính toán tại chân cột bất lợi nhất; $R_b$ (MPa): Cường độ chịu nén tính toán của bê tông; $k$: Hệ số kể đến ảnh hưởng lệch tâm và hàm lượng cốt thép cột ($1.15 \\div 1.65$).",
        "- $A_c$ (mm²): Diện tích tiết diện ngang cột; $l_0 / b$: Độ mảnh sơ bộ kiểm soát ổn định uốn dọc cột; $N / (R_b b h)$: Hệ số nén dọc (nên $\\le 0.65$ để cột làm việc dẻo, không vỡ giòn).",
        "- $P_{tk}$ (kN): Sức chịu tải thiết kế của 1 cọc ép; $R_0$ (kPa): Cường độ tiêu chuẩn của đất nền; $D_f$ (m): Chiều sâu chôn móng; $\\gamma_{tb}$ (kN/m³): Trọng lượng riêng trung bình đất và bê tông trên đáy móng ($\\approx 20\\text{ kN/m}^3$).",
    ]
    return "\n".join(lines)


def build_column_k_factor_memo(k_val: float = 1.25) -> str:
    """Thuyết minh bản chất, bảng hướng dẫn chọn và căn cứ tiêu chuẩn của hệ số lệch tâm sơ bộ cột k."""
    nu_equiv = round(1.0 / max(k_val, 0.1), 2)
    if k_val < 1.20:
        cur_comment = f"Đang chọn $k = {k_val:.2f}$ ($\\nu \\approx {nu_equiv}$): Phù hợp **cột giữa** chịu nén là chủ yếu, nhịp 2 bên gần đối xứng."
    elif k_val <= 1.35:
        cur_comment = f"Đang chọn $k = {k_val:.2f}$ ($\\nu \\approx {nu_equiv}$): Phù hợp **cột biên nhà phố thông thường** (lệch tâm 1 phương, gió trung bình)."
    elif k_val <= 1.50:
        cur_comment = f"Đang chọn $k = {k_val:.2f}$ ($\\nu \\approx {nu_equiv}$): Phù hợp **cột góc / nhà phố mảnh ($H/B > 3$)** chịu lệch tâm xiên 2 phương hoặc tải gió lớn."
    else:
        cur_comment = f"Đang chọn $k = {k_val:.2f}$ ($\\nu \\approx {nu_equiv} \\le 0.65$): Đáp ứng chặt **tỷ số nén dọc kháng chấn cấp DCM** ngay từ bước sơ bộ."

    lines = [
        "**Thuyết minh Hệ số lệch tâm sơ bộ cột $k$, Cách chọn & Căn cứ tiêu chuẩn:**",
        "1. **Công thức & Bản chất cơ học:** $A_{c,\\text{yc}} = \\frac{k \\cdot N_{tt}}{R_b}$. "
        "Ở bước chọn sơ bộ, lực nén $N_{tt}$ được tính từ diện truyền tải nhưng **chưa có mô men uốn $M$** từ khung FEM. "
        "Hệ số $k > 1$ được đưa vào để dự phòng ứng suất do mô men lệch tâm (tải đứng lệch nhịp + tải gió), hiệu ứng uốn dọc ($\\eta$), đồng thời giữ hàm lượng cốt thép cột trong vùng kinh tế ($\\mu \\approx 0.8\\% - 2.0\\%$).",
        "2. **Căn cứ tiêu chuẩn & Tài liệu kỹ thuật trích dẫn:**",
        "   - *TCVN 5574:2018 (Mục 8.1.2.4 & Bảng 32):* Quy định nguyên tắc kiểm tra cuối cùng cho cột chịu nén lệch tâm (độ lệch tâm ngẫu nhiên $e_a$, hệ số uốn dọc $\\eta$, độ mảnh $l_0/b$ và hàm lượng thép tối thiểu). Lưu ý: Tiêu chuẩn không ấn định một hệ số $k$ cố định cho bước chọn sơ bộ.",
        "   - *TCVN 9386:2012 (cập nhật TCVN 9386-1:2025, Mục 5.4.3.2.1(3)P & 5.5.3.2.1(3)P):* Khống chế tỷ số lực dọc quy đổi $\\nu_d = \\frac{N_{Ed}}{A_c f_{cd}} \\le 0.65$ (cấp dẻo trung bình DCM, tương ứng $k \\approx 1/0.65 \\approx 1.54$) và $\\le 0.55$ (cấp dẻo cao DCH, tương ứng $k \\approx 1.82$) để tránh phá hoại nén vỡ giòn bê tông.",
        "   - *Sổ tay & Giáo trình Kết cấu BTCT Việt Nam (GS.TS. Nguyễn Đình Cống — Tính toán tiết diện cột BTCT):* Đề xuất công thức thực hành $A_c = \\frac{k \\cdot N_{tt}}{R_b}$ với dải chọn $k = 1.15 - 1.50$ tùy vị trí cột trên mặt bằng.",
        "3. **Hướng dẫn chọn nhanh giá trị $k$ theo vị trí cột & điều kiện công trình:**",
        "   - *Cột giữa (nén đúng tâm là chủ yếu, nhịp dầm hai bên cân bằng):* Chọn $k = 1.15 - 1.20$.",
        "   - *Cột biên (nhà phố 1 nhịp mặt tiền, lệch tâm 1 phương):* Chọn $k = 1.25 - 1.35$ *(mặc định khuyến nghị: $1.25$)*. ",
        "   - *Cột góc, nhà mặt tiền hẹp nhiều tầng ($H/B > 3$) hoặc vùng gió mạnh (III–IV):* Chọn $k = 1.35 - 1.50$.",
        "   - *Công trình yêu cầu kiểm soát độ dẻo kháng chấn (DCM — TCVN 9386):* Chọn $k = 1.55 - 1.65$ (tương ứng $\\nu \\le 0.65$).",
        f"4. **Đánh giá mức $k$ đang áp dụng:** {cur_comment}",
    ]
    return "\n".join(lines)


def build_load_calc_memo(
    info: ProjectInfo,
    layers: List[SlabLayer],
    wind_rows: List[StoryWindLoad],
    wind_dir: str = "Y",
) -> str:
    """Thuyết minh tính toán tĩnh tải sàn, hoạt tải, tải đặc biệt và tải trọng gió (TCVN 2737:2023)."""
    hs = info.preliminary.slab_h_mm
    slab_sum = calc_slab_loads(hs, "A1_PHONG_O", layers, 0.0)
    w0_daN = WIND_ZONES_W0_DAN_M2[info.wind_zone]
    w0_kN = w0_daN / 100.0
    w3s_10 = round(w0_kN * WIND_CONVERSION_20Y_TO_10Y, 4)
    gamma_n = IMPORTANCE_FACTORS.get(info.importance_class, 1.0)
    gf_cfg = float(getattr(info, "wind_gf", 0.85))
    parapet_cfg = float(getattr(info, "parapet_height_m", 1.0))
    rail_cfg = float(getattr(info, "balcony_railing_kN_m", 0.0))
    use_psi_n = bool(getattr(info, "use_live_load_reduction", False))
    total_v_d = round(sum(r.force_d_kN for r in wind_rows), 1) if wind_rows else 0.0
    total_v_k = round(sum(r.force_k_kN for r in wind_rows), 1) if wind_rows else 0.0

    layer_lines = [
        f"   - *{l.name}:* $g_k = {l.thickness_mm / 1000:.3f} \\times {l.unit_weight_kN_m3} = {l.gk_kN_m2:.3f}\\text{{ kN/m}}^2$; "
        f"$g_d = {l.gamma_f} \\times {l.gk_kN_m2:.3f} = {l.gd_kN_m2:.3f}\\text{{ kN/m}}^2$."
        for l in layers
    ]

    extra_load_notes: List[str] = []
    if rail_cfg > 0.0:
        extra_load_notes.append(
            f"   - *Tải lan can / tường hoa đầu ban công:* $g_{{k,\\text{{lc}}}} = {rail_cfg:.2f}\\text{{ kN/m}}$ "
            f"($g_{{d,\\text{{lc}}}} = {rail_cfg * 1.1:.2f}\\text{{ kN/m}}$)."
        )
    if getattr(info, "stairwell", None) is not None and info.stairwell.enabled:
        sw = info.stairwell
        extra_load_notes.append(
            f"   - *Ô cầu thang bộ:* Ô lưới ({sw.bay_ix},{sw.bay_iy}), phương vế **{sw.span_direction}**, "
            f"bản thang dày $h_s = {sw.waist_mm}\\text{{ mm}}$, {sw.num_steps} bậc (mặt bậc {sw.tread_mm:.0f} mm), "
            f"áp dụng từ tầng {sw.start_story_index + 1} đến tầng {sw.end_story_index + 1}."
        )
    if getattr(info, "special_loads", None):
        sp_desc = "; ".join(
            f"{sp.name} (T{sp.story_index + 1} ô {sp.bay_key}: $g_k={sp.gk_kN:.1f}$, $q_k={sp.qk_kN:.1f}\\text{{ kN}}$)"
            for sp in info.special_loads
        )
        extra_load_notes.append(f"   - *Tải trọng đặc biệt ({len(info.special_loads)} mục):* {sp_desc}.")
    n_pw = sum(len(s.slab_partition_walls) for s in info.stories)
    if n_pw > 0:
        extra_load_notes.append(
            f"   - *Tường ngăn xây trực tiếp trên bản sàn:* Tổng **{n_pw} đoạn**, quy đổi bảo toàn tổng trọng lượng $\\sum g_w L_w / A_{{\\text{{ô}}}}$."
        )
    psi_text = (
        "Đang **BẬT** hệ số giảm hoạt tải theo số tầng $\\psi_n$ (Điều 8.3.3 — TCVN 2737:2023) cho Cột & Móng."
        if use_psi_n
        else "Đang **TẮT** giảm hoạt tải ($\\psi_n = 1.0$, thiên về an toàn)."
    )

    from core.loads.wind_load import resolve_neighbor_heights_m

    sample_wind_line = ""
    shield_wind_line = ""
    _side_exp_m = str(getattr(info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
    _hl_m, _hr_m = resolve_neighbor_heights_m(info)
    if wind_dir.upper() == "X" and _side_exp_m != "Độc lập (không che chắn)" and (_hl_m > 0.0 or _hr_m > 0.0):
        shield_wind_line = (
            f"   - *Bối cảnh che chắn gió hông (Phương X):* **{_side_exp_m}** "
            f"(nhà kế bên Trái $H_{{\\text{{trái}}}} = {_hl_m:.1f}\\text{{ m}}$, nhà kế bên Phải $H_{{\\text{{phải}}}} = {_hr_m:.1f}\\text{{ m}}$; "
            "tự động lấy bao bất lợi nhất giữa chiều gió $+X$ và $-X$, phần vượt trên nhà bên vẫn chịu 100% gió)."
        )
    if wind_rows:
        rw = wind_rows[-1]
        b_face = float(
            getattr(rw, "effective_width_b_m", 0.0)
            or (info.grid.total_width_m if wind_dir.upper() == "Y" else info.grid.total_length_m)
        )
        wk_tot = round(float(rw.wk_windward_kN_m2) + float(rw.wk_leeward_kN_m2), 4)
        k_h_val = float(getattr(rw, "k_h", 0.0) or rw.k_ze)
        sample_wind_line = (
            f"   - *Thay số kiểm tra tại tầng cao nhất ({rw.story_name}, $z = {rw.elevation_m}\\text{{ m}}, z_e = {rw.ze_m}\\text{{ m}}$):* "
            f"$k(z_e) = {rw.k_ze:.4f}$, $k(h) = {k_h_val:.4f}$, $c_D = {rw.c_windward}$, $|c_E| = {abs(rw.c_leeward)}$ "
            f"$\\Rightarrow W_k = {w3s_10:.4f} \\times ({rw.k_ze:.4f}\\times{rw.c_windward} + {k_h_val:.4f}\\times{abs(rw.c_leeward)}) \\times {gf_cfg:.2f} = {wk_tot:.3f}\\text{{ kN/m}}^2$; "
            f"$W_d = {WIND_GAMMA_F} \\times {gamma_n} \\times {wk_tot:.3f} = {rw.wd_total_kN_m2:.3f}\\text{{ kN/m}}^2$. "
            f"Lực gió tập trung: $F_d = W_d \\cdot B_{{\\text{{đón gió}}}} \\cdot H_{{\\text{{truyền}}}} = {rw.wd_total_kN_m2:.3f} \\times {b_face:.2f} \\times {rw.tributary_height_m:.2f} = {rw.force_d_kN:.1f}\\text{{ kN}}$."
        )

    lines = [
        "**Thuyết minh tính toán Tải trọng tác dụng (TCVN 2737:2023)**",
        f"1. **Tĩnh tải bản sàn điển hình ($h_s = {hs}\\text{{ mm}}$):** Công thức chung $g_k = \\delta \\cdot \\gamma$, $g_d = \\gamma_f \\cdot g_k$.",
        f"   - *Bản thân sàn BTCT:* $g_{{k,bt}} = {hs / 1000:.3f} \\times 25 = {slab_sum['self_gk']:.3f}\\text{{ kN/m}}^2$; "
        f"$g_{{d,bt}} = 1.1 \\times {slab_sum['self_gk']:.3f} = {slab_sum['self_gd']:.3f}\\text{{ kN/m}}^2$.",
        *layer_lines,
        f"   - **Tổng tĩnh tải sàn mặc định:** $g_k = \\sum g_{{k,i}} = {slab_sum['total_gk']:.2f}\\text{{ kN/m}}^2$; "
        f"$g_d = \\sum g_{{d,i}} = {slab_sum['total_gd']:.2f}\\text{{ kN/m}}^2$ (các ô có Preset riêng / tường ngăn / tải đặc biệt được tính riêng từng ô).",
        *extra_load_notes,
        f"2. **Hoạt tải sử dụng (Bảng 4 — TCVN 2737:2023):** Công thức $q_d = \\gamma_f \\cdot q_k$. "
        f"Phòng ở $q_k = 1.50\\text{{ kN/m}}^2$ ($\\gamma_f = 1.3 \\Rightarrow q_d = 1.95\\text{{ kN/m}}^2$); "
        f"Ban công / sân thượng $q_k = 2.00\\text{{ kN/m}}^2$ ($\\gamma_f = 1.3 \\Rightarrow q_d = 2.60\\text{{ kN/m}}^2$); "
        f"Cầu thang bộ $q_k = 3.00\\text{{ kN/m}}^2$ ($\\gamma_f = 1.3 \\Rightarrow q_d = 3.90\\text{{ kN/m}}^2$). {psi_text}",
        f"3. **Tải trọng gió tĩnh phương {wind_dir} (Điều 10 — TCVN 2737:2023):**",
        "   - Công thức: $W_{3s,10} = 0.852 \\cdot W_0$; $W_k(z) = W_{3s,10} \\cdot k(z_e) \\cdot (c_D + |c_E|) \\cdot G_f$; "
        "$W_d(z) = \\gamma_f \\cdot \\gamma_n \\cdot W_k(z)$.",
        f"   - Thông số đầu vào: Vùng gió **{info.wind_zone}** ($W_0 = {w0_daN:.0f}\\text{{ daN/m}}^2 = {w0_kN:.2f}\\text{{ kN/m}}^2 "
        f"\\Rightarrow W_{{3s,10}} = {w3s_10:.4f}\\text{{ kN/m}}^2$), dạng địa hình **{info.terrain_category}**, "
        f"$G_f = {gf_cfg:.2f}$, chiều cao tường chắn mái $h_{{\\text{{mái}}}} = {parapet_cfg:.2f}\\text{{ m}}$, "
        f"$\\gamma_f = {WIND_GAMMA_F}$, $\\gamma_n = {gamma_n}$.",
        *([shield_wind_line] if shield_wind_line else []),
        *([sample_wind_line] if sample_wind_line else []),
        f"   - **Tổng lực cắt đáy do gió phương {wind_dir}:** $V_k = {total_v_k:.1f}\\text{{ kN}}$; $V_d = {total_v_d:.1f}\\text{{ kN}}$.",
        "**Giải thích ký hiệu & ý nghĩa thông số:**",
        "- $\\delta$ (m), $\\gamma$ (kN/m³): Chiều dày và trọng lượng riêng của từng lớp vật liệu cấu tạo sàn; $\\gamma_f$: Hệ số độ tin cậy về tải trọng (kể đến sai lệch vượt tải bất lợi).",
        "- $g_k, g_d$ (kN/m²): Tĩnh tải tiêu chuẩn (dùng kiểm tra võng/lún) và tĩnh tải tính toán (dùng tính cường độ cốt thép); $q_k, q_d$ (kN/m²): Hoạt tải tiêu chuẩn và hoạt tải tính toán theo công năng phòng.",
        "- $\\psi_n$: Hệ số giảm hoạt tải theo số tầng $n$ cho cột và móng (Điều 8.3.3 — TCVN 2737:2023).",
        "- $W_0$ (daN/m² hoặc kN/m²): Áp lực gió cơ sở chu kỳ lặp 20 năm; $W_{3s,10}$: Áp lực gió 3 giây quy đổi chu kỳ lặp 10 năm theo TCVN 2737:2023.",
        "- $z, z_e$ (m): Cao độ sàn tầng và độ cao tương đương xét gió; $k(z_e)$: Hệ số kể đến sự thay đổi áp lực gió theo độ cao và dạng địa hình (A trống trải đến C đô thị).",
        "- $c_D, c_E$: Hệ số khí động mặt đón gió (đẩy, $+0.8$) và mặt khuất gió (hút, $-0.5$ hoặc $-0.6$); $G_f$: Hệ số hiệu ứng giật; $\\gamma_n$: Hệ số tầm quan trọng công trình.",
        "- $W_k, W_d$ (kN/m²): Áp lực gió tiêu chuẩn và tính toán trên mặt đứng; $F_d$ (kN): Lực gió tập trung quy về cao trình sàn tầng; $V_k, V_d$ (kN): Tổng lực cắt ngang tại chân công trình do gió.",
    ]
    return "\n".join(lines)


def build_frame_calc_memo(
    info: ProjectInfo,
    bundle: FrameAnalysisBundle,
    full_building: Any | None = None,
    combo_code: str = "ULS-1",
    beam_id: str | None = None,
    col_id: str | None = None,
    col_combo_code: str | None = None,
) -> str:
    """Thuyết minh Phân tích Nội lực chuẩn Thẩm tra đầy đủ (công thức FEM, thay số tính tay Dầm/Cột/Nút & Audit 6 lớp)."""
    from core.analysis.fem_audit_report import build_comprehensive_analysis_memo

    return build_comprehensive_analysis_memo(
        info=info,
        bundle=bundle,
        full_building=full_building,
        combo_code=combo_code,
        beam_id=beam_id,
        col_id=col_id,
        col_combo_code=col_combo_code,
    )



def build_slab_calc_memo(info: ProjectInfo, r: Dict[str, Any]) -> str:
    """Thuyết minh tính toán cốt thép bản sàn có công thức, thay số và giải thích ký hiệu (TCVN 5574:2018)."""
    conc = get_concrete(info.materials.concrete_grade)
    rebar = get_rebar(info.materials.slab_rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)
    f = r["forces"]
    bs, ts = r["bot_short"], r["top_short"]

    def _slab_step(name: str, sec: Dict[str, Any]) -> str:
        h0 = float(sec["h0_mm"])
        m_val = float(sec["moment_kNm_m"])
        am = float(sec["alpha_m"])
        as_min = round(0.001 * 1000.0 * h0, 1)
        xi = round(1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * min(am, 0.5))), 4) if am > 0 else 0.0
        return (
            f"   - *{name} ($M = {m_val:.3f}\\text{{ kN·m/m}}$, $h_0 = {h0:.0f}\\text{{ mm}}$):* "
            f"$\\alpha_m = \\frac{{{m_val:.3f} \\times 10^6}}{{{conc.Rb} \\times 1000 \\times {h0:.0f}^2}} = {am:.4f} \\le \\alpha_R = {alpha_r}$ "
            f"$\\Rightarrow \\xi = 1 - \\sqrt{{1 - 2\\alpha_m}} = {xi:.4f}$; "
            f"$A_{{s,tt}} = \\frac{{\\xi R_b b h_0}}{{R_s}} = \\frac{{{xi:.4f} \\times {conc.Rb} \\times 1000 \\times {h0:.0f}}}{{{rebar.Rs}}} = {sec['As_calc_mm2_m']:.1f}\\text{{ mm}}^2/\\text{{m}}$. "
            f"So sánh $A_{{s,\\min}} = 0.1\\% \\cdot b h_0 = {as_min:.1f}\\text{{ mm}}^2/\\text{{m}}$ "
            f"$\\Rightarrow A_{{s,yc}} = {sec['As_req_mm2_m']:.1f}\\text{{ mm}}^2/\\text{{m}}$ "
            f"$\\Rightarrow$ Chọn **{sec['label']}** ($A_{{s,bt}} = {sec['As_prov_mm2_m']:.1f}\\text{{ mm}}^2/\\text{{m}}$)."
        )

    lines = [
        f"**Thuyết minh tính Ô sàn `{r['panel_id']}` — {r['story_name']} ({r['slab_type']})**",
        f"1. **Hình học & Vật liệu:** Nhịp $L_x \\times L_y = {r['lx_m']:.2f} \\times {r['ly_m']:.2f}\\text{{ m}}$, tỷ số $r = l_2/l_1 = {f['aspect_ratio']}$, "
        f"dày $h_s = {r['thickness_mm']}\\text{{ mm}}$, sơ đồ liên kết `{r['edge_condition']}`. "
        f"Bê tông **{conc.name}** ($R_b = {conc.Rb}\\text{{ MPa}}, E_b = {conc.Eb:,.0f}\\text{{ MPa}}$), thép **{rebar.name}** ($R_s = {rebar.Rs}\\text{{ MPa}}, \\alpha_R = {alpha_r}$).",
        f"2. **Tải trọng tác dụng ($\\gamma_n = {r.get('gamma_n', 1.0)}$):** Tiêu chuẩn $q_{{tc}} = {r['q_std_kN_m2']:.2f}\\text{{ kN/m}}^2$; Tính toán $q_{{tt}} = {r['q_design_kN_m2']:.2f}\\text{{ kN/m}}^2$.",
        f"3. **Nội lực trên dải bản rộng $b = 1000\\text{{ mm}}$:** "
        f"$M_{{1,\\text{{nhịp}}}} = {f['M1_span_kNm_m']:.3f}\\text{{ kN·m/m}}$, $M_{{2,\\text{{nhịp}}}} = {f['M2_span_kNm_m']:.3f}\\text{{ kN·m/m}}$, "
        f"$M_{{I,\\text{{gối}}}} = {f['MI_sup_kNm_m']:.3f}\\text{{ kN·m/m}}$, $M_{{II,\\text{{gối}}}} = {f['MII_sup_kNm_m']:.3f}\\text{{ kN·m/m}}$.",
        "4. **Tính cốt thép chịu uốn (TCVN 5574:2018, Mục 8.1.2):** Công thức $\\alpha_m = \\frac{M}{R_b b h_0^2}$, $\\xi = 1 - \\sqrt{1 - 2\\alpha_m}$, $A_s = \\frac{\\xi R_b b h_0}{R_s}$:",
        _slab_step("Lớp dưới phương ngắn l₁", bs),
        _slab_step("Thép mũ gối phương ngắn l₁", ts),
        f"   - *Phương dài l₂ (tương tự):* Lớp dưới chọn **{r['bot_long']['label']}** ($A_{{s,bt}} = {r['bot_long']['As_prov_mm2_m']:.1f}\\text{{ mm}}^2/\\text{{m}}$); "
        f"Thép mũ gối chọn **{r['top_long']['label']}** ($A_{{s,bt}} = {r['top_long']['As_prov_mm2_m']:.1f}\\text{{ mm}}^2/\\text{{m}}$).",
        f"5. **Kiểm tra TTGH2 — Võng theo độ cong §8.2.3 (TCVN 5574:2018 & TCVN 2737:2023) & Khe nứt $a_{{crc}}$ (§8.2.2):** "
        + (f"Độ cứng hiệu dụng $D_{{\\text{{eff}}}} = {float(r.get('D_eff_kNm2', 0.0)):.2f}\\text{{ kN·m}}^2$; " if float(r.get("D_eff_kNm2", 0.0) or 0.0) > 0.0 else "")
        + f"Võng dài hạn $f = {r['est_deflection_mm']}\\text{{ mm}} {'\\le' if r['deflection_ok'] else '>'} [f] = {r['allow_deflection_mm']}\\text{{ mm}}$; "
        f"Nứt dài hạn $a_{{crc,\\text{{dh}}}} = {float(r.get('a_crc_long_mm', 0.0)):.3f}\\text{{ mm}} {'\\le' if r.get('crack_ok', True) else '>'} {float(r.get('a_crc_allow_long_mm', 0.30)):.2f}\\text{{ mm}}$ "
        f"(ngắn hạn $a_{{crc,\\text{{nh}}}} = {float(r.get('a_crc_short_mm', 0.0)):.3f}\\text{{ mm}} \\le {float(r.get('a_crc_allow_short_mm', 0.40)):.2f}\\text{{ mm}}$, "
        f"$M_{{crc}} = {float(r.get('M_crc_kNm_m', 0.0)):.3f}\\text{{ kN·m/m}}$, vùng chi phối: {r.get('crack_governing_zone', 'Chưa nứt')}) "
        f"$\\Rightarrow$ Kết luận: **{r['overall_status']}**.",
        "**Giải thích ký hiệu & ý nghĩa thông số:**",
        "- $L_x, L_y$ (m): Kích thước 2 cạnh ô sàn; $l_1, l_2$ (m): Cạnh ngắn và cạnh dài; $r = l_2 / l_1$: Tỷ số cạnh (nếu $r \\le 2$ là sàn 2 phương chịu lực theo cả hai cạnh, nếu $r > 2$ là sàn 1 phương chịu lực chính theo cạnh ngắn).",
        "- $h_s$ (mm): Chiều dày toàn bộ bản sàn; $h_0 = h_s - a$ (mm): Chiều cao làm việc tính từ mép bê tông chịu nén đến trọng tâm lớp cốt thép chịu kéo; $b = 1000\\text{ mm}$: Bề rộng dải bản tính toán (1 mét dài).",
        "- $R_b, R_s$ (MPa): Cường độ chịu nén tính toán của bê tông và cường độ chịu kéo tính toán của cốt thép; $q_{tc}, q_{tt}$ (kN/m²): Tổng tải trọng tiêu chuẩn và tính toán trên sàn.",
        "- $M_1, M_2$ (kN·m/m): Mô men dương giữa nhịp theo phương ngắn $l_1$ và phương dài $l_2$ (bố trí thép lớp dưới); $M_I, M_{II}$ (kN·m/m): Mô men âm tại gối biên ngàm theo phương $l_1, l_2$ (bố trí thép mũ lớp trên).",
        "- $\\alpha_m, \\alpha_R$: Hệ số mô men không thứ nguyên và giá trị giới hạn cân bằng (điều kiện $\\alpha_m \\le \\alpha_R$ đảm bảo kết cấu phá hoại dẻo, không vỡ nén bê tông); $\\xi$: Chiều cao tương đối vùng bê tông chịu nén ($x / h_0$).",
        "- $A_{s,tt}, A_{s,\\min}, A_{s,yc}, A_{s,bt}$ (mm²/m): Diện tích cốt thép tính toán theo lực, tối thiểu cấu tạo ($0.1\\%$), yêu cầu ($\\max$ của hai giá trị trên) và diện tích bố trí thực tế trên 1 m rộng sàn.",
        "- $f, [f]$ (mm): Độ võng dài hạn ước tính của bản sàn (kể đến từ biến & nứt bê tông) và độ võng giới hạn cho phép theo Phụ lục G — TCVN 2737:2023.",
    ]
    return "\n".join(lines)


def build_beam_calc_memo(info: ProjectInfo, r: Dict[str, Any]) -> str:
    """Thuyết minh tính toán cốt thép dọc, đai chịu cắt & kiểm tra xoắn dầm kèm giải thích ký hiệu (TCVN 5574:2018)."""
    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)
    alpha_r = calc_alpha_R(r_main.name)
    b, h = r["b_mm"], r["h_mm"]
    h0 = h - 43
    as_min = round(0.001 * b * h0, 1)
    tl, bm, tr, sh = r["top_left"], r["bot_mid"], r["top_right"], r["shear"]

    def _flex_line(title: str, sec: Dict[str, Any]) -> str:
        m_val = float(sec["moment_kNm"])
        am = float(sec["alpha_m"])
        if am > alpha_r:
            return (
                f"   - *{title} ($M = {m_val:.2f}\\text{{ kN·m}}$):* "
                f"$\\alpha_m = \\frac{{{m_val:.2f} \\times 10^6}}{{{conc.Rb} \\times {b} \\times {h0}^2}} = {am:.4f} > \\alpha_R = {alpha_r}$ "
                f"$\\Rightarrow$ **KHÔNG ĐẠT** (cần tăng chiều cao $h$ tiết diện dầm)."
            )
        xi = round(1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * am)), 4) if m_val > 0.01 else 0.0
        return (
            f"   - *{title} ($M = {m_val:.2f}\\text{{ kN·m}}$):* "
            f"$\\alpha_m = \\frac{{{m_val:.2f} \\times 10^6}}{{{conc.Rb} \\times {b} \\times {h0}^2}} = {am:.4f} \\le \\alpha_R = {alpha_r}$ "
            f"$\\Rightarrow \\xi = 1 - \\sqrt{{1 - 2\\alpha_m}} = {xi:.4f}$; "
            f"$A_{{s,tt}} = \\frac{{{xi:.4f} \\times {conc.Rb} \\times {b} \\times {h0}}}{{{r_main.Rs}}} = {sec['As_calc_mm2']:.1f}\\text{{ mm}}^2$. "
            f"$A_{{s,yc}} = \\max({sec['As_calc_mm2']:.1f}, A_{{s,\\min}}={as_min}) = {sec['As_req_mm2']:.1f}\\text{{ mm}}^2$ "
            f"$\\Rightarrow$ Chọn **{sec['rebar_label']}** ($A_{{s,bt}} = {sec['As_prov_mm2']:.1f}\\text{{ mm}}^2$, $\\mu = {sec['mu_pct']}\\% \\in [0.1\\%, 2.5\\%]$)."
        )

    d_sw = int(sh["stirrup_diam_mm"])
    legs = int(sh["legs"])
    s_sup = int(sh["s_support_mm"])
    asw_mm2 = round(legs * math.pi * (d_sw ** 2) / 4.0, 1)
    q_sw_val = round((r_stir.Rsw * asw_mm2) / max(s_sup, 1), 1)
    q_sw_min = round(0.25 * conc.Rbt * b, 1)

    tor = r.get("torsion") if isinstance(r.get("torsion"), dict) else None
    has_tor = tor is not None and float(tor.get("T_max_kNm", 0.0) or 0.0) > 0.0
    tor_lines = (
        [
            "4. **Kiểm tra Xoắn & Cắt–Xoắn đồng thời (Mục 8.1.4 — TCVN 5574:2018):**",
            f"   - Mô-men xoắn tính toán $T_{{\\max}} = {tor['T_max_kNm']}\\text{{ kN·m}}$ "
            f"(ngưỡng nứt $T_{{crc}} = {tor['T_crack_kNm']}\\text{{ kN·m}}$, giới hạn nén vỡ $T_0 = 0.1 R_b b^2 h = {tor['T_limit_crush_kNm']}\\text{{ kN·m}}$).",
            f"   - Kiểm tra nén vỡ đồng thời: $T/T_0 + V/Q_0 = {tor['crush_ratio']} {'\\le' if tor['crush_ratio'] <= 1.0 else '>'} 1.0$. "
            f"Cốt dọc xoắn yêu cầu $A_{{sl,T}} = {tor['Asl_torsion_mm2']}\\text{{ mm}}^2$, thép giá sườn giữa **{tor.get('side_rebar_label') or 'Không yêu cầu'}**, "
            f"đai kín: **{tor.get('stirrup_label_combined') or sh['label']}** ({tor.get('note', '')}).",
            f"5. **Kết luận:** Dầm `{r['beam_id']}` — **{r['overall_status']}** (tuân thủ khoảng hở thông thủy Mục 10.3.8 & cắt–xoắn Mục 8.1.4 TCVN 5574:2018).",
        ]
        if has_tor
        else [
            f"4. **Kết luận:** Dầm `{r['beam_id']}` — **{r['overall_status']}** (tuân thủ khoảng hở thông thủy thanh thép Mục 10.3.8 TCVN 5574:2018)."
        ]
    )

    lines = [
        f"**Thuyết minh tính Dầm `{r['beam_id']}` — {r['story_name']} (Tiết diện $b \\times h = {b} \\times {h}\\text{{ mm}}$, Nhịp $L = {r['span_m']}\\text{{ m}}$)**",
        f"1. **Vật liệu & Hình học:** Bê tông **{conc.name}** ($R_b = {conc.Rb}\\text{{ MPa}}, R_{{bt}} = {conc.Rbt}\\text{{ MPa}}$), "
        f"thép dọc **{r_main.name}** ($R_s = {r_main.Rs}\\text{{ MPa}}, \\alpha_R = {alpha_r}$), thép đai **{r_stir.name}** ($R_{{sw}} = {r_stir.Rsw}\\text{{ MPa}}$). "
        f"Giả thiết $a = 25 + 8 + 10 = 43\\text{{ mm}} \\Rightarrow h_0 = {h} - 43 = {h0}\\text{{ mm}}$; $A_{{s,\\min}} = 0.001 b h_0 = {as_min}\\text{{ mm}}^2$.",
        "2. **Tính cốt thép dọc chịu uốn (TCVN 5574:2018, Mục 8.1.2):** Công thức $\\alpha_m = \\frac{M}{R_b b h_0^2}$, $\\xi = 1 - \\sqrt{1 - 2\\alpha_m}$, $A_s = \\frac{\\xi R_b b h_0}{R_s}$:",
        _flex_line("Gối trái (M⁻ căng trên)", tl),
        _flex_line("Giữa nhịp (M⁺ căng dưới)", bm),
        _flex_line("Gối phải (M⁻ căng trên)", tr),
        "3. **Tính cốt thép đai chịu cắt trên tiết diện nghiêng (TCVN 5574:2018, Mục 8.1.3.3):**",
        f"   - Lực cắt tính toán cực đại: $V_{{\\max}} = {sh['V_max_kN']}\\text{{ kN}}$.",
        f"   - *Kiểm tra nén vỡ dải bê tông:* $0.3 R_b b h_0 = 0.3 \\times {conc.Rb} \\times {b} \\times {h0} / 10^3 = {sh['Q_limit_crush_kN']}\\text{{ kN}} "
        f"{'\\ge' if sh['V_max_kN'] <= sh['Q_limit_crush_kN'] else '<'} V_{{\\max}}$ $\\Rightarrow$ **{'ĐẠT' if sh['V_max_kN'] <= sh['Q_limit_crush_kN'] else 'KHÔNG ĐẠT'}**.",
        f"   - *Khả năng chịu cắt tối thiểu của bê tông:* $Q_{{b,\\min}} = 0.5 R_{{bt}} b h_0 = 0.5 \\times {conc.Rbt} \\times {b} \\times {h0} / 10^3 = {sh['Qb_min_kN']}\\text{{ kN}}$.",
        f"   - *Bố trí cốt đai chọn:* **{sh['label']}** ($n = {legs}$ nhánh $\\varnothing {d_sw} \\Rightarrow A_{{sw}} = {asw_mm2}\\text{{ mm}}^2$), "
        f"lực cắt đơn vị đai vùng gối $q_{{sw}} = \\frac{{R_{{sw}} A_{{sw}}}}{{s}} = \\frac{{{r_stir.Rsw} \\times {asw_mm2}}}{{{s_sup}}} = {q_sw_val}\\text{{ N/mm}}$ "
        f"(so với $q_{{sw,\\min}} = 0.25 R_{{bt}} b = {q_sw_min}\\text{{ N/mm}}$).",
        f"   - *Khả năng chịu cắt tổng:* $Q_u = Q_b + Q_{{sw}} = {sh['Qu_capacity_kN']}\\text{{ kN}} {'\\ge' if sh['ok'] else '<'} V_{{\\max}} = {sh['V_max_kN']}\\text{{ kN}}$ ({sh['note']}).",
        *([f"   - *Sơ đồ kết cấu & Cấu tạo liên tục:* {r['continuity_note']}"] if r.get("continuity_note") else []),
        *tor_lines,
        "**Giải thích ký hiệu & ý nghĩa thông số:**",
        "- $b, h$ (mm): Bề rộng và chiều cao tiết diện dầm; $a$ (mm): Khoảng cách từ mép ngoài bê tông tới trọng tâm cốt thép dọc (gồm lớp bảo vệ 25 mm + đai 8 mm + nửa đường kính thép dọc); $h_0 = h - a$: Chiều cao làm việc.",
        "- $R_b, R_{bt}$ (MPa): Cường độ chịu nén và chịu kéo tính toán của bê tông; $R_s, R_{sw}$ (MPa): Cường độ chịu kéo của thép dọc và thép đai chịu cắt.",
        "- $\\alpha_m, \\alpha_R, \\xi$: Hệ số mô men không thứ nguyên, giới hạn phá hoại dẻo và chiều cao tương đối vùng nén bê tông; nếu $\\alpha_m > \\alpha_R$ nghĩa là tiết diện dầm quá nhỏ so với mô men, cần tăng $h$.",
        "- $A_{s,tt}, A_{s,\\min}, A_{s,yc}, A_{s,bt}$ (mm²): Diện tích cốt thép dọc tính toán, tối thiểu cấu tạo ($0.1\\%$), yêu cầu và thực tế bố trí; $\\mu = A_{s,bt}/(b h_0)$ (%): Hàm lượng cốt thép dọc (hợp lý kinh tế $0.5\\% \\div 2.0\\%$, không vượt $2.5\\%$).",
        "- $V_{\\max}$ (kN): Lực cắt lớn nhất ở mép gối; $0.3 R_b b h_0$: Giới hạn chống nén vỡ dải bê tông nghiêng giữa các vết nứt xiên; $Q_{b,\\min} = 0.5 R_{bt} b h_0$: Khả năng chịu cắt tối thiểu của riêng bê tông.",
        "- $A_{sw}$ (mm²), $n$, $s$ (mm): Tổng diện tích tiết diện ngang $n$ nhánh thép đai trong 1 mặt cắt và bước đai vùng gối; $q_{sw}$ (N/mm): Khả năng chịu cắt của cốt đai trên 1 mm dài dầm; $Q_u = Q_b + Q_{sw}$ (kN): Tổng sức kháng cắt thiết kế của dầm.",
    ]
    return "\n".join(lines)


def build_column_calc_memo(info: ProjectInfo, r: Dict[str, Any]) -> str:
    """Thuyết minh tính toán cột chịu nén lệch tâm đối xứng kèm giải thích ký hiệu (TCVN 5574:2018)."""
    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    xi_r = calc_xi_R(r_main.name)
    b, h = r["b_mm"], r["h_mm"]
    H_m = float(r["height_m"])
    N_kN = float(r["N_design_kN"])
    M_kNm = float(r["M_design_kNm"])

    e1_mm = round((M_kNm * 1000.0) / max(N_kN, 1e-3), 1) if N_kN > 0 else 0.0
    ea_mm = round(max(H_m * 1000.0 / 600.0, h / 30.0, 10.0), 1)
    e0_mm = max(e1_mm, ea_mm)
    axial_ratio = round((N_kN * 1000.0) / (conc.Rb * b * h), 2)
    h0 = h - 40
    i_rad = round(0.289 * h, 1)

    lines = [
        f"**Thuyết minh tính Cột `{r['col_id']}` — {r['story_name']} (Tiết diện $b \\times h = {b} \\times {h}\\text{{ mm}}$, Cao $H = {H_m}\\text{{ m}}$)**",
        f"1. **Vật liệu & Cặp nội lực nguy hiểm:** Bê tông **{conc.name}** ($R_b = {conc.Rb}\\text{{ MPa}}, E_b = {conc.Eb:,.0f}\\text{{ MPa}}$), "
        f"thép **{r_main.name}** ($R_s = {r_main.Rs}\\text{{ MPa}}, R_{{sc}} = {r_main.Rsc}\\text{{ MPa}}, \\xi_R = {xi_r}$). "
        f"Nội lực chi phối: $N = {N_kN:.1f}\\text{{ kN}}$, $M = {M_kNm:.1f}\\text{{ kN·m}}$; $a = a' = 40\\text{{ mm}} \\Rightarrow h_0 = {h0}\\text{{ mm}}$.",
        "2. **Độ lệch tâm ban đầu, Độ mảnh & Hệ số uốn dọc (Mục 8.1.2.4 — TCVN 5574:2018):**",
        f"   - Độ lệch tâm tĩnh học $e_1 = \\frac{{M}}{{N}} = \\frac{{{M_kNm:.1f} \\times 10^3}}{{{max(N_kN, 0.1):.1f}}} = {e1_mm}\\text{{ mm}}$; "
        f"độ lệch tâm ngẫu nhiên $e_a = \\max\\left(\\frac{{H}}{{600}}, \\frac{{h}}{{30}}, 10\\right) = {ea_mm}\\text{{ mm}}$ "
        f"$\\Rightarrow e_0 = \\max(e_1, e_a) = {e0_mm}\\text{{ mm}}$.",
        f"   - Bán kính quán tính $i = 0.289 h = {i_rad}\\text{{ mm}}$ $\\Rightarrow$ độ mảnh $\\lambda = l_0 / i = {r['slenderness_lambda']}$; "
        f"hệ số uốn dọc $\\eta = {r['eta_factor']}$ ($e_0 \\cdot \\eta = {round(e0_mm * float(r['eta_factor']), 1)}\\text{{ mm}}$).",
        f"   - *Kiểm tra hệ số nén dọc quy đổi:* $\\nu = N / (R_b b h) = \\frac{{{N_kN:.1f} \\times 10^3}}{{{conc.Rb} \\times {b} \\times {h}}} = {axial_ratio}$ "
        f"({'≤ 0.65: Tốt' if axial_ratio <= 0.65 else '> 0.65: Nén cao, nên tăng tiết diện'}).",
        f"3. **Tính toán cốt thép dọc đối xứng ($A_s = A_s'$):** Trạng thái làm việc: **{r['eccentricity_case']}**. "
        f"Tổng diện tích thép tính toán $A_{{s,tt}} = 2 A_s = {r['As_total_calc_mm2']:.1f}\\text{{ mm}}^2$; "
        f"so sánh hàm lượng tối thiểu Bảng 32 ($\\mu_{{\\min}}$ theo $\\lambda$) $\\Rightarrow A_{{s,yc}} = {r['As_total_req_mm2']:.1f}\\text{{ mm}}^2$.",
        f"4. **Bố trí thép dọc & cốt đai:** Chọn **{r['rebar_label']}** ($A_{{s,bt}} = {r['As_total_prov_mm2']:.1f}\\text{{ mm}}^2$, "
        f"$\\mu_{{\\text{{tổng}}}} = \\frac{{{r['As_total_prov_mm2']:.1f}}}{{{b} \\times {h}}} \\times 100\\% = {r['mu_total_pct']}\\%$). "
        f"Cốt thép đai chống phình thanh dọc: **{r['stirrup_label']}**.",
        f"5. **Kết luận:** Cột `{r['col_id']}` — **{r['overall_status']}** {('(' + r['note'] + ')') if r.get('note') else ''}.",
        "**Giải thích ký hiệu & ý nghĩa thông số:**",
        "- $b, h$ (mm): Cạnh tiết diện cột vuông góc và song song với mặt phẳng uốn khung; $H$ (m): Chiều cao tầng cột; $l_0 = \\psi \\cdot H$: Chiều dài tính toán uốn dọc của cột.",
        "- $N$ (kN), $M$ (kN·m): Lực nén dọc và mô men uốn đồng thời tác dụng lên cột trong tổ hợp bất lợi; $R_s, R_{sc}$ (MPa): Cường độ chịu kéo và chịu nén tính toán của thép dọc.",
        "- $e_1 = M/N$ (mm): Độ lệch tâm tĩnh học do mô men; $e_a$ (mm): Độ lệch tâm ngẫu nhiên do sai số thi công đổ bê tông/lắp dựng ván khuôn; $e_0 = \\max(e_1, e_a)$: Độ lệch tâm ban đầu.",
        "- $i = 0.289 h$ (mm): Bán kính quán tính tiết diện chữ nhật; $\\lambda = l_0 / i$: Độ mảnh cột; $\\eta \\ge 1.0$: Hệ số khuếch đại độ lệch tâm kể đến biến dạng uốn dọc khi cột bị nén.",
        "- $\\nu = N / (R_b b h)$: Tỷ số lực nén dọc quy đổi (nên giữ $\\le 0.65$ để cột có độ dẻo tốt, tránh phá hoại nổ bê tông); $\\xi_R$: Giới hạn phân biệt trạng thái nén lệch tâm lớn (thép kéo chảy dẻo trước) hay lệch tâm bé (bê tông nén vỡ trước).",
        "- $A_s = A_s'$ (mm²): Diện tích cốt thép đặt đối xứng ở 2 phía đối diện của cột (do mô men gió đổi chiều trái/phải); $\\mu_{\\text{tổng}}$ (%): Tổng hàm lượng cốt thép cột (nằm trong dải $0.5\\% \\div 3.0\\%$ là tối ưu thi công).",
    ]
    return "\n".join(lines)


def build_foundation_calc_memo(info: ProjectInfo, r: Dict[str, Any]) -> str:
    """Thuyết minh tính toán Móng đơn, Móng băng hoặc Đài cọc ép (kể lệch tâm 2 phương N, Mx, My) kèm giải thích ký hiệu."""
    conc = get_concrete(info.materials.concrete_grade)
    rebar = get_rebar(info.materials.main_rebar_grade)
    ftype = r["foundation_type"]
    my_val = float(r.get("My_design_kNm", 0.0) or 0.0)
    m_xy_txt = (
        f" ($M_{{x,tt}} = {r.get('Mx_design_kNm', 0.0)}$, $M_{{y,tt}} = {my_val}\\text{{ kN·m}}$)"
        if my_val > 0.0
        else ""
    )

    lines = [
        f"**Thuyết minh tính {ftype} `{r['foundation_id']}` (Vị trí: {r['axis_id']})**",
        f"1. **Tải trọng chân cột & Vật liệu:** $N_{{tc}} = {r['N_std_kN']}\\text{{ kN}}$, $N_{{tt}} = {r['N_design_kN']}\\text{{ kN}}$, "
        f"$M_{{tt}} = {r['M_design_kNm']}\\text{{ kN·m}}${m_xy_txt}, chiều sâu chôn móng $D_f = {r['Df_m']}\\text{{ m}}$. "
        f"Bê tông **{conc.name}** ($R_b = {conc.Rb}\\text{{ MPa}}, R_{{bt}} = {conc.Rbt}\\text{{ MPa}}$), thép **{rebar.name}** ($R_s = {rebar.Rs}\\text{{ MPa}}$).",
    ]

    if ftype == "Móng cọc ép":
        n_p = max(int(r["pile_count"]), 1)
        n_avg = round((float(r["N_design_kN"]) * 1.1) / n_p, 1)
        pmin_txt = f"; $P_{{\\min}} = {r.get('P_min_pile_kN', 0.0)}\\text{{ kN}}$." if "P_min_pile_kN" in r else "."
        lines.extend(
            [
                f"2. **Bố trí cọc & Kiểm tra sức chịu tải cọc (TCVN 10304:2025):** "
                f"Chọn đài **{n_p} cọc BTCT {r['pile_section_mm']}×{r['pile_section_mm']} mm** (dài {r['pile_length_m']} m, bước cọc $3d = {3 * r['pile_section_mm']}\\text{{ mm}}$), "
                f"kích thước đài $L \\times B \\times H = {r['L_m']} \\times {r['B_m']} \\times {r['H_m']}\\text{{ m}}$.",
                f"   - Công thức phản lực đầu cọc 2 phương: $P_i = \\frac{{N_{{tt}} + G_{{\\text{{đài}}}}}}{{n}} \\pm \\frac{{|M_{{x,tt}}| \\cdot |x_i|}}{{\\sum x_j^2}} \\pm \\frac{{|M_{{y,tt}}| \\cdot |y_i|}}{{\\sum y_j^2}}$ "
                f"(trung bình $\\approx {n_avg}\\text{{ kN/cọc}}$) $\\Rightarrow P_{{\\max}} = {r['P_max_pile_kN']}\\text{{ kN}} "
                f"{'\\le' if r['P_max_pile_kN'] <= 1.1 * r['P_allow_pile_kN'] else '>'} P_{{tk}} = {r['P_allow_pile_kN']}\\text{{ kN}}${pmin_txt}",
                f"   - *Kiểm tra nâng cao (TCVN 10304:2025):* Hiệu ứng nhóm $\\eta_g = {float(r.get('pile_group_efficiency', 1.0)):.2f}$ "
                f"($P_{{tk,\\text{{nhóm}}}} = {float(r.get('P_allow_pile_group_kN', r['P_allow_pile_kN'])):.1f}\\text{{ kN}}$ — {'ĐẠT' if r.get('pile_group_ok', True) else 'CẢNH BÁO'}); "
                f"Chịu kéo/nhổ $T_{{\\max}} = {float(r.get('P_uplift_max_kN', 0.0)):.1f}\\text{{ kN}} {'\\le' if r.get('uplift_ok', True) else '>'} P_{{tk,\\text{{nhổ}}}} = {float(r.get('P_uplift_allow_kN', 0.0)):.1f}\\text{{ kN}}$; "
                f"Tải ngang $H_{{1c}} = {float(r.get('H_pile_max_kN', 0.0)):.1f}\\text{{ kN}} {'\\le' if r.get('lateral_ok', True) else '>'} H_{{tk}} = {float(r.get('H_pile_allow_kN', 0.0)):.1f}\\text{{ kN}}$ "
                f"($H_{{\\text{{chân cột}}}} = {float(r.get('H_design_kN', 0.0)):.1f}\\text{{ kN}}$).",
                f"3. **Kiểm tra chọc thủng đài cọc (Mục 8.1.5 — TCVN 5574:2018):** "
                f"Điều kiện $F_{{ct}} \\le F_{{b,ct}} = \\sum \\beta_i R_{{bt}} b_i h_0$: "
                f"$F_{{ct}} = {r['punch_force_kN']}\\text{{ kN}} {'\\le' if r['punch_ok'] else '>'} F_{{b,ct}} = {r['punch_capacity_kN']}\\text{{ kN}}$ "
                f"$\\Rightarrow$ **{'ĐẠT' if r['punch_ok'] else 'KHÔNG ĐẠT'}**.",
                f"4. **Cốt thép Rọ đài cọc (Lưới dưới + Lưới trên + Đai hông + Râu đầu cọc + Chân chó):** Công thức $M = \\sum P_i \\cdot r_i$, $A_s = \\frac{{M}}{{0.9 R_s h_0}}$. "
                f"Lưới dưới chịu uốn: phương X **{r['rebar_x_label']}**, phương Y **{r['rebar_y_label']}** (mỏ móc lên). "
                f"Rọ lớp trên (mỏ móc xuống khép hộp): X **{r.get('top_rebar_x_label', 'Ø10a200')}**, Y **{r.get('top_rebar_y_label', 'Ø10a200')}** "
                f"| Đai vòng mặt bên: **{r.get('side_hoop_label', '2 lớp Ø10a200')}** "
                f"| Thép râu đầu cọc: **{r.get('pile_dowel_label', '4Ø16/cọc')}** | Chân chó kê: **{r.get('chair_bar_label', '4 cái Ø12')}**.",
                f"5. **Kết luận:** **{r['overall_status']}** — {r['note']}.",
                "**Giải thích ký hiệu & ý nghĩa thông số:**",
                "- $N_{tc}, N_{tt}$ (kN), $M_{x,tt}, M_{y,tt}$ (kN·m): Lực nén tiêu chuẩn, lực nén tính toán và mô men 2 phương tại chân cột; $G_{\\text{đài}}$: Trọng lượng bản thân đài cọc và đất đắp trên đài.",
                "- $L, B, H$ (m): Chiều dài, chiều rộng và chiều cao đài cọc; $n$: Số lượng cọc trong đài; $3d$: Khoảng cách tim-tim tối thiểu giữa hai cọc để tránh hiệu ứng nhóm làm giảm sức chịu tải đất.",
                "- $P_{\\max}, P_{\\min}, P_{tk}$ (kN): Tải trọng nén cực đại, cực tiểu lên đầu cọc và sức chịu tải thiết kế cho phép của 1 cọc; $x_i, y_i$ (m): Tọa độ tim cọc thứ $i$ đến trọng tâm đài.",
                "- $F_{ct}, F_{b,ct}$ (kN): Tổng lực gây chọc thủng từ các cọc nằm ngoài tháp phá hoại và khả năng chống chọc thủng của bê tông đài (phụ thuộc $R_{bt}$, chiều cao làm việc $h_0$ và khoảng cách mép cột–mép cọc).",
                "- $r_i$ (m), $M$ (kN·m), $A_s$ (mm²): Cánh tay đòn từ tâm cọc tới mép cột, mô men uốn đáy đài và diện tích cốt thép chịu kéo đặt dưới đáy đài cọc.",
            ]
        )
    elif ftype == "Móng băng":
        area_m = round(float(r["L_m"]) * float(r["B_m"]), 2)
        lines.extend(
            [
                f"2. **Kiểm tra áp lực đáy móng băng (TCVN 9362:2012):** "
                f"Kích thước $L \\times B = {r['L_m']} \\times {r['B_m']}\\text{{ m}}$ ($A_m = {area_m}\\text{{ m}}^2$), "
                f"dày cánh $H_c = {r['H_m']}\\text{{ m}}$, dầm móng ${r['beam_b_mm']}\\times{r['beam_h_mm']}\\text{{ mm}}$.",
                f"   - Công thức: $p_{{tc}} = \\frac{{N_{{tc}}}}{{B \\cdot L}} + \\gamma_{{tb}} D_f = {r['p_base_std_kPa']}\\text{{ kPa}} "
                f"{'\\le' if r['p_base_std_kPa'] <= r['R0_allow_kPa'] else '>'} R_0 = {r['R0_allow_kPa']}\\text{{ kPa}}$.",
                f"3. **Kiểm tra cắt cánh móng (TCVN 5574:2018):** "
                f"$V_{{\\text{{cánh}}}} = {r['punch_force_kN']}\\text{{ kN/m}} {'\\le' if r['punch_ok'] else '>'} Q_b = 0.5 R_{{bt}} b h_0 = {r['punch_capacity_kN']}\\text{{ kN/m}}$ "
                f"$\\Rightarrow$ **{'ĐẠT' if r['punch_ok'] else 'KHÔNG ĐẠT'}**.",
                f"4. **Bố trí cốt thép:** Cánh móng **{r['rebar_x_label']}**, dọc phân bố **{r['rebar_y_label']}**. {r['extra_beam_rebar']}.",
                f"5. **Kết luận:** **{r['overall_status']}** — {r['note']}.",
                "**Giải thích ký hiệu & ý nghĩa thông số:**",
                "- $L, B, H_c$ (m): Tổng chiều dài dải móng băng dọc trục, bề rộng đáy móng và chiều dày bản cánh móng; $A_m = L \\cdot B$ (m²): Diện tích tiếp xúc đáy móng với nền đất.",
                "- $p_{tc}$ (kPa): Áp lực tiêu chuẩn truyền xuống đáy móng (đã cộng trọng lượng đất + bê tông móng $\\gamma_{tb} D_f$); $R_0$ (kPa): Cường độ chịu tải tiêu chuẩn cho phép của nền đất.",
                "- $V_{\\text{cánh}}, Q_b$ (kN/m): Lực cắt tại mép dầm móng do phản lực đất đẩy ngược lên cánh móng và khả năng chống cắt của bản cánh bê tông trên 1 m dài.",
            ]
        )
    else:
        area_m = round(float(r["L_m"]) * float(r["B_m"]), 2)
        pmin_txt = f"; $p_{{\\min}}^{{tc}} = {r.get('p_base_min_kPa', 0.0)}\\text{{ kPa}} \\ge 0$." if "p_base_min_kPa" in r else "."
        lines.extend(
            [
                f"2. **Kiểm tra cường độ nền đất (TCVN 9362:2012):** "
                f"Kích thước đáy móng $L \\times B \\times H = {r['L_m']} \\times {r['B_m']} \\times {r['H_m']}\\text{{ m}}$ ($A_m = {area_m}\\text{{ m}}^2$).",
                f"   - Công thức áp lực đáy 2 phương: $p_{{\\max/\\min}}^{{tc}} = \\frac{{N_{{tc}}}}{{A_m}} \\pm \\frac{{M_{{x,tc}}}}{{W_x}} \\pm \\frac{{M_{{y,tc}}}}{{W_y}} + \\gamma_{{tb}} D_f "
                f"\\Rightarrow p_{{\\max}}^{{tc}} = {r['p_base_std_kPa']}\\text{{ kPa}} "
                f"{'\\le' if r['p_base_std_kPa'] <= r['R0_allow_kPa'] else '>'} [p] = {r['R0_allow_kPa']}\\text{{ kPa}}${pmin_txt}",
                f"3. **Kiểm tra chọc thủng móng đơn (Mục 8.1.5 — TCVN 5574:2018):** "
                f"$F_{{ct}} = p_{{tt}} (A_m - A_{{tháp}}) = {r['punch_force_kN']}\\text{{ kN}} {'\\le' if r['punch_ok'] else '>'} R_{{bt}} u_{{tb}} h_0 = {r['punch_capacity_kN']}\\text{{ kN}}$ "
                f"$\\Rightarrow$ **{'ĐẠT' if r['punch_ok'] else 'KHÔNG ĐẠT'}**.",
                f"4. **Cốt thép chịu uốn đáy móng:** Công thức $M = \\frac{{p_{{tt}} l_{{cánh}}^2}}{{2}}$, $A_s = \\frac{{M}}{{0.9 R_s h_0}}$. "
                f"Phương L chọn **{r['rebar_x_label']}**, phương B chọn **{r['rebar_y_label']}**.",
                f"5. **Kết luận:** **{r['overall_status']}** — {r['note']}.",
                "**Giải thích ký hiệu & ý nghĩa thông số:**",
                "- $L, B, H$ (m), $A_m$ (m²): Chiều dài, chiều rộng, chiều cao toàn phần và diện tích đáy móng đơn; $D_f$ (m): Chiều sâu chôn móng từ mặt đất tự nhiên xuống đáy móng.",
                "- $p_{\\max}^{tc}, p_{\\min}^{tc}$ (kPa): Áp lực nén lớn nhất/nhỏ nhất tại góc đáy móng dưới tổ hợp tiêu chuẩn; $[p]$ ($1.2 R_0$ cho 1 phương, $1.5 R_0$ cho góc 2 phương): Giới hạn cường độ cho phép theo TCVN 9362:2012.",
                "- $F_{ct}$ (kN), $A_{\\text{tháp}}$ (m²): Lực chọc thủng từ phản lực đất nằm ngoài đáy tháp chọc thủng $45^\\circ$ quanh chân cột; $u_{tb}$ (mm), $h_0$ (mm): Chu vi trung bình tháp chọc thủng và chiều cao làm việc móng.",
                "- $p_{tt}$ (kPa), $l_{\\text{cánh}}$ (m): Phản lực ròng tính toán của đất đẩy lên cánh móng và độ vươn công xôn của cánh móng tính từ mép cột ra mép móng.",
            ]
        )

    return "\n".join(lines)


def build_stair_calc_memo(info: ProjectInfo, r: Dict[str, Any]) -> str:
    """Thuyết minh tính toán Cầu thang bộ và Dầm chiếu nghỉ kèm giải thích ký hiệu."""
    cos_a = round(math.cos(math.radians(float(r["slope_deg"]))), 3)
    lines = [
        f"**Thuyết minh tính {r.get('stair_type_name', 'Cầu thang bộ 2 vế')} `{r['stair_id']}` ({r['story_name']})**",
        f"1. **Hình học & Công thái học:** Cao tầng $H = {r['story_height_m']}\\text{{ m}}$, tổng **{r['total_steps']} bậc** "
        f"$\\Rightarrow h_b = \\frac{{{int(r['story_height_m'] * 1000)}}}{{{r['total_steps']}}} = {r['step_rise_mm']}\\text{{ mm}}$, "
        f"$b_b = {r['step_tread_mm']}\\text{{ mm}}$, kiểm tra $2 h_b + b_b = {r['ergonomic_2h_b_mm']}\\text{{ mm}}$ (chuẩn 600÷640 mm), "
        f"độ dốc $\\alpha = {r['slope_deg']}^\\circ$ ($\\cos\\alpha = {cos_a}$). "
        f"Nhịp tính toán $L_{{tt}} = L_{{vế}} + L_{{cn}} = {r['flight_run_m']} + {r['landing_width_m']} = {r['calc_span_m']}\\text{{ m}}$, bản thang dày $h_s = {r['waist_thickness_mm']}\\text{{ mm}}$.",
        f"2. **Tải trọng quy về hình chiếu bằng (TCVN 2737:2023, $\\gamma_n = {r.get('gamma_n', 1.0)}$):** Công thức $g_{{\\text{{chiếu}}}} = \\frac{{g_{{\\text{{bản}}}}}}{{\\cos\\alpha}} + g_{{\\text{{bậc}}}} + q_d$. "
        f"Tổng tải vế nghiêng $q_{{vế}} = {r['q_flight_design_kN_m2']}\\text{{ kN/m}}^2$; chiếu nghỉ $q_{{cn}} = {r['q_landing_design_kN_m2']}\\text{{ kN/m}}^2$.",
        f"3. **Nội lực & Cốt thép bản thang (TCVN 5574:2018):** "
        f"$M_{{\\text{{nhịp}}}} = \\frac{{q_{{eq}} L_{{tt}}^2}}{{10}} = {r['M_span_kNm_m']}\\text{{ kN·m/m}}$ $\\Rightarrow$ Thép chịu lực lớp dưới **{r['main_bot_label']}**; "
        f"$M_{{\\text{{gối}}}} = \\frac{{q_{{eq}} L_{{tt}}^2}}{{12}} = {r['M_sup_kNm_m']}\\text{{ kN·m/m}}$ $\\Rightarrow$ Thép mũ gối **{r['top_sup_label']}**; "
        f"thép phân bố ngang **{r['dist_rebar_label']}**.",
        f"4. **Kiểm tra Võng, Nứt $a_{{crc}}$ (TCVN 5574:2018) & Dầm chiếu nghỉ:** Độ võng bản thang $f = {r['est_deflection_mm']}\\text{{ mm}} "
        f"{'\\le' if r['deflection_ok'] else '>'} [f] = {r['allow_deflection_mm']}\\text{{ mm}}$; "
        f"Bề rộng khe nứt $a_{{crc,\\text{{dh}}}} = {float(r.get('a_crc_long_mm', 0.0)):.3f}\\text{{ mm}} {'\\le' if r.get('crack_ok', True) else '>'} {float(r.get('a_crc_allow_long_mm', 0.30)):.2f}\\text{{ mm}}$ "
        f"(ngắn hạn $a_{{crc,\\text{{nh}}}} = {float(r.get('a_crc_short_mm', 0.0)):.3f}\\text{{ mm}}$). "
        f"Dầm chiếu nghỉ **{r['landing_beam_size']} mm**: thép trên **{r['landing_beam_top']}**, thép dưới **{r['landing_beam_bot']}**, "
        f"đai **{r['landing_beam_stirrup']}** ({r['landing_beam_status']}).",
        *([f"   - *Cấu tạo đặc thù dạng thang:* {r['step_detail_note']}"] if r.get("step_detail_note") else []),
        f"5. **Kết luận:** **{r['overall_status']}** — {r['note']}.",
        "**Giải thích ký hiệu & ý nghĩa thông số:**",
        "- $H$ (m): Chiều cao tầng cầu thang; $h_b, b_b$ (mm): Chiều cao cổ bậc và bề rộng mặt bậc; công thức công thái học $2 h_b + b_b \\in [600, 640]\\text{ mm}$ đảm bảo bước chân lên xuống thoải mái, không dốc gắt.",
        "- $\\alpha$ (°), $\\cos\\alpha$: Góc nghiêng bản thang so với phương ngang và hệ số quy đổi trọng lượng bản nghiêng về hình chiếu bằng (bản càng dốc thì trọng lượng trên 1 m hình chiếu bằng càng tăng do chia cho $\\cos\\alpha$).",
        "- $L_{\\text{vế}}, L_{cn}, L_{tt}$ (m): Chiều dài hình chiếu bằng phần vế nghiêng, bề rộng bản chiếu nghỉ và tổng nhịp tính toán của bản thang; $h_s$ (mm): Chiều dày bản chịu lực nghiêng.",
        "- $q_{\\text{vế}}, q_{cn}, q_{eq}$ (kN/m²): Tổng tải trọng tính toán trên bản nghiêng, bản chiếu nghỉ và tải trọng quy đổi tương đương dọc nhịp; $M_{\\text{nhịp}}, M_{\\text{gối}}$ (kN·m/m): Mô men uốn giữa nhịp và tại gối ngàm bản thang.",
        "- $f, [f]$ (mm): Độ võng tính toán của bản thang và giới hạn cho phép chống rung/nứt theo TCVN 2737:2023.",
    ]
    return "\n".join(lines)


def build_aux_calc_memo(info: ProjectInfo, item: Dict[str, Any]) -> str:
    """Thuyết minh tính toán Lanh tô cửa hoặc Bể nước ngầm / Bể tự hoại BTCT kèm giải thích ký hiệu."""
    if item.get("kind") == "lintel":
        return "\n".join(
            [
                f"**Thuyết minh tính Lanh tô `{item['lintel_id']}` (Tiết diện {item['b_mm']}×{item['h_mm']} mm)**",
                f"1. **Nhịp tính & Tải trọng:** Thông thủy $L_0 = {item['clear_span_m']}\\text{{ m}}$, gối kê 2 đầu $\\Rightarrow L_{{tt}} = {item['calc_span_m']}\\text{{ m}}$. "
                f"Tổng tải trọng tính toán phân bố đều (tường gạch truyền xuống + bản thân lanh tô): $q_{{tt}} = {item['q_design_kN_m']}\\text{{ kN/m}}$.",
                f"2. **Nội lực dầm đơn giản & Bố trí thép:** "
                f"$M_{{\\max}} = \\frac{{q_{{tt}} L_{{tt}}^2}}{{8}} = \\frac{{{item['q_design_kN_m']} \\times {item['calc_span_m']}^2}}{{8}} = {item['M_max_kNm']}\\text{{ kN·m}}$; "
                f"$V_{{\\max}} = \\frac{{q_{{tt}} L_{{tt}}}}{{2}} = {item['V_max_kN']}\\text{{ kN}}$. "
                f"Chọn thép dưới **{item['bot_rebar']}**, thép trên **{item['top_rebar']}**, đai **{item['stirrup']}**.",
                f"3. **Kết luận:** **{item['overall_status']}** ({item['note']}).",
                "**Giải thích ký hiệu & ý nghĩa thông số:**",
                "- $L_0$ (m): Bề rộng thông thủy lỗ cửa; $L_{tt}$ (m): Nhịp tính toán giữa tâm hai đầu gối tựa kê lên tường gạch; $q_{tt}$ (kN/m): Tổng tải phân bố tính toán của khối tường xây phía trên cửa và bản thân lanh tô.",
                "- $M_{\\max}$ (kN·m), $V_{\\max}$ (kN): Mô men uốn lớn nhất giữa nhịp (quyết định thép chịu kéo lớp dưới) và lực cắt lớn nhất tại gối (quyết định bước cốt đai).",
            ]
        )
    if item.get("kind") == "elevator":
        return "\n".join(
            [
                f"**Thuyết minh tính Kết cấu Thang máy gia đình `{item['elevator_id']}` ({item['capacity_kg']} kg — {item['shaft_type_label']})**",
                f"1. **Hố pit BTCT chống thấm ({item['shaft_w_m']}×{item['shaft_l_m']} m, sâu -{item['pit_depth_m']} m):** "
                f"Vách dày {item['pit_wall_mm']} mm, đáy dày {item['pit_slab_mm']} mm; xung lực hãm phanh $R_{{buf}} = {item['pit_buffer_impact_kN']}\text{{ kN}}$; "
                f"kiểm tra đẩy nổi $K_{{đn}} = {item['pit_buoyancy_sf']} {'\\ge' if item['pit_buoyancy_ok'] else '<'} 1.15$; "
                f"khe nứt chống thấm $a_{{crc}} = {item['pit_crack_a_crc_mm']:.3f}\text{{ mm}} {'\\le' if item['pit_crack_ok'] else '>'} 0.20\text{{ mm}}$. "
                f"Thép vách **{item['pit_wall_rebar_label']}**, bản đáy **{item['pit_slab_rebar_label']}**.",
                f"2. **Hệ Giếng thang ({item['num_served_stories']} tầng dừng, cao {item['total_shaft_height_m']} m):** "
                + (
                    f"Vách BTCT liền khối dày {item['wall_thick_mm']} mm — thép đứng **{item['shaft_wall_rebar_v']}**, thép ngang **{item['shaft_wall_rebar_h']}**."
                    if item.get("shaft_type") == "vach_btct"
                    else f"4 cột góc {item['col_size_mm']}×{item['col_size_mm']} mm (**{item['shaft_col_rebar']}**, đai {item['shaft_col_stirrup']}) + Dầm giằng ray {item['shaft_tie_beam_size']} (**{item['shaft_tie_beam_rebar']}**)."
                ),
                f"3. **Dầm đỉnh móc treo / đỡ máy kéo ({item['overhead_beam_size']} mm, $L = {item['overhead_beam_span_m']}\text{{ m}}$):** "
                f"Tải tập trung $P_{{tt}} = {item['overhead_point_load_des_kN']}\text{{ kN}}$ $\\Rightarrow M_{{\\max}} = {item['overhead_M_max_kNm']}\text{{ kN·m}}$, $V_{{\\max}} = {item['overhead_V_max_kN']}\text{{ kN}}$. "
                f"Thép trên **{item['overhead_beam_top']}**, thép dưới **{item['overhead_beam_bot']}**, đai **{item['overhead_beam_stirrup']}**; {item['hook_hanger_label']}.",
                f"4. **Kết luận:** **{item['overall_status']}** — {item['note']}.",
            ]
        )
    if item.get("kind") == "basement":
        conc_g = info.materials.concrete_grade
        reb_g = info.materials.main_rebar_grade
        sup_src = item.get("superstructure_load_source") or "Ước tính sơ bộ theo quy mô tầng"
        g_sup = float(item.get("superstructure_dead_std_kN", 0.0) or 0.0)
        tot_n = float(item.get("total_building_N_des_kN", 0.0) or 0.0)
        col_n = float(item.get("max_col_N_des_kN", 0.0) or 0.0)
        n_wall = float(item.get("wall_axial_N_des_kN_m", 0.0) or 0.0)
        sig_c = float(item.get("wall_sigma_c_MPa", 0.0) or 0.0)
        r_top = float(item.get("wall_R_top_des_kN_m", 0.0) or 0.0)
        pq_d = float(item.get("wall_p_surcharge_des_kPa", 0.0) or 0.0)
        pe_d = float(item.get("wall_p_earth_des_kPa", 0.0) or 0.0)
        pw_d = float(item.get("wall_p_water_des_kPa", 0.0) or 0.0)
        as_wo_r = float(item.get("wall_As_outer_req_mm2_m", 0.0) or 0.0)
        as_wo_p = float(item.get("wall_As_outer_prov_mm2_m", 0.0) or 0.0)
        as_wi_r = float(item.get("wall_As_inner_req_mm2_m", 0.0) or 0.0)
        as_wi_p = float(item.get("wall_As_inner_prov_mm2_m", 0.0) or 0.0)
        m_sl_sp = float(item.get("slab_M_span_des_kNm_m", 0.0) or 0.0)
        as_sl_r = float(item.get("slab_As_req_mm2_m", 0.0) or 0.0)
        as_sl_p = float(item.get("slab_As_prov_mm2_m", 0.0) or 0.0)
        p_soil_d = float(item.get("slab_soil_pressure_des_kPa", 0.0) or 0.0)
        pf_kN = float(item.get("slab_punch_F_kN", 0.0) or 0.0)
        pfb_kN = float(item.get("slab_punch_Fb_kN", 0.0) or 0.0)
        p_ok = bool(item.get("slab_punch_ok", True))
        k_const = float(item.get("buoyancy_sf_construction", 99.0) or 99.0)
        ramp_m = float(item.get("ramp_M_des_kNm_m", 0.0) or 0.0)
        return "\n".join(
            [
                f"### Thuyết minh Tính toán Kết cấu {item['mode_label']} `{item['basement_id']}` (TCVN 5574:2018 • TCVN 2737:2023 • TCVN 9362:2012)",
                "**1. Thông số Hình học, Vật liệu & Địa chất – Thủy văn:**",
                f"- Mặt bằng hầm: $W \\times L = {item['plan_W_m']} \\times {item['plan_L_m']}\\text{{ m}}$; chiều cao thông thủy $H_{{\\text{{th}}}} = {item['clear_height_m']}\\text{{ m}}$; chiều sâu chôn đất $h_{{\\text{{chôn}}}} = {item['buried_depth_m']}\\text{{ m}}$ (phần nổi $+{item['above_ground_m']}\\text{{ m}}$).",
                f"- Tiết diện kết cấu: Vách chắn đất dày $t_w = {item['wall_thick_mm']}\\text{{ mm}}$ (bảo vệ mặt ngoài $c = 40\\text{{ mm}}$, mặt trong $c = 30\\text{{ mm}}$); Bản đáy chống thấm dày $t_b = {item['bottom_slab_mm']}\\text{{ mm}}$ ($c = 40\\text{{ mm}}$); Bê tông **{conc_g} chống thấm W8**, cốt thép **{reb_g}**.",
                f"- Địa chất & mực nước ngầm: $\\gamma = {item['soil_gamma_kN_m3']}\\text{{ kN/m}}^3$, $\\varphi = {item['soil_phi_deg']}^\\circ$, hoạt tải mặt đất ngoài $q = {item['surcharge_q_kPa']}\\text{{ kPa}}$, MNN ở độ sâu $-{item['water_table_depth_m']}\\text{{ m}}$ (cột nước trên vách $h_{{w,\\text{{vách}}}} = {item['water_head_wall_m']}\\text{{ m}}$, dưới đáy bản $h_{{w,\\text{{đn}}}} = {item['water_head_uplift_m']}\\text{{ m}}$).",
                f"- Hệ số áp lực đất: $K_a = \\tan^2(45^\\circ - \\varphi/2) = {item['Ka']}$, $K_0 = 1 - \\sin\\varphi = {item['K0']}$. Do sàn Tầng 1 giằng cứng đỉnh vách $\\Rightarrow K_e = \\max(K_a, 0.85 K_0) = {item['Ke_used']}$.",
                "",
                f"**2. Tổng hợp Tải trọng & Nội lực từ Công trình truyền xuống Hầm (Nguồn: *{sup_src}*):**",
                f"- Tổng tĩnh tải tiêu chuẩn phần thân (không kể hoạt tải, dùng chống đẩy nổi): $G_{{\\text{{thân,tc}}}} = {g_sup:,.1f}\\text{{ kN}}$.",
                f"- Tổng tải đứng tính toán truyền xuống hệ móng/hầm: $\\sum N_{{tt}} = {tot_n:,.1f}\\text{{ kN}}$; lực nén chân cột lớn nhất: $N_{{\\text{{cột,max}}}} = {col_n:,.1f}\\text{{ kN}}$; áp lực nền quy đổi dưới đáy: $p_{{\\text{{nền,tt}}}} = {p_soil_d:.2f}\\text{{ kPa}}$.",
                f"- Lực nén dọc truyền vào đầu vách chắn biên (tự trọng vách + tường bao tầng trệt + dải sàn biên): $N_{{\\text{{vách,tt}}}} = {n_wall:.1f}\\text{{ kN/m}}$ $\\Rightarrow$ ứng suất nén $\\sigma_c = {sig_c:.2f}\\text{{ MPa}}$; hoạt tải xe con gara trên sàn hầm $p_{{\\text{{xe}}}} = 4.0\\text{{ kPa}}$.",
                "",
                f"**3. Tường chắn đất BTCT (Dày {item['wall_thick_mm']} mm — Dầm đứng ngàm đáy, khớp đỉnh sàn Tầng 1):**",
                f"- Áp lực ngang tính toán cực đại ở chân vách (tích phân đúng 2 vùng đất khô & đất ngập nước): $p_q = {pq_d:.2f}$, $p_{{\\text{{đất}}}} = {pe_d:.2f}$, $p_{{\\text{{nước}}}} = {pw_d:.2f}$ $\\Rightarrow p_{{\\max,tt}} = {item['p_wall_des_max_kPa']}\\text{{ kPa}}$ ($p_{{\\max,tc}} = {item['p_wall_std_max_kPa']}\\text{{ kPa}}$).",
                f"- Nội lực uốn–cắt & phản lực đỉnh: $M_{{\\text{{gối đáy,tt}}}} = {item['wall_M_sup_des_kNm_m']}\\text{{ kN·m/m}}$ (căng mặt ngoài), $M_{{\\text{{nhịp,tt}}}} = {item['wall_M_mid_des_kNm_m']}\\text{{ kN·m/m}}$ (căng mặt trong), phản lực ngang truyền vào sàn Tầng 1 $R_{{\\text{{đỉnh,tt}}}} = {r_top:.2f}\\text{{ kN/m}}$.",
                f"- Kiểm tra cắt không cốt đai (TCVN 5574 §8.1.3.1): $V_{{\\max}} = {item['wall_V_max_des_kN_m']} {'\\le' if item['wall_shear_ok'] else '>'} Q_b = 0.5 R_{{bt}} b h_0 = {item['wall_Qb_kN_m']}\\text{{ kN/m}}$ $\\Rightarrow$ **{'ĐẠT' if item['wall_shear_ok'] else 'KHÔNG ĐẠT'}**.",
                f"- Bố trí cốt thép 2 lớp vách hầm: Thép đứng mặt ngoài **{item['wall_rebar_v_outer']}** ($A_{{s,\\text{{yc}}}} = {as_wo_r:.0f} \\le A_{{s,\\text{{chọn}}}} = {as_wo_p:.0f}\\text{{ mm}}^2/\\text{{m}}$), thép đứng mặt trong **{item['wall_rebar_v_inner']}** ($A_{{s,\\text{{yc}}}} = {as_wi_r:.0f} \\le A_{{s,\\text{{chọn}}}} = {as_wi_p:.0f}\\text{{ mm}}^2/\\text{{m}}$), thép ngang phân bố **{item['wall_rebar_h']}**.",
                f"- Kiểm tra bề rộng khe nứt chống thấm (TCVN 5574 §8.2.2): $a_{{crc,\\text{{vách}}}} = {item['wall_crack_a_crc_mm']:.3f}\\text{{ mm}} {'\\le' if item['wall_crack_ok'] else '>'} [a_{{crc}}] = 0.20\\text{{ mm}}$ $\\Rightarrow$ **{'ĐẠT' if item['wall_crack_ok'] else 'KHÔNG ĐẠT'}**.",
                "",
                "**4. Kiểm tra Ổn định Chống đẩy nổi ($K_{đn} \\ge 1.15$):**",
                f"- Giải pháp áp dụng: *{item['anti_uplift_label']}* (cọc neo chống nổi: {item['anchor_pile_count']} cọc, lực giữ neo $T_{{\\text{{neo}}}} = {item['anchor_resisting_kN']:,.1f}\\text{{ kN}}$).",
                f"- Giai đoạn hoàn thiện: $G_{{\\text{{giữ}}}} = {item['resisting_weight_kN']:,.1f}\\text{{ kN}}$ vs $F_{{đn}} = {item['uplift_force_kN']:,.1f}\\text{{ kN}}$ $\\Rightarrow K_{{đn}} = {item['buoyancy_sf']} {'\\ge' if item['buoyancy_ok'] else '<'} 1.15$ $\\Rightarrow$ **{'ĐẠT' if item['buoyancy_ok'] else 'KHÔNG ĐẠT'}**.",
                f"- Lưu ý giai đoạn thi công phần hầm (chưa xây phần thân trên): $K_{{đn,\\text{{tc}}}} = {k_const:.2f}$ — {'đảm bảo tự ổn định' if k_const >= 1.10 else 'bắt buộc duy trì bơm hạ mực nước ngầm liên tục cho đến khi thi công xong sàn Tầng 2–3'}.",
                "",
                f"**5. Thiết kế Bản đáy chống thấm (Dày {item['bottom_slab_mm']} mm) & Bản Ram dốc:**",
                f"- Ô lưới cột bất lợi nhất: $l_1 \\times l_2 = {item['slab_span_lx_m']} \\times {item['slab_span_ly_m']}\\text{{ m}}$ (ngàm 4 cạnh Sơ đồ 9); áp lực thiết kế chi phối $p_{{\\text{{đáy,tt}}}} = {item['slab_net_up_des_kPa']}\\text{{ kPa}}$ $\\Rightarrow M_{{\\text{{gối,tt}}}} = {item['slab_M_des_kNm_m']}\\text{{ kN·m/m}}$, $M_{{\\text{{nhịp,tt}}}} = {m_sl_sp:.2f}\\text{{ kN·m/m}}$.",
                f"- Cốt thép bản đáy 2 lớp 2 phương: **{item['slab_rebar_label']}** ($A_{{s,\\text{{yc}}}} = {as_sl_r:.0f} \\le A_{{s,\\text{{chọn}}}} = {as_sl_p:.0f}\\text{{ mm}}^2/\\text{{m}}$); khe nứt chống thấm $a_{{crc,\\text{{đáy}}}} = {item['slab_crack_a_crc_mm']:.3f}\\text{{ mm}} {'\\le' if item['slab_crack_ok'] else '>'} 0.20\\text{{ mm}}$.",
                f"- Kiểm tra chọc thủng bản đáy tại chân cột (TCVN 5574 §8.1.4): $F_{{\\text{{ct}}}} = {pf_kN:.1f}\\text{{ kN}} {'\\le' if p_ok else '>'} F_{{b,\\text{{ct}}}} = R_{{bt}} u_m h_0 = {pfb_kN:.1f}\\text{{ kN}}$ $\\Rightarrow$ **{'ĐẠT' if p_ok else 'KHÔNG ĐẠT'}**.",
                "- Bản Ram dốc xuống hầm: " + (
                    f"Dài {item['ramp_length_m']} m × Rộng {item['ramp_width_m']} m, dày {item['ramp_slab_mm']} mm, $M_{{tt}} = {ramp_m:.2f}\\text{{ kN·m/m}}$, bố trí **{item['ramp_rebar_label']}**."
                    if item.get("has_ramp")
                    else "Không bố trí ram dốc."
                ),
                "",
                "**6. Tổng hợp Khối lượng & Chỉ dẫn Thi công chống thấm:**",
                f"- Đào đất hố hầm: **{item['excavation_m3']} m³** | BT lót 100mm: **{item['lean_concrete_m3']} m³** | BT chống thấm W8: **{item['total_concrete_m3']} m³** (Vách {item['wall_concrete_m3']} + Đáy {item['bottom_concrete_m3']} + Ram {item['ramp_concrete_m3']}) | Ván khuôn: **{item['total_formwork_m2']} m²**.",
                "- Bắt buộc đặt băng cản nước **PVC Waterstop O200/V200** tại mạch ngừng thi công chân vách (nâng gờ chân vách cao 300 mm liền khối với bản đáy), sử dụng ty xuyên vách có đĩa chống thấm và thanh C giữ khoảng cách 2 lớp thép (a400×400 so le).",
                "",
                f"**7. Kết luận tổng thể:** **{item['overall_status']}** — {item['note']}.",
            ]
        )
    if item.get("kind") == "transfer_beam":
        return "\n".join(
            [
                f"**Thuyết minh tính Dầm chuyển `{item['transfer_beam_label']}` & Cột cấy `{item['col_id']}` ({item['story_range_label']})**",
                f"1. **Vị trí & Tải tập trung chân cột cấy:** Cột cấy {item['col_b_mm']}×{item['col_h_mm']} mm đặt trên dầm chuyển {item['beam_b_mm']}×{item['beam_h_mm']} mm "
                f"(nhịp $L = {item['span_m']}\\text{{ m}}$, vị trí $a = {item['pos_m']}\\text{{ m}}$). Lực tập trung chân cột $P_{{tc}} = {item['P_total_std_kN']}\\text{{ kN}}$, $P_{{tt}} = {item['P_total_des_kN']}\\text{{ kN}}$ "
                f"(đã tự động nạp vào tải tập trung FEM Bước 3 & Truyền tải Bước 2).",
                f"2. **Cốt thép Cột cấy:** Chọn **{item['col_rebar_label']}** (hàm lượng $\\mu = {item['col_mu_pct']}\\%$), đai **{item['col_stirrup_label']}** — **{item['col_status']}**.",
                f"3. **Cốt treo chống giật đứt & Vai bò (TCVN 5574:2018 §10.3):** Vùng gia cường $b_{{\\text{{treo}}}} = {item['hanger_zone_width_mm']}\\text{{ mm}}$; "
                f"$A_{{sw,\\text{{req}}}} = {item['Asw_hanger_req_mm2']}\\text{{ mm}}^2$, bố trí **{item['hanger_stirrup_label']}** + **{item['bentup_bar_label']}** "
                f"($A_{{sw,\\text{{prov}}}} = {item['Asw_hanger_prov_mm2']}\\text{{ mm}}^2$).",
                f"4. **Kiểm tra nén cục bộ & nén cắt dầm chuyển:** $\\sigma_{{\\text{{loc}}}} = {item['sigma_loc_MPa']} {'\\le' if item['local_bearing_ok'] else '>'} \\psi R_{{b,\\text{{loc}}}} = {item['Rb_loc_allow_MPa']}\\text{{ MPa}}$; "
                f"lực cắt mép cột $V_{{\\text{{mép}}}} = {item['V_edge_des_kN']} {'\\le' if item['beam_shear_crush_ok'] else '>'} 0.3 R_b b h_0 = {item['Q_crush_limit_kN']}\\text{{ kN}}$.",
                f"5. **Kết luận:** **{item['overall_status']}** — {item['note']}.",
            ]
        )
    return "\n".join(
        [
            f"**Thuyết minh tính {item['tank_type']} (`{item['inner_L_m']}×{item['inner_B_m']}×{item['inner_H_m']} m`, Dung tích {item['volume_m3']} m³)**",
            f"1. **Kích thước kết cấu bể:** Thành dày {item['wall_thick_mm']} mm, đáy dày {item['bottom_thick_mm']} mm, nắp dày {item['top_thick_mm']} mm.",
            f"2. **Kiểm tra ổn định chống đẩy nổi (trường hợp bất lợi bể rỗng):** "
            f"$K_{{đn}} = \\frac{{G_{{\\text{{bể}}}}}}{{F_{{\\text{{đẩy nổi}}}}}} = \\frac{{{item['self_weight_kN']}}}{{{item['buoyancy_force_kN']}}} = {item['buoyancy_safety_factor']} "
            f"{'\\ge' if item['buoyancy_ok'] else '<'} 1.15$ $\\Rightarrow$ **{'ĐẠT' if item['buoyancy_ok'] else 'CHƯA ĐẠT (Cần tăng chiều dày đáy / neo chống nổi)'}**.",
            f"3. **Tính cốt thép chống thấm (2 lớp, $\\mu_{{\\min}} = 0.2\\%$):** Áp lực ngang cực đại lên thành $p_{{\\max}} = {item['p_wall_max_kPa']}\\text{{ kPa}}$, "
            f"$M_{{\\text{{thành}}}} = {item['M_wall_kNm_m']}\\text{{ kN·m/m}}$. Chọn thép thành **{item['wall_rebar_label']}**, đáy **{item['bottom_rebar_label']}**, nắp **{item['top_rebar_label']}**.",
            f"4. **Kết luận:** **{item['overall_status']}** — {item['note']}.",
            "**Giải thích ký hiệu & ý nghĩa thông số:**",
            "- $G_{\\text{bể}}$ (kN): Tổng trọng lượng bản thân vỏ bể BTCT (đáy + thành + nắp) khi hút cạn nước để vệ sinh; $F_{\\text{đẩy nổi}}$ (kN): Lực đẩy Ác-si-mét của mực nước ngầm đẩy ngược đáy bể lên.",
            "- $K_{\\text{đn}} = G_{\\text{bể}} / F_{\\text{đẩy nổi}}$: Hệ số an toàn chống đẩy nổi (yêu cầu $\\ge 1.15$ để bể không bị trồi, nứt vỡ đường ống khi mùa mưa mực nước ngầm dâng cao).",
            "- $p_{\\max}$ (kPa): Áp lực ngang lớn nhất ở chân thành bể (tổ hợp áp lực đất chủ động + nước ngầm ngoài bể hoặc áp lực thủy tĩnh nước trong bể); $M_{\\text{thành}}$ (kN·m/m): Mô men uốn lớn nhất trên bản thành bể.",
            "- $\\mu_{\\min} = 0.2\\%$: Hàm lượng cốt thép cấu tạo tối thiểu đặt 2 lớp cho kết cấu chứa chất lỏng nhằm hạn chế bề rộng vết nứt và chống thấm tuyệt đối.",
        ]
    )
def build_load_transfer_memo(info: ProjectInfo, report: Any) -> str:
    """
    Thuyết minh chi tiết quy trình truyền tải trọng 4 cấp (Tĩnh tải, Hoạt tải -> Sàn/Thang/BC -> Dầm -> Cột -> Móng)
    theo TCVN 2737:2023, kèm thay số chuỗi cấu kiện bất lợi nhất, kiểm chứng bảo toàn (kể cả ψ_n) và giải thích ký hiệu.
    """
    tot_src_std = report.total_source_std_kN
    tot_src_des = report.total_source_des_kN
    tot_bc_std = report.total_at_beams_plus_col_std_kN
    tot_bc_des = report.total_at_beams_plus_col_des_kN
    tot_t1_std = report.total_at_t1_cols_std_kN
    tot_t1_des = report.total_at_t1_cols_des_kN
    tot_fnd_std = report.total_at_foundations_std_kN
    tot_fnd_des = report.total_at_foundations_des_kN
    psi_applied = bool(getattr(report, "live_load_reduction_applied", False))
    red_std = float(getattr(report, "live_load_reduction_std_kN", 0.0))
    red_des = float(getattr(report, "live_load_reduction_des_kN", 0.0))

    slab_line = ""
    if report.slab_items:
        s_max = max(report.slab_items, key=lambda x: x.total_des_kN)
        q_std_m2 = round(s_max.gk_kN_m2 + s_max.qk_kN_m2, 2)
        q_des_m2 = round(s_max.gd_kN_m2 + s_max.qd_kN_m2, 2)
        slab_line = (
            f"   - *Thay số ô sàn/thang bất lợi `{s_max.panel_id}` ({s_max.story_name}, {s_max.sub_type}, {s_max.work_mode}):* "
            f"Kích thước ${s_max.lx_m:.2f} \\times {s_max.ly_m:.2f}\\text{{ m}}$ ($A = {s_max.area_m2:.2f}\\text{{ m}}^2$, "
            f"$h_s = {s_max.thickness_mm}\\text{{ mm}}$, $r = l_2/l_1 = {s_max.aspect_ratio}$). "
            f"Tải quy đổi: $g_k = {s_max.gk_kN_m2:.2f}$, $q_k = {s_max.qk_kN_m2:.2f} \\Rightarrow p_{{tc}} = {q_std_m2:.2f}\\text{{ kN/m}}^2$; "
            f"$g_d = {s_max.gd_kN_m2:.2f}$, $q_d = {s_max.qd_kN_m2:.2f} \\Rightarrow p_{{tt}} = {q_des_m2:.2f}\\text{{ kN/m}}^2$. "
            f"Tổng tải: $P_{{tc}} = {s_max.total_std_kN:.1f}\\text{{ kN}}$; $P_{{tt}} = {s_max.total_des_kN:.1f}\\text{{ kN}}$ "
            f"(diện tích truyền lên 1 cạnh X: $A_X = {s_max.area_to_x_edge_m2:.2f}\\text{{ m}}^2$, 1 cạnh Y: $A_Y = {s_max.area_to_y_edge_m2:.2f}\\text{{ m}}^2$)."
        )

    stair_items = [s for s in report.slab_items if s.sub_type == "Cầu thang"]
    stair_line = ""
    if stair_items:
        st_tot_des = round(sum(s.total_des_kN for s in stair_items), 1)
        stair_line = (
            f"   - *Ô cầu thang bộ ({len(stair_items)} tầng áp dụng, phương vế {info.stairwell.span_direction}):* "
            f"Bản nghiêng $h_s = {info.stairwell.waist_mm}\\text{{ mm}}$ quy về hình chiếu bằng chia $\\cos\\alpha$ + bậc + hoạt tải $q_k = 3.0\\text{{ kN/m}}^2$, "
            f"tổng tải tính toán truyền lên dầm đỡ = **{st_tot_des:,.1f} kN**."
        )

    beam_line = ""
    if report.beam_items:
        b_max = max(report.beam_items, key=lambda x: x.total_des_kN)
        spec_part = (
            f", $g_{{\\text{{đặc biệt}},tt}} = {b_max.g_special_des_kN_m:.2f}\\text{{ kN/m}}$"
            if getattr(b_max, "g_special_des_kN_m", 0.0) > 0.0
            else ""
        )
        beam_line = (
            f"   - *Thay số dầm chịu tải lớn nhất `{b_max.full_id}` ({b_max.beam_type}, {b_max.b_mm}×{b_max.h_mm} mm, $L = {b_max.length_m:.2f}\\text{{ m}}$):* "
            f"$g_{{bt,tt}} = {b_max.g_self_des_kN_m:.2f}\\text{{ kN/m}}$, "
            f"$g_{{tường,tt}} = {b_max.g_wall_des_kN_m:.2f}\\text{{ kN/m}}$, "
            f"$g_{{sàn,tt}} = {b_max.g_slab_des_kN_m:.2f}\\text{{ kN/m}}${spec_part}, "
            f"$q_{{sàn,tt}} = {b_max.q_slab_des_kN_m:.2f}\\text{{ kN/m}}$ "
            f"$\\Rightarrow w_{{tt}} = {b_max.total_line_des_kN_m:.2f}\\text{{ kN/m}}$ "
            f"(Tổng tải dọc dầm $P_{{dầm,tt}} = {b_max.total_des_kN:.1f}\\text{{ kN}}$). "
            f"Phản lực truyền về mỗi đầu cột `{b_max.end_node_i}` và `{b_max.end_node_j}`: "
            f"$R_{{tt}} = {b_max.reaction_each_end_des_kN:.1f}\\text{{ kN}}$."
        )

    col_line = ""
    t1_cols = [c for c in report.column_story_items if c.story_index == 0]
    if t1_cols:
        c_max = max(t1_cols, key=lambda x: x.cum_des_kN)
        col_chain = [c for c in report.column_story_items if c.axis_id == c_max.axis_id]
        col_chain.sort(key=lambda x: x.story_index, reverse=True)
        chain_str = " → ".join(f"{c.story_tag}: {c.cum_des_kN:.1f} kN" for c in col_chain)
        psi_col_note = f", $\\psi_n = {getattr(c_max, 'psi_n', 1.0):.3f}$" if psi_applied else ""
        col_line = (
            f"   - *Thay số cột chịu tải lớn nhất tại trục `{c_max.axis_id}` ({c_max.position_type}, T1 tiết diện {c_max.b_mm}×{c_max.h_mm} mm{psi_col_note}):* "
            f"Tải cộng dồn từ mái xuống chân cột: {chain_str}. "
            f"Tại chân cột `{c_max.col_full_id}`: $N_{{tc}} = {c_max.cum_std_kN:.1f}\\text{{ kN}}$ "
            f"(Tĩnh tải {c_max.cum_dead_std_kN:.1f} kN + Hoạt tải {c_max.cum_live_std_kN:.1f} kN); "
            f"$N_{{tt}} = {c_max.cum_des_kN:.1f}\\text{{ kN}}$."
        )

    fnd_line = ""
    if report.foundation_items:
        f_max = max(report.foundation_items, key=lambda x: x.N_design_total_kN)
        fnd_line = (
            f"   - *Thay số móng bất lợi nhất `{f_max.foundation_id}` ({f_max.foundation_type}, trục `{f_max.axes_included}`):* "
            f"$N_{{0,tc}} = {f_max.N_std_total_kN:.1f}\\text{{ kN}}$, "
            f"$N_{{0,tt}} = {f_max.N_design_total_kN:.1f}\\text{{ kN}}$ "
            f"(chiếm **{f_max.share_pct:.1f}%** tổng tải trọng đứng truyền xuống nền móng)."
        )

    src_lines = []
    for src_name, v_std in report.source_totals_std_kN.items():
        v_des = report.source_totals_des_kN.get(src_name, 0.0)
        pct_des = round(100.0 * v_des / max(tot_src_des, 1e-6), 1)
        src_lines.append(
            f"   - *{src_name}:* Tiêu chuẩn = {v_std:,.1f} kN | Tính toán = {v_des:,.1f} kN ({pct_des:.1f}%)."
        )

    bal_status = "ĐẠT (BẢO TOÀN 100%)" if report.balance_ok else "CẦN RÀ SOÁT SAI SỐ"
    red_std_note = f" + Giảm HT $\\psi_n$ (**{red_std:,.1f} kN**)" if psi_applied and red_std > 0 else ""
    red_des_note = f" + Giảm HT $\\psi_n$ (**{red_des:,.1f} kN**)" if psi_applied and red_des > 0 else ""

    lines = [
        "**Thuyết minh Chi tiết Sơ đồ Truyền Tải trọng toàn công trình (Tĩnh tải, Hoạt tải → Sàn/Thang/BC → Dầm → Cột → Móng)**",
        f"1. **Cơ cấu nguồn tải trọng đứng toàn công trình (TCVN 2737:2023, $\\gamma_n = {report.gamma_n}$):**",
        *src_lines,
        f"   - **Tổng tải đứng toàn nhà (đầu vào):** $\\sum P_{{tc}} = {tot_src_std:,.1f}\\text{{ kN}}$; $\\sum P_{{tt}} = {tot_src_des:,.1f}\\text{{ kN}}$.",
        "2. **Cấp 1 — Truyền tải từ Tĩnh tải, Hoạt tải, Tường ngăn sàn & Tải đặc biệt vào Bản sàn, Cầu thang, Ban công:**",
        "   - *Sàn 2 phương ($r = l_2/l_1 \\le 2$):* Phân chia theo đường phân giác $45^\\circ$ từ 4 góc ô sàn. "
        "Cạnh ngắn nhận 2 dải tam giác $A_{\\Delta} = \\frac{l_1^2}{4}$; "
        "cạnh dài nhận 2 dải hình thang $A_{\\text{thang}} = \\frac{l_1 (2 l_2 - l_1)}{4}$ "
        "(kiểm tra bảo toàn: $2 A_{\\Delta} + 2 A_{\\text{thang}} \\equiv l_1 l_2$).",
        "   - *Sàn 1 phương ($r > 2$ hoặc 2 cạnh đỡ đối diện):* Toàn bộ tải truyền 50%–50% về 2 dầm đỡ song song.",
        "   - *Ban công công xôn:* Toàn bộ tải sàn ban công ($A_{bc} = B \\cdot L_{cx}$) + tải đường lan can mép ngoài truyền về dầm biên đỡ công xôn.",
        *([slab_line] if slab_line else []),
        *([stair_line] if stair_line else []),
        "3. **Cấp 2 — Tổng hợp tải trên Hệ Dầm (`DC`, `DD`, `DP`) và truyền phản lực về đầu Cột:**",
        "   - Công thức tổng tải phân bố trên 1 mét dài dầm: "
        "$w_{tc} = g_{bt,tc} + g_{tường,tc} + g_{sàn,tc} + q_{sàn,tc}$; "
        "$w_{tt} = (1.1 g_{bt,tc} + g_{tường,tt} + g_{sàn,tt} + q_{sàn,tt}) \\cdot \\gamma_n$ (kể cả tường trên dầm phụ `DP`).",
        "   - Phản lực truyền về mỗi nút cột đầu dầm: $R_i = R_j = 0.5 \\cdot w \\cdot L$ (phản lực 2 đầu dầm phụ `DP` phân bổ về các nút cột bao quanh theo nguyên lý đòn bẩy).",
        *([beam_line] if beam_line else []),
        "4. **Cấp 3 — Cộng dồn lực dọc trong Hệ Cột từ Tầng Mái xuống Tầng Trệt (`C{X}-{Y}-T{k}`):**",
        "   - Công thức truy hồi từ trên xuống: "
        "$N_{k} = N_{k+1} + \\sum R_{\\text{dầm},k} + G_{\\text{cột},k}$"
        + (" (nhân hệ số giảm hoạt tải $\\psi_n$ theo số tầng cho phần hoạt tải cộng dồn)." if psi_applied else "."),
        *([col_line] if col_line else []),
        f"5. **Cấp 4 — Truyền xuống Hệ Móng (`{info.soil.foundation_type}`) & Kiểm chứng Bảo toàn Tải trọng (Audit):**",
        *([fnd_line] if fnd_line else []),
        f"   - *Đối chiếu tổng tải Tiêu chuẩn (SLS):* Nguồn đầu vào = **{tot_src_std:,.1f} kN** | "
        f"Tổng Dầm + BT Cột = **{tot_bc_std:,.1f} kN** | Tổng Cột T1 = **{tot_t1_std:,.1f} kN** | "
        f"Tổng Móng = **{tot_fnd_std:,.1f} kN**{red_std_note} ($|\\Delta| = {report.balance_err_std_kN:.3f}\\text{{ kN}}$).",
        f"   - *Đối chiếu tổng tải Tính toán (ULS):* Nguồn đầu vào = **{tot_src_des:,.1f} kN** | "
        f"Tổng Dầm + BT Cột = **{tot_bc_des:,.1f} kN** | Tổng Cột T1 = **{tot_t1_des:,.1f} kN** | "
        f"Tổng Móng = **{tot_fnd_des:,.1f} kN**{red_des_note} ($|\\Delta| = {report.balance_err_des_kN:.3f}\\text{{ kN}}$) "
        f"$\\Rightarrow$ Kết luận kiểm soát: **{bal_status}**.",
        "**Giải thích ký hiệu & ý nghĩa thông số (Truyền tải trọng):**",
        "- $A_{\\Delta}, A_{\\text{thang}}$ (m²): Diện tích tam giác và hình thang truyền tải của ô sàn 2 phương khi kẻ đường phân giác $45^\\circ$ từ 4 góc ô sàn; $A_{bc}$ (m²): Diện tích mặt bằng bản ban công công xôn.",
        "- $g_{bt}, g_{tường}, g_{sàn}, q_{sàn}$ (kN/m): Các thành phần tải trọng phân bố dọc dầm do bản thân bê tông dầm, tường xây trên dầm (lưới & DP), tĩnh tải sàn/thang/tường ngăn và hoạt tải truyền vào.",
        "- $w_{tc}, w_{tt}$ (kN/m): Tổng tải trọng phân bố tiêu chuẩn và tính toán trên dầm; $R_i, R_j$ (kN): Phản lực gối truyền từ 2 đầu nhịp dầm xuống đầu cột.",
        "- $N_k, N_{k+1}$ (kN): Lực nén dọc cộng dồn tại chân cột tầng $k$ và tầng $k+1$ ngay phía trên; $G_{\\text{cột},k}$ (kN): Trọng lượng bản thân đoạn cột tầng $k$; $\\psi_n$: Hệ số giảm hoạt tải theo số tầng.",
        "- $N_{0,tc}, N_{0,tt}$ (kN): Tổng lực nén tiêu chuẩn và tính toán truyền xuống cổ móng/đài cọc; $|\\Delta|$ (kN): Sai số bảo toàn tải trọng giữa tổng nguồn tải đầu vào và tổng tải xuống nền móng (+ phần giảm $\\psi_n$ nếu bật).",
    ]
    return "\n".join(lines)


def build_column_eccentric_layout_memo(info: ProjectInfo) -> str:
    """Thuyết minh quy tắc định vị Cột lệch biên, xoay tiết diện 0°/90° & đồng bộ sang Móng (TCVN 5574:2018)."""
    from core.geometry.layout_resolver import sync_column_layout_with_grid

    cmap = sync_column_layout_with_grid(info)
    n_tot = len(cmap)
    n_act = sum(1 for r in cmap.values() if bool(r.get("active", True)))
    n_rot = sum(1 for r in cmap.values() if bool(r.get("active", True)) and int(r.get("orientation_deg", 0) or 0) == 90)
    return (
        f"#### 📝 Thuyết minh Định vị Cột lệch biên & Xoay tiết diện (TCVN 5574:2018)\n\n"
        f"- **Quy mô hệ cột:** Đang kích hoạt **{n_act} / {n_tot}** giao trục (có **{n_rot}** cột xoay 90° cạnh dài dọc Y).\n"
        f"- **Nguyên tắc ép mép biên (Geometric SSOT):**\n"
        f"  1. **Cột góc:** Ép phẳng mép ngoài vào trong đất theo cả 2 trục biên ($\\Delta x = \\pm d_x/2,\\; \\Delta y = \\pm d_y/2$), đảm bảo không lấn ranh đất liền kề.\n"
        f"  2. **Cột biên:** Ép phẳng mép ngoài vào trong đất theo 1 trục biên, phương còn lại đặt đồng tâm trục.\n"
        f"  3. **Cột giữa:** Đặt đồng tâm giao trục ($\\Delta x = 0,\\; \\Delta y = 0$).\n"
        f"- **Ảnh hưởng đến thiết kế:** Khi đổi tiết diện hoặc xoay $0^\\circ/90^\\circ$, độ cứng uốn $I_x, I_y$ thay đổi theo phương chịu gió; đồng thời Móng, Giằng móng và Đà kiềng ở Tab 5 tự động kế thừa chính xác tâm cột thực để tính độ lệch tâm móng biên $e_x, e_y$ theo **TCVN 9362:2012** & **TCVN 10304:2025**."
    )


def build_beam_span_and_cantilever_memo(info: ProjectInfo) -> str:
    """Thuyết minh quy tắc căn biên Dầm biên/Dầm giữa & Sơ bộ chiều cao Dầm vượt nhịp khi bỏ cột (TCVN 5574:2018)."""
    from core.geometry.layout_resolver import get_effective_continuous_beam_span_m

    bridged = []
    if info.stories:
        for bm in info.stories[0].beams:
            if bm.active and not bm.is_secondary:
                eff_l, is_br = get_effective_continuous_beam_span_m(info, bm)
                if is_br:
                    bridged.append(f"`{bm.label}` (L_vượt = {eff_l:.2f} m)")
    br_line = (
        f"- **Cảnh báo Dầm vượt nhịp (không có cột đỡ giữa):** Đang phát hiện **{len(bridged)}** đoạn dầm vượt nhịp ({', '.join(bridged[:6])}). Hệ thống tự tính chiều cao sơ bộ theo tổng nhịp vượt $h \\approx (1/10 \\div 1/12) L_{{\\text{{vượt}}}}$ để kiểm soát võng TTGH2.\n"
        if bridged
        else "- **Hệ dầm hiện hành:** Toàn bộ các đoạn dầm lưới đều có cột đỡ tại 2 đầu nhịp.\n"
    )
    return (
        "#### 📝 Thuyết minh Căn biên Dầm & Sơ bộ Dầm vượt nhịp (TCVN 5574:2018)\n\n"
        "- **Quy tắc căn mép Dầm biên:** Mép ngoài dầm biên luôn ép phẳng sát mép ngoài cột biên/cột góc và đường biên đất ($\\Delta = \\pm b_{\\text{dầm}}/2$) để tường bao che xây đúng tâm/mép dầm, không bị hẫng lên bản sàn và phẳng cốp pha mặt ngoài.\n"
        "- **Quy tắc Dầm giữa & Dầm phụ:** Đặt đồng tâm đường trục lưới (hoặc vị trí cắt ô sàn).\n"
        + br_line
        + "- **Tiêu chuẩn áp dụng:** **TCVN 5574:2018** (Mục 8.1 & 8.2 — kiểm tra bền uốn/cắt và kiểm soát độ võng dài hạn $[f] = L/250$)."
    )
