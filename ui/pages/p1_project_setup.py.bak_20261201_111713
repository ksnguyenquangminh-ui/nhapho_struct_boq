"""Trang 1: Thông tin công trình, Vật liệu, Lưới trục chuẩn chung, Mặt bằng Dầm-Sàn-Cầu thang & Sơ bộ Tiết diện."""

import copy
import hashlib
import json
import re
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st
from ui.components.foundation_plan_2d import render_foundation_plan_editor
from ui.components.model_3d_viewer import render_building_3d_expander, render_building_3d_inline
from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc
from core.geotech_soil import (
    TCVN9362_SOIL_PRESETS,
    build_geotech_template_csv,
    build_geotech_template_xlsx,
    calc_bearing_from_geotech,
    calc_pile_capacity_spt,
    get_default_geotech_layers,
    parse_geotech_upload,
)
from models.project_model import BUILDING_GRADE_OPTIONS, BUILDING_GRADE_ORDER, classify_building_grade_tt34

from config.standards_registry import get_project_standards_registry
from config.load_standards import (
    IMPORTANCE_FACTORS,
    LIVE_LOAD_PRESETS,
    TERRAIN_DESCRIPTIONS,
    WIND_ZONES_W0_DAN_M2,
)
from config.materials import (
    CONCRETE_GRADES,
    REBAR_GRADES,
    calc_alpha_R,
    calc_xi_R,
    get_concrete,
    get_rebar,
)
from core.design.preliminary_sizing import (
    DetailedPreliminaryElement,
    PreliminarySizingReport,
    apply_detailed_preliminary_to_project,
    calc_preliminary_sizing,
)
from core.design.stair_design import STAIR_TYPE_OPTIONS, calc_stairwell_plan_loads
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import (
    get_story_scope_note,
    get_story_slab_level_name,
    make_default_story_name,
    BAY_MODES,
    BEAM_TYPES,
    STAIR_ANCHORS,
    ProjectInfo,
    StoryBeam,
    StoryConfig,
    generate_default_bay_modes,
    generate_default_story_beams,
    generate_default_walls,
    make_beam_full_id,
    make_column_axis_id,
    make_column_full_id,
    make_slab_panel_id,
    make_story_tag,
)
from ui.ui_helpers import (
    compute_prelim_sync_state,
    evaluate_size_status,
    render_apply_sync_banner,
    render_input_auto_legend,
    render_lazy_tab_bar,
    render_zone_header,
)
from utils.calc_notes import build_column_k_factor_memo, build_preliminary_glossary_memo
from utils.plotting import plot_ground_tie_beam_plan, plot_master_grid_elevation, plot_master_grid_plan, plot_story_framing_plan

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _parse_spans(raw_text: str, fallback: List[float]) -> List[float]:
    try:
        vals = [float(x.strip().replace(",", ".")) for x in raw_text.split(";") if x.strip()]
        if not vals or any(v <= 0 for v in vals):
            return fallback
        return vals
    except ValueError:
        return fallback


def _parse_int_opt(val: object, fallback: int) -> int:
    try:
        s = str(val).strip()
        if not s or s == "—":
            return int(fallback)
        return int(float(s))
    except (ValueError, TypeError):
        return int(fallback)


def _build_str_options(base_vals: List[int], extra_vals: List[int]) -> List[str]:
    merged = sorted({int(v) for v in base_vals + extra_vals if int(v) > 0})
    return [str(v) for v in merged]


def _compute_prelim_cache_key(info: ProjectInfo, k_ecc: float, layers: List[Any]) -> str:
    """Tạo mã băm nhẹ cho toàn bộ dữ liệu đầu vào sơ bộ để cache calc_preliminary_sizing không lệch dữ liệu."""
    layer_sig = [
        (
            getattr(ly, "name", ""),
            getattr(ly, "thickness_mm", 0),
            getattr(ly, "unit_weight_kN_m3", 0),
        )
        for ly in (layers or [])
    ]
    payload = {
        "info": info.to_dict(),
        "k_ecc": round(float(k_ecc), 3),
        "layers": layer_sig,
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _get_cached_prelim_report(
    info: ProjectInfo,
    layers: List[Any],
    k_ecc: float,
) -> PreliminarySizingReport:
    """Trả về báo cáo sơ bộ đã cache nếu dữ liệu đầu vào chưa đổi, giúp thao tác Tab 6 tức thì."""
    cache_key = _compute_prelim_cache_key(info, k_ecc, layers)
    if (
        st.session_state.get("_prelim_cache_key") == cache_key
        and st.session_state.get("_prelim_cache_report") is not None
    ):
        return st.session_state["_prelim_cache_report"]

    rep = calc_preliminary_sizing(info, finishing_layers=layers, k_col_eccentricity=k_ecc)
    st.session_state["_prelim_cache_key"] = cache_key
    st.session_state["_prelim_cache_report"] = rep
    return rep


def _invalidate_prelim_cache() -> None:
    st.session_state.pop("_prelim_cache_key", None)
    st.session_state.pop("_prelim_cache_report", None)


def _render_prelim_category_tab(
    cat_key: str,
    elements: List[DetailedPreliminaryElement],
    draft: Dict[str, Tuple[int, int]],
    ver: int,
    prev_rev: int,
    foundation_type: str = "Móng cọc ép",
    show_batch_assign: bool = True,
) -> bool:
    """Hiển thị bảng liệt kê đầy đủ cấu kiện theo nhóm (Sàn / Dầm / Cột / Móng)."""
    if not elements:
        st.info("Hiện chưa có cấu kiện nào trong nhóm này.")
        return False

    story_opts = ["Tất cả"] + list(dict.fromkeys(el.story_tag for el in elements))
    sub_opts = ["Tất cả"] + list(dict.fromkeys(el.sub_type for el in elements))

    if cat_key == "fnd":
        flt_story = "Tất cả"
        flt_sub = "Tất cả"
        filtered = list(elements)
    else:
        fc1, fc2, fc3 = st.columns([1.2, 1.2, 1.6])
        with fc1:
            flt_story = st.selectbox(
                "✍️ Lọc theo tầng",
                story_opts,
                key=f"pre_flt_st_{cat_key}_{ver}",
            )
        with fc2:
            flt_sub = st.selectbox(
                "✍️ Lọc theo loại cấu kiện",
                sub_opts,
                key=f"pre_flt_sub_{cat_key}_{ver}",
            )
        filtered = [
            el
            for el in elements
            if (flt_story == "Tất cả" or el.story_tag == flt_story)
            and (flt_sub == "Tất cả" or el.sub_type == flt_sub)
        ]
        with fc3:
            st.write("")
            st.caption(f"🤖 Đang hiển thị **{len(filtered)} / {len(elements)}** cấu kiện trong nhóm.")

    if not filtered:
        st.info("Không có cấu kiện nào khớp với bộ lọc đang chọn.")
        return False

    extra_b = [el.rec_b_mm for el in filtered] + [draft[el.uid][0] for el in filtered]
    extra_h = [el.rec_h_mm for el in filtered] + [draft[el.uid][1] for el in filtered]

    if cat_key == "slab":
        b_col_label = None
        h_col_label = "✍️ Chọn dày h (mm)"
        b_opts: List[str] = []
        h_opts = _build_str_options([80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250], extra_h)
        eval_mode = "slab"
    elif cat_key == "beam":
        b_col_label = "✍️ Chọn b (mm)"
        h_col_label = "✍️ Chọn h (mm)"
        b_opts = _build_str_options([150, 180, 200, 220, 250, 300, 350, 400], extra_b)
        h_opts = _build_str_options([200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800], extra_h)
        eval_mode = "section"
    elif cat_key == "col":
        b_col_label = "✍️ Chọn b (mm)"
        h_col_label = "✍️ Chọn h (mm)"
        b_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500], extra_b)
        h_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500, 600, 700], extra_h)
        eval_mode = "section"
    else:
        if foundation_type == "Móng cọc ép":
            b_col_label = "✍️ Chọn số cọc"
            h_col_label = "✍️ Chọn H đài (mm)"
            b_opts = _build_str_options([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], extra_b)
            h_opts = _build_str_options([500, 600, 650, 700, 750, 800, 850, 900, 1000, 1100, 1200], extra_h)
            eval_mode = "pile"
        elif foundation_type == "Móng băng":
            b_col_label = "✍️ Chọn bề rộng B (mm)"
            h_col_label = "✍️ Chọn chiều cao H (mm)"
            b_opts = _build_str_options([800, 900, 1000, 1100, 1200, 1400, 1500, 1600, 1800, 2000, 2200, 2500], extra_b)
            h_opts = _build_str_options([350, 400, 450, 500, 550, 600, 650, 700, 800, 900, 1000], extra_h)
            eval_mode = "spread"
        else:
            b_col_label = "✍️ Chọn cạnh B (mm)"
            h_col_label = "✍️ Chọn cạnh L (mm)"
            b_opts = _build_str_options(
                [1000, 1100, 1200, 1300, 1400, 1500, 1600, 1800, 2000, 2200, 2400, 2600, 2800, 3000],
                extra_b,
            )
            h_opts = _build_str_options(
                [1000, 1100, 1200, 1300, 1400, 1500, 1600, 1800, 2000, 2200, 2400, 2600, 2800, 3000],
                extra_h,
            )
            eval_mode = "spread"

    if show_batch_assign:
        with st.expander(f"⚡ Gán nhanh kích thước cho {len(filtered)} cấu kiện đang hiển thị", expanded=False):
            if b_col_label is None:
                bc1, bc2, bc3 = st.columns([1.2, 1.4, 1.4])
                with bc1:
                    def_h = str(max(el.rec_h_mm for el in filtered))
                    batch_h = st.selectbox(
                        h_col_label,
                        h_opts,
                        index=h_opts.index(def_h) if def_h in h_opts else 0,
                        key=f"batch_h_{cat_key}_{ver}_{flt_story}_{flt_sub}",
                    )
                with bc2:
                    st.write("")
                    if st.button(
                        f"⚡ Gán cho {len(filtered)} ô đang lọc",
                        use_container_width=True,
                        key=f"btn_batch_apply_{cat_key}_{ver}",
                    ):
                        for el in filtered:
                            draft[el.uid] = (0, int(batch_h))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
                with bc3:
                    st.write("")
                    if st.button(
                        "🔄 Đưa nhóm lọc về Đề xuất",
                        use_container_width=True,
                        key=f"btn_batch_rec_{cat_key}_{ver}",
                    ):
                        for el in filtered:
                            draft[el.uid] = (0, int(el.rec_h_mm))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
            else:
                bc1, bc2, bc3, bc4 = st.columns([1.0, 1.0, 1.3, 1.3])
                def_b = str(max(el.rec_b_mm for el in filtered))
                def_h = str(max(el.rec_h_mm for el in filtered))
                with bc1:
                    batch_b = st.selectbox(
                        b_col_label,
                        b_opts,
                        index=b_opts.index(def_b) if def_b in b_opts else 0,
                        key=f"batch_b_{cat_key}_{ver}_{flt_story}_{flt_sub}",
                    )
                with bc2:
                    batch_h = st.selectbox(
                        h_col_label,
                        h_opts,
                        index=h_opts.index(def_h) if def_h in h_opts else 0,
                        key=f"batch_h_{cat_key}_{ver}_{flt_story}_{flt_sub}",
                    )
                with bc3:
                    st.write("")
                    if st.button(
                        f"⚡ Gán cho {len(filtered)} cấu kiện lọc",
                        use_container_width=True,
                        key=f"btn_batch_apply_{cat_key}_{ver}",
                    ):
                        for el in filtered:
                            draft[el.uid] = (int(batch_b), int(batch_h))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
                with bc4:
                    st.write("")
                    if st.button(
                        "🔄 Đưa nhóm lọc về Đề xuất",
                        use_container_width=True,
                        key=f"btn_batch_rec_{cat_key}_{ver}",
                    ):
                        for el in filtered:
                            draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()

    rows = []
    for el in filtered:
        ch_b, ch_h = draft[el.uid]
        status_txt = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode=eval_mode)
        row_dict = {
            "🤖 Cấu kiện": el.element_id,
            "🤖 Tầng": el.story_tag,
            "🤖 Loại": el.sub_type,
            "🤖 Vị trí / Thông số tự lấy": f"{el.location_desc} • {el.auto_input_summary}",
            "🤖 Hệ thống đề xuất": el.rec_label,
        }
        if b_col_label is not None:
            row_dict[b_col_label] = str(ch_b)
        row_dict[h_col_label] = str(ch_h)
        row_dict["🤖 Đối chiếu TCVN"] = status_txt
        rows.append(row_dict)

    disabled_cols = [
        "🤖 Cấu kiện",
        "🤖 Tầng",
        "🤖 Loại",
        "🤖 Vị trí / Thông số tự lấy",
        "🤖 Hệ thống đề xuất",
        "🤖 Đối chiếu TCVN",
    ]
    col_cfg = {
        h_col_label: st.column_config.SelectboxColumn(
            options=h_opts,
            required=True,
            help="Ô NGƯỜI DÙNG CHỌN: nhấp để đổi kích thước theo thực tế thi công.",
        ),
    }
    if b_col_label is not None:
        col_cfg[b_col_label] = st.column_config.SelectboxColumn(
            options=b_opts,
            required=True,
            help="Ô NGƯỜI DÙNG CHỌN: nhấp để đổi bề rộng / số cọc theo thực tế thi công.",
        )

    ed_key = f"pre_ed_{cat_key}_{ver}_{prev_rev}_{flt_story}_{flt_sub}_{foundation_type}"
    edited_df = st.data_editor(
        pd.DataFrame(rows),
        use_container_width=True,
        hide_index=True,
        disabled=disabled_cols,
        column_config=col_cfg,
        key=ed_key,
    )

    changed = False
    for idx_row, (_, row) in enumerate(edited_df.iterrows()):
        el = filtered[idx_row]
        old_b, old_h = draft[el.uid]
        new_b = _parse_int_opt(row[b_col_label], old_b) if b_col_label is not None else 0
        new_h = _parse_int_opt(row[h_col_label], old_h)
        if new_b != old_b or new_h != old_h:
            draft[el.uid] = (new_b, new_h)
            changed = True

    return changed


@_fragment
def _render_tab_framing_fragment(info: ProjectInfo, ver: int) -> None:
    """
    Fragment độc lập cho Tab 4 (Mặt bằng Dầm – Sàn & Ô Cầu thang):
    Tường xây trên dầm & tường ngăn trên sàn được quản lý tập trung tại Bước 2 (Tải trọng).
    """
    lrev: int = st.session_state.get("layout_rev", 0)
    render_zone_header(
        "Thiết lập Mặt bằng Kết cấu Dầm – Sàn & Ô Cầu thang từng tầng",
        "mixed",
        "Cột 🤖 chỉ đọc; cột ✍️ chỉnh sửa; tích ✨ Soi để phát sáng cấu kiện • Tường xây khai báo tập trung tại Bước 2",
    )
    story_names = [s.name for s in info.stories]

    top_c1, top_c2, top_c3 = st.columns([1.4, 1.4, 1.2])
    with top_c1:
        sel_s_idx = st.selectbox(
            "✍️ Chọn tầng thiết kế mặt bằng kết cấu:",
            range(len(story_names)),
            format_func=lambda i: f"Tầng {i + 1}: {story_names[i]} (H={info.stories[i].height_m}m)",
            key=f"tab4_sel_story_{ver}",
        )
    story = info.stories[sel_s_idx]

    with top_c2:
        copy_src_opts = [i for i in range(len(story_names)) if i != sel_s_idx]
        src_idx = (
            st.selectbox(
                "✍️ Sao chép Dầm – Sàn – Tải ô sàn từ tầng:",
                copy_src_opts,
                format_func=lambda i: story_names[i],
                key=f"copy_src_{ver}_{sel_s_idx}",
            )
            if copy_src_opts
            else None
        )

    with top_c3:
        st.write("")
        btn_c1, btn_c2 = st.columns(2)
        with btn_c1:
            if src_idx is not None and st.button("📋 Chép sang", use_container_width=True, key=f"btn_copy_{ver}_{sel_s_idx}"):
                src_s = info.stories[src_idx]
                story.bay_modes = copy.deepcopy(src_s.bay_modes)
                story.bay_thickness_mm = copy.deepcopy(src_s.bay_thickness_mm)
                story.bay_loads = copy.deepcopy(src_s.bay_loads)
                story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                story.column_sections = copy.deepcopy(src_s.column_sections)
                story.beams = copy.deepcopy(src_s.beams)
                story.walls = copy.deepcopy(src_s.walls)
                story.front_cantilever_m = src_s.front_cantilever_m
                story.rear_cantilever_m = src_s.rear_cantilever_m
                story.front_cantilever_h_mm = src_s.front_cantilever_h_mm
                story.rear_cantilever_h_mm = src_s.rear_cantilever_h_mm
                info.ensure_story_layouts()
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.session_state.tab4_flash = f"Đã chép mặt bằng từ {src_s.name} sang {story.name}."
                st.rerun()
        with btn_c2:
            if st.button(
                "🔄 Mẫu chuẩn",
                use_container_width=True,
                help="Khôi phục Dầm – Sàn chuẩn cho tầng này",
                key=f"btn_reset_st_{ver}_{sel_s_idx}",
            ):
                preset = "roof" if story.is_roof else "typical"
                story.bay_modes = generate_default_bay_modes(info.grid, is_roof=story.is_roof)
                story.bay_thickness_mm = {k: int(info.preliminary.slab_h_mm) for k in story.bay_modes}
                story.beams = generate_default_story_beams(info.grid, info.preliminary)
                story.walls = generate_default_walls(info.grid, preset=preset)
                info.ensure_story_layouts()
                _invalidate_prelim_cache()
                st.session_state.layout_rev = lrev + 1
                st.rerun()

    t4_msg = st.session_state.pop("tab4_flash", None)
    if t4_msg:
        st.success(t4_msg)

    hl_b_key = f"hl_beams_{ver}_{sel_s_idx}"
    hl_s_key = f"hl_bays_{ver}_{sel_s_idx}"
    hl_c_key = f"hl_cants_{ver}_{sel_s_idx}"
    if hl_b_key not in st.session_state:
        st.session_state[hl_b_key] = set()
    if hl_s_key not in st.session_state:
        st.session_state[hl_s_key] = set()
    if hl_c_key not in st.session_state:
        st.session_state[hl_c_key] = set()

    bay_choices = []
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            lbl_bay = (
                f"Ô ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}) × "
                f"({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}) [{lx:.1f}×{ly:.1f}m]"
            )
            bay_choices.append((ix, iy, lbl_bay))

    edit_col, plot_col = st.columns([1.25, 1.1])

    with edit_col:
        sub_opts = ["➖ Hệ Dầm tầng", "🟦 Ô Sàn & Ban công", "🪜 Ô Cầu thang"]
        active_sub = render_lazy_tab_bar(sub_opts, key=f"nhapho_t4_subnav_{ver}")

        # --- SUB-TAB 1: HỆ DẦM CHÍNH, DẦM DỌC & THÊM DẦM PHỤ ---
        if active_sub == sub_opts[0]:
            st.markdown(
                f"**Danh sách Dầm sàn — {story.name}** "
                "*(tích cột `✨ Soi` để làm phát sáng dầm trên bản vẽ)*"
            )
            cur_hl_beams = st.session_state[hl_b_key]
            df_beams = pd.DataFrame(
                [
                    {
                        "✨ Soi": b.beam_id in cur_hl_beams,
                        "✍️ Ký hiệu": b.label,
                        "🤖 ID": b.beam_id,
                        "✍️ Loại dầm": b.beam_type,
                        "🤖 Dài (m)": b.length_m,
                        "✍️ b (mm)": b.b_mm,
                        "✍️ h (mm)": b.h_mm,
                        "✍️ Vẽ dầm": b.active,
                    }
                    for b in story.beams
                ]
            )
            edited_beams = st.data_editor(
                df_beams,
                use_container_width=True,
                hide_index=True,
                disabled=["🤖 ID", "🤖 Dài (m)"],
                column_config={
                    "✨ Soi": st.column_config.CheckboxColumn(
                        help="Tích để làm phát sáng dầm này bằng màu vàng neon trên mặt bằng",
                        width="small",
                    ),
                    "✍️ Loại dầm": st.column_config.SelectboxColumn(options=BEAM_TYPES),
                    "✍️ b (mm)": st.column_config.NumberColumn(min_value=100, max_value=400, step=10),
                    "✍️ h (mm)": st.column_config.NumberColumn(min_value=150, max_value=800, step=50),
                },
                key=f"beams_ed_{ver}_{sel_s_idx}_{lrev}",
            )
            b_by_id = {b.beam_id: b for b in story.beams}
            new_hl_beams = set()
            for _, row in edited_beams.iterrows():
                bid = str(row["🤖 ID"])
                if bool(row["✨ Soi"]):
                    new_hl_beams.add(bid)
                bm = b_by_id.get(bid)
                if bm is not None:
                    bm.label = str(row["✍️ Ký hiệu"]).strip() or bm.label
                    bm.beam_type = str(row["✍️ Loại dầm"])
                    bm.b_mm = int(row["✍️ b (mm)"])
                    bm.h_mm = int(row["✍️ h (mm)"])
                    bm.active = bool(row["✍️ Vẽ dầm"])
            st.session_state[hl_b_key] = new_hl_beams

            st.markdown("**➕ Thêm Dầm phụ vào ô sàn (`✍️ Người dùng nhập`)**")
            sb1, sb2 = st.columns(2)
            with sb1:
                sel_bay_i = st.selectbox(
                    "✍️ Chọn ô sàn đặt dầm phụ:",
                    range(len(bay_choices)),
                    format_func=lambda i: bay_choices[i][2],
                    key=f"sb_bay_{ver}_{sel_s_idx}",
                )
                sb_dir = st.radio(
                    "✍️ Phương dầm phụ:",
                    ["X", "Y"],
                    horizontal=True,
                    format_func=lambda d: "Ngang (song song X)" if d == "X" else "Dọc (song song Y)",
                    key=f"sb_dir_{ver}_{sel_s_idx}",
                )

            b_ix, b_iy, _ = bay_choices[sel_bay_i]
            span_perp = info.grid.y_spans_m[b_iy] if sb_dir == "X" else info.grid.x_spans_m[b_ix]

            with sb2:
                sb_offset = st.number_input(
                    f"✍️ Khoảng cách từ mép đầu ô (m, max {max(0.4, span_perp - 0.3):.1f}m):",
                    min_value=0.3,
                    max_value=max(0.4, round(span_perp - 0.3, 2)),
                    value=round(span_perp / 2.0, 2),
                    step=0.1,
                    key=f"sb_off_{ver}_{sel_s_idx}_{b_ix}_{b_iy}_{sb_dir}",
                )
                sz1, sz2 = st.columns(2)
                with sz1:
                    sb_b = st.selectbox("✍️ b phụ (mm)", [150, 200, 220, 250], index=1, key=f"sb_b_{ver}_{sel_s_idx}")
                with sz2:
                    sb_h = st.selectbox("✍️ h phụ (mm)", [250, 300, 350, 400], index=1, key=f"sb_h_{ver}_{sel_s_idx}")

            act_sb1, act_sb2 = st.columns(2)
            with act_sb1:
                if st.button("➕ Thêm Dầm phụ", use_container_width=True, type="primary", key=f"btn_add_dp_{ver}_{sel_s_idx}"):
                    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
                    if sb_dir == "X":
                        x1, y1 = xs[b_ix], round(ys[b_iy] + sb_offset, 3)
                        x2, y2 = xs[b_ix + 1], y1
                    else:
                        x1, y1 = round(xs[b_ix] + sb_offset, 3), ys[b_iy]
                        x2, y2 = x1, ys[b_iy + 1]

                    sec_count = sum(1 for b in story.beams if b.is_secondary) + 1
                    story.beams.append(
                        StoryBeam(
                            beam_id=f"DP-{sel_s_idx}-{sec_count}-{lrev}",
                            label=f"DP{sec_count}",
                            beam_type="Dầm phụ",
                            x1_m=x1,
                            y1_m=y1,
                            x2_m=x2,
                            y2_m=y2,
                            b_mm=int(sb_b),
                            h_mm=int(sb_h),
                            active=True,
                            is_secondary=True,
                        )
                    )
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()

            sec_list = [b for b in story.beams if b.is_secondary]
            with act_sb2:
                if sec_list and st.button("🗑️ Xóa dầm phụ gần nhất", use_container_width=True, key=f"btn_del_dp_{ver}_{sel_s_idx}"):
                    last_id = sec_list[-1].beam_id
                    story.beams = [b for b in story.beams if b.beam_id != last_id]
                    st.session_state[hl_b_key].discard(last_id)
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()

        # --- SUB-TAB 2: Ô SÀN, CHIỀU DÀY TỪNG Ô & BAN CÔNG ---
        elif active_sub == sub_opts[1]:
            st.markdown(f"**1. Ban công / Ô văng — {story.name} (`✍️ Người dùng nhập`)**")
            cur_hl_cants = set(st.session_state[hl_c_key])
            bc1, bc2 = st.columns(2)
            with bc1:
                story.front_cantilever_m = st.number_input(
                    "✍️ Ban công mặt tiền (phía trục A, m)",
                    min_value=0.0,
                    max_value=2.5,
                    value=float(story.front_cantilever_m),
                    step=0.1,
                    key=f"fc_{ver}_{sel_s_idx}_{lrev}",
                )
                if story.front_cantilever_m > 0:
                    fc_sub1, fc_sub2 = st.columns([1.1, 1.0])
                    with fc_sub1:
                        story.front_cantilever_h_mm = int(
                            st.number_input(
                                "✍️ Dày BC trước (mm)",
                                min_value=80,
                                max_value=250,
                                value=int(story.front_cantilever_h_mm),
                                step=10,
                                key=f"fch_{ver}_{sel_s_idx}_{lrev}",
                            )
                        )
                    with fc_sub2:
                        st.write("")
                        if st.checkbox(
                            "✨ Soi BC trước",
                            value=("front" in cur_hl_cants),
                            key=f"hl_fc_{ver}_{sel_s_idx}_{lrev}",
                        ):
                            cur_hl_cants.add("front")
                        else:
                            cur_hl_cants.discard("front")
                else:
                    cur_hl_cants.discard("front")
            with bc2:
                story.rear_cantilever_m = st.number_input(
                    "✍️ Ban công mặt hậu (phía trục cuối, m)",
                    min_value=0.0,
                    max_value=2.5,
                    value=float(story.rear_cantilever_m),
                    step=0.1,
                    key=f"rc_{ver}_{sel_s_idx}_{lrev}",
                )
                if story.rear_cantilever_m > 0:
                    rc_sub1, rc_sub2 = st.columns([1.1, 1.0])
                    with rc_sub1:
                        story.rear_cantilever_h_mm = int(
                            st.number_input(
                                "✍️ Dày BC sau (mm)",
                                min_value=80,
                                max_value=250,
                                value=int(story.rear_cantilever_h_mm),
                                step=10,
                                key=f"rch_{ver}_{sel_s_idx}_{lrev}",
                            )
                        )
                    with rc_sub2:
                        st.write("")
                        if st.checkbox(
                            "✨ Soi BC sau",
                            value=("rear" in cur_hl_cants),
                            key=f"hl_rc_{ver}_{sel_s_idx}_{lrev}",
                        ):
                            cur_hl_cants.add("rear")
                        else:
                            cur_hl_cants.discard("rear")
                else:
                    cur_hl_cants.discard("rear")
            st.session_state[hl_c_key] = cur_hl_cants

            st.markdown(
                f"**2. Trạng thái & Chiều dày từng Ô sàn — {story.name}** "
                "*(tích `✨ Soi` để làm phát sáng ô sàn trên bản vẽ)*"
            )
            cur_hl_bays = st.session_state[hl_s_key]
            bay_rows = []
            for ix, lx in enumerate(info.grid.x_spans_m):
                x_pair = f"{info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}"
                for iy, ly in enumerate(info.grid.y_spans_m):
                    y_pair = f"{info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                    k_b = f"{ix}-{iy}"
                    bay_rows.append(
                        {
                            "✨ Soi": k_b in cur_hl_bays,
                            "🤖 Vị trí trục": f"({x_pair}) × ({y_pair})",
                            "🤖 Mã ô": k_b,
                            "🤖 Kích thước (m)": f"{lx:.2f} × {ly:.2f}",
                            "✍️ Trạng thái": info.get_bay_mode(story, ix, iy),
                            "✍️ Dày h (mm)": info.get_bay_thickness_mm(story, ix, iy),
                        }
                    )

            edited_bays = st.data_editor(
                pd.DataFrame(bay_rows),
                use_container_width=True,
                hide_index=True,
                disabled=["🤖 Mã ô", "🤖 Vị trí trục", "🤖 Kích thước (m)"],
                column_config={
                    "✨ Soi": st.column_config.CheckboxColumn(
                        help="Tích để làm phát sáng ô sàn này bằng màu xanh ngọc neon trên mặt bằng",
                        width="small",
                    ),
                    "✍️ Trạng thái": st.column_config.SelectboxColumn(options=BAY_MODES),
                    "✍️ Dày h (mm)": st.column_config.NumberColumn(min_value=80, max_value=250, step=10),
                },
                key=f"bays_ed_{ver}_{sel_s_idx}_{lrev}",
            )
            new_hl_bays = set()
            for _, r in edited_bays.iterrows():
                k_bay = str(r["🤖 Mã ô"])
                if bool(r["✨ Soi"]):
                    new_hl_bays.add(k_bay)
                story.bay_modes[k_bay] = str(r["✍️ Trạng thái"])
                story.bay_thickness_mm[k_bay] = int(r["✍️ Dày h (mm)"])
            st.session_state[hl_s_key] = new_hl_bays

        # --- SUB-TAB 3: ĐỊNH VỊ Ô CẦU THANG BỘ TRÊN MẶT BẰNG (ĐỒNG BỘ BƯỚC 1 -> 2 -> 3 -> 4 -> 5) ---
        else:
            sw = info.stairwell
            st.markdown("**Định vị Ô Cầu thang bộ trên Mặt bằng Kết cấu (`✍️ Người dùng nhập`)**")
            sw.enabled = st.checkbox(
                "✍️ Bật Ô Cầu thang bộ đồng bộ toàn công trình (tự tách tải & truyền tải ở Bước 2 → Bước 5)",
                value=bool(sw.enabled),
                key=f"sw_en_{ver}",
            )

            cur_sw_bay_idx = next(
                (i for i, (ix, iy, _) in enumerate(bay_choices) if ix == sw.bay_ix and iy == sw.bay_iy),
                0,
            )
            sc1, sc2 = st.columns(2)
            with sc1:
                sel_sw_bay = st.selectbox(
                    "✍️ Ô lưới đặt cầu thang:",
                    range(len(bay_choices)),
                    index=cur_sw_bay_idx,
                    format_func=lambda i: bay_choices[i][2],
                    disabled=not sw.enabled,
                    key=f"sw_bay_{ver}",
                )
                sw.bay_ix, sw.bay_iy, _ = bay_choices[sel_sw_bay]
                sw.full_bay = st.checkbox(
                    "✍️ Cầu thang chiếm trọn ô lưới trục",
                    value=bool(sw.full_bay),
                    disabled=not sw.enabled,
                    key=f"sw_full_{ver}",
                )
            with sc2:
                sw.span_direction = st.radio(
                    "✍️ Phương vế thang (truyền tải lên dầm đỡ):",
                    ["Y", "X"],
                    index=0 if str(sw.span_direction).upper() != "X" else 1,
                    horizontal=True,
                    format_func=lambda d: "Dọc Y (tựa 2 dầm chính X)" if d == "Y" else "Ngang X (tựa 2 dầm dọc Y)",
                    disabled=not sw.enabled,
                    key=f"sw_dir_{ver}",
                )
                n_st = len(info.stories)
                st_r1, st_r2 = st.columns(2)
                with st_r1:
                    sw.start_story_index = st.selectbox(
                        "✍️ Từ tầng:",
                        range(n_st),
                        index=min(int(sw.start_story_index), n_st - 1),
                        format_func=lambda i: info.stories[i].name,
                        disabled=not sw.enabled,
                        key=f"sw_st0_{ver}",
                    )
                with st_r2:
                    end_opts = list(range(sw.start_story_index, n_st))
                    cur_end = max(sw.start_story_index, min(int(sw.end_story_index), n_st - 1))
                    sw.end_story_index = st.selectbox(
                        "✍️ Đến tầng:",
                        end_opts,
                        index=end_opts.index(cur_end),
                        format_func=lambda i: info.stories[i].name,
                        disabled=not sw.enabled,
                        key=f"sw_st1_{ver}",
                    )

            bay_lx = info.grid.x_spans_m[sw.bay_ix]
            bay_ly = info.grid.y_spans_m[sw.bay_iy]
            if sw.enabled and not sw.full_bay:
                sd1, sd2, sd3 = st.columns(3)
                with sd1:
                    sw.width_m = st.number_input(
                        f"✍️ Rộng ô thang X (m, ≤ {bay_lx:.2f})",
                        min_value=0.8,
                        max_value=max(0.9, float(bay_lx)),
                        value=min(max(0.8, float(sw.width_m)), float(bay_lx)),
                        step=0.1,
                        key=f"sw_w_{ver}",
                    )
                with sd2:
                    sw.length_m = st.number_input(
                        f"✍️ Dài ô thang Y (m, ≤ {bay_ly:.2f})",
                        min_value=0.8,
                        max_value=max(0.9, float(bay_ly)),
                        value=min(max(0.8, float(sw.length_m)), float(bay_ly)),
                        step=0.1,
                        key=f"sw_l_{ver}",
                    )
                with sd3:
                    anc_idx = STAIR_ANCHORS.index(sw.anchor) if sw.anchor in STAIR_ANCHORS else 0
                    sw.anchor = st.selectbox(
                        "✍️ Neo về phía ô:",
                        STAIR_ANCHORS,
                        index=anc_idx,
                        key=f"sw_anc_{ver}",
                    )

            st.markdown("**Thông số cấu tạo bản thang (tự đồng bộ sang Bước 2 tải trọng & Bước 4 thiết kế thang)**")
            sg1, sg2, sg3 = st.columns(3)
            with sg1:
                sw.num_steps = int(
                    st.number_input("✍️ Số bậc / tầng", 13, 31, int(sw.num_steps), 2, disabled=not sw.enabled, key=f"sw_ns_{ver}")
                )
                sw.flight_width_m = float(
                    st.number_input("✍️ Rộng 1 vế (m)", 0.8, 1.8, float(sw.flight_width_m), 0.05, disabled=not sw.enabled, key=f"sw_fw_{ver}")
                )
            with sg2:
                sw.tread_mm = float(
                    st.number_input("✍️ Mặt bậc b (mm)", 220, 320, int(sw.tread_mm), 10, disabled=not sw.enabled, key=f"sw_tr_{ver}")
                )
                sw.landing_width_m = float(
                    st.number_input("✍️ Rộng chiếu nghỉ (m)", 0.9, 2.0, float(sw.landing_width_m), 0.05, disabled=not sw.enabled, key=f"sw_lw_{ver}")
                )
            with sg3:
                sw.waist_mm = int(
                    st.number_input("✍️ Dày bản thang h_s (mm)", 100, 200, int(sw.waist_mm), 10, disabled=not sw.enabled, key=f"sw_hs_{ver}")
                )
                dcn_opts = [250, 300, 350, 400]
                dcn_idx = dcn_opts.index(int(sw.landing_beam_h_mm)) if int(sw.landing_beam_h_mm) in dcn_opts else 1
                sw.landing_beam_h_mm = int(
                    st.selectbox("✍️ Cao Dầm chiếu nghỉ (mm)", dcn_opts, index=dcn_idx, disabled=not sw.enabled, key=f"sw_dcnh_{ver}")
                )

            if sw.enabled:
                sw_rect = info.get_stairwell_rect_in_bay(sel_s_idx, sw.bay_ix, sw.bay_iy)
                if sw_rect is not None:
                    sw_a = (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1])
                    st.success(
                        f"🪜 Ô cầu thang đang áp dụng tại **{story.name}**: diện tích **{sw_a:.2f} m²** "
                        f"({sw_rect[2] - sw_rect[0]:.2f}×{sw_rect[3] - sw_rect[1]:.2f}m), phương vế **{sw.span_direction}**."
                    )
                else:
                    st.info(
                        f"ℹ️ **{story.name}** nằm ngoài phạm vi tầng có cầu thang "
                        f"({info.stories[sw.start_story_index].name} → {info.stories[sw.end_story_index].name})."
                    )


    with plot_col:
        render_zone_header("Bản vẽ mặt bằng & Thống kê tự động", "auto")
        bg_col, clr_col = st.columns([1.45, 0.95])
        with bg_col:
            bg_opts = ["⬛ Nền Đen (AutoCAD)", "⬜ Nền Trắng"]
            bg_idx = 0 if st.session_state.get("plan_dark_bg", True) else 1
            chosen_bg = st.radio(
                "🎨 Nền bản vẽ:",
                bg_opts,
                index=bg_idx,
                horizontal=True,
                key=f"plan_bg_t4_{ver}",
            )
            st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")

        hl_b_now = st.session_state[hl_b_key]
        hl_s_now = st.session_state[hl_s_key]
        hl_c_now = st.session_state[hl_c_key]
        tot_hl = len(hl_b_now) + len(hl_s_now) + len(hl_c_now)
        with clr_col:
            st.write("")
            if tot_hl > 0 and st.button(f"✖ Bỏ phát sáng ({tot_hl})", use_container_width=True, key=f"clr_hl_{ver}_{sel_s_idx}"):
                st.session_state[hl_b_key] = set()
                st.session_state[hl_s_key] = set()
                st.session_state[hl_c_key] = set()
                st.session_state.layout_rev = lrev + 1
                st.rerun()

        show_walls_layer = False
        show_beam_lbl = st.checkbox("Hiện nhãn kích thước dầm (b×h)", value=True, key=f"sh_bl_{ver}")

        plan_dark_bg = bool(st.session_state.plan_dark_bg)
        fig_framing = plot_story_framing_plan(
            info,
            story_index=sel_s_idx,
            show_walls=show_walls_layer,
            show_beam_labels=show_beam_lbl,
            height=560,
            dark_bg=plan_dark_bg,
            highlight_beam_ids=hl_b_now,
            highlight_bay_keys=hl_s_now,
            highlight_wall_ids=None,
            highlight_cantilevers=hl_c_now,
        )
        st.plotly_chart(
            fig_framing,
            use_container_width=True,
            key=f"framing_chart_{ver}_{sel_s_idx}",
            config=_PLOTLY_CFG,
        )

        if tot_hl > 0:
            st.caption(
                f"✨ Đang phát sáng: **{len(hl_b_now)}** dầm (vàng) • "
                f"**{len(hl_s_now) + len(hl_c_now)}** sàn/ban công (xanh ngọc)"
            )

        tot_beam_len = sum(b.length_m for b in story.beams if b.active)
        n_sec = sum(1 for b in story.beams if b.active and b.is_secondary)
        len_200 = sum(w.length_m for w in story.walls if w.thickness_mm == 200)
        len_100 = sum(w.length_m for w in story.walls if w.thickness_mm == 100)
        st.info(
            f"🤖 **{story.name}:** S sàn = **{info.get_story_area_m2(story)} m²** | "
            f"Tổng dài dầm = **{tot_beam_len:.1f} m** ({n_sec} dầm phụ)\n\n"
            f"Tường (Bước 2) — 200mm: **{len_200:.1f} m** | 100mm: **{len_100:.1f} m**"
        )

    st.divider()
    with st.expander("🗺️ Xem song song Mặt bằng Kết cấu Dầm – Sàn TẤT CẢ các tầng", expanded=False):
        show_all_parallel = st.toggle(
            "👁️ Tải bản vẽ song song tất cả các tầng (tắt để thao tác siêu mượt)",
            value=False,
            key=f"tgl_all_plans_{ver}",
        )
        if show_all_parallel:
            for row_start in range(0, len(info.stories), 2):
                grid_cols = st.columns(2)
                for offset in range(2):
                    idx_s = row_start + offset
                    if idx_s < len(info.stories):
                        with grid_cols[offset]:
                            st.plotly_chart(
                                plot_story_framing_plan(
                                    info,
                                    story_index=idx_s,
                                    show_walls=show_walls_layer,
                                    show_beam_labels=show_beam_lbl,
                                    height=420,
                                    dark_bg=plan_dark_bg,
                                    highlight_beam_ids=hl_b_now if idx_s == sel_s_idx else None,
                                    highlight_bay_keys=hl_s_now if idx_s == sel_s_idx else None,
                                    highlight_wall_ids=None,
                                    highlight_cantilevers=hl_c_now if idx_s == sel_s_idx else None,
                                ),
                                use_container_width=True,
                                key=f"framing_all_{ver}_{idx_s}",
                                config=_PLOTLY_CFG,
                            )


@_fragment
def _render_tab_prelim_fragment(info: ProjectInfo, ver: int, layers: List[Any]) -> None:
    """Fragment độc lập cho Tab 6 (Sơ bộ Tiết diện): cache tính toán & chỉ render 1 nhóm cấu kiện mỗi lần."""
    render_zone_header(
        "Tham số điều khiển sơ bộ cột (TCVN 5574:2018 & TCVN 9386)",
        "input",
        "Kéo thanh trượt k để hệ thống tự tính lại toàn bộ tiết diện cột đề xuất",
    )
    k_ecc = st.slider(
        "✍️ Hệ số lệch tâm sơ bộ cột k (Cột giữa: 1.15–1.20 | Cột biên: 1.25–1.35 | Cột góc/DCM: 1.40–1.65)",
        1.10,
        1.65,
        float(st.session_state.get("prelim_k_ecc", 1.25)),
        0.05,
        key=f"prelim_k_slider_{ver}",
    )
    st.session_state.prelim_k_ecc = k_ecc

    with st.expander("📖 Thuyết minh Hệ số lệch tâm sơ bộ k, Cách chọn & Căn cứ tiêu chuẩn", expanded=False):
        st.markdown(build_column_k_factor_memo(k_ecc))
        df_k_guide = pd.DataFrame(
            [
                {
                    "Vị trí cột / Điều kiện": "Cột giữa (nhịp 2 bên đối xứng, nén chủ đạo)",
                    "Hệ số k khuyến nghị": "1.15 – 1.20",
                    "Hệ số nén quy đổi ν = 1/k": "0.83 – 0.87",
                    "Căn cứ trích dẫn": "Sổ tay & Giáo trình BTCT VN (GS. Nguyễn Đình Cống)",
                },
                {
                    "Vị trí cột / Điều kiện": "Cột biên nhà phố thông thường (lệch tâm 1 phương)",
                    "Hệ số k khuyến nghị": "1.25 – 1.35",
                    "Hệ số nén quy đổi ν = 1/k": "0.74 – 0.80",
                    "Căn cứ trích dẫn": "Giáo trình BTCT VN + kiểm tra lại theo TCVN 5574:2018 (Mục 8.1.2.4)",
                },
                {
                    "Vị trí cột / Điều kiện": "Cột góc / Nhà mảnh H/B > 3 / Vùng gió mạnh III–IV",
                    "Hệ số k khuyến nghị": "1.35 – 1.50",
                    "Hệ số nén quy đổi ν = 1/k": "0.67 – 0.74",
                    "Căn cứ trích dẫn": "Giáo trình BTCT VN + kiểm tra lệch tâm xiên TCVN 5574:2018",
                },
                {
                    "Vị trí cột / Điều kiện": "Cột kháng chấn cấp dẻo trung bình (DCM)",
                    "Hệ số k khuyến nghị": "1.55 – 1.65",
                    "Hệ số nén quy đổi ν = 1/k": "0.61 – 0.65 (≤ 0.65)",
                    "Căn cứ trích dẫn": "TCVN 9386:2012 / TCVN 9386-1:2025 — Mục 5.4.3.2.1(3)P",
                },
            ]
        )
        st.dataframe(df_k_guide, use_container_width=True, hide_index=True)

    prelim_report = _get_cached_prelim_report(info, layers, k_ecc)
    sug = prelim_report.suggested_config
    all_detailed = prelim_report.detailed_elements

    if "prelim_reset_rev" not in st.session_state:
        st.session_state.prelim_reset_rev = 0
    if "prelim_draft_selections" not in st.session_state:
        st.session_state.prelim_draft_selections = {}
    if "prelim_applied_snapshot" not in st.session_state:
        st.session_state.prelim_applied_snapshot = None
    if st.session_state.get("prelim_snapshot_ver") != ver:
        st.session_state.prelim_snapshot_ver = ver
        st.session_state.prelim_applied_snapshot = None

    draft: Dict[str, Tuple[int, int]] = st.session_state.prelim_draft_selections

    if st.session_state.get("last_prelim_k_ecc") != k_ecc:
        st.session_state.last_prelim_k_ecc = k_ecc
        st.session_state.prelim_custom_applied = False
        st.session_state.prelim_applied_snapshot = None
        draft.clear()
        for el in all_detailed:
            draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
        st.session_state.prelim_reset_rev += 1

    cur_uids = {el.uid for el in all_detailed}
    for stale_uid in list(draft.keys()):
        if stale_uid not in cur_uids:
            del draft[stale_uid]

    use_current_model = bool(st.session_state.get("prelim_custom_applied", False))
    for el in all_detailed:
        if el.uid not in draft:
            if use_current_model:
                draft[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm))
            else:
                draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))

    prev_rev = st.session_state.prelim_reset_rev

    slab_els = [el for el in all_detailed if el.category == "Sàn & Ban công"]
    beam_els = [el for el in all_detailed if el.category == "Dầm"]
    col_els = [el for el in all_detailed if el.category == "Cột"]
    fnd_els = [el for el in all_detailed if el.category == "Móng"]

    render_zone_header(
        "Tổng hợp Kích thước Đề xuất đại diện toàn công trình (chỉ đọc)",
        "auto",
        "Hệ thống tự động quét toàn bộ ô sàn, nhịp dầm, cột chịu tải lớn nhất và nền móng",
    )

    render_zone_header(
        "Bảng Chọn Kích thước Sơ bộ cho TỪNG CẤU KIỆN toàn công trình",
        "mixed",
        "Cột 🤖 khóa chỉ đọc (hệ thống tính sơ bộ) • Nhấp trực tiếp vào cột ✍️ để chọn kích thước thi công thực tế",
    )

    cat_opts = [
        f"🟦 Sàn & Ban công ({len(slab_els)})",
        f"➖ Toàn bộ Dầm ({len(beam_els)})",
        f"🏛️ Toàn bộ Cột ({len(col_els)})",
        f"⛏️ Toàn bộ Móng ({len(fnd_els)})",
    ]
    active_cat = render_lazy_tab_bar(cat_opts, key=f"nhapho_t6_subnav_{ver}")

    any_cell_changed = False
    if active_cat == cat_opts[0]:
        any_cell_changed = _render_prelim_category_tab("slab", slab_els, draft, ver, prev_rev)
    elif active_cat == cat_opts[1]:
        any_cell_changed = _render_prelim_category_tab("beam", beam_els, draft, ver, prev_rev)
    elif active_cat == cat_opts[2]:
        any_cell_changed = _render_prelim_category_tab("col", col_els, draft, ver, prev_rev)
    else:
        any_cell_changed = _render_prelim_category_tab(
            "fnd",
            fnd_els,
            draft,
            ver,
            prev_rev,
            foundation_type=info.soil.foundation_type,
        )

    if any_cell_changed:
        st.rerun()

    warn_ids: List[str] = []
    for el in all_detailed:
        ch_b, ch_h = draft[el.uid]
        if el.category == "Sàn & Ban công":
            st_str = evaluate_size_status(0, ch_h, 0, el.rec_h_mm, mode="slab")
        elif el.category == "Móng":
            f_mode = "pile" if info.soil.foundation_type == "Móng cọc ép" else "spread"
            st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode=f_mode)
        else:
            st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section")
        if st_str.startswith("⚠️"):
            warn_ids.append(el.element_id)

    if warn_ids:
        preview_warns = ", ".join(warn_ids[:10])
        suffix = f" và {len(warn_ids) - 10} cấu kiện khác" if len(warn_ids) > 10 else ""
        st.warning(
            f"⚠️ Có **{len(warn_ids)} / {len(all_detailed)}** cấu kiện đang chọn **nhỏ hơn đề xuất sơ bộ TCVN**: "
            f"{preview_warns}{suffix}. Cần kiểm tra kỹ độ võng và hàm lượng thép ở Bước 4."
        )
    else:
        st.success(f"✅ Toàn bộ **{len(all_detailed)} / {len(all_detailed)}** cấu kiện đang chọn đều đạt hoặc lớn hơn kích thước sơ bộ đề xuất theo TCVN.")

    applied_snapshot = st.session_state.get("prelim_applied_snapshot")
    is_synced, n_pending = compute_prelim_sync_state(all_detailed, draft, applied_snapshot)

    render_apply_sync_banner(
        is_synced=is_synced,
        total_count=len(all_detailed),
        n_pending=n_pending,
        has_ever_applied=applied_snapshot is not None,
    )

    flash_msg = st.session_state.pop("prelim_flash_msg", None)
    if flash_msg:
        st.success(flash_msg)

    act_c1 = st.container()
    with act_c1:
        if is_synced:
            st.markdown('<span class="nhapho-apply-marker-synced"></span>', unsafe_allow_html=True)
            apply_btn_label = f"🟢 Đã áp dụng đồng bộ {len(all_detailed)} cấu kiện (Tab 1 → Tab 6)"
            apply_btn_key = "nhapho_prelim_apply_synced"
        else:
            st.markdown('<span class="nhapho-apply-marker-pending"></span>', unsafe_allow_html=True)
            if applied_snapshot is None:
                apply_btn_label = f"🔴 Chưa áp dụng — Nhấn để Áp dụng TOÀN BỘ {len(all_detailed)} cấu kiện"
            else:
                apply_btn_label = f"🔴 Có {n_pending} thay đổi chưa lưu — Nhấn để Xác nhận Áp dụng lại"
            apply_btn_key = "nhapho_prelim_apply_pending"

        if st.button(
            apply_btn_label,
            use_container_width=True,
            key=apply_btn_key,
        ):
            updated_cfg = apply_detailed_preliminary_to_project(info, draft, prelim_report)
            _invalidate_prelim_cache()
            invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
            st.session_state.preliminary_report = prelim_report
            st.session_state.prelim_custom_applied = True
            st.session_state.prelim_applied_snapshot = {
                el.uid: (int(draft[el.uid][0]), int(draft[el.uid][1]))
                for el in all_detailed
            }
            st.session_state.layout_rev = st.session_state.get("layout_rev", 0) + 1
            st.session_state.prelim_flash_msg = (
                f"Đã áp dụng kích thước riêng cho toàn bộ **{len(all_detailed)} cấu kiện** "
                f"(Đại diện đồng bộ: Sàn {updated_cfg.slab_h_mm}mm | "
                f"Dầm chính {updated_cfg.main_beam_b_mm}×{updated_cfg.main_beam_h_mm} | "
                f"Dầm dọc {updated_cfg.sec_beam_b_mm}×{updated_cfg.sec_beam_h_mm} | "
                f"Cột T1 {updated_cfg.col_b_mm}×{updated_cfg.col_h_mm})!"
            )
            st.rerun()

    with st.expander("📝 Xem Thuyết minh Chọn Sơ bộ Tiết diện chi tiết & Giải thích ký hiệu", expanded=False):
        for idx, it in enumerate(prelim_report.items, start=1):
            st.markdown(f"**{idx}. {it.element_name}** *({it.standard_ref})*")
            st.write(it.calc_memo)
        st.divider()
        st.markdown(build_preliminary_glossary_memo())











def _render_materials_reference_memo(info: ProjectInfo) -> None:
    """Hiển thị thuyết minh & bảng tra cường độ đầy đủ của từng cấp độ Bê tông và từng mác Thép (TCVN 5574:2018)."""
    sel_conc = info.materials.concrete_grade
    sel_main = info.materials.main_rebar_grade
    sel_slab = info.materials.slab_rebar_grade
    sel_stir = info.materials.stirrup_rebar_grade

    conc_usage = {
        "B7.5": "Bê tông lót móng, lót đà kiềng (dày 100 mm), không dùng cho kết cấu chịu lực.",
        "B10": "Bê tông lót móng nền đất yếu, cấu kiện phụ ít chịu lực.",
        "B12.5": "Lanh tô nhỏ, giằng tường, cấu kiện không chịu lực chính.",
        "B15": "Cấu kiện phụ, nhà cấp IV / nhà 1 tầng tải nhẹ.",
        "B20": "Nhà phố 1–2 tầng nhịp nhỏ (≤ 4.0 m), kết cấu tải trọng nhẹ.",
        "B25": "Tiêu chuẩn phổ biến nhất cho nhà phố 3–5 tầng (cân bằng tốt giữa cường độ, độ võng & chi phí).",
        "B30": "Nhà phố 5–6 tầng, nhịp dầm lớn (5–6 m) hoặc muốn thu gọn tiết diện cột tầng trệt.",
        "B35": "Công trình nhịp rất lớn, cột chịu nén cao hoặc kết cấu yêu cầu độ cứng lớn.",
        "B40": "Kết cấu đặc biệt chịu tải rất nặng, nhà nhiều tầng tải lớn.",
    }

    rebar_usage = {
        "CB240-T": ("Tròn trơn (-T)", "Thép đai dầm/cột (Ø6, Ø8), thép cấu tạo chống co ngót — dễ uốn móc 135°."),
        "CB300-T": ("Tròn trơn (-T)", "Thép đai chịu cắt lớn (Ø8, Ø10), thép bản sàn/cấu tạo nhẹ."),
        "CB300-V": ("Có gân/vằn (-V)", "Phổ biến cho thép bản sàn, cầu thang (Ø8, Ø10, Ø12) và dầm/cột nhịp vừa."),
        "CB400-V": ("Có gân/vằn (-V)", "Tiêu chuẩn chính cho thép dọc Dầm, Cột, Móng (Ø14–Ø25) nhà phố 3–6 tầng."),
        "CB500-V": ("Có gân/vằn (-V)", "Thép cường độ cao cho dầm nhịp lớn, cột chịu lực nặng (cần kiểm soát nứt & võng kỹ)."),
    }

    with st.expander("📖 Thuyết minh & Bảng tra Cường độ Bê tông, Cốt thép theo từng cấp độ (TCVN 5574:2018)", expanded=False):
        st.markdown("#### 1. Bảng cường độ & Mô-đun đàn hồi các cấp độ bền Bê tông (Bảng 6, 7, 9 — TCVN 5574:2018)")
        conc_rows = []
        for g_key, g_obj in CONCRETE_GRADES.items():
            mark = f"👉 {g_obj.name}" if g_key == sel_conc else g_obj.name
            conc_rows.append(
                {
                    "Cấp độ bền": mark,
                    "Mác tương đương": f"~{g_obj.equiv_mac}",
                    "Rb — Nén (MPa)": g_obj.Rb,
                    "Rbt — Kéo (MPa)": g_obj.Rbt,
                    "Eb — Đàn hồi (MPa)": f"{g_obj.Eb:,.0f}",
                    "Phạm vi áp dụng khuyến nghị (nhà phố)": conc_usage.get(g_key, "Kết cấu BTCT theo TCVN 5574:2018."),
                }
            )
        st.dataframe(pd.DataFrame(conc_rows), use_container_width=True, hide_index=True)

        st.markdown(
            "- **Cấp độ bền $B$ (MPa)** và **Mác $M$ (kG/cm²):** $B$ là cường độ chịu nén đặc trưng mẫu lập phương $150\\times 150\\times 150\\text{ mm}$ (28 ngày) với xác suất đảm bảo **95%**; trong khi Mác $M$ cũ là giá trị trung bình ($B \\approx 0.0778\\,M$).\n"
            "- **$R_b$ (MPa):** Cường độ chịu nén tính toán dọc trục ở TTGH1, quyết định khả năng chịu uốn của dầm/sàn và khả năng chịu nén của cột.\n"
            "- **$R_{bt}$ (MPa):** Cường độ chịu kéo tính toán dọc trục ở TTGH1, quyết định khả năng chống cắt của dầm, chống chọc thủng móng/đài cọc và kiểm soát nứt.\n"
            "- **$E_b$ (MPa):** Mô-đun đàn hồi ban đầu của bê tông, quyết định độ cứng $E_b I$ khi phân tích nội lực khung FEM, chuyển vị đỉnh gió và độ võng sàn."
        )

        st.divider()
        st.markdown("#### 2. Bảng cường độ các mác Cốt thép (Bảng 13, 14 — TCVN 5574:2018 & TCVN 1651:2018)")
        rebar_rows = []
        for r_key, r_obj in REBAR_GRADES.items():
            roles = []
            if r_key == sel_main:
                roles.append("Chính")
            if r_key == sel_slab:
                roles.append("Sàn")
            if r_key == sel_stir:
                roles.append("Đai")
            role_tag = f"👉 {r_obj.name} ({'/'.join(roles)})" if roles else r_obj.name
            surf_default = "Tròn trơn (-T)" if r_key.endswith("-T") else "Có gân/vằn (-V)"
            surf, use_txt = rebar_usage.get(r_key, (surf_default, "Cốt thép BTCT theo TCVN 1651:2018."))
            rebar_rows.append(
                {
                    "Mác thép": role_tag,
                    "Bề mặt": surf,
                    "Rs — Kéo (MPa)": r_obj.Rs,
                    "Rsc — Nén (MPa)": r_obj.Rsc,
                    "Rsw — Đai cắt (MPa)": r_obj.Rsw,
                    "Es (MPa)": f"{r_obj.Es:,.0f}",
                    "ξR": calc_xi_R(r_obj.name),
                    "αR": calc_alpha_R(r_obj.name),
                    "Phạm vi sử dụng chuẩn": use_txt,
                }
            )
        st.dataframe(pd.DataFrame(rebar_rows), use_container_width=True, hide_index=True)

        st.markdown(
            "- **Quy ước ký hiệu (`CBxxx-T / CBxxx-V`):** `CB` = Cốt bê tông; chữ số (`240, 300, 400, 500`) = giới hạn chảy tiêu chuẩn (MPa); hậu tố **`-T`** là thép tròn trơn (bám dính thấp, dễ uốn làm đai/cấu tạo), hậu tố **`-V`** là thép có vằn/gân (bám dính cao, dùng làm thép chịu lực).\n"
            "- **$R_s$ (MPa) & $R_{sc}$ (MPa):** Cường độ chịu kéo và chịu nén tính toán của cốt thép dọc ở TTGH1 (theo TCVN 5574:2018, $R_{sc}$ khống chế không vượt quá $400\\text{ MPa}$ dưới tải trọng tác dụng dài hạn để phù hợp biến dạng nén cực hạn của bê tông).\n"
            "- **$R_{sw}$ (MPa):** Cường độ tính toán của cốt thép đai/ngang khi tính chịu cắt (Mục 6.2.2.3 — TCVN 5574:2018). Giá trị $R_{sw}$ luôn giảm khoảng $20\\%$ so với $R_s$ (và $\\le 300\\text{ MPa}$) nhằm hạn chế bề rộng khe nứt nghiêng.\n"
            "- **$\\xi_R$ & $\\alpha_R$:** Chiều cao vùng nén tương đối giới hạn và hệ số mô-men giới hạn cân bằng. Thiết kế đảm bảo $\\alpha_m \\le \\alpha_R$ giúp cấu kiện làm việc dẻo (cốt thép chịu kéo chảy dẻo báo hiệu trước khi bê tông vùng nén bị vỡ giòn)."
        )












def _resize_stories_count(info: ProjectInfo, target_n: int) -> None:
    """Điều chỉnh số tầng cao (1–7) theo chuẩn thống nhất Tầng 1, Tầng 2, ..., Tầng N (Cách A)."""
    import re as _re

    target_n = max(1, min(7, int(target_n)))
    cur = list(info.stories)
    cur_n = len(cur)
    if target_n == cur_n:
        return

    auto_pat = _re.compile(r"^(Tầng Trệt|Lầu\s+\d+|Tầng\s+\d+|Tầng Tum\s*/\s*Mái|Tầng Mái)$", _re.I)

    def _is_auto_name(nm: str) -> bool:
        return bool(auto_pat.match((nm or "").strip()))

    if target_n < cur_n:
        kept = cur[:target_n]
        for idx, st_item in enumerate(kept):
            st_item.is_roof = idx == target_n - 1
            if _is_auto_name(st_item.name):
                st_item.name = make_default_story_name(idx)
        info.stories = kept
        return

    has_roof_top = cur_n >= 2 and cur[-1].is_roof
    base = cur[:-1] if has_roof_top else cur
    roof_item = cur[-1] if has_roof_top else None

    for _ in range(target_n - cur_n):
        fl_idx = len(base)
        base.append(
            StoryConfig(
                name=make_default_story_name(fl_idx),
                height_m=3.8 if fl_idx == 0 else 3.4,
                usage="A1_PHONG_O",
                is_roof=False,
                front_cantilever_h_mm=info.preliminary.slab_h_mm,
                rear_cantilever_h_mm=info.preliminary.slab_h_mm,
            )
        )

    if roof_item is not None:
        base.append(roof_item)

    for idx, st_item in enumerate(base):
        st_item.is_roof = idx == len(base) - 1
        if _is_auto_name(st_item.name):
            st_item.name = make_default_story_name(idx)

    info.stories = base


def _render_building_grade_guide(info: ProjectInfo, selected_opt: str, auto_grade: str, criteria, governing) -> None:
    """Hiển thị thuyết minh & bảng tra hướng dẫn xác định Cấp công trình theo Thông tư 34/2026/TT-BXD."""
    st.markdown("#### 📖 Hướng dẫn xác định Cấp công trình (Thông tư 34/2026/TT-BXD)")
    st.markdown(
        "1. **Căn cứ pháp lý hiện hành (hiệu lực từ 01/07/2026):**\n"
        "   - **Thông tư số 34/2026/TT-BXD** ngày 25/06/2026 của Bộ Xây dựng (*thay thế TT 06/2021/TT-BXD & TT 02/2025/TT-BXD*), "
        "ban hành theo **Luật Xây dựng số 135/2025/QH15** và các Nghị định 207/2026/NĐ-CP, 212/2026/NĐ-CP, 217/2026/NĐ-CP.\n"
        "   - **Phụ lục II — Bảng 2 — Mục 2.1.1 (*Nhà, Kết cấu dạng nhà*):** Áp dụng trực tiếp cho **nhà ở riêng lẻ** và **nhà ở riêng lẻ kết hợp các mục đích dân dụng khác**. "
        "**Lưu ý:** *Nhà ở biệt thự không thấp hơn Cấp III*.\n"
        "2. **Nguyên tắc xác định (Điều 2 — TT 34/2026/TT-BXD):**\n"
        "   - Xét đồng thời các tiêu chí về **quy mô kết cấu** trong bảng dưới đây và **lấy cấp CAO NHẤT** đạt được."
    )

    ref_rows = [
        ("Cấp IV", "≤ 6 m", "1 tầng", "< 1.000 m²", "< 15 m", "Không hầm"),
        ("Cấp III", "> 6 ÷ 28 m", "2 ÷ 7 tầng", "1.000 ÷ 10.000 m²", "15 ÷ < 50 m", "1 hầm (< 6 m)"),
        ("Cấp II", "> 28 ÷ 75 m", "8 ÷ 24 tầng", "> 10.000 ÷ 30.000 m²", "50 ÷ < 100 m", "2 ÷ 4 hầm (6 ÷ 18 m)"),
        ("Cấp I", "> 75 ÷ H*", "25 ÷ 50 tầng", "> 30.000 m²", "100 ÷ 200 m", "≥ 5 hầm (> 18 m)"),
        ("Cấp Đặc biệt", "> H*", "> 50 tầng", "—", "> 200 m", "—"),
    ]
    df_ref = pd.DataFrame(
        [
            {
                "Cấp công trình": f"👉 {r[0]}" if r[0] == auto_grade else r[0],
                "Chiều cao H": r[1],
                "Số tầng cao": r[2],
                "Tổng S sàn": r[3],
                "Nhịp lớn nhất": r[4],
                "Tầng ngầm / Độ sâu": r[5],
            }
            for r in ref_rows
        ]
    )
    st.dataframe(df_ref, use_container_width=True, hide_index=True)

    st.markdown(
        "3. **Quy tắc tính Chiều cao & Số tầng cao cho nhà ở riêng lẻ (Ghi chú Bảng 2 — TT 34/2026/TT-BXD):**\n"
        "   - **Chiều cao $H$:** Tính từ cao độ mặt đất đặt công trình (thấp nhất nếu có nhiều cao độ) đến điểm cao nhất của công trình (**kể cả tầng tum hoặc mái dốc**); không tính thiết bị kỹ thuật trên mái (ăng ten, thu sét, điện mặt trời, bể nước kim loại...).\n"
        "   - **Tầng tum:** Không tính vào *Số tầng cao* nếu diện tích sàn mái tum **≤ 30%** diện tích sàn mái.\n"
        "   - **Tầng lửng (nhà ở riêng lẻ):** Được phép **01 tầng lửng** không tính vào *Số tầng cao* nếu diện tích sàn **≤ 65%** diện tích sàn xây dựng của tầng chính ngay bên dưới.\n"
        "   - **Kết cấu công xôn:** Giá trị ngưỡng nhịp bằng **50%** giá trị trong Bảng 2 (ví dụ công xôn ≥ 7,5 m tương đương nhịp ≥ 15 m → Cấp III).\n"
        "   - **Ngưỡng $H^*$:** $H^* = 150\\text{ m}$ (chiều cao PCCC theo QCVN 06:2022/BXD) cho nhóm F1.2, F1.3, F4.2, F4.3 & nhà hỗn hợp; $H^* = 200\\text{ m}$ cho các trường hợp khác."
    )

    st.markdown("4. **Kết quả đối chiếu tự động cho công trình đang mở:**")
    df_cur = pd.DataFrame(
        [
            {
                "Tiêu chí quy mô kết cấu": c[0],
                "Giá trị hiện tại": c[1],
                "Cấp theo tiêu chí": f"👉 {c[2]}" if c[2] == auto_grade else c[2],
            }
            for c in criteria
        ]
    )
    st.dataframe(df_cur, use_container_width=True, hide_index=True)

    eff_grade = auto_grade if selected_opt == "Tự động theo quy mô" else selected_opt
    st.info(
        f"**Kết luận tự động theo TT 34/2026/TT-BXD:** **{auto_grade}** "
        f"(khống chế bởi: *{', '.join(governing)}*). "
        f"Cấp đang áp dụng cho hồ sơ: **{eff_grade}**."
    )
    st.caption(
        "📌 **Phân biệt tránh nhầm lẫn:** *Cấp công trình (Cấp I ÷ IV theo TT 34/2026/TT-BXD)* dùng cho thẩm định, "
        "cấp/miễn giấy phép xây dựng, chứng chỉ hành nghề, bảo hành & bảo trì; khác với *Cấp hậu quả / Hệ số tầm quan trọng γₙ (C1, C2, C3 theo TCVN 2737:2023)* "
        "dùng nhân tải trọng thiết kế ở Bước 2."
    )



def _render_tcvn9362_soil_guide(
    selected_key: str,
    r_kpa: float | None = None,
    df_m: float | None = None,
) -> None:
    """Thuyết minh & bảng tra hướng dẫn chọn cường độ quy ước R0 và tính đổi R_net theo TCVN 9362:2012."""
    st.markdown("#### 📖 Thuyết minh chọn cường độ đất nền tiêu chuẩn R₀ & Cường độ tính đổi R_net (TCVN 9362:2012)")
    st.markdown(
        "1. **Căn cứ tiêu chuẩn (Cường độ quy ước $R_0$):** **TCVN 9362:2012 (*Thiết kế nền nhà và công trình*) — Phụ lục B (Bảng B.1, B.2, B.3)** "
        "quy định cường độ tính toán quy ước $R_0$ cho các loại đất điển hình (ứng với móng nông rộng $b_0 = 1.0\\text{ m}$, sâu $h_0 = 2.0\\text{ m}$) "
        "dùng cho giai đoạn thiết kế sơ bộ hoặc công trình nhà phố cấp III–IV chưa có báo cáo khảo sát địa chất chi tiết.\n"
        "2. **Bảng tra nhanh 9 loại đất tiêu chuẩn phổ biến:**"
    )
    rows = []
    for k, pr in TCVN9362_SOIL_PRESETS.items():
        tag = f"👉 {pr['label'].split(' (')[0]}" if k == selected_key else pr["label"].split(" (")[0]
        rows.append(
            {
                "Loại đất & Trạng thái": tag,
                "Khoảng R₀ (kPa)": pr["R0_range"],
                "R₀ chọn (kPa)": f"{pr['R0_kPa']:.0f}",
                "γ (kN/m³)": pr["gamma"],
                "φ (°) / c (kPa)": f"{pr['phi']:.0f}° / {pr['c']:.0f}",
                "Giải pháp móng khuyến nghị": pr["rec_foundation"],
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Tính ví dụ thay số trực tiếp theo dự án hiện hành
    cur_preset = TCVN9362_SOIL_PRESETS.get(selected_key) or next(iter(TCVN9362_SOIL_PRESETS.values()))
    eff_r = float(r_kpa) if r_kpa is not None else float(cur_preset["R0_kPa"])
    eff_df = max(0.0, float(df_m)) if df_m is not None else 1.0
    soil_overburden = 20.0 * eff_df
    raw_rnet = eff_r - soil_overburden
    eff_rnet = round(max(20.0, raw_rnet), 1)
    clamp_note = (
        " *(đang chạm ngưỡng bảo vệ tối thiểu 20.0 kPa — nền quá yếu, khuyến nghị chuyển sang Móng cọc ép)*"
        if raw_rnet < 20.0
        else ""
    )

    st.markdown(
        "3. **Nguyên tắc chọn $R_0$ thiên về an toàn cho nhà phố:**\n"
        "   - Khi không có thí nghiệm cơ lý mẫu đất, chỉ nên chọn **giá trị biên dưới** của khoảng $R_0$ và kiểm tra địa chất thực tế hố đào khi thi công.\n"
        "   - Nền có $R_0 < 100\\text{ kPa}$ (đất dẻo chảy, bùn sét, đất san lấp dày) với nhà từ **3 tầng trở lên**: khuyến nghị chuyển sang **Móng cọc ép** để tránh lún lệch và nứt nhà liền kề.\n"
        "   - Khi đã có **Báo cáo Khảo sát Địa chất**, chuyển sang chế độ **Hồ sơ địa chất chi tiết** để hệ thống tự tính $R$ theo Công thức (15) — Mục 4.6.9 — TCVN 9362:2012 hoặc $P_{tk}$ cọc theo SPT (TCVN 10304:2025).\n\n"
        "4. **Thuyết minh Cường độ tính đổi $R_{net}$ (Cường độ đất nền hữu ích sơ bộ đáy móng):**\n"
        "   - **Khái niệm:** $R_{net}$ là **cường độ chịu tải hữu ích (tịnh)** của đất nền tại cao trình đáy móng sau khi đã trừ đi áp lực do trọng lượng bản thân khối bê tông móng và lớp đất đắp nằm phía trên đáy móng (trong phạm vi chiều sâu chôn móng $D_f$). Phần $R_{net}$ này chính là khả năng còn lại của đất nền để trực tiếp gánh tải trọng tiêu chuẩn $N^{tc}$ từ thân công trình truyền xuống chân cột.\n"
        "   - **Căn cứ tiêu chuẩn:** **TCVN 9362:2012 — Mục 4.6.7 & 4.6.9**. Từ điều kiện giới hạn áp lực trung bình dưới đáy móng:\n"
        "     $$p_{tb} = \\frac{N^{tc}}{F} + \\gamma_{tb} \\cdot D_f \\le R \\iff \\frac{N^{tc}}{F} \\le R - \\gamma_{tb} \\cdot D_f = R_{net}$$\n"
        "   - **Công thức tính đổi áp dụng trong hệ thống:**\n"
        "     $$R_{net} = \\max\\left(20.0,\\; R - \\gamma_{tb} \\cdot D_f\\right)$$\n"
        "     - $R$ (kPa): Cường độ tính toán của đất nền (lấy bằng $R_0$ ở chế độ Chọn nhanh, hoặc tính theo Công thức (15) — Mục 4.6.9 ở chế độ Hồ sơ địa chất chi tiết).\n"
        "     - $\\gamma_{tb} = 20.0\\text{ kN/m}^3$: Dung trọng trung bình quy đổi của khối kết cấu BTCT móng ($24\\text{–}25\\text{ kN/m}^3$) và đất đắp trên cánh móng ($17\\text{–}19\\text{ kN/m}^3$) theo thông lệ thiết kế nền móng TCVN 9362:2012.\n"
        "     - $D_f$ (m): Chiều sâu chôn móng hiện hành (tự động đồng bộ theo chiều dài cổ cột khai báo ở trên).\n"
        "     - Ngưỡng chặn dưới $20.0\\text{ kPa}$: Bảo vệ toán học tránh chia cho $0$ hoặc ra số âm trên nền rất yếu khi sơ bộ kích thước.\n"
        f"   - **Áp dụng số liệu hiện hành của dự án:** Với $R = {eff_r:.1f}\\text{{ kPa}}$ và $D_f = {eff_df:.2f}\\text{{ m}}$:\n"
        f"     $$R_{{net}} = {eff_r:.1f} - 20.0 \\times {eff_df:.2f} = {eff_r:.1f} - {soil_overburden:.1f} = \\mathbf{{{eff_rnet:.1f}\\text{{ kPa}}}}$${clamp_note}\n"
        "   - **Cách sử dụng trong các bước sau:** Hệ thống dùng $R_{net}$ để tính diện tích đáy móng sơ bộ $F_{sb} = \\frac{k \\cdot N^{tc}}{R_{net}}$ (với $k = 1.1 \\div 1.3$ kể đến lệch tâm do mô-men chân cột) tại Tab **Thông số đầu vào**, sau đó ở **Bước 4** sẽ kiểm tra lại đầy đủ $p_{tb} \\le R$, $p_{\\max} \\le 1.2R$ và độ lún theo TCVN 9362:2012."
    )

def _render_tcvn10304_pile_guide(pile_sec_mm: int, pile_cap_kN: float) -> None:
    """Thuyết minh & bảng tra hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk theo TCVN 10304:2025."""
    st.markdown("#### 📖 Hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk (TCVN 10304:2025)")
    st.markdown(
        "1. **Nguyên tắc xác định $P_{tk}$ (Mục 7.1 & 7.2 — TCVN 10304:2025):**\n"
        "   Sức chịu tải thiết kế của 1 cọc đơn $P_{tk}$ lấy theo giá trị **nhỏ nhất** trong 3 điều kiện:\n"
        "   $$P_{tk} = \\min\\left(R_{c,d}^{(vl)},\\; R_{c,d}^{(đất)},\\; \\frac{P_{ép,\\min}}{1.8 \\div 2.0}\\right)$$\n"
        "   - **$R_{c,d}^{(vl)}$ (theo vật liệu cọc):** Khả năng chịu nén của thân cọc BTCT (B25–B30, 4Ø14–4Ø18, có xét hệ số điều kiện làm việc $\\gamma_{cb} = 0.85$ và uốn dọc).\n"
        "   - **$R_{c,d}^{(đất)} = \\frac{R_{c,u}}{\\gamma_n \\cdot \\gamma_k}$ (theo đất nền):** Xác định từ hồ sơ địa chất (SPT Phụ lục D / CPT Mục 7.3.4 / cơ lý — đã bỏ hệ số γ₀, lấy γ_n theo QCVN 03:2022) với hệ số tin cậy đất nền $\\gamma_k = 1.4 \\div 1.75$ (tương đương hệ số an toàn tổng $FS \\approx 2.0 \\div 2.5$).\n"
        "   - **Theo lực ép thi công ($P_{ép}$):** Yêu cầu lực ép nhỏ nhất $P_{ép,\\min} \\ge (1.8 \\div 2.0)\\,P_{tk}$ và lực ép lớn nhất $P_{ép,\\max} \\le R_{c,d}^{(vl)}$ để không nứt/vỡ đầu cọc."
    )

    ref_data = [
        (200, "4Ø14 (B25)", "550 ÷ 650", "200 ÷ 300", "400 ÷ 600", "Nhà phố 2–3 tầng, hẻm nhỏ (máy ép neo)."),
        (250, "4Ø14–4Ø16 (B25–B30)", "850 ÷ 1.050", "350 ÷ 500", "700 ÷ 1.000", "Phổ biến nhất nhà phố 3–6 tầng (máy ép tải)."),
        (300, "4Ø16–4Ø18 (B25–B30)", "1.200 ÷ 1.500", "550 ÷ 800", "1.100 ÷ 1.500", "Nhà 5–6 tầng nhịp lớn, tải chân cột lớn."),
    ]
    rows = []
    for sec, steel, pvl, ptk_rng, pep_rng, note in ref_data:
        rows.append(
            {
                "Cọc vuông (mm)": f"👉 {sec}×{sec}" if sec == int(pile_sec_mm) else f"{sec}×{sec}",
                "Thép dọc & BT": steel,
                "R_c,d^(vl) (kN)": pvl,
                "P_tk khuyến nghị (kN)": ptk_rng,
                "P_ép,min (kN)": pep_rng,
                "Phạm vi áp dụng": note,
            }
        )
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Đối chiếu nhanh với thông số cọc người dùng đang nhập
    rec_limits = {200: (200.0, 320.0, 620.0), 250: (350.0, 520.0, 980.0), 300: (550.0, 820.0, 1400.0)}
    lo, hi, pvl_est = rec_limits.get(int(pile_sec_mm), (300.0, 550.0, 950.0))
    pep_min_rec = round(1.8 * pile_cap_kN, 0)
    pep_max_rec = round(min(2.2 * pile_cap_kN, pvl_est), 0)

    if pile_cap_kN > pvl_est:
        st.error(
            f"⚠️ Giá trị đang nhập **P_tk = {pile_cap_kN:.0f} kN** vượt quá sức chịu tải vật liệu ước tính của cọc "
            f"`{pile_sec_mm}×{pile_sec_mm}` (~{pvl_est:.0f} kN). Cần giảm P_tk hoặc tăng tiết diện cọc!"
        )
    elif pile_cap_kN > hi:
        st.warning(
            f"⚠️ **P_tk = {pile_cap_kN:.0f} kN** hơi cao so với dải thông dụng ({lo:.0f} ÷ {hi:.0f} kN) của cọc `{pile_sec_mm}×{pile_sec_mm}`. "
            f"Chỉ áp dụng khi có hồ sơ địa chất tốt & kết quả thí nghiệm nén tĩnh cọc đạt chuẩn."
        )
    else:
        st.info(
            f"✅ Cọc `{pile_sec_mm}×{pile_sec_mm}` với **P_tk = {pile_cap_kN:.0f} kN** ({pile_cap_kN/10:.1f} tấn) nằm trong dải hợp lý. "
            f"Khuyến nghị ghi chú thi công: **P_ép,min ≥ {pep_min_rec:.0f} kN**, **P_ép,max ≤ {pep_max_rec:.0f} kN**."
        )

    st.caption(
        "💡 Nếu đã có Báo cáo Khảo sát Địa chất (chỉ số SPT N₃₀), chuyển sang **Chế độ 2 (Hồ sơ địa chất chi tiết)** "
        "để hệ thống tự tính chính xác sức kháng mũi $Q_{mũi}$ + ma sát thành $Q_{thành}$ theo Phụ lục D — TCVN 10304:2025."
    )




def _render_materials_section(info: ProjectInfo, ver: int) -> None:
    """Phần chọn Bê tông & 3 loại Cốt thép kèm thông số TCVN 5574:2018 (đặt chung Tab Vật liệu & Sơ bộ Tiết diện)."""
    render_zone_header(
        "Chọn cấp độ bền Bê tông & Mác Cốt thép (TCVN 5574:2018)",
        "input",
        "Đổi mác bê tông/thép sẽ tự động cập nhật ngay toàn bộ kích thước Sơ bộ Tiết diện bên dưới",
    )
    c1, c2, c3 = st.columns(3)
    concrete_keys = list(CONCRETE_GRADES.keys())
    rebar_keys = list(REBAR_GRADES.keys())

    with c1:
        info.materials.concrete_grade = st.selectbox(
            "✍️ Bê tông kết cấu chính",
            concrete_keys,
            index=concrete_keys.index(info.materials.concrete_grade),
            key=f"mat_conc_{ver}",
        )
    with c2:
        info.materials.main_rebar_grade = st.selectbox(
            "✍️ Thép dọc chịu lực (Dầm, Cột, Móng)",
            rebar_keys,
            index=rebar_keys.index(info.materials.main_rebar_grade),
            key=f"mat_main_rebar_{ver}",
        )
        info.materials.slab_rebar_grade = st.selectbox(
            "✍️ Thép bản sàn & Cầu thang",
            rebar_keys,
            index=rebar_keys.index(info.materials.slab_rebar_grade),
            key=f"mat_slab_rebar_{ver}",
        )
    with c3:
        info.materials.stirrup_rebar_grade = st.selectbox(
            "✍️ Thép đai (Dầm, Cột)",
            rebar_keys,
            index=rebar_keys.index(info.materials.stirrup_rebar_grade),
            key=f"mat_stirrup_{ver}",
        )

    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)

    render_zone_header(
        "Thông số vật liệu hệ thống tự tra theo TCVN 5574:2018",
        "auto",
        "Chỉ đọc — tự động đồng bộ sang Sơ bộ Tiết diện, Bước 2, 3, 4 và Thuyết minh Word",
    )

    b1, b2, b3, b4 = st.columns(4)
    b1.metric("🤖 Bê tông kết cấu", conc.name, f"Mác ~{conc.equiv_mac}")
    b2.metric("🤖 Rb — Nén (MPa)", f"{conc.Rb}", "TTGH1 (Uốn / Nén)")
    b3.metric("🤖 Rbt — Kéo (MPa)", f"{conc.Rbt}", "Cắt / Chọc thủng")
    b4.metric("🤖 Eb — Đàn hồi (MPa)", f"{conc.Eb:,.0f}", "Độ cứng FEM & võng")

    st1, st2, st3 = st.columns(3)
    with st1:
        with st.container(border=True):
            st.markdown(f"**🔩 Thép dọc chịu lực (Dầm, Cột, Móng): `{r_main.name}`**")
            mc1, mc2 = st.columns(2)
            mc1.metric("🤖 Rs (MPa)", f"{r_main.Rs}", f"Rsc = {r_main.Rsc} MPa")
            mc2.metric("🤖 ξR / αR", f"{calc_xi_R(r_main.name)}", f"αR = {calc_alpha_R(r_main.name)}")
            st.caption(f"🤖 Es = **{r_main.Es:,.0f} MPa** | Rsw tham khảo = **{r_main.Rsw} MPa**")
    with st2:
        with st.container(border=True):
            st.markdown(f"**📐 Thép bản sàn & Cầu thang: `{r_slab.name}`**")
            sc1, sc2 = st.columns(2)
            sc1.metric("🤖 Rs (MPa)", f"{r_slab.Rs}", f"Rsc = {r_slab.Rsc} MPa")
            sc2.metric("🤖 ξR / αR", f"{calc_xi_R(r_slab.name)}", f"αR = {calc_alpha_R(r_slab.name)}")
            st.caption(f"🤖 Es = **{r_slab.Es:,.0f} MPa** | Rsw tham khảo = **{r_slab.Rsw} MPa**")
    with st3:
        with st.container(border=True):
            st.markdown(f"**🔗 Thép đai chịu cắt (Dầm, Cột): `{r_stir.name}`**")
            dc1, dc2 = st.columns(2)
            dc1.metric("🤖 Rsw (MPa)", f"{r_stir.Rsw}", f"Rs = {r_stir.Rs} MPa")
            dc2.metric("🤖 Rsc (MPa)", f"{r_stir.Rsc}", f"Es = {r_stir.Es:,.0f} MPa")
            st.caption(f"🤖 ξR = **{calc_xi_R(r_stir.name)}** | αR = **{calc_alpha_R(r_stir.name)}**")

    _render_materials_reference_memo(info)


def _el_matches_story(el: DetailedPreliminaryElement, sel_s_idx: int, story: StoryConfig) -> bool:
    s_tag = make_story_tag(sel_s_idx)
    return (
        el.story_tag in (s_tag, story.name, f"T{sel_s_idx + 1}")
        or el.element_id.endswith(f"-{s_tag}")
    )


def _extract_axis_from_el(el: DetailedPreliminaryElement) -> str | None:
    m = re.search(r"\b(\d+-[A-Z]+)\b", f"{el.element_id} {el.location_desc}")
    return m.group(1) if m else None


def _match_beam_prelim_el(
    bm: StoryBeam,
    sel_s_idx: int,
    story: StoryConfig,
    story_beam_els: List[DetailedPreliminaryElement],
) -> DetailedPreliminaryElement | None:
    full_id = make_beam_full_id(bm.label, sel_s_idx)
    for el in story_beam_els:
        if bm.beam_id and bm.beam_id in el.uid:
            return el
    for el in story_beam_els:
        if el.element_id == full_id or el.element_id == bm.label:
            return el
    return None


def _match_bay_prelim_el(
    bay_key: str,
    panel_tag: str,
    sel_s_idx: int,
    story_slab_els: List[DetailedPreliminaryElement],
) -> DetailedPreliminaryElement | None:
    s_tag = make_story_tag(sel_s_idx)
    full_id = f"{panel_tag}-{s_tag}"
    for el in story_slab_els:
        if bay_key in el.uid or f"({bay_key})" in el.location_desc:
            return el
    for el in story_slab_els:
        if el.element_id in (full_id, panel_tag):
            return el
    return None


def _match_cant_prelim_el(
    side: str,
    story_slab_els: List[DetailedPreliminaryElement],
) -> DetailedPreliminaryElement | None:
    keys = ("BC-FRONT", "BC-TRUOC", "TRƯỚC", "MẶT TIỀN") if side == "front" else ("BC-REAR", "BC-SAU", "SAU", "MẶT HẬU")
    for el in story_slab_els:
        hay = f"{el.uid} {el.element_id} {el.location_desc} {el.sub_type}".upper()
        if any(k in hay for k in keys):
            return el
    return None


def _match_col_prelim_el(
    axis_id: str,
    sel_s_idx: int,
    story_col_els: List[DetailedPreliminaryElement],
) -> DetailedPreliminaryElement | None:
    s_tag = make_story_tag(sel_s_idx)
    for el in story_col_els:
        if f"C{axis_id}-{s_tag}" == el.element_id or axis_id in el.uid or f"Trục {axis_id}" in el.location_desc:
            return el
    for el in story_col_els:
        if _extract_axis_from_el(el) == axis_id:
            return el
    return None


def _render_k_factor_guide_body(k_ecc: float) -> None:
    st.markdown(build_column_k_factor_memo(k_ecc))
    df_k_guide = pd.DataFrame(
        [
            {
                "Vị trí cột / Điều kiện": "Cột giữa (nhịp đối xứng, nén chủ đạo)",
                "k khuyến nghị": "1.15 – 1.20",
                "ν = 1/k": "0.83 – 0.87",
                "Căn cứ": "Giáo trình BTCT VN (GS. Nguyễn Đình Cống)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột biên nhà phố (lệch tâm 1 phương)",
                "k khuyến nghị": "1.25 – 1.35",
                "ν = 1/k": "0.74 – 0.80",
                "Căn cứ": "TCVN 5574:2018 (Mục 8.1.2.4)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột góc / Nhà mảnh H/B > 3 / Gió III–IV",
                "k khuyến nghị": "1.35 – 1.50",
                "ν = 1/k": "0.67 – 0.74",
                "Căn cứ": "TCVN 5574:2018 (nén lệch tâm xiên)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột kháng chấn cấp dẻo trung bình (DCM)",
                "k khuyến nghị": "1.55 – 1.65",
                "ν = 1/k": "0.61 – 0.65",
                "Căn cứ": "TCVN 9386:2012 / 9386-1:2025 §5.4.3.2.1",
            },
        ]
    )
    st.dataframe(df_k_guide, use_container_width=True, hide_index=True)


@_fragment


def _render_geotech_section(info: ProjectInfo, ver: int) -> None:
    """Phần Địa chất công trình (đặt trong Tab 1: Thông tin dự án) — 2 chế độ: Chọn nhanh TCVN 9362:2012 & Hồ sơ địa chất chi tiết."""
    soil = info.soil
    if not getattr(soil, "soil_layers", None):
        soil.soil_layers = get_default_geotech_layers(soft_soil=(soil.foundation_type == "Móng cọc ép"))

    if not st.session_state.get(f"_soil_q_init_{ver}", False):
        if getattr(soil, "soil_input_mode", "quick_tcvn") == "quick_tcvn":
            soil.quick_R0_kPa = float(soil.soil_bearing_R0_kPa)
            soil.quick_pile_capacity_kN = float(soil.pile_capacity_kN)
        st.session_state[f"_soil_q_init_{ver}"] = True

    old_r0 = float(soil.soil_bearing_R0_kPa)
    old_ptk = float(soil.pile_capacity_kN)

    render_zone_header(
        "Địa chất công trình (Nguồn thông số đất nền cấp cho bài toán Móng)",
        "mixed",
        "Chọn 1 trong 2 chế độ bên dưới — hệ thống tự đồng bộ cường độ đất nền R / địa tầng sang Tab Thông số đầu vào → Bước 6",
    )

    mode_opts = ["quick_tcvn", "geotech_report"]
    cur_mode = getattr(soil, "soil_input_mode", "quick_tcvn")
    if cur_mode not in mode_opts:
        cur_mode = "quick_tcvn"
    soil.soil_input_mode = st.radio(
        "✍️ Nguồn thông số địa chất công trình:",
        mode_opts,
        index=mode_opts.index(cur_mode),
        horizontal=True,
        format_func=lambda m: (
            "⚡ Chọn nhanh đất nền tiêu chuẩn (TCVN 9362:2012)"
            if m == "quick_tcvn"
            else "📑 Hồ sơ Khảo sát Địa chất chi tiết (Nhập bảng cơ lý / Tải file ngoài)"
        ),
        key=f"soil_mode_{ver}",
    )

    active_memo_md = ""
    active_warnings: List[str] = []

    if soil.soil_input_mode == "quick_tcvn":
        preset_keys = list(TCVN9362_SOIL_PRESETS.keys())
        cur_pkey = getattr(soil, "soil_preset_key", "ASET_DEO_MEM")
        if cur_pkey not in preset_keys:
            cur_pkey = "ASET_DEO_MEM"

        r0_rev = st.session_state.get(f"soil_q_r0_rev_{ver}", 0)
        q_c1, q_c2 = st.columns([2.2, 1.3], gap="small")
        with q_c1:
            new_pkey = st.selectbox(
                "✍️ Chọn nhanh loại đất tiêu chuẩn (Phụ lục B — TCVN 9362:2012)",
                preset_keys,
                index=preset_keys.index(cur_pkey),
                format_func=lambda k: TCVN9362_SOIL_PRESETS[k]["label"],
                key=f"soil_preset_sel_{ver}",
            )
            if new_pkey != cur_pkey:
                soil.soil_preset_key = new_pkey
                soil.quick_R0_kPa = float(TCVN9362_SOIL_PRESETS[new_pkey]["R0_kPa"])
                soil.soil_gamma_avg_kN_m3 = float(TCVN9362_SOIL_PRESETS[new_pkey]["gamma"])
                st.session_state[f"soil_q_r0_rev_{ver}"] = r0_rev + 1
                _invalidate_prelim_cache()
                st.rerun()

        preset = TCVN9362_SOIL_PRESETS[soil.soil_preset_key]
        with q_c2:
            soil.quick_R0_kPa = st.number_input(
                "✍️ Cường độ tiêu chuẩn đất nền R₀ (kPa) — tinh chỉnh",
                min_value=50.0,
                max_value=500.0,
                value=float(getattr(soil, "quick_R0_kPa", preset["R0_kPa"])),
                step=10.0,
                key=f"soil_r0_q_{ver}_{r0_rev}",
            )

        soil.soil_gamma_avg_kN_m3 = float(preset["gamma"])
        soil.soil_bearing_R0_kPa = float(soil.quick_R0_kPa)

        st.caption(
            f"📌 **{preset['label']}** | Khoảng chuẩn: **{preset['R0_range']} kPa** | "
            f"γ = **{preset['gamma']} kN/m³**, φ = **{preset['phi']}°**, c = **{preset['c']} kPa**, "
            f"E₀ = **{preset['E0']} MPa** | Khuyến nghị: **{preset['rec_foundation']}**"
        )
        if soil.soil_bearing_R0_kPa < 100.0 and soil.foundation_type != "Móng cọc ép":
            active_warnings.append(
                f"Cường độ đất nền R₀ = {soil.soil_bearing_R0_kPa:.0f} kPa thuộc nền yếu (< 100 kPa). "
                "Với nhà phố ≥ 3 tầng, khuyến nghị chọn giải pháp Móng cọc ép ở Tab Thông số đầu vào."
            )

        with st.expander("📖 Thuyết minh & Bảng tra chọn cường độ đất nền tiêu chuẩn R₀ & Cường độ tính đổi R_net (TCVN 9362:2012)", expanded=False):
            _render_tcvn9362_soil_guide(
                soil.soil_preset_key,
                r_kpa=float(soil.soil_bearing_R0_kPa),
                df_m=float(soil.foundation_depth_m),
            )

    else:
        up_c1, up_c2, up_c3, up_c4 = st.columns([2.2, 0.9, 0.9, 1.1], gap="small")
        with up_c1:
            uploaded = st.file_uploader(
                "📂 Nhập hồ sơ địa chất từ bên ngoài (.xlsx, .csv, .json)",
                type=["xlsx", "xls", "csv", "json"],
                key=f"geo_upload_{ver}",
                help="File chứa các cột: Lớp, Tên đất, Loại đất (Cát / Sét / Đất yếu), Chiều dày h (m), γ, φ, c, e, IL, E0, SPT N30.",
            )
            if uploaded is not None:
                sig = f"{uploaded.name}:{uploaded.size}"
                if st.session_state.get(f"_geo_up_sig_{ver}") != sig:
                    try:
                        parsed_layers = parse_geotech_upload(uploaded.getvalue(), uploaded.name)
                        soil.soil_layers = parsed_layers
                        soil.geotech_report_name = uploaded.name
                        st.session_state[f"_geo_up_sig_{ver}"] = sig
                        st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                        _invalidate_prelim_cache()
                        st.success(f"Đã nạp thành công {len(parsed_layers)} lớp đất từ file `{uploaded.name}`!")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Không đọc được file hồ sơ địa chất: {exc}")

        with up_c2:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                "⬇️ Mẫu Excel",
                data=build_geotech_template_xlsx(),
                file_name="Mau_Ho_So_Dia_Chat.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                use_container_width=True,
                key=f"dl_geo_xlsx_{ver}",
            )
        with up_c3:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            st.download_button(
                "⬇️ Mẫu CSV",
                data=build_geotech_template_csv(),
                file_name="Mau_Ho_So_Dia_Chat.csv",
                mime="text/csv",
                use_container_width=True,
                key=f"dl_geo_csv_{ver}",
            )
        with up_c4:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            sample_choice = st.selectbox(
                "Nạp nhanh mẫu",
                ["— Nạp địa tầng mẫu —", "Nền đất tốt (Sét dẻo cứng)", "Nền đất yếu (Bùn sét TP.HCM)"],
                label_visibility="collapsed",
                key=f"geo_preset_load_{ver}",
            )
            if sample_choice == "Nền đất tốt (Sét dẻo cứng)":
                soil.soil_layers = get_default_geotech_layers(soft_soil=False)
                soil.geotech_report_name = "Địa tầng mẫu — Nền sét dẻo cứng"
                st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                _invalidate_prelim_cache()
                st.rerun()
            elif sample_choice == "Nền đất yếu (Bùn sét TP.HCM)":
                soil.soil_layers = get_default_geotech_layers(soft_soil=True)
                soil.geotech_report_name = "Địa tầng mẫu — Nền bùn sét yếu TP.HCM"
                st.session_state[f"geo_ed_rev_{ver}"] = st.session_state.get(f"geo_ed_rev_{ver}", 0) + 1
                _invalidate_prelim_cache()
                st.rerun()

        if getattr(soil, "geotech_report_name", ""):
            st.caption(f"📄 Nguồn hồ sơ hiện hành: **{soil.geotech_report_name}**")

        ed_rev = st.session_state.get(f"geo_ed_rev_{ver}", 0)
        z_cur = 0.0
        ed_rows = []
        for idx, ly in enumerate(soil.soil_layers):
            h_i = float(ly.get("thickness_m", 2.0) or 2.0)
            z_next = round(z_cur + h_i, 2)
            ed_rows.append(
                {
                    "✍️ Lớp": str(ly.get("layer_no", f"Lớp {idx + 1}")),
                    "✍️ Tên đất & Trạng thái": str(ly.get("name", f"Lớp đất {idx + 1}")),
                    "✍️ Loại đất": str(ly.get("soil_type", "Sét / Á sét")),
                    "✍️ Dày h (m)": h_i,
                    "🤖 Độ sâu (m)": f"{z_cur:.1f} → {z_next:.1f}",
                    "✍️ γ (kN/m³)": float(ly.get("gamma_kN_m3", 18.5)),
                    "✍️ φ (°)": float(ly.get("phi_deg", 14.0)),
                    "✍️ c (kPa)": float(ly.get("c_kPa", 15.0)),
                    "✍️ e": float(ly.get("e_void", 0.80)),
                    "✍️ IL": float(ly.get("IL", 0.50)),
                    "✍️ E₀ (MPa)": float(ly.get("E0_MPa", 10.0)),
                    "✍️ SPT N₃₀": int(ly.get("spt_N", 8)),
                }
            )
            z_cur = z_next

        edited_geo = st.data_editor(
            pd.DataFrame(ed_rows),
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            disabled=["🤖 Độ sâu (m)"],
            column_config={
                "✍️ Loại đất": st.column_config.SelectboxColumn(options=["Cát", "Sét / Á sét", "Đất yếu"]),
                "✍️ Dày h (m)": st.column_config.NumberColumn(min_value=0.2, max_value=40.0, step=0.2, format="%.2f"),
                "✍️ γ (kN/m³)": st.column_config.NumberColumn(min_value=12.0, max_value=24.0, step=0.1, format="%.1f"),
                "✍️ φ (°)": st.column_config.NumberColumn(min_value=0.0, max_value=45.0, step=0.5, format="%.1f"),
                "✍️ c (kPa)": st.column_config.NumberColumn(min_value=0.0, max_value=120.0, step=1.0, format="%.1f"),
                "✍️ e": st.column_config.NumberColumn(min_value=0.3, max_value=3.0, step=0.02, format="%.2f"),
                "✍️ IL": st.column_config.NumberColumn(min_value=-0.5, max_value=2.5, step=0.05, format="%.2f"),
                "✍️ E₀ (MPa)": st.column_config.NumberColumn(min_value=1.0, max_value=80.0, step=0.5, format="%.1f"),
                "✍️ SPT N₃₀": st.column_config.NumberColumn(min_value=0, max_value=100, step=1),
            },
            key=f"geo_layers_editor_{ver}_{ed_rev}",
        )

        new_layers: List[Dict[str, Any]] = []
        for idx, (_, r) in enumerate(edited_geo.iterrows()):
            if pd.isna(r["✍️ Dày h (m)"]) or float(r["✍️ Dày h (m)"]) <= 0:
                continue
            new_layers.append(
                {
                    "layer_no": str(r["✍️ Lớp"]).strip() if pd.notna(r["✍️ Lớp"]) and str(r["✍️ Lớp"]).strip() else f"Lớp {idx + 1}",
                    "name": str(r["✍️ Tên đất & Trạng thái"]).strip() if pd.notna(r["✍️ Tên đất & Trạng thái"]) else f"Lớp đất {idx + 1}",
                    "soil_type": str(r["✍️ Loại đất"]).strip() if pd.notna(r["✍️ Loại đất"]) else "Sét / Á sét",
                    "thickness_m": float(r["✍️ Dày h (m)"]),
                    "gamma_kN_m3": float(r["✍️ γ (kN/m³)"]) if pd.notna(r["✍️ γ (kN/m³)"]) else 18.5,
                    "phi_deg": float(r["✍️ φ (°)"]) if pd.notna(r["✍️ φ (°)"]) else 14.0,
                    "c_kPa": float(r["✍️ c (kPa)"]) if pd.notna(r["✍️ c (kPa)"]) else 15.0,
                    "e_void": float(r["✍️ e"]) if pd.notna(r["✍️ e"]) else 0.80,
                    "IL": float(r["✍️ IL"]) if pd.notna(r["✍️ IL"]) else 0.50,
                    "E0_MPa": float(r["✍️ E₀ (MPa)"]) if pd.notna(r["✍️ E₀ (MPa)"]) else 10.0,
                    "spt_N": int(round(float(r["✍️ SPT N₃₀"]))) if pd.notna(r["✍️ SPT N₃₀"]) else 8,
                }
            )
        if new_layers:
            soil.soil_layers = new_layers

        gb1, gb2, gb3, gb4, gb5 = st.columns(5, gap="small")
        with gb1:
            soil.groundwater_depth_m = st.number_input(
                "✍️ Mực nước ngầm (m)", 0.0, 20.0, float(getattr(soil, "groundwater_depth_m", 3.0)), 0.2, key=f"geo_gwl_t1_{ver}"
            )
        with gb2:
            soil.assumed_footing_b_m = st.number_input(
                "✍️ Bề rộng móng b (m)", 0.8, 4.0, float(getattr(soil, "assumed_footing_b_m", 1.4)), 0.1, key=f"geo_b_t1_{ver}"
            )
        with gb3:
            soil.soil_m1 = st.number_input(
                "✍️ Hệ số m₁", 0.90, 1.40, float(getattr(soil, "soil_m1", 1.05)), 0.05, key=f"geo_m1_t1_{ver}"
            )
        with gb4:
            soil.soil_m2 = st.number_input(
                "✍️ Hệ số m₂", 0.90, 1.30, float(getattr(soil, "soil_m2", 1.00)), 0.05, key=f"geo_m2_t1_{ver}"
            )
        with gb5:
            soil.soil_ktc = st.number_input(
                "✍️ Hệ số k_tc", 1.00, 1.20, float(getattr(soil, "soil_ktc", 1.00)), 0.05, key=f"geo_ktc_t1_{ver}"
            )

        geo_bearing = calc_bearing_from_geotech(
            soil.soil_layers,
            df_m=soil.foundation_depth_m,
            b_m=soil.assumed_footing_b_m,
            gwl_m=soil.groundwater_depth_m,
            m1=soil.soil_m1,
            m2=soil.soil_m2,
            ktc=soil.soil_ktc,
        )
        soil.soil_bearing_R0_kPa = float(geo_bearing["R_kPa"])
        soil.soil_gamma_avg_kN_m3 = float(geo_bearing["gamma_ii_above"])
        active_memo_md = geo_bearing["memo_md"]
        active_warnings = list(geo_bearing["warnings"])

        # Đồng bộ luôn sức chịu tải cọc theo SPT nếu công trình đang dùng Móng cọc ép
        if soil.foundation_type == "Móng cọc ép":
            conc_p = get_concrete(info.materials.concrete_grade)
            geo_pile = calc_pile_capacity_spt(
                soil.soil_layers,
                df_m=soil.foundation_depth_m,
                pile_len_m=float(getattr(soil, "pile_length_m", 12.0)),
                pile_sec_mm=int(soil.pile_section_mm or 250),
                safety_factor=float(getattr(soil, "pile_safety_factor", 2.5)),
                pile_concrete_Rb_MPa=conc_p.Rb,
                importance_class=info.importance_class,
                pile_rebar_Rsc_MPa=get_rebar(info.materials.main_rebar_grade).Rsc,
            )
            soil.pile_capacity_kN = float(geo_pile["P_design_kN"])

    if abs(float(soil.soil_bearing_R0_kPa) - old_r0) > 0.05 or abs(float(soil.pile_capacity_kN) - old_ptk) > 0.05:
        _invalidate_prelim_cache()

    for w in active_warnings:
        st.warning(f"⚠️ {w}")

    gamma_tb = float(getattr(soil, "soil_gamma_avg_kN_m3", 18.5))
    net_r = round(max(20.0, soil.soil_bearing_R0_kPa - 20.0 * soil.foundation_depth_m), 1)
    gm1, gm2, gm3, gm4 = st.columns(4, gap="small")
    gm1.metric(
        "🤖 Nguồn địa chất",
        "Chọn nhanh" if soil.soil_input_mode == "quick_tcvn" else f"Hồ sơ ({len(soil.soil_layers)} lớp)",
        "Đồng bộ sang Móng",
    )
    gm2.metric("🤖 Cường độ đất nền R", f"{soil.soil_bearing_R0_kPa:.1f} kPa", "TCVN 9362:2012")
    gm3.metric("🤖 Dung trọng γ_tb", f"{gamma_tb:.1f} kN/m³", f"MNN = {float(getattr(soil, 'groundwater_depth_m', 3.0)):.1f} m")
    gm4.metric(
        "🤖 Cường độ tính đổi R_net",
        f"{net_r:.1f} kPa",
        f"Df hiện hành = {soil.foundation_depth_m:.1f} m",
        help="Cường độ đất nền hữu ích (tịnh) sau khi trừ trọng lượng bản thân móng & đất đắp: R_net = max(20, R − 20·Df) theo Mục 4.6.7 TCVN 9362:2012. Xem chi tiết trong mục Thuyết minh & Bảng tra phía trên.",
    )

    if active_memo_md:
        with st.expander("📝 Thuyết minh tính toán cường độ đất nền R từ Hồ sơ địa chất", expanded=False):
            st.markdown(active_memo_md)


def _render_foundation_workspace(
    info: ProjectInfo,
    ver: int,
    fnd_els: List[DetailedPreliminaryElement],
    draft: Dict[str, Tuple[int, int]],
    prev_rev: int,
) -> bool:
    """Khu vực thiết lập Giải pháp Móng, Sơ bộ kích thước Móng & Bản vẽ Mặt bằng Móng 2D (trong Tab Thông số đầu vào)."""
    soil = info.soil
    if not getattr(soil, "soil_layers", None):
        soil.soil_layers = get_default_geotech_layers(soft_soil=(soil.foundation_type == "Móng cọc ép"))

    old_ft = str(soil.foundation_type)
    old_df = float(soil.foundation_depth_m)
    from models.substructure_model import sync_foundation_depth_with_neck
    soil.foundation_depth_m = sync_foundation_depth_with_neck(info)
    old_ptk = float(soil.pile_capacity_kN)
    old_r0 = float(soil.soil_bearing_R0_kPa)

    src_lbl = (
        "⚡ Chọn nhanh (TCVN 9362:2012)"
        if getattr(soil, "soil_input_mode", "quick_tcvn") == "quick_tcvn"
        else f"📑 Hồ sơ địa chất chi tiết ({len(soil.soil_layers)} lớp)"
    )
    render_zone_header(
        "Giải pháp Nền móng, Thông số cọc & Tham số quy đổi từ Địa chất (Tab 1)",
        "mixed",
        f"Nguồn địa chất đang đồng bộ: {src_lbl} • Đổi địa chất tại Tab 1: Thông tin dự án",
    )

    f_types = ["Móng đơn", "Móng băng", "Móng cọc ép"]
    c1, c2 = st.columns([1.2, 1.0], gap="medium")
    with c1:
        soil.foundation_type = st.selectbox(
            "✍️ Giải pháp móng dự kiến",
            f_types,
            index=f_types.index(soil.foundation_type) if soil.foundation_type in f_types else 1,
            key=f"soil_ftype_{ver}",
        )
    with c2:
        st.number_input(
            "🤖 Chiều sâu chôn móng Df = Chiều dài cổ cột (m)",
            min_value=0.0,
            max_value=10.0,
            value=float(soil.foundation_depth_m),
            step=0.1,
            disabled=True,
            help="Tự động đồng bộ bằng Chiều dài cổ cột khai báo ở Tab 1 (Thông tin dự án).",
            key=f"fnd_df_synced_neck_{ver}_{float(soil.foundation_depth_m):.2f}",
        )

    is_pile = soil.foundation_type == "Móng cọc ép"
    is_geotech = getattr(soil, "soil_input_mode", "quick_tcvn") == "geotech_report"
    geo_pile_res = None
    geo_bearing_res = None

    if is_geotech:
        geo_bearing_res = calc_bearing_from_geotech(
            soil.soil_layers,
            df_m=soil.foundation_depth_m,
            b_m=float(getattr(soil, "assumed_footing_b_m", 1.4)),
            gwl_m=float(getattr(soil, "groundwater_depth_m", 3.0)),
            m1=float(getattr(soil, "soil_m1", 1.05)),
            m2=float(getattr(soil, "soil_m2", 1.00)),
            ktc=float(getattr(soil, "soil_ktc", 1.00)),
        )
        soil.soil_bearing_R0_kPa = float(geo_bearing_res["R_kPa"])
        soil.soil_gamma_avg_kN_m3 = float(geo_bearing_res["gamma_ii_above"])

    if is_pile:
        p_sec_opts = [200, 250, 300]
        if is_geotech:
            pc1, pc2, pc3 = st.columns(3, gap="small")
            with pc1:
                soil.pile_section_mm = st.selectbox(
                    "✍️ Tiết diện cọc vuông (mm)",
                    p_sec_opts,
                    index=p_sec_opts.index(soil.pile_section_mm) if soil.pile_section_mm in p_sec_opts else 1,
                    key=f"pile_sec_{ver}",
                )
            with pc2:
                soil.pile_length_m = st.number_input(
                    "✍️ Chiều dài cọc dự kiến Lp (m)",
                    min_value=4.0,
                    max_value=40.0,
                    value=float(getattr(soil, "pile_length_m", 12.0)),
                    step=1.0,
                    key=f"geo_pile_len_{ver}",
                )
            with pc3:
                soil.pile_safety_factor = st.number_input(
                    "✍️ Hệ số an toàn tổng FS (TCVN 10304)",
                    min_value=1.6,
                    max_value=3.5,
                    value=float(getattr(soil, "pile_safety_factor", 2.5)),
                    step=0.1,
                    key=f"geo_pile_fs_{ver}",
                )

            conc_pile = get_concrete(info.materials.concrete_grade)
            geo_pile_res = calc_pile_capacity_spt(
                soil.soil_layers,
                df_m=soil.foundation_depth_m,
                pile_len_m=soil.pile_length_m,
                pile_sec_mm=soil.pile_section_mm,
                safety_factor=soil.pile_safety_factor,
                pile_concrete_Rb_MPa=conc_pile.Rb,
                importance_class=info.importance_class,
                pile_rebar_Rsc_MPa=get_rebar(info.materials.main_rebar_grade).Rsc,
            )
            soil.pile_capacity_kN = float(geo_pile_res["P_design_kN"])
            for w in geo_pile_res["warnings"]:
                st.warning(f"⚠️ {w}")
        else:
            pc1, pc2, pc3, pc_hd = st.columns([0.95, 0.95, 1.35, 0.50], gap="small")
            with pc1:
                soil.pile_section_mm = st.selectbox(
                    "✍️ Cọc vuông (mm)",
                    p_sec_opts,
                    index=p_sec_opts.index(soil.pile_section_mm) if soil.pile_section_mm in p_sec_opts else 1,
                    key=f"pile_sec_{ver}",
                )
            with pc2:
                soil.pile_length_m = st.number_input(
                    "✍️ Dài cọc Lp (m)",
                    min_value=4.0,
                    max_value=40.0,
                    value=float(getattr(soil, "pile_length_m", 12.0)),
                    step=1.0,
                    key=f"pile_len_q_{ver}",
                )
            with pc3:
                soil.quick_pile_capacity_kN = st.number_input(
                    "✍️ Sức chịu tải 1 cọc P_tk (kN) — TCVN 10304:2025",
                    min_value=150.0,
                    max_value=1200.0,
                    value=float(getattr(soil, "quick_pile_capacity_kN", soil.pile_capacity_kN)),
                    step=25.0,
                    key=f"pile_cap_q_{ver}",
                )
                soil.pile_capacity_kN = float(soil.quick_pile_capacity_kN)
            with pc_hd:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop(
                        "📖 HD",
                        help="Hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk theo TCVN 10304:2025",
                        use_container_width=True,
                    ):
                        _render_tcvn10304_pile_guide(soil.pile_section_mm, soil.quick_pile_capacity_kN)
                elif st.button("📖 HD", key=f"btn_pile_hd_{ver}", use_container_width=True):
                    st.session_state[f"sh_pile_hd_{ver}"] = not st.session_state.get(f"sh_pile_hd_{ver}", False)

            if getattr(st, "popover", None) is None and st.session_state.get(f"sh_pile_hd_{ver}", False):
                with st.container(border=True):
                    _render_tcvn10304_pile_guide(soil.pile_section_mm, soil.quick_pile_capacity_kN)

    # Hệ Giằng móng theo từng cặp móng & Đà kiềng (cốt ±0.00 / -H_cổ) được cấu hình chi tiết ở khu vực bên dưới
    _tb_before = (bool(getattr(soil, "tie_beam_enabled", True)), int(getattr(soil, "tie_beam_b_mm", 200) or 200), int(getattr(soil, "tie_beam_h_mm", 350) or 350))
    _tb_after = _tb_before

    # Nếu đổi loại móng / Df / P_tk -> làm mới sơ bộ ngay lập tức và GIỮ NGUYÊN TAB MÓNG
    if (
        str(soil.foundation_type) != old_ft
        or abs(float(soil.foundation_depth_m) - old_df) > 0.01
        or abs(float(soil.pile_capacity_kN) - old_ptk) > 0.05
        or abs(float(soil.soil_bearing_R0_kPa) - old_r0) > 0.05
    ):
        _invalidate_prelim_cache()
        if str(soil.foundation_type) != old_ft:
            st.session_state["_p1_force_input_subtab"] = "foundation"
            st.rerun()

    # 4 Metric tổng hợp tham số nền móng đang đồng bộ
    gamma_tb = float(getattr(soil, "soil_gamma_avg_kN_m3", 18.5))
    if is_pile:
        sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
        sc1.metric("🤖 Giải pháp móng", "Móng cọc ép", "TCVN 10304:2025")
        sc2.metric("🤖 P_tk (1 cọc)", f"{soil.pile_capacity_kN:.1f} kN", f"Cọc {soil.pile_section_mm}×{soil.pile_section_mm}")
        sc3.metric("🤖 Tải tối đa 1 cọc (÷1.15)", f"{soil.pile_capacity_kN / 1.15:.1f} kN", "Dùng sơ bộ số cọc")
        if geo_pile_res is not None:
            sc4.metric(
                "🤖 Cực hạn R_c,u (SPT)",
                f"{geo_pile_res['R_cu_kN']:.0f} kN",
                f"Mũi {geo_pile_res['Q_tip_kN']:.0f} + Thành {geo_pile_res['Q_skin_kN']:.0f}",
            )
        else:
            sc4.metric("🤖 Chiều sâu chôn móng", f"Df = {soil.foundation_depth_m:.1f} m", "Nguồn chọn nhanh")
        if geo_pile_res is not None:
            with st.expander("📝 Thuyết minh & Chi tiết tính ma sát thành cọc theo SPT (TCVN 10304:2025)", expanded=False):
                st.markdown(geo_pile_res["memo_md"])
                if geo_pile_res["detail_rows"]:
                    st.dataframe(pd.DataFrame(geo_pile_res["detail_rows"]), use_container_width=True, hide_index=True)
    else:
        net_r = round(max(20.0, soil.soil_bearing_R0_kPa - 20.0 * soil.foundation_depth_m), 1)
        sc1, sc2, sc3, sc4 = st.columns(4, gap="small")
        sc1.metric("🤖 Giải pháp móng", soil.foundation_type, "TCVN 9362:2012")
        sc2.metric("🤖 Cường độ R (từ Địa chất)", f"{soil.soil_bearing_R0_kPa:.1f} kPa", "TCVN 9362:2012")
        sc3.metric("🤖 TL bản thân móng+đất", f"{20.0 * soil.foundation_depth_m:.1f} kPa", f"γ_tb=20.0 × Df={soil.foundation_depth_m:.1f}m")
        sc4.metric("🤖 Cường độ tính đổi R_net", f"{net_r:.1f} kPa", "R − 20·Df (TCVN 9362)")

    # Bảng chọn Sơ bộ kích thước Móng
    st.divider()
    from ui.components.p1_substructure_tab import render_substructure_tie_plinth_editor

    _fnd_changed_box = [False]

    def _render_foundation_table_inside_part1() -> bool:
        st.markdown(f"**📋 Bảng Sơ bộ Kích thước {soil.foundation_type} ({len(fnd_els)} móng/trục)**")
        _chg = _render_prelim_category_tab(
        "fnd",
        fnd_els,
        draft,
        ver,
        prev_rev,
        foundation_type=soil.foundation_type,
    )
        _fnd_changed_box[0] = bool(_chg)
        return bool(_chg)

    render_substructure_tie_plinth_editor(
        info=info,
        ver=ver,
        fnd_els=fnd_els,
        draft=draft,
        plotly_cfg=_PLOTLY_CFG,
        render_foundation_inputs_cb=_render_foundation_table_inside_part1,
    )
    return bool(_fnd_changed_box[0])


def _render_tab_soil_foundation(info: ProjectInfo, ver: int) -> None:
    """Hàm tương thích ngược: hiển thị Địa chất & Mặt bằng Móng."""
    _render_geotech_section(info, ver)
    st.divider()
    render_foundation_plan_editor(info, ver)


@_fragment
def _render_tab_input_unified_fragment(info: ProjectInfo, ver: int, layers: List[Any]) -> None:
    """
    Tab gộp '⚙️ Thông số đầu vào':
    1. Vật liệu & Cấp độ bền (thu gọn mặc định).
    2. Bố trí Dầm – Sàn – Cột – Cầu thang & Sơ bộ Tiết diện + Mặt bằng 2D AutoCAD (chế độ Soi).
    3. Phần Móng (Giải pháp, Thông số cọc, Sơ bộ Móng & Bản vẽ Mặt bằng Móng 2D tương tác).
    4. Xác nhận Áp dụng đồng bộ toàn bộ cấu kiện (Sàn, Dầm, Cột, Móng — Tab 1 → Tab 6).
    """
    lrev: int = st.session_state.get("layout_rev", 0)

    # 1. KHỐI VẬT LIỆU & CẤP ĐỘ BỀN (CÓ CHẾ ĐỘ THU GỌN)
    mat_hdr = (
        f"🧱 Vật liệu & Cấp độ bền (TCVN 5574:2018) — "
        f"BT {info.materials.concrete_grade} • Thép chính {info.materials.main_rebar_grade} • "
        f"Sàn {info.materials.slab_rebar_grade} • Đai {info.materials.stirrup_rebar_grade} "
        f"(nhấn để mở / thu gọn)"
    )
    with st.expander(mat_hdr, expanded=False):
        _render_materials_section(info, ver)

    # 2. THANH 6 SUB-TAB TUẦN TỰ (CÓ KHÓA NHẢY CÓC): CỘT -> DẦM -> SÀN -> CẦU THANG -> PHẦN NGẦM -> SƠ BỘ TOÀN NHÀ
    from core.workflow_state import (
        STEP1_INPUT_SUBTABS,
        commit_node,
        evaluate_node_status,
        get_workflow_state,
        is_node_confirmed,
        is_p1_subtab_unlocked,
    )
    from ui.components.p1_layered_adapter import build_layered_plan_for_subtab, build_subtab_payload
    from ui.workflow_ui import inject_workflow_css, render_confirm_and_nav_bar, render_design_feedback_banner

    inject_workflow_css()
    render_design_feedback_banner()

    _wf_sub = get_workflow_state()
    _forced_sub = st.session_state.pop("_p1_force_input_subtab", None)
    if _forced_sub is not None:
        _sub_alias = {
            "column": "col",
            "col": "col",
            "beam": "beam",
            "slab": "slab",
            "stair": "stair",
            "foundation": "substructure",
            "substructure": "substructure",
            "all": "overview_3d",
            "overview_3d": "overview_3d",
        }
        _tgt_sub = _sub_alias.get(str(_forced_sub), "col")
        if is_p1_subtab_unlocked(_tgt_sub):
            _wf_sub["active_p1_subtab"] = _tgt_sub

    # Đảm bảo không bao giờ đứng ở sub-tab đang bị khóa
    if not is_p1_subtab_unlocked(_wf_sub.get("active_p1_subtab", "col")):
        _wf_sub["active_p1_subtab"] = "col"

    _sub_icons = {
        "col": "🏛️ Cột",
        "beam": "➖ Dầm",
        "slab": "🟦 Sàn",
        "stair": "🪜 Cầu thang",
        "substructure": "⚓ Phần ngầm",
        "overview_3d": "📋 Sơ bộ toàn nhà",
    }
    _sub_cols = st.columns(len(STEP1_INPUT_SUBTABS), gap="small")
    for _si, (_scol, (_sid, _)) in enumerate(zip(_sub_cols, STEP1_INPUT_SUBTABS), start=1):
        _s_unl = is_p1_subtab_unlocked(_sid)
        _s_done = is_node_confirmed(f"step1_{_sid}")
        _s_act = _wf_sub["active_p1_subtab"] == _sid
        with _scol:
            if _s_act:
                _s_cls, _s_pref = "ng-tab-active", f"{_si}. "
            elif _s_done:
                _s_cls, _s_pref = "ng-tab-done", "✓ "
            elif not _s_unl:
                _s_cls, _s_pref = "ng-tab-locked", "🔒 "
            else:
                _s_cls, _s_pref = "ng-tab-done", f"{_si}. "
            st.markdown(f'<span class="{_s_cls}" style="display:none"></span>', unsafe_allow_html=True)
            if st.button(
                f"{_s_pref}{_sub_icons[_sid]}",
                key=f"p1_seq_sub_{_sid}_{ver}",
                disabled=not _s_unl,
                use_container_width=True,
                help=(
                    f"Mở mục {_sub_icons[_sid]}"
                    if _s_unl
                    else "Bị khóa — Hãy nhấn nút Xác nhận ở mục trước đó trước khi đi tiếp."
                ),
            ):
                _wf_sub["active_p1_subtab"] = _sid
                st.rerun()

    active_sub_id = str(_wf_sub["active_p1_subtab"])

    # Trạng thái xác nhận dựng 3D ở tab "6. Sơ bộ toàn nhà" (mặc định tắt để nhẹ máy & mượt khi chuyển tab)
    _ov_3d_flag_key = f"p1_ov_confirm_3d_{ver}"
    _ov_3d_run_key = f"p1_ov_confirm_3d_run_{ver}"
    _cur_run_id_3d = int(st.session_state.get("_render_run_id", 0))
    if active_sub_id != "overview_3d":
        st.session_state[_ov_3d_flag_key] = False
        st.session_state.pop(_ov_3d_run_key, None)
    else:
        _last_run_id_3d = int(st.session_state.get(_ov_3d_run_key, 0))
        if (
            st.session_state.get(_ov_3d_flag_key, False)
            and _cur_run_id_3d > 0
            and _last_run_id_3d > 0
            and (_cur_run_id_3d - _last_run_id_3d) > 1
        ):
            st.session_state[_ov_3d_flag_key] = False
        if st.session_state.get(_ov_3d_flag_key, False) and _cur_run_id_3d > 0:
            st.session_state[_ov_3d_run_key] = _cur_run_id_3d

    # Giữ tương thích với các điều kiện so sánh cũ bên dưới
    story_names = [s.name for s in info.stories]
    _forced_st = st.session_state.pop("_p1_force_story_idx", None)

    # Bộ chọn tầng / đợt cột RIÊNG cho từng tab (Cột, Dầm, Sàn, Cầu thang)
    # Riêng Tab Sàn gồm đầy đủ: Sàn Tầng 1 (-1), Sàn Tầng 2 (0), Sàn Tầng 3 (1), ..., Sàn Tầng Mái (N-1)
    from ui.components.p1_ground_slab import (
        calc_ground_slab_stats,
        get_or_sync_ground_slab,
        plot_ground_slab_plan_2d,
        render_ground_slab_editor,
    )

    def _fmt_slab_floor_name(idx_val: int) -> str:
        if idx_val == -1:
            return "Sàn Tầng 1"
        return f"Sàn {get_story_slab_level_name(info.stories, idx_val)}"

    _per_tab_story_key = f"p1_story_sel_{active_sub_id}_{ver}"
    _valid_opts = ([-1] + list(range(len(story_names)))) if active_sub_id == "slab" else list(range(len(story_names)))
    if _forced_st is not None and int(_forced_st) in _valid_opts:
        st.session_state[_per_tab_story_key] = int(_forced_st)
    elif _per_tab_story_key not in st.session_state or int(st.session_state[_per_tab_story_key]) not in _valid_opts:
        st.session_state[_per_tab_story_key] = _valid_opts[0]

    k_ecc = float(st.session_state.get("prelim_k_ecc", 1.25))
    is_ground_floor_slab = False

    if active_sub_id in ("col", "beam", "slab", "stair"):
        _sel_bar = st.columns([1.45, 1.05, 0.75, 1.35, 0.45] if active_sub_id == "col" else [1.65, 1.25, 0.85], gap="small")
        with _sel_bar[0]:
            if active_sub_id == "col":
                _sel_lbl = "✍️ Chọn đợt cột thiết kế:"
                _fmt_fn = lambda i: f"Đợt cột {story_names[i]} (H={info.stories[i].height_m}m)"
            elif active_sub_id == "beam":
                _sel_lbl = "✍️ Chọn tầng thiết kế Dầm (Tầng 2 → Tầng Mái):"
                _fmt_fn = lambda i: f"Dầm {get_story_slab_level_name(info.stories, i)}"
            elif active_sub_id == "slab":
                _sel_lbl = "✍️ Chọn tầng thiết kế Sàn (Sàn Tầng 1 → Sàn Tầng Mái):"
                _fmt_fn = _fmt_slab_floor_name
            else:
                _sel_lbl = "✍️ Chọn tầng xem mặt bằng Cầu thang:"
                _fmt_fn = lambda i: f"Sàn {get_story_slab_level_name(info.stories, i)}"

            raw_tab_sel = int(
                st.selectbox(
                    _sel_lbl,
                    _valid_opts,
                    format_func=_fmt_fn,
                    key=_per_tab_story_key,
                )
            )
        is_ground_floor_slab = (active_sub_id == "slab" and raw_tab_sel == -1)
        sel_s_idx = 0 if is_ground_floor_slab else raw_tab_sel
        story = info.stories[sel_s_idx]
        slab_lvl_lbl = "Sàn Tầng 1" if is_ground_floor_slab else _fmt_slab_floor_name(sel_s_idx)

        with _sel_bar[1]:
            copy_src_opts = [i for i in _valid_opts if i != raw_tab_sel]
            src_idx = (
                st.selectbox(
                    "✍️ Chép thông số từ tầng:",
                    copy_src_opts,
                    format_func=_fmt_fn,
                    key=f"copy_src_{active_sub_id}_{ver}_{raw_tab_sel}",
                )
                if copy_src_opts
                else None
            )
        with _sel_bar[2]:
            st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
            bc_a, bc_b = st.columns(2, gap="small")
            with bc_a:
                if src_idx is not None and st.button("📋", help="Chép cấu kiện từ tầng đã chọn sang tầng này", use_container_width=True, key=f"btn_copy_{active_sub_id}_{ver}_{raw_tab_sel}"):
                    if active_sub_id == "slab" and is_ground_floor_slab:
                        # Chép từ tầng trên (0..N-1) xuống Sàn Tầng 1
                        gcfg = get_or_sync_ground_slab(info)
                        src_s = info.stories[src_idx]
                        for kb, h_v in src_s.bay_thickness_mm.items():
                            if kb in gcfg["bay_thickness_mm"]:
                                gcfg["bay_thickness_mm"][kb] = int(h_v)
                        for kb, m_v in src_s.bay_modes.items():
                            if kb in gcfg["bay_modes"]:
                                gcfg["bay_modes"][kb] = "Trống" if m_v == "Trống" else "Sàn chính"
                        st.session_state[f"gslab_ed_rev_{ver}"] = int(st.session_state.get(f"gslab_ed_rev_{ver}", 0)) + 1
                        st.session_state.tab4_flash = f"Đã chép thông số từ {_fmt_slab_floor_name(src_idx)} sang Sàn Tầng 1."
                    elif active_sub_id == "slab" and src_idx == -1:
                        # Chép từ Sàn Tầng 1 lên tầng trên
                        gcfg = get_or_sync_ground_slab(info)
                        for kb, h_v in gcfg["bay_thickness_mm"].items():
                            if kb in story.bay_thickness_mm:
                                story.bay_thickness_mm[kb] = int(h_v)
                        for kb, m_v in gcfg["bay_modes"].items():
                            if kb in story.bay_modes:
                                story.bay_modes[kb] = "Trống" if m_v == "Trống" else "Sàn chính"
                        st.session_state.tab4_flash = f"Đã chép thông số từ Sàn Tầng 1 sang {slab_lvl_lbl}."
                    else:
                        src_s = info.stories[src_idx]
                        if active_sub_id == "col":
                            story.column_sections = copy.deepcopy(src_s.column_sections)
                        elif active_sub_id == "beam":
                            story.beams = copy.deepcopy(src_s.beams)
                        elif active_sub_id == "slab":
                            story.bay_modes = copy.deepcopy(src_s.bay_modes)
                            story.bay_thickness_mm = copy.deepcopy(src_s.bay_thickness_mm)
                            story.bay_loads = copy.deepcopy(src_s.bay_loads)
                            story.slab_partition_walls = copy.deepcopy(src_s.slab_partition_walls)
                            story.front_cantilever_m = src_s.front_cantilever_m
                            story.rear_cantilever_m = src_s.rear_cantilever_m
                            story.front_cantilever_h_mm = src_s.front_cantilever_h_mm
                            story.rear_cantilever_h_mm = src_s.rear_cantilever_h_mm
                        else:
                            story.bay_modes = copy.deepcopy(src_s.bay_modes)
                            story.beams = copy.deepcopy(src_s.beams)
                        st.session_state.tab4_flash = f"Đã chép thông số từ {_fmt_fn(src_idx)} sang {_fmt_fn(raw_tab_sel)}."
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()
            with bc_b:
                if st.button("🔄", help="Khôi phục mẫu chuẩn cho tầng này", use_container_width=True, key=f"btn_reset_{active_sub_id}_{ver}_{raw_tab_sel}"):
                    if active_sub_id == "slab" and is_ground_floor_slab:
                        gcfg = get_or_sync_ground_slab(info)
                        for kb in list(gcfg["bay_modes"].keys()):
                            gcfg["bay_modes"][kb] = "Sàn chính"
                            gcfg["bay_thickness_mm"][kb] = 100
                        st.session_state[f"gslab_ed_rev_{ver}"] = int(st.session_state.get(f"gslab_ed_rev_{ver}", 0)) + 1
                    else:
                        preset = "roof" if story.is_roof else "typical"
                        if active_sub_id == "beam":
                            story.beams = generate_default_story_beams(info.grid, info.preliminary)
                        elif active_sub_id == "slab":
                            story.bay_modes = generate_default_bay_modes(info.grid, is_roof=story.is_roof)
                            story.bay_thickness_mm = {k: int(info.preliminary.slab_h_mm) for k in story.bay_modes}
                        else:
                            story.bay_modes = generate_default_bay_modes(info.grid, is_roof=story.is_roof)
                            story.bay_thickness_mm = {k: int(info.preliminary.slab_h_mm) for k in story.bay_modes}
                            story.beams = generate_default_story_beams(info.grid, info.preliminary)
                            story.walls = generate_default_walls(info.grid, preset=preset)
                    info.ensure_story_layouts()
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev = lrev + 1
                    st.rerun()

        if active_sub_id == "col":
            with _sel_bar[3]:
                k_ecc = st.slider(
                    "✍️ Hệ số k sơ bộ cột (giữa 1.15 • biên 1.25 • góc 1.4)",
                    1.10,
                    1.65,
                    float(st.session_state.get("prelim_k_ecc", 1.25)),
                    0.05,
                    key=f"prelim_k_slider_{ver}",
                )
                st.session_state.prelim_k_ecc = k_ecc
            with _sel_bar[4]:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop("📖", help="Thuyết minh chọn hệ số lệch tâm sơ bộ cột k (TCVN 5574 & 9386)", use_container_width=True):
                        _render_k_factor_guide_body(k_ecc)
    else:
        sel_s_idx = 0
        story = info.stories[0]
        slab_lvl_lbl = get_story_slab_level_name(info.stories, 0)

    is_ground_dk_level = False

    t4_msg = st.session_state.pop("tab4_flash", None)
    if t4_msg:
        st.success(t4_msg)

    # 3. TÍNH & CACHE BÁO CÁO SƠ BỘ TIẾT DIỆN + BẢN NHÁP DRAFT
    prelim_report = _get_cached_prelim_report(info, layers, k_ecc)
    sug = prelim_report.suggested_config
    all_detailed = prelim_report.detailed_elements

    if "prelim_reset_rev" not in st.session_state:
        st.session_state.prelim_reset_rev = 0
    if "prelim_draft_selections" not in st.session_state:
        st.session_state.prelim_draft_selections = {}
    if "prelim_applied_snapshot" not in st.session_state:
        st.session_state.prelim_applied_snapshot = None
    if st.session_state.get("prelim_snapshot_ver") != ver:
        st.session_state.prelim_snapshot_ver = ver
        st.session_state.prelim_applied_snapshot = None

    draft: Dict[str, Tuple[int, int]] = st.session_state.prelim_draft_selections
    if st.session_state.get("last_prelim_k_ecc") != k_ecc:
        st.session_state.last_prelim_k_ecc = k_ecc
        st.session_state.prelim_custom_applied = False
        st.session_state.prelim_applied_snapshot = None
        draft.clear()
        for el in all_detailed:
            draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
        st.session_state.prelim_reset_rev += 1

    cur_uids = {el.uid for el in all_detailed}
    for stale_uid in list(draft.keys()):
        if stale_uid not in cur_uids:
            del draft[stale_uid]

    use_current_model = bool(st.session_state.get("prelim_custom_applied", False))
    for el in all_detailed:
        if el.uid not in draft:
            draft[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm)) if use_current_model else (int(el.rec_b_mm), int(el.rec_h_mm))

    prev_rev = st.session_state.prelim_reset_rev

    slab_els = [el for el in all_detailed if el.category == "Sàn & Ban công"]
    beam_els = [el for el in all_detailed if el.category == "Dầm"]
    col_els = [el for el in all_detailed if el.category == "Cột"]
    fnd_els = [el for el in all_detailed if el.category == "Móng"]

    story_slab_els = [el for el in slab_els if _el_matches_story(el, sel_s_idx, story)]
    story_beam_els = [el for el in beam_els if _el_matches_story(el, sel_s_idx, story)]
    story_col_els = [el for el in col_els if _el_matches_story(el, sel_s_idx, story)]

    # Ánh xạ tương thích để khối editor bên dưới chạy đúng từng nhánh
    sub_opts = ["beam", "slab", "col", "stair", "substructure", "overview_3d"]
    active_sub = active_sub_id

    any_draft_changed = False
    plan_dark_bg = bool(st.session_state.get("plan_dark_bg", True))
    show_beam_lbl = bool(st.session_state.get(f"sh_bl_{ver}", True))

    # --- CHẾ ĐỘ TOÀN CHIỀU RỘNG: TAB PHẦN NGẦM (MÓNG — GIẰNG MÓNG THEO CẶP — ĐÀ KIỀNG CAD TCVN) ---
    if active_sub == "substructure":
        any_draft_changed = _render_foundation_workspace(info, ver, fnd_els, draft, prev_rev)

    # --- CHẾ ĐỘ 2 CỘT LIỀN MẠCH: PHẦN THÂN (DẦM / SÀN / CỘT / CẦU THANG / SƠ BỘ TOÀN NHÀ) + MẶT BẰNG AUTOCAD ---
    else:
        hl_b_key = f"hl_beams_{ver}_{sel_s_idx}"
        hl_s_key = f"hl_bays_{ver}_{sel_s_idx}"
        hl_c_key = f"hl_cants_{ver}_{sel_s_idx}"
        hl_col_key = f"hl_cols_{ver}_{sel_s_idx}"
        hl_sw_key = f"hl_sw_{ver}_{sel_s_idx}"
        for k_set in (hl_b_key, hl_s_key, hl_c_key, hl_col_key):
            if k_set not in st.session_state:
                st.session_state[k_set] = set()
        if hl_sw_key not in st.session_state:
            st.session_state[hl_sw_key] = False

        bay_choices = []
        for ix, lx in enumerate(info.grid.x_spans_m):
            for iy, ly in enumerate(info.grid.y_spans_m):
                lbl_bay = (
                    f"Ô ({info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}) × "
                    f"({info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}) [{lx:.1f}×{ly:.1f}m]"
                )
                bay_choices.append((ix, iy, lbl_bay))

        edit_col, plot_col = st.columns([1.22, 1.12], gap="medium")

        with edit_col:
            from ui.components.p1_prelim_guides import render_subtab_header_with_guide

            _sub_hdr_titles = {
                "col": f"Thiết lập & Chọn Sơ bộ Tiết diện Cột — Đợt cột {story.name} (tích ✨ Soi để phát sáng)",
                "beam": f"Thiết lập & Chọn Sơ bộ Tiết diện Dầm — {slab_lvl_lbl} (tích ✨ Soi để phát sáng)",
                "slab": f"Thiết lập & Chọn Sơ bộ Bề dày Sàn — {slab_lvl_lbl} (tích ✨ Soi để phát sáng)",
                "stair": f"Thiết lập Ô Cầu thang — {slab_lvl_lbl}",
                "overview_3d": "Tổng hợp Sơ bộ Tiết diện Toàn công trình",
            }
            render_subtab_header_with_guide(
                title=_sub_hdr_titles.get(active_sub_id, f"Thiết lập & Chọn Sơ bộ Tiết diện — {slab_lvl_lbl}"),
                guide_kind=active_sub_id,
                ver=ver,
            )

            # --- SUB 1: DẦM ---
            if active_sub == sub_opts[0]:
                cur_hl_beams = st.session_state[hl_b_key]
                b_match_map: Dict[str, DetailedPreliminaryElement | None] = {
                    b.beam_id: _match_beam_prelim_el(b, sel_s_idx, story, story_beam_els) for b in story.beams
                }
                extra_b = [int(b.b_mm) for b in story.beams] + [el.rec_b_mm for el in story_beam_els] + [draft[el.uid][0] for el in story_beam_els]
                extra_h = [int(b.h_mm) for b in story.beams] + [el.rec_h_mm for el in story_beam_els] + [draft[el.uid][1] for el in story_beam_els]
                b_opts = _build_str_options([150, 180, 200, 220, 250, 300, 350, 400], extra_b)
                h_opts = _build_str_options([200, 250, 300, 350, 400, 450, 500, 550, 600, 650, 700, 750, 800], extra_h)

                with st.expander("⚡ Gán nhanh tiết diện Dầm tầng này", expanded=False):
                    gb1, gb2, gb3, gb4 = st.columns([1.0, 1.0, 1.2, 1.2], gap="small")
                    def_b = str(sug.main_beam_b_mm) if str(sug.main_beam_b_mm) in b_opts else b_opts[0]
                    def_h = str(sug.main_beam_h_mm) if str(sug.main_beam_h_mm) in h_opts else h_opts[0]
                    with gb1:
                        qb_b = st.selectbox("b (mm)", b_opts, index=b_opts.index(def_b), key=f"qb_b_{ver}_{sel_s_idx}")
                    with gb2:
                        qb_h = st.selectbox("h (mm)", h_opts, index=h_opts.index(def_h), key=f"qb_h_{ver}_{sel_s_idx}")
                    with gb3:
                        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if st.button("⚡ Gán dầm tầng này", use_container_width=True, key=f"qb_ap_{ver}_{sel_s_idx}"):
                            for el in story_beam_els:
                                draft[el.uid] = (int(qb_b), int(qb_h))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()
                    with gb4:
                        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if st.button("🔄 Về đề xuất tầng", use_container_width=True, key=f"qb_rs_{ver}_{sel_s_idx}"):
                            for el in story_beam_els:
                                draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()

                rows_bm = []
                for b in story.beams:
                    el = b_match_map[b.beam_id]
                    ch_b, ch_h = draft[el.uid] if el is not None else (int(b.b_mm), int(b.h_mm))
                    rec_lbl = el.rec_label if el is not None else "—"
                    st_txt = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section") if el is not None else ("Đang tắt" if not b.active else "Tùy chọn")
                    rows_bm.append(
                        {
                            "✨ Soi": b.beam_id in cur_hl_beams,
                            "✍️ Ký hiệu": b.label,
                            "🤖 ID": b.beam_id,
                            "✍️ Loại": b.beam_type,
                            "🤖 L(m)": b.length_m,
                            "🤖 Đề xuất": rec_lbl,
                            "✍️ b(mm)": str(ch_b),
                            "✍️ h(mm)": str(ch_h),
                            "🤖 Đ/C": st_txt,
                            "✍️ Bật": b.active,
                        }
                    )

                edited_beams = st.data_editor(
                    pd.DataFrame(rows_bm),
                    use_container_width=True,
                    hide_index=True,
                    disabled=["🤖 ID", "🤖 L(m)", "🤖 Đề xuất", "🤖 Đ/C"],
                    column_config={
                        "✨ Soi": st.column_config.CheckboxColumn(width="small", help="Phát sáng dầm này trên mặt bằng AutoCAD"),
                        "✍️ Loại": st.column_config.SelectboxColumn(options=BEAM_TYPES),
                        "✍️ b(mm)": st.column_config.SelectboxColumn(options=b_opts, required=True),
                        "✍️ h(mm)": st.column_config.SelectboxColumn(options=h_opts, required=True),
                    },
                    key=f"uni_beams_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}",
                )
                b_by_id = {b.beam_id: b for b in story.beams}
                new_hl_beams = set()
                struct_changed = False
                for _, row in edited_beams.iterrows():
                    bid = str(row["🤖 ID"])
                    if bool(row["✨ Soi"]):
                        new_hl_beams.add(bid)
                    bm = b_by_id.get(bid)
                    if bm is None:
                        continue
                    new_lbl = str(row["✍️ Ký hiệu"]).strip() or bm.label
                    new_tp = str(row["✍️ Loại"])
                    new_act = bool(row["✍️ Bật"])
                    if new_lbl != bm.label or new_tp != bm.beam_type or new_act != bm.active:
                        bm.label, bm.beam_type, bm.active = new_lbl, new_tp, new_act
                        struct_changed = True
                    el = b_match_map.get(bid)
                    if el is not None:
                        old_b, old_h = draft[el.uid]
                        nb = _parse_int_opt(row["✍️ b(mm)"], old_b)
                        nh = _parse_int_opt(row["✍️ h(mm)"], old_h)
                        if nb != old_b or nh != old_h:
                            draft[el.uid] = (nb, nh)
                            any_draft_changed = True
                    else:
                        bm.b_mm = _parse_int_opt(row["✍️ b(mm)"], bm.b_mm)
                        bm.h_mm = _parse_int_opt(row["✍️ h(mm)"], bm.h_mm)
                st.session_state[hl_b_key] = new_hl_beams
                if struct_changed:
                    _invalidate_prelim_cache()

                with st.expander("➕ Thêm / Xóa Dầm phụ trên tầng này", expanded=False):
                    sb1, sb2 = st.columns(2, gap="small")
                    with sb1:
                        sel_bay_i = st.selectbox("✍️ Ô sàn đặt dầm phụ:", range(len(bay_choices)), format_func=lambda i: bay_choices[i][2], key=f"sb_bay_{ver}_{sel_s_idx}")
                        sb_dir = st.radio("✍️ Phương:", ["X", "Y"], horizontal=True, format_func=lambda d: "Ngang X" if d == "X" else "Dọc Y", key=f"sb_dir_{ver}_{sel_s_idx}")
                    b_ix, b_iy, _ = bay_choices[sel_bay_i]
                    span_perp = info.grid.y_spans_m[b_iy] if sb_dir == "X" else info.grid.x_spans_m[b_ix]
                    with sb2:
                        sb_offset = st.number_input(f"✍️ Cách mép đầu ô (m, ≤ {max(0.4, span_perp - 0.3):.1f})", 0.3, max(0.4, round(span_perp - 0.3, 2)), round(span_perp / 2.0, 2), 0.1, key=f"sb_off_{ver}_{sel_s_idx}_{b_ix}_{b_iy}_{sb_dir}")
                        sz1, sz2 = st.columns(2, gap="small")
                        sb_b = sz1.selectbox("b phụ", [150, 200, 220, 250], index=1, key=f"sb_b_{ver}_{sel_s_idx}")
                        sb_h = sz2.selectbox("h phụ", [250, 300, 350, 400], index=1, key=f"sb_h_{ver}_{sel_s_idx}")
                    a_dp1, a_dp2 = st.columns(2, gap="small")
                    with a_dp1:
                        if st.button("➕ Thêm Dầm phụ", type="primary", use_container_width=True, key=f"btn_add_dp_{ver}_{sel_s_idx}"):
                            xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
                            if sb_dir == "X":
                                x1, y1, x2, y2 = xs[b_ix], round(ys[b_iy] + sb_offset, 3), xs[b_ix + 1], round(ys[b_iy] + sb_offset, 3)
                            else:
                                x1, y1, x2, y2 = round(xs[b_ix] + sb_offset, 3), ys[b_iy], round(xs[b_ix] + sb_offset, 3), ys[b_iy + 1]
                            sec_count = sum(1 for b in story.beams if b.is_secondary) + 1
                            story.beams.append(
                                StoryBeam(
                                    beam_id=f"DP-{sel_s_idx}-{sec_count}-{lrev}",
                                    label=f"DP{sec_count}",
                                    beam_type="Dầm phụ",
                                    x1_m=x1, y1_m=y1, x2_m=x2, y2_m=y2,
                                    b_mm=int(sb_b), h_mm=int(sb_h),
                                    active=True, is_secondary=True,
                                )
                            )
                            info.ensure_story_layouts()
                            _invalidate_prelim_cache()
                            st.session_state.layout_rev = lrev + 1
                            st.rerun()
                    sec_list = [b for b in story.beams if b.is_secondary]
                    with a_dp2:
                        if sec_list and st.button("🗑️ Xóa dầm phụ gần nhất", use_container_width=True, key=f"btn_del_dp_{ver}_{sel_s_idx}"):
                            last_id = sec_list[-1].beam_id
                            story.beams = [b for b in story.beams if b.beam_id != last_id]
                            st.session_state[hl_b_key].discard(last_id)
                            info.ensure_story_layouts()
                            _invalidate_prelim_cache()
                            st.session_state.layout_rev = lrev + 1
                            st.rerun()

            # --- SUB 2: SÀN (SÀN TẦNG 1 -> SÀN TẦNG MÁI) ---
            elif active_sub == sub_opts[1] and is_ground_floor_slab:
                render_ground_slab_editor(info, ver)
            elif active_sub == sub_opts[1]:
                cur_hl_cants = set(st.session_state[hl_c_key])
                h_slab_opts = _build_str_options(
                    [80, 90, 100, 110, 120, 130, 140, 150, 160, 180, 200, 220, 250],
                    [el.rec_h_mm for el in story_slab_els] + [draft[el.uid][1] for el in story_slab_els],
                )

                with st.expander("⚡ Gán nhanh chiều dày cho tất cả ô sàn tầng này", expanded=False):
                    qs1, qs2, qs3 = st.columns([1.0, 1.3, 1.3], gap="small")
                    def_sh = str(sug.slab_h_mm) if str(sug.slab_h_mm) in h_slab_opts else h_slab_opts[0]
                    qs_h = qs1.selectbox("Dày h (mm)", h_slab_opts, index=h_slab_opts.index(def_sh), key=f"qs_h_{ver}_{sel_s_idx}")
                    qs2.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                    if qs2.button("⚡ Gán sàn tầng này", use_container_width=True, key=f"qs_ap_{ver}_{sel_s_idx}"):
                        for el in story_slab_els:
                            draft[el.uid] = (0, int(qs_h))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
                    qs3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                    if qs3.button("🔄 Về đề xuất tầng", use_container_width=True, key=f"qs_rs_{ver}_{sel_s_idx}"):
                        for el in story_slab_els:
                            draft[el.uid] = (0, int(el.rec_h_mm))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()

                st.markdown(f"**1. Ban công / Ô văng — {slab_lvl_lbl}**")
                bc1, bc2 = st.columns(2, gap="small")
                for col_bc, side, lbl_bc, attr_m, attr_h in (
                    (bc1, "front", "BC mặt tiền (trục A)", "front_cantilever_m", "front_cantilever_h_mm"),
                    (bc2, "rear", "BC mặt hậu (trục cuối)", "rear_cantilever_m", "rear_cantilever_h_mm"),
                ):
                    with col_bc:
                        old_m = float(getattr(story, attr_m))
                        new_m = st.number_input(f"✍️ {lbl_bc} (m)", 0.0, 2.5, old_m, 0.1, key=f"uni_{side}_m_{ver}_{sel_s_idx}_{lrev}")
                        if abs(new_m - old_m) > 1e-4:
                            setattr(story, attr_m, float(new_m))
                            _invalidate_prelim_cache()
                            st.rerun()
                        if new_m > 0:
                            el_c = _match_cant_prelim_el(side, story_slab_els)
                            cur_h = draft[el_c.uid][1] if el_c is not None else int(getattr(story, attr_h))
                            rec_hint = f" (ĐX: {el_c.rec_h_mm})" if el_c is not None else ""
                            s_a, s_b = st.columns([1.25, 0.85], gap="small")
                            with s_a:
                                h_sel = st.selectbox(f"✍️ Dày h{rec_hint}", h_slab_opts, index=h_slab_opts.index(str(cur_h)) if str(cur_h) in h_slab_opts else 0, key=f"uni_{side}_h_{ver}_{sel_s_idx}_{prev_rev}")
                                if int(h_sel) != cur_h:
                                    if el_c is not None:
                                        draft[el_c.uid] = (0, int(h_sel))
                                        any_draft_changed = True
                                    else:
                                        setattr(story, attr_h, int(h_sel))
                            with s_b:
                                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                                if st.checkbox("✨ Soi", value=(side in cur_hl_cants), key=f"hl_{side}_{ver}_{sel_s_idx}_{lrev}"):
                                    cur_hl_cants.add(side)
                                else:
                                    cur_hl_cants.discard(side)
                        else:
                            cur_hl_cants.discard(side)
                st.session_state[hl_c_key] = cur_hl_cants

                st.markdown(f"**2. Ô Sàn mặt bằng — {slab_lvl_lbl} (chọn trạng thái & dày sơ bộ h)**")
                cur_hl_bays = st.session_state[hl_s_key]
                bay_rows = []
                bay_el_map: Dict[str, DetailedPreliminaryElement | None] = {}
                main_c, roof_c = 0, 0
                for ix, lx in enumerate(info.grid.x_spans_m):
                    x_pair = f"{info.grid.x_labels[ix]}–{info.grid.x_labels[ix + 1]}"
                    for iy, ly in enumerate(info.grid.y_spans_m):
                        y_pair = f"{info.grid.y_labels[iy]}–{info.grid.y_labels[iy + 1]}"
                        k_b = f"{ix}-{iy}"
                        mode_b = info.get_bay_mode(story, ix, iy)
                        if mode_b == "Sân thượng":
                            roof_c += 1
                            p_tag = make_slab_panel_id(mode_b, roof_c)
                        elif mode_b not in ("Trống", "Cầu thang"):
                            main_c += 1
                            p_tag = make_slab_panel_id(mode_b, main_c)
                        else:
                            p_tag = mode_b
                        el_b = _match_bay_prelim_el(k_b, p_tag, sel_s_idx, story_slab_els)
                        bay_el_map[k_b] = el_b
                        ch_h = draft[el_b.uid][1] if el_b is not None else info.get_bay_thickness_mm(story, ix, iy)
                        rec_lbl = el_b.rec_label if el_b is not None else "—"
                        st_txt = evaluate_size_status(0, ch_h, 0, el_b.rec_h_mm, mode="slab") if el_b is not None else "—"
                        bay_rows.append(
                            {
                                "✨ Soi": k_b in cur_hl_bays,
                                "🤖 Mã ô": k_b,
                                "🤖 Trục / KT": f"({x_pair})×({y_pair}) {lx:.1f}×{ly:.1f}m",
                                "✍️ Trạng thái": mode_b,
                                "🤖 Đề xuất": rec_lbl,
                                "✍️ Chọn h(mm)": str(ch_h),
                                "🤖 Đ/C": st_txt,
                            }
                        )

                edited_bays = st.data_editor(
                    pd.DataFrame(bay_rows),
                    use_container_width=True,
                    hide_index=True,
                    disabled=["🤖 Mã ô", "🤖 Trục / KT", "🤖 Đề xuất", "🤖 Đ/C"],
                    column_config={
                        "✨ Soi": st.column_config.CheckboxColumn(width="small", help="Phát sáng ô sàn này trên mặt bằng AutoCAD"),
                        "✍️ Trạng thái": st.column_config.SelectboxColumn(options=BAY_MODES),
                        "✍️ Chọn h(mm)": st.column_config.SelectboxColumn(options=h_slab_opts, required=True),
                    },
                    key=f"uni_bays_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}",
                )
                new_hl_bays = set()
                mode_changed = False
                for _, r in edited_bays.iterrows():
                    k_bay = str(r["🤖 Mã ô"])
                    if bool(r["✨ Soi"]):
                        new_hl_bays.add(k_bay)
                    new_mode = str(r["✍️ Trạng thái"])
                    if story.bay_modes.get(k_bay) != new_mode:
                        story.bay_modes[k_bay] = new_mode
                        mode_changed = True
                    el_b = bay_el_map.get(k_bay)
                    nh = _parse_int_opt(r["✍️ Chọn h(mm)"], info.preliminary.slab_h_mm)
                    if el_b is not None:
                        if nh != draft[el_b.uid][1]:
                            draft[el_b.uid] = (0, nh)
                            any_draft_changed = True
                    else:
                        story.bay_thickness_mm[k_bay] = nh
                st.session_state[hl_s_key] = new_hl_bays
                if mode_changed:
                    _invalidate_prelim_cache()
                    st.rerun()


            # --- SUB 3: CỘT ---
            elif active_sub == sub_opts[2]:
                cur_hl_cols = st.session_state[hl_col_key]
                extra_cb = [el.rec_b_mm for el in story_col_els] + [draft[el.uid][0] for el in story_col_els]
                extra_ch = [el.rec_h_mm for el in story_col_els] + [draft[el.uid][1] for el in story_col_els]
                cb_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500], extra_cb)
                ch_opts = _build_str_options([200, 220, 250, 300, 350, 400, 450, 500, 600, 700], extra_ch)

                col_rows = []
                col_el_list: List[Tuple[str, DetailedPreliminaryElement]] = []
                for xl in info.grid.x_labels:
                    for yl in info.grid.y_labels:
                        ax = make_column_axis_id(xl, yl)
                        el_c = _match_col_prelim_el(ax, sel_s_idx, story_col_els)
                        if el_c is None:
                            continue
                        col_el_list.append((ax, el_c))
                        ch_b, ch_h = draft[el_c.uid]
                        col_rows.append(
                            {
                                "✨ Soi": ax in cur_hl_cols,
                                "🤖 Cột": el_c.element_id,
                                "🤖 Trục": ax,
                                "🤖 Loại / Tải": f"{el_c.sub_type} • {el_c.auto_input_summary}",
                                "🤖 Đề xuất": el_c.rec_label,
                                "✍️ b(mm)": str(ch_b),
                                "✍️ h(mm)": str(ch_h),
                                "🤖 Đ/C": evaluate_size_status(ch_b, ch_h, el_c.rec_b_mm, el_c.rec_h_mm, mode="section"),
                            }
                        )

                if col_rows:
                    with st.expander(f"⚡ Gán nhanh tiết diện cho {len(col_el_list)} cột của {story.name}", expanded=False):
                        qc1, qc2, qc3, qc4 = st.columns([1.0, 1.0, 1.2, 1.2], gap="small")
                        def_cb = str(sug.col_b_mm) if str(sug.col_b_mm) in cb_opts else cb_opts[0]
                        def_ch = str(sug.col_h_mm) if str(sug.col_h_mm) in ch_opts else ch_opts[0]
                        qc_b = qc1.selectbox("b cột", cb_opts, index=cb_opts.index(def_cb), key=f"qc_b_{ver}_{sel_s_idx}")
                        qc_h = qc2.selectbox("h cột", ch_opts, index=ch_opts.index(def_ch), key=f"qc_h_{ver}_{sel_s_idx}")
                        qc3.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if qc3.button("⚡ Gán cột tầng này", use_container_width=True, key=f"qc_ap_{ver}_{sel_s_idx}"):
                            for _, el_c in col_el_list:
                                draft[el_c.uid] = (int(qc_b), int(qc_h))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()
                        qc4.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                        if qc4.button("🔄 Về đề xuất tầng", use_container_width=True, key=f"qc_rs_{ver}_{sel_s_idx}"):
                            for _, el_c in col_el_list:
                                draft[el_c.uid] = (int(el_c.rec_b_mm), int(el_c.rec_h_mm))
                            st.session_state.prelim_reset_rev += 1
                            st.rerun()

                    edited_cols = st.data_editor(
                        pd.DataFrame(col_rows),
                        use_container_width=True,
                        hide_index=True,
                        disabled=["🤖 Cột", "🤖 Trục", "🤖 Loại / Tải", "🤖 Đề xuất", "🤖 Đ/C"],
                        column_config={
                            "✨ Soi": st.column_config.CheckboxColumn(width="small", help="Phát sáng cột này bằng màu đỏ hồng trên mặt bằng AutoCAD"),
                            "✍️ b(mm)": st.column_config.SelectboxColumn(options=cb_opts, required=True),
                            "✍️ h(mm)": st.column_config.SelectboxColumn(options=ch_opts, required=True),
                        },
                        key=f"uni_cols_ed_{ver}_{sel_s_idx}_{lrev}_{prev_rev}",
                    )
                    new_hl_cols = set()
                    for idx_r, (_, r) in enumerate(edited_cols.iterrows()):
                        ax, el_c = col_el_list[idx_r]
                        if bool(r["✨ Soi"]):
                            new_hl_cols.add(ax)
                        old_b, old_h = draft[el_c.uid]
                        nb = _parse_int_opt(r["✍️ b(mm)"], old_b)
                        nh = _parse_int_opt(r["✍️ h(mm)"], old_h)
                        if nb != old_b or nh != old_h:
                            draft[el_c.uid] = (nb, nh)
                            any_draft_changed = True
                    st.session_state[hl_col_key] = new_hl_cols

            # --- SUB 4: CẦU THANG (ĐA DẠNG 5 LOẠI & ĐỒNG BỘ 2 CHIỀU VỚI BƯỚC 4) ---
            elif active_sub == sub_opts[3]:
                sw = info.stairwell
                p1_sw_rev = st.session_state.get("p1_sw_sync_rev", 0)
                sw_before = (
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

                sw_top1, sw_top2 = st.columns([1.65, 0.85], gap="small")
                with sw_top1:
                    sw.enabled = st.checkbox(
                        "✍️ Bật Ô Cầu thang bộ đồng bộ toàn công trình (Bước 1 → Bước 5)",
                        value=bool(sw.enabled),
                        key=f"sw_en_{ver}_{p1_sw_rev}",
                    )
                with sw_top2:
                    st.session_state[hl_sw_key] = st.checkbox(
                        "✨ Soi Ô Cầu thang",
                        value=bool(st.session_state.get(hl_sw_key, False)),
                        disabled=not sw.enabled,
                        key=f"sw_hl_chk_{ver}_{sel_s_idx}",
                    )

                st_codes_p1 = list(STAIR_TYPE_OPTIONS.keys())
                cur_stc_p1 = getattr(sw, "stair_type_code", "2_ve_chu_U")
                if cur_stc_p1 not in st_codes_p1:
                    cur_stc_p1 = "2_ve_chu_U"
                sw.stair_type_code = st.selectbox(
                    "✍️ Dạng cầu thang (nguồn duy nhất cho Mặt bằng CAD, Tải trọng & Thiết kế thép Bước 4):",
                    st_codes_p1,
                    index=st_codes_p1.index(cur_stc_p1),
                    format_func=lambda k: STAIR_TYPE_OPTIONS[k],
                    disabled=not sw.enabled,
                    key=f"sw_type_p1_{ver}_{p1_sw_rev}",
                )
                no_dcn_p1 = sw.stair_type_code == "1_ve_thang"

                cur_sw_bay_idx = next(
                    (i for i, (ix, iy, _) in enumerate(bay_choices) if ix == sw.bay_ix and iy == sw.bay_iy),
                    0,
                )
                sc1, sc2 = st.columns(2, gap="small")
                with sc1:
                    sel_sw_bay = st.selectbox("✍️ Ô lưới đặt cầu thang:", range(len(bay_choices)), index=cur_sw_bay_idx, format_func=lambda i: bay_choices[i][2], disabled=not sw.enabled, key=f"sw_bay_{ver}_{p1_sw_rev}")
                    sw.bay_ix, sw.bay_iy, _ = bay_choices[sel_sw_bay]
                    sw.full_bay = st.checkbox("✍️ Chiếm trọn ô lưới trục", value=bool(sw.full_bay), disabled=not sw.enabled, key=f"sw_full_{ver}_{p1_sw_rev}")
                with sc2:
                    sw.span_direction = st.radio("✍️ Phương vế thang:", ["Y", "X"], index=0 if str(sw.span_direction).upper() != "X" else 1, horizontal=True, format_func=lambda d: "Dọc Y" if d == "Y" else "Ngang X", disabled=not sw.enabled, key=f"sw_dir_{ver}_{p1_sw_rev}")
                    n_st = len(info.stories)
                    st_r1, st_r2 = st.columns(2, gap="small")
                    sw.start_story_index = st_r1.selectbox("Từ tầng:", range(n_st), index=min(int(sw.start_story_index), n_st - 1), format_func=lambda i: info.stories[i].name, disabled=not sw.enabled, key=f"sw_st0_{ver}_{p1_sw_rev}")
                    end_opts = list(range(sw.start_story_index, n_st))
                    cur_end = max(sw.start_story_index, min(int(sw.end_story_index), n_st - 1))
                    sw.end_story_index = st_r2.selectbox("Đến tầng:", end_opts, index=end_opts.index(cur_end), format_func=lambda i: info.stories[i].name, disabled=not sw.enabled, key=f"sw_st1_{ver}_{p1_sw_rev}")

                bay_lx = info.grid.x_spans_m[sw.bay_ix]
                bay_ly = info.grid.y_spans_m[sw.bay_iy]
                if sw.enabled and not sw.full_bay:
                    sd1, sd2, sd3 = st.columns(3, gap="small")
                    sw.width_m = sd1.number_input(f"Rộng X (≤{bay_lx:.1f})", 0.8, max(0.9, float(bay_lx)), min(max(0.8, float(sw.width_m)), float(bay_lx)), 0.1, key=f"sw_w_{ver}_{p1_sw_rev}")
                    sw.length_m = sd2.number_input(f"Dài Y (≤{bay_ly:.1f})", 0.8, max(0.9, float(bay_ly)), min(max(0.8, float(sw.length_m)), float(bay_ly)), 0.1, key=f"sw_l_{ver}_{p1_sw_rev}")
                    anc_idx = STAIR_ANCHORS.index(sw.anchor) if sw.anchor in STAIR_ANCHORS else 0
                    sw.anchor = sd3.selectbox("Neo về phía:", STAIR_ANCHORS, index=anc_idx, key=f"sw_anc_{ver}_{p1_sw_rev}")

                sg1, sg2, sg3 = st.columns(3, gap="small")
                with sg1:
                    sw.num_steps = int(st.number_input("✍️ Số bậc/tầng", 13, 31, int(sw.num_steps), 2, disabled=not sw.enabled, key=f"sw_ns_{ver}_{p1_sw_rev}"))
                    sw.flight_width_m = float(st.number_input("✍️ Rộng 1 vế (m)", 0.8, 1.8, float(sw.flight_width_m), 0.05, disabled=not sw.enabled, key=f"sw_fw_{ver}_{p1_sw_rev}"))
                with sg2:
                    sw.tread_mm = float(st.number_input("✍️ Mặt bậc (mm)", 220, 320, int(sw.tread_mm), 10, disabled=not sw.enabled, key=f"sw_tr_{ver}_{p1_sw_rev}"))
                    sw.landing_width_m = float(st.number_input("✍️ Chiếu nghỉ (m)", 0.9, 2.2, min(2.2, max(0.9, float(sw.landing_width_m))), 0.05, disabled=(not sw.enabled or no_dcn_p1), key=f"sw_lw_{ver}_{p1_sw_rev}"))
                with sg3:
                    sw.waist_mm = int(st.number_input("✍️ Bản thang (mm)", 100, 220, min(220, max(100, int(sw.waist_mm))), 10, disabled=not sw.enabled, key=f"sw_hs_{ver}_{p1_sw_rev}"))
                    dcn_opts = [250, 300, 350, 400]
                    dcn_idx = dcn_opts.index(int(sw.landing_beam_h_mm)) if int(sw.landing_beam_h_mm) in dcn_opts else 1
                    sw.landing_beam_h_mm = int(st.selectbox("✍️ Cao DCN (mm)", dcn_opts, index=dcn_idx, disabled=(not sw.enabled or no_dcn_p1), key=f"sw_dcnh_{ver}_{p1_sw_rev}"))

                if sw.enabled and sw.stair_type_code == "2_ve_chu_L":
                    max_f1 = max(5, int(sw.num_steps) - 4)
                    cur_f1 = min(max_f1, max(4, int(getattr(sw, "flight1_steps", round(sw.num_steps * 0.55)))))
                    sw.flight1_steps = int(st.slider("✍️ Số bậc Vế 1 (thang chữ L):", 4, max_f1, cur_f1, key=f"sw_f1_p1_{ver}_{p1_sw_rev}"))
                elif sw.enabled and sw.stair_type_code == "3_ve_chu_U":
                    max_mf = max(3, min(8, int(sw.num_steps) - 8))
                    cur_mf = min(max_mf, max(2, int(getattr(sw, "middle_flight_steps", 3))))
                    sw.middle_flight_steps = int(st.slider("✍️ Số bậc Vế giữa (thang 3 vế):", 2, max_mf, cur_mf, key=f"sw_mf_p1_{ver}_{p1_sw_rev}"))

                sw_after = (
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
                if sw_after != sw_before:
                    st.session_state["p4_sw_sync_rev"] = st.session_state.get("p4_sw_sync_rev", 0) + 1
                    _invalidate_prelim_cache()

                if sw.enabled:
                    sw_rect = info.get_stairwell_rect_in_bay(sel_s_idx, sw.bay_ix, sw.bay_iy)
                    if sw_rect is not None:
                        sw_a = (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1])
                        st.success(
                            f"🪜 **{STAIR_TYPE_OPTIONS[sw.stair_type_code]}** tại **{story.name}**: "
                            f"**{sw_a:.2f} m²** ({sw_rect[2]-sw_rect[0]:.2f}×{sw_rect[3]-sw_rect[1]:.2f}m), phương **{sw.span_direction}**."
                        )
                    else:
                        st.info(f"ℹ️ **{story.name}** nằm ngoài phạm vi tầng có cầu thang.")

                    st_ld = calc_stairwell_plan_loads(info, sel_s_idx)
                    st.markdown("**🤖 Tải trọng cầu thang truyền lên kết cấu (tự tính theo dạng thang đã chọn):**")
                    lm1, lm2, lm3 = st.columns(3, gap="small")
                    lm1.metric("🤖 Tĩnh tải quy đổi", f"{st_ld['gd_eq_kN_m2']:.2f} kN/m²", f"g_k = {st_ld['gk_eq_kN_m2']:.2f} kN/m²")
                    lm2.metric("🤖 Hoạt tải quy đổi", f"{st_ld['qd_eq_kN_m2']:.2f} kN/m²", f"q_k = {st_ld['qk_eq_kN_m2']:.2f} kN/m²")
                    lm3.metric("🤖 Tổng tải ô thang", f"{st_ld['P_des_kN']:.1f} kN", f"P_tc = {st_ld['P_std_kN']:.1f} kN")
                    st.caption(
                        f"📌 Diện tích chịu tải: vế **{st_ld['A_flight_m2']} m²** + chiếu nghỉ **{st_ld['A_landing_m2']} m²**"
                        + (f" (trừ lỗ rỗng **{st_ld['A_void_m2']} m²**)" if st_ld["A_void_m2"] > 0.1 else "")
                        + f" • {st_ld['transfer_desc']}. *(Thiết kế cốt thép cầu thang thực hiện tập trung tại **Bước 4**).*"
                    )

            # --- SUB 6: SƠ BỘ TOÀN NHÀ (TẤT CẢ CÁC TẦNG) ---
            else:
                from models.substructure_model import (
                    get_or_sync_substructure_config,
                    resolve_substructure_beams,
                    sync_foundation_depth_with_neck,
                )

                _neck_h_ov = sync_foundation_depth_with_neck(info)
                _sub_cfg = get_or_sync_substructure_config(info)
                _resolved_sub = resolve_substructure_beams(_sub_cfg, neck_column_height_m=_neck_h_ov)
                _n_gm = len(_resolved_sub.active_tie_beams)
                _n_dk = len(_resolved_sub.active_plinth_beams)
                all_cat_opts = [
                    f"➖ Tất cả Dầm ({len(beam_els)})",
                    f"🟦 Tất cả Sàn ({len(slab_els)})",
                    f"🏛️ Tất cả Cột ({len(col_els)})",
                    f"⛏️ Tất cả Móng & GM & ĐK ({len(fnd_els)} + {_n_gm + _n_dk})",
                ]
                chosen_all_cat = render_lazy_tab_bar(all_cat_opts, key=f"nhapho_uni_allcat_{ver}")
                if chosen_all_cat == all_cat_opts[0]:
                    any_draft_changed = _render_prelim_category_tab("beam", beam_els, draft, ver, prev_rev, show_batch_assign=False)
                elif chosen_all_cat == all_cat_opts[1]:
                    any_draft_changed = _render_prelim_category_tab("slab", slab_els, draft, ver, prev_rev, show_batch_assign=False)
                elif chosen_all_cat == all_cat_opts[2]:
                    any_draft_changed = _render_prelim_category_tab("col", col_els, draft, ver, prev_rev, show_batch_assign=False)
                else:
                    any_draft_changed = _render_prelim_category_tab(
                        "fnd",
                        fnd_els,
                        draft,
                        ver,
                        prev_rev,
                        foundation_type=info.soil.foundation_type,
                        show_batch_assign=False,
                    )
                    st.markdown("**🔩 Giằng móng (GM) & Đà kiềng (ĐK) đồng bộ từ Tab 5. Phần ngầm**")
                    _sub_rows = []
                    for _tb in _resolved_sub.active_tie_beams:
                        _sub_rows.append(
                            {
                                "Tên": _tb.name,
                                "Loại": "Giằng móng",
                                "Nhịp / Trục": f"{_tb.node_start}–{_tb.node_end} (Trục {_tb.axis_line}, phương {_tb.axis_dir})",
                                "Dài L (m)": round(float(_tb.length_m), 2),
                                "Tiết diện (mm)": f"{int(_tb.b_mm)}×{int(_tb.h_mm)}",
                                "Cao độ Z (m)": f"{float(_resolved_sub.z_tie_m):+.2f}",
                            }
                        )
                    for _pb in _resolved_sub.active_plinth_beams:
                        _sub_rows.append(
                            {
                                "Tên": _pb.name,
                                "Loại": "Đà kiềng",
                                "Nhịp / Trục": f"{_pb.node_start}–{_pb.node_end} (Trục {_pb.axis_line}, phương {_pb.axis_dir})",
                                "Dài L (m)": round(float(_pb.length_m), 2),
                                "Tiết diện (mm)": f"{int(_pb.b_mm)}×{int(_pb.h_mm)}",
                                "Cao độ Z (m)": f"{float(_resolved_sub.z_plinth_m):+.2f}",
                            }
                        )
                    if _sub_rows:
                        st.dataframe(pd.DataFrame(_sub_rows), use_container_width=True, hide_index=True)
                        _sup_cnt = len(_resolved_sub.suppressed_plinth_beams)
                        _sup_note = (
                            f" • Đã tự khử trùng {_sup_cnt} đoạn ĐK do H_cổ = 0."
                            if _sup_cnt > 0
                            else ""
                        )
                        st.caption(
                            f"🤖 Tổng: **{_n_gm}** đoạn Giằng móng (Z = {_resolved_sub.z_tie_m:+.2f}m) "
                            f"+ **{_n_dk}** đoạn Đà kiềng (Z = {_resolved_sub.z_plinth_m:+.2f}m){_sup_note} "
                            "*(Chỉnh tiết diện GM & ĐK tại Tab **5. Phần ngầm**).*"
                        )
                    else:
                        st.caption("ℹ️ Chưa kích hoạt đoạn Giằng móng hoặc Đà kiềng nào trong Tab 5. Phần ngầm.")

        # Bản đồ xem trước kích thước (draft) trên bản vẽ AutoCAD
        pv_beam_dims: Dict[str, Tuple[int, int]] = {}
        for bm in story.beams:
            el_b = _match_beam_prelim_el(bm, sel_s_idx, story, story_beam_els)
            if el_b is not None and el_b.uid in draft:
                pv_beam_dims[bm.beam_id] = draft[el_b.uid]
        pv_col_dims: Dict[str, Tuple[int, int]] = {}
        for xl in info.grid.x_labels:
            for yl in info.grid.y_labels:
                ax = make_column_axis_id(xl, yl)
                el_c = _match_col_prelim_el(ax, sel_s_idx, story_col_els)
                if el_c is not None and el_c.uid in draft:
                    pv_col_dims[ax] = draft[el_c.uid]
        pv_bay_h: Dict[str, int] = {}
        m_c, r_c = 0, 0
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                kb = f"{ix}-{iy}"
                md = info.get_bay_mode(story, ix, iy)
                if md == "Sân thượng":
                    r_c += 1
                    pt = make_slab_panel_id(md, r_c)
                elif md not in ("Trống", "Cầu thang"):
                    m_c += 1
                    pt = make_slab_panel_id(md, m_c)
                else:
                    pt = md
                el_s = _match_bay_prelim_el(kb, pt, sel_s_idx, story_slab_els)
                if el_s is not None and el_s.uid in draft:
                    pv_bay_h[kb] = draft[el_s.uid][1]
        pv_cant_h: Dict[str, int] = {}
        for side in ("front", "rear"):
            el_ct = _match_cant_prelim_el(side, story_slab_els)
            if el_ct is not None and el_ct.uid in draft:
                pv_cant_h[side] = draft[el_ct.uid][1]

        with plot_col:
            if active_sub_id == "overview_3d":
                render_zone_header("Mô hình Kết cấu 3D Toàn công trình (xoay 360° & kiểm tra trực quan)", "auto")

                def _enable_ov_3d() -> None:
                    st.session_state[_ov_3d_flag_key] = True
                    st.session_state[_ov_3d_run_key] = int(st.session_state.get("_render_run_id", 0))

                def _disable_ov_3d() -> None:
                    st.session_state[_ov_3d_flag_key] = False
                    st.session_state.pop(_ov_3d_run_key, None)

                if not bool(st.session_state.get(_ov_3d_flag_key, False)):
                    _c3d_l, _c3d_m, _c3d_r = st.columns([0.6, 1.8, 0.6])
                    with _c3d_m:
                        st.button(
                            "🧊 Xác nhận vẽ mô hình 3D",
                            key=f"btn_confirm_render_3d_{ver}",
                            type="primary",
                            use_container_width=True,
                            on_click=_enable_ov_3d,
                        )
                else:
                    _bar3d_l, _bar3d_r = st.columns([2.4, 1.0], gap="small")
                    with _bar3d_l:
                        st.caption("✅ Đang hiển thị mô hình 3D trực quan (tự động ẩn khi rời tab để nhẹ máy).")
                    with _bar3d_r:
                        st.button(
                            "🙈 Ẩn mô hình 3D",
                            key=f"btn_hide_render_3d_{ver}",
                            use_container_width=True,
                            on_click=_disable_ov_3d,
                        )
                    render_building_3d_inline(
                        info,
                        key_prefix=f"p1_inp_{ver}",
                        show_status_mode=False,
                        controls_bottom=True,
                        chart_height=520,
                        iframe_height=790,
                    )
            else:
                _plan_titles = {
                    "col": f"Bản vẽ Định vị Cột — Đợt cột {story.name} (Chỉ lưới trục & kích thước cột)",
                    "beam": f"Bản vẽ Hệ Dầm — {slab_lvl_lbl} (Chỉ nét dầm, tên & kích thước dầm)",
                    "slab": f"Bản vẽ Ô Sàn — {slab_lvl_lbl} (Chỉ ô sàn, tên & bề dày sàn)",
                    "stair": f"Bản vẽ Định vị Cầu thang — {slab_lvl_lbl} (Khung dầm/sàn nền mờ, chỉ thông số thang)",
                }
                render_zone_header(_plan_titles.get(active_sub_id, "Bản vẽ Mặt bằng 2D tách lớp"), "auto")
                if active_sub_id == "slab" and is_ground_floor_slab:
                    fig_layered = plot_ground_slab_plan_2d(info, height=580)
                    _plan_chart_key = f"layered_plan_slab_g1_{ver}"
                else:
                    _hl_sw_flag = bool(st.session_state.get(hl_sw_key, False))
                    fig_layered = build_layered_plan_for_subtab(
                        info=info,
                        story_index=sel_s_idx,
                        subtab_id=active_sub_id,
                        floor_label=story.name if active_sub_id == "col" else slab_lvl_lbl,
                        pv_beam_dims=pv_beam_dims,
                        pv_col_dims=pv_col_dims,
                        pv_bay_h=pv_bay_h,
                        pv_cant_h=pv_cant_h,
                        highlight_stairwell=_hl_sw_flag,
                        height=580,
                    )
                    if active_sub_id == "stair":
                        _sw_k = info.stairwell
                        _sw_sig = (
                            f"{_sw_k.enabled}_{_sw_k.stair_type_code}_{_sw_k.span_direction}_"
                            f"{_sw_k.bay_ix}_{_sw_k.bay_iy}_{_sw_k.full_bay}_{_sw_k.num_steps}_"
                            f"{_sw_k.tread_mm}_{_sw_k.waist_mm}_{_sw_k.flight_width_m}_"
                            f"{_sw_k.landing_width_m}_{_sw_k.landing_beam_h_mm}_{_hl_sw_flag}"
                        )
                        _plan_chart_key = f"layered_plan_stair_{ver}_{sel_s_idx}_{hashlib.md5(_sw_sig.encode()).hexdigest()[:8]}"
                    else:
                        _plan_chart_key = f"layered_plan_{active_sub_id}_{ver}_{sel_s_idx}"
                st.plotly_chart(
                    fig_layered,
                    use_container_width=True,
                    key=_plan_chart_key,
                    config=_PLOTLY_CFG,
                )
                if active_sub_id == "beam":
                    tot_beam_len = sum(b.length_m for b in story.beams if b.active)
                    n_sec = sum(1 for b in story.beams if b.active and b.is_secondary)
                    st.info(
                        f"🤖 **Hệ Dầm {slab_lvl_lbl}:** Tổng chiều dài dầm = **{tot_beam_len:.1f} m** "
                        f"({len([b for b in story.beams if b.active])} đoạn dầm, gồm {n_sec} dầm phụ). "
                        "*(Giằng móng & Đà kiềng tầng 1 được thiết lập riêng tại tab **Phần ngầm**).*"
                    )
                elif active_sub_id == "slab":
                    if is_ground_floor_slab:
                        _gs = calc_ground_slab_stats(info)
                        st.info(
                            f"🤖 **Sàn Tầng 1 (Cốt ±0.000):** Diện tích sàn = **{_gs['area_m2']} m²** "
                            f"({_gs['active_bays']} ô sàn) • Khối lượng BT ước tính = **{_gs['concrete_m3']} m³**."
                        )
                    else:
                        st.info(f"🤖 **{slab_lvl_lbl}:** Diện tích sàn thực = **{info.get_story_area_m2(story)} m²**.")
                elif active_sub_id == "col":
                    st.info(f"🤖 **Đợt cột {story.name}:** Chiều cao tầng H = **{story.height_m} m** • Số trục cột = **{len(info.grid.x_labels) * len(info.grid.y_labels)} cột**.")

    if any_draft_changed:
        st.rerun()

    # 4b & 5. THANH XÁC NHẬN ĐỒNG BỘ TỪNG SUB-TAB (1 -> 5) HOẶC NÚT ÁP DỤNG TOÀN BỘ CẤU KIỆN TẠI SƠ BỘ TOÀN NHÀ (6)
    _cur_sub_payload = build_subtab_payload(active_sub_id, info, draft, all_detailed, k_ecc)

    if active_sub_id != "overview_3d":
        _sub_confirm_meta = {
            "col": ("Xác nhận thông số Cột", "Tiếp tục: 2. Dầm", "◀ Quay lại: Thông tin dự án"),
            "beam": ("Xác nhận thông số Dầm", "Tiếp tục: 3. Sàn", "◀ Quay lại: 1. Cột"),
            "slab": ("Xác nhận thông số Sàn", "Tiếp tục: 4. Cầu thang", "◀ Quay lại: 2. Dầm"),
            "stair": ("Xác nhận thông số Cầu thang", "Tiếp tục: 5. Phần ngầm", "◀ Quay lại: 3. Sàn"),
            "substructure": ("Xác nhận thông số Phần ngầm", "Tiếp tục: 6. Sơ bộ toàn nhà", "◀ Quay lại: 4. Cầu thang"),
        }
        _c_lbl, _n_lbl, _p_lbl = _sub_confirm_meta[active_sub_id]

        def _on_subtab_confirmed() -> None:
            # Đồng bộ thông số hiện tại vào ProjectInfo & bộ đệm Sơ bộ toàn nhà
            info.ensure_story_layouts(force_reset=False)
            _invalidate_prelim_cache()
            st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1

        def _on_subtab_invalidated(_inv_list: list) -> None:
            # Nếu tab con thay đổi sau khi đã áp dụng toàn nhà -> buộc áp dụng lại ở Sơ bộ toàn nhà
            st.session_state.prelim_applied_snapshot = None

        render_confirm_and_nav_bar(
            node_id=f"step1_{active_sub_id}",
            current_payload=_cur_sub_payload,
            confirm_label=_c_lbl,
            next_label=_n_lbl,
            prev_label=_p_lbl,
            on_confirm=_on_subtab_confirmed,
            on_invalidate_downstream=_on_subtab_invalidated,
        )
        return

    # --- CHỈ Ở TAB 6 (SƠ BỘ TOÀN NHÀ): ĐỐI CHIẾU TCVN & NÚT ÁP DỤNG TOÀN BỘ CẤU KIỆN (MỞ KHÓA BƯỚC 2) ---
    with edit_col:
        st.divider()
        warn_ids: List[str] = []
        for el in all_detailed:
            ch_b, ch_h = draft[el.uid]
            if el.category == "Sàn & Ban công":
                st_str = evaluate_size_status(0, ch_h, 0, el.rec_h_mm, mode="slab")
            elif el.category == "Móng":
                f_mode = "pile" if info.soil.foundation_type == "Móng cọc ép" else "spread"
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode=f_mode)
            else:
                st_str = evaluate_size_status(ch_b, ch_h, el.rec_b_mm, el.rec_h_mm, mode="section")
            if st_str.startswith("⚠️"):
                warn_ids.append(el.element_id)

        if warn_ids:
            preview_warns = ", ".join(warn_ids[:10])
            suffix = f" và {len(warn_ids) - 10} cấu kiện khác" if len(warn_ids) > 10 else ""
            st.warning(
                f"⚠️ Có **{len(warn_ids)} / {len(all_detailed)}** cấu kiện đang chọn **nhỏ hơn đề xuất sơ bộ TCVN**: "
                f"{preview_warns}{suffix}. Cần kiểm tra kỹ độ võng và hàm lượng thép ở Bước 4."
            )
        else:
            st.success(f"✅ Toàn bộ **{len(all_detailed)} / {len(all_detailed)}** cấu kiện đang chọn đều đạt hoặc lớn hơn kích thước sơ bộ đề xuất theo TCVN.")

        applied_snapshot = st.session_state.get("prelim_applied_snapshot")
        is_synced, n_pending = compute_prelim_sync_state(all_detailed, draft, applied_snapshot)
        ov_status = evaluate_node_status("step1_overview_3d", _cur_sub_payload)
        is_fully_applied = bool(is_synced and ov_status == "confirmed")

        if ov_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                '⚠️ <b>Cấu kiện toàn nhà vừa có thay đổi!</b> Vui lòng nhấn lại nút '
                '<b>"Nhấn để áp dụng toàn bộ cấu kiện"</b> bên dưới để đồng bộ lại toàn bộ dự án trước khi sang Bước 2.'
                '</div>',
                unsafe_allow_html=True,
            )

        render_apply_sync_banner(
            is_synced=is_fully_applied,
            total_count=len(all_detailed),
            n_pending=n_pending,
            has_ever_applied=applied_snapshot is not None,
        )

        flash_msg = st.session_state.pop("prelim_flash_msg", None)
        if flash_msg:
            st.success(flash_msg)

        def request_scroll_to_top() -> None:
            try:
                from ui.components.sidebar import request_scroll_to_top as _rst
                _rst()
            except Exception:
                st.session_state["_need_scroll_top"] = True
                st.session_state["_scroll_top_nonce"] = int(st.session_state.get("_scroll_top_nonce", 0)) + 1
        from ui.components.sidebar import STEPS

        _ov_c1, _ov_c2, _ov_c3 = st.columns([1.0, 1.35, 1.0], gap="small")
        with _ov_c1:
            if st.button("◀ Quay lại: 5. Phần ngầm", key=f"ov_back_sub_{ver}", use_container_width=True):
                _wf_sub["active_p1_subtab"] = "substructure"
                request_scroll_to_top()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _ov_c2:
            st.markdown(
                f'<span class="{"ng-btn-green" if is_fully_applied else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            apply_btn_label = (
                f"✓ Đã áp dụng {len(all_detailed)} cấu kiện"
                if is_fully_applied
                else f"● Áp dụng toàn bộ {len(all_detailed)} cấu kiện"
            )
            if st.button(apply_btn_label, use_container_width=True, key=f"nhapho_prelim_apply_v2_{ver}"):
                from models.substructure_model import get_or_sync_substructure_config, save_substructure_config

                updated_cfg = apply_detailed_preliminary_to_project(info, draft, prelim_report)
                save_substructure_config(info, get_or_sync_substructure_config(info))
                _invalidate_prelim_cache()
                invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
                st.session_state.preliminary_report = prelim_report
                st.session_state.prelim_custom_applied = True
                st.session_state.prelim_applied_snapshot = {
                    el.uid: (int(draft[el.uid][0]), int(draft[el.uid][1])) for el in all_detailed
                }
                st.session_state.layout_rev = st.session_state.get("layout_rev", 0) + 1

                # Xác nhận hoàn tất Bước 1 -> mở khóa & chuyển xanh nút 'Tiếp tục: 2. Tải trọng'
                _post_payload = build_subtab_payload("overview_3d", info, draft, all_detailed, k_ecc)
                commit_node("step1_overview_3d", _post_payload, invalidate_downstream=True)

                st.session_state.prelim_flash_msg = (
                    f"✅ Đã áp dụng đồng bộ **{len(all_detailed)} cấu kiện** "
                    f"(Sàn {updated_cfg.slab_h_mm}mm | DC {updated_cfg.main_beam_b_mm}×{updated_cfg.main_beam_h_mm} | "
                    f"DD {updated_cfg.sec_beam_b_mm}×{updated_cfg.sec_beam_h_mm} | Cột T1 {updated_cfg.col_b_mm}×{updated_cfg.col_h_mm}). "
                    "Nút **Tiếp tục: 2. Tải trọng** đã mở khóa và chuyển xanh!"
                )
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()
        with _ov_c3:
            st.markdown(
                f'<span class="{"ng-btn-green" if is_fully_applied else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                "Tiếp tục: 2. Tải trọng ▶" if is_fully_applied else "🔒 Tiếp tục: 2. Tải trọng",
                key=f"ov_next_step2_{ver}",
                disabled=not is_fully_applied,
                use_container_width=True,
                help=(
                    "Chuyển sang Bước 2: Tải trọng và cuộn lên đầu trang"
                    if is_fully_applied
                    else "Hãy nhấn nút Áp dụng toàn bộ cấu kiện (chuyển xanh) trước khi sang Bước 2."
                ),
            ):
                from core.workflow_state import navigate_to_node
                navigate_to_node("step2")
                st.session_state["nav_step"] = STEPS[1]
                request_scroll_to_top()
                try:
                    st.rerun(scope="app")
                except TypeError:
                    st.rerun()

    exp1, exp2 = st.columns(2, gap="small")
    with exp1:
        with st.expander("🗺️ Xem song song Mặt bằng CAD tất cả các tầng", expanded=False):
            if st.toggle("👁️ Tải song song tất cả các tầng", value=False, key=f"tgl_all_plans_{ver}"):
                for row_start in range(0, len(info.stories), 2):
                    gcols = st.columns(2)
                    for off in range(2):
                        idx_s = row_start + off
                        if idx_s < len(info.stories):
                            with gcols[off]:
                                st.plotly_chart(
                                    plot_story_framing_plan(
                                        info,
                                        story_index=idx_s,
                                        show_walls=False,
                                        show_beam_labels=show_beam_lbl,
                                        height=400,
                                        dark_bg=plan_dark_bg,
                                    ),
                                    use_container_width=True,
                                    key=f"framing_all_{ver}_{idx_s}",
                                    config=_PLOTLY_CFG,
                                )
    with exp2:
        with st.expander("📝 Thuyết minh Chọn Sơ bộ Tiết diện & Giải thích ký hiệu", expanded=False):
            for idx, it in enumerate(prelim_report.items, start=1):
                st.markdown(f"**{idx}. {it.element_name}** *({it.standard_ref})*")
                st.write(it.calc_memo)
            st.divider()
            st.markdown(build_preliminary_glossary_memo())


def _render_project_standards_block(info: ProjectInfo) -> None:
    """Hiển thị đầy đủ danh mục Luật, Nghị định, Thông tư, QCVN & TCVN áp dụng tính toán toàn công trình (cập nhật 2026)."""
    k_ecc = float(st.session_state.get("prelim_k_ecc", 1.25))
    all_rows = get_project_standards_registry(info, k_ecc=k_ecc)
    n_total = len(all_rows)

    exp_title = (
        f"📚 Căn cứ Pháp lý & Tiêu chuẩn áp dụng ({n_total} văn bản — cập nhật 2026): "
        "TT 34/2026/TT-BXD (Cấp CT) • Luật XD 135/2025 • NĐ 206, 207, 212, 217/2026 • "
        "QCVN 02 & 03/2022 • TCVN 5574, 2737, 13967, 9386:2025, 10304:2025, 9362..."
    )

    with st.expander(exp_title, expanded=False):
        groups = list(dict.fromkeys(r["Nhóm"] for r in all_rows))
        sel_groups = st.multiselect(
            "✍️ Lọc theo nhóm văn bản / tiêu chuẩn:",
            groups,
            default=groups,
            key=f"p1_std_grp_flt_{st.session_state.get('project_version', 0)}",
        )
        shown = [
            {
                "🤖 Nhóm": r["Nhóm"],
                "🤖 Ký hiệu": r["Ký hiệu"],
                "🤖 Tên văn bản / Tiêu chuẩn": r["Tên văn bản / Tiêu chuẩn"],
                "🤖 Phạm vi áp dụng trong hệ thống": r["Phạm vi áp dụng trong hệ thống"],
                "🤖 Đang áp dụng cho dự án": r["Đang áp dụng cho dự án"],
            }
            for r in all_rows
            if r["Nhóm"] in sel_groups
        ]
        st.dataframe(pd.DataFrame(shown), use_container_width=True, hide_index=True)
        st.caption(
            "📌 Danh mục tập trung tại `config/standards_registry.py` — đồng bộ xuyên suốt Bước 1 → Bước 6 "
            "(Phân cấp công trình TT 34/2026/TT-BXD, Tải trọng, Phân tích FEM, Kiểm tra cốt thép, BOQ/BBS & Thuyết minh Word)."
        )



def _build_p1_project_info_payload(info: ProjectInfo) -> Dict[str, Any]:
    """Tạo chữ ký dữ liệu chuẩn cho toàn bộ thông số trong Tab 1.1 (Thông tin dự án)."""
    soil = getattr(info, "soil", None)
    return {
        "project_name": str(getattr(info, "project_name", "")),
        "location": str(getattr(info, "location", "")),
        "client_name": str(getattr(info, "client_name", "")),
        "engineer_name": str(getattr(info, "engineer_name", "")),
        "building_grade": str(getattr(info, "building_grade", "")),
        "x_spans_m": [float(x) for x in getattr(info.grid, "x_spans_m", [])],
        "y_spans_m": [float(y) for y in getattr(info.grid, "y_spans_m", [])],
        "x_labels": list(getattr(info.grid, "x_labels", [])),
        "y_labels": list(getattr(info.grid, "y_labels", [])),
        "stories": [
            {
                "name": str(s.name),
                "height_m": float(s.height_m),
                "is_roof": bool(getattr(s, "is_roof", False)),
            }
            for s in getattr(info, "stories", [])
        ],
        "soil_meta": {
            "foundation_neck_height_m": float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0),
            "foundation_type": str(getattr(soil, "foundation_type", "")),
            "df_m": float(getattr(soil, "df_m", 0.0) or 0.0),
            "R_tc_kPa": float(getattr(soil, "R_tc_kPa", 0.0) or 0.0),
            "soil_preset": str(getattr(soil, "soil_preset", "")),
            "geotech_layers": str(getattr(soil, "geotech_layers", "")),
        }
        if soil is not None
        else {},
    }


def _sync_project_info_to_all_steps(info: ProjectInfo) -> None:
    """Đẩy toàn bộ thông số từ Tab 1.1 (Thông tin dự án) đồng bộ cho 5 bước còn lại."""
    from models.substructure_model import get_or_sync_substructure_config

    info.ensure_story_layouts(force_reset=False)
    get_or_sync_substructure_config(info)
    _invalidate_prelim_cache()
    invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=False)
    st.session_state.layout_rev = int(st.session_state.get("layout_rev", 0)) + 1
    # Cập nhật luôn trạng thái sơ bộ để buộc kiểm tra lại khi thông số dự án thay đổi
    st.session_state.prelim_applied_snapshot = None


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = st.session_state.project_version
    if "layout_rev" not in st.session_state:
        st.session_state.layout_rev = 0
    if "plan_dark_bg" not in st.session_state:
        st.session_state.plan_dark_bg = True

    layers = st.session_state.get("slab_layers", get_default_finishing_layers())
    info.ensure_story_layouts()

    from core.workflow_state import (
        commit_node,
        evaluate_node_status,
        get_workflow_state,
        is_step1_project_info_confirmed,
    )
    from ui.workflow_ui import inject_workflow_css

    inject_workflow_css()
    st.header("1. Thông Số")
    render_input_auto_legend()

    tab_labels = [
        "📋 Thông tin dự án",
        "⚙️ Thông số đầu vào",
    ]
    _wf_p1 = get_workflow_state()
    _p1_proj_confirmed = is_step1_project_info_confirmed()

    if st.session_state.pop("_p1_force_open_input_tab", False) and _p1_proj_confirmed:
        _wf_p1["active_p1_top_tab"] = "inputs"
    elif st.session_state.pop("_p1_force_open_project_tab", False):
        _wf_p1["active_p1_top_tab"] = "project_info"

    # Bảo vệ: nếu thông tin dự án chưa xác nhận (hoặc vừa bị sửa), luôn giữ ở Tab 1.1
    if not _p1_proj_confirmed:
        _wf_p1["active_p1_top_tab"] = "project_info"

    _tc1, _tc2 = st.columns(2, gap="small")
    with _tc1:
        _is_t0 = _wf_p1["active_p1_top_tab"] == "project_info"
        st.markdown(
            f'<span class="{"ng-tab-active" if _is_t0 else "ng-tab-done"}" style="display:none"></span>',
            unsafe_allow_html=True,
        )
        if st.button(
            ("▶ " if _is_t0 else "✓ ") + tab_labels[0],
            key=f"p1_top_btn_proj_{ver}",
            use_container_width=True,
        ):
            _wf_p1["active_p1_top_tab"] = "project_info"
            st.rerun()
    with _tc2:
        _is_t1 = _wf_p1["active_p1_top_tab"] == "inputs"
        if not _p1_proj_confirmed:
            _cls_t1, _lbl_t1 = "ng-tab-locked", "🔒 " + tab_labels[1]
        elif _is_t1:
            _cls_t1, _lbl_t1 = "ng-tab-active", "▶ " + tab_labels[1]
        else:
            _cls_t1, _lbl_t1 = "ng-tab-done", tab_labels[1]
        st.markdown(f'<span class="{_cls_t1}" style="display:none"></span>', unsafe_allow_html=True)
        if st.button(
            _lbl_t1,
            key=f"p1_top_btn_inp_{ver}",
            disabled=not _p1_proj_confirmed,
            use_container_width=True,
            help=(
                "Chuyển sang thiết lập Thông số đầu vào"
                if _p1_proj_confirmed
                else "Bị khóa — Hãy nhấn nút 'Xác định thông tin dự án' ở cuối trang trước."
            ),
        ):
            _wf_p1["active_p1_top_tab"] = "inputs"
            st.rerun()

    active_tab = tab_labels[0] if _wf_p1["active_p1_top_tab"] == "project_info" else tab_labels[1]
    st.session_state["_p1_active_tab_idx"] = 0 if active_tab == tab_labels[0] else 1

    # --- TAB 1: THÔNG TIN DỰ ÁN (HỒ SƠ CHUNG + LƯỚI TRỤC & TẦNG + ĐỊA CHẤT CÔNG TRÌNH) ---
    if active_tab == tab_labels[0]:
        render_zone_header(
            "Thông tin chung hồ sơ Dự án",
            "input",
        )
        pi1, pi2, pi3, pi4 = st.columns(4, gap="small")
        with pi1:
            info.project_name = st.text_input("✍️ Tên công trình", value=info.project_name, key=f"t1_proj_name_{ver}")
        with pi2:
            info.location = st.text_input("✍️ Địa điểm xây dựng", value=info.location, key=f"t1_proj_loc_{ver}")
        with pi3:
            info.client_name = st.text_input("✍️ Chủ đầu tư", value=info.client_name, key=f"t1_proj_client_{ver}")
        with pi4:
            info.engineer_name = st.text_input("✍️ Kỹ sư thiết kế", value=info.engineer_name, key=f"t1_proj_eng_{ver}")

        _render_project_standards_block(info)

        st.divider()
        left_col, right_col = st.columns([1.05, 1.25])

        with left_col:
            render_zone_header(
                "Quy mô công trình, Hệ lưới trục chuẩn & Danh sách tầng",
                "input",
                "Khai báo số tầng, cấp công trình (TT 34/2026/TT-BXD), nhịp trục cách nhau bằng dấu `;` (mét)",
            )

            auto_grade, grade_criteria, grade_governing = classify_building_grade_tt34(info)
            cur_grade_opt = getattr(info, "building_grade", "Tự động theo quy mô")
            if cur_grade_opt not in BUILDING_GRADE_OPTIONS:
                cur_grade_opt = "Tự động theo quy mô"

            sc_n, sc_g, sc_h = st.columns([0.95, 1.70, 0.55], gap="small")
            with sc_n:
                cur_n_stories = max(1, min(7, len(info.stories)))
                new_n_stories = st.number_input(
                    "✍️ Số tầng cao (1–7)",
                    min_value=1,
                    max_value=7,
                    value=cur_n_stories,
                    step=1,
                    key=f"p1_num_stories_{ver}_{cur_n_stories}",
                )
                if int(new_n_stories) != cur_n_stories:
                    _resize_stories_count(info, int(new_n_stories))
                    info.ensure_story_layouts(force_reset=False)
                    _invalidate_prelim_cache()
                    st.session_state.layout_rev += 1
                    st.session_state["story_cnt_rev"] = st.session_state.get("story_cnt_rev", 0) + 1
                    st.rerun()

            with sc_g:
                chosen_grade = st.selectbox(
                    "✍️ Cấp công trình (TT 34/2026)",
                    BUILDING_GRADE_OPTIONS,
                    index=BUILDING_GRADE_OPTIONS.index(cur_grade_opt),
                    format_func=lambda opt: f"Tự động ({auto_grade})" if opt == "Tự động theo quy mô" else opt,
                    key=f"p1_bldg_grade_{ver}",
                )
                info.building_grade = chosen_grade

            with sc_h:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop(
                        "📖 HD",
                        help="Hướng dẫn xác định Cấp công trình theo quy định hiện hành 2026 (TT 34/2026/TT-BXD)",
                        use_container_width=True,
                    ):
                        _render_building_grade_guide(info, chosen_grade, auto_grade, grade_criteria, grade_governing)
                elif st.button("📖 HD", key=f"btn_grade_hd_{ver}", use_container_width=True):
                    st.session_state[f"show_grade_hd_{ver}"] = not st.session_state.get(f"show_grade_hd_{ver}", False)

            if getattr(st, "popover", None) is None and st.session_state.get(f"show_grade_hd_{ver}", False):
                with st.container(border=True):
                    _render_building_grade_guide(info, chosen_grade, auto_grade, grade_criteria, grade_governing)

            eff_grade = auto_grade if chosen_grade == "Tự động theo quy mô" else chosen_grade
            if (
                chosen_grade != "Tự động theo quy mô"
                and BUILDING_GRADE_ORDER.index(chosen_grade) < BUILDING_GRADE_ORDER.index(auto_grade)
            ):
                st.warning(
                    f"⚠️ Đang chọn **{chosen_grade}** thấp hơn quy định tối thiểu **{auto_grade}** "
                    f"theo TT 34/2026/TT-BXD ({info.num_stories} tầng, H = {info.total_height_m:.2f} m)."
                )
            else:
                st.caption(
                    f"🤖 Quy mô: **{info.num_stories} tầng** | H = **{info.total_height_m:.2f} m** | "
                    f"Tổng sàn = **{info.total_floor_area_m2:,.2f} m²** → **Cấp công trình: {eff_grade}**"
                )

            x_default = "; ".join(str(v) for v in info.grid.x_spans_m)
            y_default = "; ".join(str(v) for v in info.grid.y_spans_m)

            x_str = st.text_input("✍️ Các nhịp phương X — Mặt tiền (m)", value=x_default, key=f"grid_x_{ver}")
            y_str = st.text_input("✍️ Các nhịp phương Y — Chiều sâu (m)", value=y_default, key=f"grid_y_{ver}")

            new_x = _parse_spans(x_str, info.grid.x_spans_m)
            new_y = _parse_spans(y_str, info.grid.y_spans_m)
            if new_x != info.grid.x_spans_m or new_y != info.grid.y_spans_m:
                info.grid.x_spans_m = new_x
                info.grid.y_spans_m = new_y
                info.ensure_story_layouts(force_reset=False)
                _invalidate_prelim_cache()
                st.session_state.layout_rev += 1
                st.rerun()

            usage_keys = list(LIVE_LOAD_PRESETS.keys())
            _NECK_USAGE_OPT = "— (Cổ móng / Ngầm)"
            first_st_name = info.stories[0].name if info.stories else "Tầng 1"
            cur_neck_h = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 2))

            story_rows_ui = [
                {
                    "✍️ Tên tầng": "Cổ móng",
                    "✍️ Chiều cao (m)": cur_neck_h,
                    "🤖 Ghi chú phạm vi": f"Móng → {first_st_name}",
                    "✍️ Công năng chính": _NECK_USAGE_OPT,
                }
            ]
            for idx_s, s in enumerate(info.stories):
                story_rows_ui.append(
                    {
                        "✍️ Tên tầng": s.name,
                        "✍️ Chiều cao (m)": float(s.height_m),
                        "🤖 Ghi chú phạm vi": get_story_scope_note(info.stories, idx_s),
                        "✍️ Công năng chính": s.usage,
                    }
                )
            df_stories = pd.DataFrame(story_rows_ui)

            edited_df = st.data_editor(
                df_stories,
                num_rows="fixed",
                use_container_width=True,
                disabled=["🤖 Ghi chú phạm vi"],
                column_config={
                    "✍️ Tên tầng": st.column_config.TextColumn(
                        help="Dòng 1 là Cổ móng (Móng → Tầng 1); các tầng thân mặc định Tầng 1, Tầng 2, ..., Tầng N."
                    ),
                    "✍️ Chiều cao (m)": st.column_config.NumberColumn(
                        min_value=0.0,
                        max_value=6.0,
                        step=0.1,
                        format="%.2f",
                        help="Cổ móng: 0.00–3.50 m (từ mặt đài móng lên cốt ±0.00). Các tầng thân: 2.20–6.00 m.",
                    ),
                    "🤖 Ghi chú phạm vi": st.column_config.TextColumn(
                        help="Phạm vi đo chiều cao đoạn cột tương ứng với từng dòng."
                    ),
                    "✍️ Công năng chính": st.column_config.SelectboxColumn(
                        options=[_NECK_USAGE_OPT] + usage_keys,
                    ),
                },
                key=f"stories_editor_{ver}_{st.session_state.get('story_cnt_rev', 0)}",
            )
            st.caption(
                "📌 **Quy ước chiều cao:** **Cổ móng** là đoạn cổ cột từ mặt đài/đế móng lên cốt nền ±0.00 "
                "(đưa vào mô hình nội lực FEM Bước 3 & BOQ Bước 5; không tính tải gió và không cộng vào chiều cao đón gió H). "
                "Các dòng **Tầng 1 → Tầng N** là chiều cao thông tầng từ mặt sàn dưới đến mặt sàn trên. "
                "Ví dụ: chọn **5 tầng** hệ thống sẽ hiểu gồm **Tầng 1, Tầng 2, Tầng 3, Tầng 4, Tầng 5 + Tầng Mái** (tự động tạo Dầm–Sàn Tầng Mái ở đỉnh, không cần đánh dấu)."
            )

            old_stories = info.stories
            new_stories: List[StoryConfig] = []
            neck_changed = False
            names_changed = False
            heights_changed = False

            for row_i, (_, row) in enumerate(edited_df.iterrows()):
                if row_i == 0:
                    raw_nh = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else cur_neck_h
                    new_neck_h = max(0.0, min(3.5, round(raw_nh, 2)))
                    if abs(new_neck_h - cur_neck_h) > 1e-4:
                        info.soil.foundation_neck_height_m = new_neck_h
                        neck_changed = True
                    continue

                st_idx = row_i - 1
                prev = old_stories[st_idx] if st_idx < len(old_stories) else None
                raw_nm = str(row["✍️ Tên tầng"]).strip() if pd.notna(row["✍️ Tên tầng"]) else ""
                s_name = raw_nm or (prev.name if prev else make_default_story_name(st_idx))
                if prev is not None and s_name != prev.name:
                    names_changed = True
                raw_h = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else (prev.height_m if prev else 3.4)
                h_story = max(2.2, min(6.0, round(raw_h, 2)))
                if prev is not None and abs(h_story - float(prev.height_m)) > 1e-4:
                    heights_changed = True
                raw_u = str(row["✍️ Công năng chính"]) if pd.notna(row["✍️ Công năng chính"]) else "A1_PHONG_O"
                usage_val = raw_u if raw_u in usage_keys else (prev.usage if prev else "A1_PHONG_O")
                new_stories.append(
                    StoryConfig(
                        name=s_name,
                        height_m=h_story,
                        usage=usage_val,
                        is_roof=(st_idx == len(old_stories) - 1),
                        front_cantilever_m=prev.front_cantilever_m if prev else 0.0,
                        rear_cantilever_m=prev.rear_cantilever_m if prev else 0.0,
                        front_cantilever_h_mm=prev.front_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        rear_cantilever_h_mm=prev.rear_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        bay_modes=dict(prev.bay_modes) if prev else {},
                        bay_thickness_mm=dict(prev.bay_thickness_mm) if prev else {},
                        column_sections=copy.deepcopy(prev.column_sections) if prev else {},
                        beams=list(prev.beams) if prev else [],
                        walls=list(prev.walls) if prev else [],
                        bay_loads=copy.deepcopy(prev.bay_loads) if prev else {},
                        slab_partition_walls=copy.deepcopy(prev.slab_partition_walls) if prev else [],
                    )
                )

            if new_stories:
                n_changed = len(new_stories) != len(old_stories)
                info.stories = new_stories
                info.ensure_story_layouts()
                if n_changed or neck_changed or names_changed or heights_changed:
                    _invalidate_prelim_cache()
                    st.rerun()

            render_zone_header("Tổng hợp cao độ, diện tích sàn & số lượng dầm", "auto")
            summary_rows = []
            _neck_sum = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 2))
            if _neck_sum > 1e-4:
                summary_rows.append(
                    {
                        "🤖 Tầng / Mặt bằng": "Cổ móng",
                        "🤖 Cao độ (m)": f"-{_neck_sum:.2f} → ±0.00",
                        "🤖 S sàn (m²)": "—",
                        "🤖 Số dầm": "—",
                    }
                )
            _first_nm = info.stories[0].name if info.stories else "Tầng 1"
            _n_dk_x = len(info.grid.y_labels) * len(info.grid.x_spans_m)
            _n_dk_y = len(info.grid.x_labels) * len(info.grid.y_spans_m)
            summary_rows.append(
                {
                    "🤖 Tầng / Mặt bằng": f"{_first_nm} (Nền / Đà kiềng)",
                    "🤖 Cao độ (m)": "±0.00",
                    "🤖 S sàn (m²)": f"{info.grid.footprint_area_m2:.2f}",
                    "🤖 Số dầm": f"{_n_dk_x + _n_dk_y} ĐK",
                }
            )
            elev = 0.0
            for idx_s, s in enumerate(info.stories):
                elev = round(elev + s.height_m, 2)
                n_active_b = sum(1 for b in s.beams if b.active)
                lvl_nm = get_story_slab_level_name(info.stories, idx_s)
                summary_rows.append(
                    {
                        "🤖 Tầng / Mặt bằng": lvl_nm,
                        "🤖 Cao độ (m)": f"+{elev:.2f}",
                        "🤖 S sàn (m²)": f"{info.get_story_area_m2(s):.2f}",
                        "🤖 Số dầm": str(n_active_b),
                    }
                )
            st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        with right_col:
            render_zone_header("Bản vẽ Hệ lưới trục chuẩn & Cao độ mặt đứng", "auto")
            c_view, c_bg = st.columns([1.25, 1.0], gap="small")
            with c_view:
                grid_view_mode = st.radio(
                    "🗺️ Chế độ xem hệ lưới:",
                    ["📐 Lưới mặt bằng", "📏 Lưới cao độ mặt đứng"],
                    index=0,
                    horizontal=True,
                    key=f"master_grid_mode_{ver}",
                )
            with c_bg:
                bg_opts = ["⬛ Nền Đen (AutoCAD)", "⬜ Nền Trắng"]
                bg_idx = 0 if st.session_state.get("plan_dark_bg", True) else 1
                chosen_bg = st.radio(
                    "🎨 Nền bản vẽ:",
                    bg_opts,
                    index=bg_idx,
                    horizontal=True,
                    key=f"plan_bg_t3_{ver}",
                )
                st.session_state.plan_dark_bg = chosen_bg.startswith("⬛")

            if grid_view_mode.startswith("📏"):
                elev_dir_lbl = st.radio(
                    "🧭 Phương nhìn mặt đứng:",
                    ["Trục Y — Chiều sâu (A, B, ...)", "Trục X — Mặt tiền (1, 2, ...)"],
                    index=0,
                    horizontal=True,
                    key=f"master_grid_elev_dir_{ver}",
                )
                elev_dir = "X" if "Trục X" in elev_dir_lbl else "Y"
                fig_grid = plot_master_grid_elevation(
                    info,
                    direction=elev_dir,
                    height=460,
                    dark_bg=bool(st.session_state.plan_dark_bg),
                )
                chart_key = f"master_grid_chart_{ver}_elev_{elev_dir}"
            else:
                fig_grid = plot_master_grid_plan(
                    info,
                    height=460,
                    dark_bg=bool(st.session_state.plan_dark_bg),
                )
                chart_key = f"master_grid_chart_{ver}_plan"

            st.plotly_chart(
                fig_grid,
                use_container_width=True,
                key=chart_key,
                config=_PLOTLY_CFG,
            )

            k1, k2, k3 = st.columns(3)
            k1.metric("🤖 Diện tích lưới trục", f"{info.grid.footprint_area_m2} m²")
            k2.metric("🤖 Tổng diện tích sàn thực", f"{info.total_floor_area_m2} m²")
            k3.metric("🤖 Tổng chiều cao nhà", f"{info.total_height_m} m")


        # Chuyển phần Địa chất công trình vào ngay bên dưới Tab Thông tin dự án
        st.divider()
        _render_geotech_section(info, ver)

        # --- NÚT XÁC ĐỊNH THÔNG TIN DỰ ÁN (ĐỎ -> XANH, CẢNH BÁO KHI THAY ĐỔI & ĐỒNG BỘ 5 BƯỚC SAU) ---
        st.divider()
        _p1_payload = _build_p1_project_info_payload(info)
        _p1_status = evaluate_node_status("step1_project_info", _p1_payload)

        if _p1_status == "dirty":
            st.markdown(
                '<div class="ng-dirty-banner">'
                '⚠️ <b>Thông tin dự án vừa thay đổi!</b> Vui lòng nhấn lại nút '
                '<b>"Xác định thông tin dự án"</b> bên dưới để đồng bộ toàn bộ thông số mới sang 5 bước còn lại.'
                '</div>',
                unsafe_allow_html=True,
            )
        elif _p1_status == "unconfirmed":
            st.info(
                "📌 Hãy rà soát các thông tin dự án, lưới trục, số tầng, cổ cột và địa chất ở trên, "
                "sau đó nhấn nút **'Xác định thông tin dự án'** (màu đỏ → xanh) để mở khóa **Thông số đầu vào**."
            )

        _p1_flash = st.session_state.pop("_p1_proj_confirm_flash", None)
        if _p1_flash:
            st.success(_p1_flash)

        _is_p1_green = _p1_status == "confirmed"
        _confirm_proj_lbl = (
            "✓ Đã xác định thông tin dự án"
            if _is_p1_green
            else (
                "🔴 Nhấn lại để Xác định thông tin dự án"
                if _p1_status == "dirty"
                else "🔴 Xác định thông tin dự án"
            )
        )
        from ui.components.sidebar import _open_p1_subtab

        _c_p1_ok, _c_p1_next = st.columns([1.0, 1.0], gap="medium")
        with _c_p1_ok:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_p1_green else "ng-btn-red"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            if st.button(
                _confirm_proj_lbl,
                key=f"p1_btn_confirm_project_info_{ver}",
                use_container_width=True,
                help="Đồng bộ toàn bộ thông tin dự án, lưới trục, phân tầng, cổ cột và địa chất sang 5 bước còn lại.",
            ):
                commit_node(
                    node_id="step1_project_info",
                    current_payload=_p1_payload,
                    on_sync=lambda: _sync_project_info_to_all_steps(info),
                    invalidate_downstream=True,
                )
                st.session_state["_p1_proj_confirm_flash"] = (
                    "✅ Đã xác định & đồng bộ toàn bộ Thông tin dự án (lưới trục, phân tầng, cổ cột, địa chất) "
                    "cho 5 bước còn lại. Nút 'Tiếp tục: Thông số đầu vào' đã mở khóa!"
                )
                st.rerun()

        with _c_p1_next:
            st.markdown(
                f'<span class="{"ng-btn-green" if _is_p1_green else "ng-btn-red-locked"}" style="display:none"></span>',
                unsafe_allow_html=True,
            )
            st.button(
                "Tiếp tục: ⚙️ Thông số đầu vào ➡️" if _is_p1_green else "🔒 Tiếp tục: ⚙️ Thông số đầu vào",
                key=f"p1_btn_next_input_inline_{ver}",
                disabled=not _is_p1_green,
                use_container_width=True,
                help=(
                    "Chuyển sang tab Thông số đầu vào và cuộn lên đầu trang"
                    if _is_p1_green
                    else "Hãy nhấn nút 'Xác định thông tin dự án' (chuyển xanh) trước khi tiếp tục."
                ),
                on_click=_open_p1_subtab,
                args=(1,),
            )

    # --- TAB 2: THÔNG SỐ ĐẦU VÀO (VẬT LIỆU + DẦM/SÀN/CỘT/CẦU THANG + MÓNG & BẢN VẼ MÓNG 2D) ---
    else:
        _render_tab_input_unified_fragment(info, ver, layers)
