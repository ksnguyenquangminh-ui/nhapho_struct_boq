"""Nội dung Sổ tay Hướng dẫn 6 bước (kèm Động đất/Modal) & Tuyên bố Phạm vi áp dụng / Miễn trừ trách nhiệm kỹ thuật."""

from __future__ import annotations

GUIDE_6_STEPS_MD: str = r"""
### 📘 HƯỚNG DẪN SỬ DỤNG QUY TRÌNH 6 BƯỚC (PHIÊN BẢN HOÀN CHỈNH — NHÀ PHỐ BTCT & NHÀ THÉP)

Ứng dụng **nhapho_struct_boq** hoạt động theo kiến trúc **1 Hồ sơ Dự án Chung → 2 Phân hệ Thiết kế khép kín 6 bước** (Nhà Phố BTCT & Nhà Thép: Khung Zamil / Nhà phố Khung thép + Sàn Deck).

| Bước | Phân hệ Nhà Phố BTCT (`TCVN 5574:2018`, `9386:2012`) | Phân hệ Nhà Thép (`TCVN 5575:2024`, `QCVN 06:2022`) | Đầu ra & Kiểm soát tự động |
| :--- | :--- | :--- | :--- |
| **Bước 1 — Hình học & Vật liệu** | Lập lưới trục, quy mô tầng (có **Tầng hầm / Bán hầm**, ô thang, thang máy), chọn vật liệu B20–B40 / CB300-V..500-V và bảng **Sơ bộ tiết diện toàn nhà**. | Khai báo **Khung Zamil** (1–2 nhịp, tiết diện vát chữ I, xà gồ Z/C, cầu trục) hoặc **Nhà phố Khung thép + Sàn Deck** (2–7 tầng, thép H/SHS/I, tôn Deck, đinh Stud). | Mô hình **3D Three.js khóa chống trôi cuộn**, **Sanity Guard** bắt lỗi cấu tạo ngay khi nhập, Cẩm nang TCVN 4 lớp có trích lục tiêu chuẩn. |
| **Bước 2 — Tải trọng & Gió / Động đất** | Tĩnh tải từng ô sàn, tải tường trên dầm/sàn, hoạt tải **TCVN 2737:2023**, tải gió 2 phương X–Y, áp lực đất tầng hầm & phổ thiết kế **Động đất TCVN 9386:2012** (cấp dẻo **DCM**). | Tĩnh tải mái/sàn Deck, gió 2 mái dốc $C_{pe}/C_{pi}$ (nhổ mái `0.9DL+W` & đẩy tường), tải cầu trục hoặc gió tầng 2 phương nhà phố thép ($\gamma_f = 2.1$). | Tự động sinh đầy đủ các tổ hợp **ULS & SLS**, bảng đối chiếu tải truyền 1 phương / 2 phương và biểu đồ tải trọng. |
| **Bước 3 — Phân tích Nội lực 2D / 3D & Modal** | Giải đồng thời **Khung phẳng 2D**, **Khung Không gian 3D (6 DOF)**, **Modal Eigenvalue 3D** ($T_1..T_3$, tâm khối lượng **CM – Tâm cứng CR**), đối chiếu 2D vs 3D để chọn nguồn thiết kế. | Giải **FEM 2D & Không gian 3D (6 DOF)** có thanh giằng chữ X phi tuyến **Tension-Only**, **Modal Analysis ($T_1, T_2, T_3$ & Mode Shapes 1–3)** và kiểm tra độ lệch tầng $[H/300]$. | Biểu đồ nội lực **$M, V, N$ hiển thị trị số trực tiếp** (chống chồng chữ), cân bằng tĩnh học $\Sigma F = 0$, chuyển vị SLS. |
| **Bước 4 — Thiết kế Kết cấu & Tối ưu** | Tính cốt thép Sàn, Dầm, Cột nén lệch tâm 2 phương, Vách lõi, Cầu thang, Móng đơn/băng/cọc (**TCVN 10304:2025**, **TCVN 9362**), kiểm tra nứt & võng SLS (§8.2.3). | Kiểm tra bền–ổn định cột/kèo vát, xà gồ, **Sàn Deck 2 giai đoạn**, dầm liên hợp Stud & cột 2P (Phụ lục E $\mu$, Bảng D.3 $\varphi_e$, $\varphi_{exy}$, bậc 2 **P-Δ** $B_2$). | Bản đồ màu tỷ số ứng suất **D/C** trực tiếp trên 2D/3D + nút **⚡ Gợi ý & Áp dụng Tiết diện Tối ưu 1 chạm**. |
| **Bước 5 — Liên kết, BOQ/BBS & Báo giá** | Bóc tách bê tông, ván khuôn, thép chi tiết **BBS cắt tối ưu cây 11,7 m** và liên thông **Dự toán G8 (15 sheet)** / Báo giá đơn giá. | Thiết kế liên kết **Component Method** (Prying 3 chế độ, Panel Zone $t_{dp}$, hình nón bê tông), bóc tách thép/Deck/Stud, sơn chống cháy PCCC ($A_p/V$, DFT) & **Báo giá nhanh (.xlsx)**. | Bảng chỉnh đơn giá VNĐ trực tiếp (`st.data_editor`), tính VAT & suất đầu tư/m² sàn, xuất Excel công thức sống. |
| **Bước 6 — Xuất Hồ sơ, CNC & Thẩm tra** | Xuất đồng bộ **Word 12pt**, **PDF A4**, **Excel BOQ/BBS**, **AutoCAD `.dxf` (phông Tahoma)** & chạy bảng kiểm toán **QA/QC**. | Xuất trọn bộ **5 tệp `.zip`**: Word 12pt, PDF A4 (nhúng sẵn biểu đồ $M$ & D/C), Excel BOQ, **DXF Thiết kế (KT-01..03)** & **Shop Drawing CNC (SH-01..03)**. | Tích hợp **Chứng chỉ Kiểm chuẩn Độ chính xác 19/19 tiêu chí** (sai số $\le 0,04\%$, đối chuẩn SAP2000/ETABS) tải `.docx` kẹp thẩm tra. |

---

### ⚖️ PHẠM VI ÁP DỤNG, GIẢ ĐỊNH MÔ HÌNH & MIỄN TRỪ TRÁCH NHIỆM KỸ THUẬT

* **Phạm vi áp dụng:** Phù hợp cho thiết kế kết cấu **nhà ở riêng lẻ / nhà phố BTCT ($< 7$ tầng)**, **nhà xưởng thép tiền chế Khung Zamil (1–2 nhịp)** và **nhà phố khung thép + sàn Deck (2–7 tầng)** theo hệ thống quy chuẩn, tiêu chuẩn Việt Nam hiện hành (`TCVN 2737:2023`, `TCVN 5574:2018`, `TCVN 5575:2024`, `TCVN 9386:2012`, `TCVN 9362:2012`, `TCVN 10304:2025`, `QCVN 06:2022/BXD`).
* **Giả định mô hình cần lưu ý:** Các cấu kiện đặc biệt có hình học bất đối xứng phức tạp, vách cứng BTCT (`vach_btct`) chịu xoắn lớn, sàn phẳng không dầm dự ứng lực, nhà siêu cao tầng hoặc công trình cấp I/đặc biệt cần được mô hình kiểm chứng bổ sung bằng phần mềm phần tử hữu hạn chuyên dụng (ETABS / SAP2000 / SAFE).
* **Trách nhiệm pháp lý & Miễn trừ:** Ứng dụng là công cụ hỗ trợ tính toán, lập thuyết minh và dự toán kỹ thuật. Toàn bộ thông số đầu vào, kết quả nội lực, bố trí cốt thép, liên kết thép và bản vẽ thi công/CNC **phải được kỹ sư chủ trì thiết kế có chứng chỉ hành nghề phù hợp kiểm tra, soát xét và chịu trách nhiệm cuối cùng** trước khi phê duyệt và thi công ngoài công trường.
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
