from core.design.section_upsizer import (
    apply_section_upsize_plan,
    apply_urban_wind_preset,
    suggest_drift_upsize_plan,
)
"""Trang 3: Tổ hợp Tải trọng, Sơ đồ Tải tác dụng lên khung & Phân tích Nội lực Toàn công trình (Kiểm chứng FEM 6 lớp)."""

import hashlib
import json
from dataclasses import asdict
from typing import Any, List

import pandas as pd
import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS
from core.analysis.beam_analysis import FrameBuildConfig, analyze_townhouse_frame
from core.analysis.building_analysis import FullBuildingAnalysis, analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from ui.components.p3_seismic_panel import render_seismic_and_modal_panel
from ui.components.p3_space_frame_tab import render_space_frame_3d_tab
from ui.components.p3_compare_2d_3d_tab import render_compare_2d_3d_tab
from core.analysis.verification import (
    pick_wind_audit_combo,
    run_solver_benchmarks,
    verify_beam_statics,
    verify_global_equilibrium_all_combos,
    verify_joint_equilibrium,
    verify_story_axial_equilibrium,
    verify_story_shear_equilibrium,
)
from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.load_combinations import get_standard_combinations
from models.project_model import ProjectInfo, make_column_axis_id
from core.workflow_state import commit_node, evaluate_node_status, navigate_to_node
from ui.components.p2_ground_loads import resolve_substructure_for_project
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.ui_helpers import (
    render_action_button_marker,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from ui.components.model_3d_viewer import render_building_3d_expander
from utils.calc_notes import build_frame_calc_memo
from core.analysis.fem_audit_report import (
    build_joint_hand_check,
    build_members_audit_rows,
    build_nodes_audit_rows,
)
from exporters.word_report_exporter import export_analysis_audit_word_bytes
from utils.plotting import (
    plot_beam_envelope_chart,
    plot_column_envelope_chart,
    plot_frame_diagram,
    plot_frame_envelope_diagram,
    plot_frame_geometry_preview,
    plot_frame_load_diagram,
    plot_story_plan,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}

_LOAD_CASE_OPTIONS = [
    ("TT", "Tĩnh tải tính toán (TT)"),
    ("HT", "Hoạt tải tính toán (HT)"),
    ("GIO_TRAI", "Gió Trái → Phải (GIO_TRAI)"),
    ("GIO_PHAI", "Gió Phải → Trái (GIO_PHAI)"),
    ("ULS-1", "Tổ hợp ULS-1 (TT + HT)"),
    ("TT_STD", "Tĩnh tải tiêu chuẩn (TT_tc)"),
    ("HT_STD", "Hoạt tải tiêu chuẩn (HT_tc)"),
    ("SLS-1", "Tổ hợp SLS-1 (TT_tc + HT_tc)"),
]



_COMBO_DESC_MAP = {
    "ULS-1": "TT + Hoạt tải toàn phần",
    "ULS-1a": "TT + Hoạt tải cách nhịp (Nhịp lẻ 1, 3, 5...)",
    "ULS-1b": "TT + Hoạt tải cách nhịp (Nhịp chẵn 2, 4, 6...)",
    "ULS-1c": "TT + Hoạt tải bàn cờ (1) — Cách nhịp & tầng",
    "ULS-1d": "TT + Hoạt tải bàn cờ (2) — Đảo pha",
    "ULS-1e": "TT + Hoạt tải cách tầng (Tầng lẻ T1, T3, T5...)",
    "ULS-1f": "TT + Hoạt tải cách tầng (Tầng chẵn T2, T4, T6...)",
    "ULS-2": "TT + HT (chủ đạo) + 0.9 Gió trái",
    "ULS-3": "TT + HT (chủ đạo) + 0.9 Gió phải",
    "ULS-4": "TT + 0.9 HT + Gió trái (chủ đạo)",
    "ULS-5": "TT + 0.9 HT + Gió phải (chủ đạo)",
    "ULS-6": "0.9 TT_tc + Gió trái (kiểm tra nhổ/lật)",
    "ULS-7": "0.9 TT_tc + Gió phải (kiểm tra nhổ/lật)",
}


def _format_combo_option(code: str) -> str:
    if code.startswith("BAO"):
        return code
    if code in _COMBO_DESC_MAP:
        return f"{code} — {_COMBO_DESC_MAP[code]}"
    if code.startswith("ULS-1g"):
        sup_no = code.replace("ULS-1g", "") or "1"
        return f"{code} — TT + Hoạt tải 2 nhịp kề gối giữa {sup_no} (tối đa M⁻)"
    return code


def _compute_structural_model_sig(info: ProjectInfo, layers: List[Any] | None = None) -> str:
    """Tạo chữ ký cho toàn bộ hình học, tiết diện, ô cầu thang, tường & tải trọng Bước 1–2 để phát hiện thay đổi."""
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


def _compute_base_structural_sig(info: ProjectInfo, layers: List[Any] | None = None) -> str:
    """Chữ ký hình học/tải trọng độc lập với chế độ chọn 2D/3D (tránh giải lại vô ích khi chuyển nguồn)."""
    info_dict = info.to_dict()
    for meta_k in (
        "project_name",
        "location",
        "client_name",
        "engineer_name",
        "created_at",
        "analysis_mode",
        "rigid_diaphragm_3d",
    ):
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


def _summarize_column_sections_by_story(info: ProjectInfo) -> str:
    """Tóm tắt tiết diện cột theo từng tầng (nhận diện nhanh cột giật cấp theo cao độ)."""
    parts: List[str] = []
    for idx, st_cfg in enumerate(info.stories):
        secs = sorted({info.get_column_section_mm(st_cfg, ax) for ax in st_cfg.column_sections})
        if not secs:
            secs = [(info.preliminary.col_b_mm, info.preliminary.col_h_mm)]
        sec_str = "/".join(f"{b}×{h}" for b, h in secs)
        parts.append(f"T{idx + 1}:{sec_str}")
    return " | ".join(parts)


def _get_cached_benchmarks():
    if "_p3_solver_benchmarks" not in st.session_state:
        st.session_state["_p3_solver_benchmarks"] = run_solver_benchmarks()
    return st.session_state["_p3_solver_benchmarks"]


def _get_preview_frame_bundle(
    info: ProjectInfo,
    layers: List[Any],
    direction: str,
    axis_index: int,
    axis_label: str,
    include_wind: bool,
    use_wall_layout: bool,
    model_sig: str,
    include_seismic: bool = False,
):
    """Lấy nhanh bundle của trục khung đang xem trước (tái sử dụng building_analysis nếu đã giải & khớp sig)."""
    dir_u = direction.upper()
    frame_key = f"Khung {'ngang X' if dir_u == 'X' else 'dọc Y'} — Trục {axis_label}"
    full_res: FullBuildingAnalysis | None = st.session_state.get("building_analysis")
    if (
        full_res is not None
        and st.session_state.get("_p3_solved_sig") == model_sig
        and st.session_state.get("_p3_solved_opts") == (bool(include_wind), bool(use_wall_layout), bool(include_seismic))
        and frame_key in full_res.frame_bundles
    ):
        return full_res.frame_bundles[frame_key]

    cache_key = (model_sig, dir_u, int(axis_index), bool(include_wind), bool(use_wall_layout), bool(include_seismic))
    if st.session_state.get("_p3_pv_bundle_key") == cache_key and st.session_state.get("_p3_pv_bundle") is not None:
        return st.session_state["_p3_pv_bundle"]

    from models.project_model import get_effective_tie_beam_dims
    pre = info.preliminary
    _dk_b_pv, _dk_h_pv = get_effective_tie_beam_dims(info)
    cfg = FrameBuildConfig(
        direction=dir_u,
        axis_index=int(axis_index),
        slab_thickness_mm=pre.slab_h_mm,
        beam_b_mm=pre.main_beam_b_mm if dir_u == "X" else pre.sec_beam_b_mm,
        beam_h_mm=pre.main_beam_h_mm if dir_u == "X" else pre.sec_beam_h_mm,
        col_b_mm=pre.col_b_mm,
        col_h_mm=pre.col_h_mm,
        include_wind=bool(include_wind),
            include_seismic=bool(include_seismic),
        use_wall_layout=bool(use_wall_layout),
        use_story_sections=True,
        tie_beam_b_mm=_dk_b_pv,
        tie_beam_h_mm=_dk_h_pv,
    )
    bundle_pv = analyze_townhouse_frame(info, cfg, finishing_layers=layers)
    st.session_state["_p3_pv_bundle_key"] = cache_key
    st.session_state["_p3_pv_bundle"] = bundle_pv
    return bundle_pv


def _build_stiffness_summary_df(bundle) -> pd.DataFrame:
    """Bảng đặc trưng hình học & độ cứng (A, I, EA, EI) của các loại tiết diện trong khung đang xem."""
    dir_u = bundle.config.direction.upper()
    rows = []
    seen: dict[tuple[str, int, int], int] = {}
    e_mpa_map: dict[tuple[str, int, int], float] = {}
    for m in bundle.members:
        key = (m.member_type, int(m.b_mm), int(m.h_mm))
        seen[key] = seen.get(key, 0) + 1
        e_mpa_map[key] = float(m.E_MPa)

    for (m_type, b_mm, h_mm), count in sorted(seen.items()):
        a_m2 = (b_mm / 1000.0) * (h_mm / 1000.0)
        i_m4 = (b_mm / 1000.0) * ((h_mm / 1000.0) ** 3) / 12.0
        e_kn_m2 = e_mpa_map[(m_type, b_mm, h_mm)] * 1000.0
        type_lbl = "Dầm" if m_type == "beam" else ("Cột (đảo b↔h khung Y)" if dir_u == "Y" else "Cột (khung X)")
        rows.append(
            {
                "🤖 Loại phần tử": type_lbl,
                "🤖 b_FEM × h_FEM (mm)": f"{b_mm} × {h_mm}",
                "🤖 Số đoạn": count,
                "🤖 Diện tích A (cm²)": round(a_m2 * 1e4, 1),
                "🤖 Mô men quán tính I (cm⁴)": round(i_m4 * 1e8, 0),
                "🤖 Độ cứng dọc EA (MN)": round((e_kn_m2 * a_m2) / 1000.0, 1),
                "🤖 Độ cứng uốn EI (kN·m²)": round(e_kn_m2 * i_m4, 0),
            }
        )
    return pd.DataFrame(rows)


@_fragment
def _render_p3_preview_fragment(
    info: ProjectInfo,
    ver: int,
    layers: List[Any],
    include_wind: bool,
    use_wall_layout: bool,
    model_sig: str,
    include_seismic: bool = False,
) -> None:
    """
    Fragment xem trước 3 sơ đồ song song (1. Mặt bằng tầng | 2. Sơ đồ khung phẳng | 3. Sơ đồ tải trọng trên khung)
    cùng Bảng Tổ hợp Tải trọng ngay bên dưới — đổi trục/tầng/loại tải mượt tức thì.
    """
    pre = info.preliminary
    pv_charts_box = st.container()
    pv1, pv2, pv3, pv4 = st.columns([1.05, 0.9, 1.0, 1.35])
    with pv1:
        preview_dir = st.radio(
            "✍️ Xem trước phương khung:",
            ["X", "Y"],
            horizontal=True,
            format_func=lambda d: "Khung ngang (X)" if d == "X" else "Khung dọc (Y)",
            key=f"p3_preview_dir_{ver}", help="Chọn phương khung phẳng (Khung ngang X hoặc Khung dọc Y) để kiểm tra sơ đồ hình học, độ cứng và tải trọng trước khi chạy FEM."
        )
    perp_labels = info.grid.y_labels if preview_dir == "X" else info.grid.x_labels
    with pv2:
        pv_axis_lbl = st.selectbox(
            "✍️ Trục khung xem trước:",
            perp_labels,
            index=min(1, len(perp_labels) - 1),
            key=f"p3_preview_axis_{ver}", help="Chọn trục khung cụ thể để đối chiếu 3 sơ đồ: Hình học nút–thanh, Mặt bằng sàn liên quan và Sơ đồ tải trọng tác dụng."
        )
        pv_axis_idx = perp_labels.index(pv_axis_lbl)
    with pv3:
        from models.project_model import get_story_slab_level_name
        st_plan_idx = st.selectbox(
            "✍️ Mặt bằng Dầm–Sàn đối chiếu:",
            range(len(info.stories)),
            index=0,
            format_func=lambda i: f"Dầm–Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})",
            key=f"p3_plan_story_sel_{ver}", help="Chọn tầng mặt bằng dầm–sàn để đối chiếu vị trí trục khung đang xem trước."
        )
    sample_ax = (
        make_column_axis_id(info.grid.x_labels[0], pv_axis_lbl)
        if preview_dir == "X"
        else make_column_axis_id(pv_axis_lbl, info.grid.y_labels[0])
    )
    pv_cb, pv_ch = info.get_column_section_mm(info.stories[0], sample_ax)

    pv_bundle = _get_preview_frame_bundle(
        info=info,
        layers=layers,
        direction=preview_dir,
        axis_index=pv_axis_idx,
        axis_label=pv_axis_lbl,
        include_wind=include_wind,
        use_wall_layout=use_wall_layout,
        model_sig=model_sig,
            include_seismic=include_seismic,
    )

    blc = getattr(pv_bundle, "basic_load_cases", None) or {}
    if blc:
        case_keys = list(blc.keys())
        case_lbl_map = {k: str(v.get("label", k)) for k, v in blc.items()}
    else:
        case_keys = [k for k, _ in _LOAD_CASE_OPTIONS]
        case_lbl_map = dict(_LOAD_CASE_OPTIONS)

    lc_state_key = f"p3_pv_load_case_{ver}_{preview_dir}"
    if st.session_state.get(lc_state_key) not in case_keys:
        st.session_state[lc_state_key] = case_keys[0]

    with pv4:
        sel_load_case = st.selectbox(
            "✍️ Loại tải tác dụng lên khung (Sơ đồ 3):",
            case_keys,
            index=case_keys.index(st.session_state[lc_state_key]),
            format_func=lambda k: case_lbl_map.get(k, k),
            key=lc_state_key, help="Chọn trường hợp tải cơ bản (TT, HT toàn phần, HT cách nhịp/bàn cờ, Gió trái/phải) để kiểm tra tải gán lên Sơ đồ 3."
        )

    from utils.perf_cache import cached_plotly_figure

    pv_bb = pre.main_beam_b_mm if preview_dir == "X" else pre.sec_beam_b_mm
    pv_bh = pre.main_beam_h_mm if preview_dir == "X" else pre.sec_beam_h_mm
    fig_pv_plan = cached_plotly_figure(
        "p3_pv_plan",
        {"msig": model_sig, "st": st_plan_idx, "dir": preview_dir, "ax": pv_axis_lbl},
        lambda: plot_story_plan(
            info,
            story_index=st_plan_idx,
            highlight_dir=preview_dir,
            highlight_axis=pv_axis_lbl,
            height=420,
        ),
    )
    fig_pv_frame = cached_plotly_figure(
        "p3_pv_frame",
        {"msig": model_sig, "dir": preview_dir, "ax": pv_axis_idx, "sec": [int(pv_bb), int(pv_bh), int(pv_cb), int(pv_ch)]},
        lambda: plot_frame_geometry_preview(
            info,
            direction=preview_dir,
            axis_index=pv_axis_idx,
            beam_b_mm=int(pv_bb),
            beam_h_mm=int(pv_bh),
            col_b_mm=int(pv_cb),
            col_h_mm=int(pv_ch),
            height=420,
        ),
    )
    fig_pv_load = cached_plotly_figure(
        "p3_pv_load",
        {"msig": model_sig, "dir": preview_dir, "ax": pv_axis_lbl, "lc": sel_load_case, "w": bool(include_wind), "wl": bool(use_wall_layout), "eq": bool(include_seismic)},
        lambda: plot_frame_load_diagram(
            pv_bundle,
            load_case=sel_load_case,
            height=420,
            dark_bg=False,
        ),
    )

    with pv_charts_box:
        p1, p2, p3 = st.columns([1.0, 1.0, 1.15])
        with p1:
            st.caption("1. Mặt bằng tầng & vị trí trục đang xét")
            st.plotly_chart(
                fig_pv_plan,
                width="stretch",
                key=f"p3_pv_plan_{ver}",
                config=_PLOTLY_CFG,
            )
        with p2:
            st.caption("2. Sơ đồ khung phẳng & kích thước hình học")
            st.plotly_chart(
                fig_pv_frame,
                width="stretch",
                key=f"p3_pv_frame_{ver}",
                config=_PLOTLY_CFG,
            )
        with p3:
            st.caption(f"3. Sơ đồ tải trọng trên khung — {case_lbl_map[sel_load_case]}")
            st.plotly_chart(
                fig_pv_load,
                width="stretch",
                key=f"p3_pv_load_{ver}",
                config=_PLOTLY_CFG,
            )

    # BẢNG TỔ HỢP TẢI TRỌNG ÁP DỤNG (ĐẶT NGAY BÊN DƯỚI 3 SƠ ĐỒ)
    gamma_n = IMPORTANCE_FACTORS.get(info.importance_class, 1.0)
    _comb_sub = (
        f"Hệ số tầm quan trọng γn = {gamma_n} • Gió Gf = {info.wind_gf:.2f} • Tường chắn mái = {info.parapet_height_m:.1f}m"
        if include_wind
        else f"Hệ số tầm quan trọng γn = {gamma_n} • Đã tắt tải trọng Gió (tự động loại bỏ ULS-2..7 & SLS-3 khỏi tổ hợp)"
    )
    render_zone_header(
        "🔗 Bảng Tổ hợp Tải trọng áp dụng cho phân tích khung (TCVN 2737:2023)",
        "auto",
        _comb_sub,
    )
    _psi2_pv = float(getattr(getattr(info, "seismic", None), "psi_2", 0.30) or 0.30)
    combs = get_standard_combinations(gamma_n, include_wind=bool(include_wind), include_seismic=bool(include_seismic), psi_2=_psi2_pv)
    df_comb = pd.DataFrame(
        [
            {
                "🤖 Mã tổ hợp": c.code,
                "🤖 Trạng thái GH": c.limit_state,
                "🤖 Mô tả tổ hợp": c.description,
                "🤖 Hệ số thành phần": ", ".join(f"{k}: {v:.2f}" for k, v in c.factors.items() if v != 0),
            }
            for c in combs
        ]
    )
    st.dataframe(df_comb, width="stretch", hide_index=True)


@_fragment
def _render_p3_results_fragment(info: ProjectInfo, full_res: FullBuildingAnalysis, ver: int) -> None:
    """Fragment kết quả phân tích & kiểm chứng FEM 6 lớp: chuyển tab & lọc dữ liệu mượt tức thì."""
    frame_keys = list(full_res.frame_bundles.keys())
    sel_frame_key = st.selectbox(
        "✍️ Chọn khung phẳng cần xem Biểu đồ Nội lực, Kiểm chứng 6 lớp & Thuyết minh chi tiết:",
        frame_keys,
        key=f"p3_active_frame_key_{ver}", help="Chọn khung phẳng X hoặc Y bất kỳ đã giải để xem biểu đồ M-Q-N, kiểm chứng FEM 6 lớp và thuyết minh thay số chi tiết."
    )
    bundle = full_res.frame_bundles[sel_frame_key]
    st.session_state.frame_bundle = bundle

    bench_checks = _get_cached_benchmarks()
    bench_all_ok = all(c.ok for c in bench_checks)

    cache_id = id(full_res)
    if st.session_state.get("_p3_eq_cache_id") != cache_id:
        st.session_state["_p3_eq_cache_id"] = cache_id
        all_eq = all(
            all(c.ok for c in verify_global_equilibrium_all_combos(fb))
            for fb in full_res.frame_bundles.values()
        )
        all_jt = all(
            all(j.ok for j in verify_joint_equilibrium(fb, "ULS-1"))
            for fb in full_res.frame_bundles.values()
            if "ULS-1" in fb.combo_solutions
        )
        all_sh = all(
            all(s.ok for s in verify_story_shear_equilibrium(fb))
            for fb in full_res.frame_bundles.values()
            if fb.combo_solutions
        )
        st.session_state["_p3_all_eq_ok"] = all_eq
        st.session_state["_p3_all_jt_ok"] = all_jt
        st.session_state["_p3_all_sh_ok"] = all_sh

    all_eq_ok = bool(st.session_state["_p3_all_eq_ok"])
    all_jt_ok = bool(st.session_state["_p3_all_jt_ok"])
    all_sh_ok = bool(st.session_state["_p3_all_sh_ok"])
    sync_lt_ok = full_res.lt_vs_fem_diff_pct <= 1.0
    all_6_ok = bench_all_ok and all_eq_ok and all_jt_ok and all_sh_ok and sync_lt_ok

    cnt = full_res.summary_counts
    _has_wind = any(bool(getattr(fb.config, "include_wind", True)) for fb in full_res.frame_bundles.values())
    drift_ok = max(full_res.max_drift_x_mm, full_res.max_drift_y_mm) <= full_res.drift_limit_mm

    render_zone_header("Tổng hợp Kết quả Phân tích & Kiểm chứng FEM 6 lớp Toàn nhà", "auto")
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "🤖 Kiểm chứng FEM 6 lớp",
        "6/6 LỚP ĐẠT" if all_6_ok else "CẦN KIỂM TRA",
        f"Benchmark + {len(frame_keys)} khung X & Y (ΣF=0, ΣM=0)",
    )
    k2.metric(
        "🤖 Đối chiếu Tab 2 ↔ FEM",
        f"Δ = {full_res.lt_vs_fem_diff_pct:.2f}%",
        f"Tab 2: {full_res.total_lt_base_N_des_kN:,.1f} kN | {cnt['n_main_beams']}DC·{cnt['n_long_beams']}DD·{cnt['n_sec_beams']}DP",
    )
    if _has_wind:
        k3.metric(
            "🤖 Chuyển vị đỉnh gió X / Y",
            f"{full_res.max_drift_x_mm:.1f} / {full_res.max_drift_y_mm:.1f} mm",
            f"GH H/500 = {full_res.drift_limit_mm:.1f} mm ({'ĐẠT' if drift_ok else 'VƯỢT'})",
        )
    else:
        k3.metric(
            "🤖 Tải trọng Gió trong tổ hợp",
            "Đã tắt Gió",
            "Đã loại bỏ ULS-2..7 & SLS-WIND",
        )
    max_n_base = max((r.N_max_kN for r in full_res.all_support_envelopes), default=0.0)
    k4.metric("🤖 Lực nén chân cột max", f"{max_n_base:.1f} kN", f"~{max_n_base / 10:.1f} tấn ({cnt['n_columns']} đoạn cột)")

    # Bảng & Biểu đồ Kiểm tra Chuyển vị ngang đỉnh (H/500) & Độ lệch tầng (h_i/300) — TCVN 2737:2023
    _dx_list = getattr(full_res, "story_drift_x", []) or []
    _dy_list = getattr(full_res, "story_drift_y", []) or []
    _drift_all_ok = bool(getattr(full_res, "drift_x_ok", True)) and bool(getattr(full_res, "drift_y_ok", True))
    if not _has_wind:
        st.info(
            "ℹ️ **Đã tắt tải trọng Gió:** Toàn bộ tổ hợp có gió (`ULS-2..7`, `SLS-3`, `SLS-WIND`) "
            "đã được tự động loại bỏ khỏi phân tích FEM và các bảng tổng hợp nội lực."
        )
    elif _dx_list or _dy_list:
        _exp_title = (
            f"📐 Kiểm tra Chuyển vị ngang đỉnh (H/500 = {full_res.drift_limit_mm:.1f} mm) & Độ lệch tầng (hᵢ/300) — "
            + ("✅ ĐẠT CẢ 2 PHƯƠNG X–Y" if _drift_all_ok else "⚠️ CẢNH BÁO VƯỢT GIỚI HẠN")
        )
        with st.expander(_exp_title, expanded=(not _drift_all_ok)):
            st.caption(
                "📌 Giải trên sơ đồ khung giảm độ cứng do nứt bê tông (**0.5·EᵦI** cho dầm, **0.7·EᵦI** cho cột) "
                "dưới tải trọng gió tiêu chuẩn **SLS-WIND** (TCVN 2737:2023 Phụ lục G & TCVN 5574:2018)."
            )
            if _drift_all_ok:
                render_action_button_marker(True)
                st.button(
                    "✅ Chuyển vị ngang X–Y đã ĐẠT H/500 (Đã khóa đề xuất tăng tiết diện)",
                    disabled=True,
                    width="stretch",
                    key=f"p3_btn_drift_ok_locked_{ver}",
                )
            else:
                _dr_plan = suggest_drift_upsize_plan(info, full_res)
                with st.container(border=True):
                    st.error(
                        f"❌ **CẢNH BÁO CHUYỂN VỊ NGANG VƯỢT GIỚI HẠN H/500:** {_dr_plan.summary}"
                    )
                    _btn_cols = st.columns([1.3, 1.0]) if (not getattr(full_res, "drift_x_ok", True) and getattr(info, "wind_side_exposure", "") == "Độc lập (không che chắn)") else st.columns([1.0])
                    with _btn_cols[0]:
                        if _dr_plan.has_changes:
                            render_action_button_marker(False)
                            if st.button(
                                "🔴 Đồng ý tăng tiết diện đề xuất & Quay về Bước 1 (Thông số đầu vào)",
                                type="primary",
                                width="stretch",
                                key=f"p3_btn_auto_upsize_drift_{ver}",
                            ):
                                from ui.components.step4_failure_advisor import sync_upsize_plan_and_return_to_step1

                                apply_section_upsize_plan(info, _dr_plan)
                                sync_upsize_plan_and_return_to_step1(
                                    info,
                                    st.session_state,
                                    _dr_plan,
                                    source_label="Bước 3 — Kiểm tra chuyển vị ngang (H/500)",
                                )
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
                    if len(_btn_cols) > 1:
                        with _btn_cols[1]:
                            render_action_button_marker(False)
                            if st.button(
                                "🏘️ Đổi Gió hông (Liền kề 2 bên) & Quay về Bước 2",
                                width="stretch",
                                key=f"p3_btn_terraced_wind_{ver}",
                            ):
                                from core.workflow_state import ORDERED_NODES, get_workflow_state
                                from ui.components.sidebar import STEPS, request_scroll_to_top
                                from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc

                                _w_msg = apply_urban_wind_preset(info, "terraced_2")
                                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                                _wf3 = get_workflow_state()
                                _wf3["active_step"] = "step2"
                                _wf3["active_p2_subtab"] = "wind"
                                for _nid in ("step2_wind", "step2") + tuple(ORDERED_NODES[ORDERED_NODES.index("step3"):]):
                                    _wf3["committed_hashes"].pop(_nid, None)
                                    _wf3["dirty_flags"][_nid] = False
                                st.session_state["nav_step"] = STEPS[1]
                                st.session_state["_workflow_flash_msg"] = (
                                    f"🔄 {_w_msg} Vui lòng xác nhận lại **Tab 3. Tải Gió → Tab 4. Sơ đồ Truyền tải** rồi chạy lại **Bước 3 (Nội lực)**."
                                )
                                request_scroll_to_top()
                                try:
                                    st.rerun(scope="app")
                                except TypeError:
                                    st.rerun()
                    if _dr_plan.has_changes:
                        with st.expander(f"📋 Xem chi tiết {len(_dr_plan.changes)} cấu kiện dự kiến tăng tiết diện", expanded=False):
                            st.dataframe(
                                pd.DataFrame(
                                    [
                                        {
                                            "🤖 Loại": c.element_kind,
                                            "🤖 Tầng": c.story_name,
                                            "🤖 Ký hiệu": c.display_id,
                                            "🤖 Cũ (mm)": f"{c.old_b_mm}×{c.old_h_mm}",
                                            "🤖 Đề xuất (mm)": f"{c.new_b_mm}×{c.new_h_mm}",
                                            "🤖 Lý do": c.reason,
                                        }
                                        for c in _dr_plan.changes
                                    ]
                                ),
                                width="stretch",
                                hide_index=True,
                            )
            dc1, dc2 = st.columns(2)
            for _col, _dir_lbl, _d_list, _f_top, _ok_dir in (
                (dc1, "Phương X (Gió hông / Khung ngang)", _dx_list, full_res.max_drift_x_mm, getattr(full_res, "drift_x_ok", True)),
                (dc2, "Phương Y (Gió mặt tiền / Khung dọc)", _dy_list, full_res.max_drift_y_mm, getattr(full_res, "drift_y_ok", True)),
            ):
                with _col:
                    _top_inv = int(round((info.total_height_m * 1000.0) / _f_top)) if _f_top > 1e-4 else 99999
                    _st_txt = "✅ ĐẠT" if _ok_dir else "❌ KHÔNG ĐẠT"
                    st.markdown(
                        f"**{_dir_lbl}** — Đỉnh: **`{_f_top:.2f} mm`** "
                        f"(`H/{_top_inv}` ≤ `H/500 = {full_res.drift_limit_mm:.1f} mm`) → **{_st_txt}**"
                    )
                    if _d_list:
                        df_dr = pd.DataFrame(
                            [
                                {
                                    "🤖 Tầng": d.story_name,
                                    "🤖 Cao độ (m)": d.elevation_m,
                                    "🤖 uₓ đỉnh (mm)": d.ux_top_mm,
                                    "🤖 Δuᵢ tầng (mm)": d.delta_ux_mm,
                                    "🤖 Tỷ số hᵢ/Δuᵢ": f"h/{int(d.drift_ratio_inv)}" if d.drift_ratio_inv < 90000 else "≈ 0",
                                    "🤖 [hᵢ/300] (mm)": d.limit_mm,
                                    "🤖 Kết luận": "✅ Đạt" if d.ok else "❌ Vượt",
                                }
                                for d in _d_list
                            ]
                        )
                        st.dataframe(df_dr, width="stretch", hide_index=True)

            if _dx_list and _dy_list:
                import plotly.graph_objects as _go_dr
                _x_max_dr = max(
                    full_res.drift_limit_mm * 1.25,
                    max((d.ux_top_mm for d in _dx_list), default=0.0) * 1.12,
                    max((d.ux_top_mm for d in _dy_list), default=0.0) * 1.12,
                )
                fig_dr = _go_dr.Figure()
                fig_dr.add_vrect(
                    x0=0.0,
                    x1=full_res.drift_limit_mm,
                    fillcolor="rgba(34, 197, 94, 0.08)",
                    line_width=0,
                    annotation_text="Vùng ĐẠT (u ≤ H/500)",
                    annotation_position="bottom left",
                    annotation_font=dict(size=10, color="#22C55E"),
                )
                fig_dr.add_vrect(
                    x0=full_res.drift_limit_mm,
                    x1=_x_max_dr,
                    fillcolor="rgba(239, 68, 68, 0.08)",
                    line_width=0,
                    annotation_text="Vùng VƯỢT GIỚI HẠN",
                    annotation_position="bottom right",
                    annotation_font=dict(size=10, color="#EF4444"),
                )
                fig_dr.add_trace(
                    _go_dr.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in _dx_list],
                        y=[0.0] + [d.elevation_m for d in _dx_list],
                        mode="lines+markers+text",
                        name="Phương X — Gió thổi hông nhà (Khung ngang)",
                        line=dict(color="#38BDF8", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in _dx_list],
                        textposition="top right",
                        textfont=dict(size=10, color="#38BDF8"),
                    )
                )
                fig_dr.add_trace(
                    _go_dr.Scatter(
                        x=[0.0] + [d.ux_top_mm for d in _dy_list],
                        y=[0.0] + [d.elevation_m for d in _dy_list],
                        mode="lines+markers+text",
                        name="Phương Y — Gió thổi mặt tiền (Khung dọc)",
                        line=dict(color="#F59E0B", width=2.8),
                        marker=dict(size=8),
                        text=[""] + [f"{d.ux_top_mm:.1f}" for d in _dy_list],
                        textposition="middle left",
                        textfont=dict(size=10, color="#F59E0B"),
                    )
                )
                fig_dr.add_vline(
                    x=full_res.drift_limit_mm,
                    line_dash="dash",
                    line_color="#EF4444",
                    line_width=2.0,
                    annotation_text=f"Giới hạn [u] = H/500 = {full_res.drift_limit_mm:.1f} mm",
                    annotation_position="top left",
                )
                fig_dr.update_layout(
                    title="Biểu đồ Kiểm tra Độ võng / Chuyển vị ngang đỉnh nhà theo chiều cao (Tổ hợp Gió tiêu chuẩn SLS-WIND)",
                    xaxis_title="Chuyển vị ngang tích lũy uₓ (mm) — Càng nhỏ càng cứng",
                    yaxis_title="Cao độ tầng z (m)",
                    xaxis=dict(range=[0.0, _x_max_dr]),
                    height=340,
                    margin=dict(l=50, r=25, t=48, b=40),
                    legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0),
                )
                st.plotly_chart(fig_dr, width="stretch", key=f"p3_drift_curve_{ver}", config=_PLOTLY_CFG)

                with st.expander("📖 Thuyết minh cơ sở tiêu chuẩn & cách đọc biểu đồ Chuyển vị ngang (SLS-WIND)", expanded=False):
                    st.markdown(
                        f"""
**1. Ý nghĩa biểu đồ:** Biểu đồ mô tả độ nghiêng ngang tích lũy $u_x(z)$ của khung nhà dưới tác dụng của **tải trọng Gió tiêu chuẩn (TTGH Sử dụng — `SLS-WIND`)** từ chân công trình ($z = 0$) lên đỉnh mái ($H = {info.total_height_m:.2f}\\text{{ m}}$). Đường màu xanh là **Phương X (gió thổi vào mặt hông)**, đường màu cam là **Phương Y (gió thổi vào mặt tiền)**; đường đứt nét đỏ là ngưỡng cho phép $[u] = H/500 = {full_res.drift_limit_mm:.1f}\\text{{ mm}}$.

**2. Căn cứ tiêu chuẩn áp dụng:**
- **TCVN 2737:2023 (Mục 10 & Phụ lục E / Bảng E.1):** Xác định tải trọng gió tiêu chuẩn $W_k = W_{{3s,10}} \\cdot k(z_e) \\cdot c \\cdot G_f$ và giới hạn chuyển vị ngang đỉnh công trình khung BTCT không gây nứt tường xây ngăn chia:
  - Chuyển vị ngang đỉnh toàn nhà: $u_{{\\max}} \\le [u] = \\frac{{H}}{{500}} = \\frac{{{info.total_height_m * 1000:.0f}}}{{500}} = {full_res.drift_limit_mm:.1f}\\text{{ mm}}$.
  - Độ lệch tầng tương đối (inter-story drift): $\\Delta u_i = u_i - u_{{i-1}} \\le \\frac{{h_i}}{{300}}$.
- **TCVN 5574:2018:** Độ cứng uốn $E_b I$ của cột/dầm khung trong phân tích chuyển vị ngang đàn hồi tuyến tính.

**3. Lưu ý thực tế cho nhà phố:** Nếu Phương X (gió hông) vượt ngưỡng do bề rộng nhà nhỏ (1 nhịp khung), hãy kiểm tra **mức độ che chắn hông nhà** ở Bước 2 (nhà phố xây chen 2 bên được giảm tải gió hông) hoặc tăng chiều cao tiết diện cột theo phương X / bấm nút *Tự động tăng tiết diện* ở trên.
                        """
                    )

    tab_labels = [
        "📈 Biểu đồ Khung & Bao M-Q-N",
        "📊 Bao Toàn bộ Dầm (DC + DD + DP)",
        "📊 Bao Toàn bộ Cột (2 phương)",
        "⬇️ Phản lực Móng toàn mặt bằng",
        "🔍 Kiểm chứng FEM 6 lớp (Audit)",
        "📝 Thuyết minh Phân tích Chi tiết",
    ]
    active_tab = render_lazy_tab_bar(tab_labels, key=f"nhapho_p3_nav_{ver}")

    # --- TAB 1: BIỂU ĐỒ KHUNG & BAO M-Q-N ---
    if active_tab == tab_labels[0]:
        from utils.perf_cache import cached_plotly_figure

        st.caption(f"Đang hiển thị biểu đồ của: **{sel_frame_key}**")
        diag_chart_box = st.container()
        d1, d2 = st.columns([1.3, 1.5])
        with d1:
            combo_opts = [f"BAO NỘI LỰC ({len(bundle.combo_solutions)} Tổ hợp ULS)"] + list(bundle.combo_solutions.keys())
            diag_state_key = f"p3_diag_combo_{ver}"
            if st.session_state.get(diag_state_key) not in combo_opts:
                st.session_state[diag_state_key] = combo_opts[0]
            sel_combo = st.selectbox(
                "✍️ Chọn chế độ hiển thị:",
                combo_opts,
                format_func=_format_combo_option,
                key=diag_state_key, help="Chọn xem Biểu đồ Bao nội lực toàn bộ tổ hợp TTGH1 hoặc soi riêng từng tổ hợp đơn lẻ (ULS-1..7, SLS-1..3)."
            )
        with d2:
            sel_type = st.radio(
                "✍️ Loại biểu đồ:",
                ["M", "V", "N"],
                horizontal=True,
                format_func=lambda x: {"M": "Mô men uốn (M)", "V": "Lực cắt (Q)", "N": "Lực dọc (N)"}[x],
                key=f"p3_diag_type_{ver}", help="Chọn thành phần nội lực hiển thị trên khung: Mô-men uốn (M), Lực cắt (Q), Lực dọc (N) hoặc Biến dạng khung."
            )
        _b_fp = {
            "fkey": sel_frame_key,
            "nn": len(bundle.nodes),
            "nm": len(bundle.members),
            "nc": len(bundle.combo_solutions),
            "chk": round(
                sum(abs(float(getattr(b, "M_mid_pos_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_left_neg_kNm", 0.0) or 0.0)) + abs(float(getattr(b, "M_right_neg_kNm", 0.0) or 0.0)) for b in bundle.beam_envelopes),
                3,
            ),
        }
        if sel_combo.startswith("BAO"):
            fig = cached_plotly_figure(
                "p3_frame_env",
                {**_b_fp, "t": sel_type},
                lambda: plot_frame_envelope_diagram(bundle, sel_type),
            )
        else:
            fig = cached_plotly_figure(
                "p3_frame_combo",
                {**_b_fp, "c": sel_combo, "t": sel_type},
                lambda: plot_frame_diagram(bundle.nodes, bundle.members, bundle.combo_solutions[sel_combo], sel_type),
            )
        with diag_chart_box:
            st.plotly_chart(fig, width="stretch", key=f"p3_frame_diag_{ver}", config=_PLOTLY_CFG)

        st.subheader(f"Biểu đồ Đường bao Mô men & Lực cắt Dầm — {sel_frame_key}")
        story_names = list(dict.fromkeys(b.story_name for b in bundle.beam_envelopes))
        if story_names:
            benv_box = st.container()
            sel_story = st.selectbox("✍️ Chọn tầng hiển thị biểu đồ bao dầm:", story_names, key=f"p3_benv_story_{ver}", help="Chọn tầng cụ thể để phóng to biểu đồ bao mô-men và lực cắt dọc theo tuyến dầm liên tục.")
            fig_benv = cached_plotly_figure(
                "p3_beam_env",
                {**_b_fp, "st": sel_story},
                lambda: plot_beam_envelope_chart(bundle, sel_story),
            )
            with benv_box:
                st.plotly_chart(
                    fig_benv,
                    width="stretch",
                    key=f"p3_benv_chart_{ver}",
                    config=_PLOTLY_CFG,
                )


    # --- TAB 2: BAO TOÀN BỘ DẦM ---
    elif active_tab == tab_labels[1]:
        st.subheader("Bảng Nội lực Bao TOÀN BỘ Dầm công trình (Đồng bộ 100% ký hiệu từ Tab 1)")
        f1, f2 = st.columns(2)
        with f1:
            filter_btype = st.multiselect(
                "✍️ Lọc theo loại dầm:",
                ["Dầm chính", "Dầm dọc", "Dầm phụ"],
                default=["Dầm chính", "Dầm dọc", "Dầm phụ"],
                key=f"p3_bm_flt_tp_{ver}", help="Lọc bảng hiển thị theo loại dầm (Dầm chính, Dầm dọc, Dầm phụ, Đà kiềng)."
            )
        with f2:
            all_st_names = [s.name for s in info.stories]
            filter_story = st.multiselect(
                "✍️ Lọc theo tầng:",
                all_st_names,
                default=all_st_names,
                key=f"p3_bm_flt_st_{ver}", help="Lọc bảng hiển thị theo một hoặc nhiều tầng cụ thể."
            )

        filtered_beams = [
            b
            for b in full_res.all_beam_envelopes
            if b.beam_type in filter_btype and b.story_name in filter_story
        ]
        df_b = pd.DataFrame(
            [
                {
                    "🤖 Ký hiệu (Tab 1)": b.member_id,
                    "🤖 Loại dầm": b.beam_type,
                    "🤖 Vị trí / Trục": b.axis_label,
                    "🤖 Tầng": b.story_name,
                    "🤖 Nhịp (m)": b.span_m,
                    "🤖 Tiết diện": f"{b.b_mm}×{b.h_mm}",
                    "🤖 M⁻ trái (kNm)": b.M_left_neg_kNm,
                    "🤖 M⁺ nhịp (kNm)": b.M_mid_pos_kNm,
                    "🤖 M⁻ phải (kNm)": b.M_right_neg_kNm,
                    "🤖 V_max (kN)": b.V_max_kN,
                    "🤖 Tổ hợp nguy hiểm": b.governing_combo,
                }
                for b in filtered_beams
            ]
        )
        st.dataframe(df_b, width="stretch", hide_index=True)

        tie_envs = getattr(full_res, "all_tie_beam_envelopes", []) or []
        if tie_envs:
            st.subheader("🧱 Bảng Nội lực Bao Hệ Đà kiềng tại cốt ±0.00 (DK-...)")
            df_dk = pd.DataFrame(
                [
                    {
                        "🤖 Ký hiệu đà kiềng": b.member_id,
                        "🤖 Trục": b.axis_label,
                        "🤖 Nhịp L (m)": b.span_m,
                        "🤖 Tiết diện (b×h)": f"{b.b_mm}×{b.h_mm}",
                        "🤖 M_trái (-) kNm": b.M_left_neg_kNm,
                        "🤖 M_nhịp (+) kNm": b.M_mid_pos_kNm,
                        "🤖 M_phải (-) kNm": b.M_right_neg_kNm,
                        "🤖 V_max (kN)": b.V_max_kN,
                        "🤖 Tổ hợp chi phối": b.governing_combo,
                    }
                    for b in tie_envs
                ]
            )
            st.dataframe(df_dk, width="stretch", hide_index=True)

    # --- TAB 3: BAO TOÀN BỘ CỘT ---
    elif active_tab == tab_labels[2]:
        st.subheader(f"Biểu đồ Bao Cột của {sel_frame_key}")
        st.plotly_chart(
            plot_column_envelope_chart(bundle),
            width="stretch",
            key=f"p3_col_env_chart_{ver}",
            config=_PLOTLY_CFG,
        )

        st.subheader("Bảng Nội lực Bao TOÀN BỘ Cột công trình (Đồng bộ tiết diện từng tầng & 2 phương X–Y)")
        all_st_names = [s.name for s in info.stories]
        sel_col_stories = st.multiselect(
            "✍️ Lọc cột theo tầng:",
            all_st_names,
            default=all_st_names,
            key=f"p3_col_flt_st_{ver}", help="Lọc danh sách cột hiển thị theo từng tầng công trình."
        )
        df_c = pd.DataFrame(
            [
                {
                    "🤖 Ký hiệu cột": c.member_id,
                    "🤖 Trục": c.axis_label,
                    "🤖 Tầng": c.story_name,
                    "🤖 Cao H (m)": c.height_m,
                    "🤖 Tiết diện (b×h)": f"{c.b_mm}×{c.h_mm}",
                    "🤖 N_max (kN)": c.N_max_kN,
                    "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                    "🤖 My_max (kNm)": c.My_max_kNm,
                    "🤖 M_max (kNm)": c.M_max_kNm,
                    "🤖 V_max (kN)": c.V_max_kN,
                    "🤖 Tổ hợp chi phối": c.governing_combo,
                }
                for c in full_res.all_column_envelopes
                if c.story_name in sel_col_stories
            ]
        )
        st.dataframe(df_c, width="stretch", hide_index=True)

        _sub_role_p3 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "plinth_label": "Đà kiềng"}
        neck_envs = getattr(full_res, "all_neck_column_envelopes", []) or []
        if neck_envs:
            st.subheader(f"🧱 Bảng Nội lực Bao {_sub_role_p3['col_label']} ({_sub_role_p3['code_prefix']}-... — Móng → Tầng 1)")
            df_nk = pd.DataFrame(
                [
                    {
                        f"🤖 Ký hiệu {_sub_role_p3['col_label'].lower()}": c.member_id,
                        "🤖 Trục": c.axis_label,
                        f"🤖 Cao {_sub_role_p3['height_sym']} (m)": c.height_m,
                        "🤖 Tiết diện (b×h)": f"{c.b_mm}×{c.h_mm}",
                        "🤖 N_max (kN)": c.N_max_kN,
                        "🤖 Mx_max (kNm)": c.Mx_max_kNm,
                        "🤖 My_max (kNm)": c.My_max_kNm,
                        "🤖 Vx_max (kN)": c.Vx_max_kN,
                        "🤖 Vy_max (kN)": c.Vy_max_kN,
                        "🤖 Tổ hợp chi phối": c.governing_combo,
                    }
                    for c in neck_envs
                ]
            )
            st.dataframe(df_nk, width="stretch", hide_index=True)

    # --- TAB 4: PHẢN LỰC MÓNG ---
    elif active_tab == tab_labels[3]:
        st.subheader("Phản lực Bao tại Chân cột toàn mặt bằng (TTGH1 ULS & TTGH2 SLS — 2 phương X–Y)")
        _nk_h = float(getattr(full_res, "foundation_neck_height_m", 0.0) or 0.0)
        if _nk_h > 1e-4:
            st.caption(
                f"📌 Phản lực lấy tại ngàm mặt đài/đế móng (cao độ **-{_nk_h:.2f} m**), "
                f"đã tính đủ đốt cột **{(info.get_sub_column_role_labels()['col_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Cổ móng')}**, hệ **{(info.get_sub_column_role_labels()['plinth_label'] if hasattr(info, 'get_sub_column_role_labels') else 'Đà kiềng')}** tại cốt ±0.00 và bảo toàn cân bằng tải 4 cấp."
            )
        df_r = pd.DataFrame(
            [
                {
                    "🤖 Trục chân cột": r.axis_label,
                    "🤖 N_tc SLS (kN)": r.N_std_kN,
                    "🤖 N_max ULS (kN)": r.N_max_kN,
                    "🤖 Mx_max (kNm)": r.Mx_max_kNm,
                    "🤖 My_max (kNm)": r.My_max_kNm,
                    "🤖 Hx_max (kN)": r.Hx_max_kN,
                    "🤖 Hy_max (kN)": r.Hy_max_kN,
                    "🤖 Tổ hợp chi phối": r.governing_combo,
                }
                for r in full_res.all_support_envelopes
            ]
        )
        st.dataframe(df_r, width="stretch", hide_index=True)

    # --- TAB 5: KIỂM CHỨNG FEM 6 LỚP (AUDIT) ---
    elif active_tab == tab_labels[4]:
        audit_combo = st.selectbox(
            "✍️ Chọn tổ hợp kiểm chứng sâu (Lớp 3, Lớp 4, Lớp 5a):",
            list(bundle.combo_solutions.keys()),
            format_func=_format_combo_option,
            key=f"p3_audit_combo_{ver}", help="Chọn tổ hợp tải trọng dùng kiểm tra cân bằng nút (Lớp 3), tĩnh học từng nhịp dầm (Lớp 4) và tổng lực dọc cột theo tầng (Lớp 5a)."
        )
        wind_combo = pick_wind_audit_combo(bundle)

        eq_checks = verify_global_equilibrium_all_combos(bundle)
        joint_checks = verify_joint_equilibrium(bundle, audit_combo)
        b_checks = verify_beam_statics(bundle, audit_combo)
        st_checks = verify_story_axial_equilibrium(bundle, audit_combo)
        sh_checks = verify_story_shear_equilibrium(bundle, wind_combo)

        a1, a2, a3, a4, a5, a6 = st.columns(6)
        a1.metric(
            "🤖 Lớp 1: Benchmark",
            f"{sum(1 for c in bench_checks if c.ok)}/{len(bench_checks)} ĐẠT",
            f"Max err {max(c.rel_err_pct for c in bench_checks):.3f}%",
        )
        a2.metric(
            "🤖 Lớp 2: Tổng thể",
            f"{sum(1 for c in eq_checks if c.ok)}/{len(eq_checks)} ĐẠT",
            "ΣFx=0, ΣFy=0, ΣMo=0",
        )
        a3.metric(
            "🤖 Lớp 3: Nút khung",
            f"{sum(1 for j in joint_checks if j.ok)}/{len(joint_checks)} ĐẠT",
            f"Max |ΔM|={max((abs(j.err_Mz_kNm) for j in joint_checks), default=0.0):.4f}",
        )
        a4.metric(
            "🤖 Lớp 4: Tĩnh học dầm",
            f"{sum(1 for b in b_checks if b.ok)}/{len(b_checks)} KHỚP",
            "M₀=wL²/8, ΔV=wL",
        )
        a5.metric(
            "🤖 Lớp 5: Mặt cắt tầng",
            "ĐẠT" if (all(s.ok for s in st_checks) and all(s.ok for s in sh_checks)) else "LỆCH",
            f"ΣN & ΣV gió ({wind_combo})",
        )
        a6.metric(
            "🤖 Lớp 6: Tab 2 ↔ FEM",
            "KHỚP" if sync_lt_ok else "LỆCH",
            f"Δ = {full_res.lt_vs_fem_diff_pct:.2f}% (≤ 1%)",
        )

        st.divider()
        st.subheader("Lớp 1. Bộ 5 Bài toán Chuẩn Giải tích (Chứng minh nhân giải `solve_frame_2d` khớp nghiệm đóng)")
        st.caption(
            "Chạy trực tiếp nhân giải FEM 2D trên 5 bài toán Sức bền vật liệu & Cơ học kết cấu kinh điển "
            "(Dầm 2 đầu ngàm, Công-xôn, Dầm liên tục 2 nhịp Clapeyron, Khung cổng Kleinlogel tải đứng & tải ngang)."
        )
        df_bench = pd.DataFrame(
            [
                {
                    "🤖 Mã": c.code,
                    "🤖 Bài toán chuẩn": c.case_name,
                    "🤖 Đại lượng đối chiếu": c.metric_name,
                    "🤖 Công thức giải tích": c.formula_ref,
                    "🤖 Lý thuyết": c.theory_val,
                    "🤖 FEM 2D": c.fem_val,
                    "🤖 ĐVT": c.unit,
                    "🤖 Sai số (%)": c.rel_err_pct,
                    "🤖 KL": "✅ ĐẠT" if c.ok else "❌ LỆCH",
                }
                for c in bench_checks
            ]
        )
        st.dataframe(df_bench, width="stretch", hide_index=True)

        st.subheader(f"Lớp 2. Cân bằng Tĩnh học Tổng thể — {sel_frame_key} ({len(eq_checks)} Tổ hợp TTGH1)")
        df_eq = pd.DataFrame(
            [
                {
                    "🤖 Tổ hợp": c.combo_code,
                    "🤖 ΣFx tải (kN)": c.applied_Fx_kN,
                    "🤖 ΣRx gối (kN)": c.reaction_Rx_kN,
                    "🤖 Sai số ΔFx": c.err_Fx_kN,
                    "🤖 ΣFy xuống (kN)": c.applied_Fy_down_kN,
                    "🤖 ΣRy lên (kN)": c.reaction_Ry_up_kN,
                    "🤖 Sai số ΔFy": c.err_Fy_kN,
                    "🤖 Sai số ΔMo (kNm)": c.err_MO_kNm,
                    "🤖 Kết luận": "✅ ĐẠT" if c.ok else "❌ LỖI",
                }
                for c in eq_checks
            ]
        )
        st.dataframe(df_eq, width="stretch", hide_index=True)

        st.subheader(f"Lớp 3. Cân bằng Lực & Mô men tại toàn bộ Nút khung tự do ({sel_frame_key} — {audit_combo})")
        df_jt = pd.DataFrame(
            [
                {
                    "🤖 Nút khung": j.node_label,
                    "🤖 Tọa độ (x, y)": f"({j.x_m:.2f}, {j.y_m:.2f})",
                    "🤖 Fx tải / ΣFx thanh": f"{j.ext_Fx_kN:.2f} / {j.sum_Fx_mem_kN:.2f}",
                    "🤖 ΔFx": j.err_Fx_kN,
                    "🤖 Fy tải / ΣFy thanh": f"{j.ext_Fy_kN:.2f} / {j.sum_Fy_mem_kN:.2f}",
                    "🤖 ΔFy": j.err_Fy_kN,
                    "🤖 Mz tải / ΣMz thanh": f"{j.ext_Mz_kNm:.2f} / {j.sum_Mz_mem_kNm:.2f}",
                    "🤖 ΔMz": j.err_Mz_kNm,
                    "🤖 KL": "✅ ĐẠT" if j.ok else "❌ LỖI",
                }
                for j in joint_checks
            ]
        )
        st.dataframe(df_jt, width="stretch", hide_index=True)

        st.subheader(f"Lớp 4. Kiểm chứng Giải tích từng nhịp Dầm ({sel_frame_key} — {audit_combo}) & Phân rã Tải trọng")
        df_bc = pd.DataFrame(
            [
                {
                    "🤖 Dầm": b.beam_id,
                    "🤖 Tầng": b.story_name,
                    "🤖 L (m)": b.L_m,
                    "🤖 w (kN/m)": b.w_kN_m,
                    "🤖 M_trái / M_giữa / M_phải": f"{b.M_i_kNm} / {b.M_mid_kNm} / {b.M_j_kNm}",
                    "🤖 M₀ FEM": b.M0_fem_kNm,
                    "🤖 wL²/8": b.M0_theory_kNm,
                    "🤖 ΔM": b.err_M_kNm,
                    "🤖 ΔV / wL": f"{b.dV_fem_kN} / {b.dV_theory_kN}",
                    "🤖 KL": "✅ KHỚP" if b.ok else "❌ LỆCH",
                }
                for b in b_checks
            ]
        )
        st.dataframe(df_bc, width="stretch", hide_index=True)

        combined_loads = list(bundle.beam_load_details) + list(full_res.secondary_beam_loads)
        if combined_loads:
            with st.expander("📋 Truy xuất chi tiết Phân rã Tải trọng từng nhịp Dầm (+ Dầm phụ DP)", expanded=False):
                df_ld = pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu dầm": d["beam_id"],
                            "🤖 Loại": d.get("beam_type", "Dầm chính"),
                            "🤖 Tầng": d["story_name"],
                            "🤖 Tiết diện": d.get("section", ""),
                            "🤖 L (m)": d["span_m"],
                            "🤖 Bản thân (kN/m)": d["g_self_kN_m"],
                            "🤖 Tường (kN/m)": d["g_wall_kN_m"],
                            "🤖 Mô tả tường": d["wall_desc"],
                            "🤖 TT sàn+Thang+BC+DP (kN/m)": d["g_slab_kN_m"],
                            "🤖 HT sàn (kN/m)": d["q_total_HT_kN_m"],
                            "🤖 Tổng ULS-1 (kN/m)": d["q_ULS1_kN_m"],
                        }
                        for d in combined_loads
                    ]
                )
                st.dataframe(df_ld, width="stretch", hide_index=True)

        c5a, c5b = st.columns(2)
        with c5a:
            st.subheader(f"Lớp 5a. Cân bằng Lực dọc Cột theo Tầng ({audit_combo})")
            df_sc = pd.DataFrame(
                [
                    {
                        "🤖 Tầng": s.story_name,
                        "🤖 Cao độ (m)": f"+{s.elevation_top_m:.2f}",
                        "🤖 ΣP từ tầng lên mái (kN)": s.sum_load_above_kN,
                        "🤖 ΣN cột (kN)": s.sum_col_N_kN,
                        "🤖 ΔN (kN)": s.err_N_kN,
                        "🤖 KL": "✅ KHỚP" if s.ok else "❌ LỆCH",
                    }
                    for s in st_checks
                ]
            )
            st.dataframe(df_sc, width="stretch", hide_index=True)

        with c5b:
            st.subheader(f"Lớp 5b. Cân bằng Lực cắt Gió theo Tầng ({wind_combo})")
            df_sh = pd.DataFrame(
                [
                    {
                        "🤖 Tầng": s.story_name,
                        "🤖 Cao độ (m)": f"+{s.elevation_top_m:.2f}",
                        "🤖 ΣF gió trên tầng (kN)": s.sum_wind_above_kN,
                        "🤖 ΣV cột (kN)": s.sum_col_V_kN,
                        "🤖 ΔV (kN)": s.err_V_kN,
                        "🤖 KL": "✅ KHỚP" if s.ok else "❌ LỆCH",
                    }
                    for s in sh_checks
                ]
            )
            st.dataframe(df_sh, width="stretch", hide_index=True)

        st.subheader("Lớp 6. Đối chiếu chéo Toàn công trình (Tab 2 Truyền tải 4 cấp ↔ Tab 3 FEM Khung X & Khung Y)")
        df_cross = pd.DataFrame(
            [
                {
                    "🤖 Nguồn kiểm soát": "Tab 2 — Tổng tải đứng toàn nhà (4 cấp, ULS)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_lt_base_N_des_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": 0.0,
                    "🤖 Sai số (%)": 0.0,
                    "🤖 Kết luận": "📌 MỐC CHUẨN",
                },
                {
                    "🤖 Nguồn kiểm soát": f"Tab 3 — Tổng phản lực FEM {cnt['n_frames_x']} khung ngang X (ULS-1)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_fem_base_N_uls1_x_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": round(full_res.total_fem_base_N_uls1_x_kN - full_res.total_lt_base_N_des_kN, 2),
                    "🤖 Sai số (%)": round(
                        abs(full_res.total_fem_base_N_uls1_x_kN - full_res.total_lt_base_N_des_kN)
                        / max(full_res.total_lt_base_N_des_kN, 1e-6)
                        * 100.0,
                        3,
                    ),
                    "🤖 Kết luận": "✅ KHỚP" if sync_lt_ok else "❌ LỆCH",
                },
                {
                    "🤖 Nguồn kiểm soát": f"Tab 3 — Tổng phản lực FEM {cnt['n_frames_y']} khung dọc Y (ULS-1)",
                    "🤖 Tổng phản lực đứng (kN)": full_res.total_fem_base_N_uls1_y_kN,
                    "🤖 Chênh lệch so với Tab 2 (kN)": round(full_res.total_fem_base_N_uls1_y_kN - full_res.total_lt_base_N_des_kN, 2),
                    "🤖 Sai số (%)": round(
                        abs(full_res.total_fem_base_N_uls1_y_kN - full_res.total_lt_base_N_des_kN)
                        / max(full_res.total_lt_base_N_des_kN, 1e-6)
                        * 100.0,
                        3,
                    ),
                    "🤖 Kết luận": "✅ KHỚP" if sync_lt_ok else "❌ LỆCH",
                },
            ]
        )
        st.dataframe(df_cross, width="stretch", hide_index=True)

    # --- TAB 6: THUYẾT MINH PHÂN TÍCH CHI TIẾT (CHUẨN THẨM TRA) ---
    else:
        st.subheader(f"Thuyết minh Phân tích Nội lực chuẩn Thẩm tra — {sel_frame_key}")
        st.caption(
            "Cho phép đơn vị thẩm tra chọn bất kỳ Tổ hợp, Dầm hoặc Cột nào để xem phép thay số tính tay chi tiết từ chuyển vị nút "
            "(ux, uy, θz) ra đúng nội lực (N, V, M), kèm bảng đầy đủ nút – phần tử và tải file Word (.docx) gửi thẩm tra."
        )

        combo_list = list(bundle.combo_solutions.keys())
        beam_ids = [m.id for m in bundle.members if m.member_type == "beam"]
        col_ids = [m.id for m in bundle.members if m.member_type == "column"]
        wind_c_def = pick_wind_audit_combo(bundle)

        m_c1, m_c2, m_c3, m_c4 = st.columns([1.0, 1.1, 1.1, 1.1], gap="small")
        with m_c1:
            memo_combo = st.selectbox(
                "✍️ Tổ hợp kiểm tra chính (Dầm & Nút):",
                combo_list,
                index=combo_list.index("ULS-1") if "ULS-1" in combo_list else 0,
                key=f"p3_memo_combo_{ver}", help="Chọn tổ hợp tải trọng (khuyến nghị ULS-1) để xuất phép thay số tính tay chi tiết cho dầm và cân bằng nút trong thuyết minh thẩm tra."
            )
        with m_c2:
            sel_beam_hc = (
                st.selectbox("✍️ Chọn Dầm thay số tính tay:", beam_ids, key=f"p3_memo_bm_{ver}", help="Chọn nhịp dầm cụ thể để trình bày chi tiết phép tính tay từ chuyển vị nút (ux, uy, θz) ra đúng mô-men M và lực cắt V.")
                if beam_ids
                else None
            )
        with m_c3:
            sel_col_hc = (
                st.selectbox("✍️ Chọn Cột thay số tính tay:", col_ids, key=f"p3_memo_col_{ver}", help="Chọn đoạn cột cụ thể để kiểm chứng tính tay lực dọc N, mô-men M và lực cắt V từ chuyển vị 2 đầu cột.")
                if col_ids
                else None
            )
        with m_c4:
            col_combo_hc = st.selectbox(
                "✍️ Tổ hợp kiểm tra Cột (nên chọn có gió):",
                combo_list,
                index=combo_list.index(wind_c_def) if wind_c_def in combo_list else 0,
                key=f"p3_memo_col_c_{ver}", help="Chọn tổ hợp kiểm chứng tính tay cho cột (nên chọn tổ hợp có gió như ULS-4/ULS-2 để thấy rõ mô-men uốn & lực cắt)."
            )

        audit_docx_bytes = export_analysis_audit_word_bytes(
            info=info,
            bundle=bundle,
            full_building=full_res,
            combo_code=memo_combo,
            beam_id=sel_beam_hc,
            col_id=sel_col_hc,
            col_combo_code=col_combo_hc,
        )
        st.download_button(
            label=f"⬇️ Tải riêng Hồ sơ Thuyết minh & Kiểm chứng Nội lực chuẩn Thẩm tra — {sel_frame_key} (.docx)",
            data=audit_docx_bytes,
            file_name=f"ThuyetMinh_NoiLuc_ThamTra_{memo_combo}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            width="stretch",
            type="primary",
            key=f"p3_dl_audit_docx_{ver}",
        )

        with st.expander("📐 Bảng 1 — Tóm tắt Đặc trưng Độ cứng tiết diện đưa vào ma trận [K]", expanded=True):
            st.dataframe(_build_stiffness_summary_df(bundle), width="stretch", hide_index=True)

        with st.expander(f"📋 Bảng 2 — Minh bạch toàn bộ Nút, Tải nút, Chuyển vị giải ra (ux, uy, θz) & Phản lực gối ({memo_combo})", expanded=False):
            st.dataframe(pd.DataFrame(build_nodes_audit_rows(bundle, memo_combo)), width="stretch", hide_index=True)

        with st.expander(f"📋 Bảng 3 — Minh bạch toàn bộ Phần tử Dầm–Cột, Độ cứng A/I/EA/EI, Tải w, Lực ngàm & Nội lực ({memo_combo})", expanded=False):
            st.dataframe(pd.DataFrame(build_members_audit_rows(bundle, memo_combo)), width="stretch", hide_index=True)

        j_hc = build_joint_hand_check(bundle, memo_combo)
        if j_hc.get("rows"):
            with st.expander(f"⚖️ Bảng 4 — Chi tiết tổng hợp lực & mô men tại Nút khung `{j_hc['node_label']}` ({memo_combo})", expanded=False):
                st.dataframe(pd.DataFrame(j_hc["rows"]), width="stretch", hide_index=True)

        st.divider()
        st.markdown(
            build_frame_calc_memo(
                info,
                bundle,
                full_building=full_res,
                combo_code=memo_combo,
                beam_id=sel_beam_hc,
                col_id=sel_col_hc,
                col_combo_code=col_combo_hc,
            )
        )


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.get("project_version", 0)
    info.ensure_story_layouts()
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    col_summary = _summarize_column_sections_by_story(info)

    active_mode = str(getattr(info, "analysis_mode", "2D") or "2D").upper()
    if active_mode not in ("2D", "3D"):
        active_mode = "2D"
        info.analysis_mode = "2D"

    cur_sig = _compute_structural_model_sig(info, layers)
    base_sig = _compute_base_structural_sig(info, layers)

    inject_workflow_css()
    st.header("3. Tổ hợp & Phân tích Nội lực Toàn công trình (Khung phẳng 2D • Khung không gian 3D • So sánh)")
    render_input_auto_legend()
    sw_tag = (
        f" | Cầu thang: Ô ({info.stairwell.bay_ix},{info.stairwell.bay_iy}) phương {info.stairwell.span_direction}"
        if info.stairwell.enabled
        else ""
    )
    psi_tag = " | Giảm HT ψ_n: Bật" if info.use_live_load_reduction else ""
    _sub_p3 = resolve_substructure_for_project(info)
    _sr_p3_hdr = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"height_sym": "H_cổ", "is_basement": False, "height_m": _sub_p3.neck_column_height_m}
    _sub_h_p3 = _sr_p3_hdr["height_m"] if _sr_p3_hdr.get("is_basement") else _sub_p3.neck_column_height_m
    _sub_tag = f" | Phần ngầm: {_sr_p3_hdr['height_sym']}={_sub_h_p3:.2f}m ({len(_sub_p3.active_tie_beams)} GM + {len(_sub_p3.active_plinth_beams)} ĐK)"
    st.caption(
        f"Công trình: **{info.project_name}** | Bê tông **{info.materials.concrete_grade}** | "
        f"{info.num_stories} tầng (H = {info.total_height_m} m) | "
        f"Gió Gf = **{info.wind_gf:.2f}**, chắn mái **{info.parapet_height_m:.1f}m** | "
        f"Cột theo tầng: **{col_summary}**{sw_tag}{psi_tag}{_sub_tag}"
    )

    with st.container(border=True):
        opt1, opt2, opt3 = st.columns([1.15, 1.10, 1.15])
        with opt1:
            use_wall_layout = st.checkbox(
                "✍️ Đồng bộ tải tường, ô sàn & thang từ Bước 2",
                value=True,
                key=f"p3_use_wall_{ver}",
                help="Bật để đưa đầy đủ tải tường xây, ô sàn, ban công và cầu thang từ Bước 2 vào bộ giải FEM 2D & 3D (khuyến nghị luôn bật).",
            )
        with opt2:
            include_wind = st.checkbox(
                "✍️ Kể đến tải trọng Gió (TCVN 2737:2023)",
                value=True,
                key=f"p3_inc_wind_{ver}",
                help="Bật để giải đầy đủ các tổ hợp gió TCVN 2737:2023 (ULS-2..7 và kiểm tra chuyển vị SLS H/500, h_i/300).",
            )
        with opt3:
            _eq_default_on = bool(getattr(getattr(info, "seismic", None), "enabled", False))
            include_seismic = st.checkbox(
                "✍️ Kể đến tải trọng Động đất (TCVN 9386:2012)",
                value=_eq_default_on,
                key=f"p3_inc_seismic_{ver}",
                help="Bật để chạy đồng bộ tổ hợp đặc biệt Động đất TCVN 9386:2012 cho cả Khung 2D (EQ-1/2) và Khung 3D (Modal Eigenvalue + 8 tổ hợp ±1.0Ex ±0.3Ey + xoắn ngẫu nhiên + kiểm tra d_r·ν & P-Δ).",
            )
            if getattr(info, "seismic", None) is not None:
                info.seismic.enabled = bool(include_seismic)
        st.caption(
            "🤖 Tiết diện dầm/cột/sàn & cầu thang lấy từ **Bước 1**; "
            "Preset hoàn thiện, tường, tải đặc biệt, Gió (TCVN 2737) & Động đất (TCVN 9386) đồng bộ 100% từ **Bước 2**."
        )
        with st.expander(
            "📖 Hướng dẫn khi nào cần bật Động đất (TCVN 9386:2012) • Ảnh hưởng nội lực/thép & Yêu cầu cấu tạo đặc biệt DCM",
            expanded=False,
        ):
            from core.analysis.advanced_and_seismic_guides import SEISMIC_ACTIVATION_GUIDE_MD

            st.markdown(SEISMIC_ACTIVATION_GUIDE_MD)

    from ui.components.p3_advanced_panel import render_advanced_mechanics_results_panel, render_advanced_mechanics_toggles
    _adv_tuple = render_advanced_mechanics_toggles(info, ver, include_seismic=bool(include_seismic))
    # Cập nhật lại chữ ký hình học/cấu hình sau khi người dùng thay đổi công tắc nâng cao
    cur_sig = _compute_structural_model_sig(info, layers)
    base_sig = _compute_base_structural_sig(info, layers)
    _cur_opts = (bool(include_wind), bool(use_wall_layout), bool(include_seismic), _adv_tuple)

    def _invalidate_step4_to_6_caches(_inv_list: list | None = None) -> None:
        for _stale_k in ("p4_beam_sync_sig", "p4_col_sync_sig", "p4_fnd_sync_sig"):
            if st.session_state.get(_stale_k) is not None:
                st.session_state[_stale_k] = "__STALE_AFTER_FEM__"
        st.session_state.pop("boq_sync_sig", None)
        st.session_state.pop("_p6_dl_done", None)

    _existing_active: FullBuildingAnalysis | None = st.session_state.get("building_analysis")
    if _existing_active is not None:
        _ex_mode = str(getattr(_existing_active, "analysis_mode", "2D") or "2D").upper()
        if _ex_mode == "2D" and st.session_state.get("building_analysis_2d") is None:
            st.session_state["building_analysis_2d"] = _existing_active
            if st.session_state.get("_p3_solved_sig") == cur_sig:
                st.session_state["_p3_solved_2d_sig"] = base_sig
                st.session_state["_p3_solved_2d_opts"] = st.session_state.get("_p3_solved_opts", _cur_opts)
        elif _ex_mode == "3D" and st.session_state.get("building_analysis_3d") is None:
            st.session_state["building_analysis_3d"] = _existing_active
            if st.session_state.get("_p3_solved_sig") == cur_sig:
                st.session_state["_p3_solved_3d_sig"] = (
                    base_sig,
                    bool((_existing_active.space_frame_summary or {}).get("rigid_diaphragm", True)),
                )
                st.session_state["_p3_solved_3d_opts"] = st.session_state.get("_p3_solved_opts", _cur_opts)

    def _set_active_analysis_source(mode: str, target_res: FullBuildingAnalysis) -> None:
        mode_u = "3D" if str(mode).upper() == "3D" else "2D"
        info.analysis_mode = mode_u
        new_sig = _compute_structural_model_sig(info, layers)
        st.session_state["building_analysis"] = target_res
        st.session_state["_p3_solved_sig"] = new_sig
        st.session_state["_p3_solved_opts"] = _cur_opts
        st.session_state["_p3_active_mode"] = mode_u
        st.session_state.pop("_p3_eq_cache_id", None)
        if target_res.frame_bundles:
            pv_dir = st.session_state.get(f"p3_preview_dir_{ver}", "X")
            pv_ax = st.session_state.get(f"p3_preview_axis_{ver}", "")
            default_key = f"Khung {'ngang X' if pv_dir == 'X' else 'dọc Y'} — Trục {pv_ax}"
            if default_key not in target_res.frame_bundles:
                default_key = next(iter(target_res.frame_bundles))
            st.session_state["frame_bundle"] = target_res.frame_bundles[default_key]

    def _run_solve_2d(activate_if_selected: bool = True) -> FullBuildingAnalysis:
        res2d_new = analyze_full_building(
            info=info,
            finishing_layers=layers,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            include_seismic=bool(include_seismic),
        )
        st.session_state["building_analysis_2d"] = res2d_new
        st.session_state["_p3_solved_2d_sig"] = base_sig
        st.session_state["_p3_solved_2d_opts"] = _cur_opts
        if activate_if_selected and str(getattr(info, "analysis_mode", "2D")).upper() == "2D":
            _set_active_analysis_source("2D", res2d_new)
            _invalidate_step4_to_6_caches()
        return res2d_new

    def _run_solve_3d(rigid_diaphragm: bool, activate_if_selected: bool = True) -> FullBuildingAnalysis:
        info.rigid_diaphragm_3d = bool(rigid_diaphragm)
        res2d_ref = st.session_state.get("building_analysis_2d")
        if (
            res2d_ref is None
            or st.session_state.get("_p3_solved_2d_sig") != base_sig
            or st.session_state.get("_p3_solved_2d_opts") != _cur_opts
        ):
            res2d_ref = _run_solve_2d(activate_if_selected=False)
        res3d_new = analyze_full_building_3d(
            info=info,
            finishing_layers=layers,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            rigid_diaphragm=bool(rigid_diaphragm),
            res2d_ref=res2d_ref,
            include_seismic=bool(include_seismic),
        )
        st.session_state["building_analysis_3d"] = res3d_new
        st.session_state["_p3_solved_3d_sig"] = (base_sig, bool(rigid_diaphragm))
        st.session_state["_p3_solved_3d_opts"] = _cur_opts
        if activate_if_selected and str(getattr(info, "analysis_mode", "2D")).upper() == "3D":
            _set_active_analysis_source("3D", res3d_new)
            _invalidate_step4_to_6_caches()
        return res3d_new

    if (
        st.session_state.get("building_analysis") is not None
        and st.session_state.get("_p3_solved_sig") == cur_sig
        and st.session_state.get("_p3_solved_opts") != _cur_opts
    ):
        _run_solve_2d(activate_if_selected=(active_mode == "2D"))
        if active_mode == "3D" or st.session_state.get("building_analysis_3d") is not None:
            _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=(active_mode == "3D"))
        st.session_state["_p3_flash_msg"] = (
            "🔄 Đã tự động cập nhật tổ hợp & giải lại nội lực toàn công trình "
            + ("(CÓ kể đến tải trọng Gió)." if include_wind else "(ĐÃ LOẠI BỎ tải trọng Gió khỏi toàn bộ tổ hợp & bảng tổng hợp nội lực).")
        )

    _p3_msg = st.session_state.pop("_p3_flash_msg", None)
    if _p3_msg:
        st.success(_p3_msg)

    res2d_cur: FullBuildingAnalysis | None = st.session_state.get("building_analysis_2d")
    res3d_cur: FullBuildingAnalysis | None = st.session_state.get("building_analysis_3d")
    is_2d_synced = (
        res2d_cur is not None
        and st.session_state.get("_p3_solved_2d_sig") == base_sig
        and st.session_state.get("_p3_solved_2d_opts") == _cur_opts
    )
    is_3d_synced = (
        res3d_cur is not None
        and st.session_state.get("_p3_solved_3d_sig") == (base_sig, bool(getattr(info, "rigid_diaphragm_3d", True)))
        and st.session_state.get("_p3_solved_3d_opts") == _cur_opts
    )

    main_tabs = [
        "📐 1. Khung phẳng (2D)",
        "🧊 2. Khung không gian (3D)",
        "⚖️ 3. So sánh 2D vs 3D & Khuyến nghị",
    ]
    active_main_tab = render_lazy_tab_bar(main_tabs, key=f"p3_main_mode_tab_{ver}")

    if active_main_tab == main_tabs[0]:
        with st.expander("⚙️ Sơ đồ Mặt bằng – Khung phẳng – Tải trọng & Bảng Tổ hợp (2D)", expanded=True):
            _render_p3_preview_fragment(info, ver, layers, include_wind, use_wall_layout, cur_sig, include_seismic=include_seismic)

            render_action_button_marker(is_2d_synced)
            if st.button(
                (
                    "✅ Đã giải đồng bộ Nội lực Khung phẳng 2D (Đã khóa — tự mở khi dữ liệu thay đổi)"
                    if is_2d_synced
                    else "🚀 Chạy giải Khung phẳng 2D Toàn công trình (Tất cả Khung X + Khung Y + Dầm phụ + Kiểm chứng 6 lớp)"
                ),
                type="primary",
                disabled=is_2d_synced,
                width="stretch",
                key=f"btn_p3_solve_all_{ver}",
            ):
                _r2 = _run_solve_2d(activate_if_selected=(active_mode == "2D"))
                cnt = _r2.summary_counts
                st.session_state["_p3_flash_msg"] = (
                    f"Đã giải xong Khung phẳng 2D toàn nhà: **{cnt['n_frames_x']} khung ngang X**, **{cnt['n_frames_y']} khung dọc Y** "
                    f"({cnt['n_main_beams']} dầm chính, {cnt['n_long_beams']} dầm dọc, {cnt['n_sec_beams']} dầm phụ, "
                    f"{cnt['n_columns']} đoạn cột hợp nhất 2 phương) — Sai lệch Tab 2 ↔ FEM: **{_r2.lt_vs_fem_diff_pct:.2f}%**!"
                )
                st.rerun()

        if res2d_cur is None:
            st.info(
                "Nhấn nút **🚀 Chạy giải Khung phẳng 2D Toàn công trình** ở trên (hoặc nút Xác nhận bên dưới) "
                "để tính đồng bộ tất cả Dầm chính, Dầm dọc, Dầm phụ, Đà kiềng, Cột và chạy kiểm chứng FEM 6 lớp."
            )
        else:
            if not is_2d_synced:
                st.warning(
                    "⚠️ Mô hình hình học, tiết diện/cầu thang ở **Bước 1** hoặc tải trọng sàn/tường/gió ở **Bước 2** vừa thay đổi sau lần giải 2D trước. "
                    "Hãy nhấn lại nút **🚀 Chạy giải Khung phẳng 2D Toàn công trình** để cập nhật nội lực mới."
                )
            render_seismic_and_modal_panel(info, res2d_cur, ver, mode="2D")
            from ui.components.p3_advanced_panel import render_advanced_mechanics_results_panel
            render_advanced_mechanics_results_panel(info, res2d_cur, ver, mode="2D")
            _render_p3_results_fragment(info, res2d_cur, ver)

    elif active_main_tab == main_tabs[1]:
        def _cb_solve_3d(rigid_diaph: bool) -> None:
            with st.spinner("Đang dựng và giải mô hình FEM Khung không gian 3D (6 DOF/nút)..."):
                _r3 = _run_solve_3d(rigid_diaph, activate_if_selected=(active_mode == "3D"))
            sp = _r3.space_frame_summary or {}
            st.session_state["_p3_flash_msg"] = (
                f"✅ Đã giải xong **Khung không gian 3D** ({sp.get('n_nodes', 0)} nút · {sp.get('n_members', 0)} thanh · "
                f"{sp.get('n_dofs', 0):,} DOF, Diaphragm={'BẬT' if rigid_diaph else 'TẮT'}) — "
                f"Sai số cân bằng ΣF={sp.get('max_equilibrium_err_kN', 0.0):.4f} kN, đối chiếu Tab 2 ↔ FEM 3D: **{_r3.lt_vs_fem_diff_pct:.2f}%**!"
            )
            st.rerun()

        render_space_frame_3d_tab(
            info=info,
            ver=ver,
            include_wind=bool(include_wind),
            use_wall_layout=bool(use_wall_layout),
            res3d=res3d_cur,
            is_3d_synced=is_3d_synced,
            on_solve_3d=_cb_solve_3d,
        )

    else:
        def _cb_solve_both() -> None:
            with st.spinner("Đang giải song song đồng bộ cả Khung phẳng 2D & Khung không gian 3D..."):
                _run_solve_2d(activate_if_selected=(active_mode == "2D"))
                _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=(active_mode == "3D"))
            st.session_state["_p3_flash_msg"] = (
                "✅ Đã giải đồng bộ cả **Khung phẳng (2D)** và **Khung không gian (3D)** — sẵn sàng đối chiếu & chọn nguồn nội lực!"
            )
            st.rerun()

        def _cb_select_mode(new_mode: str) -> None:
            mode_u = "3D" if str(new_mode).upper() == "3D" else "2D"
            info.analysis_mode = mode_u
            st.session_state[f"p3_export_source_mode_{ver}"] = mode_u
            target = st.session_state.get("building_analysis_3d") if mode_u == "3D" else st.session_state.get("building_analysis_2d")
            if target is not None:
                _set_active_analysis_source(mode_u, target)
            _invalidate_step4_to_6_caches()
            st.session_state["_p3_flash_msg"] = (
                f"🎯 Đã chuyển nguồn nội lực sang **Khung {'không gian (3D)' if mode_u == '3D' else 'phẳng (2D)'}** cho Bước 4–5–6!"
            )
            st.rerun()

        render_compare_2d_3d_tab(
            info=info,
            ver=ver,
            res2d=res2d_cur,
            res3d=res3d_cur,
            is_2d_synced=is_2d_synced,
            is_3d_synced=is_3d_synced,
            on_solve_both=_cb_solve_both,
            on_select_mode=_cb_select_mode,
        )

    st.markdown("---")
    with st.container(border=True):
        st.markdown("#### 🎯 Chọn Nguồn Nội lực chuyển sang Bước 4 (Cốt thép), Bước 5 (BOQ) & Bước 6 (Hồ sơ)")
        src_key = f"p3_export_source_mode_{ver}"
        if st.session_state.get(src_key) not in ("2D", "3D"):
            st.session_state[src_key] = active_mode

        chosen_mode = st.radio(
            "✍️ Nguồn nội lực đầu ra của Bước 3:",
            ["2D", "3D"],
            horizontal=True,
            format_func=lambda m: (
                "📐 Dùng nội lực Khung phẳng (2D) — Mặc định, minh bạch kiểm tra tay từng trục khung"
                if m == "2D"
                else "🧊 Dùng nội lực Khung không gian (3D) — 6 DOF/nút + Sàn cứng Diaphragm + Xoắn không gian"
            ),
            key=src_key, help="Chọn nguồn nội lực chính thức (Khung phẳng 2D hoặc Khung không gian 3D) truyền sang thiết kế cốt thép Bước 4, BOQ Bước 5 và Xuất hồ sơ Bước 6."
        )

        if chosen_mode != active_mode:
            info.analysis_mode = chosen_mode
            active_mode = chosen_mode
            if chosen_mode == "2D" and is_2d_synced and res2d_cur is not None:
                _set_active_analysis_source("2D", res2d_cur)
                _invalidate_step4_to_6_caches()
            elif chosen_mode == "3D" and is_3d_synced and res3d_cur is not None:
                _set_active_analysis_source("3D", res3d_cur)
                _invalidate_step4_to_6_caches()
            else:
                _invalidate_step4_to_6_caches()

        cur_sig = _compute_structural_model_sig(info, layers)

        _active_res = st.session_state.get("building_analysis")
        if active_mode == "2D" and is_2d_synced and res2d_cur is not None:
            if _active_res is not res2d_cur or st.session_state.get("_p3_solved_sig") != cur_sig:
                _set_active_analysis_source("2D", res2d_cur)
                _active_res = res2d_cur
        elif active_mode == "3D" and is_3d_synced and res3d_cur is not None:
            if _active_res is not res3d_cur or st.session_state.get("_p3_solved_sig") != cur_sig:
                _set_active_analysis_source("3D", res3d_cur)
                _active_res = res3d_cur

        _target_ready = (active_mode == "2D" and is_2d_synced) or (active_mode == "3D" and is_3d_synced)
        if _target_ready and _active_res is not None:
            _mode_badge = (
                "KHUNG KHÔNG GIAN 3D"
                + f" (Rigid Diaphragm: {'BẬT' if getattr(info, 'rigid_diaphragm_3d', True) else 'TẮT'})"
                if active_mode == "3D"
                else "KHUNG PHẲNG 2D"
            )
            st.success(
                f"📌 Nguồn nội lực đang sẵn sàng chuyển sang Bước 4–5–6: **{_mode_badge}** — "
                f"{len(_active_res.all_beam_envelopes)} dầm · {len(_active_res.all_column_envelopes)} cột · "
                f"{len(_active_res.all_support_envelopes)} móng | "
                f"Δx = {_active_res.max_drift_x_mm:.1f} mm, Δy = {_active_res.max_drift_y_mm:.1f} mm."
            )
        else:
            st.info(
                f"ℹ️ Bạn đang chọn nguồn **Khung {'không gian (3D)' if active_mode == '3D' else 'phẳng (2D)'}** "
                f"nhưng mô hình này chưa được giải đồng bộ. Nhấn nút xác nhận bên dưới để hệ thống tự giải và chuyển sang Bước 4."
            )

    _p3_wf_payload = {
        "model_sig": cur_sig,
        "include_wind": bool(include_wind),
        "use_wall_layout": bool(use_wall_layout),
        "analysis_mode": active_mode,
        "rigid_diaphragm_3d": bool(getattr(info, "rigid_diaphragm_3d", True)) if active_mode == "3D" else False,
    }
    _cur_ba = st.session_state.get("building_analysis")
    _p3_ready_to_confirm = (
        _cur_ba is not None
        and str(getattr(_cur_ba, "analysis_mode", "2D") or "2D").upper() == active_mode
        and st.session_state.get("_p3_solved_sig") == cur_sig
        and st.session_state.get("_p3_solved_opts") == _cur_opts
    )

    _mode_short = "3D" if active_mode == "3D" else "2D"
    if _p3_ready_to_confirm:
        render_confirm_and_nav_bar(
            node_id="step3",
            current_payload=_p3_wf_payload,
            confirm_label=f"Xác nhận Nội lực ({_mode_short}) & Đồng bộ sang Cốt thép",
            next_label="Tiếp tục: 4. Cốt thép",
            prev_label="◀ Quay lại: 2. Tải trọng",
            dirty_warning_text=(
                "⚠️ <b>Nội lực, nguồn 2D/3D hoặc thông số đầu vào vừa thay đổi!</b> "
                f"Vui lòng nhấn lại nút <b>«Xác nhận Nội lực ({_mode_short}) & Đồng bộ sang Cốt thép»</b> "
                "để đồng bộ trước khi sang Bước 4."
            ),
            on_confirm=None,
            on_invalidate_downstream=_invalidate_step4_to_6_caches,
        )
    else:
        from ui.workflow_ui import apply_workflow_navigation

        _st3_status = evaluate_node_status("step3", _p3_wf_payload)
        st.markdown("---")
        if _st3_status == "dirty" or st.session_state.get("building_analysis") is not None:
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Mô hình, tải trọng hoặc nguồn nội lực (2D/3D) vừa thay đổi sau lần giải FEM trước!</b> "
                f"Vui lòng nhấn nút <b>«Chạy giải FEM ({_mode_short}) & Xác nhận sang Cốt thép»</b> bên dưới để cập nhật nội lực mới."
                "</div>",
                unsafe_allow_html=True,
            )
        _c3_prev, _c3_conf, _c3_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c3_prev:
            st.button(
                "◀ Quay lại: 2. Tải trọng",
                key="nav_prev_step3_unsolved",
                width="stretch",
                on_click=apply_workflow_navigation,
                args=("step2",),
            )
        with _c3_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                f"● Chạy giải FEM ({_mode_short}) & Xác nhận sang Cốt thép",
                key="confirm_solve_btn_step3",
                width="stretch",
            ):
                if active_mode == "3D":
                    _solved_res = _run_solve_3d(bool(getattr(info, "rigid_diaphragm_3d", True)), activate_if_selected=True)
                else:
                    _solved_res = _run_solve_2d(activate_if_selected=True)
                _set_active_analysis_source(active_mode, _solved_res)
                _invalidate_step4_to_6_caches()
                _p3_wf_payload["model_sig"] = _compute_structural_model_sig(info, layers)
                commit_node("step3", _p3_wf_payload, invalidate_downstream=True)
                st.session_state["_p3_flash_msg"] = (
                    f"✅ Đã giải xong FEM **{_mode_short}** toàn công trình và xác nhận đồng bộ — Bước **4. Cốt thép** đã mở khóa!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c3_next:
            st.markdown('<span class="ng-btn-red-locked" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                "🔒 Tiếp tục: 4. Cốt thép",
                key="nav_next_step3_locked",
                disabled=True,
                width="stretch",
            )
