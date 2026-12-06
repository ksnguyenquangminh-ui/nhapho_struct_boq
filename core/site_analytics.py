"""
core/site_analytics.py
Lõi phân tích & so sánh Báo giá Công trình vs Thi công Thực tế:
- So sánh Phần Thô / Phần Hoàn Thiện / Tổng hợp (Báo giá + Phát sinh vs Thực chi VT + NC + Thầu phụ).
- Phân rã nguyên nhân chênh lệch từng hạng mục chính: Chênh lệch do Trượt giá vs Chênh lệch do Khối lượng/Hao hụt.
- Dòng tiền lũy kế theo thời gian (Thu CĐT vs Chi thực tế) & Biến động giá vật tư/nhân công theo mốc ngày.
- Đối chiếu tiến độ các mốc nghiệm thu (Kế hoạch vs Thực tế) & Bộ chẩn đoán cảnh báo tự động cho Giám đốc.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from core.site_management import compute_quote_totals, summarize_site_management
from models.project_model import ProjectInfo
from models.site_management_model import SiteManagementData


def _parse_dt(s: str):
    raw = str(s or "").strip()[:10]
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def _classify_material_bucket(material_group: str, work_phase: str) -> str:
    g = str(material_group or "").lower()
    if "bê tông" in g:
        return "concrete"
    if "thép" in g:
        return "rebar"
    if "cọc" in g:
        return "pile"
    if "ván khuôn" in g:
        return "formwork"
    if any(k in g for k in ("gạch", "xi măng", "cát", "đá")):
        return "brick"
    if "m&e" in g:
        return "me"
    if "hoàn thiện" in g or work_phase == "Phần Hoàn Thiện":
        return "finish"
    return "other"


_BUCKET_LABELS: Dict[str, tuple[str, str, str]] = {
    "pile": ("Cọc ép BTCT", "Phần Thô", "md"),
    "concrete": ("Bê tông kết cấu", "Phần Thô", "m³"),
    "rebar": ("Cốt thép xây dựng", "Phần Thô", "kg"),
    "formwork": ("Ván khuôn & Giàn giáo", "Phần Thô", "m²"),
    "earthwork": ("Đào đắp & BT lót móng", "Phần Thô", "m³"),
    "brick": ("Gạch xây, Xi măng & Cát đá", "Phần Thô", "lô/m²"),
    "labor": ("Nhân công thi công", "Tổng hợp", "công"),
    "me": ("Vật tư & Thi công M&E", "Phần Hoàn Thiện", "bộ"),
    "finish": ("Vật tư & Hạng mục Hoàn thiện", "Phần Hoàn Thiện", "m²"),
    "other": ("Phá dỡ, Gia cố & Công tác cải tạo khác", "Phần Thô / Cải tạo", "mục"),
    "subcontract": ("Thầu phụ / Khoán gọn & CP chung", "Tổng hợp", "gói"),
}


def _build_schedule_gantt_and_scurve(
    sm: SiteManagementData,
    cashflow_timeline: List[Dict[str, Any]],
    benchmark_revenue: float,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Sinh dữ liệu Biểu đồ Gantt (Kế hoạch vs Thực tế) và Đường cong S-Curve lũy kế (%)."""
    records = list(sm.acceptance_records or [])
    parsed_items: List[Tuple[Any, Optional[datetime], Optional[datetime]]] = []
    all_dates: List[datetime] = []
    for rec in records:
        p_dt = _parse_dt(rec.planned_date)
        a_dt = _parse_dt(rec.inspect_date)
        if p_dt is None and a_dt is None:
            continue
        parsed_items.append((rec, p_dt, a_dt))
        if p_dt is not None:
            all_dates.append(p_dt)
        if a_dt is not None:
            all_dates.append(a_dt)

    if not parsed_items:
        return [], [], {
            "total_milestones": len(records),
            "completed_milestones": sum(1 for r in records if str(r.status) == "Đạt"),
            "planned_progress_pct": 0.0,
            "actual_progress_pct": 0.0,
            "schedule_variance_pct": 0.0,
        }

    # Sắp xếp mốc theo ngày kế hoạch (ưu tiên) rồi đến ngày thực tế
    parsed_items.sort(key=lambda it: (it[1] or it[2] or datetime.max, str(it[0].record_no)))

    start_dt = _parse_dt(getattr(sm.contract, "start_date", ""))
    earliest_rec = min(all_dates)
    if start_dt is None or start_dt > earliest_rec:
        start_dt = earliest_rec - timedelta(days=7)

    # 1. Dựng dữ liệu Gantt nối tiếp theo chuỗi mốc
    gantt_rows: List[Dict[str, Any]] = []
    prev_plan = start_dt
    prev_act = start_dt
    for rec, p_dt, a_dt in parsed_items:
        p_start = p_end = None
        if p_dt is not None:
            p_start = prev_plan if prev_plan <= p_dt else p_dt - timedelta(days=3)
            p_end = p_dt if p_dt > p_start else p_start + timedelta(days=1)
            prev_plan = p_dt

        a_start = a_end = None
        if a_dt is not None:
            a_start = prev_act if prev_act <= a_dt else a_dt - timedelta(days=3)
            a_end = a_dt if a_dt > a_start else a_start + timedelta(days=1)
            prev_act = a_dt

        delta_days = (a_dt - p_dt).days if (p_dt is not None and a_dt is not None) else None
        if delta_days is None:
            status_code = "pending" if a_dt is None else "unplanned"
            eval_txt = str(rec.status or "Chưa thực hiện")
        elif delta_days > 0:
            status_code = "delayed"
            eval_txt = f"Trễ {delta_days} ngày"
        elif delta_days < 0:
            status_code = "ahead"
            eval_txt = f"Sớm {abs(delta_days)} ngày"
        else:
            status_code = "ontime"
            eval_txt = "Đúng tiến độ"

        title_short = str(rec.title or "").strip()
        if len(title_short) > 42:
            title_short = title_short[:39].rstrip() + "..."
        gantt_rows.append(
            {
                "Số BB": rec.record_no,
                "Nhãn": f"{rec.record_no} — {title_short}" if title_short else rec.record_no,
                "Giai đoạn": rec.stage or "Chung",
                "Hạng mục": rec.title or rec.record_no,
                "Kế hoạch bắt đầu": p_start.strftime("%Y-%m-%d") if p_start else "",
                "Kế hoạch kết thúc": p_end.strftime("%Y-%m-%d") if p_end else "",
                "Thực tế bắt đầu": a_start.strftime("%Y-%m-%d") if a_start else "",
                "Thực tế kết thúc": a_end.strftime("%Y-%m-%d") if a_end else "",
                "Chênh lệch (ngày)": delta_days,
                "Trạng thái": rec.status,
                "Mã trạng thái": status_code,
                "Đánh giá": eval_txt,
            }
        )

    # 2. Dựng Đường cong S-Curve lũy kế (% Kế hoạch, % Thực tế, % Thực chi)
    planned_dates = sorted(p_dt for _r, p_dt, _a in parsed_items if p_dt is not None)
    actual_done_dates = sorted(
        a_dt
        for r, _p, a_dt in parsed_items
        if a_dt is not None and "không đạt" not in str(r.status or "").lower()
    )
    total_plan = len(planned_dates)
    total_scope = max(total_plan, len(parsed_items))

    # Map ngày -> tổng chi lũy kế từ cashflow_timeline
    cf_points: List[Tuple[datetime, float]] = []
    for row in cashflow_timeline:
        dt_cf = _parse_dt(row.get("Ngày", ""))
        if dt_cf is not None:
            cf_points.append((dt_cf, float(row.get("Tổng Chi lũy kế (VNĐ)", 0.0) or 0.0)))
    cf_points.sort(key=lambda x: x[0])
    max_cf_dt = cf_points[-1][0] if cf_points else None
    max_act_dt = actual_done_dates[-1] if actual_done_dates else None

    timeline_set = {start_dt}
    timeline_set.update(planned_dates)
    timeline_set.update(actual_done_dates)
    for dt_cf, _v in cf_points:
        timeline_set.add(dt_cf)
    sorted_dates = sorted(timeline_set)

    scurve_rows: List[Dict[str, Any]] = []
    for dt in sorted_dates:
        plan_pct: Optional[float] = None
        if total_plan > 0:
            done_p = sum(1 for pdt in planned_dates if pdt <= dt)
            plan_pct = round(done_p / total_plan * 100.0, 1)

        act_pct: Optional[float] = None
        if max_act_dt is not None and dt <= max_act_dt:
            done_a = sum(1 for adt in actual_done_dates if adt <= dt)
            act_pct = round(done_a / total_scope * 100.0, 1)
        elif max_act_dt is None and dt == start_dt:
            act_pct = 0.0

        cost_pct: Optional[float] = None
        if benchmark_revenue > 0 and cf_points and max_cf_dt is not None and dt <= max_cf_dt:
            cum_spend = 0.0
            for dt_cf, val_cf in cf_points:
                if dt_cf <= dt:
                    cum_spend = val_cf
                else:
                    break
            cost_pct = round(cum_spend / benchmark_revenue * 100.0, 1)

        scurve_rows.append(
            {
                "Ngày": dt.strftime("%Y-%m-%d"),
                "Kế hoạch tiến độ (%)": plan_pct,
                "Thực tế hoàn thành (%)": act_pct,
                "Thực chi lũy kế (% Ngân sách)": cost_pct,
            }
        )

    # KPI tiến độ tại mốc thực tế mới nhất (hoặc ngày hiện tại nếu chưa nghiệm thu)
    ref_dt = max_act_dt or datetime.now()
    planned_at_ref = round(sum(1 for pdt in planned_dates if pdt <= ref_dt) / total_plan * 100.0, 1) if total_plan > 0 else 0.0
    actual_total_pct = round(len(actual_done_dates) / total_scope * 100.0, 1) if total_scope > 0 else 0.0

    prog_kpi = {
        "total_milestones": total_scope,
        "completed_milestones": len(actual_done_dates),
        "planned_progress_pct": planned_at_ref,
        "actual_progress_pct": actual_total_pct,
        "schedule_variance_pct": round(actual_total_pct - planned_at_ref, 1),
    }
    return gantt_rows, scurve_rows, prog_kpi


def build_site_comparison_analytics(info: ProjectInfo, boq_report: Any = None) -> Dict[str, Any]:
    """Tổng hợp đầy đủ số liệu so sánh Báo giá vs Thi công thực tế, biểu đồ & cảnh báo quản trị."""
    sm: SiteManagementData = info.site_management
    summ = summarize_site_management(info, boq_report=boq_report)
    pf = summ["profile"]
    qt = compute_quote_totals(sm, total_floor_area_m2=float(pf.get("total_floor_area_m2", 0.0) or 0.0))

    # 1. So sánh theo Giai đoạn: Phần Thô vs Phần Hoàn Thiện
    add_rough = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt" and a.work_phase == "Phần Thô")
    add_finish = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt" and a.work_phase == "Phần Hoàn Thiện")
    add_common = sum(a.signed_amount_vnd for a in sm.addenda if a.status == "Đã duyệt" and a.work_phase not in ("Phần Thô", "Phần Hoàn Thiện"))

    act_mat_r = act_mat_f = 0.0
    act_lab_r = act_lab_f = 0.0
    act_sub_r = act_sub_f = 0.0

    for e in sm.diary_entries:
        for lb in e.labor_entries:
            if getattr(lb, "work_phase", "Phần Thô") == "Phần Hoàn Thiện":
                act_lab_f += lb.total_cost_vnd
            else:
                act_lab_r += lb.total_cost_vnd
        for mt in e.material_entries:
            if "từ chối" in str(mt.qc_status).lower():
                continue
            if getattr(mt, "work_phase", "Phần Thô") == "Phần Hoàn Thiện":
                act_mat_f += mt.total_cost_vnd
            else:
                act_mat_r += mt.total_cost_vnd
    for sub in (sm.subcontract_expenses or []):
        amt = max(0.0, float(sub.amount_vnd or 0.0))
        if sub.work_phase == "Phần Hoàn Thiện":
            act_sub_f += amt
        else:
            act_sub_r += amt

    active_q_items = [qi for qi in (sm.quote_items or []) if getattr(qi, "included", True)]
    q_reno_prep = round(
        sum(qi.total_vnd for qi in active_q_items if str(qi.phase or "").strip() in ("Phá dỡ & Chuẩn bị", "Gia cố & Cải tạo")),
        0,
    )
    q_rough = float(qt["rough_total_vnd"]) + q_reno_prep
    q_finish = float(qt["finish_total_vnd"])
    q_grand = float(qt["grand_total_vnd"])

    rev_rough = q_rough + add_rough
    rev_finish = q_finish + add_finish
    tot_act_r = act_mat_r + act_lab_r + act_sub_r
    tot_act_f = act_mat_f + act_lab_f + act_sub_f

    # Nếu chưa lập báo giá chi tiết, đối chiếu theo Giá trị Hợp đồng sau điều chỉnh
    benchmark_revenue = (q_grand + summ["approved_addenda_vnd"]) if q_grand > 0 else float(summ["revised_contract_vnd"])
    tot_act_all = tot_act_r + tot_act_f
    gross_profit_vnd = benchmark_revenue - tot_act_all
    gross_margin_pct = round(gross_profit_vnd / max(benchmark_revenue, 1.0) * 100.0, 1) if benchmark_revenue > 0 else 0.0

    def _phase_row(name: str, q_val: float, add_val: float, mat_v: float, lab_v: float, sub_v: float) -> Dict[str, Any]:
        rev = q_val + add_val
        tot = mat_v + lab_v + sub_v
        diff = rev - tot
        pct = round(tot / rev * 100.0, 1) if rev > 0 else 0.0
        status = "✅ Trong dự toán" if (rev > 0 and tot <= rev) else ("⚠️ Vượt báo giá" if rev > 0 else "— Chưa lập báo giá")
        return {
            "Giai đoạn": name,
            "Báo giá gốc (VNĐ)": round(q_val, 0),
            "Phát sinh duyệt (VNĐ)": round(add_val, 0),
            "Doanh thu điều chỉnh (VNĐ)": round(rev, 0),
            "Thực chi Vật tư (VNĐ)": round(mat_v, 0),
            "Thực chi Nhân công (VNĐ)": round(lab_v, 0),
            "Thầu phụ & CP chung (VNĐ)": round(sub_v, 0),
            "Tổng Thực chi (VNĐ)": round(tot, 0),
            "Lãi / Lỗ gộp (VNĐ)": round(diff, 0),
            "Tỷ lệ đã chi (%)": pct,
            "Đánh giá": status,
        }

    rough_lbl = "Phá dỡ, Gia cố & Phần Thô" if q_reno_prep > 0 else "Phần Thô"
    phase_comparison_rows = [
        _phase_row(rough_lbl, q_rough, add_rough, act_mat_r, act_lab_r, act_sub_r),
        _phase_row("Phần Hoàn Thiện", q_finish, add_finish, act_mat_f, act_lab_f, act_sub_f),
        _phase_row("TỔNG CỘNG (Gồm VAT/CK/PS chung)", q_grand if q_grand > 0 else summ["original_contract_vnd"], summ["approved_addenda_vnd"], act_mat_r + act_mat_f, act_lab_r + act_lab_f, act_sub_r + act_sub_f),
    ]

    # 2. So sánh Chi tiết theo Hạng mục & Phân rã Trượt giá vs Hao hụt Khối lượng (chỉ tính các dòng đang tích chọn)
    q_buckets: Dict[str, Dict[str, float]] = defaultdict(lambda: {"qty": 0.0, "cost": 0.0})
    for qi in active_q_items:
        bk = qi.boq_link_key or ("finish" if qi.phase == "Phần Hoàn Thiện" else "other")
        q_buckets[bk]["qty"] += qi.effective_qty
        q_buckets[bk]["cost"] += qi.total_vnd

    a_buckets: Dict[str, Dict[str, float]] = defaultdict(lambda: {"qty": 0.0, "cost": 0.0})
    for e in sm.diary_entries:
        for lb in e.labor_entries:
            a_buckets["labor"]["qty"] += lb.man_days
            a_buckets["labor"]["cost"] += lb.total_cost_vnd
        for mt in e.material_entries:
            if "từ chối" in str(mt.qc_status).lower():
                continue
            bk = _classify_material_bucket(mt.material_group, getattr(mt, "work_phase", "Phần Thô"))
            qty_norm = float(mt.quantity or 0.0)
            if bk == "rebar" and ("tấn" in str(mt.unit).lower() or "tan" in str(mt.unit).lower()):
                qty_norm *= 1000.0
            a_buckets[bk]["qty"] += qty_norm
            a_buckets[bk]["cost"] += mt.total_cost_vnd
    for sub in (sm.subcontract_expenses or []):
        a_buckets["subcontract"]["qty"] += 1.0
        a_buckets["subcontract"]["cost"] += max(0.0, float(sub.amount_vnd or 0.0))

    item_variance_rows: List[Dict[str, Any]] = []
    # Các bucket có đơn vị đồng nhất cho phép tách chính xác Trượt giá vs Khối lượng
    exact_unit_buckets = {"pile", "concrete", "rebar", "formwork"}
    all_keys = [k for k in _BUCKET_LABELS.keys() if (q_buckets[k]["cost"] > 0 or a_buckets[k]["cost"] > 0)]
    for bk in all_keys:
        lbl, ph, unit = _BUCKET_LABELS[bk]
        q_qty = q_buckets[bk]["qty"]
        q_cost = q_buckets[bk]["cost"]
        a_qty = a_buckets[bk]["qty"]
        a_cost = a_buckets[bk]["cost"]
        q_up = (q_cost / q_qty) if q_qty > 1e-6 else 0.0
        a_up = (a_cost / a_qty) if a_qty > 1e-6 else 0.0
        total_var = a_cost - q_cost  # > 0 là chi thực tế VƯỢT báo giá

        if bk in exact_unit_buckets and q_qty > 1e-6 and a_qty > 1e-6:
            price_var = (a_up - q_up) * a_qty
            qty_var = (a_qty - q_qty) * q_up
        else:
            price_var = 0.0
            qty_var = 0.0

        if q_cost <= 0 and a_cost > 0:
            diag = "⚠️ Phát sinh ngoài Báo giá"
        elif total_var > 0:
            if bk in exact_unit_buckets and abs(price_var) >= abs(qty_var) and price_var > 0:
                diag = "📈 Vượt chủ yếu do Trượt giá"
            elif bk in exact_unit_buckets and qty_var > 0:
                diag = "📦 Vượt chủ yếu do Hao hụt / Tăng KL"
            else:
                diag = "⚠️ Thực chi vượt Báo giá"
        else:
            diag = "✅ Trong hạn mức Báo giá"

        item_variance_rows.append(
            {
                "Hạng mục": lbl,
                "Giai đoạn": ph,
                "ĐVT": unit,
                "KL Báo giá": round(q_qty, 2),
                "KL Thực tế": round(a_qty, 2),
                "ĐG Báo giá (VNĐ)": round(q_up, 0),
                "ĐG BQ Thực tế (VNĐ)": round(a_up, 0),
                "Báo giá (VNĐ)": round(q_cost, 0),
                "Thực chi (VNĐ)": round(a_cost, 0),
                "Lệch do Trượt giá (VNĐ)": round(price_var, 0),
                "Lệch do Khối lượng (VNĐ)": round(qty_var, 0),
                "Chênh lệch Tổng (Thực−BG)": round(total_var, 0),
                "Chẩn đoán": diag,
            }
        )

    # 3. Dòng tiền lũy kế theo ngày (Thu CĐT vs Chi Vật tư + Nhân công + Thầu phụ)
    daily_events: Dict[str, Dict[str, float]] = defaultdict(lambda: {"in": 0.0, "mat": 0.0, "lab": 0.0, "sub": 0.0})
    for e in sm.diary_entries:
        d = str(e.date or "")[:10]
        if not d:
            continue
        daily_events[d]["lab"] += sum(lb.total_cost_vnd for lb in e.labor_entries)
        daily_events[d]["mat"] += sum(mt.total_cost_vnd for mt in e.material_entries if "từ chối" not in str(mt.qc_status).lower())
    for sub in (sm.subcontract_expenses or []):
        d = str(sub.date or "")[:10]
        if d:
            daily_events[d]["sub"] += max(0.0, float(sub.amount_vnd or 0.0))
    for pm in (sm.payment_milestones or []):
        if float(pm.amount_paid_vnd or 0.0) > 0:
            d = str(pm.paid_date or sm.contract.sign_date or "")[:10]
            if d:
                daily_events[d]["in"] += float(pm.amount_paid_vnd or 0.0)

    cashflow_timeline: List[Dict[str, Any]] = []
    cum_in = cum_mat = cum_lab = cum_sub = 0.0
    for d in sorted(daily_events.keys()):
        ev = daily_events[d]
        cum_in += ev["in"]
        cum_mat += ev["mat"]
        cum_lab += ev["lab"]
        cum_sub += ev["sub"]
        cum_out = cum_mat + cum_lab + cum_sub
        cashflow_timeline.append(
            {
                "Ngày": d,
                "Thu CĐT lũy kế (VNĐ)": round(cum_in, 0),
                "Chi Vật tư lũy kế (VNĐ)": round(cum_mat, 0),
                "Chi Nhân công lũy kế (VNĐ)": round(cum_lab, 0),
                "Chi Thầu phụ lũy kế (VNĐ)": round(cum_sub, 0),
                "Tổng Chi lũy kế (VNĐ)": round(cum_out, 0),
                "Dòng tiền ròng (VNĐ)": round(cum_in - cum_out, 0),
            }
        )

    # 4. Chuỗi lịch sử biến động đơn giá vật tư & lương nhân công theo mốc ngày
    price_history_rows: List[Dict[str, Any]] = []
    for item in (sm.material_catalog or []):
        for pt in sorted(item.price_history, key=lambda x: x.effective_date):
            price_history_rows.append(
                {
                    "Nhóm": "Vật tư",
                    "Tên đối tượng": f"{item.material_name} ({item.unit})",
                    "Ngày hiệu lực": pt.effective_date,
                    "Đơn giá (VNĐ)": round(pt.unit_price_vnd, 0),
                    "Ghi chú": pt.note,
                }
            )
    for wrk in (sm.worker_roster or []):
        for pt in sorted(wrk.wage_history, key=lambda x: x.effective_date):
            price_history_rows.append(
                {
                    "Nhóm": "Nhân công",
                    "Tên đối tượng": f"{wrk.full_name} ({wrk.worker_role})",
                    "Ngày hiệu lực": pt.effective_date,
                    "Đơn giá (VNĐ)": round(pt.unit_price_vnd, 0),
                    "Ghi chú": pt.note,
                }
            )

    # 5. Đối chiếu tiến độ mốc nghiệm thu (Kế hoạch vs Thực tế)
    schedule_rows: List[Dict[str, Any]] = []
    delayed_count = 0
    for rec in (sm.acceptance_records or []):
        if not rec.planned_date and not rec.inspect_date:
            continue
        p_dt = _parse_dt(rec.planned_date)
        a_dt = _parse_dt(rec.inspect_date)
        delta_days = None
        eval_txt = rec.status
        if p_dt and a_dt:
            delta_days = (a_dt - p_dt).days
            if delta_days > 0:
                eval_txt = f"⚠️ Trễ {delta_days} ngày"
                delayed_count += 1
            elif delta_days < 0:
                eval_txt = f"✅ Sớm {abs(delta_days)} ngày"
            else:
                eval_txt = "✅ Đúng tiến độ"
        schedule_rows.append(
            {
                "Số BB": rec.record_no,
                "Giai đoạn": rec.stage,
                "Hạng mục nghiệm thu": rec.title,
                "Ngày kế hoạch": rec.planned_date or "—",
                "Ngày thực tế": rec.inspect_date or "—",
                "Chênh lệch (ngày)": delta_days if delta_days is not None else "—",
                "Trạng thái": rec.status,
                "Đánh giá tiến độ": eval_txt,
            }
        )

    gantt_rows, scurve_rows, progress_kpi = _build_schedule_gantt_and_scurve(
        sm=sm,
        cashflow_timeline=cashflow_timeline,
        benchmark_revenue=benchmark_revenue,
    )

    # 6. Chẩn đoán & Cảnh báo quản trị tự động
    alerts: List[str] = []
    if q_grand <= 0:
        alerts.append("📋 Chưa có dòng Báo giá chi tiết — đang lấy Giá trị Hợp đồng làm mốc so sánh. Hãy hoàn thiện Tab «1. Báo giá & Hợp đồng» để phân rã chính xác Thô / Hoàn thiện.")
    elif abs(q_grand - summ["original_contract_vnd"]) > 1_000_000:
        alerts.append(
            f"💡 Tổng Báo giá ({q_grand:,.0f} đ) đang lệch so với Giá trị Hợp đồng gốc ({summ['original_contract_vnd']:,.0f} đ) một khoản {q_grand - summ['original_contract_vnd']:+,.0f} đ."
        )
    if gross_profit_vnd < 0:
        alerts.append(f"🚨 CẢNH BÁO LỖ DỰ ÁN: Tổng thực chi ({tot_act_all:,.0f} đ) đã vượt doanh thu sau phát sinh ({benchmark_revenue:,.0f} đ) là {abs(gross_profit_vnd):,.0f} đ.")
    elif benchmark_revenue > 0 and gross_margin_pct < 10.0 and tot_act_all > 0:
        alerts.append(f"⚠️ Biên lợi nhuận gộp hiện chỉ còn {gross_margin_pct:.1f}% (< 10%) — cần siết chặt hao hụt vật tư và ngày công.")

    for row in item_variance_rows:
        if row["Chênh lệch Tổng (Thực−BG)"] > 0 and row["Báo giá (VNĐ)"] > 0:
            pct_over = row["Chênh lệch Tổng (Thực−BG)"] / row["Báo giá (VNĐ)"] * 100.0
            alerts.append(
                f"📌 {row['Hạng mục']}: Thực chi vượt báo giá +{row['Chênh lệch Tổng (Thực−BG)']:,.0f} đ (+{pct_over:.1f}%) — {row['Chẩn đoán']}."
            )
    if summ["net_cashflow_vnd"] < 0:
        alerts.append(
            f"💸 Dòng tiền công trình đang âm {summ['net_cashflow_vnd']:,.0f} đ (Đã thu CĐT ít hơn chi công trường) — cần đẩy nhanh nghiệm thu giai đoạn để thu đợt tiếp theo."
        )
    if summ["unpaid_vendor_vnd"] > 0:
        alerts.append(f"🧾 Đang ghi nhận công nợ NCC / Thầu phụ chưa thanh toán: {summ['unpaid_vendor_vnd']:,.0f} đ.")
    if delayed_count > 0:
        alerts.append(f"⏱️ Có {delayed_count} mốc nghiệm thu bị trễ so với ngày kế hoạch.")
    if not alerts:
        alerts.append("✅ Các chỉ tiêu chi phí, dòng tiền và tiến độ hiện đang nằm trong vùng kiểm soát tốt so với Báo giá.")

    return {
        "summary": summ,
        "quote_totals": qt,
        "kpi": {
            "quote_grand_total_vnd": q_grand,
            "benchmark_revenue_vnd": round(benchmark_revenue, 0),
            "total_actual_spend_vnd": round(tot_act_all, 0),
            "gross_profit_vnd": round(gross_profit_vnd, 0),
            "gross_margin_pct": gross_margin_pct,
            "total_paid_in_vnd": summ["total_paid_in_vnd"],
            "net_cashflow_vnd": summ["net_cashflow_vnd"],
            "unpaid_vendor_vnd": summ["unpaid_vendor_vnd"],
            "actual_rough_vnd": round(tot_act_r, 0),
            "actual_finish_vnd": round(tot_act_f, 0),
            "delayed_milestones": delayed_count,
            "total_milestones": progress_kpi["total_milestones"],
            "completed_milestones": progress_kpi["completed_milestones"],
            "planned_progress_pct": progress_kpi["planned_progress_pct"],
            "actual_progress_pct": progress_kpi["actual_progress_pct"],
            "schedule_variance_pct": progress_kpi["schedule_variance_pct"],
        },
        "phase_comparison_rows": phase_comparison_rows,
        "item_variance_rows": item_variance_rows,
        "cashflow_timeline": cashflow_timeline,
        "price_history_rows": price_history_rows,
        "schedule_rows": schedule_rows,
        "gantt_rows": gantt_rows,
        "scurve_rows": scurve_rows,
        "diagnostic_alerts": alerts,
    }
