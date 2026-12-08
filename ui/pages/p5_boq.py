"""Trang 5: Bảng bóc tách và tổng hợp khối lượng Đất - Bê tông - Cốt thép - Ván khuôn (BOQ) — Tối ưu Lazy Tab."""

import hashlib
import json
from dataclasses import asdict
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from core.boq import BOQSettings, get_ground_slab_boq_details, get_substructure_boq_details
from core.boq.boq_aggregator import BOQReport
from core.boq.grouping_and_sync import GROUPING_MODE_LABELS, build_synchronized_boq_bundle
from core.workflow_state import commit_node, evaluate_node_status
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.cost_compare_view import render_cost_and_compare_tab
from ui.components.p5_grouping_panel import render_grouping_compare_panel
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
    grouping_mode: str = "original",
) -> str:
    """Tạo chữ ký MD5 cho đầu vào BOQ (ProjectInfo + kết quả thiết kế Bước 4 + BOQSettings + cờ BBS + PA gom nhóm)."""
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
            "grouping_mode": str(grouping_mode or "original"),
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
        st.dataframe(df_story, width="stretch", hide_index=True)

        from ui.ui_theme_css import is_light_theme

        _p5_dark = bool(st.session_state.get("plan_dark_bg", not is_light_theme()))
        _p5_bg = "#0f172a" if _p5_dark else "#ffffff"
        _p5_fg = "#e2e8f0" if _p5_dark else "#0f172a"
        _p5_grid = "rgba(148,163,184,0.18)" if _p5_dark else "rgba(15,23,42,0.12)"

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
                fig_d.update_traces(texttemplate="%{text:.0f}", textposition="outside", textfont=dict(color=_p5_fg))
                fig_d.update_layout(
                    height=370,
                    margin=dict(l=10, r=10, t=45, b=20),
                    paper_bgcolor=_p5_bg,
                    plot_bgcolor=_p5_bg,
                    font=dict(color=_p5_fg),
                    title_font_color=_p5_fg,
                )
                fig_d.update_yaxes(gridcolor=_p5_grid)
                st.plotly_chart(fig_d, width="stretch", key=f"p5_chart_rebar_{ver}_{int(_p5_dark)}", config=_PLOTLY_CFG)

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
                fig_c.update_traces(texttemplate="%{text:.2f}", textposition="outside", textfont=dict(color=_p5_fg))
                fig_c.update_layout(
                    height=370,
                    margin=dict(l=10, r=10, t=45, b=20),
                    paper_bgcolor=_p5_bg,
                    plot_bgcolor=_p5_bg,
                    font=dict(color=_p5_fg),
                    title_font_color=_p5_fg,
                )
                fig_c.update_yaxes(gridcolor=_p5_grid)
                st.plotly_chart(fig_c, width="stretch", key=f"p5_chart_conc_{ver}_{int(_p5_dark)}", config=_PLOTLY_CFG)

    elif active_tab == tab_labels[1]:
        st.subheader("Chi tiết Đào đất, Đắp đất, Vận chuyển, Bê tông lót & Cọc ép")
        st.dataframe(_items_to_df(report.earthwork_items), width="stretch", hide_index=True)

    elif active_tab == tab_labels[2]:
        st.subheader(f"Chi tiết Bê tông kết cấu {info.materials.concrete_grade} (m³ — đã trừ giao nhau)")
        st.dataframe(_items_to_df(report.concrete_items), width="stretch", hide_index=True)
        st.caption(
            f"**Tổng cộng:** KL tịnh = **{kpi['total_concrete_net_m3']:.2f} m³** | "
            f"KL đặt hàng (gồm hao hụt) = **{kpi['total_concrete_gross_m3']:.2f} m³**"
        )

    elif active_tab == tab_labels[3]:
        render_unified_rebar_tab(info, st.session_state.results, report, ver)

    elif active_tab == tab_labels[4]:
        st.subheader("Chi tiết Ván khuôn từng Cấu kiện & Tầng (m²)")
        st.dataframe(_items_to_df(report.formwork_items), width="stretch", hide_index=True)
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
        "Thiết lập Hệ số hao hụt, Đào đất & Chạy bóc tách đồng bộ toàn công trình",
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

    saved_cfg: BOQSettings = st.session_state.get("boq_settings") or BOQSettings()

    # Tự động đồng bộ thông số Giằng móng / Đà kiềng từ Bước 1 (Phần ngầm) & Bước 4 (Thiết kế thép)
    _sync_dk_b = int(getattr(info.soil, "tie_beam_b_mm", 200) or 200)
    _sync_dk_h = int(getattr(info.soil, "tie_beam_h_mm", 350) or 350)
    _sync_dk_cnt = int(getattr(info.soil, "tie_beam_rebar_count", 4) or 4)
    _sync_dk_d = int(getattr(info.soil, "tie_beam_rebar_diam_mm", 16) or 16)
    _dk_res_p5 = getattr(results, "tie_beam_results", None) or []
    if _dk_res_p5:
        _b0 = _dk_res_p5[0]
        _sync_dk_b = int(_b0.get("b_mm") or _sync_dk_b)
        _sync_dk_h = int(_b0.get("h_mm") or _sync_dk_h)
        _best_c, _best_d = 0, 0
        for _it in _dk_res_p5:
            _tl = _it.get("top_left") or {}
            _bm = _it.get("bot_mid") or {}
            _tr = _it.get("top_right") or {}
            _tc = max(int(_tl.get("main_count", 2) or 2) + int(_tl.get("add_count", 0) or 0), int(_tr.get("main_count", 2) or 2) + int(_tr.get("add_count", 0) or 0))
            _bc = int(_bm.get("main_count", 2) or 2) + int(_bm.get("add_count", 0) or 0)
            _tot_c = max(4, _tc + _bc)
            _dm = max(int(_tl.get("main_diam_mm", 0) or 0), int(_bm.get("main_diam_mm", 0) or 0), int(_tr.get("main_diam_mm", 0) or 0))
            if _dm >= 12 and _tot_c * (_dm ** 2) > _best_c * (_best_d ** 2):
                _best_c, _best_d = _tot_c, _dm
        if _best_d >= 12:
            _sync_dk_cnt, _sync_dk_d = _best_c, _best_d

    with st.expander("⚙️ Hiệu chỉnh Hệ số hao hụt & Đào đất", expanded=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            w_conc = st.number_input(
                "✍️ Hao hụt Bê tông (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_concrete_pct),
                0.5,
                key=f"p5_w_conc_{ver}", help="Tỷ lệ hao hụt bê tông thương phẩm/trộn tại chỗ (%) theo Định mức TT 12/2021/TT-BXD (thường lấy 2.5%–3.0%)."
            )
            w_fw = st.number_input(
                "✍️ Hao hụt Ván khuôn (%)",
                0.0,
                15.0,
                float(saved_cfg.waste_formwork_pct),
                0.5,
                key=f"p5_w_fw_{ver}", help="Tỷ lệ hao hụt vật liệu ván khuôn thi công (%) (thường lấy 5%–10% tùy số lần luân chuyển)."
            )
        with c2:
            w_reb_s = st.number_input(
                "✍️ Hao hụt Thép ≤ Ø10 (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_rebar_small_pct),
                0.5,
                key=f"p5_w_rebs_{ver}", help="Tỷ lệ hao hụt thép cuộn đường kính ≤ Ø10 (%) theo Định mức TT 12/2021/TT-BXD (mặc định 0.5%–2.0%)."
            )
            w_reb_l = st.number_input(
                "✍️ Hao hụt Thép > Ø10 (%)",
                0.0,
                10.0,
                float(saved_cfg.waste_rebar_large_pct),
                0.5,
                key=f"p5_w_rebl_{ver}", help="Tỷ lệ hao hụt thép cây đường kính > Ø10 (%) (khi bật đồng bộ BBS 11.7m, phần đề-xê cắt thực tế được thống kê riêng minh bạch)."
            )
        with c3:
            exc_slope = st.number_input(
                "✍️ Hệ số mái dốc hố đào k (0 = vách đứng)",
                0.0,
                0.75,
                float(saved_cfg.excavation_slope_k),
                0.05,
                key=f"p5_exc_k_{ver}", help="Hệ số taluy mái dốc hố đào k = B_mái / H_đào: nhập 0 nếu đào vách đứng ép cừ/cọc vây sát nhà phố, nhập 0.25–0.50 nếu đào mở."
            )
            _dk_src_lbl = "Bước 4 (Thiết kế thép)" if _dk_res_p5 else "Bước 1 (Phần ngầm)"
            st.caption(
                f"🤖 **Giằng móng / Đà kiềng** tự đồng bộ từ **{_dk_src_lbl}** "
                f"(`{_sync_dk_b}×{_sync_dk_h} mm`, `{_sync_dk_cnt}Ø{_sync_dk_d}`)."
            )

        cur_cfg = BOQSettings(
            waste_concrete_pct=float(w_conc),
            waste_rebar_small_pct=float(w_reb_s),
            waste_rebar_large_pct=float(w_reb_l),
            waste_formwork_pct=float(w_fw),
            excavation_slope_k=float(exc_slope),
            tie_beam_b_mm=int(_sync_dk_b),
            tie_beam_h_mm=int(_sync_dk_h),
            tie_beam_rebar_count=int(_sync_dk_cnt),
            tie_beam_rebar_diam_mm=int(_sync_dk_d),
        )
        sync_bbs_rebar = st.checkbox(
            "✍️ Đồng bộ 100% khối lượng Cốt thép BOQ theo Bảng Số hiệu (BBS) & Cắt thép 11.7m (ưu tiên thép tự chọn Bước 4 & Dầm liên tục)",
            value=True,
            key=f"p5_sync_bbs_chk_{ver}", help="Bật để lấy khối lượng cốt thép BOQ trực tiếp từ tổng bảng BBS & sơ đồ cắt cây 11.7m (ưu tiên các thanh thép đã tự chọn ở Bước 4)."
        )
        grouping_mode = render_grouping_compare_panel(info, results, cur_cfg, ver)
        cur_sig = compute_boq_sync_sig(info, results, cur_cfg, sync_bbs_rebar=sync_bbs_rebar, grouping_mode=grouping_mode)

        if st.session_state.get("boq_report") is not None and st.session_state.get("boq_sync_sig") != cur_sig:
            st.warning(
                "⚠️ Mô hình Tab 1, kết quả thiết kế Bước 4, phương án gom nhóm PA1/PA2, chế độ BBS hoặc thông số hao hụt vừa thay đổi. "
                "Vui lòng nhấn nút chạy lại bên dưới để chốt khối lượng đồng bộ cho cả 3 tab (BOQ ↔ Xuất HS ↔ Quản Lý)."
            )
        p5_is_done = (
            st.session_state.get("boq_report") is not None
            and st.session_state.get("boq_sync_sig") == cur_sig
        )
        render_action_button_marker(p5_is_done)
        if st.button(
            (
                "✅ Đã bóc tách & chốt Khối lượng Đồng bộ 3 Tab (Đã khóa)"
                if p5_is_done
                else "🚀 Chạy Bóc tách & Chốt Khối lượng Đồng bộ Toàn công trình"
            ),
            type="primary",
            disabled=p5_is_done,
            key=f"p5_run_boq_{ver}",
            help="Chạy bóc tách BOQ + BBS 11.7m theo đúng Phương án gom nhóm đã chọn và khóa đồng bộ 1 nguồn khối lượng sang Bước 6 & Quản Lý.",
        ):
            st.session_state.boq_settings = cur_cfg
            bundle = build_synchronized_boq_bundle(
                info, results, cur_cfg, grouping_mode=grouping_mode, sync_bbs_rebar=sync_bbs_rebar
            )
            sync_res = bundle["sync_info"]
            st.session_state.boq_grouping_mode = grouping_mode
            st.session_state.boq_effective_results = bundle["effective_results"]
            st.session_state.boq_final_bundle = bundle
            st.session_state.boq_bbs_sync_info = sync_res if sync_bbs_rebar else None
            st.session_state.boq_report = bundle["boq_report"]
            st.session_state.boq_sync_sig = cur_sig
            st.session_state.pop("_p6_export_cache_sig", None)
            extra_sync_msg = (
                f" • Phương án: {GROUPING_MODE_LABELS[grouping_mode]} • {sync_res['n_marks']} SH, mua cây 11.7m = {sync_res['new_bbs_purchase_kg']:,.1f} kg (Mã đồng bộ: {bundle['final_sync_signature']})."
                if (sync_bbs_rebar and isinstance(sync_res, dict) and sync_res.get("synced"))
                else f" • Phương án: {GROUPING_MODE_LABELS[grouping_mode]} (Mã đồng bộ: {bundle['final_sync_signature']})."
            )
            st.session_state["_p5_flash_msg"] = f"Đã hoàn tất bóc tách và đồng bộ 1 nguồn khối lượng cho BOQ ↔ BBS 11.7m ↔ Xuất Hồ sơ!{extra_sync_msg}"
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
    _p5_wf_payload = {"boq_sig": cur_sig, "sync_bbs": bool(sync_bbs_rebar), "grouping_mode": grouping_mode}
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
                width="stretch",
                on_click=apply_workflow_navigation,
                args=("step4",), help='Thực hiện thao tác: Quay lại: 4. Cốt thép.',
            )
        with _c5_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                "● Chạy Bóc tách BOQ & Xác nhận sang Xuất HS",
                key="confirm_run_btn_step5",
                width="stretch", help='Áp dụng và đồng bộ kết quả: Chạy Bóc tách BOQ & Xác nhận sang Xuất HS.',
            ):
                st.session_state.boq_settings = cur_cfg
                _b5 = build_synchronized_boq_bundle(
                    info, results, cur_cfg, grouping_mode=grouping_mode, sync_bbs_rebar=sync_bbs_rebar
                )
                st.session_state.boq_grouping_mode = grouping_mode
                st.session_state.boq_effective_results = _b5["effective_results"]
                st.session_state.boq_final_bundle = _b5
                st.session_state.boq_bbs_sync_info = _b5["sync_info"] if sync_bbs_rebar else None
                st.session_state.boq_report = _b5["boq_report"]
                st.session_state.boq_sync_sig = cur_sig
                st.session_state.pop("_p6_export_cache_sig", None)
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
                width="stretch", help='Thực hiện thao tác: Tiếp tục: 6. Xuất HS.',
            )
