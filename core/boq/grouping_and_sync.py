"""
core/boq/grouping_and_sync.py
Gom nhóm cấu kiện điển hình 2 phương án, so sánh định lượng đề xuất phương án tối ưu nhất
và đồng bộ 1 nguồn khối lượng cuối cùng xuyên suốt Bước 5 (BOQ) <-> Bước 6 (Xuất Hồ sơ) <-> Quản Lý & Nghiệm Thu.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from dataclasses import asdict
from typing import Any, Dict, List, Optional, Tuple

from config.rebar_catalog import REBAR_CATALOG
from core.boq import BOQSettings
from core.boq.bbs_cost_sync import sync_boq_report_with_bbs
from core.boq.boq_aggregator import BOQReport, aggregate_project_boq
from core.rebar_bbs_cutting import COILED_MAX_DIAMETER_MM, RebarMarkItem, get_rebar_unit_weight, optimize_rebar_cutting
from core.rebar_bbs_generator import generate_project_bbs_items
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

GROUPING_MODE_LABELS: Dict[str, str] = {
    "original": "Giữ nguyên chi tiết từng cấu kiện (Chưa gom nhóm)",
    "pa1_similarity": "Phương án 1 — Gom điển hình theo Tiết diện & Nội lực gần nhau (C1/D1/M1)",
    "pa2_by_story": "Phương án 2 — Gom cấu kiện theo Từng tầng & Cắt thép 11.7m tối ưu theo tầng",
}

_DEFAULT_STEEL_PRICE_VND_KG = 23_500.0


def _beam_envelope_as(rec: Dict[str, Any]) -> float:
    return (
        float((rec.get("top_left") or {}).get("As_prov_mm2", 0.0) or 0.0)
        + float((rec.get("bot_mid") or {}).get("As_prov_mm2", 0.0) or 0.0)
        + float((rec.get("top_right") or {}).get("As_prov_mm2", 0.0) or 0.0)
    )


def _merge_beam_group_envelope(members: List[Dict[str, Any]], group_code: str) -> None:
    """Áp dụng bao thép lớn nhất (từng vùng gối trái / nhịp / gối phải / đai) cho tất cả dầm trong 1 nhóm điển hình."""
    if not members:
        return
    for z_key in ("top_left", "bot_mid", "top_right"):
        gov_z = max(members, key=lambda m: float((m.get(z_key) or {}).get("As_prov_mm2", 0.0) or 0.0)).get(z_key) or {}
        for m in members:
            tz = m.get(z_key)
            if isinstance(tz, dict):
                for fld in ("main_count", "main_diam_mm", "add_count", "add_diam_mm", "As_prov_mm2", "rebar_label", "add_in_layer1"):
                    if fld in gov_z:
                        tz[fld] = copy.deepcopy(gov_z[fld])
    gov_sh = max(
        members,
        key=lambda m: (
            int((m.get("shear") or {}).get("stirrup_diam_mm", 8) or 8) ** 2
            / max(50, int((m.get("shear") or {}).get("s_support_mm", 150) or 150))
        ),
    ).get("shear") or {}
    for m in members:
        sh = m.get("shear")
        if isinstance(sh, dict):
            for fld in ("stirrup_diam_mm", "legs", "s_support_mm", "s_midspan_mm", "label"):
                if fld in gov_sh:
                    sh[fld] = copy.deepcopy(gov_sh[fld])
        m["typical_group_code"] = group_code


def _merge_column_group_envelope(members: List[Dict[str, Any]], group_code: str) -> None:
    if not members:
        return
    gov_c = max(members, key=lambda m: float(m.get("As_total_prov_mm2", 0.0) or 0.0))
    for m in members:
        for fld in ("rebar_count", "rebar_diam_mm", "rebar_label", "As_total_prov_mm2", "stirrup_label"):
            if fld in gov_c:
                m[fld] = copy.deepcopy(gov_c[fld])
        m["typical_group_code"] = group_code


def _merge_foundation_group_envelope(members: List[Dict[str, Any]], group_code: str) -> None:
    if not members:
        return
    gov_f = max(
        members,
        key=lambda m: (
            float(m.get("L_m", 0.0) or 0.0) * float(m.get("B_m", 0.0) or 0.0),
            int(m.get("pile_count", 0) or 0),
            float(m.get("As_x_prov_mm2", m.get("As_x_prov_mm2_m", 0.0)) or 0.0),
        ),
    )
    for m in members:
        for fld in (
            "rebar_x_label", "rebar_y_label", "rebar_x_diam_mm", "rebar_x_spacing_mm",
            "rebar_y_diam_mm", "rebar_y_spacing_mm", "As_x_prov_mm2", "As_y_prov_mm2",
            "top_rebar_x_label", "top_rebar_y_label",
        ):
            if fld in gov_f:
                m[fld] = copy.deepcopy(gov_f[fld])
        m["typical_group_code"] = group_code


def _cluster_by_tolerance(items: List[Dict[str, Any]], score_fn, tol_pct: float = 0.22) -> List[List[Dict[str, Any]]]:
    """Gom cụm các cấu kiện đã sắp tăng dần theo score sao cho trong mỗi cụm (max - min)/max <= tol_pct."""
    if not items:
        return []
    ordered = sorted(items, key=score_fn)
    clusters: List[List[Dict[str, Any]]] = [[ordered[0]]]
    for it in ordered[1:]:
        cur = clusters[-1]
        s_min = max(1.0, score_fn(cur[0]))
        s_now = max(1.0, score_fn(it))
        if (s_now - s_min) / max(s_now, 1.0) <= tol_pct:
            cur.append(it)
        else:
            clusters.append([it])
    return clusters


def build_grouped_results_pa1_similarity(
    results: ProjectResults,
    tolerance_pct: float = 0.22,
) -> Tuple[ProjectResults, List[Dict[str, Any]]]:
    """
    Phương án 1: Gom nhóm cấu kiện điển hình theo Tiết diện & Nội lực gần nhau (D1/D2, C1/C2, M1/M2...).
    Giữ nguyên kết quả gốc, trả về (grouped_results_copy, group_catalog_rows).
    """
    res_g = copy.deepcopy(results)
    catalog: List[Dict[str, Any]] = []

    # 1. Dầm khung theo (b_mm, h_mm) + cụm nội lực/thép
    beam_by_sec: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for bm in res_g.beam_results:
        key = (int(bm.get("b_mm", 200) or 200), int(bm.get("h_mm", 400) or 400))
        beam_by_sec.setdefault(key, []).append(bm)
    d_seq = 1
    for (b_mm, h_mm), b_list in sorted(beam_by_sec.items()):
        for cl in _cluster_by_tolerance(b_list, _beam_envelope_as, tol_pct=tolerance_pct):
            code = f"D{d_seq}"
            _merge_beam_group_envelope(cl, code)
            rep = cl[0]
            catalog.append(
                {
                    "Nhóm điển hình": code,
                    "Loại cấu kiện": "Dầm khung",
                    "Tiết diện (mm)": f"{b_mm}×{h_mm}",
                    "Số lượng gộp": len(cl),
                    "Phạm vi tầng": ", ".join(sorted({str(x.get("story_name", "")) for x in cl})),
                    "Thép đại diện (bao)": f"Gối {rep['top_left']['rebar_label']} | Nhịp {rep['bot_mid']['rebar_label']} | Đai {rep['shear']['label']}",
                }
            )
            d_seq += 1

    # 2. Cột khung theo (b_mm, h_mm) + cụm thép
    col_by_sec: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
    for cl_r in res_g.column_results:
        key = (int(cl_r.get("b_mm", 200) or 200), int(cl_r.get("h_mm", 300) or 300))
        col_by_sec.setdefault(key, []).append(cl_r)
    c_seq = 1
    for (b_mm, h_mm), c_list in sorted(col_by_sec.items()):
        for cl in _cluster_by_tolerance(c_list, lambda x: float(x.get("As_total_prov_mm2", 0.0) or 0.0), tol_pct=tolerance_pct):
            code = f"C{c_seq}"
            _merge_column_group_envelope(cl, code)
            rep = cl[0]
            catalog.append(
                {
                    "Nhóm điển hình": code,
                    "Loại cấu kiện": "Cột khung",
                    "Tiết diện (mm)": f"{b_mm}×{h_mm}",
                    "Số lượng gộp": len(cl),
                    "Phạm vi tầng": ", ".join(sorted({str(x.get("story_name", "")) for x in cl})),
                    "Thép đại diện (bao)": f"{rep.get('rebar_label', '')} | Đai {rep.get('stirrup_label', '')}",
                }
            )
            c_seq += 1

    # 3. Móng theo (loại móng, L_m, B_m, H_m)
    fnd_by_sec: Dict[Tuple[str, float, float, float], List[Dict[str, Any]]] = {}
    for fd in res_g.foundation_results:
        key = (
            str(fd.get("foundation_type", "")),
            round(float(fd.get("L_m", 0.0) or 0.0), 1),
            round(float(fd.get("B_m", 0.0) or 0.0), 1),
            round(float(fd.get("H_m", 0.0) or 0.0), 2),
        )
        fnd_by_sec.setdefault(key, []).append(fd)
    m_seq = 1
    for (ft, lm, bm_m, hm), f_list in sorted(fnd_by_sec.items()):
        code = f"M{m_seq}"
        _merge_foundation_group_envelope(f_list, code)
        rep = f_list[0]
        catalog.append(
            {
                "Nhóm điển hình": code,
                "Loại cấu kiện": ft or "Móng",
                "Tiết diện (mm)": f"{int(lm*1000)}×{int(bm_m*1000)}×H{int(hm*1000)}",
                "Số lượng gộp": len(f_list),
                "Phạm vi tầng": "Phần Móng",
                "Thép đại diện (bao)": f"X: {rep.get('rebar_x_label', '')} | Y: {rep.get('rebar_y_label', '')}",
            }
        )
        m_seq += 1

    return res_g, catalog


def build_grouped_results_pa2_by_story(
    results: ProjectResults,
    tolerance_pct: float = 0.25,
) -> Tuple[ProjectResults, List[Dict[str, Any]]]:
    """
    Phương án 2: Tự gom nhóm cấu kiện theo TỪNG TẦNG (đợt đổ bê tông) để gia công & tối ưu cắt thép 11.7m riêng cho từng tầng.
    """
    res_g = copy.deepcopy(results)
    catalog: List[Dict[str, Any]] = []

    # 1. Gom Dầm trong từng tầng theo tiết diện + dung sai thép trong tầng
    beam_by_story: Dict[Tuple[str, int, int], List[Dict[str, Any]]] = {}
    for bm in res_g.beam_results:
        key = (str(bm.get("story_name", "Tầng 1")), int(bm.get("b_mm", 200) or 200), int(bm.get("h_mm", 400) or 400))
        beam_by_story.setdefault(key, []).append(bm)
    for (st_name, b_mm, h_mm), b_list in sorted(beam_by_story.items()):
        for ci, cl in enumerate(_cluster_by_tolerance(b_list, _beam_envelope_as, tol_pct=tolerance_pct), 1):
            code = f"D-{st_name}-{ci}"
            _merge_beam_group_envelope(cl, code)
            rep = cl[0]
            catalog.append(
                {
                    "Nhóm điển hình": code,
                    "Loại cấu kiện": "Dầm theo tầng",
                    "Tiết diện (mm)": f"{b_mm}×{h_mm}",
                    "Số lượng gộp": len(cl),
                    "Phạm vi tầng": st_name,
                    "Thép đại diện (bao)": f"Gối {rep['top_left']['rebar_label']} | Nhịp {rep['bot_mid']['rebar_label']} | Đai {rep['shear']['label']}",
                }
            )

    # 2. Gom Cột trong từng tầng
    col_by_story: Dict[Tuple[str, int, int], List[Dict[str, Any]]] = {}
    for cl_r in res_g.column_results:
        key = (str(cl_r.get("story_name", "Tầng 1")), int(cl_r.get("b_mm", 200) or 200), int(cl_r.get("h_mm", 300) or 300))
        col_by_story.setdefault(key, []).append(cl_r)
    for (st_name, b_mm, h_mm), c_list in sorted(col_by_story.items()):
        for ci, cl in enumerate(_cluster_by_tolerance(c_list, lambda x: float(x.get("As_total_prov_mm2", 0.0) or 0.0), tol_pct=tolerance_pct), 1):
            code = f"C-{st_name}-{ci}"
            _merge_column_group_envelope(cl, code)
            rep = cl[0]
            catalog.append(
                {
                    "Nhóm điển hình": code,
                    "Loại cấu kiện": "Cột theo tầng",
                    "Tiết diện (mm)": f"{b_mm}×{h_mm}",
                    "Số lượng gộp": len(cl),
                    "Phạm vi tầng": st_name,
                    "Thép đại diện (bao)": f"{rep.get('rebar_label', '')} | Đai {rep.get('stirrup_label', '')}",
                }
            )

    # 3. Gom Móng (thuộc đợt thi công Phần Móng)
    fnd_by_sec: Dict[Tuple[str, float, float, float], List[Dict[str, Any]]] = {}
    for fd in res_g.foundation_results:
        key = (
            str(fd.get("foundation_type", "")),
            round(float(fd.get("L_m", 0.0) or 0.0), 1),
            round(float(fd.get("B_m", 0.0) or 0.0), 1),
            round(float(fd.get("H_m", 0.0) or 0.0), 2),
        )
        fnd_by_sec.setdefault(key, []).append(fd)
    for mi, ((ft, lm, bm_m, hm), f_list) in enumerate(sorted(fnd_by_sec.items()), 1):
        code = f"M-MONG-{mi}"
        _merge_foundation_group_envelope(f_list, code)
        rep = f_list[0]
        catalog.append(
            {
                "Nhóm điển hình": code,
                "Loại cấu kiện": ft or "Móng",
                "Tiết diện (mm)": f"{int(lm*1000)}×{int(bm_m*1000)}×H{int(hm*1000)}",
                "Số lượng gộp": len(f_list),
                "Phạm vi tầng": "Phần Móng",
                "Thép đại diện (bao)": f"X: {rep.get('rebar_x_label', '')} | Y: {rep.get('rebar_y_label', '')}",
            }
        )

    return res_g, catalog


def _infer_bbs_item_story_bucket(item: RebarMarkItem, story_names: List[str]) -> str:
    """Phân loại 1 thanh BBS vào đúng đợt đổ bê tông / tầng để chạy cắt thép 11.7m riêng theo tầng."""
    grp = str(item.component_group or "").lower()
    el = str(item.element_name or "")
    el_low = el.lower()
    if any(k in grp for k in ("móng", "đà kiềng", "cổ cột", "hầm", "cọc")) or any(k in el_low for k in ("móng", "đà kiềng", "cổ cột", "hầm", "bể")):
        return "Phần Móng & Ngầm"
    for st in story_names:
        if st and st.lower() in el_low:
            return st
    if "mái" in el_low:
        return "Tầng Mái"
    if "thang" in grp or "thang" in el_low or "lanh tô" in el_low:
        return "Cầu thang & Phụ"
    return story_names[0] if story_names else "Tầng 1"


def optimize_rebar_cutting_by_story(
    items: List[RebarMarkItem],
    story_names: List[str],
) -> Dict[str, Any]:
    """
    Chạy tối ưu cắt thép 11.7m RIÊNG CHO TỪNG TẦNG / ĐỢT THI CÔNG rồi tổng hợp toàn công trình.
    Trả về cùng cấu trúc `optimize_rebar_cutting` kèm bảng `per_story_rows` chi tiết theo từng tầng.
    """
    buckets: Dict[str, List[RebarMarkItem]] = {}
    for it in items:
        bk = _infer_bbs_item_story_bucket(it, story_names)
        buckets.setdefault(bk, []).append(it)

    ordered_keys = ["Phần Móng & Ngầm"] + list(story_names) + ["Tầng Mái", "Cầu thang & Phụ"]
    for k in buckets:
        if k not in ordered_keys:
            ordered_keys.append(k)

    agg_by_diam: Dict[str, Dict[str, Any]] = {}
    all_patterns: List[Dict[str, Any]] = []
    per_story_rows: List[Dict[str, Any]] = []
    lap_notes: List[str] = []

    tot_des = tot_pur = tot_reus = tot_scr = 0.0

    for bk in ordered_keys:
        sub_items = buckets.get(bk)
        if not sub_items:
            continue
        sub_cut = optimize_rebar_cutting(sub_items)
        st_tots = sub_cut["totals"]
        tot_des += float(st_tots["design_kg"])
        tot_pur += float(st_tots["purchase_kg"])
        tot_reus += float(st_tots["reusable_kg"])
        tot_scr += float(st_tots["scrap_kg"])
        lap_notes.extend(sub_cut.get("lap_notes") or [])

        per_story_rows.append(
            {
                "Đợt / Tầng thi công": bk,
                "Số hiệu SH": len(sub_items),
                "KL thiết kế (kg)": round(float(st_tots["design_kg"]), 1),
                "KL cần mua 11.7m (kg)": round(float(st_tots["purchase_kg"]), 1),
                "Đề-xê tái dùng (kg)": round(float(st_tots["reusable_kg"]), 1),
                "Phế liệu cắt (kg)": round(float(st_tots["scrap_kg"]), 1),
                "Hao hụt cắt (%)": round(float(st_tots["overall_waste_pct"]), 2),
            }
        )

        for r in sub_cut.get("summary_rows") or []:
            dk = str(r["Đường kính"])
            if dk not in agg_by_diam:
                agg_by_diam[dk] = {
                    "Đường kính": dk,
                    "Quy cách": r["Quy cách"],
                    "Số cây 11.7m cần mua": 0,
                    "Tổng dài TK (m)": 0.0,
                    "KL thiết kế (kg)": 0.0,
                    "KL cần mua (kg)": 0.0,
                    "Đề-xê tái dùng (kg)": 0.0,
                    "Phế liệu cắt (kg)": 0.0,
                    "Hao hụt tổng (%)": 0.0,
                }
            agg_by_diam[dk]["Số cây 11.7m cần mua"] += int(r["Số cây 11.7m cần mua"])
            agg_by_diam[dk]["Tổng dài TK (m)"] = round(agg_by_diam[dk]["Tổng dài TK (m)"] + float(r["Tổng dài TK (m)"]), 2)
            agg_by_diam[dk]["KL thiết kế (kg)"] = round(agg_by_diam[dk]["KL thiết kế (kg)"] + float(r["KL thiết kế (kg)"]), 2)
            agg_by_diam[dk]["KL cần mua (kg)"] = round(agg_by_diam[dk]["KL cần mua (kg)"] + float(r["KL cần mua (kg)"]), 2)
            agg_by_diam[dk]["Đề-xê tái dùng (kg)"] = round(agg_by_diam[dk]["Đề-xê tái dùng (kg)"] + float(r["Đề-xê tái dùng (kg)"]), 2)
            agg_by_diam[dk]["Phế liệu cắt (kg)"] = round(agg_by_diam[dk]["Phế liệu cắt (kg)"] + float(r["Phế liệu cắt (kg)"]), 2)

        for pat in sub_cut.get("cutting_patterns") or []:
            p_copy = dict(pat)
            p_copy["Tổ hợp cắt"] = f"[{bk}] {pat['Tổ hợp cắt']}"
            all_patterns.append(p_copy)

    summary_rows: List[Dict[str, Any]] = []
    for dk in sorted(agg_by_diam.keys(), key=lambda x: int(x.replace("Ø", ""))):
        r = agg_by_diam[dk]
        des = max(r["KL thiết kế (kg)"], 1e-6)
        r["Hao hụt tổng (%)"] = round(100.0 * max(0.0, r["KL cần mua (kg)"] - r["KL thiết kế (kg)"]) / des, 2)
        summary_rows.append(r)

    tot_waste_kg = round(max(0.0, tot_pur - tot_des), 2)
    overall_waste_pct = round(100.0 * tot_waste_kg / max(tot_des, 1e-6), 2)
    net_scrap_pct = round(100.0 * tot_scr / max(tot_des, 1e-6), 2)

    return {
        "stock_len_m": 11.70,
        "summary_rows": summary_rows,
        "cutting_patterns": all_patterns,
        "per_story_rows": per_story_rows,
        "lap_notes": lap_notes,
        "totals": {
            "design_kg": round(tot_des, 2),
            "purchase_kg": round(tot_pur, 2),
            "reusable_kg": round(tot_reus, 2),
            "scrap_kg": round(tot_scr, 2),
            "waste_kg": tot_waste_kg,
            "overall_waste_pct": overall_waste_pct,
            "net_scrap_pct": net_scrap_pct,
        },
    }


def _gen_bbs(info: ProjectInfo, results: ProjectResults, cfg: BOQSettings) -> List[RebarMarkItem]:
    return generate_project_bbs_items(
        info,
        results,
        tie_beam_b_mm=int(cfg.tie_beam_b_mm),
        tie_beam_h_mm=int(cfg.tie_beam_h_mm),
        tie_beam_d_mm=int(cfg.tie_beam_rebar_diam_mm),
        num_lintels_per_floor=int(getattr(cfg, "num_lintels_per_floor", 4) or 4),
    )


def compare_grouping_options(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[BOQSettings] = None,
    steel_unit_price_vnd_kg: float = _DEFAULT_STEEL_PRICE_VND_KG,
) -> Dict[str, Any]:
    """
    Chạy song song Phương án 1 (Gom theo tiết diện & nội lực gần nhau) và Phương án 2 (Gom & cắt tối ưu theo từng tầng),
    kèm mốc tham chiếu gốc để so sánh định lượng và tự động đề xuất phương án tối ưu nhất đưa vào hồ sơ.
    """
    cfg = boq_settings or BOQSettings()
    story_names = [s.name for s in (info.stories or [])]

    # 1. Phương án Gốc (chưa gom)
    bbs_orig = _gen_bbs(info, results, cfg)
    cut_orig = optimize_rebar_cutting(bbs_orig)

    # 2. Phương án 1: Gom điển hình theo Tiết diện & Nội lực gần nhau
    res_pa1, cat_pa1 = build_grouped_results_pa1_similarity(results)
    bbs_pa1 = _gen_bbs(info, res_pa1, cfg)
    cut_pa1 = optimize_rebar_cutting(bbs_pa1)

    # 3. Phương án 2: Gom theo Từng tầng & Tối ưu cắt 11.7m riêng từng tầng
    res_pa2, cat_pa2 = build_grouped_results_pa2_by_story(results)
    bbs_pa2 = _gen_bbs(info, res_pa2, cfg)
    cut_pa2 = optimize_rebar_cutting_by_story(bbs_pa2, story_names)

    def _pack_row(mode: str, label: str, n_groups: int, n_marks: int, cut_d: Dict[str, Any], convenience: str) -> Dict[str, Any]:
        t = cut_d["totals"]
        pur_kg = float(t["purchase_kg"])
        des_kg = float(t["design_kg"])
        cost_vnd = round(pur_kg * float(steel_unit_price_vnd_kg), 0)
        return {
            "mode": mode,
            "Phương án": label,
            "Số nhóm điển hình": n_groups,
            "Số hiệu SH": n_marks,
            "KL Thiết kế (kg)": round(des_kg, 1),
            "KL Mua cây 11.7m (kg)": round(pur_kg, 1),
            "Đề-xê tái dùng (kg)": round(float(t["reusable_kg"]), 1),
            "Phế liệu cắt (kg)": round(float(t["scrap_kg"]), 1),
            "Hao hụt cắt (%)": round(float(t["overall_waste_pct"]), 2),
            "Chi phí thép dự kiến (VNĐ)": int(cost_vnd),
            "Thuận tiện thi công": convenience,
        }

    row_orig = _pack_row("original", "Tham chiếu: Thiết kế chi tiết (chưa gom)", len(results.beam_results) + len(results.column_results) + len(results.foundation_results), len(bbs_orig), cut_orig, "Nhiều chủng loại nhất")
    row_pa1 = _pack_row("pa1_similarity", "PA1 — Gom điển hình theo Tiết diện & Nội lực", len(cat_pa1), len(bbs_pa1), cut_pa1, "Ít chủng loại nhất, dễ kiểm soát bản vẽ")
    row_pa2 = _pack_row("pa2_by_story", "PA2 — Gom theo Từng tầng & Cắt tối ưu từng tầng", len(cat_pa2), len(bbs_pa2), cut_pa2, "Cắt cuốn chiếu đúng từng đợt đổ BT tầng")

    # Đề xuất phương án tối ưu giữa PA1 và PA2
    cost1 = row_pa1["Chi phí thép dự kiến (VNĐ)"]
    cost2 = row_pa2["Chi phí thép dự kiến (VNĐ)"]
    diff_vnd = abs(cost1 - cost2)
    rel_diff_pct = (diff_vnd / max(min(cost1, cost2), 1.0)) * 100.0

    if cost2 <= cost1 and (cost1 - cost2 > 0 or info.num_stories >= 3):
        rec_mode = "pa2_by_story"
        rec_reason = (
            f"Đề xuất **Phương án 2 (Gom & cắt thép theo từng tầng)**: tiết kiệm {cost1 - cost2:+,.0f} đ so với PA1 "
            f"(KL mua {row_pa2['KL Mua cây 11.7m (kg)']:,.1f} kg, hao hụt {row_pa2['Hao hụt cắt (%)']:.2f}%), "
            f"đồng thời tối ưu bãi gia công cuốn chiếu theo đúng từng đợt đổ bê tông tầng."
        )
    elif rel_diff_pct <= 1.5 and info.num_stories >= 3:
        rec_mode = "pa2_by_story"
        rec_reason = (
            f"Đề xuất **Phương án 2 (Gom & cắt thép theo từng tầng)**: chi phí gần tương đương PA1 (chênh chỉ {rel_diff_pct:.2f}% ≈ {diff_vnd:,.0f} đ) "
            f"nhưng công trình {info.num_stories} tầng thi công cuốn chiếu từng sàn nên cắt thép riêng từng tầng giảm nhầm lẫn và tồn kho tại công trường."
        )
    else:
        rec_mode = "pa1_similarity"
        rec_reason = (
            f"Đề xuất **Phương án 1 (Gom điển hình theo Tiết diện & Nội lực)**: tiết kiệm {cost2 - cost1:+,.0f} đ so với PA2 "
            f"(KL mua {row_pa1['KL Mua cây 11.7m (kg)']:,.1f} kg, hao hụt {row_pa1['Hao hụt cắt (%)']:.2f}%) "
            f"và giảm gọn còn {row_pa1['Số nhóm điển hình']} nhóm cấu kiện điển hình."
        )

    return {
        "recommended_mode": rec_mode,
        "recommended_label": GROUPING_MODE_LABELS[rec_mode],
        "recommended_reason": rec_reason,
        "comparison_rows": [row_pa1, row_pa2, row_orig],
        "options": {
            "original": {"results": results, "catalog": [], "bbs_items": bbs_orig, "cutting": cut_orig, "row": row_orig},
            "pa1_similarity": {"results": res_pa1, "catalog": cat_pa1, "bbs_items": bbs_pa1, "cutting": cut_pa1, "row": row_pa1},
            "pa2_by_story": {"results": res_pa2, "catalog": cat_pa2, "bbs_items": bbs_pa2, "cutting": cut_pa2, "row": row_pa2},
        },
    }


def _apply_cutting_to_boq_report(
    report: BOQReport,
    bbs_items: List[RebarMarkItem],
    cut_res: Dict[str, Any],
    grouping_mode: str,
    results_target: ProjectResults,
    info: Optional[ProjectInfo] = None,
) -> Dict[str, Any]:
    """Đồng bộ 100% KPI, bảng đường kính, bảng chi tiết rebar_items, bảng theo tầng story_summary_table & boq_summary."""
    tots = cut_res["totals"]
    old_gross_kg = float(report.kpi.get("total_rebar_gross_kg", 0.0) or 0.0)
    new_net_kg = round(float(tots["design_kg"]), 1)
    new_gross_kg = round(float(tots["purchase_kg"]), 1)

    stir_grade = info.materials.stirrup_rebar_grade if info is not None else "CB240-T"
    slab_grade = info.materials.slab_rebar_grade if info is not None else "CB300-V"
    main_grade = info.materials.main_rebar_grade if info is not None else "CB400-V"

    new_diam_table: List[Dict[str, Any]] = []
    new_rebar_by_diam: Dict[str, float] = {}
    for r in cut_res.get("summary_rows") or []:
        lbl = str(r["Đường kính"])
        d_mm = int(lbl.replace("Ø", ""))
        des_kg = round(float(r.get("KL thiết kế (kg)", r["KL cần mua (kg)"])), 1)
        pur_kg = round(float(r["KL cần mua (kg)"]), 1)
        des_len = round(float(r.get("Tổng dài TK (m)", 0.0)), 1)
        n_bars = int(r["Số cây 11.7m cần mua"])
        uw = REBAR_CATALOG[d_mm].weight_kg_per_m if d_mm in REBAR_CATALOG else get_rebar_unit_weight(d_mm)
        if d_mm <= COILED_MAX_DIAMETER_MM:
            kind_lbl = f"Thép cuộn ({stir_grade})"
            order_str = f"{pur_kg:,.1f} kg (cuộn)"
        else:
            grade_lbl = slab_grade if d_mm <= 10 else main_grade
            kind_lbl = f"Thép cây 11.7m ({grade_lbl})"
            order_str = f"{n_bars:,} cây 11.7m"
        pct = round(pur_kg / max(new_gross_kg, 1e-6) * 100.0, 1)
        new_rebar_by_diam[lbl] = pur_kg
        new_diam_table.append(
            {
                "Đường kính": lbl,
                "Loại thép": kind_lbl,
                "Trọng lượng riêng (kg/m)": uw,
                "Tổng chiều dài (m)": des_len,
                "Quy đổi đặt hàng": order_str,
                "Khối lượng tịnh (kg)": des_kg,
                "Khối lượng tổng (kg)": pur_kg,
                "Tỷ trọng (%)": pct,
            }
        )

    # Bù sai số làm tròn 0.1 kg vào đường kính lớn nhất để sum(rebar_diameter_table) == new_gross_kg
    if new_diam_table:
        cur_d_sum = round(sum(float(x["Khối lượng tổng (kg)"]) for x in new_diam_table), 1)
        diff_d = round(new_gross_kg - cur_d_sum, 1)
        if abs(diff_d) >= 0.1:
            big_d = max(new_diam_table, key=lambda x: float(x["Khối lượng tổng (kg)"]))
            big_d["Khối lượng tổng (kg)"] = round(max(0.0, float(big_d["Khối lượng tổng (kg)"]) + diff_d), 1)
            new_rebar_by_diam[big_d["Đường kính"]] = big_d["Khối lượng tổng (kg)"]

    report.rebar_by_diameter_kg = new_rebar_by_diam
    report.rebar_diameter_table = new_diam_table
    setattr(report, "rebar_by_diameter_gross", dict(new_rebar_by_diam))

    # Đồng bộ bảng chi tiết cấu kiện (report.rebar_items) khớp 100% tổng KL đặt mua BBS 11.7m
    if report.rebar_items:
        old_sum_net = sum(float(it.net_qty or 0.0) for it in report.rebar_items)
        old_sum_gross = sum(float(it.gross_qty or 0.0) for it in report.rebar_items)
        if old_sum_net > 1e-3 and old_sum_gross > 1e-3:
            sc_net = new_net_kg / old_sum_net
            sc_gross = new_gross_kg / old_sum_gross
            mode_short = {"pa1_similarity": "PA1", "pa2_by_story": "PA2"}.get(grouping_mode, "Gốc")
            for it in report.rebar_items:
                it.net_qty = round(float(it.net_qty or 0.0) * sc_net, 1)
                it.gross_qty = round(float(it.gross_qty or 0.0) * sc_gross, 1)
                it.waste_pct = round(((it.gross_qty / max(it.net_qty, 1e-6)) - 1.0) * 100.0, 2)
                base_note = str(it.formula_note or "").split(" [Đồng bộ BBS 11.7m")[0]
                it.formula_note = f"{base_note} [Đồng bộ BBS 11.7m ({mode_short}): k_tịnh={sc_net:.3f}, k_mua={sc_gross:.3f}]"
        cur_g_sum = round(sum(float(it.gross_qty or 0.0) for it in report.rebar_items), 1)
        diff_g = round(new_gross_kg - cur_g_sum, 1)
        if abs(diff_g) >= 0.1:
            biggest = max(report.rebar_items, key=lambda x: float(x.gross_qty or 0.0))
            biggest.gross_qty = round(max(0.0, float(biggest.gross_qty or 0.0) + diff_g), 1)
            biggest.waste_pct = round(((biggest.gross_qty / max(biggest.net_qty, 1e-6)) - 1.0) * 100.0, 2)
            biggest.formula_note = f"{biggest.formula_note} (bù làm tròn {diff_g:+.1f} kg)"

    # Tổng hợp lại cột Cốt thép theo tầng trực tiếp từ report.rebar_items (lệch = 0.0 kg so với KPI)
    if report.story_summary_table and report.rebar_items:
        rebar_by_lvl: Dict[str, float] = {}
        for it in report.rebar_items:
            rebar_by_lvl[it.story_name] = round(rebar_by_lvl.get(it.story_name, 0.0) + float(it.gross_qty or 0.0), 1)
        seen_lvls = set()
        for r in report.story_summary_table:
            lvl_k = str(r.get("Hạng mục / Tầng", ""))
            seen_lvls.add(lvl_k)
            new_r_kg = round(rebar_by_lvl.get(lvl_k, 0.0), 1)
            c_m3 = float(r.get("Bê tông (m³)", 0.0) or 0.0)
            r["Cốt thép (kg)"] = new_r_kg
            r["Hàm lượng thép (kg/m³ BT)"] = round(new_r_kg / c_m3, 1) if c_m3 > 1e-3 else 0.0
        for lvl_k, val_kg in rebar_by_lvl.items():
            if lvl_k not in seen_lvls and val_kg > 0.0:
                report.story_summary_table.append(
                    {
                        "Hạng mục / Tầng": lvl_k,
                        "Bê tông (m³)": 0.0,
                        "Cốt thép (kg)": val_kg,
                        "Ván khuôn (m²)": 0.0,
                        "Hàm lượng thép (kg/m³ BT)": 0.0,
                    }
                )

    floor_m2 = max(1.0, float(report.kpi.get("total_floor_area_m2", 1.0) or 1.0))
    conc_m3 = float(report.kpi.get("total_concrete_gross_m3", 0.0) or 0.0)
    report.kpi["total_rebar_net_kg"] = new_net_kg
    report.kpi["total_rebar_gross_kg"] = new_gross_kg
    report.kpi["rebar_kg_per_m2"] = round(new_gross_kg / floor_m2, 1)
    report.kpi["rebar_kg_per_m3_conc"] = round(new_gross_kg / conc_m3, 1) if conc_m3 > 0 else 0.0
    report.kpi["grouping_mode"] = grouping_mode
    report.kpi["grouping_label"] = GROUPING_MODE_LABELS.get(grouping_mode, grouping_mode)

    results_target.boq_summary.total_rebar_kg = new_gross_kg
    results_target.boq_summary.rebar_by_diameter_kg = dict(new_rebar_by_diam)
    results_target.boq_summary.grouping_mode = grouping_mode
    results_target.boq_summary.grouping_label = GROUPING_MODE_LABELS.get(grouping_mode, grouping_mode)
    results_target.boq_summary.rebar_design_kg = new_net_kg
    results_target.boq_summary.rebar_purchase_kg = new_gross_kg
    results_target.boq_summary.rebar_waste_pct = round(float(tots["overall_waste_pct"]), 2)
    results_target.boq_summary.sync_bbs_rebar = True

    return {
        "synced": True,
        "grouping_mode": grouping_mode,
        "grouping_label": GROUPING_MODE_LABELS.get(grouping_mode, grouping_mode),
        "n_marks": len(bbs_items),
        "old_boq_gross_kg": round(old_gross_kg, 1),
        "new_bbs_net_kg": new_net_kg,
        "new_bbs_purchase_kg": new_gross_kg,
        "overall_waste_pct": round(float(tots["overall_waste_pct"]), 2),
        "reusable_kg": round(float(tots["reusable_kg"]), 1),
        "scrap_kg": round(float(tots["scrap_kg"]), 1),
    }


def build_synchronized_boq_bundle(
    info: ProjectInfo,
    results: ProjectResults,
    boq_settings: Optional[BOQSettings] = None,
    grouping_mode: str = "original",
    sync_bbs_rebar: bool = True,
) -> Dict[str, Any]:
    """
    NGUỒN KHỐI LƯỢNG DUY NHẤT (Single Source of Truth) cho cả 3 tab:
    - Bước 5 (BOQ & BBS)
    - Bước 6 (Xuất Hồ sơ Excel / Word / PDF / DXF / QA-QC)
    - Quản Lý & Nghiệm Thu (Báo giá Phần Thô, Đối chiếu Vật tư thực nhập vs BOQ, Phân tích So sánh).
    """
    cfg = boq_settings or BOQSettings()
    mode = grouping_mode if grouping_mode in GROUPING_MODE_LABELS else "original"
    story_names = [s.name for s in (info.stories or [])]

    if mode == "pa1_similarity":
        eff_res, group_catalog = build_grouped_results_pa1_similarity(results)
    elif mode == "pa2_by_story":
        eff_res, group_catalog = build_grouped_results_pa2_by_story(results)
    else:
        eff_res, group_catalog = results, []

    report = aggregate_project_boq(info, eff_res, cfg)
    bbs_items = _gen_bbs(info, eff_res, cfg)
    cut_res = (
        optimize_rebar_cutting_by_story(bbs_items, story_names)
        if mode == "pa2_by_story"
        else optimize_rebar_cutting(bbs_items)
    )

    if sync_bbs_rebar and bbs_items:
        sync_info = _apply_cutting_to_boq_report(report, bbs_items, cut_res, mode, results, info=info)
    else:
        setattr(report, "rebar_by_diameter_gross", dict(report.rebar_by_diameter_kg))
        report.kpi["grouping_mode"] = mode
        report.kpi["grouping_label"] = GROUPING_MODE_LABELS.get(mode, mode)
        results.boq_summary.total_concrete_m3 = report.kpi["total_concrete_gross_m3"]
        results.boq_summary.total_formwork_m2 = report.kpi["total_formwork_gross_m2"]
        results.boq_summary.total_rebar_kg = report.kpi["total_rebar_gross_kg"]
        results.boq_summary.rebar_by_diameter_kg = dict(report.rebar_by_diameter_kg)
        results.boq_summary.grouping_mode = mode
        results.boq_summary.grouping_label = GROUPING_MODE_LABELS.get(mode, mode)
        results.boq_summary.sync_bbs_rebar = False
        sync_info = {"synced": False, "grouping_mode": mode, "grouping_label": GROUPING_MODE_LABELS.get(mode, mode)}

    # Đồng bộ cả Bê tông/Ván khuôn/Đất về results.boq_summary gốc (tránh trường hợp eff_res là deepcopy)
    results.boq_summary.total_earthwork_m3 = report.kpi["total_excavation_m3"]
    results.boq_summary.total_lean_concrete_m3 = report.kpi["total_lean_concrete_m3"]
    results.boq_summary.total_concrete_m3 = report.kpi["total_concrete_gross_m3"]
    results.boq_summary.total_formwork_m2 = report.kpi["total_formwork_gross_m2"]

    sig_payload = json.dumps(
        {
            "mode": mode,
            "sync_bbs": bool(sync_bbs_rebar),
            "conc": report.kpi["total_concrete_gross_m3"],
            "rebar": report.kpi["total_rebar_gross_kg"],
            "fw": report.kpi["total_formwork_gross_m2"],
            "pile": report.kpi["total_pile_length_m"],
            "cfg": asdict(cfg),
        },
        sort_keys=True,
    )
    final_sig = hashlib.md5(sig_payload.encode("utf-8")).hexdigest()[:12]
    results.boq_summary.final_sync_signature = final_sig
    report.kpi["final_sync_signature"] = final_sig

    return {
        "grouping_mode": mode,
        "grouping_label": GROUPING_MODE_LABELS[mode],
        "effective_results": eff_res,
        "group_catalog": group_catalog,
        "boq_report": report,
        "bbs_items": bbs_items,
        "cutting_result": cut_res,
        "sync_info": sync_info,
        "final_sync_signature": final_sig,
    }
