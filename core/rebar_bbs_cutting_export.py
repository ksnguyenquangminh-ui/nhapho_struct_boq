"""Biểu đồ sơ đồ cắt thép 11.7m (Plotly) và xuất file Excel BBS/Tối ưu cắt (.xlsx)."""

from __future__ import annotations

import io
import plotly.graph_objects as go
from core.rebar_bbs_cutting import RebarMarkItem, STANDARD_BAR_LENGTH_M, optimize_rebar_cutting
from models.project_model import ProjectInfo
from typing import Any, Dict, List, Optional


def plot_cutting_patterns_chart(
    patterns: List[Dict[str, Any]],
    diameter_label: str,
    stock_len_m: float = STANDARD_BAR_LENGTH_M,
    reusable_min_m: float = 1.0,
    max_patterns: int = 18,
    dark_bg: bool = False,
) -> go.Figure:
    """Vẽ sơ đồ trực quan các đoạn cắt trên cây thép chuẩn 11.7m cho từng tổ hợp cắt."""
    shown = [p for p in patterns if p.get("Đường kính") == diameter_label][:max_patterns]
    bg_col = "#0d1512" if dark_bg else "#ffffff"
    txt_col = "#e2e8f0" if dark_bg else "#0f172a"
    palette = ["#2563eb", "#16a34a", "#0891b2", "#9333ea", "#ea580c", "#0d9488", "#4f46e5", "#ca8a04"]

    fig = go.Figure()
    if not shown:
        fig.update_layout(height=220, paper_bgcolor=bg_col, plot_bgcolor=bg_col)
        return fig

    y_labels = [f"{p['Tổ hợp cắt']} ({p['Số cây 11.7m']} cây)" for p in shown][::-1]
    ordered = shown[::-1]
    max_cuts = max(len(p.get("_cuts_raw", [])) for p in ordered)

    for slot_i in range(max_cuts):
        xs, texts, hovers = [], [], []
        for p in ordered:
            cuts = p.get("_cuts_raw", [])
            if slot_i < len(cuts):
                mk, ln = cuts[slot_i]
                xs.append(ln)
                texts.append(f"{mk}<br>{ln:.2f}m" if ln >= 1.1 else f"{ln:.2f}")
                hovers.append(f"<b>{p['Tổ hợp cắt']}</b> ({p['Số cây 11.7m']} cây)<br>Thanh {mk}: {ln:.3f} m")
            else:
                xs.append(0.0)
                texts.append("")
                hovers.append("")
        fig.add_trace(
            go.Bar(
                y=y_labels,
                x=xs,
                orientation="h",
                name=f"Đoạn cắt {slot_i + 1}",
                text=texts,
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(size=10, color="#ffffff"),
                marker=dict(color=palette[slot_i % len(palette)], line=dict(color=bg_col, width=1.2)),
                hovertext=hovers,
                hoverinfo="text",
                showlegend=False,
            )
        )

    # Phần dư cuối cây (màu vàng = đề-xê tái dùng, màu đỏ nhạt = phế liệu vụn)
    rem_xs, rem_texts, rem_colors, rem_hovers = [], [], [], []
    for p in ordered:
        rem = float(p.get("_rem_m", 0.0))
        rem_xs.append(rem)
        rem_texts.append(f"Dư {rem:.2f}m" if rem >= 0.45 else (f"{rem:.2f}" if rem >= 0.15 else ""))
        is_reus = rem >= reusable_min_m
        rem_colors.append("#eab308" if is_reus else "#ef4444")
        rem_hovers.append(
            f"<b>{p['Tổ hợp cắt']}</b><br>Phần dư: {rem:.3f} m "
            f"({'♻️ Đề-xê tái dùng' if is_reus else '🗑️ Phế liệu vụn'})"
        )

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=rem_xs,
            orientation="h",
            name="Phần dư (Vàng: Đề-xê | Đỏ: Vụn)",
            text=rem_texts,
            textposition="inside",
            insidetextanchor="middle",
            textfont=dict(size=10, color="#0f172a"),
            marker=dict(color=rem_colors, line=dict(color=bg_col, width=1.2)),
            hovertext=rem_hovers,
            hoverinfo="text",
            showlegend=True,
        )
    )

    fig.add_vline(x=stock_len_m, line_dash="dash", line_color="#94a3b8", line_width=1.4)
    fig.update_layout(
        barmode="stack",
        title=dict(
            text=f"Sơ đồ Detail cắt thép {diameter_label} trên cây chuẩn {stock_len_m:.1f}m (hiển thị {len(shown)} tổ hợp lớn nhất)",
            font=dict(size=13, color=txt_col),
        ),
        xaxis=dict(
            title="Chiều dài cây thép (m)",
            range=[0, stock_len_m + 0.3],
            color=txt_col,
            gridcolor="rgba(148,163,184,0.22)",
        ),
        yaxis=dict(color=txt_col),
        paper_bgcolor=bg_col,
        plot_bgcolor=bg_col,
        height=max(270, 38 * len(shown) + 95),
        margin=dict(l=16, r=16, t=44, b=36),
        legend=dict(orientation="h", yanchor="bottom", y=-0.22, xanchor="center", x=0.5, font=dict(color=txt_col, size=11)),
    )
    return fig


def export_bbs_cutting_excel_bytes(
    info: ProjectInfo,
    items: List[RebarMarkItem],
    cutting_result: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Xuất file Excel (.xlsx) gồm 3 sheet: 1. Bảng BBS theo số hiệu, 2. Tổng hợp đường kính, 3. Detail cắt thép 11.7m."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    cut = cutting_result or optimize_rebar_cutting(items)
    wb = Workbook()

    hdr_fill = PatternFill("solid", fgColor="0D5C2F")
    sub_fill = PatternFill("solid", fgColor="E6F4EC")
    hdr_font = Font(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    title_font = Font(name="Times New Roman", size=13, bold=True, color="0D5C2F")
    body_font = Font(name="Times New Roman", size=10)
    bold_font = Font(name="Times New Roman", size=10, bold=True)
    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def _style_sheet(ws, title: str, headers: List[str], rows_data: List[List[Any]], sum_cols: List[int]) -> None:
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        ws.cell(1, 1, title).font = title_font
        ws.cell(2, 1, f"Công trình: {info.project_name} | Địa điểm: {info.location} | Bê tông: {info.materials.concrete_grade}").font = Font(name="Times New Roman", size=10, italic=True)

        hdr_row = 4
        for ci, h in enumerate(headers, start=1):
            c = ws.cell(hdr_row, ci, h)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws.row_dimensions[hdr_row].height = 26

        cur_r = hdr_row + 1
        for r_vals in rows_data:
            for ci, val in enumerate(r_vals, start=1):
                c = ws.cell(cur_r, ci, val)
                c.font = body_font
                c.border = border
                c.alignment = Alignment(
                    horizontal="right" if isinstance(val, (int, float)) else "left",
                    vertical="center",
                    wrap_text=True,
                )
            cur_r += 1

        if rows_data and sum_cols:
            ws.cell(cur_r, 1, "TỔNG CỘNG").font = bold_font
            for ci in range(1, len(headers) + 1):
                c = ws.cell(cur_r, ci)
                c.fill = sub_fill
                c.border = border
                if ci in sum_cols:
                    col_l = get_column_letter(ci)
                    c.value = f"=SUM({col_l}{hdr_row + 1}:{col_l}{cur_r - 1})"
                    c.font = bold_font
                    c.alignment = Alignment(horizontal="right", vertical="center")

        ws.freeze_panes = f"A{hdr_row + 1}"
        for ci, h in enumerate(headers, start=1):
            max_len = max([len(str(h))] + [len(str(r[ci - 1])) for r in rows_data[:60]]) if rows_data else len(str(h))
            ws.column_dimensions[get_column_letter(ci)].width = min(44, max(12, max_len + 3))

    # Sheet 1: BBS chi tiết theo từng số hiệu
    ws1 = wb.active
    ws1.title = "1_ThongKe_SoHieu_BBS"
    h1 = [
        "Số hiệu",
        "Nhóm CK",
        "Cấu kiện",
        "Vị trí",
        "Hình dạng",
        "Kích thước đoạn (mm)",
        "Đường kính",
        "Mác thép",
        "L 1 thanh (m)",
        "SL/1CK",
        "Số CK",
        "Tổng thanh",
        "Tổng dài (m)",
        "TL riêng (kg/m)",
        "Tổng KL (kg)",
        "Nguồn thép",
    ]
    r1 = []
    for it in items:
        if it.total_bars <= 0:
            continue
        dims_str = " | ".join(f"{k}={v}" for k, v in it.dims_mm.items())
        r1.append(
            [
                it.mark,
                it.component_group,
                it.element_name,
                it.position_note,
                it.shape_code,
                dims_str,
                f"Ø{it.diameter_mm}",
                it.steel_grade,
                it.bar_length_m,
                it.bars_per_element,
                it.element_count,
                it.total_bars,
                it.total_length_m,
                it.unit_weight_kg_m,
                it.total_weight_kg,
                it.source_tag,
            ]
        )
    _style_sheet(ws1, "BẢNG THỐNG KÊ CHI TIẾT CỐT THÉP THEO SỐ HIỆU (BBS)", h1, r1, sum_cols=[12, 13, 15])

    # Sheet 2: Tổng hợp đặt hàng theo đường kính & cắt 11.7m
    ws2 = wb.create_sheet("2_TongHop_DatHang")
    h2 = [
        "Đường kính",
        "Quy cách",
        "Số cây 11.7m cần mua",
        "Tổng dài TK (m)",
        "KL thiết kế (kg)",
        "KL cần mua (kg)",
        "Đề-xê tái dùng (kg)",
        "Phế liệu cắt (kg)",
        "Hao hụt tổng (%)",
    ]
    r2 = [[row[col] for col in h2] for row in cut.get("summary_rows", [])]
    _style_sheet(ws2, "TỔNG HỢP ĐẶT HÀNG CỐT THÉP & HAO HỤT CẮT CÂY 11.7M", h2, r2, sum_cols=[3, 4, 5, 6, 7, 8])

    # Sheet 3: Detail tổ hợp cắt thép thi công 11.7m
    ws3 = wb.create_sheet("3_Detail_CatThep_11.7m")
    h3 = [
        "Đường kính",
        "Tổ hợp cắt",
        "Số cây 11.7m",
        "Chi tiết cắt trên 1 cây 11.7m",
        "Dài hữu ích / cây (m)",
        "Phần dư / cây (m)",
        "Phân loại dư",
        "Tỷ lệ dư (%)",
    ]
    r3 = [[row[col] for col in h3] for row in cut.get("cutting_patterns", [])]
    _style_sheet(ws3, f"BẢNG DETAIL TỔ HỢP CẮT THÉP THI CÔNG (CÂY CHUẨN {cut['stock_len_m']:.1f}M)", h3, r3, sum_cols=[3])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
