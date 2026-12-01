"""Trang 5: Bảng bóc tách và tổng hợp khối lượng Đất - Bê tông - Cốt thép - Ván khuôn (BOQ) — Tối ưu Lazy Tab."""

import hashlib
import json
from dataclasses import asdict
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from core.boq import BOQSettings
from core.boq.boq_aggregator import BOQReport, aggregate_project_boq
from core.boq.bbs_cost_sync import sync_boq_report_with_bbs
from ui.components.cost_compare_view import render_cost_and_compare_tab
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from core.boq import get_ground_slab_boq_details, get_substructure_boq_details
from core.workflow_state import commit_node, evaluate_node_status, navigate_to_node
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_action_button_marker,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from ui.components.bbs_cutting_view import (
    render_override_status_banner,
    render_unified_rebar_tab,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"displayModeBar": "hover", "displaylogo": False}


def compute_boq_sync_sig(
    info: ProjectInfo,
    results: ProjectResults,
    settings: BOQSettings | None = None,
    sync_bbs_rebar: bool = True,
) -> str:
    """Tạo chữ ký MD5 cho đầu vào BOQ (ProjectInfo + kết quả thiết kế Bước 4 + BOQSettings + cờ BBS)."""
    cfg = settings or BOQSettings()
    payload = json.dumps(
        {
            "project": info.to_dict(),
            "slabs": results.slab_results,
            "beams": results.beam_results,
            "columns": results.column_results,
            "foundations": results.foundation_results,
            "stairs": results.stair_results,
            "aux": results.aux_results,
            "settings": asdict(cfg),
            "sync_bbs_rebar": bool(sync_bbs_rebar),
        },
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def _items_to_df(items: Any) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "🤖 Tầng / Giai đoạn": x.story_name,
                "🤖 Hạng mục chi tiết": x.element_name,
                "🤖 ĐVT": x.unit,
                "🤖 KL Tịnh": x.net_qty,
                "🤖 Hao hụt (%)": x.waste_pct,
                "🤖 KL Tổng": x.gross_qty,
                "🤖 Diễn giải đo bóc": x.formula_note,
            }
            for x in items
        ]
    )


@_fragment
def _render_boq_tabs(info: ProjectInfo, report: BOQReport, ver: int) -> None:
    kpi = report.kpi
    tab_labels = [
        "📊 Tổng hợp & Biểu đồ",
        "⛏️ Đào đắp, BT lót & Cọc",
        "🧱 Bê tông (m³)",
        "🔩 Cốt thép: Tổng hợp, BBS & Cắt 11.7m",
        "🪵 Ván khuôn (m²)",
        "💰 Khái toán & So sánh PA",
    ]
    active_tab = render_lazy_tab_bar(tab_labels, key=f"nhapho_p5_nav_{ver}")

    if active_tab == tab_labels[0]:
        st.subheader("Bảng tổng hợp khối lượng chính theo Giai đoạn / Tầng")
        df_story = pd.DataFrame(report.story_summary_table)
        st.dataframe(df_story, use_container_width=True, hide_index=True)

        ch1, ch2 = st.columns(2)
        with ch1:
            if report.rebar_diameter_table:
                df_d = pd.DataFrame(report.rebar_diameter_table)
                fig_d = px.bar(
                    df_d,
                    x="Đường kính",
                    y="Khối lượng tổng (kg)",
                    text="Khối lượng tổng (kg)",
                    title="Phân bổ Cốt thép theo từng đường kính (kg)",
                    color="Loại thép",
                )
                fig_d.update_traces(texttemplate="%{text:.0f}", textposition="outside")
                fig_d.update_layout(height=370, margin=dict(l=10, r=10, t=45, b=20))
                st.plotly_chart(fig_d, use_container_width=True, key=f"p5_chart_rebar_{ver}", config=_PLOTLY_CFG)

        with ch2:
            if not df_story.empty:
                fig_c = px.bar(
                    df_story,
                    x="Hạng mục / Tầng",
                    y="Bê tông (m³)",
                    text="Bê tông (m³)",
                    title="Phân bổ Bê tông kết cấu theo tầng (m³)",
                    color_discrete_sequence=["#2c7fb8"],
                )
                fig_c.update_traces(texttemplate="%{text:.2f}", textposition="outside")
                fig_c.update_layout(height=370, margin=dict(l=10, r=10, t=45, b=20))
                st.plotly_chart(fig_c, use_container_width=True, key=f"p5_chart_conc_{ver}", config=_PLOTLY_CFG)

    elif active_tab == tab_labels[1]:
        st.subheader("Chi tiết Đào đất, Đắp đất, Vận chuyển, Bê tông lót & Cọc ép")
        st.dataframe(_items_to_df(report.earthwork_items), use_container_width=True, hide_index=True)

    elif active_tab == tab_labels[2]:
        st.subheader(f"Chi tiết Bê tông kết cấu {info.materials.concrete_grade} (m³ — đã trừ giao nhau)")
        st.dataframe(_items_to_df(report.concrete_items), use_container_width=True, hide_index=True)
        st.caption(
            f"**Tổng cộng:** KL tịnh = **{kpi['total_concrete_net_m3']:.2f} m³** | "
            f"KL đặt hàng (gồm hao hụt) = **{kpi['total_concrete_gross_m3']:.2f} m³**"
        )

    elif active_tab == tab_labels[3]:
        render_unified_rebar_tab(info, st.session_state.results, report, ver)

    elif active_tab == tab_labels[4]:
        st.subheader("Chi tiết Ván khuôn từng Cấu kiện & Tầng (m²)")
        st.dataframe(_items_to_df(report.formwork_items), use_container_width=True, hide_index=True)
        st.caption(
            f"**Tổng cộng:** KL tịnh = **{kpi['total_formwork_net_m2']:.1f} m²** | "
            f"KL tổng (gồm hao hụt) = **{kpi['total_formwork_gross_m2']:.1f} m²**"
        )

    else:
        render_cost_and_compare_tab(info, report, ver)


def render() -> None:
    inject_workflow_css()
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    info.ensure_story_layouts()

    st.header("5. Bóc tách & Tổng hợp Khối lượng Kết cấu (BOQ)")
    render_input_auto_legend()
    render_zone_header(
        "Thiết lập Hệ số hao hụt, Đà kiềng & Chạy bóc tách đồng bộ toàn công trình",
        "mixed",
        f"{info.project_name} • Tổng sàn {info.total_floor_area_m2} m² • {info.materials.concrete_grade} • {info.soil.foundation_type}",
    )
    render_override_status_banner(results)

    missing = []
    if not results.slab_results:
        missing.append("Bản sàn")
    if not results.beam_results:
        missing.append("Dầm khung")
    if not results.column_results:
        missing.append("Cột khung")
    if not results.foundation_results:
        missing.append("Móng")
    if info.stairwell.enabled and not results.stair_results:
        missing.append("Cầu thang")
    if missing:
        st.info(
            f"💡 Các cấu kiện chưa chạy thiết kế ở Bước 4 ({', '.join(missing)}) sẽ được bóc tách "
            f"theo thông số chi tiết từ Bước 1. Nên chạy đủ Bước 3–4 để khối lượng khớp tuyệt đối với bản vẽ thép."
        )

    saved_cfg: BOQSettings = st.session_state.get("boq_settings") or BOQSettings(
        tie_beam_b_mm=int(getattr(info.soil, "tie_beam_b_mm", 200) or 200),
        tie_beam_h_mm=int(getattr(info.soil, "tie_beam_h_mm", 350) or 350),
        tie_beam_rebar_count=int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4),
        tie_beam_rebar_diam_mm=int(getattr(info.soil, "tie_beam_rebar_diam_mm", 16) or 16),
    )
    _s_dk_b = int(getattr(info.soil, "tie_beam_b_mm", saved_cfg.tie_beam_b_mm) or saved_cfg.tie_beam_b_mm)
    _s_dk_h = int(getattr(info.soil, "tie_beam_h_mm", saved_cfg.tie_beam_h_mm) or saved_cfg.tie_beam_h_mm)
    _s_dk_d = int(getattr(info.soil, "tie_beam_rebar_diam_mm", saved_cfg.tie_beam_rebar_diam_mm) or saved_cfg.tie_beam_rebar_diam_mm)
    _s_dk_cnt = int(getattr(info.soil, "tie_beam_rebar_count", saved_cfg.tie_beam_rebar_count) or saved_cfg.tie_beam_rebar_count)
    if st.session_state.get("_p5_last_soil_dk") != (_s_dk_b, _s_dk_h, _s_dk_d, _s_dk_cnt):
        saved_cfg.tie_beam_b_mm = _s_dk_b
        saved_cfg.tie_beam_h_mm = _s_dk_h
        saved_cfg.tie_beam_rebar_diam_mm = _s_dk_d
        saved_cfg.tie_beam_rebar_count = _s_dk_cnt
        st.session_state["_p5_last_soil_dk"] = (_s_dk_b, _s_dk_h, _s_dk_d, _s_dk_cnt)
        st.session_state[f"p5_dk_b_{ver}"] = _s_dk_b
        st.session_state[f"p5_dk_h_{ver}"] = _s_dk_h
        st.session_state[f"p5_dk_d_{ver}"] = _s_dk_d

    dk_b_opts = sorted({150, 200, 220, 250, 300, 350, int(saved_cfg.tie_beam_b_mm)})
    dk_h_opts = sorted({250, 300, 350, 400, 450, 500, 600, int(saved_cfg.tie_beam_h_mm)})
    dk_d_opts = sorted({14, 16, 18, 20, 22, int(saved_cfg.tie_beam_rebar_diam_mm)})

    with st.expander("⚙️ Hiệu chỉnh Hệ số hao hụt & Thông số Đà kiềng / Đào đất", expanded=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            w_conc = st.number_input(
                "✍️ Hao hụt Bê tông (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_concrete_pct),
                0.5,
                key=f"p5_w_conc_{ver}",
            )
            w_fw = st.number_input(
                "✍️ Hao hụt Ván khuôn (%)",
                0.0,
                15.0,
                float(saved_cfg.waste_formwork_pct),
                0.5,
                key=f"p5_w_fw_{ver}",
            )
        with c2:
            w_reb_s = st.number_input(
                "✍️ Hao hụt Thép ≤ Ø10 (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_rebar_small_pct),
                0.5,
                key=f"p5_w_rebs_{ver}",
            )
            w_reb_l = st.number_input(
                "✍️ Hao hụt Thép > Ø10 (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_rebar_large_pct),
                0.5,
                key=f"p5_w_rebl_{ver}",
            )
        with c3:
            dk_b = st.selectbox(
                "✍️ Bề rộng Đà kiềng (mm)",
                dk_b_opts,
                index=dk_b_opts.index(int(saved_cfg.tie_beam_b_mm)) if int(saved_cfg.tie_beam_b_mm) in dk_b_opts else 1,
                key=f"p5_dk_b_{ver}",
            )
            dk_h = st.selectbox(
                "✍️ Chiều cao Đà kiềng (mm)",
                dk_h_opts,
                index=dk_h_opts.index(int(saved_cfg.tie_beam_h_mm)) if int(saved_cfg.tie_beam_h_mm) in dk_h_opts else 2,
                key=f"p5_dk_h_{ver}",
            )
        with c4:
            dk_d = st.selectbox(
                "✍️ Thép dọc Đà kiềng (4 thanh)",
                dk_d_opts,
                index=dk_d_opts.index(int(saved_cfg.tie_beam_rebar_diam_mm)) if int(saved_cfg.tie_beam_rebar_diam_mm) in dk_d_opts else 1,
                key=f"p5_dk_d_{ver}",
            )
            exc_slope = st.number_input(
                "✍️ Hệ số mái dốc hố đào k (0 = vách đứng)",
                0.0,
                0.75,
                float(saved_cfg.excavation_slope_k),
                0.05,
                key=f"p5_exc_k_{ver}",
            )

        cur_cfg = BOQSettings(
            waste_concrete_pct=float(w_conc),
            waste_rebar_small_pct=float(w_reb_s),
            waste_rebar_large_pct=float(w_reb_l),
            waste_formwork_pct=float(w_fw),
            excavation_slope_k=float(exc_slope),
            tie_beam_b_mm=int(dk_b),
            tie_beam_h_mm=int(dk_h),
            tie_beam_rebar_count=int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4),
            tie_beam_rebar_diam_mm=int(dk_d),
        )
        sync_bbs_rebar = st.checkbox(
            "✍️ Đồng bộ 100% khối lượng Cốt thép BOQ theo Bảng Số hiệu (BBS) & Cắt thép 11.7m (ưu tiên thép tự chọn Bước 4 & Dầm liên tục)",
            value=True,
            key=f"p5_sync_bbs_chk_{ver}",
        )
        cur_sig = compute_boq_sync_sig(info, results, cur_cfg, sync_bbs_rebar=sync_bbs_rebar)

        if st.session_state.get("boq_report") is not None and st.session_state.get("boq_sync_sig") != cur_sig:
            st.warning(
                "⚠️ Mô hình Tab 1, kết quả thiết kế Bước 4, chế độ BBS hoặc thông số hao hụt/đà kiềng vừa thay đổi sau lần chạy BOQ gần nhất. "
                "Vui lòng nhấn nút chạy lại bên dưới để cập nhật số liệu đồng bộ."
            )
        p5_is_done = (
            st.session_state.get("boq_report") is not None
            and st.session_state.get("boq_sync_sig") == cur_sig
        )
        render_action_button_marker(p5_is_done)
        if st.button(
            (
                "✅ Đã bóc tách đồng bộ Khối lượng Toàn công trình (Đã khóa)"
                if p5_is_done
                else "🚀 Chạy Bóc tách Khối lượng Toàn công trình"
            ),
            type="primary",
            disabled=p5_is_done,
            key=f"p5_run_boq_{ver}",
        ):
            st.session_state.boq_settings = cur_cfg
            report = aggregate_project_boq(info, results, cur_cfg)
            if sync_bbs_rebar:
                sync_res = sync_boq_report_with_bbs(info, results, report, cur_cfg)
                st.session_state.boq_bbs_sync_info = sync_res
            else:
                st.session_state.boq_bbs_sync_info = None
            st.session_state.boq_report = report
            st.session_state.boq_sync_sig = cur_sig
            extra_sync_msg = (
                f" • Đã hợp nhất 100% cốt thép theo BBS ({sync_res['n_marks']} số hiệu SH, cắt cây 11.7m = {sync_res['new_bbs_purchase_kg']:,.1f} kg)."
                if (sync_bbs_rebar and st.session_state.get("boq_bbs_sync_info", {}).get("synced"))
                else ""
            )
            st.session_state["_p5_flash_msg"] = f"Đã hoàn tất bóc tách khối lượng toàn bộ công trình và đồng bộ vào hồ sơ dự án!{extra_sync_msg}"
            st.rerun()
        _p5_msg = st.session_state.pop("_p5_flash_msg", None)
        if _p5_msg:
            st.success(_p5_msg)

    report: BOQReport | None = st.session_state.get("boq_report")
    if report is None:
        st.warning("Nhấn nút **🚀 Chạy Bóc tách Khối lượng Toàn công trình** ở trên (hoặc nút Xác nhận bên dưới) để sinh bảng BOQ chi tiết.")
    else:
        _sub_p5 = get_substructure_boq_details(info, [])
        _gs_p5 = get_ground_slab_boq_details(info)
        if _sub_p5.get("has_v2") or _gs_p5.get("has_ground_slab"):
            _parts_p5 = []
            if _sub_p5.get("has_v2"):
                _parts_p5.append(
                    f"Phần ngầm: **{_sub_p5['tie']['count']} GM** ({_sub_p5['tie']['concrete_m3']:.2f} m³) "
                    f"+ **{_sub_p5['plinth']['count']} ĐK** ({_sub_p5['plinth']['concrete_m3']:.2f} m³)"
                )
            if _gs_p5.get("has_ground_slab"):
                _parts_p5.append(
                    f"Sàn Tầng 1: **{_gs_p5['concrete_m3']:.2f} m³** ({_gs_p5['system']})"
                )
            st.caption("🔩 **Đồng bộ BOQ Phần ngầm & Tầng 1:** " + " • ".join(_parts_p5))

    if report is not None:
        bbs_sync = st.session_state.get("boq_bbs_sync_info")
        if isinstance(bbs_sync, dict) and bbs_sync.get("synced"):
            st.caption(
                f"🔗 **Hợp nhất BOQ ↔ BBS & Cắt thép 11.7m:** Đang khớp 100% theo **{bbs_sync['n_marks']} số hiệu SH** "
                f"(KL thiết kế = **{bbs_sync['new_bbs_net_kg']:,.1f} kg** → KL đặt mua cây 11.7m = **{bbs_sync['new_bbs_purchase_kg']:,.1f} kg**, "
                f"hao hụt cắt thực tế **{bbs_sync['overall_waste_pct']:.2f}%**, đề-xê tái dùng **{bbs_sync['reusable_kg']:,.1f} kg**)."
            )
        kpi = report.kpi
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric(
            "🤖 Tổng Bê tông kết cấu",
            f"{kpi['total_concrete_gross_m3']:.2f} m³",
            f"Định mức: {kpi['concrete_m3_per_m2']:.3f} m³/m² sàn",
        )
        k2.metric(
            "🤖 Tổng Cốt thép",
            f"{kpi['total_rebar_gross_kg'] / 1000.0:.2f} tấn",
            f"{kpi['rebar_kg_per_m2']:.1f} kg/m² sàn | {kpi['rebar_kg_per_m3_conc']:.0f} kg/m³ BT",
        )
        k3.metric(
            "🤖 Tổng Ván khuôn",
            f"{kpi['total_formwork_gross_m2']:.1f} m²",
            f"Định mức: {kpi['formwork_m2_per_m2']:.2f} m²/m² sàn",
        )
        k4.metric(
            "🤖 Đào đất / BT lót",
            f"{kpi['total_excavation_m3']:.1f} m³",
            f"BT lót {info.materials.lean_concrete_grade}: {kpi['total_lean_concrete_m3']:.2f} m³",
        )
        k5.metric(
            "🤖 Cọc ép BTCT" if kpi["total_pile_length_m"] > 0 else "🤖 Diện tích sàn XD",
            f"{kpi['total_pile_length_m']:.0f} md" if kpi["total_pile_length_m"] > 0 else f"{kpi['total_floor_area_m2']:.1f} m²",
            f"{int(report.earthwork_summary.get('total_pile_count', 0))} tim cọc" if kpi["total_pile_length_m"] > 0 else f"{info.num_stories} tầng",
        )

        st.divider()
        _render_boq_tabs(info, report, ver)

    # Thanh Xác nhận đồng bộ Đỏ <-> Xanh cho Bước 5 -> Mở khóa Bước 6 (6. Bản Vẽ & Hồ Sơ)
    _p5_wf_payload = {"boq_sig": cur_sig, "sync_bbs": bool(sync_bbs_rebar)}
    if p5_is_done:
        def _on_p5_invalidated(_inv_list: list) -> None:
            st.session_state.pop("_p6_dl_done", None)

        render_confirm_and_nav_bar(
            node_id="step5",
            current_payload=_p5_wf_payload,
            confirm_label="Xác nhận Khối lượng BOQ & Đồng bộ sang Xuất HS",
            next_label="Tiếp tục: 6. Xuất HS",
            prev_label="◀ Quay lại: 4. Cốt thép",
            dirty_warning_text=(
                "⚠️ <b>Khối lượng BOQ/BBS hoặc thông số hao hụt vừa thay đổi!</b> "
                "Vui lòng nhấn lại nút <b>«Xác nhận Khối lượng BOQ & Đồng bộ sang Xuất HS»</b> trước khi sang Bước 6."
            ),
            on_confirm=None,
            on_invalidate_downstream=_on_p5_invalidated,
        )
    else:
        from ui.workflow_ui import apply_workflow_navigation

        _st5_status = evaluate_node_status("step5", _p5_wf_payload)
        st.markdown("---")
        if _st5_status == "dirty" or report is not None:
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Khối lượng BOQ chưa được bóc tách hoặc dữ liệu Bước 1–4 vừa thay đổi!</b> "
                "Nhấn nút <b>«Chạy Bóc tách BOQ & Xác nhận sang Xuất HS»</b> bên dưới để đồng bộ và mở khóa Bước 6."
                "</div>",
                unsafe_allow_html=True,
            )
        _c5_prev, _c5_conf, _c5_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c5_prev:
            st.button(
                "◀ Quay lại: 4. Cốt thép",
                key="nav_prev_step5_unrun",
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=("step4",),
            )
        with _c5_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                "● Chạy Bóc tách BOQ & Xác nhận sang Xuất HS",
                key="confirm_run_btn_step5",
                use_container_width=True,
            ):
                st.session_state.boq_settings = cur_cfg
                _rep5 = aggregate_project_boq(info, results, cur_cfg)
                if sync_bbs_rebar:
                    st.session_state.boq_bbs_sync_info = sync_boq_report_with_bbs(info, results, _rep5, cur_cfg)
                else:
                    st.session_state.boq_bbs_sync_info = None
                st.session_state.boq_report = _rep5
                st.session_state.boq_sync_sig = cur_sig
                st.session_state.pop("_p6_dl_done", None)
                commit_node("step5", _p5_wf_payload, invalidate_downstream=True)
                st.session_state["_p5_flash_msg"] = (
                    "✅ Đã hoàn tất bóc tách BOQ/BBS và xác nhận đồng bộ — Bước **6. Xuất HS** đã mở khóa!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c5_next:
            st.markdown('<span class="ng-btn-red-locked" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                "🔒 Tiếp tục: 6. Xuất HS",
                key="nav_next_step5_locked",
                disabled=True,
                use_container_width=True,
            )
