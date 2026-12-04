"""Bộ kiểm soát chất lượng hồ sơ trước khi xuất (QA/QC Gatekeeper — 8 tiêu chí TCVN)."""

from typing import Any, Dict, List, Optional, Sequence

from core.analysis.verification import verify_global_equilibrium_all_combos
from core.design.advanced_tcvn_checks import (
    check_beam_end_anchorage_tcvn5574,
    check_beam_sls_tcvn5574,
    check_column_biaxial_tcvn5574,
)
from core.loads.dead_live_load import get_default_finishing_layers
from core.analysis.load_transfer import build_full_load_transfer_report
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _is_fail_text(val: Any) -> bool:
    txt = str(val or "").upper()
    return ("KHÔNG ĐẠT" in txt) or ("KHONG DAT" in txt) or ("VƯỢT" in txt)


def evaluate_project_qa_qc(
    info: ProjectInfo,
    results: ProjectResults,
    full_res: Any = None,
    stale_parts: Optional[Sequence[str]] = None,
    finishing_layers: Optional[List[Any]] = None,
    boq_settings: Any = None,
) -> Dict[str, Any]:
    """Đánh giá đồng bộ 8 tiêu chí thẩm tra chất lượng hồ sơ từ Bước 1 đến Bước 5."""
    layers = finishing_layers if finishing_layers is not None else get_default_finishing_layers()
    stale_list = list(stale_parts or [])
    checks: List[Dict[str, Any]] = []

    # 1. Bảo toàn truyền tải trọng 4 cấp (Tab 2)
    try:
        lt_rep = build_full_load_transfer_report(info, finishing_layers=layers)
        bal_ok = bool(lt_rep.balance_ok)
        checks.append(
            {
                "code": "QC-01",
                "criterion": "Bảo toàn truyền tải trọng 4 cấp (Sàn → Dầm → Cột → Móng)",
                "status": "PASS" if bal_ok else "FAIL",
                "status_label": "✅ ĐẠT" if bal_ok else "❌ KHÔNG ĐẠT",
                "detail": (
                    f"Tổng nguồn tải = {lt_rep.total_source_des_kN:,.1f} kN | "
                    f"Sai số bảo toàn |Δ| = {lt_rep.balance_err_des_kN:.3f} kN"
                ),
                "action_hint": "Đạt yêu cầu bảo toàn tải trọng." if bal_ok else "Kiểm tra lại bố trí ô sàn/dầm ở Bước 1–2.",
            }
        )
    except Exception as exc:
        checks.append(
            {
                "code": "QC-01",
                "criterion": "Bảo toàn truyền tải trọng 4 cấp (Sàn → Dầm → Cột → Móng)",
                "status": "FAIL",
                "status_label": "❌ LỖI",
                "detail": f"Không tính được báo cáo truyền tải: {exc}",
                "action_hint": "Kiểm tra dữ liệu hình học & tải trọng ở Bước 1–2.",
            }
        )

    # 2. Cân bằng tĩnh học mô hình FEM (2D hoặc 3D theo analysis_mode ở Bước 3)
    _qc2_mode = str(getattr(full_res, "analysis_mode", "2D") or "2D").upper() if full_res is not None else "2D"
    _sf_sum = getattr(full_res, "space_frame_summary", None) if full_res is not None else None
    _has_3d_eq = (_qc2_mode == "3D") and isinstance(_sf_sum, dict) and int(_sf_sum.get("n_combos", 0) or 0) > 0
    _has_2d_eq = bool(full_res is not None and getattr(full_res, "frame_bundles", None))
    if full_res is None or (not _has_3d_eq and not _has_2d_eq):
        checks.append(
            {
                "code": "QC-02",
                "criterion": f"Cân bằng tĩnh học FEM {_qc2_mode} & đối chiếu Tab 2 ↔ Bước 3",
                "status": "PENDING",
                "status_label": "⚪ CHƯA CHẠY",
                "detail": "Chưa có kết quả phân tích FEM toàn công trình ở Bước 3.",
                "action_hint": "Vào Bước 3 bấm chạy phân tích FEM toàn công trình.",
            }
        )
    else:
        if _has_3d_eq:
            max_ef = float(_sf_sum.get("max_equilibrium_err_kN", 0.0) or 0.0)
            n_eq_combos = int(_sf_sum.get("n_combos", 0) or 0)
            eq_ok = (n_eq_combos > 0) and (abs(max_ef) <= 0.15)
        else:
            eq_all = []
            for _bun_2d in full_res.frame_bundles.values():
                eq_all.extend(verify_global_equilibrium_all_combos(_bun_2d))
            eq_ok = bool(eq_all) and all(c.ok for c in eq_all)
            max_ef = max((max(abs(c.err_Fx_kN), abs(c.err_Fy_kN)) for c in eq_all), default=0.0)
            n_eq_combos = len(eq_all)
        diff_pct = float(getattr(full_res, "lt_vs_fem_diff_pct", 0.0) or 0.0)
        sync_ok = diff_pct <= 1.5
        st_qc2 = "PASS" if (eq_ok and sync_ok) else ("WARN" if eq_ok else "FAIL")
        lbl_qc2 = "✅ ĐẠT" if st_qc2 == "PASS" else ("⚠️ LƯU Ý" if st_qc2 == "WARN" else "❌ KHÔNG ĐẠT")
        checks.append(
            {
                "code": "QC-02",
                "criterion": f"Cân bằng tĩnh học FEM {_qc2_mode} & đối chiếu Tab 2 ↔ Bước 3",
                "status": st_qc2,
                "status_label": lbl_qc2,
                "detail": (
                    f"Sai số cân bằng ΣF ≤ {max_ef:.3f} kN ({n_eq_combos} tổ hợp {_qc2_mode}) | "
                    f"Chênh lệch Tab 2 ↔ FEM = {diff_pct:.2f}%"
                ),
                "action_hint": (
                    f"Mô hình FEM {_qc2_mode} cân bằng và đồng bộ."
                    if st_qc2 == "PASS"
                    else "Kiểm tra Tab Kiểm chứng FEM ở Bước 3."
                ),
            }
        )

    # 3. Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (h_i/300) cả 2 phương X–Y
    if full_res is None:
        checks.append(
            {
                "code": "QC-03",
                "criterion": "Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (hᵢ/300)",
                "status": "PENDING",
                "status_label": "⚪ CHƯA CHẠY",
                "detail": "Chưa có kết quả chuyển vị ngang SLS-WIND ở Bước 3.",
                "action_hint": "Vào Bước 3 bấm chạy phân tích FEM toàn công trình.",
            }
        )
    else:
        lim = float(getattr(full_res, "drift_limit_mm", 0.0) or 0.0)
        dx = float(getattr(full_res, "max_drift_x_mm", 0.0) or 0.0)
        dy = float(getattr(full_res, "max_drift_y_mm", 0.0) or 0.0)
        dx_ok = bool(getattr(full_res, "drift_x_ok", dx <= lim + 1e-4))
        dy_ok = bool(getattr(full_res, "drift_y_ok", dy <= lim + 1e-4))
        eq_sm = getattr(full_res, "seismic_summary", None) or {}
        has_eq_qc = bool(getattr(full_res, "include_seismic", False) and eq_sm.get("enabled"))
        eq_dr_ok = bool(eq_sm.get("drift_ok", True)) if has_eq_qc else True
        eq_pd_ok = bool(eq_sm.get("pdelta_ok", True)) if has_eq_qc else True
        stab_sm = getattr(full_res, "stability_summary", None) or {}
        has_stab_qc = bool(stab_sm.get("enabled"))
        stab_ok = bool(stab_sm.get("ok", True)) if has_stab_qc else True
        dr_ok = dx_ok and dy_ok and eq_dr_ok and eq_pd_ok and stab_ok
        eq_detail_s = (
            f" | Động đất: max d_r·ν/h={float(eq_sm.get('max_dr_nu_ratio', 0.0)):.4f}/{float(eq_sm.get('limit_ratio', 0.005)):.4f}, "
            f"θ_PΔ={float(eq_sm.get('max_theta', 0.0)):.3f}"
            if has_eq_qc
            else ""
        ) + (
            f" | Ổn định tổng thể: K_lật={float(stab_sm.get('min_K_overturn', 0.0)):.2f}, K_trượt={float(stab_sm.get('min_K_slide', 0.0)):.2f}"
            if has_stab_qc
            else ""
        )
        checks.append(
            {
                "code": "QC-03",
                "criterion": (
                    "Chuyển vị ngang (H/500, hᵢ/300) & Động đất (d_r·ν, P-Δ)"
                    if has_eq_qc
                    else "Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (hᵢ/300)"
                ),
                "status": "PASS" if dr_ok else "FAIL",
                "status_label": "✅ ĐẠT" if dr_ok else "❌ VƯỢT GIỚI HẠN",
                "detail": f"Δ_X = {dx:.2f} mm, Δ_Y = {dy:.2f} mm / [H/500] = {lim:.2f} mm (kiểm tra cả hᵢ/300){eq_detail_s}",
                "action_hint": (
                    "Độ cứng ngang đạt TCVN 2737:2023" + (" & TCVN 9386:2012." if has_eq_qc else ".")
                    if dr_ok
                    else "Tăng tiết diện cột/dầm khung theo phương yếu ở Bước 1 rồi giải lại FEM."
                ),
            }
        )

    # 4. Đạt bền TTGH1 (ULS) & Võng/Nứt TTGH2 (SLS) toàn bộ cấu kiện (Bước 4)
    has_step4 = bool(
        results.slab_results and results.beam_results and results.column_results and results.foundation_results
    )
    if not has_step4:
        checks.append(
            {
                "code": "QC-04",
                "criterion": "Khả năng chịu tải (ULS) & Võng/Nứt (SLS) toàn bộ cấu kiện",
                "status": "PENDING",
                "status_label": "⚪ CHƯA ĐỦ",
                "detail": (
                    f"Sàn: {len(results.slab_results)} • Dầm: {len(results.beam_results)} • "
                    f"Cột: {len(results.column_results)} • Móng: {len(results.foundation_results)}"
                    + (
                        f" • {(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')}: {len(getattr(results, 'neck_column_results', None) or [])}"
                        if (getattr(results, "neck_column_results", None) or [])
                        else ""
                    )
                ),
                "action_hint": "Vào Bước 4 bấm nút Chạy đồng bộ toàn bộ Thiết kế.",
            }
        )
    else:
        from config.load_standards import IMPORTANCE_FACTORS
        _gn_qa = float(IMPORTANCE_FACTORS.get(getattr(info, "importance_class", ""), 1.0))
        failed_ids: List[str] = []
        for s in results.slab_results:
            f_est = float(s.get("est_deflection_mm", 0.0) or 0.0)
            f_all = float(s.get("allow_deflection_mm", 999.0) or 999.0)
            if _is_fail_text(s.get("overall_status")) or f_est > f_all + 1e-4 or (not bool(s.get("crack_ok", True))):
                failed_ids.append(f"Sàn {s.get('full_panel_id') or s.get('panel_id')}")

        for b in results.beam_results:
            sls_b = check_beam_sls_tcvn5574(b, info.materials.concrete_grade, info.materials.main_rebar_grade, gamma_n=_gn_qa)
            uls_fail = _is_fail_text(b.get("overall_status"))
            sls_fail = not bool(sls_b.get("overall_ok", True))
            if uls_fail or sls_fail:
                tag = " (TTGH2)" if (sls_fail and not uls_fail) else ""
                failed_ids.append(f"Dầm {b.get('beam_id')}{tag}")

        for dk in getattr(results, "tie_beam_results", None) or []:
            if _is_fail_text(dk.get("overall_status")):
                failed_ids.append(f"Đà kiềng {dk.get('beam_id')}")

        for c in results.column_results:
            bx = check_column_biaxial_tcvn5574(c, info.materials.concrete_grade, info.materials.main_rebar_grade)
            if _is_fail_text(c.get("overall_status")) or not bool(bx.get("ok", True)):
                failed_ids.append(f"Cột {c.get('col_id')}")

        _sub_role_qa = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "plinth_label": "Đà kiềng"}
        for nk in getattr(results, "neck_column_results", None) or []:
            bx_nk = check_column_biaxial_tcvn5574(nk, info.materials.concrete_grade, info.materials.main_rebar_grade)
            if _is_fail_text(nk.get("overall_status")) or not bool(bx_nk.get("ok", True)):
                failed_ids.append(f"{_sub_role_qa['col_label']} {nk.get('col_id')}")

        for f in results.foundation_results:
            if _is_fail_text(f.get("overall_status")):
                failed_ids.append(f"Móng {f.get('foundation_id')}")

        for st_r in results.stair_results or []:
            if _is_fail_text(st_r.get("overall_status")):
                failed_ids.append(f"Thang {st_r.get('stair_id', 'CT')}")

        aux_checked = [a for a in (results.aux_results or []) if a.get("kind") in ("basement", "elevator", "tank", "transfer_beam")]
        for ax_r in aux_checked:
            if _is_fail_text(ax_r.get("overall_status")):
                lbl_ax = (
                    ax_r.get("mode_label")
                    or ax_r.get("col_id")
                    or ax_r.get("elevator_id")
                    or ax_r.get("tank_type")
                    or ax_r.get("kind")
                )
                failed_ids.append(f"Phụ trợ {lbl_ax}")

        tot_el = (
            len(results.slab_results)
            + len(results.beam_results)
            + len(getattr(results, "tie_beam_results", None) or [])
            + len(results.column_results)
            + len(getattr(results, "neck_column_results", None) or [])
            + len(results.foundation_results)
            + len(results.stair_results or [])
            + len(aux_checked)
        )
        if not failed_ids:
            checks.append(
                {
                    "code": "QC-04",
                    "criterion": "Khả năng chịu tải (ULS) & Võng/Nứt (SLS) toàn bộ cấu kiện",
                    "status": "PASS",
                    "status_label": "✅ ĐẠT 100%",
                    "detail": f"Toàn bộ {tot_el}/{tot_el} cấu kiện (gồm cả {_sub_role_qa['col_label']} & {_sub_role_qa['plinth_label']}) đạt ULS & SLS.",
                    "action_hint": "Đủ điều kiện triển khai bản vẽ & bóc khối lượng.",
                }
            )
        else:
            sample_txt = ", ".join(failed_ids[:5]) + (f" (+{len(failed_ids) - 5} mục)" if len(failed_ids) > 5 else "")
            checks.append(
                {
                    "code": "QC-04",
                    "criterion": "Khả năng chịu tải (ULS) & Võng/Nứt (SLS) toàn bộ cấu kiện",
                    "status": "FAIL",
                    "status_label": f"❌ {len(failed_ids)} KHÔNG ĐẠT",
                    "detail": f"Còn {len(failed_ids)}/{tot_el} cấu kiện chưa đạt: {sample_txt}",
                    "action_hint": "Mở Bảng đề xuất nâng kích thước ở đầu Bước 4 để đồng bộ về Bước 1 và chạy lại.",
                }
            )

    # 5. Điều kiện neo thép gối dầm vào Cột biên mỏng (TCVN 5574:2018 §10.3.2)
    if not results.beam_results:
        checks.append(
            {
                "code": "QC-05",
                "criterion": "Điều kiện neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2)",
                "status": "PENDING",
                "status_label": "⚪ CHƯA CHẠY",
                "detail": "Chưa có kết quả thiết kế thép dầm ở Bước 4.",
                "action_hint": "Chạy thiết kế Bước 4 để tự động hậu kiểm neo gối biên.",
            }
        )
    else:
        anch_all = check_beam_end_anchorage_tcvn5574(info, results.beam_results)
        anch_warn = [a for a in anch_all if not a["ok"]]
        if not anch_warn:
            checks.append(
                {
                    "code": "QC-05",
                    "criterion": "Điều kiện neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2)",
                    "status": "PASS",
                    "status_label": "✅ ĐẠT",
                    "detail": f"{len(anch_all)}/{len(anch_all)} đầu gối biên đủ chiều dài neo (bẻ móc 90° theo quy định).",
                    "action_hint": "Thể hiện đúng đoạn móc đứng 90° trên bản vẽ thi công.",
                }
            )
        else:
            sample_a = ", ".join(f"{a['beam_id']}→{a['col_axis']}" for a in anch_warn[:3])
            checks.append(
                {
                    "code": "QC-05",
                    "criterion": "Điều kiện neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2)",
                    "status": "WARN",
                    "status_label": f"⚠️ {len(anch_warn)} CẦN LƯU Ý",
                    "detail": f"{len(anch_warn)}/{len(anch_all)} đầu gối vào cột mỏng chật neo ({sample_a}).",
                    "action_hint": "Hạ đường kính thép gối ≤ Ø16 (tăng số thanh) hoặc tăng mặt cột biên lên ≥ 250 mm.",
                }
            )

    # 6. Đồng bộ chữ ký dữ liệu Bước 1 -> Bước 5
    if not stale_list:
        checks.append(
            {
                "code": "QC-06",
                "criterion": "Đồng bộ dữ liệu xuyên suốt Bước 1 → Bước 5 (không xuất bản cũ)",
                "status": "PASS",
                "status_label": "✅ ĐỒNG BỘ",
                "detail": "Mọi kết quả Nội lực, Cốt thép, BOQ & BBS khớp 100% với cấu hình hiện tại.",
                "action_hint": "Sẵn sàng tải bộ hồ sơ Word, Excel BOQ, BBS & AutoCAD DXF.",
            }
        )
    else:
        checks.append(
            {
                "code": "QC-06",
                "criterion": "Đồng bộ dữ liệu xuyên suốt Bước 1 → Bước 5 (không xuất bản cũ)",
                "status": "FAIL",
                "status_label": "❌ LỆCH ĐỒNG BỘ",
                "detail": f"Các mục chưa cập nhật sau lần sửa gần nhất: {', '.join(stale_list)}",
                "action_hint": "Chạy lại Bước 3–4 trước khi xuất hồ sơ chính thức.",
            }
        )

    # 7. Lún cộng tầng (TCVN 9362:2012), Lún lệch ΔS/L ≤ 0.002 & Giằng móng lệch tâm ranh đất
    if not results.foundation_results:
        checks.append(
            {
                "code": "QC-07",
                "criterion": "Lún cộng tầng (TCVN 9362), Lún lệch ΔS/L & Giằng móng lệch tâm ranh đất",
                "status": "PENDING",
                "status_label": "⚪ CHƯA CHẠY",
                "detail": "Chưa có kết quả thiết kế nền móng ở Bước 4.",
                "action_hint": "Chạy thiết kế Móng ở Bước 4 để kiểm tra lún & lệch tâm ranh đất.",
            }
        )
    else:
        try:
            from core.design.foundation_settlement_eccentric import (
                calc_foundation_settlement_tcvn9362,
                design_eccentric_footing_and_strap_beam,
                infer_default_edge_eccentricity_m,
            )
            from models.project_model import get_effective_tie_beam_dims

            all_s = [calc_foundation_settlement_tcvn9362(info, fr, s_allow_mm=80.0) for fr in results.foundation_results]
            s_max = max((x["S_total_mm"] for x in all_s), default=0.0)
            s_min = min((x["S_total_mm"] for x in all_s), default=0.0)
            s_allow = all_s[0]["S_allow_mm"] if all_s else 80.0
            settle_ok = all(bool(x["ok"]) for x in all_s)
            min_span_mm = max(2500.0, min(info.grid.x_spans_m + info.grid.y_spans_m) * 1000.0)
            rel_diff = (s_max - s_min) / min_span_mm if len(all_s) >= 2 else 0.0
            diff_s_ok = rel_diff <= 0.002 + 1e-6

            gm_b, gm_h = get_effective_tie_beam_dims(info)
            ecc_fails: List[str] = []
            for fr in results.foundation_results:
                e_def, l_def, _ = infer_default_edge_eccentricity_m(info, fr)
                if e_def >= 0.15:
                    st_chk = design_eccentric_footing_and_strap_beam(
                        info=info,
                        found_rec=fr,
                        eccentricity_m=e_def,
                        strap_span_m=l_def,
                        strap_b_mm=gm_b,
                        strap_h_mm=gm_h,
                    )
                    if not bool(st_chk.get("strap_ok", True)):
                        ecc_fails.append(f"{fr.get('foundation_id', 'M')} (e={e_def:.2f}m)")

            if not settle_ok:
                checks.append(
                    {
                        "code": "QC-07",
                        "criterion": "Lún cộng tầng (TCVN 9362), Lún lệch ΔS/L & Giằng móng lệch tâm ranh đất",
                        "status": "FAIL",
                        "status_label": "❌ VƯỢT LÚN [S]",
                        "detail": f"Lún lớn nhất S_max = {s_max:.1f} mm > [S] = {s_allow:.0f} mm (ΔS/L = {rel_diff:.5f}).",
                        "action_hint": "Mở rộng kích thước đáy móng hoặc tăng chiều dài/số lượng cọc ở Bước 1 → Tab 5.",
                    }
                )
            elif (not diff_s_ok) or ecc_fails:
                warn_notes: List[str] = []
                if not diff_s_ok:
                    warn_notes.append(f"ΔS/L = {rel_diff:.5f} > 0.002")
                if ecc_fails:
                    warn_notes.append(f"GM ({gm_b}×{gm_h}) lệch tâm biên chưa đạt tại {', '.join(ecc_fails[:3])}")
                checks.append(
                    {
                        "code": "QC-07",
                        "criterion": "Lún cộng tầng (TCVN 9362), Lún lệch ΔS/L & Giằng móng lệch tâm ranh đất",
                        "status": "WARN",
                        "status_label": "⚠️ CẦN LƯU Ý",
                        "detail": f"S_max = {s_max:.1f}/{s_allow:.0f} mm | " + "; ".join(warn_notes),
                        "action_hint": "Vào Bước 4 → Tab Móng bấm đề xuất nâng tiết diện Giằng móng (GM) đồng bộ về Tab 5.",
                    }
                )
            else:
                checks.append(
                    {
                        "code": "QC-07",
                        "criterion": "Lún cộng tầng (TCVN 9362), Lún lệch ΔS/L & Giằng móng lệch tâm ranh đất",
                        "status": "PASS",
                        "status_label": "✅ ĐẠT",
                        "detail": (
                            f"S_max = {s_max:.1f} ≤ {s_allow:.0f} mm | ΔS/L = {rel_diff:.5f} ≤ 0.002 | "
                            f"Giằng móng ({gm_b}×{gm_h}) đạt lệch tâm ranh đất."
                        ),
                        "action_hint": "Đạt điều kiện biến dạng nền & cân bằng lệch tâm móng biên.",
                    }
                )
        except Exception as exc:
            checks.append(
                {
                    "code": "QC-07",
                    "criterion": "Lún cộng tầng (TCVN 9362), Lún lệch ΔS/L & Giằng móng lệch tâm ranh đất",
                    "status": "WARN",
                    "status_label": "⚠️ LƯU Ý",
                    "detail": f"Không kiểm tra được lún/lệch tâm tự động: {exc}",
                    "action_hint": "Kiểm tra thủ công tại Bước 4 → Tab Móng.",
                }
            )

    # 8. Đối chiếu khối lượng cốt thép BOQ Net ↔ Bảng Số hiệu thép (BBS 11.7m)
    if not has_step4:
        checks.append(
            {
                "code": "QC-08",
                "criterion": "Đối chiếu khối lượng cốt thép BOQ Net ↔ Bảng Số hiệu thép (BBS 11.7m)",
                "status": "PENDING",
                "status_label": "⚪ CHƯA CHẠY",
                "detail": "Chưa đủ dữ liệu cốt thép Bước 4 để đối chiếu BOQ ↔ BBS.",
                "action_hint": "Hoàn tất thiết kế cốt thép Bước 4.",
            }
        )
    else:
        try:
            from core.boq.boq_aggregator import aggregate_project_boq
            from core.rebar_bbs_generator import generate_project_bbs_items
            from models.project_model import get_effective_tie_beam_dims

            _tb_b, _tb_h = get_effective_tie_beam_dims(info)
            _tb_d = int(getattr(boq_settings, "tie_beam_rebar_diam_mm", getattr(info.soil, "tie_beam_rebar_diam_mm", 16)) or 16)
            _n_lin = int(getattr(boq_settings, "num_lintels_per_floor", 4) or 4) if boq_settings is not None else 4
            _boq_chk = aggregate_project_boq(info, results, boq_settings) if boq_settings is not None else aggregate_project_boq(info, results)
            _bbs_chk = generate_project_bbs_items(info, results, tie_beam_b_mm=_tb_b, tie_beam_h_mm=_tb_h, tie_beam_d_mm=_tb_d, num_lintels_per_floor=_n_lin)
            _boq_net = float(_boq_chk.kpi.get("total_rebar_net_kg", 0.0) or 0.0)
            _bbs_net = sum(float(it.total_weight_kg) for it in _bbs_chk)
            _diff_rebar_pct = abs(_bbs_net - _boq_net) / max(_boq_net, 1.0) * 100.0
            _rebar_sync_ok = _diff_rebar_pct <= 5.0
            checks.append(
                {
                    "code": "QC-08",
                    "criterion": "Đối chiếu khối lượng cốt thép BOQ Net ↔ Bảng Số hiệu thép (BBS 11.7m)",
                    "status": "PASS" if _rebar_sync_ok else "WARN",
                    "status_label": "✅ KHỚP < 5%" if _rebar_sync_ok else f"⚠️ LỆCH {_diff_rebar_pct:.1f}%",
                    "detail": f"BOQ Net = {_boq_net:,.1f} kg | BBS = {_bbs_net:,.1f} kg (chênh lệch {_diff_rebar_pct:.2f}%)",
                    "action_hint": (
                        "Khối lượng thép BOQ & BBS đồng bộ chặt chẽ (bao gồm Phần ngầm & Sàn T1)."
                        if _rebar_sync_ok
                        else "Bật đồng bộ BOQ theo BBS 11.7m ở Bước 5 trước khi xuất Excel."
                    ),
                }
            )
        except Exception as exc:
            checks.append(
                {
                    "code": "QC-08",
                    "criterion": "Đối chiếu khối lượng cốt thép BOQ Net ↔ Bảng Số hiệu thép (BBS 11.7m)",
                    "status": "WARN",
                    "status_label": "⚠️ LƯU Ý",
                    "detail": f"Chưa đối chiếu được BOQ ↔ BBS: {exc}",
                    "action_hint": "Kiểm tra lại Bước 5 (BOQ & BBS).",
                }
            )

    pass_cnt = sum(1 for c in checks if c["status"] == "PASS")
    warn_cnt = sum(1 for c in checks if c["status"] == "WARN")
    fail_cnt = sum(1 for c in checks if c["status"] == "FAIL")
    pend_cnt = sum(1 for c in checks if c["status"] == "PENDING")
    ready = (fail_cnt == 0) and (pend_cnt == 0)

    if ready and warn_cnt == 0:
        badge = f"✅ HỒ SƠ ĐẠT CHUẨN THẨM TRA ({pass_cnt}/8 tiêu chí ĐẠT)"
    elif ready:
        badge = f"⚠️ HỒ SƠ SẴN SÀNG XUẤT ({pass_cnt}/8 ĐẠT · {warn_cnt} lưu ý cấu tạo/nền móng)"
    else:
        badge = f"❌ CHƯA SẴN SÀNG XUẤT CHÍNH THỨC ({fail_cnt} không đạt · {pend_cnt} chưa chạy)"

    return {
        "checks": checks,
        "pass_count": pass_cnt,
        "warn_count": warn_cnt,
        "fail_count": fail_cnt,
        "pending_count": pend_cnt,
        "total_count": len(checks),
        "ready_for_submission": ready,
        "summary_badge": badge,
    }
