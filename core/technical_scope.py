"""Nội dung Sổ tay Hướng dẫn 6 bước (kèm Động đất/Modal) & Tuyên bố Phạm vi áp dụng / Miễn trừ trách nhiệm kỹ thuật."""

from __future__ import annotations

GUIDE_6_STEPS_MD: str = r"""
#### 1️⃣ Quy ước giao diện, Thao tác bản vẽ & Quản lý dự án
- **Ký hiệu màu sắc:** `✍️` **Người dùng nhập / chọn** • `🤖` **Hệ thống tự tính** • `📌` **Đối chiếu TCVN**.
- **Trạng thái thanh quy trình:** `✅` Đã tính xong & đồng bộ • `🔵` Bước đang mở • `⚠️` Thông số bước trước vừa đổi, cần bấm xác nhận/chạy lại để đồng bộ • `🔒` Chưa mở khóa (hoàn tất bước trước).
- **Khóa khung nhìn 2D/3D & Bảng dữ liệu:** Mọi biểu đồ Plotly, mô hình 3D Three.js và bảng dữ liệu mặc định **khóa cuộn** để cuộn trang mượt mà — **Click / Double-click** vào khung để mở zoom/xoay, nhấn **`Esc`** hoặc click ra ngoài để khóa lại.
- **Lưu / Mở dự án (`.boq` / `.json`) & Chế độ Test tự động:** Dùng thanh bên trái (**💾 Quản lý Dự án**) để tự đặt tên và lưu file `.boq` riêng (tương thích mở lại cả `.json` cũ), tạo dự án mới hoặc bấm **🧪 Chạy Test tự động 6 bước** để kiểm chứng trọn quy trình bằng bộ giải thật rồi **Tắt Test / Trở về ban đầu** khi xong.

---

#### 2️⃣ Quy trình thiết kế chuẩn 6 bước (TCVN 5574:2018 • 2737:2023 • 9386:2012 • 9362:2012 • 10304:2025 • TT 34/2026)
1. **Bước 1 — Thông tin Dự án, Địa chất, Mặt bằng từng tầng & Phần ngầm:**
   - **Tab 1.1 Thông tin & Lưới trục:** Nhập số tầng cao (1–7), Cấp công trình (tự phân cấp theo **TT 34/2026/TT-BXD**), bước nhịp trục `X; Y`, chiều cao tầng và bật **Tầng hầm / Bán hầm BTCT** (nếu có — tự đồng bộ đốt cột hầm `CH-...` thay cho Cổ móng `CM-...` và Sàn nắp hầm `±0.000`).
   - **Tab 1.2–1.3 Vật liệu & Địa chất – Móng:** Chọn cấp bê tông/thép (TCVN 5574:2018), nền đất (TCVN 9362:2012) và giải pháp **Móng đơn / Móng băng / Móng cọc ép** (TCVN 10304:2025).
   - **Tab 1.4 Mặt bằng Dầm – Sàn – Cột – Cầu thang – Thang máy – Dầm chuyển:** Bố trí tiết diện từng tầng, dầm phụ `DP`, ban công, **Ô cầu thang bộ** (5 dạng — tự nhận diện **Cột ngắn chiếu nghỉ**), **Thang máy gia đình** (`khung_btct` hoặc lõi `vach_btct`), **Cột cấy trên dầm chuyển**.
   - **Tab 1.5–1.6 Phần ngầm & Sơ bộ toàn nhà:** Chỉnh mặt bằng móng/lệch tâm ranh đất, giằng móng, đà kiềng/dầm nắp hầm `DK-...`, vách hầm/chống đẩy nổi, kiểm tra mô hình **3D Three.js** và bấm xác nhận sang Bước 2.
2. **Bước 2 — Tải trọng & Sơ đồ Truyền tải 4 cấp (5 tab tuần tự):**
   - **Tab 2.1–2.2 Sàn & Tường:** Khai báo lớp hoàn thiện (Preset chuẩn/WC/Ban công/Mái), Sàn Tầng 1 / Sàn nắp hầm `±0.000`, tường xây trên dầm & tường ngăn trên sàn, tải tập trung đặc biệt và hệ số giảm hoạt tải theo số tầng $\psi_n$.
   - **Tab 2.3 Tải trọng Gió (TCVN 2737:2023):** Vùng gió, Địa hình, $\gamma_n$, hệ số giật $G_f$, tường chắn mái, che chắn gió hông nhà phố và tự cộng tải gió **phần nổi bán hầm**.
   - **Tab 2.4 Tải trọng Động đất (TCVN 9386:2012):** Tra gia tốc nền $a_{gR}$ theo địa bàn (Phụ lục H), tự gợi ý loại nền đất `A–E` từ địa chất Bước 1, chọn cấp tầm quan trọng $\gamma_I$, cấp dẻo `DCL/DCM` & hệ số ứng xử $q$, dựng phổ phản ứng đàn hồi $S_e(T)$ & thiết kế $S_d(T)$, khối lượng hữu hiệu tầng $m_i = (G_{k,i} + \psi_{Ei} Q_{k,i})/g$, lực cắt đáy $F_b$ và mô-men xoắn ngẫu nhiên $e_{ai} = \pm 0.05 L_i$.
   - **Tab 2.5 Sơ đồ Truyền tải 4 cấp:** Soi mặt bằng truyền tải 45°, diện truyền cột, mặt đứng truyền tải đảm bảo **sai số bảo toàn $|\Delta| \approx 0$ kN**.
3. **Bước 3 — Phân tích Nội lực FEM (2D & 3D), Dao động riêng Modal & Chọn Phương án:**
   - Có công tắc **Bật/Tắt Gió (TCVN 2737:2023)** và **Bật/Tắt Động đất (TCVN 9386:2012)** đồng bộ cho cả 2D và 3D.
   - **Tab 3.1 Khung phẳng 2D:** Giải toàn bộ khung X, khung Y, dầm phụ DP, đốt `CM/CH` và `DK`; tổ hợp `ULS-1..7` & tổ hợp đặc biệt `EQ-1/EQ-2` (kèm khuếch đại $P-\Delta$ khi $0.10 < \theta \le 0.20$), **Kiểm chứng FEM 6 lớp** (gồm phản lực lò xo vách hầm) & **Thuyết minh thay số 2D**.
   - **Tab 3.2 Khung không gian 3D (6 DOF/nút, 12×12) & Modal Eigenvalue 3D:** Liên kết toàn nhà có **Sàn cứng Rigid Diaphragm** (kể cả tầng 0), **xoắn St. Venant $GJ/L$**, lò xo vách hầm 2 phương + áp lực đất/nước ngầm, lõi vách `vach_btct`, **Bộ giải Dao động riêng Modal 3D** ($T_1, T_2, T_3$, $\sum M_{\text{eff}} = 100\%$, tọa độ **Tâm khối lượng CM – Tâm cứng CR**), 8 tổ hợp động đất vuông góc `EQ-1X..4Y` ($\pm 1.0 E_x \pm 0.3 E_y$ & $\pm 0.3 E_x \pm 1.0 E_y$) + xoắn ngẫu nhiên $e_{ai}$, kiểm tra lệch tầng động đất $d_r\nu$ & $P-\Delta$ ($\theta$), cùng **Sub-tab Thuyết minh 3D (Thẩm tra)**.
   - **Tab 3.3 Đối chiếu 2D vs 3D & Chọn nguồn nội lực:** So sánh biểu đồ % sai khác, chuyển vị 2D vs 3D, lọc cấu kiện lệch $\ge 10\%$ & **chọn nguồn nội lực (2D hoặc 3D)** truyền sang Bước 4–6.
4. **Bước 4 — Thiết kế & Kiểm tra Cốt thép (TCVN 5574:2018 & Kháng chấn DCM):**
   - Chạy đồng bộ 1 chạm cho **Bản sàn (độ võng theo độ cong trước/sau nứt §8.2.3 & nứt $a_{crc}$)**, **Dầm khung/liên tục/đà kiềng (`DK-...`, hợp nhất xoắn 3D `T_max_kNm` & xoắn ban công)**, **Cột khung (nén lệch tâm xiên 2 phương, nhánh kéo $N < 0$, Cột ngắn chiếu nghỉ $1.5V$, kiểm tra kháng chấn DCM: Cột khỏe–Dầm yếu $\sum M_{Rc} \ge 1.3\sum M_{Rb}$ & $\nu_d \le 0.65$)**, **Cổ móng / Cột hầm (`CM`/`CH`)**, **Móng đơn/băng/cọc ép (TCVN 10304:2025: hiệu ứng nhóm, nhổ, ngang, lún khối móng quy ước, lệch tâm giằng móng)**, **Cầu thang 5 dạng** và **Tầng hầm / Vách chắn đất / Chống đẩy nổi**.
   - Hỗ trợ **ghi đè tự chọn thép** và kiểm tra lại trực tiếp (kèm bản vẽ mặt cắt 2D & thuyết minh từng cấu kiện).
5. **Bước 5 — Bóc tách Khối lượng (BOQ), Bảng Thống kê Thép (BBS) & Cắt thép 11.7m:**
   - Tổng hợp đồng bộ Bê tông, Ván khuôn, Cốt thép (trừ lỗ cầu thang/thang máy, khử chồng lấn hố hầm/BT lót, tách sạch đà kiềng/giằng móng) và **tối ưu cắt thép cây 11.7m** kèm dự toán so sánh phương án.
6. **Bước 6 — Cổng QA/QC Gatekeeper (8 tiêu chí) & Xuất Hồ sơ Thiết kế hoàn chỉnh:**
   - Kiểm tra **Cổng thẩm tra QA/QC** (`QC-01` → `QC-08`, gồm cả cân bằng toàn bộ khung 2D/3D, lệch tầng gió & động đất $d_r\nu / P-\Delta$, nứt sàn, lún/lệch tâm móng, khớp BOQ ↔ BBS) trước khi xuất đồng bộ **Word (`.docx`)**, **PDF (`.pdf`)**, **Excel BOQ/BBS (`.xlsx`)** và **AutoCAD DXF (`.dxf`)**.
7. **Quản Lý & Nghiệm Thu Công trình (Đặt cuối Bước 6 — Luôn mở khóa, hỗ trợ 2 chế độ: Quản lý trực tiếp công trình mới hoặc Đồng bộ sau 6 bước):**
   - **Nhật ký thi công (Phụ lục IIa NĐ 06/2021/NĐ-CP & NĐ 35/2023):** Ghi nhật ký hàng ngày kèm **Chấm nhân công theo tổ đội** và **Vật tư nhập trong ngày** (CO/CQ, tự động đối chiếu lũy kế Bê tông/Thép vs BOQ Bước 5).
   - **Bộ Hồ sơ Nghiệm thu Nhà dân dụng (NĐ 06/2021, TT 10/2021, TCVN 4453:1995, TCVN 3118:2022):** Tự sinh biên bản vật liệu đầu vào, công việc từng tầng, giai đoạn & hoàn thành đưa vào sử dụng + Sổ mẫu nén bê tông R7/R28.
   - **Quản lý Hợp đồng & Thanh toán (NĐ 37/2015, NĐ 50/2021, TT 02/2023/TT-BXD & TT 34/2026):** Hợp đồng gốc, phụ lục phát sinh tăng/giảm, tiến độ thanh toán gắn mốc nghiệm thu, thời hạn bảo hành tối thiểu và xuất trọn bộ Word/Excel/ZIP.

---

#### 3️⃣ Vòng lặp xử lý khi hệ thống báo cấu kiện KHÔNG ĐẠT (`❌` / `⚠️`)
1. **Đọc chẩn đoán đầu Bước 4:** Xem danh sách cấu kiện không đạt (TTGH1 bền, TTGH2 võng/nứt/chuyển vị hoặc kháng chấn DCM) kèm nguyên nhân và tiết diện đề xuất.
2. **Đồng bộ ngược về Bước 1:** Chấp nhận kích thước đề xuất (hoặc chọn kích thước mới) và bấm **🔄 Áp dụng nâng kích thước & Đồng bộ về Bước 1**.
3. **Giải lại Bước 3 (2D/3D) → Chạy lại Bước 4:** Cập nhật độ cứng/nội lực mới cho đến khi đạt **100% ĐẠT**, sau đó sang **Bước 5–6** xuất hồ sơ.

| Tình huống cảnh báo thường gặp | Cách xử lý kỹ thuật khuyến nghị |
| :--- | :--- |
| **Bản sàn võng (sau nứt §8.2.3) hoặc nứt $a_{crc}$** | Tăng chiều dày sàn `10–20 mm`, tăng cấp bê tông hoặc chèn thêm **dầm phụ DP** ở Bước 1. |
| **Dầm thiếu bền uốn/cắt/xoắn hoặc võng-nứt SLS** | Tăng chiều cao $h$ thêm `50–100 mm`; nếu cắt/xoắn 3D lớn thì tăng bề rộng $b$ lên `250–300 mm`. |
| **Cảnh báo neo thép gối dầm vào cột biên 200mm** | Hạ đường kính thanh gối xuống `≤ Ø16` (tăng số thanh) hoặc mở rộng cạnh cột biên lên `≥ 250 mm`. |
| **Cột vượt $\nu_d > 0.65$, lệch tâm xiên, SCWB $< 1.3$ hoặc Cột ngắn** | Tăng tiết diện cột theo phương mô-men lớn / nâng mác BT (`B25 → B30`); cột ngắn chiếu nghỉ giữ đai `a100` suốt chiều cao thân. |
| **Chuyển vị gió $> H/500$, động đất $d_r\nu > 0.005h$ hoặc $\theta_{P\Delta} > 0.20$** | Tăng độ cứng cột/dầm khung theo phương yếu, kiểm tra che chắn gió hông (Bước 2) và giảm lệch tâm **CM–CR** 3D. |
| **Móng / Bán hầm không đạt nhóm cọc, chọc thủng hoặc đẩy nổi ($K_{\text{đn}} < 1.15$)** | Mở rộng đài/tăng chiều cao $H$, tăng số cọc hoặc bật **cọc neo chống nổi / tăng dày bản đáy hầm** tại Tab 1.5. |
"""

TECHNICAL_SCOPE_DISCLAIMER_MD: str = r"""
#### 1. Phạm vi áp dụng kỹ thuật
- Ứng dụng **`nhapho_struct_boq`** phục vụ **tính toán kết cấu, thiết kế cốt thép, bóc tách khối lượng (BOQ/BBS 11.7m) và lập thuyết minh sơ bộ/kỹ thuật** cho công trình **nhà ở riêng lẻ, nhà phố, biệt thự khung BTCT đổ toàn khối quy mô thấp tầng (1–7 tầng)**, có hoặc không có bán hầm/tầng hầm 1 tầng, thang bộ, thang máy gia đình và cột cấy cục bộ.
- Hệ tiêu chuẩn tham chiếu: **TCVN 5574:2018**, **TCVN 2737:2023**, **TCVN 9386:2012**, **TCVN 9362:2012**, **TCVN 10304:2025**, **TT 34/2026/TT-BXD** và **TT 12/2021/TT-BXD**.

#### 2. Các giả định mô hình & Giới hạn ngoài phạm vi tự động
- **Mô hình phân tích khung:** Mặc định sử dụng phần tử thanh tuyến tính đàn hồi Euler–Bernoulli (2D 3 DOF/nút & 3D 6 DOF/nút), sàn cứng tuyệt đối trong mặt bằng (`Rigid Diaphragm`) và chiết giảm độ cứng quy ước ($0.5\,E_b I_b$, $0.7\,E_b I_c$) khi kiểm tra chuyển vị/dao động riêng; hỗ trợ **công tắc Bật/Tắt nâng cao** xét **Biến dạng cắt Timoshenko & Vùng nút cứng** (TCVN 5574:2018 & TCVN 9386:2012 §4.3.1) và **Ổn định Chống lật/Chống trượt tổng thể** (TCVN 2737:2023 §5.1, TCVN 9362:2012, TCVN 10304:2025).
- **Tải trọng Động đất:** Mặc định áp dụng phương pháp **Lực ngang tương đương (ELF)** kết hợp Modal Eigenvalue 3D; hỗ trợ **công tắc Bật/Tắt Phổ phản ứng đa Mode RSA – CQC / SRSS** (TCVN 9386:2012 §4.3.3.3, chặn dưới $\ge 85\%\,F_b$). Chưa áp dụng phân tích lịch sử thời gian phi tuyến cho công trình cao tầng, siêu phức tạp.
- **Hạng mục KHÔNG triển khai thiết kế cốt thép tự động:**
  - **Lõi vách thang máy BTCT (`vach_btct`)** chỉ được mô phỏng đóng góp độ cứng ngang/xoắn trong mô hình FEM 2D/3D, **không tự động thiết kế cốt thép vách lõi** — kỹ sư chủ trì tự triển khai chi tiết vách lõi theo TCVN 5574:2018 & TCVN 9386:2012.
  - Không áp dụng trực tiếp cho nhà cao tầng ($\ge 8$ tầng), sàn phẳng không dầm, sàn dự ứng lực, kết cấu thép/liên hợp, hố đào sâu nhiều tầng hầm cần tường vây/cừ Larsen chống giữ, hoặc nền đất địa chất phức tạp (hang karst, trượt lở, hóa lỏng).

#### 3. Miễn trừ trách nhiệm & Quyền sử dụng
- **Phát hành hoàn toàn miễn phí cho cộng đồng kỹ sư & người dùng** (không thu phí bản quyền) bởi **CÔNG TY TNHH THIẾT KẾ VÀ THI CÔNG XÂY DỰNG NGUYỄN GIA — KS. Nguyễn Quang Minh**.
- Kết quả tính toán, bản vẽ sơ họa DXF và bảng BOQ/BBS mang tính **công cụ hỗ trợ chuyên môn**. Trước khi phê duyệt hoặc đưa ra thi công thực tế, **kỹ sư chủ trì thiết kế có chứng chỉ hành nghề** bắt buộc phải tự kiểm tra lại số liệu địa chất khảo sát thực tế, các giả định tải trọng, chi tiết cấu tạo nối/neo thép và chịu hoàn toàn trách nhiệm pháp lý đối với hồ sơ thiết kế do mình ký ban hành.
"""

TECHNICAL_SCOPE_DISCLAIMER_PLAIN: str = (
    "PHẠM VI ÁP DỤNG & MIỄN TRỪ TRÁCH NHIỆM KỸ THUẬT: "
    "Hồ sơ này được hỗ trợ tính toán bằng phần mềm miễn phí nhapho_struct_boq (Cty TNHH Thiết Kế & Thi Công Xây Dựng Nguyễn Gia — KS. Nguyễn Quang Minh) "
    "cho công trình nhà phố/dân dụng khung BTCT toàn khối từ 1–7 tầng theo TCVN 5574:2018, TCVN 2737:2023, TCVN 9386:2012, TCVN 9362:2012, TCVN 10304:2025 và TT 34/2026/TT-BXD. "
    "Mô hình FEM sử dụng phần tử thanh đàn hồi tuyến tính, sàn cứng Rigid Diaphragm và lực ngang tương đương động đất (kết hợp Modal 3D); "
    "phần mềm KHÔNG tự động thiết kế cốt thép lõi vách thang máy BTCT (vach_btct — chỉ mô phỏng độ cứng trong FEM) và không áp dụng cho nhà cao tầng (>= 8 tầng), sàn dự ứng lực hay hố đào nhiều tầng hầm. "
    "Kỹ sư chủ trì thiết kế có trách nhiệm rà soát độc lập toàn bộ số liệu địa chất, tải trọng, chi tiết cấu tạo thép và chịu trách nhiệm pháp lý trước khi phát hành hồ sơ thi công."
)
