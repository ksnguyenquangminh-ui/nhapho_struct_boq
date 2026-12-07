"""Trang phân hệ Thiết kế Nhà Thép: Cổng chọn 2 loại hình (Khung Zamil & Nhà phố Khung thép) + Quy trình 6 bước Khung Zamil."""

from __future__ import annotations

import streamlit as st

from core.project_profile import (
    STEEL_MULTI_WORKFLOW_MODULES,
    STEEL_WORKFLOW_MODULES,
)
from core.steel.zamil_geometry import build_zamil_geometry_summary
from models.project_model import ProjectInfo, resolve_effective_building_grade
from ui.components.sidebar import request_scroll_to_top
from ui.components.steel_townhouse_step1_2 import (
    render_steel_townhouse_step1_geometry,
    render_steel_townhouse_step2_loads,
)
from ui.components.steel_townhouse_step3_4 import (
    render_steel_townhouse_step3_fem,
    render_steel_townhouse_step4_design,
)
from ui.components.steel_townhouse_step5_6 import (
    render_steel_townhouse_step5_connections_boq,
    render_steel_townhouse_step6_export,
)
from ui.components.steel_zamil_step1_2 import (
    render_zamil_step1_geometry,
    render_zamil_step2_loads,
)
from ui.components.steel_zamil_step3_4 import (
    render_zamil_step3_fem,
    render_zamil_step4_design,
)
from ui.components.steel_zamil_step5_6 import (
    render_zamil_step5_connections_boq,
    render_zamil_step6_export,
)
from core.steel.steel_modal_and_optimizer import (
    check_townhouse_sanity_guard,
    check_zamil_sanity_guard,
)
from ui.ui_helpers import render_zone_header


def _render_sanity_guard_panel(items: list[dict[str, str]], header_title: str) -> None:
    """Hiển thị bảng cảnh báo thông số bất hợp lý tức thời (Sanity Guard) ngay tại Bước 1."""
    n_err = sum(1 for it in items if it["severity"] == "error")
    n_warn = sum(1 for it in items if it["severity"] == "warning")
    if n_err > 0:
        badge = f"🛑 {header_title}: Phát hiện {n_err} lỗi hình học & {n_warn} lưu ý cần soát ngay"
        expanded_def = True
    elif n_warn > 0:
        badge = f"⚠️ {header_title}: Có {n_warn} lưu ý tối ưu thông số TCVN trước khi giải FEM"
        expanded_def = False
    else:
        badge = f"✅ {header_title}: Thông số đầu vào hợp lý chuẩn TCVN 5575:2024"
        expanded_def = False

    with st.expander(badge, expanded=expanded_def):
        for it in items:
            line = f"**[{it['code']}] {it['title']}:** {it['detail']} *→ Gợi ý: {it['fix']}*"
            if it["severity"] == "error":
                st.error(line)
            elif it["severity"] == "warning":
                st.warning(line)
            else:
                st.success(line)

STEEL_SUBMODE_SELECT = "select"
STEEL_SUBMODE_ZAMIL = "zamil"
STEEL_SUBMODE_MULTI = "townhouse_steel"

_ZAMIL_SHORT_STEPS = [
    "1. Hình học",
    "2. Tải trọng",
    "3. Nội lực FEM",
    "4. Kiểm tra Thép",
    "5. Liên kết",
    "6. Xuất HS",
]

_MULTI_SHORT_STEPS = [
    "1. Hình học & Deck",
    "2. Tải & Gió",
    "3. FEM 2 phương",
    "4. TK Deck & Cột",
    "5. Liên kết & BOQ",
    "6. Xuất HS",
]


def _set_steel_submode(ver: int, submode: str, mod_idx: int | None = None) -> None:
    st.session_state[f"steel_submode_{ver}"] = submode
    if mod_idx is not None:
        if submode == STEEL_SUBMODE_MULTI and 0 <= mod_idx < len(STEEL_MULTI_WORKFLOW_MODULES):
            st.session_state[f"steel_multi_mod_{ver}"] = STEEL_MULTI_WORKFLOW_MODULES[mod_idx]
        elif 0 <= mod_idx < len(STEEL_WORKFLOW_MODULES):
            st.session_state[f"steel_active_mod_{ver}"] = STEEL_WORKFLOW_MODULES[mod_idx]
    request_scroll_to_top()


def _render_steel_portal(info: ProjectInfo, ver: int) -> None:
    """Cổng lựa chọn 2 bài toán Kết cấu Thép ngay khi vào nhánh Thiết kế Nhà Thép."""
    eff_grade = resolve_effective_building_grade(info)
    st.title("🏗️ Thiết kế Nhà Thép — Chọn Loại hình Kết cấu")
    st.caption(
        "Chọn 1 trong 2 phân hệ thiết kế kết cấu thép theo **TCVN 5575:2024** & **TCVN 2737:2023** trên cùng Hồ sơ Dự án Chung."
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4, gap="medium")
        c1.metric("Công trình", str(info.project_name or "Chưa đặt tên"))
        c2.metric("Địa bàn / Vùng gió", f"{info.location} (Vùng {info.wind_zone})")
        c3.metric("Cấp công trình", eff_grade)
        z_geom = build_zamil_geometry_summary(info.steel_zamil)
        c4.metric("Khung Zamil hiện tại", f"{z_geom['total_width_m']:.0f}×{z_geom['total_length_m']:.0f} m")

    render_zone_header(
        "Chọn Bài toán Kết cấu Thép cần thiết kế",
        "auto",
        "Bạn có thể chuyển đổi qua lại giữa 2 loại hình Nhà Thép bất kỳ lúc nào trên thanh bên trái.",
    )

    col_zamil, col_multi = st.columns(2, gap="large")
    with col_zamil:
        with st.container(border=True):
            st.subheader("🏭 1. Khung Zamil — Nhà xưởng Thép tiền chế")
            st.caption("Nhà xưởng 1 tầng vượt nhịp • Kèo & Cột chữ I tổ hợp vát • Xà gồ Z/C • Cầu trục (tùy chọn)")
            st.markdown(
                "- **Bước 1 (Đang hoạt động):** Khai báo hình học 1–2 nhịp, chiều cao vai cột, độ dốc mái, tiết diện chữ I tổ hợp vát, cầu trục và vẽ khung 2D tỉ lệ thực.\n"
                "- **Bước 2 (Đang hoạt động):** Tính tĩnh/hoạt tải mái, tải gió 2 mái dốc $C_{pe}/C_{pi}$ (TCVN 2737:2023), tải cầu trục và 12+ tổ hợp ULS/SLS.\n"
                "- **Bước 3 → 4 (Đang hoạt động):** Giải FEM 2D khung vát, biểu đồ M/V/N/biến dạng SLS, kiểm tra bền–ổn định TCVN 5575:2024 & thiết kế Xà gồ Z/C.\n"
                "- **Bước 5 → 6 (Đang hoạt động):** Thiết kế liên kết chân cột/nách khung/đỉnh kèo, bóc tách BOQ thép & xuất trọn bộ Word 12pt, Excel, AutoCAD `.dxf` (.zip)."
            )
            st.button(
                "🏭 Vào Thiết kế Khung Zamil",
                type="primary",
                width="stretch",
                key=f"steel_enter_zamil_{ver}",
                help="Mở quy trình Thiết kế Khung Zamil nhà xưởng thép tiền chế (Bước 1 Hình học & Bước 2 Tải trọng đã sẵn sàng).",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 0),
            )

    with col_multi:
        with st.container(border=True):
            st.subheader("🏢 2. Nhà phố Khung thép nhiều tầng (Sàn Deck)")
            st.caption("Nhà phố / Văn phòng 2–7 tầng • Dầm–Cột thép hình H/I tổ hợp • Sàn Deck liên hợp")
            st.markdown(
                "- **Bước 1 → 2 (Đang hoạt động):** Lưới trục 2–7 tầng, chọn thép hình H/I/SHS, cấu tạo Sàn Deck liên hợp, tải trọng sàn/tường & tải gió tầng 2 phương X–Y (TCVN 2737:2023).\n"
                "- **Bước 3 → 4 (Đang hoạt động):** Giải FEM 2 phương & lệch tầng, thiết kế sàn Deck 2 giai đoạn, dầm liên hợp đinh Stud & cột thép nén uốn 2 phương (TCVN 5575:2024).\n"
                "- **Bước 5 → 6 (Đang hoạt động):** Liên kết nút khung dầm–cột, nối cột tầng, chân cột, BOQ thép/Deck/Stud & xuất trọn bộ Word 12pt, Excel, AutoCAD `.dxf` (.zip)."
            )
            st.button(
                "🏢 Vào Thiết kế Nhà phố Khung thép",
                type="primary",
                width="stretch",
                key=f"steel_enter_multi_{ver}",
                help="Mở quy trình Thiết kế Nhà phố Khung thép nhiều tầng + Sàn Deck (Bước 1 Hình học & Bước 2 Tải trọng đã sẵn sàng).",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 0),
            )


def _render_zamil_workspace(info: ProjectInfo, ver: int) -> None:
    """Không gian làm việc 6 bước cho Khung Zamil."""
    active_mod = str(st.session_state.get(f"steel_active_mod_{ver}", STEEL_WORKFLOW_MODULES[0]))
    if active_mod not in STEEL_WORKFLOW_MODULES:
        active_mod = STEEL_WORKFLOW_MODULES[0]
    cur_idx = STEEL_WORKFLOW_MODULES.index(active_mod)

    h1, h2 = st.columns([3.2, 1.1], gap="small")
    with h1:
        st.title("🏭 Thiết kế Khung Zamil (Nhà xưởng Thép tiền chế)")
    with h2:
        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
        st.button(
            "🔀 Đổi loại hình Thép",
            width="stretch",
            key=f"zamil_back_portal_{ver}",
            help="Quay lại cổng chọn giữa Khung Zamil và Nhà phố Khung thép nhiều tầng.",
            on_click=_set_steel_submode,
            args=(ver, STEEL_SUBMODE_SELECT, None),
        )

    # Thanh điều hướng 6 bước ngang của Khung Zamil
    step_cols = st.columns(len(STEEL_WORKFLOW_MODULES), gap="small")
    for idx, (full_lbl, short_lbl) in enumerate(zip(STEEL_WORKFLOW_MODULES, _ZAMIL_SHORT_STEPS)):
        with step_cols[idx]:
            icon = "🔵" if idx == cur_idx else "✅"
            st.button(
                f"{icon} {short_lbl}",
                key=f"zamil_top_step_{idx}_{ver}",
                type="primary" if idx == cur_idx else "secondary",
                width="stretch",
                help=f"Chuyển tới {full_lbl} của phân hệ Khung Zamil.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, idx),
            )

    if cur_idx == 0:
        render_zamil_step1_geometry(info, ver)
        _render_sanity_guard_panel(check_zamil_sanity_guard(info.steel_zamil), "Kiểm soát Thông số Khung Zamil (Sanity Guard)")
        n1, n2 = st.columns([3.0, 1.2], gap="small")
        with n2:
            st.button(
                "▶ Tiếp tục: Bước 2 — Tải trọng",
                type="primary",
                width="stretch",
                key=f"zamil_next_to_step2_{ver}",
                help="Chuyển sang Bước 2 để tính tải trọng mái, gió TCVN 2737:2023 và cầu trục cho khung Zamil vừa thiết lập.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 1),
            )
    elif cur_idx == 1:
        render_zamil_step2_loads(info, ver)
        b1, _, b3 = st.columns([1.2, 1.8, 1.3], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 1 — Hình học",
                width="stretch",
                key=f"zamil_back_to_step1_{ver}",
                help="Quay lại Bước 1 để điều chỉnh hình học hoặc tiết diện vát khung Zamil.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 0),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 3 — Nội lực FEM",
                type="primary",
                width="stretch",
                key=f"zamil_next_to_step3_{ver}",
                help="Chuyển sang Bước 3 để chạy giải FEM 2D khung vát và xem biểu đồ nội lực M/V/N & chuyển vị SLS.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 2),
            )
    elif cur_idx == 2:
        render_zamil_step3_fem(info, ver)
        b1, _, b3 = st.columns([1.2, 1.8, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 2 — Tải trọng",
                width="stretch",
                key=f"zamil_back_to_step2_{ver}",
                help="Quay lại Bước 2 để điều chỉnh tải trọng mái, gió hoặc cầu trục.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 1),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 4 — Kiểm tra Thép",
                type="primary",
                width="stretch",
                key=f"zamil_next_to_step4_{ver}",
                help="Chuyển sang Bước 4 để kiểm tra bền, ổn định cột–kèo vát theo TCVN 5575:2024 và thiết kế xà gồ Z/C.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 3),
            )
    elif cur_idx == 3:
        render_zamil_step4_design(info, ver)
        b1, _, b3 = st.columns([1.2, 1.8, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 3 — Nội lực FEM",
                width="stretch",
                key=f"zamil_back_to_step3_{ver}",
                help="Quay lại Bước 3 để xem lại biểu đồ nội lực và phản lực chân cột.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 2),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 5 — Liên kết & BOQ",
                type="primary",
                width="stretch",
                key=f"zamil_next_to_step5_{ver}",
                help="Chuyển sang Bước 5 để tính liên kết Chân cột, Nách khung, Đỉnh kèo và bóc tách BOQ thép.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 4),
            )
    elif cur_idx == 4:
        render_zamil_step5_connections_boq(info, ver)
        b1, _, b3 = st.columns([1.2, 1.8, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 4 — Kiểm tra Thép",
                width="stretch",
                key=f"zamil_back_to_step4_{ver}",
                help="Quay lại Bước 4 để rà soát kiểm tra bền/ổn định cột–kèo và xà gồ.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 3),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 6 — Xuất Hồ sơ",
                type="primary",
                width="stretch",
                key=f"zamil_next_to_step6_{ver}",
                help="Chuyển sang Bước 6 để xuất trọn bộ Word 12pt, Excel BOQ và AutoCAD .dxf cho Khung Zamil.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 5),
            )
    else:
        render_zamil_step6_export(info, ver)
        b1, _, b3 = st.columns([1.2, 1.8, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 5 — Liên kết & BOQ",
                width="stretch",
                key=f"zamil_back_to_step5_{ver}",
                help="Quay lại Bước 5 để điều chỉnh cấp bền bu-lông hoặc xem bảng BOQ thép.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 4),
            )
        with b3:
            st.button(
                "🔄 Về Bước 1 — Hình học Khung Zamil",
                width="stretch",
                key=f"zamil_back_to_step1_from6_{ver}",
                help="Quay về Bước 1 để tạo phương án khung Zamil khác.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_ZAMIL, 0),
            )


def _render_townhouse_steel_workspace(info: ProjectInfo, ver: int) -> None:
    """Không gian làm việc 6 bước cho Nhà phố Khung thép nhiều tầng + Sàn Deck."""
    active_mod = str(st.session_state.get(f"steel_multi_mod_{ver}", STEEL_MULTI_WORKFLOW_MODULES[0]))
    if active_mod not in STEEL_MULTI_WORKFLOW_MODULES:
        active_mod = STEEL_MULTI_WORKFLOW_MODULES[0]
    cur_idx = STEEL_MULTI_WORKFLOW_MODULES.index(active_mod)

    h1, h2 = st.columns([3.2, 1.1], gap="small")
    with h1:
        st.title("🏢 Thiết kế Nhà phố Khung thép nhiều tầng (Sàn Deck)")
    with h2:
        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
        st.button(
            "🔀 Đổi loại hình Thép",
            width="stretch",
            key=f"multi_back_portal_{ver}",
            help="Quay lại cổng chọn giữa Khung Zamil và Nhà phố Khung thép nhiều tầng.",
            on_click=_set_steel_submode,
            args=(ver, STEEL_SUBMODE_SELECT, None),
        )

    step_cols = st.columns(len(STEEL_MULTI_WORKFLOW_MODULES), gap="small")
    for idx, (full_lbl, short_lbl) in enumerate(zip(STEEL_MULTI_WORKFLOW_MODULES, _MULTI_SHORT_STEPS)):
        with step_cols[idx]:
            icon = "🔵" if idx == cur_idx else "✅"
            st.button(
                f"{icon} {short_lbl}",
                key=f"multi_top_step_{idx}_{ver}",
                type="primary" if idx == cur_idx else "secondary",
                width="stretch",
                help=f"Chuyển tới {full_lbl} của phân hệ Nhà phố Khung thép.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, idx),
            )

    if cur_idx == 0:
        render_steel_townhouse_step1_geometry(info, ver)
        _render_sanity_guard_panel(check_townhouse_sanity_guard(info.steel_townhouse), "Kiểm soát Thông số Nhà phố Khung thép (Sanity Guard)")
        _, n2 = st.columns([3.0, 1.3], gap="small")
        with n2:
            st.button(
                "▶ Tiếp tục: Bước 2 — Tải & Gió",
                type="primary",
                width="stretch",
                key=f"multi_next_to_step2_{ver}",
                help="Chuyển sang Bước 2 để tính tải trọng sàn Deck, tường và gió tầng 2 phương X–Y.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 1),
            )
    elif cur_idx == 1:
        render_steel_townhouse_step2_loads(info, ver)
        b1, _, b3 = st.columns([1.3, 1.7, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 1 — Hình học",
                width="stretch",
                key=f"multi_back_to_step1_{ver}",
                help="Quay lại Bước 1 để chỉnh quy mô tầng, thép hình hoặc cấu tạo sàn Deck.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 0),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 3 — FEM 2 phương",
                type="primary",
                width="stretch",
                key=f"multi_next_to_step3_{ver}",
                help="Chuyển sang Bước 3 để chạy giải FEM 2 phương X–Y và kiểm tra chuyển vị/lệch tầng.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 2),
            )
    elif cur_idx == 2:
        render_steel_townhouse_step3_fem(info, ver)
        b1, _, b3 = st.columns([1.3, 1.7, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 2 — Tải & Gió",
                width="stretch",
                key=f"multi_back_to_step2_{ver}",
                help="Quay lại Bước 2 để điều chỉnh tải trọng sàn Deck hoặc thông số gió.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 1),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 4 — TK Deck & Cột",
                type="primary",
                width="stretch",
                key=f"multi_next_to_step4_{ver}",
                help="Chuyển sang Bước 4 để kiểm tra sàn Deck 2 giai đoạn, dầm liên hợp Stud và cột thép 2 phương.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 3),
            )
    elif cur_idx == 3:
        render_steel_townhouse_step4_design(info, ver)
        b1, _, b3 = st.columns([1.3, 1.7, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 3 — FEM 2 phương",
                width="stretch",
                key=f"multi_back_to_step3_{ver}",
                help="Quay lại Bước 3 để xem lại biểu đồ nội lực và độ lệch tầng.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 2),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 5 — Liên kết & BOQ",
                type="primary",
                width="stretch",
                key=f"multi_next_to_step5_{ver}",
                help="Chuyển sang Bước 5 để tính liên kết Chân cột, Nút khung Dầm–Cột, Nối cột tầng và BOQ Thép/Deck.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 4),
            )
    elif cur_idx == 4:
        render_steel_townhouse_step5_connections_boq(info, ver)
        b1, _, b3 = st.columns([1.3, 1.7, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 4 — TK Deck & Cột",
                width="stretch",
                key=f"multi_back_to_step4_{ver}",
                help="Quay lại Bước 4 để rà soát kết quả thiết kế sàn Deck, dầm liên hợp và cột 2 phương.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 3),
            )
        with b3:
            st.button(
                "▶ Tiếp tục: Bước 6 — Xuất Hồ sơ",
                type="primary",
                width="stretch",
                key=f"multi_next_to_step6_{ver}",
                help="Chuyển sang Bước 6 để xuất trọn bộ Word 12pt, Excel BOQ và AutoCAD .dxf cho Nhà phố Khung thép.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 5),
            )
    else:
        render_steel_townhouse_step6_export(info, ver)
        b1, _, b3 = st.columns([1.3, 1.7, 1.4], gap="small")
        with b1:
            st.button(
                "◀ Quay lại: Bước 5 — Liên kết & BOQ",
                width="stretch",
                key=f"multi_back_to_step5_{ver}",
                help="Quay lại Bước 5 để điều chỉnh cấp bền bu-lông hoặc xem bảng BOQ Thép/Deck.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 4),
            )
        with b3:
            st.button(
                "🔄 Về Bước 1 — Hình học & Deck",
                width="stretch",
                key=f"multi_back_to_step1_from6_{ver}",
                help="Quay về Bước 1 để lập phương án khung thép nhà phố khác.",
                on_click=_set_steel_submode,
                args=(ver, STEEL_SUBMODE_MULTI, 0),
            )


def render() -> None:
    info: ProjectInfo = st.session_state.project_info
    ver: int = int(st.session_state.get("project_version", 0))
    submode = str(st.session_state.get(f"steel_submode_{ver}", STEEL_SUBMODE_SELECT))

    if submode == STEEL_SUBMODE_ZAMIL:
        _render_zamil_workspace(info, ver)
    elif submode == STEEL_SUBMODE_MULTI:
        _render_townhouse_steel_workspace(info, ver)
    else:
        _render_steel_portal(info, ver)
