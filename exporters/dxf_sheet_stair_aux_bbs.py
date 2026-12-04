"""Bộ dựng tờ bản vẽ AutoCAD (.dxf) chuẩn thi công cho Cầu thang bộ, Cấu kiện phụ (Thang máy/Tầng hầm/Lanh tô/Bể ngầm) & Bảng Thống kê Thép (BBS)."""

from __future__ import annotations

import io
import logging
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ezdxf.enums import TextEntityAlignment

from core.design.rebar_user_check import parse_mesh_label
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.cad_standards import (
    A3SheetManager,
    SheetSlot,
    add_dim_chain,
    add_filled_dot,
    add_linear_dim,
    add_pattern_rect,
    add_rebar_leader,
    add_rect,
    add_text,
    create_standard_dxf_doc,
    insert_breakline,
    insert_elevation_mark,
    paper_h,
    resolve_vertical_label_collisions,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. TỜ CHI TIẾT CẦU THANG BỘ (2–3 VẾ + DCN, TÁCH THÉP GÓC LÕM TCVN 5574)
# ==============================================================================
def draw_stair_detail_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-16",
) -> Optional[SheetSlot]:
    """Dựng tờ A3 Chi tiết Cầu thang bộ TL 1/25: Mặt bằng vế thang + MC dọc tách thép góc lõm + MC ngang DCN."""
    sw = getattr(info, "stairwell", None)
    stair_list = list(getattr(results, "stair_results", None) or [])
    if not stair_list and (sw is None or not getattr(sw, "enabled", True)):
        return None

    st = stair_list[0] if stair_list else {
        "stair_id": "CT1",
        "stair_type_code": getattr(sw, "stair_type_code", "2_ve_chu_U") if sw else "2_ve_chu_U",
        "stair_type_name": "Thang 2 vế chữ U",
        "flight_width_m": getattr(sw, "flight_width_m", 1.05) if sw else 1.05,
        "landing_width_m": getattr(sw, "landing_width_m", 1.10) if sw else 1.10,
        "flight_run_m": 2.40,
        "step_rise_mm": 165,
        "step_tread_mm": 260,
        "total_steps": 21,
        "flight1_steps": 10,
        "waist_thickness_mm": getattr(sw, "waist_mm", 120) if sw else 120,
        "landing_beam_b_mm": 200,
        "landing_beam_h_mm": getattr(sw, "landing_beam_h_mm", 300) if sw else 300,
        "landing_beam_size": f"200x{getattr(sw, 'landing_beam_h_mm', 300) if sw else 300}",
        "main_bot_label": "Ø10a150",
        "top_sup_label": "Ø10a150",
        "dist_rebar_label": "Ø8a200",
    }

    stype = str(st.get("stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    fw = max(850.0, float(st.get("flight_width_m", 1.05) or 1.05) * 1000.0)
    lw = max(900.0, float(st.get("landing_width_m", 1.10) or 1.10) * 1000.0)
    rise = max(145.0, float(st.get("step_rise_mm", 165) or 165))
    tread = max(230.0, float(st.get("step_tread_mm", 260) or 260))
    n_steps_f = max(5, min(14, int(st.get("flight1_steps", round(int(st.get("total_steps", 21) or 21) / 2.0)) or 10)))
    run_mm = n_steps_f * tread
    rise_mm = n_steps_f * rise
    waist = max(100.0, float(st.get("waist_thickness_mm", 120) or 120))
    dcn_b = max(200.0, float(st.get("landing_beam_b_mm", 200) or 200))
    dcn_h = max(280.0, float(st.get("landing_beam_h_mm", 300) or 300))
    bot_lbl = str(st.get("main_bot_label", "Ø10a150") or "Ø10a150")
    top_lbl = str(st.get("top_sup_label", "Ø10a150") or "Ø10a150")
    dist_lbl = str(st.get("dist_rebar_label", "Ø8a200") or "Ø8a200")
    d_bot, _ = parse_mesh_label(bot_lbl, 10, 150)
    l_anchor = max(450.0, 40.0 * float(d_bot))

    sc = 25
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title="CHI TIẾT CẦU THANG BỘ & DẦM CHIẾU NGHỈ (DCN)",
        scale=sc,
    )
    msp = doc.modelspace()

    # --- A. MẶT CẮT DỌC 1-1 TÁCH THÉP GÓC LÕM (TRÊN PHẢI / CHÍNH GIỮA) ---
    ox = slot.draw_x0 + 3800.0
    oy = slot.draw_y0 + 1850.0
    l_low = 800.0
    x_b1 = ox + l_low
    x_b2 = x_b1 + run_mm
    x_end = x_b2 + lw
    theta = math.atan2(rise_mm, run_mm)
    cos_t = max(0.5, math.cos(theta))
    wt_v = waist / cos_t
    tan_t = rise_mm / max(run_mm, 1.0)
    x_int_low = x_b1 + max(0.0, (wt_v - waist) / max(tan_t, 1e-4))
    x_int_top = min(x_b2 + max(0.0, (wt_v - waist) / max(tan_t, 1e-4)), x_end - dcn_b - 20.0)
    bot_bh = 350.0
    bot_bb = 200.0

    # Đa giác bê tông bản thang + dầm sàn dưới + dầm chiếu nghỉ DCN
    poly: List[Tuple[float, float]] = [(ox, oy), (x_b1, oy)]
    for i in range(n_steps_f):
        poly.append((x_b1 + i * tread, oy + (i + 1) * rise))
        poly.append((x_b1 + (i + 1) * tread, oy + (i + 1) * rise))
    poly.extend([
        (x_end, oy + rise_mm),
        (x_end, oy + rise_mm - dcn_h),
        (x_end - dcn_b, oy + rise_mm - dcn_h),
        (x_end - dcn_b, oy + rise_mm - waist),
        (x_int_top, oy + rise_mm - waist),
        (x_int_low, oy - waist),
        (ox + bot_bb, oy - waist),
        (ox + bot_bb, oy - bot_bh),
        (ox, oy - bot_bh),
    ])
    msp.add_lwpolyline(poly, close=True, dxfattribs={"layer": "KC_NET_CAT"})

    # Đai dầm sàn dưới & DCN
    add_rect(msp, ox + 28.0, oy - bot_bh + 28.0, ox + bot_bb - 28.0, oy - 28.0, layer="KC_THEP_DAI")
    add_rect(msp, x_end - dcn_b + 28.0, oy + rise_mm - dcn_h + 28.0, x_end - 28.0, oy + rise_mm - 28.0, layer="KC_THEP_DAI")

    # TÁCH THÉP GÓC LÕM CHUẨN TCVN 5574:2018:
    cov = 24.0
    c_off_v = (waist - cov) / cos_t
    x_1_low = x_b1 + max(0.0, (c_off_v - (waist - cov)) / max(tan_t, 1e-4))
    x_1_top = min(x_b1 + (rise_mm - cov + c_off_v) / max(tan_t, 1e-4), x_end - dcn_b - 60.0)
    # Thanh 01: Dưới bản nghiêng chạy thẳng qua góc lõm lên mặt trên chiếu nghỉ & neo vào DCN
    msp.add_lwpolyline(
        [
            (ox + 40.0, oy - cov),
            (ox + 40.0, oy - waist + cov),
            (x_1_low, oy - waist + cov),
            (x_1_top, oy + rise_mm - cov),
            (x_end - 40.0, oy + rise_mm - cov),
            (x_end - 40.0, oy + rise_mm - dcn_h + 40.0),
        ],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 12.0},
    )
    # Thanh 02: Dưới chiếu nghỉ chạy thẳng neo >= 40d vào bản nghiêng (không bẻ bám góc lõm)
    x_2_anc = max(x_b2 - l_anchor, x_b1 + 0.35 * run_mm)
    msp.add_lwpolyline(
        [
            (x_2_anc, oy + rise_mm - waist + cov),
            (x_end - 40.0, oy + rise_mm - waist + cov),
            (x_end - 40.0, oy + rise_mm - cov - 15.0),
        ],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 11.0},
    )
    # Thanh 03: Thép mũ gối trên vươn L/4 tại chân thang
    l_mu = max(550.0, 0.25 * run_mm)
    x_3_e = x_b1 + l_mu * cos_t
    y_3_e = oy + l_mu * math.sin(theta) - cov
    msp.add_lwpolyline(
        [
            (ox + 40.0, oy - bot_bh + 40.0),
            (ox + 40.0, oy - cov),
            (x_b1, oy - cov),
            (x_3_e, y_3_e),
            (x_3_e, y_3_e - waist + 2.0 * cov),
        ],
        dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0},
    )
    # Thanh 04: Chấm thép phân bố dọc bản nghiêng
    for k in range(1, 8):
        t = k / 8.0
        px = x_1_low + t * (x_1_top - x_1_low)
        py = (oy - waist + cov) + t * ((oy + rise_mm - cov) - (oy - waist + cov)) + 20.0
        add_filled_dot(msp, px, py, radius=7.5, layer="KC_THEP_DAI", color=2)

    # Cao độ & Dim _ARCHTICK
    insert_elevation_mark(msp, ox + 120.0, oy, "±0.000", float(sc))
    insert_elevation_mark(msp, x_b2 + 120.0, oy + rise_mm, f"+{rise_mm / 1000.0:.3f}", float(sc))
    add_dim_chain(doc, msp, [ox, x_b1, x_b2, x_end], ref_coord=oy - bot_bh, dim_line_coord=oy - bot_bh - 280.0, scale=sc, orientation="H")
    add_linear_dim(doc, msp, (ox, oy - bot_bh), (x_end, oy - bot_bh), base=(0.5 * (ox + x_end), oy - bot_bh - 480.0), scale=sc, angle=0.0)
    add_linear_dim(doc, msp, (x_end, oy), (x_end, oy + rise_mm), base=(x_end + 320.0, oy + rise_mm * 0.5), scale=sc, angle=90.0)

    # Leader vòng tròn số hiệu chống đè (01..04)
    st_leaders = [
        (oy + rise_mm * 0.35, x_b1 + run_mm * 0.45, "01", f"THÉP CHÍNH DƯỚI {bot_lbl} (TÁCH GÓC LÕM)"),
        (oy + rise_mm - waist + cov, x_b2 + lw * 0.35, "02", f"THÉP DƯỚI CHIẾU NGHỈ {bot_lbl} (NEO ≥{int(l_anchor)})"),
        (oy - cov, x_b1 + 120.0, "03", f"THÉP MŨ GỐI {top_lbl} (VƯƠN L/4)"),
        (oy + rise_mm * 0.55, x_b1 + run_mm * 0.62, "04", f"THÉP PHÂN BỐ {dist_lbl}"),
    ]
    ys_l = resolve_vertical_label_collisions(
        [oy + rise_mm + 240.0 + idx * 145.0 for idx in range(len(st_leaders))],
        text_height=paper_h("rebar_note", sc),
        min_gap_factor=2.6,
    )
    for (yb_p, xb_p, mk, txt), yt in zip(st_leaders, ys_l):
        add_rebar_leader(msp, xb_p, yb_p, ox + 1150.0, yt, mk, txt, float(sc))

    add_text(msp, f"MẶT CẮT DỌC CẦU THANG 1-1 (BẢN DÀY {int(waist)} — {n_steps_f} BẬC/VẾ {int(rise)}x{int(tread)})", 0.5 * (ox + x_end), oy - bot_bh - 720.0, height=paper_h("title", sc) * 0.9, layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", 0.5 * (ox + x_end), oy - bot_bh - 840.0, height=paper_h("rebar_note", sc), layer="KC_TEXT")

    # --- B. MẶT BẰNG SƠ ĐỒ VẾ THANG (BÊN TRÁI) ---
    px0 = slot.draw_x0 + 380.0
    py0 = slot.draw_y0 + 1850.0
    gap_w = 200.0
    tot_w_p = (fw if stype == "1_ve_thang" else (2.0 * fw + gap_w))
    tot_l_p = run_mm + (0.0 if stype == "1_ve_thang" else lw)
    # Thu tỷ lệ 1/50 khi đặt cùng tờ 1/25 (nhân 0.5 để gọn bên trái)
    fp = 0.5
    pw, pl = tot_l_p * fp, tot_w_p * fp
    add_rect(msp, px0, py0, px0 + pw, py0 + pl, layer="KC_NET_CAT")
    if stype != "1_ve_thang":
        x_cn = px0 + run_mm * fp
        msp.add_line((x_cn, py0), (x_cn, py0 + pl), dxfattribs={"layer": "KC_NET_THAY"})
        add_rect(msp, px0, py0 + fw * fp, x_cn, py0 + (fw + gap_w) * fp, layer="KC_NET_DUT")
        for i in range(1, n_steps_f):
            xt = px0 + i * tread * fp
            msp.add_line((xt, py0), (xt, py0 + fw * fp), dxfattribs={"layer": "KC_NET_THAY"})
            msp.add_line((xt, py0 + (fw + gap_w) * fp), (xt, py0 + pl), dxfattribs={"layer": "KC_NET_THAY"})
    else:
        for i in range(1, n_steps_f):
            xt = px0 + i * tread * fp
            msp.add_line((xt, py0), (xt, py0 + pl), dxfattribs={"layer": "KC_NET_THAY"})

    add_linear_dim(doc, msp, (px0, py0), (px0 + pw, py0), base=(px0 + pw * 0.5, py0 - 220.0), scale=sc, angle=0.0, text_override=str(int(round(tot_l_p))))
    add_linear_dim(doc, msp, (px0, py0), (px0, py0 + pl), base=(px0 - 220.0, py0 + pl * 0.5), scale=sc, angle=90.0, text_override=str(int(round(tot_w_p))))
    add_text(msp, f"MẶT BẰNG CẦU THANG ({str(st.get('stair_type_name', '2 VẾ CHỮ U')).upper()})", px0 + pw * 0.5, py0 - 460.0, height=paper_h("sub_note", sc) * 1.1, layer="KC_TEXT", bold=True)
    add_text(msp, "TL : 1/50", px0 + pw * 0.5, py0 - 560.0, height=paper_h("rebar_note", sc), layer="KC_TEXT")

    # --- C. MẶT CẮT NGANG DẦM CHIẾU NGHỈ DCN (GÓC DƯỚI TRÁI) ---
    dx0 = slot.draw_x0 + 680.0
    dy0 = slot.draw_y0 + 540.0
    add_rect(msp, dx0, dy0, dx0 + dcn_b, dy0 + dcn_h, layer="KC_NET_CAT")
    add_rect(msp, dx0 + 28.0, dy0 + 28.0, dx0 + dcn_b - 28.0, dy0 + dcn_h - 28.0, layer="KC_THEP_DAI")
    for rx in (dx0 + 40.0, dx0 + dcn_b - 40.0):
        for ry in (dy0 + 40.0, dy0 + dcn_h - 40.0):
            add_filled_dot(msp, rx, ry, radius=8.5, layer="KC_THEP_CHU", color=1)
    add_linear_dim(doc, msp, (dx0, dy0), (dx0 + dcn_b, dy0), base=(dx0 + dcn_b * 0.5, dy0 - 125.0), scale=sc, angle=0.0)
    add_linear_dim(doc, msp, (dx0, dy0), (dx0, dy0 + dcn_h), base=(dx0 - 135.0, dy0 + dcn_h * 0.5), scale=sc, angle=90.0)
    add_rebar_leader(msp, dx0 + dcn_b - 40.0, dy0 + dcn_h - 40.0, dx0 + dcn_b + 180.0, dy0 + dcn_h - 20.0, "05", "2Ø16 (TRÊN DCN)", float(sc))
    add_rebar_leader(msp, dx0 + dcn_b - 40.0, dy0 + 40.0, dx0 + dcn_b + 180.0, dy0 + 40.0, "06", "2Ø16 (DƯỚI DCN) | ĐAI Ø8a150", float(sc))
    add_text(msp, f"MC DẦM CHIẾU NGHỈ DCN ({int(dcn_b)}x{int(dcn_h)})", dx0 + dcn_b * 0.5, dy0 - 300.0, height=paper_h("sub_note", sc) * 1.1, layer="KC_TEXT", bold=True)
    add_text(msp, f"TL : 1/{sc}", dx0 + dcn_b * 0.5, dy0 - 395.0, height=paper_h("rebar_note", sc), layer="KC_TEXT")

    return slot


# ==============================================================================
# 2. TỜ CHI TIẾT CẤU KIỆN PHỤ: THANG MÁY / VÁCH HẦM / LANH TÔ / BỂ NGẦM
# ==============================================================================
def draw_aux_structures_sheet(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    sheet_code: str = "KC-17",
) -> SheetSlot:
    """Dựng tờ A3 Chi tiết Cấu kiện phụ (Lanh tô, Bể ngầm + Hố pít Thang máy & Vách Tầng hầm nếu bật)."""
    sc = 25
    slot = sheet_manager.allocate_sheet(
        sheet_code=sheet_code,
        sheet_title="CHI TIẾT CẤU KIỆN PHỤ (LANH TÔ - BỂ NGẦM - THANG MÁY - HẦM)",
        scale=sc,
    )
    msp = doc.modelspace()
    aux_list = list(getattr(results, "aux_results", None) or [])
    ev_aux = next((x for x in aux_list if x.get("kind") == "elevator"), None)
    bm_aux = next((x for x in aux_list if x.get("kind") == "basement"), None)
    has_ev = (getattr(info, "elevator", None) is not None and info.elevator.enabled) or (ev_aux is not None)
    has_bm = (getattr(info, "basement", None) is not None and info.basement.enabled) or (bm_aux is not None)

    # --- 1. LANH TÔ CỬA BTCT (GÓC TRÊN TRÁI) ---
    lx0, ly0 = slot.draw_x0 + 480.0, slot.draw_y1 - 1450.0
    lt_b, lt_h, lt_l = 200.0, 200.0, 1800.0
    # Mặt cắt dọc lanh tô
    add_rect(msp, lx0, ly0, lx0 + lt_l, ly0 + lt_h, layer="KC_NET_CAT")
    msp.add_lwpolyline([(lx0 + 30.0, ly0 + lt_h - 30.0), (lx0 + lt_l - 30.0, ly0 + lt_h - 30.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
    msp.add_lwpolyline([(lx0 + 30.0, ly0 + 30.0), (lx0 + lt_l - 30.0, ly0 + 30.0)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 10.0})
    for xs in range(int(lx0 + 80), int(lx0 + lt_l - 60), 150):
        msp.add_line((float(xs), ly0 + 30.0), (float(xs), ly0 + lt_h - 30.0), dxfattribs={"layer": "KC_THEP_DAI"})
    add_linear_dim(doc, msp, (lx0, ly0), (lx0 + lt_l, ly0), base=(lx0 + lt_l * 0.5, ly0 - 150.0), scale=sc, angle=0.0)
    # Mặt cắt ngang lanh tô bên cạnh
    lsx = lx0 + lt_l + 320.0
    add_rect(msp, lsx, ly0, lsx + lt_b, ly0 + lt_h, layer="KC_NET_CAT")
    add_rect(msp, lsx + 25.0, ly0 + 25.0, lsx + lt_b - 25.0, ly0 + lt_h - 25.0, layer="KC_THEP_DAI")
    for rx in (lsx + 36.0, lsx + lt_b - 36.0):
        for ry in (ly0 + 36.0, ly0 + lt_h - 36.0):
            add_filled_dot(msp, rx, ry, radius=7.5, layer="KC_THEP_CHU", color=1)
    add_linear_dim(doc, msp, (lsx, ly0), (lsx + lt_b, ly0), base=(lsx + lt_b * 0.5, ly0 - 125.0), scale=sc, angle=0.0)
    add_linear_dim(doc, msp, (lsx, ly0), (lsx, ly0 + lt_h), base=(lsx - 110.0, ly0 + lt_h * 0.5), scale=sc, angle=90.0)
    add_rebar_leader(msp, lsx + lt_b - 36.0, ly0 + lt_h - 36.0, lsx + lt_b + 170.0, ly0 + lt_h + 20.0, "01", "2Ø12 (TRÊN) + 2Ø12 (DƯỚI)", float(sc))
    add_rebar_leader(msp, lsx + lt_b - 25.0, ly0 + lt_h * 0.4, lsx + lt_b + 170.0, ly0 - 60.0, "02", "ĐAI Ø6a150 | GỐI NGÀM TƯỜNG ≥ 250", float(sc))
    add_text(msp, "1. CHI TIẾT LANH TÔ CỬA BTCT (200x200)", lx0 + 1100.0, ly0 - 380.0, height=paper_h("sub_note", sc) * 1.15, layer="KC_TEXT", bold=True)

    # --- 2. BỂ NƯỚC NGẦM / BỂ PHỐT BTCT (GÓC DƯỚI TRÁI) ---
    tx0, ty0 = slot.draw_x0 + 480.0, slot.draw_y0 + 780.0
    tw, th_b, t_wall, t_bot, t_top = 2200.0, 1450.0, 200.0, 200.0, 120.0
    add_rect(msp, tx0 - 100.0, ty0 - 100.0, tx0 + tw + 100.0, ty0, layer="KC_NET_THAY")
    add_pattern_rect(msp, tx0 - 100.0, ty0 - 100.0, tx0 + tw + 100.0, ty0, pattern_name="AR-CONC", pattern_scale=sc * 0.35, layer="KC_HATCH")
    add_rect(msp, tx0, ty0, tx0 + tw, ty0 + th_b, layer="KC_NET_CAT")
    add_rect(msp, tx0 + t_wall, ty0 + t_bot, tx0 + tw - t_wall, ty0 + th_b - t_top, layer="KC_NET_THAY")
    # 2 lớp thép bản đáy & vách bể
    for yb in (ty0 + 40.0, ty0 + t_bot - 40.0):
        msp.add_line((tx0 + 40.0, yb), (tx0 + tw - 40.0, yb), dxfattribs={"layer": "KC_THEP_CHU"})
    for xv in (tx0 + 40.0, tx0 + t_wall - 40.0, tx0 + tw - t_wall + 40.0, tx0 + tw - 40.0):
        msp.add_line((xv, ty0 + 40.0), (xv, ty0 + th_b - 40.0), dxfattribs={"layer": "KC_THEP_CHU"})
    add_linear_dim(doc, msp, (tx0, ty0), (tx0 + tw, ty0), base=(tx0 + tw * 0.5, ty0 - 240.0), scale=sc, angle=0.0)
    add_linear_dim(doc, msp, (tx0, ty0), (tx0, ty0 + th_b), base=(tx0 - 220.0, ty0 + th_b * 0.5), scale=sc, angle=90.0)
    add_rebar_leader(msp, tx0 + tw - 40.0, ty0 + th_b * 0.65, tx0 + tw + 220.0, ty0 + th_b * 0.75, "03", "VÁCH BỂ 2 LỚP Ø10a150 (BT W8)", float(sc))
    add_rebar_leader(msp, tx0 + tw * 0.65, ty0 + 40.0, tx0 + tw + 220.0, ty0 + 180.0, "04", "ĐÁY BỂ D200: 2 LỚP Ø10a150 | BT LÓT 100", float(sc))
    add_text(msp, "2. MẶT CẮT BỂ NGẦM / BỂ PHỐT BTCT CHỐNG THẤM W8", tx0 + tw * 0.5, ty0 - 480.0, height=paper_h("sub_note", sc) * 1.15, layer="KC_TEXT", bold=True)

    # --- 3. HỐ PÍT & DẦM ĐỈNH THANG MÁY (GÓC TRÊN PHẢI — NẾU BẬT) ---
    if has_ev:
        ex0, ey0 = slot.draw_x0 + 5400.0, slot.draw_y1 - 2450.0
        ew = float((ev_aux or {}).get("shaft_w_m", getattr(info.elevator, "shaft_width_m", 1.6) or 1.6)) * 1000.0
        ep = float((ev_aux or {}).get("pit_depth_m", getattr(info.elevator, "pit_depth_m", 1.4) or 1.4)) * 1000.0
        pw = float((ev_aux or {}).get("pit_wall_mm", 200) or 200)
        pb = float((ev_aux or {}).get("pit_slab_mm", 250) or 250)
        tot_w = ew + 2.0 * pw
        tot_h = ep + pb

        add_rect(msp, ex0 - 100.0, ey0 - 100.0, ex0 + tot_w + 100.0, ey0, layer="KC_NET_THAY")
        add_pattern_rect(msp, ex0 - 100.0, ey0 - 100.0, ex0 + tot_w + 100.0, ey0, pattern_name="AR-CONC", pattern_scale=sc * 0.35, layer="KC_HATCH")
        add_rect(msp, ex0, ey0, ex0 + tot_w, ey0 + tot_h, layer="KC_NET_CAT")
        add_rect(msp, ex0 + pw, ey0 + pb, ex0 + pw + ew, ey0 + tot_h, layer="KC_NET_THAY")
        for yb in (ey0 + 45.0, ey0 + pb - 45.0):
            msp.add_line((ex0 + 45.0, yb), (ex0 + tot_w - 45.0, yb), dxfattribs={"layer": "KC_THEP_CHU"})
        for xv in (ex0 + 45.0, ex0 + pw - 45.0, ex0 + tot_w - pw + 45.0, ex0 + tot_w - 45.0):
            msp.add_line((xv, ey0 + 45.0), (xv, ey0 + tot_h - 35.0), dxfattribs={"layer": "KC_THEP_CHU"})
        insert_elevation_mark(msp, ex0 + tot_w + 80.0, ey0 + tot_h, "±0.000", float(sc))
        insert_elevation_mark(msp, ex0 + tot_w + 80.0, ey0 + pb, f"-{ep / 1000.0:.3f}", float(sc))
        add_linear_dim(doc, msp, (ex0, ey0), (ex0 + tot_w, ey0), base=(ex0 + tot_w * 0.5, ey0 - 240.0), scale=sc, angle=0.0)
        add_linear_dim(doc, msp, (ex0, ey0), (ex0, ey0 + tot_h), base=(ex0 - 220.0, ey0 + tot_h * 0.5), scale=sc, angle=90.0)
        s_reb = str((ev_aux or {}).get("pit_slab_rebar_label", "2 LỚP Ø12a150"))
        w_reb = str((ev_aux or {}).get("pit_wall_rebar_label", "2 LỚP Ø10a150"))
        add_rebar_leader(msp, ex0 + tot_w - 45.0, ey0 + pb + ep * 0.5, ex0 + tot_w + 260.0, ey0 + pb + ep * 0.55, "05", f"VÁCH HỐ PÍT: {w_reb}", float(sc))
        add_rebar_leader(msp, ex0 + tot_w * 0.65, ey0 + 45.0, ex0 + tot_w + 260.0, ey0 + 180.0, "06", f"ĐÁY HỐ PÍT D{int(pb)}: {s_reb}", float(sc))
        add_text(msp, f"3. CHI TIẾT HỐ PÍT THANG MÁY ({int((ev_aux or {}).get('capacity_kg', getattr(info.elevator, 'capacity_kg', 450) or 450))}KG)", ex0 + tot_w * 0.5, ey0 - 460.0, height=paper_h("sub_note", sc) * 1.15, layer="KC_TEXT", bold=True)

    # --- 4. TƯỜNG CHẮN ĐẤT & BẢN ĐÁY TẦNG HẦM / BÁN HẦM (GÓC DƯỚI PHẢI — NẾU BẬT) ---
    if has_bm:
        bx0, by0 = slot.draw_x0 + 5400.0, slot.draw_y0 + 780.0
        # Thu tỷ lệ 1/50 khi vẽ mặt cắt tổng thể hộp hầm cùng tờ 1/25
        fb = 0.5
        w_bm = max(3000.0, float((bm_aux or {}).get("plan_W_m", info.grid.total_width_m) or 4.5) * 1000.0)
        ch_bm = max(2000.0, float((bm_aux or {}).get("clear_height_m", getattr(info.basement, "clear_height_m", 2.4) or 2.4)) * 1000.0)
        tw_bm = max(200.0, float((bm_aux or {}).get("wall_thick_mm", getattr(info.basement, "wall_thick_mm", 250) or 250)))
        tb_bm = max(250.0, float((bm_aux or {}).get("bottom_slab_mm", getattr(info.basement, "bottom_slab_mm", 300) or 300)))

        w_d, h_d = (w_bm + 2.0 * tw_bm) * fb, (ch_bm + tb_bm) * fb
        tw_d, tb_d = tw_bm * fb, tb_bm * fb
        add_rect(msp, bx0 - 60.0, by0 - 50.0, bx0 + w_d + 60.0, by0, layer="KC_NET_THAY")
        add_pattern_rect(msp, bx0 - 60.0, by0 - 50.0, bx0 + w_d + 60.0, by0, pattern_name="AR-CONC", pattern_scale=sc * 0.3, layer="KC_HATCH")
        add_rect(msp, bx0, by0, bx0 + w_d, by0 + h_d, layer="KC_NET_CAT")
        add_rect(msp, bx0 + tw_d, by0 + tb_d, bx0 + w_d - tw_d, by0 + h_d - 75.0, layer="KC_NET_THAY")
        # 2 lớp thép vách + bản đáy + Băng cản nước PVC Waterstop (+300mm)
        msp.add_line((bx0 + 25.0, by0 + 25.0), (bx0 + w_d - 25.0, by0 + 25.0), dxfattribs={"layer": "KC_THEP_CHU"})
        msp.add_line((bx0 + 25.0, by0 + tb_d - 25.0), (bx0 + w_d - 25.0, by0 + tb_d - 25.0), dxfattribs={"layer": "KC_THEP_CHU"})
        for xv in (bx0 + 25.0, bx0 + tw_d - 25.0, bx0 + w_d - tw_d + 25.0, bx0 + w_d - 25.0):
            msp.add_line((xv, by0 + 25.0), (xv, by0 + h_d - 20.0), dxfattribs={"layer": "KC_THEP_CHU"})
        # Ký hiệu băng cản nước PVC Waterstop
        y_ws = by0 + tb_d + 150.0
        msp.add_lwpolyline([(bx0 + tw_d * 0.5, y_ws - 45.0), (bx0 + tw_d * 0.5, y_ws + 45.0)], dxfattribs={"layer": "KC_THEP_DAI", "const_width": 16.0})
        msp.add_lwpolyline([(bx0 + w_d - tw_d * 0.5, y_ws - 45.0), (bx0 + w_d - tw_d * 0.5, y_ws + 45.0)], dxfattribs={"layer": "KC_THEP_DAI", "const_width": 16.0})

        insert_elevation_mark(msp, bx0 + w_d + 70.0, by0 + h_d, "±0.000", float(sc))
        insert_elevation_mark(msp, bx0 + w_d + 70.0, by0 + tb_d, f"-{ch_bm / 1000.0:.3f}", float(sc))
        add_linear_dim(doc, msp, (bx0, by0), (bx0 + w_d, by0), base=(bx0 + w_d * 0.5, by0 - 220.0), scale=sc, angle=0.0, text_override=str(int(round(w_bm + 2.0 * tw_bm))))
        add_linear_dim(doc, msp, (bx0, by0), (bx0, by0 + h_d), base=(bx0 - 220.0, by0 + h_d * 0.5), scale=sc, angle=90.0, text_override=str(int(round(ch_bm + tb_bm))))

        wv_lbl = str((bm_aux or {}).get("wall_rebar_v_outer", "Ø12a150 (2 lớp)"))
        sb_lbl = str((bm_aux or {}).get("slab_rebar_label", "Ø12a150 (2 lớp)"))
        add_rebar_leader(msp, bx0 + w_d - 25.0, by0 + tb_d + h_d * 0.45, bx0 + w_d + 240.0, by0 + tb_d + h_d * 0.55, "07", f"VÁCH HẦM D{int(tw_bm)}: {wv_lbl} | PVC WATERSTOP +300", float(sc))
        add_rebar_leader(msp, bx0 + w_d * 0.65, by0 + 25.0, bx0 + w_d + 240.0, by0 + 180.0, "08", f"BẢN ĐÁY D{int(tb_bm)}: {sb_lbl} (BT W8)", float(sc))
        add_text(msp, "4. MẶT CẮT TƯỜNG CHẮN ĐẤT & BẢN ĐÁY TẦNG HẦM (TL 1/50)", bx0 + w_d * 0.5, by0 - 460.0, height=paper_h("sub_note", sc) * 1.1, layer="KC_TEXT", bold=True)

    return slot


# ==============================================================================
# 3. BẢNG THỐNG KÊ CỐT THÉP (BBS) & TỔNG HỢP CẮT THÉP 11.7M TRÊN KHỔ A3
# ==============================================================================
def _draw_bbs_shape_mini_a3(msp: Any, x0: float, y_mid: float, box_w: float, box_h: float, shape_code: str) -> None:
    """Vẽ hình dáng uốn cốt thép vector chuẩn BBS ngay trong ô bảng A3 (tỷ lệ 1:1 mm)."""
    sc = str(shape_code or "STRAIGHT").upper()
    xa, xb = x0 + box_w * 0.14, x0 + box_w * 0.86
    hh = box_h * 0.28
    if "STIRRUP" in sc:
        rx0, rx1 = x0 + box_w * 0.32, x0 + box_w * 0.68
        add_rect(msp, rx0, y_mid - hh, rx1, y_mid + hh, layer="KC_THEP_DAI")
        msp.add_line((rx1, y_mid + hh), (rx1 - hh * 0.7, y_mid + hh * 0.3), dxfattribs={"layer": "KC_THEP_DAI"})
    elif "C_LINK" in sc:
        pts = [(xa + 2.0, y_mid - hh * 0.5), (xa, y_mid), (xb, y_mid), (xb - 2.0, y_mid + hh * 0.5)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_DAI"})
    elif "TOP_CAP" in sc or "CAP" in sc:
        pts = [(xa, y_mid - hh), (xa, y_mid + hh * 0.65), (xb, y_mid + hh * 0.65), (xb, y_mid - hh)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.25})
    elif "U_HOOK" in sc or "U_BAR" in sc:
        pts = [(xa, y_mid + hh), (xa, y_mid - hh * 0.65), (xb, y_mid - hh * 0.65), (xb, y_mid + hh)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.25})
    elif "L_HOOK" in sc or "L_BAR" in sc:
        pts = [(xa, y_mid + hh), (xa, y_mid - hh * 0.65), (xb, y_mid - hh * 0.65)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.25})
    elif "STAIR" in sc or "Z" in sc or "BENT" in sc:
        xm1, xm2 = xa + (xb - xa) * 0.30, xa + (xb - xa) * 0.70
        pts = [(xa, y_mid - hh), (xm1, y_mid - hh), (xm2, y_mid + hh), (xb, y_mid + hh)]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.25})
    else:
        msp.add_lwpolyline([(xa, y_mid), (xb, y_mid)], dxfattribs={"layer": "KC_THEP_CHU", "const_width": 0.25})


def draw_bbs_cad_sheets(
    doc: Any,
    sheet_manager: A3SheetManager,
    info: ProjectInfo,
    results: ProjectResults,
    bbs_items: Optional[Sequence[Any]] = None,
    boq_settings: Optional[Any] = None,
    start_sheet_no: int = 18,
    max_sheets: int = 4,
) -> List[SheetSlot]:
    """Dựng các tờ A3 Bảng Thống kê Cốt thép (BBS) kèm hình dáng uốn + Bảng Tổng hợp Cắt thép 11.7m."""
    items = list(bbs_items) if bbs_items is not None else (
        generate_project_bbs_items(
            info,
            results,
            tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
            tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
            tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
            num_lintels_per_floor=int(getattr(boq_settings, "num_lintels_per_floor", 4) or 4),
        )
        if boq_settings is not None
        else generate_project_bbs_items(info, results)
    )
    if not items:
        return []

    cut_res = optimize_rebar_cutting(items)
    msp = doc.modelspace()
    slots: List[SheetSlot] = []
    sh_no = int(start_sheet_no)

    # Phân trang bảng BBS chi tiết (tối đa 34 dòng/tờ A3, scale = 1 -> đơn vị giấy mm)
    rows_per_sheet = 34
    col_ws = [18.0, 56.0, 74.0, 38.0, 18.0, 28.0, 26.0, 32.0, 34.0, 34.0, 39.0]  # Tổng = 397.0 mm vừa khít DRAW_AREA_W
    headers = ["SH", "CẤU KIỆN", "VỊ TRÍ / GHI CHÚ", "HÌNH DÁNG", "ĐK", "MÁC", "L1 (mm)", "SL THANH", "TỔNG DÀI (m)", "KL (kg)", "NGUỒN"]
    row_h = 6.2
    hdr_h = 7.2

    n_pages = min(max_sheets, max(1, int(math.ceil(len(items) / float(rows_per_sheet)))))
    for pg in range(n_pages):
        chunk = items[pg * rows_per_sheet : (pg + 1) * rows_per_sheet]
        slot = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title=f"BẢNG THỐNG KÊ CỐT THÉP CHI TIẾT (BBS - TỜ {pg + 1}/{n_pages})",
            scale=1,
            scale_text="NTS",
        )
        sh_no += 1
        slots.append(slot)

        x0, y1 = slot.draw_x0, slot.draw_y1
        add_text(
            msp,
            f"BẢNG THỐNG KÊ SỐ HIỆU CỐT THÉP (BBS — {len(items)} SỐ HIỆU SH | TRANG {pg + 1}/{n_pages})",
            0.5 * (slot.draw_x0 + slot.draw_x1),
            y1 - 4.0,
            height=3.4,
            layer="KC_TEXT",
            bold=True,
        )

        cur_y = y1 - 9.5
        # Header
        add_rect(msp, x0, cur_y - hdr_h, x0 + sum(col_ws), cur_y, layer="KC_KHUNGTEN")
        cx = x0
        for idx, (cw, htxt) in enumerate(zip(col_ws, headers)):
            if idx > 0:
                msp.add_line((cx, cur_y), (cx, cur_y - hdr_h), dxfattribs={"layer": "KC_NET_THAY"})
            add_text(msp, htxt, cx + cw * 0.5, cur_y - hdr_h * 0.5, height=1.85, layer="KC_TEXT", bold=True)
            cx += cw
        cur_y -= hdr_h

        for it in chunk:
            n_el = int(getattr(it, "element_count", getattr(it, "num_elements", 1)) or 1)
            n_per = int(getattr(it, "bars_per_element", 0) or 0)
            tot_bars = int(getattr(it, "total_bars", n_el * n_per) or (n_el * n_per))
            l1_mm = int(getattr(it, "bar_length_mm", getattr(it, "developed_length_mm", 0)) or 0)
            tot_m = float(getattr(it, "total_length_m", tot_bars * l1_mm / 1000.0) or 0.0)
            tot_kg = float(getattr(it, "total_weight_kg", 0.0) or 0.0)
            diam = int(getattr(it, "diameter_mm", 0) or 0)
            src_lbl = str(getattr(it, "source_tag", "Mặc định") or "Mặc định").replace("🤖", "").replace("✍️", "").strip()

            vals = [
                str(getattr(it, "mark", "")),
                str(getattr(it, "element_name", ""))[:26],
                str(getattr(it, "position_note", ""))[:36],
                "",
                f"Ø{diam}",
                str(getattr(it, "steel_grade", info.materials.main_rebar_grade))[:10],
                f"{l1_mm}",
                f"{tot_bars}",
                f"{tot_m:.1f}",
                f"{tot_kg:.1f}",
                src_lbl[:14],
            ]
            add_rect(msp, x0, cur_y - row_h, x0 + sum(col_ws), cur_y, layer="KC_NET_THAY")
            cx = x0
            for idx, (cw, val) in enumerate(zip(col_ws, vals)):
                if idx > 0:
                    msp.add_line((cx, cur_y), (cx, cur_y - row_h), dxfattribs={"layer": "KC_NET_THAY"})
                if idx == 3:
                    _draw_bbs_shape_mini_a3(msp, cx, cur_y - row_h * 0.5, cw, row_h, str(getattr(it, "shape_code", "STRAIGHT")))
                else:
                    al = TextEntityAlignment.MIDDLE_LEFT if idx in (1, 2) else TextEntityAlignment.MIDDLE_CENTER
                    tx = (cx + 1.4) if al == TextEntityAlignment.MIDDLE_LEFT else (cx + cw * 0.5)
                    add_text(msp, val, tx, cur_y - row_h * 0.5, height=1.72, layer="KC_TEXT", align=al)
                cx += cw
            cur_y -= row_h

    # Tờ Tổng hợp Đặt hàng theo Đường kính & Tối ưu Cắt cây 11.7m
    sum_rows = cut_res.get("summary_rows") or []
    tots = cut_res.get("totals") or {}
    if sum_rows:
        slot_s = sheet_manager.allocate_sheet(
            sheet_code=f"KC-{sh_no:02d}",
            sheet_title="BẢNG TỔNG HỢP CỐT THÉP & CẮT CÂY 11.7M",
            scale=1,
            scale_text="NTS",
        )
        slots.append(slot_s)
        x0, y1 = slot_s.draw_x0, slot_s.draw_y1
        add_text(
            msp,
            "BẢNG TỔNG HỢP ĐẶT HÀNG CỐT THÉP THEO ĐƯỜNG KÍNH (CÂY 11.7M & THÉP CUỘN)",
            0.5 * (slot_s.draw_x0 + slot_s.draw_x1),
            y1 - 5.0,
            height=3.4,
            layer="KC_TEXT",
            bold=True,
        )
        s_ws = [32.0, 88.0, 52.0, 56.0, 58.0, 58.0, 53.0]  # Tổng = 397.0 mm
        s_hdrs = ["ĐƯỜNG KÍNH", "QUY CÁCH ĐẶT HÀNG", "TỔNG DÀI TK (m)", "SỐ CÂY 11.7m", "KL THIẾT KẾ (kg)", "KL CẦN MUA (kg)", "HAO HỤT (%)"]
        cur_y = y1 - 14.0
        add_rect(msp, x0, cur_y - 8.5, x0 + sum(s_ws), cur_y, layer="KC_KHUNGTEN")
        cx = x0
        for idx, (cw, htxt) in enumerate(zip(s_ws, s_hdrs)):
            if idx > 0:
                msp.add_line((cx, cur_y), (cx, cur_y - 8.5), dxfattribs={"layer": "KC_NET_THAY"})
            add_text(msp, htxt, cx + cw * 0.5, cur_y - 4.25, height=2.0, layer="KC_TEXT", bold=True)
            cx += cw
        cur_y -= 8.5

        for r in sum_rows:
            vals = [
                str(r.get("Đường kính", "")),
                str(r.get("Quy cách", "")),
                f"{float(r.get('Tổng dài TK (m)', 0.0)):,.1f}",
                str(r.get("Số cây 11.7m cần mua", "-")),
                f"{float(r.get('KL thiết kế (kg)', 0.0)):,.1f}",
                f"{float(r.get('KL cần mua (kg)', 0.0)):,.1f}",
                f"{float(r.get('Hao hụt tổng (%)', 0.0)):.2f}%",
            ]
            add_rect(msp, x0, cur_y - 7.5, x0 + sum(s_ws), cur_y, layer="KC_NET_THAY")
            cx = x0
            for idx, (cw, v) in enumerate(zip(s_ws, vals)):
                if idx > 0:
                    msp.add_line((cx, cur_y), (cx, cur_y - 7.5), dxfattribs={"layer": "KC_NET_THAY"})
                add_text(msp, v, cx + cw * 0.5, cur_y - 3.75, height=1.95, layer="KC_TEXT")
                cx += cw
            cur_y -= 7.5

        # Dòng Tổng cộng
        tot_vals = [
            "TỔNG CỘNG",
            f"{len(items)} SỐ HIỆU SH",
            "-",
            "-",
            f"{float(tots.get('design_kg', 0.0)):,.1f}",
            f"{float(tots.get('purchase_kg', 0.0)):,.1f}",
            f"{float(tots.get('overall_waste_pct', 0.0)):.2f}%",
        ]
        add_rect(msp, x0, cur_y - 8.5, x0 + sum(s_ws), cur_y, layer="KC_KHUNGTEN")
        cx = x0
        for idx, (cw, v) in enumerate(zip(s_ws, tot_vals)):
            if idx > 0:
                msp.add_line((cx, cur_y), (cx, cur_y - 8.5), dxfattribs={"layer": "KC_NET_THAY"})
            add_text(msp, v, cx + cw * 0.5, cur_y - 4.25, height=2.1, layer="KC_TEXT", bold=True)
            cx += cw

    return slots
