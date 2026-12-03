"""Thiết kế các cấu kiện phụ nhà phố: Lanh tô cửa và Bể nước ngầm / Bể tự hoại BTCT."""

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict

from config.materials import calc_alpha_R, get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_slab_rebar_area_mm2_per_m
from core.design.beam_design import design_beam
from core.loads.dead_live_load import calc_wall_line_load


@dataclass
class LintelDesignResult:
    lintel_id: str
    clear_span_m: float
    calc_span_m: float
    b_mm: int
    h_mm: int
    q_design_kN_m: float
    M_max_kNm: float
    V_max_kN: float
    top_rebar: str
    bot_rebar: str
    stirrup: str
    overall_status: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.setdefault("kind", "lintel")
        return d


@dataclass
class UndergroundTankResult:
    tank_id: str
    tank_type: str               # "Bể nước ngầm" | "Bể tự hoại"
    inner_L_m: float
    inner_B_m: float
    inner_H_m: float
    volume_m3: float
    wall_thick_mm: int
    bottom_thick_mm: int
    top_thick_mm: int
    # Kiểm tra đẩy nổi (chống trồi khi bể rỗng & mực nước ngầm cao)
    self_weight_kN: float
    buoyancy_force_kN: float
    buoyancy_safety_factor: float
    buoyancy_ok: bool
    # Nội lực & thép (bố trí 2 lớp chống thấm)
    p_wall_max_kPa: float
    M_wall_kNm_m: float
    wall_rebar_label: str
    bottom_rebar_label: str
    top_rebar_label: str
    overall_status: str
    note: str = ""
    a_crc_wall_mm: float = 0.0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.setdefault("kind", "tank")
        return d


def design_lintel(
    lintel_id: str,
    clear_span_m: float,
    wall_thickness_mm: int,
    wall_height_above_m: float,
    lintel_h_mm: int,
    concrete_grade: str,
    main_rebar_grade: str,
    stirrup_rebar_grade: str,
    slab_line_load_kN_m: float = 0.0,
) -> LintelDesignResult:
    """
    Tính Lanh tô trên cửa đi/cửa sổ:
    - Chiều dài kê gối mỗi đầu >= 0.20m (hoặc 0.25m với cửa rộng >= 2m).
    - Tải tường xét hiệu ứng vòm: chiều cao tường tính toán h_eq = min(h_tuong, L_tt / 2) nếu không có tải sàn đè trực tiếp.
    - Kiểm tra đầy đủ cả chịu uốn & chịu cắt (TCVN 5574:2018 §8.1.3.3) cho cả lanh tô tường 100mm và 200mm.
    """
    bearing = 0.25 if clear_span_m >= 2.0 else 0.20
    calc_span_m = round(clear_span_m + bearing, 2)  # Khoảng cách tâm gối

    h_wall_eff = wall_height_above_m if slab_line_load_kN_m > 0 else min(wall_height_above_m, calc_span_m / 2.0)
    wall_load = calc_wall_line_load(h_wall_eff, wall_thickness_mm)["gd_kN_m"]
    lintel_sw = (wall_thickness_mm / 1000.0) * (lintel_h_mm / 1000.0) * 25.0 * 1.1
    q_des = round(wall_load + lintel_sw + slab_line_load_kN_m, 2)

    M_max = round(q_des * (calc_span_m ** 2) / 8.0, 2)
    V_max = round(0.5 * q_des * calc_span_m, 2)

    if wall_thickness_mm < 150:
        conc = get_concrete(concrete_grade)
        rebar = get_rebar(main_rebar_grade)
        stir = get_rebar(stirrup_rebar_grade)
        alpha_r = calc_alpha_R(rebar.name)
        b_mm = float(wall_thickness_mm)
        h0 = max(60.0, float(lintel_h_mm) - 25.0)
        alpha_m = (M_max * 1e6) / (conc.Rb * b_mm * (h0 ** 2))
        notes = [f"Mỗi đầu gác tường ≥ {int(bearing * 1000)}mm"]

        if alpha_m <= alpha_r:
            xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
            as_req = max((xi * conc.Rb * b_mm * h0) / rebar.Rs, 0.0015 * b_mm * h0)
            chosen_d = 16
            flex_ok = False
            for d in [10, 12, 14, 16]:
                if 2 * REBAR_CATALOG[d].area_mm2 >= as_req - 1e-6:
                    chosen_d = d
                    flex_ok = True
                    break
            bot_lbl = f"2Ø{chosen_d}" if flex_ok else f"2Ø16 (thiếu As={as_req:.0f}mm²)"
            top_lbl = "2Ø10"

            # Kiểm tra chịu cắt TCVN 5574:2018 §8.1.3.3 (tối ưu hình chiếu vết nứt C trong [h0, 2h0])
            Q_crush_kN = (0.3 * conc.Rb * b_mm * h0) / 1000.0
            stir_lbl = "Ø8a100"
            shear_ok = False
            best_Qu = 0.0
            for d_st, s_st in [(6, 150), (6, 100), (8, 100)]:
                if s_st > min(int(0.5 * lintel_h_mm), 150):
                    continue
                asw = 2.0 * REBAR_CATALOG[d_st].area_mm2
                q_sw = (stir.Rsw * asw) / float(s_st)
                mb = 1.5 * conc.Rbt * b_mm * (h0 ** 2)
                c_opt = math.sqrt(mb / max(0.75 * q_sw, 1e-6))
                c_eff = max(h0, min(2.0 * h0, c_opt))
                Qb = min(2.5 * conc.Rbt * b_mm * h0, max(0.5 * conc.Rbt * b_mm * h0, mb / c_eff))
                Qsw = 0.75 * q_sw * c_eff
                Qu_kN = min(Qb + Qsw, 0.3 * conc.Rb * b_mm * h0) / 1000.0
                best_Qu = Qu_kN
                stir_lbl = f"Ø{d_st}a{s_st}"
                if V_max <= Q_crush_kN + 1e-6 and V_max <= Qu_kN + 1e-6:
                    shear_ok = True
                    break

            if not flex_ok:
                notes.append("Vượt diện tích thép tối đa 2Ø16 — tăng chiều cao lanh tô")
            if not shear_ok:
                notes.append(f"Không đạt chịu cắt (V={V_max:.1f} > Qu={best_Qu:.1f} kN) — tăng h lanh tô")
            status = "ĐẠT" if (flex_ok and shear_ok) else "KHÔNG ĐẠT"
            note = "; ".join(notes)
        else:
            bot_lbl, top_lbl, stir_lbl, status = "KHÔNG ĐẠT", "-", "-", "KHÔNG ĐẠT"
            note = "Vượt khả năng chịu uốn — cần tăng chiều cao lanh tô"
    else:
        res = design_beam(
            beam_id=lintel_id,
            story_name="Cấu kiện phụ",
            span_m=calc_span_m,
            b_mm=wall_thickness_mm,
            h_mm=lintel_h_mm,
            M_left_neg_kNm=0.0,
            M_mid_pos_kNm=M_max,
            M_right_neg_kNm=0.0,
            V_max_kN=V_max,
            concrete_grade=concrete_grade,
            main_rebar_grade=main_rebar_grade,
            stirrup_rebar_grade=stirrup_rebar_grade,
        )
        top_lbl = res.top_left.rebar_label
        bot_lbl = res.bot_mid.rebar_label
        stir_lbl = res.shear.label
        status = res.overall_status
        note = f"Mỗi đầu gác tường ≥ {int(bearing * 1000)}mm"

    return LintelDesignResult(
        lintel_id=lintel_id,
        clear_span_m=clear_span_m,
        calc_span_m=calc_span_m,
        b_mm=wall_thickness_mm,
        h_mm=lintel_h_mm,
        q_design_kN_m=q_des,
        M_max_kNm=M_max,
        V_max_kN=V_max,
        top_rebar=top_lbl,
        bot_rebar=bot_lbl,
        stirrup=stir_lbl,
        overall_status=status,
        note=note,
    )


def _calc_tank_crack_width_long_mm(
    moment_design_kNm_m: float,
    thick_mm: int,
    diam_mm: int,
    spacing_mm: int,
    Rbt_ser: float,
    Eb: float,
    rebar_grade: str = "CB300-V",
) -> float:
    """Tính bề rộng khe nứt dài hạn a_crc,dh (mm) cho bản bể chứa nước chống thấm (Bảng 4 TCVN 5574:2018: <= 0.20mm)."""
    m_ser = abs(float(moment_design_kNm_m)) / 1.15
    m_long = 0.90 * m_ser
    if m_ser <= 0.05:
        return 0.0
    h = float(thick_mm)
    h0 = max(60.0, h - 30.0 - 0.5 * diam_mm)
    as_t = get_slab_rebar_area_mm2_per_m(diam_mm, spacing_mm)
    es = 200000.0
    alpha_s = es / max(Eb, 10000.0)
    # Tiết diện quy đổi 2 lớp đối xứng
    I_red = 1000.0 * (h ** 3) / 12.0 + 2.0 * alpha_s * as_t * ((0.5 * h - 30.0 - 0.5 * diam_mm) ** 2)
    W_pl = 1.3 * (I_red / (0.5 * h))
    M_crc = (Rbt_ser * W_pl) / 1e6
    if m_ser <= M_crc + 1e-4:
        return 0.0

    Eb_long = Eb / 3.0
    alpha_s1 = es / max(Eb_long, 5000.0)
    A_q = 500.0
    B_q = 2.0 * alpha_s1 * as_t
    C_q = -alpha_s1 * as_t * (h0 + 30.0 + 0.5 * diam_mm)
    x_m = max(0.10 * h0, min(0.75 * h0, (-B_q + math.sqrt(max(0.0, B_q * B_q - 4.0 * A_q * C_q))) / (2.0 * A_q)))
    z_s = max(0.5 * h0, h0 - x_m / 3.0)
    sigma_s_long = (m_long * 1e6) / max(as_t * z_s, 1.0)
    psi_s = max(0.20, min(1.0, 1.0 - 0.8 * (M_crc / max(m_long, 1e-6)))) if m_long > M_crc else 0.35
    h_bt = min(max(60.0, h - x_m), 0.5 * h)
    l_s = max(100.0, 10.0 * diam_mm, min(400.0, 40.0 * diam_mm, 0.5 * (1000.0 * h_bt / as_t) * diam_mm))
    phi_2 = 0.8 if str(rebar_grade).endswith("-T") else 0.5
    return round(1.4 * phi_2 * 1.0 * psi_s * (sigma_s_long / es) * l_s, 3)


def _select_tank_mesh(
    moment_kNm_m: float,
    thick_mm: int,
    Rb: float,
    Rs: float,
    alpha_R: float,
    Rbt_ser: float = 1.55,
    Eb: float = 30000.0,
    rebar_grade: str = "CB300-V",
    a_crc_limit_mm: float = 0.20,
) -> tuple[str, bool, float]:
    """Chọn lưới thép 2 lớp chống thấm đạt cả cường độ TTGH1 và khe nứt dài hạn <= 0.20mm (Bảng 4 TCVN 5574:2018)."""
    h0 = float(thick_mm - 30 - 6)
    as_min = 0.002 * 1000.0 * h0  # Hàm lượng tối thiểu 0.2% chống nứt thấm
    alpha_m = (moment_kNm_m * 1e6) / (Rb * 1000.0 * (h0 ** 2)) if moment_kNm_m > 0 else 0.0
    if alpha_m > alpha_R:
        return "KHÔNG ĐẠT (Tăng chiều dày)", False, 9.99
    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_req = max((xi * Rb * 1000.0 * h0) / Rs, as_min)

    last_acrc = 0.0
    for d in [10, 12, 14]:
        for s in [150, 120, 100]:
            if get_slab_rebar_area_mm2_per_m(d, s) >= as_req - 1e-6:
                acrc = _calc_tank_crack_width_long_mm(moment_kNm_m, thick_mm, d, s, Rbt_ser, Eb, rebar_grade)
                last_acrc = acrc
                if acrc <= a_crc_limit_mm + 1e-4:
                    return f"Ø{d}a{s} (2 lớp)", True, acrc
    return f"Ø14a100 (Vượt nứt a_crc={last_acrc:.2f}mm)", False, last_acrc


def design_underground_tank(
    tank_id: str,
    tank_type: str,
    inner_L_m: float,
    inner_B_m: float,
    inner_H_m: float,
    wall_thick_mm: int = 200,
    bottom_thick_mm: int = 200,
    top_thick_mm: int = 150,
    groundwater_depth_m: float = 0.5,
    surface_surcharge_kPa: float = 5.0,
    concrete_grade: str = "B25",
    rebar_grade: str = "CB300-V",
) -> UndergroundTankResult:
    """
    Thiết kế Bể nước ngầm / Bể tự hoại BTCT toàn khối đặt dưới nền trệt nhà phố:
    - Kiểm tra ổn định chống đẩy nổi khi bể rỗng (K_dn >= 1.15).
    - Tính áp lực ngang lớn nhất giữa TH1 (bể đầy nước) & TH2 (bể rỗng chịu áp lực đất tĩnh K0=0.55 + nước ngầm + hoạt tải γf=1.3).
    - Chọn cốt thép 2 lớp chống thấm đạt cả cường độ TTGH1 lẫn bề rộng khe nứt dài hạn a_crc <= 0.20 mm (Bảng 4 TCVN 5574:2018).
    """
    conc = get_concrete(concrete_grade)
    rebar = get_rebar(rebar_grade)
    alpha_r = calc_alpha_R(rebar.name)

    tw = wall_thick_mm / 1000.0
    tb = bottom_thick_mm / 1000.0
    tt = top_thick_mm / 1000.0

    L_out = inner_L_m + 2.0 * tw
    B_out = inner_B_m + 2.0 * tw
    H_out = inner_H_m + tb + tt
    vol = round(inner_L_m * inner_B_m * inner_H_m, 2)

    # 1. Kiểm tra đẩy nổi khi bể rỗng
    v_conc = (L_out * B_out * H_out) - (inner_L_m * inner_B_m * inner_H_m)
    self_weight_kN = round(v_conc * 25.0, 1)
    h_submerged = max(0.0, H_out - groundwater_depth_m)
    buoyancy_kN = round(L_out * B_out * h_submerged * 10.0, 1)
    k_buoy = round(self_weight_kN / buoyancy_kN, 2) if buoyancy_kN > 1e-3 else 9.99
    buoy_ok = k_buoy >= 1.15

    # 2. Áp lực ngang lên thành bể hộp cứng (kPa): dùng áp lực tĩnh K0 = 0.55 & hoạt tải nền γf = 1.3 (TCVN 2737:2023)
    p_in_water = 1.1 * 10.0 * inner_H_m
    K0 = 0.55
    h_w_wall = max(0.0, inner_H_m - groundwater_depth_m)
    p_out_soil_water = (
        1.2 * (K0 * 18.0 * inner_H_m + (1.0 - K0) * 10.0 * h_w_wall)
        + 1.3 * K0 * surface_surcharge_kPa
    )
    p_wall_max = round(max(p_in_water, p_out_soil_water), 2)

    # Mô men lớn nhất bản thành (tam giác + chữ nhật, ngàm tại đáy & khớp/ngàm tại nắp)
    M_wall = round(p_wall_max * (inner_H_m ** 2) / 14.0, 2)
    wall_lbl, ok_wall, acrc_wall = _select_tank_mesh(
        M_wall, wall_thick_mm, conc.Rb, rebar.Rs, alpha_r, conc.Rbtn, conc.Eb, rebar.name, 0.20
    )

    # 3. Đáy bể (chịu áp lực đẩy nổi + phản lực đất nền)
    l_min_plan = min(inner_L_m, inner_B_m)
    q_bot = max(1.2 * 10.0 * h_submerged, (self_weight_kN * 1.1 + vol * 10.0 * 1.1) / (L_out * B_out))
    M_bot = round(q_bot * (l_min_plan ** 2) / 12.0, 2)
    bot_lbl, ok_bot, acrc_bot = _select_tank_mesh(
        M_bot, bottom_thick_mm, conc.Rb, rebar.Rs, alpha_r, conc.Rbtn, conc.Eb, rebar.name, 0.20
    )

    # 4. Nắp bể (trọng lượng bản thân + hoàn thiện nền + hoạt tải γf = 1.3 theo TCVN 2737:2023)
    q_top = 1.1 * (tt * 25.0) + 1.3 * 1.2 + 1.3 * surface_surcharge_kPa
    M_top = round(q_top * (l_min_plan ** 2) / 12.0, 2)
    top_lbl, ok_top, acrc_top = _select_tank_mesh(
        M_top, top_thick_mm, conc.Rb, rebar.Rs, alpha_r, conc.Rbtn, conc.Eb, rebar.name, 0.20
    )

    notes = []
    if not buoy_ok:
        notes.append(f"Hệ số chống đẩy nổi K = {k_buoy} < 1.15 — cần mở rộng vấu đáy bể hoặc neo xuống đài/cọc")
    if not (ok_wall and ok_bot and ok_top):
        notes.append("Một số bản bể không đạt chịu lực hoặc vượt khe nứt chống thấm 0.20mm — cần tăng chiều dày")
    notes.append(
        f"Kiểm tra nứt chống thấm (Bảng 4 TCVN 5574:2018): a_crc max = {max(acrc_wall, acrc_bot, acrc_top):.3f} mm ≤ 0.20 mm; "
        f"dùng bê tông chống thấm W6–W8 & băng cản nước PVC mạch ngừng"
    )

    all_ok = buoy_ok and ok_wall and ok_bot and ok_top
    return UndergroundTankResult(
        tank_id=tank_id,
        tank_type=tank_type,
        inner_L_m=inner_L_m,
        inner_B_m=inner_B_m,
        inner_H_m=inner_H_m,
        volume_m3=vol,
        wall_thick_mm=wall_thick_mm,
        bottom_thick_mm=bottom_thick_mm,
        top_thick_mm=top_thick_mm,
        self_weight_kN=self_weight_kN,
        buoyancy_force_kN=buoyancy_kN,
        buoyancy_safety_factor=k_buoy,
        buoyancy_ok=buoy_ok,
        p_wall_max_kPa=p_wall_max,
        M_wall_kNm_m=M_wall,
        wall_rebar_label=wall_lbl,
        bottom_rebar_label=bot_lbl,
        top_rebar_label=top_lbl,
        overall_status="ĐẠT" if all_ok else "CẢNH BÁO / KHÔNG ĐẠT",
        note="; ".join(notes),
        a_crc_wall_mm=round(max(acrc_wall, acrc_bot, acrc_top), 3),
    )
