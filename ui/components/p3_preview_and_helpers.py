"""Các hàm chữ ký mô hình, cache preview khung 2D & giao diện xem trước Bước 3."""

from core.design.section_upsizer import (
    apply_section_upsize_plan,
    apply_urban_wind_preset,
    suggest_drift_upsize_plan,
)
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

"""Trang 3: Tổ hợp Tải trọng, Sơ đồ Tải tác dụng lên khung & Phân tích Nội lực Toàn công trình (Kiểm chứng FEM 6 lớp)."""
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

