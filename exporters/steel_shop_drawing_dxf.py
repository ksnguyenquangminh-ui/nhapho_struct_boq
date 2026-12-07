"""Bộ xuất Bản vẽ Shop Drawing Chế tạo Nhà máy (.dxf chuẩn CNC — 3 tờ A3 SH-01..SH-03, phông Tahoma)
cho Khung Zamil và Nhà phố Khung thép + Sàn Deck."""

from __future__ import annotations

import io
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

import ezdxf

from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from core.steel.zamil_design import run_zamil_design_checks
from core.steel.zamil_fem import run_zamil_fem_analysis
from models.project_model import ProjectInfo

RHO_STEEL_KG_MM3 = 7.85e-6


# ==============================================================================
# A. LÕI TÍNH TOẠ ĐỘ LỖ CNC & KIỂM TRA KHOẢNG CÁCH LỖ (TCVN 5575:2024 BẢNG 38)
# ==============================================================================
def compute_plate_cnc_spec(
    plate_code: str,
    name: str,
    L_mm: int,
    B_mm: int,
    t_mm: int,
    d_bolt_mm: int,
    n_rows: int,
    n_cols: int,
    qty_plates: int,
    is_baseplate: bool = False,
    is_fin_plate: bool = False,
    weld_hf_mm: int = 0,
    note: str = "",
) -> Dict[str, Any]:
    """Tính tọa độ (X, Y) tâm từng lỗ khoan CNC (mm, gốc dưới-trái 0,0) & kiểm tra khoảng cách TCVN 5575 Bảng 38."""
    L = int(max(120, L_mm))
    B = int(max(100, B_mm))
    t = int(max(6, t_mm))
    d = int(max(12, d_bolt_mm))
    d0 = d + (3 if is_baseplate else 2)

    e_min_req = 1.5 * d0
    p_min_req = 2.5 * d0
    e_x = int(max(math.ceil(e_min_req / 5.0) * 5, min(55, int(round(B * 0.22 / 5.0) * 5))))
    e_y = int(max(math.ceil(e_min_req / 5.0) * 5, min(60, int(round(L * 0.14 / 5.0) * 5))))

    e_x = min(e_x, max(25, (B // 2) - 10))
    e_y = min(e_y, max(25, (L // 2) - 10))

    if is_fin_plate or n_cols == 1:
        xs = [round(float(B - e_x), 1)]
    elif n_cols == 2:
        xs = [round(float(e_x), 1), round(float(B - e_x), 1)]
    else:
        xs = [round(e_x + i * (B - 2.0 * e_x) / (n_cols - 1), 1) for i in range(n_cols)]

    if n_rows <= 1:
        ys = [round(0.5 * L, 1)]
    else:
        ys = [round(e_y + i * (L - 2.0 * e_y) / (n_rows - 1), 1) for i in range(n_rows)]

    holes: List[Dict[str, float]] = []
    idx = 1
    for y in ys:
        for x in xs:
            holes.append({"id": idx, "x_mm": x, "y_mm": y, "d0_mm": float(d0)})
            idx += 1

    edge_vals = [min(h["x_mm"], B - h["x_mm"], h["y_mm"], L - h["y_mm"]) for h in holes]
    e_actual = min(edge_vals) if edge_vals else 0.0
    p_actual = 9999.0
    for i in range(len(holes)):
        for j in range(i + 1, len(holes)):
            dist = math.hypot(holes[i]["x_mm"] - holes[j]["x_mm"], holes[i]["y_mm"] - holes[j]["y_mm"])
            if dist < p_actual:
                p_actual = dist
    if len(holes) <= 1:
        p_actual = float(min(L, B))

    inside_ok = all((0.5 * d0 < h["x_mm"] < B - 0.5 * d0) and (0.5 * d0 < h["y_mm"] < L - 0.5 * d0) for h in holes)
    spacing_ok = inside_ok and (e_actual >= e_min_req - 0.1) and (p_actual >= p_min_req - 0.1)

    unit_wt = round(L * B * t * RHO_STEEL_KG_MM3, 2)
    total_wt = round(unit_wt * max(1, int(qty_plates)), 1)

    return {
        "plate_code": plate_code,
        "name": name,
        "L_mm": L,
        "B_mm": B,
        "t_mm": t,
        "d_bolt_mm": d,
        "d0_mm": d0,
        "n_rows": n_rows,
        "n_cols": n_cols,
        "n_holes": len(holes),
        "holes": holes,
        "e_actual_mm": round(e_actual, 1),
        "p_actual_mm": round(p_actual, 1),
        "e_min_req_mm": round(e_min_req, 1),
        "p_min_req_mm": round(p_min_req, 1),
        "spacing_ok": spacing_ok,
        "qty_plates": max(1, int(qty_plates)),
        "unit_wt_kg": unit_wt,
        "total_wt_kg": total_wt,
        "weld_hf_mm": int(weld_hf_mm),
        "note": note,
    }


def build_zamil_shop_drawing_data(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Tổng hợp đầy đủ dữ liệu chế tạo CNC (BOM cấu kiện, Bản mã & Tọa độ khoan lỗ, Sơn PCCC) cho Khung Zamil."""
    cfg = info.steel_zamil
    fem_r = fem or run_zamil_fem_analysis(info, cfg)
    des_r = design or run_zamil_design_checks(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_zamil_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["mesh"]["geom"]

    n_frames = int(geom["num_frames"])
    n_sp = int(geom["num_spans"])
    n_cols_tot = n_frames * (2 + (1 if n_sp == 2 else 0))
    bc, ec, rc = cb["base_conn"], cb["eave_conn"], cb["ridge_conn"]

    plates = [
        compute_plate_cnc_spec(
            "BP-01", "Bản đế Chân cột C1",
            bc["plate_L_mm"], bc["plate_B_mm"], bc["plate_t_mm"],
            bc["bolt_diam_mm"], max(2, bc["bolt_qty"] // 2), 2,
            qty_plates=n_cols_tot, is_baseplate=True, weld_hf_mm=bc["weld_hf_mm"],
            note=f"Chân {bc['support_mode']} • Neo {bc['bolt_label']}",
        ),
        compute_plate_cnc_spec(
            "EP-01", "Mặt bích Nách khung R1",
            ec["plate_L_mm"], ec["plate_B_mm"], ec["plate_t_mm"],
            ec["bolt_diam_mm"], ec["bolt_rows"], 2,
            qty_plates=n_frames * n_sp * 4, is_baseplate=False, weld_hf_mm=ec["weld_hf_mm"],
            note=f"Nút cứng nách • {ec['bolt_label']}",
        ),
        compute_plate_cnc_spec(
            "EP-02", "Mặt bích Đỉnh kèo R2",
            rc["plate_L_mm"], rc["plate_B_mm"], rc["plate_t_mm"],
            rc["bolt_diam_mm"], rc["bolt_rows"], 2,
            qty_plates=n_frames * n_sp * 2, is_baseplate=False, weld_hf_mm=rc["weld_hf_mm"],
            note=f"Nối đỉnh kèo • {rc['bolt_label']}",
        ),
    ]

    He_mm = int(round(float(geom["eave_height_m"]) * 1000))
    hx_mm = int(round((float(geom["haunch_x_m"]) / max(math.cos(math.radians(geom["roof_angle_deg"])), 0.7)) * 1000))
    mid_mm = int(round(max(1000.0, float(geom["half_rafter_slope_m"]) * 1000 - hx_mm)))
    h_c_avg = int(round(0.5 * (cfg.col_h_bot_mm + cfg.col_h_top_mm)))
    h_r1_avg = int(round(0.5 * (cfg.rafter_h_eave_mm + cfg.rafter_h_mid_mm)))
    h_r2_avg = int(round(0.5 * (cfg.rafter_h_mid_mm + cfg.rafter_h_ridge_mm)))

    bom_rows = [
        {"Mark": "C1-W", "Cấu kiện": "Bụng cột biên vát", "Quy cách": f"PL {cfg.col_tw_mm}×({cfg.col_h_bot_mm}->{cfg.col_h_top_mm})", "Dài (mm)": He_mm, "SL": n_frames * 2, "KL 1 cái (kg)": round(h_c_avg * cfg.col_tw_mm * He_mm * RHO_STEEL_KG_MM3, 1)},
        {"Mark": "C1-F", "Cấu kiện": "Cánh cột biên C1", "Quy cách": f"PL {cfg.col_tf_mm}×{cfg.col_bf_mm}", "Dài (mm)": He_mm, "SL": n_frames * 4, "KL 1 cái (kg)": round(cfg.col_bf_mm * cfg.col_tf_mm * He_mm * RHO_STEEL_KG_MM3, 1)},
        {"Mark": "R1-W", "Cấu kiện": "Bụng kèo nách vát", "Quy cách": f"PL {cfg.rafter_tw_mm}×({cfg.rafter_h_eave_mm}->{cfg.rafter_h_mid_mm})", "Dài (mm)": hx_mm, "SL": n_frames * n_sp * 2, "KL 1 cái (kg)": round(h_r1_avg * cfg.rafter_tw_mm * hx_mm * RHO_STEEL_KG_MM3, 1)},
        {"Mark": "R1-F", "Cấu kiện": "Cánh kèo nách R1", "Quy cách": f"PL {cfg.rafter_tf_mm}×{cfg.rafter_bf_mm}", "Dài (mm)": hx_mm, "SL": n_frames * n_sp * 4, "KL 1 cái (kg)": round(cfg.rafter_bf_mm * cfg.rafter_tf_mm * hx_mm * RHO_STEEL_KG_MM3, 1)},
        {"Mark": "R2-W", "Cấu kiện": "Bụng kèo đỉnh R2", "Quy cách": f"PL {cfg.rafter_tw_mm}×({cfg.rafter_h_mid_mm}->{cfg.rafter_h_ridge_mm})", "Dài (mm)": mid_mm, "SL": n_frames * n_sp * 2, "KL 1 cái (kg)": round(h_r2_avg * cfg.rafter_tw_mm * mid_mm * RHO_STEEL_KG_MM3, 1)},
        {"Mark": "R2-F", "Cấu kiện": "Cánh kèo đỉnh R2", "Quy cách": f"PL {cfg.rafter_tf_mm}×{cfg.rafter_bf_mm}", "Dài (mm)": mid_mm, "SL": n_frames * n_sp * 4, "KL 1 cái (kg)": round(cfg.rafter_bf_mm * cfg.rafter_tf_mm * mid_mm * RHO_STEEL_KG_MM3, 1)},
    ]
    for p in plates:
        bom_rows.append({"Mark": p["plate_code"], "Cấu kiện": p["name"], "Quy cách": f"PL {p['t_mm']}×{p['B_mm']}", "Dài (mm)": p["L_mm"], "SL": p["qty_plates"], "KL 1 cái (kg)": p["unit_wt_kg"]})
    for r in bom_rows:
        r["Tổng KL (kg)"] = round(float(r["KL 1 cái (kg)"]) * int(r["SL"]), 1)

    pz = ec.get("panel_zone") or {}
    return {
        "kind": "zamil",
        "cfg": cfg,
        "geom": geom,
        "des": des_r,
        "cb": cb,
        "plates": plates,
        "bom_rows": bom_rows,
        "doubler_plate_t_mm": int(pz.get("doubler_plate_t_mm", 0)),
        "web_stiffener_notes": des_r.get("web_stiffener_notes") or [],
    }


def build_townhouse_shop_drawing_data(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Tổng hợp đầy đủ dữ liệu chế tạo CNC (BOM cấu kiện, Bản mã & Tọa độ khoan lỗ, Đinh Stud & PCCC) cho Nhà phố Khung thép."""
    cfg = info.steel_townhouse
    fem_r = fem or run_steel_townhouse_fem(info, cfg)
    des_r = design or run_steel_townhouse_design(info, fem_result=fem_r, cfg=cfg)
    cb = conn_boq or build_steel_townhouse_connections_and_boq(info, fem_result=fem_r, design_result=des_r)
    geom = fem_r["geom"]

    n_cols = int(geom["n_cols_plan"])
    n_st = int(geom["num_stories"])
    n_bx = int(geom["num_bays_x"])
    n_by = int(geom["num_bays_y"])
    sb_cnt = int(geom["sec_beam_count_per_bay"])
    bc, j2, j3, j4 = cb["base_conn"], cb["beam_col_conn"], cb["fin_conn"], cb["splice_conn"]

    plates = [
        compute_plate_cnc_spec(
            "BP-01", "Bản đế Chân cột 2P",
            bc["plate_L_mm"], bc["plate_B_mm"], bc["plate_t_mm"],
            bc["bolt_diam_mm"], max(2, bc["bolt_qty"] // 2), 2,
            qty_plates=n_cols, is_baseplate=True, weld_hf_mm=bc["weld_hf_mm"],
            note=f"Chân {cfg.base_support} • {bc['bolt_label']}",
        ),
        compute_plate_cnc_spec(
            "EP-01", "Mặt bích Dầm chính – Cột",
            j2["plate_L_mm"], j2["plate_B_mm"], j2["plate_t_mm"],
            j2["bolt_diam_mm"], j2["bolt_rows"], 2,
            qty_plates=n_st * (n_by + 1) * n_bx * 2, is_baseplate=False, weld_hf_mm=j2["weld_hf_mm"],
            note=f"Nút cứng khung X • {j2['bolt_label']}",
        ),
        compute_plate_cnc_spec(
            "FP-01", "Bản mã cắt Fin Plate Dầm phụ",
            int(j3.get("plate_L_mm", 180)), int(j3.get("plate_B_mm", 110)), int(j3.get("plate_t_mm", 10)),
            int(j3["bolt_diam_mm"]), max(2, int(j3["bolt_qty"])), 1,
            qty_plates=n_st * n_by * sb_cnt * 2, is_baseplate=False, is_fin_plate=True, weld_hf_mm=int(j3.get("weld_hf_mm", 6)),
            note=f"Liên kết khớp dầm phụ • {j3['bolt_label']}",
        ),
        compute_plate_cnc_spec(
            "SP-01", "Bản ốp cánh Nối cột tầng",
            int(j4.get("plate_L_mm", 440)), int(j4.get("plate_B_mm", int(geom["sec_col"].bf_mm))), int(j4.get("plate_t_mm", 12)),
            int(j4["bolt_diam_mm"]), 4, 2,
            qty_plates=n_cols * max(1, (n_st - 1) // 2) * 2, is_baseplate=False, weld_hf_mm=0,
            note=f"Nối cột +1.0m trên sàn • {j4['bolt_label']}",
        ),
    ]

    sec_c, sec_mb, sec_tb, sec_sb = geom["sec_col"], geom["sec_mb"], geom["sec_tb"], geom["sec_sb"]
    W_mm = int(round(float(geom["width_x_m"]) * 1000))
    Ly_bay_mm = int(round(float(geom["bay_y_m"]) * 1000))
    H_tot_mm = int(round(float(geom["total_height_m"]) * 1000))
    bom_rows = [
        {"Mark": "COL-01", "Cấu kiện": f"Cột thép chính {cfg.col_profile}", "Quy cách": cfg.col_profile, "Dài (mm)": H_tot_mm, "SL": n_cols, "KL 1 cái (kg)": round(sec_c.weight_kg_m * float(geom["total_height_m"]), 1)},
        {"Mark": "MB-01", "Cấu kiện": f"Dầm chính X {cfg.main_beam_profile}", "Quy cách": cfg.main_beam_profile, "Dài (mm)": W_mm, "SL": n_st * (n_by + 1), "KL 1 cái (kg)": round(sec_mb.weight_kg_m * float(geom["width_x_m"]), 1)},
        {"Mark": "TB-01", "Cấu kiện": f"Dầm dọc Y {cfg.tie_beam_profile}", "Quy cách": cfg.tie_beam_profile, "Dài (mm)": Ly_bay_mm, "SL": n_st * (n_bx + 1) * n_by, "KL 1 cái (kg)": round(sec_tb.weight_kg_m * float(geom["bay_y_m"]), 1)},
        {"Mark": "SB-01", "Cấu kiện": f"Dầm phụ Deck {cfg.sec_beam_profile}", "Quy cách": cfg.sec_beam_profile, "Dài (mm)": W_mm, "SL": n_st * n_by * sb_cnt, "KL 1 cái (kg)": round(sec_sb.weight_kg_m * float(geom["width_x_m"]), 1)},
    ]
    for p in plates:
        bom_rows.append({"Mark": p["plate_code"], "Cấu kiện": p["name"], "Quy cách": f"PL {p['t_mm']}×{p['B_mm']}", "Dài (mm)": p["L_mm"], "SL": p["qty_plates"], "KL 1 cái (kg)": p["unit_wt_kg"]})
    for r in bom_rows:
        r["Tổng KL (kg)"] = round(float(r["KL 1 cái (kg)"]) * int(r["SL"]), 1)

    pz = j2.get("panel_zone") or {}
    return {
        "kind": "townhouse_steel",
        "cfg": cfg,
        "geom": geom,
        "des": des_r,
        "cb": cb,
        "plates": plates,
        "bom_rows": bom_rows,
        "doubler_plate_t_mm": int(pz.get("doubler_plate_t_mm", 0)),
    }


# ==============================================================================
# B. HỆ HÀM VẼ DXF CHUẨN SHOP DRAWING (PHÔNG TAHOMA — NHÃN KHÔNG KHUNG BAO)
# ==============================================================================
def _init_shop_dxf() -> Tuple[Any, Any]:
    doc = ezdxf.new("R2010")
    doc.styles.add("VN_TAHOMA", font="tahoma.ttf")
    for name, col, lw in [
        ("SH_BORDER", 7, 35),
        ("SH_STEEL_MAIN", 4, 35),
        ("SH_PLATE", 3, 30),
        ("SH_HOLE", 1, 20),
        ("SH_CENTER", 8, 13),
        ("SH_WELD", 6, 20),
        ("SH_DIM", 2, 15),
        ("SH_TEXT", 7, 18),
        ("SH_TABLE", 8, 15),
    ]:
        if name not in doc.layers:
            doc.layers.add(name, color=col, lineweight=lw)
    return doc, doc.modelspace()


def _txt(msp: Any, x: float, y: float, text: str, h: float = 34.0, layer: str = "SH_TEXT", align: str = "LEFT") -> None:
    t = msp.add_text(str(text), dxfattribs={"style": "VN_TAHOMA", "height": h, "layer": layer})
    if align == "CENTER":
        t.dxf.insert = (x, y)
        t.dxf.align_point = (x, y)
        t.dxf.halign = 1
    elif align == "RIGHT":
        t.dxf.insert = (x, y)
        t.dxf.align_point = (x, y)
        t.dxf.halign = 2
    else:
        t.dxf.insert = (x, y)


def _draw_a3_sheet_frame(msp: Any, ox: float, oy: float, sheet_code: str, sheet_title: str, project_name: str) -> None:
    W, H = 4200.0, 2970.0
    msp.add_lwpolyline([(ox, oy), (ox + W, oy), (ox + W, oy + H), (ox, oy + H), (ox, oy)], dxfattribs={"layer": "SH_BORDER"})
    msp.add_lwpolyline([(ox + 120, oy + 70), (ox + W - 70, oy + 70), (ox + W - 70, oy + H - 70), (ox + 120, oy + H - 70), (ox + 120, oy + 70)], dxfattribs={"layer": "SH_BORDER"})

    tx0, ty0, tx1, ty1 = ox + W - 1420, oy + 70, ox + W - 70, oy + 410
    msp.add_lwpolyline([(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1), (tx0, ty0)], dxfattribs={"layer": "SH_BORDER"})
    msp.add_line((tx0, ty0 + 240), (tx1, ty0 + 240), dxfattribs={"layer": "SH_TABLE"})
    msp.add_line((tx0, ty0 + 130), (tx1, ty0 + 130), dxfattribs={"layer": "SH_TABLE"})
    msp.add_line((tx1 - 280, ty0), (tx1 - 280, ty0 + 240), dxfattribs={"layer": "SH_TABLE"})

    _txt(msp, tx0 + 22, ty0 + 305, "CTY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA", h=32)
    _txt(msp, tx0 + 22, ty0 + 258, "Giám Đốc. Kỹ Sư Nguyễn Quang Minh • TCVN 5575:2024", h=24)
    _txt(msp, tx0 + 22, ty0 + 172, f"CT: {str(project_name or 'Kết cấu Thép')[:44]}", h=28)
    _txt(msp, tx0 + 22, ty0 + 82, sheet_title[:52], h=26)
    _txt(msp, tx0 + 22, ty0 + 30, f"Ngày xuất: {datetime.now().strftime('%d/%m/%Y')} • SHOP DRAWING CNC", h=22)
    _txt(msp, tx1 - 140, ty0 + 152, "KÝ HIỆU", h=22, align="CENTER")
    _txt(msp, tx1 - 140, ty0 + 68, sheet_code, h=52, align="CENTER")

    _txt(msp, ox + 170, oy + H - 150, f"{sheet_code} — {sheet_title}", h=56)


def _draw_dim_h(msp: Any, x1: float, x2: float, y: float, label: str) -> None:
    msp.add_line((x1, y), (x2, y), dxfattribs={"layer": "SH_DIM"})
    msp.add_line((x1, y - 22), (x1, y + 22), dxfattribs={"layer": "SH_DIM"})
    msp.add_line((x2, y - 22), (x2, y + 22), dxfattribs={"layer": "SH_DIM"})
    _txt(msp, 0.5 * (x1 + x2), y + 12, label, h=24, layer="SH_DIM", align="CENTER")


def _draw_dim_v(msp: Any, x: float, y1: float, y2: float, label: str) -> None:
    msp.add_line((x, y1), (x, y2), dxfattribs={"layer": "SH_DIM"})
    msp.add_line((x - 22, y1), (x + 22, y1), dxfattribs={"layer": "SH_DIM"})
    msp.add_line((x - 22, y2), (x + 22, y2), dxfattribs={"layer": "SH_DIM"})
    _txt(msp, x + 16, 0.5 * (y1 + y2) - 10, label, h=24, layer="SH_DIM", align="LEFT")


def _draw_weld_callout(msp: Any, x: float, y: float, dx: float, dy: float, hf_mm: int, extra: str = "") -> None:
    ex, ey = x + dx, y + dy
    msp.add_line((x, y), (ex, ey), dxfattribs={"layer": "SH_WELD"})
    sx = 180.0 if dx >= 0 else -180.0
    msp.add_line((ex, ey), (ex + sx, ey), dxfattribs={"layer": "SH_WELD"})
    tx = ex + (40.0 if sx > 0 else -140.0)
    msp.add_lwpolyline([(tx, ey), (tx + 28, ey), (tx, ey + 28), (tx, ey)], dxfattribs={"layer": "SH_WELD"})
    _txt(msp, tx + 34, ey + 6, f"hf={hf_mm} {extra}".strip(), h=22, layer="SH_WELD")


def _draw_table(msp: Any, x0: float, y_top: float, col_ws: Sequence[float], row_h: float, headers: Sequence[str], rows: Sequence[Sequence[Any]], title: str) -> float:
    _txt(msp, x0, y_top + 18, title, h=30)
    tot_w = sum(col_ws)
    all_rows = [list(headers)] + [list(r) for r in rows]
    y = y_top
    for r_i, row in enumerate(all_rows):
        y_bot = y - row_h
        msp.add_lwpolyline([(x0, y), (x0 + tot_w, y), (x0 + tot_w, y_bot), (x0, y_bot), (x0, y)], dxfattribs={"layer": "SH_TABLE"})
        cx = x0
        for c_i, (val, cw) in enumerate(zip(row, col_ws)):
            if c_i > 0:
                msp.add_line((cx, y), (cx, y_bot), dxfattribs={"layer": "SH_TABLE"})
            _txt(msp, cx + 10, y_bot + row_h * 0.28, str(val)[:36], h=21 if r_i == 0 else 19)
            cx += cw
        y = y_bot
    return y


def _draw_cnc_plate_detail(msp: Any, ox: float, oy: float, max_box_w: float, max_box_h: float, plate: Dict[str, Any]) -> None:
    L, B = float(plate["L_mm"]), float(plate["B_mm"])
    sc = min((max_box_w - 180.0) / max(B, 1.0), (max_box_h - 210.0) / max(L, 1.0))
    pw, ph = B * sc, L * sc
    x0 = ox + 0.5 * (max_box_w - pw)
    y0 = oy + 110.0

    msp.add_lwpolyline([(x0, y0), (x0 + pw, y0), (x0 + pw, y0 + ph), (x0, y0 + ph), (x0, y0)], dxfattribs={"layer": "SH_PLATE"})
    msp.add_line((x0 + pw * 0.5, y0 - 30), (x0 + pw * 0.5, y0 + ph + 30), dxfattribs={"layer": "SH_CENTER"})
    msp.add_line((x0 - 30, y0 + ph * 0.5), (x0 + pw + 30, y0 + ph * 0.5), dxfattribs={"layer": "SH_CENTER"})

    msp.add_circle((x0, y0), radius=14.0, dxfattribs={"layer": "SH_HOLE"})
    _txt(msp, x0 - 45, y0 - 44, "(0,0) CNC", h=20, layer="SH_HOLE")

    r_hole = max(8.0, 0.5 * float(plate["d0_mm"]) * sc)
    for h in plate["holes"]:
        hx = x0 + h["x_mm"] * sc
        hy = y0 + h["y_mm"] * sc
        msp.add_circle((hx, hy), radius=r_hole, dxfattribs={"layer": "SH_HOLE"})
        msp.add_line((hx - r_hole * 1.4, hy), (hx + r_hole * 1.4, hy), dxfattribs={"layer": "SH_CENTER"})
        msp.add_line((hx, hy - r_hole * 1.4), (hx, hy + r_hole * 1.4), dxfattribs={"layer": "SH_CENTER"})
        _txt(msp, hx + r_hole + 5, hy - 8, f"H{h['id']}", h=16, layer="SH_TEXT")

    _draw_dim_h(msp, x0, x0 + pw, y0 + ph + 45, f"B={plate['B_mm']}")
    _draw_dim_v(msp, x0 + pw + 40, y0, y0 + ph, f"L={plate['L_mm']}")

    _txt(msp, ox + 20, oy + 52, f"{plate['plate_code']}: {plate['name']} — PL {plate['L_mm']}×{plate['B_mm']}×{plate['t_mm']} (SL: {plate['qty_plates']})", h=23)
    ok_s = "ĐẠT Bảng 38" if plate["spacing_ok"] else "SOÁT KHOẢNG CÁCH"
    _txt(msp, ox + 20, oy + 16, f"Khoan {plate['n_holes']} lỗ Ø{plate['d0_mm']} (BL M{plate['d_bolt_mm']}) • e={plate['e_actual_mm']}mm, p={plate['p_actual_mm']}mm ({ok_s})", h=20)


def _dxf_to_bytes(doc: Any) -> bytes:
    sbuf = io.StringIO()
    doc.write(sbuf)
    return sbuf.getvalue().encode("utf-8")


# ==============================================================================
# C. XUẤT SHOP DRAWING KHUNG ZAMIL (3 TỜ A3 SH-01..SH-03)
# ==============================================================================
def export_zamil_shop_drawing_dxf_bytes(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất trọn bộ 3 tờ Bản vẽ Shop Drawing Chế tạo nhà máy Khung Zamil (.dxf chuẩn CNC)."""
    sd = build_zamil_shop_drawing_data(info, fem=fem, design=design, conn_boq=conn_boq)
    cfg, geom, cb = sd["cfg"], sd["geom"], sd["cb"]
    doc, msp = _init_shop_dxf()

    ox1, oy1 = 0.0, 0.0
    _draw_a3_sheet_frame(msp, ox1, oy1, "SH-01", "CHẾ TẠO CỘT VÁT C1, KÈO VÁT R1-R2 & BẢNG KÊ PHÔI (BOM)", info.project_name)

    cx0, cy0 = ox1 + 260, oy1 + 1750
    col_len_u = 1550.0
    hb_u = max(140.0, cfg.col_h_bot_mm * 0.42)
    ht_u = max(210.0, cfg.col_h_top_mm * 0.42)
    msp.add_lwpolyline([(cx0, cy0), (cx0 + col_len_u, cy0), (cx0 + col_len_u, cy0 + ht_u), (cx0, cy0 + hb_u), (cx0, cy0)], dxfattribs={"layer": "SH_STEEL_MAIN"})
    msp.add_lwpolyline([(cx0 - 26, cy0 - 50), (cx0, cy0 - 50), (cx0, cy0 + hb_u + 50), (cx0 - 26, cy0 + hb_u + 50), (cx0 - 26, cy0 - 50)], dxfattribs={"layer": "SH_PLATE"})
    msp.add_lwpolyline([(cx0 + col_len_u, cy0 - 45), (cx0 + col_len_u + 26, cy0 - 45), (cx0 + col_len_u + 26, cy0 + ht_u + 45), (cx0 + col_len_u, cy0 + ht_u + 45), (cx0 + col_len_u, cy0 - 45)], dxfattribs={"layer": "SH_PLATE"})
    for frac in (0.25, 0.50, 0.75):
        sx = cx0 + frac * col_len_u
        sh = hb_u + frac * (ht_u - hb_u)
        msp.add_line((sx, cy0), (sx, cy0 + sh), dxfattribs={"layer": "SH_PLATE"})
    _draw_dim_h(msp, cx0, cx0 + col_len_u, cy0 + ht_u + 90, f"L_C1 = {int(round(geom['eave_height_m']*1000))} mm")
    _draw_dim_v(msp, cx0 - 110, cy0, cy0 + hb_u, f"h1={cfg.col_h_bot_mm}")
    _draw_dim_v(msp, cx0 + col_len_u + 65, cy0, cy0 + ht_u, f"h2={cfg.col_h_top_mm}")
    _draw_weld_callout(msp, cx0 + 280, cy0 + hb_u + 15, 110, 90, cb["base_conn"]["weld_hf_mm"], "Cánh-Bụng")
    pz_txt = f" • Bản ốp Panel Zone t_dp={sd['doubler_plate_t_mm']}mm" if sd["doubler_plate_t_mm"] > 0 else ""
    _txt(msp, cx0, cy0 - 105, f"CẤU KIỆN C1 — H({cfg.col_h_bot_mm}->{cfg.col_h_top_mm})×{cfg.col_bf_mm}×{cfg.col_tw_mm}×{cfg.col_tf_mm} ({cfg.steel_grade}){pz_txt}", h=26)

    rx0, ry0 = ox1 + 2180, oy1 + 1750
    r1_u, r2_u = 660.0, 1020.0
    he_u = max(200.0, cfg.rafter_h_eave_mm * 0.40)
    hm_u = max(140.0, cfg.rafter_h_mid_mm * 0.40)
    hr_u = max(130.0, cfg.rafter_h_ridge_mm * 0.40)
    msp.add_lwpolyline([(rx0, ry0), (rx0 + r1_u, ry0), (rx0 + r1_u + r2_u, ry0), (rx0 + r1_u + r2_u, ry0 + hr_u), (rx0 + r1_u, ry0 + hm_u), (rx0, ry0 + he_u), (rx0, ry0)], dxfattribs={"layer": "SH_STEEL_MAIN"})
    msp.add_line((rx0 + r1_u, ry0), (rx0 + r1_u, ry0 + hm_u), dxfattribs={"layer": "SH_PLATE"})
    _draw_dim_h(msp, rx0, rx0 + r1_u, ry0 + he_u + 90, f"R1={int(round(geom['haunch_x_m']*1000))}")
    _draw_dim_h(msp, rx0 + r1_u, rx0 + r1_u + r2_u, ry0 + he_u + 90, f"R2={int(round((geom['half_rafter_slope_m']-geom['haunch_x_m'])*1000))}")
    _draw_weld_callout(msp, rx0 + 180, ry0 + he_u - 15, 100, 95, cb["eave_conn"]["weld_hf_mm"], "Hàn bích EP-01")
    _txt(msp, rx0, ry0 - 105, f"CẤU KIỆN KÈO R1–R2 — H({cfg.rafter_h_eave_mm}->{cfg.rafter_h_mid_mm}->{cfg.rafter_h_ridge_mm})×{cfg.rafter_bf_mm}×{cfg.rafter_tw_mm}×{cfg.rafter_tf_mm}", h=26)

    _draw_table(
        msp, ox1 + 170, oy1 + 1450,
        [240, 620, 620, 260, 180, 260, 280], 78,
        ["Ký hiệu", "Tên phôi cấu kiện", "Quy cách thép tấm / hình", "Dài (mm)", "SL", "KL/cái (kg)", "Tổng (kg)"],
        [[r["Mark"], r["Cấu kiện"], r["Quy cách"], r["Dài (mm)"], r["SL"], r["KL 1 cái (kg)"], r["Tổng KL (kg)"]] for r in sd["bom_rows"]],
        "BẢNG KÊ PHÔI CHẾ TẠO (BILL OF MATERIALS — KHUNG ZAMIL)",
    )

    ox2, oy2 = 4600.0, 0.0
    _draw_a3_sheet_frame(msp, ox2, oy2, "SH-02", "CHI TIẾT BẢN MÃ GIA CÔNG CNC & BẢNG TỌA ĐỘ KHOAN LỖ", info.project_name)
    for idx_p, pl in enumerate(sd["plates"]):
        _draw_cnc_plate_detail(msp, ox2 + 160 + idx_p * 1260, oy2 + 1580, 1200, 1060, pl)

    hole_tbl_rows: List[List[Any]] = []
    for pl in sd["plates"]:
        coords_str = ", ".join(f"({h['x_mm']:.0f},{h['y_mm']:.0f})" for h in pl["holes"][:6])
        if len(pl["holes"]) > 6:
            coords_str += f" ... +{len(pl['holes'])-6} lỗ"
        hole_tbl_rows.append(
            [pl["plate_code"], f"PL {pl['L_mm']}×{pl['B_mm']}×{pl['t_mm']}", f"Ø{pl['d0_mm']} ({pl['n_holes']} lỗ)", f"e={pl['e_actual_mm']} / p={pl['p_actual_mm']}", "ĐẠT" if pl["spacing_ok"] else "SOÁT", coords_str]
        )
    _draw_table(
        msp, ox2 + 170, oy2 + 1420,
        [220, 440, 340, 400, 180, 1180], 86,
        ["Mã bản", "Kích thước (mm)", "Khoan lỗ CNC", "e / p thực (mm)", "Bảng 38", "Tọa độ tâm lỗ (X, Y) mm từ gốc (0,0)"],
        hole_tbl_rows,
        "BẢNG TỌA ĐỘ KHOAN LỖ CNC (GỐC (0,0) TẠI GÓC DƯỚI-TRÁI BẢN MÃ)",
    )

    ox3, oy3 = 9200.0, 0.0
    _draw_a3_sheet_frame(msp, ox3, oy3, "SH-03", "LỊCH BU-LÔNG, PHUN BI Sa 2.5 & SƠN CHỐNG CHÁY PCCC (Ap/V)", info.project_name)
    sf = cb.get("surface_fire") or {}
    sf_rows = sf.get("member_rows") or []
    y_after = _draw_table(
        msp, ox3 + 170, oy3 + 2580,
        [760, 260, 280, 300, 320, 320, 380], 84,
        ["Cấu kiện thép", "Lộ lửa", "Chu vi Hp (m)", "Tổng dài (m)", "DT sơn (m²)", "Ap/V (m⁻¹)", "DFT R60 / R90 (mm)"],
        [[r["Cấu kiện"], r["Lộ lửa"], r["Chu vi Hp (m)"], r["Tổng dài (m)"], r["Diện tích sơn (m²)"], r["Hệ số Ap/V (m⁻¹)"], r["DFT R60 / R90 (mm)"]] for r in sf_rows],
        f"BẢNG BÓC TÁCH SƠN CHỐNG GỈ & SƠN CHỐNG CHÁY PCCC (TỔNG {sf.get('total_fire_paint_m2', 0):,.1f} m²)",
    )
    notes = [
        "GHI CHÚ CHẾ TẠO & NGHIỆM THU TẠI NHÀ MÁY (TCVN 5575:2024 & QCVN 06:2022/BXD):",
        f"1. Vật liệu thép: {cfg.steel_grade}. Sai số cắt CNC chiều dài <= ±2 mm, vị trí tâm lỗ bu-lông <= ±1.0 mm.",
        "2. Hàn tự động dưới lớp thuốc (SAW) cho đường hàn cánh–bụng; kiểm tra siêu âm (UT) 100% đường hàn nối đối đầu cánh chịu kéo.",
        "3. Làm sạch bề mặt bằng phun bi đạt cấp Sa 2.5 trước khi sơn 2 lớp lót Epoxy giàu kẽm (DFT >= 75 µm).",
        f"4. Sơn chống cháy Intumescent theo hệ số tiết diện Ap/V max = {sf.get('max_Ap_V', 150):.0f} m⁻¹ (DFT tham khảo R60: {sf.get('dft_r60_mm', 1.0):.2f} mm, R90: {sf.get('dft_r90_mm', 1.6):.2f} mm).",
    ]
    for i, ln in enumerate(notes):
        _txt(msp, ox3 + 170, y_after - 110 - i * 62, ln, h=26 if i == 0 else 23)

    return _dxf_to_bytes(doc)


# ==============================================================================
# D. XUẤT SHOP DRAWING NHÀ PHỐ KHUNG THÉP + SÀN DECK (3 TỜ A3 SH-01..SH-03)
# ==============================================================================
def export_townhouse_shop_drawing_dxf_bytes(
    info: ProjectInfo,
    fem: Optional[Dict[str, Any]] = None,
    design: Optional[Dict[str, Any]] = None,
    conn_boq: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất trọn bộ 3 tờ Bản vẽ Shop Drawing Chế tạo nhà máy Nhà phố Khung thép + Sàn Deck (.dxf chuẩn CNC)."""
    sd = build_townhouse_shop_drawing_data(info, fem=fem, design=design, conn_boq=conn_boq)
    cfg, geom, cb = sd["cfg"], sd["geom"], sd["cb"]
    doc, msp = _init_shop_dxf()

    ox1, oy1 = 0.0, 0.0
    _draw_a3_sheet_frame(msp, ox1, oy1, "SH-01", "CHẾ TẠO CỘT THÉP H, DẦM CHÍNH RẢI STUD & BẢNG KÊ PHÔI", info.project_name)

    cx0, cy0 = ox1 + 260, oy1 + 1760
    c_len_u, c_h_u = 1520.0, 220.0
    msp.add_lwpolyline([(cx0, cy0), (cx0 + c_len_u, cy0), (cx0 + c_len_u, cy0 + c_h_u), (cx0, cy0 + c_h_u), (cx0, cy0)], dxfattribs={"layer": "SH_STEEL_MAIN"})
    msp.add_lwpolyline([(cx0 - 26, cy0 - 50), (cx0, cy0 - 50), (cx0, cy0 + c_h_u + 50), (cx0 - 26, cy0 + c_h_u + 50), (cx0 - 26, cy0 - 50)], dxfattribs={"layer": "SH_PLATE"})
    msp.add_lwpolyline([(cx0 + c_len_u - 210, cy0 - 18), (cx0 + c_len_u, cy0 - 18), (cx0 + c_len_u, cy0 + c_h_u + 18), (cx0 + c_len_u - 210, cy0 + c_h_u + 18), (cx0 + c_len_u - 210, cy0 - 18)], dxfattribs={"layer": "SH_PLATE"})
    _draw_dim_h(msp, cx0, cx0 + c_len_u, cy0 + c_h_u + 85, f"Đoạn cột T1+1.0m = {int(round((cfg.story_h1_m+1.0)*1000))} mm")
    _draw_weld_callout(msp, cx0 + 160, cy0 + c_h_u, 90, 90, cb["base_conn"]["weld_hf_mm"], "Hàn BP-01")
    pz_txt = f" • Bản ốp Panel Zone t_dp={sd['doubler_plate_t_mm']}mm" if sd["doubler_plate_t_mm"] > 0 else ""
    _txt(msp, cx0, cy0 - 95, f"CẤU KIỆN CỘT {cfg.col_profile} ({cfg.steel_grade}) — Nối cột SP-01 +1.0m trên sàn{pz_txt}", h=25)

    bx0, by0 = ox1 + 2160, oy1 + 1760
    b_len_u, b_h_u = 1620.0, 210.0
    msp.add_lwpolyline([(bx0, by0), (bx0 + b_len_u, by0), (bx0 + b_len_u, by0 + b_h_u), (bx0, by0 + b_h_u), (bx0, by0)], dxfattribs={"layer": "SH_STEEL_MAIN"})
    msp.add_lwpolyline([(bx0 - 22, by0 - 40), (bx0, by0 - 40), (bx0, by0 + b_h_u + 40), (bx0 - 22, by0 + b_h_u + 40), (bx0 - 22, by0 - 40)], dxfattribs={"layer": "SH_PLATE"})
    msp.add_lwpolyline([(bx0 + b_len_u, by0 - 40), (bx0 + b_len_u + 22, by0 - 40), (bx0 + b_len_u + 22, by0 + b_h_u + 40), (bx0 + b_len_u, by0 + b_h_u + 40), (bx0 + b_len_u, by0 - 40)], dxfattribs={"layer": "SH_PLATE"})
    if cfg.is_composite:
        n_st_draw = 14
        for k in range(1, n_st_draw):
            sx = bx0 + k * (b_len_u / n_st_draw)
            msp.add_line((sx, by0 + b_h_u), (sx, by0 + b_h_u + 46), dxfattribs={"layer": "SH_WELD"})
            msp.add_line((sx - 10, by0 + b_h_u + 46), (sx + 10, by0 + b_h_u + 46), dxfattribs={"layer": "SH_WELD"})
    _draw_dim_h(msp, bx0, bx0 + b_len_u, by0 + b_h_u + 105, f"L_dầm chính = {int(round(geom['width_x_m']*1000))} mm")
    _txt(msp, bx0, by0 - 95, f"DẦM CHÍNH {cfg.main_beam_profile} • Đinh Stud Ø{cfg.stud_diam_mm}×{cfg.stud_height_mm} a{cfg.stud_spacing_mm} • Mặt bích EP-01", h=25)

    _draw_table(
        msp, ox1 + 170, oy1 + 1470,
        [240, 660, 560, 260, 180, 260, 280], 78,
        ["Ký hiệu", "Tên cấu kiện / phôi", "Quy cách", "Dài (mm)", "SL", "KL/cái (kg)", "Tổng (kg)"],
        [[r["Mark"], r["Cấu kiện"], r["Quy cách"], r["Dài (mm)"], r["SL"], r["KL 1 cái (kg)"], r["Tổng KL (kg)"]] for r in sd["bom_rows"]],
        "BẢNG KÊ PHÔI CHẾ TẠO (BILL OF MATERIALS — NHÀ PHỐ KHUNG THÉP)",
    )

    ox2, oy2 = 4600.0, 0.0
    _draw_a3_sheet_frame(msp, ox2, oy2, "SH-02", "CHI TIẾT 4 BẢN MÃ CNC (BP-01, EP-01, FP-01, SP-01) & TỌA ĐỘ LỖ", info.project_name)
    for idx_p, pl in enumerate(sd["plates"]):
        _draw_cnc_plate_detail(msp, ox2 + 140 + idx_p * 965, oy2 + 1580, 930, 1040, pl)

    hole_rows = []
    for pl in sd["plates"]:
        c_str = ", ".join(f"({h['x_mm']:.0f},{h['y_mm']:.0f})" for h in pl["holes"][:6])
        if len(pl["holes"]) > 6:
            c_str += f" ... +{len(pl['holes'])-6} lỗ"
        hole_rows.append([pl["plate_code"], f"PL {pl['L_mm']}×{pl['B_mm']}×{pl['t_mm']}", f"Ø{pl['d0_mm']} ({pl['n_holes']} lỗ)", f"e={pl['e_actual_mm']} / p={pl['p_actual_mm']}", "ĐẠT" if pl["spacing_ok"] else "SOÁT", c_str])
    _draw_table(
        msp, ox2 + 170, oy2 + 1420,
        [220, 440, 340, 400, 180, 1180], 86,
        ["Mã bản", "Kích thước (mm)", "Khoan lỗ CNC", "e / p thực (mm)", "Bảng 38", "Tọa độ tâm lỗ (X, Y) mm từ gốc (0,0)"],
        hole_rows,
        "BẢNG TỌA ĐỘ KHOAN LỖ CNC (GỐC (0,0) TẠI GÓC DƯỚI-TRÁI BẢN MÃ)",
    )

    ox3, oy3 = 9200.0, 0.0
    _draw_a3_sheet_frame(msp, ox3, oy3, "SH-03", "LỊCH ĐINH STUD, PHUN BI Sa 2.5 & SƠN CHỐNG CHÁY PCCC", info.project_name)
    sf = cb.get("surface_fire") or {}
    y_after = _draw_table(
        msp, ox3 + 170, oy3 + 2580,
        [720, 280, 260, 280, 280, 260, 360], 84,
        ["Cấu kiện thép", "Lộ lửa", "Hp (m)", "Chống gỉ (m²)", "Chống cháy (m²)", "Ap/V (m⁻¹)", "DFT R60 / R90 (mm)"],
        [[r["Cấu kiện"], r["Lộ lửa"], r["Chu vi lộ lửa Hp (m)"], r["Sơn chống gỉ (m²)"], r["Sơn chống cháy (m²)"], r["Hệ số Ap/V (m⁻¹)"], r["DFT R60 / R90 (mm)"]] for r in (sf.get("member_rows") or [])],
        f"BẢNG SƠN CHỐNG GỈ ({sf.get('total_rust_paint_m2', 0):,.1f} m²) & CHỐNG CHÁY PCCC ({sf.get('total_fire_paint_m2', 0):,.1f} m²)",
    )
    notes = [
        "GHI CHÚ CHẾ TẠO & LẮP DỰNG NHÀ PHỐ KHUNG THÉP + SÀN DECK:",
        f"1. Thép hình {cfg.steel_grade}; Tôn sàn Deck {cfg.deck_profile} t={cfg.deck_thick_mm} mm; Bê tông {cfg.concrete_grade} dày h={geom['slab_total_h_mm']} mm.",
        f"2. Tổng đinh chống cắt Stud: {cb['kpi']['qty_studs']} cái (Ø{cfg.stud_diam_mm}×{cfg.stud_height_mm} a{cfg.stud_spacing_mm} mm) hàn xuyên sóng tôn Deck bằng máy bắn Stud chuyên dụng.",
        "3. Bề mặt cánh trên dầm đỡ sàn Deck nơi hàn đinh Stud KHÔNG sơn phủ để đảm bảo ngấu mối hàn Stud.",
        f"4. Sơn chống cháy Intumescent (QCVN 06:2022/BXD): Cột lộ 4 mặt, Dầm đỡ Deck lộ 3 mặt — Ap/V max={sf.get('max_Ap_V', 150):.0f} m⁻¹ (DFT R60: {sf.get('dft_r60_mm', 1.0):.2f} mm, R90: {sf.get('dft_r90_mm', 1.6):.2f} mm).",
    ]
    for i, ln in enumerate(notes):
        _txt(msp, ox3 + 170, y_after - 110 - i * 62, ln, h=26 if i == 0 else 23)

    return _dxf_to_bytes(doc)
