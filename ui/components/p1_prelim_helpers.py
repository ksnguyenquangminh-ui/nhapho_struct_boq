"""Các hàm cache báo cáo sơ bộ, khớp cấu kiện và bảng chọn tiết diện Trang 1."""

import hashlib
import json
import re
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.design.preliminary_sizing import (
    DetailedPreliminaryElement,
    PreliminarySizingReport,
    calc_preliminary_sizing,
)
from models.project_model import ProjectInfo, StoryBeam, StoryConfig, make_beam_full_id, make_story_tag
from ui.ui_helpers import evaluate_size_status

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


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
                key=f"pre_flt_st_{cat_key}_{ver}", help="Lọc bảng hiển thị theo một hoặc nhiều tầng cụ thể."
            )
        with fc2:
            flt_sub = st.selectbox(
                "✍️ Lọc theo loại cấu kiện",
                sub_opts,
                key=f"pre_flt_sub_{cat_key}_{ver}", help="Lọc bảng hiển thị theo nhóm cấu kiện (Sàn, Dầm chính, Dầm dọc, Cột, Móng...)."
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
                        key=f"batch_h_{cat_key}_{ver}_{flt_story}_{flt_sub}", help="Chọn chiều cao/chiều dày h (mm) để gán đồng loạt cho tất cả cấu kiện đang lọc trong nhóm."
                    )
                with bc2:
                    st.write("")
                    if st.button(
                        f"⚡ Gán cho {len(filtered)} ô đang lọc",
                        width="stretch",
                        key=f"btn_batch_apply_{cat_key}_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                    ):
                        for el in filtered:
                            draft[el.uid] = (0, int(batch_h))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
                with bc3:
                    st.write("")
                    if st.button(
                        "🔄 Đưa nhóm lọc về Đề xuất",
                        width="stretch",
                        key=f"btn_batch_rec_{cat_key}_{ver}", help='Thực hiện thao tác: Đưa nhóm lọc về Đề xuất.',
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
                        key=f"batch_b_{cat_key}_{ver}_{flt_story}_{flt_sub}", help="Chọn bề rộng b (mm) để gán đồng loạt cho tất cả cấu kiện đang lọc trong nhóm."
                    )
                with bc2:
                    batch_h = st.selectbox(
                        h_col_label,
                        h_opts,
                        index=h_opts.index(def_h) if def_h in h_opts else 0,
                        key=f"batch_h_{cat_key}_{ver}_{flt_story}_{flt_sub}", help="Chọn chiều cao/chiều dày h (mm) để gán đồng loạt cho tất cả cấu kiện đang lọc trong nhóm."
                    )
                with bc3:
                    st.write("")
                    if st.button(
                        f"⚡ Gán cho {len(filtered)} cấu kiện lọc",
                        width="stretch",
                        key=f"btn_batch_apply_{cat_key}_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                    ):
                        for el in filtered:
                            draft[el.uid] = (int(batch_b), int(batch_h))
                        st.session_state.prelim_reset_rev += 1
                        st.rerun()
                with bc4:
                    st.write("")
                    if st.button(
                        "🔄 Đưa nhóm lọc về Đề xuất",
                        width="stretch",
                        key=f"btn_batch_rec_{cat_key}_{ver}", help='Thực hiện thao tác: Đưa nhóm lọc về Đề xuất.',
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
        width="stretch",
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


def _el_matches_story(el: DetailedPreliminaryElement, sel_s_idx: int, story: StoryConfig) -> bool:
    if int(sel_s_idx) == -1:
        return int(el.story_index) == -1 or el.story_tag == "HM" or el.element_id.startswith("CH-")
    if int(el.story_index) == -1 or el.story_tag == "HM":
        return False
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
    if int(sel_s_idx) == -1:
        for el in story_col_els:
            if el.element_id == f"CH-{axis_id}" or el.uid == f"COL:-1:{axis_id}" or axis_id in el.uid:
                return el
        return None
    s_tag = make_story_tag(sel_s_idx)
    for el in story_col_els:
        if f"C{axis_id}-{s_tag}" == el.element_id or axis_id in el.uid or f"Trục {axis_id}" in el.location_desc:
            return el
    for el in story_col_els:
        if _extract_axis_from_el(el) == axis_id:
            return el
    return None
