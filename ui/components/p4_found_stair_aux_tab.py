"""Giao diện tab thiết kế Nền móng, Cầu thang bộ và Cấu kiện phụ (Bước 4)."""

"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import inspect

import pandas as pd
import streamlit as st

from core.analysis.load_transfer import build_full_load_transfer_report, compute_all_column_base_loads
from core.design.aux_elements import design_lintel, design_underground_tank
from core.design.foundation_design import ensure_pile_cap_cage_fields
from core.design.slab_design import design_slab_panel
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.metric_cards import render_design_status_cards
from ui.components.rebar_override_panel import (
    render_foundation_override_panel,
    render_stair_override_panel,
)
from ui.ui_helpers import render_action_button_marker, render_lazy_tab_bar, render_zone_header
from utils.calc_notes import build_aux_calc_memo, build_foundation_calc_memo, build_stair_calc_memo
from ui.components.rebar_drawings_2d import (
    plot_basement_rebar_plan_2d,
    plot_basement_section_2d,
    plot_beam_longitudinal_2d,
    plot_foundation_detail_2d,
    plot_stair_plan_schematic_2d,
    plot_stair_rebar_plan_2d,
    plot_stair_section_2d,
)
from ui.components.foundation_advanced_view import render_foundation_settlement_and_strap_panel

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())

from ui.components.p4_design_helpers import _compute_stairwell_sync_sig, _compute_sync_sig, _format_prelim_fnd_label


def _render_foundation_subtab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    pre = info.preliminary
    full_res = st.session_state.get("building_analysis")
    cur_sig = _compute_sync_sig(info, layers)

    _bm_fnd_ui = getattr(info, "basement", None)
    _has_bm_ui = bool(_bm_fnd_ui is not None and getattr(_bm_fnd_ui, "enabled", False))
    _df_eff_ui = (
        float(info.get_effective_foundation_embedment_m())
        if hasattr(info, "get_effective_foundation_embedment_m")
        else float(info.soil.foundation_depth_m)
    )
    _df_lbl_ui = (
        f"Df_eff = {_df_eff_ui:.2f} m (từ nền hầm)"
        if _has_bm_ui
        else f"Df = {info.soil.foundation_depth_m} m"
    )
    render_zone_header(
        f"Thiết kế Nền Móng — Giải pháp: {info.soil.foundation_type}",
        "mixed",
        f"Bê tông {info.materials.concrete_grade} • Thép móng {info.materials.main_rebar_grade} • {_df_lbl_ui}",
    )

    from utils.perf_cache import cached_column_base_loads, cached_load_transfer_report

    lt_report = cached_load_transfer_report(info, finishing_layers=layers)
    base_loads = cached_column_base_loads(info, finishing_layers=layers)
    base_loads_dicts = [x.to_dict() for x in base_loads]
    st.session_state.all_column_base_loads = base_loads_dicts

    fem_sup_map = (
        {r.axis_label: r for r in full_res.all_support_envelopes}
        if full_res is not None
        else {}
    )

    if results.foundation_results and st.session_state.get("p4_fnd_sync_sig") not in (None, cur_sig):
        st.warning(
            "⚠️ Mô hình Tab 1 hoặc tải trọng Tab 2 đã thay đổi sau lần tính móng gần nhất. "
            "Hãy bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để cập nhật đồng bộ."
        )

    use_fem_moments = st.checkbox(
        "✍️ Kết hợp phản lực & mô-men chân cột thực từ FEM Bước 3 (khuyến nghị — thiên an toàn lấy max(Tab 2, FEM))",
        value=bool(fem_sup_map),
        disabled=not bool(fem_sup_map),
        key=f"f_use_fem_m_{ver}", help="Khuyến nghị bật: lấy giá trị bất lợi max(Truyền tải Bước 2, FEM Bước 3) kèm mô-men chân cột M_x, M_y để thiết kế móng thiên về an toàn."
    )
    red_txt = (
        f" • Giảm HT ψ_n: -{lt_report.live_load_reduction_des_kN:,.1f} kN"
        if lt_report.live_load_reduction_applied
        else ""
    )
    if fem_sup_map:
        st.caption(
            f"📌 Đã liên kết **{len(fem_sup_map)} gối chân cột FEM** với báo cáo truyền tải 4 cấp Tab 2 "
            f"(ΣN_tc = {lt_report.total_at_foundations_std_kN:,.1f} kN | ΣN_tt = {lt_report.total_at_foundations_des_kN:,.1f} kN, γ_n = {lt_report.gamma_n}{red_txt})."
        )
    else:
        st.caption(
            f"📌 Đang dùng nguồn truyền tải 4 cấp Tab 2 (ΣN_tc = {lt_report.total_at_foundations_std_kN:,.1f} kN | "
            f"ΣN_tt = {lt_report.total_at_foundations_des_kN:,.1f} kN{red_txt}) + mô-men ước tính M = N·(M/N). Chạy Bước 3 để lấy mô-men FEM thực."
        )

    _col_sync_lbl = (
        "✍️ Tự động lấy tiết diện Cột Tầng hầm / Bán hầm (CH-...) riêng từng trục (Tab 1)"
        if _has_bm_ui
        else "✍️ Tự động lấy kích thước cổ cột riêng từng trục tại Tầng Trệt (Tab 1 / Tab 6)"
    )
    sync_t1_cols = st.checkbox(
        _col_sync_lbl,
        value=True,
        key=f"f_sync_t1_cols_{ver}", help="Tự động lấy đúng tiết diện cổ cột riêng của từng trục tại tầng thấp nhất (từ Bước 1) để kiểm tra chọc thủng móng chính xác."
    )

    c1, c2, c3, c4 = st.columns(4)
    cb_opts = sorted({200, 220, 250, 300, 350, 400, int(pre.col_b_mm)})
    ch_opts = sorted({200, 250, 300, 350, 400, 450, 500, int(pre.col_h_mm)})
    with c1:
        col_b = st.selectbox(
            "✍️ Cổ cột b mặc định (mm)",
            cb_opts,
            index=cb_opts.index(int(pre.col_b_mm)) if int(pre.col_b_mm) in cb_opts else 0,
            disabled=sync_t1_cols,
            key=f"f_col_b_{ver}", help="Chiều cao tiết diện dầm (mm), sơ bộ theo TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp đối với dầm chính."
        )
    with c2:
        col_h = st.selectbox(
            "✍️ Cổ cột h mặc định (mm)",
            ch_opts,
            index=ch_opts.index(int(pre.col_h_mm)) if int(pre.col_h_mm) in ch_opts else 0,
            disabled=sync_t1_cols,
            key=f"f_col_h_{ver}", help="Chiều cao tiết diện dầm (mm), sơ bộ theo TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp đối với dầm chính."
        )
    with c3:
        m_ratio = st.number_input(
            "✍️ Tỷ số lệch tâm dự phòng M/N (m)",
            0.0,
            0.25,
            0.06,
            0.01,
            key=f"f_m_ratio_{ver}",
            help="Dùng khi chưa chạy FEM Bước 3 hoặc làm cận dưới tối thiểu nếu mô-men FEM nhỏ hơn.",
        )
    with c4:
        def_pile_len = min(35.0, max(4.0, float(getattr(info.soil, "pile_length_m", 12.0) or 12.0)))
        pile_len = st.number_input(
            "✍️ Chiều dài cọc ép dự kiến (m)",
            4.0,
            35.0,
            def_pile_len,
            1.0,
            disabled=(info.soil.foundation_type != "Móng cọc ép"),
            key=f"f_pile_len_{ver}", help="Chiều dài cọc ép dự kiến Lp (m) từ mũi đài xuống tầng đất chịu lực (dùng tính sức chịu tải cọc và khối lượng BOQ cọc)."
        )
        if info.soil.foundation_type == "Móng cọc ép":
            info.soil.pile_length_m = float(pile_len)

    st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động tính / cập nhật toàn bộ cấu kiện.")

    if results.foundation_results:
        render_design_status_cards(results.foundation_results, "móng")
        rows = []
        for r in results.foundation_results:
            row = {
                "🤖 Ký hiệu": r["foundation_id"],
                "🤖 Trục cột": r["axis_id"],
                "🤖 Cổ cột (mm)": r.get("col_neck_label", f"{pre.col_b_mm}×{pre.col_h_mm}"),
                "🤖 Nguồn tải": r.get("load_source", "Truyền tải Tab 2"),
                "🤖 N_tt (kN)": r["N_design_kN"],
                "📌 Sơ bộ Tab 1.6": r.get("prelim_ref", _format_prelim_fnd_label(info, r["foundation_id"])),
                "🤖 Thiết kế L×B×H (m)": f"{r['L_m']}×{r['B_m']}×{r['H_m']}",
            }
            if r["foundation_type"] == "Móng cọc ép":
                row["🤖 Số cọc"] = f"{r['pile_count']} cọc {r['pile_section_mm']}×{r['pile_section_mm']}"
                row["🤖 P_max / P_tk (kN)"] = f"{r['P_max_pile_kN']} / {r['P_allow_pile_kN']}"
                _eta_g = float(r.get("pile_group_efficiency", 1.0) or 1.0)
                _t_up = float(r.get("P_uplift_max_kN", 0.0) or 0.0)
                _h_1c = float(r.get("H_pile_max_kN", 0.0) or 0.0)
                _h_al = float(r.get("H_pile_allow_kN", 0.0) or 0.0)
                row["🤖 Nhóm / Nhổ / Ngang"] = f"η={_eta_g:.2f} • Kéo={_t_up:.0f} • H={_h_1c:.1f}/{_h_al:.0f} kN"
            else:
                row["🤖 p_đáy / R_gh (kPa)"] = f"{r['p_base_std_kPa']} / {r['R0_allow_kPa']}"
            row["🤖 Chọc thủng (kN)"] = f"{r['punch_force_kN']} / {r['punch_capacity_kN']}"
            row["🤖 Thép đáy X / Y"] = f"{r['rebar_x_label']} | {r['rebar_y_label']}"
            if r["foundation_type"] == "Móng cọc ép":
                ensure_pile_cap_cage_fields(r)
                row["🤖 Rọ lớp trên (X/Y)"] = f"{r['top_rebar_x_label']} | {r['top_rebar_y_label']}"
                row["🤖 Đai hông & Râu cọc"] = f"{r['side_hoop_label']} • {r['pile_dowel_label']}"
            if r.get("extra_beam_rebar"):
                row["🤖 Dầm móng"] = r["extra_beam_rebar"]
            row["🤖 Nguồn thép"] = r.get("rebar_source", "🤖 Mặc định")
            row["🤖 Kết luận"] = r["overall_status"]
            rows.append(row)
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        f_opts = [f"{r['foundation_id']} — Trục {r['axis_id']} (N_tt={r['N_design_kN']} kN)" for r in results.foundation_results]
        sel_fi = st.selectbox(
            "✍️ Chọn móng để đối chiếu, tùy chỉnh cốt thép hoặc xem thuyết minh:",
            range(len(f_opts)),
            format_func=lambda i: f_opts[i],
            key=f"p4_fnd_memo_sel_{ver}", help="Chọn 1 móng đơn/băng/đài cọc để xem bản vẽ cốt thép 2D, kiểm tra lún/chọc thủng/TCVN 10304, thuyết minh hoặc ghi đè cốt thép."
        )
        fr_cur = results.foundation_results[sel_fi]
        fnd_sys_c, fnd_usr_c = st.columns([1.05, 1.15], gap="medium")
        with fnd_sys_c:
            with st.container(border=True):
                st.markdown(f"**🤖 Hệ thống tính & đề xuất — {fr_cur['foundation_id']} ({fr_cur['L_m']}×{fr_cur['B_m']}×{fr_cur['H_m']} m)**")
                fnd_rows = [
                    {"Hạng mục": "Lưới thép đáy X / Y", "Bố trí": f"{fr_cur['rebar_x_label']} | {fr_cur['rebar_y_label']}"},
                    {"Hạng mục": "Kiểm tra chọc thủng", "Bố trí": f"{fr_cur['punch_force_kN']} / {fr_cur['punch_capacity_kN']} kN"},
                ]
                if fr_cur["foundation_type"] == "Móng cọc ép":
                    ensure_pile_cap_cage_fields(fr_cur)
                    fnd_rows.insert(0, {"Hạng mục": "Số cọc & Tải cọc", "Bố trí": f"{fr_cur['pile_count']} cọc • Pmax={fr_cur['P_max_pile_kN']}/{fr_cur['P_allow_pile_kN']} kN"})
                    fnd_rows.append({
                        "Hạng mục": "TCVN 10304 (Nhóm/Nhổ/Ngang)",
                        "Bố trí": (
                            f"η_g={float(fr_cur.get('pile_group_efficiency', 1.0)):.2f} (P_nhóm={float(fr_cur.get('P_allow_pile_group_kN', fr_cur['P_allow_pile_kN'])):.0f} kN) • "
                            f"Nhổ={float(fr_cur.get('P_uplift_max_kN', 0.0)):.1f}/{float(fr_cur.get('P_uplift_allow_kN', 0.0)):.0f} kN • "
                            f"Ngang={float(fr_cur.get('H_pile_max_kN', 0.0)):.1f}/{float(fr_cur.get('H_pile_allow_kN', 0.0)):.0f} kN"
                        ),
                    })
                    fnd_rows.append({"Hạng mục": "Rọ lớp trên X / Y", "Bố trí": f"{fr_cur['top_rebar_x_label']} | {fr_cur['top_rebar_y_label']}"})
                    fnd_rows.append({"Hạng mục": "Đai hông & Râu cọc", "Bố trí": f"{fr_cur['side_hoop_label']} • {fr_cur['pile_dowel_label']}"})
                else:
                    fnd_rows.insert(0, {"Hạng mục": "Áp lực đáy p / R", "Bố trí": f"{fr_cur['p_base_std_kPa']} / {fr_cur['R0_allow_kPa']} kPa"})
                st.dataframe(pd.DataFrame(fnd_rows), width="stretch", hide_index=True)
                st.caption(
                    f"Nguồn: **{fr_cur.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Kết luận: **{fr_cur['overall_status']}**"
                )
        with fnd_usr_c:
            render_foundation_override_panel(info, results, sel_fi, ver)

        with st.expander("📐 Bản vẽ Mặt bằng & Mặt cắt đứng bố trí cốt thép Móng 2D", expanded=True):
            fig_fp, fig_fs = plot_foundation_detail_2d(
                info,
                results.foundation_results[sel_fi],
                dark_bg=bool(st.session_state.get("plan_dark_bg", False)),
            )
            fp1, fp2 = st.columns(2, gap="small")
            with fp1:
                st.plotly_chart(fig_fp, width="stretch", key=f"p4_fnd_plan_2d_{ver}", config=_PLOTLY_CFG)
            with fp2:
                st.plotly_chart(fig_fs, width="stretch", key=f"p4_fnd_sec_2d_{ver}", config=_PLOTLY_CFG)

        with st.expander("📝 Thuyết minh tính toán chi tiết Móng", expanded=False):
            st.markdown(build_foundation_calc_memo(info, results.foundation_results[sel_fi]))
        render_foundation_settlement_and_strap_panel(info, st.session_state.results, results.foundation_results[sel_fi], st.session_state.get("project_version", 0))

    # --- THIẾT KẾ CỐT THÉP HỆ GIẰNG MÓNG / ĐÀ KIỀNG (TỰ ĐỘNG TỪ NỘI LỰC FEM + LỰC GIẰNG ĐÀI) ---
    from models.project_model import get_tie_beam_role_meta

    _tb_meta_p4 = get_tie_beam_role_meta(info)
    _dk_fnd_list = getattr(results, "tie_beam_results", None) or []
    st.divider()
    render_zone_header(
        f"🧱 Thiết kế Cốt thép {_tb_meta_p4['display_name']} ({_tb_meta_p4['level_desc']} | {getattr(info.soil, 'tie_beam_b_mm', 200)}×{getattr(info.soil, 'tie_beam_h_mm', 350)} mm)",
        "auto",
        "Giải cốt thép hoàn toàn tự động từ nội lực FEM khung 2D (uốn, cắt) kết hợp lực kéo giằng đài cọc N_tie = max(|V_chân|, 0.10·N_max) theo TCVN 5574:2018 — đồng bộ sang BOQ, BBS 11.7m, 3D & Word/DXF.",
    )
    if _dk_fnd_list:
        _dk_f_fail = sum(1 for x in _dk_fnd_list if "KHÔNG ĐẠT" in str(x.get("overall_status", "")).upper())
        dk_m1, dk_m2, dk_m3, dk_m4 = st.columns(4, gap="small")
        dk_m1.metric(f"🤖 Số đoạn {_tb_meta_p4['display_name']}", f"{len(_dk_fnd_list)} đoạn", f"Tiết diện {getattr(info.soil, 'tie_beam_b_mm', 200)}×{getattr(info.soil, 'tie_beam_h_mm', 350)} mm")
        dk_m2.metric("🤖 Trạng thái kiểm tra", "✅ 100% ĐẠT" if _dk_f_fail == 0 else f"❌ {_dk_f_fail} KHÔNG ĐẠT", "TCVN 5574:2018")
        def _dk_m_vals(item):
            ml = float((item.get("top_left") or {}).get("moment_kNm", item.get("M_left_neg_kNm", 0.0)) or 0.0)
            mm = float((item.get("bot_mid") or {}).get("moment_kNm", item.get("M_mid_pos_kNm", 0.0)) or 0.0)
            mr = float((item.get("top_right") or {}).get("moment_kNm", item.get("M_right_neg_kNm", 0.0)) or 0.0)
            return ml, mm, mr

        _max_m_dk = max((max(_dk_m_vals(x)) for x in _dk_fnd_list), default=0.0)
        _max_n_dk = max((float(x.get("N_tie_kN", 0.0) or 0.0) for x in _dk_fnd_list), default=0.0)
        dk_m3.metric("🤖 Mô-men max", f"{_max_m_dk:.1f} kNm", _tb_meta_p4["level_desc"])
        _sub_role_p4f = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "height_m": float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0)}
        dk_m4.metric("🤖 Lực kéo giằng max", f"{_max_n_dk:.1f} kN", f"{_sub_role_p4f['col_label']} {_sub_role_p4f['height_m']:.2f} m")

        df_dk_fnd = pd.DataFrame(
            [
                {
                    "🤖 Ký hiệu": x["beam_id"],
                    "🤖 Loại": x.get("beam_type", _tb_meta_p4["display_name"]),
                    "🤖 Trục": x.get("axis_label", ""),
                    "🤖 Nhịp L (m)": x["span_m"],
                    "🤖 b×h (mm)": f"{x['b_mm']}×{x['h_mm']}",
                    "🤖 M⁻ gối / M⁺ nhịp (kNm)": f"{max(_dk_m_vals(x)[0], _dk_m_vals(x)[2]):.1f} / {_dk_m_vals(x)[1]:.1f}",
                    "🤖 N_giằng (kN)": f"{float(x.get('N_tie_kN', 0.0) or 0.0):.1f}",
                    "🤖 Thép gối trái": x["top_left"]["rebar_label"],
                    "🤖 Thép nhịp dưới": x["bot_mid"]["rebar_label"],
                    "🤖 Thép gối phải": x["top_right"]["rebar_label"],
                    "🤖 Cốt đai": x["shear"]["label"],
                    "🤖 Kết luận": x["overall_status"],
                }
                for x in _dk_fnd_list
            ]
        )
        st.dataframe(df_dk_fnd, width="stretch", hide_index=True)

        dk_draw_box = st.container()
        sel_dk_i = st.selectbox(
            "✍️ Chọn đoạn Giằng móng / Đà kiềng để xem bản vẽ cốt thép chi tiết 2D:",
            range(len(_dk_fnd_list)),
            format_func=lambda i: f"{_dk_fnd_list[i]['beam_id']} — {_dk_fnd_list[i].get('axis_label', '')} (L={_dk_fnd_list[i]['span_m']}m, {_dk_fnd_list[i]['b_mm']}×{_dk_fnd_list[i]['h_mm']})",
            key=f"p4_fnd_dk_sel_{ver}", help="Chọn đoạn đà kiềng hoặc giằng móng cụ thể để xem mặt cắt dọc & ngang bố trí cốt thép 2D."
        )
        sel_dk = _dk_fnd_list[sel_dk_i]
        from utils.perf_cache import cached_plotly_figure

        _dk_dark = bool(st.session_state.get("plan_dark_bg", False))
        fig_dk_el = cached_plotly_figure(
            "p4_dk_long_2d",
            {"dk": sel_dk, "dark": _dk_dark},
            lambda: plot_beam_longitudinal_2d(sel_dk, dark_bg=_dk_dark),
        )
        with dk_draw_box:
            st.plotly_chart(fig_dk_el, width="stretch", key=f"p4_fnd_dk_draw_{ver}_{sel_dk_i}", config=_PLOTLY_CFG)
    else:
        st.info(
            "ℹ️ Chưa có kết quả thiết kế Giằng móng / Đà kiềng (kiểm tra đã bật **Bố trí giằng móng** và **Cao cổ móng > 0** ở Bước 1, sau đó bấm **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4**)."
        )


def _render_stair_subtab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    sw = info.stairwell

    render_zone_header(
        "Thiết kế & Bố trí Cốt thép Cầu thang bộ (Sử dụng 100% thông số đầu vào từ Tab 1)",
        "auto",
        "Dạng cầu thang & kích thước hình học được khóa đồng bộ từ Tab 1 — muốn đổi loại thang hay số bậc, chỉnh tại Bước 1 → Cầu thang",
    )

    if not sw.enabled:
        st.warning(
            "⚠️ **Chưa bật Ô Cầu thang bộ ở Bước 1.** "
            "Vui lòng quay lại **Bước 1 → ⚙️ Thông số đầu vào → 🪜 Cầu thang** để bật ô cầu thang, chọn 1 trong 5 dạng thang "
            "và nhập thông số hình học (dùng chung cho xác định tải trọng truyền lên công trình và tính cốt thép tại đây)."
        )
        return

    s0 = max(0, min(int(sw.start_story_index), len(info.stories) - 1))
    s1 = max(s0, min(int(sw.end_story_index), len(info.stories) - 1))
    st_height = float(max(info.stories[i].height_m for i in range(s0, s1 + 1))) if info.stories else 3.4
    bay_lx = float(info.grid.x_spans_m[sw.bay_ix])
    bay_ly = float(info.grid.y_spans_m[sw.bay_iy])
    raw_well = (bay_lx if sw.full_bay else float(sw.width_m)) if str(sw.span_direction).upper() == "Y" else (bay_ly if sw.full_bay else float(sw.length_m))
    well_w = round(min(4.8, max(1.8, float(raw_well))), 2)
    story_range_lbl = f"{info.stories[s0].name} → {info.stories[s1].name}"
    x_pair = f"{info.grid.x_labels[sw.bay_ix]}–{info.grid.x_labels[sw.bay_ix + 1]}"
    y_pair = f"{info.grid.y_labels[sw.bay_iy]}–{info.grid.y_labels[sw.bay_iy + 1]}"

    sel_stype = str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
    if sel_stype not in STAIR_TYPE_OPTIONS:
        sel_stype = "2_ve_chu_U"
    stype_name = STAIR_TYPE_OPTIONS[sel_stype]
    no_dcn = sel_stype == "1_ve_thang"

    n_steps = int(sw.num_steps)
    tread_mm = float(sw.tread_mm)
    waist_mm = int(sw.waist_mm)
    flight_w = float(sw.flight_width_m)
    landing_w = 0.0 if no_dcn else float(sw.landing_width_m)
    dcn_h = int(sw.landing_beam_h_mm)
    f1_steps_in = int(getattr(sw, "flight1_steps", round(n_steps * 0.55)))
    mid_steps_in = int(getattr(sw, "middle_flight_steps", 3))

    st_load = calc_stairwell_plan_loads(info, s0)

    extra_spec = ""
    if sel_stype == "2_ve_chu_L":
        extra_spec = f" • Chia bậc: Vế 1 = {f1_steps_in} bậc / Vế 2 = {max(3, n_steps - f1_steps_in)} bậc"
    elif sel_stype in ("3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "3_ve_chu_U_1cn_chia_bac"):
        extra_spec = f" • Vế giữa = {mid_steps_in} bậc (2 chiếu nghỉ)"

    st.info(
        f"🪜 **Nguồn dữ liệu từ Tab 1 (Chỉ đọc):** **{stype_name}** | Ô ({x_pair})×({y_pair}) • "
        f"Phạm vi: **{story_range_lbl}** • Phương vế: **{sw.span_direction}**{extra_spec}"
    )

    df_in_ro = pd.DataFrame(
        [
            {
                "🤖 Dạng thang (Tab 1)": stype_name,
                "🤖 Cao tầng H_max": f"{st_height:.2f} m",
                "🤖 Số bậc / Mặt bậc": f"{n_steps} bậc • b={int(tread_mm)} mm",
                "🤖 Dày bản h_s": f"{waist_mm} mm",
                "🤖 Rộng vế / Chiếu nghỉ": f"{flight_w:.2f} m / {'Không có' if no_dcn else f'{landing_w:.2f} m'}",
                "🤖 Dầm chiếu nghỉ": "Không dùng DCN" if no_dcn else f"200×{dcn_h} mm (L={well_w:.2f}m)",
                "🤖 Tải ô thang (P_tc / P_tt)": f"{st_load['P_std_kN']:.1f} / {st_load['P_des_kN']:.1f} kN",
            }
        ]
    )
    st.dataframe(df_in_ro, width="stretch", hide_index=True)

    cur_sw_sig = _compute_stairwell_sync_sig(sw)
    if results.stair_results:
        r0 = results.stair_results[0]
        if (r0.get("_stair_sync_sig") and r0.get("_stair_sync_sig") != cur_sw_sig) or (r0.get("stair_type_code", "2_ve_chu_U") != sel_stype):
            st.warning(
                "⚠️ **Thông số cầu thang tại Tab 1 vừa thay đổi** so với kết quả cốt thép bên dưới. "
                "Hãy bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để cập nhật kết quả mới nhất."
            )

    st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động tính / cập nhật toàn bộ cấu kiện.")

    if results.stair_results:
        r = results.stair_results[0]
        k1, k2, k3, k4, k5 = st.columns(5)
        k1.metric("🤖 Dạng thang", f"{r.get('num_flights', 2)} vế • {r.get('num_landings', 1)} CN", r.get("stair_type_name", "2 vế chữ U")[:22])
        k2.metric("🤖 Kích thước bậc", f"{r['step_rise_mm']}×{r['step_tread_mm']}", f"2h+b = {r['ergonomic_2h_b_mm']}mm")
        k3.metric("🤖 Nhịp tính bản", f"{r['calc_span_m']} m", f"Độ dốc {r['slope_deg']}°")
        k4.metric("🤖 Thép bản (Dưới/Mũ)", f"{r['main_bot_label']} / {r['top_sup_label']}", r["dist_rebar_label"])
        k5.metric(
            "🤖 Võng & Nứt a_crc",
            f"{r['est_deflection_mm']}/{r['allow_deflection_mm']}mm",
            f"a_crc={float(r.get('a_crc_long_mm', 0.0)):.3f}/{float(r.get('a_crc_allow_long_mm', 0.30)):.2f}mm • {r['overall_status']}",
        )

        if r.get("step_detail_note"):
            st.caption(f"📌 **Lưu ý cấu tạo thi công:** {r['step_detail_note']} | DCN: **{r.get('landing_beam_size', '—')}**")

        st_sys_c, st_usr_c = st.columns([1.05, 1.15], gap="medium")
        with st_sys_c:
            with st.container(border=True):
                st.markdown(f"**🤖 Hệ thống tính & đề xuất — {r.get('stair_type_name', 'Cầu thang')}**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Vị trí": "Thép chịu lực dưới bản", "Bố trí hiện hành": r["main_bot_label"]},
                            {"Vị trí": "Thép mũ gối bản thang", "Bố trí hiện hành": r["top_sup_label"]},
                            {"Vị trí": "Thép phân bố ngang", "Bố trí hiện hành": r["dist_rebar_label"]},
                            {"Vị trí": "Dầm chiếu nghỉ (DCN)", "Bố trí hiện hành": f"{r.get('landing_beam_size', '—')} • Trên: {r.get('landing_beam_top', '—')} | Dưới: {r.get('landing_beam_bot', '—')}"},
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{r.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Võng f/[f] = **{r['est_deflection_mm']}/{r['allow_deflection_mm']} mm** • "
                    f"Nứt a_crc = **{float(r.get('a_crc_long_mm', 0.0)):.3f}/{float(r.get('a_crc_allow_long_mm', 0.30)):.2f} mm** • "
                    f"Kết luận: **{r['overall_status']}**"
                )
        with st_usr_c:
            render_stair_override_panel(info, results, r, ver)

        with st.expander(f"📐 Bản vẽ CAD TCVN: Mặt bằng Kết cấu Thép & Mặt cắt dọc 1-1 — {r.get('stair_type_name', 'Cầu thang')}", expanded=True):
            dark_bg_st = bool(st.session_state.get("plan_dark_bg", True))
            sc_p, sc_s = st.columns([1.05, 1.25], gap="small")
            with sc_p:
                st.plotly_chart(
                    plot_stair_rebar_plan_2d(info, r, dark_bg=dark_bg_st),
                    width="stretch",
                    key=f"p4_stair_plan_2d_{ver}",
                    config=_PLOTLY_CFG,
                )
            with sc_s:
                st.plotly_chart(
                    plot_stair_section_2d(info, r, dark_bg=dark_bg_st),
                    width="stretch",
                    key=f"p4_stair_sec_2d_{ver}",
                    config=_PLOTLY_CFG,
                )

        with st.expander("📝 Thuyết minh tính toán chi tiết Cầu thang & Dầm chiếu nghỉ", expanded=False):
            st.markdown(build_stair_calc_memo(info, r))


def _render_aux_subtab() -> None:
    """Tab Thiết kế Kết cấu & Cốt thép Bán hầm / Tầng hầm BTCT (đã gỡ Lanh tô, Bể ngầm, Thép thang máy & Dầm chuyển)."""
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    full_res = st.session_state.get("building_analysis")

    ev_cfg = getattr(info, "elevator", None)
    if ev_cfg is not None and bool(ev_cfg.enabled):
        st.info(
            f"🛗 **Thang máy gia đình ({ev_cfg.capacity_kg} kg):** Tải trọng thang máy đã được kể đầy đủ vào "
            "bài toán **Truyền tải (Bước 2)** và **Phân tích Nội lực FEM (Bước 3)** tác dụng lên hệ khung–móng công trình "
            "(Bước 4 không tách tính cốt thép riêng cho hố thang máy)."
        )

    render_zone_header(
        "🏗️ Thiết kế Kết cấu & Cốt thép Bán hầm / Tầng hầm BTCT (Tường chắn đất • Đẩy nổi • Bản đáy chống thấm a_crc ≤ 0.20mm)",
        "mixed",
        "Đồng bộ trực tiếp tải trọng công trình truyền xuống từ Bước 2–3, kiểm tra ULS uốn/cắt/chọc thủng & khe nứt chống thấm TCVN 5574:2018.",
    )
    bm_cfg = getattr(info, "basement", None)
    if bm_cfg is None or not bool(bm_cfg.enabled):
        st.info(
            "ℹ️ Công trình hiện chưa khai báo **Tầng hầm / Bán hầm BTCT**. "
            "Nếu công trình có hầm, hãy bật tùy chọn **Công trình có Tầng hầm / Bán hầm BTCT** tại "
            "**Bước 1 → Tab 1. Thông tin dự án** (ngay cùng mục Số tầng) và tinh chỉnh địa chất/chống đẩy nổi tại **5. Phần ngầm**."
        )
        return

    from core.design.basement_design import design_basement_system

    bm_existing = next((x for x in (results.aux_results or []) if x.get("kind") == "basement"), None)
    render_action_button_marker(bm_existing is not None)
    if st.button(
        "🏗️ Tính / Cập nhật Kết cấu & Cốt thép Bán hầm / Tầng hầm BTCT",
        type="primary",
        width="stretch",
        key=f"p4_run_bsm_{ver}",
    ):
        bm_r = design_basement_system(info, full_res=full_res, lt_report=st.session_state.get("_lt_cache_report"))
        results.aux_results = [bm_r.to_dict()]
        st.session_state["_p4_bm_msg"] = (
            f"✅ Hoàn tất thiết kế {bm_r.mode_label} (Vách {bm_r.wall_thick_mm}mm / Đáy {bm_r.bottom_slab_mm}mm • "
            f"Nguồn tải thân: {bm_r.superstructure_load_source}) — **{bm_r.overall_status}**"
        )
        st.rerun()

    _bmm = st.session_state.pop("_p4_bm_msg", None)
    if _bmm:
        st.success(_bmm)

    bm_cur = next((x for x in (results.aux_results or []) if x.get("kind") == "basement"), None)
    if not bm_cur:
        st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang hoặc nút **🏗️ Tính / Cập nhật Kết cấu Tầng hầm** ở trên.")
        return

    bm1, bm2, bm3, bm4, bm5 = st.columns(5, gap="small")
    bm1.metric(
        "🤖 Chống đẩy nổi",
        f"K = {bm_cur['buoyancy_sf']}",
        f"{'ĐẠT' if bm_cur['buoyancy_ok'] else 'KHÔNG ĐẠT'} (≥ 1.15) • TC thô: {bm_cur.get('buoyancy_sf_construction', 99.0)}",
    )
    bm2.metric(
        "🤖 Vách chắn (Ngoài / Trong)",
        bm_cur["wall_rebar_v_outer"],
        f"Trong: {bm_cur['wall_rebar_v_inner']} • a_crc={bm_cur['wall_crack_a_crc_mm']:.3f}mm",
    )
    bm3.metric(
        "🤖 Bản đáy chống thấm",
        bm_cur["slab_rebar_label"],
        f"a_crc={bm_cur['slab_crack_a_crc_mm']:.3f}/0.20mm • Chọc thủng: {'ĐẠT' if bm_cur.get('slab_punch_ok', True) else 'VƯỢT'}",
    )
    bm4.metric(
        "🤖 Tải thân truyền xuống",
        f"G_tc = {float(bm_cur.get('superstructure_dead_std_kN', 0.0)):,.0f} kN",
        f"ΣN_tt = {float(bm_cur.get('total_building_N_des_kN', 0.0)):,.0f} kN ({str(bm_cur.get('superstructure_load_source', ''))[:24]})",
    )
    bm5.metric(
        "🤖 Tổng hợp Hầm BTCT",
        bm_cur["overall_status"],
        f"BT {bm_cur['total_concrete_m3']} m³ • Đào {bm_cur['excavation_m3']} m³",
    )

    st.dataframe(
        pd.DataFrame(
            [
                {
                    "🤖 Bộ phận": f"Vách chắn đất ({bm_cur['wall_thick_mm']} mm)",
                    "🤖 Nội lực tính toán": (
                        f"p_max={bm_cur['p_wall_des_max_kPa']} kPa | M_gối={bm_cur['wall_M_sup_des_kNm_m']} / "
                        f"M_nhịp={bm_cur['wall_M_mid_des_kNm_m']} kNm/m | V={bm_cur['wall_V_max_des_kN_m']}/{bm_cur['wall_Qb_kN_m']} kN/m"
                    ),
                    "🤖 Bố trí Cốt thép": f"Đứng ngoài: {bm_cur['wall_rebar_v_outer']} | Trong: {bm_cur['wall_rebar_v_inner']} | Ngang: {bm_cur['wall_rebar_h']}",
                    "🤖 Kiểm tra SLS / Nứt": f"a_crc = {bm_cur['wall_crack_a_crc_mm']:.3f} / 0.20 mm ({'ĐẠT' if bm_cur['wall_crack_ok'] else 'VƯỢT'})",
                },
                {
                    "🤖 Bộ phận": f"Bản đáy chống thấm ({bm_cur['bottom_slab_mm']} mm)",
                    "🤖 Nội lực tính toán": (
                        f"p_đáy={bm_cur['slab_net_up_des_kPa']} kPa | M_gối={bm_cur['slab_M_des_kNm_m']} / "
                        f"M_nhịp={bm_cur.get('slab_M_span_des_kNm_m', 0.0)} kNm/m | F_ct={bm_cur.get('slab_punch_F_kN', 0.0)}/{bm_cur.get('slab_punch_Fb_kN', 0.0)} kN"
                    ),
                    "🤖 Bố trí Cốt thép": bm_cur["slab_rebar_label"],
                    "🤖 Kiểm tra SLS / Nứt": f"a_crc = {bm_cur['slab_crack_a_crc_mm']:.3f} / 0.20 mm ({'ĐẠT' if bm_cur['slab_crack_ok'] else 'VƯỢT'})",
                },
                {
                    "🤖 Bộ phận": f"Bản Ram dốc ({bm_cur['ramp_slab_mm']} mm)" if bm_cur.get("has_ramp") else "Bản Ram dốc",
                    "🤖 Nội lực tính toán": f"L×B={bm_cur['ramp_length_m']}×{bm_cur['ramp_width_m']} m | M_tt={bm_cur.get('ramp_M_des_kNm_m', 0.0)} kNm/m" if bm_cur.get("has_ramp") else "Không bố trí",
                    "🤖 Bố trí Cốt thép": bm_cur["ramp_rebar_label"],
                    "🤖 Kiểm tra SLS / Nứt": "Hoạt tải xe con gara 4.0 kPa" if bm_cur.get("has_ramp") else "—",
                },
            ]
        ),
        width="stretch",
        hide_index=True,
    )

    with st.expander(f"📐 Bản vẽ CAD TCVN: Mặt bằng & Mặt cắt đứng A-A Cốt thép {bm_cur['mode_label']}", expanded=True):
        dark_bg_bm = bool(st.session_state.get("plan_dark_bg", True))
        bc_p, bc_s = st.columns([1.0, 1.15], gap="small")
        with bc_p:
            st.plotly_chart(
                plot_basement_rebar_plan_2d(info, bm_cur, dark_bg=dark_bg_bm),
                width="stretch",
                key=f"p4_bm_plan_2d_{ver}",
                config=_PLOTLY_CFG,
            )
        with bc_s:
            st.plotly_chart(
                plot_basement_section_2d(info, bm_cur, dark_bg=dark_bg_bm),
                width="stretch",
                key=f"p4_bm_sec_2d_{ver}",
                config=_PLOTLY_CFG,
            )

    with st.expander("📝 Thuyết minh Tính toán Chi tiết Kết cấu & Cốt thép Tầng hầm", expanded=False):
        st.markdown(build_aux_calc_memo(info, bm_cur))


@_fragment
def _render_found_stair_aux_tab() -> None:
    ver: int = st.session_state.get("project_version", 0)
    sub_labels = [
        "⚓ Móng (Đơn / Băng / Cọc ép)",
        "🪜 Cầu thang bộ (5 dạng)",
        "🏗️ Tầng hầm / Bán hầm BTCT",
    ]
    active_sub = render_lazy_tab_bar(sub_labels, key=f"nhapho_p4_subnav_{ver}")

    if active_sub == sub_labels[0]:
        _render_foundation_subtab()
    elif active_sub == sub_labels[1]:
        _render_stair_subtab()
    else:
        _render_aux_subtab()
