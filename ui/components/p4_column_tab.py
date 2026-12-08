"""Giao diện tab thiết kế cốt thép Cột khung & hướng dẫn hệ số uốn dọc (Bước 4)."""

from core.design.section_upsizer import apply_section_upsize_plan, suggest_failed_columns_upsize_plan
"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import inspect
from typing import Dict, List

import pandas as pd
import streamlit as st

from core.analysis.load_transfer import compute_all_column_base_loads
from core.design.advanced_tcvn_checks import check_column_biaxial_tcvn5574, plot_column_nm_interaction_2d
from core.design.slab_design import design_slab_panel
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.metric_cards import render_design_status_cards
from ui.components.rebar_override_panel import render_column_override_panel
from ui.ui_helpers import render_action_button_marker, render_zone_header
from utils.calc_notes import build_column_calc_memo
from utils.plotting import plot_column_section
from ui.components.rebar_drawings_2d import plot_column_elevation_2d
from utils.validators import validate_column_detailing

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())

from ui.components.p4_design_helpers import _check_step3_sync_warnings, _compute_sync_sig


def _render_column_psi_guide(selected_psi: float) -> None:
    """Thuyết minh & bảng tra chọn hệ số chiều dài tính toán cột ψ (l₀ = ψ·H) theo TCVN 5574:2018."""
    st.markdown("#### 📖 Hướng dẫn chọn Hệ số chiều dài tính toán cột ψ (l₀ = ψ·H)")
    st.markdown(
        "1. **Căn cứ tiêu chuẩn:** **TCVN 5574:2018** (*Kết cấu bê tông và bê tông cốt thép — Tiêu chuẩn thiết kế*), "
        "**Mục 8.1.2.4.4** (*Chiều dài tính toán $L_0$ của cấu kiện chịu nén lệch tâm*).\n"
        "2. **Công thức áp dụng:** $l_0 = \\psi \\cdot H$ (với $H$ là chiều cao tầng cột). Giá trị $l_0$ quyết định trực tiếp "
        "độ mảnh $\\lambda = l_0 / i$ và hệ số uốn dọc $\\eta = \\frac{1}{1 - N/N_{cr}}$ khi tính nén lệch tâm."
    )
    rows_psi = [
        {
            "Hệ số ψ": "0.70",
            "Trường hợp liên kết (TCVN 5574:2018 §8.1.2.4.4)": "Khung BTCT đổ toàn khối ≥ 2 nhịp, sàn toàn khối, liên kết dầm–cột cứng, có tường/lõi thang giằng tốt 2 phương.",
            "Áp dụng nhà phố": "Nhà phố ≥ 2 nhịp hoặc có vách thang máy cứng.",
        },
        {
            "Hệ số ψ": "0.80 (Khuyên dùng)",
            "Trường hợp liên kết (TCVN 5574:2018 §8.1.2.4.4)": "1 đầu ngàm cứng – 1 đầu khớp cố định (hoặc khung toàn khối 1 nhịp có xét độ xoay đàn hồi của nút dầm–cột).",
            "Áp dụng nhà phố": "Mặc định chuẩn & thiên an toàn cho đa số nhà phố rộng 4–5m.",
        },
        {
            "Hệ số ψ": "1.00",
            "Trường hợp liên kết (TCVN 5574:2018 §8.1.2.4.4)": "Khung sàn lắp ghép (≥ 2 nhịp) hoặc cấu kiện 2 đầu khớp cố định / tầng có dầm tiết diện nhỏ hơn cột.",
            "Áp dụng nhà phố": "Tầng sàn phẳng không dầm hoặc cột biên dầm nhỏ.",
        },
        {
            "Hệ số ψ": "1.10 ÷ 1.20",
            "Trường hợp liên kết (TCVN 5574:2018 §8.1.2.4.4)": "Khung 1 nhịp không giằng (đầu trên có chuyển vị ngang hạn chế, ngàm đàn hồi vào dầm sàn).",
            "Áp dụng nhà phố": "Tầng trệt cao ≥ 4.0m, mặt tiền trống rộng (shophouse/gara), thông tầng lửng.",
        },
    ]
    st.dataframe(pd.DataFrame(rows_psi), width="stretch", hide_index=True)
    st.info(
        f"Đang chọn **ψ = {selected_psi:.2f}** → chiều dài tính toán $l_0 = {selected_psi:.2f} \\cdot H$. "
        f"Sau khi đổi ψ, bấm **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để cập nhật toàn bộ cột."
    )


@_fragment
def _render_column_design_tab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    full_res = st.session_state.get("building_analysis")
    bundle = st.session_state.get("frame_bundle")
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    cur_sig = _compute_sync_sig(info, layers)

    psi_note = " • Đã bật giảm HT ψ_n (TCVN 2737 §8.3.3)" if info.use_live_load_reduction else ""
    render_zone_header(
        "Thiết kế Toàn bộ Cột khung (Đồng bộ tiết diện giật cấp & Kiểm tra đủ 2 phương X–Y)",
        "mixed",
        f"Bê tông {info.materials.concrete_grade} • Thép dọc {info.materials.main_rebar_grade} • Ký hiệu C{{X}}-{{Y}}-T{{k}}{psi_note}",
    )

    if full_res is not None:
        source_cols = full_res.all_column_envelopes
        sync_warns = _check_step3_sync_warnings(info, full_res)
        if sync_warns:
            st.error(
                "⚠️ **Cảnh báo lệch đồng bộ Tab 1 → Bước 3:** "
                + " ".join(sync_warns)
                + " Vui lòng chạy lại FEM ở **Bước 3** trước khi thiết kế cốt thép cột!"
            )
    elif bundle is not None:
        source_cols = bundle.column_envelopes
    else:
        st.warning("Chưa có kết quả phân tích/thiết kế. Hãy nhấn nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang (hệ thống sẽ tự chạy giải FEM Bước 3 và tính đồng bộ toàn bộ cấu kiện).")
        return

    by_story_secs: Dict[str, set] = {}
    for c_env in source_cols:
        by_story_secs.setdefault(c_env.story_name, set()).add(f"{c_env.b_mm}×{c_env.h_mm}")
    sec_summary_txt = " | ".join(
        f"**{st_n}:** {', '.join(sorted(secs))}" for st_n, secs in by_story_secs.items()
    )
    extra_sync = ""
    if full_res is not None and getattr(full_res, "total_lt_base_N_des_kN", 0.0) > 0:
        extra_sync = (
            f" | 📌 Đối chiếu tổng tải chân cột Tab 2 ↔ FEM: **{full_res.total_lt_base_N_des_kN:,.1f} kN** "
            f"(sai lệch **{full_res.lt_vs_fem_diff_pct:.2f}%**)"
        )
    st.info(f"🤖 Tiết diện cột theo từng tầng đồng bộ từ Tab 1 & Bước 3: {sec_summary_txt}{extra_sync}")

    if results.column_results and st.session_state.get("p4_col_sync_sig") not in (None, cur_sig):
        st.warning(
            "⚠️ Kết quả cốt thép cột hiện tại cũ hơn cấu hình Tab 1 / Tab 2 hiện tại. "
            "Hãy bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để cập nhật đồng bộ."
        )

    psi_c1, psi_c2 = st.columns([4.2, 1.0], gap="small")
    with psi_c1:
        psi_val = st.slider(
            "✍️ Hệ số chiều dài tính toán cột ψ (l0 = ψ·H — TCVN 5574:2018 §8.1.2.4.4)",
            0.7,
            1.2,
            0.8,
            0.05,
            key=f"p4_col_psi_{ver}", help="Hệ số chiều dài tính toán cột ψ (l0 = ψ·H) theo TCVN 5574:2018 §8.1.2.4.4: khung nhà phố nhiều nhịp cứng lấy 0.7–0.8; tầng trệt cao/shophouse lấy 1.0–1.2."
        )
    with psi_c2:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        _pop_psi = getattr(st, "popover", None)
        if _pop_psi is not None:
            with _pop_psi("📖 HD chọn ψ", help="Hướng dẫn chọn hệ số chiều dài tính toán cột ψ theo TCVN 5574:2018 §8.1.2.4.4", width="stretch"):
                _render_column_psi_guide(psi_val)
        elif st.button("📖 HD chọn ψ", key=f"p4_btn_psi_hd_{ver}", width="stretch", help='Thực hiện chức năng: HD chọn ψ.'):
            st.session_state[f"p4_sh_psi_hd_{ver}"] = not st.session_state.get(f"p4_sh_psi_hd_{ver}", False)
    if getattr(st, "popover", None) is None and st.session_state.get(f"p4_sh_psi_hd_{ver}", False):
        with st.container(border=True):
            _render_column_psi_guide(psi_val)

    st.caption("💡 Bấm nút **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4** ở đầu trang để tự động tính / cập nhật toàn bộ cấu kiện.")

    if results.column_results:
        col_warns: List[str] = []
        for r in results.column_results:
            col_warns.extend(validate_column_detailing(r, info.materials.concrete_grade))
        render_design_status_cards(results.column_results, "đoạn cột", col_warns)

        # Hiển thị kết quả thiết kế Cốt thép Cột Tầng hầm (CH-...) hoặc Cổ móng (CM-...)
        _nk_list = getattr(results, "neck_column_results", None) or []
        if _nk_list:
            _has_bm_p4 = bool(getattr(info, "basement", None) is not None and info.basement.enabled)
            _nk_kind_lbl = (
                ("Cột Bán hầm" if str(getattr(info.basement, "mode", "ban_ham")) == "ban_ham" else "Cột Tầng hầm")
                if _has_bm_p4
                else "Cổ móng"
            )
            _nk_fail = sum(1 for x in _nk_list if "KHÔNG ĐẠT" in str(x.get("overall_status", "")).upper())
            _nk_title = (
                f"🧱 Thiết kế Cốt thép {_nk_kind_lbl} → {info.stories[0].name if info.stories else 'Tầng 1'} ({len(_nk_list)} cột) — "
                + (f"❌ {_nk_fail} KHÔNG ĐẠT" if _nk_fail else "✅ 100% ĐẠT")
            )
            with st.expander(_nk_title, expanded=bool(_nk_fail or _has_bm_p4)):
                df_nk = pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu": x["col_id"],
                            "🤖 Trục": x.get("axis_label", ""),
                            "🤖 Tầng / H (m)": f"{x.get('story_name', _nk_kind_lbl)} ({x.get('height_m', 0):.2f}m)",
                            "🤖 b×h (mm)": f"{x['b_mm']}×{x['h_mm']}",
                            "🤖 N_tt (kN)": x["N_design_kN"],
                            "🤖 Mx / My (kNm)": f"{x.get('Mx_max_kNm', x['M_design_kNm'])} / {x.get('My_max_kNm', 0.0)}",
                            "🤖 λ / η": f"{x.get('slenderness_lambda', 0)} / {x.get('eta_factor', 1.0)}",
                            "🤖 As yc / bt (mm²)": f"{x['As_total_req_mm2']:.0f} / {x['As_total_prov_mm2']:.0f}",
                            "🤖 Thép chọn": x["rebar_label"],
                            "🤖 μ (%)": x["mu_total_pct"],
                            "🤖 Đồng bộ cấu tạo": x.get("sync_note", ""),
                            "🤖 Kết luận": x["overall_status"],
                        }
                        for x in _nk_list
                    ]
                )
                st.dataframe(df_nk, width="stretch", hide_index=True)
                st.caption(f"📌 Thép {_nk_kind_lbl} được tính theo đúng nội lực FEM 2 phương & chiều cao thực tế, đồng thời khống chế ≥ thép cột Tầng 1 cùng trục.")

        avail_col_stories = list(dict.fromkeys(r["story_name"] for r in results.column_results))
        sel_col_stories = st.multiselect(
            "✍️ Lọc cột theo tầng:",
            avail_col_stories,
            default=avail_col_stories,
            key=f"p4_col_story_f_{ver}", help="Lọc danh sách cột hiển thị theo từng tầng công trình."
        )
        shown_cols = [r for r in results.column_results if r["story_name"] in sel_col_stories]

        rows = [
            {
                "🤖 Ký hiệu cột": r["col_id"],
                "🤖 Trục": r.get("axis_label", ""),
                "🤖 Tầng": r["story_name"],
                "🤖 b×h (mm)": f"{r['b_mm']}×{r['h_mm']}",
                "🤖 N_tt (kN)": r["N_design_kN"],
                "🤖 Mx / My (kNm)": f"{r.get('Mx_max_kNm', r['M_design_kNm'])} / {r.get('My_max_kNm', 0.0)}",
                "🤖 Phương khống chế": r.get("governing_dir", "Phương X (uốn theo h)"),
                "🤖 λ / η": f"{r['slenderness_lambda']} / {r['eta_factor']}",
                "🤖 As yc / bt (mm²)": f"{r['As_total_req_mm2']:.0f} / {r['As_total_prov_mm2']:.0f}",
                "🤖 Thép dọc chọn": r["rebar_label"],
                "🤖 μ (%)": r["mu_total_pct"],
                "🤖 Thép đai": r["stirrup_label"],
                "🤖 Nguồn thép": r.get("rebar_source", "🤖 Mặc định"),
                "🤖 Kết luận": r["overall_status"],
            }
            for r in shown_cols
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

        _col_upsize = suggest_failed_columns_upsize_plan(st.session_state.project_info, results.column_results)
        if _col_upsize.has_changes:
            with st.container(border=True):
                st.error(f"❌ **CẢNH BÁO CỘT VƯỢT HÀM LƯỢNG THÉP / KHÔNG ĐẠT:** {_col_upsize.summary}")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Cột": c.display_id,
                                "🤖 Tầng": c.story_name,
                                "🤖 Cũ (mm)": f"{c.old_b_mm}×{c.old_h_mm}",
                                "🤖 Đề xuất (mm)": f"{c.new_b_mm}×{c.new_h_mm}",
                                "🤖 Lý do": c.reason,
                            }
                            for c in _col_upsize.changes
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                render_action_button_marker(False)
                if st.button(
                    "🔴 Đồng ý tăng tiết diện Cột không đạt & Quay về Bước 1 (Thông số đầu vào)",
                    type="primary",
                    width="stretch",
                    key=f"p4_btn_upsize_cols_{ver}", help='Thực hiện thao tác: Đồng ý tăng tiết diện Cột không đạt & Quay về Bước 1 (Thông số đầu vào).',
                ):
                    from ui.components.step4_failure_advisor import sync_upsize_plan_and_return_to_step1

                    apply_section_upsize_plan(st.session_state.project_info, _col_upsize)
                    sync_upsize_plan_and_return_to_step1(
                        st.session_state.project_info,
                        st.session_state,
                        _col_upsize,
                        source_label="Bước 4 — Thiết kế Hệ Cột (2 phương)",
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()
        elif results.column_results:
            render_action_button_marker(True)
            st.button(
                "✅ Toàn bộ Hệ Cột đã ĐẠT (Đã khóa đề xuất tăng tiết diện)",
                disabled=True,
                width="stretch",
                key=f"p4_btn_cols_ok_locked_{ver}", help='Thực hiện thao tác: Toàn bộ Hệ Cột đã ĐẠT (Đã khóa đề xuất tăng tiết diện).',
            )

        if not shown_cols:
            return

        st.divider()
        col_ids = [r["col_id"] for r in shown_cols]
        sel_cid = st.selectbox("✍️ Chọn cột để đối chiếu, tùy chỉnh thép, xem mặt cắt & thuyết minh:", col_ids, key=f"p4_sel_col_id_{ver}", help="Chọn 1 đoạn cột hoặc cổ móng/cột hầm để xem biểu đồ tương tác N–M, mặt cắt 2D, thuyết minh chi tiết hoặc tùy chỉnh bố trí thép.")
        sel_c = next(r for r in shown_cols if r["col_id"] == sel_cid)
        col_sys_c, col_usr_c = st.columns([1.05, 1.15], gap="medium")
        with col_sys_c:
            with st.container(border=True):
                st.markdown(f"**🤖 Hệ thống tính & đề xuất — {sel_c['col_id']} ({sel_c['b_mm']}×{sel_c['h_mm']} mm)**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {"Chỉ tiêu": "Nội lực khống chế", "Giá trị": f"N={sel_c['N_design_kN']} kN | Mx={sel_c.get('Mx_max_kNm', sel_c['M_design_kNm'])} | My={sel_c.get('My_max_kNm', 0.0)} kNm"},
                            {"Chỉ tiêu": "Thép dọc hiện hành", "Giá trị": f"{sel_c['rebar_label']} (μ = {sel_c['mu_total_pct']}%)"},
                            {"Chỉ tiêu": "Diện tích As yc / bt", "Giá trị": f"{sel_c['As_total_req_mm2']:.0f} / {sel_c['As_total_prov_mm2']:.0f} mm²"},
                            {"Chỉ tiêu": "Thép đai & Độ mảnh", "Giá trị": f"{sel_c['stirrup_label']} • λ={sel_c['slenderness_lambda']}, η={sel_c['eta_factor']}"},
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{sel_c.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Phương: **{sel_c.get('governing_dir', 'Phương X')}** • "
                    f"Kết luận: **{sel_c['overall_status']}**"
                )
        with col_usr_c:
            render_column_override_panel(info, results, sel_c, ver)

        with st.expander(f"📝 Thuyết minh tính toán chi tiết Cột {sel_c['col_id']} ({sel_c.get('governing_dir', 'Phương X')})", expanded=False):
            st.markdown(build_column_calc_memo(info, sel_c))

        c_elev, c_sec = st.columns([1.15, 1.0], gap="medium")
        with c_elev:
            st_h_m = next((s.height_m for s in info.stories if s.name == sel_c.get("story_name")), 3.4)
            is_top_st = bool(info.stories) and info.stories[-1].name == sel_c.get("story_name")
            st.plotly_chart(
                plot_column_elevation_2d(
                    sel_c,
                    story_height_m=float(st_h_m),
                    is_top_story=is_top_st,
                    dark_bg=bool(st.session_state.get("plan_dark_bg", False)),
                ),
                width="stretch",
                key=f"p4_col_elev_2d_{ver}",
                config=_PLOTLY_CFG,
            )
        with c_sec:
            if sel_c["rebar_count"] > 0:
                st.plotly_chart(
                    plot_column_section(
                        sel_c["col_id"],
                        sel_c["b_mm"],
                        sel_c["h_mm"],
                        sel_c["rebar_count"],
                        sel_c["rebar_diam_mm"],
                        sel_c["stirrup_label"],
                    ),
                    width="stretch",
                    key=f"p4_col_sec_plot_{ver}",
                    config=_PLOTLY_CFG,
                )

        # --- KIỂM TRA LỆCH TÂM XIÊN 2 PHƯƠNG (N - Mx - My) & BIỂU ĐỒ TƯƠNG TÁC N-M ---
        biax_c = check_column_biaxial_tcvn5574(
            sel_c,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
        )
        with st.expander(
            f"📐 Kiểm tra Nén lệch tâm xiên 2 phương (N–Mx–My) & Biểu đồ Tương tác N–M — "
            f"{sel_c['col_id']}: {biax_c['status_label']} (D/C xiên = {biax_c['dc_bresler']:.3f})",
            expanded=True,
        ):
            bx1, bx2, bx3, bx4 = st.columns(4)
            bx1.metric("🤖 Hệ số D/C xiên (Bresler)", f"{biax_c['dc_bresler']:.3f}", f"≤ 1.00 ({biax_c['status_label']})")
            bx2.metric("🤖 Sức kháng Mux(N)", f"{biax_c['Mux_N_kNm']:.1f} kNm", f"Mx_tt = {biax_c['Mx_design_kNm']:.1f} (rx={biax_c['rx']:.2f})")
            bx3.metric("🤖 Sức kháng Muy(N)", f"{biax_c['Muy_N_kNm']:.1f} kNm", f"My_tt = {biax_c['My_design_kNm']:.1f} (ry={biax_c['ry']:.2f})")
            bx4.metric("🤖 Nén quy đổi ν = N/(Rb·bh)", f"{biax_c['nu_axial']:.3f}", "≤ 0.65 (DCM)" if biax_c["nu_axial"] <= 0.65 else "> 0.65 (Nén cao)")

            st.plotly_chart(
                plot_column_nm_interaction_2d(
                    biax_c,
                    dark_bg=bool(st.session_state.get("plan_dark_bg", True)),
                ),
                width="stretch",
                key=f"p4_col_nm_plot_{ver}",
                config=_PLOTLY_CFG,
            )
            st.markdown(biax_c["memo_md"])

            if st.checkbox(f"📋 Quét kiểm tra Lệch tâm xiên cho toàn bộ {len(shown_cols)} đoạn cột đang lọc", value=False, key=f"p4_col_bx_all_{ver}", help="Chạy kiểm tra nén lệch tâm xiên 2 phương (N–Mx–My) theo TCVN 5574:2018 cho toàn bộ các đoạn cột đang lọc."):
                bx_rows = []
                for cr in shown_cols:
                    br = check_column_biaxial_tcvn5574(cr, info.materials.concrete_grade, info.materials.main_rebar_grade)
                    bx_rows.append(
                        {
                            "🤖 Cột": br["col_id"],
                            "🤖 Tầng": br["story_name"],
                            "🤖 b×h": br["section"],
                            "🤖 Thép dọc": br["rebar_label"],
                            "🤖 N_d (kN)": br["N_d_kN"],
                            "🤖 ν": br["nu_axial"],
                            "🤖 Mx / Mux": f"{br['Mx_design_kNm']:.1f} / {br['Mux_N_kNm']:.1f}",
                            "🤖 My / Muy": f"{br['My_design_kNm']:.1f} / {br['Muy_N_kNm']:.1f}",
                            "🤖 D/C xiên": br["dc_bresler"],
                            "🤖 Kết luận": br["status_label"],
                        }
                    )
                st.dataframe(pd.DataFrame(bx_rows), width="stretch", hide_index=True)

        with st.expander("📊 Bảng truyền tải chân cột toàn mặt bằng (đồng bộ 100% nguồn truyền tải 4 cấp Tab 2)", expanded=False):
            all_base_loads = compute_all_column_base_loads(info=info, finishing_layers=layers)
            st.session_state.all_column_base_loads = [x.to_dict() for x in all_base_loads]
            df_base = pd.DataFrame(
                [
                    {
                        "🤖 Trục cột": x.axis_id,
                        "🤖 Vị trí": x.position_type,
                        "🤖 A_truyền tb (m²)": x.tributary_area_m2,
                        "🤖 N_tc (kN)": x.N_std_total_kN,
                        "🤖 N_tt (kN)": x.N_design_total_kN,
                        "🤖 Gợi ý tiết diện": x.suggested_col_size,
                    }
                    for x in all_base_loads
                ]
            )
            st.dataframe(df_base, width="stretch", hide_index=True)

    # Kiểm tra Kháng chấn theo năng lực cấp dẻo DCM (TCVN 9386:2012 — Chương 5)
    if results.column_results:
        _eq_on_p4 = bool(
            getattr(getattr(info, "seismic", None), "enabled", False)
            or (full_res is not None and getattr(full_res, "include_seismic", False))
        )
        with st.expander(
            "🛡️ Kiểm tra Kháng chấn theo năng lực DCM (TCVN 9386:2012 — Cột khỏe/Dầm yếu & ν_d ≤ 0.65)",
            expanded=_eq_on_p4,
        ):
            from core.loads.seismic_load import evaluate_capacity_design_dcm

            dcm_res = evaluate_capacity_design_dcm(info, results.beam_results or [], results.column_results or [], full_res=full_res)
            d1, d2, d3 = st.columns(3)
            d1.metric(
                "Tỷ số nén cột max ν_d = N/(Rb·b·h)",
                f"{dcm_res['max_nu_d']:.3f}",
                "✅ ĐẠT (≤ 0.65)" if dcm_res["nu_fail_count"] == 0 else f"❌ {dcm_res['nu_fail_count']} cột > 0.65",
            )
            d2.metric(
                "Cột khỏe / Dầm yếu min ΣM_Rc/ΣM_Rb",
                f"{dcm_res['min_scwb_ratio']:.2f}",
                "✅ ĐẠT (≥ 1.30)" if dcm_res["scwb_fail_count"] == 0 else f"⚠️ {dcm_res['scwb_fail_count']} tầng < 1.30",
            )
            d3.metric(
                "Đánh giá tổng hợp DCM",
                "✅ ĐẠT DCM" if dcm_res["all_ok"] else "⚠️ CẦN LƯU Ý",
                "TCVN 9386:2012 §5.2.3.3 & §5.4.3.2",
            )
            if dcm_res["scwb_rows"]:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "🤖 Tầng": r["story_name"],
                                "🤖 Phương": r["direction"],
                                "🤖 Trục bất lợi": r["axis_id"],
                                "🤖 ΣM_Rc (kNm)": r["sum_MRc_kNm"],
                                "🤖 ΣM_Rb (kNm)": r["sum_MRb_kNm"],
                                "🤖 ΣM_Rc/ΣM_Rb": r["ratio"],
                                "🤖 Kết luận (§5.2.3.3)": r["status"],
                            }
                            for r in dcm_res["scwb_rows"]
                        ]
                    ),
                    width="stretch",
                    hide_index=True,
                )
