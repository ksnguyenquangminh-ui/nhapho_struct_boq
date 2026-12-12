"""Trang 6: Kiểm tra tổng thể đồng bộ hồ sơ và xuất Excel BOQ, Thuyết minh Word & Bản vẽ DXF."""

import hashlib
import io
import json
import re
import zipfile
from dataclasses import asdict
from datetime import datetime
from typing import Any, List

import pandas as pd
import streamlit as st

from core.boq import BOQSettings
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from core.boq.boq_aggregator import BOQReport
from core.boq.grouping_and_sync import GROUPING_MODE_LABELS, build_synchronized_boq_bundle
from core.loads.dead_live_load import get_default_finishing_layers
from core.rebar_bbs_generator import export_bbs_cutting_excel_bytes
from exporters.dxf_sketch_exporter import export_full_construction_dxf_bundle, export_sketches_to_dxf_bytes
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.pdf_report_exporter import export_qa_qc_onepage_pdf_bytes, export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.pages.p5_boq import compute_boq_sync_sig
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import render_action_button_marker, render_zone_header


def _safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", text.strip(), flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "_", cleaned)
    return cleaned or "ho_so_ket_cau"


def _compute_model_sig(info: ProjectInfo, layers: List[Any]) -> str:
    info_dict = info.to_dict()
    if isinstance(info_dict.get("soil"), dict):
        info_dict["soil"] = {
            k: v
            for k, v in info_dict["soil"].items()
            if k not in ("tie_beam_rebar_count", "tie_beam_rebar_diam_mm")
        }
    layer_payload = [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in (layers or [])]
    payload = json.dumps(
        {"project": info_dict, "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def _compute_structural_sig(info: ProjectInfo, layers: List[Any]) -> str:
    """Chữ ký hình học & tải trọng khớp 100% với _compute_structural_model_sig ở Bước 3."""
    info_dict = info.to_dict()
    for meta_k in ("project_name", "location", "client_name", "engineer_name", "created_at"):
        info_dict.pop(meta_k, None)
    if isinstance(info_dict.get("soil"), dict):
        info_dict["soil"] = {
            k: v
            for k, v in info_dict["soil"].items()
            if k not in ("tie_beam_rebar_count", "tie_beam_rebar_diam_mm")
        }
    layer_sig = (
        [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in layers]
        if layers is not None
        else []
    )
    payload = {
        "project": info_dict,
        "layers": layer_sig,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _compute_stairwell_sync_sig(sw: Any) -> str:
    """Chữ ký thông số cầu thang khớp 100% với _compute_stairwell_sync_sig ở Bước 4."""
    payload = (
        bool(sw.enabled),
        str(getattr(sw, "stair_type_code", "2_ve_chu_U")),
        int(sw.bay_ix),
        int(sw.bay_iy),
        bool(sw.full_bay),
        str(sw.span_direction),
        int(sw.start_story_index),
        int(sw.end_story_index),
        int(sw.num_steps),
        float(sw.tread_mm),
        int(sw.waist_mm),
        float(sw.flight_width_m),
        float(sw.landing_width_m),
        int(sw.landing_beam_h_mm),
        int(getattr(sw, "flight1_steps", 12)),
        int(getattr(sw, "middle_flight_steps", 3)),
        bool(getattr(sw, "has_landing_beam", True)),
        str(getattr(sw, "landing_dt_beam_id", "") or ""),
        str(getattr(sw, "dt_anchor", "Giữa") or "Giữa"),
    )
    return hashlib.md5(str(payload).encode("utf-8")).hexdigest()



def _mark_p6_downloaded(cache_sig: str, ver: int, btn_id: str) -> None:
    """Đánh dấu nút tải hồ sơ đã được bấm tải cho phiên bản số liệu hiện hành."""
    done_set = set(st.session_state.get("_p6_dl_done") or ())
    done_set.add((int(ver), str(cache_sig), str(btn_id)))
    st.session_state["_p6_dl_done"] = done_set


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    info.ensure_story_layouts()

    inject_workflow_css()
    st.header("6. Xuất Hồ sơ Kỹ thuật (Excel BOQ • Word & PDF • AutoCAD DXF đa tầng)")
    render_zone_header(
        "Kiểm soát đồng bộ & Đóng gói bộ hồ sơ kỹ thuật hoàn chỉnh",
        "auto",
        f"{info.project_name} • {info.num_stories} tầng ({info.total_floor_area_m2} m²) • {info.materials.concrete_grade} • Nội lực FEM {str(getattr(info, 'analysis_mode', '2D') or '2D').upper()}",
    )

    # Kiểm soát đồng bộ toàn tuyến Bước 1 -> Bước 4 (tách đúng chữ ký kết cấu Bước 3 & chữ ký Thang)
    model_sig = _compute_model_sig(info, layers)
    struct_sig = _compute_structural_sig(info, layers)
    stale_parts: List[str] = []

    if st.session_state.get("building_analysis") is None:
        stale_parts.append("Nội lực FEM (chưa chạy Bước 3)")
    elif st.session_state.get("_p3_solved_sig") not in (None, struct_sig):
        stale_parts.append("Nội lực FEM (Bước 3)")
    if not (results.slab_results and results.beam_results and results.column_results and results.foundation_results):
        stale_parts.append("Thiết kế Cốt thép (chưa chạy đủ Bước 4)")
    if results.slab_results and st.session_state.get("p4_slab_sync_sig") not in (None, model_sig):
        stale_parts.append("Bản sàn")
    if results.beam_results and st.session_state.get("p4_beam_sync_sig") not in (None, model_sig):
        stale_parts.append("Dầm")
    if results.column_results and st.session_state.get("p4_col_sync_sig") not in (None, model_sig):
        stale_parts.append("Cột")
    if results.foundation_results and st.session_state.get("p4_fnd_sync_sig") not in (None, model_sig):
        stale_parts.append("Móng")
    if info.stairwell.enabled:
        if not results.stair_results:
            stale_parts.append("Cầu thang (chưa tính ở Bước 4)")
        else:
            r0_st = results.stair_results[0]
            if r0_st.get("_stair_sync_sig") not in (None, _compute_stairwell_sync_sig(info.stairwell)):
                stale_parts.append("Cầu thang (đã đổi thông số Tab 1)")

    allow_stale_export = True
    if stale_parts:
        st.warning(
            f"⚠️ Các hạng mục sau chưa đồng bộ với cấu hình Tab 1 / Tab 2 hiện tại: **{', '.join(stale_parts)}**. "
            f"Nên chạy lại Bước 3–4 trước khi xuất hồ sơ chính thức để mọi con số trong Word, Excel BOQ, BBS và DXF khớp 100%."
        )
        allow_stale_export = st.checkbox(
            "✍️ Tôi đã biết có hạng mục chưa tính lại, vẫn mở khóa tải bản nháp",
            value=False,
            key=f"p6_allow_stale_{ver}", help="Xác nhận bạn đã biết có hạng mục chưa tính lại đồng bộ nhưng vẫn muốn xuất bộ hồ sơ nháp để tham khảo."
        )
    export_disabled = bool(stale_parts) and not allow_stale_export

    # Đảm bảo BOQReport, Effective Results & BBS luôn đồng bộ 100% theo Phương án gom nhóm đã chốt ở Bước 5
    boq_cfg: BOQSettings = st.session_state.get("boq_settings") or BOQSettings()
    sync_bbs_on = bool(st.session_state.get(f"p5_sync_bbs_chk_{ver}", getattr(results.boq_summary, "sync_bbs_rebar", True)))
    grouping_mode = (
        st.session_state.get("boq_grouping_mode")
        or getattr(results.boq_summary, "grouping_mode", "original")
        or "original"
    )
    expected_boq_sig = compute_boq_sync_sig(
        info, results, boq_cfg, sync_bbs_rebar=sync_bbs_on, grouping_mode=grouping_mode
    )
    boq_report: BOQReport | None = st.session_state.get("boq_report")
    final_bundle = st.session_state.get("boq_final_bundle")
    if (
        boq_report is None
        or final_bundle is None
        or st.session_state.get("boq_sync_sig") != expected_boq_sig
    ):
        final_bundle = build_synchronized_boq_bundle(
            info, results, boq_cfg, grouping_mode=grouping_mode, sync_bbs_rebar=sync_bbs_on
        )
        boq_report = final_bundle["boq_report"]
        st.session_state.boq_grouping_mode = grouping_mode
        st.session_state.boq_effective_results = final_bundle["effective_results"]
        st.session_state.boq_final_bundle = final_bundle
        st.session_state.boq_bbs_sync_info = final_bundle["sync_info"] if sync_bbs_on else None
        st.session_state.boq_report = boq_report
        st.session_state.boq_sync_sig = expected_boq_sig
    eff_results_export: ProjectResults = final_bundle["effective_results"]
    st.info(
        f"🔗 **Nguồn khối lượng chốt đồng bộ (Bước 5 BOQ ↔ Bước 6 Xuất HS ↔ Quản Lý):** "
        f"{GROUPING_MODE_LABELS.get(grouping_mode, grouping_mode)} • "
        f"Bê tông **{boq_report.kpi['total_concrete_gross_m3']:.2f} m³** • "
        f"Cốt thép **{boq_report.kpi['total_rebar_gross_kg']:,.1f} kg** • "
        f"Ván khuôn **{boq_report.kpi['total_formwork_gross_m2']:.1f} m²** "
        f"*(Mã đồng bộ: `{boq_report.kpi.get('final_sync_signature', '')}`)*"
    )

    # Bảng trạng thái hoàn thiện hồ sơ
    st.subheader("📋 Kiểm tra mức độ hoàn tất dữ liệu trước khi xuất")
    checks = [
        ("Bản sàn BTCT", len(results.slab_results), "ô sàn"),
        ("Dầm khung", len(results.beam_results), "dầm"),
        ("Cột khung", len(results.column_results), "cột"),
        ("Nền móng", len(results.foundation_results), "móng"),
        ("Cầu thang", len(results.stair_results), "bộ"),
        ("Cấu kiện phụ", len(results.aux_results), "mục"),
    ]
    cols = st.columns(len(checks))
    for col, (label, count, unit) in zip(cols, checks):
        status_icon = "✅" if count > 0 else "⚪"
        col.metric(f"{status_icon} {label}", f"{count} {unit}")

    _n_nk = len(getattr(results, "neck_column_results", None) or [])
    _n_dk = len(getattr(results, "tie_beam_results", None) or [])
    if _n_nk or _n_dk:
        _sub_role_p6 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "plinth_label": "Đà kiềng"}
        st.caption(f"🧱 Đã thiết kế đồng bộ kết cấu ngầm Bước 4: **{_n_nk} đốt {_sub_role_p6['col_label']} ({_sub_role_p6['code_prefix']})** · **{_n_dk} đoạn {_sub_role_p6['plinth_label']} (DK)**.")

    # Bảng Kiểm soát Chất lượng Hồ sơ trước khi xuất (QA/QC Gatekeeper — 8 tiêu chí TCVN)
    qa_rep = evaluate_project_qa_qc(
        info=info,
        results=eff_results_export,
        full_res=st.session_state.get("building_analysis"),
        stale_parts=stale_parts,
        finishing_layers=layers,
        boq_settings=boq_cfg,
    )
    st.subheader("🛡️ Phiếu Thẩm tra Nhanh 1 Trang (QA/QC Gatekeeper — 8 tiêu chí TCVN)")
    if qa_rep["ready_for_submission"] and qa_rep["warn_count"] == 0:
        st.success(qa_rep["summary_badge"])
    elif qa_rep["ready_for_submission"]:
        st.warning(qa_rep["summary_badge"])
    else:
        st.error(qa_rep["summary_badge"])

    # 4 thẻ KPI tổng hợp 1 trang giúp kỹ sư chốt nhanh trước khi ký xuất hồ sơ
    _qc_map = {c["code"]: c for c in qa_rep["checks"]}
    _q1, _q2, _q3, _q4 = st.columns(4, gap="small")
    _q1.metric(
        "🤖 Điểm thẩm tra QA/QC",
        f"{qa_rep['pass_count']}/{qa_rep['total_count']} ĐẠT",
        f"{qa_rep['warn_count']} lưu ý • {qa_rep['fail_count']} lỗi",
    )
    _q2.metric(
        "🤖 Bảo toàn tải & FEM",
        _qc_map.get("QC-02", {}).get("status_label", "—"),
        _qc_map.get("QC-01", {}).get("status_label", "—"),
    )
    _q3.metric(
        "🤖 Độ bền ULS / SLS",
        _qc_map.get("QC-04", {}).get("status_label", "—"),
        f"Gió: {_qc_map.get('QC-03', {}).get('status_label', '—')}",
    )
    _q4.metric(
        "🤖 Khớp thép BOQ ↔ BBS",
        _qc_map.get("QC-08", {}).get("status_label", "—"),
        f"Lún/Lệch tâm: {_qc_map.get('QC-07', {}).get('status_label', '—')}",
    )

    df_qa = pd.DataFrame(
        [
            {
                "🤖 Mã": c["code"],
                "🤖 Tiêu chí thẩm tra": c["criterion"],
                "🤖 Trạng thái": c["status_label"],
                "🤖 Kết quả kiểm định": c["detail"],
                "🤖 Khuyến nghị": c["action_hint"],
            }
            for c in qa_rep["checks"]
        ]
    )
    st.dataframe(df_qa, width="stretch", hide_index=True)

    st.divider()
    stamp = datetime.now().strftime("%Y%m%d")
    slug = _safe_slug(info.project_name)

    full_res = st.session_state.get("building_analysis")
    frame_bundle = st.session_state.get("frame_bundle")
    k_ecc = float(st.session_state.get(f"prelim_k_ecc_{ver}", st.session_state.get("prelim_k_ecc", 1.25)))

    dxf_paper_size = st.radio(
        "✍️ Khổ khung tên bản vẽ AutoCAD (.dxf — tách riêng từng tầng KC-02..KC-0N & KC-BBS):",
        ["A3", "A2"],
        horizontal=True,
        key=f"p6_dxf_paper_{ver}", help="Chọn khổ giấy khung tên tiêu chuẩn (A3 / A2 / A1) khi xuất file bản vẽ AutoCAD (.dxf) tách riêng từng tầng & KC-BBS."
    )

    # Đệm bộ file xuất theo chữ ký để không dựng lại Word/PDF/Excel/DXF/ZIP ở mỗi lần rerun trên Cloud
    export_cache_sig = hashlib.md5(
        f"{expected_boq_sig}|{model_sig}|{id(full_res)}|{id(frame_bundle)}|{k_ecc:.4f}|{stamp}|{slug}|{int(sync_bbs_on)}|{grouping_mode}|{dxf_paper_size}".encode("utf-8")
    ).hexdigest()

    cached_bundle = (
        st.session_state.get("_p6_export_cache_bundle")
        if st.session_state.get("_p6_export_cache_sig") == export_cache_sig
        else None
    )

    if cached_bundle is None:
        excel_bytes = export_boq_to_excel_bytes(info, boq_report)
        word_warnings: list[str] = []
        word_bytes = export_report_to_word_bytes(
            info,
            eff_results_export,
            boq_report,
            frame_bundle=frame_bundle,
            finishing_layers=layers,
            building_analysis=full_res,
            k_col_eccentricity=k_ecc,
            boq_settings=boq_cfg,
            warnings_out=word_warnings,
        )
        pdf_bytes = export_report_to_pdf_bytes(
            info,
            eff_results_export,
            boq_report=boq_report,
            frame_bundle=frame_bundle,
            finishing_layers=layers,
            building_analysis=full_res,
            boq_settings=boq_cfg,
            qa_report=qa_rep,
        )
        qa_pdf_bytes = export_qa_qc_onepage_pdf_bytes(
            info,
            eff_results_export,
            qa_report=qa_rep,
            boq_report=boq_report,
            building_analysis=full_res,
            finishing_layers=layers,
        )
        dxf_full_bundle = export_full_construction_dxf_bundle(
            info,
            eff_results_export,
            boq_settings=boq_cfg,
            include_bbs_sheets=True,
        )
        dxf_full_bytes = dxf_full_bundle["dxf_bytes"]
        dxf_full_manifest = dxf_full_bundle["sheet_manifest"]
        dxf_bytes = export_sketches_to_dxf_bytes(
            info,
            eff_results_export,
            boq_settings=boq_cfg,
            include_per_story_sheets=True,
            paper_size=dxf_paper_size,
        )
        from exporters.dxf_shop_drawings import (
            build_beam_column_detail_sheet_dxf_bytes,
            build_rebar_cutting_diagram_dxf_bytes,
        )

        bbs_items = final_bundle["bbs_items"]
        cut_res_p6 = final_bundle["cutting_result"]
        bbs_excel_bytes = export_bbs_cutting_excel_bytes(info, bbs_items, cut_res_p6)
        dm_dxf_bytes = build_beam_column_detail_sheet_dxf_bytes(
            info, eff_results_export, boq_settings=boq_cfg, sheet_code="KC-DM", paper_size=dxf_paper_size
        )
        cut_dxf_bytes = build_rebar_cutting_diagram_dxf_bytes(
            info, bbs_items, cut_res=cut_res_p6, sheet_code="KC-CAT", paper_size=dxf_paper_size
        )

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(f"BOQ_{slug}_{stamp}.xlsx", excel_bytes)
            zf.writestr(f"ThuyetMinh_{slug}_{stamp}.docx", word_bytes)
            zf.writestr(f"ThuyetMinh_{slug}_{stamp}.pdf", pdf_bytes)
            zf.writestr(f"PhieuThamTra_QAQC_{slug}_{stamp}.pdf", qa_pdf_bytes)
            _last_kc = dxf_full_manifest[-1]["sheet_code"] if dxf_full_manifest else "KC-01"
            zf.writestr(f"HoSoBanVeThiCong_A3_KC01_{_last_kc}_{slug}_{stamp}.dxf", dxf_full_bytes)
            zf.writestr(f"BanVeKetCau_{dxf_paper_size}_{slug}_{stamp}.dxf", dxf_bytes)
            zf.writestr(f"KC-DM_ChiTiet_Dam_Cot_{dxf_paper_size}_{slug}_{stamp}.dxf", dm_dxf_bytes)
            zf.writestr(f"KC-CAT_SoDoCatThep_11m7_{slug}_{stamp}.dxf", cut_dxf_bytes)
            zf.writestr(f"BBS_CatThep_{slug}_{stamp}.xlsx", bbs_excel_bytes)
        zip_bytes = zip_buf.getvalue()

        cached_bundle = {
            "excel_bytes": excel_bytes,
            "word_bytes": word_bytes,
            "pdf_bytes": pdf_bytes,
            "qa_pdf_bytes": qa_pdf_bytes,
            "dxf_full_bytes": dxf_full_bytes,
            "dxf_full_manifest": dxf_full_manifest,
            "dxf_bytes": dxf_bytes,
            "dm_dxf_bytes": dm_dxf_bytes,
            "cut_dxf_bytes": cut_dxf_bytes,
            "bbs_excel_bytes": bbs_excel_bytes,
            "zip_bytes": zip_bytes,
            "n_bbs_items": len(bbs_items),
            "word_warnings": word_warnings,
        }
        st.session_state._p6_export_cache_sig = export_cache_sig
        st.session_state._p6_export_cache_bundle = cached_bundle

    excel_bytes = cached_bundle["excel_bytes"]
    word_bytes = cached_bundle["word_bytes"]
    pdf_bytes = cached_bundle["pdf_bytes"]
    qa_pdf_bytes = cached_bundle["qa_pdf_bytes"]
    dxf_full_bytes = cached_bundle["dxf_full_bytes"]
    dxf_full_manifest = cached_bundle["dxf_full_manifest"]
    dxf_bytes = cached_bundle["dxf_bytes"]
    dm_dxf_bytes = cached_bundle["dm_dxf_bytes"]
    cut_dxf_bytes = cached_bundle["cut_dxf_bytes"]
    bbs_excel_bytes = cached_bundle["bbs_excel_bytes"]
    zip_bytes = cached_bundle["zip_bytes"]
    n_bbs_items = cached_bundle["n_bbs_items"]
    word_warnings = cached_bundle.get("word_warnings") or []
    if word_warnings:
        st.warning(
            "⚠️ Phát hiện cảnh báo khi dựng Thuyết minh Word (.docx) — vui lòng kiểm tra trước khi phát hành:\n"
            + "\n".join(f"- {w}" for w in word_warnings)
        )

    def _is_dl_done(btn_id: str) -> bool:
        return (not export_disabled) and (
            (int(ver), str(export_cache_sig), str(btn_id)) in (st.session_state.get("_p6_dl_done") or set())
        )

    c1, c2, c3 = st.columns(3)

    with c1:
        st.subheader("📊 Bảng BOQ & Thép (.xlsx)")
        st.write(
            "Gồm 6 sheet có sẵn hàm `SUM`: Tổng hợp & định mức m², Đặt hàng thép theo đường kính (quy đổi cây 11.7m), "
            "Đào đắp & BT lót, Bê tông, Cốt thép chi tiết và Ván khuôn."
        )
        render_action_button_marker(_is_dl_done("xlsx"))
        st.download_button(
            label="⬇️ Tải file Excel BOQ (.xlsx)",
            data=excel_bytes,
            file_name=f"BOQ_{slug}_{stamp}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            type="primary",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "xlsx"),
            key=f"p6_dl_xlsx_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Tải file Excel BOQ (.xlsx).',
        )

    with c2:
        st.subheader("📄 Thuyết minh Kết cấu (.docx)")
        st.write(
            "Định dạng chuẩn khổ A4, font Times New Roman gồm 5 chương: Tiêu chuẩn & Sơ bộ tiết diện, "
            "Tải trọng gió 2 phương X–Y & Truyền tải 4 cấp, Kiểm chứng FEM Audit, Thiết kế thép toàn công trình và Tổng hợp BOQ."
        )
        render_action_button_marker(_is_dl_done("docx"))
        st.download_button(
            label="⬇️ Tải Thuyết minh Word (.docx)",
            data=word_bytes,
            file_name=f"ThuyetMinh_{slug}_{stamp}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            type="primary",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "docx"),
            key=f"p6_dl_docx_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Tải Thuyết minh Word (.docx).',
        )
        render_action_button_marker(_is_dl_done("pdf"))
        st.download_button(
            label="📕 Tải Thuyết minh PDF (.pdf)",
            data=pdf_bytes,
            file_name=f"ThuyetMinh_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "pdf"),
            key=f"p6_dl_pdf_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Tải Thuyết minh PDF (.pdf).',
        )
        render_action_button_marker(_is_dl_done("qa_pdf"))
        st.download_button(
            label="🛡️ Tải Phiếu Thẩm tra 1 trang (.pdf)",
            data=qa_pdf_bytes,
            file_name=f"PhieuThamTra_QAQC_{slug}_{stamp}.pdf",
            mime="application/pdf",
            width="stretch",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "qa_pdf"),
            key=f"p6_dl_qa_pdf_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: Tải Phiếu Thẩm tra 1 trang (.pdf).',
        )

    with c3:
        st.subheader("📐 Bản vẽ AutoCAD (.dxf)")
        _n_kc_sheets = len(dxf_full_manifest)
        _last_kc_code = dxf_full_manifest[-1]["sheet_code"] if dxf_full_manifest else "KC-01"
        st.write(
            f"Trọn bộ **{_n_kc_sheets} tờ thi công A3 (`KC-01` → `{_last_kc_code}`)** chuẩn **Nguyễn Gia**: "
            "font Tahoma Unicode (`Ø`), 12 Layer + Lineweight in `monochrome.ctb`, Dim `_ARCHTICK`, "
            "tách riêng thép sàn Lớp Dưới / Lớp Trên và **gắn sẵn Paper Space Layouts khóa Viewport** bấm Publish in thẳng."
        )
        render_action_button_marker(_is_dl_done("dxf_full"))
        st.download_button(
            label=f"⬇️ Tải Trọn bộ Thi công A3 (KC-01 → {_last_kc_code} .dxf)",
            data=dxf_full_bytes,
            file_name=f"HoSoBanVeThiCong_A3_KC01_{_last_kc_code}_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            type="primary",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "dxf_full"),
            key=f"p6_dl_dxf_full_{ver}",
            help="Xuất trọn bộ bản vẽ kết cấu thi công chuẩn AutoCAD A3 (KC-01 → KC-xx) có sẵn Paper Space Layouts khóa tỷ lệ để bấm Batch Plot in trực tiếp.",
        )
        with st.expander(f"📑 Danh mục {_n_kc_sheets} tờ bản vẽ A3 (KC-01 → {_last_kc_code})", expanded=False):
            if dxf_full_manifest:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Mã tờ": m["sheet_code"],
                                "🤖 Tên bản vẽ": m["sheet_title"],
                                "🤖 Tỷ lệ": m["scale"],
                                "🤖 Layout A3": m["layout_name"],
                            }
                            for m in dxf_full_manifest
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
        render_action_button_marker(_is_dl_done("dxf"))
        st.download_button(
            label=f"📐 Tải Bản vẽ Sơ đồ Tổng hợp ({dxf_paper_size} .dxf)",
            data=dxf_bytes,
            file_name=f"BanVeSoDo_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "dxf"),
            key=f"p6_dl_dxf_{ver}",
            help="Tải bản vẽ sơ đồ kết cấu tổng hợp một không gian (phiên bản rút gọn truyền thống).",
        )
        render_action_button_marker(_is_dl_done("dxf_dm"))
        st.download_button(
            label="📐 Tải Chi tiết Dầm & Cột liên tầng (KC-DM .dxf)",
            data=dm_dxf_bytes,
            file_name=f"KC-DM_ChiTiet_Dam_Cot_{dxf_paper_size}_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "dxf_dm"),
            key=f"p6_dl_dxf_dm_{ver}",
            help="Tải riêng tờ triển khai thi công KC-DM gồm mặt cắt dọc dầm liên tục, 3 mặt cắt ngang 1-1/2-2/3-3 và trụ cột liên tầng từ móng lên mái.",
        )
        render_action_button_marker(_is_dl_done("dxf_cat"))
        st.download_button(
            label="✂️ Tải Sơ đồ Cắt thép 11.7m (KC-CAT .dxf)",
            data=cut_dxf_bytes,
            file_name=f"KC-CAT_SoDoCatThep_11m7_{slug}_{stamp}.dxf",
            mime="application/dxf",
            width="stretch",
            disabled=export_disabled,
            on_click=_mark_p6_downloaded,
            args=(export_cache_sig, ver, "dxf_cat"),
            key=f"p6_dl_dxf_cat_{ver}",
            help="Tải riêng tờ bản vẽ sơ đồ cắt thép cây 11.7m đồng bộ đúng phương án gom nhóm PA1/PA2 để giao tổ sắt ngoài bãi.",
        )

    st.divider()
    render_action_button_marker(_is_dl_done("bbs"))
    st.download_button(
        label=f"✂️ Tải Bảng Thống kê Số hiệu (BBS) & Detail Cắt thép 11.7m ({n_bbs_items} số hiệu SH) (.xlsx)",
        data=bbs_excel_bytes,
        file_name=f"BBS_CatThep_{slug}_{stamp}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
        disabled=export_disabled,
        on_click=_mark_p6_downloaded,
        args=(export_cache_sig, ver, "bbs"),
        key=f"p6_dl_bbs_{ver}", help='Tải xuống tệp hồ sơ kỹ thuật / bảng tính từ bước hiện tại.',
    )
    render_action_button_marker(_is_dl_done("zip"))
    st.download_button(
        label="📦 TẢI TRỌN BỘ HỒ SƠ KỸ THUẬT (BOQ + BBS + Word + PDF + Phiếu QA/QC PDF + AutoCAD DXF .zip)",
        data=zip_bytes,
        file_name=f"HoSoKetCau_{slug}_{stamp}.zip",
        mime="application/zip",
        width="stretch",
        disabled=export_disabled,
        on_click=_mark_p6_downloaded,
        args=(export_cache_sig, ver, "zip"),
        key=f"p6_dl_zip_{ver}", help='Tải xuống tệp hồ sơ / bảng tính: TẢI TRỌN BỘ HỒ SƠ KỸ THUẬT (BOQ + BBS + Word + PDF + Phiếu QA/QC PDF + AutoCAD DXF .zip).',
    )


    from core.technical_scope import TECHNICAL_SCOPE_DISCLAIMER_MD
    with st.expander("⚖️ Phạm vi áp dụng, Giả định mô hình & Miễn trừ trách nhiệm kỹ thuật (Đọc trước khi phát hành hồ sơ)", expanded=False):
        st.markdown(TECHNICAL_SCOPE_DISCLAIMER_MD)

    # Thanh Xác nhận hoàn tất Bộ Hồ sơ Kỹ thuật (node 'step6')
    _p6_wf_payload = {
        "model_sig": model_sig,
        "struct_sig": struct_sig,
        "boq_sig": expected_boq_sig,
        "stale_count": len(stale_parts),
    }
    render_confirm_and_nav_bar(
        node_id="step6",
        current_payload=_p6_wf_payload,
        confirm_label="Xác nhận Hoàn tất & Chốt Hồ sơ Kỹ thuật",
        next_label=None,
        prev_label="◀ Quay lại: 5. BOQ",
        dirty_warning_text=(
            "⚠️ <b>Dữ liệu tính toán hoặc khối lượng BOQ vừa được cập nhật lại!</b> "
            "Hãy tải lại bộ hồ sơ mới và nhấn <b>«Xác nhận Hoàn tất & Chốt Hồ sơ Kỹ thuật»</b>."
        ),
        final_action_label="🔄 Quay về: 1. Thông Số",
        final_action_node="step1_project_info",
    )
