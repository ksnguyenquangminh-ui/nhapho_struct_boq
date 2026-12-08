"""Chuẩn hóa bảng chỉ số KPI cơ học, khối lượng & dự toán thống nhất cho cả 3 nhánh:
- Nhà phố BTCT (`btct`)
- Khung thép tiền chế Zamil (`steel_zamil`)
- Nhà phố Khung thép + Sàn Deck (`steel_townhouse`)

Tầng core/ thuần Python — không phụ thuộc Streamlit.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from core.boq.bbs_cost_sync import calc_structural_cost_estimate, get_default_unit_prices
from core.steel.steel_cost_estimate import build_steel_cost_estimate
from models.project_model import ProjectInfo

BRANCH_LABELS: Dict[str, str] = {
    "btct": "Nhà phố BTCT",
    "steel_zamil": "Khung thép tiền chế Zamil",
    "steel_townhouse": "Nhà phố Khung thép + Sàn Deck",
}


def _to_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _pick_float(obj: Any, keys: Sequence[str], default: float = 0.0) -> float:
    for k in keys:
        raw = obj.get(k) if isinstance(obj, dict) else getattr(obj, k, None)
        num = _to_float(raw)
        if num is not None:
            return num
    return float(default)


def _extract_btct_dc_and_ok(results: Any) -> tuple[float, bool]:
    """Trích max D/C thực tế & trạng thái đạt từ ProjectResults của nhánh BTCT."""
    if results is None:
        return 0.0, True
    groups = (
        getattr(results, "beam_results", None) or [],
        getattr(results, "column_results", None) or [],
        getattr(results, "slab_results", None) or [],
        getattr(results, "foundation_results", None) or [],
        getattr(results, "neck_column_results", None) or [],
        getattr(results, "tie_beam_results", None) or [],
        getattr(results, "stair_results", None) or [],
    )
    direct_keys = (
        "max_dc", "dc_ratio", "utilization", "util_ratio", "interaction_ratio",
        "eta_max", "eta_bearing", "eta_punch", "eta_flex", "eta_shear",
    )
    ratio_pairs = (
        ("p_max_kPa", "R_allow_kPa"),
        ("sigma_max_kPa", "R_allow_kPa"),
        ("P_max_pile_kN", "P_allow_pile_kN"),
        ("P_max_pile_kN", "pile_capacity_kN"),
        ("punch_force_kN", "punch_cap_kN"),
        ("As_req_cm2", "As_prov_cm2"),
        ("As_mid_req_cm2", "As_mid_prov_cm2"),
        ("As_top_left_req_cm2", "As_top_left_prov_cm2"),
    )
    max_dc = 0.0
    all_ok = True
    for grp in groups:
        for item in grp:
            if not isinstance(item, dict):
                continue
            status_txt = str(item.get("overall_status") or item.get("status") or "").upper()
            if "KHÔNG ĐẠT" in status_txt or "FAIL" in status_txt:
                all_ok = False
            for dk in direct_keys:
                val = _to_float(item.get(dk))
                if val is not None:
                    max_dc = max(max_dc, val)
            for num_k, den_k in ratio_pairs:
                nf = _to_float(item.get(num_k))
                df = _to_float(item.get(den_k))
                if nf is not None and df is not None and df > 1e-6 and nf >= 0.0:
                    max_dc = max(max_dc, nf / df)
    return round(max_dc, 3), all_ok


def _extract_qa_meta(qa_result: Optional[Dict[str, Any]], fallback_ok: bool) -> tuple[bool, int, int]:
    if not isinstance(qa_result, dict):
        return bool(fallback_ok), (1 if fallback_ok else 0), 1
    checks = qa_result.get("checks") or []
    total_cnt = int(qa_result.get("total_count", len(checks)) or len(checks))
    pass_cnt = qa_result.get("pass_count")
    if pass_cnt is None:
        pass_cnt = sum(1 for c in checks if str(c.get("status", "")).upper() == "PASS")
    can_rel = qa_result.get("can_release")
    if can_rel is None:
        can_rel = all(str(c.get("status", "")).upper() != "FAIL" for c in checks) if checks else fallback_ok
    return bool(can_rel), int(pass_cnt), int(total_cnt)


def _resolve_btct_unit_price_rows(
    info: ProjectInfo,
    boq_report: Any,
    price_book: Any = None,
) -> List[Dict[str, Any]]:
    if isinstance(price_book, list):
        return price_book
    rows = get_default_unit_prices(info, boq_report)
    if isinstance(price_book, dict):
        for row in rows:
            key = str(row.get("key") or "")
            if key in price_book:
                entry = price_book[key]
                ov_val = entry.get("unit_price_vnd", entry.get("price")) if isinstance(entry, dict) else entry
                num = _to_float(ov_val)
                if num is not None:
                    row["unit_price_vnd"] = int(round(num))
    return rows


@dataclass
class UnifiedBranchSummary:
    """Chuẩn KPI thống nhất cho 3 nhánh (BTCT, Khung Zamil, Nhà phố Khung thép)."""

    branch_code: str
    branch_label: str
    project_name: str
    analysis_mode: str
    floor_area_m2: float
    total_base_Rz_kN: float
    max_col_Rz_kN: float
    max_uplift_kN: float
    top_drift_x_mm: float
    top_drift_y_mm: float
    top_drift_max_mm: float
    drift_limit_mm: float
    drift_ok: bool
    max_dc_ratio: float
    design_ok: bool
    qa_can_release: bool
    qa_pass_count: int
    qa_total_count: int
    structural_steel_kg: float
    steel_kg_per_m2: float
    concrete_m3: float
    pile_length_m: float
    cost_subtotal_vnd: int
    cost_vat_vnd: int
    cost_grand_total_vnd: int
    cost_per_m2_vnd: int
    cost_total_million_vnd: float
    vat_pct: float
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    def to_kpi_row(self) -> Dict[str, Any]:
        """Xuất 1 dòng bảng so sánh tiếng Việt đồng nhất giữa các nhánh."""
        return {
            "Nhánh kết cấu": self.branch_label,
            "Chế độ FEM": self.analysis_mode,
            "Diện tích sàn (m²)": round(self.floor_area_m2, 1),
            "Tổng Rz xuống móng (kN)": round(self.total_base_Rz_kN, 1),
            "Rz max 1 cột (kN)": round(self.max_col_Rz_kN, 1),
            "Chuyển vị đỉnh max (mm)": round(self.top_drift_max_mm, 2),
            "Giới hạn chuyển vị (mm)": round(self.drift_limit_mm, 2),
            "Max D/C": round(self.max_dc_ratio, 3),
            "Thép KC / Cốt thép (kg)": round(self.structural_steel_kg, 1),
            "Suất thép (kg/m²)": round(self.steel_kg_per_m2, 1),
            "Bê tông (m³)": round(self.concrete_m3, 2),
            "Cọc ép (md)": round(self.pile_length_m, 1),
            "Tổng chi phí (triệu VNĐ)": round(self.cost_total_million_vnd, 2),
            "Đơn giá (VNĐ/m²)": int(self.cost_per_m2_vnd),
            "Phát hành QA/QC": "ĐẠT" if self.qa_can_release else "CẦN SOÁT",
        }


def summarize_btct_results(
    info: ProjectInfo,
    full_res: Any = None,
    results: Any = None,
    boq_report: Any = None,
    cost_estimate: Optional[Dict[str, Any]] = None,
    qa_result: Optional[Dict[str, Any]] = None,
    vat_pct: float = 0.0,
    price_book: Any = None,
) -> UnifiedBranchSummary:
    """Chuẩn hóa KPI cơ học, khối lượng và dự toán cho nhánh Nhà phố BTCT."""
    kpi = (getattr(boq_report, "kpi", None) or {}) if boq_report is not None else {}
    boq_sum = getattr(results, "boq_summary", None) if results is not None else None
    floor_area = max(1.0, round(float(kpi.get("total_floor_area_m2", getattr(info, "total_floor_area_m2", 1.0)) or 1.0), 2))

    supports = list(getattr(full_res, "all_support_envelopes", None) or []) if full_res is not None else []
    sup_rz_vals = [_pick_float(s, ("N_max_kN", "N_comp_max_kN", "N_des_kN", "Rz_max_kN")) for s in supports]
    sup_up_vals = [max(0.0, -_pick_float(s, ("N_min_kN", "N_uplift_kN"), 0.0)) for s in supports]

    tot_rz_fem = float(getattr(full_res, "total_fem_base_N_uls1_x_kN", 0.0) or 0.0) if full_res is not None else 0.0
    if tot_rz_fem <= 1e-3:
        tot_rz_fem = sum(max(0.0, v) for v in sup_rz_vals)
    drift_x = float(getattr(full_res, "max_drift_x_mm", 0.0) or 0.0) if full_res is not None else 0.0
    drift_y = float(getattr(full_res, "max_drift_y_mm", 0.0) or 0.0) if full_res is not None else 0.0
    drift_lim = float(getattr(full_res, "drift_limit_mm", 0.0) or 0.0) if full_res is not None else 0.0
    drift_ok = (bool(getattr(full_res, "drift_x_ok", True)) and bool(getattr(full_res, "drift_y_ok", True))) if full_res is not None else True
    analysis_mode = str(getattr(full_res, "analysis_mode", "2D") or "2D").upper() if full_res is not None else "2D"

    max_dc, design_ok = _extract_btct_dc_and_ok(results)
    qa_rel, qa_pass, qa_tot = _extract_qa_meta(qa_result, design_ok and drift_ok)

    concrete_m3 = float(kpi.get("total_concrete_gross_m3", getattr(boq_sum, "total_concrete_m3", 0.0)) or 0.0)
    rebar_kg = float(kpi.get("total_rebar_gross_kg", getattr(boq_sum, "total_rebar_kg", 0.0)) or 0.0)
    pile_m = float(kpi.get("total_pile_length_m", 0.0) or 0.0)

    est = cost_estimate
    if est is None and boq_report is not None:
        up_rows = _resolve_btct_unit_price_rows(info, boq_report, price_book=price_book)
        est = calc_structural_cost_estimate(info, boq_report, unit_prices=up_rows)
    subtotal_vnd = int(round(float((est or {}).get("total_vnd", 0) or 0)))
    vat_rate = max(0.0, float(vat_pct))
    vat_vnd = int(round(subtotal_vnd * (vat_rate / 100.0)))
    grand_vnd = subtotal_vnd + vat_vnd

    return UnifiedBranchSummary(
        branch_code="btct",
        branch_label=BRANCH_LABELS["btct"],
        project_name=str(getattr(info, "project_name", "")),
        analysis_mode=analysis_mode,
        floor_area_m2=floor_area,
        total_base_Rz_kN=round(tot_rz_fem, 1),
        max_col_Rz_kN=round(max(sup_rz_vals, default=0.0), 1),
        max_uplift_kN=round(max(sup_up_vals, default=0.0), 1),
        top_drift_x_mm=round(drift_x, 2),
        top_drift_y_mm=round(drift_y, 2),
        top_drift_max_mm=round(max(drift_x, drift_y), 2),
        drift_limit_mm=round(drift_lim, 2),
        drift_ok=drift_ok,
        max_dc_ratio=round(max_dc, 3),
        design_ok=design_ok,
        qa_can_release=qa_rel,
        qa_pass_count=qa_pass,
        qa_total_count=qa_tot,
        structural_steel_kg=round(rebar_kg, 1),
        steel_kg_per_m2=round(rebar_kg / floor_area, 1),
        concrete_m3=round(concrete_m3, 2),
        pile_length_m=round(pile_m, 1),
        cost_subtotal_vnd=subtotal_vnd,
        cost_vat_vnd=vat_vnd,
        cost_grand_total_vnd=grand_vnd,
        cost_per_m2_vnd=int(round(grand_vnd / floor_area)),
        cost_total_million_vnd=round(grand_vnd / 1_000_000.0, 2),
        vat_pct=vat_rate,
        extra={
            "foundation_type": str(getattr(info.soil, "foundation_type", "")),
            "formwork_m2": round(float(kpi.get("total_formwork_gross_m2", 0.0) or 0.0), 1),
            "lt_vs_fem_diff_pct": round(float(getattr(full_res, "lt_vs_fem_diff_pct", 0.0) or 0.0), 3) if full_res is not None else 0.0,
        },
    )


def summarize_zamil_results(
    info: ProjectInfo,
    fem: Dict[str, Any],
    design: Dict[str, Any],
    conn_boq: Dict[str, Any],
    cost_estimate: Optional[Dict[str, Any]] = None,
    qa_result: Optional[Dict[str, Any]] = None,
    vat_pct: float = 8.0,
    price_book: Optional[Dict[str, Dict[str, Any]]] = None,
) -> UnifiedBranchSummary:
    """Chuẩn hóa KPI cơ học, khối lượng và dự toán cho nhánh Khung thép tiền chế Zamil."""
    geom = (fem.get("mesh") or {}).get("geom") or {}
    cfg = info.steel_zamil
    floor_area = max(1.0, round(float(geom.get("floor_area_m2", cfg.span_m * cfg.bay_spacing_m * cfg.num_bays) or 1.0), 2))
    n_frames = max(1, int(geom.get("num_frames", cfg.num_bays + 1) or 1))

    base_env = fem.get("base_envelope") or []
    frame_rz = sum(max(0.0, float(b.get("N_comp_max_kN", 0.0) or 0.0)) for b in base_env)
    max_col_rz = max((float(b.get("N_comp_max_kN", 0.0) or 0.0) for b in base_env), default=0.0)
    max_uplift = max((abs(min(0.0, float(b.get("N_uplift_kN", 0.0) or 0.0))) for b in base_env), default=0.0)

    srv = fem.get("serviceability") or {}
    drift_x = float(srv.get("drift_max_mm", 0.0) or 0.0)
    drift_lim = float(srv.get("drift_limit_mm", 0.0) or 0.0)
    drift_ok = bool(srv.get("drift_ok", True)) and bool(srv.get("defl_ok", True))

    max_dc = float(design.get("max_dc_ratio", 0.0) or 0.0)
    fnd_ok = bool((conn_boq.get("foundation") or {}).get("overall_ok", True))
    design_ok = bool(design.get("overall_ok", False)) and bool(conn_boq.get("all_connections_ok", True)) and fnd_ok
    qa_rel, qa_pass, qa_tot = _extract_qa_meta(qa_result, design_ok and drift_ok)

    kpi = conn_boq.get("kpi") or {}
    steel_kg = float(kpi.get("total_steel_kg", 0.0) or 0.0)
    conc_m3 = float(kpi.get("fnd_concrete_m3", 0.0) or 0.0)
    pile_m = float(kpi.get("fnd_pile_m", 0.0) or 0.0)

    est = cost_estimate or build_steel_cost_estimate(
        conn_boq, floor_area_m2=floor_area, vat_pct=vat_pct, kind="zamil", price_book=price_book
    )
    grand_vnd = int(est.get("grand_total_vnd", 0) or 0)

    return UnifiedBranchSummary(
        branch_code="steel_zamil",
        branch_label=BRANCH_LABELS["steel_zamil"],
        project_name=str(getattr(info, "project_name", "")),
        analysis_mode=str(design.get("force_source", "2D") or "2D").upper(),
        floor_area_m2=floor_area,
        total_base_Rz_kN=round(frame_rz * n_frames, 1),
        max_col_Rz_kN=round(max_col_rz, 1),
        max_uplift_kN=round(max_uplift, 1),
        top_drift_x_mm=round(drift_x, 2),
        top_drift_y_mm=0.0,
        top_drift_max_mm=round(drift_x, 2),
        drift_limit_mm=round(drift_lim, 2),
        drift_ok=drift_ok,
        max_dc_ratio=round(max_dc, 3),
        design_ok=design_ok,
        qa_can_release=qa_rel,
        qa_pass_count=qa_pass,
        qa_total_count=qa_tot,
        structural_steel_kg=round(steel_kg, 1),
        steel_kg_per_m2=round(steel_kg / floor_area, 1),
        concrete_m3=round(conc_m3, 2),
        pile_length_m=round(pile_m, 1),
        cost_subtotal_vnd=int(est.get("subtotal_vnd", 0) or 0),
        cost_vat_vnd=int(est.get("vat_vnd", 0) or 0),
        cost_grand_total_vnd=grand_vnd,
        cost_per_m2_vnd=int(est.get("unit_cost_per_m2_vnd", 0) or 0),
        cost_total_million_vnd=round(grand_vnd / 1_000_000.0, 2),
        vat_pct=float(est.get("vat_pct", vat_pct)),
        extra={
            "frame_base_Rz_kN": round(frame_rz, 1),
            "main_steel_kg": float(kpi.get("main_steel_kg", 0.0) or 0.0),
            "secondary_steel_kg": float(kpi.get("secondary_steel_kg", 0.0) or 0.0),
            "roof_sheet_m2": float(kpi.get("roof_sheet_m2", 0.0) or 0.0),
            "foundation_type": str((conn_boq.get("foundation") or {}).get("foundation_type", cfg.foundation_type)),
        },
    )


def _estimate_townhouse_total_base_rz_kN(fem: Dict[str, Any], geom: Dict[str, Any], max_col_rz: float) -> float:
    """Tính tổng phản lực đứng ULS toàn công trình Nhà phố Khung thép từ kết quả giải khung X."""
    n_by = max(1, int(geom.get("num_bays_y", 1) or 1))
    n_cols = max(2, int(geom.get("n_cols_plan", 2 * (n_by + 1)) or 4))
    sol_x = fem.get("frame_X")
    if isinstance(sol_x, dict):
        combos = sol_x.get("combo_results") or sol_x.get("combos") or {}
        if isinstance(combos, dict):
            uls1 = combos.get("ULS-1") or next(iter(combos.values()), None)
            if uls1 is not None:
                rx_raw = getattr(uls1, "base_reactions", None) or getattr(uls1, "reactions", None)
                if rx_raw is None and isinstance(uls1, dict):
                    rx_raw = uls1.get("base_reactions") or uls1.get("reactions")
                rx_iter = list(rx_raw.values()) if isinstance(rx_raw, dict) else (rx_raw if isinstance(rx_raw, list) else [])
                frame_sum = sum(max(0.0, _pick_float(r, ("Ry_kN", "Rz_kN", "N_comp_kN", "N_kN", "Fy_kN"))) for r in rx_iter)
                if frame_sum > 1e-3:
                    return round(frame_sum * n_by, 1)
    return round(max_col_rz * n_cols * 0.78, 1)


def summarize_steel_townhouse_results(
    info: ProjectInfo,
    fem: Dict[str, Any],
    design: Dict[str, Any],
    conn_boq: Dict[str, Any],
    cost_estimate: Optional[Dict[str, Any]] = None,
    qa_result: Optional[Dict[str, Any]] = None,
    vat_pct: float = 8.0,
    price_book: Optional[Dict[str, Dict[str, Any]]] = None,
) -> UnifiedBranchSummary:
    """Chuẩn hóa KPI cơ học, khối lượng và dự toán cho nhánh Nhà phố Khung thép + Sàn Deck."""
    geom = fem.get("geom") or {}
    cfg = info.steel_townhouse
    kpi = conn_boq.get("kpi") or {}

    floor_area = float(geom.get("total_floor_area_m2", geom.get("floor_area_m2", 0.0)) or 0.0)
    if floor_area <= 1e-3:
        frame_kg = float(kpi.get("frame_steel_kg", 0.0) or 0.0)
        kg_m2 = float(kpi.get("frame_kg_per_m2", 0.0) or 0.0)
        floor_area = (frame_kg / kg_m2) if (frame_kg > 0.0 and kg_m2 > 1e-3) else (
            float(cfg.width_x_m) * float(cfg.num_bays_y) * float(cfg.bay_y_m) * float(cfg.num_stories)
        )
    floor_area = max(1.0, round(floor_area, 2))

    base_2w = fem.get("base_envelope_2way") or {}
    max_col_rz = float(base_2w.get("N_comp_max_kN", 0.0) or 0.0)
    max_uplift = abs(min(0.0, float(base_2w.get("N_uplift_kN", 0.0) or 0.0)))
    tot_rz = _estimate_townhouse_total_base_rz_kN(fem, geom, max_col_rz)

    srv = fem.get("serviceability") or {}
    drift_x = float(srv.get("top_drift_x_mm", 0.0) or 0.0)
    drift_y = float(srv.get("top_drift_y_mm", 0.0) or 0.0)
    drift_lim = float(srv.get("top_limit_mm", 0.0) or 0.0)
    drift_ok = bool(srv.get("drift_x_ok", True)) and bool(srv.get("drift_y_ok", True)) and bool(srv.get("beam_defl_ok", True))

    max_dc = float(design.get("max_dc_ratio", 0.0) or 0.0)
    fnd_ok = bool((conn_boq.get("foundation") or {}).get("overall_ok", True))
    design_ok = bool(design.get("overall_ok", False)) and bool(conn_boq.get("all_connections_ok", True)) and fnd_ok
    qa_rel, qa_pass, qa_tot = _extract_qa_meta(qa_result, design_ok and drift_ok)

    steel_kg = float(kpi.get("total_steel_kg", 0.0) or 0.0)
    conc_m3 = float(kpi.get("deck_conc_m3", 0.0) or 0.0) + float(kpi.get("fnd_concrete_m3", 0.0) or 0.0)
    pile_m = float(kpi.get("fnd_pile_m", 0.0) or 0.0)

    est = cost_estimate or build_steel_cost_estimate(
        conn_boq, floor_area_m2=floor_area, vat_pct=vat_pct, kind="townhouse", price_book=price_book
    )
    grand_vnd = int(est.get("grand_total_vnd", 0) or 0)

    return UnifiedBranchSummary(
        branch_code="steel_townhouse",
        branch_label=BRANCH_LABELS["steel_townhouse"],
        project_name=str(getattr(info, "project_name", "")),
        analysis_mode=str(design.get("force_source", "2D") or "2D").upper(),
        floor_area_m2=floor_area,
        total_base_Rz_kN=round(tot_rz, 1),
        max_col_Rz_kN=round(max_col_rz, 1),
        max_uplift_kN=round(max_uplift, 1),
        top_drift_x_mm=round(drift_x, 2),
        top_drift_y_mm=round(drift_y, 2),
        top_drift_max_mm=round(max(drift_x, drift_y), 2),
        drift_limit_mm=round(drift_lim, 2),
        drift_ok=drift_ok,
        max_dc_ratio=round(max_dc, 3),
        design_ok=design_ok,
        qa_can_release=qa_rel,
        qa_pass_count=qa_pass,
        qa_total_count=qa_tot,
        structural_steel_kg=round(steel_kg, 1),
        steel_kg_per_m2=round(steel_kg / floor_area, 1),
        concrete_m3=round(conc_m3, 2),
        pile_length_m=round(pile_m, 1),
        cost_subtotal_vnd=int(est.get("subtotal_vnd", 0) or 0),
        cost_vat_vnd=int(est.get("vat_vnd", 0) or 0),
        cost_grand_total_vnd=grand_vnd,
        cost_per_m2_vnd=int(est.get("unit_cost_per_m2_vnd", 0) or 0),
        cost_total_million_vnd=round(grand_vnd / 1_000_000.0, 2),
        vat_pct=float(est.get("vat_pct", vat_pct)),
        extra={
            "frame_steel_kg": float(kpi.get("frame_steel_kg", 0.0) or 0.0),
            "frame_kg_per_m2": float(kpi.get("frame_kg_per_m2", 0.0) or 0.0),
            "deck_sheet_m2": float(kpi.get("deck_sheet_m2", 0.0) or 0.0),
            "deck_conc_m3": float(kpi.get("deck_conc_m3", 0.0) or 0.0),
            "fnd_concrete_m3": float(kpi.get("fnd_concrete_m3", 0.0) or 0.0),
            "footfall_fn_Hz": float((design.get("footfall_vibration") or {}).get("fn_Hz", 0.0) or 0.0),
            "foundation_type": str((conn_boq.get("foundation") or {}).get("foundation_type", cfg.foundation_type)),
        },
    )


def summarize_branch_results(branch_code: str, info: ProjectInfo, **kwargs: Any) -> UnifiedBranchSummary:
    """Bộ điều phối chuẩn hóa kết quả cho bất kỳ nhánh nào (`btct`, `steel_zamil`, `steel_townhouse`)."""
    code = str(branch_code or "").strip().lower()
    if code in ("btct", "rc", "rc_townhouse"):
        return summarize_btct_results(info, **kwargs)
    if code in ("steel_zamil", "zamil"):
        return summarize_zamil_results(info, **kwargs)
    if code in ("steel_townhouse", "townhouse", "pho_thep"):
        return summarize_steel_townhouse_results(info, **kwargs)
    raise ValueError(f"Không hỗ trợ branch_code='{branch_code}' (chỉ hỗ trợ btct / steel_zamil / steel_townhouse).")


def build_branch_comparison_table(summaries: Sequence[UnifiedBranchSummary]) -> List[Dict[str, Any]]:
    """Dựng bảng so sánh chuẩn hóa nhiều phương án / nhánh kết cấu từ danh sách UnifiedBranchSummary."""
    return [s.to_kpi_row() for s in summaries]
