"""
ui/components/p1_prelim_guides.py
Thanh tiêu đề gọn (không còn dòng mô tả thừa) kèm nút '📖 Hướng dẫn sơ bộ TCVN'
nằm cùng hàng với badge '🤖 TỰ TÍNH + ✍️ CHỌN' cho các tab Cột, Dầm, Sàn và Cầu thang.
"""

from __future__ import annotations

import streamlit as st


def render_prelim_tcvn_guide_table(kind: str) -> None:
    """Hiển thị bảng hướng dẫn chọn sơ bộ kích thước theo đúng tiêu chuẩn TCVN cho Cột / Dầm / Sàn."""
    if kind == "col":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Kích thước Cột theo TCVN

| Hạng mục | Công thức / Giá trị khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Diện tích tiết diện sơ bộ $A_c$** | $A_c \ge \dfrac{k \cdot N}{R_b}$, với $N \approx n \cdot q_s \cdot S_{\text{tải}}$ ($q_s \approx 12\text{–}15\text{ kN/m}^2$/tầng nhà phố) và $R_b$ là cường độ chịu nén tính toán của bê tông (B20: $11.5$; B25: $14.5$; B30: $17.0$ MPa). | **TCVN 5574:2018** *(Thiết kế kết cấu bê tông và bê tông cốt thép)* |
| **Hệ số kể đến uốn & lệch tâm $k$** | Cột giữa: $k = 1.15\text{–}1.20$; Cột biên: $k = 1.25\text{–}1.35$; Cột góc hoặc khung kháng chấn DCM: $k = 1.40\text{–}1.65$. | **TCVN 5574:2018** & **TCVN 9386:2012** |
| **Kích thước tối thiểu ($b \times h$)** | Nhà phố thông thường: $b \ge 200\text{ mm}$ (phổ biến $200\times 200$, $200\times 300$, $200\times 350$, $250\times 350\text{ mm}$). Nếu xét kháng chấn cấp dẻo trung bình (DCM): $b_{\min} \ge 250\text{ mm}$. | **TCVN 5574:2018** & **TCVN 9386:2012** *(Thiết kế công trình chịu động đất)* |
| **Giới hạn lực nén quy đổi $\nu$** | Khuyến nghị $\nu = \dfrac{N}{R_b A_c} \le 0.65$ để tránh phá hoại giòn bê tông vùng nén và đảm bảo độ cứng ngang khung. | **TCVN 9386:2012** |
| **Giảm tiết diện theo tầng & tỷ lệ cạnh** | Nên giữ tỷ lệ $h/b \le 3$; khi giật cấp giảm tiết diện cột lên tầng trên, mỗi bước giảm không quá $50\text{–}100\text{ mm}$ và đảm bảo liên tục trục thép dọc. | **TCVN 5574:2018** |
"""
        )
    elif kind == "beam":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Kích thước Dầm theo TCVN

| Hạng mục | Công thức / Giá trị khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Chiều cao dầm chính khung ($h_{dc}$)** | $h_{dc} = \left(\dfrac{1}{8} \div \dfrac{1}{12}\right) L$ (nhịp nhà phố $3.5\text{–}5.5\text{ m}$ thường chọn $h = 300\text{–}500\text{ mm}$, làm tròn bội $50\text{ mm}$). | **TCVN 5574:2018** *(Thiết kế kết cấu bê tông và bê tông cốt thép)* |
| **Chiều cao dầm phụ / dầm dọc ($h_{dp}$)** | $h_{dp} = \left(\dfrac{1}{12} \div \dfrac{1}{16}\right) L$ (thường chọn $250\text{–}350\text{ mm}$ và $h_{dp} \le h_{dc}$ để dễ đặt thép gối). | **TCVN 5574:2018** |
| **Chiều cao dầm công xôn / ban công ($h_{cx}$)** | $h_{cx} \ge \left(\dfrac{1}{5} \div \dfrac{1}{6}\right) L_{cx}$ để kiểm soát độ võng đầu mút công xôn. | **TCVN 5574:2018** & **TCVN 2737:2023** |
| **Bề rộng dầm ($b$)** | $b = (0.3 \div 0.5)\,h$; dầm chính tối thiểu $b \ge 200\text{ mm}$ (khớp tường xây 200 mm & đủ khoảng hở cốt thép dọc), dầm phụ tối thiểu $b \ge 150\text{ mm}$. | **TCVN 5574:2018** |
| **Điều kiện võng / nứt TTGH2** | Nếu dầm đỡ tường xây nặng hoặc nhịp lớn ($L > 5.0\text{ m}$), ưu tiên tăng chiều cao $h$ thêm $50\text{ mm}$ thay vì tăng $b$ để tăng mạnh mô-men quán tính $I = bh^3/12$. | **TCVN 5574:2018** *(TTGH2 — Võng & bề rộng khe nứt)* |
"""
        )
    elif kind == "slab":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Bề dày Sàn theo TCVN

| Loại ô sàn | Công thức / Giá trị khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Sàn làm việc 2 phương ($L_2 / L_1 \le 2$)** | $h_s = \left(\dfrac{1}{40} \div \dfrac{1}{45}\right) L_1$ (với $L_1$ là cạnh ngắn; nhà phố phổ biến $100\text{–}130\text{ mm}$). | **TCVN 5574:2018** *(Thiết kế kết cấu bê tông và bê tông cốt thép)* |
| **Sàn làm việc 1 phương ($L_2 / L_1 > 2$)** | $h_s = \left(\dfrac{1}{30} \div \dfrac{1}{35}\right) L_1$ (nhà phố thường $110\text{–}150\text{ mm}$). | **TCVN 5574:2018** |
| **Sàn công xôn / Ban công** | $h_{bc} = \left(\dfrac{1}{10} \div \dfrac{1}{12}\right) L_{cx}$, tối thiểu $100\text{–}120\text{ mm}$ (lưu ý vươn $> 1.2\text{ m}$ nên tăng lên $120\text{–}140\text{ mm}$). | **TCVN 5574:2018** & **TCVN 2737:2023** |
| **Bề dày tối thiểu theo cấu tạo** | TCVN quy định sàn dân dụng $h_s \ge 80\text{ mm}$, sàn mái $\ge 60\text{ mm}$. Thực tế nhà phố khuyến nghị $h_s \ge 100\text{–}120\text{ mm}$ để đảm bảo cách âm, chống thấm, đặt 2 lớp thép có lớp bê tông bảo vệ $a_0 \ge 15\text{–}20\text{ mm}$. | **TCVN 5574:2018** *(Điều 10.3 — Lớp bê tông bảo vệ & cấu tạo bản)* |
| **Sàn Tầng 1 (Cốt ±0.000)** | Sàn BTCT chịu lực trên đà kiềng chọn $100\text{–}120\text{ mm}$; sàn nền cấu tạo trên nền đầm chặt tối thiểu $80\text{–}100\text{ mm}$. | **TCVN 5574:2018** & **TCVN 9362:2012** |
"""
        )


def render_subtab_header_with_guide(
    title: str,
    guide_kind: str,
    ver: int,
) -> None:
    """
    Vẽ hộp tiêu đề sạch (đã bỏ dòng mô tả 'Gộp chung bố trí...')
    với badge '🤖 TỰ TÍNH + ✍️ CHỌN' nằm CÙNG HÀNG với nút '📖 Hướng dẫn sơ bộ TCVN'.
    """
    with st.container(border=True):
        st.markdown(
            f'<div style="font-size: 1.02rem; font-weight: 750; color: var(--nhapho-text, inherit); '
            f'border-left: 4px solid var(--nhapho-accent, #16a34a); padding-left: 10px; margin-bottom: 8px;">'
            f'{title}</div>',
            unsafe_allow_html=True,
        )

        guide_labels = {
            "col": "📖 Hướng dẫn sơ bộ Cột (TCVN)",
            "beam": "📖 Hướng dẫn sơ bộ Dầm (TCVN)",
            "slab": "📖 Hướng dẫn sơ bộ Sàn (TCVN)",
        }

        if guide_kind in guide_labels:
            c_badge, c_guide = st.columns([1.0, 1.35], gap="small")
            with c_badge:
                st.markdown(
                    '<div style="padding-top: 4px;">'
                    '<span class="nhapho-pill nhapho-pill-check">🤖 TỰ TÍNH + ✍️ CHỌN</span>'
                    '</div>',
                    unsafe_allow_html=True,
                )
            with c_guide:
                _pop = getattr(st, "popover", None)
                if _pop is not None:
                    with _pop(guide_labels[guide_kind], width="stretch"):
                        render_prelim_tcvn_guide_table(guide_kind)
                elif st.button(
                    guide_labels[guide_kind],
                    key=f"btn_tcvn_guide_{guide_kind}_{ver}",
                    width="stretch",
                ):
                    st.session_state[f"open_tcvn_guide_{guide_kind}_{ver}"] = not st.session_state.get(
                        f"open_tcvn_guide_{guide_kind}_{ver}", False
                    )

            if getattr(st, "popover", None) is None and st.session_state.get(f"open_tcvn_guide_{guide_kind}_{ver}", False):
                render_prelim_tcvn_guide_table(guide_kind)
        else:
            st.markdown(
                '<span class="nhapho-pill nhapho-pill-check">🤖 TỰ TÍNH + ✍️ CHỌN</span>',
                unsafe_allow_html=True,
            )
