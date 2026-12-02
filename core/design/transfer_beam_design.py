"""
Thiết kế kết cấu Dầm chuyển / Cột cấy chuẩn TCVN 5574:2018:
1. Bản thân Cột cấy (bắt đầu từ Tầng 2 trở lên đặt trên dầm chuyển): tính nén lệch tâm (`design_column`).
2. Cốt treo chống giật đứt tại nút giao Cột cấy – Dầm chuyển (vùng gia cường b_treo = h_c + 2*h_d):
   - Tính cốt đai treo kín (2 hoặc 4 nhánh) chịu toàn bộ lực tập trung chân cột cấy F_treo.
   - Tự động tính bổ sung cốt vai bò xiên 45° khi lực tập trung lớn hoặc vượt khả năng đai treo.
3. Kiểm tra nén cục bộ dưới chân cột cấy (TCVN 5574:2018 §8.1.5) & kiểm tra nén cắt dầm chuyển tại mép cột.
4. Tổng hợp khối lượng bê tông, ván khuôn & cốt thép cột cấy + cốt treo/vai bò đồng bộ BOQ ↔ BBS 11.7m.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, List

from config.materials import get_concrete, get_rebar
from config.rebar_catalog import REBAR_CATALOG, get_rebar_area_mm2
from core.design.column_design import design_column
from models.project_model import PlantedColumnConfig, ProjectInfo


@dataclass
class TransferBeamDesignResult:
    col_id: str
    kind: str
    transfer_beam_id: str
    transfer_beam_label: str
    transfer_story_index: int
    transfer_story_name: str
    start_story_index: int
    end_story_index: int
    story_range_label: str
    beam_direction: str
    axis_label: str
    span_index: int
    span_m: float
    pos_ratio: float
    pos_m: float
    x_m: float
    y_m: float
    beam_b_mm: int
    beam_h_mm: int
    col_b_mm: int
    col_h_mm: int
    n_stories_above: int
    total_col_height_m: float
    # Tải chân cột cấy truyền xuống dầm chuyển
    P_dead_std_kN: float
    P_live_std_kN: float
    P_total_std_kN: float
    P_total_des_kN: float
    # Kết quả thiết kế cột cấy
    col_rebar_label: str
    col_stirrup_label: str
    col_mu_pct: float
    col_status: str
    # Cốt treo & Vai bò tại nút giao dầm chuyển
    hanger_zone_width_mm: int
    Asw_hanger_req_mm2: float
    Asw_hanger_prov_mm2: float
    hanger_stirrup_diam_mm: int
    hanger_stirrup_legs: int
    hanger_stirrup_spacing_mm: int
    hanger_stirrup_count: int
    hanger_stirrup_label: str
    needs_bentup_bars: bool
    bentup_bar_count: int
    bentup_bar_diam_mm: int
    bentup_bar_label: str
    hanger_ok: bool
    # Kiểm tra nén cục bộ & nén cắt dầm chuyển
    sigma_loc_MPa: float
    Rb_loc_allow_MPa: float
    local_bearing_ok: bool
    V_edge_des_kN: float
    Q_crush_limit_kN: float
    beam_shear_crush_ok: bool
    beam_depth_ratio_ok: bool
    min_rec_beam_h_mm: int
    # Khối lượng đồng bộ BOQ / BBS
    col_concrete_m3: float
    col_formwork_m2: float
    col_rebar_kg: float
    hanger_rebar_kg: float
    overall_status: str
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def design_planted_column_transfer(
    info: ProjectInfo,
    pc: PlantedColumnConfig,
    full_res: Any = None,
) -> TransferBeamDesignResult | None:
    """Thiết kế 1 cột cấy & nút giao dầm chuyển chuẩn TCVN 5574:2018."""
    geom = info.get_planted_column_geometry(pc)
    if geom is None:
        return None
    loads = info.calc_planted_column_base_loads(pc)

    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)

    col_b = int(geom["col_b_mm"])
    col_h = int(geom["col_h_mm"])
    bm_b = int(geom["beam_b_mm"])
    bm_h = int(geom["beam_h_mm"])
    span_m = float(geom["span_m"])
    a_m = float(geom["a_m"])
    tot_h_col = float(loads["total_height_m"])

    from config.load_standards import IMPORTANCE_FACTORS

    gamma_n = float(IMPORTANCE_FACTORS.get(getattr(info, "importance_class", ""), 1.0))
    P_des = round(float(loads["total_des_kN"]) * gamma_n, 2)
    P_std = float(loads["total_std_kN"])

    # 1. Thiết kế bản thân cột cấy (tầng chân cột cấy là tầng chịu nén lớn nhất, thêm mô-men lệch tâm tối thiểu M = P * e_a)
    start_s = int(geom["start_s_idx"])
    h_seg_m = float(info.stories[start_s].height_m) if 0 <= start_s < len(info.stories) else 3.4
    e_min_m = max(0.02, (col_h / 1000.0) / 30.0, h_seg_m / 600.0)
    M_col_min = round(max(12.0, P_des * e_min_m * 1.35), 2)
    col_res = design_column(
        col_id=pc.col_id,
        story_name=geom["story_range_label"],
        height_m=h_seg_m,
        b_mm=col_b,
        h_mm=col_h,
        pairs_N_M=[(P_des, M_col_min)],
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        psi_length_factor=0.8,
    )

    # 2. Cốt treo chống giật đứt tại nút giao Cột cấy – Dầm chuyển (TCVN 5574:2018 §10.3)
    # Vùng đặt đai treo hai bên chân cột: b_treo = h_c + 2 * min(h_d, 600 mm)
    c_along = col_h if geom["beam_direction"] == "X" else col_b
    side_ext_mm = min(bm_h, 600)
    hanger_zone_mm = int(c_along + 2 * side_ext_mm)

    Rsw_MPa = max(140.0, float(r_stir.Rsw))
    # Lực treo thiết kế lấy 100% lực tập trung truyền qua vùng kéo cắt nút giao
    F_hanger_N = P_des * 1000.0
    Asw_req = F_hanger_N / Rsw_MPa

    # Chọn lưới đai treo kín (ưu tiên Ø8/Ø10/Ø12, 2 hoặc 4 nhánh, bước 50..100mm)
    legs_opts = [2, 4] if bm_b >= 250 else [2]
    best_hanger = None
    for legs in legs_opts:
        for d_st in (8, 10, 12):
            for sp in (100, 75, 50):
                # Số vòng đai nằm trong vùng 2 bên chân cột (trừ phần lõi cột chỉ đặt cấu tạo)
                n_side_each = max(3, int(math.floor(side_ext_mm / sp)))
                n_loops = 2 * n_side_each
                asw_prov = n_loops * legs * (math.pi * (d_st ** 2) / 4.0)
                if asw_prov >= Asw_req:
                    best_hanger = (d_st, legs, sp, n_loops, asw_prov)
                    break
            if best_hanger is not None:
                break
        if best_hanger is not None:
            break

    needs_bentup = False
    bent_n, bent_d = 0, 16
    bent_lbl = "Không yêu cầu (Đai treo đủ chịu lực)"
    if best_hanger is not None:
        d_st, legs, sp, n_loops, asw_prov = best_hanger
        # Nếu tải lớn >= 300 kN vẫn nên bố trí thêm 2 thanh vai bò gia cường chống nứt xiên cục bộ
        if P_des >= 300.0:
            needs_bentup = True
            bent_n, bent_d = 2, 16 if P_des < 450.0 else 18
            bent_lbl = f"{bent_n}Ø{bent_d} (Vai bò xiên 45° gia cường)"
    else:
        # Đai treo cực đại (Ø12a50, 4 nhánh nếu b>=250 else 2 nhánh) + bổ sung vai bò xiên 45°
        d_st = 12
        legs = 4 if bm_b >= 250 else 2
        sp = 50
        n_loops = 2 * max(3, int(math.floor(side_ext_mm / sp)))
        asw_prov = n_loops * legs * (math.pi * (d_st ** 2) / 4.0)
        needs_bentup = True
        F_rem_N = max(0.0, F_hanger_N - asw_prov * Rsw_MPa)
        As_bent_req = F_rem_N / max(2.0 * r_main.Rs * math.sin(math.radians(45.0)), 1.0)
        picked_b = False
        for nb in (2, 4):
            for db in (16, 18, 20, 22, 25):
                if get_rebar_area_mm2(db, nb) >= As_bent_req:
                    bent_n, bent_d = nb, db
                    picked_b = True
                    break
            if picked_b:
                break
        if not picked_b:
            bent_n, bent_d = 4, 25
        bent_lbl = f"{bent_n}Ø{bent_d} (Vai bò xiên 45°)"

    as_bent_prov_equiv = (
        2.0 * get_rebar_area_mm2(bent_d, bent_n) * math.sin(math.radians(45.0)) * (r_main.Rs / Rsw_MPa)
        if needs_bentup and bent_n > 0
        else 0.0
    )
    hanger_ok = (asw_prov + as_bent_prov_equiv) >= Asw_req * 0.999
    hanger_lbl = f"{n_loops} vòng Ø{d_st}a{sp} ({legs} nhánh, vùng {hanger_zone_mm} mm)"

    # 3. Kiểm tra nén cục bộ dưới chân cột cấy (TCVN 5574:2018 §8.1.5)
    a_loc1 = max(1.0, float(col_b * col_h))
    sigma_loc = round((P_des * 1000.0) / a_loc1, 2)
    # Hệ số tăng cường cục bộ phi_b = min(2.0, sqrt(A_loc2 / A_loc1)), với dầm rộng bm_b
    a_loc2 = float(max(bm_b, col_b) * (col_h + 2 * min(bm_b, col_h)))
    phi_b_loc = min(2.0, max(1.0, math.sqrt(a_loc2 / a_loc1)))
    Rb_loc_allow = round(0.75 * phi_b_loc * conc.Rb, 2)
    local_bearing_ok = sigma_loc <= Rb_loc_allow + 1e-4

    # 4. Kiểm tra nén cắt dầm chuyển tại mép cột cấy (TCVN 5574:2018 §8.1.3.1: Q <= 0.3 * Rb * b * h0)
    w_near = max((span_m - a_m) / max(span_m, 1e-6), a_m / max(span_m, 1e-6))
    V_edge_est = P_des * w_near
    if full_res is not None:
        for b_env in getattr(full_res, "all_beam_envelopes", None) or []:
            if getattr(b_env, "member_id", "") == geom["transfer_beam_id"]:
                V_edge_est = max(V_edge_est, float(getattr(b_env, "V_max_kN", 0.0) or 0.0))
                break
    h0_bm = max(150.0, float(bm_h) - 45.0)
    Q_crush_kN = round(0.30 * conc.Rb * float(bm_b) * h0_bm / 1000.0, 2)
    beam_shear_crush_ok = V_edge_est <= Q_crush_kN + 1e-4

    # Kiểm tra tỷ lệ chiều cao dầm chuyển (khuyến nghị h_d >= L/10 & >= 500 mm)
    min_rec_h = max(500, int(math.ceil((span_m * 1000.0 / 10.0) / 50.0) * 50))
    beam_depth_ok = bm_h >= int(min_rec_h * 0.90)

    # 5. Khối lượng bổ sung cho BOQ / BBS
    col_conc_m3 = round((col_b / 1000.0) * (col_h / 1000.0) * tot_h_col, 3)
    col_fw_m2 = round(2.0 * ((col_b + col_h) / 1000.0) * tot_h_col, 2)
    col_rebar_len_m = float(col_res.rebar_count) * (tot_h_col + 0.65)
    w_col_main = col_rebar_len_m * REBAR_CATALOG[col_res.rebar_diam_mm].weight_kg_per_m
    u_col_st = (2.0 * (max(100, col_b - 50) + max(100, col_h - 50)) + 200.0) / 1000.0
    n_col_st = int(math.ceil(tot_h_col / 0.15)) + 2
    w_col_st = n_col_st * u_col_st * REBAR_CATALOG[8].weight_kg_per_m
    col_rebar_kg = round(w_col_main + w_col_st, 2)

    u_hang_st = (2.0 * (max(100, bm_b - 50) + max(150, bm_h - 50)) + 220.0) / 1000.0
    extra_legs_len = (legs - 2) * (max(150, bm_h - 50) + 180.0) / 1000.0 if legs > 2 else 0.0
    w_hang = n_loops * (u_hang_st + extra_legs_len) * REBAR_CATALOG[d_st].weight_kg_per_m
    if needs_bentup and bent_n > 0:
        l_bent_m = (c_along + 2.0 * bm_h + 0.8 * 1000.0) / 1000.0
        w_hang += bent_n * l_bent_m * REBAR_CATALOG[bent_d].weight_kg_per_m
    hanger_rebar_kg = round(w_hang, 2)

    col_ok = "KHÔNG ĐẠT" not in str(col_res.overall_status).upper()
    all_ok = bool(col_ok and hanger_ok and local_bearing_ok and beam_shear_crush_ok)

    issues: List[str] = []
    if not col_ok:
        issues.append(f"Cột cấy {pc.col_id} quá tải (tăng tiết diện cột)")
    if not hanger_ok:
        issues.append("Cốt treo + vai bò chưa đủ chịu lực giật đứt")
    if not local_bearing_ok:
        issues.append(f"Nén cục bộ chân cột σ={sigma_loc} > {Rb_loc_allow} MPa (tăng tiết diện cột / mác BT)")
    if not beam_shear_crush_ok:
        issues.append(f"Nén cắt dầm chuyển V={V_edge_est:.1f} > 0.3·Rb·b·h0={Q_crush_kN:.1f} kN (tăng b×h dầm chuyển)")
    if not beam_depth_ok:
        issues.append(f"Khuyến nghị tăng chiều cao dầm chuyển h >= {min_rec_h} mm (hiện tại {bm_h} mm)")

    note_txt = (
        f"Đạt uốn-nén cột cấy, cốt treo chống giật đứt, nén cục bộ & nén cắt dầm chuyển; neo thép dọc cột cấy sâu >= 40d vào dầm chuyển."
        if not issues
        else "; ".join(issues)
    )

    return TransferBeamDesignResult(
        col_id=pc.col_id,
        kind="transfer_beam",
        transfer_beam_id=str(geom["transfer_beam_id"]),
        transfer_beam_label=str(geom["transfer_beam_label"]),
        transfer_story_index=int(geom["transfer_s_idx"]),
        transfer_story_name=str(geom["transfer_story_name"]),
        start_story_index=int(geom["start_s_idx"]),
        end_story_index=int(geom["end_s_idx"]),
        story_range_label=str(geom["story_range_label"]),
        beam_direction=str(geom["beam_direction"]),
        axis_label=str(geom["axis_label"]),
        span_index=int(geom["span_index"]),
        span_m=round(span_m, 2),
        pos_ratio=round(float(geom["pos_ratio"]), 2),
        pos_m=round(a_m, 2),
        x_m=round(float(geom["x_m"]), 3),
        y_m=round(float(geom["y_m"]), 3),
        beam_b_mm=bm_b,
        beam_h_mm=bm_h,
        col_b_mm=col_b,
        col_h_mm=col_h,
        n_stories_above=int(loads["n_stories_above"]),
        total_col_height_m=round(tot_h_col, 2),
        P_dead_std_kN=round(float(loads["g_std_kN"]), 2),
        P_live_std_kN=round(float(loads["q_std_kN"]), 2),
        P_total_std_kN=round(P_std, 2),
        P_total_des_kN=round(P_des, 2),
        col_rebar_label=str(col_res.rebar_label),
        col_stirrup_label=str(col_res.stirrup_label),
        col_mu_pct=round(float(col_res.mu_total_pct), 2),
        col_status=str(col_res.overall_status),
        hanger_zone_width_mm=hanger_zone_mm,
        Asw_hanger_req_mm2=round(Asw_req, 1),
        Asw_hanger_prov_mm2=round(asw_prov + as_bent_prov_equiv, 1),
        hanger_stirrup_diam_mm=d_st,
        hanger_stirrup_legs=legs,
        hanger_stirrup_spacing_mm=sp,
        hanger_stirrup_count=n_loops,
        hanger_stirrup_label=hanger_lbl,
        needs_bentup_bars=needs_bentup,
        bentup_bar_count=bent_n,
        bentup_bar_diam_mm=bent_d,
        bentup_bar_label=bent_lbl,
        hanger_ok=hanger_ok,
        sigma_loc_MPa=sigma_loc,
        Rb_loc_allow_MPa=Rb_loc_allow,
        local_bearing_ok=local_bearing_ok,
        V_edge_des_kN=round(V_edge_est, 2),
        Q_crush_limit_kN=Q_crush_kN,
        beam_shear_crush_ok=beam_shear_crush_ok,
        beam_depth_ratio_ok=beam_depth_ok,
        min_rec_beam_h_mm=min_rec_h,
        col_concrete_m3=col_conc_m3,
        col_formwork_m2=col_fw_m2,
        col_rebar_kg=col_rebar_kg,
        hanger_rebar_kg=hanger_rebar_kg,
        overall_status="ĐẠT" if all_ok else "KHÔNG ĐẠT",
        note=note_txt,
    )


def design_all_transfer_systems(
    info: ProjectInfo,
    full_res: Any = None,
) -> List[TransferBeamDesignResult]:
    """Thiết kế toàn bộ danh sách Cột cấy & Dầm chuyển đang bật trong dự án."""
    out: List[TransferBeamDesignResult] = []
    for pc in getattr(info, "planted_columns", None) or []:
        if not bool(getattr(pc, "enabled", True)):
            continue
        res = design_planted_column_transfer(info, pc, full_res=full_res)
        if res is not None:
            out.append(res)
    return out
