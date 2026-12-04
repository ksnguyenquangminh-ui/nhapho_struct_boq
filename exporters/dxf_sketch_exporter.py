"""Facade tương thích ngược 100% — Xuất bộ bản vẽ triển khai kết cấu chuẩn AutoCAD (.dxf) khổ A3/A2."""

import io
import logging
import math
import unicodedata
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

from config.boq_norms import MIN_CONCRETE_COVER_MM
from core.design.continuous_beam_design import group_beam_lines
from core.design.rebar_user_check import parse_stirrup_label
from core.rebar_bbs_cutting import optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo, get_effective_tie_beam_dims, get_story_slab_level_name, make_column_axis_id, make_slab_panel_id, resolve_effective_building_grade
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)
from exporters.dxf_primitives import (  # noqa: F401
    _add_bar_callout_dxf,
    _add_dim_h,
    _add_dim_v,
    _add_label,
    _add_level_symbol_dxf,
    _add_rect,
    _cad_text,
    _draw_bbs_summary_table_dxf,
    _draw_beam_elevation_dxf,
    _draw_beam_section_dxf,
    _draw_column_elevation_and_section_dxf,
    _draw_foundation_plan_and_section_dxf,
    _draw_grid_plan,
    _draw_stair_section_dxf,
    _draw_stairwell_dxf,
    _setup_layers,
)
from exporters.dxf_sheet_kc01_notes import export_kc01_general_notes_dxf_bytes  # noqa: F401
from exporters.dxf_sheet_beams_cols import (  # noqa: F401
    draw_beam_detail_sheets,
    draw_column_sheets,
    export_beams_dxf_bytes,
    export_columns_dxf_bytes,
)
from exporters.dxf_sheet_foundations import (  # noqa: F401
    draw_foundation_detail_sheets,
    draw_foundation_plan_sheet,
    export_foundations_dxf_bytes,
)
from exporters.dxf_sheet_beam_slab_plans import (  # noqa: F401
    draw_beam_plan_sheets,
    draw_slab_rebar_plan_sheets,
    export_beam_slab_plans_dxf_bytes,
)
from exporters.dxf_sheet_stair_aux_bbs import (  # noqa: F401
    draw_aux_structures_sheet,
    draw_bbs_cad_sheets,
    draw_stair_detail_sheet,
)
from exporters.dxf_construction_set import (  # noqa: F401
    build_full_construction_dxf_doc,
    export_full_construction_dxf_bundle,
    export_full_construction_dxf_bytes,
)
from exporters.dxf_shop_drawings import (  # noqa: F401
    build_beam_column_detail_sheet_dxf_bytes,
    draw_continuous_column_stack_dxf,
)
from exporters.dxf_sheets import (  # noqa: F401
    _build_basement_sheet_dxf_bytes,
    _build_story_sheet_dxf_bytes,
    _build_transfer_beam_sheet_dxf_bytes,
    _draw_bbs_detail_table_dxf,
    _draw_general_notes_dxf,
    _draw_ground_tie_beam_plan_dxf,
    _draw_slab_rebar_plan_dxf,
    _draw_story_framing_plan_dxf,
    _draw_title_block_dxf,
)


def export_per_story_dxf_sheets_map(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    paper_size: str = "A3",
) -> Dict[str, bytes]:
    """Xuất từ điển các tờ bản vẽ DXF tách riêng từng tầng: KC-01 (tổng thể), KC-02..KC-0N (từng tầng) và KC-HAM (nếu bật hầm)."""
    info.ensure_story_layouts()
    sheets: Dict[str, bytes] = {
        "KC-01_TongThe_ChiTiet.dxf": export_sketches_to_dxf_bytes(
            info, results, boq_settings=boq_settings, include_per_story_sheets=False, paper_size=paper_size
        )
    }
    for idx in range(len(info.stories)):
        code = f'KC-{idx + 2:02d}'
        lvl_slug = _cad_text(get_story_slab_level_name(info.stories, idx)).replace(' ', '_')
        sheets[f"{code}_{lvl_slug}.dxf"] = _build_story_sheet_dxf_bytes(
            info, results, story_index=idx, sheet_code=code, paper_size=paper_size
        )
    if getattr(info, "basement", None) is not None and info.basement.enabled:
        sheets["KC-HAM_TangHam_TuongChan.dxf"] = _build_basement_sheet_dxf_bytes(
            info, results, sheet_code="KC-HAM", paper_size=paper_size
        )
    sheets["KC-DM_ChiTiet_Dam_Cot.dxf"] = build_beam_column_detail_sheet_dxf_bytes(
        info, results, boq_settings=boq_settings, sheet_code="KC-DM", paper_size=paper_size
    )
    if any(bool(getattr(pc, "enabled", True)) for pc in (getattr(info, "planted_columns", None) or [])):
        sheets["KC-DC_DamChuyen_CotCay.dxf"] = _build_transfer_beam_sheet_dxf_bytes(
            info, results, sheet_code="KC-DC", paper_size=paper_size
        )
    return sheets


def export_sketches_to_dxf_bytes(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[Any] = None,
    include_per_story_sheets: bool = True,
    paper_size: str = "A3",
) -> bytes:
    """Xuất trọn bộ bản vẽ triển khai kết cấu (KC-01 tổng hợp + KC-02..KC-0N tách từng tầng + KC-BBS chi tiết) sang .dxf."""
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    _setup_layers(doc)
    msp = doc.modelspace()

    col_sample = (
        max(results.column_results, key=lambda x: x.get("As_total_prov_mm2", 0.0))
        if results.column_results
        else {"col_id": "C-DIEN-HINH", "b_mm": 200, "h_mm": 300, "height_m": 3.4, "rebar_count": 4, "rebar_diam_mm": 16, "stirrup_label": "D8a100/200"}
    )
    beam_sample = (
        max(results.beam_results, key=lambda x: x["top_left"].get("As_prov_mm2", 0.0))
        if results.beam_results
        else {
            "beam_id": "D-DIEN-HINH",
            "b_mm": 200,
            "h_mm": 400,
            "span_m": 4.5,
            "top_left": {"main_count": 2, "main_diam_mm": 18, "add_count": 1, "add_diam_mm": 16},
            "bot_mid": {"main_count": 2, "main_diam_mm": 18, "add_count": 1, "add_diam_mm": 16},
            "top_right": {"main_count": 2, "main_diam_mm": 18, "add_count": 1, "add_diam_mm": 16},
            "shear": {"label": "D8a150/200"},
        }
    )

    # 1. Mặt bằng lưới trục chuẩn, định vị cột, dầm 2 nét, DP, ban công, ô thang & Dim 45°
    right_x, y_min_plan, y_max_plan = _draw_grid_plan(msp, info, int(col_sample["b_mm"]), int(col_sample["h_mm"]))

    # 2. Mặt cắt dọc Dầm liên tục nhiều nhịp (ưu tiên tuyến nhiều nhịp nhất, nếu không có vẽ dầm điển hình)
    beam_lines = group_beam_lines(info, results.beam_results) if results.beam_results else []
    cont_lines = [ln for ln in beam_lines if ln["is_continuous"]]
    if cont_lines:
        chosen_line = max(cont_lines, key=lambda ln: (ln["n_spans"], ln["total_length_m"]))
        line_spans = chosen_line["spans"]
        elev_title = f"2. MAT CAT DOC DAM LIEN TUC ({chosen_line['n_spans']} NHIP) - {chosen_line['axis_name']} ({chosen_line['story_name']})"
    else:
        line_spans = [beam_sample]
        elev_title = f"2. MAT CAT DOC DAM DON DIEN HINH - {beam_sample['beam_id']}"

    elev_y = max(7200.0, y_max_plan - 2400.0)
    elev_right_x = _draw_beam_elevation_dxf(msp, ox=right_x, oy=elev_y, line_spans=line_spans, title=elev_title)

    # 3. 3 Mặt cắt ngang Dầm (Gối biên / Giữa nhịp / Gối giữa hoặc Gối phải)
    stir_b = _cad_text(str(beam_sample["shear"]["label"]))
    sec_y = elev_y - 3800.0
    _draw_beam_section_dxf(
        msp, ox=right_x, oy=sec_y,
        title=f"MC 1-1 GOI TRAI {beam_sample['beam_id']}",
        b_mm=int(beam_sample["b_mm"]), h_mm=int(beam_sample["h_mm"]),
        top_n=int(beam_sample["top_left"]["main_count"]), top_d=int(beam_sample["top_left"]["main_diam_mm"]),
        top_add_n=int(beam_sample["top_left"]["add_count"]), top_add_d=int(beam_sample["top_left"]["add_diam_mm"]),
        bot_n=int(beam_sample["bot_mid"]["main_count"]), bot_d=int(beam_sample["bot_mid"]["main_diam_mm"]),
        bot_add_n=0, bot_add_d=0, stirrup_label=stir_b,
    )
    _draw_beam_section_dxf(
        msp, ox=right_x + 2100.0, oy=sec_y,
        title=f"MC 2-2 GIUA NHIP {beam_sample['beam_id']}",
        b_mm=int(beam_sample["b_mm"]), h_mm=int(beam_sample["h_mm"]),
        top_n=int(beam_sample["top_left"]["main_count"]), top_d=int(beam_sample["top_left"]["main_diam_mm"]),
        top_add_n=0, top_add_d=0,
        bot_n=int(beam_sample["bot_mid"]["main_count"]), bot_d=int(beam_sample["bot_mid"]["main_diam_mm"]),
        bot_add_n=int(beam_sample["bot_mid"]["add_count"]), bot_add_d=int(beam_sample["bot_mid"]["add_diam_mm"]),
        stirrup_label=stir_b,
    )
    tr_z = beam_sample.get("top_right", beam_sample["top_left"])
    _draw_beam_section_dxf(
        msp, ox=right_x + 4200.0, oy=sec_y,
        title=f"MC 3-3 GOI PHAI {beam_sample['beam_id']}",
        b_mm=int(beam_sample["b_mm"]), h_mm=int(beam_sample["h_mm"]),
        top_n=int(tr_z["main_count"]), top_d=int(tr_z["main_diam_mm"]),
        top_add_n=int(tr_z["add_count"]), top_add_d=int(tr_z["add_diam_mm"]),
        bot_n=int(beam_sample["bot_mid"]["main_count"]), bot_d=int(beam_sample["bot_mid"]["main_diam_mm"]),
        bot_add_n=0, bot_add_d=0, stirrup_label=stir_b,
    )

    # 4. Mặt cắt ngang + đứng Cột điển hình
    col_y = sec_y - 3400.0
    _draw_column_elevation_and_section_dxf(msp, ox=right_x, oy=col_y, col=col_sample)

    # 1B & 1C. Mặt bằng Tầng 1 (Giằng móng / Đà kiềng ±0.000) & Mặt bằng Thép Sàn điển hình đặt dưới Mặt bằng Lưới trục
    dk_b_eff, dk_h_eff = get_effective_tie_beam_dims(info)
    dk_en_eff = bool(getattr(info.soil, "tie_beam_enabled", True))
    plan_span_y = max(4000.0, info.grid.total_length_m * 1000.0)
    dk_plan_y = y_min_plan - plan_span_y - 2400.0
    dk_right_x, dk_bot_y = _draw_ground_tie_beam_plan_dxf(msp, ox=0.0, oy=dk_plan_y, info=info, results=results)
    slab_right_x, slab_bot_y = _draw_slab_rebar_plan_dxf(msp, ox=dk_right_x + 1600.0, oy=dk_plan_y, info=info, results=results)

    # 5. Mặt bằng + Mặt cắt đứng Móng điển hình (gồm cả đầu Giằng móng / Đà kiềng tại cốt ±0.000)
    fnd_right_x = right_x + 6800.0
    if results.foundation_results:
        f_sample = max(results.foundation_results, key=lambda x: float(x.get("N_design_kN", 0.0)))
        _sub_r_sk = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False}
        _is_bm_sk = bool(_sub_r_sk.get("is_basement", False))
        _nk_h_sk_mm = (
            float(_sub_r_sk.get("height_m", 2.4) or 2.4) * 1000.0
            if _is_bm_sk
            else float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 1.0) * 1000.0
        )
        _draw_foundation_plan_and_section_dxf(
            msp,
            ox=right_x + 3600.0,
            oy=col_y - 100.0,
            found=f_sample,
            neck_h_mm=_nk_h_sk_mm,
            tie_beam_b_mm=dk_b_eff,
            tie_beam_h_mm=dk_h_eff,
            tie_beam_enabled=dk_en_eff,
            is_basement=_is_bm_sk,
            plinth_label_cad="DAM NAP HAM / DA KIENG" if _is_bm_sk else "GIANG MONG / DA KIENG",
        )
        fnd_right_x = right_x + 3600.0 + float(f_sample["L_m"]) * 2000.0 + 1600.0

    # 6. Mặt cắt dọc Cầu thang bộ 2 vế (nếu đã thiết kế)
    stair_y = col_y - 3600.0
    if results.stair_results:
        _draw_stair_section_dxf(msp, ox=right_x, oy=stair_y, stair=results.stair_results[0])
    ev_aux = next((x for x in (results.aux_results or []) if x.get('kind') == 'elevator'), None)
    if ev_aux is not None:
        ev_ox = right_x + 4200.0
        ev_oy = stair_y
        pw_d = float(ev_aux.get('pit_wall_mm', 200))
        pb_d = float(ev_aux.get('pit_slab_mm', 250))
        ew_d = float(ev_aux.get('shaft_w_m', 1.6)) * 1000.0
        ep_d = float(ev_aux.get('pit_depth_m', 1.4)) * 1000.0
        _add_rect(msp, ev_ox, ev_oy, ev_ox + ew_d + 2 * pw_d, ev_oy + ep_d + pb_d, "CONCRETE")
        _add_rect(msp, ev_ox + pw_d, ev_oy + pb_d, ev_ox + pw_d + ew_d, ev_oy + pb_d + ep_d, "STAIR")
        msp.add_line((ev_ox + 60.0, ev_oy + 60.0), (ev_ox + ew_d + 2 * pw_d - 60.0, ev_oy + 60.0), dxfattribs={"layer": "REBAR"})
        msp.add_line((ev_ox + 60.0, ev_oy + pb_d - 50.0), (ev_ox + ew_d + 2 * pw_d - 60.0, ev_oy + pb_d - 50.0), dxfattribs={"layer": "REBAR_EXTRA"})
        _add_label(msp, f"CHI TIET HO PIT THANG MAY {ev_aux['capacity_kg']}KG (-{ev_aux['pit_depth_m']}M)", ev_ox + 0.5 * (ew_d + 2 * pw_d), ev_oy - 320.0, height=130.0, layer="TITLE")
        _add_label(msp, f"DAY: {ev_aux['pit_slab_rebar_label']} | VACH: {ev_aux['pit_wall_rebar_label']} | DAM DINH: {ev_aux['overhead_beam_size']} ({ev_aux['overhead_beam_bot']})", ev_ox + 0.5 * (ew_d + 2 * pw_d), ev_oy - 560.0, height=95.0, layer="TEXT")

    # 7. Bảng Tổng hợp Cốt thép BBS & Cắt thép 11.7m
    bbs_x = max(right_x + 6500.0, elev_right_x - 6600.0, slab_right_x + 1200.0)
    bbs_bot_y = _draw_bbs_summary_table_dxf(msp, ox=bbs_x, oy=sec_y + 1100.0, info=info, results=results, boq_settings=boq_settings)

    # 7B. Ghi chú kỹ thuật thi công chung (TCVN 5574:2018 & TCVN 4453:1995)
    notes_y = min(stair_y - 1200.0, bbs_bot_y - 600.0)
    notes_bot_y = _draw_general_notes_dxf(msp, ox=bbs_x, oy=notes_y, info=info)

    # 8. Khung bản vẽ tổng thể (Tờ KC-01) & Khung tên chuẩn công ty
    frame_x_min = -2900.0
    frame_x_max = max(elev_right_x + 1600.0, fnd_right_x + 1200.0, bbs_x + 8200.0, slab_right_x + 1600.0)
    frame_y_min = min(y_min_plan - 1200.0, dk_bot_y - 1200.0, slab_bot_y - 1200.0, stair_y - 2800.0, notes_bot_y - 2600.0)
    frame_y_max = max(y_max_plan + 1000.0, elev_y + 2600.0)
    _draw_title_block_dxf(
        msp,
        frame_x_min,
        frame_y_min,
        frame_x_max,
        frame_y_max,
        info,
        sheet_code="KC-01",
        sheet_title="TOAN BO KET CAU",
        paper_size=paper_size,
        scale_label="1:50" if str(paper_size).upper() == "A2" else "1:75",
    )

    # 9. P1.1: Tách tờ chuyên nghiệp theo từng tầng (KC-02 -> KC-0N: Mặt bằng Kết cấu + Mặt bằng Thép sàn riêng từng tầng)
    if include_per_story_sheets and info.stories:
        sheet_gap_x = 2400.0
        sheet_span_y = max(5500.0, info.grid.total_length_m * 1000.0)
        row_y = frame_y_min - sheet_span_y - 5200.0
        cur_sheet_x = 0.0
        row_lowest_y = row_y
        for s_idx in range(len(info.stories)):
            slab_lvl_i = get_story_slab_level_name(info.stories, s_idx)
            sh_code = f'KC-{s_idx + 2:02d}'
            st_i = info.stories[s_idx]
            fr_rx, fr_by = _draw_story_framing_plan_dxf(msp, ox=cur_sheet_x, oy=row_y, info=info, story_index=s_idx)
            sl_rx, sl_by = _draw_slab_rebar_plan_dxf(
                msp,
                ox=fr_rx + 1800.0,
                oy=row_y,
                info=info,
                results=results,
                story_index=s_idx,
                title_override=f"MAT BANG COT THEP SAN {slab_lvl_i.upper()}",
            )
            sh_x0 = cur_sheet_x - 2000.0
            sh_x1 = sl_rx + 1200.0
            sh_y0 = min(fr_by, sl_by) - 2500.0
            sh_y1 = row_y + info.grid.total_length_m * 1000.0 + max(0.0, float(st_i.rear_cantilever_m)) * 1000.0 + 2100.0
            _draw_title_block_dxf(
                msp,
                sh_x0,
                sh_y0,
                sh_x1,
                sh_y1,
                info,
                sheet_code=sh_code,
                sheet_title=f"KET CAU & THEP SAN {slab_lvl_i.upper()}",
                paper_size=paper_size,
                scale_label="1:50" if str(paper_size).upper() == "A2" else "1:75",
            )
            cur_sheet_x = sh_x1 + sheet_gap_x + 2000.0
            row_lowest_y = min(row_lowest_y, sh_y0)

        # Tờ KC-BBS: Bảng Thống kê Số hiệu thép chi tiết (SH1..SHn) sẵn sàng in ấn
        bbs_items_all = (
            generate_project_bbs_items(
                info,
                results,
                tie_beam_b_mm=int(boq_settings.tie_beam_b_mm),
                tie_beam_h_mm=int(boq_settings.tie_beam_h_mm),
                tie_beam_d_mm=int(boq_settings.tie_beam_rebar_diam_mm),
            )
            if boq_settings is not None
            else generate_project_bbs_items(info, results)
        )
        if bbs_items_all:
            bbs_ox = 0.0
            bbs_top_y = row_lowest_y - 2600.0
            bbs_rx, bbs_det_by = _draw_bbs_detail_table_dxf(msp, ox=bbs_ox, oy=bbs_top_y, bbs_items=bbs_items_all, max_rows=36)
            sum_by = _draw_bbs_summary_table_dxf(msp, ox=bbs_rx + 1200.0, oy=bbs_top_y, info=info, results=results, boq_settings=boq_settings)
            _draw_title_block_dxf(
                msp,
                bbs_ox - 1200.0,
                min(bbs_det_by, sum_by) - 2600.0,
                bbs_rx + 8400.0,
                bbs_top_y + 1200.0,
                info,
                sheet_code="KC-BBS",
                sheet_title="THONG KE SO HIEU COT THEP CHI TIET (BBS)",
                paper_size=paper_size,
                scale_label="NTS",
            )

    str_buf = io.StringIO()
    doc.write(str_buf)
    return str_buf.getvalue().encode("utf-8")
