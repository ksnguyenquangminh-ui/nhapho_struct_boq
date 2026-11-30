"""Tổng hợp bảng BOQ toàn công trình theo hạng mục, theo tầng và tính chỉ số định mức m2 sàn."""

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List

from config.rebar_catalog import REBAR_CATALOG
from core.boq import BOQLineItem, BOQSettings
from core.boq.concrete_boq import calc_concrete_boq
from core.boq.earthwork_boq import calc_earthwork_boq
from core.boq.formwork_boq import calc_formwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from models.project_model import ProjectInfo
from models.result_model import BOQSummary, ProjectResults


@dataclass
class BOQReport:
    earthwork_items: List[BOQLineItem] = field(default_factory=list)
    concrete_items: List[BOQLineItem] = field(default_factory=list)
    rebar_items: List[BOQLineItem] = field(default_factory=list)
    formwork_items: List[BOQLineItem] = field(default_factory=list)
    rebar_by_diameter_kg: Dict[str, float] = field(default_factory=dict)
    rebar_diameter_table: List[Dict[str, Any]] = field(default_factory=list)
    story_summary_table: List[Dict[str, Any]] = field(default_factory=list)
    earthwork_summary: Dict[str, float] = field(default_factory=dict)
    kpi: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def aggregate_project_boq(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings | None = None,
) -> BOQReport:
    """Chạy đồng bộ 4 module BOQ, cập nhật results.boq_summary và trả về báo cáo đầy đủ."""
    cfg = settings or BOQSettings()

    # 1. Tính Bê tông trước để lấy thể tích bê tông ngầm cho công tác đắp đất hoàn trả
    concrete_items, submerged_conc_m3 = calc_concrete_boq(info, results, cfg)
    earthwork_items, earth_sum = calc_earthwork_boq(info, results, cfg, submerged_conc_m3)
    formwork_items = calc_formwork_boq(info, results, cfg)
    rebar_items, rebar_by_diam = calc_rebar_boq(info, results, cfg)

    tot_conc_net = round(sum(x.net_qty for x in concrete_items), 2)
    tot_conc_gross = round(sum(x.gross_qty for x in concrete_items), 2)
    tot_fw_net = round(sum(x.net_qty for x in formwork_items), 2)
    tot_fw_gross = round(sum(x.gross_qty for x in formwork_items), 2)
    tot_rebar_net = round(sum(x.net_qty for x in rebar_items), 1)
    tot_rebar_gross = round(sum(rebar_by_diam.values()), 1)

    # 2. Bảng thống kê cốt thép theo từng đường kính + số cây thương mại 11.7m (cho thép >= Ø10)
    diam_table: List[Dict[str, Any]] = []
    for lbl, kg_gross in rebar_by_diam.items():
        d_mm = int(lbl.replace("Ø", ""))
        unit_w = REBAR_CATALOG[d_mm].weight_kg_per_m
        total_m = round(kg_gross / unit_w, 1)
        bars_11_7 = f"{int(math.ceil(total_m / 11.7 - 1e-9))} cây" if d_mm >= 10 else "Thép cuộn"
        pct = round((kg_gross / tot_rebar_gross * 100.0), 1) if tot_rebar_gross > 0 else 0.0
        diam_table.append(
            {
                "Đường kính": lbl,
                "Loại thép": "Thép cuộn" if d_mm <= 8 else "Thép cây (11.7m)",
                "Trọng lượng riêng (kg/m)": unit_w,
                "Tổng chiều dài (m)": total_m,
                "Quy đổi đặt hàng": bars_11_7,
                "Khối lượng tổng (kg)": kg_gross,
                "Tỷ trọng (%)": pct,
            }
        )

    # 3. Tổng hợp theo từng tầng / giai đoạn thi công
    ordered_levels = ["Phần Móng"] + [s.name for s in info.stories] + ["Tầng Mái", "Cầu thang & Phụ"]
    for _it in (*concrete_items, *rebar_items, *formwork_items):
        if _it.story_name and _it.story_name not in ordered_levels:
            ordered_levels.append(_it.story_name)
    story_table: List[Dict[str, Any]] = []
    for lvl in ordered_levels:
        c_lvl = round(sum(x.gross_qty for x in concrete_items if x.story_name == lvl), 2)
        r_lvl = round(sum(x.gross_qty for x in rebar_items if x.story_name == lvl), 1)
        f_lvl = round(sum(x.gross_qty for x in formwork_items if x.story_name == lvl), 2)
        if c_lvl > 0 or r_lvl > 0 or f_lvl > 0:
            ratio_kg_m3 = round(r_lvl / c_lvl, 1) if c_lvl > 0 else 0.0
            story_table.append(
                {
                    "Hạng mục / Tầng": lvl,
                    "Bê tông (m³)": c_lvl,
                    "Cốt thép (kg)": r_lvl,
                    "Ván khuôn (m²)": f_lvl,
                    "Hàm lượng thép (kg/m³ BT)": ratio_kg_m3,
                }
            )

    # 4. Chỉ số định mức kinh tế - kỹ thuật trên m² sàn xây dựng
    total_floor_m2 = max(1.0, info.total_floor_area_m2)
    kpi = {
        "total_floor_area_m2": total_floor_m2,
        "total_excavation_m3": earth_sum["total_excavation_m3"],
        "total_lean_concrete_m3": earth_sum["total_lean_concrete_gross_m3"],
        "total_concrete_net_m3": tot_conc_net,
        "total_concrete_gross_m3": tot_conc_gross,
        "total_rebar_net_kg": tot_rebar_net,
        "total_rebar_gross_kg": tot_rebar_gross,
        "total_formwork_net_m2": tot_fw_net,
        "total_formwork_gross_m2": tot_fw_gross,
        "total_pile_length_m": earth_sum["total_pile_length_m"],
        "concrete_m3_per_m2": round(tot_conc_gross / total_floor_m2, 3),
        "rebar_kg_per_m2": round(tot_rebar_gross / total_floor_m2, 1),
        "formwork_m2_per_m2": round(tot_fw_gross / total_floor_m2, 2),
        "rebar_kg_per_m3_conc": round(tot_rebar_gross / tot_conc_gross, 1) if tot_conc_gross > 0 else 0.0,
    }

    # 5. Lưu tóm tắt vào ProjectResults để đồng bộ lưu file JSON
    results.boq_summary = BOQSummary(
        total_earthwork_m3=earth_sum["total_excavation_m3"],
        total_lean_concrete_m3=earth_sum["total_lean_concrete_gross_m3"],
        total_concrete_m3=tot_conc_gross,
        total_formwork_m2=tot_fw_gross,
        total_rebar_kg=tot_rebar_gross,
        rebar_by_diameter_kg=rebar_by_diam,
    )

    return BOQReport(
        earthwork_items=earthwork_items,
        concrete_items=concrete_items,
        rebar_items=rebar_items,
        formwork_items=formwork_items,
        rebar_by_diameter_kg=rebar_by_diam,
        rebar_diameter_table=diam_table,
        story_summary_table=story_table,
        earthwork_summary=earth_sum,
        kpi=kpi,
    )