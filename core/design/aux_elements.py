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
        return asdict(self)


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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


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
    - Chiều dài kê gối mỗi đầu >= 0.20m (hoặc 0.25m với cửa rộng > 2m).
    - Tải tường xét hiệu ứng vòm: chiều cao tường tính toán h_eq = min(h_tuong, L_tt / 2) nếu không có tải sàn đè trực tiếp.
    """
    bearing = 0.25 if clear_span_m >= 2.0 else 0.20
    calc_span_m = round(clear_span_m + bearing, 2)  # Khoảng cách tâm gối

    h_wall_eff = wall_height_above_m if slab_line_load_kN_m > 0 else min(wall_height_above_m, calc_span_m / 2.0)
    wall_load = calc_wall_line_load(h_wall_eff, wall_thickness_mm)["gd_kN_m"]
    lintel_sw = (wall_thickness_mm / 1000.0) * (lintel_h_mm / 1000.0) * 25.0 * 1.1
    q_des = round(wall_load + lintel_sw + slab_line_load_kN_m, 2)

    M_max = round(q_des * (calc_span_m ** 2) / 8.0, 2)
    V_max = round(0.5 * q_des * calc_span_m, 2)

    # Với lanh tô tiết diện nhỏ (tường 100mm -> b=100mm), tính trực tiếp hoặc qua design_beam
    if wall_thickness_mm < 150:
        conc = get_concrete(concrete_grade)
        rebar = get_rebar(main_rebar_grade)
        alpha_r = calc_alpha_R(rebar.name)
        h0 = max(60.0, lintel_h_mm - 25.0)
        alpha_m = (M_max * 1e6) / (conc.Rb * wall_thickness_mm * (h0 ** 2))
        if alpha_m <= alpha_r:
            xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
            as_req = max((xi * conc.Rb * wall_thickness_mm * h0) / rebar.Rs, 0.0015 * wall_thickness_mm * h0)
            # Chọn 2 thanh Ø10/Ø12/Ø14
            chosen_d = 10
            for d in [10, 12, 14, 16]:
                if 2 * REBAR_CATALOG[d].area_mm2 >= as_req:
                    chosen_d = d
                    break
            ok = (2 * REBAR_CATALOG[chosen_d].area_mm2 >= as_req)
            bot_lbl = f"2Ø{chosen_d}"
            top_lbl = "2Ø10"
            stir_lbl = "Ø6a150"
            status = "ĐẠT" if ok else "KHÔNG ĐẠT"
            note = f"Mỗi đầu gác tường ≥ {int(bearing * 1000)}mm"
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


def _select_tank_mesh(moment_kNm_m: float, thick_mm: int, Rb: float, Rs: float, alpha_R: float) -> tuple[str, bool]:
    """Chọn lưới thép 1 lớp cho thành/đáy/nắp bể chống thấm (a0 = 30mm, tối thiểu Ø10a150)."""
    h0 = float(thick_mm - 30 - 6)
    as_min = 0.002 * 1000.0 * h0  # Bể chứa nước dùng hàm lượng tối thiểu 0.2% chống nứt thấm
    alpha_m = (moment_kNm_m * 1e6) / (Rb * 1000.0 * (h0 ** 2)) if moment_kNm_m > 0 else 0.0
    if alpha_m > alpha_R:
        return "KHÔNG ĐẠT (Tăng chiều dày)", False
    xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_req = max((xi * Rb * 1000.0 * h0) / Rs, as_min)

    for d in [10, 12, 14]:
        for s in [150, 120, 100]:
            if get_slab_rebar_area_mm2_per_m(d, s) >= as_req:
                return f"Ø{d}a{s} (2 lớp)", True
    return "Ø14a100 (Vượt giới hạn)", False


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
    - Tính áp lực ngang lớn nhất giữa TH1 (bể đầy nước) & TH2 (bể rỗng chịu áp lực đất + nước ngầm).
    - Chọn cốt thép 2 lớp chống thấm cho thành bể, đáy bể và nắp bể.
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

    # 2. Áp lực ngang lên thành bể (kPa)
    # TH1: Bể đầy nước bên trong (p_water = 1.1 * 10 * H)
    p_in_water = 1.1 * 10.0 * inner_H_m
    # TH2: Bể rỗng, đất chủ động (Ka = 0.45, gamma_đất = 18 kN/m3, gamma_đn = 10 kN/m3) + hoạt tải nền
    Ka = 0.45
    h_w_wall = max(0.0, inner_H_m - groundwater_depth_m)
    p_out_soil_water = 1.2 * (
        Ka * (18.0 * inner_H_m + surface_surcharge_kPa) + (1.0 - Ka) * 10.0 * h_w_wall
    )
    p_wall_max = round(max(p_in_water, p_out_soil_water), 2)

    # Mô men lớn nhất bản thành (tam giác + chữ nhật, ngàm tại đáy & khớp/ngàm tại nắp)
    M_wall = round(p_wall_max * (inner_H_m ** 2) / 14.0, 2)
    wall_lbl, ok_wall = _select_tank_mesh(M_wall, wall_thick_mm, conc.Rb, rebar.Rs, alpha_r)

    # 3. Đáy bể (chịu áp lực đẩy nổi + phản lực đất nền)
    l_min_plan = min(inner_L_m, inner_B_m)
    q_bot = max(1.2 * 10.0 * h_submerged, (self_weight_kN * 1.1 + vol * 10.0 * 1.1) / (L_out * B_out))
    M_bot = round(q_bot * (l_min_plan ** 2) / 12.0, 2)
    bot_lbl, ok_bot = _select_tank_mesh(M_bot, bottom_thick_mm, conc.Rb, rebar.Rs, alpha_r)

    # 4. Nắp bể (chịu trọng lượng bản thân + lớp hoàn thiện nền + hoạt tải sử dụng/gara)
    q_top = 1.1 * (tt * 25.0) + 1.3 * 1.2 + 1.2 * surface_surcharge_kPa
    M_top = round(q_top * (l_min_plan ** 2) / 12.0, 2)
    top_lbl, ok_top = _select_tank_mesh(M_top, top_thick_mm, conc.Rb, rebar.Rs, alpha_r)

    notes = []
    if not buoy_ok:
        notes.append(f"Hệ số chống đẩy nổi K = {k_buoy} < 1.15 — cần mở rộng vấu đáy bể hoặc neo xuống đài/cọc")
    if not (ok_wall and ok_bot and ok_top):
        notes.append("Một số bản bể không đạt chịu lực — cần tăng chiều dày thành/đáy/nắp")
    notes.append("Khuyến nghị dùng bê tông chống thấm W6–W8 & băng cản nước PVC mạch ngừng")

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
    )