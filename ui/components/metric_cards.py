"""Hiển thị thẻ chỉ số tổng quan trạng thái thiết kế cấu kiện (ĐẠT / CẢNH BÁO / KHÔNG ĐẠT)."""

from typing import Any, Dict, List

import streamlit as st


def render_design_status_cards(
    items: List[Dict[str, Any]],
    item_label: str,
    warnings: List[str] | None = None,
) -> None:
    """Hiển thị hàng thẻ KPI và danh sách cảnh báo cấu tạo (nếu có)."""
    total = len(items)
    passed = sum(1 for x in items if x.get("overall_status") == "ĐẠT")
    failed = total - passed
    warn_list = warnings or []

    c1, c2, c3 = st.columns(3)
    c1.metric(f"Tổng số {item_label}", total)
    c2.metric("Số lượng ĐẠT", f"{passed}/{total}", delta="100% Đạt" if failed == 0 and total > 0 else f"-{failed} cần xem")
    c3.metric("Cảnh báo cấu tạo TCVN", len(warn_list))

    if warn_list:
        with st.expander(f"⚠️ Xem chi tiết {len(warn_list)} cảnh báo cấu tạo", expanded=(failed > 0)):
            for w in warn_list:
                st.warning(w)