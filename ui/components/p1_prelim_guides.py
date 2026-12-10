"""
ui/components/p1_prelim_guides.py
Thanh tiêu đề gọn (không còn dòng mô tả thừa) kèm nút '📖 Hướng dẫn sơ bộ TCVN'
nằm cùng hàng với badge '🤖 TỰ TÍNH + ✍️ CHỌN' cho các tab Cột, Dầm, Sàn và Cầu thang.
"""

from __future__ import annotations

import streamlit as st


def render_prelim_tcvn_guide_table(kind: str) -> None:
    """Hiển thị bảng hướng dẫn chọn sơ bộ kích thước CÓ TRÍCH LỤC CHI TIẾT ĐIỀU/BẢNG TCVN cho Cột / Dầm / Sàn."""
    if kind == "col":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Kích thước Cột (Kèm Trích lục Quy định TCVN)

| Hạng mục | Công thức / Giá trị khuyến nghị | Trích lục Quy định TCVN (Điều / Bảng / Ngưỡng) |
| :--- | :--- | :--- |
| **Diện tích tiết diện sơ bộ $A_c$** | $A_c \ge \dfrac{k \cdot N}{R_b}$, với $N \approx n \cdot q_s \cdot S_{\text{tải}}$ ($q_s \approx 12\text{–}15\text{ kN/m}^2$/tầng nhà phố). | **TCVN 5574:2018 — Bảng 6 & Mục 8.1.2:** Cường độ nén tính toán ở TTGH1: `B20` ($R_b=11.5\text{ MPa}$), `B25` ($14.5\text{ MPa}$), `B30` ($17.0\text{ MPa}$). Cột đổ đứng cao $>1.5\text{ m}$ xét thêm hệ số $\gamma_{b3}=0.85$ (Mục 6.1.3.3). |
| **Hệ số kể đến uốn & lệch tâm $k$** | Cột giữa: $k = 1.15\text{–}1.20$; Cột biên: $k = 1.25\text{–}1.35$; Cột góc hoặc khung DCM: $k = 1.40\text{–}1.65$. | **TCVN 5574:2018 — Mục 8.1.2.2.2:** Mọi cột chịu nén đều phải kể đến độ lệch tâm ngẫu nhiên tối thiểu **$e_a \ge \max(L/600,\,h/30,\,10\text{ mm})$** và hệ số uốn dọc $\eta = 1/(1 - N/N_{cr})$. |
| **Kích thước tối thiểu ($b \times h$)** | Nhà phố thông thường: $b \ge 200\text{ mm}$ ($200\times 200$, $200\times 300$, $200\times 350$, $250\times 350\text{ mm}$). Kháng chấn DCM: $b_{\min} \ge 250\text{ mm}$. | **TCVN 9386:2012 — Mục 5.4.1.2.2 (Cấp dẻo DCM):** Cạnh nhỏ nhất của tiết diện cột kháng chấn chính phải **$\ge 250\text{ mm}$** (với kết cấu không kháng chấn, TCVN 5574 khuyến nghị $b \ge 200\text{ mm}$ để đảm bảo khoảng hở cốt thép và đầm bê tông). |
| **Giới hạn lực nén quy đổi $\nu_d$** | Khuyến nghị $\nu_d = \dfrac{N}{R_b A_c} \le 0.65$ để tránh phá hoại giòn bê tông vùng nén và đảm bảo độ cứng ngang khung. | **TCVN 9386:2012 — Mục 5.4.3.2.1:** Lực dọc quy đổi trong cột kháng chấn chính không được vượt quá **$\nu_d \le 0.65$** đối với cấp dẻo trung bình (**DCM**) và **$\nu_d \le 0.55$** đối với cấp dẻo cao (**DCH**). |
| **Tỷ lệ cạnh & Hàm lượng thép dọc** | Giữ tỷ lệ $h/b \le 3$ (tối đa $\le 4$); khi giảm tiết diện cột lên tầng trên, mỗi bước giảm $\le 50\text{–}100\text{ mm}$ và giữ liên tục trục thép. | **TCVN 9386:2012 — Mục 5.1.2 & 5.4.3.2.2:** Cấu kiện có **$h/b \le 4$** được xem là cột ($h/b > 4$ tính theo vách). Hàm lượng thép dọc cột DCM: **$1.0\% \le \rho \le 4.0\%$** (TCVN 5574 Điều 10.3.2 quy định $\mu_{\min} = 0.10\%\text{–}0.25\%$ mỗi phía theo độ mảnh). |
"""
        )
    elif kind == "beam":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Kích thước Dầm & Đà kiềng (Kèm Trích lục Quy định TCVN)

| Hạng mục | Công thức / Giá trị khuyến nghị | Trích lục Quy định TCVN (Điều / Bảng / Ngưỡng) |
| :--- | :--- | :--- |
| **Chiều cao dầm chính khung ($h_{dc}$)** | $h_{dc} = \left(\dfrac{1}{8} \div \dfrac{1}{12}\right) L$ (nhịp $3.5\text{–}5.5\text{ m}$ thường chọn $h = 300\text{–}500\text{ mm}$, bội số $50\text{ mm}$). | **TCVN 5574:2018 — Mục 8.1.2.3 & Phụ lục M (Bảng M.1):** Chiều cao dầm phải đủ để vùng nén thỏa **$\xi \le \xi_R$** ($\alpha_m \le \alpha_R$, phá hoại dẻo) và độ võng đứng tiêu chuẩn không vượt **$[f] = L/200$** (với nhịp $L \le 6\text{ m}$). |
| **Chiều cao dầm phụ / dầm dọc ($h_{dp}$)** | $h_{dp} = \left(\dfrac{1}{12} \div \dfrac{1}{16}\right) L$ (thường chọn $250\text{–}350\text{ mm}$ và $h_{dp} \le h_{dc}$ để thép dầm phụ gác gọn lên thép dầm chính). | **TCVN 5574:2018 — Điều 10.3.2 & TCVN 2737:2023 Phụ lục G:** Giữ $h_{dp} \le h_{dc}$ đảm bảo neo cốt thép dọc tại nút giao và tránh cản trở lớp thép mô-men âm của dầm chính; võng giới hạn $L/200$ (có tường ngăn nhạy nứt nên giữ $\le L/250$). |
| **Chiều cao dầm công xôn / ban công ($h_{cx}$)** | $h_{cx} \ge \left(\dfrac{1}{5} \div \dfrac{1}{6}\right) L_{cx}$ để kiểm soát độ võng đầu mút công xôn. | **TCVN 2737:2023 — Phụ lục G (Ghi chú độ võng công xôn):** Độ võng giới hạn của dầm/sàn công xôn được quy đổi theo nhịp tính toán bằng **2 lần chiều dài vươn ($L = 2 L_{cx}$)**, đòi hỏi độ cứng $E_b I$ lớn gấp nhiều lần dầm 2 gối. |
| **Bề rộng dầm ($b$)** | $b = (0.3 \div 0.5)\,h$; dầm chính tối thiểu $b \ge 200\text{ mm}$ (khớp tường 200 mm), dầm phụ tối thiểu $b \ge 150\text{ mm}$. | **TCVN 5574:2018 — Điều 10.3.1 (Bảng 19) & Điều 10.3.2:** Lớp bê tông bảo vệ cốt thép dầm trong nhà tối thiểu **$c_0 \ge 20\text{ mm}$** (và $\ge d$); khoảng hở thông thủy giữa các thanh thép dọc lớp dưới **$\ge \max(25\text{ mm},\,d)$**, lớp trên **$\ge \max(30\text{ mm},\,1.5d)$**. |
| **Điều kiện võng / nứt TTGH2** | Dầm đỡ tường nặng hoặc nhịp $L > 5.0\text{ m}$: ưu tiên tăng chiều cao $h$ thêm $50\text{ mm}$ (tăng $I = bh^3/12$ theo bậc 3) thay vì mở rộng $b$. | **TCVN 5574:2018 — Mục 8.2.2 (Bảng 18):** Bề rộng khe nứt giới hạn cho kết cấu BTCT trong nhà không xâm thực là **$a_{crc,u} = 0.30\text{ mm}$** (tác dụng dài hạn) và **$0.40\text{ mm}$** (tác dụng ngắn hạn). |
| **Đà kiềng (Cốt ±0.000 m / chân Tầng 1)** | $h_{ĐK} = \left(\dfrac{1}{10} \div \dfrac{1}{14}\right) L$, bề rộng $b_{ĐK} \ge 200\text{ mm}$ (khớp bề dày tường tầng 1); nhà phố 2–5 tầng thường chọn **$200\times 300$, $200\times 350$, $200\times 400$** hoặc **$250\times 450\text{ mm}$** (khi gánh tường lớn hoặc chống lún lệch). | **TCVN 5574:2018 — Điều 10.3.1 (Bảng 19) & TCVN 9362:2012:** Đà kiềng tiếp xúc nền đất phải có **bê tông lót dày 100 mm** (lớp bảo vệ cốt thép $c_0 \ge 30\text{–}40\text{ mm}$); cos đỉnh mặc định đặt tại **±0.000 m** (bằng cos chân Tầng 1, có thể hạ cos theo kết cấu sàn nền). |
"""
        )
    elif kind == "slab":
        st.markdown(
            r"""
#### 📖 Hướng dẫn Chọn sơ bộ Bề dày Sàn (Kèm Trích lục Quy định TCVN)

| Loại ô sàn | Công thức / Giá trị khuyến nghị | Trích lục Quy định TCVN (Điều / Bảng / Ngưỡng) |
| :--- | :--- | :--- |
| **Sàn làm việc 2 phương ($L_2 / L_1 \le 2$)** | $h_s = \left(\dfrac{1}{40} \div \dfrac{1}{45}\right) L_1$ ($L_1$: cạnh ngắn; nhà phố phổ biến $100\text{–}130\text{ mm}$). | **TCVN 5574:2018 — Mục 8.2.3 & Phụ lục M:** Khi $L_2/L_1 \le 2$, bản sàn truyền tải ra cả 4 cạnh dầm biên; độ võng tính theo độ cứng hiệu dụng sau nứt $D_{\text{eff}}$ phải thỏa **$f \le L_1/200$** (với $L_1 \le 6\text{ m}$). |
| **Sàn làm việc 1 phương ($L_2 / L_1 > 2$)** | $h_s = \left(\dfrac{1}{30} \div \dfrac{1}{35}\right) L_1$ (nhà phố thường $110\text{–}150\text{ mm}$). | **TCVN 5574:2018 — Phụ lục M (Bảng M.1):** Bản dầm 1 phương chỉ chịu uốn chính theo cạnh ngắn $L_1$, cần chiều dày lớn hơn bản 2 phương để khống chế độ võng **$f \le L_1/200$** và khe nứt $a_{crc} \le 0.30\text{ mm}$. |
| **Sàn công xôn / Ban công** | $h_{bc} = \left(\dfrac{1}{10} \div \dfrac{1}{12}\right) L_{cx}$, tối thiểu $100\text{–}120\text{ mm}$ (vươn $> 1.2\text{ m}$ tăng $120\text{–}140\text{ mm}$). | **TCVN 2737:2023 — Phụ lục G & TCVN 5574:2018:** Kiểm tra võng đầu mút theo nhịp quy đổi **$L = 2L_{cx}$**; sàn ban công ngoài trời/ẩm ướt yêu cầu lớp bê tông bảo vệ cốt thép chịu kéo lớp trên **$c_0 \ge 20\text{–}25\text{ mm}$** (Bảng 19). |
| **Bề dày tối thiểu & Cấu tạo thép** | Nhà phố khuyến nghị $h_s \ge 100\text{–}120\text{ mm}$ để đặt đủ 2 lớp thép, cách âm và chống thấm tốt. | **TCVN 5574:2018 — Điều 10.3.1 (Bảng 19) & 10.3.2:** Lớp bảo vệ bản sàn trong nhà **$c_0 \ge 15\text{ mm}$** (khi $h_s \le 100\text{ mm}$) hoặc **$\ge 20\text{ mm}$** (khi $h_s > 100\text{ mm}$); khoảng cách thanh thép chịu lực tối đa **$s_{\max} \le 200\text{ mm}$** (với $h_s \le 150\text{ mm}$). |
| **Sàn Tầng 1 (Cốt ±0.000)** | Sàn BTCT chịu lực trên đà kiềng chọn $100\text{–}120\text{ mm}$; sàn nền cấu tạo trên nền đầm chặt chọn $80\text{–}100\text{ mm}$. | **TCVN 5574:2018 & TCVN 9362:2012:** Nền đất dưới sàn tầng trệt phải đầm chặt đạt hệ số đầm chặt **$K \ge 0.95$**, có lớp bê tông lót B7.5–B10 dày $100\text{ mm}$ chống mất nước xi măng và lún cục bộ. |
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
            "beam": "📖 Hướng dẫn sơ bộ Dầm & Đà kiềng (TCVN)",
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
                    width="stretch", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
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
