"""Ánh xạ kết quả Thiết kế Bước 4 (Đạt / Sát ngưỡng / Không đạt + Cốt thép) lên danh mục cấu kiện 3D Three.js."""

import re
from typing import Any, Dict, List, Optional, Tuple

from models.project_model import ProjectInfo, get_story_slab_level_name
from models.result_model import ProjectResults

STATUS_ORDER = {"NONE": 0, "PASS": 1, "WARN": 2, "FAIL": 3}

STATUS_LABELS = {
    "PASS": "✅ ĐẠT",
    "WARN": "⚠️ SÁT NGƯỠNG",
    "FAIL": "❌ KHÔNG ĐẠT",
    "NONE": "⚪ CHƯA THIẾT KẾ",
}


def _is_fail_status(val: Any) -> bool:
    txt = str(val or "").upper()
    return ("KHÔNG ĐẠT" in txt) or ("KHONG DAT" in txt) or ("VƯỢT" in txt)


def _worst_status(cur: str, nxt: str) -> str:
    return nxt if STATUS_ORDER.get(nxt, 0) > STATUS_ORDER.get(cur, 0) else cur


def _eval_column_record(r: Dict[str, Any]) -> Tuple[str, str, str]:
    mu = float(r.get("mu_total_pct", 0.0) or 0.0)
    eta = float(r.get("eta_factor", 1.0) or 1.0)
    n_tt = float(r.get("N_design_kN", 0.0) or 0.0)
    m_tt = float(r.get("M_design_kNm", 0.0) or 0.0)
    rebar_lbl = str(r.get("rebar_label", "") or "—")
    stir_lbl = str(r.get("stirrup_label", "") or "—")
    src = str(r.get("rebar_source", "") or "")

    if _is_fail_status(r.get("overall_status")):
        st = "FAIL"
    elif mu >= 3.2 or eta >= 1.50:
        st = "WARN"
    else:
        st = "PASS"

    rebar_sum = f"Thép dọc: {rebar_lbl} • Đai: {stir_lbl}" + (f" ({src})" if src else "")
    metric = f"μ = {mu:.2f}% • η = {eta:.2f} • N = {n_tt:.1f} kN, M = {m_tt:.1f} kN·m"
    return st, rebar_sum, metric


def _eval_beam_record(r: Dict[str, Any]) -> Tuple[str, str, str]:
    tl = r.get("top_left") or {}
    bm = r.get("bot_mid") or {}
    tr = r.get("top_right") or {}
    sh = r.get("shear") or {}
    tor = r.get("torsion") or {}

    max_mu = max(
        float(tl.get("mu_pct", 0.0) or 0.0),
        float(bm.get("mu_pct", 0.0) or 0.0),
        float(tr.get("mu_pct", 0.0) or 0.0),
    )
    max_am = max(
        float(tl.get("alpha_m", 0.0) or 0.0),
        float(bm.get("alpha_m", 0.0) or 0.0),
        float(tr.get("alpha_m", 0.0) or 0.0),
    )
    v_max = float(sh.get("V_max_kN", 0.0) or 0.0)
    qu = max(1e-6, float(sh.get("Qu_capacity_kN", 0.0) or 1e-6))
    v_ratio = v_max / qu

    sls = r.get("sls") if isinstance(r.get("sls"), dict) else {}
    sls_ok = bool(sls.get("overall_ok", r.get("sls_ok", True)))
    f_long = float(sls.get("f_long_mm", r.get("f_long_mm", 0.0)) or 0.0)
    f_all = float(sls.get("f_allow_mm", r.get("f_allow_mm", 0.0)) or 0.0)
    acrc = float(sls.get("a_crc_long_max_mm", r.get("a_crc_long_max_mm", 0.0)) or 0.0)
    role_raw = str(r.get("beam_role", "") or "").lower()
    role_tag = " [Vượt nhịp]" if role_raw == "bridging" else (" [Công-xôn]" if role_raw == "cantilever" else "")

    if _is_fail_status(r.get("overall_status")) or not sls_ok:
        st = "FAIL"
    elif max_mu >= 2.0 or max_am >= 0.36 or v_ratio >= 0.85 or (tor.get("needs_torsion_rebar") and not tor.get("ok", True)):
        st = "WARN"
    else:
        st = "PASS"

    rebar_sum = (
        f"Gối trái: {tl.get('rebar_label', '—')} | Dưới nhịp: {bm.get('rebar_label', '—')} | "
        f"Gối phải: {tr.get('rebar_label', '—')} | Đai: {sh.get('label', '—')}{role_tag}"
    )
    sls_txt = f" • Võng {f_long:.1f}/{f_all:.1f}mm, a_crc={acrc:.3f}mm" if f_all > 0.1 else ""
    metric = f"αm_max = {max_am:.3f} • μ_max = {max_mu:.2f}% • Cắt V/Qu = {v_max:.1f}/{qu:.1f} kN{sls_txt}"
    return st, rebar_sum, metric


def _eval_slab_record(r: Dict[str, Any]) -> Tuple[str, str, str]:
    f_est = float(r.get("est_deflection_mm", 0.0) or 0.0)
    f_all = max(1e-6, float(r.get("allow_deflection_mm", 20.0) or 20.0))
    def_ok = bool(r.get("deflection_ok", f_est <= f_all + 1e-4))
    ratio_f = f_est / f_all

    if _is_fail_status(r.get("overall_status")) or not def_ok:
        st = "FAIL"
    elif ratio_f >= 0.80:
        st = "WARN"
    else:
        st = "PASS"

    bs = (r.get("bot_short") or {}).get("label", "—")
    bl = (r.get("bot_long") or {}).get("label", "—")
    ts = (r.get("top_short") or {}).get("label", "—")
    rebar_sum = f"Lớp dưới: {bs} / {bl} • Thép mũ gối: {ts}"
    metric = f"Độ võng f = {f_est:.2f} / [{f_all:.1f}] mm ({ratio_f * 100:.0f}%) • q_tt = {float(r.get('q_design_kN_m2', 0.0) or 0.0):.2f} kN/m²"
    return st, rebar_sum, metric


def _eval_foundation_record(r: Dict[str, Any]) -> Tuple[str, str, str]:
    if _is_fail_status(r.get("overall_status")):
        st = "FAIL"
    elif "LƯU Ý" in str(r.get("overall_status", "")).upper():
        st = "WARN"
    else:
        st = "PASS"

    rx = str(r.get("rebar_x_label", "") or "—")
    ry = str(r.get("rebar_y_label", "") or "—")
    rebar_sum = f"Lưới đáy X/Y: {rx} / {ry}"
    if r.get("top_rebar_x_label"):
        rebar_sum += f" • Lưới trên: {r.get('top_rebar_x_label')}"
    L_m = float(r.get("L_m", 0.0) or 0.0)
    B_m = float(r.get("B_m", 0.0) or 0.0)
    H_m = float(r.get("H_m", 0.0) or 0.0)
    metric = f"Kích thước TK: {L_m:.2f}×{B_m:.2f}×{H_m:.2f} m"
    if r.get("num_piles"):
        metric += f" • {int(r['num_piles'])} cọc"
    return st, rebar_sum, metric


def _eval_stair_record(r: Dict[str, Any]) -> Tuple[str, str, str]:
    if _is_fail_status(r.get("overall_status")):
        st = "FAIL"
    else:
        st = "PASS"
    rebar_sum = f"Bản thang: {r.get('main_rebar_label', r.get('flight_rebar', '—'))} • Thép cấu tạo: {r.get('dist_rebar_label', 'Ø8a200')}"
    metric = f"Bề dày bản: {r.get('waist_mm', '—')} mm • {r.get('overall_status', 'ĐẠT')}"
    return st, rebar_sum, metric


def enrich_3d_catalog_with_design_results(
    info: ProjectInfo,
    catalog: List[Dict[str, Any]],
    results: Optional[ProjectResults],
) -> Dict[str, Any]:
    """
    Gắn trực tiếp trạng thái kiểm tra (PASS/WARN/FAIL/NONE), cốt thép & chỉ số TCVN
    vào từng phần tử trong catalog 3D Three.js.
    """
    counts = {"pass": 0, "warn": 0, "fail": 0, "none": 0, "has_design": False}
    if not catalog:
        return counts

    has_any = bool(
        results is not None
        and (
            results.column_results
            or results.beam_results
            or results.slab_results
            or results.foundation_results
            or results.stair_results
            or getattr(results, "neck_column_results", None)
            or getattr(results, "tie_beam_results", None)
        )
    )
    counts["has_design"] = has_any

    # Tạo bảng tra nhanh O(1) từ ProjectResults
    col_by_id: Dict[str, Dict[str, Any]] = {}
    neck_by_ax: Dict[str, Dict[str, Any]] = {}
    beam_by_id: Dict[str, Dict[str, Any]] = {}
    beam_by_lbl_story: Dict[Tuple[str, str], Dict[str, Any]] = {}
    tie_beams: List[Dict[str, Any]] = []
    slabs_by_lvl: Dict[str, List[Dict[str, Any]]] = {}
    fnd_by_ax: Dict[str, Dict[str, Any]] = {}
    fnd_list: List[Dict[str, Any]] = []
    stair_list: List[Dict[str, Any]] = []

    slab_lvl_to_sidx = {
        get_story_slab_level_name(info.stories, i): i for i in range(len(info.stories))
    }

    if results is not None:
        for c in results.column_results or []:
            cid = str(c.get("col_id", "")).strip()
            if cid:
                col_by_id[cid] = c
        for nk in getattr(results, "neck_column_results", None) or []:
            ax = str(nk.get("axis_label", "")).strip()
            if ax:
                neck_by_ax[ax] = nk
        for b in results.beam_results or []:
            bid = str(b.get("beam_id", "")).strip()
            if bid:
                beam_by_id[bid] = b
                base_l = re.sub(r"-T\d+$", "", bid)
                st_n = str(b.get("story_name", "")).strip()
                beam_by_lbl_story[(base_l, st_n)] = b
        tie_beams = list(getattr(results, "tie_beam_results", None) or [])
        for s in results.slab_results or []:
            slabs_by_lvl.setdefault(str(s.get("story_name", "")).strip(), []).append(s)
        for f in results.foundation_results or []:
            ax = str(f.get("axis_id", "")).strip()
            if ax:
                fnd_by_ax[ax] = f
            fnd_list.append(f)
        stair_list = list(results.stair_results or [])

    for el in catalog:
        grp = str(el.get("group", ""))
        name = str(el.get("name", ""))
        dims = str(el.get("dimensions", ""))
        st_code = "NONE"
        rebar_sum = "Chưa chạy thiết kế Bước 4"
        metric = "—"

        if has_any:
            if grp == "col":
                m = re.search(r"(C[^\s]+-T\d+)", name)
                rec = col_by_id.get(m.group(1)) if m else None
                if rec:
                    st_code, rebar_sum, metric = _eval_column_record(rec)

            elif grp == "neck":
                m = re.search(r"(?:CM|CH)-([^\s]+)", name)
                ax = m.group(1) if m else ""
                rec = neck_by_ax.get(ax) or col_by_id.get(f"C{ax}-T1")
                if rec:
                    st_code, rebar_sum, metric = _eval_column_record(rec)

            elif grp == "beam":
                if name.startswith("Đà kiềng") or name.startswith("Dầm nắp hầm"):
                    m_ax = re.search(r"Trục\s+([^\)\s]+)", name)
                    ax_lbl = m_ax.group(1) if m_ax else ""
                    dir_tag = "DK-X" if "DK-X" in name else "DK-Y"
                    matched = [
                        tb for tb in tie_beams
                        if str(tb.get("axis_label", "")) == ax_lbl
                        or str(tb.get("beam_id", "")).upper().startswith(dir_tag)
                    ]
                    if matched:
                        best_st, best_r, best_m = "PASS", "", ""
                        for tb in matched:
                            s_i, r_i, m_i = _eval_beam_record(tb)
                            if STATUS_ORDER[s_i] >= STATUS_ORDER[best_st]:
                                best_st, best_r, best_m = s_i, r_i, m_i
                        st_code, rebar_sum, metric = best_st, best_r, best_m
                else:
                    m_bm = re.match(r"^(.+?)\s+\(([^()]+)\)$", name.strip())
                    if m_bm:
                        bm_lbl, slab_lvl = m_bm.group(1).strip(), m_bm.group(2).strip()
                        s_idx = slab_lvl_to_sidx.get(slab_lvl, -1)
                        rec = None
                        if s_idx >= 0:
                            rec = beam_by_id.get(f"{bm_lbl}-T{s_idx + 1}")
                            if rec is None:
                                rec = beam_by_lbl_story.get((bm_lbl, info.stories[s_idx].name))
                        if rec is None:
                            rec = beam_by_id.get(bm_lbl)
                        if rec:
                            st_code, rebar_sum, metric = _eval_beam_record(rec)

            elif grp in ("slab", "balcony"):
                m_lv = re.search(r"—\s*(.+)$", name)
                slab_lvl = m_lv.group(1).strip() if m_lv else ""
                cands = slabs_by_lvl.get(slab_lvl, [])
                if cands:
                    rec = None
                    if grp == "balcony":
                        bc_cands = [
                            s for s in cands
                            if "ban công" in str(s.get("slab_type", "")).lower()
                            or "công-xôn" in str(s.get("slab_type", "")).lower()
                            or "bc" in str(s.get("panel_id", "")).lower()
                        ]
                        nm_lo = name.lower()
                        uid_u = str(el.get("uid", "")).upper()
                        side_tokens = (
                            ("front", ("bc-front", "bc-truoc", "trước", "mặt tiền")),
                            ("rear", ("bc-rear", "bc-sau", "sau", "hậu")),
                            ("left", ("bc-left", "bc-trai", "trái")),
                            ("right", ("bc-right", "bc-phai", "phải")),
                        )
                        target_side = ""
                        for sk, toks in side_tokens:
                            if any(t in nm_lo or t.upper() in uid_u for t in toks):
                                target_side = sk
                                break
                        if target_side and bc_cands:
                            tok_map = dict(side_tokens)[target_side]
                            rec = next(
                                (
                                    s for s in bc_cands
                                    if any(
                                        t in str(s.get("panel_id", "")).lower()
                                        or t in str(s.get("full_panel_id", "")).lower()
                                        or t in str(s.get("slab_type", "")).lower()
                                        for t in tok_map
                                    )
                                ),
                                bc_cands[0],
                            )
                        else:
                            rec = bc_cands[0] if bc_cands else cands[0]
                    else:
                        m_bay = re.search(r"Ô\s*\((\d+),(\d+)\)", name)
                        bay_k = f"{m_bay.group(1)}-{m_bay.group(2)}" if m_bay else ""
                        for s in cands:
                            if bay_k and str(s.get("bay_key", "")) == bay_k:
                                rec = s
                                break
                        if rec is None:
                            m_dim = re.search(r"Lx×Ly\s*=\s*([0-9.]+)×([0-9.]+)", dims)
                            if m_dim:
                                lx_t, ly_t = float(m_dim.group(1)), float(m_dim.group(2))
                                rec = min(
                                    cands,
                                    key=lambda s: abs(float(s.get("lx_m", 0.0) or 0.0) - lx_t)
                                    + abs(float(s.get("ly_m", 0.0) or 0.0) - ly_t),
                                )
                            else:
                                rec = cands[0]
                    if rec:
                        st_code, rebar_sum, metric = _eval_slab_record(rec)

            elif grp == "fnd":
                m_f = re.search(r"Móng M-([^\s]+)", name)
                rec = fnd_by_ax.get(m_f.group(1)) if m_f else None
                if rec is None and "Trục" in name:
                    m_tr = re.search(r"Trục\s+([^\s]+)", name)
                    tr = m_tr.group(1) if m_tr else ""
                    rec = next((f for f in fnd_list if tr and (tr in str(f.get("axis_id", "")) or tr in str(f.get("foundation_id", "")))), None)
                if rec is None and fnd_list:
                    rec = fnd_list[0]
                if rec:
                    st_code, rebar_sum, metric = _eval_foundation_record(rec)

            elif grp == "stair" and stair_list:
                best_st, best_r, best_m = "PASS", "", ""
                for sr in stair_list:
                    s_i, r_i, m_i = _eval_stair_record(sr)
                    if STATUS_ORDER[s_i] >= STATUS_ORDER[best_st]:
                        best_st, best_r, best_m = s_i, r_i, m_i
                st_code, rebar_sum, metric = best_st, best_r, best_m

        el["check_status"] = st_code
        el["status_label"] = STATUS_LABELS[st_code]
        el["rebar_summary"] = rebar_sum
        el["check_metric"] = metric
        counts[st_code.lower()] += 1

    return counts
