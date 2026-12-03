"""Giao diện Bước 5: So sánh 2 phương án gom nhóm cấu kiện điển hình (PA1 vs PA2), đề xuất tối ưu & chọn khối lượng chốt cuối."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

import pandas as pd
import streamlit as st

from core.boq import BOQSettings
from core.boq.grouping_and_sync import (
    GROUPING_MODE_LABELS,
    compare_grouping_options,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def render_grouping_compare_panel(
    info: ProjectInfo,
    results: ProjectResults,
    boq_cfg: BOQSettings,
    ver: int,
) -> str:
    """
    Hiển thị bảng so sánh Phương án 1 (Gom theo tiết diện & nội lực) vs Phương án 2 (Gom & cắt 11.7m theo từng tầng),
    tự động đề xuất phương án tối ưu nhất và trả về `grouping_mode` người dùng chốt áp dụng đồng bộ sang Bước 6 & Quản Lý.
    """
    has_design = bool(results.beam_results or results.column_results or results.foundation_results)
    saved_mode = (
        st.session_state.get("boq_grouping_mode")
        or getattr(getattr(results, "boq_summary", None), "grouping_mode", "original")
        or "original"
    )
    if saved_mode not in GROUPING_MODE_LABELS:
        saved_mode = "original"

    with st.expander(
        "🧩 Gom nhóm Cấu kiện Điển hình (2 Phương án PA1 vs PA2) & Chốt Nguồn Khối lượng Đồng bộ 3 Tab (BOQ ↔ Xuất HS ↔ Quản Lý)",
        expanded=has_design,
    ):
        if not has_design:
            st.info(
                "💡 Chưa có kết quả thiết kế Dầm/Cột/Móng ở Bước 4 để chạy so sánh gom nhóm 2 phương án. "
                "Hệ thống tạm dùng khối lượng tiêu chuẩn từ Bước 1."
            )
            st.session_state["boq_grouping_mode"] = "original"
            return "original"

        cmp_sig = hashlib.md5(
            json.dumps(
                {
                    "project": info.to_dict(),
                    "slabs": results.slab_results,
                    "beams": results.beam_results,
                    "columns": results.column_results,
                    "foundations": results.foundation_results,
                    "stairs": results.stair_results,
                    "aux": results.aux_results,
                    "cfg": asdict(boq_cfg),
                },
                sort_keys=True,
                ensure_ascii=False,
                default=str,
            ).encode("utf-8")
        ).hexdigest()
        if st.session_state.get("_p5_grp_cmp_sig") == cmp_sig and st.session_state.get("_p5_grp_cmp_data") is not None:
            cmp = st.session_state["_p5_grp_cmp_data"]
        else:
            cmp = compare_grouping_options(info, results, boq_settings=boq_cfg)
            st.session_state["_p5_grp_cmp_sig"] = cmp_sig
            st.session_state["_p5_grp_cmp_data"] = cmp
        rec_mode = cmp["recommended_mode"]

        st.success(f"🏆 **Đề xuất tối ưu tự động:** {cmp['recommended_reason']}")

        # Bảng so sánh chi tiết PA1 vs PA2 vs Bản gốc
        df_cmp = pd.DataFrame(
            [
                {k: v for k, v in row.items() if k != "mode"}
                for row in cmp["comparison_rows"]
            ]
        )
        st.dataframe(df_cmp, width="stretch", hide_index=True)

        # Chi tiết từng phương án để kỹ sư thẩm tra trước khi chốt
        t_pa1, t_pa2 = st.columns(2, gap="medium")
        with t_pa1:
            cat_pa1 = cmp["options"]["pa1_similarity"]["catalog"]
            st.caption(f"📋 **PA1 — Danh mục {len(cat_pa1)} nhóm điển hình theo Tiết diện & Nội lực (D1/C1/M1):**")
            if cat_pa1:
                st.dataframe(pd.DataFrame(cat_pa1), width="stretch", hide_index=True, height=210)
        with t_pa2:
            st_rows_pa2 = cmp["options"]["pa2_by_story"]["cutting"].get("per_story_rows") or []
            st.caption(f"🏗️ **PA2 — Tối ưu cắt thép 11.7m riêng từng đợt đổ BT ({len(st_rows_pa2)} đợt/tầng):**")
            if st_rows_pa2:
                st.dataframe(pd.DataFrame(st_rows_pa2), width="stretch", hide_index=True, height=210)

        # Bộ chọn phương án chốt cuối cùng (đồng bộ 100% BOQ <-> Bước 6 <-> Quản Lý & Nghiệm Thu)
        mode_keys = ["pa1_similarity", "pa2_by_story", "original"]
        mode_labels = [GROUPING_MODE_LABELS[k] for k in mode_keys]

        b_col1, b_col2 = st.columns([2.3, 1.0], gap="small")
        with b_col2:
            st.markdown("<div style='height:1.65rem'></div>", unsafe_allow_html=True)
            if st.button(
                f"✨ Chọn nhanh PA Đề xuất ({'PA2' if rec_mode == 'pa2_by_story' else 'PA1'})",
                width="stretch",
                key=f"p5_pick_rec_grp_{ver}",
                help="Áp dụng nhanh phương án gom nhóm tối ưu do hệ thống đề xuất để đồng bộ sang Xuất hồ sơ & Quản Lý.",
            ):
                st.session_state["boq_grouping_mode"] = rec_mode
                st.session_state[f"p5_grp_radio_{ver}"] = GROUPING_MODE_LABELS[rec_mode]
                st.rerun()

        cur_lbl = st.session_state.get(f"p5_grp_radio_{ver}", GROUPING_MODE_LABELS[saved_mode])
        if cur_lbl not in mode_labels:
            cur_lbl = GROUPING_MODE_LABELS[saved_mode]
        with b_col1:
            chosen_lbl = st.radio(
                "✍️ Chọn Phương án Khối lượng Cuối cùng đưa vào Hồ sơ (Đồng bộ Bước 5 BOQ ↔ Bước 6 Xuất HS ↔ Quản Lý & Nghiệm Thu):",
                mode_labels,
                index=mode_labels.index(cur_lbl),
                key=f"p5_grp_radio_{ver}",
                help="Phương án được chọn tại đây là NGUỒN KHỐI LƯỢNG DUY NHẤT cho Excel BOQ, BBS 11.7m, Word/PDF/DXF Bước 6 và Báo giá/Đối chiếu BOQ trong Quản Lý & Nghiệm Thu.",
            )
        chosen_mode = mode_keys[mode_labels.index(chosen_lbl)]
        st.session_state["boq_grouping_mode"] = chosen_mode
        return chosen_mode
