"""
ui/components/p2_load_guides_and_wind_viz.py
Tập trung thuyết minh tiêu chuẩn TCVN 2737:2023 cho Bước 2 (Tải sàn, Hoạt tải, Tải đặc biệt, Tải tường)
và Bản vẽ mô phỏng kết hợp Bối cảnh Đô thị + Hướng gió X/Y + Phân bố lực gió tính toán từng tầng.
"""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from config.load_standards import LIVE_LOAD_PRESETS
from core.loads.dead_live_load import SlabLayer
from core.loads.wind_load import resolve_neighbor_heights_m
from models.project_model import ProjectInfo


def render_slab_load_guide_and_live_table(info: ProjectInfo, layers: List[SlabLayer]) -> None:
    """Hiển thị thuyết minh công thức tính tải sàn, ý nghĩa g_tc / g_tt và bảng tra hoạt tải TCVN 2737:2023."""
    with st.expander(
        "📖 Thuyết minh công thức tính Tải sàn, giải thích g_tc / g_tt & Bảng tra Hoạt tải (TCVN 2737:2023)",
        expanded=False,
    ):
        hs_mm = int(getattr(info.preliminary, "slab_h_mm", 120) or 120)
        hs_m = hs_mm / 1000.0
        g_bt_tc = round(hs_m * 25.0, 2)
        g_bt_tt = round(g_bt_tc * 1.1, 2)
        g_ht_tc = round(sum(x.gk_kN_m2 for x in layers), 2)
        g_ht_tt = round(sum(x.gd_kN_m2 for x in layers), 2)

        st.markdown(
            rf"""
#### 1. Giải thích ký hiệu & Trích lục Quy định TCVN 2737:2023 (Bảng 1, Bảng 2 & Mục 6.2)
* **$g_{{tc}}$ — Tĩnh tải tiêu chuẩn ($\text{{kN/m}}^2$, $\gamma_f = 1.0$):** Tổng trọng lượng thực tế của bản sàn BTCT và các lớp hoàn thiện/tường ngăn trên 1 $\text{{m}}^2$ sàn. Dùng ở **TTGH2 (SLS)** để kiểm tra độ võng $f \le [f]$, bề rộng khe nứt $a_{{crc}}$ và kiểm tra lún/nền móng.
* **$g_{{tt}}$ — Tĩnh tải tính toán ($\text{{kN/m}}^2$):** Trích lục **Bảng 1 — TCVN 2737:2023 (Mục 7.2):** hệ số độ tin cậy $\gamma_f = \mathbf{{1.05}}$ cho kết cấu thép; **$\gamma_f = 1.10$** cho kết cấu bê tông cốt thép, gạch đá xây; **$\gamma_f = 1.20$** cho lớp vữa láng, gạch lát, lớp cách nhiệt thi công tại chỗ; **$\gamma_f = 1.30$** cho lớp đất đắp/cát san lấp; **$\gamma_f = 0.90$** khi tĩnh tải có lợi (chống lật/nhổ).
* **$q_{{tc}}$ và $q_{{tt}}$ — Hoạt tải sử dụng ($\text{{kN/m}}^2$):** Trích lục **Bảng 2 & Điều 8.2.2 — TCVN 2737:2023:** lấy **$\gamma_{{f,q}} = 1.30$** khi hoạt tải tiêu chuẩn **$q_{{tc}} < 2.0\text{{ kN/m}}^2$** và **$\gamma_{{f,q}} = 1.20$** khi **$q_{{tc}} \ge 2.0\text{{ kN/m}}^2$** (khi tổ hợp nhiều tải tạm thời đồng thời theo **Mục 6.2**, nhân hệ số tổ hợp $\psi_1 = 0.9$ cho tải chính và $\psi_2 = 0.7$ cho tải kèm).

#### 2. Công thức tính tải trọng phân bố đều trên 1 $\text{{m}}^2$ sàn
$$g_{{tc}} = \underbrace{{h_s \cdot \gamma_{{bt}}}}_{{\text{{Bản thân BTCT}}}} + \underbrace{{\sum \delta_i \cdot \gamma_i}}_{{\text{{Các lớp hoàn thiện}}}} + g_{{\text{{tường ngăn q.đổi}}}} + g_{{\text{{thêm,tc}}}}$$
$$g_{{tt}} = 1.1 \cdot (h_s \cdot \gamma_{{bt}}) + \sum \gamma_{{f,i}} \cdot \delta_i \cdot \gamma_i + 1.1 \cdot g_{{\text{{tường ngăn q.đổi}}}} + 1.2 \cdot g_{{\text{{thêm,tc}}}}$$
$$q_{{\text{{tổng,tc}}}} = g_{{tc}} + q_{{tc}} \qquad ; \qquad q_{{\text{{tổng,tt}}}} = g_{{tt}} + q_{{tt}}$$

> **Ví dụ tự động theo dự án hiện tại ($h_s = {hs_mm}\text{{ mm}}$, Preset Mặc định):**
> - Bản thân sàn BTCT ($\gamma_{{bt}} = 25\text{{ kN/m}}^3$): $g_{{bt,tc}} = {hs_m:.2f} \times 25 = \mathbf{{{g_bt_tc:.2f}}}\text{{ kN/m}}^2 \Rightarrow g_{{bt,tt}} = 1.1 \times {g_bt_tc:.2f} = \mathbf{{{g_bt_tt:.2f}}}\text{{ kN/m}}^2$.
> - Các lớp hoàn thiện Mặc định: $g_{{ht,tc}} = \mathbf{{{g_ht_tc:.2f}}}\text{{ kN/m}}^2 \Rightarrow g_{{ht,tt}} = \mathbf{{{g_ht_tt:.2f}}}\text{{ kN/m}}^2$.
> - Tổng tĩnh tải sàn (chưa gồm tường ngăn): $g_{{tc}} = \mathbf{{{g_bt_tc + g_ht_tc:.2f}}}\text{{ kN/m}}^2$ • $g_{{tt}} = \mathbf{{{g_bt_tt + g_ht_tt:.2f}}}\text{{ kN/m}}^2$.

#### 3. Hướng dẫn tra & chọn Hoạt tải sàn theo Bảng 4 — TCVN 2737:2023
"""
        )

        ll_rows = []
        for code, meta in LIVE_LOAD_PRESETS.items():
            if isinstance(meta, dict):
                lbl = str(meta.get("label", meta.get("name", code)))
                qk = float(meta.get("qk", meta.get("qk_kN_m2", 0.0)) or 0.0)
                gf = float(meta.get("gamma_f", 1.3) or 1.3)
                note = str(meta.get("note", meta.get("ref", "Bảng 4 — TCVN 2737:2023")))
            else:
                lbl = str(getattr(meta, "label", getattr(meta, "name", code)))
                qk = float(getattr(meta, "qk", getattr(meta, "qk_kN_m2", 0.0)) or 0.0)
                gf = float(getattr(meta, "gamma_f", 1.3) or 1.3)
                note = str(getattr(meta, "note", getattr(meta, "ref", "Bảng 4 — TCVN 2737:2023")))
            ll_rows.append(
                {
                    "Mã công năng": code,
                    "Tên khu vực sử dụng": lbl,
                    "q_tc (kN/m²)": round(qk, 2),
                    "Hệ số γ_f": round(gf, 2),
                    "q_tt (kN/m²)": round(qk * gf, 2),
                    "Căn cứ / Lưu ý": note,
                }
            )
        if ll_rows:
            st.dataframe(pd.DataFrame(ll_rows), width="stretch", hide_index=True)
        st.caption(
            "💡 **Mẹo chọn nhanh:** Phòng ngủ/phòng ở dùng `1.5 kN/m²` (`2.0 kN/m²` cho phòng khách/WC/ban công/văn phòng); "
            "Cầu thang/hành lang dùng `3.0 kN/m²`; Mái không sử dụng (chỉ sửa chữa) dùng `0.75 kN/m²`, Sân thượng có người dùng `1.5–2.0 kN/m²`. "
            "Nếu công trình có yêu cầu riêng, nhập trực tiếp vào cột **✍️ Ghi đè qk (-1=Tự)**."
        )


def render_special_load_guide() -> None:
    """Hiển thị hướng dẫn chi tiết ý nghĩa từng cột, cách chọn và công thức quy đổi Tải đặc biệt theo TCVN."""
    with st.expander(
        "📖 Hướng dẫn chi tiết thông số Bảng Tải đặc biệt & Cách tính toán (TCVN 2737:2023)",
        expanded=False,
    ):
        st.markdown(
            r"""
#### 1. Giải thích các cột thông số trong bảng Tải đặc biệt
| Cột thông số | Ý nghĩa kỹ thuật | Trích lục Quy định TCVN 2737:2023 & Cách chọn |
| :--- | :--- | :--- |
| **Mặt bằng sàn** | Cao trình bản sàn trực tiếp đỡ thiết bị/vật nặng. | Ví dụ: Bồn nước, máy NLMT chọn **Sàn Tầng Mái / Tum**; Ô tô Gara chọn **Sàn Tầng 1** (hoặc sàn gara). |
| **Mã ô** | Vị trí ô lưới (`ix-iy`) hoặc ban công (`BC-FRONT/REAR/LEFT/RIGHT`) đặt tải. | Nên đặt thiết bị nặng ($\ge 15\text{ kN}$) vào ô có nhịp ngắn, gần gối cột hoặc nơi đã bố trí dầm phụ DP. |
| **gk (kN)** | **Tĩnh tải tập trung tiêu chuẩn** (phần trọng lượng cố định lâu dài). | **Mục 7.1 — TCVN 2737:2023:** Trọng lượng vỏ bồn, khung sắt, máy cố định, đất trồng cây/bồn hoa bê tông, hồ cá xây cố định *(100 kg ≈ 1.0 kN)*. |
| **qk (kN)** | **Hoạt tải tập trung tiêu chuẩn** (phần tải thay đổi theo thời gian). | **Mục 8.3 & Bảng 4 — TCVN 2737:2023:** Trọng lượng nước trong bồn, xe ô tô đậu gara (tải tập trung cục bộ bánh xe hoặc tổng xe 20–25 kN), thiết bị di động *(1000 L nước ≈ 10.0 kN)*. |
| **γf_g** | **Hệ số vượt tải của tĩnh tải**. | **Bảng 1 — TCVN 2737:2023:** Thiết bị chế tạo tại nhà máy (bồn inox, máy phát): **1.05–1.10**; khối xây/vữa trát tại chỗ: **1.10–1.20**; đất đắp ẩm/bồn cây: **1.20–1.30**. |
| **γf_q** | **Hệ số vượt tải của hoạt tải**. | **Bảng 2 & Điều 8.2.2 — TCVN 2737:2023:** Chất lỏng trong bể chứa kiểm soát mực nước: **1.20**; hoạt tải thiết bị bảo trì, xe ô tô: **1.30** (hoặc **1.20** khi tải phân bố tương đương $\ge 2.0\text{ kN/m}^2$). |

#### 2. Công thức tính toán & truyền tải trong phần mềm
* **Lực tập trung tính toán:** $P_{tt} = \gamma_{f,g} \cdot g_k + \gamma_{f,q} \cdot q_k\;\text{(kN)}$.
* **Quy đổi đều về ô sàn diện tích $A_{\text{ô}}$ (m²) để phân phối lên 4 dầm biên & kiểm tra sàn:**
  $$\Delta g_{d} = \frac{\gamma_{f,g} \cdot g_k}{A_{\text{ô}}}\;(\text{kN/m}^2) \qquad ; \qquad \Delta q_{d} = \frac{\gamma_{f,q} \cdot q_k}{A_{\text{ô}}}\;(\text{kN/m}^2)$$
* Toàn bộ lực $P_{tc} = g_k + q_k$ và $P_{tt}$ được **bảo toàn 100%** khi truyền qua Sàn → Dầm → Cột → Móng (đối chiếu trực tiếp ở Tab 3 — Truyền tải 4 cấp).
* **Lưu ý cấu tạo:** Với tải tập trung lớn ($P_{tt} > 20\text{ kN}$ như bồn nước $\ge 2000\text{ L}$ hoặc hồ cá lớn), cần kê chân đế truyền thẳng lên dầm/gối cột hoặc thêm **Dầm phụ DP** ở Bước 1 để tránh võng/chọc thủng cục bộ bản sàn.

#### 3. Bảng giá trị tham khảo nhanh cho công trình nhà phố
"""
        )
        ref_rows = [
            {"Thiết bị / Tải đặc biệt": "Bồn nước Inox 1000L (đầy nước)", "gk (kN)": 1.0, "qk (kN)": 10.0, "γf_g": 1.10, "γf_q": 1.20, "Ghi chú chọn": "Vỏ ~0.5–1 kN + 1000L nước = 10 kN (hoặc gộp gk=11 kN nếu luôn đầy)."},
            {"Thiết bị / Tải đặc biệt": "Bồn nước Inox 2000L (đầy nước)", "gk (kN)": 2.0, "qk (kN)": 20.0, "γf_g": 1.10, "γf_q": 1.20, "Ghi chú chọn": "Tổng ~22 kN tc; khuyến nghị đặt gần gối cột hoặc trên dầm chính/dầm phụ."},
            {"Thiết bị / Tải đặc biệt": "Máy nước nóng NLMT 200–300L", "gk (kN)": 1.0, "qk (kN)": 3.0, "γf_g": 1.10, "γf_q": 1.20, "Ghi chú chọn": "Khung + ống thủy tinh ~1 kN + 250–300L nước ~3 kN."},
            {"Thiết bị / Tải đặc biệt": "Bồn cây / Tiểu cảnh sân thượng (đất ẩm 40cm)", "gk (kN)": 12.0, "qk (kN)": 2.0, "γf_g": 1.20, "γf_q": 1.30, "Ghi chú chọn": "Đất ẩm γ ≈ 18–20 kN/m³ (~7.5–8 kN/m² cho dày 40cm) + thành bồn xây."},
            {"Thiết bị / Tải đặc biệt": "Ô tô 4–7 chỗ đậu trong nhà (Gara)", "gk (kN)": 0.0, "qk (kN)": 25.0, "γf_g": 1.10, "γf_q": 1.30, "Ghi chú chọn": "Xe 2.0–2.5 tấn (20–25 kN); hoạt tải sàn gara đồng thời ≥ 2.5–3.0 kN/m²."},
            {"Thiết bị / Tải đặc biệt": "Cục nóng điều hòa trung tâm VRV / Két sắt", "gk (kN)": 4.0, "qk (kN)": 0.0, "γf_g": 1.10, "γf_q": 1.30, "Ghi chú chọn": "Tra catalogue thực tế nhà sản xuất (200–500 kg ≈ 2–5 kN)."},
        ]
        st.dataframe(pd.DataFrame(ref_rows), width="stretch", hide_index=True)


def render_wall_load_guide() -> None:
    """Hiển thị thuyết minh công thức tính tải tuyến tường xây trên dầm & tường ngăn trên sàn."""
    with st.expander(
        "📖 Thuyết minh công thức tính Tải Tường xây & Bảng tra vật liệu (TCVN 2737:2023)",
        expanded=False,
    ):
        st.markdown(
            r"""
#### 1. Công thức tính tải trọng phân bố dài của Tường xây trên Dầm ($\text{kN/m}$)
* **Chiều cao tính toán đoạn tường:** $H_w = H_{\text{tầng}} - h_{\text{dầm}}$ *(nếu nhập `H riêng > 0` thì lấy đúng `H riêng`; tường lan can mái mặc định $H_w = 1.10\text{ m}$)*.
* **Trọng lượng riêng 1 $\text{m}^2$ mảng tường tiêu chuẩn:**
  $$g_{w,\text{tc}} = \delta_{\text{tường}} \cdot \gamma_{\text{gạch}} + 2 \cdot \delta_{\text{trát}} \cdot \gamma_{\text{vữa}}\quad (\text{kN/m}^2)$$
  *(Với tường gạch có 2 lớp trát vữa xi măng dày $\delta_{\text{trát}} = 15\text{ mm/mặt}$, $\gamma_{\text{vữa}} = 18\text{ kN/m}^3 \Rightarrow 2\times 0.015\times 18 = 0.54\text{ kN/m}^2$; vách thạch cao/kính không cộng vữa trát).*
* **Tải trọng phân bố dài lên dầm (đã xét tỷ lệ lỗ cửa $\alpha_{\text{cửa}} = \text{Cửa \%}/100$):**
  $$g_{k,\text{tường}} = g_{w,\text{tc}} \cdot H_w \cdot (1 - \alpha_{\text{cửa}})\;(\text{kN/m}) \qquad ; \qquad g_{d,\text{tường}} = 1.1 \cdot g_{k,\text{tường}}\;(\text{kN/m})$$
* **Tường ngăn xây trực tiếp trên ô sàn:** quy đổi phân bố đều về diện tích ô sàn $A_{\text{ô}}$:
  $$g_{d,\text{qđ}} = \frac{\sum g_{d,\text{tường},i} \cdot L_i}{A_{\text{ô}}}\;(\text{kN/m}^2)$$

#### 2. Bảng tra trọng lượng 4 loại vật liệu tường chuẩn TCVN 2737:2023
"""
        )
        w_ref = [
            {"Mã vật liệu": "tuong_gach_ong_xay_vua", "Tên vật liệu": "Gạch ống 8×8×18 xây vữa (+2 mặt trát 15mm)", "γ (kN/m³)": 18.0, "Tường 100mm (kN/m²)": 2.34, "Tường 200mm (kN/m²)": 4.14, "γ_f": 1.10},
            {"Mã vật liệu": "tuong_gach_dac", "Tên vật liệu": "Gạch đặc đất sét nung (+2 mặt trát 15mm)", "γ (kN/m³)": 20.0, "Tường 100mm (kN/m²)": 2.54, "Tường 200mm (kN/m²)": 4.54, "γ_f": 1.10},
            {"Mã vật liệu": "tuong_gach_nhe_aac", "Tên vật liệu": "Gạch bê tông khí chưng áp AAC (+bả mỏng)", "γ (kN/m³)": 8.5, "Tường 100mm (kN/m²)": 1.15, "Tường 200mm (kN/m²)": 2.00, "γ_f": 1.10},
            {"Mã vật liệu": "vach_thach_cao_kinh", "Tên vật liệu": "Vách thạch cao / Vách kính khung nhôm", "γ (kN/m³)": 3.5, "Tường 100mm (kN/m²)": 0.35, "Tường 200mm (kN/m²)": 0.70, "γ_f": 1.10},
        ]
        st.dataframe(pd.DataFrame(w_ref), width="stretch", hide_index=True)
        st.caption(
            "🎨 **Quy ước nhận diện trên bản vẽ:** Đoạn dầm **CÓ tường** được tô **SOLID ĐẶC** theo đúng bề dày thực "
            "(🔴 đỏ gạch đặc = tường ≥ 200 mm, 🔵 xanh dương đặc = tường 100–150 mm); đoạn dầm **KHÔNG có tường** giữ dạng khung viền mảnh rỗng."
        )


def plot_wind_context_and_distribution_diagram(
    info: ProjectInfo,
    display_wind_entries: Sequence[Tuple[str, str, Any]],
    wind_dir: str = "Y",
    dark_bg: bool = True,
    height: int = 520,
) -> go.Figure:
    """
    Bản vẽ tổng hợp 2 khung (Trái: Mặt bằng bối cảnh đô thị & chiều gió | Phải: Mặt đứng công trình,
    nhà kế bên Trái/Phải & mũi tên phân bố lực gió tính toán từng tầng Fd), thay thế hoàn toàn biểu đồ cột rời.
    """
    dir_u = "X" if str(wind_dir).upper() == "X" else "Y"
    W = max(2.5, float(info.grid.total_width_m))
    L = max(3.0, float(info.grid.total_length_m))
    above_g = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
    parapet_h = max(0.0, float(getattr(info, "parapet_height_m", 1.0) or 0.0))
    total_body_h = float(info.total_height_m)
    H_top = round(above_g + total_body_h + parapet_h, 2)

    side_exp = str(getattr(info, "wind_side_exposure", "Độc lập (không che chắn)") or "Độc lập (không che chắn)")
    h_left, h_right = resolve_neighbor_heights_m(info)
    total_vd = round(sum(float(r.force_d_kN) for _, _, r in display_wind_entries), 1)
    total_vk = round(sum(float(r.force_k_kN) for _, _, r in display_wind_entries), 1)

    if dark_bg:
        bg_c = "#0B111B"
        plot_bg = "#0F172A"
        txt_c = "#E2E8F0"
        muted_c = "#94A3B8"
        main_fill = "rgba(56, 189, 248, 0.24)"
        main_line = "#38BDF8"
        nb_fill = "rgba(148, 163, 184, 0.22)"
        nb_line = "#94A3B8"
        shield_fill = "rgba(245, 158, 11, 0.14)"
        wind_c = "#F97316" if dir_u == "X" else "#22D3EE"
        lee_c = "#A78BFA"
        slab_line = "rgba(148, 163, 184, 0.55)"
        ground_c = "#22C55E"
    else:
        bg_c = "#FFFFFF"
        plot_bg = "#F8FAFC"
        txt_c = "#0F172A"
        muted_c = "#475569"
        main_fill = "rgba(37, 99, 235, 0.16)"
        main_line = "#1D4ED8"
        nb_fill = "rgba(148, 163, 184, 0.30)"
        nb_line = "#64748B"
        shield_fill = "rgba(245, 158, 11, 0.18)"
        wind_c = "#DC2626" if dir_u == "X" else "#0284C7"
        lee_c = "#7C3AED"
        slab_line = "rgba(71, 85, 105, 0.45)"
        ground_c = "#15803D"

    plan_title = (
        f"1. MẶT BẰNG BỐI CẢNH ĐÔ THỊ — GIÓ PHƯƠNG {dir_u} ({'HÔNG NHÀ' if dir_u == 'X' else 'MẶT TIỀN'})"
    )
    elev_title = (
        f"2. MẶT ĐỨNG & PHÂN BỐ LỰC GIÓ TỪNG TẦNG — ΣVd = {total_vd:.1f} kN (tc {total_vk:.1f} kN)"
    )

    fig = make_subplots(
        rows=1,
        cols=2,
        column_widths=[0.41, 0.59],
        horizontal_spacing=0.07,
        subplot_titles=(plan_title, elev_title),
    )

    nb_w = max(2.2, min(4.0, 0.55 * W))
    gap_nb = 0.08

    # Nhà chính [0..W] x [0..L]
    fig.add_trace(
        go.Scatter(
            x=[0, W, W, 0, 0],
            y=[0, 0, L, L, 0],
            mode="lines",
            fill="toself",
            fillcolor=main_fill,
            line=dict(color=main_line, width=2.4),
            name="Nhà chính",
            hovertext=f"<b>Nhà chính</b><br>Rộng W = {W:.2f} m × Dài L = {L:.2f} m<br>Cao H = {H_top:.2f} m",
            hoverinfo="text",
            showlegend=False,
        ),
        row=1,
        col=1,
    )
    fig.add_annotation(
        x=0.5 * W,
        y=0.5 * L,
        text=f"<b>NHÀ CHÍNH</b><br>{W:.1f}m × {L:.1f}m<br>H={H_top:.1f}m",
        showarrow=False,
        font=dict(size=10.5, color=txt_c, family="Consolas, Arial, sans-serif"),
        row=1,
        col=1,
    )
    fig.add_annotation(
        x=0.5 * W,
        y=-0.08 * L,
        text="<b>MẶT TIỀN (Đường)</b>",
        showarrow=False,
        font=dict(size=9.5, color=ground_c),
        row=1,
        col=1,
    )
    fig.add_annotation(
        x=0.5 * W,
        y=L + 0.08 * L,
        text="MẶT HẬU",
        showarrow=False,
        font=dict(size=9.0, color=muted_c),
        row=1,
        col=1,
    )

    if h_left > 1e-3:
        xl0, xl1 = -(nb_w + gap_nb), -gap_nb
        fig.add_trace(
            go.Scatter(
                x=[xl0, xl1, xl1, xl0, xl0],
                y=[0, 0, L, L, 0],
                mode="lines",
                fill="toself",
                fillcolor=nb_fill,
                line=dict(color=nb_line, width=1.6, dash="dash"),
                hovertext=f"<b>Nhà kế bên TRÁI</b><br>Chiều cao che chắn H_trái = {h_left:.1f} m",
                hoverinfo="text",
                showlegend=False,
            ),
            row=1,
            col=1,
        )
        fig.add_annotation(
            x=0.5 * (xl0 + xl1),
            y=0.5 * L,
            text=f"<b>NHÀ BÊN TRÁI</b><br>H={h_left:.1f}m",
            showarrow=False,
            font=dict(size=9.2, color=muted_c),
            row=1,
            col=1,
        )
    else:
        fig.add_annotation(
            x=-0.45 * nb_w,
            y=0.5 * L,
            text="Hông Trái<br><i>(Thoáng)</i>",
            showarrow=False,
            font=dict(size=8.8, color=muted_c),
            row=1,
            col=1,
        )

    if h_right > 1e-3:
        xr0, xr1 = W + gap_nb, W + gap_nb + nb_w
        fig.add_trace(
            go.Scatter(
                x=[xr0, xr1, xr1, xr0, xr0],
                y=[0, 0, L, L, 0],
                mode="lines",
                fill="toself",
                fillcolor=nb_fill,
                line=dict(color=nb_line, width=1.6, dash="dash"),
                hovertext=f"<b>Nhà kế bên PHẢI</b><br>Chiều cao che chắn H_phải = {h_right:.1f} m",
                hoverinfo="text",
                showlegend=False,
            ),
            row=1,
            col=1,
        )
        fig.add_annotation(
            x=0.5 * (xr0 + xr1),
            y=0.5 * L,
            text=f"<b>NHÀ BÊN PHẢI</b><br>H={h_right:.1f}m",
            showarrow=False,
            font=dict(size=9.2, color=muted_c),
            row=1,
            col=1,
        )
    else:
        fig.add_annotation(
            x=W + 0.45 * nb_w,
            y=0.5 * L,
            text="Hông Phải<br><i>(Thoáng)</i>",
            showarrow=False,
            font=dict(size=8.8, color=muted_c),
            row=1,
            col=1,
        )

    if dir_u == "Y":
        for frac in (0.20, 0.50, 0.80):
            ax_x = W * frac
            fig.add_annotation(
                x=ax_x,
                y=-0.02 * L,
                ax=ax_x,
                ay=-0.28 * L,
                xref="x1",
                yref="y1",
                axref="x1",
                ayref="y1",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.35,
                arrowwidth=2.6,
                arrowcolor=wind_c,
            )
            fig.add_annotation(
                x=ax_x,
                y=L + 0.25 * L,
                ax=ax_x,
                ay=L + 0.04 * L,
                xref="x1",
                yref="y1",
                axref="x1",
                ayref="y1",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.1,
                arrowwidth=1.8,
                arrowcolor=lee_c,
            )
        fig.add_annotation(
            x=0.5 * W,
            y=-0.34 * L,
            text="<b>💨 GIÓ PHƯƠNG Y (ĐẨY MẶT TIỀN — 100%)</b>",
            showarrow=False,
            font=dict(size=9.5, color=wind_c),
            row=1,
            col=1,
        )
    else:
        blow_from_left = h_left <= h_right
        x_edge_l = -(nb_w + gap_nb) if h_left > 1e-3 else 0.0
        x_edge_r = (W + nb_w + gap_nb) if h_right > 1e-3 else W
        arr_span = max(1.4, 0.45 * W)
        for frac in (0.20, 0.50, 0.80):
            ay_y = L * frac
            if blow_from_left:
                fig.add_annotation(
                    x=x_edge_l - 0.05,
                    y=ay_y,
                    ax=x_edge_l - arr_span,
                    ay=ay_y,
                    xref="x1",
                    yref="y1",
                    axref="x1",
                    ayref="y1",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.35,
                    arrowwidth=2.6,
                    arrowcolor=wind_c,
                )
            else:
                fig.add_annotation(
                    x=x_edge_r + 0.05,
                    y=ay_y,
                    ax=x_edge_r + arr_span,
                    ay=ay_y,
                    xref="x1",
                    yref="y1",
                    axref="x1",
                    ayref="y1",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.35,
                    arrowwidth=2.6,
                    arrowcolor=wind_c,
                )
        lbl_x_dir = "TRÁI → PHẢI (+X)" if blow_from_left else "PHẢI → TRÁI (-X)"
        fig.add_annotation(
            x=0.5 * W,
            y=-0.26 * L,
            text=f"<b>💨 GIÓ PHƯƠNG X ({lbl_x_dir}) — {side_exp}</b>",
            showarrow=False,
            font=dict(size=9.2, color=wind_c),
            row=1,
            col=1,
        )

    plan_x_min = -(nb_w + gap_nb + (max(1.8, 0.55 * W) if dir_u == "X" else 0.6))
    plan_x_max = W + nb_w + gap_nb + (max(1.8, 0.55 * W) if dir_u == "X" else 0.6)
    plan_y_min = -0.44 * L
    plan_y_max = L + 0.34 * L

    # PANEL 2: MẶT ĐỨNG CÔNG TRÌNH + NHÀ KẾ BÊN + MŨI TÊN LỰC GIÓ TỪNG TẦNG
    b_elev = W if dir_u == "X" else L
    max_fd = max((float(r.force_d_kN) for _, _, r in display_wind_entries), default=1.0)
    max_fd = max(max_fd, 1.0)
    arrow_max_len = max(2.2, 0.58 * b_elev)
    nb_elev_w = max(1.8, 0.42 * b_elev) if dir_u == "X" else 0.0

    el_x0 = -(nb_elev_w + arrow_max_len + 1.6) if dir_u == "X" else -(arrow_max_len + 1.8)
    el_x1 = (b_elev + nb_elev_w + 2.4) if dir_u == "X" else (b_elev + 2.8)
    fig.add_trace(
        go.Scatter(
            x=[el_x0, el_x1],
            y=[0.0, 0.0],
            mode="lines",
            line=dict(color=ground_c, width=2.2),
            hoverinfo="skip",
            showlegend=False,
        ),
        row=1,
        col=2,
    )

    fig.add_trace(
        go.Scatter(
            x=[0, b_elev, b_elev, 0, 0],
            y=[0, 0, H_top, H_top, 0],
            mode="lines",
            fill="toself",
            fillcolor=main_fill,
            line=dict(color=main_line, width=2.4),
            hovertext=f"<b>Nhà chính ({'Mặt tiền' if dir_u == 'X' else 'Mặt cắt dọc hông'})</b><br>Bề rộng mặt cắt = {b_elev:.2f} m<br>Tổng chiều cao đón gió H = {H_top:.2f} m",
            hoverinfo="text",
            showlegend=False,
        ),
        row=1,
        col=2,
    )

    z_cur = round(above_g, 2)
    if above_g > 0.05:
        fig.add_trace(
            go.Scatter(
                x=[0, b_elev],
                y=[z_cur, z_cur],
                mode="lines",
                line=dict(color=slab_line, width=1.4, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=2,
        )
    for st_cfg in info.stories:
        z_cur = round(z_cur + float(st_cfg.height_m), 2)
        fig.add_trace(
            go.Scatter(
                x=[0, b_elev],
                y=[z_cur, z_cur],
                mode="lines",
                line=dict(color=slab_line, width=1.2, dash="dot"),
                hoverinfo="skip",
                showlegend=False,
            ),
            row=1,
            col=2,
        )

    if parapet_h > 0.05:
        fig.add_annotation(
            x=0.5 * b_elev,
            y=H_top - 0.5 * parapet_h,
            text=f"Tường mái +{parapet_h:.1f}m",
            showarrow=False,
            font=dict(size=8.2, color=muted_c),
            row=1,
            col=2,
        )

    blow_from_left_e = (h_left <= h_right) if dir_u == "X" else True
    if dir_u == "X":
        if h_left > 1e-3:
            xl0_e, xl1_e = -(nb_elev_w + 0.06), -0.06
            fig.add_trace(
                go.Scatter(
                    x=[xl0_e, xl1_e, xl1_e, xl0_e, xl0_e],
                    y=[0, 0, h_left, h_left, 0],
                    mode="lines",
                    fill="toself",
                    fillcolor=nb_fill,
                    line=dict(color=nb_line, width=1.7, dash="dash"),
                    hovertext=f"<b>Nhà kế bên TRÁI</b><br>Che chắn hông Trái tới +{h_left:.1f} m",
                    hoverinfo="text",
                    showlegend=False,
                ),
                row=1,
                col=2,
            )
            fig.add_annotation(
                x=0.5 * (xl0_e + xl1_e),
                y=0.5 * h_left,
                text=f"<b>Nhà Trái</b><br>H={h_left:.1f}m",
                showarrow=False,
                font=dict(size=8.8, color=muted_c),
                row=1,
                col=2,
            )
        if h_right > 1e-3:
            xr0_e, xr1_e = b_elev + 0.06, b_elev + 0.06 + nb_elev_w
            fig.add_trace(
                go.Scatter(
                    x=[xr0_e, xr1_e, xr1_e, xr0_e, xr0_e],
                    y=[0, 0, h_right, h_right, 0],
                    mode="lines",
                    fill="toself",
                    fillcolor=nb_fill,
                    line=dict(color=nb_line, width=1.7, dash="dash"),
                    hovertext=f"<b>Nhà kế bên PHẢI</b><br>Che chắn hông Phải tới +{h_right:.1f} m",
                    hoverinfo="text",
                    showlegend=False,
                ),
                row=1,
                col=2,
            )
            fig.add_annotation(
                x=0.5 * (xr0_e + xr1_e),
                y=0.5 * h_right,
                text=f"<b>Nhà Phải</b><br>H={h_right:.1f}m",
                showarrow=False,
                font=dict(size=8.8, color=muted_c),
                row=1,
                col=2,
            )
        h_both = min(h_left, h_right)
        if h_both > 0.1:
            fig.add_trace(
                go.Scatter(
                    x=[0, b_elev, b_elev, 0, 0],
                    y=[0, 0, min(h_both, H_top), min(h_both, H_top), 0],
                    mode="lines",
                    fill="toself",
                    fillcolor=shield_fill,
                    line=dict(color="rgba(245,158,11,0.5)", width=1.0, dash="dot"),
                    hovertext=f"Vùng bị che chắn cả 2 hông (0 → +{min(h_both, H_top):.1f} m)",
                    hoverinfo="text",
                    showlegend=False,
                ),
                row=1,
                col=2,
            )
    else:
        fig.add_annotation(
            x=0.5 * b_elev,
            y=-0.06 * max(H_top, 8.0),
            text="◀ MẶT TIỀN (Đẩy c_D) •••••••••••• MẶT HẬU (Hút c_E) ▶  |  Gió Y luôn chịu 100%",
            showarrow=False,
            font=dict(size=8.8, color=muted_c),
            row=1,
            col=2,
        )

    hit_x: List[float] = []
    hit_y: List[float] = []
    hit_txt: List[str] = []

    for full_lbl, short_lbl, r in display_wind_entries:
        z_lvl = float(r.elevation_m)
        fd = float(r.force_d_kN)
        fk = float(r.force_k_kN)
        sh_note = str(getattr(r, "shielded_note", "") or "")
        arr_l = max(0.45, arrow_max_len * (fd / max_fd)) if fd > 0.05 else 0.0

        if blow_from_left_e:
            x_tip = 0.0
            x_tail = -(arr_l + (nb_elev_w + 0.18 if (dir_u == "X" and h_left > z_lvl) else 0.12))
            if fd > 0.05:
                fig.add_annotation(
                    x=x_tip,
                    y=z_lvl,
                    ax=x_tail,
                    ay=z_lvl,
                    xref="x2",
                    yref="y2",
                    axref="x2",
                    ayref="y2",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.25,
                    arrowwidth=2.6,
                    arrowcolor=wind_c,
                )
            lbl_force = f"<b>{fd:.1f} kN</b>" if fd > 0.05 else "<b>0.0 kN</b> (Che)"
            fig.add_annotation(
                x=(x_tail - 0.12) if fd > 0.05 else -0.15,
                y=z_lvl,
                xanchor="right",
                text=lbl_force,
                showarrow=False,
                font=dict(size=9.5, color=wind_c if fd > 0.05 else muted_c, family="Consolas, Arial, sans-serif"),
                row=1,
                col=2,
            )
            lbl_x_story = b_elev + (nb_elev_w + 0.25 if (dir_u == "X" and h_right > 1e-3) else 0.20)
            fig.add_annotation(
                x=lbl_x_story,
                y=z_lvl,
                xanchor="left",
                text=f"{short_lbl} (+{z_lvl:.1f}m)",
                showarrow=False,
                font=dict(size=8.6, color=txt_c),
                row=1,
                col=2,
            )
            hit_x.append(0.5 * (x_tip + x_tail) if fd > 0.05 else 0.0)
        else:
            x_tip = b_elev
            x_tail = b_elev + arr_l + (nb_elev_w + 0.18 if (dir_u == "X" and h_right > z_lvl) else 0.12)
            if fd > 0.05:
                fig.add_annotation(
                    x=x_tip,
                    y=z_lvl,
                    ax=x_tail,
                    ay=z_lvl,
                    xref="x2",
                    yref="y2",
                    axref="x2",
                    ayref="y2",
                    showarrow=True,
                    arrowhead=3,
                    arrowsize=1.25,
                    arrowwidth=2.6,
                    arrowcolor=wind_c,
                )
            lbl_force = f"<b>{fd:.1f} kN</b>" if fd > 0.05 else "<b>0.0 kN</b> (Che)"
            fig.add_annotation(
                x=(x_tail + 0.12) if fd > 0.05 else (b_elev + 0.15),
                y=z_lvl,
                xanchor="left",
                text=lbl_force,
                showarrow=False,
                font=dict(size=9.5, color=wind_c if fd > 0.05 else muted_c, family="Consolas, Arial, sans-serif"),
                row=1,
                col=2,
            )
            lbl_x_story = -(nb_elev_w + 0.25 if (dir_u == "X" and h_left > 1e-3) else 0.20)
            fig.add_annotation(
                x=lbl_x_story,
                y=z_lvl,
                xanchor="right",
                text=f"{short_lbl} (+{z_lvl:.1f}m)",
                showarrow=False,
                font=dict(size=8.6, color=txt_c),
                row=1,
                col=2,
            )
            hit_x.append(0.5 * (x_tip + x_tail) if fd > 0.05 else b_elev)

        hit_y.append(z_lvl)
        hit_txt.append(
            f"<b>{full_lbl}</b> (z = +{z_lvl:.2f} m)<br>"
            f"Lực gió tính toán Fd = <b>{fd:.2f} kN</b> (tc Fk = {fk:.2f} kN)<br>"
            f"Áp lực Wd = {r.wd_total_kN_m2:.3f} kN/m² • H_t = {r.tributary_height_m:.2f} m"
            + (f"<br>{sh_note}" if sh_note else "")
        )

    if hit_x:
        fig.add_trace(
            go.Scatter(
                x=hit_x,
                y=hit_y,
                mode="markers",
                marker=dict(size=14, color="rgba(0,0,0,0)"),
                hovertext=hit_txt,
                hoverinfo="text",
                showlegend=False,
            ),
            row=1,
            col=2,
        )

    y_elev_max = max(H_top, h_left, h_right, 4.0) + 1.8
    x_elev_lo = -(nb_elev_w + arrow_max_len + 2.6) if blow_from_left_e else -(nb_elev_w + 3.2)
    x_elev_hi = (b_elev + nb_elev_w + 3.6) if blow_from_left_e else (b_elev + nb_elev_w + arrow_max_len + 2.8)

    fig.update_xaxes(range=[plan_x_min, plan_x_max], showgrid=False, zeroline=False, showticklabels=False, scaleanchor="y1", scaleratio=1, row=1, col=1)
    fig.update_yaxes(range=[plan_y_min, plan_y_max], showgrid=False, zeroline=False, showticklabels=False, row=1, col=1)
    fig.update_xaxes(range=[x_elev_lo, x_elev_hi], showgrid=False, zeroline=False, showticklabels=False, row=1, col=2)
    fig.update_yaxes(range=[-1.4, y_elev_max], showgrid=True, gridcolor="rgba(148,163,184,0.16)", zeroline=False, title_text="Cao độ z (m)", row=1, col=2)

    fig.update_layout(
        height=height,
        paper_bgcolor=bg_c,
        plot_bgcolor=plot_bg,
        font=dict(color=txt_c, family="Segoe UI, Arial, sans-serif", size=11),
        margin=dict(l=18, r=18, t=54, b=18),
        hovermode="closest",
        uirevision=f"wind-ctx-{dir_u}-{side_exp}-{h_left}-{h_right}-{int(dark_bg)}",
    )
    for ann in fig.layout.annotations:
        if ann.text in (plan_title, elev_title):
            ann.font = dict(size=11.5, color=txt_c)
    return fig
# ==============================================================================
# 5. GIẢI THÍCH THÔNG SỐ ĐỘNG ĐẤT & CÁCH ĐỌC 2 BIỂU ĐỒ (DỄ HIỂU CHO NGƯỜI KHÔNG CHUYÊN)
# ==============================================================================
def build_seismic_live_chart_summary(eq_x: Any, eq_y: Any) -> Dict[str, str]:
    """Tạo câu đọc hộ kết quả tức thì cho 2 biểu đồ Động đất bằng ngôn ngữ đời thường."""
    t1 = float(getattr(eq_x, "T1_used_s", 0.0) or 0.0)
    tb = float(getattr(eq_x, "TB", 0.15) or 0.15)
    tc = float(getattr(eq_x, "TC", 0.60) or 0.60)
    sd_g = float(getattr(eq_x, "Sd_T1_g", 0.0) or 0.0)
    fb_x = float(getattr(eq_x, "base_shear_Fb_kN", 0.0) or 0.0)
    fb_y = float(getattr(eq_y, "base_shear_Fb_kN", 0.0) or 0.0)
    ratio_pct = float(getattr(eq_x, "base_shear_ratio_pct", 0.0) or 0.0)

    if t1 < tb:
        zone_code = "stiff"
        zone_text = (
            f"**Vùng 1 — Nhà rất cứng** ($T_1 = {t1:.3f}\\text{{ s}} < T_B = {tb:.2f}\\text{{ s}}$): "
            f"nhà lắc rất nhanh, chưa tới đỉnh cộng hưởng nền đất nên gia tốc phổ $S_d = {sd_g:.4f}g$ còn đang tăng dần."
        )
    elif t1 <= tc:
        zone_code = "plateau"
        zone_text = (
            f"**Vùng 2 — Đỉnh cộng hưởng mạnh nhất** ($T_B = {tb:.2f}\\text{{ s}} \\le T_1 = {t1:.3f}\\text{{ s}} \\le T_C = {tc:.2f}\\text{{ s}}$): "
            f"nhịp lắc của nhà trùng với nhịp rung mạnh nhất của nền đất (đoạn phẳng cao nhất trên đường xanh), "
            f"nên nhà chịu gia tốc phổ thiết kế lớn nhất $S_d = {sd_g:.4f}g$ (~{sd_g * 100:.1f}% trọng lượng)."
        )
    else:
        zone_code = "flexible"
        zone_text = (
            f"**Vùng 3 — Nhà mềm hơn nhịp đất** ($T_1 = {t1:.3f}\\text{{ s}} > T_C = {tc:.2f}\\text{{ s}}$): "
            f"chấm cam đã trượt sang sườn dốc đi xuống bên phải nên lực lắc đã giảm bớt so với đỉnh cộng hưởng ($S_d = {sd_g:.4f}g$)."
        )

    all_rows = ([eq_x.semi_basement_row] if getattr(eq_x, "semi_basement_row", None) is not None else []) + list(
        getattr(eq_x, "story_rows", []) or []
    )
    if all_rows:
        peak_row = max(all_rows, key=lambda r: float(getattr(r, "force_kN", 0.0) or 0.0))
        peak_lbl = f"**{peak_row.story_name}** ({float(peak_row.force_kN):.1f} kN ≈ {float(peak_row.force_kN) / 10.0:.1f} tấn lực)"
    else:
        peak_lbl = "tầng trên cùng"

    fb_max = max(fb_x, fb_y)
    force_text = (
        f"Tầng chịu lực xô ngang mạnh nhất là {peak_lbl}. "
        f"Tổng lực xô ngang dồn xuống chân cột tầng 1 (lực cắt đáy) là **{fb_max:,.1f} kN** "
        f"(tương đương khoảng **{fb_max / 10.0:,.1f} tấn lực** đẩy ngang vào chân nhà, bằng **{ratio_pct:.2f}%** tổng trọng lượng nhà)."
    )
    return {
        "zone_code": zone_code,
        "zone_text": zone_text,
        "force_text": force_text,
    }


def render_seismic_charts_reading_guide(eq_x: Any, eq_y: Any) -> None:
    """Hiển thị dòng đọc hộ nhanh & hộp hướng dẫn chi tiết cách đọc 2 biểu đồ Động đất cho người bình thường."""
    live = build_seismic_live_chart_summary(eq_x, eq_y)
    st.info(
        f"🔎 **Đọc nhanh 2 biểu đồ của ngôi nhà này:**\n"
        f"- **Biểu đồ trái (Phổ phản ứng):** Chấm cam nằm ở {live['zone_text']}\n"
        f"- **Biểu đồ phải (Lực theo tầng):** {live['force_text']}"
    )

    with st.expander("📘 Cách đọc 2 biểu đồ Động đất (giải thích dễ hiểu cho người không chuyên)", expanded=False):
        st.markdown(
            rf"""
#### 1. Cách đọc Biểu đồ Trái — Phổ phản ứng $S(T)$ *(“Mức độ rung lắc lớn nhất nhà phải chịu”)*
Hãy tưởng tượng ngôi nhà như **một cây thước cắm thẳng xuống đất**, khi đất rung thì đầu thước lắc qua lại:
* **Trục ngang — Chu kỳ dao động $T$ (giây):** Thời gian để ngôi nhà lắc hết **1 nhịp qua rồi lại**.
  * $T$ **nhỏ** (0.1–0.3 giây): nhà thấp, cứng, lắc nhanh và gắt.
  * $T$ **lớn** (0.6–1.5 giây): nhà cao, mềm hơn, lắc chậm và rộng.
* **Trục dọc — Gia tốc phổ $S(T)/g$:** Hiểu nôm na là **độ giật ngang** tính theo tỷ lệ trọng lượng nhà. Ví dụ $S_d = 0.08g$ nghĩa là lực xô ngang tương đương khoảng **8% sức nặng** của ngôi nhà.
* **Ý nghĩa 2 đường và 1 chấm tròn cam:**
  * **Đường nét đứt màu xám — Phổ đàn hồi $S_e(T)$:** Mức lực rất lớn nếu ngôi nhà **cứng giòn hoàn toàn**, không hề có độ dẻo để giảm chấn.
  * **Đường liền màu xanh dương — Phổ thiết kế $S_d(T)$:** Mức lực **thực tế dùng để tính thép**, đã được giảm đi nhờ chia cho hệ số dẻo $q = {eq_x.q_factor:.2f}$ (cốt thép dẻo và các khớp khung giúp hấp thụ bớt năng lượng rung chấn).
  * **Chấm tròn màu cam ($T_1 = {eq_x.T1_used_s:.3f}\\text{{ s}}$):** Chính là **vị trí ngôi nhà của bạn** trên biểu đồ.
* **3 vùng trên biểu đồ cần nhìn nhanh:**
  1. **Vùng 1 ($0 \to T_B = {eq_x.TB:.2f}\\text{{ s}}$):** Vùng nhà rất cứng (lực tăng nhanh theo chiều cao).
  2. **Vùng 2 — Vùng tô màu ($T_B = {eq_x.TB:.2f}\\text{{ s}} \to T_C = {eq_x.TC:.2f}\\text{{ s}}$):** **Vùng đỉnh cộng hưởng mạnh nhất** — đa số nhà phố 2–6 tầng nằm ở vùng này, chịu gia tốc thiết kế lớn nhất.
  3. **Vùng 3 ($T > T_C = {eq_x.TC:.2f}\\text{{ s}}$):** Đường cong đi xuống — nhà cao mềm hơn nên tránh bớt đỉnh cộng hưởng, lực giật giảm dần.

---

#### 2. Cách đọc Biểu đồ Phải — Phân bố Lực ngang & Lực cắt tầng *(“Tầng nào bị đẩy mạnh nhất & chân nhà gánh bao nhiêu?”)*
Hãy tưởng tượng ngôi nhà như **một thân cây bị rung mạnh từ gốc**:
* **Các thanh ngang màu xanh dương ($F_{{iX}}$) và màu tím ($F_{{iY}}$):** Lực xô ngang tác dụng **riêng vào từng mặt sàn tầng** (đơn vị kN; **chia cho 10 là ra tấn lực**, ví dụ $50\\text{{ kN}} \\approx 5\\text{{ tấn}}$).
  * **Tại sao tầng càng lên cao thanh lực càng dài?** Giống như khi vẩy cây roi hoặc rung gốc cây, **ngọn cây (tầng mái/tầng trên) văng mạnh nhất** nên chịu lực quán tính lớn nhất dù khối lượng sàn tương đương các tầng dưới.
  * Thanh xanh ($X$ — đẩy ngang mặt hông) và thanh tím ($Y$ — đẩy dọc mặt tiền) dài gần nhau nếu hai phương có chu kỳ sơ bộ tương đương.
* **Đường gấp khúc màu cam có chấm tròn — Lực cắt tầng $V_{{iX}}$:** Là **tổng lực xô ngang cộng dồn từ mái xuống đến tầng đang xét**.
  * Tầng trên cùng chỉ gánh riêng lực của nó.
  * Càng xuống thấp, đường cam càng **phình to ra bên phải** vì cột tầng dưới phải gánh lực đẩy của tất cả các tầng phía trên cộng lại.
  * Điểm lớn nhất ở dưới cùng chính là **Lực cắt đáy $F_b = {eq_x.base_shear_Fb_kN:,.1f}\\text{{ kN}}$** ($\approx {eq_x.base_shear_Fb_kN / 10.0:,.1f}\\text{{ tấn lực}}$) — toàn bộ lực ngang mà chân cột Tầng 1 và hệ móng phải giữ lại để nhà không trượt/lật.
"""
        )


def render_seismic_plain_language_glossary(info: ProjectInfo, eq: Any, eq_x: Any, eq_y: Any) -> None:
    """Hiển thị từ điển giải thích toàn bộ thông số Động đất bằng ngôn ngữ dễ hiểu cho người không chuyên."""
    with st.expander(
        "🧭 Giải thích TẤT CẢ thông số Động đất (dễ hiểu cho người không chuyên — tự khớp số liệu nhà bạn)",
        expanded=False,
    ):
        st.markdown(
            "Bảng dưới đây dịch toàn bộ ký hiệu kỹ thuật trong **TCVN 9386:2012** sang ngôn ngữ đời thường "
            "để chủ nhà và kỹ sư đều nắm rõ **mỗi con số nghĩa là gì** và **khi thay đổi sẽ tác động ra sao**."
        )

        st.markdown("##### 1. Các thông số ĐẦU VÀO (bạn chọn / điều chỉnh)")
        in_rows = [
            {
                "Thông số & Ký hiệu": "Gia tốc nền tham chiếu (a_gR)",
                "Hiểu nôm na (đời thường)": "Độ rung mạnh hay yếu của khu vực xây nhà (tra theo quận/huyện trên bản đồ động đất VN). Đơn vị g (1g = gia tốc rơi tự do 9.81 m/s²).",
                "Giá trị nhà bạn": f"{eq_x.agR_g:.4f} g ({eq_x.region_key})",
                "Tăng/giảm ảnh hưởng gì?": "Số càng lớn → vùng động đất càng mạnh → lực đẩy ngang tăng tỷ lệ thuận.",
            },
            {
                "Thông số & Ký hiệu": "Cấp tầm quan trọng (γ_I)",
                "Hiểu nôm na (đời thường)": "Hệ số ưu tiên an toàn theo mức độ quan trọng của công trình. Nhà ở dân dụng bình thường lấy 1.00; trường học/bệnh viện/nơi đông người lấy 1.20–1.40.",
                "Giá trị nhà bạn": f"{eq_x.gamma_I:.2f} (Cấp {eq.importance_class_eq})",
                "Tăng/giảm ảnh hưởng gì?": "Tăng γ_I sẽ nhân thẳng vào độ rung thiết kế (a_g = γ_I × a_gR).",
            },
            {
                "Thông số & Ký hiệu": "Loại nền đất (A → E) & S, T_B, T_C, T_D",
                "Hiểu nôm na (đời thường)": "Độ cứng hay mềm của lớp đất dưới móng. Loại A là nền đá cứng nhất; Loại C là đất trung bình; Loại D/E là đất yếu, bùn sét mềm (như bát thạch rung mạnh hơn bàn đá).",
                "Giá trị nhà bạn": f"Loại {eq_x.ground_type} (S={eq_x.S:.2f}, T_C={eq_x.TC:.2f}s)",
                "Tăng/giảm ảnh hưởng gì?": "Đất càng yếu (C → D/E) → hệ số khuếch đại S tăng & vùng cộng hưởng T_C rộng ra → lực động đất tăng mạnh.",
            },
            {
                "Thông số & Ký hiệu": "Cấp dẻo (DCL / DCM) & Hệ số ứng xử (q)",
                "Hiểu nôm na (đời thường)": "Khả năng \"uốn dẻo mà không gãy đột ngột\" của khung bê tông cốt thép. DCL (q=1.5): cấu tạo bình thường, ít dẻo; DCM (q=3.0–3.9): bố trí cốt đai kỹ để khung dẻo hơn, chịu rung tốt hơn.",
                "Giá trị nhà bạn": f"{eq_x.ductility_class} (q = {eq_x.q_factor:.2f})",
                "Tăng/giảm ảnh hưởng gì?": "q càng lớn → lực động đất tính toán càng GIẢM (chia cho q), nhưng đổi lại Bước 4 đòi hỏi cốt đai dày và cột phải khỏe hơn dầm.",
            },
            {
                "Thông số & Ký hiệu": "Hệ số tổ hợp hoạt tải (ψ₂) & Hệ số tầng (φ)",
                "Hiểu nôm na (đời thường)": "Khi động đất bất ngờ xảy ra, không phải lúc nào toàn bộ đồ đạc/người đều chất kín 100% mọi tầng. Hai hệ số này nhân lại (ψ_Ei = φ × ψ₂) để lấy tỷ lệ hoạt tải thực tế đang có mặt trên sàn.",
                "Giá trị nhà bạn": f"ψ₂ = {float(eq.psi_2):.2f}, φ = {float(getattr(eq, 'phi_eq', 0.8)):.2f}",
                "Tăng/giảm ảnh hưởng gì?": "Tăng ψ₂ hoặc φ → khối lượng nhà tham gia rung nặng hơn → lực động đất tăng nhẹ.",
            },
            {
                "Thông số & Ký hiệu": "Giới hạn lệch tầng (d_r·ν/h) & Hệ số ν",
                "Hiểu nôm na (đời thường)": "Mức nghiêng tối đa cho phép giữa 2 tầng liên tiếp để tường gạch không bị nứt xé toạc khi rung chấn. Nhà phố xây tường gạch chọn 0.005·h (tầng cao 3.4m chỉ cho lệch tối đa 17 mm); ν = 0.50 là hệ số quy đổi về trận động đất hay gặp hơn.",
                "Giá trị nhà bạn": f"{float(eq.drift_limit_ratio):.4f}·h (ν = {float(eq.drift_nu):.2f})",
                "Tăng/giảm ảnh hưởng gì?": "Giảm giới hạn lệch tầng → yêu cầu khung cột phải cứng/to hơn khi kiểm tra ở Bước 3.",
            },
        ]
        st.dataframe(pd.DataFrame(in_rows), width="stretch", hide_index=True)

        st.markdown("##### 2. 4 ô chỉ số KẾT QUẢ chính (phía trên biểu đồ)")
        kpi_rows = [
            {
                "Ô chỉ số (KPI)": "Gia tốc thiết kế a_g·S",
                "Hiểu nôm na (đời thường)": "Độ rung thực tế tại mặt đất nơi đặt móng (đã tính cả vùng động đất, cấp nhà và độ khuếch đại của nền đất yếu). Dùng để phân loại động đất rất yếu / yếu / mạnh.",
                "Giá trị nhà bạn": f"{eq_x.ag_g * eq_x.S:.4f} g",
                "Ngưỡng dễ nhớ": "≤ 0.04g: rất yếu (không bắt buộc); 0.04–0.08g: yếu (dùng DCL); > 0.08g: trung bình/mạnh (dùng DCM).",
            },
            {
                "Ô chỉ số (KPI)": "Chu kỳ sơ bộ T₁ & Gia tốc phổ S_d(T₁)",
                "Hiểu nôm na (đời thường)": "T₁ là thời gian nhà lắc 1 nhịp qua–lại (giây). S_d(T₁) là mức gia tốc ngang cuối cùng tác dụng lên ngôi nhà sau khi đã tính nền đất và độ dẻo q.",
                "Giá trị nhà bạn": f"T₁ = {eq_x.T1_used_s:.3f} s | S_d = {eq_x.Sd_T1_g:.4f} g",
                "Ngưỡng dễ nhớ": "Nhà phố 3–5 tầng thường có T₁ ≈ 0.30–0.60 giây.",
            },
            {
                "Ô chỉ số (KPI)": "Khối lượng hữu hiệu W / m",
                "Hiểu nôm na (đời thường)": "Tổng sức nặng của cả ngôi nhà tham gia lắc khi động đất (100% tĩnh tải bê tông + tường + hoàn thiện + một phần hoạt tải). Nhà càng nặng thì quán tính xô ngang càng lớn.",
                "Giá trị nhà bạn": f"{eq_x.total_weight_kN:,.1f} kN ({eq_x.total_mass_t:,.1f} tấn)",
                "Ngưỡng dễ nhớ": "10 kN ≈ 1 tấn trọng lượng.",
            },
            {
                "Ô chỉ số (KPI)": "Lực cắt đáy F_bX / F_bY (% W & λ)",
                "Hiểu nôm na (đời thường)": "Tổng lực đẩy ngang của trận động đất dồn xuống chân cột Tầng 1. %W cho biết lực đẩy ngang bằng bao nhiêu phần trăm sức nặng ngôi nhà; λ (0.85 hoặc 1.0) là hệ số điều chỉnh hiệu ứng tầng nhà cao.",
                "Giá trị nhà bạn": f"{eq_x.base_shear_Fb_kN:,.1f} kN ({eq_x.base_shear_ratio_pct:.2f}% W, λ={eq_x.lambda_factor:.2f})",
                "Ngưỡng dễ nhớ": f"Tương đương khoảng {eq_x.base_shear_Fb_kN / 10.0:,.1f} tấn lực đẩy ngang vào chân nhà.",
            },
        ]
        st.dataframe(pd.DataFrame(kpi_rows), width="stretch", hide_index=True)

        st.markdown("##### 3. Các cột trong Bảng phân bố lực ngang từng tầng (phía dưới)")
        tbl_rows = [
            {"Cột trong bảng": "G_k (kN) & Q_k (kN)", "Ý nghĩa dễ hiểu": "Tổng tĩnh tải (bê tông, tường, lát nền) và tổng hoạt tải (người, đồ đạc) tiêu chuẩn gom về tầng đó."},
            {"Cột trong bảng": "ψ_Ei", "Ý nghĩa dễ hiểu": "Tỷ lệ hoạt tải được cộng vào khối lượng động đất ở tầng đó (= φ × ψ₂; riêng tầng mái thường bằng 0 hoặc theo mái sử dụng)."},
            {"Cột trong bảng": "W_i (kN) & m_i (tấn)", "Ý nghĩa dễ hiểu": "Trọng lượng (kN) và khối lượng (tấn) của tầng đó tham gia rung lắc khi động đất (W_i = G_k + ψ_Ei·Q_k)."},
            {"Cột trong bảng": "F_iX / F_iY (kN)", "Ý nghĩa dễ hiểu": "Lực đẩy ngang đặt trực tiếp vào mặt sàn tầng đó theo phương X (hông nhà) và phương Y (mặt tiền)."},
            {"Cột trong bảng": "V_iX (kN)", "Ý nghĩa dễ hiểu": "Lực cắt tích lũy trong cột tầng đó = tổng tất cả lực F_i từ mái cộng dồn xuống đến tầng đang xét."},
            {"Cột trong bảng": "M_z,xoắn X/Y (kNm)", "Ý nghĩa dễ hiểu": "Mô-men vặn xoắn dự phòng khi nhà bị đặt đồ lệch tâm hoặc cầu thang/vách cứng nằm lệch một bên (TCVN quy định lệch tâm ngẫu nhiên 5% bề rộng nhà)."},
        ]
        st.dataframe(pd.DataFrame(tbl_rows), width="stretch", hide_index=True)
