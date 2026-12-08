"""Các phần hướng dẫn tiêu chuẩn TCVN, vật liệu và cơ sở thiết kế cho Trang 1."""


import pandas as pd
import streamlit as st
from core.geotech_soil import TCVN9362_SOIL_PRESETS

from config.standards_registry import get_project_standards_registry
from config.materials import (
    CONCRETE_GRADES,
    REBAR_GRADES,
    calc_alpha_R,
    calc_xi_R,
    get_concrete,
    get_rebar,
)
from models.project_model import ProjectInfo
from ui.ui_helpers import render_zone_header
from utils.calc_notes import build_column_k_factor_memo

_fragment = getattr(st, "fragment", lambda fn: fn)
_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _render_materials_reference_memo(info: ProjectInfo) -> None:
    """Hiển thị thuyết minh & bảng tra cường độ đầy đủ của từng cấp độ Bê tông và từng mác Thép (TCVN 5574:2018)."""
    sel_conc = info.materials.concrete_grade
    sel_main = info.materials.main_rebar_grade
    sel_slab = info.materials.slab_rebar_grade
    sel_stir = info.materials.stirrup_rebar_grade

    conc_usage = {
        "B7.5": "Bê tông lót móng, lót đà kiềng (dày 100 mm), không dùng cho kết cấu chịu lực.",
        "B10": "Bê tông lót móng nền đất yếu, cấu kiện phụ ít chịu lực.",
        "B12.5": "Lanh tô nhỏ, giằng tường, cấu kiện không chịu lực chính.",
        "B15": "Cấu kiện phụ, nhà cấp IV / nhà 1 tầng tải nhẹ.",
        "B20": "Nhà phố 1–2 tầng nhịp nhỏ (≤ 4.0 m), kết cấu tải trọng nhẹ.",
        "B25": "Tiêu chuẩn phổ biến nhất cho nhà phố 3–5 tầng (cân bằng tốt giữa cường độ, độ võng & chi phí).",
        "B30": "Nhà phố 5–6 tầng, nhịp dầm lớn (5–6 m) hoặc muốn thu gọn tiết diện cột tầng trệt.",
        "B35": "Công trình nhịp rất lớn, cột chịu nén cao hoặc kết cấu yêu cầu độ cứng lớn.",
        "B40": "Kết cấu đặc biệt chịu tải rất nặng, nhà nhiều tầng tải lớn.",
    }

    rebar_usage = {
        "CB240-T": ("Tròn trơn (-T)", "Thép đai dầm/cột (Ø6, Ø8), thép cấu tạo chống co ngót — dễ uốn móc 135°."),
        "CB300-T": ("Tròn trơn (-T)", "Thép đai chịu cắt lớn (Ø8, Ø10), thép bản sàn/cấu tạo nhẹ."),
        "CB300-V": ("Có gân/vằn (-V)", "Phổ biến cho thép bản sàn, cầu thang (Ø8, Ø10, Ø12) và dầm/cột nhịp vừa."),
        "CB400-V": ("Có gân/vằn (-V)", "Tiêu chuẩn chính cho thép dọc Dầm, Cột, Móng (Ø14–Ø25) nhà phố 3–6 tầng."),
        "CB500-V": ("Có gân/vằn (-V)", "Thép cường độ cao cho dầm nhịp lớn, cột chịu lực nặng (cần kiểm soát nứt & võng kỹ)."),
    }

    with st.expander("📖 Thuyết minh & Bảng tra Cường độ Bê tông, Cốt thép theo từng cấp độ (TCVN 5574:2018)", expanded=False):
        st.markdown("#### 1. Bảng cường độ & Mô-đun đàn hồi các cấp độ bền Bê tông (Bảng 6, 7, 9 — TCVN 5574:2018)")
        conc_rows = []
        for g_key, g_obj in CONCRETE_GRADES.items():
            mark = f"👉 {g_obj.name}" if g_key == sel_conc else g_obj.name
            conc_rows.append(
                {
                    "Cấp độ bền": mark,
                    "Mác tương đương": f"~{g_obj.equiv_mac}",
                    "Rb — Nén (MPa)": g_obj.Rb,
                    "Rbt — Kéo (MPa)": g_obj.Rbt,
                    "Eb — Đàn hồi (MPa)": f"{g_obj.Eb:,.0f}",
                    "Phạm vi áp dụng khuyến nghị (nhà phố)": conc_usage.get(g_key, "Kết cấu BTCT theo TCVN 5574:2018."),
                }
            )
        st.dataframe(pd.DataFrame(conc_rows), width="stretch", hide_index=True)

        st.markdown(
            "- **Cấp độ bền $B$ (MPa)** và **Mác $M$ (kG/cm²):** $B$ là cường độ chịu nén đặc trưng mẫu lập phương $150\\times 150\\times 150\\text{ mm}$ (28 ngày) với xác suất đảm bảo **95%**; trong khi Mác $M$ cũ là giá trị trung bình ($B \\approx 0.0778\\,M$).\n"
            "- **$R_b$ (MPa):** Cường độ chịu nén tính toán dọc trục ở TTGH1, quyết định khả năng chịu uốn của dầm/sàn và khả năng chịu nén của cột.\n"
            "- **$R_{bt}$ (MPa):** Cường độ chịu kéo tính toán dọc trục ở TTGH1, quyết định khả năng chống cắt của dầm, chống chọc thủng móng/đài cọc và kiểm soát nứt.\n"
            "- **$E_b$ (MPa):** Mô-đun đàn hồi ban đầu của bê tông, quyết định độ cứng $E_b I$ khi phân tích nội lực khung FEM, chuyển vị đỉnh gió và độ võng sàn."
        )

        st.divider()
        st.markdown("#### 2. Bảng cường độ các mác Cốt thép (Bảng 13, 14 — TCVN 5574:2018 & TCVN 1651:2018)")
        rebar_rows = []
        for r_key, r_obj in REBAR_GRADES.items():
            roles = []
            if r_key == sel_main:
                roles.append("Chính")
            if r_key == sel_slab:
                roles.append("Sàn")
            if r_key == sel_stir:
                roles.append("Đai")
            role_tag = f"👉 {r_obj.name} ({'/'.join(roles)})" if roles else r_obj.name
            surf_default = "Tròn trơn (-T)" if r_key.endswith("-T") else "Có gân/vằn (-V)"
            surf, use_txt = rebar_usage.get(r_key, (surf_default, "Cốt thép BTCT theo TCVN 1651:2018."))
            rebar_rows.append(
                {
                    "Mác thép": role_tag,
                    "Bề mặt": surf,
                    "Rs — Kéo (MPa)": r_obj.Rs,
                    "Rsc — Nén (MPa)": r_obj.Rsc,
                    "Rsw — Đai cắt (MPa)": r_obj.Rsw,
                    "Es (MPa)": f"{r_obj.Es:,.0f}",
                    "ξR": calc_xi_R(r_obj.name),
                    "αR": calc_alpha_R(r_obj.name),
                    "Phạm vi sử dụng chuẩn": use_txt,
                }
            )
        st.dataframe(pd.DataFrame(rebar_rows), width="stretch", hide_index=True)

        st.markdown(
            "- **Quy ước ký hiệu (`CBxxx-T / CBxxx-V`):** `CB` = Cốt bê tông; chữ số (`240, 300, 400, 500`) = giới hạn chảy tiêu chuẩn (MPa); hậu tố **`-T`** là thép tròn trơn (bám dính thấp, dễ uốn làm đai/cấu tạo), hậu tố **`-V`** là thép có vằn/gân (bám dính cao, dùng làm thép chịu lực).\n"
            "- **$R_s$ (MPa) & $R_{sc}$ (MPa):** Cường độ chịu kéo và chịu nén tính toán của cốt thép dọc ở TTGH1 (theo TCVN 5574:2018, $R_{sc}$ khống chế không vượt quá $400\\text{ MPa}$ dưới tải trọng tác dụng dài hạn để phù hợp biến dạng nén cực hạn của bê tông).\n"
            "- **$R_{sw}$ (MPa):** Cường độ tính toán của cốt thép đai/ngang khi tính chịu cắt (Mục 6.2.2.3 — TCVN 5574:2018). Giá trị $R_{sw}$ luôn giảm khoảng $20\\%$ so với $R_s$ (và $\\le 300\\text{ MPa}$) nhằm hạn chế bề rộng khe nứt nghiêng.\n"
            "- **$\\xi_R$ & $\\alpha_R$:** Chiều cao vùng nén tương đối giới hạn và hệ số mô-men giới hạn cân bằng. Thiết kế đảm bảo $\\alpha_m \\le \\alpha_R$ giúp cấu kiện làm việc dẻo (cốt thép chịu kéo chảy dẻo báo hiệu trước khi bê tông vùng nén bị vỡ giòn)."
        )
        st.markdown(
            r"""
#### 3. Trích lục Quy định Chính của TCVN 5574:2018 & TCVN 1651:2018 về Vật liệu
| Điều khoản / Bảng tra | Nội dung trích lục tiêu chuẩn quy định | Ý nghĩa áp dụng trực tiếp khi thiết kế |
| :--- | :--- | :--- |
| **Mục 6.1.3 & Bảng 6, 7, 9** | Hệ số độ tin cậy theo vật liệu bê tông ở TTGH1: **$\gamma_b = 1.30$** (chịu nén), **$\gamma_{bt} = 1.50$** (chịu kéo). Khi tải trọng dài hạn nhân **$\gamma_{b1} = 0.90$**; cấu kiện đổ bê tông theo phương đứng (cột cao $> 1.5\text{ m}$) nhân **$\gamma_{b3} = 0.85$**. | Cường độ tính toán $R_b = R_{bn}/\gamma_b$ và $R_{bt} = R_{btn}/\gamma_{bt}$ đã được quy đổi sẵn trong bảng trên; riêng cột nhà phố cần kể thêm $\gamma_{b3}$ khi lớp đổ dày. |
| **Mục 6.2.2 & Bảng 13, 14** | Hệ số độ tin cậy cốt thép thanh nóng **$\gamma_s = 1.15$** ($R_s = R_{sn}/\gamma_s$). Cường độ nén tính toán khống chế **$R_{sc} \le 400\text{ MPa}$** dưới tải dài hạn (ứng với biến dạng nén cực hạn bê tông $\varepsilon_{b2} = 0.002 \Rightarrow E_s \varepsilon_{b2} = 400\text{ MPa}$). Cốt thép đai chịu cắt lấy **$R_{sw} = 0.8 R_s \le 300\text{ MPa}$**. | Thép `CB500-V` có $R_s = 435\text{ MPa}$ nhưng khi chịu nén dài hạn chỉ lấy $R_{sc} = 400\text{ MPa}$ và thép đai cắt bị giới hạn tối đa $300\text{ MPa}$ để kiểm soát khe nứt nghiêng. |
| **Mục 8.1.2.3 (Công thức $\xi_R$)** | $\xi_R = \dfrac{0.8}{1 + \varepsilon_{s,el}/\varepsilon_{b2}}$ với $\varepsilon_{s,el} = R_s/E_s$, $\varepsilon_{b2} = 0.0035$ (bê tông nặng $\le \text{B60}$) và $\alpha_R = \xi_R (1 - 0.5\xi_R)$. | Mác thép càng cao (`CB400-V` → `CB500-V`) thì $\xi_R$ càng giảm ($0.533 \to 0.493$), đòi hỏi kiểm tra chặt điều kiện $\alpha_m \le \alpha_R$ tránh đặt quá nhiều thép gây vỡ giòn bê tông. |
"""
        )


def _render_building_grade_guide(info: ProjectInfo, selected_opt: str, auto_grade: str, criteria, governing) -> None:
    """Hiển thị thuyết minh & bảng tra hướng dẫn xác định Cấp công trình theo Thông tư 34/2026/TT-BXD."""
    st.markdown("#### 📖 Hướng dẫn xác định Cấp công trình (Thông tư 34/2026/TT-BXD)")
    st.markdown(
        "1. **Căn cứ pháp lý hiện hành (hiệu lực từ 01/07/2026):**\n"
        "   - **Thông tư số 34/2026/TT-BXD** ngày 25/06/2026 của Bộ Xây dựng (*thay thế TT 06/2021/TT-BXD & TT 02/2025/TT-BXD*), "
        "ban hành theo **Luật Xây dựng số 135/2025/QH15** và các Nghị định 207/2026/NĐ-CP, 212/2026/NĐ-CP, 217/2026/NĐ-CP.\n"
        "   - **Phụ lục II — Bảng 2 — Mục 2.1.1 (*Nhà, Kết cấu dạng nhà*):** Áp dụng trực tiếp cho **nhà ở riêng lẻ** và **nhà ở riêng lẻ kết hợp các mục đích dân dụng khác**. "
        "**Lưu ý:** *Nhà ở biệt thự không thấp hơn Cấp III*.\n"
        "2. **Nguyên tắc xác định (Điều 2 — TT 34/2026/TT-BXD):**\n"
        "   - Xét đồng thời các tiêu chí về **quy mô kết cấu** trong bảng dưới đây và **lấy cấp CAO NHẤT** đạt được."
    )

    ref_rows = [
        ("Cấp IV", "≤ 6 m", "1 tầng", "< 1.000 m²", "< 15 m", "Không hầm"),
        ("Cấp III", "> 6 ÷ 28 m", "2 ÷ 7 tầng", "1.000 ÷ 10.000 m²", "15 ÷ < 50 m", "1 hầm (< 6 m)"),
        ("Cấp II", "> 28 ÷ 75 m", "8 ÷ 24 tầng", "> 10.000 ÷ 30.000 m²", "50 ÷ < 100 m", "2 ÷ 4 hầm (6 ÷ 18 m)"),
        ("Cấp I", "> 75 ÷ H*", "25 ÷ 50 tầng", "> 30.000 m²", "100 ÷ 200 m", "≥ 5 hầm (> 18 m)"),
        ("Cấp Đặc biệt", "> H*", "> 50 tầng", "—", "> 200 m", "—"),
    ]
    df_ref = pd.DataFrame(
        [
            {
                "Cấp công trình": f"👉 {r[0]}" if r[0] == auto_grade else r[0],
                "Chiều cao H": r[1],
                "Số tầng cao": r[2],
                "Tổng S sàn": r[3],
                "Nhịp lớn nhất": r[4],
                "Tầng ngầm / Độ sâu": r[5],
            }
            for r in ref_rows
        ]
    )
    st.dataframe(df_ref, width="stretch", hide_index=True)

    st.markdown(
        "3. **Quy tắc tính Chiều cao & Số tầng cao cho nhà ở riêng lẻ (Ghi chú Bảng 2 — TT 34/2026/TT-BXD):**\n"
        "   - **Chiều cao $H$:** Tính từ cao độ mặt đất đặt công trình (thấp nhất nếu có nhiều cao độ) đến điểm cao nhất của công trình (**kể cả tầng tum hoặc mái dốc**); không tính thiết bị kỹ thuật trên mái (ăng ten, thu sét, điện mặt trời, bể nước kim loại...).\n"
        "   - **Tầng tum:** Không tính vào *Số tầng cao* nếu diện tích sàn mái tum **≤ 30%** diện tích sàn mái.\n"
        "   - **Tầng lửng (nhà ở riêng lẻ):** Được phép **01 tầng lửng** không tính vào *Số tầng cao* nếu diện tích sàn **≤ 65%** diện tích sàn xây dựng của tầng chính ngay bên dưới.\n"
        "   - **Kết cấu công xôn:** Giá trị ngưỡng nhịp bằng **50%** giá trị trong Bảng 2 (ví dụ công xôn ≥ 7,5 m tương đương nhịp ≥ 15 m → Cấp III).\n"
        "   - **Ngưỡng $H^*$:** $H^* = 150\\text{ m}$ (chiều cao PCCC theo QCVN 06:2022/BXD) cho nhóm F1.2, F1.3, F4.2, F4.3 & nhà hỗn hợp; $H^* = 200\\text{ m}$ cho các trường hợp khác."
    )

    st.markdown("4. **Kết quả đối chiếu tự động cho công trình đang mở:**")
    df_cur = pd.DataFrame(
        [
            {
                "Tiêu chí quy mô kết cấu": c[0],
                "Giá trị hiện tại": c[1],
                "Cấp theo tiêu chí": f"👉 {c[2]}" if c[2] == auto_grade else c[2],
            }
            for c in criteria
        ]
    )
    st.dataframe(df_cur, width="stretch", hide_index=True)

    eff_grade = auto_grade if selected_opt == "Tự động theo quy mô" else selected_opt
    st.info(
        f"**Kết luận tự động theo TT 34/2026/TT-BXD:** **{auto_grade}** "
        f"(khống chế bởi: *{', '.join(governing)}*). "
        f"Cấp đang áp dụng cho hồ sơ: **{eff_grade}**."
    )
    st.caption(
        "📌 **Phân biệt tránh nhầm lẫn:** *Cấp công trình (Cấp I ÷ IV theo TT 34/2026/TT-BXD)* dùng cho thẩm định, "
        "cấp/miễn giấy phép xây dựng, chứng chỉ hành nghề, bảo hành & bảo trì; khác với *Cấp hậu quả / Hệ số tầm quan trọng γₙ (C1, C2, C3 theo TCVN 2737:2023)* "
        "dùng nhân tải trọng thiết kế ở Bước 2."
    )


def _render_tcvn9362_soil_guide(
    selected_key: str,
    r_kpa: float | None = None,
    df_m: float | None = None,
) -> None:
    """Thuyết minh & bảng tra hướng dẫn chọn cường độ quy ước R0 và tính đổi R_net theo TCVN 9362:2012."""
    st.markdown("#### 📖 Thuyết minh chọn cường độ đất nền tiêu chuẩn R₀ & Cường độ tính đổi R_net (TCVN 9362:2012)")
    st.markdown(
        "1. **Căn cứ tiêu chuẩn (Cường độ quy ước $R_0$):** **TCVN 9362:2012 (*Thiết kế nền nhà và công trình*) — Phụ lục B (Bảng B.1, B.2, B.3)** "
        "quy định cường độ tính toán quy ước $R_0$ cho các loại đất điển hình (ứng với móng nông rộng $b_0 = 1.0\\text{ m}$, sâu $h_0 = 2.0\\text{ m}$) "
        "dùng cho giai đoạn thiết kế sơ bộ hoặc công trình nhà phố cấp III–IV chưa có báo cáo khảo sát địa chất chi tiết.\n"
        "2. **Bảng tra nhanh 9 loại đất tiêu chuẩn phổ biến:**"
    )
    rows = []
    for k, pr in TCVN9362_SOIL_PRESETS.items():
        tag = f"👉 {pr['label'].split(' (')[0]}" if k == selected_key else pr["label"].split(" (")[0]
        rows.append(
            {
                "Loại đất & Trạng thái": tag,
                "Khoảng R₀ (kPa)": pr["R0_range"],
                "R₀ chọn (kPa)": f"{pr['R0_kPa']:.0f}",
                "γ (kN/m³)": pr["gamma"],
                "φ (°) / c (kPa)": f"{pr['phi']:.0f}° / {pr['c']:.0f}",
                "Giải pháp móng khuyến nghị": pr["rec_foundation"],
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    # Tính ví dụ thay số trực tiếp theo dự án hiện hành
    cur_preset = TCVN9362_SOIL_PRESETS.get(selected_key) or next(iter(TCVN9362_SOIL_PRESETS.values()))
    eff_r = float(r_kpa) if r_kpa is not None else float(cur_preset["R0_kPa"])
    eff_df = max(0.0, float(df_m)) if df_m is not None else 1.0
    soil_overburden = 20.0 * eff_df
    raw_rnet = eff_r - soil_overburden
    eff_rnet = round(max(20.0, raw_rnet), 1)
    clamp_note = (
        " *(đang chạm ngưỡng bảo vệ tối thiểu 20.0 kPa — nền quá yếu, khuyến nghị chuyển sang Móng cọc ép)*"
        if raw_rnet < 20.0
        else ""
    )

    st.markdown(
        "3. **Nguyên tắc chọn $R_0$ thiên về an toàn cho nhà phố:**\n"
        "   - Khi không có thí nghiệm cơ lý mẫu đất, chỉ nên chọn **giá trị biên dưới** của khoảng $R_0$ và kiểm tra địa chất thực tế hố đào khi thi công.\n"
        "   - Nền có $R_0 < 100\\text{ kPa}$ (đất dẻo chảy, bùn sét, đất san lấp dày) với nhà từ **3 tầng trở lên**: khuyến nghị chuyển sang **Móng cọc ép** để tránh lún lệch và nứt nhà liền kề.\n"
        "   - Khi đã có **Báo cáo Khảo sát Địa chất**, chuyển sang chế độ **Hồ sơ địa chất chi tiết** để hệ thống tự tính $R$ theo Công thức (15) — Mục 4.6.9 — TCVN 9362:2012 hoặc $P_{tk}$ cọc theo SPT (TCVN 10304:2025).\n\n"
        "4. **Thuyết minh Cường độ tính đổi $R_{net}$ (Cường độ đất nền hữu ích sơ bộ đáy móng):**\n"
        "   - **Khái niệm:** $R_{net}$ là **cường độ chịu tải hữu ích (tịnh)** của đất nền tại cao trình đáy móng sau khi đã trừ đi áp lực do trọng lượng bản thân khối bê tông móng và lớp đất đắp nằm phía trên đáy móng (trong phạm vi chiều sâu chôn móng $D_f$). Phần $R_{net}$ này chính là khả năng còn lại của đất nền để trực tiếp gánh tải trọng tiêu chuẩn $N^{tc}$ từ thân công trình truyền xuống chân cột.\n"
        "   - **Căn cứ tiêu chuẩn:** **TCVN 9362:2012 — Mục 4.6.7 & 4.6.9**. Từ điều kiện giới hạn áp lực trung bình dưới đáy móng:\n"
        "     $$p_{tb} = \\frac{N^{tc}}{F} + \\gamma_{tb} \\cdot D_f \\le R \\iff \\frac{N^{tc}}{F} \\le R - \\gamma_{tb} \\cdot D_f = R_{net}$$\n"
        "   - **Công thức tính đổi áp dụng trong hệ thống:**\n"
        "     $$R_{net} = \\max\\left(20.0,\\; R - \\gamma_{tb} \\cdot D_f\\right)$$\n"
        "     - $R$ (kPa): Cường độ tính toán của đất nền (lấy bằng $R_0$ ở chế độ Chọn nhanh, hoặc tính theo Công thức (15) — Mục 4.6.9 ở chế độ Hồ sơ địa chất chi tiết).\n"
        "     - $\\gamma_{tb} = 20.0\\text{ kN/m}^3$: Dung trọng trung bình quy đổi của khối kết cấu BTCT móng ($24\\text{–}25\\text{ kN/m}^3$) và đất đắp trên cánh móng ($17\\text{–}19\\text{ kN/m}^3$) theo thông lệ thiết kế nền móng TCVN 9362:2012.\n"
        "     - $D_f$ (m): Chiều sâu chôn móng hiện hành (tự động đồng bộ theo chiều dài cổ cột khai báo ở trên).\n"
        "     - Ngưỡng chặn dưới $20.0\\text{ kPa}$: Bảo vệ toán học tránh chia cho $0$ hoặc ra số âm trên nền rất yếu khi sơ bộ kích thước.\n"
        f"   - **Áp dụng số liệu hiện hành của dự án:** Với $R = {eff_r:.1f}\\text{{ kPa}}$ và $D_f = {eff_df:.2f}\\text{{ m}}$:\n"
        f"     $$R_{{net}} = {eff_r:.1f} - 20.0 \\times {eff_df:.2f} = {eff_r:.1f} - {soil_overburden:.1f} = \\mathbf{{{eff_rnet:.1f}\\text{{ kPa}}}}$${clamp_note}\n"
        "   - **Cách sử dụng trong các bước sau:** Hệ thống dùng $R_{net}$ để tính diện tích đáy móng sơ bộ $F_{sb} = \\frac{k \\cdot N^{tc}}{R_{net}}$ (với $k = 1.1 \\div 1.3$ kể đến lệch tâm do mô-men chân cột) tại Tab **Thông số đầu vào**, sau đó ở **Bước 4** sẽ kiểm tra lại đầy đủ $p_{tb} \\le R$, $p_{\\max} \\le 1.2R$ và độ lún theo TCVN 9362:2012."
    )


def _render_tcvn10304_pile_guide(pile_sec_mm: int, pile_cap_kN: float) -> None:
    """Thuyết minh & bảng tra hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk theo TCVN 10304:2025."""
    st.markdown("#### 📖 Hướng dẫn chọn Sức chịu tải thiết kế 1 cọc P_tk (TCVN 10304:2025)")
    st.markdown(
        "1. **Nguyên tắc xác định $P_{tk}$ (Mục 7.1 & 7.2 — TCVN 10304:2025):**\n"
        "   Sức chịu tải thiết kế của 1 cọc đơn $P_{tk}$ lấy theo giá trị **nhỏ nhất** trong 3 điều kiện:\n"
        "   $$P_{tk} = \\min\\left(R_{c,d}^{(vl)},\\; R_{c,d}^{(đất)},\\; \\frac{P_{ép,\\min}}{1.8 \\div 2.0}\\right)$$\n"
        "   - **$R_{c,d}^{(vl)}$ (theo vật liệu cọc):** Khả năng chịu nén của thân cọc BTCT (B25–B30, 4Ø14–4Ø18, có xét hệ số điều kiện làm việc $\\gamma_{cb} = 0.85$ và uốn dọc).\n"
        "   - **$R_{c,d}^{(đất)} = \\frac{R_{c,u}}{\\gamma_n \\cdot \\gamma_k}$ (theo đất nền):** Xác định từ hồ sơ địa chất (SPT Phụ lục D / CPT Mục 7.3.4 / cơ lý — đã bỏ hệ số γ₀, lấy γ_n theo QCVN 03:2022) với hệ số tin cậy đất nền $\\gamma_k = 1.4 \\div 1.75$ (tương đương hệ số an toàn tổng $FS \\approx 2.0 \\div 2.5$).\n"
        "   - **Theo lực ép thi công ($P_{ép}$):** Yêu cầu lực ép nhỏ nhất $P_{ép,\\min} \\ge (1.8 \\div 2.0)\\,P_{tk}$ và lực ép lớn nhất $P_{ép,\\max} \\le R_{c,d}^{(vl)}$ để không nứt/vỡ đầu cọc."
    )

    ref_data = [
        (200, "4Ø14 (B25)", "550 ÷ 650", "200 ÷ 300", "400 ÷ 600", "Nhà phố 2–3 tầng, hẻm nhỏ (máy ép neo)."),
        (250, "4Ø14–4Ø16 (B25–B30)", "850 ÷ 1.050", "350 ÷ 500", "700 ÷ 1.000", "Phổ biến nhất nhà phố 3–6 tầng (máy ép tải)."),
        (300, "4Ø16–4Ø18 (B25–B30)", "1.200 ÷ 1.500", "550 ÷ 800", "1.100 ÷ 1.500", "Nhà 5–6 tầng nhịp lớn, tải chân cột lớn."),
    ]
    rows = []
    for sec, steel, pvl, ptk_rng, pep_rng, note in ref_data:
        rows.append(
            {
                "Cọc vuông (mm)": f"👉 {sec}×{sec}" if sec == int(pile_sec_mm) else f"{sec}×{sec}",
                "Thép dọc & BT": steel,
                "R_c,d^(vl) (kN)": pvl,
                "P_tk khuyến nghị (kN)": ptk_rng,
                "P_ép,min (kN)": pep_rng,
                "Phạm vi áp dụng": note,
            }
        )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    # Đối chiếu nhanh với thông số cọc người dùng đang nhập
    rec_limits = {200: (200.0, 320.0, 620.0), 250: (350.0, 520.0, 980.0), 300: (550.0, 820.0, 1400.0)}
    lo, hi, pvl_est = rec_limits.get(int(pile_sec_mm), (300.0, 550.0, 950.0))
    pep_min_rec = round(1.8 * pile_cap_kN, 0)
    pep_max_rec = round(min(2.2 * pile_cap_kN, pvl_est), 0)

    if pile_cap_kN > pvl_est:
        st.error(
            f"⚠️ Giá trị đang nhập **P_tk = {pile_cap_kN:.0f} kN** vượt quá sức chịu tải vật liệu ước tính của cọc "
            f"`{pile_sec_mm}×{pile_sec_mm}` (~{pvl_est:.0f} kN). Cần giảm P_tk hoặc tăng tiết diện cọc!"
        )
    elif pile_cap_kN > hi:
        st.warning(
            f"⚠️ **P_tk = {pile_cap_kN:.0f} kN** hơi cao so với dải thông dụng ({lo:.0f} ÷ {hi:.0f} kN) của cọc `{pile_sec_mm}×{pile_sec_mm}`. "
            f"Chỉ áp dụng khi có hồ sơ địa chất tốt & kết quả thí nghiệm nén tĩnh cọc đạt chuẩn."
        )
    else:
        st.info(
            f"✅ Cọc `{pile_sec_mm}×{pile_sec_mm}` với **P_tk = {pile_cap_kN:.0f} kN** ({pile_cap_kN/10:.1f} tấn) nằm trong dải hợp lý. "
            f"Khuyến nghị ghi chú thi công: **P_ép,min ≥ {pep_min_rec:.0f} kN**, **P_ép,max ≤ {pep_max_rec:.0f} kN**."
        )

    st.caption(
        "💡 Nếu đã có Báo cáo Khảo sát Địa chất (chỉ số SPT N₃₀), chuyển sang **Chế độ 2 (Hồ sơ địa chất chi tiết)** "
        "để hệ thống tự tính chính xác sức kháng mũi $Q_{mũi}$ + ma sát thành $Q_{thành}$ theo Phụ lục D — TCVN 10304:2025."
    )


def _render_materials_section(info: ProjectInfo, ver: int) -> None:
    """Phần chọn Bê tông & 3 loại Cốt thép kèm thông số TCVN 5574:2018 (đặt chung Tab Vật liệu & Sơ bộ Tiết diện)."""
    render_zone_header(
        "Chọn cấp độ bền Bê tông & Mác Cốt thép (TCVN 5574:2018)",
        "input",
        "Đổi mác bê tông/thép sẽ tự động cập nhật ngay toàn bộ kích thước Sơ bộ Tiết diện bên dưới",
    )
    c1, c2, c3 = st.columns(3)
    concrete_keys = list(CONCRETE_GRADES.keys())
    rebar_keys = list(REBAR_GRADES.keys())

    with c1:
        info.materials.concrete_grade = st.selectbox(
            "✍️ Bê tông kết cấu chính",
            concrete_keys,
            index=concrete_keys.index(info.materials.concrete_grade),
            key=f"mat_conc_{ver}", help="Cấp độ bền chịu nén của bê tông theo TCVN 5574:2018 (nhà phố 2–4 tầng thường dùng B20–B25; 5–7 tầng hoặc có hầm dùng B25–B30)."
        )
    with c2:
        info.materials.main_rebar_grade = st.selectbox(
            "✍️ Thép dọc chịu lực (Dầm, Cột, Móng)",
            rebar_keys,
            index=rebar_keys.index(info.materials.main_rebar_grade),
            key=f"mat_main_rebar_{ver}", help="Mác thép thanh vằn chịu lực chính cho dầm, cột, móng theo TCVN 5574:2018 (phổ biến CB400-V, Rs = 350 MPa hoặc CB300-V, Rs = 260 MPa)."
        )
        info.materials.slab_rebar_grade = st.selectbox(
            "✍️ Thép bản sàn & Cầu thang",
            rebar_keys,
            index=rebar_keys.index(info.materials.slab_rebar_grade),
            key=f"mat_slab_rebar_{ver}", help="Mác cốt thép cho bản sàn và cầu thang (thường dùng CB300-V cho Ø10–Ø12 hoặc CB240-T cho thép trơn Ø6–Ø8)."
        )
    with c3:
        info.materials.stirrup_rebar_grade = st.selectbox(
            "✍️ Thép đai (Dầm, Cột)",
            rebar_keys,
            index=rebar_keys.index(info.materials.stirrup_rebar_grade),
            key=f"mat_stirrup_{ver}", help="Mác thép dùng làm cốt đai chống cắt cho dầm và cột theo TCVN 5574:2018 (phổ biến CB240-T cho Ø6–Ø8 hoặc CB300-T/V cho Ø8–Ø10)."
        )

    conc = get_concrete(info.materials.concrete_grade)
    r_main = get_rebar(info.materials.main_rebar_grade)
    r_slab = get_rebar(info.materials.slab_rebar_grade)
    r_stir = get_rebar(info.materials.stirrup_rebar_grade)

    render_zone_header(
        "Thông số vật liệu hệ thống tự tra theo TCVN 5574:2018",
        "auto",
        "Chỉ đọc — tự động đồng bộ sang Sơ bộ Tiết diện, Bước 2, 3, 4 và Thuyết minh Word",
    )

    b1, b2, b3, b4 = st.columns(4)
    b1.metric("🤖 Bê tông kết cấu", conc.name, f"Mác ~{conc.equiv_mac}")
    b2.metric("🤖 Rb — Nén (MPa)", f"{conc.Rb}", "TTGH1 (Uốn / Nén)")
    b3.metric("🤖 Rbt — Kéo (MPa)", f"{conc.Rbt}", "Cắt / Chọc thủng")
    b4.metric("🤖 Eb — Đàn hồi (MPa)", f"{conc.Eb:,.0f}", "Độ cứng FEM & võng")

    st1, st2, st3 = st.columns(3)
    with st1:
        with st.container(border=True):
            st.markdown(f"**🔩 Thép dọc chịu lực (Dầm, Cột, Móng): `{r_main.name}`**")
            mc1, mc2 = st.columns(2)
            mc1.metric("🤖 Rs (MPa)", f"{r_main.Rs}", f"Rsc = {r_main.Rsc} MPa")
            mc2.metric("🤖 ξR / αR", f"{calc_xi_R(r_main.name)}", f"αR = {calc_alpha_R(r_main.name)}")
            st.caption(f"🤖 Es = **{r_main.Es:,.0f} MPa** | Rsw tham khảo = **{r_main.Rsw} MPa**")
    with st2:
        with st.container(border=True):
            st.markdown(f"**📐 Thép bản sàn & Cầu thang: `{r_slab.name}`**")
            sc1, sc2 = st.columns(2)
            sc1.metric("🤖 Rs (MPa)", f"{r_slab.Rs}", f"Rsc = {r_slab.Rsc} MPa")
            sc2.metric("🤖 ξR / αR", f"{calc_xi_R(r_slab.name)}", f"αR = {calc_alpha_R(r_slab.name)}")
            st.caption(f"🤖 Es = **{r_slab.Es:,.0f} MPa** | Rsw tham khảo = **{r_slab.Rsw} MPa**")
    with st3:
        with st.container(border=True):
            st.markdown(f"**🔗 Thép đai chịu cắt (Dầm, Cột): `{r_stir.name}`**")
            dc1, dc2 = st.columns(2)
            dc1.metric("🤖 Rsw (MPa)", f"{r_stir.Rsw}", f"Rs = {r_stir.Rs} MPa")
            dc2.metric("🤖 Rsc (MPa)", f"{r_stir.Rsc}", f"Es = {r_stir.Es:,.0f} MPa")
            st.caption(f"🤖 ξR = **{calc_xi_R(r_stir.name)}** | αR = **{calc_alpha_R(r_stir.name)}**")

    _render_materials_reference_memo(info)


def _render_k_factor_guide_body(k_ecc: float) -> None:
    st.markdown(build_column_k_factor_memo(k_ecc))
    df_k_guide = pd.DataFrame(
        [
            {
                "Vị trí cột / Điều kiện": "Cột giữa (nhịp đối xứng, nén chủ đạo)",
                "k khuyến nghị": "1.15 – 1.20",
                "ν = 1/k": "0.83 – 0.87",
                "Căn cứ": "Giáo trình BTCT VN (GS. Nguyễn Đình Cống)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột biên nhà phố (lệch tâm 1 phương)",
                "k khuyến nghị": "1.25 – 1.35",
                "ν = 1/k": "0.74 – 0.80",
                "Căn cứ": "TCVN 5574:2018 (Mục 8.1.2.4)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột góc / Nhà mảnh H/B > 3 / Gió III–IV",
                "k khuyến nghị": "1.35 – 1.50",
                "ν = 1/k": "0.67 – 0.74",
                "Căn cứ": "TCVN 5574:2018 (nén lệch tâm xiên)",
            },
            {
                "Vị trí cột / Điều kiện": "Cột kháng chấn cấp dẻo trung bình (DCM)",
                "k khuyến nghị": "1.55 – 1.65",
                "ν = 1/k": "0.61 – 0.65",
                "Căn cứ": "TCVN 9386:2012 / 9386-1:2025 §5.4.3.2.1",
            },
        ]
    )
    st.dataframe(df_k_guide, width="stretch", hide_index=True)


def _render_project_standards_block(info: ProjectInfo) -> None:
    """Hiển thị đầy đủ danh mục Luật, Nghị định, Thông tư, QCVN & TCVN áp dụng tính toán toàn công trình (cập nhật 2026)."""
    k_ecc = float(st.session_state.get("prelim_k_ecc", 1.25))
    all_rows = get_project_standards_registry(info, k_ecc=k_ecc)
    n_total = len(all_rows)

    exp_title = (
        f"📚 Căn cứ Pháp lý & Tiêu chuẩn áp dụng ({n_total} văn bản — cập nhật 2026): "
        "TT 34/2026/TT-BXD (Cấp CT) • Luật XD 135/2025 • NĐ 206, 207, 212, 217/2026 • "
        "QCVN 02 & 03/2022 • TCVN 5574, 2737, 13967, 9386:2025, 10304:2025, 9362..."
    )

    with st.expander(exp_title, expanded=False):
        groups = list(dict.fromkeys(r["Nhóm"] for r in all_rows))
        sel_groups = st.multiselect(
            "✍️ Lọc theo nhóm văn bản / tiêu chuẩn:",
            groups,
            default=groups,
            key=f"p1_std_grp_flt_{st.session_state.get('project_version', 0)}", help="Lọc nhanh danh mục tiêu chuẩn TCVN và Thông tư hiện hành áp dụng cho hồ sơ thiết kế."
        )
        shown = [
            {
                "🤖 Nhóm": r["Nhóm"],
                "🤖 Ký hiệu": r["Ký hiệu"],
                "🤖 Tên văn bản / Tiêu chuẩn": r["Tên văn bản / Tiêu chuẩn"],
                "🤖 Phạm vi áp dụng trong hệ thống": r["Phạm vi áp dụng trong hệ thống"],
                "🤖 Đang áp dụng cho dự án": r["Đang áp dụng cho dự án"],
            }
            for r in all_rows
            if r["Nhóm"] in sel_groups
        ]
        st.dataframe(pd.DataFrame(shown), width="stretch", hide_index=True)
        st.caption(
            "📌 Danh mục tập trung tại `config/standards_registry.py` — đồng bộ xuyên suốt Bước 1 → Bước 6 "
            "(Phân cấp công trình TT 34/2026/TT-BXD, Tải trọng, Phân tích FEM, Kiểm tra cốt thép, BOQ/BBS & Thuyết minh Word)."
        )
