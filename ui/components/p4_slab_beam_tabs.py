"""Giao diện tab thiết kế cốt thép Bản sàn & Dầm khung (Bước 4)."""

from core.design.section_upsizer import apply_section_upsize_plan, suggest_failed_beams_upsize_plan
from models.project_model import get_story_slab_level_name
"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import inspect
from typing import List

import pandas as pd
import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS, LIVE_LOAD_PRESETS
from core.analysis.slab_analysis import EDGE_CONDITION_LABELS
from core.design.advanced_tcvn_checks import check_beam_end_anchorage_tcvn5574, check_beam_sls_tcvn5574
from core.design.continuous_beam_design import apply_continuous_beam_design_rules, group_beam_lines
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import get_default_finishing_layers
from models.geometry_model import BuildingGeometry, SlabPanel
from models.project_model import ProjectInfo, make_story_tag
from models.result_model import ProjectResults
from ui.components.metric_cards import render_design_status_cards
from ui.components.rebar_override_panel import (
    reapply_saved_overrides,
    render_beam_override_panel,
    render_slab_override_panel,
)
from ui.ui_helpers import render_action_button_marker, render_zone_header
from utils.calc_notes import build_beam_calc_memo, build_slab_calc_memo
from utils.plotting import plot_beam_section
from ui.components.rebar_drawings_2d import (
    plot_beam_longitudinal_2d,
    plot_continuous_beam_longitudinal_2d,
    plot_slab_cross_section_x_2d,
    plot_slab_long_section_y_2d,
    plot_slab_rebar_plan_2d,
)
from utils.validators import calc_anchorage_and_lap, validate_beam_detailing

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())

from ui.components.p4_design_helpers import _autogenerate_slabs_with_keys, _check_step3_sync_warnings, _compute_sync_sig


@_fragment
def _render_slab_design_tab() -> None:
    info: ProjectInfo = st.session_state.project_info
    geom: BuildingGeometry = st.session_state.geometry
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    cur_sig = _compute_sync_sig(info, layers)
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

    render_zone_header(
        "Thiết kế cốt thép Bản sàn BTCT (Đồng bộ ký hiệu S1/ST1/BC, Preset hoàn thiện & Tường ngăn từ Bước 1–2)",
        "mixed",
        f"Bê tông {info.materials.concrete_grade} • Thép sàn {info.materials.slab_rebar_grade} • γ_n = {gamma_n}",
    )

    expected_slabs, bay_key_map = _autogenerate_slabs_with_keys(info)
    if geom.slabs:
        exp_keys = [(s.story_name, s.id, round(s.lx_m, 2), round(s.ly_m, 2), int(s.thickness_mm), s.usage) for s in expected_slabs]
        cur_keys = [(s.story_name, s.id, round(s.lx_m, 2), round(s.ly_m, 2), int(s.thickness_mm), s.usage) for s in geom.slabs]
        if exp_keys != cur_keys:
            st.warning(
                "⚠️ Danh sách ô sàn, chiều dày hoặc công năng ở đây đang khác với Mặt bằng Bước 1 / Tải trọng Bước 2 hiện tại. "
                "Nhấn nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động đồng bộ và tính lại."
            )

    if results.slab_results and st.session_state.get("p4_slab_sync_sig") not in (None, cur_sig):
        st.warning(
            "⚠️ Thông số mô hình Bước 1 hoặc cấu hình tải sàn/tường ngăn Bước 2 vừa thay đổi sau lần tính gần nhất. "
            "Vui lòng nhấn nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để cập nhật kết quả mới."
        )

    st.caption(
        f"🔄 Danh sách ô sàn, ban công và tường ngăn được đồng bộ 100% từ **Bước 1 & Bước 2**. "
        f"Muốn thay đổi hình học ban công hoặc tải trọng, vui lòng hiệu chỉnh tại Bước 1–2 rồi bấm **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4**."
    )

    if not geom.slabs:
        geom.slabs = expected_slabs

    df_in = pd.DataFrame(
        [
            {
                "✍️ Ký hiệu": s.id,
                "✍️ Tầng": s.story_name,
                "✍️ Lx (m)": s.lx_m,
                "✍️ Ly (m)": s.ly_m,
                "✍️ Dày h (mm)": s.thickness_mm,
                "✍️ Công năng": s.usage,
                "✍️ Liên kết biên": s.edge_condition,
            }
            for s in geom.slabs
        ]
    )

    edited_slabs = st.data_editor(
        df_in,
        num_rows="dynamic",
        width="stretch",
        column_config={
            "✍️ Dày h (mm)": st.column_config.NumberColumn(min_value=80, max_value=250, step=10),
            "✍️ Lx (m)": st.column_config.NumberColumn(min_value=0.5, max_value=10.0, step=0.1),
            "✍️ Ly (m)": st.column_config.NumberColumn(min_value=0.5, max_value=12.0, step=0.1),
            "✍️ Công năng": st.column_config.SelectboxColumn(options=list(LIVE_LOAD_PRESETS.keys())),
            "✍️ Liên kết biên": st.column_config.SelectboxColumn(options=list(EDGE_CONDITION_LABELS.keys())),
        },
        key=f"slab_input_editor_{ver}",
    )

    new_slabs: List[SlabPanel] = []
    for _, row in edited_slabs.iterrows():
        if pd.notna(row["✍️ Ký hiệu"]) and str(row["✍️ Ký hiệu"]).strip():
            new_slabs.append(
                SlabPanel(
                    id=str(row["✍️ Ký hiệu"]).strip(),
                    story_name=str(row["✍️ Tầng"]) if pd.notna(row["✍️ Tầng"]) else info.stories[0].name,
                    lx_m=float(row["✍️ Lx (m)"]),
                    ly_m=float(row["✍️ Ly (m)"]),
                    thickness_mm=int(row["✍️ Dày h (mm)"]),
                    usage=str(row["✍️ Công năng"]),
                    edge_condition=str(row["✍️ Liên kết biên"]),
                )
            )
    geom.slabs = new_slabs

    st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động tính / cập nhật toàn bộ cấu kiện.")

    if results.slab_results:
        st.divider()
        render_design_status_cards(results.slab_results, "ô sàn")
        story_tag_map = {st_cfg.name: make_story_tag(idx) for idx, st_cfg in enumerate(info.stories)}
        rows_display = [
            {
                "🤖 Tầng": r["story_name"],
                "🤖 Ký hiệu chuẩn": r.get(
                    "full_panel_id",
                    f"{r['panel_id']}-{story_tag_map.get(r['story_name'], '')}".rstrip("-"),
                ),
                "🤖 Loại sàn": r["slab_type"],
                "🤖 Preset HT": r.get("finishing_preset", "Mặc định"),
                "🤖 Kích thước (m)": f"{r['lx_m']:.2f} × {r['ly_m']:.2f}",
                "🤖 h (mm)": r["thickness_mm"],
                "🤖 q_tt (kN/m²)": r["q_design_kN_m2"],
                "🤖 Thép dưới L1": r["bot_short"]["label"],
                "🤖 Thép dưới L2": r["bot_long"]["label"],
                "🤖 Thép mũ L1": r["top_short"]["label"],
                "🤖 Thép mũ L2": r["top_long"]["label"],
                "🤖 Võng f/[f] (mm)": f"{r['est_deflection_mm']} / {r['allow_deflection_mm']}",
                "🤖 Nứt a_crc (mm)": f"{float(r.get('a_crc_long_mm', 0.0)):.3f} / {float(r.get('a_crc_allow_long_mm', 0.30)):.2f}",
                "🤖 Nguồn thép": r.get("rebar_source", "🤖 Mặc định"),
                "🤖 Kết luận": r["overall_status"],
            }
            for r in results.slab_results
        ]
        st.dataframe(pd.DataFrame(rows_display), width="stretch", hide_index=True)

        slab_opts = [f"{r['story_name']} — {r['panel_id']} ({r['lx_m']}×{r['ly_m']}m)" for r in results.slab_results]
        sel_idx = st.selectbox(
            "✍️ Chọn ô sàn để đối chiếu, tùy chỉnh cốt thép hoặc xem thuyết minh:",
            range(len(slab_opts)),
            format_func=lambda i: slab_opts[i],
            key=f"p4_slab_memo_sel_{ver}", help="Chọn 1 ô sàn hoặc ban công để xem thuyết minh tính toán uốn/võng/nứt TCVN 5574:2018 và tùy chỉnh thép nếu cần."
        )
        sr_cur = results.slab_results[sel_idx]
        sl_sys_col, sl_usr_col = st.columns([1.05, 1.15], gap="medium")
        with sl_sys_col:
            with st.container(border=True):
                st.markdown(f"**🤖 Hệ thống tính & đề xuất — {sr_cur['panel_id']} ({sr_cur['story_name']})**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Vị trí thép": "Dưới phương ngắn L1", "Bố trí hiện hành": sr_cur["bot_short"]["label"], "As yc / bt (mm²/m)": f"{sr_cur['bot_short'].get('As_req_mm2_m', 0.0):.0f} / {sr_cur['bot_short'].get('As_prov_mm2_m', 0.0):.0f}"},
                            {"Vị trí thép": "Dưới phương dài L2", "Bố trí hiện hành": sr_cur["bot_long"]["label"], "As yc / bt (mm²/m)": f"{sr_cur['bot_long'].get('As_req_mm2_m', 0.0):.0f} / {sr_cur['bot_long'].get('As_prov_mm2_m', 0.0):.0f}"},
                            {"Vị trí thép": "Mũ gối phương ngắn L1", "Bố trí hiện hành": sr_cur["top_short"]["label"], "As yc / bt (mm²/m)": f"{sr_cur['top_short'].get('As_req_mm2_m', 0.0):.0f} / {sr_cur['top_short'].get('As_prov_mm2_m', 0.0):.0f}"},
                            {"Vị trí thép": "Mũ gối phương dài L2", "Bố trí hiện hành": sr_cur["top_long"]["label"], "As yc / bt (mm²/m)": f"{sr_cur['top_long'].get('As_req_mm2_m', 0.0):.0f} / {sr_cur['top_long'].get('As_prov_mm2_m', 0.0):.0f}"},
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{sr_cur.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Võng f/[f] = **{sr_cur['est_deflection_mm']}/{sr_cur['allow_deflection_mm']} mm** • "
                    f"Kết luận: **{sr_cur['overall_status']}**"
                )
        with sl_usr_col:
            render_slab_override_panel(info, results, sel_idx, ver)

        with st.expander("📐 Bản vẽ Mặt bằng & Mặt cắt Ngang (1–1) / Dọc (2–2) cốt thép Sàn 2D (Chuẩn AutoCAD TCVN)", expanded=True):
            slab_plan_box = st.container()
            sp_c1, sp_c2, sp_c3, sp_c4 = st.columns([1.25, 1.45, 0.95, 0.95], gap="small")
            with sp_c1:
                sel_st_idx = st.selectbox(
                    "✍️ Chọn tầng vẽ thép sàn:",
                    range(len(info.stories)),
                    index=min(1, len(info.stories) - 1),
                    format_func=lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})",
                    key=f"p4_slab_plan_st_{ver}", help="Chọn mặt bằng tầng để dựng bản vẽ bố trí cốt thép sàn 2D (lớp dưới, mũ gối và mặt cắt 1–1, 2–2)."
                )
            with sp_c2:
                sl_layer = st.radio(
                    "✍️ Lớp cốt thép mặt bằng:",
                    ["Tổng hợp (2 lớp)", "Lớp dưới (Nhịp)", "Lớp trên (Mũ gối)"],
                    horizontal=True,
                    key=f"p4_slab_plan_ly_{ver}", help="Chuyển đổi hiển thị thép lớp dưới chịu mô-men dương, thép lớp trên mũ gối hoặc gộp cả 2 lớp trên mặt bằng sàn."
                )
            with sp_c3:
                cut_x_iy = st.selectbox(
                    "✍️ Vị trí MC ngang 1–1:",
                    range(len(info.grid.y_spans_m)),
                    format_func=lambda iy: f"Nhịp {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}",
                    key=f"p4_slab_cut11_iy_{ver}", help="Chọn dải ô sàn dọc phương Y để đặt đường cắt mặt cắt ngang sàn 1–1."
                )
            with sp_c4:
                cut_y_ix = st.selectbox(
                    "✍️ Vị trí MC dọc 2–2:",
                    range(len(info.grid.x_spans_m)),
                    format_func=lambda ix: f"Nhịp {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}",
                    key=f"p4_slab_cut22_ix_{ver}", help="Chọn dải ô sàn dọc phương X để đặt đường cắt mặt cắt dọc sàn 2–2."
                )

            from utils.perf_cache import cached_plotly_figure, compute_info_sig

            _slab_dark = bool(st.session_state.get("plan_dark_bg", True))
            _slab_sig = {
                "info": compute_info_sig(info),
                "slabs": results.slab_results,
                "st": int(sel_st_idx),
                "ly": str(sl_layer),
                "dark": _slab_dark,
                "cx": int(cut_x_iy),
                "cy": int(cut_y_ix),
            }
            fig_slab_plan = cached_plotly_figure(
                "p4_slab_plan_2d",
                _slab_sig,
                lambda: plot_slab_rebar_plan_2d(
                    info,
                    results.slab_results,
                    story_idx=int(sel_st_idx),
                    layer_mode=str(sl_layer),
                    dark_bg=_slab_dark,
                    cut_x_bay_iy=int(cut_x_iy),
                    cut_y_bay_ix=int(cut_y_ix),
                    show_section_cuts=True,
                ),
            )
            with slab_plan_box:
                st.plotly_chart(
                    fig_slab_plan,
                    width="stretch",
                    key=f"p4_slab_plan_2d_{ver}",
                    config=_PLOTLY_CFG,
                )

            st.markdown("##### ✂️ Bản vẽ Mặt cắt Ngang (MC 1–1) & Mặt cắt Dọc (MC 2–2) cốt thép Sàn — TCVN 5574:2018")
            st.plotly_chart(
                plot_slab_cross_section_x_2d(
                    info,
                    results.slab_results,
                    story_idx=int(sel_st_idx),
                    bay_iy=int(cut_x_iy),
                    dark_bg=_slab_dark,
                ),
                width="stretch",
                key=f"p4_slab_sec_11_{ver}",
                config=_PLOTLY_CFG,
            )
            st.plotly_chart(
                plot_slab_long_section_y_2d(
                    info,
                    results.slab_results,
                    story_idx=int(sel_st_idx),
                    bay_ix=int(cut_y_ix),
                    dark_bg=_slab_dark,
                ),
                width="stretch",
                key=f"p4_slab_sec_22_{ver}",
                config=_PLOTLY_CFG,
            )

        with st.expander("📝 Thuyết minh tính toán chi tiết từng ô sàn", expanded=False):
            from core.design.slab_continuity import build_slab_continuity_memo
            st.markdown(build_slab_continuity_memo(info, results.slab_results))
            st.divider()
            st.markdown(build_slab_calc_memo(info, results.slab_results[sel_idx]))


@_fragment
def _render_beam_design_tab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    full_res = st.session_state.get("building_analysis")
    bundle = st.session_state.get("frame_bundle")
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    cur_sig = _compute_sync_sig(info, layers)

    render_zone_header(
        "Thiết kế Toàn bộ Hệ Dầm — Phân tách chuẩn Dầm đơn (1 nhịp) & Dầm liên tục (N nhịp)",
        "auto",
        f"Bê tông {info.materials.concrete_grade} • Thép dọc {info.materials.main_rebar_grade} • Đai {info.materials.stirrup_rebar_grade} • Thống nhất thép chạy suốt & gối giữa TCVN 5574:2018",
    )

    if full_res is not None:
        source_beams = full_res.all_beam_envelopes
        cnt = full_res.summary_counts
        sync_warns = _check_step3_sync_warnings(info, full_res)
        if sync_warns:
            st.error(
                "⚠️ **Cảnh báo lệch đồng bộ Tab 1 → Bước 3:** "
                + " ".join(sync_warns)
                + " Vui lòng quay lại **Bước 3** bấm chạy giải FEM lại trước khi chọn thép!"
            )
        else:
            st.info(
                f"🤖 Sẵn sàng thiết kế toàn bộ **{len(source_beams)} đoạn dầm** đồng bộ 100% từ Bước 3: "
                f"**{cnt['n_main_beams']} Dầm chính (DC)** · **{cnt['n_long_beams']} Dầm dọc (DD)** · **{cnt['n_sec_beams']} Dầm phụ (DP)**."
            )
    elif bundle is not None:
        source_beams = bundle.beam_envelopes
    else:
        st.warning("Chưa có kết quả phân tích/thiết kế. Hãy nhấn nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang (hệ thống sẽ tự chạy giải FEM Bước 3 và tính đồng bộ toàn bộ cấu kiện).")
        return

    if results.beam_results and st.session_state.get("p4_beam_sync_sig") not in (None, cur_sig):
        st.warning(
            "⚠️ Kết quả cốt thép dầm hiện tại được tính trước khi mô hình Tab 1 / tải trọng Tab 2 thay đổi. "
            "Hãy bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để đồng bộ toàn công trình."
        )

    st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động tính / cập nhật toàn bộ cấu kiện.")

    if results.beam_results:
        # Tự động gắn phân loại Dầm đơn / Dầm liên tục nếu mở từ file dự án cũ
        if any("continuity_type" not in r for r in results.beam_results):
            apply_continuous_beam_design_rules(info, results.beam_results)
            reapply_saved_overrides(info, results, "beam")

        all_warns: List[str] = []
        for r in results.beam_results:
            all_warns.extend(validate_beam_detailing(r))
        render_design_status_cards(results.beam_results, "đoạn dầm", all_warns)

        # Kiểm tra điều kiện neo thép gối dầm vào Cột biên mỏng (TCVN 5574:2018 §10.3.2)
        anch_all = check_beam_end_anchorage_tcvn5574(info, results.beam_results)
        anch_warns = [a for a in anch_all if not a["ok"]]
        if anch_all:
            if anch_warns:
                st.warning(
                    f"⚠️ **Cảnh báo neo thép gối dầm vào Cột biên mỏng ({len(anch_warns)}/{len(anch_all)} đầu gối biên):** "
                    "Có thanh thép đường kính lớn neo vào mặt cột mỏng (≤ 200–250 mm) không đủ đoạn thẳng ngang tối thiểu trước móc 90° theo TCVN 5574:2018. "
                    "Nên hạ đường kính tăng số thanh hoặc mở rộng tiết diện cột biên."
                )
            _anch_title = (
                f"🔩 Kiểm tra Neo thép gối dầm vào Cột biên (TCVN 5574:2018 §10.3.2) — "
                + (f"⚠️ {len(anch_warns)} đầu gối cần lưu ý" if anch_warns else f"✅ {len(anch_all)}/{len(anch_all)} đầu gối đạt (bẻ móc 90°)")
            )
            with st.expander(_anch_title, expanded=bool(anch_warns)):
                show_rows = anch_warns if anch_warns else anch_all
                df_anch = pd.DataFrame(
                    [
                        {
                            "🤖 Dầm": a["beam_id"],
                            "🤖 Đầu gối": a["end_label"],
                            "🤖 Cột biên": f"{a['col_axis']} ({a['col_section']})",
                            "🤖 Mặt cột (mm)": a["h_col_dir_mm"],
                            "🤖 Thép gối": a["rebar_label"],
                            "🤖 l_an (mm)": a["l_an_mm"],
                            "🤖 Ngang có / Yêu cầu": f"{a['l_horiz_mm']} / {a['l_horiz_min_mm']} mm",
                            "🤖 Móc 90° đứng (mm)": a["hook_leg_mm"],
                            "🤖 Đánh giá": a["status_label"],
                            "🤖 Khuyến nghị thi công": a["recommendation"],
                        }
                        for a in show_rows
                    ]
                )
                st.dataframe(df_anch, width="stretch", hide_index=True)

        # Hiển thị kết quả thiết kế Cốt thép Hệ Đà kiềng (DK-... tại cốt ±0.00)
        _dk_list = getattr(results, "tie_beam_results", None) or []
        if _dk_list:
            _dk_fail = sum(1 for x in _dk_list if "KHÔNG ĐẠT" in str(x.get("overall_status", "")).upper())
            _dk_title = (
                f"🧱 Thiết kế Cốt thép Hệ Đà kiềng tại cốt ±0.00 ({len(_dk_list)} đoạn DK) — "
                + (f"❌ {_dk_fail} KHÔNG ĐẠT" if _dk_fail else "✅ 100% ĐẠT")
            )
            with st.expander(_dk_title, expanded=bool(_dk_fail)):
                df_dk = pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu": x["beam_id"],
                            "🤖 Trục": x.get("axis_label", ""),
                            "🤖 L (m)": x["span_m"],
                            "🤖 b×h (mm)": f"{x['b_mm']}×{x['h_mm']}",
                            "🤖 Thép gối trái": x["top_left"]["rebar_label"],
                            "🤖 Thép nhịp dưới": x["bot_mid"]["rebar_label"],
                            "🤖 Thép gối phải": x["top_right"]["rebar_label"],
                            "🤖 Cốt đai": x["shear"]["label"],
                            "🤖 Kết luận": x["overall_status"],
                        }
                        for x in _dk_list
                    ]
                )
                st.dataframe(df_dk, width="stretch", hide_index=True)
                st.caption("📌 Kết quả thép Đà kiềng tự động đồng bộ sang Bảng thống kê thép BBS (Bước 5) và Thuyết minh Word (Bước 6).")

        beam_lines_now = group_beam_lines(info, results.beam_results)
        n_cont_l = sum(1 for ln in beam_lines_now if ln["is_continuous"])
        n_sgl_l = sum(1 for ln in beam_lines_now if not ln["is_continuous"])
        st.caption(
            f"📌 Phân loại sơ đồ làm việc toàn công trình: **{n_cont_l} tuyến Dầm liên tục** (nhiều nhịp nối tiếp — "
            f"thống nhất thép chạy suốt toàn tuyến & gối giữa xuyên cột) • **{n_sgl_l} Dầm đơn** (1 nhịp độc lập — neo bẻ mỏ 2 đầu)."
        )

        f1, f2, f3 = st.columns(3)
        avail_types = list(dict.fromkeys(r.get("beam_type", "Dầm chính") for r in results.beam_results))
        avail_stories = list(dict.fromkeys(r["story_name"] for r in results.beam_results))
        avail_schemes = list(dict.fromkeys("Dầm liên tục" if r.get("is_continuous") else "Dầm đơn (1 nhịp)" for r in results.beam_results))
        with f1:
            sel_types = st.multiselect("✍️ Lọc loại dầm:", avail_types, default=avail_types, key=f"p4_beam_type_f_{ver}", help="Lọc bảng hiển thị theo loại dầm (Dầm chính, Dầm dọc, Dầm phụ).")
        with f2:
            sel_stories = st.multiselect("✍️ Lọc tầng:", avail_stories, default=avail_stories, key=f"p4_beam_story_f_{ver}", help="Lọc dữ liệu hiển thị theo các tầng đã chọn.")
        with f3:
            sel_schemes = st.multiselect("✍️ Lọc sơ đồ dầm:", avail_schemes, default=avail_schemes, key=f"p4_beam_sch_f_{ver}", help="Lọc giữa các dầm liên tục nhiều nhịp và dầm đơn 1 nhịp độc lập.")

        shown_beams = [
            r
            for r in results.beam_results
            if r.get("beam_type", "Dầm chính") in sel_types
            and r["story_name"] in sel_stories
            and ("Dầm liên tục" if r.get("is_continuous") else "Dầm đơn (1 nhịp)") in sel_schemes
        ]

        rows = [
            {
                "🤖 Ký hiệu (Tab 1)": r["beam_id"],
                "🤖 Sơ đồ dầm": r.get("continuity_type", "Dầm đơn (1 nhịp)"),
                "🤖 Loại dầm": r.get("beam_type", "Dầm chính"),
                "🤖 Tầng": r["story_name"],
                "🤖 b×h (mm)": f"{r['b_mm']}×{r['h_mm']}",
                "🤖 Gối trái": f"{r['top_left']['rebar_label']} ({r.get('left_support_type', 'Biên')})",
                "🤖 Dưới nhịp": f"{r['bot_mid']['rebar_label']} ({r['bot_mid']['As_req_mm2']:.0f}/{r['bot_mid']['As_prov_mm2']:.0f})",
                "🤖 Gối phải": f"{r['top_right']['rebar_label']} ({r.get('right_support_type', 'Biên')})",
                "🤖 Thép đai": r["shear"]["label"],
                "🤖 V / Qu (kN)": f"{r['shear']['V_max_kN']} / {r['shear']['Qu_capacity_kN']}",
                "🤖 Nguồn thép": r.get("rebar_source", "🤖 Mặc định"),
                "🤖 Kết luận": r["overall_status"],
            }
            for r in shown_beams
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        _bm_upsize = suggest_failed_beams_upsize_plan(st.session_state.project_info, results.beam_results)
        if _bm_upsize.has_changes:
            with st.container(border=True):
                st.error(f"❌ **CẢNH BÁO DẦM KHÔNG ĐẠT KHẢ NĂNG CHỊU LỰC:** {_bm_upsize.summary}")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Dầm": c.display_id,
                                "🤖 Tầng": c.story_name,
                                "🤖 Cũ (mm)": f"{c.old_b_mm}×{c.old_h_mm}",
                                "🤖 Đề xuất (mm)": f"{c.new_b_mm}×{c.new_h_mm}",
                                "🤖 Nguyên nhân": c.reason,
                            }
                            for c in _bm_upsize.changes
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                render_action_button_marker(False)
                if st.button(
                    "🔴 Đồng ý tăng tiết diện Dầm không đạt & Quay về Bước 1 (Thông số đầu vào)",
                    type="primary",
                    width="stretch",
                    key=f"p4_btn_upsize_beams_{ver}", help='Thực hiện thao tác: Đồng ý tăng tiết diện Dầm không đạt & Quay về Bước 1 (Thông số đầu vào).',
                ):
                    from ui.components.step4_failure_advisor import sync_upsize_plan_and_return_to_step1

                    apply_section_upsize_plan(st.session_state.project_info, _bm_upsize)
                    sync_upsize_plan_and_return_to_step1(
                        st.session_state.project_info,
                        st.session_state,
                        _bm_upsize,
                        source_label="Bước 4 — Thiết kế Hệ Dầm",
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()
        elif results.beam_results:
            render_action_button_marker(True)
            st.button(
                "✅ Toàn bộ Hệ Dầm đã ĐẠT (Đã khóa đề xuất tăng tiết diện)",
                disabled=True,
                width="stretch",
                key=f"p4_btn_beams_ok_locked_{ver}", help='Thực hiện thao tác: Toàn bộ Hệ Dầm đã ĐẠT (Đã khóa đề xuất tăng tiết diện).',
            )

        if not shown_beams:
            return

        st.divider()
        st.subheader("🔎 Bản vẽ Mặt cắt dọc (Dầm đơn / Tuyến Dầm liên tục), 3 Mặt cắt ngang & Thuyết minh")
        beam_ids = [r["beam_id"] for r in shown_beams]
        sel_id = st.selectbox(
            "✍️ Chọn nhịp dầm để xem bản vẽ, tùy chỉnh cốt thép & thuyết minh:",
            beam_ids,
            format_func=lambda bid: next(
                (f"{r['beam_id']} — {r['story_name']} • {r.get('continuity_type', 'Dầm đơn')}" for r in shown_beams if r["beam_id"] == bid),
                bid,
            ),
            key=f"p4_sel_beam_id_{ver}", help="Chọn 1 nhịp dầm để xem mặt cắt dọc/ngang cốt thép 2D, kiểm tra nứt–võng SLS, thuyết minh và tùy chỉnh thép."
        )
        sel_b = next(r for r in shown_beams if r["beam_id"] == sel_id)

        if sel_b.get("continuity_note"):
            st.info(f"📐 **{sel_b.get('continuity_type', '')}:** {sel_b['continuity_note']}")
        _tor = sel_b.get("torsion") or {}
        if float(_tor.get("T_max_kNm", 0.0) or 0.0) > 0.0:
            _tor_msg = (
                f"🌀 **Kiểm tra Xoắn ban công (TCVN 5574 Mục 8.1.4):** "
                f"T = **{_tor.get('T_max_kNm', 0.0)} kNm** (T_crc = {_tor.get('T_crack_kNm', 0.0)} kNm, "
                f"T0 = {_tor.get('T_limit_crush_kNm', 0.0)} kNm) • {_tor.get('note', '')}"
            )
            if _tor.get("ok", True):
                st.info(_tor_msg)
            else:
                st.error(_tor_msg)

        bm_sys_col, bm_usr_col = st.columns([1.05, 1.15], gap="medium")
        with bm_sys_col:
            with st.container(border=True):
                st.markdown(f"**🤖 Hệ thống tính & đề xuất — {sel_b['beam_id']} ({sel_b['b_mm']}×{sel_b['h_mm']} mm)**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Vị trí": f"Gối trái ({sel_b.get('left_support_type', 'Biên')})", "Thép hiện hành": sel_b["top_left"]["rebar_label"], "As yc / bt (mm²)": f"{sel_b['top_left']['As_req_mm2']:.0f} / {sel_b['top_left']['As_prov_mm2']:.0f}"},
                            {"Vị trí": "Dưới giữa nhịp", "Thép hiện hành": sel_b["bot_mid"]["rebar_label"], "As yc / bt (mm²)": f"{sel_b['bot_mid']['As_req_mm2']:.0f} / {sel_b['bot_mid']['As_prov_mm2']:.0f}"},
                            {"Vị trí": f"Gối phải ({sel_b.get('right_support_type', 'Biên')})", "Thép hiện hành": sel_b["top_right"]["rebar_label"], "As yc / bt (mm²)": f"{sel_b['top_right']['As_req_mm2']:.0f} / {sel_b['top_right']['As_prov_mm2']:.0f}"},
                            {"Vị trí": "Cốt đai chịu cắt", "Thép hiện hành": sel_b["shear"]["label"], "As yc / bt (mm²)": f"V={sel_b['shear']['V_max_kN']}/{sel_b['shear']['Qu_capacity_kN']} kN"},
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{sel_b.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Sơ đồ: **{sel_b.get('continuity_type', 'Dầm đơn')}** • "
                    f"Kết luận: **{sel_b['overall_status']}**"
                )
        with bm_usr_col:
            render_beam_override_panel(info, results, sel_b, ver)

        with st.expander(f"📝 Thuyết minh tính toán chi tiết {sel_b.get('beam_type', 'Dầm')} {sel_b['beam_id']}", expanded=False):
            st.markdown(build_beam_calc_memo(info, sel_b))

        # Vẽ mặt cắt dọc: tự động vẽ TOÀN TUYẾN nếu là Dầm liên tục, hoặc 1 nhịp nếu là Dầm đơn
        dark_bg_now = bool(st.session_state.get("plan_dark_bg", True))
        if sel_b.get("is_continuous", False) and sel_b.get("beam_line_id"):
            line_spans = sorted(
                [r for r in results.beam_results if r.get("beam_line_id") == sel_b.get("beam_line_id")],
                key=lambda x: int(x.get("span_index_in_line", 0)),
            )
            bm_long_box = st.container()
            draw_mode = st.radio(
                "✍️ Chế độ bản vẽ mặt cắt dọc:",
                ["Toàn tuyến Dầm liên tục (tất cả các nhịp)", "Trích chi tiết riêng nhịp đang chọn"],
                horizontal=True,
                key=f"p4_bm_draw_mode_{ver}", help="Xem liên tục toàn tuyến dầm xuyên qua nhiều cột (chuẩn thi công) hoặc trích riêng 1 nhịp đang chọn."
            )
            from utils.perf_cache import cached_plotly_figure

            if draw_mode.startswith("Toàn tuyến") and len(line_spans) >= 2:
                fig_bm_long = cached_plotly_figure(
                    "p4_bm_cont_long_2d",
                    {"spans": line_spans, "title": sel_b.get("beam_line_title", ""), "dark": dark_bg_now},
                    lambda: plot_continuous_beam_longitudinal_2d(
                        line_spans,
                        line_title=sel_b.get("beam_line_title", ""),
                        dark_bg=dark_bg_now,
                    ),
                )
            else:
                fig_bm_long = cached_plotly_figure(
                    "p4_bm_single_long_2d",
                    {"b": sel_b, "dark": dark_bg_now},
                    lambda: plot_beam_longitudinal_2d(sel_b, dark_bg=dark_bg_now),
                )
            with bm_long_box:
                st.plotly_chart(
                    fig_bm_long,
                    width="stretch",
                    key=f"p4_bm_long_2d_{ver}",
                    config=_PLOTLY_CFG,
                )
        else:
            st.plotly_chart(
                plot_beam_longitudinal_2d(sel_b, dark_bg=dark_bg_now),
                width="stretch",
                key=f"p4_bm_long_2d_{ver}",
                config=_PLOTLY_CFG,
            )

        lbl_sup_l = f"MC {sel_b.get('left_support_type', 'Gối trái')} ({sel_b.get('left_support_name', '1-1')})"
        lbl_sup_r = f"MC {sel_b.get('right_support_type', 'Gối phải')} ({sel_b.get('right_support_name', '3-3')})"

        v1, v2, v3 = st.columns(3)
        with v1:
            st.plotly_chart(
                plot_beam_section(
                    sel_b["beam_id"],
                    sel_b["b_mm"],
                    sel_b["h_mm"],
                    sel_b["top_left"]["main_count"],
                    sel_b["top_left"]["main_diam_mm"],
                    sel_b["top_left"]["add_count"],
                    sel_b["top_left"]["add_diam_mm"],
                    sel_b["bot_mid"]["main_count"],
                    sel_b["bot_mid"]["main_diam_mm"],
                    0,
                    0,
                    sel_b["shear"]["label"],
                    f"{lbl_sup_l} (1-1)",
                ),
                width="stretch",
                key=f"p4_bm_sec_sup_{ver}",
                config=_PLOTLY_CFG,
            )
        with v2:
            st.plotly_chart(
                plot_beam_section(
                    sel_b["beam_id"],
                    sel_b["b_mm"],
                    sel_b["h_mm"],
                    sel_b["top_left"]["main_count"],
                    sel_b["top_left"]["main_diam_mm"],
                    0,
                    0,
                    sel_b["bot_mid"]["main_count"],
                    sel_b["bot_mid"]["main_diam_mm"],
                    sel_b["bot_mid"]["add_count"],
                    sel_b["bot_mid"]["add_diam_mm"],
                    sel_b["shear"]["label"],
                    "MC Giữa nhịp (2-2)",
                ),
                width="stretch",
                key=f"p4_bm_sec_mid_{ver}",
                config=_PLOTLY_CFG,
            )
        with v3:
            st.plotly_chart(
                plot_beam_section(
                    sel_b["beam_id"],
                    sel_b["b_mm"],
                    sel_b["h_mm"],
                    sel_b["top_right"]["main_count"],
                    sel_b["top_right"]["main_diam_mm"],
                    sel_b["top_right"]["add_count"],
                    sel_b["top_right"]["add_diam_mm"],
                    sel_b["bot_mid"]["main_count"],
                    sel_b["bot_mid"]["main_diam_mm"],
                    0,
                    0,
                    sel_b["shear"]["label"],
                    f"{lbl_sup_r} (3-3)",
                ),
                width="stretch",
                key=f"p4_bm_sec_supr_{ver}",
                config=_PLOTLY_CFG,
            )

        # --- KIỂM TRA TTGH2: KHE NỨT a_crc & ĐỘ VÕNG DÀI HẠN f (TCVN 5574:2018 & TCVN 2737:2023) ---
        from config.load_standards import IMPORTANCE_FACTORS as _IMP_F_BM
        _gn_bm_sls = float(_IMP_F_BM.get(getattr(info, "importance_class", ""), 1.0))
        sls_b = check_beam_sls_tcvn5574(
            sel_b,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            gamma_n=_gn_bm_sls,
        )
        with st.expander(
            f"🔍 Kiểm tra TTGH2 (Nứt a_crc & Võng dài hạn f) — {sel_b['beam_id']}: {sls_b['status_label']} "
            f"(a_crc = {sls_b['a_crc_long_max_mm']:.3f}/0.30 mm | f = {sls_b['f_long_mm']:.1f}/{sls_b['f_allow_mm']:.1f} mm)",
            expanded=(not sls_b["overall_ok"]) or (float(sel_b.get("span_m", 0.0)) >= 4.8),
        ):
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("🤖 M_crc nhịp / gối", f"{sls_b['mid']['M_crc_kNm']} / {sls_b['sup']['M_crc_kNm']}", "kN·m")
            s2.metric(
                "🤖 Khe nứt dài hạn max",
                f"{sls_b['a_crc_long_max_mm']:.3f} mm",
                f"GH ≤ 0.30 mm ({'ĐẠT' if sls_b['crack_ok'] else 'VƯỢT'})",
            )
            s3.metric(
                "🤖 Khe nứt ngắn hạn max",
                f"{sls_b['a_crc_short_max_mm']:.3f} mm",
                "GH ≤ 0.40 mm",
            )
            s4.metric(
                "🤖 Võng dài hạn f / [f]",
                f"{sls_b['f_long_mm']:.2f} / {sls_b['f_allow_mm']:.2f} mm",
                f"L/250 ({'ĐẠT' if sls_b['defl_ok'] else 'VƯỢT'})",
            )
            st.markdown(sls_b["memo_md"])

            if st.checkbox(f"📋 Quét kiểm tra Nứt & Võng cho toàn bộ {len(shown_beams)} dầm đang lọc", value=False, key=f"p4_bm_sls_all_{ver}", help="Chạy kiểm tra bề rộng vết nứt a_crc và độ võng dài hạn TTGH2 (TCVN 5574:2018) cho toàn bộ dầm đang lọc."):
                all_sls_rows = []
                for br in shown_beams:
                    sr = check_beam_sls_tcvn5574(br, info.materials.concrete_grade, info.materials.main_rebar_grade, gamma_n=_gn_bm_sls)
                    all_sls_rows.append(
                        {
                            "🤖 Dầm": sr["beam_id"],
                            "🤖 Tầng": sr["story_name"],
                            "🤖 L (m)": sr["L_m"],
                            "🤖 b×h": sr["section"],
                            "🤖 a_crc dài hạn (mm)": sr["a_crc_long_max_mm"],
                            "🤖 a_crc ngắn hạn (mm)": sr["a_crc_short_max_mm"],
                            "🤖 Võng f (mm)": sr["f_long_mm"],
                            "🤖 [f] cho phép (mm)": sr["f_allow_mm"],
                            "🤖 Quy chuẩn [f]": sr.get("f_allow_formula", "L/250"),
                            "🤖 Kết luận TTGH2": sr["status_label"],
                        }
                    )
                st.dataframe(pd.DataFrame(all_sls_rows), width="stretch", hide_index=True)

        used_diams = sorted(
            {
                d
                for d in [
                    sel_b["top_left"]["main_diam_mm"],
                    sel_b["top_left"]["add_diam_mm"],
                    sel_b["top_right"]["add_diam_mm"],
                    sel_b["bot_mid"]["main_diam_mm"],
                    sel_b["bot_mid"]["add_diam_mm"],
                ]
                if d > 0
            }
        )
        if used_diams:
            anch_rows = []
            for d in used_diams:
                sp = calc_anchorage_and_lap(d, info.materials.concrete_grade, info.materials.main_rebar_grade)
                anch_rows.append(
                    {
                        "🤖 Đường kính": f"Ø{sp.diameter_mm}",
                        "🤖 R_bond (MPa)": sp.R_bond_MPa,
                        "🤖 Neo kéo l_an (mm)": f"{sp.l_an_tension_mm} ({sp.ratio_lan_d}d)",
                        "🤖 Neo nén l_an (mm)": sp.l_an_comp_mm,
                        "🤖 Nối kéo l_lap (mm)": f"{sp.l_lap_tension_mm} ({sp.ratio_lap_d}d)",
                        "🤖 Nối nén l_lap (mm)": sp.l_lap_comp_mm,
                        "🤖 Quy tắc nối & cắt (TCVN 5574)": (
                            f"Cắt gối L/3 ≥ {round(sel_b['span_m'] / 3.0, 2)}m • "
                            + ("Trên nối giữa nhịp, dưới nối vùng gối" if sel_b.get("is_continuous") else "Neo bẻ mỏ 90° hai gối biên")
                        ),
                    }
                )
            st.dataframe(pd.DataFrame(anch_rows), width="stretch", hide_index=True)
