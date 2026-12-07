"""Cẩm nang Hướng dẫn Thông số Thiết kế Nhà Thép chuẩn 4 lớp theo TCVN 5575:2024, TCVN 2737:2023 & QCVN 06:2022:
(1) Định nghĩa là gì  •  (2) Căn cứ Điều/Bảng TCVN  •  (3) Cách chọn thực tế  •  (4) Tác động tới kết quả."""

from __future__ import annotations

import streamlit as st


def render_zamil_tcvn_guide(section: str) -> None:
    """Hiển thị Cẩm nang Thông số TCVN 4 lớp cho từng bước của Khung Zamil (thu gọn mặc định)."""
    if section == "geometry":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Hình học, Tiết diện vát & Mác thép Khung Zamil (TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Thông số nhập liệu | 1. Định nghĩa là gì? | 2. Căn cứ & Quy định TCVN | 3. Cách lựa chọn theo công trình thực tế | 4. Tác động khi tăng / giảm |
| :--- | :--- | :--- | :--- | :--- |
| **Khẩu độ $L$ & Số nhịp** | Khoảng cách tim cột ngang của 1 nhịp nhà xưởng (1 nhịp không cột giữa hoặc 2 nhịp có cột giữa C2). | **TCVN 5575:2024** *(Mục 4 & Bảng 1)* | $L \le 30\text{ m}$ ưu tiên **1 nhịp** để thông thoáng mặt bằng; tổng rộng $36\text{–}60\text{ m}$ tách **2 nhịp** giảm ~25% trọng lượng thép kèo. | Tăng $L$ làm mô-men kèo tăng theo $L^2$ và độ võng tăng theo $L^4$. |
| **Bước gian dọc $B$ (m)** | Khoảng cách giữa 2 khung thép liên tiếp dọc chiều dài nhà. | **TCVN 5575:2024** | Phổ biến nhất **$6.0 \div 7.5\text{ m}$** (tối ưu xà gồ Z200–Z250 và giảm số đài móng). Nhịp lớn có thể chọn $8.0\text{ m}$. | Tăng $B$ làm tải truyền vào 1 khung và xà gồ tăng tuyến tính, nhưng giảm số khung & số móng. |
| **Độ dốc mái $i$ (%)** | Tỷ lệ chênh cao đỉnh–vai trên nửa khẩu độ ($\tan\alpha = i/100$). | **TCVN 2737:2023** *(Phụ lục F.5a — Hệ số khí động mái)* | Mái tôn công nghiệp chọn **$10\% \div 15\%$** ($\alpha \approx 5.7^\circ\text{–}8.5^\circ$). Không chọn $< 8\%$ (đọng nước, dột mí tôn). | Dốc thấp ($<10\%$) làm lực đẩy ngang chân cột lớn; dốc cao ($>20\%$) làm tăng áp lực gió đón mái. |
| **Liên kết Chân cột (Khớp vs Ngàm)** | Điều kiện xoay của bản đế tại cổ móng: **Khớp** ($M_{\text{chân}}=0$) hay **Ngàm** (chịu mô-men chân cột). | **TCVN 5575:2024** *(Bảng 1 — Giới hạn chuyển vị)* & **TCVN 9362** | Chọn **Khớp** khi $H_e \le 8\text{ m}$, không cầu trục, nền đất yếu (móng nhỏ gọn). Chọn **Ngàm** khi $H_e > 9\text{ m}$ hoặc có cầu trục $\ge 5\text{ T}$. | Chuyển sang **Ngàm** giảm ~45% chuyển vị vai cột & giảm mô-men nách, nhưng phát sinh mô-men chân cột truyền xuống móng. |
| **Tiết diện vát Cột ($h_{\text{chân}} \to h_{\text{vai}}$) & Kèo ($h_{\text{nách}} \to h_{\text{giữa}} \to h_{\text{đỉnh}}$)** | Tiết diện chữ I tổ hợp hàn thay đổi chiều cao bản bụng bám sát hình dạng biểu đồ mô-men uốn. | **TCVN 5575:2024** *(Mục 8.5 & 9.4 — Ổn định cục bộ cánh/bụng)* | Sơ bộ $h_{\text{nách}} \approx L/32 \div L/36$, $h_{\text{giữa}} \approx L/55 \div L/60$, dài đoạn vát $L_{\text{nách}} \approx (0.15\div 0.20)L$. Giữ $b_o/t_f \le 13$, $h_w/t_w \le 82$ (hoặc đặt sườn ngang). | Tăng chiều cao $h$ giúp tăng độ cứng $I_x$ theo bậc 3 (giảm mạnh võng & ứng suất) ít tốn thép hơn tăng chiều dày cánh. |
| **Mác thép khung chính** | Cường độ chảy $f_y$ và cường độ tính toán $f$ của thép tấm tổ hợp. | **TCVN 5575:2024** *(Bảng 4 & Bảng 5)* | `Q345B / SM490` ($f=310\text{ MPa}$) tối ưu trọng lượng cho $L \ge 18\text{ m}$; `SS400 / Q235B` ($f=210\text{ MPa}$) cho xưởng nhỏ $L \le 15\text{ m}$. | Nâng từ SS400 lên Q345B tăng 47% sức bền nhưng mô-đun $E = 206.000\text{ MPa}$ **không đổi** (không giảm độ võng SLS). |
| **Xà gồ mái & Bước $a_p$** | Thanh thép mạ kẽm dập nguội chữ Z/C đỡ tôn mái, truyền tải về khung chính. | **TCVN 5575:2024** *(Võng $\le B/150$)* | Bước $a_p = 1.2\text{–}1.5\text{ m}$; $B=6\text{ m}$ dùng `Z200×2.0`, $B=7.5\text{–}8\text{ m}$ dùng `Z250×2.2–2.5`, kèm 1–2 hàng ty giằng Ø12. | Tăng bước $a_p$ làm giảm số thanh xà gồ nhưng tăng mô-men uốn xiên & võng tôn lợp. |
"""
            )
    elif section == "loads":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Tải trọng Nhà xưởng & Gió 2 mái dốc (TCVN 2737:2023)", expanded=False):
            st.markdown(
                r"""
| Thông số tải trọng | 1. Định nghĩa là gì? | 2. Căn cứ & Quy định TCVN 2737:2023 | 3. Cách lựa chọn thực tế | 4. Tác động tới thiết kế |
| :--- | :--- | :--- | :--- | :--- |
| **Vùng gió ($I \div V$) & Áp lực $W_0$** | Áp lực gió cơ bản ứng với vận tốc giật 3 giây, chu kỳ lặp 20 năm tại độ cao 10 m, địa hình B. | **TCVN 2737:2023** *(Mục 10.2 & Phụ lục D)* — Hệ số vượt tải gió $\gamma_f = 2.1$ (áp lực quy đổi $W_{3s,10} = 0.852\,W_0$). | TP.HCM: **Vùng II** ($W_0=0.95\text{ kN/m}^2$); Hà Nội: **Vùng II**; Ven biển miền Trung/Bắc (Đà Nẵng, Hải Phòng): **Vùng III–IV** ($1.25\text{–}1.55$). | Gió thường là tải **chi phối số 1** với nhà xưởng nhẹ (gây bốc mái, đảo dấu mô-men kèo & nhổ bu-lông móng). |
| **Dạng địa hình ($A, B, C$)** | Mức độ che chắn cản gió xung quanh công trình, quyết định hệ số độ cao $k(z_e)$. | **TCVN 2737:2023** *(Mục 10.2.5 & Bảng 9)* | **A**: Bờ biển, đồng trống thoáng hoàn toàn; **B**: KCN, ngoại ô nhà thấp (phổ biến nhất cho nhà xưởng); **C**: Nội đô nhà cao chen chúc. | Địa hình **A** cho tải gió cao hơn **B** ~15–20% và cao hơn **C** ~35–45%. |
| **Hệ số giật $G_f$ & Áp lực trong $C_{pi}$** | $G_f$: hiệu ứng dao động giật của gió; $C_{pi}$: áp suất dương (đẩy từ trong ra) hoặc âm (hút vào trong) khi cửa xưởng mở. | **TCVN 2737:2023** *(Mục 10.2.7 & Phụ lục F.5a, F.14)* | Nhà xưởng cứng thấp tầng lấy $G_f = 0.85$. Phần mềm tự xét đồng thời 2 trường hợp $C_{pi}=+0.20$ (bốc mái max) và $C_{pi}=-0.30$ (đẩy tường max). | Tổ hợp `0.9·DL + W_UPLIFT` quyết định lực nhổ bu-lông neo & mất ổn định cánh dưới kèo nén. |
| **Tĩnh tải mái + MEP / Solar** | Tôn lợp, cách nhiệt, xà gồ, đèn, ống PCCC và tấm pin năng lượng mặt trời (nếu có). | **TCVN 2737:2023** *(Bảng 1: $\gamma_f = 1.05$ cho thép/tôn nhẹ)* | Tôn + cách nhiệt + xà gồ: $0.20\text{–}0.28\text{ kN/m}^2$; MEP/PCCC: $+0.10\text{–}0.15$; lắp Solar áp mái: $+0.15\text{–}0.20\text{ kN/m}^2$. | Tăng tĩnh tải làm tăng nội lực tổ hợp `DL+LL`, nhưng lại giúp **giảm lực nhổ gió** ở tổ hợp bốc mái. |
| **Hoạt tải mái sửa chữa ($p_k$)** | Tải người và dụng cụ bảo dưỡng mái tôn (không sử dụng cho sinh hoạt). | **TCVN 2737:2023** *(Bảng 4: $p_k = 0.30\text{ kN/m}^2$, $\gamma_f = 1.30$)* | Giữ nguyên $0.30\text{ kN/m}^2$ cho mái tôn dốc thông thường; nếu khu vực có bụi công nghiệp tích tụ, nâng lên $0.50\text{–}0.75\text{ kN/m}^2$. | Chi phối trực tiếp độ võng mái SLS (`DL_k + LL_k`) và mô-men dương giữa nhịp kèo. |
"""
            )
    elif section == "analysis":
        with st.expander("📖 Cẩm nang Giải thích Phân tích 2D, Không gian 3D (6 DOF), Giằng Tension-Only & Chọn nguồn Nội lực", expanded=False):
            st.markdown(
                r"""
| Khái niệm / Tùy chọn | 1. Định nghĩa là gì? | 2. Căn cứ tiêu chuẩn | 3. Khi nào nên chọn & Đọc kết quả thế nào? | 4. Lưu ý kỹ thuật quan trọng |
| :--- | :--- | :--- | :--- | :--- |
| **Khung phẳng 2D vs Khung Không gian 3D (6 DOF)** | **2D** cắt 1 khung giữa điển hình chịu tải theo bề rộng truyền $B$. **3D** giải đồng thời toàn bộ các khung + thanh chống dọc + giằng X với 6 bậc tự do/nút ($u_x,u_y,u_z,\theta_x,\theta_y,\theta_z$). | **TCVN 5575:2024** *(Mục 4.2 — Mô hình tính)* | Chọn **3D** khi nhà xưởng có gió dọc đầu hồi mạnh, muốn kiểm tra chính xác lực thanh giằng X và kể thêm mô-men ngoài mặt phẳng $M_z$. Chọn **2D** nếu muốn thiên an toàn nhẹ cho khung điển hình. | Nhờ có thanh chống dọc chia tải sang khung đầu hồi cứng, mô-men cột khung giữa 3D thường thấp hơn 2D khoảng $2\text{–}6\%$. |
| **Thanh giằng chữ X phi tuyến Tension-Only** | Thanh giằng thép tròn $\varnothing 20$ rất mảnh nên **không chịu được nén** (chùng ngay lập tức); chỉ thanh chéo chịu kéo làm việc. | **TCVN 5575:2024** *(Mục 13 — Hệ giằng)* | Bộ giải 3D tự động lặp tắt 100% các thanh giằng bị nén về $N \approx 0$ và dồn toàn bộ lực gió đầu hồi sang thanh giằng chịu kéo (lực tăng gấp ~2 lần so với giải tuyến tính). | Kiểm tra $D/C_{\text{giằng}} \le 1.0$; nếu vượt, tăng đường kính thanh giằng lên $\varnothing 22\text{–}\varnothing 24$ hoặc thêm 1 khoang giằng ở giữa nhà. |
| **Quy ước dấu Biểu đồ $M, V, N$** | **$M$** vẽ về **thớ căng** ($M<0$ căng phía trên/ngoài, $M>0$ căng phía dưới/trong); **$N>0$** là **nén**, **$N<0$** là **kéo/nhổ**. | Quy ước Cơ học Kết cấu Việt Nam | Soi trực tiếp trị số gắn trên biểu đồ tại chân cột, nách khung (vùng mô-men âm lớn nhất) và giữa nhịp kèo để kiểm soát độ hợp lý tiết diện vát. | Dùng công tắc **«Hiện trị số trên biểu đồ»** để bật/tắt nhãn số khi chụp ảnh hoặc đối chiếu bảng bao nội lực. |
"""
            )
    elif section == "design":
        with st.expander("📖 Cẩm nang Thông số Kiểm tra Bền – Ổn định Thép (μ Phụ lục E, φ_e, φ_exy, P-Δ & Sườn bụng — TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Chỉ tiêu kiểm tra | 1. Định nghĩa cơ học | 2. Căn cứ TCVN 5575:2024 | 3. Cách đọc & Giới hạn ĐẠT | 4. Cách xử lý khi KHÔNG ĐẠT |
| :--- | :--- | :--- | :--- | :--- |
| **Chỉ số P-Δ ($\theta$) & Hệ số $B_2$** | Đo mức độ khuếch đại mô-men bậc 2 do lực đứng $P$ lệch tâm thêm đoạn chuyển vị ngang $\Delta$: $\theta = P\Delta/(VH)$, $B_2 = 1/(1-\theta)$. | **TCVN 5575:2024** *(Mục 4.2.5)* & **EN 1993-1-1** | $\theta \le 0.10$: bỏ qua P-Δ ($B_2=1.0$); $0.10 < \theta < 0.25$: tự nhân mô-men với $B_2$; $\theta \ge 0.25$: khung quá mềm (**KHÔNG ĐẠT**). | Tăng chiều cao cột biên, bề dày bản cánh hoặc chuyển chân cột từ **Khớp** sang **Ngàm**. |
| **Hệ số chiều dài tính toán $\mu$** | Tỷ số giữa chiều dài uốn dọc hiệu dụng $l_{ef}$ và chiều dài hình học cột $H_e$, phụ thuộc tỷ số độ cứng kèo/cột $n$. | **TCVN 5575:2024** *(Phụ lục E — Khung tự do chuyển vị)* | Tự động tính chính xác từ $I_{\text{kèo}}, I_{\text{cột}}$ (Chân Ngàm $\mu \approx 1.1\text{–}1.8$; Chân Khớp $\mu \approx 2.1\text{–}2.8$). | Tăng độ cứng kèo nách R1 hoặc chuyển chân cột sang Ngàm sẽ kéo giảm $\mu$ rõ rệt. |
| **Hệ số $\varphi_e$ & $\varphi_{exy}$** | Hệ số suy giảm khả năng chịu lực do mất ổn định uốn dọc lệch tâm trong mặt phẳng ($\varphi_e$) và uốn–xoắn ngoài mặt phẳng ($\varphi_{exy} = \varphi_{ey}\cdot c$). | **TCVN 5575:2024** *(Mục 9.2.2, 9.2.4 & Bảng D.2, D.3)* | Yêu cầu $N/(\varphi_e A f) \le 1.0$ và $N/(\varphi_{exy} A f) \le 1.0$. Vùng thiết kế kinh tế nhất: $D/C \in [0.70,\,0.90]$. | Nếu $\varphi_{exy}$ chi phối (mất ổn định ngoài MP): tăng bề rộng cánh $b_f$, giảm bước thanh chống cánh dưới (flange brace) hoặc tăng $t_f$. |
| **Sườn tăng cứng bản bụng ($a_{\max}$)** | Bản thép hàn vuông góc bản bụng chống oằn cục bộ bản bụng mảnh dưới ứng suất cắt + uốn. | **TCVN 5575:2024** *(Mục 8.5 & 9.4)* | $\bar{\lambda}_w \le 2.2$: không cần sườn; $2.2\text{–}3.2$: sườn cấu tạo $a \le 2h_w$; $>3.2$: bắt buộc sườn ngang $a \le 1.5h_w$. | Nếu muốn bỏ bớt sườn hàn tốn công: tăng chiều dày bản bụng $t_w$ thêm $2\text{ mm}$. |
"""
            )
    elif section == "connections":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Cấp bền Bu-lông, Component Method & Sơn PCCC (TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Thông số / Kiểm tra | 1. Định nghĩa là gì? | 2. Căn cứ tiêu chuẩn | 3. Quy định lựa chọn thực tế | 4. Tác động & Xử lý |
| :--- | :--- | :--- | :--- | :--- |
| **Bu-lông neo chân cột & Hình nón bê tông** | Bu-lông chôn trong cổ móng giữ cột chống nhổ/lật; kiểm tra cả bền thép bu-lông lẫn phá hoại hình nón bê tông cổ móng (*Concrete Breakout*). | **TCVN 5575:2024** *(Mục 11.1, Bảng 6)* & **EN 1992-4** | Chân Khớp: 4Ø20–Ø24 cấp `5.6`; Chân Ngàm / cầu trục: 8Ø24–Ø30 cấp `5.6`/`8.8`, chôn sâu $25d\text{–}30d$ ($\ge 600\text{ mm}$). | Nếu $\eta_{cb} > 1.0$: tăng chiều dài chôn neo $L$ hoặc mở rộng tiết diện cổ móng + tăng mác bê tông móng. |
| **T-stub Prying Action (Lực đòn bẩy mặt bích)** | Khi mặt bích mỏng bị uốn cong dưới lực kéo, mép mặt bích tỳ vào nhau tạo thêm lực đòn bẩy $Q_{\text{pry}}$ làm tăng lực kéo thực trong bu-lông. | **EN 1993-1-8** *(Bảng 6.2 — Mode 1/2/3)* & **TCVN 5575:2024** | Dùng bu-lông CĐC cấp **8.8 / 10.9**; phần mềm tự động kiểm tra 3 chế độ phá hoại và tăng chiều dày $t_{ep}$ ($16\text{–}32\text{ mm}$) nếu vượt ngưỡng. | Tăng bề dày mặt bích $t_{ep}$ giảm mạnh lực đòn bẩy $Q_{\text{pry}}$, chuyển về Mode 2/3 an toàn. |
| **Panel Zone Shear (Cắt vùng bụng cột)** | Vùng bụng cột tại nút giao nách khung phải truyền mô-men cực lớn $M/z$ dưới dạng lực cắt tập trung. | **EN 1993-1-8 §6.2.6.1** & **TCVN 5575:2024** | Nếu $\eta_{pz} > 1.0$: phần mềm tự tính chiều dày **bản ốp tăng cường bụng cột $t_{dp}$** (mm) và đưa thẳng vào Shop Drawing `SH-01`. | Luôn hàn đủ sườn ngang kéo dài từ 2 cánh kèo xuyên qua bụng cột tại nút cứng. |
| **Hệ số tiết diện $A_p/V$ & Sơn chống cháy PCCC** | $A_p/V = H_p / A$ ($\text{m}^{-1}$) là tỷ lệ chu vi lộ lửa trên tiết diện thép: thanh càng mỏng thì $A_p/V$ càng lớn, bắt nhiệt càng nhanh khi cháy. | **QCVN 06:2022/BXD** & **EN 1993-1-2** | Cột & kèo Zamil lộ lửa **4 mặt** ($H_p = 2h + 4b_f - 2t_w$). Tra chiều dày sơn phồng khô **DFT** theo $A_p/V$ cho bậc chịu lửa **R60 / R90**. | $A_p/V$ càng lớn thì chiều dày sơn chống cháy DFT càng dày → tăng chi phí PCCC đáng kể. |
"""
            )


def render_steel_townhouse_tcvn_guide(section: str) -> None:
    """Hiển thị Cẩm nang Thông số TCVN 4 lớp cho từng bước của Nhà phố Khung thép + Sàn Deck (thu gọn mặc định)."""
    if section == "geometry":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Tiết diện Thép hình H/I & Sàn Deck Nhà phố (TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Thông số nhập liệu | 1. Định nghĩa là gì? | 2. Căn cứ & Quy định TCVN | 3. Cách lựa chọn thực tế tại Việt Nam | 4. Tác động khi tăng / giảm |
| :--- | :--- | :--- | :--- | :--- |
| **Cột thép chính (`H` hoặc `SHS`)** | Thanh đứng chịu nén uốn đồng thời 2 phương X–Y; cột chữ `H` mạnh theo trục X, cột hộp vuông `SHS` cứng đều cả 2 phương. | **TCVN 5575:2024** *(Mục 9.2 — Nén uốn 2 phương)* | 2–3 tầng: `H200×200` / `SHS200×8`; 4–5 tầng: `H250×250` / `SHS250×10`; 6–7 tầng: `H300×300`–`H350×350`. Ưu tiên **chân cột Ngàm**. | Cột lớn giúp kiểm soát mạnh độ lệch tầng $[h/300]$ và chỉ số bậc 2 P-Δ ($\theta < 0.10$). |
| **Dầm chính khung X** | Dầm vượt nhịp mặt tiền $L_x$, nối cứng mặt bích vào cột tạo khung chịu lực ngang chính. | **TCVN 5575:2024** *(Võng SLS $\le L/250$)* | Chọn $h_{dc} \approx L_x/16 \div L_x/20$: mặt tiền $4.5\text{–}6.0\text{ m}$ dùng `I300–I350`; $6.5\text{–}8.0\text{ m}$ dùng `I350–I400`. | Dầm chính cao giúp giảm võng sàn, giảm chiều dài tính toán $\mu$ của cột và giảm lệch tầng. |
| **Dầm dọc Y & Dầm phụ Deck** | Dầm dọc biên đỡ tường bao & giữ ổn định dọc nhà; Dầm phụ chia nhỏ nhịp tôn sàn Deck $L_d$. | **TCVN 5575:2024** | Bố trí 1–2 dầm phụ mỗi gian để **$L_d \le 2.4\text{–}2.8\text{ m}$** → đổ bê tông ướt **không cần chống giáo tạm**. | Giảm $L_d$ làm giảm mạnh ứng suất & võng tôn Deck Giai đoạn 1 (thi công). |
| **Tôn Sàn Deck (`H50`/`H75`) & Tổng dày sàn $h$** | Tấm tôn mạ kẽm dập sóng đóng vai trò cốp-pha cố định (GĐ1) và cốt thép chịu kéo dưới (GĐ2). | **TCVN 5575:2024**, **TCVN 5574:2018** & **Eurocode 4** | $L_d \le 2.5\text{ m}$: `H50W1000` dày $0.95\text{ mm}$, $h = 120\text{ mm}$ ($\ge h_{\text{sóng}}+50\text{ mm}$); $L_d = 2.6\text{–}3.2\text{ m}$: `H75W900`, $h = 130\text{–}150\text{ mm}$. | Tăng chiều dày tôn Deck giải quyết lỗi võng thi công GĐ1; tăng $h$ tăng khả năng cách âm & chống cháy sàn. |
| **Liên hợp Đinh chống cắt Stud** | Đinh hàn xuyên sóng tôn lên cánh trên dầm thép giúp bản bê tông & dầm thép cùng làm việc thành tiết diện liên hợp. | **TCVN 5575:2024** & **EN 1994-1-1** | Nên **BẬT** (`Ø19×100 a200`), đặt lưới thép hàn `Ø8a150` phía trên cách mặt $25\text{ mm}$ chống nứt co ngót. | Bật Stud tăng **25–35%** độ cứng và sức kháng uốn dầm chính, giảm rõ rệt chiều cao dầm thép. |
"""
            )
    elif section == "loads":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Tải trọng Sàn Deck, Tường nhẹ & Gió đô thị (TCVN 2737:2023)", expanded=False):
            st.markdown(
                r"""
| Thông số tải trọng | 1. Định nghĩa là gì? | 2. Căn cứ TCVN 2737:2023 | 3. Cách lựa chọn thực tế | 4. Tác động tới kết cấu |
| :--- | :--- | :--- | :--- | :--- |
| **Hoàn thiện sàn + Trần MEP** | Lớp vữa láng, gạch lát, trần thạch cao và hệ thống ống kỹ thuật treo dưới sàn. | **TCVN 2737:2023** *(Bảng 1: $\gamma_f = 1.20$)* | Nhà ở / văn phòng tiêu chuẩn: $1.00 \div 1.40\text{ kN/m}^2$ (sàn gỗ/nhựa vinyl có thể giảm còn $0.80\text{–}1.00\text{ kN/m}^2$). | Tăng tĩnh tải sàn làm tăng tải trọng đứng chân cột và độ võng dài hạn dầm chính. |
| **Tải tường bao & tường ngăn** | Trọng lượng tường xây trên dầm dọc biên và tường ngăn phân bố quy đổi trên sàn. | **TCVN 2737:2023** *(Bảng 1: $\gamma_f = 1.10$)* | Khung thép nên dùng **gạch nhẹ AAC** ($6\text{–}7\text{ kN/m}^3$), tấm bê tông khí ALC/Cemboard hoặc vách kính ($3.5\text{–}5.5\text{ kN/m}$) thay vì gạch đặc ($8\text{–}10\text{ kN/m}$). | Giảm tải tường giúp giảm 15–20% lực nén chân cột & chi phí móng cọc trên nền đất yếu. |
| **Hoạt tải sử dụng tầng & mái** | Tải người, nội thất, thiết bị đặt trên sàn trong quá trình khai thác. | **TCVN 2737:2023** *(Bảng 4: $\gamma_f = 1.30$ nếu $p_k < 2.0$, $\gamma_f = 1.20$ nếu $p_k \ge 2.0$)* | Nhà ở: $1.50\text{–}2.00\text{ kN/m}^2$; Văn phòng / Showroom / Café: $2.00\text{–}3.00\text{ kN/m}^2$; Mái không sử dụng: $0.30\text{–}0.75\text{ kN/m}^2$. | Chi phối mô-men dầm chính, kiểm tra sàn Deck GĐ2 và lực nén cột các tầng dưới. |
| **Vùng gió & Địa hình đô thị** | Áp lực gió ngang thổi vuông góc mặt hông (phương X) và mặt tiền (phương Y) phân bố theo độ cao tầng. | **TCVN 2737:2023** *(Mục 10.2, $\gamma_f = 2.1$)* | Nhà phố nằm trong khu dân cư đông đúc chọn **Địa hình C**; lô góc đường lớn/ven sông thoáng chọn **Địa hình B**. | Gió mặt hông (X) thường chi phối độ lệch tầng nhà phố hẹp ngang ($W_x = 4\text{–}5\text{ m}$). |
"""
            )
    elif section == "analysis":
        with st.expander("📖 Cẩm nang Phân tích 2D X–Y, Không gian 3D (ULS-3D-BIAX), P-Δ & Chọn nguồn Thiết kế", expanded=False):
            st.markdown(
                r"""
| Khái niệm / Tùy chọn | 1. Định nghĩa là gì? | 2. Căn cứ tiêu chuẩn | 3. Khuyến nghị lựa chọn & Đọc biểu đồ | 4. Lưu ý kỹ thuật |
| :--- | :--- | :--- | :--- | :--- |
| **Khung 2D (tách X & Y) vs Không gian 3D (6 DOF)** | **2D** giải tách 2 khung phẳng X và Y độc lập. **3D** giải đồng thời cả cột, dầm X, dầm Y với tổ hợp 2 phương `ULS-3D-BIAX` ($1.0\text{DL}+0.9\text{LL}+0.9W_x+0.3W_y$). | **TCVN 5575:2024** & **TCVN 2737:2023** | Với nhà phố nhiều tầng, **khuyến nghị chọn nguồn 3D** để phản ánh chính xác phân phối lực nén giữa cột biên–cột giữa và xoắn không gian $T$. | Soi bảng so sánh `%` chênh lệch ở Tab 3 để kiểm tra sự khác biệt giữa 2 mô hình trước khi chốt Bước 4. |
| **Giới hạn Chuyển vị đỉnh & Lệch tầng $[H/300]$** | Độ võng ngang đỉnh mái và độ lệch tương đối giữa 2 tầng liên tiếp dưới tổ hợp gió tiêu chuẩn SLS. | **TCVN 5575:2024** *(Bảng 1 — Nhà nhiều tầng có tường bao)* | Yêu cầu $\Delta_{\text{đỉnh}} \le H/300$ và $\Delta_i \le h_i/300$ để tránh nứt tường xây / xệ cửa kính. | Nhà phố hẹp $4\text{–}5\text{ m}$ cao $\ge 5$ tầng rất dễ vượt $[H/300]$ theo phương X nếu cột quá nhỏ hoặc chân Khớp. |
| **Đọc trị số trên Biểu đồ $M, V, N$** | Trị số in đậm trên biểu đồ cho biết ngay mô-men âm tại gối nút khung (chọn mặt bích), mô-men dương giữa nhịp (chọn dầm + Stud) và lực nén cột từng tầng. | Quy ước Cơ học Kết cấu | Bật công tắc **«Hiện trị số trên biểu đồ»** để kiểm tra nhanh cân bằng mô-men tại từng nút dầm–cột. | Dầm chính có ban công mặt tiền sẽ tăng mô-men âm tại cột trục biên ngoài cùng. |
"""
            )
    elif section == "design":
        with st.expander("📖 Cẩm nang Kiểm tra Sàn Deck 2 Giai đoạn, Dầm Liên hợp Stud & Cột 2 Phương (TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Cấu kiện / Chỉ tiêu | 1. Định nghĩa là gì? | 2. Căn cứ tiêu chuẩn | 3. Điều kiện ĐẠT & Cách đọc | 4. Cách tối ưu khi KHÔNG ĐẠT |
| :--- | :--- | :--- | :--- | :--- |
| **Sàn Deck Giai đoạn 1 (Thi công)** | Khi bê tông còn ướt chưa đóng rắn, **chỉ có tấm tôn Deck tự gánh** trọng lượng BT ướt + công nhân đầm dùi ($1.5\text{ kN/m}^2$). | **TCVN 5575:2024** & **EN 1994-1-1** | Ứng suất tôn $\sigma \le f_{\text{tôn}}$ ($D/C \le 1.0$) và độ võng thi công $\le \min(L_d/180,\,20\text{ mm})$. | Thêm 1 dầm phụ giảm nhịp $L_d$, tăng chiều dày tôn từ `0.75` lên `0.95/1.15 mm` hoặc đổi sang sóng cao `H75`. |
| **Sàn Deck Giai đoạn 2 (Sử dụng)** | Bê tông đã đông cứng liên hợp với sóng tôn Deck tạo bản sàn composite chịu hoàn thiện + hoạt tải. | **TCVN 5574:2018** & **EN 1994-1-1** | $M_{Ed} \le M_{Rd}$ và võng khai thác $\le L_d/250$. | Tăng tổng dày sàn $h$ lên $130\text{–}150\text{ mm}$ hoặc nâng mác bê tông từ B20 lên B25. |
| **Cột thép 2 phương ($\mu_x, \mu_y, \varphi_e, \varphi_{exy}$) & P-Δ** | Hệ số chiều dài tính toán $\mu_x, \mu_y$ tự giải theo độ cứng nút khung (Phụ lục E); kiểm tra nén uốn 2 phương qua $\varphi_{exy}$ có nhân hệ số bậc 2 P-Δ ($B_2$). | **TCVN 5575:2024** *(Mục 9.2 & Phụ lục E)* | $D/C \le 1.0$ và chỉ số bậc 2 $\theta_{\max} < 0.25$ (ưu tiên $\theta \le 0.10$). | Nếu cột yếu theo trục yếu Y (thường gặp với cột H): nâng kích thước cột `H` hoặc chuyển sang cột hộp vuông `SHS`. |
"""
            )
    elif section == "connections":
        with st.expander("📖 Cẩm nang 4 lớp — Hướng dẫn chọn Liên kết Nút khung, Component Method & Sơn PCCC (TCVN 5575:2024)", expanded=False):
            st.markdown(
                r"""
| Thông số / Kiểm tra | 1. Định nghĩa là gì? | 2. Căn cứ tiêu chuẩn | 3. Quy định chọn & Lưu ý thi công | 4. Tác động tới BOQ & An toàn |
| :--- | :--- | :--- | :--- | :--- |
| **Chân cột Ngàm 2P & Hình nón bê tông** | Bản đế 8 bu-lông neo chịu đồng thời nén, cắt 2 phương và mô-men 2 phương; kiểm tra phá hoại hình nón bê tông cổ móng (*Concrete Breakout*). | **TCVN 5575:2024** *(Mục 11.1)* & **EN 1992-4** | Dùng bu-lông neo cấp **8.8** ($\varnothing 22\text{–}\varnothing 27$), rót vữa không co ngót SikaGrout dày $30\text{–}50\text{ mm}$ dưới đáy bản đế. | Kiểm soát độ chặt cổ móng và chiều sâu chôn neo $\ge 600\text{ mm}$ để tránh tuột nón bê tông. |
| **Nút cứng Dầm–Cột (Prying & Panel Zone)** | Mặt bích mở rộng chịu kéo (kiểm tra đòn bẩy T-stub 3 chế độ) + cắt vùng bụng cột tại nút khung (*Panel Zone Shear*). | **TCVN 5575:2024** & **EN 1993-1-8** | Dùng bu-lông CĐC cấp **8.8/10.9**; hàn đủ sườn ngang bụng cột; nếu $\eta_{pz}>1.0$ hàn thêm bản ốp $t_{dp}$ theo Shop Drawing `SH-01`. | Đảm bảo nút khung thực sự làm việc như **nút cứng** đúng giả thiết mô hình FEM. |
| **Sơn chống cháy PCCC (3 mặt vs 4 mặt)** | **Cột thép** lộ lửa **4 mặt**; **Dầm đỡ sàn Deck** có cánh trên áp sát sàn bê tông nên chỉ lộ lửa **3 mặt** (không sơn cánh trên nơi hàn đinh Stud). | **QCVN 06:2022/BXD** & **EN 1993-1-2** | Hệ số $A_p/V$ quyết định trực tiếp chiều dày sơn phồng **DFT (R60 / R90)**. Tách riêng diện tích chống gỉ (4 mặt) và chống cháy (3/4 mặt). | Giảm được ~18% diện tích sơn chống cháy dầm nhờ tính đúng chu vi lộ lửa 3 mặt và giúp mối hàn Stud đạt ngấu 100%. |
"""
            )
