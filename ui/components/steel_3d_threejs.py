"""Trình xem Mô hình 3D Three.js WebGL 60 FPS tương tác cho Khung Zamil & Nhà phố Khung thép + Sàn Deck."""

from __future__ import annotations

import json
import math
from typing import Any, Dict, List, Optional

import streamlit as st

from core.steel.townhouse_geometry import build_steel_townhouse_geometry
from core.steel.zamil_geometry import build_zamil_geometry_summary
from models.project_model import ProjectInfo
from models.steel_townhouse_model import SteelTownhouseConfig
from models.steel_zamil_model import SteelZamilConfig
from ui.ui_theme_css import is_light_theme


def _dc_color_hex(dc: Optional[float]) -> Optional[str]:
    if dc is None:
        return None
    if dc > 1.0:
        return "#EF4444"
    if dc > 0.85:
        return "#F59E0B"
    return "#10B981"


def build_zamil_3d_payload(
    cfg: SteelZamilConfig,
    geom: Optional[Dict[str, Any]] = None,
    design_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dựng danh sách đối tượng 3D (thanh vát, xà gồ, giằng X, cầu trục, móng) cho Khung Zamil."""
    g = geom or build_zamil_geometry_summary(cfg)
    L = float(g["span_m"])
    n_sp = int(g["num_spans"])
    W = float(g["total_width_m"])
    B = float(cfg.bay_spacing_m)
    n_bays = max(1, int(cfg.num_bays))
    L_tot = float(g["total_length_m"])
    He = float(g["eave_height_m"])
    Hr = float(g["ridge_height_m"])
    hx = float(g["haunch_x_m"])
    slope = (Hr - He) / (0.5 * L)

    # Map D/C theo nhóm cấu kiện nếu đã chạy Bước 4
    dc_by_grp: Dict[str, float] = {}
    if isinstance(design_result, dict):
        for r in design_result.get("group_summary") or []:
            dc_by_grp[str(r["group_code"])] = float(r["dc_ratio"])

    h_cb = cfg.col_h_bot_mm / 1000.0
    h_ct = cfg.col_h_top_mm / 1000.0
    bf_c = cfg.col_bf_mm / 1000.0
    h_re = cfg.rafter_h_eave_mm / 1000.0
    h_rm = cfg.rafter_h_mid_mm / 1000.0
    h_rr = cfg.rafter_h_ridge_mm / 1000.0
    bf_r = cfg.rafter_bf_mm / 1000.0
    h_mc = cfg.mid_col_h_mm / 1000.0
    bf_mc = cfg.mid_col_bf_mm / 1000.0

    members: List[Dict[str, Any]] = []
    slabs: List[Dict[str, Any]] = []

    def _add_bar(
        uid: str, layer: str, p0: List[float], p1: List[float],
        h0: float, h1: float, bf: float, color: str,
        info_dict: Dict[str, Any], dc_val: Optional[float] = None,
    ) -> None:
        members.append(
            {
                "id": uid,
                "layer": layer,
                "p0": [round(v, 3) for v in p0],
                "p1": [round(v, 3) for v in p1],
                "h0": round(max(0.06, h0), 3),
                "h1": round(max(0.06, h1), 3),
                "bf": round(max(0.06, bf), 3),
                "color": color,
                "dc_color": _dc_color_hex(dc_val),
                "info": info_dict,
            }
        )

    # 1. Các khung chính dọc theo Y = 0, B, 2B, ..., L_tot
    for fi in range(n_bays + 1):
        y = round(fi * B, 3)
        ftag = f"K{fi + 1}"

        # Cột biên trái & phải (vát từ h_cb lên h_ct)
        _add_bar(
            f"{ftag}-C1L", "columns", [0.0, y, 0.0], [0.0, y, He], h_cb, h_ct, bf_c, "#2563EB",
            {"Loại": "Cột biên Zamil (C1)", "Tiết diện": f"H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}", "Vật liệu": cfg.steel_grade, "Cao độ": f"0.0 → +{He:.2f} m", "D/C": f"{dc_by_grp['C1_L']:.3f}" if "C1_L" in dc_by_grp else "Chưa kiểm tra"},
            dc_by_grp.get("C1_L"),
        )
        _add_bar(
            f"{ftag}-C1R", "columns", [W, y, 0.0], [W, y, He], h_cb, h_ct, bf_c, "#2563EB",
            {"Loại": "Cột biên Zamil (C1)", "Tiết diện": f"H({cfg.col_h_bot_mm}→{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm}", "Vật liệu": cfg.steel_grade, "Cao độ": f"0.0 → +{He:.2f} m", "D/C": f"{dc_by_grp['C1_R']:.3f}" if "C1_R" in dc_by_grp else "Chưa kiểm tra"},
            dc_by_grp.get("C1_R"),
        )
        if n_sp == 2:
            _add_bar(
                f"{ftag}-C2", "columns", [L, y, 0.0], [L, y, He], h_mc, h_mc, bf_mc, "#1D4ED8",
                {"Loại": "Cột giữa (C2)", "Tiết diện": f"H{cfg.mid_col_h_mm}×{cfg.mid_col_bf_mm}×{cfg.mid_col_tw_mm}×{cfg.mid_col_tf_mm}", "Vật liệu": cfg.steel_grade, "Cao độ": f"0.0 → +{He:.2f} m", "D/C": f"{dc_by_grp['C2']:.3f}" if "C2" in dc_by_grp else "Chưa kiểm tra"},
                dc_by_grp.get("C2"),
            )

        # Cổ móng / Bản đế chân cột
        for bx_i, bx in enumerate([0.0, W] + ([L] if n_sp == 2 else [])):
            slabs.append(
                {
                    "id": f"{ftag}-F{bx_i + 1}",
                    "layer": "foundations",
                    "cx": round(bx, 3), "cy": y, "cz": -0.35,
                    "sx": 1.1, "sy": 1.1, "sz": 0.7,
                    "color": "#64748B", "opacity": 0.85,
                    "info": {"Loại": "Cổ móng & Bản đế chân cột", "Liên kết": cfg.base_support, "Vị trí": f"Trục {fi + 1}, X={bx:.1f} m"},
                }
            )

        # Kèo vát R1 (nách) & R2 (giữa–đỉnh) cho từng nhịp
        for sp_i in range(n_sp):
            x0 = sp_i * L
            xm = x0 + 0.5 * L
            x1 = x0 + L
            zh = He + hx * slope
            _add_bar(
                f"{ftag}-S{sp_i+1}-R1L", "rafters", [x0, y, He], [x0 + hx, y, zh], h_re, h_rm, bf_r, "#0EA5E9",
                {"Loại": "Kèo nách trái (R1)", "Tiết diện": f"H({cfg.rafter_h_eave_mm}→{cfg.rafter_h_mid_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}", "Dài nách": f"{hx:.1f} m", "D/C": f"{dc_by_grp['R1_L']:.3f}" if "R1_L" in dc_by_grp else "Chưa kiểm tra"},
                dc_by_grp.get("R1_L"),
            )
            _add_bar(
                f"{ftag}-S{sp_i+1}-R2L", "rafters", [x0 + hx, y, zh], [xm, y, Hr], h_rm, h_rr, bf_r, "#38BDF8",
                {"Loại": "Kèo giữa–đỉnh trái (R2)", "Tiết diện": f"H({cfg.rafter_h_mid_mm}→{cfg.rafter_h_ridge_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}", "Đỉnh mái": f"+{Hr:.2f} m", "D/C": f"{dc_by_grp['R2_L']:.3f}" if "R2_L" in dc_by_grp else "Chưa kiểm tra"},
                dc_by_grp.get("R2_L"),
            )
            _add_bar(
                f"{ftag}-S{sp_i+1}-R2R", "rafters", [xm, y, Hr], [x1 - hx, y, zh], h_rr, h_rm, bf_r, "#38BDF8",
                {"Loại": "Kèo giữa–đỉnh phải (R2)", "Tiết diện": f"H({cfg.rafter_h_ridge_mm}→{cfg.rafter_h_mid_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}", "Đỉnh mái": f"+{Hr:.2f} m", "D/C": f"{dc_by_grp['R2_R']:.3f}" if "R2_R" in dc_by_grp else "Chưa kiểm tra"},
                dc_by_grp.get("R2_R"),
            )
            _add_bar(
                f"{ftag}-S{sp_i+1}-R1R", "rafters", [x1 - hx, y, zh], [x1, y, He], h_rm, h_re, bf_r, "#0EA5E9",
                {"Loại": "Kèo nách phải (R1)", "Tiết diện": f"H({cfg.rafter_h_mid_mm}→{cfg.rafter_h_eave_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}", "Dài nách": f"{hx:.1f} m", "D/C": f"{dc_by_grp['R1_R']:.3f}" if "R1_R" in dc_by_grp else "Chưa kiểm tra"},
                dc_by_grp.get("R1_R"),
            )

    # 2. Xà gồ mái (chạy suốt chiều dài L_tot dọc theo mái)
    a_p = max(1.0, float(cfg.purlin_spacing_m))
    n_p_half = max(3, int(round((0.5 * L) / a_p)))
    for sp_i in range(n_sp):
        x0 = sp_i * L
        for side in (0, 1):
            for pi in range(n_p_half + 1):
                frac = pi / n_p_half
                xp = (x0 + frac * 0.5 * L) if side == 0 else (x0 + 0.5 * L + frac * 0.5 * L)
                zp = (He + frac * (Hr - He)) if side == 0 else (Hr - frac * (Hr - He))
                zp += 0.25
                _add_bar(
                    f"XG-S{sp_i+1}-{side}-{pi}", "purlins", [xp, 0.0, zp], [xp, L_tot, zp], 0.16, 0.16, 0.08, "#10B981",
                    {"Loại": "Xà gồ mái mạ kẽm", "Tiết diện": cfg.purlin_profile, "Bước xà gồ": f"{cfg.purlin_spacing_m} m", "Chiều dài": f"{L_tot:.1f} m"},
                )

    # 3. Hệ giằng mái & giằng cột chữ X + Thanh chống dọc tại vai & đỉnh
    brace_bays = sorted({0, n_bays - 1} if n_bays >= 2 else {0})
    if n_bays >= 7:
        brace_bays.append(n_bays // 2)
    for bi in brace_bays:
        y0, y1 = bi * B, (bi + 1) * B
        # Giằng cột chữ X hai biên
        for side_lbl, bx in [("L", 0.0), ("R", W)]:
            _add_bar(f"GC-{bi+1}-{side_lbl}1", "bracing", [bx, y0, 0.4], [bx, y1, He - 0.3], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng cột chữ X", "Khoang": f"Gian {bi + 1}", "Tiết diện": "Thép tròn Ø20 / Cáp giằng"})
            _add_bar(f"GC-{bi+1}-{side_lbl}2", "bracing", [bx, y0, He - 0.3], [bx, y1, 0.4], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng cột chữ X", "Khoang": f"Gian {bi + 1}", "Tiết diện": "Thép tròn Ø20 / Cáp giằng"})
        # Giằng mái chữ X từng nhịp
        for sp_i in range(n_sp):
            x0, xm, x1 = sp_i * L, sp_i * L + 0.5 * L, (sp_i + 1) * L
            _add_bar(f"GM-{bi+1}-S{sp_i+1}-1", "bracing", [x0, y0, He + 0.1], [xm, y1, Hr + 0.1], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng mái chữ X", "Khoang": f"Gian {bi + 1}"})
            _add_bar(f"GM-{bi+1}-S{sp_i+1}-2", "bracing", [x0, y1, He + 0.1], [xm, y0, Hr + 0.1], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng mái chữ X", "Khoang": f"Gian {bi + 1}"})
            _add_bar(f"GM-{bi+1}-S{sp_i+1}-3", "bracing", [xm, y0, Hr + 0.1], [x1, y1, He + 0.1], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng mái chữ X", "Khoang": f"Gian {bi + 1}"})
            _add_bar(f"GM-{bi+1}-S{sp_i+1}-4", "bracing", [xm, y1, Hr + 0.1], [x1, y0, He + 0.1], 0.06, 0.06, 0.06, "#F59E0B", {"Loại": "Giằng mái chữ X", "Khoang": f"Gian {bi + 1}"})

    # Thanh chống dọc (Eave Strut & Ridge Strut)
    for sx in [0.0, W] + ([L] if n_sp == 2 else []):
        _add_bar(f"ES-{sx:.0f}", "bracing", [sx, 0.0, He], [sx, L_tot, He], 0.14, 0.14, 0.14, "#D97706", {"Loại": "Thanh chống dọc vai cột (Eave Strut)", "Chiều dài": f"{L_tot:.1f} m"})

    # 4. Dầm cầu trục & Cầu cầu trục (nếu bật)
    if cfg.crane_enabled:
        hc = min(float(cfg.crane_bracket_height_m), He - 0.8)
        ecc = float(cfg.crane_eccentricity_m)
        _add_bar("CRB-L", "crane", [ecc, 0.0, hc], [ecc, L_tot, hc], 0.45, 0.45, 0.22, "#EF4444", {"Loại": "Dầm cầu trục biên trái", "Sức nâng": f"{cfg.crane_capacity_ton:.0f} Tấn", "Cao độ": f"+{hc:.2f} m"})
        _add_bar("CRB-R", "crane", [W - ecc, 0.0, hc], [W - ecc, L_tot, hc], 0.45, 0.45, 0.22, "#EF4444", {"Loại": "Dầm cầu trục biên phải", "Sức nâng": f"{cfg.crane_capacity_ton:.0f} Tấn", "Cao độ": f"+{hc:.2f} m"})
        # Dầm cầu trục ngang đặt tại giữa xưởng
        ym_cr = 0.5 * L_tot
        _add_bar("CR-BRIDGE", "crane", [ecc, ym_cr, hc + 0.45], [W - ecc, ym_cr, hc + 0.45], 0.55, 0.55, 0.35, "#DC2626", {"Loại": f"Cầu trục {cfg.crane_capacity_ton:.0f} Tấn ({cfg.crane_duty_class})", "Khẩu độ": f"{W - 2*ecc:.1f} m"})

    layer_defs = [
        {"key": "columns", "label": "Cột vát", "color": "#2563EB", "visible": True},
        {"key": "rafters", "label": "Kèo vát", "color": "#0EA5E9", "visible": True},
        {"key": "purlins", "label": "Xà gồ mái", "color": "#10B981", "visible": True},
        {"key": "bracing", "label": "Giằng X & Chống dọc", "color": "#F59E0B", "visible": True},
        {"key": "foundations", "label": "Cổ móng", "color": "#64748B", "visible": True},
    ]
    if cfg.crane_enabled:
        layer_defs.append({"key": "crane", "label": "Cầu trục", "color": "#EF4444", "visible": True})

    return {
        "title": f"Mô hình 3D Khung Zamil ({W:.1f}×{L_tot:.1f} m • {n_bays + 1} khung • {cfg.steel_grade})",
        "bounds": {"max_x": W, "max_y": L_tot, "max_z": Hr},
        "has_dc": bool(dc_by_grp),
        "layers": layer_defs,
        "members": members,
        "slabs": slabs,
    }


def build_steel_townhouse_3d_payload(
    cfg: SteelTownhouseConfig,
    geom: Optional[Dict[str, Any]] = None,
    design_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Dựng danh sách đối tượng 3D (Cột H/SHS, Dầm chính X, Dầm dọc Y, Dầm phụ Deck, Sàn Deck & Móng) cho Nhà phố Khung thép."""
    g = geom or build_steel_townhouse_geometry(cfg)
    xs = g["x_coords_m"]
    ys = g["y_coords_m"]
    W = float(g["width_x_m"])
    L = float(g["total_length_y_m"])
    H = float(g["total_height_m"])
    bal = float(g["balcony_front_m"])
    sb_cnt = int(g["sec_beam_count_per_bay"])
    sl_h = float(g["slab_total_h_mm"]) / 1000.0

    col_dc_map: Dict[int, float] = {}
    mb_dc: Optional[float] = None
    tb_dc: Optional[float] = None
    sb_dc: Optional[float] = None
    if isinstance(design_result, dict):
        for r in design_result.get("column_checks") or []:
            col_dc_map[int(r["story_index"])] = float(r["dc_ratio"])
        b_chks = design_result.get("beam_checks") or []
        if len(b_chks) >= 3:
            mb_dc = float(b_chks[0]["max_dc"])
            tb_dc = float(b_chks[1]["max_dc"])
            sb_dc = float(b_chks[2]["max_dc"])

    sc, smb, stb, ssb = g["sec_col"], g["sec_mb"], g["sec_tb"], g["sec_sb"]
    members: List[Dict[str, Any]] = []
    slabs: List[Dict[str, Any]] = []

    def _add_bar(uid: str, layer: str, p0: List[float], p1: List[float], h_mm: float, bf_mm: float, color: str, info_d: Dict[str, Any], dc_val: Optional[float] = None) -> None:
        h_m = max(0.08, h_mm / 1000.0)
        b_m = max(0.08, bf_mm / 1000.0)
        members.append(
            {
                "id": uid,
                "layer": layer,
                "p0": [round(v, 3) for v in p0],
                "p1": [round(v, 3) for v in p1],
                "h0": round(h_m, 3),
                "h1": round(h_m, 3),
                "bf": round(b_m, 3),
                "color": color,
                "dc_color": _dc_color_hex(dc_val),
                "info": info_d,
            }
        )

    # 1. Cột thép từng tầng & Cổ móng
    for ix, x in enumerate(xs):
        for iy, y in enumerate(ys):
            slabs.append(
                {
                    "id": f"M-{chr(65+ix)}{iy+1}",
                    "layer": "foundations",
                    "cx": x, "cy": y, "cz": -0.35,
                    "sx": 0.9, "sy": 0.9, "sz": 0.7,
                    "color": "#64748B", "opacity": 0.85,
                    "info": {"Loại": "Cổ móng & Bản đế 2 phương", "Liên kết": cfg.base_support, "Trục": f"{chr(65+ix)}-{iy+1}"},
                }
            )
            for st_obj in g["stories"]:
                s_idx = st_obj["index"]
                dc_c = col_dc_map.get(s_idx)
                _add_bar(
                    f"C-{chr(65+ix)}{iy+1}-T{s_idx}", "columns",
                    [x, y, st_obj["z_bot_m"]], [x, y, st_obj["z_top_m"]],
                    sc.h_mm, sc.bf_mm, "#2563EB",
                    {"Loại": "Cột thép chính", "Tầng": st_obj["name"], "Tiết diện": cfg.col_profile, "Mác thép": cfg.steel_grade, "D/C": f"{dc_c:.3f}" if dc_c is not None else "Chưa kiểm tra"},
                    dc_c,
                )

    # 2. Dầm chính X, Dầm dọc Y, Dầm phụ Deck & Bản sàn Deck từng tầng
    for st_obj in g["stories"]:
        s_idx = st_obj["index"]
        zt = st_obj["z_top_m"]
        z_bm = zt - 0.5 * (smb.h_mm / 1000.0)

        # Dầm chính X
        for iy, y in enumerate(ys):
            for ix in range(len(xs) - 1):
                _add_bar(
                    f"DCX-{iy+1}-{ix+1}-T{s_idx}", "main_beams",
                    [xs[ix], y, z_bm], [xs[ix + 1], y, z_bm],
                    smb.h_mm, smb.bf_mm, "#0EA5E9",
                    {"Loại": "Dầm chính khung ngang X", "Tầng": st_obj["name"], "Tiết diện": cfg.main_beam_profile, "Liên hợp Stud": "Có" if cfg.is_composite else "Không", "D/C": f"{mb_dc:.3f}" if mb_dc is not None else "Chưa kiểm tra"},
                    mb_dc,
                )

        # Dầm dọc Y (vươn thêm ban công mặt tiền phía Y < 0 từ tầng 2)
        y_start = -bal if (s_idx >= 2 and bal > 0.05) else 0.0
        for ix, x in enumerate(xs):
            if y_start < 0.0:
                _add_bar(
                    f"BC-{chr(65+ix)}-T{s_idx}", "tie_beams",
                    [x, y_start, z_bm], [x, 0.0, z_bm],
                    stb.h_mm, stb.bf_mm, "#F59E0B",
                    {"Loại": "Dầm công-xôn ban công", "Tầng": st_obj["name"], "Tiết diện": cfg.tie_beam_profile, "Vươn": f"{bal:.2f} m"},
                    tb_dc,
                )
            for iy in range(len(ys) - 1):
                _add_bar(
                    f"DDY-{chr(65+ix)}-{iy+1}-T{s_idx}", "tie_beams",
                    [x, ys[iy], z_bm], [x, ys[iy + 1], z_bm],
                    stb.h_mm, stb.bf_mm, "#38BDF8",
                    {"Loại": "Dầm dọc khung biên Y", "Tầng": st_obj["name"], "Tiết diện": cfg.tie_beam_profile, "D/C": f"{tb_dc:.3f}" if tb_dc is not None else "Chưa kiểm tra"},
                    tb_dc,
                )

        # Dầm phụ chia nhịp Sàn Deck
        if sb_cnt > 0:
            for iy in range(len(ys) - 1):
                step = (ys[iy + 1] - ys[iy]) / (sb_cnt + 1)
                for k in range(1, sb_cnt + 1):
                    yk = ys[iy] + k * step
                    _add_bar(
                        f"DP-{iy+1}-{k}-T{s_idx}", "sec_beams",
                        [0.0, yk, z_bm], [W, yk, z_bm],
                        ssb.h_mm, ssb.bf_mm, "#10B981",
                        {"Loại": "Dầm phụ Sàn Deck", "Tầng": st_obj["name"], "Tiết diện": cfg.sec_beam_profile, "Nhịp Deck": f"{g['deck_span_m']:.2f} m", "D/C": f"{sb_dc:.3f}" if sb_dc is not None else "Chưa kiểm tra"},
                        sb_dc,
                    )

        # Bản sàn Deck (kèm phần ban công)
        y_len_slab = L + (bal if s_idx >= 2 else 0.0)
        y_center = (L - (bal if s_idx >= 2 else 0.0)) * 0.5
        slabs.append(
            {
                "id": f"DECK-T{s_idx}",
                "layer": "deck_slabs",
                "cx": round(0.5 * W, 3), "cy": round(y_center, 3), "cz": round(zt + 0.5 * sl_h, 3),
                "sx": round(W, 3), "sy": round(y_len_slab, 3), "sz": round(sl_h, 3),
                "color": "#94A3B8", "opacity": 0.34,
                "info": {"Loại": "Sàn Deck liên hợp", "Tầng": st_obj["name"], "Tôn Deck": f"{cfg.deck_profile.split(' ')[0]} t={cfg.deck_thick_mm}mm", "Tổng dày": f"{g['slab_total_h_mm']} mm ({cfg.concrete_grade})"},
            }
        )

    layer_defs = [
        {"key": "columns", "label": "Cột thép", "color": "#2563EB", "visible": True},
        {"key": "main_beams", "label": "Dầm chính X", "color": "#0EA5E9", "visible": True},
        {"key": "tie_beams", "label": "Dầm dọc Y & Ban công", "color": "#38BDF8", "visible": True},
        {"key": "sec_beams", "label": "Dầm phụ Deck", "color": "#10B981", "visible": True},
        {"key": "deck_slabs", "label": "Sàn Deck", "color": "#94A3B8", "visible": True},
        {"key": "foundations", "label": "Cổ móng", "color": "#64748B", "visible": True},
    ]

    return {
        "title": f"Mô hình 3D Nhà phố Khung thép ({g['num_stories']} tầng • {W:.1f}×{L:.1f} m • {cfg.col_profile})",
        "bounds": {"max_x": W, "max_y": L, "max_z": H},
        "has_dc": bool(col_dc_map),
        "layers": layer_defs,
        "members": members,
        "slabs": slabs,
    }


def build_steel_threejs_html(payload: Dict[str, Any], dark_bg: bool = True, height: int = 520) -> str:
    """Sinh trang HTML Three.js WebGL 60 FPS tự chủ (xoay/zoom/pan mượt, click soi HUD, bật/tắt lớp, màu D/C)."""
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    bg = "#0B1120" if dark_bg else "#F8FAFC"
    card = "#111C33" if dark_bg else "#FFFFFF"
    border = "#1E293B" if dark_bg else "#CBD5E1"
    fg = "#F1F5F9" if dark_bg else "#0F172A"
    muted = "#94A3B8" if dark_bg else "#475569"
    hud_bg = "rgba(15, 23, 42, 0.92)" if dark_bg else "rgba(255, 255, 255, 0.95)"
    canvas_bg = "0x0B1120" if dark_bg else "0xF1F5F9"
    grid_c1 = "0x334155" if dark_bg else "0x94A3B8"
    grid_c2 = "0x1E293B" if dark_bg else "0xCBD5E1"

    tpl = r"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8" />
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r147/three.min.js" onerror="var s=document.createElement('script');s.src='https://cdn.jsdelivr.net/npm/three@0.147.0/build/three.min.js';s.onerror=function(){var u=document.createElement('script');u.src='https://unpkg.com/three@0.147.0/build/three.min.js';document.head.appendChild(u);};document.head.appendChild(s);"></script>
<style>
  * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
  body { margin: 0; background: __BG__; color: __FG__; }
  .wrap { border: 1px solid __BORDER__; border-radius: 10px; overflow: hidden; background: __BG__; }
  .bar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding: 7px 12px; background: __CARD__; border-bottom: 1px solid __BORDER__; font-size: 12.2px; }
  .ttl { font-weight: 700; font-size: 13px; color: __FG__; }
  .btns { display: flex; gap: 5px; flex-wrap: wrap; }
  .btn { background: transparent; color: __FG__; border: 1px solid __BORDER__; border-radius: 6px; padding: 3px 8px; font-size: 11.8px; cursor: pointer; }
  .btn:hover, .btn.active { border-color: #0EA5E9; color: #0EA5E9; }
  .layers { display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
  .layers label { display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; }
  .dot { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
  #stage { position: relative; width: 100%; height: __H__px; cursor: grab; overflow: hidden; }
  #stage:active { cursor: grabbing; }
  #hud { display: none; position: absolute; top: 10px; left: 10px; z-index: 20; width: min(330px, calc(100% - 20px)); background: __HUD_BG__; border: 1.5px solid #F43F5E; border-radius: 8px; padding: 9px 11px; box-shadow: 0 8px 22px rgba(0,0,0,0.35); }
  .hud-h { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid __BORDER__; padding-bottom: 5px; margin-bottom: 5px; font-weight: 700; font-size: 12.5px; color: #F43F5E; }
  .hud-tbl { width: 100%; border-collapse: collapse; font-size: 11.6px; }
  .hud-tbl th { text-align: left; color: __MUTED__; padding: 2px 6px 2px 0; width: 95px; font-weight: 600; }
  .hud-tbl td { padding: 2px 0; color: __FG__; }
  .hint { position: absolute; bottom: 8px; right: 10px; font-size: 11px; color: __MUTED__; background: __HUD_BG__; padding: 3px 8px; border-radius: 6px; border: 1px solid __BORDER__; pointer-events: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="bar">
    <div class="ttl" id="titleTxt"></div>
    <div class="btns">
      <button class="btn" onclick="setView('iso')">3D Phối cảnh</button>
      <button class="btn" onclick="setView('front')">Mặt đứng X</button>
      <button class="btn" onclick="setView('side')">Mặt bên Y</button>
      <button class="btn" onclick="setView('top')">Mặt bằng</button>
      <button class="btn" id="btnDcMode" style="display:none;" onclick="toggleColorMode()">🎨 Màu D/C</button>
    </div>
  </div>
  <div class="bar">
    <div class="layers" id="layerBox"></div>
  </div>
  <div id="stage">
    <div id="hud">
      <div class="hud-h"><span id="hudTitle">Cấu kiện</span><button class="btn" onclick="clearSel()">✕</button></div>
      <table class="hud-tbl" id="hudBody"></table>
    </div>
    <div id="steel-3d-shield" title="Click chuột trái để kích hoạt xoay / phóng to mô hình 3D" style="position:absolute;inset:0;z-index:40;cursor:pointer;display:flex;align-items:flex-start;justify-content:flex-end;padding:10px;background:transparent;">
      <span style="font-family:system-ui,sans-serif;font-size:12px;font-weight:600;color:#0f172a;background:rgba(255,255,255,0.92);border:1px solid rgba(148,163,184,0.7);border-radius:999px;padding:4px 12px;box-shadow:0 2px 8px rgba(0,0,0,0.16);">🖱️ Click chuột trái để xem / xoay 3D</span>
    </div>
    <button id="steel-3d-exit" type="button" style="display:none;position:absolute;top:10px;right:10px;z-index:45;font-family:system-ui,sans-serif;font-size:11.5px;font-weight:600;color:#ffffff;background:rgba(37,99,235,0.92);border:none;border-radius:999px;padding:4px 11px;cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,0.22);">🔒 Khóa 3D (Esc)</button>
    <div class="hint">Click vào khung để mở khóa 3D • Kéo trái: Xoay • Cuộn: Zoom • Kéo phải: Di chuyển • Esc: Khóa lại</div>
  </div>
</div>
<script>
const DATA = __DATA__;
document.getElementById("titleTxt").textContent = DATA.title || "Mô hình 3D Kết cấu Thép";
if (DATA.has_dc) { document.getElementById("btnDcMode").style.display = "inline-block"; }

let colorByDc = false;
let scene, camera, renderer, raycaster, selectedMesh = null, selectedOrigColor = null;
const layerGroups = {};
const pickables = [];

// Tọa độ cầu camera (Z hướng lên trong kỹ thuật -> ánh xạ sang Three.js Y hướng lên: (x, z, -y))
const B = DATA.bounds || {max_x: 20, max_y: 20, max_z: 10};
const cx0 = B.max_x * 0.5, cy0 = B.max_z * 0.45, cz0 = -B.max_y * 0.5;
const spanDiag = Math.max(8, Math.hypot(B.max_x, B.max_y, B.max_z));
const target = {x: cx0, y: cy0, z: cz0};
let theta = 0.72, phi = 1.08, radius = spanDiag * 1.28;

function toThree(p) { return new THREE.Vector3(p[0], p[2], -p[1]); }

function buildTaperedBarMesh(m) {
  const p0 = toThree(m.p0), p1 = toThree(m.p1);
  const dir = new THREE.Vector3().subVectors(p1, p0);
  const len = Math.max(dir.length(), 0.01);
  // Tạo khối hộp vát chuẩn 8 đỉnh (mặt cắt chữ nhật bao tiết diện h0->h1, rộng bf)
  const h0 = m.h0 * 0.5, h1 = m.h1 * 0.5, b = m.bf * 0.5;
  const geom = new THREE.BoxGeometry(1, 1, 1);
  const pos = geom.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const lx = pos.getX(i); // -0.5 -> p0, +0.5 -> p1
    const ly = pos.getY(i);
    const lz = pos.getZ(i);
    const hh = lx < 0 ? h0 : h1;
    pos.setXYZ(i, (lx + 0.5) * len, ly * 2 * hh, lz * 2 * b);
  }
  geom.computeVertexNormals();
  const mat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(m.color),
    roughness: 0.45,
    metalness: 0.35,
  });
  const mesh = new THREE.Mesh(geom, mat);
  mesh.position.copy(p0);

  // Định hướng trục X địa phương theo vector dir, trục Y vuông góc trong mặt phẳng đứng
  const ex = dir.clone().normalize();
  let up = new THREE.Vector3(0, 1, 0);
  if (Math.abs(ex.dot(up)) > 0.99) up = new THREE.Vector3(1, 0, 0);
  const ez = new THREE.Vector3().crossVectors(ex, up).normalize();
  const ey = new THREE.Vector3().crossVectors(ez, ex).normalize();
  const rotM = new THREE.Matrix4().makeBasis(ex, ey, ez);
  mesh.quaternion.setFromRotationMatrix(rotM);

  mesh.userData = { id: m.id, baseColor: m.color, dcColor: m.dc_color, info: m.info || {} };
  return mesh;
}

function updateCamera() {
  const sinP = Math.sin(phi);
  camera.position.set(
    target.x + radius * sinP * Math.cos(theta),
    target.y + radius * Math.cos(phi),
    target.z + radius * sinP * Math.sin(theta)
  );
  camera.lookAt(target.x, target.y, target.z);
}

function setView(v) {
  target.x = cx0; target.y = cy0; target.z = cz0;
  if (v === "iso") { theta = 0.72; phi = 1.08; radius = spanDiag * 1.28; }
  else if (v === "front") { theta = Math.PI * 0.5; phi = Math.PI * 0.5; radius = spanDiag * 1.35; }
  else if (v === "side") { theta = 0.0; phi = Math.PI * 0.5; radius = spanDiag * 1.35; }
  else if (v === "top") { theta = Math.PI * 0.5; phi = 0.06; radius = spanDiag * 1.35; }
  updateCamera();
}

function toggleColorMode() {
  colorByDc = !colorByDc;
  const btn = document.getElementById("btnDcMode");
  btn.classList.toggle("active", colorByDc);
  pickables.forEach(mesh => {
    if (mesh === selectedMesh) return;
    const c = (colorByDc && mesh.userData.dcColor) ? mesh.userData.dcColor : mesh.userData.baseColor;
    mesh.material.color.set(c);
  });
}

function clearSel() {
  if (selectedMesh && selectedOrigColor) {
    selectedMesh.material.color.set(selectedOrigColor);
    selectedMesh.material.emissive.setHex(0x000000);
  }
  selectedMesh = null;
  selectedOrigColor = null;
  document.getElementById("hud").style.display = "none";
}

function initThree() {
  if (typeof THREE === "undefined") { setTimeout(initThree, 120); return; }
  const stage = document.getElementById("stage");
  const w = stage.clientWidth || 900, h = stage.clientHeight || __H__;

  scene = new THREE.Scene();
  scene.background = new THREE.Color(__CANVAS_BG__);

  camera = new THREE.PerspectiveCamera(42, w / h, 0.1, spanDiag * 20);
  renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  stage.appendChild(renderer.domElement);

  scene.add(new THREE.AmbientLight(0xffffff, 0.72));
  const dl1 = new THREE.DirectionalLight(0xffffff, 0.78);
  dl1.position.set(cx0 + spanDiag, spanDiag * 1.6, cz0 + spanDiag);
  scene.add(dl1);
  const dl2 = new THREE.DirectionalLight(0x93c5fd, 0.35);
  dl2.position.set(cx0 - spanDiag, spanDiag * 0.8, cz0 - spanDiag);
  scene.add(dl2);

  const gridSize = Math.ceil(Math.max(B.max_x, B.max_y) * 1.6);
  const grid = new THREE.GridHelper(gridSize, Math.min(40, Math.max(10, Math.round(gridSize / 2))), __GRID1__, __GRID2__);
  grid.position.set(cx0, 0, cz0);
  scene.add(grid);

  const layerBox = document.getElementById("layerBox");
  (DATA.layers || []).forEach(ld => {
    const grp = new THREE.Group();
    grp.visible = ld.visible !== false;
    scene.add(grp);
    layerGroups[ld.key] = grp;

    const lbl = document.createElement("label");
    lbl.innerHTML = `<input type="checkbox" ${grp.visible ? "checked" : ""} /><span class="dot" style="background:${ld.color}"></span>${ld.label}`;
    lbl.querySelector("input").addEventListener("change", e => { grp.visible = e.target.checked; });
    layerBox.appendChild(lbl);
  });

  (DATA.members || []).forEach(m => {
    const mesh = buildTaperedBarMesh(m);
    (layerGroups[m.layer] || scene).add(mesh);
    pickables.push(mesh);
  });

  (DATA.slabs || []).forEach(s => {
    const geom = new THREE.BoxGeometry(s.sx, s.sz, s.sy);
    const mat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(s.color),
      transparent: (s.opacity || 1.0) < 0.99,
      opacity: s.opacity || 1.0,
      roughness: 0.65,
      metalness: 0.1,
    });
    const mesh = new THREE.Mesh(geom, mat);
    mesh.position.set(s.cx, s.cz, -s.cy);
    mesh.userData = { id: s.id, baseColor: s.color, dcColor: null, info: s.info || {} };
    (layerGroups[s.layer] || scene).add(mesh);
    pickables.push(mesh);
  });

  raycaster = new THREE.Raycaster();
  let dragging = false, btnDown = 0, lastX = 0, lastY = 0, moved = 0;

  renderer.domElement.addEventListener("contextmenu", e => e.preventDefault());
  renderer.domElement.addEventListener("mousedown", e => {
    dragging = true; btnDown = e.button; lastX = e.clientX; lastY = e.clientY; moved = 0;
  });
  window.addEventListener("mouseup", e => {
    if (dragging && moved < 5 && btnDown === 0) {
      const rect = renderer.domElement.getBoundingClientRect();
      const mouse = new THREE.Vector2(
        ((e.clientX - rect.left) / rect.width) * 2 - 1,
        -((e.clientY - rect.top) / rect.height) * 2 + 1
      );
      raycaster.setFromCamera(mouse, camera);
      const visList = pickables.filter(o => o.parent && o.parent.visible);
      const hits = raycaster.intersectObjects(visList, false);
      if (hits.length > 0) {
        clearSel();
        selectedMesh = hits[0].object;
        selectedOrigColor = "#" + selectedMesh.material.color.getHexString();
        selectedMesh.material.color.set("#F43F5E");
        selectedMesh.material.emissive.setHex(0x330812);
        document.getElementById("hudTitle").textContent = "📌 " + selectedMesh.userData.id;
        const rows = Object.entries(selectedMesh.userData.info || {}).map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join("");
        document.getElementById("hudBody").innerHTML = rows;
        document.getElementById("hud").style.display = "block";
      } else {
        clearSel();
      }
    }
    dragging = false;
  });
  window.addEventListener("mousemove", e => {
    if (!dragging) return;
    const dx = e.clientX - lastX, dy = e.clientY - lastY;
    moved += Math.hypot(dx, dy);
    lastX = e.clientX; lastY = e.clientY;
    if (btnDown === 2) {
      const panScale = radius * 0.0014;
      const forward = new THREE.Vector3();
      camera.getWorldDirection(forward);
      const right = new THREE.Vector3().crossVectors(forward, new THREE.Vector3(0, 1, 0)).normalize();
      target.x -= right.x * dx * panScale;
      target.z -= right.z * dx * panScale;
      target.y += dy * panScale;
    } else {
      theta -= dx * 0.007;
      phi = Math.max(0.05, Math.min(Math.PI - 0.05, phi - dy * 0.007));
    }
    updateCamera();
  });
  let viewerActive3d = false;
  const shield3d = document.getElementById("steel-3d-shield");
  const exit3d = document.getElementById("steel-3d-exit");
  function setViewer3dActive(on) {
    viewerActive3d = !!on;
    if (shield3d) shield3d.style.display = viewerActive3d ? "none" : "flex";
    if (exit3d) exit3d.style.display = viewerActive3d ? "inline-flex" : "none";
    stage.style.outline = viewerActive3d ? "2px solid rgba(37,99,235,0.7)" : "none";
  }
  if (shield3d) {
    shield3d.addEventListener("click", e => { if (e.button !== 0) return; e.stopPropagation(); setViewer3dActive(true); });
    shield3d.addEventListener("dblclick", e => { e.stopPropagation(); setViewer3dActive(true); });
    shield3d.addEventListener("wheel", e => {
      if (viewerActive3d) return;
      try {
        const pdoc = window.parent && window.parent.document;
        if (!pdoc) return;
        const scroller = pdoc.querySelector("section.stMain, [data-testid='stMain'], section.main, [data-testid='stAppViewContainer']");
        if (scroller && typeof scroller.scrollBy === "function") {
          scroller.scrollBy({ top: e.deltaY, left: e.deltaX, behavior: "auto" });
          e.preventDefault();
        }
      } catch (_err) {}
    }, { passive: false });
  }
  if (exit3d) {
    exit3d.addEventListener("click", e => { e.stopPropagation(); setViewer3dActive(false); });
  }
  window.addEventListener("keydown", e => { if (e.key === "Escape" && viewerActive3d) setViewer3dActive(false); });
  window.addEventListener("blur", () => { if (viewerActive3d) setViewer3dActive(false); });

  renderer.domElement.addEventListener("wheel", e => {
    if (!viewerActive3d) return;
    e.preventDefault();
    radius = Math.max(3.0, Math.min(spanDiag * 5.0, radius * (e.deltaY > 0 ? 1.1 : 0.91)));
    updateCamera();
  }, { passive: false });

  window.addEventListener("resize", () => {
    const nw = stage.clientWidth || 900, nh = stage.clientHeight || __H__;
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    renderer.setSize(nw, nh);
  });

  updateCamera();
  (function animate() {
    requestAnimationFrame(animate);
    renderer.render(scene, camera);
  })();
}
initThree();
</script>
</body>
</html>
"""
    return (
        tpl.replace("__DATA__", data_json)
        .replace("__BG__", bg)
        .replace("__CARD__", card)
        .replace("__BORDER__", border)
        .replace("__FG__", fg)
        .replace("__MUTED__", muted)
        .replace("__HUD_BG__", hud_bg)
        .replace("__CANVAS_BG__", canvas_bg)
        .replace("__GRID1__", grid_c1)
        .replace("__GRID2__", grid_c2)
        .replace("__H__", str(int(height)))
    )


def render_zamil_3d_viewer(info: ProjectInfo, design_result: Optional[Dict[str, Any]] = None, height: int = 500) -> None:
    """Nhúng trình xem 3D Three.js Khung Zamil đồng bộ chế độ Sáng/Tối."""
    payload = build_zamil_3d_payload(info.steel_zamil, design_result=design_result)
    html = build_steel_threejs_html(payload, dark_bg=not is_light_theme(), height=height)
    st.iframe(html, height=height + 98)


def render_steel_townhouse_3d_viewer(info: ProjectInfo, design_result: Optional[Dict[str, Any]] = None, height: int = 500) -> None:
    """Nhúng trình xem 3D Three.js Nhà phố Khung thép + Sàn Deck đồng bộ chế độ Sáng/Tối."""
    payload = build_steel_townhouse_3d_payload(info.steel_townhouse, design_result=design_result)
    html = build_steel_threejs_html(payload, dark_bg=not is_light_theme(), height=height)
    st.iframe(html, height=height + 98)
