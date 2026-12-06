"""SSOT tổng hợp thông số triển khai thép & cấu tạo phức tạp dùng chung cho CAD (.dxf) và Thuyết minh Word (.docx).

Bao gồm 4 nhóm bài toán thực tế của nhà phố Việt Nam theo TCVN 5574:2018, TCVN 9386:2012 & TCVN 6084:2012:
1. Móng biên lệch tâm ranh đất & Dầm giằng cân bằng (Strap Beam) chịu mô-men âm căng thớ trên.
2. Chi tiết Mối nối thép cột (so le <= 50%), bẻ cổ chai 1:6 & vùng dồn đai nút khung.
3. Chi tiết Gia cường Lỗ mở Sàn (giếng trời / thông tầng / lỗ kỹ thuật): 2Ø12 mép + 2Ø12 xiên 45° góc.
4. Chi tiết Góc liên kết Vách Tầng hầm – Bản đáy – Mạch ngừng PVC Waterstop (+300 mm) hoặc Nút khung Dầm–Cột biên.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from core.design.foundation_settlement_eccentric import (
    design_eccentric_footing_and_strap_beam,
    infer_default_edge_eccentricity_m,
)
from exporters.cad_standards import format_rebar_callout_tcvn, normalize_rebar_grade_tcvn
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


@dataclass
class StrapBeamDetailSpec:
    foundation_id: str
    axis_id: str
    foundation_type: str
    L_mm: int
    B_mm: int
    H_mm: int
    eccentricity_m: float
    strap_span_m: float
    strap_b_mm: int
    strap_h_mm: int
    M_strap_top_kNm: float
    V_strap_kN: float
    R_A_des_kN: float
    dN_inner_des_kN: float
    top_rebar_label: str
    bot_rebar_label: str
    stirrup_label: str
    no_strap_ok: bool
    no_strap_desc: str
    with_strap_desc: str
    uplift_ok: bool
    strap_ok: bool
    status_label: str
    reason_note: str


@dataclass
class ColumnSpliceDetailSpec:
    col_id: str
    b_mm: int
    h_mm: int
    story_height_mm: int
    rebar_count: int
    rebar_diam_mm: int
    rebar_label: str
    rebar_grade: str
    stirrup_diam_mm: int
    stirrup_confine_spacing_mm: int
    stirrup_mid_spacing_mm: int
    stirrup_label: str
    lap_length_mm: int
    confine_zone_mm: int
    stagger_offset_mm: int
    bottleneck_slope: str
    max_splice_ratio_pct: int


@dataclass
class OpeningReinforcementItem:
    story_name: str
    label: str
    width_mm: int
    length_mm: int
    category: str
    edge_rebar_label: str
    diag_rebar_label: str
    anchor_len_mm: int
    note: str


@dataclass
class BasementCornerOrJointSpec:
    mode: str  # "basement" hoặc "exterior_joint"
    title: str
    wall_thick_mm: int
    slab_thick_mm: int
    waterstop_height_mm: int
    wall_rebar_label: str
    slab_rebar_label: str
    corner_anchor_mm: int
    waterproof_grade: str
    beam_b_mm: int
    beam_h_mm: int
    col_b_mm: int
    col_h_mm: int
    top_rebar_label: str
    bot_rebar_label: str
    joint_stirrup_label: str
    note: str


@dataclass
class ComplexDetailingBundle:
    strap_beam: StrapBeamDetailSpec
    column_splice: ColumnSpliceDetailSpec
    openings: List[OpeningReinforcementItem] = field(default_factory=list)
    corner_or_joint: Optional[BasementCornerOrJointSpec] = None
    concrete_grade: str = "B25"
    main_rebar_grade: str = "CB400-V"
    stirrup_rebar_grade: str = "CB240-T"


def _round_up_50(val: float) -> int:
    return int(math.ceil(max(50.0, float(val)) / 50.0) * 50)


def _pick_edge_foundation_record(info: ProjectInfo, results: ProjectResults) -> Dict[str, Any]:
    """Chọn móng biên đại diện (tải lớn nhất tại trục biên X) từ kết quả Bước 4 hoặc tạo bản ghi fallback."""
    f_list = list(getattr(results, "foundation_results", None) or [])
    x_first = info.grid.x_labels[0] if info.grid.x_labels else "1"
    x_last = info.grid.x_labels[-1] if info.grid.x_labels else "2"

    edge_cands = []
    for rec in f_list:
        if not isinstance(rec, dict):
            continue
        ax = str(rec.get("axis_id", "") or "").strip()
        parts = [p.strip() for p in ax.replace("Trục", "").split("-")]
        if parts and parts[0] in (x_first, x_last):
            edge_cands.append(rec)

    pool = edge_cands or [r for r in f_list if isinstance(r, dict)]
    if pool:
        pool.sort(key=lambda r: float(r.get("N_design_kN", 0.0) or 0.0), reverse=True)
        return pool[0]

    # Fallback khi người dùng chưa chạy thiết kế móng Bước 4
    n_st = max(1, len(info.stories or []))
    est_n_des = round(180.0 * n_st, 1)
    return {
        "foundation_id": "M1",
        "axis_id": f"{x_first}-{info.grid.y_labels[0] if info.grid.y_labels else 'A'}",
        "foundation_type": getattr(info.soil, "foundation_type", "Móng đơn"),
        "L_m": 1.6,
        "B_m": 1.4,
        "H_m": 0.55,
        "Df_m": float(getattr(info.soil, "foundation_depth_m", 1.5) or 1.5),
        "N_design_kN": est_n_des,
        "N_std_kN": round(est_n_des / 1.2, 1),
    }


def _build_strap_beam_spec(info: ProjectInfo, results: ProjectResults) -> StrapBeamDetailSpec:
    rec = _pick_edge_foundation_record(info, results)
    e_m, span_m, reason = infer_default_edge_eccentricity_m(info, rec)
    if e_m <= 0.05:
        l_m = float(rec.get("L_m", 1.6) or 1.6)
        b_m = float(rec.get("B_m", 1.4) or 1.4)
        col_c = max(0.20, float(getattr(info.preliminary, "col_h_mm", 250) or 250) / 1000.0)
        e_m = max(0.20, round(0.5 * (min(l_m, b_m) - col_c), 2))
        reason = "Móng biên giáp ranh đất nhà phố (ước tính độ lệch tâm dịch vào trong)"

    # Kích thước đà kiềng mặc định thực tế: 250x500 (tăng lên 300x600 nếu tải biên lớn)
    n_des = float(rec.get("N_design_kN", 350.0) or 350.0)
    sb_b = 300 if n_des >= 850.0 else 250
    sb_h = 600 if n_des >= 850.0 else 500
    res = design_eccentric_footing_and_strap_beam(
        info=info,
        found_rec=rec,
        eccentricity_m=e_m,
        strap_span_m=span_m,
        strap_b_mm=sb_b,
        strap_h_mm=sb_h,
    )
    # Nếu tiết diện mặc định chưa đạt dẻo/cắt, thử nâng tiết diện 1 bậc để bản vẽ hiển thị phương án khả thi
    if not res.get("strap_ok", False):
        for cand_b, cand_h in ((250, 550), (300, 600), (300, 700), (350, 750)):
            if cand_b * cand_h <= sb_b * sb_h:
                continue
            cand_res = design_eccentric_footing_and_strap_beam(
                info=info,
                found_rec=rec,
                eccentricity_m=e_m,
                strap_span_m=span_m,
                strap_b_mm=cand_b,
                strap_h_mm=cand_h,
            )
            if cand_res.get("strap_ok", False):
                sb_b, sb_h, res = cand_b, cand_h, cand_res
                break

    L_mm = int(round(max(1.0, float(rec.get("L_m", 1.6) or 1.6)) * 1000.0))
    B_mm = int(round(max(1.0, float(rec.get("B_m", 1.4) or 1.4)) * 1000.0))
    H_mm = int(round(max(0.45, float(rec.get("H_m", 0.55) or 0.55)) * 1000.0))

    return StrapBeamDetailSpec(
        foundation_id=str(res.get("foundation_id") or rec.get("foundation_id") or "M1"),
        axis_id=str(res.get("axis_id") or rec.get("axis_id") or "1-A"),
        foundation_type=str(rec.get("foundation_type", info.soil.foundation_type)),
        L_mm=L_mm,
        B_mm=B_mm,
        H_mm=H_mm,
        eccentricity_m=float(res.get("eccentricity_m", e_m)),
        strap_span_m=float(res.get("strap_span_m", span_m)),
        strap_b_mm=sb_b,
        strap_h_mm=sb_h,
        M_strap_top_kNm=float(res.get("M_strap_top_kNm", 0.0)),
        V_strap_kN=float(res.get("V_strap_kN", 0.0)),
        R_A_des_kN=float(res.get("R_A_des_kN", 0.0)),
        dN_inner_des_kN=float(res.get("dN_inner_des_kN", 0.0)),
        top_rebar_label=format_rebar_callout_tcvn(res.get("top_rebar_label", "3Ø18")),
        bot_rebar_label=format_rebar_callout_tcvn(res.get("bot_rebar_label", "2Ø16")),
        stirrup_label=format_rebar_callout_tcvn(res.get("stirrup_label", "Ø8a150/200")),
        no_strap_ok=bool(res.get("no_strap_ok", False)),
        no_strap_desc=str(res.get("no_strap_desc", "")),
        with_strap_desc=str(res.get("with_strap_desc", "")),
        uplift_ok=bool(res.get("uplift_ok", True)),
        strap_ok=bool(res.get("strap_ok", True)),
        status_label=str(res.get("status_label", "✅ ĐẠT")).replace("✅ ", "").replace("❌ ", ""),
        reason_note=reason,
    )


def _build_column_splice_spec(info: ProjectInfo, results: ProjectResults) -> ColumnSpliceDetailSpec:
    cols = [c for c in (getattr(results, "column_results", None) or []) if isinstance(c, dict)]
    gov = None
    if cols:
        cols.sort(key=lambda c: (int(c.get("bar_diam_mm", 0) or 0), float(c.get("N_design_kN", 0.0) or 0.0)), reverse=True)
        gov = cols[0]

    b_mm = int((gov or {}).get("b_mm", getattr(info.preliminary, "col_b_mm", 200) or 200))
    h_mm = int((gov or {}).get("h_mm", getattr(info.preliminary, "col_h_mm", 300) or 300))
    d_mm = int((gov or {}).get("bar_diam_mm", 18) or 18)
    n_bars = int((gov or {}).get("bar_count", 6) or 6)
    col_id = str((gov or {}).get("col_id", "C1") or "C1")
    story_h_mm = int(round((float(info.stories[0].height_m) if info.stories else 3.6) * 1000.0))

    # TCVN 5574:2018 §10.3.30 & TCVN 9386:2012 vùng dồn đai cột
    lap_len = _round_up_50(max(40.0 * d_mm, 600.0))
    stagger = _round_up_50(1.3 * lap_len)
    confine = _round_up_50(max(float(max(b_mm, h_mm)), story_h_mm / 6.0, 500.0))
    d_st = 8 if d_mm <= 20 else 10
    s_conf = min(100, 8 * d_mm)
    s_mid = min(200, 15 * d_mm)
    rebar_lbl = format_rebar_callout_tcvn((gov or {}).get("rebar_label") or f"{n_bars}Ø{d_mm}")
    st_lbl = format_rebar_callout_tcvn(f"Ø{d_st}a{s_conf}/{s_mid}")

    return ColumnSpliceDetailSpec(
        col_id=col_id,
        b_mm=b_mm,
        h_mm=h_mm,
        story_height_mm=story_h_mm,
        rebar_count=n_bars,
        rebar_diam_mm=d_mm,
        rebar_label=rebar_lbl,
        rebar_grade=normalize_rebar_grade_tcvn(getattr(info.materials, "main_rebar_grade", "CB400-V")),
        stirrup_diam_mm=d_st,
        stirrup_confine_spacing_mm=s_conf,
        stirrup_mid_spacing_mm=s_mid,
        stirrup_label=st_lbl,
        lap_length_mm=lap_len,
        confine_zone_mm=confine,
        stagger_offset_mm=stagger,
        bottleneck_slope="1:6 (≤ 16.7%)",
        max_splice_ratio_pct=50,
    )


def _build_opening_reinforcement_items(info: ProjectInfo) -> List[OpeningReinforcementItem]:
    items: List[OpeningReinforcementItem] = []
    seen = set()

    for s_idx, st in enumerate(info.stories or []):
        for op in getattr(st, "slab_openings", None) or []:
            if isinstance(op, dict):
                if op.get("enabled", True) is False:
                    continue
                if all(k in op for k in ("x0_m", "y0_m", "x1_m", "y1_m")):
                    w_m = abs(float(op["x1_m"]) - float(op["x0_m"]))
                    l_m = abs(float(op["y1_m"]) - float(op["y0_m"]))
                else:
                    w_m = float(op.get("width_m", op.get("lx_m", 0.8)) or 0.8)
                    l_m = float(op.get("length_m", op.get("ly_m", 1.2)) or 1.2)
                lbl = str(op.get("label") or op.get("name") or "Lỗ mở sàn").strip()
            else:
                if getattr(op, "enabled", True) is False:
                    continue
                w_m = float(getattr(op, "width_m", getattr(op, "lx_m", 0.8)) or 0.8)
                l_m = float(getattr(op, "length_m", getattr(op, "ly_m", 1.2)) or 1.2)
                lbl = str(getattr(op, "label", "") or "Lỗ mở sàn").strip()
            w_mm = int(round(max(0.2, w_m) * 1000.0))
            l_mm = int(round(max(0.2, l_m) * 1000.0))
            sig = (lbl, w_mm, l_mm)
            if sig in seen:
                continue
            seen.add(sig)
            max_dim = max(w_mm, l_mm)
            if max_dim <= 300:
                cat = "Lỗ kỹ thuật nhỏ (≤ 300 mm)"
                edge_r, diag_r, anc = "Nắn thép sàn tránh lỗ", "Không yêu cầu", 300
                note = "Không cắt thép sàn chịu lực; uốn nắn thanh thép đi vòng qua mép lỗ."
            elif max_dim <= 1000:
                cat = "Lỗ mở trung bình (300–1000 mm)"
                edge_r, diag_r, anc = "2Ø12 mỗi mép (4 mép)", "2Ø12 xiên 45° mỗi góc", 500
                note = "Bổ sung thép gia cường 2 lớp song song 4 mép + thép xiên 45° chống nứt góc."
            else:
                cat = "Lỗ mở lớn (> 1000 mm — Giếng trời / Thông tầng)"
                edge_r, diag_r, anc = "Dầm bo biên + 2Ø12 gia cường", "2Ø12 xiên 45° mỗi góc", 600
                note = "Bắt buộc bố trí dầm phụ bo viền chịu tải cạnh lỗ mở kết hợp thép xiên 45° góc."
            items.append(
                OpeningReinforcementItem(
                    story_name=st.name,
                    label=lbl,
                    width_mm=w_mm,
                    length_mm=l_mm,
                    category=cat,
                    edge_rebar_label=format_rebar_callout_tcvn(edge_r),
                    diag_rebar_label=format_rebar_callout_tcvn(diag_r),
                    anchor_len_mm=anc,
                    note=note,
                )
            )

    # Nếu chưa khai báo lỗ mở riêng, bổ sung điển hình lỗ kỹ thuật/giếng trời tiêu chuẩn để hướng dẫn thi công
    if not items:
        items.append(
            OpeningReinforcementItem(
                story_name="Các tầng điển hình",
                label="Lỗ mở Giếng trời / Hộp kỹ thuật điển hình",
                width_mm=800,
                length_mm=1000,
                category="Lỗ mở trung bình (300–1000 mm)",
                edge_rebar_label=format_rebar_callout_tcvn("2Ø12 mỗi mép (4 mép)"),
                diag_rebar_label=format_rebar_callout_tcvn("2Ø12 xiên 45° mỗi góc"),
                anchor_len_mm=500,
                note="Áp dụng cho toàn bộ lỗ thông tầng, hộp gen kỹ thuật MEP có cạnh > 300 mm trên sàn.",
            )
        )
    return items[:8]


def _build_corner_or_joint_spec(info: ProjectInfo, results: ProjectResults) -> BasementCornerOrJointSpec:
    aux_list = [x for x in (getattr(results, "aux_results", None) or []) if isinstance(x, dict)]
    bm_aux = next((x for x in aux_list if x.get("kind") == "basement"), None)
    has_bm = bool((getattr(info, "basement", None) is not None and info.basement.enabled) or bm_aux is not None)

    bm_b = int(getattr(info.preliminary, "beam_x_b_mm", 200) or 200)
    bm_h = int(getattr(info.preliminary, "beam_x_h_mm", 400) or 400)
    col_b = int(getattr(info.preliminary, "col_b_mm", 200) or 200)
    col_h = int(getattr(info.preliminary, "col_h_mm", 300) or 300)

    if has_bm:
        tw = int(float((bm_aux or {}).get("wall_thick_mm", getattr(info.basement, "wall_thick_mm", 250) or 250)))
        tb = int(float((bm_aux or {}).get("bottom_slab_mm", getattr(info.basement, "bottom_slab_mm", 300) or 300)))
        w_reb = format_rebar_callout_tcvn((bm_aux or {}).get("wall_rebar_v_outer", "Ø12a150 (2 lớp)"))
        s_reb = format_rebar_callout_tcvn((bm_aux or {}).get("slab_rebar_label", "Ø12a150 (2 lớp)"))
        return BasementCornerOrJointSpec(
            mode="basement",
            title="CHI TIẾT GÓC VÁCH HẦM – BẢN ĐÁY & MẠCH NGỪNG PVC WATERSTOP",
            wall_thick_mm=tw,
            slab_thick_mm=tb,
            waterstop_height_mm=300,
            wall_rebar_label=w_reb,
            slab_rebar_label=s_reb,
            corner_anchor_mm=600,
            waterproof_grade="W8 (Phụ gia chống thấm)",
            beam_b_mm=bm_b,
            beam_h_mm=bm_h,
            col_b_mm=col_b,
            col_h_mm=col_h,
            top_rebar_label="",
            bot_rebar_label="",
            joint_stirrup_label="",
            note="Mạch ngừng đổ bê tông chân vách đặt cao hơn mặt bản đáy +300 mm, lắp băng cản nước PVC Waterstop V200 chính giữa vách; thanh chữ L góc vách–đáy neo đủ ≥ 40Ø.",
        )

    # Không có tầng hầm -> vẽ chi tiết cấu tạo Nút khung Dầm–Cột Biên (neo móc 90° chuẩn TCVN 5574:2018)
    gov_bm = next((b for b in (getattr(results, "beam_results", None) or []) if isinstance(b, dict)), None)
    top_lbl = format_rebar_callout_tcvn(((gov_bm or {}).get("top_left") or {}).get("rebar_label", "3Ø18"))
    bot_lbl = format_rebar_callout_tcvn(((gov_bm or {}).get("bot_mid") or {}).get("rebar_label", "3Ø16"))
    return BasementCornerOrJointSpec(
        mode="exterior_joint",
        title="CHI TIẾT NEO THÉP NÚT KHUNG DẦM – CỘT BIÊN (TCVN 5574:2018)",
        wall_thick_mm=0,
        slab_thick_mm=int(getattr(info.preliminary, "slab_thick_mm", 120) or 120),
        waterstop_height_mm=0,
        wall_rebar_label="",
        slab_rebar_label="",
        corner_anchor_mm=720,
        waterproof_grade="",
        beam_b_mm=int((gov_bm or {}).get("b_mm", bm_b) or bm_b),
        beam_h_mm=int((gov_bm or {}).get("h_mm", bm_h) or bm_h),
        col_b_mm=col_b,
        col_h_mm=col_h,
        top_rebar_label=top_lbl,
        bot_rebar_label=bot_lbl,
        joint_stirrup_label=format_rebar_callout_tcvn("Ø8a100 (Trong lõi nút)"),
        note="Thép chủ lớp trên dầm neo qua trục cột biên tới mép ngoài cốt dọc cột rồi bẻ xuống ≥ 15Ø (tổng chiều dài neo ≥ 40Ø); bố trí tối thiểu 3 đai cột Ø8a100 bên trong lõi nút khung.",
    )


def build_complex_detailing_specs(
    info: ProjectInfo,
    results: ProjectResults,
) -> ComplexDetailingBundle:
    """Xây dựng gói SSOT 4 chi tiết cấu tạo phức tạp đồng bộ 100% giữa bản vẽ DXF và Thuyết minh Word."""
    info.ensure_story_layouts()
    return ComplexDetailingBundle(
        strap_beam=_build_strap_beam_spec(info, results),
        column_splice=_build_column_splice_spec(info, results),
        openings=_build_opening_reinforcement_items(info),
        corner_or_joint=_build_corner_or_joint_spec(info, results),
        concrete_grade=str(getattr(info.materials, "concrete_grade", "B25") or "B25"),
        main_rebar_grade=normalize_rebar_grade_tcvn(getattr(info.materials, "main_rebar_grade", "CB400-V")),
        stirrup_rebar_grade=normalize_rebar_grade_tcvn(getattr(info.materials, "stirrup_rebar_grade", "CB240-T"), default="CB240-T"),
    )
