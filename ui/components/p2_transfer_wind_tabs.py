"""Giao diện Bước 2 — Tab 3 (Truyền tải 4 cấp & Sankey) & Tab 4 (Tải trọng Gió & Phân cấp công trình)."""

from core.design.section_upsizer import apply_urban_wind_preset

import copy
import hashlib
import json
from dataclasses import asdict
from typing import Any, Dict, List

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_full_load_transfer_report,
)
from core.loads.dead_live_load import (
    WALL_MATERIAL_LABELS,
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_wall_line_load,
    get_default_finishing_layers,
    get_default_finishing_presets,
    resolve_finishing_layers_for_preset,
)
from core.loads.wind_load import calc_semi_basement_wind_load, calc_wind_loads_by_story
from models.project_model import (
    get_story_slab_level_name,
    WALL_BRICK_TYPES,
    WIND_SIDE_EXPOSURE_OPTIONS,
    ProjectInfo,
    SlabLoadConfig,
    SlabPartitionWall,
    SpecialLoadItem,
    generate_default_walls,
    get_wall_height_on_story_beam_m,
)
from models.project_model import resolve_effective_building_grade
from ui.components.p2_ground_loads import (
    build_step2_payload,
    compute_substructure_nodal_loads,
    render_ground_slab_loads_editor,
    render_ground_walls_editor,
)
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_load_calc_memo, build_load_transfer_memo
from utils.plotting import (
    apply_high_contrast_theme,
    plot_load_transfer_elevation,
    plot_load_transfer_plan,
    plot_load_transfer_theory_diagrams,
    plot_story_framing_plan,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
from ui.components.p2_load_helpers import (
    _PLOTLY_CFG,
    _available_preset_names,
    _compute_lt_cache_key,
    _ensure_slab_layers,
    _fragment,
    _get_cached_load_transfer_report,
    _invalidate_load_caches,
    _layer_signature,
)


def _render_load_transfer_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Hiển thị Tab Sơ đồ Truyền tải trọng 4 cấp."""
    report = _get_cached_load_transfer_report(info, layers)

    render_zone_header(
        "Điều khiển hiển thị Sơ đồ Truyền tải trọng toàn công trình",
        "input",
        "Chuyển đổi tức thì giữa TTGH1 (ULS) / TTGH2 (SLS) và nền bản vẽ",
    )
    def _render_uls_sls_guide_body() -> None:
        st.markdown(
            """
#### 📘 Ý nghĩa & Hướng dẫn lựa chọn Trạng thái tải trọng (TCVN 2737:2023 & TCVN 5574:2018)

| Tiêu chí | **Tính toán (TTGH1 — ULS)** | **Tiêu chuẩn (TTGH2 — SLS)** |
| :--- | :--- | :--- |
| **Tên đầy đủ** | Trạng thái giới hạn thứ nhất *(Ultimate Limit State)* | Trạng thái giới hạn thứ hai *(Serviceability Limit State)* |
| **Công thức tải trọng** | $q_{tt} = \\gamma_n \\cdot (\\gamma_{f,g}\\, g_k + \\gamma_{f,q}\\, q_k)$ *(đã nhân hệ số vượt tải $\\gamma_f = 1.1\\text{–}1.3$ & tầm quan trọng $\\gamma_n$)* | $q_{tc} = g_k + q_k$ *(hệ số vượt tải $\\gamma_f = 1.0$, phản ánh tải sử dụng thực tế)* |
| **Ý nghĩa kỹ thuật** | Kiểm tra **an toàn chịu lực cực hạn** — kết cấu không bị phá hoại, sập đổ, mất ổn định. | Kiểm tra **điều kiện sử dụng bình thường** — kết cấu không võng quá mức, không nứt rộng, không lún quá giới hạn. |
| **Khi nào nên chọn xem?** | • Kiểm tra tải truyền để **tính cốt thép** Sàn, Dầm, Cột, Cầu thang.<br>• Kiểm tra **bền đài móng, chọc thủng** và **sức chịu tải vật liệu cọc**. | • Kiểm tra tải xuống móng để **sơ bộ kích thước đáy móng** theo $R_{net}$ (TCVN 9362) & **số lượng cọc** theo $P_{tk}$ (TCVN 10304).<br>• Kiểm tra **võng, nứt** sàn/dầm và **chuyển vị gió** $H/500$. |

💡 **Gợi ý nhanh:** Hệ thống **luôn tính song song cả 2 trạng thái** và truyền đồng bộ sang Bước 3–4. Nút chọn ở đây giúp kỹ sư đối chiếu trực quan trị số trên sơ đồ theo đúng mục đích kiểm tra (chọn **ULS** để soát tải tính thép; chọn **SLS** để soát tải làm việc xuống nền đất/cọc).
"""
        )

    ctrl1, ctrl_hd, ctrl2 = st.columns([1.35, 0.55, 1.05], gap="small")
    with ctrl1:
        state_choice = st.radio(
            "✍️ Trạng thái tải trọng hiển thị:",
            ["design", "standard"],
            horizontal=True,
            format_func=lambda s: "Tính toán (TTGH1 - ULS)" if s == "design" else "Tiêu chuẩn (TTGH2 - SLS)",
            key=f"lt_state_{ver}", help="Chuyển đổi xem số liệu Sơ đồ truyền tải ở TTGH1 (Tính toán ULS — đã nhân γ_f, γ_n) hoặc TTGH2 (Tiêu chuẩn SLS)."
        )
    with ctrl_hd:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        _pop_uls = getattr(st, "popover", None)
        if _pop_uls is not None:
            with _pop_uls("📖 ULS / SLS", help="Thuyết minh ý nghĩa & hướng dẫn chọn TTGH1 (ULS) và TTGH2 (SLS)", width="stretch"):
                _render_uls_sls_guide_body()
        elif st.button("📖 ULS / SLS", key=f"btn_uls_sls_hd_{ver}", width="stretch"):
            st.session_state[f"show_uls_sls_hd_{ver}"] = not st.session_state.get(f"show_uls_sls_hd_{ver}", False)
    with ctrl2:
        bg_opts = ["⬜ Nền Trắng", "⬛ Nền Đen (CAD)"]
        bg_idx = 1 if st.session_state.get("plan_dark_bg", False) else 0
        chosen_bg = st.radio(
            "🎨 Nền sơ đồ & mặt bằng:",
            bg_opts,
            index=bg_idx,
            horizontal=True,
            key=f"lt_bg_{ver}", help="Chuyển nền sơ đồ 2D giữa nền đen AutoCAD và nền trắng in ấn."
        )
        dark_bg = chosen_bg.startswith("⬛")
        st.session_state.plan_dark_bg = dark_bg

    if getattr(st, "popover", None) is None and st.session_state.get(f"show_uls_sls_hd_{ver}", False):
        with st.container(border=True):
            _render_uls_sls_guide_body()

    if state_choice == "design":
        st.caption(
            "📌 **Đang xem TTGH1 — ULS (Tải Tính toán):** Đã nhân hệ số độ tin cậy vượt tải $\\gamma_f$ và tầm quan trọng $\\gamma_n$ "
            "→ dùng để soát tải thiết kế **độ bền & cốt thép** Sàn, Dầm, Cột, Đài móng *(nhấn **📖 ULS / SLS** để xem hướng dẫn chi tiết)*."
        )
    else:
        st.caption(
            "📌 **Đang xem TTGH2 — SLS (Tải Tiêu chuẩn):** Tải làm việc thực tế ($\\gamma_f = 1.0$) "
            "→ dùng để soát tải kiểm tra **diện tích đáy móng, số lượng cọc, lún, võng & nứt** *(nhấn **📖 ULS / SLS** để xem hướng dẫn chi tiết)*."
        )

    is_des = state_choice == "design"
    tot_src = report.total_source_des_kN if is_des else report.total_source_std_kN
    tot_bc = report.total_at_beams_plus_col_des_kN if is_des else report.total_at_beams_plus_col_std_kN
    tot_t1 = report.total_at_t1_cols_des_kN if is_des else report.total_at_t1_cols_std_kN
    tot_fnd = report.total_at_foundations_des_kN if is_des else report.total_at_foundations_std_kN
    bal_err = report.balance_err_des_kN if is_des else report.balance_err_std_kN
    red_val = report.live_load_reduction_des_kN if is_des else report.live_load_reduction_std_kN

    from core.geometry.topology_validator import validate_project_topology as _val_p2_topo

    _p2_topo = _val_p2_topo(info)
    if _p2_topo.has_errors:
        st.error(
            f"🚨 **Mô hình Bước 1 còn {len(_p2_topo.errors)} lỗi liên kết kết cấu (cột/dầm/sàn lơ lửng hoặc công-xôn vượt giới hạn):**\n"
            + "\n".join(f"- {e}" for e in _p2_topo.errors[:5])
            + "\n*Khuyến nghị quay lại Bước 1 khắc phục trước khi chạy nội lực Bước 3.*"
        )

    render_zone_header(
        "Kiểm soát Bảo toàn Tải trọng qua 4 cấp (Nguồn tải → Sàn/Thang/Dầm → Cột T1 → Móng)",
        "auto",
        "Đảm bảo 100% tải trọng đầu vào được truyền trọn vẹn xuống nền móng (kể cả ψ_n nếu bật)",
    )
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🤖 Cấp 0: Tổng nguồn tải", f"{tot_src:,.1f} kN", f"γn = {report.gamma_n}")
    k2.metric("🤖 Cấp 2: Dầm + BT Cột", f"{tot_bc:,.1f} kN", f"{len(report.beam_items)} đoạn dầm")
    k3.metric(
        "🤖 Cấp 3: Tổng Cột T1",
        f"{tot_t1:,.1f} kN",
        f"Đã giảm ψ_n: -{red_val:,.1f} kN" if report.live_load_reduction_applied else f"{len(info.get_active_column_axes(story_index=0))} chân cột hoạt động",
    )
    k4.metric("🤖 Cấp 4: Tổng Nền móng", f"{tot_fnd:,.1f} kN", f"{len(report.foundation_items)} {info.soil.foundation_type}")
    k5.metric(
        "🤖 Sai số bảo toàn |Δ|",
        f"{bal_err:.3f} kN",
        "✅ Bảo toàn 100%" if report.balance_ok else "⚠️ Kiểm tra lại",
    )

    _sub_sum = compute_substructure_nodal_loads(info, finishing_layers=layers, gamma_n=report.gamma_n)
    _s1_tot = (_sub_sum["tot_slab1_dead_des"] + _sub_sum["tot_slab1_live_des"]) if is_des else (_sub_sum["tot_slab1_dead_std"] + _sub_sum["tot_slab1_live_std"])
    _w1_tot = _sub_sum["tot_t1_wall_des"] if is_des else _sub_sum["tot_t1_wall_std"]
    _nk_tot = _sub_sum["tot_neck_sw_des"] if is_des else _sub_sum["tot_neck_sw_std"]
    st.caption(
        f"🔩 **Đồng bộ Phần ngầm & Tầng 1 ({'TTGH1' if is_des else 'TTGH2'}):** "
        f"BT {(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')} (H={_sub_sum['neck_h_m']:.2f}m) + {_sub_sum['n_tie_beams']} GM + {_sub_sum['n_plinth_beams']} ĐK = **{_nk_tot:.1f} kN** • "
        f"Tường T1 trên ĐK/GM = **{_w1_tot:.1f} kN** • "
        f"Sàn T1 ({'chịu lực trên ĐK' if _sub_sum['slab1_structural'] else 'tựa nền đất'}) = **{_s1_tot:.1f} kN**."
    )

    plan_col, src_col = st.columns([1.42, 1.0], gap="medium")
    with plan_col:
        render_zone_header("Sơ đồ Truyền tải 2D (Mặt bằng tầng & Mặt đứng khung — Chuẩn CAD)", "mixed")
        plan_chart_box = st.container()
        plan_mode = st.radio(
            "✍️ Chế độ hiển thị sơ đồ 2D:",
            ["slab_to_beam", "tributary_to_col", "elevation_flow"],
            horizontal=True,
            format_func=lambda m: (
                "Sàn → Dầm (45°)"
                if m == "slab_to_beam"
                else ("Diện truyền → Cột" if m == "tributary_to_col" else "📐 Mặt đứng truyền tải")
            ),
            key=f"lt_plan_mode_{ver}", help="Chọn xem Mặt bằng chia tải sàn 45°, Mặt bằng diện truyền tải cột hoặc Mặt đứng dòng truyền tải từ mái xuống móng."
        )

        if plan_mode == "elevation_flow":
            ec1, ec2 = st.columns([1.05, 1.25], gap="small")
            with ec1:
                elev_dir = st.radio(
                    "✍️ Phương khung mặt đứng:",
                    ["X", "Y"],
                    horizontal=True,
                    format_func=lambda d: "Khung ngang X" if d == "X" else "Khung dọc Y",
                    key=f"lt_elev_dir_{ver}", help="Chọn phương khung mặt đứng (Khung ngang X hoặc Khung dọc Y) để quan sát dòng truyền tải trọng xuống từng trục cột."
                )
            with ec2:
                if elev_dir == "X":
                    ax_opts = list(range(len(info.grid.y_labels)))
                    ax_fmt = lambda i: f"Trục {info.grid.y_labels[i]} (Y = {info.grid.y_coords_m[i]:.2f} m)"
                else:
                    ax_opts = list(range(len(info.grid.x_labels)))
                    ax_fmt = lambda i: f"Trục {info.grid.x_labels[i]} (X = {info.grid.x_coords_m[i]:.2f} m)"
                elev_ax_idx = int(
                    st.selectbox(
                        "✍️ Chọn trục khung xem truyền tải đứng:",
                        ax_opts,
                        format_func=ax_fmt,
                        key=f"lt_elev_ax_{elev_dir}_{ver}", help="Chọn trục lưới cụ thể để hiển thị mặt đứng truyền tải tường, sàn, dầm và cộng dồn lực dọc cột."
                    )
                )
            from utils.perf_cache import cached_plotly_figure, compute_info_sig

            fig_elev = cached_plotly_figure(
                "lt_elev_2d",
                {
                    "info": compute_info_sig(info),
                    "dir": elev_dir,
                    "ax": elev_ax_idx,
                    "st": state_choice,
                    "dark": dark_bg,
                    "tot_d": round(float(getattr(report, "total_source_des_kN", 0.0) or 0.0), 3), "tot_s": round(float(getattr(report, "total_source_std_kN", 0.0) or 0.0), 3),
                },
                lambda: plot_load_transfer_elevation(
                    info,
                    report,
                    direction=elev_dir,
                    axis_index=elev_ax_idx,
                    load_state=state_choice,
                    dark_bg=dark_bg,
                    height=620,
                ),
            )
            with plan_chart_box:
                st.plotly_chart(
                    fig_elev,
                    width="stretch",
                    key=f"lt_elev_chart_{ver}_{elev_dir}_{elev_ax_idx}",
                    config=_PLOTLY_CFG,
                )
            st.caption(
                "📌 **Mặt đứng truyền tải:** Khối mũi tên xanh dương = tải phân bố tác dụng lên dầm (kN/m); "
                "mũi tên xanh lá đậm dần xuống chân = lực dọc cộng dồn trong cột (kN); "
                "mũi tên đỏ dưới đáy = phản lực nền móng / cọc. Rê chuột vào từng cấu kiện để xem phân tích chi tiết."
            )
        else:
            story_names = [s.name for s in info.stories]
            pc1, pc2 = st.columns([1.65, 0.95], gap="small")
            with pc1:
                sel_s_idx = st.selectbox(
                    "✍️ Chọn mặt bằng tầng:",
                    range(len(story_names)),
                    format_func=lambda i: f"Mặt bằng {get_story_slab_level_name(info.stories, i)} (Đỉnh {story_names[i]}, H={info.stories[i].height_m}m)",
                    key=f"lt_sel_story_{ver}", help="Chọn tầng cần soi sơ đồ chia tải hình thang/tam giác 45° từ ô sàn lên các dầm biên."
                )
            with pc2:
                st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
                show_load_vals = st.checkbox(
                    "✍️ Hiện trị số tải (kN/m)",
                    value=False,
                    disabled=(plan_mode != "slab_to_beam"),
                    key=f"lt_show_vals_{ver}", help="Bật/tắt nhãn trị số tải trọng quy đổi (kN/m) hiển thị trực tiếp dọc theo các nhịp dầm."
                )
            from utils.perf_cache import cached_plotly_figure, compute_info_sig

            fig_plan = cached_plotly_figure(
                "lt_plan_2d",
                {
                    "info": compute_info_sig(info),
                    "si": sel_s_idx,
                    "mode": plan_mode,
                    "st": state_choice,
                    "dark": dark_bg,
                    "vals": bool(show_load_vals),
                    "tot_d": round(float(getattr(report, "total_source_des_kN", 0.0) or 0.0), 3), "tot_s": round(float(getattr(report, "total_source_std_kN", 0.0) or 0.0), 3),
                },
                lambda: plot_load_transfer_plan(
                    info,
                    report,
                    story_index=sel_s_idx,
                    view_mode=plan_mode,
                    load_state=state_choice,
                    dark_bg=dark_bg,
                    height=620,
                    show_load_values=show_load_vals,
                ),
            )
            with plan_chart_box:
                st.plotly_chart(fig_plan, width="stretch", key=f"lt_plan_chart_{ver}_{sel_s_idx}_{plan_mode}", config=_PLOTLY_CFG)

    with src_col:
        render_zone_header("Cơ cấu các nguồn tải trọng toàn nhà", "auto")
        src_rows = []
        for s_name, v_std in report.source_totals_std_kN.items():
            v_des = report.source_totals_des_kN.get(s_name, 0.0)
            src_rows.append(
                {
                    "🤖 Nguồn tải trọng": s_name,
                    "🤖 Tiêu chuẩn (kN)": v_std,
                    "🤖 Tính toán (kN)": v_des,
                    "🤖 Tỷ trọng (%)": round(100.0 * v_des / max(report.total_source_des_kN, 1e-6), 1),
                }
            )
        src_rows.append(
            {
                "🤖 Nguồn tải trọng": "TỔNG CỘNG TOÀN NHÀ",
                "🤖 Tiêu chuẩn (kN)": report.total_source_std_kN,
                "🤖 Tính toán (kN)": report.total_source_des_kN,
                "🤖 Tỷ trọng (%)": 100.0,
            }
        )
        st.dataframe(pd.DataFrame(src_rows), width="stretch", hide_index=True)

        src_names_only = list(report.source_totals_des_kN.keys())
        src_vals_only = [
            (report.source_totals_des_kN[k] if is_des else report.source_totals_std_kN[k])
            for k in src_names_only
        ]
        palette = ["#3B82F6", "#6366F1", "#F59E0B", "#EF4444", "#EC4899", "#8B5CF6", "#10B981", "#14B8A6"]
        fig_src = go.Figure(
            go.Bar(
                y=src_names_only,
                x=src_vals_only,
                orientation="h",
                text=[f"{v:,.1f} kN" for v in src_vals_only],
                textposition="outside",
                marker_color=[palette[i % len(palette)] for i in range(len(src_names_only))],
            )
        )
        apply_high_contrast_theme(
            fig_src,
            f"Phân bổ nguồn tải ({'ULS' if is_des else 'SLS'}, kN)",
            height=300,
            dark_bg=dark_bg,
            uirevision=f"lt-src-{state_choice}-{int(dark_bg)}",
        )
        fig_src.update_layout(showlegend=False, margin=dict(l=12, r=42, t=44, b=24))
        st.plotly_chart(fig_src, width="stretch", key=f"lt_src_bar_{ver}", config=_PLOTLY_CFG)

    render_zone_header("Bảng kiểm soát số liệu truyền tải chi tiết theo 4 cấp cấu kiện", "auto")
    tbl_opts = [
        f"1️⃣ Ô sàn, Cầu thang & BC ({len(report.slab_items)})",
        f"2️⃣ Hệ Dầm ({len(report.beam_items)})",
        f"3️⃣ Cột theo tầng ({len(report.column_story_items)})",
        f"4️⃣ Nền móng ({len(report.foundation_items)})",
    ]
    active_tbl = render_lazy_tab_bar(tbl_opts, key=f"lt_tbl_nav_{ver}")

    if active_tbl == tbl_opts[0]:
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.slab_items))
        flt_st = st.selectbox("✍️ Lọc tầng (Sàn / Thang):", st_tags, key=f"lt_flt_slab_{ver}", help="Lọc dữ liệu hiển thị theo các tầng đã chọn.")
        rows = [
            {
                "🤖 Ký hiệu": s.panel_id,
                "🤖 Mặt bằng sàn": (get_story_slab_level_name(info.stories, s.story_index) if hasattr(s, "story_index") and 0 <= s.story_index < len(info.stories) else s.story_tag),
                "🤖 Loại": s.sub_type,
                "🤖 Preset": s.finishing_preset,
                "🤖 Diện tích (m²)": s.area_m2,
                "🤖 Dày (mm)": s.thickness_mm,
                "🤖 Kiểu truyền": s.work_mode,
                "🤖 gk / qk (kN/m²)": f"{s.gk_kN_m2:.2f} / {s.qk_kN_m2:.2f}",
                "🤖 gd / qd (kN/m²)": f"{s.gd_kN_m2:.2f} / {s.qd_kN_m2:.2f}",
                "🤖 Tổng tc (kN)": s.total_std_kN,
                "🤖 Tổng tt (kN)": s.total_des_kN,
            }
            for s in report.slab_items
            if flt_st == "Tất cả" or s.story_tag == flt_st
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    elif active_tbl == tbl_opts[1]:
        c_f1, c_f2 = st.columns(2)
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.beam_items))
        bt_tags = ["Tất cả"] + list(dict.fromkeys(x.beam_type for x in report.beam_items))
        with c_f1:
            flt_st = st.selectbox("✍️ Lọc tầng (Dầm):", st_tags, key=f"lt_flt_bm_st_{ver}", help="Lọc dữ liệu hiển thị theo các tầng đã chọn.")
        with c_f2:
            flt_bt = st.selectbox("✍️ Lọc loại dầm:", bt_tags, key=f"lt_flt_bm_tp_{ver}", help="Lọc bảng hiển thị theo loại dầm (Dầm chính, Dầm dọc, Dầm phụ).")
        rows = [
            {
                "🤖 Ký hiệu": b.full_id,
                "🤖 Loại": b.beam_type,
                "🤖 b×h": f"{b.b_mm}×{b.h_mm}",
                "🤖 L (m)": b.length_m,
                "🤖 A sàn (m²)": b.trib_slab_area_m2,
                "🤖 g_bt (kN/m)": b.g_self_des_kN_m if is_des else b.g_self_std_kN_m,
                "🤖 g_tường (kN/m)": b.g_wall_des_kN_m if is_des else b.g_wall_std_kN_m,
                "🤖 g_sàn (kN/m)": b.g_slab_des_kN_m if is_des else b.g_slab_std_kN_m,
                "🤖 g_đặc biệt": b.g_special_des_kN_m if is_des else b.g_special_std_kN_m,
                "🤖 q_sàn (kN/m)": b.q_slab_des_kN_m if is_des else b.q_slab_std_kN_m,
                "🤖 Tổng w (kN/m)": b.total_line_des_kN_m if is_des else b.total_line_std_kN_m,
                "🤖 Tổng tải (kN)": b.total_des_kN if is_des else b.total_std_kN,
            }
            for b in report.beam_items
            if (flt_st == "Tất cả" or b.story_tag == flt_st) and (flt_bt == "Tất cả" or b.beam_type == flt_bt)
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    elif active_tbl == tbl_opts[2]:
        c_f1, c_f2 = st.columns(2)
        st_tags = ["Tất cả"] + list(dict.fromkeys(x.story_tag for x in report.column_story_items))
        ax_tags = ["Tất cả"] + list(dict.fromkeys(x.axis_id for x in report.column_story_items))
        with c_f1:
            flt_st = st.selectbox("✍️ Lọc tầng (Cột):", st_tags, key=f"lt_flt_col_st_{ver}", help="Lọc dữ liệu hiển thị theo các tầng đã chọn.")
        with c_f2:
            flt_ax = st.selectbox("✍️ Lọc trục cột:", ax_tags, key=f"lt_flt_col_ax_{ver}", help="Lọc danh sách cột theo trục lưới (A-1, B-2...) để dễ theo dõi cộng dồn tải từ mái xuống móng.")
        rows = [
            {
                "🤖 Ký hiệu": c.col_full_id,
                "🤖 Trục": c.axis_id,
                "🤖 Vị trí": c.position_type,
                "🤖 b×h": f"{c.b_mm}×{c.h_mm}",
                "🤖 Từ dầm TT (kN)": c.from_beams_dead_des_kN if is_des else c.from_beams_dead_std_kN,
                "🤖 Từ dầm HT (kN)": c.from_beams_live_des_kN if is_des else c.from_beams_live_std_kN,
                "🤖 BT cột (kN)": c.col_self_des_kN if is_des else c.col_self_std_kN,
                "🤖 ψ_n": c.psi_n,
                "🤖 Cộng dồn N_tc (kN)": c.cum_std_kN,
                "🤖 Cộng dồn N_tt (kN)": c.cum_des_kN,
            }
            for c in report.column_story_items
            if (flt_st == "Tất cả" or c.story_tag == flt_st) and (flt_ax == "Tất cả" or c.axis_id == flt_ax)
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    else:
        rows = [
            {
                "🤖 Ký hiệu móng": f.foundation_id,
                "🤖 Giải pháp": f.foundation_type,
                "🤖 Trục cột nhận tải": f.axes_included,
                "🤖 Tĩnh tải tc (kN)": f.N_dead_std_kN,
                "🤖 Hoạt tải tc (kN)": f.N_live_std_kN,
                "🤖 Tổng N_tc (kN)": f.N_std_total_kN,
                "🤖 Tổng N_tt (kN)": f.N_design_total_kN,
                "🤖 Tỷ trọng (%)": f"{f.share_pct:.1f}%",
            }
            for f in report.foundation_items
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    from ui.components.p2_pro_widgets import render_step2_combos_and_basement_summary

    render_step2_combos_and_basement_summary(info, report)

    with st.expander("📝 Thuyết minh Chi tiết Quy trình Truyền Tải trọng & Giải thích ký hiệu", expanded=False):
        st.markdown("#### 📐 Sơ đồ minh họa nguyên lý & chuỗi truyền tải trọng 4 cấp (TCVN 5574:2018 & TCVN 2737:2023)")
        fig_th1, fig_th2 = plot_load_transfer_theory_diagrams(dark_bg=dark_bg)
        st.plotly_chart(fig_th1, width="stretch", key=f"lt_theory_fig1_{ver}_{int(dark_bg)}", config={"displayModeBar": False})
        st.plotly_chart(fig_th2, width="stretch", key=f"lt_theory_fig2_{ver}_{int(dark_bg)}", config={"displayModeBar": False})
        st.divider()
        st.markdown(build_load_transfer_memo(info, report))


def _render_wind_zone_guide(selected_zone: str) -> None:
    """Hiển thị thuyết minh & bảng tra cách chọn Vùng gió theo TCVN 2737:2023 & QCVN 02:2022/BXD."""
    st.markdown("#### 📖 Thuyết minh cách chọn Vùng gió (TCVN 2737:2023)")
    st.markdown(
        "1. **Căn cứ tiêu chuẩn:**\n"
        "   - **TCVN 2737:2023** (*Mục 10.2 & Bảng 7*): Quy định áp lực gió cơ sở $W_0$ (chu kỳ lặp 20 năm) và quy đổi sang áp lực gió 3 giây chu kỳ lặp 10 năm $W_{3s,10} = 0.852 \\cdot W_0$.\n"
        "   - **QCVN 02:2022/BXD** (*Mục 2.2 & Bảng 2.1*): Phân vùng áp lực gió chi tiết đến cấp quận/huyện/thị xã.\n"
        "   - **Lưu ý:** Tiêu chuẩn mới **chỉ còn 5 vùng gió chuẩn (I → V)**; độ che chắn xung quanh tách sang mục **Dạng địa hình (A, B, C)**."
    )
    zone_desc = {
        "I": "Khuất gió sâu nội địa, miền núi Tây Bắc (Điện Biên, Sơn La...), Tây Nguyên (Đà Lạt, Buôn Ma Thuột...), một phần nội địa Đông Nam Bộ.",
        "II": "Đa số đô thị & đồng bằng: TP. Hồ Chí Minh, Hà Nội, Bình Dương, Đồng Nai, Cần Thơ, ĐBSCL nội địa, Huế (nội địa)...",
        "III": "Ven biển chịu bão/gió mạnh: Đà Nẵng, Hải Phòng, Quảng Ninh (đất liền), Thanh Hóa, Nghệ An, Hà Tĩnh, Nha Trang, Quy Nhơn, Vũng Tàu...",
        "IV": "Dải ven biển trực diện tâm bão (Móng Cái, Cát Hải, ven biển Bắc Bộ & Bắc Trung Bộ) và đảo gần bờ.",
        "V": "Quần đảo xa bờ, hải đảo ngoài khơi chịu bão cấp rất mạnh (Hoàng Sa, Trường Sa, Bạch Long Vĩ, Cồn Cỏ...).",
    }
    rows = []
    for z_key, w0_dan in WIND_ZONES_W0_DAN_M2.items():
        rows.append(
            {
                "Vùng": f"👉 {z_key}" if z_key == selected_zone else z_key,
                "W₀ (daN/m²)": f"{w0_dan:.0f}",
                "W₃s,10 (kN/m²)": f"{0.852 * w0_dan / 100.0:.3f}",
                "Địa bàn điển hình (QCVN 02:2022/BXD)": zone_desc.get(z_key, "Tra Bảng 2.1 — QCVN 02:2022/BXD"),
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.info(
        f"Đang chọn **Vùng {selected_zone}** ($W_0 = {WIND_ZONES_W0_DAN_M2[selected_zone]:.0f}$ daN/m² "
        f"→ $W_{{3s,10}} = {0.852 * WIND_ZONES_W0_DAN_M2[selected_zone] / 100.0:.3f}$ kN/m²)."
    )


def _render_terrain_guide(selected_terrain: str) -> None:
    """Hiển thị thuyết minh & bảng tra cách chọn Dạng địa hình theo TCVN 2737:2023."""
    st.markdown("#### 📖 Thuyết minh cách chọn Dạng địa hình (TCVN 2737:2023)")
    st.markdown(
        "**TCVN 2737:2023 (Mục 10.2.5 & Bảng 8)** phân chia mặt đệm xung quanh công trình (bán kính $\\approx 20H$ hoặc $\\ge 300\\text{ m}$) "
        "thành 3 dạng địa hình (A > B > C về áp lực gió):"
    )
    terrain_meta = {
        "A": ("Trống trải, vật cản cao ≤ 1.5 m", "Bờ biển, bãi trống, mặt hồ lớn, đồng ruộng thoáng đãng."),
        "B": ("Tương đối trống trải, vật cản thưa ≤ 10 m", "Ngoại ô, khu đô thị mới còn nhiều lô đất trống."),
        "C": ("Che chắn mạnh, nhà/vật cản dày > 10 m", "Khu đô thị đông đúc, nhà phố san sát trong nội thành."),
    }
    rows = []
    for t_key, desc in TERRAIN_DESCRIPTIONS.items():
        feat, ex = terrain_meta.get(t_key, (desc, "Tra Mục 10.2.5 — TCVN 2737:2023"))
        rows.append(
            {
                "Dạng": f"👉 {t_key}" if t_key == selected_terrain else t_key,
                "Đặc trưng vật cản": feat,
                "Ví dụ áp dụng": ex,
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.info(f"Đang chọn **Dạng {selected_terrain}** — {TERRAIN_DESCRIPTIONS.get(selected_terrain, '')}.")


def _render_importance_guide(selected_imp: str) -> None:
    """Hiển thị thuyết minh & bảng tra Cấp hậu quả và Hệ số tầm quan trọng γn theo TCVN 2737:2023."""
    st.markdown("#### 📖 Thuyết minh Cấp hậu quả & Hệ số tầm quan trọng γₙ (TCVN 2737:2023)")
    st.markdown(
        "**TCVN 2737:2023 (Mục 4.3 & Phụ lục H):** Hệ số tầm quan trọng $\\gamma_n$ nhân vào tất cả các tổ hợp tải trọng "
        "ở **TTGH1 (ULS — tính bền/thép)**, không nhân khi kiểm tra võng/lún/chuyển vị ở **TTGH2 (SLS)**."
    )
    imp_notes = {
        "C1": "Công trình ít người, hậu quả thấp (nhà tạm, kho nhỏ, nhà cấp IV quy mô nhỏ).",
        "C2": "Nhà ở riêng lẻ / nhà phố < 7 tầng, công trình dân dụng phổ thông (mặc định chuẩn).",
        "C3": "Công trình tập trung đông người, nhà cao tầng, phòng khám/showroom lớn, công trình quan trọng.",
    }
    rows = []
    for k_imp, gn_val in IMPORTANCE_FACTORS.items():
        prefix = k_imp.split()[0].upper()
        rows.append(
            {
                "Cấp hậu quả": f"👉 {k_imp}" if k_imp == selected_imp else k_imp,
                "Hệ số γₙ": f"{gn_val:.2f}",
                "Phạm vi áp dụng": imp_notes.get(prefix, "Tra Phụ lục H — TCVN 2737:2023"),
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.info(f"Đang chọn **{selected_imp}** → hệ số tầm quan trọng **γₙ = {IMPORTANCE_FACTORS.get(selected_imp, 1.0):.2f}**.")


def _render_wind_fragment(info: ProjectInfo, ver: int, layers: List[SlabLayer]) -> None:
    """Fragment Tab 2.3: Điều kiện gió, Cấp hậu quả (γn) & Tính toán Tải trọng Gió từng tầng."""
    render_zone_header(
        "Điều kiện gió, Cấp công trình (γn) & Tham số gió tĩnh (TCVN 2737:2023)",
        "mixed",
        "Đồng bộ trực tiếp Vùng gió, Dạng địa hình, γn, Gf và tường chắn mái sang Truyền tải, FEM Bước 3 & Thuyết minh",
    )
    _eff_grade = resolve_effective_building_grade(info)
    _neck_h_wind = float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0)
    _rec_imp = next(
        (
            k for k in IMPORTANCE_FACTORS.keys()
            if ("C1" in k and "IV" in _eff_grade)
            or ("C2" in k and ("III" in _eff_grade or "II" in _eff_grade))
            or ("C3" in k and ("I" in _eff_grade and "II" not in _eff_grade and "III" not in _eff_grade and "IV" not in _eff_grade))
        ),
        info.importance_class,
    )
    _wc_info1, _wc_info2 = st.columns([3.0, 1.0])
    with _wc_info1:
        st.caption(
            f"📌 **Đồng bộ Bước 1 (TT 34/2026/TT-BXD):** Công trình **{_eff_grade}** • " +
            (
                f"Mốc tính cao độ đón gió $z_e$ đo từ mặt đất tự nhiên (gồm phần nổi Bán hầm **+{info.get_basement_above_ground_m():.2f} m** + phần thân **+{info.total_height_m:.2f} m**)."
                if (hasattr(info, "get_basement_above_ground_m") and info.get_basement_above_ground_m() > 0.05)
                else f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** *(không cộng phần ngầm âm H = {_neck_h_wind:.2f} m dưới đất)*."
            )
        )
    with _wc_info2:
        if _rec_imp != info.importance_class:
            if st.button("🔄 Đồng bộ γn theo Cấp CT", width="stretch", key=f"p2_sync_gn_{ver}"):
                info.importance_class = _rec_imp
                _invalidate_load_caches()
                st.rerun()

    top_l, top_r = st.columns([1.25, 1.0])
    with top_l:
        wind_zones = list(WIND_ZONES_W0_DAN_M2.keys())
        wz_c, wz_h = st.columns([4.3, 1.0])
        with wz_c:
            new_wz = st.selectbox(
                "✍️ Vùng gió (TCVN 2737:2023)",
                wind_zones,
                index=wind_zones.index(info.wind_zone) if info.wind_zone in wind_zones else 1,
                key=f"p2_wind_zone_{ver}", help="Chọn Vùng áp lực gió I–V theo Bảng 7 & Phụ lục A TCVN 2737:2023 (TP.HCM, Hà Nội thuộc Vùng II: W_3s,10 = 95 daN/m²)."
            )
            if new_wz != info.wind_zone:
                info.wind_zone = new_wz
                _invalidate_load_caches()
        with wz_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh cách chọn Vùng gió (TCVN 2737:2023 & QCVN 02:2022/BXD)", width="stretch"):
                    _render_wind_zone_guide(info.wind_zone)
            elif st.button("📖 HD", key=f"p2_btn_wz_{ver}", width="stretch"):
                st.session_state[f"p2_sh_wz_{ver}"] = not st.session_state.get(f"p2_sh_wz_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_wz_{ver}", False):
            with st.container(border=True):
                _render_wind_zone_guide(info.wind_zone)

        terrains = list(TERRAIN_DESCRIPTIONS.keys())
        tr_c, tr_h = st.columns([4.3, 1.0])
        with tr_c:
            new_tr = st.selectbox(
                "✍️ Dạng địa hình",
                terrains,
                index=terrains.index(info.terrain_category) if info.terrain_category in terrains else 2,
                format_func=lambda k: f"Dạng {k} — {TERRAIN_DESCRIPTIONS[k]}",
                key=f"p2_terrain_{ver}", help="Chọn dạng địa hình theo Mục 10.2.5 TCVN 2737:2023: A (trống trải ven biển), B (ngoại ô/thưa nhà), C (đô thị đông đúc, nhà phố san sát)."
            )
            if new_tr != info.terrain_category:
                info.terrain_category = new_tr
                _invalidate_load_caches()
        with tr_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh cách chọn Dạng địa hình (TCVN 2737:2023)", width="stretch"):
                    _render_terrain_guide(info.terrain_category)
            elif st.button("📖 HD", key=f"p2_btn_tr_{ver}", width="stretch"):
                st.session_state[f"p2_sh_tr_{ver}"] = not st.session_state.get(f"p2_sh_tr_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_tr_{ver}", False):
            with st.container(border=True):
                _render_terrain_guide(info.terrain_category)

        imp_keys = list(IMPORTANCE_FACTORS.keys())
        imp_idx = imp_keys.index(info.importance_class) if info.importance_class in imp_keys else 1
        imp_c, imp_h = st.columns([4.3, 1.0])
        with imp_c:
            new_imp = st.selectbox(
                "✍️ Cấp hậu quả / Hệ số tầm quan trọng (γn)",
                imp_keys,
                index=imp_idx,
                key=f"p2_imp_class_{ver}", help="Hệ số tầm quan trọng γn theo Phụ lục H TCVN 2737:2023: C1 = 0.87 (nhà tạm/nhỏ), C2 = 1.00 (nhà ở riêng lẻ thông thường), C3 = 1.15 (công trình đông người/quan trọng)."
            )
            if new_imp != info.importance_class:
                info.importance_class = new_imp
                _invalidate_load_caches()
        with imp_h:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            _pop = getattr(st, "popover", None)
            if _pop is not None:
                with _pop("📖 HD", help="Thuyết minh Cấp hậu quả & Hệ số γn (TCVN 2737:2023)", width="stretch"):
                    _render_importance_guide(info.importance_class)
            elif st.button("📖 HD", key=f"p2_btn_imp_{ver}", width="stretch"):
                st.session_state[f"p2_sh_imp_{ver}"] = not st.session_state.get(f"p2_sh_imp_{ver}", False)
        if getattr(st, "popover", None) is None and st.session_state.get(f"p2_sh_imp_{ver}", False):
            with st.container(border=True):
                _render_importance_guide(info.importance_class)

    with top_r:
        w0_dan = WIND_ZONES_W0_DAN_M2[info.wind_zone]
        w_3s_10 = round(0.852 * (w0_dan / 100.0), 3)
        gn_val = IMPORTANCE_FACTORS.get(info.importance_class, 1.0)
        st.markdown("**🤖 Tham số gió hệ thống tự tra (TCVN 2737:2023)**")
        g_c1, g_c2, g_c3 = st.columns(3)
        g_c1.metric("🤖 W₀ (daN/m²)", f"{w0_dan:.0f}", f"{w0_dan / 100:.2f} kN/m²")
        g_c2.metric("🤖 W₃s,10 (kN/m²)", f"{w_3s_10:.3f}", "= 0.852·W₀")
        g_c3.metric("🤖 Hệ số γn", f"{gn_val:.2f}", "Tầm quan trọng")

        wc_a, wc_b = st.columns(2)
        with wc_a:
            new_gf = st.number_input(
                "✍️ Hệ số giật Gf (nhà cứng = 0.85)",
                0.80,
                1.20,
                float(info.wind_gf),
                0.01,
                key=f"p2_wind_gf_{ver}", help="Hệ số hiệu ứng giật gió Gf theo Mục 10.2.7 TCVN 2737:2023: lấy 0.85 đối với kết cấu cứng (nhà phố < 7 tầng có chu kỳ dao động riêng T1 < 1 s)."
            )
            if new_gf != info.wind_gf:
                info.wind_gf = float(new_gf)
                _invalidate_load_caches()
        with wc_b:
            new_parapet = st.number_input(
                "✍️ Chiều cao tường chắn mái (m)",
                0.0,
                2.0,
                float(info.parapet_height_m),
                0.1,
                key=f"p2_wind_parapet_{ver}", help="Chiều cao tường chắn mái / lan can sân thượng (m) tính từ mặt sàn mái lên đỉnh tường chắn, cộng trực tiếp vào diện đón gió tầng mái (TCVN 2737:2023)."
            )
            if new_parapet != info.parapet_height_m:
                info.parapet_height_m = float(new_parapet)
                _invalidate_load_caches()

        from core.loads.wind_load import resolve_neighbor_heights_m

        w_ctx_rev_key = f"p2_wind_ctx_rev_{ver}"
        w_ctx_rev = int(st.session_state.get(w_ctx_rev_key, 0))

        st.caption("⚡ **Chọn nhanh bối cảnh đô thị (1-click đồng bộ Tải Gió phương X & chiều cao nhà bên):**")
        wp1, wp2, wp3 = st.columns(3)
        with wp1:
            if st.button("🏘️ Nhà phố liền kề 2 bên", width="stretch", key=f"p2_wind_pre_t2_{ver}"):
                msg_p = apply_urban_wind_preset(info, "terraced_2")
                st.session_state[w_ctx_rev_key] = w_ctx_rev + 1
                st.session_state[f"_p2_wind_pre_msg_{ver}"] = msg_p
                _invalidate_load_caches()
                st.rerun()
        with wp2:
            if st.button("🏙️ Nhà góc (1 mặt thoáng)", width="stretch", key=f"p2_wind_pre_c1_{ver}"):
                msg_p = apply_urban_wind_preset(info, "corner_1")
                st.session_state[w_ctx_rev_key] = w_ctx_rev + 1
                st.session_state[f"_p2_wind_pre_msg_{ver}"] = msg_p
                _invalidate_load_caches()
                st.rerun()
        with wp3:
            if st.button("🏡 Nhà độc lập (100% gió)", width="stretch", key=f"p2_wind_pre_ind_{ver}"):
                msg_p = apply_urban_wind_preset(info, "independent")
                st.session_state[w_ctx_rev_key] = w_ctx_rev + 1
                st.session_state[f"_p2_wind_pre_msg_{ver}"] = msg_p
                _invalidate_load_caches()
                st.rerun()

        _pre_msg = st.session_state.pop(f"_p2_wind_pre_msg_{ver}", None)
        if _pre_msg:
            st.success(f"✅ {_pre_msg}")

        cur_exp = getattr(info, "wind_side_exposure", WIND_SIDE_EXPOSURE_OPTIONS[0])
        if cur_exp not in WIND_SIDE_EXPOSURE_OPTIONS:
            cur_exp = WIND_SIDE_EXPOSURE_OPTIONS[0]

        new_exp = st.selectbox(
            "✍️ Che chắn gió hông nhà phố (Phương X)",
            WIND_SIDE_EXPOSURE_OPTIONS,
            index=WIND_SIDE_EXPOSURE_OPTIONS.index(cur_exp),
            key=f"p2_wind_side_exp_{ver}_{w_ctx_rev}",
            help="Áp dụng cho gió thổi vào mặt hông (Phương X); gió mặt tiền/hậu (Phương Y) luôn giữ 100%.",
        )
        if new_exp != cur_exp:
            info.wind_side_exposure = new_exp
            h_def_n = round(max(3.5, info.total_height_m - 3.0), 1)
            if new_exp == WIND_SIDE_EXPOSURE_OPTIONS[0]:
                info.wind_neighbor_height_m = 0.0
                info.wind_neighbor_left_height_m = 0.0
                info.wind_neighbor_right_height_m = 0.0
            elif new_exp == WIND_SIDE_EXPOSURE_OPTIONS[2]:
                cur_l, cur_r = resolve_neighbor_heights_m(info)
                info.wind_neighbor_left_height_m = cur_l if cur_l > 0.0 else h_def_n
                info.wind_neighbor_right_height_m = cur_r if cur_r > 0.0 else h_def_n
                info.wind_neighbor_height_m = round(0.5 * (info.wind_neighbor_left_height_m + info.wind_neighbor_right_height_m), 2)
            else:
                cur_h = max(float(getattr(info, "wind_neighbor_height_m", 0.0) or 0.0), h_def_n)
                info.wind_neighbor_height_m = cur_h
                one_s = str(getattr(info, "wind_neighbor_one_side", "left") or "left")
                info.wind_neighbor_left_height_m = cur_h if one_s == "left" else 0.0
                info.wind_neighbor_right_height_m = cur_h if one_s == "right" else 0.0
            st.session_state[w_ctx_rev_key] = w_ctx_rev + 1
            _invalidate_load_caches()
            st.rerun()

        h_left_eff, h_right_eff = resolve_neighbor_heights_m(info)
        if info.wind_side_exposure == WIND_SIDE_EXPOSURE_OPTIONS[2]:
            nh_l_col, nh_r_col = st.columns(2, gap="small")
            with nh_l_col:
                new_hl = float(
                    st.number_input(
                        "✍️ Cao nhà kế bên TRÁI (m)",
                        0.0,
                        40.0,
                        float(h_left_eff),
                        0.5,
                        key=f"p2_wind_nb_hl_{ver}_{w_ctx_rev}",
                        help="Chiều cao nhà phố liền kề áp sát hông TRÁI (m) che chắn gió hông Phương X.",
                    )
                )
            with nh_r_col:
                new_hr = float(
                    st.number_input(
                        "✍️ Cao nhà kế bên PHẢI (m)",
                        0.0,
                        40.0,
                        float(h_right_eff),
                        0.5,
                        key=f"p2_wind_nb_hr_{ver}_{w_ctx_rev}",
                        help="Chiều cao nhà phố liền kề áp sát hông PHẢI (m) che chắn gió hông Phương X.",
                    )
                )
            if abs(new_hl - h_left_eff) > 1e-4 or abs(new_hr - h_right_eff) > 1e-4:
                info.wind_neighbor_left_height_m = round(new_hl, 2)
                info.wind_neighbor_right_height_m = round(new_hr, 2)
                info.wind_neighbor_height_m = round(0.5 * (new_hl + new_hr), 2)
                _invalidate_load_caches()
                st.rerun()
        elif info.wind_side_exposure == WIND_SIDE_EXPOSURE_OPTIONS[1]:
            ns_c1, ns_c2 = st.columns([1.05, 1.0], gap="small")
            cur_side = str(getattr(info, "wind_neighbor_one_side", "left") or "left")
            if cur_side not in ("left", "right"):
                cur_side = "left"
            with ns_c1:
                new_side = st.selectbox(
                    "✍️ Phía có nhà liền kề:",
                    ["left", "right"],
                    index=0 if cur_side == "left" else 1,
                    format_func=lambda s: "Hông Trái có nhà (Phải thoáng)" if s == "left" else "Hông Phải có nhà (Trái thoáng)",
                    key=f"p2_wind_nb_side_{ver}_{w_ctx_rev}",
                    help="Chọn phía hông có nhà liền kề (phía còn lại là mặt hông thoáng đón gió 100%).",
                )
            with ns_c2:
                cur_one_h = h_left_eff if cur_side == "left" else h_right_eff
                new_one_h = float(
                    st.number_input(
                        "✍️ Cao nhà kế bên (m)",
                        0.0,
                        40.0,
                        float(cur_one_h),
                        0.5,
                        key=f"p2_wind_nb_h1_{ver}_{w_ctx_rev}",
                        help="Chiều cao nhà liền kề ở hông bị che chắn (m).",
                    )
                )
            if new_side != cur_side or abs(new_one_h - cur_one_h) > 1e-4:
                info.wind_neighbor_one_side = new_side
                info.wind_neighbor_height_m = round(new_one_h, 2)
                info.wind_neighbor_left_height_m = round(new_one_h, 2) if new_side == "left" else 0.0
                info.wind_neighbor_right_height_m = round(new_one_h, 2) if new_side == "right" else 0.0
                st.session_state[w_ctx_rev_key] = w_ctx_rev + 1
                _invalidate_load_caches()
                st.rerun()
        else:
            st.number_input(
                "✍️ Cao nhà kế bên (m)",
                0.0,
                40.0,
                0.0,
                0.5,
                disabled=True,
                key=f"p2_wind_nb_h0_{ver}_{w_ctx_rev}",
                help="Chế độ Độc lập không có nhà kế bên che chắn — công trình chịu 100% tải trọng gió cả 2 phương X & Y.",
            )

        h_left_now, h_right_now = resolve_neighbor_heights_m(info)
        if info.wind_side_exposure != WIND_SIDE_EXPOSURE_OPTIONS[0] and (h_left_now > 0.0 or h_right_now > 0.0):
            if info.wind_side_exposure == WIND_SIDE_EXPOSURE_OPTIONS[2]:
                nb_desc = f"nhà Trái {h_left_now:.1f} m / nhà Phải {h_right_now:.1f} m"
            else:
                nb_desc = f"nhà bên {'Trái' if h_left_now >= h_right_now else 'Phải'} {max(h_left_now, h_right_now):.1f} m"
            st.warning(
                f"⚠️ **Lưu ý thẩm tra ({info.wind_side_exposure}, {nb_desc}):** "
                "Phần chiều cao vượt trên nhà kế bên vẫn chịu 100% gió (hệ thống tự lấy bao bất lợi nhất giữa +X và -X). "
                "Nếu hồ sơ yêu cầu dự phòng rủi ro nhà bên tháo dỡ, nên chọn lại **Độc lập**."
            )

        wind_dir = st.radio(
            "✍️ Hướng gió tính toán hiển thị:",
            ["Y", "X"],
            horizontal=True,
            format_func=lambda d: "Phương Y (Thổi vào mặt tiền)" if d == "Y" else "Phương X (Thổi vào hông nhà)",
            key=f"p2_wind_dir_{ver}", help="Chọn xem mô hình bối cảnh, mặt đứng phân bố lực gió và bảng tính chi tiết TCVN 2737:2023 theo Phương Y (mặt tiền) hoặc Phương X (hông nhà)."
        )

    wind_rows = calc_wind_loads_by_story(
        info,
        direction=wind_dir,
        gust_factor_Gf=info.wind_gf,
        parapet_height_m=info.parapet_height_m,
    )
    bm_wind_row = calc_semi_basement_wind_load(
        info,
        direction=wind_dir,
        gust_factor_Gf=info.wind_gf,
        parapet_height_m=info.parapet_height_m,
    )
    display_wind_entries = (
        ([(bm_wind_row.story_name, bm_wind_row.story_name, bm_wind_row)] if bm_wind_row is not None else [])
        + [
            (
                f"{get_story_slab_level_name(info.stories, w_i)} (Đỉnh {r.story_name})" if w_i < len(info.stories) else r.story_name,
                get_story_slab_level_name(info.stories, w_i) if w_i < len(info.stories) else r.story_name,
                r,
            )
            for w_i, r in enumerate(wind_rows)
        ]
    )

    from ui.components.p2_pro_widgets import render_wind_xy_comparison_and_overturning

    render_wind_xy_comparison_and_overturning(info)

    if display_wind_entries:
        from ui.components.p2_load_guides_and_wind_viz import plot_wind_context_and_distribution_diagram

        render_zone_header(
            f"Mô hình Bối cảnh Đô thị, Hướng gió Phương {wind_dir} & Phân bố lực gió từng tầng",
            "auto",
            "Trực quan hóa nhà chính, nhà kế bên Trái/Phải, chiều thổi gió và trị số lực gió tính toán Fd tại từng cao trình sàn",
        )
        dark_bg = bool(st.session_state.get("plan_dark_bg", True))
        fig_wind_ctx = plot_wind_context_and_distribution_diagram(
            info,
            display_wind_entries=display_wind_entries,
            wind_dir=wind_dir,
            dark_bg=dark_bg,
            height=500,
        )
        st.plotly_chart(fig_wind_ctx, width="stretch", key=f"wind_ctx_diagram_{ver}_{wind_dir}", config=_PLOTLY_CFG)

        render_zone_header("Bảng phân bố tải trọng gió từng tầng", "auto")
        df_wind = pd.DataFrame(
            [
                {
                    "🤖 Mặt bằng đón gió": full_lbl,
                    "🤖 Cao độ z (m)": r.elevation_m,
                    "🤖 Độ cao t.đương ze (m)": r.ze_m,
                    "🤖 k(ze) / k(h)": f"{r.k_ze:.4f} / {getattr(r, 'k_h', r.k_ze):.4f}",
                    "🤖 c đẩy / c hút": f"+{r.c_windward} / {r.c_leeward}",
                    "🤖 Wd tổng (kN/m²)": r.wd_total_kN_m2,
                    "🤖 B đón gió (m)": round(float(getattr(r, "effective_width_b_m", 0.0) or (info.grid.total_width_m if wind_dir == "Y" else info.grid.total_length_m)), 2),
                    "🤖 H truyền tải (m)": r.tributary_height_m,
                    "🤖 Lực gió tc Fk (kN)": r.force_k_kN,
                    "🤖 Lực gió tt Fd (kN)": r.force_d_kN,
                    **(
                        {"🤖 Che chắn hông (X)": getattr(r, "shielded_note", "") or "Độc lập (100%)"}
                        if wind_dir == "X"
                        else {}
                    ),
                }
                for full_lbl, _, r in display_wind_entries
            ]
        )
        st.dataframe(df_wind, width="stretch", hide_index=True)

    with st.expander("📝 Thuyết minh tính toán Tải trọng sàn & Gió (TCVN 2737:2023)", expanded=False):
        st.markdown(build_load_calc_memo(info, layers, wind_rows, wind_dir))
