from ui.components.model_3d_viewer import render_building_3d_expander
from core.design.section_upsizer import (
    apply_section_upsize_plan,
    suggest_failed_beams_upsize_plan,
    suggest_failed_columns_upsize_plan,
)
from models.project_model import get_story_slab_level_name
"""Trang 4: Thiết kế, bố trí cốt thép & thuyết minh đồng bộ toàn công trình (Sàn, Dầm, Cột 2 phương, Móng, Thang)."""

import hashlib
import inspect
import json
from dataclasses import asdict
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from config.load_standards import IMPORTANCE_FACTORS, LIVE_LOAD_PRESETS
from core.analysis.load_transfer import build_bay_subpanels, build_full_load_transfer_report, compute_all_column_base_loads
from core.analysis.slab_analysis import EDGE_CONDITION_LABELS
from core.design.aux_elements import design_lintel, design_underground_tank
from core.design.beam_design import design_beam
from core.design.advanced_tcvn_checks import (
    check_beam_end_anchorage_tcvn5574,
    check_beam_sls_tcvn5574,
    check_column_biaxial_tcvn5574,
    plot_column_nm_interaction_2d,
)
from core.design.continuous_beam_design import apply_continuous_beam_design_rules, group_beam_lines
from core.design.column_design import design_column, design_column_biaxial
from core.design.foundation_design import (
    design_isolated_footing,
    design_pile_cap,
    design_strip_footing,
    ensure_pile_cap_cage_fields,
)
from core.design.slab_design import design_slab_panel
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads, design_staircase, design_two_flight_staircase
from core.loads.dead_live_load import (
    calc_slab_partition_wall_equiv_load,
    get_default_finishing_layers,
    resolve_finishing_layers_for_preset,
)
from models.geometry_model import BuildingGeometry, SlabPanel
from models.project_model import (
    ProjectInfo,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_foundation_id,
    make_slab_panel_id,
    make_story_tag,
)
from models.result_model import ProjectResults
from ui.components.metric_cards import render_design_status_cards
from ui.components.rebar_override_panel import (
    reapply_saved_overrides,
    render_beam_override_panel,
    render_column_override_panel,
    render_foundation_override_panel,
    render_slab_override_panel,
    render_stair_override_panel,
)
from ui.ui_helpers import (
    render_action_button_marker,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import (
    build_aux_calc_memo,
    build_beam_calc_memo,
    build_column_calc_memo,
    build_foundation_calc_memo,
    build_slab_calc_memo,
    build_stair_calc_memo,
)
from utils.plotting import plot_beam_section, plot_column_section
from ui.components.rebar_drawings_2d import (
    plot_beam_longitudinal_2d,
    plot_continuous_beam_longitudinal_2d,
    plot_column_elevation_2d,
    plot_foundation_detail_2d,
    plot_slab_cross_section_x_2d,
    plot_slab_long_section_y_2d,
    plot_slab_rebar_plan_2d,
    plot_stair_plan_schematic_2d,
    plot_stair_section_2d,
)
from utils.validators import (
    calc_anchorage_and_lap,
    validate_beam_detailing,
    validate_column_detailing,
)
from ui.components.foundation_advanced_view import render_foundation_settlement_and_strap_panel
from core.workflow_state import commit_node, evaluate_node_status, navigate_to_node
from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar
from ui.components.step4_failure_advisor import (
    collect_failed_elements,
    compute_step4_results_sig,
    render_step4_failure_advisor_panel,
)

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}
_SLAB_DESIGN_PARAMS = set(inspect.signature(design_slab_panel).parameters.keys())


def _compute_sync_sig(info: ProjectInfo, layers: List[Any]) -> str:
    """Tạo chữ ký MD5 cho mô hình Tab 1 + cấu hình tải trọng Tab 2 để phát hiện kết quả cũ (stale)."""
    layer_payload = [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in (layers or [])]
    payload = json.dumps(
        {"project": info.to_dict(), "layers": layer_payload},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.md5(payload.encode("utf-8")).hexdigest()


def _check_step3_sync_warnings(info: ProjectInfo, full_res: Any) -> List[str]:
    """Kiểm tra xem kết quả FEM Bước 3 có đang khớp 1-1 tiết diện & số cấu kiện với Tab 1 hiện tại hay không."""
    if full_res is None:
        return []
    warns: List[str] = []

    expected_beams: Dict[str, Tuple[int, int]] = {}
    for s_idx, story in enumerate(info.stories):
        for bm in story.beams:
            if bm.active:
                expected_beams[make_beam_full_id(bm.label, s_idx)] = (int(bm.b_mm), int(bm.h_mm))
    actual_beams = {b.member_id: (int(b.b_mm), int(b.h_mm)) for b in full_res.all_beam_envelopes}
    if expected_beams != actual_beams:
        warns.append(
            f"Hệ dầm Tab 1 ({len(expected_beams)} dầm) khác với kết quả FEM Bước 3 ({len(actual_beams)} dầm hoặc đã đổi tiết diện b×h)."
        )

    expected_cols: Dict[str, Tuple[int, int]] = {}
    for s_idx, story in enumerate(info.stories):
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                expected_cols[make_column_full_id(xl, yl, s_idx)] = info.get_column_section_mm(story, ax)
    actual_cols = {c.member_id: (int(c.b_mm), int(c.h_mm)) for c in full_res.all_column_envelopes}
    if expected_cols != actual_cols:
        warns.append(
            f"Tiết diện/số lượng cột Tab 1 ({len(expected_cols)} đoạn) khác với kết quả FEM Bước 3 ({len(actual_cols)} đoạn)."
        )
    return warns


def _autogenerate_slabs_with_keys(info: ProjectInfo) -> Tuple[List[SlabPanel], Dict[Tuple[str, str], Tuple[int, str, float]]]:
    """
    Sinh danh sách ô sàn & ban công đồng bộ 100% với Tab 1 & Tab 2:
    - Tự bỏ qua ô Trống và ô Cầu thang chiếm trọn ô (cầu thang tính riêng ở mục Cầu thang bộ).
    - Tự áp dụng công năng riêng (SlabLoadConfig.usage_code) và chiều dày riêng từng ô/ban công.
    - Trả kèm bảng ánh xạ (story_name, panel_id) -> (story_index, bay_key, eff_area_m2).
    """
    slabs: List[SlabPanel] = []
    key_map: Dict[Tuple[str, str], Tuple[int, str, float]] = {}
    nx, ny = len(info.grid.x_spans_m), len(info.grid.y_spans_m)
    pre_hs = int(info.preliminary.slab_h_mm)

    for s_idx, story in enumerate(info.stories):
        slab_lvl_name = get_story_slab_level_name(info.stories, s_idx)
        main_cnt = 0
        roof_cnt = 0
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                mode = info.get_bay_mode(story, ix, iy)
                sw_rect = info.get_stairwell_rect_in_bay(s_idx, ix, iy)
                sw_area = max(0.0, (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1])) if sw_rect is not None else 0.0
                rem_area = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, lx * ly - sw_area)
                if rem_area <= 1e-6:
                    continue

                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_panel_id = make_slab_panel_id(mode, roof_cnt)
                else:
                    main_cnt += 1
                    base_panel_id = make_slab_panel_id(mode, main_cnt)

                is_x_edge = (ix == 0) or (ix == nx - 1)
                is_y_edge = (iy == 0) or (iy == ny - 1)
                if nx == 1 and ny == 1:
                    edge = "4_ngam"
                elif is_x_edge and is_y_edge:
                    edge = "2_ngam_ke"
                elif is_x_edge or is_y_edge:
                    edge = "3_ngam_1_khop"
                else:
                    edge = "4_ngam"

                bay_key = f"{ix}-{iy}"
                bay_cfg = info.get_bay_load_config(story, bay_key)
                eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
                subpanels = build_bay_subpanels(info, story, ix, iy)
                if len(subpanels) <= 1:
                    slabs.append(
                        SlabPanel(
                            id=base_panel_id,
                            story_name=slab_lvl_name,
                            lx_m=lx,
                            ly_m=ly,
                            thickness_mm=info.get_bay_thickness_mm(story, ix, iy),
                            usage=eff_usage,
                            edge_condition=edge,
                        )
                    )
                    key_map[(slab_lvl_name, base_panel_id)] = (s_idx, bay_key, rem_area)
                else:
                    area_scale = rem_area / max(lx * ly, 1e-6)
                    for sp_i, sp in enumerate(subpanels, start=1):
                        sub_id = f"{base_panel_id}-{sp_i}"
                        slabs.append(
                            SlabPanel(
                                id=sub_id,
                                story_name=slab_lvl_name,
                                lx_m=round(float(sp["lx_m"]), 2),
                                ly_m=round(float(sp["ly_m"]), 2),
                                thickness_mm=info.get_bay_thickness_mm(story, ix, iy),
                                usage=eff_usage,
                                edge_condition=edge,
                            )
                        )
                        key_map[(slab_lvl_name, sub_id)] = (s_idx, bay_key, max(float(sp["area_m2"]) * area_scale, 1e-6))

        if story.front_cantilever_m > 0:
            fc_h = int(getattr(story, "front_cantilever_h_mm", pre_hs))
            bc_cfg = info.get_bay_load_config(story, "BC-FRONT")
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            fc_len = round(float(story.front_cantilever_m), 2)
            slabs.append(
                SlabPanel(
                    id="BC-Truoc",
                    story_name=slab_lvl_name,
                    lx_m=fc_len,
                    ly_m=info.grid.total_width_m,
                    thickness_mm=fc_h,
                    usage=bc_usage,
                    edge_condition="cong_xon",
                )
            )
            key_map[(slab_lvl_name, "BC-Truoc")] = (s_idx, "BC-FRONT", max(fc_len * info.grid.total_width_m, 1e-6))

        if story.rear_cantilever_m > 0:
            rc_h = int(getattr(story, "rear_cantilever_h_mm", pre_hs))
            bc_cfg = info.get_bay_load_config(story, "BC-REAR")
            bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
            rc_len = round(float(story.rear_cantilever_m), 2)
            slabs.append(
                SlabPanel(
                    id="BC-Sau",
                    story_name=slab_lvl_name,
                    lx_m=rc_len,
                    ly_m=info.grid.total_width_m,
                    thickness_mm=rc_h,
                    usage=bc_usage,
                    edge_condition="cong_xon",
                )
            )
            key_map[(slab_lvl_name, "BC-Sau")] = (s_idx, "BC-REAR", max(rc_len * info.grid.total_width_m, 1e-6))

    return slabs, key_map


def _autogenerate_slabs_from_grid(info: ProjectInfo) -> List[SlabPanel]:
    """Tự động sinh danh sách ô sàn & ban công đồng bộ 100% từ Tab 1 & Tab 2."""
    slabs, _ = _autogenerate_slabs_with_keys(info)
    return slabs



def _calc_beam_balcony_torsion_kNm(info: ProjectInfo, b_env: Any, layers: List[Any], railing_line_load_kN_m: float | None = None) -> Tuple[float, str]:
    """Tính mô-men xoắn T_max (kNm) tác dụng lên dầm biên trục trước/sau đỡ ban công công-xôn."""
    from core.loads.dead_live_load import calc_slab_loads

    ax_lbl = str(getattr(b_env, "axis_label", "") or "")
    y_first = f"Trục {info.grid.y_labels[0]}" if info.grid.y_labels else ""
    y_last = f"Trục {info.grid.y_labels[-1]}" if info.grid.y_labels else ""
    if ax_lbl not in (y_first, y_last):
        return 0.0, ""

    story = next((st_c for st_c in info.stories if st_c.name == b_env.story_name), None)
    if story is None:
        return 0.0, ""

    is_front = ax_lbl == y_first
    bc_len = float(story.front_cantilever_m if is_front else story.rear_cantilever_m)
    if bc_len <= 0.05:
        return 0.0, ""

    bc_key = "BC-FRONT" if is_front else "BC-REAR"
    bc_h = int(getattr(story, "front_cantilever_h_mm" if is_front else "rear_cantilever_h_mm", info.preliminary.slab_h_mm))
    bc_cfg = info.get_bay_load_config(story, bc_key)
    bc_fin = resolve_finishing_layers_for_preset(bc_cfg.finishing_preset, info.finishing_presets, layers)
    bc_usage = bc_cfg.usage_code if bc_cfg.usage_code else "A1_BAN_CONG"
    qk_ov = bc_cfg.qk_override_kN_m2 if bc_cfg.qk_override_kN_m2 >= 0.0 else None
    sl_bc = calc_slab_loads(
        bc_h,
        bc_usage,
        bc_fin,
        partition_load_kN_m2=bc_cfg.partition_equiv_kN_m2,
        extra_dead_kN_m2=bc_cfg.extra_dead_kN_m2,
        qk_override_kN_m2=qk_ov,
    )
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))
    rail_k = 0.0 if railing_line_load_kN_m is None else max(0.0, float(railing_line_load_kN_m))
    rail_d = max(0.0, rail_k) * 1.1
    m_cant_m = (sl_bc["total_design_kN_m2"] * (bc_len ** 2) / 2.0 + rail_d * bc_len) * gamma_n

    # Kiểm tra ô kề phía trong có bản sàn liên tục cân bằng hay để Trống (thông tầng)
    adj_iy = 0 if is_front else max(0, len(info.grid.y_spans_m) - 1)
    has_inner_slab = any(
        info.get_bay_mode(story, ix, adj_iy) != "Trống"
        for ix in range(len(info.grid.x_spans_m))
    )
    k_compat = 0.5 if has_inner_slab else 1.0
    T_max = round(k_compat * m_cant_m * float(b_env.span_m) / 2.0, 2)
    ctx = (
        f"Ban công {'trước' if is_front else 'sau'} L={bc_len:.2f}m "
        + ("(xoắn tương thích k=0.5 do sàn trong liên tục)" if has_inner_slab else "(xoắn cân bằng 100%, ô kề trống)")
    )
    return T_max, ctx


def _extract_fnd_biaxial_moments(
    fem_r: Any, n_des_use: float, m_ratio: float
) -> Tuple[float, float, float, float, float]:
    """Trả về (m_eq_des, mx_des, my_des, mx_std, my_std) đồng bộ 2 phương từ gối FEM Bước 3."""
    if fem_r is not None:
        mx_d = abs(float(getattr(fem_r, "Mx_max_kNm", 0.0) or 0.0))
        my_d = abs(float(getattr(fem_r, "My_max_kNm", 0.0) or 0.0))
        if mx_d <= 1e-6 and my_d <= 1e-6:
            mx_d = abs(float(getattr(fem_r, "M_max_kNm", 0.0) or 0.0))
        if mx_d <= 1e-6 and my_d <= 1e-6:
            mx_d = n_des_use * m_ratio
        mx_s = abs(float(getattr(fem_r, "Mx_std_kNm", 0.0) or 0.0)) or (mx_d / 1.15)
        my_s = abs(float(getattr(fem_r, "My_std_kNm", 0.0) or 0.0)) or (my_d / 1.15)
        m_eq = round((mx_d ** 2 + my_d ** 2) ** 0.5 if (mx_d > 0 and my_d > 0) else max(mx_d, my_d), 1)
        return m_eq, round(mx_d, 1), round(my_d, 1), round(mx_s, 1), round(my_s, 1)
    mx_d = round(n_des_use * m_ratio, 1)
    return mx_d, mx_d, 0.0, round(mx_d / 1.15, 1), 0.0


def _format_prelim_fnd_label(info: ProjectInfo, f_id: str) -> str:
    """Định dạng kích thước móng sơ bộ người dùng đã chọn ở Tab 1.6 để đối chiếu trực tiếp tại Tab 4."""
    saved = info.foundation_prelim_dims.get(f_id)
    if not saved or len(saved) < 2:
        return "Chưa chốt Tab 1.6"
    b_val, h_val = int(saved[0]), int(saved[1])
    if info.soil.foundation_type == "Móng cọc ép":
        return f"{b_val} cọc • H={h_val} mm"
    if info.soil.foundation_type == "Móng băng":
        return f"B={b_val} × H={h_val} mm"
    return f"{b_val} × {h_val} mm"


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
        use_container_width=True,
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
                "🤖 Nguồn thép": r.get("rebar_source", "🤖 Mặc định"),
                "🤖 Kết luận": r["overall_status"],
            }
            for r in results.slab_results
        ]
        st.dataframe(pd.DataFrame(rows_display), use_container_width=True, hide_index=True)

        slab_opts = [f"{r['story_name']} — {r['panel_id']} ({r['lx_m']}×{r['ly_m']}m)" for r in results.slab_results]
        sel_idx = st.selectbox(
            "✍️ Chọn ô sàn để đối chiếu, tùy chỉnh cốt thép hoặc xem thuyết minh:",
            range(len(slab_opts)),
            format_func=lambda i: slab_opts[i],
            key=f"p4_slab_memo_sel_{ver}",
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
                    use_container_width=True,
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
            sp_c1, sp_c2, sp_c3, sp_c4 = st.columns([1.25, 1.45, 0.95, 0.95], gap="small")
            with sp_c1:
                sel_st_idx = st.selectbox(
                    "✍️ Chọn tầng vẽ thép sàn:",
                    range(len(info.stories)),
                    index=min(1, len(info.stories) - 1),
                    format_func=lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)} (Đỉnh {info.stories[i].name})",
                    key=f"p4_slab_plan_st_{ver}",
                )
            with sp_c2:
                sl_layer = st.radio(
                    "✍️ Lớp cốt thép mặt bằng:",
                    ["Tổng hợp (2 lớp)", "Lớp dưới (Nhịp)", "Lớp trên (Mũ gối)"],
                    horizontal=True,
                    key=f"p4_slab_plan_ly_{ver}",
                )
            with sp_c3:
                cut_x_iy = st.selectbox(
                    "✍️ Vị trí MC ngang 1–1:",
                    range(len(info.grid.y_spans_m)),
                    format_func=lambda iy: f"Nhịp {info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}",
                    key=f"p4_slab_cut11_iy_{ver}",
                )
            with sp_c4:
                cut_y_ix = st.selectbox(
                    "✍️ Vị trí MC dọc 2–2:",
                    range(len(info.grid.x_spans_m)),
                    format_func=lambda ix: f"Nhịp {info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}",
                    key=f"p4_slab_cut22_ix_{ver}",
                )

            _slab_dark = bool(st.session_state.get("plan_dark_bg", True))
            st.plotly_chart(
                plot_slab_rebar_plan_2d(
                    info,
                    results.slab_results,
                    story_idx=int(sel_st_idx),
                    layer_mode=str(sl_layer),
                    dark_bg=_slab_dark,
                    cut_x_bay_iy=int(cut_x_iy),
                    cut_y_bay_ix=int(cut_y_ix),
                    show_section_cuts=True,
                ),
                use_container_width=True,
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
                use_container_width=True,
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
                use_container_width=True,
                key=f"p4_slab_sec_22_{ver}",
                config=_PLOTLY_CFG,
            )

        with st.expander("📝 Thuyết minh tính toán chi tiết từng ô sàn", expanded=True):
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
                st.dataframe(df_anch, use_container_width=True, hide_index=True)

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
                st.dataframe(df_dk, use_container_width=True, hide_index=True)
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
            sel_types = st.multiselect("✍️ Lọc loại dầm:", avail_types, default=avail_types, key=f"p4_beam_type_f_{ver}")
        with f2:
            sel_stories = st.multiselect("✍️ Lọc tầng:", avail_stories, default=avail_stories, key=f"p4_beam_story_f_{ver}")
        with f3:
            sel_schemes = st.multiselect("✍️ Lọc sơ đồ dầm:", avail_schemes, default=avail_schemes, key=f"p4_beam_sch_f_{ver}")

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
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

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
                    use_container_width=True,
                    hide_index=True,
                )
                render_action_button_marker(False)
                if st.button(
                    "🔴 Đồng ý tăng tiết diện Dầm không đạt & Quay về Bước 1 (Thông số đầu vào)",
                    type="primary",
                    use_container_width=True,
                    key=f"p4_btn_upsize_beams_{ver}",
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
                use_container_width=True,
                key=f"p4_btn_beams_ok_locked_{ver}",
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
            key=f"p4_sel_beam_id_{ver}",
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
                    use_container_width=True,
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
            draw_mode = st.radio(
                "✍️ Chế độ bản vẽ mặt cắt dọc:",
                ["Toàn tuyến Dầm liên tục (tất cả các nhịp)", "Trích chi tiết riêng nhịp đang chọn"],
                horizontal=True,
                key=f"p4_bm_draw_mode_{ver}",
            )
            if draw_mode.startswith("Toàn tuyến") and len(line_spans) >= 2:
                st.plotly_chart(
                    plot_continuous_beam_longitudinal_2d(
                        line_spans,
                        line_title=sel_b.get("beam_line_title", ""),
                        dark_bg=dark_bg_now,
                    ),
                    use_container_width=True,
                    key=f"p4_bm_long_2d_{ver}",
                    config=_PLOTLY_CFG,
                )
            else:
                st.plotly_chart(
                    plot_beam_longitudinal_2d(sel_b, dark_bg=dark_bg_now),
                    use_container_width=True,
                    key=f"p4_bm_long_2d_{ver}",
                    config=_PLOTLY_CFG,
                )
        else:
            st.plotly_chart(
                plot_beam_longitudinal_2d(sel_b, dark_bg=dark_bg_now),
                use_container_width=True,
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
                use_container_width=True,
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
                use_container_width=True,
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
                use_container_width=True,
                key=f"p4_bm_sec_supr_{ver}",
                config=_PLOTLY_CFG,
            )

        # --- KIỂM TRA TTGH2: KHE NỨT a_crc & ĐỘ VÕNG DÀI HẠN f (TCVN 5574:2018 & TCVN 2737:2023) ---
        sls_b = check_beam_sls_tcvn5574(
            sel_b,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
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

            if st.checkbox(f"📋 Quét kiểm tra Nứt & Võng cho toàn bộ {len(shown_beams)} dầm đang lọc", value=False, key=f"p4_bm_sls_all_{ver}"):
                all_sls_rows = []
                for br in shown_beams:
                    sr = check_beam_sls_tcvn5574(br, info.materials.concrete_grade, info.materials.main_rebar_grade)
                    all_sls_rows.append(
                        {
                            "🤖 Dầm": sr["beam_id"],
                            "🤖 Tầng": sr["story_name"],
                            "🤖 L (m)": sr["L_m"],
                            "🤖 b×h": sr["section"],
                            "🤖 a_crc dài hạn (mm)": sr["a_crc_long_max_mm"],
                            "🤖 a_crc ngắn hạn (mm)": sr["a_crc_short_max_mm"],
                            "🤖 Võng f (mm)": sr["f_long_mm"],
                            "🤖 [f] = L/250 (mm)": sr["f_allow_mm"],
                            "🤖 Kết luận TTGH2": sr["status_label"],
                        }
                    )
                st.dataframe(pd.DataFrame(all_sls_rows), use_container_width=True, hide_index=True)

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
            st.dataframe(pd.DataFrame(anch_rows), use_container_width=True, hide_index=True)



def _design_column_two_directions_uniaxial(
    c_env: Any,
    info: ProjectInfo,
    psi_val: float,
) -> Dict[str, Any]:
    """
    Kiểm tra cốt thép cột độc lập trên CẢ 2 phương uốn (X theo cạnh h, Y theo cạnh b)
    và chọn phương khống chế bất lợi hơn, vẫn giữ nguyên tiết diện chuẩn (b_mm, h_mm) của Tab 1.
    """
    mx = float(getattr(c_env, "Mx_max_kNm", 0.0) or c_env.M_max_kNm)
    my = float(getattr(c_env, "My_max_kNm", 0.0))
    n_corr_x = float(getattr(c_env, "N_corr_Mx_kN", 0.0) or c_env.N_corr_Mmax_kN)
    n_corr_y = float(getattr(c_env, "N_corr_My_kN", 0.0) or c_env.N_max_kN)

    pairs_x = [
        (c_env.N_max_kN, min(c_env.M_corr_Nmax_kNm, mx) if mx > 0 else c_env.M_corr_Nmax_kNm),
        (n_corr_x, mx),
    ]
    res_x = design_column(
        col_id=c_env.member_id,
        story_name=c_env.story_name,
        height_m=c_env.height_m,
        b_mm=c_env.b_mm,
        h_mm=c_env.h_mm,
        pairs_N_M=pairs_x,
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        psi_length_factor=psi_val,
    ).to_dict()

    gov_dir = "Phương X (uốn theo h)"
    chosen = res_x

    if my > 1e-3:
        pairs_y = [
            (c_env.N_max_kN, min(c_env.M_corr_Nmax_kNm, my)),
            (n_corr_y, my),
        ]
        res_y = design_column(
            col_id=c_env.member_id,
            story_name=c_env.story_name,
            height_m=c_env.height_m,
            b_mm=c_env.h_mm,
            h_mm=c_env.b_mm,
            pairs_N_M=pairs_y,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            psi_length_factor=psi_val,
        ).to_dict()

        y_is_worse = (
            res_y["As_total_req_mm2"] > res_x["As_total_req_mm2"] + 1e-3
            or (res_y["overall_status"] != "ĐẠT" and res_x["overall_status"] == "ĐẠT")
        )
        if y_is_worse:
            chosen = res_y
            chosen["b_mm"] = int(c_env.b_mm)
            chosen["h_mm"] = int(c_env.h_mm)
            gov_dir = "Phương Y (uốn theo b)"

    chosen["axis_label"] = c_env.axis_label
    chosen["governing_dir"] = gov_dir
    chosen["Mx_max_kNm"] = round(mx, 2)
    chosen["My_max_kNm"] = round(my, 2)
    chosen["N_lt_kN"] = round(float(getattr(c_env, "N_lt_kN", 0.0)), 2)
    return chosen


def _design_column_two_directions(c_env: Any, info: ProjectInfo, psi_val: float) -> Dict[str, Any]:
    """Thiết kế cột xét đủ 2 phương phẳng X, Y và kiểm tra nén lệch tâm xiên đồng thời (N, Mx, My)."""
    d_uni = _design_column_two_directions_uniaxial(c_env, info, psi_val)
    n_max = float(getattr(c_env, "N_max_kN", d_uni.get("N_design_kN", 0.0)) or 0.0)
    mx_max = abs(float(getattr(c_env, "Mx_max_kNm", 0.0) or 0.0))
    my_max = abs(float(getattr(c_env, "My_max_kNm", 0.0) or 0.0))

    triplets: List[Tuple[float, float, float]] = []
    px = getattr(c_env, "pairs_N_Mx", None) or getattr(c_env, "pairs_x", None) or []
    py = getattr(c_env, "pairs_N_My", None) or getattr(c_env, "pairs_y", None) or []
    if px and py:
        triplets.append((max(float(px[0][0]), float(py[0][0])), abs(float(px[0][1])), abs(float(py[0][1]))))
        mx_env = max((abs(float(m)) for _, m in px), default=mx_max)
        my_env = max((abs(float(m)) for _, m in py), default=my_max)
        n_at_mx = max(px, key=lambda t: abs(float(t[1])))[0]
        n_at_my = max(py, key=lambda t: abs(float(t[1])))[0]
        triplets.append((float(n_at_mx), mx_env, 0.7 * my_env))
        triplets.append((float(n_at_my), 0.7 * mx_env, my_env))
    elif mx_max > 1e-3 and my_max > 1e-3:
        n_cx = float(getattr(c_env, "N_corr_Mx_kN", 0.0) or n_max)
        n_cy = float(getattr(c_env, "N_corr_My_kN", 0.0) or n_max)
        triplets.extend(
            [
                (n_max, mx_max, 0.7 * my_max),
                (n_max, 0.7 * mx_max, my_max),
                (n_cx, mx_max, 0.7 * my_max),
                (n_cy, 0.7 * mx_max, my_max),
            ]
        )
    n_min_env = float(getattr(c_env, "N_min_kN", 0.0) or 0.0)
    m_c_nmin = abs(float(getattr(c_env, "M_corr_Nmin_kNm", 0.0) or 0.0))
    if n_min_env < n_max - 1e-3 and (mx_max > 1e-3 or my_max > 1e-3 or m_c_nmin > 1e-3):
        mx_at_nmin = min(mx_max, max(m_c_nmin, 0.7 * mx_max)) if mx_max > 1e-3 else 0.0
        my_at_nmin = min(my_max, max(m_c_nmin, 0.7 * my_max)) if my_max > 1e-3 else 0.0
        triplets.append((max(1.0, n_min_env), mx_at_nmin, 0.7 * my_max))
        triplets.append((max(1.0, n_min_env), 0.7 * mx_max, my_at_nmin))

    if triplets and any(mx > 1e-3 and my > 1e-3 for _, mx, my in triplets):
        b_mm = int(d_uni.get("b_mm", 200))
        h_mm = int(d_uni.get("h_mm", 200))
        biax = design_column_biaxial(
            col_id=str(d_uni.get("col_id", "")),
            story_name=str(d_uni.get("story_name", "")),
            height_m=float(d_uni.get("height_m", 3.4)),
            b_mm=b_mm,
            h_mm=h_mm,
            triplets_N_Mx_My=triplets,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            psi_length_factor=psi_val,
        )
        uni_fail = "KHÔNG ĐẠT" in str(d_uni.get("overall_status", ""))
        biax_fail = "KHÔNG ĐẠT" in biax.overall_status
        if (biax_fail and not uni_fail) or (biax.As_total_req_mm2 > float(d_uni.get("As_total_req_mm2", 0.0)) + 1e-6):
            for k in (
                "N_design_kN", "M_design_kNm", "slenderness_lambda", "eta_factor",
                "eccentricity_case", "As_total_calc_mm2", "As_total_req_mm2",
                "rebar_count", "rebar_diam_mm", "rebar_label", "As_total_prov_mm2",
                "mu_total_pct", "stirrup_label", "overall_status", "note",
            ):
                d_uni[k] = getattr(biax, k)
            d_uni["governing_dir"] = "Xiên 2P (X+Y)"
        d_uni["biaxial_checked"] = True
    d_uni["psi_length_factor"] = psi_val

    # Hậu kiểm Bresler 2 phương đồng bộ 100% với bộ cảnh báo:
    # Nếu tiết diện hiện tại chỉ thiếu thép nhẹ -> tự nâng 1-2 bậc đường kính (giữ μ <= 3.5%) thay vì ép tăng bê tông vô lý.
    if "KHÔNG ĐẠT" not in str(d_uni.get("overall_status", "")):
        from core.design.column_design import get_rebar_area_mm2

        b_chk = int(d_uni.get("b_mm", 200) or 200)
        h_chk = int(d_uni.get("h_mm", 300) or 300)
        chk_rec = dict(d_uni)
        chk_rec.setdefault("Mx_max_kNm", mx_max)
        chk_rec.setdefault("My_max_kNm", my_max)
        bx_now = check_column_biaxial_tcvn5574(chk_rec, info.materials.concrete_grade, info.materials.main_rebar_grade)

        if not bool(bx_now.get("ok", True)):
            valid_counts = [4, 6] if max(b_chk, h_chk) <= 350 else [4, 6, 8]
            diams = [14, 16, 18, 20, 22, 25]
            cur_as = float(d_uni.get("As_total_prov_mm2", 0.0) or 0.0)
            cands = []
            for nb in valid_counts:
                for db in diams:
                    ar = float(get_rebar_area_mm2(db, nb))
                    mu_c = (ar / max(b_chk * h_chk, 1.0)) * 100.0
                    if ar > cur_as + 1e-3 and mu_c <= 3.5 + 1e-6:
                        cands.append((ar, nb, db, mu_c))
            cands.sort(key=lambda x: (x[0], x[1]))

            found_rebar = None
            for ar, nb, db, mu_c in cands:
                trial = dict(chk_rec)
                trial["rebar_count"] = nb
                trial["rebar_diam_mm"] = db
                bx_tr = check_column_biaxial_tcvn5574(trial, info.materials.concrete_grade, info.materials.main_rebar_grade)
                if bool(bx_tr.get("ok", False)):
                    found_rebar = (ar, nb, db, mu_c, bx_tr)
                    break

            if found_rebar is not None:
                ar, nb, db, mu_c, bx_tr = found_rebar
                d_stir = 8 if db >= 18 else 6
                s_mid = min(200, int(15 * db))
                d_uni["rebar_count"] = nb
                d_uni["rebar_diam_mm"] = db
                d_uni["rebar_label"] = f"{nb}Ø{db}"
                d_uni["As_total_prov_mm2"] = round(ar, 1)
                d_uni["mu_total_pct"] = round(mu_c, 2)
                d_uni["stirrup_label"] = f"Ø{d_stir}a100/{s_mid}"
                d_uni["overall_status"] = "ĐẠT"
                extra_n = f"Nâng thép đạt lệch tâm xiên 2P (D/C={bx_tr['dc_bresler']:.2f})"
                d_uni["note"] = f"{d_uni.get('note', '')}; {extra_n}".strip("; ")
            else:
                d_uni["overall_status"] = "KHÔNG ĐẠT"
                extra_n = f"Không đạt nén lệch tâm xiên 2P (D/C={bx_now['dc_bresler']:.2f} > 1.00 ở μ ≤ 3.5%) — cần tăng tiết diện cột"
                d_uni["note"] = f"{d_uni.get('note', '')}; {extra_n}".strip("; ")

    return d_uni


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
    st.dataframe(pd.DataFrame(rows_psi), use_container_width=True, hide_index=True)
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
            key=f"p4_col_psi_{ver}",
        )
    with psi_c2:
        st.markdown("<div style='height: 22px;'></div>", unsafe_allow_html=True)
        _pop_psi = getattr(st, "popover", None)
        if _pop_psi is not None:
            with _pop_psi("📖 HD chọn ψ", help="Hướng dẫn chọn hệ số chiều dài tính toán cột ψ theo TCVN 5574:2018 §8.1.2.4.4", use_container_width=True):
                _render_column_psi_guide(psi_val)
        elif st.button("📖 HD chọn ψ", key=f"p4_btn_psi_hd_{ver}", use_container_width=True):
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

        # Hiển thị kết quả thiết kế Cốt thép đốt cột Cổ móng (CM-... — Móng → Tầng 1)
        _nk_list = getattr(results, "neck_column_results", None) or []
        if _nk_list:
            _nk_fail = sum(1 for x in _nk_list if "KHÔNG ĐẠT" in str(x.get("overall_status", "")).upper())
            _nk_title = (
                f"🧱 Thiết kế Cốt thép Cổ móng — Móng → {info.stories[0].name if info.stories else 'Tầng 1'} ({len(_nk_list)} cổ cột) — "
                + (f"❌ {_nk_fail} KHÔNG ĐẠT" if _nk_fail else "✅ 100% ĐẠT")
            )
            with st.expander(_nk_title, expanded=bool(_nk_fail)):
                df_nk = pd.DataFrame(
                    [
                        {
                            "🤖 Ký hiệu": x["col_id"],
                            "🤖 Trục": x.get("axis_label", ""),
                            "🤖 b×h (mm)": f"{x['b_mm']}×{x['h_mm']}",
                            "🤖 N_tt (kN)": x["N_design_kN"],
                            "🤖 Mx / My (kNm)": f"{x.get('Mx_max_kNm', x['M_design_kNm'])} / {x.get('My_max_kNm', 0.0)}",
                            "🤖 As yc / bt (mm²)": f"{x['As_total_req_mm2']:.0f} / {x['As_total_prov_mm2']:.0f}",
                            "🤖 Thép chờ chọn": x["rebar_label"],
                            "🤖 μ (%)": x["mu_total_pct"],
                            "🤖 Đồng bộ cấu tạo": x.get("sync_note", ""),
                            "🤖 Kết luận": x["overall_status"],
                        }
                        for x in _nk_list
                    ]
                )
                st.dataframe(df_nk, use_container_width=True, hide_index=True)
                st.caption("📌 Thép chờ Cổ móng được tự động khống chế ≥ thép cột Tầng 1 cùng trục và truyền thẳng sang BBS (Bước 5).")

        avail_col_stories = list(dict.fromkeys(r["story_name"] for r in results.column_results))
        sel_col_stories = st.multiselect(
            "✍️ Lọc cột theo tầng:",
            avail_col_stories,
            default=avail_col_stories,
            key=f"p4_col_story_f_{ver}",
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
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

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
                    use_container_width=True,
                    hide_index=True,
                )
                render_action_button_marker(False)
                if st.button(
                    "🔴 Đồng ý tăng tiết diện Cột không đạt & Quay về Bước 1 (Thông số đầu vào)",
                    type="primary",
                    use_container_width=True,
                    key=f"p4_btn_upsize_cols_{ver}",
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
                use_container_width=True,
                key=f"p4_btn_cols_ok_locked_{ver}",
            )

        if not shown_cols:
            return

        st.divider()
        col_ids = [r["col_id"] for r in shown_cols]
        sel_cid = st.selectbox("✍️ Chọn cột để đối chiếu, tùy chỉnh thép, xem mặt cắt & thuyết minh:", col_ids, key=f"p4_sel_col_id_{ver}")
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
                    use_container_width=True,
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{sel_c.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Phương: **{sel_c.get('governing_dir', 'Phương X')}** • "
                    f"Kết luận: **{sel_c['overall_status']}**"
                )
        with col_usr_c:
            render_column_override_panel(info, results, sel_c, ver)

        with st.expander(f"📝 Thuyết minh tính toán chi tiết Cột {sel_c['col_id']} ({sel_c.get('governing_dir', 'Phương X')})", expanded=True):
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
                use_container_width=True,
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
                    use_container_width=True,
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
                use_container_width=True,
                key=f"p4_col_nm_plot_{ver}",
                config=_PLOTLY_CFG,
            )
            st.markdown(biax_c["memo_md"])

            if st.checkbox(f"📋 Quét kiểm tra Lệch tâm xiên cho toàn bộ {len(shown_cols)} đoạn cột đang lọc", value=False, key=f"p4_col_bx_all_{ver}"):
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
                st.dataframe(pd.DataFrame(bx_rows), use_container_width=True, hide_index=True)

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
            st.dataframe(df_base, use_container_width=True, hide_index=True)


def _render_foundation_subtab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    pre = info.preliminary
    full_res = st.session_state.get("building_analysis")
    cur_sig = _compute_sync_sig(info, layers)

    render_zone_header(
        f"Thiết kế Nền Móng — Giải pháp: {info.soil.foundation_type}",
        "mixed",
        f"Bê tông {info.materials.concrete_grade} • Thép móng {info.materials.main_rebar_grade} • Df = {info.soil.foundation_depth_m} m",
    )

    lt_report = build_full_load_transfer_report(info, finishing_layers=layers)
    base_loads = compute_all_column_base_loads(info=info, finishing_layers=layers)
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
        key=f"f_use_fem_m_{ver}",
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

    sync_t1_cols = st.checkbox(
        "✍️ Tự động lấy kích thước cổ cột riêng từng trục tại Tầng Trệt (Tab 1 / Tab 6)",
        value=True,
        key=f"f_sync_t1_cols_{ver}",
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
            key=f"f_col_b_{ver}",
        )
    with c2:
        col_h = st.selectbox(
            "✍️ Cổ cột h mặc định (mm)",
            ch_opts,
            index=ch_opts.index(int(pre.col_h_mm)) if int(pre.col_h_mm) in ch_opts else 0,
            disabled=sync_t1_cols,
            key=f"f_col_h_{ver}",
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
            key=f"f_pile_len_{ver}",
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
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        f_opts = [f"{r['foundation_id']} — Trục {r['axis_id']} (N_tt={r['N_design_kN']} kN)" for r in results.foundation_results]
        sel_fi = st.selectbox(
            "✍️ Chọn móng để đối chiếu, tùy chỉnh cốt thép hoặc xem thuyết minh:",
            range(len(f_opts)),
            format_func=lambda i: f_opts[i],
            key=f"p4_fnd_memo_sel_{ver}",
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
                    fnd_rows.append({"Hạng mục": "Rọ lớp trên X / Y", "Bố trí": f"{fr_cur['top_rebar_x_label']} | {fr_cur['top_rebar_y_label']}"})
                    fnd_rows.append({"Hạng mục": "Đai hông & Râu cọc", "Bố trí": f"{fr_cur['side_hoop_label']} • {fr_cur['pile_dowel_label']}"})
                else:
                    fnd_rows.insert(0, {"Hạng mục": "Áp lực đáy p / R", "Bố trí": f"{fr_cur['p_base_std_kPa']} / {fr_cur['R0_allow_kPa']} kPa"})
                st.dataframe(pd.DataFrame(fnd_rows), use_container_width=True, hide_index=True)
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
                st.plotly_chart(fig_fp, use_container_width=True, key=f"p4_fnd_plan_2d_{ver}", config=_PLOTLY_CFG)
            with fp2:
                st.plotly_chart(fig_fs, use_container_width=True, key=f"p4_fnd_sec_2d_{ver}", config=_PLOTLY_CFG)

        with st.expander("📝 Thuyết minh tính toán chi tiết Móng", expanded=True):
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
        dk_m4.metric("🤖 Lực kéo giằng max", f"{_max_n_dk:.1f} kN", f"Cao cổ móng {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m")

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
        st.dataframe(df_dk_fnd, use_container_width=True, hide_index=True)

        sel_dk_i = st.selectbox(
            "✍️ Chọn đoạn Giằng móng / Đà kiềng để xem bản vẽ cốt thép chi tiết 2D:",
            range(len(_dk_fnd_list)),
            format_func=lambda i: f"{_dk_fnd_list[i]['beam_id']} — {_dk_fnd_list[i].get('axis_label', '')} (L={_dk_fnd_list[i]['span_m']}m, {_dk_fnd_list[i]['b_mm']}×{_dk_fnd_list[i]['h_mm']})",
            key=f"p4_fnd_dk_sel_{ver}",
        )
        sel_dk = _dk_fnd_list[sel_dk_i]
        fig_dk_el = plot_beam_longitudinal_2d(
            sel_dk,
            dark_bg=bool(st.session_state.get("plan_dark_bg", False)),
        )
        st.plotly_chart(fig_dk_el, use_container_width=True, key=f"p4_fnd_dk_draw_{ver}_{sel_dk_i}", config=_PLOTLY_CFG)
    else:
        st.info(
            "ℹ️ Chưa có kết quả thiết kế Giằng móng / Đà kiềng (kiểm tra đã bật **Bố trí giằng móng** và **Cao cổ móng > 0** ở Bước 1, sau đó bấm **🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4**)."
        )


def _compute_stairwell_sync_sig(sw: Any) -> str:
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
    )
    return hashlib.md5(str(payload).encode("utf-8")).hexdigest()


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
    elif sel_stype == "3_ve_chu_U":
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
    st.dataframe(df_in_ro, use_container_width=True, hide_index=True)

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
        k5.metric("🤖 Võng f / [f]", f"{r['est_deflection_mm']} / {r['allow_deflection_mm']}", r["overall_status"])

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
                    use_container_width=True,
                    hide_index=True,
                )
                st.caption(
                    f"Nguồn: **{r.get('rebar_source', '🤖 Mặc định')}** • "
                    f"Võng f/[f] = **{r['est_deflection_mm']}/{r['allow_deflection_mm']} mm** • "
                    f"Kết luận: **{r['overall_status']}**"
                )
        with st_usr_c:
            render_stair_override_panel(info, results, r, ver)

        with st.expander(f"📐 Bản vẽ 2D: Sơ đồ Mặt bằng & Mặt cắt dọc cốt thép — {r.get('stair_type_name', 'Cầu thang')}", expanded=True):
            dark_bg_st = bool(st.session_state.get("plan_dark_bg", True))
            sc_p, sc_s = st.columns([0.95, 1.35], gap="small")
            with sc_p:
                st.plotly_chart(
                    plot_stair_plan_schematic_2d(info, r, dark_bg=dark_bg_st),
                    use_container_width=True,
                    key=f"p4_stair_plan_2d_{ver}",
                    config=_PLOTLY_CFG,
                )
            with sc_s:
                st.plotly_chart(
                    plot_stair_section_2d(info, r, dark_bg=dark_bg_st),
                    use_container_width=True,
                    key=f"p4_stair_sec_2d_{ver}",
                    config=_PLOTLY_CFG,
                )

        with st.expander("📝 Thuyết minh tính toán chi tiết Cầu thang & Dầm chiếu nghỉ", expanded=True):
            st.markdown(build_stair_calc_memo(info, r))






def _render_aux_subtab() -> None:
    info: ProjectInfo = st.session_state.project_info
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)

    col_lin, col_tank = st.columns(2)
    with col_lin:
        render_zone_header("1. Thiết kế Lanh tô cửa đi / cửa sổ", "input")
        l_span = st.number_input("✍️ Chiều rộng thông thủy cửa (m)", 0.7, 3.6, 1.4, 0.1, key=f"aux_l_sp_{ver}")
        l_wthick = st.selectbox("✍️ Chiều dày tường xây (mm)", [100, 200], index=1, key=f"aux_l_wt_{ver}")
        l_wh = st.number_input("✍️ Chiều cao tường gạch phía trên cửa (m)", 0.3, 3.0, 1.2, 0.1, key=f"aux_l_wh_{ver}")
        l_h = st.selectbox("✍️ Chiều cao tiết diện lanh tô (mm)", [100, 150, 200, 250, 300], index=2, key=f"aux_l_h_{ver}")

        _lin_done = any(x.get("kind") == "lintel" for x in (results.aux_results or []))
        render_action_button_marker(_lin_done)
        if st.button("Tính Lanh tô", use_container_width=True, key=f"p4_run_lin_{ver}"):
            lin_res = design_lintel(
                f"LT-{l_span}m",
                l_span,
                int(l_wthick),
                l_wh,
                int(l_h),
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                info.materials.stirrup_rebar_grade,
            )
            others = [x for x in results.aux_results if x.get("kind") != "lintel"]
            d = lin_res.to_dict()
            d["kind"] = "lintel"
            results.aux_results = others + [d]
            st.session_state["_p4_lin_msg"] = (
                f"Lanh tô {lin_res.b_mm}×{lin_res.h_mm}: Dưới {lin_res.bot_rebar} | Trên {lin_res.top_rebar} | Đai {lin_res.stirrup} ({lin_res.overall_status})"
            )
            st.rerun()
        _lm = st.session_state.pop("_p4_lin_msg", None)
        if _lm:
            st.success(_lm)

    with col_tank:
        render_zone_header("2. Bể nước ngầm / Bể tự hoại BTCT", "input")
        t_type = st.selectbox("✍️ Loại bể:", ["Bể tự hoại 3 ngăn", "Bể nước ngầm sinh hoạt"], key=f"aux_t_tp_{ver}")
        tc1, tc2, tc3 = st.columns(3)
        with tc1:
            t_L = st.number_input("✍️ Dài lọt lòng L (m)", 1.2, 5.0, 2.6, 0.1, key=f"aux_t_L_{ver}")
        with tc2:
            t_B = st.number_input("✍️ Rộng lọt lòng B (m)", 1.0, 4.0, 1.6, 0.1, key=f"aux_t_B_{ver}")
        with tc3:
            t_H = st.number_input("✍️ Cao lọt lòng H (m)", 1.0, 3.0, 1.6, 0.1, key=f"aux_t_H_{ver}")
        tc4, tc5 = st.columns(2)
        with tc4:
            gw_depth = st.number_input("✍️ Độ sâu mực nước ngầm (m)", 0.0, 3.0, 0.8, 0.1, key=f"aux_t_gw_{ver}")
        with tc5:
            wall_t = st.selectbox("✍️ Dày thành / đáy bể (mm)", [150, 200, 250], index=1, key=f"aux_t_wt_{ver}")

        _tank_done = any(x.get("kind") == "tank" for x in (results.aux_results or []))
        render_action_button_marker(_tank_done)
        if st.button("Tính Bể BTCT & Kiểm tra Đẩy nổi", type="primary", use_container_width=True, key=f"p4_run_tank_{ver}"):
            tank_res = design_underground_tank(
                "BE-NGAM-1",
                t_type,
                t_L,
                t_B,
                t_H,
                int(wall_t),
                int(wall_t),
                150,
                gw_depth,
                concrete_grade=info.materials.concrete_grade,
                rebar_grade=info.materials.slab_rebar_grade,
            )
            others = [x for x in results.aux_results if x.get("kind") != "tank"]
            d = tank_res.to_dict()
            d["kind"] = "tank"
            results.aux_results = others + [d]
            st.session_state["_p4_tank_msg"] = f"Hoàn tất thiết kế {t_type} ({tank_res.volume_m3} m³) — {tank_res.overall_status}"
            st.rerun()
        _tm = st.session_state.pop("_p4_tank_msg", None)
        if _tm:
            st.success(_tm)

    if results.aux_results:
        st.divider()
        with st.expander("📝 Thuyết minh tính toán chi tiết Cấu kiện phụ", expanded=True):
            for item in results.aux_results:
                st.markdown(build_aux_calc_memo(info, item))
                st.divider()


@_fragment
def _render_found_stair_aux_tab() -> None:
    ver: int = st.session_state.get("project_version", 0)
    sub_labels = [
        "⚓ Móng (Đơn / Băng / Cọc ép)",
        "🪜 Cầu thang bộ (5 dạng)",
        "🧱 Lanh tô & Bể ngầm",
    ]
    active_sub = render_lazy_tab_bar(sub_labels, key=f"nhapho_p4_subnav_{ver}")

    if active_sub == sub_labels[0]:
        _render_foundation_subtab()
    elif active_sub == sub_labels[1]:
        _render_stair_subtab()
    else:
        _render_aux_subtab()


def _compute_structural_sig_p4(info: ProjectInfo, layers: List[Any]) -> str:
    """Chữ ký kết cấu khớp 100% với _compute_structural_model_sig ở Bước 3."""
    info_dict = info.to_dict()
    for meta_k in ("project_name", "location", "client_name", "engineer_name", "created_at"):
        info_dict.pop(meta_k, None)
    layer_sig = (
        [asdict(l) if hasattr(l, "__dataclass_fields__") else str(l) for l in layers]
        if layers is not None
        else []
    )
    raw = json.dumps({"project": info_dict, "layers": layer_sig}, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def design_neck_columns_and_tie_beams(
    info: ProjectInfo,
    full_res: Any,
    ground_column_results: List[Dict[str, Any]],
    psi_val: float = 0.8,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Thiết kế cốt thép tự động cho 2 cấu kiện ngầm từ nội lực bao FEM Bước 3:
    1. Cổ móng (CM-...): nén lệch tâm xiên 2 phương & tự động khống chế thép chờ ≥ thép cột Tầng 1 cùng trục.
    2. Hệ Đà kiềng (DK-... tại cốt ±0.00): tính uốn + cắt theo TCVN 5574:2018.
    """
    import math as _m

    first_st_name = info.stories[0].name if info.stories else "Tầng 1"
    t1_col_by_axis: Dict[str, Dict[str, Any]] = {}
    for cr in ground_column_results or []:
        if cr.get("story_name") == first_st_name and cr.get("axis_label"):
            t1_col_by_axis[str(cr["axis_label"])] = cr

    neck_results: List[Dict[str, Any]] = []
    for nk_env in getattr(full_res, "all_neck_column_envelopes", None) or []:
        rec = _design_column_two_directions(nk_env, info, psi_val)
        ax_l = str(rec.get("axis_label", "") or "")
        t1_ref = t1_col_by_axis.get(ax_l)
        if t1_ref is not None:
            as_nk = float(rec.get("As_total_prov_mm2", 0.0) or 0.0)
            as_t1 = float(t1_ref.get("As_total_prov_mm2", 0.0) or 0.0)
            d_nk = int(rec.get("rebar_diam_mm", 16) or 16)
            d_t1 = int(t1_ref.get("rebar_diam_mm", 16) or 16)
            c_nk = int(rec.get("rebar_count", 4) or 4)
            c_t1 = int(t1_ref.get("rebar_count", 4) or 4)
            if as_t1 > as_nk + 1e-3 or (d_t1 > d_nk and c_t1 >= c_nk):
                rec["rebar_count"] = c_t1
                rec["rebar_diam_mm"] = d_t1
                rec["rebar_label"] = str(t1_ref.get("rebar_label", f"{c_t1}Ø{d_t1}"))
                rec["As_total_prov_mm2"] = round(as_t1, 1)
                area_c = max(float(rec.get("b_mm", 200)) * float(rec.get("h_mm", 300)), 1.0)
                rec["mu_total_pct"] = round(100.0 * as_t1 / area_c, 2)
                rec["sync_note"] = f"Đồng bộ ≥ cột {first_st_name} ({rec['rebar_label']})"
            else:
                rec["sync_note"] = f"Theo nội lực Cổ móng (≥ cột {first_st_name})"
        else:
            rec["sync_note"] = "Theo nội lực Cổ móng"
        neck_results.append(rec)

    from config.materials import get_rebar
    from models.project_model import get_tie_beam_role_meta

    tb_meta = get_tie_beam_role_meta(info)
    rb_mat = get_rebar(info.materials.main_rebar_grade)
    Rs_tie = max(210.0, float(getattr(rb_mat, "Rs_MPa", getattr(rb_mat, "Rs", 350.0))))

    # Tra phản lực chân cột FEM để tính lực giằng dọc trục đài cọc N_tie = max(|V_chân|, 0.10*N_max)
    sup_envs = list(getattr(full_res, "all_support_envelopes", None) or [])
    max_sup_N = max((float(getattr(s, "N_max_kN", 0.0) or 0.0) for s in sup_envs), default=0.0)
    max_sup_V = max((abs(float(getattr(s, "V_max_kN", 0.0) or 0.0)) for s in sup_envs), default=0.0)
    max_sup_M = max((abs(float(getattr(s, "M_max_kNm", 0.0) or 0.0)) for s in sup_envs), default=0.0)

    tie_results: List[Dict[str, Any]] = []
    best_cnt_sol, best_d_sol = 4, 16
    for dk_env in getattr(full_res, "all_tie_beam_envelopes", None) or []:
        ax_txt = str(getattr(dk_env, "axis_label", "") or "")
        ax_tok = ax_txt.replace("Trục", "").strip()
        rel_sups = [s for s in sup_envs if ax_tok and ax_tok in str(getattr(s, "axis_label", "")).split("-")]
        n_ref = max((float(getattr(s, "N_max_kN", 0.0) or 0.0) for s in rel_sups), default=max_sup_N)
        v_ref = max((abs(float(getattr(s, "V_max_kN", 0.0) or 0.0)) for s in rel_sups), default=max_sup_V)
        m_ref = max((abs(float(getattr(s, "M_max_kNm", 0.0) or 0.0)) for s in rel_sups), default=max_sup_M)

        n_tie_kN = round(max(v_ref, 0.10 * n_ref), 1) if tb_meta["has_foundation_tie"] else round(v_ref, 1)
        m_extra_end = round(0.35 * m_ref, 2) if tb_meta["has_foundation_tie"] else 0.0

        m_left_des = max(float(dk_env.M_left_neg_kNm or 0.0), m_extra_end)
        m_right_des = max(float(dk_env.M_right_neg_kNm or 0.0), m_extra_end)
        m_mid_des = float(dk_env.M_mid_pos_kNm or 0.0)

        d_dk = design_beam(
            beam_id=dk_env.member_id,
            story_name=tb_meta["level_desc"],
            span_m=dk_env.span_m,
            b_mm=dk_env.b_mm,
            h_mm=dk_env.h_mm,
            M_left_neg_kNm=m_left_des,
            M_mid_pos_kNm=m_mid_des,
            M_right_neg_kNm=m_right_des,
            V_max_kN=dk_env.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            M_left_pos_kNm=getattr(dk_env, "M_left_pos_kNm", 0.0),
            M_right_pos_kNm=getattr(dk_env, "M_right_pos_kNm", 0.0),
        ).to_dict()

        as_tie_req = round((n_tie_kN * 1000.0) / Rs_tie, 1) if n_tie_kN > 0 else 0.0
        if as_tie_req > 0.0:
            top_prov = min(
                float((d_dk.get("top_left") or {}).get("As_prov_mm2", 0.0) or 0.0),
                float((d_dk.get("top_right") or {}).get("As_prov_mm2", 0.0) or 0.0),
            )
            bot_prov = float((d_dk.get("bot_mid") or {}).get("As_prov_mm2", 0.0) or 0.0)
            if (top_prov + bot_prov) < as_tie_req:
                need_each = as_tie_req / 2.0
                cand_bars = [(2, 16), (2, 18), (3, 16), (2, 20), (3, 18), (3, 20), (4, 18), (4, 20), (4, 22)]
                chosen_n, chosen_d = 4, 22
                for cn, cd in cand_bars:
                    if cn * _m.pi * (cd ** 2) / 4.0 >= need_each:
                        chosen_n, chosen_d = cn, cd
                        break
                new_as = round(chosen_n * _m.pi * (chosen_d ** 2) / 4.0, 1)
                new_lbl = f"{chosen_n}Ø{chosen_d}"
                for sec_k in ("top_left", "bot_mid", "top_right"):
                    sec = d_dk.get(sec_k)
                    if isinstance(sec, dict) and float(sec.get("As_prov_mm2", 0.0) or 0.0) < new_as:
                        sec["main_count"] = chosen_n
                        sec["main_diam_mm"] = chosen_d
                        sec["add_count"] = 0
                        sec["add_diam_mm"] = 0
                        sec["As_prov_mm2"] = new_as
                        sec["rebar_label"] = new_lbl

        d_dk["M_left_neg_kNm"] = round(float((d_dk.get("top_left") or {}).get("moment_kNm", m_left_des) or 0.0), 2)
        d_dk["M_mid_pos_kNm"] = round(float((d_dk.get("bot_mid") or {}).get("moment_kNm", m_mid_des) or 0.0), 2)
        d_dk["M_right_neg_kNm"] = round(float((d_dk.get("top_right") or {}).get("moment_kNm", m_right_des) or 0.0), 2)
        d_dk["V_max_kN"] = round(float((d_dk.get("shear") or {}).get("V_max_kN", dk_env.V_max_kN) or 0.0), 2)
        d_dk["beam_type"] = tb_meta["display_name"]
        d_dk["tie_role_code"] = tb_meta["short_code"]
        d_dk["tie_placement"] = tb_meta["placement"]
        d_dk["axis_label"] = ax_txt
        d_dk["N_tie_kN"] = n_tie_kN
        d_dk["As_tie_req_mm2"] = as_tie_req
        d_dk["design_basis"] = (
            "FEM khung 2D + mô-men/lực giằng đài cọc (0.10·N_max)"
            if tb_meta["has_foundation_tie"]
            else "FEM khung phẳng 2D (tải tường + uốn khung cốt ±0.00)"
        )
        tie_results.append(d_dk)

        tl = d_dk.get("top_left") or {}
        bm = d_dk.get("bot_mid") or {}
        tr = d_dk.get("top_right") or {}
        c_top = max(int(tl.get("main_count", 2) or 2) + int(tl.get("add_count", 0) or 0), int(tr.get("main_count", 2) or 2) + int(tr.get("add_count", 0) or 0))
        c_bot = int(bm.get("main_count", 2) or 2) + int(bm.get("add_count", 0) or 0)
        c_tot = max(4, c_top + c_bot)
        d_max = max(int(tl.get("main_diam_mm", 14) or 14), int(bm.get("main_diam_mm", 14) or 14), int(tr.get("main_diam_mm", 14) or 14))
        if c_tot * (d_max ** 2) > best_cnt_sol * (best_d_sol ** 2):
            best_cnt_sol, best_d_sol = c_tot, d_max

    if tie_results and getattr(info, "soil", None) is not None:
        info.soil.tie_beam_rebar_count = int(best_cnt_sol)
        info.soil.tie_beam_rebar_diam_mm = int(best_d_sol)

    return neck_results, tie_results


def _run_all_step4_design(info: ProjectInfo, geom: BuildingGeometry, results: ProjectResults, ver: int) -> Dict[str, Any]:
    """Chạy đồng bộ 1 chạm toàn bộ chuỗi: (FEM Bước 3 nếu cũ) -> Sàn -> Dầm -> Cột -> Móng -> Cầu thang."""
    from core.analysis.building_analysis import analyze_full_building

    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    cur_sig = _compute_sync_sig(info, layers)
    struct_sig = _compute_structural_sig_p4(info, layers)

    # 1. Đảm bảo nội lực FEM Bước 3 đã mới nhất
    full_res = st.session_state.get("building_analysis")
    fem_recomputed = False
    if full_res is None or st.session_state.get("_p3_solved_sig") != struct_sig or _check_step3_sync_warnings(info, full_res):
        inc_wind = bool(st.session_state.get(f"p3_inc_wind_{ver}", True))
        use_wall = bool(st.session_state.get(f"p3_use_wall_{ver}", True))
        full_res = analyze_full_building(
            info=info,
            finishing_layers=layers,
            include_wind=inc_wind,
            use_wall_layout=use_wall,
        )
        st.session_state.building_analysis = full_res
        st.session_state._p3_solved_sig = struct_sig
        st.session_state._p3_solved_opts = (inc_wind, use_wall)
        st.session_state.pop("_p3_eq_cache_id", None)
        if full_res.frame_bundles:
            st.session_state.frame_bundle = next(iter(full_res.frame_bundles.values()))
        fem_recomputed = True

    # 2. Bản sàn BTCT (đồng bộ ô sàn từ Tab 1 + Preset hoàn thiện & tường ngăn Tab 2)
    expected_slabs, bay_key_map = _autogenerate_slabs_with_keys(info)
    prev_edge_map = {(s.story_name, s.id): s.edge_condition for s in (geom.slabs or [])}
    for sp in expected_slabs:
        if (sp.story_name, sp.id) in prev_edge_map:
            sp.edge_condition = prev_edge_map[(sp.story_name, sp.id)]
    geom.slabs = expected_slabs
    partition_load = 0.0
    bc_railing_load = 0.0

    story_tag_map = {st_cfg.name: make_story_tag(idx) for idx, st_cfg in enumerate(info.stories)}
    computed_slabs: List[Dict[str, Any]] = []
    for panel in geom.slabs:
        panel_layers = layers
        preset_lbl = "Mặc định"
        extra_part_gk = partition_load
        extra_dead_gk = 0.0
        qk_ov: float | None = None

        mapped = bay_key_map.get((panel.story_name, panel.id))
        if mapped is not None:
            s_idx, b_key, eff_area = mapped
            st_cfg = info.stories[s_idx]
            bay_cfg = info.get_bay_load_config(st_cfg, b_key)
            preset_lbl = bay_cfg.finishing_preset
            panel_layers = resolve_finishing_layers_for_preset(
                bay_cfg.finishing_preset,
                custom_presets=info.finishing_presets,
                fallback_layers=layers,
            )
            pw_res = calc_slab_partition_wall_equiv_load(
                info.get_bay_partition_walls(st_cfg, b_key),
                max(eff_area, 1e-6),
            )
            spec_gk_m2 = sum(
                max(0.0, float(sp.gk_kN))
                for sp in info.special_loads
                if sp.story_index == s_idx and sp.bay_key == b_key
            ) / max(eff_area, 1e-6)
            spec_qk_m2 = sum(
                max(0.0, float(sp.qk_kN))
                for sp in info.special_loads
                if sp.story_index == s_idx and sp.bay_key == b_key
            ) / max(eff_area, 1e-6)
            extra_part_gk += float(bay_cfg.partition_equiv_kN_m2) + float(pw_res["equiv_gk_kN_m2"])
            extra_dead_gk = float(bay_cfg.extra_dead_kN_m2) + float(spec_gk_m2)
            if bay_cfg.qk_override_kN_m2 >= 0.0:
                qk_ov = float(bay_cfg.qk_override_kN_m2) + float(spec_qk_m2)
            elif spec_qk_m2 > 0.0:
                base_qk = LIVE_LOAD_PRESETS.get(panel.usage, LIVE_LOAD_PRESETS["A1_PHONG_O"]).qk_kN_m2
                qk_ov = round(base_qk + float(spec_qk_m2), 3)

        call_kwargs: Dict[str, Any] = {
            "panel": panel,
            "concrete_grade": info.materials.concrete_grade,
            "rebar_grade": info.materials.slab_rebar_grade,
            "finishing_layers": panel_layers,
            "partition_load_kN_m2": round(extra_part_gk + (0.0 if "extra_dead_kN_m2" in _SLAB_DESIGN_PARAMS else extra_dead_gk), 3),
            "cantilever_edge_line_load_kN_m": bc_railing_load if panel.edge_condition == "cong_xon" else 0.0,
        }
        if "extra_dead_kN_m2" in _SLAB_DESIGN_PARAMS:
            call_kwargs["extra_dead_kN_m2"] = round(extra_dead_gk, 3)
        if "qk_override_kN_m2" in _SLAB_DESIGN_PARAMS and qk_ov is not None:
            call_kwargs["qk_override_kN_m2"] = qk_ov
        if "gamma_n" in _SLAB_DESIGN_PARAMS:
            call_kwargs["gamma_n"] = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

        d_sl = design_slab_panel(**call_kwargs).to_dict()
        s_tag = story_tag_map.get(panel.story_name, "")
        d_sl["full_panel_id"] = f"{d_sl['panel_id']}-{s_tag}" if s_tag and not d_sl["panel_id"].endswith(f"-{s_tag}") else d_sl["panel_id"]
        d_sl["finishing_preset"] = preset_lbl
        d_sl["partition_extra_gk_kN_m2"] = round(extra_part_gk + extra_dead_gk, 2)
        computed_slabs.append(d_sl)

    results.slab_results = computed_slabs
    reapply_saved_overrides(info, results, "slab")
    st.session_state.p4_slab_sync_sig = cur_sig

    # 3. Toàn bộ Dầm (DC + DD + DP) + Quy tắc Dầm liên tục
    designed_beams: List[Dict[str, Any]] = []
    for b_env in full_res.all_beam_envelopes:
        _t_kNm, _t_ctx = _calc_beam_balcony_torsion_kNm(info, b_env, layers, railing_line_load_kN_m=bc_railing_load)
        d_bm = design_beam(
            beam_id=b_env.member_id,
            story_name=b_env.story_name,
            span_m=b_env.span_m,
            b_mm=b_env.b_mm,
            h_mm=b_env.h_mm,
            M_left_neg_kNm=b_env.M_left_neg_kNm,
            M_mid_pos_kNm=b_env.M_mid_pos_kNm,
            M_right_neg_kNm=b_env.M_right_neg_kNm,
            V_max_kN=b_env.V_max_kN,
            concrete_grade=info.materials.concrete_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            T_max_kNm=_t_kNm,
            torsion_note_context=_t_ctx,
            M_left_pos_kNm=getattr(b_env, "M_left_pos_kNm", 0.0),
            M_right_pos_kNm=getattr(b_env, "M_right_pos_kNm", 0.0),
        ).to_dict()
        d_bm["beam_type"] = getattr(b_env, "beam_type", "Dầm chính")
        d_bm["axis_label"] = getattr(b_env, "axis_label", "")
        designed_beams.append(d_bm)
    apply_continuous_beam_design_rules(info, designed_beams)
    results.beam_results = designed_beams
    reapply_saved_overrides(info, results, "beam")
    st.session_state.p4_beam_sync_sig = cur_sig

    # 4. Toàn bộ Cột (2 phương X-Y)
    psi_val = float(st.session_state.get(f"p4_col_psi_{ver}", 0.8))
    results.column_results = [_design_column_two_directions(c_env, info, psi_val) for c_env in full_res.all_column_envelopes]
    reapply_saved_overrides(info, results, "column")
    st.session_state.p4_col_sync_sig = cur_sig

    # 4b. Thiết kế tự động Cổ móng (CM-...) & Hệ Đà kiềng (DK-... tại cốt ±0.00)
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, full_res, results.column_results, psi_val=psi_val)
    results.neck_column_results = nk_res
    results.tie_beam_results = dk_res

    # 5. Toàn bộ Móng (đồng bộ cổ cột T1, chiều dài cọc, γ_tb & phản lực Tab 2 + FEM)
    base_loads = compute_all_column_base_loads(info=info, finishing_layers=layers)
    base_loads_dicts = [x.to_dict() for x in base_loads]
    st.session_state.all_column_base_loads = base_loads_dicts
    use_fem_m_all = bool(st.session_state.get(f"f_use_fem_m_{ver}", True))
    sync_t1_cols_all = bool(st.session_state.get(f"f_sync_t1_cols_{ver}", True))
    def_col_b_all = int(st.session_state.get(f"f_col_b_{ver}", int(info.preliminary.col_b_mm)))
    def_col_h_all = int(st.session_state.get(f"f_col_h_{ver}", int(info.preliminary.col_h_mm)))
    fem_sup_map = ({r.axis_label: r for r in full_res.all_support_envelopes} if use_fem_m_all else {})
    m_ratio = float(st.session_state.get(f"f_m_ratio_{ver}", 0.06))
    pile_len = min(35.0, max(4.0, float(getattr(info.soil, "pile_length_m", 12.0) or 12.0)))
    gamma_tb = 20.0  # Dung trọng trung bình khối bê tông móng + đất đắp (TCVN 9362:2012)
    t1_story = info.stories[0] if info.stories else None
    pre = info.preliminary

    f_results: List[Dict[str, Any]] = []
    if info.soil.foundation_type == "Móng băng":
        for x_lbl in info.grid.x_labels:
            axis_cols = [c for c in base_loads_dicts if c["axis_id"].startswith(f"{x_lbl}-")]
            tot_n_std = sum(
                max(c["N_std_total_kN"], float(getattr(fem_sup_map.get(c["axis_id"]), "N_std_kN", 0.0)))
                if c["axis_id"] in fem_sup_map
                else c["N_std_total_kN"]
                for c in axis_cols
            )
            tot_n_des = sum(
                max(c["N_design_total_kN"], float(fem_sup_map[c["axis_id"]].N_max_kN))
                if c["axis_id"] in fem_sup_map
                else c["N_design_total_kN"]
                for c in axis_cols
            )
            f_id = make_foundation_id("Móng băng", x_lbl)
            avg_span = sum(info.grid.y_spans_m) / max(len(info.grid.y_spans_m), 1)
            d_f = design_strip_footing(
                f_id,
                f"Trục {x_lbl}",
                info.grid.total_length_m,
                avg_span,
                round(tot_n_std, 1),
                round(tot_n_des, 1),
                info.soil.soil_bearing_R0_kPa,
                info.soil.foundation_depth_m,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                info.materials.stirrup_rebar_grade,
                gamma_tb_kN_m3=gamma_tb,
            ).to_dict()
            d_f["col_neck_label"] = "Dầm móng băng"
            d_f["load_source"] = "Tab 2 + FEM"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)
    elif info.soil.foundation_type == "Móng đơn":
        for col in base_loads_dicts:
            ax_id = col["axis_id"]
            f_id = make_foundation_id("Móng đơn", ax_id)
            ax_b, ax_h = info.get_column_section_mm(t1_story, ax_id) if (sync_t1_cols_all and t1_story is not None) else (def_col_b_all, def_col_h_all)
            fem_r = fem_sup_map.get(ax_id)
            n_std_use = round(max(col["N_std_total_kN"], float(getattr(fem_r, "N_std_kN", 0.0))), 1) if fem_r else col["N_std_total_kN"]
            n_des_use = round(max(col["N_design_total_kN"], float(fem_r.N_max_kN)), 1) if fem_r else col["N_design_total_kN"]
            m_des_use, mx_des_u, my_des_u, mx_std_u, my_std_u = _extract_fnd_biaxial_moments(fem_r, n_des_use, m_ratio)
            d_f = design_isolated_footing(
                f_id,
                ax_id,
                n_std_use,
                n_des_use,
                m_des_use,
                ax_b,
                ax_h,
                info.soil.soil_bearing_R0_kPa,
                info.soil.foundation_depth_m,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                gamma_tb_kN_m3=gamma_tb,
                Mx_design_kNm=mx_des_u,
                My_design_kNm=my_des_u,
                Mx_std_kNm=mx_std_u,
                My_std_kNm=my_std_u,
            ).to_dict()
            d_f["col_neck_label"] = f"{ax_b}×{ax_h}"
            d_f["load_source"] = "Tab 2 + M_FEM" if fem_r is not None else "Tab 2 + M/N"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)
    else:
        for col in base_loads_dicts:
            ax_id = col["axis_id"]
            f_id = make_foundation_id("Móng cọc ép", ax_id)
            ax_b, ax_h = info.get_column_section_mm(t1_story, ax_id) if (sync_t1_cols_all and t1_story is not None) else (def_col_b_all, def_col_h_all)
            fem_r = fem_sup_map.get(ax_id)
            n_std_use = round(max(col["N_std_total_kN"], float(getattr(fem_r, "N_std_kN", 0.0))), 1) if fem_r else col["N_std_total_kN"]
            n_des_use = round(max(col["N_design_total_kN"], float(fem_r.N_max_kN)), 1) if fem_r else col["N_design_total_kN"]
            m_des_use, mx_des_u, my_des_u, _mxs, _mys = _extract_fnd_biaxial_moments(fem_r, n_des_use, m_ratio)
            d_f = design_pile_cap(
                f_id,
                ax_id,
                n_std_use,
                n_des_use,
                m_des_use,
                ax_b,
                ax_h,
                info.soil.pile_section_mm,
                info.soil.pile_capacity_kN,
                info.soil.foundation_depth_m,
                info.materials.concrete_grade,
                info.materials.main_rebar_grade,
                pile_len,
                Mx_design_kNm=mx_des_u,
                My_design_kNm=my_des_u,
                gamma_tb_kN_m3=20.0,
                N_min_design_kN=(float(getattr(fem_r, 'N_min_kN', n_des_use)) if fem_r is not None else None),
            ).to_dict()
            d_f["col_neck_label"] = f"{ax_b}×{ax_h}"
            d_f["load_source"] = "Tab 2 + M_FEM" if fem_r is not None else "Tab 2 + M/N"
            d_f["prelim_ref"] = _format_prelim_fnd_label(info, f_id)
            f_results.append(d_f)

    results.foundation_results = f_results
    reapply_saved_overrides(info, results, "foundation")
    st.session_state.p4_fnd_sync_sig = cur_sig

    # 6. Cầu thang bộ (nếu bật ở Tab 1)
    sw = info.stairwell
    if sw.enabled and info.stories:
        s0 = max(0, min(int(sw.start_story_index), len(info.stories) - 1))
        s1 = max(s0, min(int(sw.end_story_index), len(info.stories) - 1))
        st_height = float(max(info.stories[i].height_m for i in range(s0, s1 + 1)))
        bay_lx = float(info.grid.x_spans_m[sw.bay_ix])
        bay_ly = float(info.grid.y_spans_m[sw.bay_iy])
        raw_well = (bay_lx if sw.full_bay else float(sw.width_m)) if str(sw.span_direction).upper() == "Y" else (bay_ly if sw.full_bay else float(sw.length_m))
        well_w = round(min(4.8, max(1.8, float(raw_well))), 2)
        story_range_lbl = f"{info.stories[s0].name} → {info.stories[s1].name}"
        sel_stype = str(getattr(sw, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
        if sel_stype not in STAIR_TYPE_OPTIONS:
            sel_stype = "2_ve_chu_U"
        n_steps = int(sw.num_steps)
        dcn_h = int(sw.landing_beam_h_mm)
        res_st = design_staircase(
            stair_id="THANG-1",
            story_name=story_range_lbl,
            story_height_m=st_height,
            total_steps=n_steps,
            step_tread_mm=float(sw.tread_mm),
            flight_width_m=float(sw.flight_width_m),
            landing_width_m=float(sw.landing_width_m),
            stairwell_width_m=well_w,
            waist_thickness_mm=int(sw.waist_mm),
            concrete_grade=info.materials.concrete_grade,
            slab_rebar_grade=info.materials.slab_rebar_grade,
            main_rebar_grade=info.materials.main_rebar_grade,
            stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
            stair_type_code=sel_stype,
            landing_beam_h_mm=dcn_h,
            flight1_steps=int(getattr(sw, "flight1_steps", round(n_steps * 0.55))),
            middle_flight_steps=int(getattr(sw, "middle_flight_steps", 3)),
            gamma_n=float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0)),
        )
        d_st = res_st.to_dict()
        d_st["landing_beam_h_mm"] = dcn_h
        d_st["well_width_m"] = well_w
        d_st["_stair_sync_sig"] = _compute_stairwell_sync_sig(sw)
        d_st["bay_key"] = f"{sw.bay_ix}-{sw.bay_iy}"
        d_st["span_direction"] = sw.span_direction
        d_st["story_range"] = story_range_lbl
        results.stair_results = [d_st]
        reapply_saved_overrides(info, results, "stair")
    else:
        results.stair_results = []

    # Đánh dấu BOQ & cache xuất hồ sơ cần cập nhật lại theo kết quả mới
    st.session_state.pop("boq_sync_sig", None)
    st.session_state.pop("_p6_export_cache_sig", None)
    st.session_state.pop("_p6_export_cache_bundle", None)

    return {
        "fem_recomputed": fem_recomputed,
        "n_slabs": len(results.slab_results),
        "n_beams": len(results.beam_results),
        "n_cols": len(results.column_results),
        "n_fnds": len(results.foundation_results),
        "n_stairs": len(results.stair_results),
    }


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    geom: BuildingGeometry = st.session_state.geometry
    results: ProjectResults = st.session_state.results
    ver: int = st.session_state.get("project_version", 0)
    info.ensure_story_layouts()

    inject_workflow_css()
    st.header("4. Thiết kế, Bố trí Cốt thép & Thuyết minh Toàn công trình")
    render_input_auto_legend()

    _p4_layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    _p4_msig = _compute_sync_sig(info, _p4_layers)
    _p4_ssig = _compute_structural_sig_p4(info, _p4_layers)
    _p4_stair_ok = (not info.stairwell.enabled) or (
        bool(results.stair_results)
        and results.stair_results[0].get("_stair_sync_sig") in (None, _compute_stairwell_sync_sig(info.stairwell))
    )
    p4_is_done = (
        bool(results.slab_results)
        and bool(results.beam_results)
        and bool(results.column_results)
        and bool(results.foundation_results)
        and _p4_stair_ok
        and st.session_state.get("_p3_solved_sig") == _p4_ssig
        and st.session_state.get("p4_slab_sync_sig") == _p4_msig
        and st.session_state.get("p4_beam_sync_sig") == _p4_msig
        and st.session_state.get("p4_col_sync_sig") == _p4_msig
        and st.session_state.get("p4_fnd_sync_sig") == _p4_msig
    )

    failed_items = collect_failed_elements(info, results)
    res_sig_p4 = compute_step4_results_sig(results)
    fail_show_key = f"_p4_show_fail_panel_{ver}"
    fail_dismiss_key = f"_p4_fail_dismissed_sig_{ver}"
    fail_dismissed = bool(failed_items) and (st.session_state.get(fail_dismiss_key) == res_sig_p4)

    bar_l, bar_r = st.columns([1.40, 1.05], gap="small")
    with bar_l:
        render_action_button_marker(p4_is_done)
        if st.button(
            (
                "✅ Đã chạy đồng bộ toàn bộ Thiết kế Bước 4 (Đã khóa — tự mở khi dữ liệu thay đổi)"
                if p4_is_done
                else "🚀 Chạy đồng bộ toàn bộ Thiết kế Bước 4 (FEM → Sàn → Dầm → Cột → Móng → Thang)"
            ),
            type="primary",
            disabled=p4_is_done,
            use_container_width=True,
            key=f"p4_run_all_sync_{ver}",
        ):
            with st.spinner("Đang chạy đồng bộ toàn bộ cấu kiện kết cấu công trình..."):
                stat = _run_all_step4_design(info, geom, results, ver)
            st.session_state.pop(fail_dismiss_key, None)
            st.session_state[fail_show_key] = False
            n_fail_now = len(collect_failed_elements(info, results))
            fem_msg = "Đã tự cập nhật lại FEM Bước 3 • " if stat["fem_recomputed"] else ""
            warn_tail = (
                f" ⚠️ Phát hiện **{n_fail_now} cấu kiện KHÔNG ĐẠT** — bấm nút cảnh báo kế bên để xem nguyên nhân & nâng kích thước."
                if n_fail_now > 0
                else " ✅ Toàn bộ cấu kiện đều ĐẠT khả năng chịu tải!"
            )
            st.session_state["_p4_flash_msg"] = (
                f"{fem_msg}Hoàn tất đồng bộ 100%: **{stat['n_slabs']} ô sàn** · **{stat['n_beams']} đoạn dầm** · "
                f"**{stat['n_cols']} đoạn cột** · **{stat['n_fnds']} móng** · **{stat['n_stairs']} cầu thang**!{warn_tail}"
            )
            st.rerun()
        _p4_msg = st.session_state.pop("_p4_flash_msg", None)
        if _p4_msg:
            st.success(_p4_msg)
    with bar_r:
        if failed_items and not fail_dismissed:
            render_action_button_marker(False)
            if st.button(
                f"⚠️ Cảnh báo: {len(failed_items)} cấu kiện KHÔNG ĐẠT — Xem & Nâng kích thước",
                type="primary",
                use_container_width=True,
                key=f"p4_open_fail_adv_btn_{ver}",
            ):
                st.session_state[fail_show_key] = not st.session_state.get(fail_show_key, False)
                st.rerun()
        elif failed_items and fail_dismissed:
            render_action_button_marker(False)
            if st.button(
                f"🔴 Còn {len(failed_items)} cấu kiện KHÔNG ĐẠT (Đã ẩn) — Mở xem & Tăng tiết diện",
                use_container_width=True,
                key=f"p4_reopen_fail_adv_btn_{ver}",
            ):
                st.session_state.pop(fail_dismiss_key, None)
                st.session_state[fail_show_key] = True
                st.rerun()
        elif p4_is_done and not failed_items:
            render_action_button_marker(True)
            st.button(
                "✅ 100% Cấu kiện ĐẠT khả năng chịu lực (Đã khóa tăng tiết diện)",
                disabled=True,
                use_container_width=True,
                key=f"p4_all_ok_locked_btn_{ver}",
            )
        done_cnt = sum(
            [
                1 if results.slab_results else 0,
                1 if results.beam_results else 0,
                1 if results.column_results else 0,
                1 if results.foundation_results else 0,
                1 if (results.stair_results or not info.stairwell.enabled) else 0,
            ]
        )
        st.caption(
            f"📌 Trạng thái Bước 4: **{done_cnt}/5 hạng mục chính** đã có kết quả "
            f"(Sàn: {len(results.slab_results)} · Dầm: {len(results.beam_results)} · "
            f"Cột: {len(results.column_results)} · Móng: {len(results.foundation_results)} · "
            f"Thang: {len(results.stair_results)})."
        )

    render_step4_failure_advisor_panel(info, results, failed_items, res_sig_p4, ver)

    if done_cnt > 0:
        render_building_3d_expander(
            info,
            key_prefix=f"p4_status3d_{ver}",
            results=results,
            default_color_mode="status",
            expanded=False,
        )

    tab_labels = [
        "📐 Bản sàn BTCT",
        "➖ Toàn bộ Dầm (DC + DD + DP)",
        "▮ Toàn bộ Cột (2 phương)",
        "🏗️ Móng, Thang & Cấu kiện phụ",
    ]
    active_tab = render_lazy_tab_bar(tab_labels, key=f"nhapho_p4_nav_{ver}")

    if active_tab == tab_labels[0]:
        _render_slab_design_tab()
    elif active_tab == tab_labels[1]:
        _render_beam_design_tab()
    elif active_tab == tab_labels[2]:
        _render_column_design_tab()
    else:
        _render_found_stair_aux_tab()

    # Thanh Xác nhận đồng bộ Đỏ <-> Xanh cho Bước 4 -> Mở khóa Bước 5 (5. Bóc Khối Lượng BOQ/BBS)
    _p4_wf_payload = {
        "model_sig": _p4_msig,
        "struct_sig": _p4_ssig,
        "results_sig": res_sig_p4,
        "n_failed": len(failed_items),
    }
    if p4_is_done:
        def _on_p4_invalidated(_inv_list: list) -> None:
            st.session_state.pop("boq_sync_sig", None)
            st.session_state.pop("_p6_dl_done", None)

        render_confirm_and_nav_bar(
            node_id="step4",
            current_payload=_p4_wf_payload,
            confirm_label="Xác nhận Cốt thép & Đồng bộ sang BOQ",
            next_label="Tiếp tục: 5. BOQ",
            prev_label="◀ Quay lại: 3. Nội lực",
            dirty_warning_text=(
                "⚠️ <b>Kết quả thiết kế thép/móng hoặc tiết diện vừa thay đổi!</b> "
                "Vui lòng nhấn lại nút <b>«Xác nhận Cốt thép & Đồng bộ sang BOQ»</b> "
                "để đồng bộ trước khi sang Bước 5."
            ),
            on_confirm=None,
            on_invalidate_downstream=_on_p4_invalidated,
        )
    else:
        from ui.workflow_ui import apply_workflow_navigation

        _st4_status = evaluate_node_status("step4", _p4_wf_payload)
        st.markdown("---")
        if _st4_status == "dirty" or done_cnt > 0:
            st.markdown(
                '<div class="ng-dirty-banner">'
                "⚠️ <b>Thiết kế Bước 4 chưa đủ 5/5 hạng mục hoặc mô hình Bước 1–3 vừa thay đổi!</b> "
                "Nhấn nút <b>«Chạy đồng bộ Cốt thép & Xác nhận sang BOQ»</b> bên dưới để hoàn tất và mở khóa Bước 5."
                "</div>",
                unsafe_allow_html=True,
            )
        _c4_prev, _c4_conf, _c4_next = st.columns([1.0, 1.35, 1.0], gap="small")
        with _c4_prev:
            st.button(
                "◀ Quay lại: 3. Nội lực",
                key="nav_prev_step4_incomplete",
                use_container_width=True,
                on_click=apply_workflow_navigation,
                args=("step3",),
            )
        with _c4_conf:
            st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                "● Chạy đồng bộ Cốt thép & Xác nhận sang BOQ",
                key="confirm_run_btn_step4",
                use_container_width=True,
            ):
                with st.spinner("Đang chạy đồng bộ toàn bộ Thiết kế Bước 4..."):
                    _run_all_step4_design(info, geom, results, ver)
                _new_res_sig = compute_step4_results_sig(results)
                _new_failed = collect_failed_elements(info, results)
                commit_node(
                    "step4",
                    {
                        "model_sig": _compute_sync_sig(info, _p4_layers),
                        "struct_sig": _compute_structural_sig_p4(info, _p4_layers),
                        "results_sig": _new_res_sig,
                        "n_failed": len(_new_failed),
                    },
                    invalidate_downstream=True,
                )
                st.session_state["_p4_flash_msg"] = (
                    "✅ Đã chạy xong và xác nhận đồng bộ Bước 4 — Bước **5. BOQ** đã mở khóa!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _c4_next:
            st.markdown('<span class="ng-btn-red-locked" style="display:none"></span>', unsafe_allow_html=True)
            st.button(
                "🔒 Tiếp tục: 5. BOQ",
                key="nav_next_step4_locked",
                disabled=True,
                use_container_width=True,
            )
