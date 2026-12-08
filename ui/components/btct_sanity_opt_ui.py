"""Giao diện Sanity Guard Bước 1 & Thẻ Tối ưu Tiết diện 1 chạm Bước 4 cho Nhà phố BTCT."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from core.design.btct_sanity_and_optimizer import (
    apply_btct_one_click_optimization,
    build_btct_one_click_optimization_plan,
    check_btct_sanity_guard,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def render_btct_sanity_guard_banner(info: ProjectInfo, ver: int) -> None:
    """Hiển thị cảnh báo Sanity Guard cấu tạo Bước 1 cho Nhà phố BTCT."""
    alerts = check_btct_sanity_guard(info)
    n_err = sum(1 for a in alerts if a["severity"] == "error")
    n_warn = sum(1 for a in alerts if a["severity"] == "warning")
    if not alerts:
        st.success("✅ **Sanity Guard Bước 1 (BTCT):** 0 lỗi cấu tạo / độ mảnh sàn–dầm–cột–móng.")
        return

    header = f"🛡️ Sanity Guard Bước 1 (BTCT): {n_err} lỗi đỏ • {n_warn} lưu ý cần rà soát"
    with st.expander(header, expanded=(n_err > 0)):
        for a in alerts:
            msg = f"**[{a['code']}] {a['title']}** — {a['detail']} *Gợi ý:* {a['fix']}"
            if a["severity"] == "error":
                st.error(msg)
            else:
                st.warning(msg)


def render_btct_one_click_optimizer_card(info: ProjectInfo, results: ProjectResults, ver: int) -> None:
    """Thẻ Tối ưu Tiết diện 1 chạm Bước 4 Nhà phố BTCT (gom Chuyển vị + Cột lỗi + Dầm lỗi)."""
    full_res = st.session_state.get("full_building_result") or st.session_state.get("p3_full_res")
    opt = build_btct_one_click_optimization_plan(info, results, full_res=full_res)
    if not opt["has_changes"] and not opt["extra_notes"]:
        return

    with st.expander(
        f"⚡ Tối ưu Tiết diện 1 chạm (BTCT): {opt['column_changes']} cột • {opt['beam_changes']} dầm cần nâng",
        expanded=opt["has_changes"],
    ):
        st.caption(opt["summary"])
        if opt["rows"]:
            st.dataframe(pd.DataFrame(opt["rows"]), width="stretch", hide_index=True)
        for note in opt["extra_notes"]:
            st.warning(f"⚠️ {note}")
        if opt["has_changes"]:
            if st.button(
                "⚡ Áp dụng Tối ưu Tiết diện 1 chạm & Mở khóa tính lại Bước 3–4",
                key=f"btct_one_click_opt_btn_{ver}",
                type="primary",
                help="Tự động cập nhật toàn bộ tiết diện Cột & Dầm đề xuất ở bảng trên vào Bước 1 và làm mới kết quả để chạy lại Bước 3–4.",
            ):
                applied = apply_btct_one_click_optimization(info, opt)
                from ui.components.step4_failure_advisor import invalidate_all_design_runs_for_recalc
                invalidate_all_design_runs_for_recalc()
                st.success(f"Đã cập nhật {applied.get('columns', 0)} cột và {applied.get('beams', 0)} dầm. Vui lòng chạy lại Bước 3 → Bước 4.")
                st.rerun()
