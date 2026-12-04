"""
core/analysis/advanced_and_seismic_guides.py
Hướng dẫn kỹ thuật chi tiết, tiêu chí khi nào Bật/Bỏ qua, ảnh hưởng nội lực/thép, yêu cầu cấu tạo đặc biệt
và bộ sinh Thuyết minh chuẩn TCVN cho:
- Chế độ tính Động đất (TCVN 9386:2012)
- 3 Bài toán Kết cấu Nâng cao (Timoshenko & Vùng nút cứng; Phổ phản ứng đa Mode RSA–CQC/SRSS; Ổn định Chống lật/Trượt tổng thể)
Đồng bộ cho cả Thuyết minh Khung phẳng 2D, Khung không gian 3D & Hồ sơ Word thẩm tra.
"""

from __future__ import annotations

from typing import Any, Dict, List

from core.analysis.advanced_fem_mechanics import build_timoshenko_rigid_zone_memo
from core.loads.seismic_load import SEISMIC_GROUND_PARAMS, SEISMIC_IMPORTANCE_CLASSES

# ==============================================================================
# A. HƯỚNG DẪN NGAY VỊ TRÍ BẬT CHẾ ĐỘ ĐỘNG ĐẤT (BƯỚC 2 & BƯỚC 3)
# ==============================================================================
SEISMIC_ACTIVATION_GUIDE_MD: str = r"""
#### 1. Khi nào CẦN bật chế độ tính Động đất & Khi nào có thể bỏ qua? (TCVN 9386:2012 §3.2.1 & Phụ lục H)
Đánh giá trực tiếp qua gia tốc nền thiết kế trên mặt đất $a_g \cdot S$ (với $a_g = \gamma_I \cdot a_{gR}$, $S$ là hệ số nền đất loại A–E):
- **$a_g \cdot S \le 0.04g$ (Động đất rất yếu):** Theo TCVN 9386:2012 §3.2.1(5), **không bắt buộc** tính toán kháng chấn — có thể **TẮT** cho nhà ở riêng lẻ thông thường.
- **$0.04g < a_g \cdot S \le 0.08g$ (Động đất yếu):** Cho phép tính theo cấp dẻo thấp **DCL ($q = 1.5$)**; **NÊN BẬT** với nhà $\ge 4$ tầng, nhà có tầng trệt cao thông thoáng (tầng mềm), mặt bằng lệch tâm (thang máy BTCT đặt sát biên), có cột cấy/dầm chuyển hoặc đặt trên nền đất yếu loại D/E.
- **$a_g \cdot S > 0.08g$ (Động đất trung bình/mạnh — VD: Hà Nội, Tây Bắc, hoặc nền đất yếu D/E tại các đô thị lớn):** **BẮT BUỘC BẬT** và thiết kế theo cấp dẻo trung bình **DCM ($q = 3.0 \div 3.9$)** cùng đầy đủ cấu tạo kháng chấn.

#### 2. Động đất ảnh hưởng thế nào đến Nội lực kết cấu, Chuyển vị & Cốt thép?
- **Nội lực khung:** Sinh lực cắt đáy $F_b = S_d(T_1) \cdot m \cdot \lambda$ phân bố tăng dần theo cao độ tầng; tạo tổ hợp đặc biệt $G_k + \psi_2 Q_k \pm 1.0 E_X \pm 0.3 E_Y$ kèm mô-men xoắn ngẫu nhiên $e_a = \pm 0.05 L_i$ (trong mô hình 3D).
- **Dầm khung:** Mô-men tại đầu dầm **đảo dấu mạnh** (xuất hiện mô-men dương $M^+$ ngay tại gối cột) $\Rightarrow$ yêu cầu tăng cốt thép lớp dưới chạy suốt/neo sâu vào cột và tăng cốt đai chống cắt vùng gần gối.
- **Cột & Cổ móng:** Tăng mạnh mô-men uốn 2 phương và lực cắt thân cột, giảm lực nén cột biên (thậm chí chuyển sang kéo $N < 0$); phải kiểm tra độ lệch tầng $d_r \cdot \nu \le 0.005 h$ (§4.4.3.2) và hiệu ứng bậc 2 $P-\Delta$ ($\theta \le 0.10$, hoặc khuếch đại nội lực bằng $1/(1-\theta)$ khi $0.10 < \theta \le 0.20$ theo §4.4.2.2).
- **Móng & Cọc:** Cọc biên chịu lực nén cực đại cao hơn, xuất hiện **lực kéo/nhổ cọc** và **lực cắt ngang đầu cọc** lớn hơn (cần kiểm tra theo TCVN 10304:2025).

#### 3. Yêu cầu cấu tạo kết cấu ĐẶC BIỆT bắt buộc khi tính Động đất (Cấp dẻo trung bình DCM — TCVN 9386:2012 §5.4)
- **Nguyên tắc Cột khỏe – Dầm yếu (§4.4.2.3):** Tại mọi nút khung phải thỏa mãn $\sum M_{Rc} \ge 1.3 \sum M_{Rb}$ để khớp dẻo xuất hiện trước ở đầu dầm, tránh phá hoại giòn sập tầng mềm ở cột.
- **Giới hạn lực nén quy đổi cột (§5.4.3.2.1):** $\nu_d = N_{Ed}/(A_c f_{cd}) \le 0.65$ (khuyến nghị $\le 0.55$); hàm lượng thép dọc cột $1.0\% \le \rho \le 4.0\%$, khoảng cách giữa các thanh dọc cạnh nhau $\le 200\text{ mm}$.
- **Vùng tới hạn (khớp dẻo) đầu dầm ($l_{cr} = h_w$):** Đặt cốt đai dày $s \le \min(h_w/4,\; 24 d_{bw},\; 225\text{ mm},\; 8 d_{bL})$; tỷ lệ cốt thép lớp dưới tại gối $A_{s,\text{dưới}} \ge 0.5\,A_{s,\text{trên}}$; **cấm nối chồng thép dọc** trong phạm vi $l_{cr}$.
- **Vùng tới hạn đầu & chân cột ($l_{cr} = \max(h_c,\; l_{cl}/6,\; 450\text{ mm})$):** Thắt cốt đai dày $s \le \min(b_0/2,\; 175\text{ mm},\; 8 d_{bL})$, móc đai uốn **$135^\circ$** dài $\ge 10 d_{bw}$, duy trì cốt đai xuyên qua lõi nút dầm–cột; vị trí nối chồng thép cột đặt tại đoạn giữa chiều cao tầng.
- **Hệ giằng móng / Đà kiềng (§5.4.1.2):** Liên kết cứng 2 phương giữa toàn bộ các đài móng/móng đơn chống chuyển vị tương đối ngang của móng khi nền đất rung chấn.
"""


# ==============================================================================
# B. HƯỚNG DẪN CHI TIẾT 3 BÀI TOÁN KẾT CẤU NÂNG CAO (NGAY TẠI CỤM BẬT/TẮT BƯỚC 3)
# ==============================================================================
ADVANCED_MECHANICS_GUIDES: Dict[str, str] = {
    "timoshenko_rigid_zones": r"""
**1. Các thông số này là gì? (TCVN 5574:2018 §6.1.3, §8.2 & TCVN 9386:2012 §4.3.1)**
- **Biến dạng cắt Timoshenko ($\Phi = \frac{12 E I}{\kappa G A L_0^2}$):** Kể thêm độ võng/chuyển vị do ứng suất cắt trượt ngang tiết diện (với hệ số phân bố cắt $\kappa = 5/6$ cho tiết diện chữ nhật đặc, $\nu = 0.20$, $G = E_b / [2(1+\nu)]$). Khi thanh mảnh $\Phi \to 0$ sẽ tự trùng với dầm Euler–Bernoulli cổ điển.
- **Vùng nút cứng đầu thanh ($\rho_{rz} \in [0, 1]$):** Đoạn giao nhau thực tế giữa dầm và cột có độ cứng lớn hơn thân thanh ($a_i = \rho_{rz} \cdot h_{\text{gối},i}/2$, chiều dài làm việc tịnh $L_0 = L - a_i - a_j$). Giá trị $\rho_{rz} = 0.50$ được khuyến nghị cho khung BTCT (kể đến nứt và biến dạng cục bộ trong lõi nút, tương đương `Rigid-Zone Factor = 0.5` trong ETABS).

**2. Ảnh hưởng đến tính toán kết cấu như thế nào?**
- **Vùng nút cứng ($\rho_{rz} > 0$):** Rút ngắn chiều dài uốn $L_0 \Rightarrow$ làm khung **cứng hơn**, giảm chuyển vị ngang gió khoảng $5\% \div 15\%$, giảm nhẹ chu kỳ $T_1$ (nên có thể tăng nhẹ lực động đất), đồng thời tăng mô-men âm đầu gối tại tâm nút (giảm nhẹ mô-men giữa nhịp).
- **Biến dạng cắt Timoshenko ($\Phi > 0$):** Làm **mềm hơn** các cấu kiện cao/ngắn (dầm chuyển, cột ngắn, cổ móng thấp), phản ánh sát độ võng cắt và phân phối lại lực cắt vào các cấu kiện cứng chính xác hơn.

**3. Khi nào NÊN đưa vào tính toán / Khi nào KHÔNG CẦN (có thể bỏ qua)?**
- **NÊN BẬT khi:** Công trình có **dầm chuyển / dầm cao** ($h/L > 1/6$), **cột tiết diện lớn** ($h_c \ge 400\text{ mm}$), **cột ngắn / cổ móng ngắn** ($H/h_c < 4$), hoặc cần đối chiếu chuyển vị ngang sát thực tế với ETABS/SAP2000.
- **CÓ THỂ BỎ QUA (TẮT) khi:** Nhà phố thông thường nhịp $3.5 \div 5.5\text{ m}$, dầm mảnh ($h/L \le 1/10$), cột phổ biến $200\times 300\text{ mm}$ — chênh lệch nội lực chỉ khoảng $2\% \div 5\%$ và mô hình Euler–Bernoulli tâm-đến-tâm cho chuyển vị thiên về an toàn hơn.

**4. Yêu cầu cấu tạo kết cấu đặc biệt khi tính thông số này (TCVN 5574:2018)**
- Khi xét **Vùng nút cứng ($\rho_{rz} \ge 0.5$)**: Phải bảo đảm lõi nút giao dầm–cột đủ cứng và không nứt xé chéo — **duy trì liên tục cốt đai cột đi xuyên qua vùng nút dầm–cột**, neo đủ chiều dài thép dọc dầm ($l_{an}$) vào lõi cột (§10.3.2).
- Với **dầm cao / dầm chuyển ($\Phi$ lớn)**: Bố trí cốt đai kín 2–4 nhánh dày gần gối và dưới cột cấy (cốt treo), bố trí thêm **cốt thép cấu tạo mặt bên (cốt giá)** khi $h_w \ge 700\text{ mm}$ (§10.3.3) với khoảng cách $\le 400\text{ mm}$.
""",
    "rsa_cqc": r"""
**1. Các thông số này là gì? (TCVN 9386:2012 §4.3.3.3 & §3.2.2.2)**
- **Phổ phản ứng đa Mode (RSA):** Thay vì chỉ dùng 1 dạng dao động cơ bản như Lực ngang tương đương (ELF), RSA tính đóng góp của nhiều dạng dao động riêng ($k = 1..9$ từ Modal 3D) sao cho tổng khối lượng hữu hiệu tham gia $\sum M_{\text{eff},X}, \sum M_{\text{eff},Y} \ge 90\%$ (§4.3.3.3.1), mỗi mode lấy gia tốc phổ thiết kế $S_d(T_k)$.
- **Quy tắc tổ hợp CQC / SRSS & Tỷ số cản nhớt $\zeta$:** **CQC** dùng ma trận tương quan Wilson–Der Kiureghian $\rho_{ij}(\zeta)$ (mặc định $\zeta = 0.05 = 5\%$ cho BTCT toàn khối) — bắt buộc khi các mode gần chu kỳ hoặc liên kết xoắn ($T_j/T_i > 0.9$); **SRSS** ($\sqrt{\sum R_k^2}$) chỉ dùng khi các mode tách biệt hoàn toàn. Hệ số chuẩn hóa $k_{\text{scale}}$ bảo đảm lực cắt đáy RSA không nhỏ hơn $85\%$ lực cắt đáy ELF.

**2. Ảnh hưởng đến tính toán kết cấu như thế nào?**
- Phân bổ lại lực cắt tầng theo đúng đóng góp của các **mode bậc cao** (làm tăng tương đối nội lực ở các tầng trên so với phân bố tam giác ngược ELF) và bắt chính xác **tương tác tịnh tiến – xoắn 3D** khi mặt bằng lệch tâm.
- Tự động tổ hợp 2 phương vuông góc ($\max(1.0 E_X + 0.3 E_Y;\; 0.3 E_X + 1.0 E_Y)$ theo §4.3.3.5.2) rồi cộng thẳng vào bao nội lực dầm, cột 3D.

**3. Khi nào NÊN đưa vào tính toán / Khi nào KHÔNG CẦN (có thể bỏ qua)?**
- **NÊN BẬT khi:** Nhà có **mặt bằng không đối xứng / xoắn lớn** (lõi vách thang máy BTCT đặt sát biên, độ lệch tâm CM–CR > 10%), nhà **không đều đặn theo mặt đứng** (tầng trệt rất cao, giật lùi tầng, có tầng lửng lớn), chu kỳ $T_1 > \min(4 T_C, 2.0\text{ s})$, hoặc lập hồ sơ thẩm tra động đất 3D chuyên sâu.
- **CÓ THỂ BỎ QUA (TẮT) khi:** Nhà phố $\le 5$ tầng hình khối đều đặn, đối xứng tương đối, thỏa mãn điều kiện áp dụng phương pháp **Lực ngang tương đương (ELF — §4.3.3.2)** — ELF tính nhanh hơn và lực cắt đáy thiên về an toàn hơn.

**4. Yêu cầu cấu tạo kết cấu đặc biệt khi tính thông số này (TCVN 9386:2012 §5.4)**
- Áp dụng trọn bộ cấu tạo kháng chấn **DCM** (Cột khỏe–Dầm yếu, thắt đai dày vùng tới hạn $l_{cr}$, móc đai $135^\circ$, $\nu_d \le 0.65$).
- Nếu kết quả Modal/RSA cho thấy **mode xoắn chiếm ưu thế sớm** ($RZ > 30\%$ ở Mode 1–2): Phải tăng cường độ cứng chống xoắn ở các khung biên (tăng tiết diện/cốt thép cột biên, đóng kín hệ dầm biên, bố trí thép gia cường góc lỗ mở cầu thang/thang máy để đảm bảo sàn cứng làm việc đúng giả thiết Diaphragm).
""",
    "eccentric_fem_coords": r"""
**1. Thông số này là gì? (TCVN 5574:2018 §8.1.2.4)**
- **Tọa độ tâm cột thực SSOT & Mô-men giật cấp cột:** Thay vì đặt nút FEM tại giao điểm đường lưới trục, bộ giải lấy đúng **tâm cột thực đã ép biên** ($x_c = x_{\text{grid}} \pm d_x/2$, $y_c = y_{\text{grid}} \pm d_y/2$) và tự động kể thêm ngẫu lực giật cấp $\Delta M = N \cdot \Delta e$ khi cột giảm tiết diện lên tầng trên.
**2. Ảnh hưởng đến tính toán & Khi nào NÊN bật?**
- Nhịp tính toán tim–tim giảm thực tế $200\text{–}300\text{ mm}$ (giảm nhẹ mô-men nhịp dầm biên), phản ánh đúng hình học 3D & CAD thi công; khi cột đổi tiết diện mạnh giữa tầng 1 và tầng 2 (VD $250\times 400 \to 200\times 300$), ngẫu lực $\Delta M$ giúp thiết kế thép cột sát thực tế hơn.
- **Tắt (mặc định):** Lấy nhịp theo tim trục lưới (thiên về an toàn cho mô-men dầm và tương thích bộ bài toán mẫu truyền thống).
""",
    "short_column_fem_3d": r"""
**1. Thông số này là gì? (TCVN 9386:2012 §5.4.3 & TCVN 5574:2018)**
- **Cột ngắn chiếu nghỉ cầu thang ($H/2$):** Dầm chiếu nghỉ ngàm vào 2 cột biên làm giảm một nửa chiều cao tự do ($H_{\text{ngắn}} \approx H/2$), khiến độ cứng chống cắt tăng gấp $\sim 8$ lần và hút mạnh lực cắt ngang gió/động đất, dễ gây phá hoại cắt giòn chéo chữ X.
**2. Ảnh hưởng đến tính toán & Cấu tạo đặc biệt:**
- Chèn nút trung gian tại cao độ $z + H/2$ và thanh dầm chiếu nghỉ vào ma trận FEM 3D để lấy lực cắt thực $V_{\text{short}}$; bắt buộc thắt cốt đai dày $a100$ (móc $135^\circ$) suốt toàn bộ chiều cao cột ngắn.
""",
    "ssi_foundation_springs": r"""
**1. Thông số này là gì? (TCVN 9362:2012 §4.6 & TCVN 10304:2025)**
- **Tương tác Đất – Kết cấu (SSI — Gối lò xo đàn hồi 6 DOF):** Thay gối ngàm cứng tuyệt đối ở chân cột bằng lò xo đàn hồi $(K_x, K_y, K_z, K_{\theta x}, K_{\theta y}, K_{\theta z})$ suy từ mô-đun biến dạng nền $E_0$ (móng đơn/băng) hoặc độ cứng dọc trục/ngang nhóm cọc $EA/L$ (móng cọc ép).
**2. Ảnh hưởng đến tính toán & Khi nào NÊN bật?**
- Phản ánh lún lệch đàn hồi giữa cột giữa và cột biên, phân phối lại nội lực vào hệ dầm tầng 1 và giằng móng (tương đương mô hình SAFE/ETABS gán Area/Point Spring).
- **NÊN BẬT khi:** Nền đất trung bình–yếu dùng móng đơn/băng, hoặc muốn kiểm tra ảnh hưởng độ cứng đàn hồi đài cọc lên chuyển vị đỉnh gió.
""",
    "global_stability": r"""
**1. Các thông số này là gì? (TCVN 2737:2023 §5.1 • TCVN 9362:2012 §4.6.20 • TCVN 10304:2025 • TCVN 9386:2012 §4.4.2)**
- **$G_k$ (kN) & $M_{\text{giữ}} = 0.90 \cdot G_k \cdot (B/2)$:** Tổng tĩnh tải tiêu chuẩn toàn công trình nhân hệ số độ tin cậy bất lợi khi tải có lợi $\gamma_f = 0.90$ (bỏ qua hoàn toàn hoạt tải đứng để thiên an toàn).
- **$M_{\text{lật}} = \sum F_i (z_i + D_{f,\text{eff}})$ & $K_{\text{lật}} = M_{\text{giữ}} / M_{\text{lật}}$:** Hệ số an toàn chống lật toàn công trình quanh mép móng (yêu cầu $\ge 1.50$ với Gió ULS; $\ge 1.25$ với Động đất).
- **$K_{\text{trượt}} = F_{\text{giữ}} / V_{\text{đáy}}$:** Hệ số an toàn chống trượt ngang tổng thể (yêu cầu $\ge 1.30$ với Gió ULS; $\ge 1.15$ với Động đất), trong đó $F_{\text{giữ}}$ lấy từ ma sát đáy móng nông ($\mu = \tan(2\varphi/3)$) hoặc sức chịu tải ngang nhóm cọc, cộng thêm 30% áp lực đất bị động vách tầng hầm (nếu có).

**2. Ảnh hưởng đến tính toán kết cấu như thế nào?**
- Không làm thay đổi ma trận độ cứng FEM, mà thực hiện **kiểm soát trạng thái giới hạn cân bằng tĩnh học tổng thể (EQU)** cho toàn khối nhà theo cả 2 phương $X, Y$ và liên kết trực tiếp vào cổng kiểm duyệt **`QC-03`**.
- Nếu $K_{\text{lật}}$ hoặc $K_{\text{trượt}}$ không đạt, kỹ sư phải tăng chiều sâu chôn móng $D_f$, mở rộng móng/liên kết móng băng–móng bè, tăng số cọc hoặc thiết kế cọc chịu nhổ/ngang.

**3. Khi nào NÊN đưa vào tính toán / Khi nào KHÔNG CẦN (có thể bỏ qua)?**
- **NÊN BẬT khi:** Nhà phố **mảnh cao** (mặt tiền hẹp $B \le 4.0\text{ m}$, cao $5 \div 7$ tầng, tỷ số độ mảnh $H/B \ge 4$), công trình đứng **độc lập không có nhà kề che chắn gió** tại vùng gió mạnh (Vùng III–V), nền đất yếu dùng móng nông, hoặc nhà có tầng hầm/bán hầm chịu tải ngang lớn.
- **CÓ THỂ BỎ QUA (TẮT) khi:** Nhà thấp tầng ($1 \div 3$ tầng), tỷ lệ hình khối vững chắc ($H/B < 3$), nằm chen giữa khu đô thị kín gió (Vùng I–II) trên hệ móng cọc ép ngàm sâu.

**4. Yêu cầu cấu tạo kết cấu đặc biệt khi hệ số ổn định sát ngưỡng (TCVN 9362:2012 & TCVN 10304:2025)**
- Bắt buộc bố trí **hệ giằng móng / đà kiềng liên kết cứng toàn bộ các đài móng** theo 2 phương để huy động đồng thời trọng lượng toàn nhà chống lật và phân đều lực trượt ngang.
- Với **móng cọc ép**: Neo kỹ cốt thép râu đầu cọc ($\ge 40d$) vào đài cọc và bố trí **cốt thép lớp trên đài cọc** để cọc biên làm việc chịu kéo/nhổ khi có xu hướng lật.
- Với **móng nông / tầng hầm**: Đầm chặt đất lấp hố móng và đất sau vách hầm đạt độ chặt $K \ge 0.95$ để huy động đầy đủ sức kháng ma sát và đất bị động.
""",
}


# ==============================================================================
# C. THUYẾT MINH THAY SỐ ĐỘNG ĐẤT & 3 BÀI TOÁN NÂNG CAO (DÙNG CHUNG CHO 2D & 3D)
# ==============================================================================
def build_seismic_calc_memo_section(
    info: Any,
    full_building: Any = None,
    bundle: Any = None,
    mode: str = "2D",
) -> str:
    """
    Sinh trọn mục Thuyết minh Tính toán Động đất (TCVN 9386:2012) thay số chi tiết cho cả
    Thuyết minh Nội lực Khung phẳng 2D và Khung không gian 3D khi chế độ Động đất được bật.
    """
    eq_cfg = getattr(info, "seismic", None)
    inc_eq = bool(
        (full_building is not None and getattr(full_building, "include_seismic", False))
        or (bundle is not None and getattr(getattr(bundle, "config", None), "include_seismic", False))
        or (eq_cfg is not None and getattr(eq_cfg, "enabled", False))
    )
    if not inc_eq or eq_cfg is None:
        return ""

    eq_sm = (getattr(full_building, "seismic_summary", None) or {}) if full_building is not None else {}
    modal = (getattr(full_building, "modal_analysis", None) or {}) if full_building is not None else {}

    gt = str(getattr(eq_cfg, "ground_type", "C") or "C")
    gp = SEISMIC_GROUND_PARAMS.get(gt, SEISMIC_GROUND_PARAMS["C"])
    imp_cls = str(getattr(eq_cfg, "importance_class_eq", "II") or "II")
    gamma_i = float((SEISMIC_IMPORTANCE_CLASSES.get(imp_cls) or {}).get("gamma_I", 1.0))
    agr = float(getattr(eq_cfg, "agR_g", 0.0806) or 0.0806)
    ag_g = round(gamma_i * agr, 4)
    ag_s = round(ag_g * float(gp["S"]), 4)
    dc = str(getattr(eq_cfg, "ductility_class", "DCM") or "DCM")
    q_val = float(eq_sm.get("q_factor", getattr(eq_cfg, "behavior_factor_q", 3.0)) or 3.0)
    psi2 = float(getattr(eq_cfg, "psi_2", 0.30) or 0.30)
    phi_eq = float(getattr(eq_cfg, "phi_eq", 0.80) or 0.80)
    ea_pct = float(getattr(eq_cfg, "eccentricity_ratio", 0.05) or 0.05) * 100.0

    zone_eval = (
        "Động đất rất yếu ($a_g \\cdot S \\le 0.04g$ — không bắt buộc theo §3.2.1)"
        if ag_s <= 0.04
        else (
            "Động đất yếu ($0.04g < a_g \\cdot S \\le 0.08g$ — cho phép DCL hoặc tính DCM thiên an toàn)"
            if ag_s <= 0.08
            else "Động đất trung bình/mạnh ($a_g \\cdot S > 0.08g$ — BẮT BUỘC thiết kế kháng chấn DCM theo §3.2.1)"
        )
    )

    lines: List[str] = [
        "",
        f"#### THUYẾT MINH TÍNH TOÁN TẢI TRỌNG ĐỘNG ĐẤT ({mode} — TCVN 9386:2012)",
        f"1. **Thông số địa chấn đầu vào & Đánh giá ngưỡng áp dụng (TCVN 9386:2012 §3.2.1 & Phụ lục H):**",
        f"   - Địa bàn: **{getattr(eq_cfg, 'region_key', info.location)}** $\\Rightarrow a_{{gR}} = {agr:.4f}g$; "
        f"Cấp tầm quan trọng **{imp_cls}** ($\\gamma_I = {gamma_i:.2f}$) $\\Rightarrow a_g = \\gamma_I \\cdot a_{{gR}} = \\mathbf{{{ag_g:.4f}g}}$.",
        f"   - Nền đất loại **{gt}**: $S = {gp['S']:.2f}$, $T_B = {gp['TB']:.2f}\\text{{ s}}$, $T_C = {gp['TC']:.2f}\\text{{ s}}$, $T_D = {gp['TD']:.2f}\\text{{ s}}$ "
        f"$\\Rightarrow a_g \\cdot S = \\mathbf{{{ag_s:.4f}g}}$ — *{zone_eval}*.",
        f"   - Cấp dẻo kết cấu: **{dc}**, hệ số ứng xử $q = \\mathbf{{{q_val:.2f}}}$; hệ số tổ hợp khối lượng hoạt tải $\\psi_2 = {psi2:.2f}$, $\\varphi = {phi_eq:.2f}$ ($\\psi_{{Ei}} = \\varphi \\cdot \\psi_2 = {phi_eq * psi2:.2f}$); độ lệch tâm ngẫu nhiên $e_a = \\pm {ea_pct:.0f}\\% L_i$ (§4.3.2).",
        "2. **Công thức tính Lực cắt đáy & Tổ hợp tải trọng đặc biệt Động đất (§4.3.3.2 & §3.2.4):**",
        r"   - Lực cắt đáy toàn nhà: $F_b = S_d(T_1) \cdot m \cdot \lambda$ (với $m = \sum(G_{k,i} + \psi_{Ei} Q_{k,i})/g$, $\lambda = 0.85$ nếu $T_1 \le 2 T_C$ và nhà $> 2$ tầng, ngược lại $\lambda = 1.0$); phân bố lực tầng $F_i = F_b \cdot \frac{z_i m_i}{\sum z_j m_j}$.",
        f"   - Tổ hợp đặc biệt áp dụng cho mô hình **{mode}**: "
        + (
            r"`EQ-1..8` theo quy tắc $1.0 E_X \pm 0.3 E_Y$ và $0.3 E_X \pm 1.0 E_Y$ (§4.3.3.5.2): $G_k + \psi_2 Q_k \pm E_d$ (có mô-men xoắn ngẫu nhiên $M_{a,i} = F_i \cdot e_{a,i}$)."
            if mode == "3D"
            else r"`EQ-1 / EQ-2`: $G_k + \psi_2 Q_k \pm E_d$ tác dụng đồng thời trong mặt phẳng khung phẳng 2D."
        ),
    ]

    if eq_sm.get("enabled"):
        fb_x = float(eq_sm.get("Fb_X_kN", 0.0) or 0.0)
        fb_y = float(eq_sm.get("Fb_Y_kN", 0.0) or 0.0)
        t1_x = float(eq_sm.get("T1_X_s", 0.0) or 0.0)
        t1_y = float(eq_sm.get("T1_Y_s", 0.0) or 0.0)
        dr_r = float(eq_sm.get("max_dr_nu_ratio", 0.0) or 0.0)
        dr_lim = float(eq_sm.get("limit_ratio", 0.005) or 0.005)
        dr_ok = bool(eq_sm.get("drift_ok", True))
        th_max = float(eq_sm.get("max_theta", 0.0) or 0.0)
        pd_ok = bool(eq_sm.get("pdelta_ok", True))
        lines.extend(
            [
                "3. **Kết quả phân tích Động đất, Kiểm tra Chuyển vị lệch tầng (§4.4.3.2) & Hiệu ứng $P-\\Delta$ (§4.4.2.2):**",
                f"   - Chu kỳ sử dụng: $T_{{1X}} = {t1_x:.3f}\\text{{ s}}$, $T_{{1Y}} = {t1_y:.3f}\\text{{ s}}$ $\\Rightarrow$ "
                f"Lực cắt đáy thiết kế: $F_{{bX}} = \\mathbf{{{fb_x:,.1f}\\text{{ kN}}}}$, $F_{{bY}} = \\mathbf{{{fb_y:,.1f}\\text{{ kN}}}}$.",
                f"   - Kiểm tra độ lệch tầng động đất: $\\max(d_r \\cdot \\nu / h) = \\mathbf{{{dr_r:.4f}}} {'\\le' if dr_ok else '>'} {dr_lim:.4f}$ "
                f"($d_r = q \\cdot d_{{el}}$, hệ số chiết giảm $\\nu = {float(getattr(eq_cfg, 'drift_nu', 0.50)):.2f}$) $\\Rightarrow$ **{'✅ ĐẠT' if dr_ok else '❌ KHÔNG ĐẠT'}**.",
                f"   - Kiểm tra độ nhạy bậc hai $P-\\Delta$: $\\theta_{{\\max}} = \\frac{{P_{{tot}} \\cdot d_r}}{{V_{{tot}} \\cdot h}} = \\mathbf{{{th_max:.4f}}}$ $\\Rightarrow$ "
                + (
                    "**✅ $\\theta \\le 0.10$ — Được bỏ qua hiệu ứng $P-\\Delta$**."
                    if th_max <= 0.10
                    else (
                        f"**⚠️ $0.10 < \\theta \\le 0.20$ — Đã tự động nhân hệ số khuếch đại $\\frac{{1}}{{1-\\theta}} = {1.0/max(1.0-th_max, 0.5):.3f}$ vào nội lực động đất**."
                        if pd_ok
                        else "**❌ $\\theta > 0.20$ — Vượt giới hạn ổn định $P-\\Delta$, cần tăng độ cứng khung/vách!**"
                    )
                ),
            ]
        )

    if mode == "3D" and modal.get("ok"):
        lines.append(
            f"   - **Dao động riêng 3D (Modal Eigenvalue):** $T_1 = {float(modal.get('T1_s', 0.0)):.3f}\\text{{ s}}$, "
            f"$T_2 = {float(modal.get('T2_s', 0.0)):.3f}\\text{{ s}}$, $T_3 = {float(modal.get('T3_s', 0.0)):.3f}\\text{{ s}}$ "
            f"(Tổng KL hữu hiệu $\\sum UX = {float(modal.get('sum_UX_pct', 0.0)):.1f}\\%$, $\\sum UY = {float(modal.get('sum_UY_pct', 0.0)):.1f}\\%$, $\\sum RZ = {float(modal.get('sum_RZ_pct', 0.0)):.1f}\\%$). "
            + (
                f"Độ lệch Tâm khối lượng CM – Tâm cứng CR tầng điển hình: $e_x = {modal['cm_cr_rows'][0]['ex_pct']:.1f}\\%$, $e_y = {modal['cm_cr_rows'][0]['ey_pct']:.1f}\\%$."
                if modal.get("cm_cr_rows")
                else ""
            )
        )

    lines.extend(
        [
            "4. **Ảnh hưởng lên cốt thép & Yêu cầu cấu tạo kết cấu đặc biệt khi tính Động đất (TCVN 9386:2012 §5.4 — DCM):**",
            "   - **Ảnh hưởng nội lực & thép:** Xuất hiện mô-men dương $M^+$ đảo dấu tại gối dầm (yêu cầu thép dưới gối $A_{s,\\text{dưới}} \\ge 0.5\\,A_{s,\\text{trên}}$ chạy suốt neo vào cột); tăng mô-men uốn 2 phương & lực cắt cột biên; có thể gây kéo nhổ cọc biên.",
            "   - **Cấu tạo bắt buộc DCM:** Thỏa mãn Cột khỏe – Dầm yếu ($\\sum M_{Rc} \\ge 1.3 \\sum M_{Rb}$), tỷ số nén cột $\\nu_d \\le 0.65$; thắt cốt đai dày móc **$135^\\circ$** trong vùng tới hạn $l_{cr}$ đầu dầm & hai đầu cột, duy trì đai cột đi xuyên nút dầm–cột, **không nối chồng thép dọc** trong $l_{cr}$, và liên kết giằng móng 2 phương chống dịch chuyển ngang.",
            "   - *Ký hiệu:* $a_{gR}, a_g$: gia tốc nền tham chiếu và thiết kế; $S, T_B, T_C, T_D$: tham số phổ nền đất; $q$: hệ số ứng xử tiêu tán năng lượng; $S_d(T_1)$: gia tốc phổ thiết kế; $d_r = q \\cdot d_{el}$: chuyển vị lệch tầng thiết kế; $\\theta$: hệ số nhạy $P-\\Delta$.",
        ]
    )
    return "\n".join(lines)


def build_advanced_mechanics_memo_section(
    info: Any,
    full_building: Any = None,
    mode: str = "2D",
) -> str:
    """
    Sinh trọn mục Thuyết minh chi tiết cho các Bài toán Kết cấu Nâng cao đang bật (Timoshenko & Vùng nút cứng,
    Phổ phản ứng đa Mode RSA–CQC/SRSS, Ổn định Chống lật & Chống trượt tổng thể) để chèn vào cả Thuyết minh 2D & 3D.
    """
    adv_opts = (getattr(full_building, "advanced_options", None) or {}) if full_building is not None else {}
    en_tim = bool(adv_opts.get("enable_timoshenko_rigid_zones", getattr(info, "enable_timoshenko_rigid_zones", False)))
    rz_f = float(adv_opts.get("rigid_zone_factor", getattr(info, "rigid_zone_factor", 0.50)) or 0.50)
    rsa_res = (getattr(full_building, "rsa_analysis", None) or {}) if full_building is not None else {}
    en_rsa_flag = bool(adv_opts.get("enable_seismic_rsa_cqc", getattr(info, "enable_seismic_rsa_cqc", False)))
    stab_res = (getattr(full_building, "stability_summary", None) or {}) if full_building is not None else {}

    ssi_res = adv_opts.get("ssi_summary") or {}
    sc_res = adv_opts.get("short_col_summary") or {}
    step_res = adv_opts.get("step_ecc_summary") or {}
    has_any = (
        en_tim
        or bool(rsa_res.get("ok"))
        or (en_rsa_flag and mode == "2D" and bool(getattr(getattr(info, "seismic", None), "enabled", False)))
        or bool(stab_res.get("enabled"))
        or bool(ssi_res.get("enabled"))
        or bool(sc_res.get("enabled"))
        or bool(step_res.get("enabled"))
    )
    if not has_any:
        return ""

    lines: List[str] = [
        "",
        f"#### THUYẾT MINH CÁC BÀI TOÁN KẾT CẤU NÂNG CAO ĐÃ KÍCH HOẠT ({mode} — CHUẨN TCVN)",
    ]

    # 1. Timoshenko & Rigid End-Zones
    if en_tim:
        lines.append("")
        lines.append(
            build_timoshenko_rigid_zone_memo(
                enabled=True,
                rigid_zone_factor=rz_f,
                sample_beam_b_mm=int(info.preliminary.main_beam_b_mm),
                sample_beam_h_mm=int(info.preliminary.main_beam_h_mm),
                sample_beam_L_m=float(max(info.grid.x_spans_m or [4.5])),
                sample_col_h_mm=int(info.preliminary.col_h_mm),
            )
        )
        lines.extend(
            [
                "- **Ảnh hưởng đến kết cấu & Lưu ý cấu tạo đặc biệt (TCVN 5574:2018 §10.3.2–10.3.3):**",
                "  - Vùng nút cứng ($\\rho_{rz} > 0$) rút ngắn nhịp làm việc $L_0$, giảm chuyển vị ngang $5\\% \\div 15\\%$ nhưng đòi hỏi **cốt đai cột phải đi liên tục xuyên lõi nút dầm–cột** và neo đủ chiều dài thép dầm $l_{an}$ để nút không bị nứt xé chéo.",
                "  - Biến dạng cắt Timoshenko ($\\Phi > 0$) phản ánh đúng độ mềm cắt của dầm cao/dầm chuyển/cột ngắn; với cấu kiện $h_w \\ge 700\\text{ mm}$ cần bố trí cốt đai kín 2–4 nhánh dày gần gối và cốt giá mặt bên.",
            ]
        )

    # 2. RSA – CQC / SRSS
    if rsa_res.get("ok"):
        lines.append("")
        lines.append(str(rsa_res.get("memo_md", "")))
        lines.extend(
            [
                "- **Ảnh hưởng đến kết cấu & Lưu ý cấu tạo đặc biệt (TCVN 9386:2012 §5.4):**",
                "  - Phổ đa mode RSA phân bố lại lực cắt tầng theo các dạng dao động bậc cao và dạng xoắn 3D (đã hợp nhất trực tiếp $G_k + \\psi_2 Q_k \\pm E_{\\text{RSA}}$ vào bao nội lực dầm, cột 3D); khi mode xoắn xuất hiện sớm cần tăng độ cứng chống xoắn ở khung biên và bố trí thép gia cường quanh lỗ mở sàn.",
            ]
        )
    elif en_rsa_flag and mode == "2D" and bool(getattr(getattr(info, "seismic", None), "enabled", False)):
        lines.extend(
            [
                "",
                "**Phân tích Phổ phản ứng đa Mode RSA – CQC / SRSS (TCVN 9386:2012 §4.3.3.3):**",
                "- Công tắc RSA đa mode đang **BẬT** — bài toán RSA 3D (tổ hợp CQC/SRSS trên nền Modal Eigenvalue 3D với $\\sum M_{\\text{eff}} \\ge 90\\%$) được giải trực tiếp tại **Tab Khung không gian 3D**; tại mô hình Khung phẳng 2D hiện sử dụng phương pháp Lực ngang tương đương (ELF) theo từng phương độc lập.",
            ]
        )

    # 3. Ổn định Chống lật & Chống trượt tổng thể
    if stab_res.get("enabled"):
        lines.append("")
        lines.append(str(stab_res.get("memo_md", "")))
        lines.extend(
            [
                "- **Ảnh hưởng đến kết cấu & Lưu ý cấu tạo đặc biệt (TCVN 9362:2012 & TCVN 10304:2025):**",
                "  - Kiểm soát trạng thái giới hạn cân bằng tĩnh học tổng thể (EQU) cho toàn khối công trình (đồng bộ vào cổng `QC-03`). Khi hệ số $K_{\\text{lật}}$ hoặc $K_{\\text{trượt}}$ sát ngưỡng: bắt buộc liên kết cứng toàn bộ đài móng bằng hệ giằng móng 2 phương, neo thép râu đầu cọc $\\ge 40d$ + bố trí lưới thép lớp trên đài cọc chống kéo/nhổ, và đầm chặt đất lấp hố móng/sau vách hầm ($K \\ge 0.95$).",
            ]
        )

    # 4. Tâm cột thực SSOT & Giật cấp cột
    if step_res.get("enabled") and step_res.get("memo_md"):
        lines.append("")
        lines.append(str(step_res["memo_md"]))
    # 5. Cột ngắn chiếu nghỉ H/2
    if sc_res.get("enabled") and sc_res.get("memo_md"):
        lines.append("")
        lines.append(str(sc_res["memo_md"]))
    # 6. Tương tác Đất – Kết cấu SSI
    if ssi_res.get("enabled") and ssi_res.get("memo_md"):
        lines.append("")
        lines.append(str(ssi_res["memo_md"]))

    return "\n".join(lines)
