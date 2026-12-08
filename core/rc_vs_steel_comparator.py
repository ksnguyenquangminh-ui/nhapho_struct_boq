"""So sánh nhanh Phương án Nhà phố BTCT vs Nhà phố Khung thép + Sàn Deck trên cùng lô đất.

Đồng bộ 100% tải trọng TCVN 2737:2023, phản lực xuống móng Rz, tiến độ thi công phần thô
và tổng chi phí từ kho đơn giá dùng chung (`core/boq/unit_price_store.py`) qua `core/unified_result_summary.py`.
Tầng core/ thuần Python — không phụ thuộc Streamlit.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from core.analysis.building_analysis import analyze_full_building
from core.boq.boq_aggregator import aggregate_project_boq
from core.boq.unit_price_store import load_saved_unit_price_book
from core.steel.steel_modal_and_optimizer import (
    optimize_townhouse_sections,
    run_townhouse_modal_analysis,
)
from core.steel.steel_qa_qc import evaluate_townhouse_steel_qa_qc
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.townhouse_design import run_steel_townhouse_design
from core.steel.townhouse_fem import run_steel_townhouse_fem
from core.unified_result_summary import (
    UnifiedBranchSummary,
    build_branch_comparison_table,
    summarize_branch_results,
)
from models.project_model import ProjectInfo, StoryConfig
from models.result_model import ProjectResults


@dataclass
class QuickCompareInput:
    """Thông số lô đất & quy mô chung để đặt 2 phương án BTCT và Khung thép lên cùng mặt bằng so sánh."""

    project_name: str = "So sánh BTCT vs Khung thép"
    location: str = "TP. Hồ Chí Minh"
    width_x_m: float = 5.0
    length_y_m: float = 13.5
    num_stories: int = 4
    story_h1_m: float = 3.8
    story_htyp_m: float = 3.4
    balcony_front_m: float = 1.2
    wind_zone: str = "II"
    terrain_category: str = "C"
    foundation_type: str = "Móng cọc ép"
    soil_R0_kPa: float = 120.0
    pile_capacity_kN: float = 380.0
    vat_pct: float = 8.0


def estimate_structure_schedule_days(
    branch_code: str,
    num_stories: int,
    footprint_area_m2: float,
    foundation_type: str,
) -> Dict[str, Any]:
    """Ước tính tiến độ thi công phần kết cấu thô (ngày) theo thực tiễn nhà phố Việt Nam."""
    n_st = max(2, min(7, int(num_stories)))
    area_factor = max(0.85, min(1.35, math.sqrt(max(footprint_area_m2, 30.0) / 70.0)))
    is_pile = "cọc" in str(foundation_type or "").lower()

    if branch_code == "btct":
        fnd_days = int(round((18 if is_pile else 13) * area_factor))
        body_days = int(round(n_st * 15.0 * area_factor))
        curing_finish_days = 7
        total_days = fnd_days + body_days + curing_finish_days
        note = "Đổ BT toàn khối tại chỗ (ván khuôn + cốt thép + bảo dưỡng tách từng sàn ~15 ngày/tầng)."
    else:
        # Khung thép gia công song song trong xưởng trong thời gian thi công móng
        fnd_days = int(round((15 if is_pile else 11) * area_factor))
        erect_days = int(round(n_st * 3.0 * area_factor))
        deck_days = int(round(n_st * 4.0 * area_factor))
        curing_finish_days = 4
        total_days = fnd_days + erect_days + deck_days + curing_finish_days
        body_days = erect_days + deck_days
        note = "Gia công khung thép tại nhà máy song song làm móng; lắp dựng + đổ sàn Deck liên hợp ~7 ngày/tầng."

    return {
        "foundation_days": fnd_days,
        "superstructure_days": body_days,
        "curing_prep_days": curing_finish_days,
        "total_days": total_days,
        "total_months": round(total_days / 30.0, 2),
        "note": note,
    }


def _build_matched_lot_projects(inp: QuickCompareInput) -> tuple[ProjectInfo, ProjectInfo]:
    """Khởi tạo 2 đối tượng ProjectInfo (BTCT & Khung thép) khớp đúng lô đất, số tầng, gió và móng."""
    wx = max(3.5, min(12.0, float(inp.width_x_m)))
    ly = max(7.0, min(28.0, float(inp.length_y_m)))
    n_st = max(2, min(6, int(inp.num_stories)))
    h1 = max(2.8, min(5.0, float(inp.story_h1_m)))
    ht = max(2.7, min(4.2, float(inp.story_htyp_m)))
    bal = max(0.0, min(1.8, float(inp.balcony_front_m)))

    n_bx = 1 if wx <= 7.0 else 2
    n_by = max(2, min(5, int(round(ly / 4.5))))
    x_spans = [round(wx / n_bx, 3)] * n_bx
    y_spans = [round(ly / n_by, 3)] * n_by

    # 1. Phương án Nhà phố BTCT
    p_rc = ProjectInfo(
        project_name=f"{inp.project_name} [BTCT]",
        location=inp.location,
        wind_zone=inp.wind_zone,
        terrain_category=inp.terrain_category,
    )
    p_rc.grid.x_spans_m = list(x_spans)
    p_rc.grid.y_spans_m = list(y_spans)
    if not isinstance(getattr(type(p_rc.grid), "x_labels", None), property):
        p_rc.grid.x_labels = [str(i + 1) for i in range(n_bx + 1)]
    if not isinstance(getattr(type(p_rc.grid), "y_labels", None), property):
        p_rc.grid.y_labels = [chr(ord("A") + i) for i in range(n_by + 1)]

    rc_stories: List[StoryConfig] = []
    for idx in range(n_st):
        is_roof = idx == (n_st - 1)
        st_name = "Tầng Mái" if is_roof else f"Tầng {idx + 1}"
        rc_stories.append(
            StoryConfig(
                name=st_name,
                height_m=h1 if idx == 0 else ht,
                usage="E_MAI_SAN_THUONG" if is_roof else "A1_PHONG_O",
                is_roof=is_roof,
                front_cantilever_m=bal if idx >= 1 else 0.0,
            )
        )
    p_rc.stories = rc_stories
    p_rc.soil.foundation_type = inp.foundation_type
    p_rc.soil.soil_bearing_R0_kPa = float(inp.soil_R0_kPa)
    p_rc.soil.quick_R0_kPa = float(inp.soil_R0_kPa)
    p_rc.soil.pile_capacity_kN = float(inp.pile_capacity_kN)
    p_rc.soil.quick_pile_capacity_kN = float(inp.pile_capacity_kN)
    p_rc.ensure_story_layouts(force_reset=True)

    # 2. Phương án Nhà phố Khung thép + Sàn Deck
    p_st = ProjectInfo(
        project_name=f"{inp.project_name} [Khung thép]",
        location=inp.location,
        wind_zone=inp.wind_zone,
        terrain_category=inp.terrain_category,
    )
    sc = p_st.steel_townhouse
    sc.num_stories = n_st
    sc.story_h1_m = h1
    sc.story_htyp_m = ht
    sc.width_x_m = round(wx, 2)
    sc.num_bays_x = n_bx
    sc.num_bays_y = n_by
    sc.bay_y_m = round(ly / n_by, 3)
    sc.balcony_front_m = bal
    sc.foundation_type = inp.foundation_type
    sc.soil_R0_kPa = float(inp.soil_R0_kPa)
    sc.pile_capacity_kN = float(inp.pile_capacity_kN)
    sc.include_foundation_in_boq = True
    return p_rc, p_st


def compare_btct_vs_steel_townhouse(
    inp: QuickCompareInput,
    price_book: Optional[Dict[str, Dict[str, Any]]] = None,
    store_path: Optional[str] = None,
    auto_optimize_steel: bool = True,
) -> Dict[str, Any]:
    """Chạy phân tích nhanh & so sánh song song BTCT vs Nhà phố Khung thép trên cùng lô đất."""
    active_book = price_book
    if active_book is None:
        active_book, _ = load_saved_unit_price_book(store_path=store_path)

    p_rc, p_st = _build_matched_lot_projects(inp)

    # --- Nhánh 1: Nhà phố BTCT ---
    rc_fem = analyze_full_building(p_rc, include_wind=True)
    rc_res = ProjectResults()
    rc_boq = aggregate_project_boq(p_rc, rc_res)
    sum_rc: UnifiedBranchSummary = summarize_branch_results(
        "btct",
        p_rc,
        full_res=rc_fem,
        results=rc_res,
        boq_report=rc_boq,
        vat_pct=inp.vat_pct,
        price_book=active_book,
    )

    # --- Nhánh 2: Nhà phố Khung thép + Sàn Deck ---
    st_fem = run_steel_townhouse_fem(p_st, p_st.steel_townhouse)
    st_des = run_steel_townhouse_design(p_st, fem_result=st_fem, cfg=p_st.steel_townhouse)
    steel_auto_optimized = False
    if auto_optimize_steel and not bool(st_des.get("overall_ok", False)):
        opt = optimize_townhouse_sections(p_st, fem=st_fem, design=st_des)
        if opt.get("found_passing"):
            for fld in ("col_profile", "main_beam_profile", "tie_beam_profile", "sec_beam_profile"):
                if fld in opt and opt[fld]:
                    setattr(p_st.steel_townhouse, fld, opt[fld])
            st_fem = run_steel_townhouse_fem(p_st, p_st.steel_townhouse)
            st_des = run_steel_townhouse_design(p_st, fem_result=st_fem, cfg=p_st.steel_townhouse)
            steel_auto_optimized = True
    st_cb = build_steel_townhouse_connections_and_boq(p_st, fem_result=st_fem, design_result=st_des)
    st_mod = run_townhouse_modal_analysis(p_st, fem=st_fem)
    st_qa = evaluate_townhouse_steel_qa_qc(
        p_st, st_fem, {"equilibrium_ok": True}, st_des, st_cb, st_mod, {"plates": []}
    )
    sum_st: UnifiedBranchSummary = summarize_branch_results(
        "steel_townhouse",
        p_st,
        fem=st_fem,
        design=st_des,
        conn_boq=st_cb,
        qa_result=st_qa,
        vat_pct=inp.vat_pct,
        price_book=active_book,
    )

    footprint = round(float(inp.width_x_m) * float(inp.length_y_m), 1)
    sched_rc = estimate_structure_schedule_days("btct", inp.num_stories, footprint, inp.foundation_type)
    sched_st = estimate_structure_schedule_days("steel_townhouse", inp.num_stories, footprint, inp.foundation_type)

    rz_rc = max(sum_rc.total_base_Rz_kN, 1.0)
    rz_diff_kN = round(sum_rc.total_base_Rz_kN - sum_st.total_base_Rz_kN, 1)
    rz_reduction_pct = round((rz_diff_kN / rz_rc) * 100.0, 1)

    days_saved = int(sched_rc["total_days"] - sched_st["total_days"])
    sched_saving_pct = round((days_saved / max(sched_rc["total_days"], 1)) * 100.0, 1)

    cost_rc = max(sum_rc.cost_grand_total_vnd, 1)
    cost_diff_vnd = int(sum_st.cost_grand_total_vnd - sum_rc.cost_grand_total_vnd)
    cost_diff_pct = round((cost_diff_vnd / cost_rc) * 100.0, 1)

    # Bảng so sánh chi tiết bổ sung cột tiến độ
    base_rows = build_branch_comparison_table([sum_rc, sum_st])
    base_rows[0]["Tiến độ phần thô (ngày)"] = sched_rc["total_days"]
    base_rows[1]["Tiến độ phần thô (ngày)"] = sched_st["total_days"]

    # Nhận xét kỹ thuật thực chiến cho kỹ sư / chủ đầu tư
    recommendations: List[str] = []
    if rz_reduction_pct >= 15.0:
        recommendations.append(
            f"Tải xuống móng Rz của Nhà phố Khung thép nhẹ hơn BTCT khoảng {rz_reduction_pct:.1f}% "
            f"({sum_st.total_base_Rz_kN:,.1f} vs {sum_rc.total_base_Rz_kN:,.1f} kN) — lợi thế rõ trên nền đất yếu hoặc cải tạo nâng tầng."
        )
    else:
        recommendations.append(
            f"Tổng tải xuống móng Rz: BTCT = {sum_rc.total_base_Rz_kN:,.1f} kN • Khung thép = {sum_st.total_base_Rz_kN:,.1f} kN "
            f"(chênh {rz_reduction_pct:+.1f}%)."
        )
    recommendations.append(
        f"Tiến độ phần thô: Khung thép dự kiến nhanh hơn {days_saved} ngày ({sched_saving_pct:.1f}%, "
        f"{sched_st['total_days']} ngày vs {sched_rc['total_days']} ngày) nhờ gia công nhà máy song song thi công móng."
    )
    if cost_diff_vnd > 0:
        recommendations.append(
            f"Chi phí phần kết cấu thô (đã gồm VAT {inp.vat_pct:.0f}%): BTCT tối ưu vốn đầu tư hơn "
            f"{abs(cost_diff_vnd) / 1e6:,.1f} triệu VNĐ ({abs(cost_diff_pct):.1f}%). "
            "Khung thép phù hợp khi ưu tiên rút ngắn thời gian khai thác kinh doanh hoặc giảm tải móng."
        )
    else:
        recommendations.append(
            f"Chi phí phần kết cấu thô (đã gồm VAT {inp.vat_pct:.0f}%): Khung thép cạnh tranh hơn "
            f"{abs(cost_diff_vnd) / 1e6:,.1f} triệu VNĐ ({abs(cost_diff_pct):.1f}%) đồng thời rút ngắn tiến độ."
        )

    return {
        "input": asdict(inp),
        "btct": sum_rc,
        "steel_townhouse": sum_st,
        "schedule": {"btct": sched_rc, "steel_townhouse": sched_st},
        "deltas": {
            "rz_diff_kN": rz_diff_kN,
            "rz_reduction_pct": rz_reduction_pct,
            "days_saved": days_saved,
            "schedule_saving_pct": sched_saving_pct,
            "cost_diff_vnd": cost_diff_vnd,
            "cost_diff_million_vnd": round(cost_diff_vnd / 1_000_000.0, 2),
            "cost_diff_pct": cost_diff_pct,
        },
        "comparison_rows": base_rows,
        "recommendations": recommendations,
        "steel_auto_optimized": steel_auto_optimized,
    }
