"""Thiết kế Liên kết (Chân cột 2P, Nút khung Dầm-Cột, Dầm phụ & Nối cột tầng) và BOQ Nhà phố Khung thép."""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List

from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import (
    ANCHOR_BOLT_GRADES,
    BOLT_NET_AREA_MM2,
    HS_BOLT_GRADES,
    _design_endplate_moment_joint,
)
from core.steel.zamil_geometry import get_steel_material_params
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig


def design_townhouse_baseplate_2way(
    cfg: SteelTownhouseConfig,
    fem: Dict[str, Any],
    anchor_grade: str = "Cấp 8.8 (Bu-lông neo CĐC)",
    pedestal_Rb_MPa: float = 14.5,
) -> Dict[str, Any]:
    """Thiết kế liên kết Chân cột Nhà phố Khung thép chịu đồng thời (N, Vx, Vy, Mx, My)."""
    be = fem["base_envelope_2way"]
    sec_col = fem["geom"]["sec_col"]
    mat = get_steel_material_params(cfg.steel_grade)
    f_steel = float(mat["f_MPa"])
    ab = ANCHOR_BOLT_GRADES.get(anchor_grade, ANCHOR_BOLT_GRADES["Cấp 8.8 (Bu-lông neo CĐC)"])

    N_comp = max(50.0, float(be["N_comp_max_kN"]))
    N_uplift = abs(float(be["N_uplift_kN"]))
    V_res = math.hypot(float(be["Vx_max_kN"]), float(be["Vy_max_kN"]))
    Mx = abs(float(be["Mx_max_kNm"]))
    My = abs(float(be["My_max_kNm"]))
    M_res = math.hypot(Mx, My)
    is_fixed = str(cfg.base_support) == "Ngàm"

    h_c = int(round(sec_col.h_mm))
    b_c = int(round(sec_col.bf_mm))
    pad = 200 if is_fixed else 140
    L_bp = int(math.ceil((h_c + pad) / 20.0) * 20)
    B_bp = int(math.ceil((b_c + pad) / 20.0) * 20)
    A_bp = float(L_bp * B_bp)
    Wx_bp = float(B_bp * (L_bp ** 2) / 6.0)
    Wy_bp = float(L_bp * (B_bp ** 2) / 6.0)

    Rb_loc = round(1.35 * pedestal_Rb_MPa, 2)
    sigma_c = (N_comp * 1e3) / A_bp + (Mx * 1e6) / Wx_bp + (My * 1e6) / Wy_bp
    eta_bearing = sigma_c / Rb_loc

    c_cant = max(0.5 * (L_bp - h_c), 0.5 * (B_bp - b_c), 70.0)
    m_pl = 0.5 * sigma_c * (c_cant ** 2)
    t_req = math.sqrt((6.0 * m_pl) / max(f_steel, 100.0))
    t_bp = max(18 if is_fixed else 14, min(36, int(math.ceil(t_req / 2.0) * 2)))
    eta_plate = (6.0 * m_pl) / (f_steel * (t_bp ** 2))

    n_bolts = 8 if is_fixed else 4
    lever_m = max(0.22, (L_bp - 90.0) / 1000.0)
    T_from_M = (M_res / lever_m) if is_fixed else 0.0
    T_bolt = max(N_uplift / n_bolts, (N_uplift * 0.5 + T_from_M) / max(n_bolts // 2, 1))
    V_bolt = V_res / n_bolts

    chosen_d = 20
    eta_bolt = 9.9
    for d in (20, 22, 24, 27, 30):
        Abn = BOLT_NET_AREA_MM2[d]
        Nt_cap = (Abn * ab["ftb_MPa"] * 0.85) / 1e3
        Nv_cap = (Abn * ab["fvb_MPa"] * 0.85) / 1e3
        e_b = math.hypot(T_bolt / max(Nt_cap, 1.0), V_bolt / max(Nv_cap, 1.0))
        chosen_d = d
        eta_bolt = e_b
        if e_b <= 0.88:
            break

    anchor_len = max(600, int(math.ceil((28 * chosen_d) / 50.0) * 50))
    weld_hf = max(6, min(14, int(round(0.75 * max(sec_col.tw_mm, sec_col.tf_mm)))))
    from core.steel.steel_connections_fire_boq import check_anchor_concrete_breakout
    n_tens_grp = max(n_bolts // 2, 1)
    T_group_kN = T_bolt * n_tens_grp
    cb_cone = check_anchor_concrete_breakout(
        T_group_kN, n_tens_grp, anchor_len, L_bp, B_bp, fck_MPa=20.0
    )
    while (not cb_cone["ok"]) and anchor_len < 1400:
        anchor_len += 50
        cb_cone = check_anchor_concrete_breakout(
            T_group_kN, n_tens_grp, anchor_len, L_bp, B_bp, fck_MPa=20.0
        )
    ok = (eta_bearing <= 1.0) and (eta_plate <= 1.0) and (eta_bolt <= 1.0) and cb_cone["ok"]

    return {
        "name": "1. Liên kết Chân cột 2 phương (Bản đế & Bu-lông neo)",
        "forces_desc": f"N={N_comp:.1f} kN • V={V_res:.1f} kN • Mx/My={Mx:.1f}/{My:.1f} kN·m",
        "plate_L_mm": L_bp,
        "plate_B_mm": B_bp,
        "plate_t_mm": t_bp,
        "plate_label": f"PL {L_bp}×{B_bp}×{t_bp} mm",
        "bolt_qty": n_bolts,
        "bolt_diam_mm": chosen_d,
        "anchor_len_mm": anchor_len,
        "bolt_label": f"{n_bolts}Ø{chosen_d} (L={anchor_len}mm, {anchor_grade.split(' ')[1]})",
        "weld_hf_mm": weld_hf,
        "eta_bearing": round(eta_bearing, 3),
        "eta_plate": round(eta_plate, 3),
        "eta_bolt": round(eta_bolt, 3),
        "concrete_breakout": cb_cone,
        "max_dc": round(max(eta_bearing, eta_plate, eta_bolt, cb_cone["eta_breakout"]), 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def _design_fin_plate_shear_joint(
    V_kN: float,
    h_beam_mm: float,
    steel_grade: str,
    hs_grade: str,
) -> Dict[str, Any]:
    """Thiết kế liên kết khớp Dầm phụ – Dầm chính bằng bản mã cắt Fin Plate + bu-lông 8.8."""
    mat = get_steel_material_params(steel_grade)
    fv_steel = float(mat["fv_MPa"])
    hb = HS_BOLT_GRADES.get(hs_grade, HS_BOLT_GRADES["Cấp 8.8 (TCVN 5575)"])

    n_bolts = 3 if h_beam_mm >= 240 else 2
    d = 16 if V_kN <= 65.0 else 20
    Abn = BOLT_NET_AREA_MM2[d]
    Nv_cap = (Abn * hb["fvb_MPa"] * 0.90) / 1e3
    eta_bolt = abs(V_kN) / max(n_bolts * Nv_cap, 1.0)

    h_pl = max(120, int(round((h_beam_mm - 50.0) / 10.0) * 10))
    t_pl = 10 if V_kN <= 80.0 else 12
    w_pl = 100
    eta_plate = (abs(V_kN) * 1e3) / max(h_pl * t_pl * fv_steel, 1.0)
    weld_hf = 6 if t_pl <= 10 else 8
    eta_weld = (abs(V_kN) * 1e3) / max(2.0 * 0.7 * weld_hf * 180.0 * (h_pl - 10.0), 1.0)

    ok = (eta_bolt <= 1.0) and (eta_plate <= 1.0) and (eta_weld <= 1.0)
    return {
        "name": "3. Liên kết Khớp Dầm phụ – Dầm chính (Bản mã Fin Plate)",
        "forces_desc": f"V_cắt = {abs(V_kN):.1f} kN (Liên kết khớp)",
        "plate_label": f"Fin Plate {h_pl}×{w_pl}×{t_pl} mm",
        "bolt_qty": n_bolts,
        "bolt_diam_mm": d,
        "bolt_label": f"{n_bolts}-M{d} ({hs_grade.split(' ')[1]})",
        "weld_hf_mm": weld_hf,
        "max_dc": round(max(eta_bolt, eta_plate, eta_weld), 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def _design_column_splice_joint(
    cfg: SteelTownhouseConfig,
    des: Dict[str, Any],
    hs_grade: str,
    sec_col: Any = None,
) -> Dict[str, Any]:
    """Thiết kế mối nối cột tầng (Bản ốp 2 cánh + Bản ốp bụng + Bu-lông CĐC tại cao độ +1.0 m trên mặt sàn)."""
    col_t2 = des["column_checks"][min(1, len(des["column_checks"]) - 1)]
    N_sp = float(col_t2["N_kN"])
    M_sp = max(float(col_t2["Mx_kNm"]), float(col_t2["My_kNm"])) * 0.65  # Tại +1.0m gần điểm uốn mô-men giảm ~35%
    hb = HS_BOLT_GRADES.get(hs_grade, HS_BOLT_GRADES["Cấp 8.8 (TCVN 5575)"])

    # Cánh tay đòn thực giữa trọng tâm 2 cánh cột z = (h_c - t_f)
    if sec_col is not None and hasattr(sec_col, "h_mm") and hasattr(sec_col, "tf_mm"):
        z_flange_m = max(0.20, (float(sec_col.h_mm) - float(sec_col.tf_mm)) / 1000.0)
    else:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", str(getattr(cfg, "col_profile", "")))]
        if len(nums) >= 4:
            z_flange_m = max(0.20, (nums[0] - nums[3]) / 1000.0)
        elif len(nums) >= 3:
            z_flange_m = max(0.20, (nums[0] - nums[2]) / 1000.0)
        else:
            z_flange_m = 0.25

    # Lực cắt 1 phía cánh do 50% N (phần còn lại truyền tiếp xúc phay phẳng đầu cột) + M / z
    F_flange = 0.25 * N_sp + (M_sp / z_flange_m)
    chosen_d, n_per_side, eta_bolt = 20, 4, 9.9
    for d_try, n_try in ((20, 4), (22, 4), (24, 4), (24, 6)):
        Abn = BOLT_NET_AREA_MM2[d_try]
        Nv_cap = (Abn * hb["fvb_MPa"] * 0.90) / 1e3
        e_try = F_flange / max(float(n_try) * Nv_cap, 1.0)
        chosen_d, n_per_side, eta_bolt = d_try, n_try, e_try
        if e_try <= 0.88:
            break

    total_bolts = 4 * n_per_side
    plate_label = (
        "2 ốp cánh 420×180×12 + 2 ốp bụng 360×140×10"
        if n_per_side == 4 and chosen_d <= 22
        else "2 ốp cánh 540×220×14 + 2 ốp bụng 420×160×12"
    )
    ok = eta_bolt <= 1.0
    return {
        "name": "4. Mối nối Cột tầng (+1.0 m trên mặt sàn)",
        "forces_desc": f"N={N_sp:.1f} kN • M_nối≈{M_sp:.1f} kN·m (z={z_flange_m*1000:.0f}mm, phay phẳng)",
        "plate_label": plate_label,
        "bolt_qty": total_bolts,
        "bolt_diam_mm": chosen_d,
        "bolt_label": f"{total_bolts}-M{chosen_d} ({hs_grade.split(' ')[1]}) / mối nối",
        "weld_hf_mm": 0,
        "max_dc": round(eta_bolt, 3),
        "status": "ĐẠT" if ok else "KHÔNG ĐẠT",
        "ok": ok,
    }


def build_steel_townhouse_connections_and_boq(
    info: ProjectInfo,
    fem_result: Dict[str, Any] | None = None,
    design_result: Dict[str, Any] | None = None,
    anchor_grade: str = "Cấp 8.8 (Bu-lông neo CĐC)",
    hs_grade: str = "Cấp 8.8 (TCVN 5575)",
) -> Dict[str, Any]:
    """Chạy thiết kế 4 liên kết điển hình & bóc tách trọn bộ BOQ Thép hình, Sàn Deck, Bê tông, Đinh Stud & Bu-lông."""
    cfg: SteelTownhouseConfig = info.steel_townhouse
    src = str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper()
    fem = fem_result or run_steel_townhouse_fem(info, cfg)
    fem_3d_used = None
    if src == "3D":
        from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
        fem_3d_used = run_steel_townhouse_space_frame_3d(info, cfg, fem_2d=fem)
    des = design_result or run_steel_townhouse_design(info, fem_result=fem, cfg=cfg, force_source=src, fem_3d=fem_3d_used)
    src = str(des.get("force_source", src) or src).upper()
    geom = fem["geom"]

    # 1. 4 Liên kết điển hình (lấy phản lực chân cột 3D nếu đang chọn nguồn 3D)
    if str(getattr(cfg, "analysis_force_source", "2D") or "2D").upper() == "3D":
        from core.steel.steel_space_frame_3d import run_steel_townhouse_space_frame_3d
        f3d = fem_3d_used or run_steel_townhouse_space_frame_3d(info, cfg, fem_2d=fem)
        br3 = f3d["base_reactions_3d"]
        fem_for_base = {
            **fem,
            "base_envelope_2way": {
                "N_comp_max_kN": max((r["Rz_comp_kN"] for r in br3), default=50.0),
                "N_uplift_kN": min((r["Rz_uplift_kN"] for r in br3), default=0.0),
                "Vx_max_kN": max((abs(r["Rx_max_kN"]) for r in br3), default=0.0),
                "Vy_max_kN": max((abs(r["Ry_max_kN"]) for r in br3), default=0.0),
                "Mx_max_kNm": max((abs(r["My_max_kNm"]) for r in br3), default=0.0),
                "My_max_kNm": max((abs(r["Mx_max_kNm"]) for r in br3), default=0.0),
            },
        }
        base_conn = design_townhouse_baseplate_2way(cfg, fem_for_base, anchor_grade=anchor_grade)
    else:
        base_conn = design_townhouse_baseplate_2way(cfg, fem, anchor_grade=anchor_grade)

    mb_chk = des["beam_checks"][0]
    sb_chk = des["beam_checks"][2]
    sec_mb = geom["sec_mb"]
    bc_raw = _design_endplate_moment_joint(
        "2. Liên kết Nút khung cứng Dầm chính X – Cột (Mặt bích đầu)",
        max(mb_chk["M_neg_kNm"], mb_chk["M_pos_kNm"]),
        mb_chk["V_max_kN"],
        0.0,
        int(round(sec_mb.h_mm)),
        int(round(sec_mb.bf_mm)),
        int(round(sec_mb.tw_mm)),
        int(round(sec_mb.tf_mm)),
        cfg.steel_grade,
        hs_grade,
        is_eave=False,
    )
    from core.steel.steel_connections_fire_boq import (
        calc_townhouse_surface_and_fire_boq,
        check_panel_zone_shear,
    )
    mat_th = get_steel_material_params(cfg.steel_grade)
    sec_col_th = geom["sec_col"]
    pz_th = check_panel_zone_shear(
        max(mb_chk["M_neg_kNm"], mb_chk["M_pos_kNm"]),
        sec_mb.h_mm, sec_mb.tf_mm, mb_chk["V_max_kN"],
        sec_col_th.h_mm, sec_col_th.tw_mm, sec_col_th.bf_mm, sec_col_th.tf_mm,
        float(mat_th["fv_MPa"]), float(mat_th["f_MPa"]),
    )
    beam_col_conn = {
        **bc_raw,
        "panel_zone": pz_th,
        "forces_desc": f"M={bc_raw['M_des_kNm']} kN·m • V={bc_raw['V_des_kN']} kN (Nút cứng)",
    }
    fin_conn = _design_fin_plate_shear_joint(sb_chk["V_max_kN"], geom["sec_sb"].h_mm, cfg.steel_grade, hs_grade)
    splice_conn = _design_column_splice_joint(cfg, des, hs_grade, sec_col=geom.get("sec_col"))
    connections = [base_conn, beam_col_conn, fin_conn, splice_conn]

    # 2. Bóc tách BOQ chi tiết toàn bộ Nhà phố Khung thép + Sàn Deck
    n_st = geom["num_stories"]
    n_bx = geom["num_bays_x"]
    n_by = geom["num_bays_y"]
    W_x = geom["width_x_m"]
    L_y = geom["total_length_y_m"]
    bal_m = geom["balcony_front_m"]
    H_tot = geom["total_height_m"]
    sb_cnt = geom["sec_beam_count_per_bay"]
    n_cols = geom["n_cols_plan"]

    col_kg = round(n_cols * H_tot * geom["sec_col"].weight_kg_m, 1)
    mb_kg = round(n_st * (n_by + 1) * W_x * geom["sec_mb"].weight_kg_m, 1)
    tb_kg = round(n_st * (n_bx + 1) * (L_y + (bal_m if n_st >= 2 else 0.0)) * geom["sec_tb"].weight_kg_m, 1)
    sb_kg = round(n_st * (n_by * sb_cnt) * W_x * geom["sec_sb"].weight_kg_m, 1)
    plates_stiff_kg = round(0.12 * (col_kg + mb_kg + tb_kg + sb_kg), 1)
    frame_steel_kg = round(col_kg + mb_kg + tb_kg + sb_kg + plates_stiff_kg, 1)

    # Lưới thép chống nứt mặt trên sàn Deck (VD: Ø8a150 2 phương ~ 5.27 kg/m² sàn)
    total_area = float(geom["total_floor_area_m2"])
    mesh_kg_m2 = 5.30 if "8" in str(cfg.mesh_rebar) else (3.00 if "6" in str(cfg.mesh_rebar) else 8.20)
    mesh_rebar_kg = round(total_area * mesh_kg_m2 * 1.05, 1)

    # Tôn Sàn Deck & Bê tông sàn Deck (đã trừ thể tích sóng tôn + 3% hao hụt)
    deck_sheet_m2 = round(total_area * 1.05, 1)
    deck_sheet_kg = round(deck_sheet_m2 * float(geom["deck_sheet_kg_m2"]), 1)
    deck_conc_m3 = round(float(geom["est_deck_conc_m3"]) * 1.03, 2)

    # Đinh chống cắt Stud (chỉ tính khi bật liên hợp)
    n_mb_total = n_st * (n_by + 1) * n_bx
    n_sb_total = n_st * (n_by * sb_cnt) * n_bx
    qty_studs = (
        int(n_mb_total * mb_chk["n_studs_per_beam"] + n_sb_total * sb_chk["n_studs_per_beam"])
        if cfg.is_composite
        else 0
    )

    # Bu-lông neo & Bu-lông cường độ cao
    qty_anchor_bolts = n_cols * int(base_conn["bolt_qty"])
    n_bc_joints = n_st * (n_by + 1) * (2 * n_bx)
    n_fin_joints = n_sb_total * 2
    n_splices = n_cols * max(0, (n_st - 1) // 2)
    qty_hs_bolts = int(
        n_bc_joints * beam_col_conn["bolt_qty"]
        + n_fin_joints * fin_conn["bolt_qty"]
        + n_splices * splice_conn["bolt_qty"]
    )

    # Đợt 70B: Hiệu chỉnh BOQ theo lỗ mở cầu thang / hố thang máy (nếu bật)
    openings = des.get("openings")
    if not isinstance(openings, dict):
        from core.steel.townhouse_seismic_vibration import calc_townhouse_openings_and_elevator
        openings = calc_townhouse_openings_and_elevator(cfg, geom, fem["loads"])
    if openings.get("enabled"):
        deck_sheet_m2 = round(max(1.0, deck_sheet_m2 - float(openings.get("deduct_deck_m2", 0.0))), 1)
        deck_conc_m3 = round(max(0.5, deck_conc_m3 - float(openings.get("deduct_conc_m3", 0.0))), 2)
        frame_steel_kg = round(frame_steel_kg + float(openings.get("extra_steel_kg", 0.0)), 1)

    total_steel_with_mesh_kg = round(frame_steel_kg + mesh_rebar_kg, 1)
    boq_rows: List[Dict[str, Any]] = [
        {"STT": 1, "Hạng mục": "Khung thép", "Mô tả cấu kiện": f"Cột thép chính {cfg.col_profile} ({cfg.steel_grade})", "ĐVT": "kg", "Khối lượng": col_kg, "Ghi chú": f"{n_cols} cột × H={H_tot:.1f}m"},
        {"STT": 2, "Hạng mục": "Khung thép", "Mô tả cấu kiện": f"Dầm chính khung ngang X {cfg.main_beam_profile}", "ĐVT": "kg", "Khối lượng": mb_kg, "Ghi chú": f"{n_st} tầng × {n_by + 1} trục"},
        {"STT": 3, "Hạng mục": "Khung thép", "Mô tả cấu kiện": f"Dầm dọc khung biên Y {cfg.tie_beam_profile}", "ĐVT": "kg", "Khối lượng": tb_kg, "Ghi chú": f"Kèm công-xôn ban công {bal_m:.1f}m"},
        {"STT": 4, "Hạng mục": "Khung thép", "Mô tả cấu kiện": f"Dầm phụ chia nhịp Sàn Deck {cfg.sec_beam_profile}", "ĐVT": "kg", "Khối lượng": sb_kg, "Ghi chú": f"{sb_cnt} dầm phụ/gian (Ld={geom['deck_span_m']:.2f}m)"},
        {"STT": 5, "Hạng mục": "Khung thép", "Mô tả cấu kiện": "Bản đế, mặt bích nút khung, bản ốp nối cột & gân tăng cứng (12%)", "ĐVT": "kg", "Khối lượng": plates_stiff_kg, "Ghi chú": f"Bản đế {base_conn['plate_label']}"},
        {"STT": 6, "Hạng mục": "Thép sàn", "Mô tả cấu kiện": f"Lưới thép hàn chống nứt mặt trên sàn Deck ({cfg.mesh_rebar})", "ĐVT": "kg", "Khối lượng": mesh_rebar_kg, "Ghi chú": "Đặt cách mặt trên 25mm"},
        {"STT": 7, "Hạng mục": "Sàn Deck", "Mô tả cấu kiện": f"Tôn sàn Deck mạ kẽm {cfg.deck_profile.split(' ')[0]} dày {cfg.deck_thick_mm}mm", "ĐVT": "m²", "Khối lượng": deck_sheet_m2, "Ghi chú": f"≈ {deck_sheet_kg:,.0f} kg (đã cộng 5% chồng sóng)"},
        {"STT": 8, "Hạng mục": "Bê tông", "Mô tả cấu kiện": f"Bê tông đổ sàn Deck mác {cfg.concrete_grade} (h={geom['slab_total_h_mm']}mm)", "ĐVT": "m³", "Khối lượng": deck_conc_m3, "Ghi chú": f"Đã trừ sóng tôn (dày TB {geom['conc_eff_h_mm']:.0f}mm)"},
        {"STT": 9, "Hạng mục": "Liên kết", "Mô tả cấu kiện": f"Đinh chống cắt Stud Ø{cfg.stud_diam_mm}×{cfg.stud_height_mm} hàn trên dầm", "ĐVT": "cái", "Khối lượng": qty_studs, "Ghi chú": f"Bước a{cfg.stud_spacing_mm}mm" if cfg.is_composite else "Không bật liên hợp"},
        {"STT": 10, "Hạng mục": "Bu-lông", "Mô tả cấu kiện": f"Bu-lông neo chân cột {base_conn['bolt_label']}", "ĐVT": "bộ", "Khối lượng": qty_anchor_bolts, "Ghi chú": f"{n_cols} vị trí chân cột"},
        {"STT": 11, "Hạng mục": "Bu-lông", "Mô tả cấu kiện": f"Bu-lông cường độ cao nút khung, dầm phụ & nối cột ({hs_grade.split(' ')[1]})", "ĐVT": "bộ", "Khối lượng": qty_hs_bolts, "Ghi chú": f"Nút cứng M{beam_col_conn['bolt_diam_mm']}, khớp M{fin_conn['bolt_diam_mm']}"},
    ]
    surface_fire = calc_townhouse_surface_and_fire_boq(cfg, geom, plates_stiff_kg=plates_stiff_kg, frame_steel_kg=frame_steel_kg)
    boq_rows.append({"STT": 12, "Hạng mục": "Sơn chống gỉ", "Mô tả cấu kiện": "Sơn chống gỉ Epoxy/Alkyd toàn bộ khung thép (2 lớp lót + 2 lớp phủ)", "ĐVT": "m²", "Khối lượng": surface_fire["total_rust_paint_m2"], "Ghi chú": f"Chu vi 4 mặt • TB {surface_fire['m2_per_ton']:.1f} m²/tấn"})
    boq_rows.append({"STT": 13, "Hạng mục": "Sơn chống cháy", "Mô tả cấu kiện": f"Sơn chống cháy PCCC (QCVN 06:2022, Cột 4 mặt / Dầm Deck 3 mặt, Ap/V max={surface_fire['max_Ap_V']:.0f} m⁻¹)", "ĐVT": "m²", "Khối lượng": surface_fire["total_fire_paint_m2"], "Ghi chú": f"DFT tham khảo R60: {surface_fire['dft_r60_mm']:.2f}mm • R90: {surface_fire['dft_r90_mm']:.2f}mm"})

    if openings.get("enabled") and float(openings.get("extra_steel_kg", 0.0)) > 0.0:
        boq_rows.append(
            {
                "STT": len(boq_rows) + 1,
                "Hạng mục": "Khung thép",
                "Mô tả cấu kiện": f"Dầm viền lỗ mở ({openings['trimmer_profile']}) & Khung hố thang máy SHS150×6",
                "ĐVT": "kg",
                "Khối lượng": openings["extra_steel_kg"],
                "Ghi chú": f"Đã trừ {openings['deduct_deck_m2']:.1f}m² Deck & {openings['deduct_conc_m3']:.2f}m³ BT lỗ mở ({openings['opening_ratio_pct']}%)",
            }
        )

    # Đợt 70A: Liên thông Thiết kế Móng, Cổ móng & Đà kiềng + cộng dồn BOQ phần ngầm
    from core.steel.steel_foundation_bridge import design_townhouse_steel_foundation_system
    foundation = design_townhouse_steel_foundation_system(info, fem, base_conn, fem_3d=fem_3d_used)
    if bool(getattr(cfg, "include_foundation_in_boq", True)):
        _stt_fnd = len(boq_rows) + 1
        for _idx_f, _row_f in enumerate(foundation["boq_rows"]):
            boq_rows.append({"STT": _stt_fnd + _idx_f, **_row_f})

    return {
        "force_source": src,
        "surface_fire": surface_fire,
        "foundation": foundation,
        "openings": openings,
        "base_conn": base_conn,
        "beam_col_conn": beam_col_conn,
        "fin_conn": fin_conn,
        "splice_conn": splice_conn,
        "connections": connections,
        "all_connections_ok": all(c["ok"] for c in connections),
        "boq_rows": boq_rows,
        "kpi": {
            "frame_steel_kg": frame_steel_kg,
            "frame_steel_ton": round(frame_steel_kg / 1000.0, 2),
            "frame_kg_per_m2": round(frame_steel_kg / max(total_area, 1.0), 1),
            "mesh_rebar_kg": mesh_rebar_kg,
            "total_steel_kg": total_steel_with_mesh_kg,
            "deck_sheet_m2": deck_sheet_m2,
            "deck_conc_m3": deck_conc_m3,
            "qty_studs": qty_studs,
            "qty_anchor_bolts": qty_anchor_bolts,
            "qty_hs_bolts": qty_hs_bolts,
            "rust_paint_m2": surface_fire["total_rust_paint_m2"],
            "fire_paint_m2": surface_fire["total_fire_paint_m2"],
            "max_Ap_V": surface_fire["max_Ap_V"],
            "fnd_concrete_m3": foundation["quantities"]["concrete_total_m3"],
            "fnd_rebar_kg": foundation["quantities"]["rebar_total_kg"],
            "fnd_pile_m": foundation["quantities"]["pile_total_m"],
        },
        "fem": fem,
        "design": des,
    }
