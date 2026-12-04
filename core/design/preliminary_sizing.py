"""Xác định sơ bộ kích thước kết cấu toàn công trình (Sàn, Dầm, Cột, Móng) đồng bộ 100% nguồn truyền tải 4 cấp."""

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple

from config.materials import get_concrete
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_bay_subpanels,
    build_full_load_transfer_report,
    ensure_layouts_preserving_walls,
)
from core.loads.dead_live_load import SlabLayer
from models.project_model import (
    PreliminarySizingConfig,
    ProjectInfo,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_foundation_id,
    make_slab_panel_id,
    make_story_tag,
)


@dataclass
class PreliminaryElementItem:
    element_name: str
    governing_input: str
    formula_used: str
    calc_range: str
    recommended_size: str
    standard_ref: str
    calc_memo: str


@dataclass
class DetailedPreliminaryElement:
    """Thông số sơ bộ tự tính và kích thước hiện chọn cho TỪNG cấu kiện riêng lẻ trong toàn công trình."""
    uid: str                 # Khóa duy nhất định danh cấu kiện
    category: str            # "Sàn & Ban công" | "Dầm" | "Cột" | "Móng"
    sub_type: str            # VD: "Sàn chính", "Sân thượng", "Ban công", "Dầm chính", "Dầm dọc", "Dầm phụ", "Cột biên"...
    story_index: int         # 0-based (-1 đối với Móng)
    story_tag: str           # "T1", "T2"... hoặc "Móng"
    story_name: str          # "Tầng Trệt", "Lầu 1"... hoặc "Móng"
    element_id: str          # Ký hiệu chuẩn: "S1-T1", "BC-Truoc-T2", "DC-A(1-2)-T1", "C1-A-T1", "DC-1-A"...
    location_desc: str       # Vị trí lưới trục ngắn gọn
    auto_input_summary: str  # Đầu vào hệ thống tự lấy (nhịp, diện tích truyền tải, lực dọc N_tt...)
    formula_brief: str       # Công thức áp dụng
    rec_b_mm: int            # Bề rộng đề xuất (hoặc số cọc với Móng cọc ép; 0 với Sàn)
    rec_h_mm: int            # Chiều cao/dày đề xuất (mm) — hoặc cạnh L (móng đơn), H đài/móng (mm)
    rec_label: str           # Chuỗi hiển thị đề xuất (VD: "200 × 400 mm", "h = 120 mm", "3 cọc • H=700 mm")
    cur_b_mm: int            # Giá trị b đang lưu trong ProjectInfo
    cur_h_mm: int            # Giá trị h đang lưu trong ProjectInfo
    extra_note: str = ""     # Thông số đối chiếu bổ sung (tỷ số L/h, hệ số nén ν, số cọc tính toán...)
    ref_key: str = ""        # Tham chiếu ngược về đối tượng gốc trong ProjectInfo


@dataclass
class PreliminarySizingReport:
    suggested_config: PreliminarySizingConfig
    items: List[PreliminaryElementItem] = field(default_factory=list)
    detailed_elements: List[DetailedPreliminaryElement] = field(default_factory=list)
    max_col_N_std_kN: float = 0.0
    max_col_N_design_kN: float = 0.0
    max_col_axis: str = ""
    k_col_eccentricity: float = 1.25

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _round_up_mm(val_mm: float, step: int) -> int:
    return int(math.ceil(val_mm / step - 1e-9) * step)


def _build_detailed_elements(
    info: ProjectInfo,
    lt_report: BuildingLoadTransferReport,
    k_col_eccentricity: float,
    conc_Rb: float,
) -> List[DetailedPreliminaryElement]:
    """Sinh danh sách kích thước sơ bộ chi tiết cho TOÀN BỘ cấu kiện (Sàn, Dầm, Cột, Móng) đồng bộ Tab 2."""
    detailed: List[DetailedPreliminaryElement] = []
    grid = info.grid

    # =========================================================================
    # 1. TOÀN BỘ Ô SÀN & BAN CÔNG TỪNG TẦNG
    # =========================================================================
    for s_idx, story in enumerate(info.stories):
        s_tag = make_story_tag(s_idx)
        main_cnt = 0
        roof_cnt = 0

        for ix, lx in enumerate(grid.x_spans_m):
            x_pair = f"{grid.x_labels[ix]}–{grid.x_labels[ix + 1]}"
            for iy, ly in enumerate(grid.y_spans_m):
                mode = info.get_bay_mode(story, ix, iy)
                sw_full_here = (
                    info.is_stairwell_on_story(s_idx)
                    and bool(info.stairwell.full_bay)
                    and info.stairwell.bay_ix == ix
                    and info.stairwell.bay_iy == iy
                )
                if mode in ("Trống", "Cầu thang") or sw_full_here:
                    continue
                if mode == "Sân thượng":
                    roof_cnt += 1
                    panel_short = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    panel_short = make_slab_panel_id(mode, main_cnt)

                y_pair = f"{grid.y_labels[iy]}–{grid.y_labels[iy + 1]}"
                subpanels = build_bay_subpanels(info, story, ix, iy)
                gov_l1, gov_l2, gov_ratio, gov_m, gov_h_raw = min(lx, ly), max(lx, ly), 1.0, 40.0, 0.0
                for sp in subpanels:
                    sl1, sl2 = min(sp["lx_m"], sp["ly_m"]), max(sp["lx_m"], sp["ly_m"])
                    sr = sl2 / max(sl1, 0.1)
                    sm = 32.0 if sr > 2.0 else 40.0
                    sh_req = (1.0 / sm) * (sl1 * 1000.0)
                    if sh_req >= gov_h_raw:
                        gov_l1, gov_l2, gov_ratio, gov_m, gov_h_raw = sl1, sl2, round(sr, 2), sm, sh_req
                l1, l2, ratio, m_coef = gov_l1, gov_l2, gov_ratio, gov_m
                work_mode = ("1 phương" if ratio > 2.0 else "2 phương") + (" (+DP)" if len(subpanels) > 1 else "")
                rec_h = max(100, _round_up_mm(gov_h_raw, 10))
                cur_h = info.get_bay_thickness_mm(story, ix, iy)

                detailed.append(
                    DetailedPreliminaryElement(
                        uid=f"SLAB:{s_idx}:{ix}-{iy}",
                        category="Sàn & Ban công",
                        sub_type=mode,
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        element_id=f"{panel_short}-{s_tag}",
                        location_desc=f"({x_pair}) × ({y_pair})",
                        auto_input_summary=f"{lx:.2f}×{ly:.2f}m ({work_mode}, r={ratio})",
                        formula_brief=f"h = l₁/{int(m_coef)} ≥ 100mm",
                        rec_b_mm=0,
                        rec_h_mm=rec_h,
                        rec_label=f"h = {rec_h} mm",
                        cur_b_mm=0,
                        cur_h_mm=cur_h,
                        extra_note=f"l₁/h = {l1 * 1000.0 / max(cur_h, 1):.1f}",
                        ref_key=f"bay:{ix}-{iy}",
                    )
                )

        # Ban công mặt tiền
        if story.front_cantilever_m > 0:
            l_cx = float(story.front_cantilever_m)
            rec_h_cx = max(100, _round_up_mm((l_cx * 1000.0) / 10.5, 10))
            cur_h_cx = int(getattr(story, "front_cantilever_h_mm", info.preliminary.slab_h_mm))
            detailed.append(
                DetailedPreliminaryElement(
                    uid=f"SLAB:{s_idx}:BC-FRONT",
                    category="Sàn & Ban công",
                    sub_type="Ban công",
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    element_id=f"BC-Truoc-{s_tag}",
                    location_desc=f"Mặt tiền (ngoài trục {grid.y_labels[0]})",
                    auto_input_summary=f"Vươn L_cx = {l_cx:.2f}m × B={grid.total_width_m:.2f}m",
                    formula_brief="h_cx = (1/12÷1/10)·L_cx ≥ 100mm",
                    rec_b_mm=0,
                    rec_h_mm=rec_h_cx,
                    rec_label=f"h = {rec_h_cx} mm",
                    cur_b_mm=0,
                    cur_h_mm=cur_h_cx,
                    extra_note=f"L_cx/h = {l_cx * 1000.0 / max(cur_h_cx, 1):.1f}",
                    ref_key="cantilever:front",
                )
            )

        # Ban công mặt hậu
        if story.rear_cantilever_m > 0:
            l_cx = float(story.rear_cantilever_m)
            rec_h_cx = max(100, _round_up_mm((l_cx * 1000.0) / 10.5, 10))
            cur_h_cx = int(getattr(story, "rear_cantilever_h_mm", info.preliminary.slab_h_mm))
            detailed.append(
                DetailedPreliminaryElement(
                    uid=f"SLAB:{s_idx}:BC-REAR",
                    category="Sàn & Ban công",
                    sub_type="Ban công",
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    element_id=f"BC-Sau-{s_tag}",
                    location_desc=f"Mặt hậu (ngoài trục {grid.y_labels[-1]})",
                    auto_input_summary=f"Vươn L_cx = {l_cx:.2f}m × B={grid.total_width_m:.2f}m",
                    formula_brief="h_cx = (1/12÷1/10)·L_cx ≥ 100mm",
                    rec_b_mm=0,
                    rec_h_mm=rec_h_cx,
                    rec_label=f"h = {rec_h_cx} mm",
                    cur_b_mm=0,
                    cur_h_mm=cur_h_cx,
                    extra_note=f"L_cx/h = {l_cx * 1000.0 / max(cur_h_cx, 1):.1f}",
                    ref_key="cantilever:rear",
                )
            )

        # Ban công hông trái & hông phải (nhà lô góc 2 mặt tiền)
        for side_lr, code_lr, lbl_lr, ax_lr, attr_mlr, attr_hlr in (
            ("left", "BC-LEFT", "BC-Trai", grid.x_labels[0], "left_cantilever_m", "left_cantilever_h_mm"),
            ("right", "BC-RIGHT", "BC-Phai", grid.x_labels[-1], "right_cantilever_m", "right_cantilever_h_mm"),
        ):
            l_cx_lr = float(getattr(story, attr_mlr, 0.0) or 0.0)
            if l_cx_lr > 0.01:
                rec_h_lr = max(100, _round_up_mm((l_cx_lr * 1000.0) / 10.5, 10))
                cur_h_lr = int(getattr(story, attr_hlr, info.preliminary.slab_h_mm) or info.preliminary.slab_h_mm)
                detailed.append(
                    DetailedPreliminaryElement(
                        uid=f"SLAB:{s_idx}:{code_lr}",
                        category="Sàn & Ban công",
                        sub_type="Ban công",
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        element_id=f"{lbl_lr}-{s_tag}",
                        location_desc=f"Hông {'trái' if side_lr == 'left' else 'phải'} (ngoài trục {ax_lr})",
                        auto_input_summary=f"Vươn L_cx = {l_cx_lr:.2f}m × L={grid.total_length_m:.2f}m",
                        formula_brief="h_cx = (1/12÷1/10)·L_cx ≥ 100mm",
                        rec_b_mm=0,
                        rec_h_mm=rec_h_lr,
                        rec_label=f"h = {rec_h_lr} mm",
                        cur_b_mm=0,
                        cur_h_mm=cur_h_lr,
                        extra_note=f"L_cx/h = {l_cx_lr * 1000.0 / max(cur_h_lr, 1):.1f}",
                        ref_key=f"cantilever:{side_lr}",
                    )
                )

    # =========================================================================
    # 2. TOÀN BỘ DẦM (DẦM CHÍNH, DẦM DỌC, DẦM PHỤ) ĐANG BẬT THEO TỪNG TẦNG
    # =========================================================================
    for s_idx, story in enumerate(info.stories):
        s_tag = make_story_tag(s_idx)
        from core.geometry.layout_resolver import get_effective_continuous_beam_span_m

        for bm in story.beams:
            if not bm.active:
                continue
            span_m, is_bridged = get_effective_continuous_beam_span_m(info, bm, story_index=s_idx)
            if bm.beam_type == "Dầm chính":
                rec_h = max(300, _round_up_mm((span_m * 1000.0) / 10.5, 50))
                rec_b = 200 if rec_h <= 450 else 250
                f_brief = "h = (1/12÷1/8)·L; b=(0.3÷0.5)h"
            elif bm.beam_type == "Dầm dọc":
                rec_h = max(300, _round_up_mm((span_m * 1000.0) / 12.5, 50))
                rec_b = 200 if rec_h <= 450 else 250
                f_brief = "h = (1/15÷1/11)·L; b ≥ 200mm"
            else:
                rec_h = max(250, _round_up_mm((span_m * 1000.0) / 14.0, 50))
                rec_b = 150 if rec_h <= 300 else 200
                f_brief = "h = (1/16÷1/12)·L; b ≥ 150mm"

            detailed.append(
                DetailedPreliminaryElement(
                    uid=f"BEAM:{s_idx}:{bm.beam_id}",
                    category="Dầm",
                    sub_type=bm.beam_type,
                    story_index=s_idx,
                    story_tag=s_tag,
                    story_name=story.name,
                    element_id=make_beam_full_id(bm.label, s_idx),
                    location_desc=f"({bm.x1_m:.1f},{bm.y1_m:.1f}) → ({bm.x2_m:.1f},{bm.y2_m:.1f})m",
                    auto_input_summary=(f"⚡ Vượt nhịp L = {span_m:.2f} m (bỏ cột giữa)" if is_bridged else f"Nhịp L = {span_m:.2f} m"),
                    formula_brief=f_brief,
                    rec_b_mm=rec_b,
                    rec_h_mm=rec_h,
                    rec_label=f"{rec_b} × {rec_h} mm",
                    cur_b_mm=int(bm.b_mm),
                    cur_h_mm=int(bm.h_mm),
                    extra_note=f"L/h = {span_m * 1000.0 / max(bm.h_mm, 1):.1f}",
                    ref_key=f"beam:{bm.beam_id}",
                )
            )

    # =========================================================================
    # 3. TOÀN BỘ CỘT TỪNG NÚT TRỤC THEO TỪNG TẦNG (LẤY ĐÚNG LỰC DỌC CỘNG DỒN TAB 2)
    # =========================================================================
    col_story_map = {(c.story_index, c.axis_id): c for c in lt_report.column_story_items}

    # 3a. Nếu bật Bán hầm / Tầng hầm: tự động bổ sung đợt Cột Tầng hầm (story_index = -1, mã CH-...)
    bm_cfg_ps = getattr(info, "basement", None)
    if bm_cfg_ps is not None and bool(getattr(bm_cfg_ps, "enabled", False)):
        bm_lbl_ps = "Bán hầm" if str(getattr(bm_cfg_ps, "mode", "ban_ham")) == "ban_ham" else "Tầng hầm"
        bm_h_ps = max(1.80, float(getattr(bm_cfg_ps, "clear_height_m", 2.40) or 2.40))
        min_b_sl_bm = (0.8 * bm_h_ps * 1000.0) / 28.0
        nk_des_map = getattr(lt_report, "neck_dead_des_by_axis", None) or {}
        for x_lbl in grid.x_labels:
            for y_lbl in grid.y_labels:
                ax = make_column_axis_id(x_lbl, y_lbl)
                if not info.is_column_active(ax, story_index=-1):
                    continue
                c_t1 = col_story_map.get((0, ax))
                n_bm = round((c_t1.cum_des_kN if c_t1 else 0.0) + float(nk_des_map.get(ax, 0.0) or 0.0), 1)
                pos_type = c_t1.position_type if c_t1 else "Cột"
                trib_a = c_t1.trib_area_story_m2 if c_t1 else 0.0
                ac_req_bm = (k_col_eccentricity * n_bm * 1000.0) / max(conc_Rb, 1.0)
                rec_b_bm = 200 if (ac_req_bm <= 80000 and bm_h_ps <= 4.2) else 250
                if rec_b_bm < min_b_sl_bm:
                    rec_b_bm = max(200, _round_up_mm(min_b_sl_bm, 50))
                rec_h_bm = max(rec_b_bm, 200, _round_up_mm(ac_req_bm / max(rec_b_bm, 1), 50))
                cur_b_bm, cur_h_bm = info.get_basement_column_section_mm(ax)
                nu_bm = round((n_bm * 1000.0) / max(conc_Rb * cur_b_bm * cur_h_bm, 1.0), 2)
                detailed.append(
                    DetailedPreliminaryElement(
                        uid=f"COL:-1:{ax}",
                        category="Cột",
                        sub_type=f"{pos_type} ({bm_lbl_ps})",
                        story_index=-1,
                        story_tag="HM",
                        story_name=bm_lbl_ps,
                        element_id=f"CH-{ax}",
                        location_desc=f"Nút trục {ax} ({bm_lbl_ps})",
                        auto_input_summary=f"N_tt = {n_bm:.1f} kN | H={bm_h_ps:.2f}m | A_tr={trib_a:.1f}m²",
                        formula_brief=f"A_c ≥ {k_col_eccentricity:.2f}·N_tt/R_b; l₀/b≤28",
                        rec_b_mm=rec_b_bm,
                        rec_h_mm=rec_h_bm,
                        rec_label=f"{rec_b_bm} × {rec_h_bm} mm",
                        cur_b_mm=cur_b_bm,
                        cur_h_mm=cur_h_bm,
                        extra_note=f"ν = {nu_bm:.2f} {'≤ 0.65' if nu_bm <= 0.65 else '> 0.65'}",
                        ref_key=f"col:{ax}",
                    )
                )

    for s_idx, story in enumerate(info.stories):
        s_tag = make_story_tag(s_idx)
        min_b_slender = (0.8 * story.height_m * 1000.0) / 28.0

        for x_lbl in grid.x_labels:
            for y_lbl in grid.y_labels:
                ax = make_column_axis_id(x_lbl, y_lbl)
                if not info.is_column_active(ax, story_index=s_idx):
                    continue
                c_item = col_story_map.get((s_idx, ax))
                n_design_story = round(c_item.cum_des_kN, 1) if c_item else 0.0
                pos_type = c_item.position_type if c_item else "Cột"
                trib_a = c_item.trib_area_story_m2 if c_item else 0.0

                ac_req_mm2 = (k_col_eccentricity * n_design_story * 1000.0) / max(conc_Rb, 1.0)
                rec_b = 200 if (ac_req_mm2 <= 80000 and story.height_m <= 4.2) else 250
                if rec_b < min_b_slender:
                    rec_b = max(200, _round_up_mm(min_b_slender, 50))
                rec_h = max(rec_b, 200, _round_up_mm(ac_req_mm2 / max(rec_b, 1), 50))

                cur_b, cur_h = info.get_column_section_mm(story, ax)
                nu_cur = round((n_design_story * 1000.0) / max(conc_Rb * cur_b * cur_h, 1.0), 2)

                detailed.append(
                    DetailedPreliminaryElement(
                        uid=f"COL:{s_idx}:{ax}",
                        category="Cột",
                        sub_type=pos_type,
                        story_index=s_idx,
                        story_tag=s_tag,
                        story_name=story.name,
                        element_id=make_column_full_id(x_lbl, y_lbl, s_idx),
                        location_desc=f"Nút trục {ax} ({pos_type})",
                        auto_input_summary=(
                            f"N_tt = {n_design_story:.1f} kN | H={story.height_m:.1f}m | A_tr={trib_a:.1f}m²"
                        ),
                        formula_brief=f"A_c ≥ {k_col_eccentricity:.2f}·N_tt/R_b; l₀/b≤28",
                        rec_b_mm=rec_b,
                        rec_h_mm=rec_h,
                        rec_label=f"{rec_b} × {rec_h} mm",
                        cur_b_mm=cur_b,
                        cur_h_mm=cur_h,
                        extra_note=f"ν = {nu_cur:.2f} {'≤ 0.65' if nu_cur <= 0.65 else '> 0.65'}",
                        ref_key=f"col:{ax}",
                    )
                )

    # =========================================================================
    # 4. TOÀN BỘ MÓNG THEO ĐÚNG TRỤC CỘT & NGUỒN TẢI CHÂN CỘT TAB 2
    # =========================================================================
    ftype = info.soil.foundation_type
    net_r = max(25.0, info.soil.soil_bearing_R0_kPa - 20.0 * info.soil.foundation_depth_m)
    fnd_by_id = {f.foundation_id: f for f in lt_report.foundation_items}
    t1_by_axis = {c.axis_id: c for c in lt_report.column_story_items if c.story_index == 0}

    _fnd_base_si = -1 if bool(getattr(getattr(info, "basement", None), "enabled", False)) else 0
    if ftype == "Móng băng":
        for x_lbl in grid.x_labels:
            if not any(info.is_column_active(make_column_axis_id(x_lbl, yl), story_index=_fnd_base_si) for yl in grid.y_labels):
                continue
            f_id = make_foundation_id(ftype, x_lbl)
            f_item = fnd_by_id.get(f_id)
            sum_n_std = round(f_item.N_std_total_kN, 1) if f_item else 0.0
            sum_n_des = round(f_item.N_design_total_kN, 1) if f_item else 0.0
            l_band = round(grid.total_length_m + 0.4, 2)
            b_req_m = (1.15 * sum_n_std) / max(net_r * l_band, 1.0)
            rec_b = max(1000, _round_up_mm(b_req_m * 1000.0, 100))
            rec_h = max(450, _round_up_mm(rec_b * 0.35, 50))

            saved = info.foundation_prelim_dims.get(f_id)
            cur_b = int(saved[0]) if saved and len(saved) >= 2 else rec_b
            cur_h = int(saved[1]) if saved and len(saved) >= 2 else rec_h

            detailed.append(
                DetailedPreliminaryElement(
                    uid=f"FND:{f_id}",
                    category="Móng",
                    sub_type="Móng băng",
                    story_index=-1,
                    story_tag="Móng",
                    story_name="Nền móng",
                    element_id=f_id,
                    location_desc=f"Dọc trục {x_lbl} (dài ~{l_band:.1f} m)",
                    auto_input_summary=f"ΣN_tc={sum_n_std:.1f} kN | ΣN_tt={sum_n_des:.1f} kN | R_net={net_r:.0f} kPa",
                    formula_brief="B ≥ 1.15·ΣN_tc / (R_net·L_băng)",
                    rec_b_mm=rec_b,
                    rec_h_mm=rec_h,
                    rec_label=f"B={rec_b} × H={rec_h} mm",
                    cur_b_mm=cur_b,
                    cur_h_mm=cur_h,
                    extra_note=f"B_yc = {b_req_m:.2f} m",
                    ref_key=f"fnd:{f_id}",
                )
            )
    else:
        for x_lbl in grid.x_labels:
            for y_lbl in grid.y_labels:
                ax = make_column_axis_id(x_lbl, y_lbl)
                if not info.is_column_active(ax, story_index=_fnd_base_si):
                    continue
                c_t1 = t1_by_axis.get(ax)
                if c_t1 is None:
                    continue
                f_id = make_foundation_id(ftype, ax)
                f_item = fnd_by_id.get(f_id)
                n_std = round(f_item.N_std_total_kN, 1) if f_item else round(c_t1.cum_std_kN, 1)
                n_des = round(f_item.N_design_total_kN, 1) if f_item else round(c_t1.cum_des_kN, 1)
                saved = info.foundation_prelim_dims.get(f_id)

                if ftype == "Móng cọc ép":
                    n_piles_raw = (1.15 * n_des) / max(info.soil.pile_capacity_kN, 50.0)
                    rec_n_piles = max(2, int(math.ceil(n_piles_raw)))
                    rec_h_cap = 700 if rec_n_piles <= 3 else (800 if rec_n_piles <= 5 else (900 if rec_n_piles <= 6 else 1000))
                    cur_b = int(saved[0]) if saved and len(saved) >= 2 else rec_n_piles
                    cur_h = int(saved[1]) if saved and len(saved) >= 2 else rec_h_cap

                    detailed.append(
                        DetailedPreliminaryElement(
                            uid=f"FND:{f_id}",
                            category="Móng",
                            sub_type="Móng cọc ép",
                            story_index=-1,
                            story_tag="Móng",
                            story_name="Nền móng",
                            element_id=f_id,
                            location_desc=f"Chân cột {ax} ({c_t1.position_type})",
                            auto_input_summary=(
                                f"N_tt={n_des:.1f} kN | P_tk={info.soil.pile_capacity_kN:.0f} kN"
                            ),
                            formula_brief="n_cọc ≥ 1.15·N_tt / P_tk",
                            rec_b_mm=rec_n_piles,   # Lưu số cọc đề xuất
                            rec_h_mm=rec_h_cap,     # Lưu chiều cao đài đề xuất (mm)
                            rec_label=f"{rec_n_piles} cọc ({info.soil.pile_section_mm}) • H={rec_h_cap} mm",
                            cur_b_mm=cur_b,
                            cur_h_mm=cur_h,
                            extra_note=f"n_tt = {n_piles_raw:.2f} cọc",
                            ref_key=f"fnd:{f_id}",
                        )
                    )
                else:
                    am_req = (1.15 * n_std) / net_r
                    side_mm = max(1000, _round_up_mm(math.sqrt(max(am_req, 0.25)) * 1000.0, 100))
                    cur_b = int(saved[0]) if saved and len(saved) >= 2 else side_mm
                    cur_h = int(saved[1]) if saved and len(saved) >= 2 else side_mm

                    detailed.append(
                        DetailedPreliminaryElement(
                            uid=f"FND:{f_id}",
                            category="Móng",
                            sub_type="Móng đơn",
                            story_index=-1,
                            story_tag="Móng",
                            story_name="Nền móng",
                            element_id=f_id,
                            location_desc=f"Chân cột {ax} ({c_t1.position_type})",
                            auto_input_summary=f"N_tc={n_std:.1f} kN | R_net={net_r:.0f} kPa",
                            formula_brief="A_m ≥ 1.15·N_tc / R_net",
                            rec_b_mm=side_mm,       # Cạnh B đề xuất (mm)
                            rec_h_mm=side_mm,       # Cạnh L đề xuất (mm)
                            rec_label=f"{side_mm} × {side_mm} mm",
                            cur_b_mm=cur_b,
                            cur_h_mm=cur_h,
                            extra_note=f"A_yc = {am_req:.2f} m²",
                            ref_key=f"fnd:{f_id}",
                        )
                    )

    return detailed


def apply_detailed_preliminary_to_project(
    info: ProjectInfo,
    selections: Dict[str, Tuple[int, int]],
    report: PreliminarySizingReport,
) -> PreliminarySizingConfig:
    """
    Áp dụng 1-1 bộ kích thước người dùng đã chọn cho TỪNG cấu kiện ngược vào ProjectInfo,
    đồng thời cập nhật info.preliminary theo kích thước đại diện bất lợi nhất để đồng bộ toàn app.
    """
    ensure_layouts_preserving_walls(info)
    el_by_uid = {el.uid: el for el in report.detailed_elements}

    slab_hs: List[int] = []
    main_beam_dims: List[Tuple[int, int]] = []
    sec_beam_dims: List[Tuple[int, int]] = []
    t1_col_dims: List[Tuple[int, int]] = []

    for uid, (chosen_b, chosen_h) in selections.items():
        el = el_by_uid.get(uid)
        if el is None:
            continue

        if el.category == "Sàn & Ban công" and 0 <= el.story_index < len(info.stories):
            st_cfg = info.stories[el.story_index]
            if el.ref_key.startswith("bay:"):
                bay_key = el.ref_key.split(":", 1)[1]
                st_cfg.bay_thickness_mm[bay_key] = int(chosen_h)
                slab_hs.append(int(chosen_h))
            elif el.ref_key == "cantilever:front":
                st_cfg.front_cantilever_h_mm = int(chosen_h)
            elif el.ref_key == "cantilever:rear":
                st_cfg.rear_cantilever_h_mm = int(chosen_h)
            elif el.ref_key == "cantilever:left":
                st_cfg.left_cantilever_h_mm = int(chosen_h)
            elif el.ref_key == "cantilever:right":
                st_cfg.right_cantilever_h_mm = int(chosen_h)

        elif el.category == "Dầm" and 0 <= el.story_index < len(info.stories):
            st_cfg = info.stories[el.story_index]
            target_bid = el.ref_key.split(":", 1)[1] if ":" in el.ref_key else ""
            for bm in st_cfg.beams:
                if bm.beam_id == target_bid:
                    bm.b_mm = int(chosen_b)
                    bm.h_mm = int(chosen_h)
                    if bm.beam_type == "Dầm chính":
                        main_beam_dims.append((bm.b_mm, bm.h_mm))
                    elif bm.beam_type == "Dầm dọc":
                        sec_beam_dims.append((bm.b_mm, bm.h_mm))
                    break

        elif el.category == "Cột" and el.story_index == -1:
            ax = el.ref_key.split(":", 1)[1] if ":" in el.ref_key else ""
            if ax:
                info.set_basement_column_section_mm(ax, int(chosen_b), int(chosen_h))

        elif el.category == "Cột" and 0 <= el.story_index < len(info.stories):
            st_cfg = info.stories[el.story_index]
            ax = el.ref_key.split(":", 1)[1] if ":" in el.ref_key else ""
            if ax:
                info.set_column_section_mm(st_cfg, ax, int(chosen_b), int(chosen_h))
                if el.story_index == 0:
                    t1_col_dims.append((int(chosen_b), int(chosen_h)))

        elif el.category == "Móng":
            f_id = el.ref_key.split(":", 1)[1] if ":" in el.ref_key else el.element_id
            info.foundation_prelim_dims[f_id] = [int(chosen_b), int(chosen_h)]

    sug = report.suggested_config
    rep_slab = max(slab_hs) if slab_hs else info.preliminary.slab_h_mm
    rep_mb = max(main_beam_dims, key=lambda x: (x[1], x[0])) if main_beam_dims else (sug.main_beam_b_mm, sug.main_beam_h_mm)
    rep_sb = max(sec_beam_dims, key=lambda x: (x[1], x[0])) if sec_beam_dims else (sug.sec_beam_b_mm, sug.sec_beam_h_mm)
    rep_col = max(t1_col_dims, key=lambda x: (x[0] * x[1], x[1])) if t1_col_dims else (sug.col_b_mm, sug.col_h_mm)

    updated = PreliminarySizingConfig(
        slab_h_mm=int(rep_slab),
        main_beam_b_mm=int(rep_mb[0]),
        main_beam_h_mm=int(rep_mb[1]),
        sec_beam_b_mm=int(rep_sb[0]),
        sec_beam_h_mm=int(rep_sb[1]),
        col_b_mm=int(rep_col[0]),
        col_h_mm=int(rep_col[1]),
    )
    info.preliminary = updated
    return updated


def calc_preliminary_sizing(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
    k_col_eccentricity: float = 1.25,
) -> PreliminarySizingReport:
    """
    Tính sơ bộ kích thước các cấu kiện chính và toàn bộ cấu kiện chi tiết đồng bộ 100%
    với bộ giải truyền tải 4 cấp (`build_full_load_transfer_report`):
    - Bản sàn: h_s = (D/m)*l1 (bỏ qua ô Trống, có đối chiếu ban công)
    - Dầm khung chính & Dầm dọc: theo nhịp lớn nhất thực tế đang bật
    - Cột: A_c >= k * N_tt / Rb (đọc chính xác lực dọc cộng dồn từng tầng từ Tab 2)
    - Móng sơ bộ: đồng nhất công thức giữa bảng tóm tắt và bảng chi tiết từng trục.
    """
    info.ensure_story_layouts()
    conc = get_concrete(info.materials.concrete_grade)
    items: List[PreliminaryElementItem] = []

    # 1. SƠ BỘ CHIỀU DÀY BẢN SÀN (chỉ xét các ô sàn đang bật, bỏ qua ô Trống)
    worst_l1, worst_l2, worst_ratio = 0.0, 0.0, 1.0
    best_h_req = 100.0
    worst_mode = "2 phương"
    found_active_bay = False

    for s_idx, story in enumerate(info.stories):
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                sw_full_here = (
                    info.is_stairwell_on_story(s_idx)
                    and bool(info.stairwell.full_bay)
                    and info.stairwell.bay_ix == ix
                    and info.stairwell.bay_iy == iy
                )
                if info.get_bay_mode(story, ix, iy) in ("Trống", "Cầu thang") or sw_full_here:
                    continue
                found_active_bay = True
                for sp in build_bay_subpanels(info, story, ix, iy):
                    l1, l2 = min(sp["lx_m"], sp["ly_m"]), max(sp["lx_m"], sp["ly_m"])
                    ratio = l2 / max(l1, 0.1)
                    m_coef = 32.0 if ratio > 2.0 else 40.0
                    h_req = (1.0 / m_coef) * (l1 * 1000.0)
                    if h_req >= best_h_req or worst_l1 == 0.0:
                        best_h_req = max(best_h_req, h_req)
                        worst_l1, worst_l2, worst_ratio = l1, l2, round(ratio, 2)
                        worst_mode = "1 phương" if ratio > 2.0 else "2 phương"

    if not found_active_bay:
        for lx in info.grid.x_spans_m:
            for ly in info.grid.y_spans_m:
                l1, l2 = min(lx, ly), max(lx, ly)
                ratio = l2 / max(l1, 0.1)
                m_coef = 32.0 if ratio > 2.0 else 40.0
                h_req = (1.0 / m_coef) * (l1 * 1000.0)
                if h_req >= best_h_req or worst_l1 == 0.0:
                    best_h_req = max(best_h_req, h_req)
                    worst_l1, worst_l2, worst_ratio = l1, l2, round(ratio, 2)
                    worst_mode = "1 phương" if ratio > 2.0 else "2 phương"

    slab_h_mm = max(100, _round_up_mm(best_h_req, 10))
    m_low, m_high = (30, 35) if worst_mode == "1 phương" else (40, 45)
    h_min_r = round(worst_l1 * 1000.0 / m_high)
    h_max_r = round(worst_l1 * 1000.0 / m_low)

    items.append(
        PreliminaryElementItem(
            element_name="Bản sàn BTCT",
            governing_input=f"Ô lớn nhất {worst_l1:.2f}×{worst_l2:.2f}m ({worst_mode}, r={worst_ratio})",
            formula_used=f"h_s = (D/m)·l₁ với D=1.0, m={m_low}÷{m_high}",
            calc_range=f"{h_min_r} ÷ {h_max_r} mm (tối thiểu 100 mm)",
            recommended_size=f"h_s = {slab_h_mm} mm",
            standard_ref="TCVN 5574:2018 & Phụ lục G TCVN 2737:2023",
            calc_memo=(
                f"Ô sàn bất lợi có nhịp ngắn l₁ = {worst_l1:.2f} m, tỷ số l₂/l₁ = {worst_ratio} ({worst_mode}). "
                f"Áp dụng h_s = (1.0/{m_low}÷1.0/{m_high})×{int(worst_l1 * 1000)} = {h_min_r}÷{h_max_r} mm. "
                f"Chọn chiều dày sàn h_s = {slab_h_mm} mm (làm tròn bội 10 mm, ≥ 100 mm để chống võng & cách âm)."
            ),
        )
    )

    # 2. SƠ BỘ DẦM CHÍNH (nhịp lớn nhất phương X - khung ngang nhà phố)
    active_dc_spans = [
        bm.length_m
        for st_cfg in info.stories
        for bm in st_cfg.beams
        if bm.active and bm.beam_type == "Dầm chính"
    ]
    max_lx = max(active_dc_spans) if active_dc_spans else max(info.grid.x_spans_m)
    h_dc_min = round(max_lx * 1000.0 / 12.0)
    h_dc_max = round(max_lx * 1000.0 / 8.0)
    main_beam_h = max(300, _round_up_mm(max_lx * 1000.0 / 10.5, 50))
    main_beam_b = 200 if main_beam_h <= 450 else 250

    items.append(
        PreliminaryElementItem(
            element_name="Dầm khung chính (Phương X)",
            governing_input=f"Nhịp lớn nhất L_x = {max_lx:.2f} m",
            formula_used="h_dc = (1/12 ÷ 1/8)·L_x; b_dc = (0.3 ÷ 0.5)·h_dc",
            calc_range=f"h = {h_dc_min} ÷ {h_dc_max} mm",
            recommended_size=f"{main_beam_b} × {main_beam_h} mm",
            standard_ref="TCVN 5574:2018 (hạn chế độ võng & cấu tạo khung)",
            calc_memo=(
                f"Nhịp khung ngang lớn nhất L_x = {max_lx:.2f} m = {int(max_lx * 1000)} mm. "
                f"Chiều cao sơ bộ h_dc = (1/12 ÷ 1/8)×{int(max_lx * 1000)} = {h_dc_min} ÷ {h_dc_max} mm. "
                f"Chọn dầm chính {main_beam_b}×{main_beam_h} mm (tỷ số L/h = {max_lx * 1000 / main_beam_h:.1f} ≤ 14)."
            ),
        )
    )

    # 3. SƠ BỘ DẦM DỌC / DẦM PHỤ (nhịp lớn nhất phương Y)
    active_dd_spans = [
        bm.length_m
        for st_cfg in info.stories
        for bm in st_cfg.beams
        if bm.active and bm.beam_type == "Dầm dọc"
    ]
    max_ly = max(active_dd_spans) if active_dd_spans else max(info.grid.y_spans_m)
    h_dp_min = round(max_ly * 1000.0 / 15.0)
    h_dp_max = round(max_ly * 1000.0 / 11.0)
    sec_beam_h = max(300, _round_up_mm(max_ly * 1000.0 / 12.5, 50))
    sec_beam_b = 200 if sec_beam_h <= 450 else 250

    items.append(
        PreliminaryElementItem(
            element_name="Dầm khung dọc (Phương Y)",
            governing_input=f"Nhịp lớn nhất L_y = {max_ly:.2f} m",
            formula_used="h_dy = (1/15 ÷ 1/11)·L_y; b_dy ≥ 200 mm",
            calc_range=f"h = {h_dp_min} ÷ {h_dp_max} mm",
            recommended_size=f"{sec_beam_b} × {sec_beam_h} mm",
            standard_ref="TCVN 5574:2018",
            calc_memo=(
                f"Nhịp khung dọc lớn nhất L_y = {max_ly:.2f} m. "
                f"Chiều cao sơ bộ h_dy = (1/15 ÷ 1/11)×{int(max_ly * 1000)} = {h_dp_min} ÷ {h_dp_max} mm. "
                f"Chọn dầm dọc {sec_beam_b}×{sec_beam_h} mm (đồng bộ bề rộng tường biên 200 mm)."
            ),
        )
    )

    # 4. SƠ BỘ TIẾT DIỆN CỘT (đọc trực tiếp từ báo cáo truyền tải 4 cấp Tab 2)
    lt_report = build_full_load_transfer_report(info, finishing_layers=finishing_layers)
    t1_cols = [c for c in lt_report.column_story_items if c.story_index == 0 and info.is_column_active(c.axis_id, story_index=0)]
    if not t1_cols:
        t1_cols = [c for c in lt_report.column_story_items if c.story_index == 0]
    gov_col = max(t1_cols, key=lambda c: c.cum_des_kN)
    n_stories = max(len(info.stories), 1)
    gov_avg_trib = round(
        sum(c.trib_area_story_m2 for c in lt_report.column_story_items if c.axis_id == gov_col.axis_id) / n_stories,
        2,
    )

    max_h_story = max(s.height_m for s in info.stories) if info.stories else 3.6
    ac_req_mm2 = (k_col_eccentricity * gov_col.cum_des_kN * 1000.0) / max(conc.Rb, 1.0)
    col_b = 200 if (ac_req_mm2 <= 80000 and max_h_story <= 4.2) else 250
    col_h = max(col_b, _round_up_mm(ac_req_mm2 / col_b, 50))
    min_b_slender = (0.8 * max_h_story * 1000.0) / 28.0
    if col_b < min_b_slender:
        col_b = _round_up_mm(min_b_slender, 50)
        col_h = max(col_b, _round_up_mm(ac_req_mm2 / col_b, 50))

    actual_ac_mm2 = col_b * col_h
    axial_ratio = round((gov_col.cum_des_kN * 1000.0) / max(conc.Rb * actual_ac_mm2, 1.0), 2)

    items.append(
        PreliminaryElementItem(
            element_name="Cột tầng Trệt (Chịu tải lớn nhất)",
            governing_input=f"Trục {gov_col.axis_id} ({gov_col.position_type}): N_tt = {gov_col.cum_des_kN:.1f} kN",
            formula_used=f"A_c ≥ k·N_tt / R_b (k={k_col_eccentricity}, R_b={conc.Rb} MPa, γ_n={lt_report.gamma_n})",
            calc_range=f"A_c,yc = {ac_req_mm2 / 100:.0f} cm² ({ac_req_mm2:,.0f} mm²)",
            recommended_size=f"{col_b} × {col_h} mm (A={actual_ac_mm2 / 100:.0f} cm²)",
            standard_ref="TCVN 5574:2018 (Mục 8.1.2.4), TCVN 9386 (Mục 5.4.3.2.1) & GT BTCT VN",
            calc_memo=(
                f"Cột chịu tải lớn nhất tại trục {gov_col.axis_id} (A_truyền tb = {gov_avg_trib} m²/tầng, "
                f"N_tc = {gov_col.cum_std_kN:.1f} kN, N_tt = {gov_col.cum_des_kN:.1f} kN, γ_n = {lt_report.gamma_n}). "
                f"A_c,yc = {k_col_eccentricity}×{gov_col.cum_des_kN:.1f}×10³ / {conc.Rb} = {ac_req_mm2:,.0f} mm². "
                f"Chọn tiết diện cột {col_b}×{col_h} mm (A_c = {actual_ac_mm2:,.0f} mm²), "
                f"hệ số nén dọc N/(R_b·b·h) = {axial_ratio} {'≤ 0.65 (Tốt)' if axial_ratio <= 0.65 else '> 0.65 (Cân nhắc tăng)'}."
            ),
        )
    )

    # 5. SƠ BỘ GIẢI PHÁP MÓNG (đồng nhất 100% công thức với bảng chi tiết từng trục)
    ftype = info.soil.foundation_type
    net_r = max(25.0, info.soil.soil_bearing_R0_kPa - 20.0 * info.soil.foundation_depth_m)

    if ftype == "Móng cọc ép":
        n_piles_raw = (1.15 * gov_col.cum_des_kN) / max(info.soil.pile_capacity_kN, 50.0)
        n_piles_est = max(2, int(math.ceil(n_piles_raw)))
        h_cap_est = 700 if n_piles_est <= 3 else (800 if n_piles_est <= 5 else (900 if n_piles_est <= 6 else 1000))
        f_input = f"Trục {gov_col.axis_id}: N_tc={gov_col.cum_std_kN:.1f} kN | N_tt={gov_col.cum_des_kN:.1f} kN"
        f_formula = f"n_cọc ≥ 1.15·N_tt / P_tk (P_tk = {info.soil.pile_capacity_kN:.0f} kN)"
        f_range = f"Tối thiểu {n_piles_est} cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm} tại trục {gov_col.axis_id}"
        f_rec = f"Đài {n_piles_est} cọc, H_đài ≈ {h_cap_est} mm"
        f_ref = "TCVN 10304:2025"
        f_memo = (
            f"Với lực dọc lớn nhất N_tt = {gov_col.cum_des_kN:.1f} kN và sức chịu tải thiết kế "
            f"P_tk = {info.soil.pile_capacity_kN:.0f} kN/cọc: n_cọc = 1.15×{gov_col.cum_des_kN:.1f}/{info.soil.pile_capacity_kN:.0f} "
            f"= {n_piles_raw:.2f} → Chọn sơ bộ đài {n_piles_est} cọc (H_đài = {h_cap_est} mm)."
        )
    elif ftype == "Móng băng":
        gov_strip = max(lt_report.foundation_items, key=lambda f: f.N_std_total_kN)
        l_band = round(info.grid.total_length_m + 0.4, 2)
        b_req_m = (1.15 * gov_strip.N_std_total_kN) / max(net_r * l_band, 1.0)
        rec_b_mm = max(1000, _round_up_mm(b_req_m * 1000.0, 100))
        rec_h_mm = max(450, _round_up_mm(rec_b_mm * 0.35, 50))
        f_input = f"{gov_strip.foundation_id}: ΣN_tc={gov_strip.N_std_total_kN:.1f} kN | ΣN_tt={gov_strip.N_design_total_kN:.1f} kN"
        f_formula = f"B ≥ 1.15·ΣN_tc / (R_net·L_băng) với R_net={net_r:.0f} kPa, L={l_band:.1f} m"
        f_range = f"B_yc = {b_req_m:.2f} m (L_băng = {l_band:.1f} m)"
        f_rec = f"Móng băng B={rec_b_mm} × H={rec_h_mm} mm"
        f_ref = "TCVN 9362:2012"
        f_memo = (
            f"Dải móng băng bất lợi {gov_strip.foundation_id} ({gov_strip.axes_included}) có ΣN_tc = {gov_strip.N_std_total_kN:.1f} kN, "
            f"R₀ = {info.soil.soil_bearing_R0_kPa:.0f} kPa, D_f = {info.soil.foundation_depth_m} m → R_net = {net_r:.1f} kPa. "
            f"Bề rộng yêu cầu B = 1.15×{gov_strip.N_std_total_kN:.1f}/({net_r:.1f}×{l_band:.1f}) = {b_req_m:.2f} m → Chọn B={rec_b_mm}×H={rec_h_mm} mm."
        )
    else:
        am_req = round((1.15 * gov_col.cum_std_kN) / net_r, 2)
        side_mm = max(1000, _round_up_mm(math.sqrt(max(am_req, 0.25)) * 1000.0, 100))
        f_input = f"Trục {gov_col.axis_id}: N_tc={gov_col.cum_std_kN:.1f} kN | N_tt={gov_col.cum_des_kN:.1f} kN"
        f_formula = f"A_m ≥ 1.15·N_tc / (R₀ - γ_tb·D_f) với R₀={info.soil.soil_bearing_R0_kPa:.0f} kPa"
        f_range = f"A_m,yc ≈ {am_req:.2f} m² (tương đương ~{side_mm / 1000.0:.1f}×{side_mm / 1000.0:.1f} m)"
        f_rec = f"Đáy móng {side_mm} × {side_mm} mm"
        f_ref = "TCVN 9362:2012"
        f_memo = (
            f"Tại trục {gov_col.axis_id}, N_tc = {gov_col.cum_std_kN:.1f} kN, R₀ = {info.soil.soil_bearing_R0_kPa:.0f} kPa, "
            f"D_f = {info.soil.foundation_depth_m} m → R_net = {net_r:.1f} kPa. "
            f"Diện tích đáy móng sơ bộ A_m = 1.15×{gov_col.cum_std_kN:.1f}/{net_r:.1f} = {am_req:.2f} m² → Chọn {side_mm}×{side_mm} mm."
        )

    items.append(
        PreliminaryElementItem(
            element_name=f"Nền móng ({ftype})",
            governing_input=f_input,
            formula_used=f_formula,
            calc_range=f_range,
            recommended_size=f_rec,
            standard_ref=f_ref,
            calc_memo=f_memo,
        )
    )

    cfg = PreliminarySizingConfig(
        slab_h_mm=slab_h_mm,
        main_beam_b_mm=main_beam_b,
        main_beam_h_mm=main_beam_h,
        sec_beam_b_mm=sec_beam_b,
        sec_beam_h_mm=sec_beam_h,
        col_b_mm=col_b,
        col_h_mm=col_h,
    )
    detailed_elements = _build_detailed_elements(
        info=info,
        lt_report=lt_report,
        k_col_eccentricity=k_col_eccentricity,
        conc_Rb=conc.Rb,
    )
    return PreliminarySizingReport(
        suggested_config=cfg,
        items=items,
        detailed_elements=detailed_elements,
        max_col_N_std_kN=round(gov_col.cum_std_kN, 1),
        max_col_N_design_kN=round(gov_col.cum_des_kN, 1),
        max_col_axis=gov_col.axis_id,
        k_col_eccentricity=k_col_eccentricity,
    )