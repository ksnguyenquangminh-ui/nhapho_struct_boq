"""Bộ Hướng dẫn lựa chọn thông số Thiết kế Nhà Thép (Khung Zamil & Nhà phố Khung thép) theo TCVN 5575:2024 & TCVN 2737:2023."""

from __future__ import annotations

import streamlit as st


def render_zamil_tcvn_guide(section: str) -> None:
    """Hiển thị hướng dẫn lựa chọn thông số Khung Zamil theo TCVN (thu gọn mặc định)."""
    if section == "geometry":
        with st.expander("📖 Hướng dẫn chọn Hình học, Tiết diện vát & Mác thép Khung Zamil theo TCVN 5575:2024", expanded=False):
            st.markdown(
                r"""
| Thông số thiết kế | Công thức / Khoảng chọn khuyến nghị | Căn cứ tiêu chuẩn & Kinh nghiệm kỹ sư |
| :--- | :--- | :--- |
| **Độ dốc mái $i$ (%)** | $i = 10\% \div 15\%$ (phổ biến $10\%$ tương đương $\alpha \approx 5.71^\circ$ cho mái tôn công nghiệp). Độ dốc $< 8\%$ dễ đọng nước, $> 20\%$ tăng mạnh tải gió đón mái. | **TCVN 2737:2023** *(Phụ lục F.5a)* |
| **Bước khung dọc $B$ (m)** | $B = 6.0 \div 8.0\text{ m}$ (tối ưu nhất $6.0\text{–}7.5\text{ m}$ để xà gồ Z200–Z250 đạt kinh tế và giảm tổng số móng). | **TCVN 5575:2024** |
| **Chiều cao tiết diện vát nách ($h_{\text{nách}}$)** | $h_{\text{nách}} \approx \left(\dfrac{1}{32} \div \dfrac{1}{36}\right) L$ (nhịp $24\text{ m}$ chọn $650\text{–}750\text{ mm}$; nếu có cầu trục $\ge 10\text{ T}$ cộng thêm $50\text{–}100\text{ mm}$). | **TCVN 5575:2024** *(Bền & Ổn định tổng thể)* |
| **Chiều cao kèo đoạn giữa ($h_{\text{giữa}}$) & đoạn vát** | $h_{\text{giữa}} \approx \left(\dfrac{1}{55} \div \dfrac{1}{60}\right) L$; chiều dài đoạn nách $L_{\text{nách}} \approx (0.15 \div 0.20) L$ bám sát biểu đồ mô-men âm gối khung. | **TCVN 5575:2024** |
| **Độ mảnh cục bộ bản bụng & bản cánh** | Bản cánh $b_o/t_f \le 0.5\sqrt{E/f}$ ($\approx 13$ với Q345B); bản bụng không sườn $h_w/t_w \le 3.2\sqrt{E/f}$ ($\approx 82$), nếu lớn hơn bố trí sườn tăng cứng ngang cách nhau $a \le 2h_w$. | **TCVN 5575:2024** *(Mục 8.5 & 9.4)* |
| **Liên kết chân cột (Khớp vs Ngàm)** | Chọn **Khớp** khi nhà thấp ($H_e \le 8\text{ m}$), không cầu trục hoặc nền đất yếu để giảm mô-men móng. Chọn **Ngàm** khi $H_e > 9\text{ m}$ hoặc có cầu trục $\ge 5\text{ T}$ nhằm giữ chuyển vị ngang $\le H/100\text{–}H/180$. | **TCVN 5575:2024** *(Bảng 1 — Giới hạn chuyển vị)* |
| **Mác thép tổ hợp** | `Q345B / SM490` ($f_y = 345$, $f = 310\text{ MPa}$) tối ưu trọng lượng cho nhịp $\ge 18\text{ m}$; `SS400 / Q235B` ($f_y = 235$, $f = 210\text{ MPa}$) dùng cho nhà xưởng nhỏ nhịp $\le 15\text{ m}$. | **TCVN 5575:2024** *(Bảng 4 & Bảng 5)* |
| **Bước xà gồ mái** | $a_p = 1.2 \div 1.5\text{ m}$ tùy chiều dày tôn lợp ($0.45\text{–}0.50\text{ mm}$); nhịp $B \le 6.5\text{ m}$ dùng 1 hàng ty giằng Ø12, $B > 6.5\text{ m}$ dùng 2 hàng ty giằng. | **TCVN 5575:2024** |
"""
            )
    elif section == "loads":
        with st.expander("📖 Hướng dẫn chọn Tải trọng Nhà xưởng & Gió 2 mái dốc theo TCVN 2737:2023", expanded=False):
            st.markdown(
                r"""
| Loại tải trọng | Giá trị tiêu chuẩn khuyến nghị | Hệ số $\gamma_f$ & Lưu ý TCVN 2737:2023 |
| :--- | :--- | :--- |
| **Tĩnh tải mái tôn + xà gồ + cách nhiệt** | $0.20 \div 0.30\text{ kN/m}^2$ (tôn 0.45–0.50 mm + bông thủy tinh + xà gồ Z + giằng). Tự trọng khung chính được phần mềm tính tách riêng. | $\gamma_f = 1.05$ cho kết cấu thép & tấm lợp nhẹ (**TCVN 2737:2023 Bảng 1**). |
| **Tải treo bổ sung (MEP / Solar)** | Đèn chiếu sáng + PCCC: $0.10\text{–}0.15\text{ kN/m}^2$; lắp pin năng lượng mặt trời (Solar áp mái): cộng thêm $0.15\text{–}0.20\text{ kN/m}^2$. | $\gamma_f = 1.05\text{–}1.20$. |
| **Hoạt tải mái sửa chữa** | Mái tôn không sử dụng: $p_k = 0.30\text{ kN/m}^2$ (xét cả trường hợp đủ mái và lệch 1 nửa mái). | $\gamma_f = 1.30$ khi $p_k < 2.0\text{ kN/m}^2$ (**Bảng 2 & Bảng 4**). |
| **Tải trọng Gió ($W_0$, $k(z_e)$, $G_f$)** | Quy đổi $W_{3s,10} = 0.852\,W_0$; độ cao tương đương $z_e = H_{\text{đỉnh}}$; hệ số giật $G_f = 0.85$ cho nhà xưởng thấp tầng cứng. | $\gamma_f = 2.1$ (**TCVN 2737:2023 Mục 10.2**), nhân hệ số tầm quan trọng $\gamma_n$ theo TT 34/2026. |
| **Áp lực trong nhà ($C_{pi}$)** | Nhà xưởng có cửa mở/thông gió tự nhiên xét đồng thời 2 trường hợp bất lợi: $C_{pi} = +0.20$ (**bốc mái cực đại**, tổ hợp $0.9\text{DL}+W$ kiểm tra nhổ móng & đảo dấu mô-men kèo) và $C_{pi} = -0.30$ (**tăng lực đẩy tường đón gió**). | **TCVN 2737:2023** *(Phụ lục F.5a & F.14)* |
| **Tải cầu trục** | Chế độ làm việc: `A3` (sửa chữa nhẹ), `A5` (sản xuất cơ khí phổ biến), `A6` (cường độ nặng). | $\gamma_f = 1.20$ (**TCVN 2737:2023 Mục 9**). |
"""
            )
    elif section == "connections":
        with st.expander("📖 Hướng dẫn chọn Cấp bền Bu-lông & Cấu tạo Liên kết theo TCVN 5575:2024", expanded=False):
            st.markdown(
                r"""
| Vị trí liên kết | Quy cách khuyến nghị | Căn cứ TCVN 5575:2024 |
| :--- | :--- | :--- |
| **Bu-lông neo chân cột** | Chân **Khớp**: tối thiểu 4 bu-lông $\varnothing 20\text{–}\varnothing 24$ cấp `5.6` đặt trong lòng bản cánh; Chân **Ngàm** hoặc có cầu trục: 6–8 bu-lông $\varnothing 24\text{–}\varnothing 30$ cấp `5.6`/`8.8`, chiều dài chôn neo $25d\text{–}30d$ ($\ge 600\text{ mm}$). | **TCVN 5575:2024** *(Mục 11.1 & Bảng 6)* |
| **Khóa chống cắt (Shear Key)** | Khi lực cắt ngang $V_x$ vượt khả năng ma sát + chịu cắt bu-lông neo, hàn thêm đoạn thép hình I150/U150 dưới đáy bản đế chôn vào rãnh cổ móng. | **TCVN 5575:2024** |
| **Mặt bích đầu Nách khung & Đỉnh kèo** | Dùng bu-lông cường độ cao **Cấp 8.8** hoặc **10.9** ($M20\text{–}M27$), mặt bích mở rộng 2 phía cánh để đặt hàng bu-lông ngoài cánh chịu mô-men kéo; chiều dày mặt bích $t_{ep} = 16\text{–}28\text{ mm}$. | **TCVN 5575:2024** *(Mục 11.3)* |
| **Đường hàn góc liên kết cánh** | Chiều cao đường hàn góc $h_f \ge 0.7\,t_f$ (tối thiểu $6\text{ mm}$), hàn 2 phía bản cánh và bản bụng kết hợp sườn tăng cứng tại nút nách khung. | **TCVN 5575:2024** *(Mục 11.2)* |
"""
            )


def render_steel_townhouse_tcvn_guide(section: str) -> None:
    """Hiển thị hướng dẫn lựa chọn thông số Nhà phố Khung thép + Sàn Deck theo TCVN (thu gọn mặc định)."""
    if section == "geometry":
        with st.expander("📖 Hướng dẫn chọn Tiết diện Thép hình H/I & Sàn Deck theo TCVN 5575:2024", expanded=False):
            st.markdown(
                r"""
| Cấu kiện / Thông số | Khoảng chọn sơ bộ khuyến nghị | Căn cứ tiêu chuẩn |
| :--- | :--- | :--- |
| **Cột thép chính (H / SHS)** | 2–3 tầng: `H200x200x8x12` hoặc `SHS200x8`; 4–5 tầng: `H250x250x9x14` hoặc `SHS250x10`; 6–7 tầng: `H300x300x10x15` đến `H350x350`. Ưu tiên **chân cột Ngàm** cho nhà nhiều tầng. | **TCVN 5575:2024** *(Cột nén uốn 2 phương)* |
| **Dầm chính khung ngang X** | $h_{dc} \approx \left(\dfrac{1}{16} \div \dfrac{1}{20}\right) L_x$ (nhịp $4.5\text{–}6.0\text{ m}$ chọn `I300`–`I350`; nhịp $6.5\text{–}8.0\text{ m}$ chọn `I350`–`I400`). | **TCVN 5575:2024** *(Võng SLS $\le L/250$)* |
| **Dầm dọc biên Y & Dầm phụ Deck** | Dầm dọc đỡ tường bao chọn `I200`–`I250`. Dầm phụ chia nhỏ nhịp sàn Deck sao cho **$L_d \le 2.5\text{–}2.8\text{ m}$** (không cần cây chống tạm khi đổ bê tông ướt). | **TCVN 5575:2024** |
| **Tôn Sàn Deck & Chiều dày sàn** | Nhịp $L_d \le 2.5\text{ m}$: `H50W1000` dày $0.95\text{ mm}$, tổng dày sàn $h = 120\text{ mm}$ ($\ge h_{\text{sóng}}+50\text{ mm}$). Nhịp $2.6\text{–}3.2\text{ m}$: `H75W900` dày $0.95\text{–}1.15\text{ mm}$, $h = 130\text{–}150\text{ mm}$. | **TCVN 5575:2024** & **TCVN 5574:2018** |
| **Đinh chống cắt Stud & Lưới thép sàn** | Bật **Liên hợp đinh Stud** ($\varnothing 19\times 100\text{ a}200$) giúp tăng $25\text{–}35\%$ độ cứng và khả năng chịu uốn dầm thép; đặt lưới thép hàn `Ø8a150` cách mặt trên $25\text{ mm}$ chống nứt co ngót. | **TCVN 5575:2024** & **Eurocode 4** |
"""
            )
    elif section == "loads":
        with st.expander("📖 Hướng dẫn chọn Tải trọng Sàn Deck, Tường nhẹ & Gió đô thị theo TCVN 2737:2023", expanded=False):
            st.markdown(
                r"""
| Hạng mục tải trọng | Giá trị khuyến nghị | Căn cứ TCVN 2737:2023 |
| :--- | :--- | :--- |
| **Tải thi công bê tông ướt (GĐ1 Deck)** | Bê tông ướt ($\gamma_f = 1.10$) + tôn Deck + hoạt tải công nhân & đầm dùi $1.50\text{ kN/m}^2$ ($\gamma_f = 1.30$). Độ võng tôn Deck khi đổ BT phải $\le \min(L_d/180,\,20\text{ mm})$. | **TCVN 2737:2023** & **TCVN 5575:2024** |
| **Hoàn thiện sàn + Trần MEP** | Nhà ở/văn phòng sàn gạch + trần thạch cao + điều hòa: $1.00 \div 1.40\text{ kN/m}^2$ ($\gamma_f = 1.20$). | **TCVN 2737:2023 Bảng 1** |
| **Tường ngăn & Tường bao nhà khung thép** | Nên ưu tiên tường gạch nhẹ AAC ($6\text{–}7\text{ kN/m}^3$), tấm Cemboard/ALC hoặc vách kính để phát huy lợi thế nhẹ của kết cấu thép (tường bao ngoài $\approx 3.5\text{–}5.5\text{ kN/m}$). | **TCVN 2737:2023** |
| **Hoạt tải sử dụng tầng & mái** | Phòng ở: $1.50\text{–}2.00\text{ kN/m}^2$; Văn phòng/kinh doanh: $2.00\text{–}3.00\text{ kN/m}^2$; Mái không sử dụng: $0.30\text{–}0.75\text{ kN/m}^2$; Sân thượng: $1.50\text{–}2.00\text{ kN/m}^2$. | **TCVN 2737:2023 Bảng 4** |
| **Địa hình gió & Giới hạn chuyển vị** | Khu đô thị nhà phố chọn **Địa hình C**; giới hạn chuyển vị ngang đỉnh khung $[H/300]$ và độ lệch tầng tương đối $[h/300]$ để không nứt tường bao. | **TCVN 2737:2023 Mục 10** & **TCVN 5575:2024** |
"""
            )
    elif section == "connections":
        with st.expander("📖 Hướng dẫn chọn Liên kết Nút khung, Chân cột & Mối nối cột tầng theo TCVN 5575:2024", expanded=False):
            st.markdown(
                r"""
| Liên kết điển hình | Quy cách & Lưu ý thi công | Căn cứ TCVN 5575:2024 |
| :--- | :--- | :--- |
| **Chân cột Ngàm 2 phương** | Bố trí 8 bu-lông neo cấp **8.8** ($\varnothing 22\text{–}\varnothing 27$), bản đế dày $18\text{–}28\text{ mm}$ kèm gân tăng cứng 2 phương và vữa không co ngót SikaGrout dưới đáy bản đế. | **TCVN 5575:2024** *(Mục 11.1)* |
| **Nút khung cứng Dầm chính – Cột** | Liên kết mặt bích đầu mở rộng + 8–10 bu-lông CĐC cấp **8.8 / 10.9**, hàn thêm sườn ngang bản bụng cột ngang cao độ cánh trên và cánh dưới dầm chính. | **TCVN 5575:2024** *(Mục 11.3)* |
| **Liên kết khớp Dầm phụ – Dầm chính** | Dùng bản mã cắt **Fin Plate** dày $10\text{–}12\text{ mm}$ hàn sẵn vào bụng dầm chính, bắt 2–3 bu-lông M16/M20 cấp 8.8 giúp lắp dựng cực nhanh ngoài công trường. | **TCVN 5575:2024** |
| **Mối nối cột tầng** | Bố trí tại cao độ **$+1.0\text{ m}$ trên mặt sàn** (gần điểm uốn mô-men nhỏ, thuận tiện đứng xiết bu-lông), phay phẳng 2 đầu cột tiếp xúc truyền nén + ốp bản cánh & bụng bắt bu-lông CĐC. | **TCVN 5575:2024** |
"""
            )
