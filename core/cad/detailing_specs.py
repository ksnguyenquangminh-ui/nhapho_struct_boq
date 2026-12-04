"""Tầng SSOT hình học triển khai cốt thép Dầm & Cột (TCVN 5574:2018).

Cả Bản vẽ xem trước Bước 4 (Plotly) và Bộ xuất AutoCAD DXF (Bước 6) đều đọc trực tiếp từ module này
để bảo đảm khớp 1-1 tuyệt đối:
- Tọa độ thanh thép (hàng 1 / hàng 2), khe hở đá, móc neo 90° vào cột biên.
- 3 vùng cốt đai (50 | L_gối | L_nhịp | L_gối | 50) có tổng bằng đúng thông thủy nhịp.
- Vòng tròn số hiệu thanh (01, 02, 03...) đồng nhất giữa mặt cắt dọc, mặt cắt ngang MC 1-1..n-n và liên kết BBS (SH..).
- Tự động ngắt dòng có nét cắt gãy khi tuyến dầm dài vượt khổ giấy A3 tỷ lệ 1/25.
- Mặt bằng & Mặt cắt Cột (C1, C2...) tôn trọng ép biên và xoay tiết diện 0°/90° SSOT, có đai C khi >= 6 thanh.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from core.design.rebar_user_check import parse_stirrup_label
from core.geometry.layout_resolver import resolve_column_placement
from models.project_model import ProjectInfo, make_column_axis_id

logger = logging.getLogger(__name__)


# ==============================================================================
# 1. CẤU TRÚC DỮ LIỆU SSOT CHO DẦM & CỘT
# ==============================================================================
@dataclass
class SectionBarDot:
    x_mm: float
    y_mm: float
    diam_mm: int
    mark_no: str
    is_top: bool
    is_extra: bool
    layer_idx: int  # 1 = Hàng ngoài sát đai, 2 = Hàng trong


@dataclass
class BeamBarSpec:
    mark_no: str              # "01", "02", "03"... (hiển thị trong vòng tròn BLK_SOHIEU)
    bbs_mark: str             # "SH12"... (khớp 1-1 với BBS nếu có)
    role: str                 # "top_main", "bot_main", "top_add_left", "top_add_mid", "top_add_right", "bot_add"
    count: int
    diam_mm: int
    x_start_mm: float
    x_end_mm: float
    is_top: bool
    layer_idx: int            # 1 hoặc 2
    hook_left_mm: float = 0.0
    hook_right_mm: float = 0.0
    span_idx: int = 0
    support_idx: int = -1

    @property
    def label(self) -> str:
        return f"{self.count}Ø{self.diam_mm}"


@dataclass
class BeamSpanSpec:
    span_idx: int
    beam_id: str
    b_mm: int
    h_mm: int
    span_cc_mm: float         # Nhịp tim-tim (mm)
    clear_span_mm: float      # Thông thủy giữa 2 mép cột (mm)
    x_clear_start_mm: float
    x_clear_end_mm: float
    edge_gap_mm: float        # 50 mm sát mép cột chuẩn thi công
    stirrup_sup_l_mm: float   # Vùng đai dày gối trái (L/4)
    stirrup_mid_mm: float     # Vùng đai thưa giữa nhịp (L/2)
    stirrup_sup_r_mm: float   # Vùng đai dày gối phải (L/4)
    stirrup_diam_mm: int
    s_sup_mm: int
    s_mid_mm: int
    bot_add_cut_l_mm: float   # Khoảng từ mép cột trái đến đầu thanh tăng cường dưới
    bot_add_len_mm: float     # Chiều dài thanh tăng cường dưới giữa nhịp (0 nếu không có)
    bot_add_cut_r_mm: float
    top_add_l_len_mm: float   # Đoạn vươn thanh tăng cường trên từ mép cột trái (0 nếu không có)
    top_add_r_len_mm: float   # Đoạn vươn thanh tăng cường trên từ mép cột phải (0 nếu không có)

    @property
    def stirrup_sup_label(self) -> str:
        return f"Ø{self.stirrup_diam_mm}a{self.s_sup_mm}"

    @property
    def stirrup_mid_label(self) -> str:
        return f"Ø{self.stirrup_diam_mm}a{self.s_mid_mm}"


@dataclass
class BeamCutSectionSpec:
    cut_index: int            # 1, 2, 3... -> MC 1-1, MC 2-2...
    cut_name: str             # "MC 1-1"
    x_cut_mm: float           # Vị trí đường cắt dọc trục dầm (mm)
    span_idx: int
    zone_kind: str            # "support_left", "mid_span", "support_right"
    b_mm: int
    h_mm: int
    elevation_m: float
    stirrup_label: str        # "Ø8a150" hoặc "Ø8a200"
    top_main_count: int
    top_main_diam: int
    top_main_mark: str
    top_add_count: int
    top_add_diam: int
    top_add_mark: str
    bot_main_count: int
    bot_main_diam: int
    bot_main_mark: str
    bot_add_count: int
    bot_add_diam: int
    bot_add_mark: str
    bars: List[SectionBarDot] = field(default_factory=list)
    top_in_one_layer: bool = True
    bot_in_one_layer: bool = True


@dataclass
class BeamRowSegment:
    row_index: int
    x_min_mm: float
    x_max_mm: float
    break_left: bool
    break_right: bool
    span_indices: List[int]
    cut_sections: List[BeamCutSectionSpec]


@dataclass
class BeamDetailingSpec:
    line_id: str
    beam_code: str            # "DN1", "DD1", "DP1"...
    story_name: str
    elevation_m: float
    b_mm: int
    h_mm: int
    is_continuous: bool
    support_names: List[str]
    col_widths_mm: List[float]
    col_x0_mm: List[float]
    col_x1_mm: List[float]
    total_length_mm: float
    spans: List[BeamSpanSpec]
    bars: List[BeamBarSpec]
    cut_sections: List[BeamCutSectionSpec]

    @property
    def title_label(self) -> str:
        return f"MC DẦM {self.beam_code} ({self.b_mm}x{self.h_mm})"


@dataclass
class ColumnSectionSpec:
    type_code: str            # "C1", "C2", "C3"...
    b_mm: int                 # Cạnh theo phương X (mm)
    h_mm: int                 # Cạnh theo phương Y (mm)
    rebar_count: int
    rebar_diam_mm: int
    stirrup_diam_mm: int
    s_sup_mm: int
    s_mid_mm: int
    stirrup_label: str        # "Ø8a100-200"
    bar_coords_mm: List[Tuple[float, float]]
    top_row_count: int
    bot_row_count: int
    mid_side_count: int
    c_ties_segments_mm: List[Tuple[Tuple[float, float], Tuple[float, float]]]
    bbs_main_mark: str = ""
    bbs_stirrup_mark: str = ""
    axis_ids: List[str] = field(default_factory=list)


@dataclass
class ColumnPlanItemSpec:
    axis_id: str
    type_code: str
    b_mm: int
    h_mm: int
    x0_mm: float
    y0_mm: float
    x1_mm: float
    y1_mm: float
    cx_mm: float
    cy_mm: float


@dataclass
class ColumnStorySheetSpec:
    story_index: int
    story_name: str
    concrete_grade: str
    x_coords_mm: List[float]
    y_coords_mm: List[float]
    x_labels: List[str]
    y_labels: List[str]
    plan_items: List[ColumnPlanItemSpec]
    section_types: List[ColumnSectionSpec]


# ==============================================================================
# 2. HÀM PHỤ TRỢ: LÀM TRÒN THI CÔNG, ÁNH XẠ BBS & TỌA ĐỘ MẶT CẮT NGANG DẦM
# ==============================================================================
def _round_50(val: float, minimum: float = 50.0) -> float:
    return max(float(minimum), round(float(val) / 50.0) * 50.0)


def _fmt_mark(idx: int) -> str:
    return f"{int(idx):02d}"


def _lookup_bbs_mark(
    bbs_items: Optional[Sequence[Any]],
    elem_keys: Sequence[str],
    pos_keywords: Sequence[str],
    diam_mm: int,
) -> str:
    """Tra cứu số hiệu SH trong danh sách BBS (nếu có) để đồng bộ 1-1 với bảng thống kê thép."""
    if not bbs_items:
        return ""
    keys_low = [str(k).lower() for k in elem_keys if k]
    pos_low = [str(k).lower() for k in pos_keywords if k]
    for it in bbs_items:
        if int(getattr(it, "diameter_mm", 0) or 0) != int(diam_mm):
            continue
        el_s = str(getattr(it, "element_name", "") or "").lower()
        pos_s = str(getattr(it, "position_note", "") or "").lower()
        if any(k in el_s for k in keys_low) and all(pk in pos_s for pk in pos_low):
            return str(getattr(it, "mark", "") or "")
    return ""


def _resolve_story_elevation_m(info: Optional[ProjectInfo], story_name: str, fallback: float = 3.4) -> float:
    if info is None or not getattr(info, "stories", None):
        return float(fallback)
    acc = 0.0
    for st in info.stories:
        acc += float(getattr(st, "height_m", 3.4) or 3.4)
        if str(getattr(st, "name", "")) == str(story_name):
            return round(acc, 3)
    return round(float(info.stories[0].height_m or fallback), 3)


def compute_beam_section_bars_mm(
    b_mm: int,
    h_mm: int,
    top_main_n: int,
    top_main_d: int,
    top_main_mark: str,
    top_add_n: int,
    top_add_d: int,
    top_add_mark: str,
    bot_main_n: int,
    bot_main_d: int,
    bot_main_mark: str,
    bot_add_n: int,
    bot_add_d: int,
    bot_add_mark: str,
    stirrup_diam_mm: int = 8,
) -> Tuple[List[SectionBarDot], bool, bool]:
    """Sinh tọa độ chuẩn (x_mm, y_mm) mọi thanh dọc trên mặt cắt ngang dầm (gốc 0,0 tại góc dưới trái)."""
    cover = float(MIN_CONCRETE_COVER_MM.get("beam", 25))
    d_st = float(max(6, int(stirrup_diam_mm or 8)))
    avail_w = max(60.0, float(b_mm) - 2.0 * (cover + d_st))
    dots: List[SectionBarDot] = []

    def _layout_face(
        n_m: int, d_m: int, mk_m: str, n_a: int, d_a: int, mk_a: str, is_top: bool
    ) -> bool:
        n_m = max(2, int(n_m or 2))
        d_m = max(10, int(d_m or 16))
        n_a = max(0, int(n_a or 0))
        d_a = int(d_a or 0) if n_a > 0 else 0

        margin_m = cover + d_st + d_m / 2.0
        if n_m == 1:
            xs_m = [b_mm / 2.0]
        else:
            xs_m = [margin_m + i * (b_mm - 2.0 * margin_m) / (n_m - 1) for i in range(n_m)]
        y1_m = (h_mm - (cover + d_st + d_m / 2.0)) if is_top else (cover + d_st + d_m / 2.0)

        if n_a <= 0 or d_a <= 0:
            min_cl = max(30.0, float(d_m)) if is_top else max(25.0, float(d_m))
            cl0 = (avail_w - n_m * d_m) / max(n_m - 1, 1)
            if cl0 >= min_cl - 0.5 or n_m <= 2:
                for xm in xs_m:
                    dots.append(SectionBarDot(xm, y1_m, d_m, mk_m, is_top, False, 1))
                return True
            n1 = max(2, int(math.ceil(n_m / 2.0)))
            n2 = max(0, n_m - n1)
            xs1 = [margin_m + i * (b_mm - 2.0 * margin_m) / max(1, n1 - 1) for i in range(n1)]
            for xm in xs1:
                dots.append(SectionBarDot(xm, y1_m, d_m, mk_m, is_top, False, 1))
            if n2 > 0:
                dy = float(d_m) + min_cl
                y2 = (y1_m - dy) if is_top else (y1_m + dy)
                xs2 = [xs1[0], xs1[-1]] if n2 == 2 else xs1[:n2]
                for xa in xs2:
                    dots.append(SectionBarDot(xa, y2, d_m, mk_m, is_top, False, 2))
            return False

        d_max = max(d_m, d_a)
        min_cl = max(30.0, float(d_max)) if is_top else max(25.0, float(d_max))
        clear_l1 = (avail_w - (n_m * d_m + n_a * d_a)) / max(n_m + n_a - 1, 1)

        if clear_l1 >= min_cl - 0.5 and n_m == 2:
            # Ưu tiên đặt chung Hàng 1 (chuẩn mẫu 1.pdf: 2Ø16 + 1Ø16 trên cùng 1 hàng)
            diams_seq = [(d_m, mk_m, False)] + [(d_a, mk_a, True)] * n_a + [(d_m, mk_m, False)]
            cur_x = cover + d_st
            for d_cur, mk_cur, is_ex in diams_seq:
                cx = cur_x + d_cur / 2.0
                yc = (h_mm - (cover + d_st + d_cur / 2.0)) if is_top else (cover + d_st + d_cur / 2.0)
                dots.append(SectionBarDot(cx, yc, d_cur, mk_cur, is_top, is_ex, 1))
                cur_x += d_cur + clear_l1
            return True

        # Tách Hàng 2 thẳng trục sát đai (chuẩn mẫu 1.pdf DN2: 2Ø16 hàng 1 + 2Ø16 hàng 2)
        for xm in xs_m:
            dots.append(SectionBarDot(xm, y1_m, d_m, mk_m, is_top, False, 1))
        dy = d_m / 2.0 + d_a / 2.0 + min_cl
        y2 = (y1_m - dy) if is_top else (y1_m + dy)
        if n_a == 1:
            xs_a = [b_mm / 2.0]
        elif n_a == 2:
            xs_a = [xs_m[0], xs_m[-1]]
        else:
            margin_a = cover + d_st + d_a / 2.0
            xs_a = [margin_a + i * (b_mm - 2.0 * margin_a) / (n_a - 1) for i in range(n_a)]
        for xa in xs_a:
            dots.append(SectionBarDot(xa, y2, d_a, mk_a, is_top, True, 2))
        return False

    top_one = _layout_face(top_main_n, top_main_d, top_main_mark, top_add_n, top_add_d, top_add_mark, True)
    bot_one = _layout_face(bot_main_n, bot_main_d, bot_main_mark, bot_add_n, bot_add_d, bot_add_mark, False)
    return dots, top_one, bot_one


def _short_beam_code(line_spans: Sequence[Dict[str, Any]], fallback: str = "D1") -> str:
    raw = str(line_spans[0].get("beam_id", fallback) or fallback).strip()
    if "-T" in raw:
        return raw.split("-T")[0]
    return raw


# ==============================================================================
# 3. DỰNG SPEC CHI TIẾT DẦM (ĐƠN NHỊP HOẶC LIÊN TỤC N NHỊP)
# ==============================================================================
def build_beam_detailing_spec(
    line_spans: Sequence[Dict[str, Any]],
    info: Optional[ProjectInfo] = None,
    bbs_items: Optional[Sequence[Any]] = None,
    beam_code_override: Optional[str] = None,
    elevation_m: Optional[float] = None,
) -> BeamDetailingSpec:
    """Dựng toàn bộ đặc tả hình học cốt thép cho 1 tuyến dầm (1 hoặc nhiều nhịp) dùng chung Plotly & DXF."""
    if not line_spans:
        raise ValueError("line_spans rỗng — không thể dựng BeamDetailingSpec.")

    n_sp = len(line_spans)
    first = line_spans[0]
    story_name = str(first.get("story_name", "Tầng 1") or "Tầng 1")
    elev_m = (
        float(elevation_m)
        if elevation_m is not None
        else _resolve_story_elevation_m(info, story_name, fallback=3.6)
    )
    beam_code = beam_code_override or _short_beam_code(line_spans)
    line_id = str(first.get("beam_line_id") or f"LINE-{beam_code}")

    # Bề rộng cột đỡ tại N+1 gối (mặc định đọc sơ bộ cột, nếu không có lấy 200..250mm)
    default_cw = 200.0
    if info is not None and getattr(info, "preliminary", None) is not None:
        default_cw = float(max(200, min(350, int(getattr(info.preliminary, "col_b_mm", 200) or 200))))
    col_widths: List[float] = [default_cw for _ in range(n_sp + 1)]
    sup_names: List[str] = [str(first.get("left_support_name", "1"))] + [
        str(sp.get("right_support_name", str(idx + 2))) for idx, sp in enumerate(line_spans)
    ]

    # Tọa độ cột & thông thủy từng nhịp dọc trục X (mm)
    col_x0: List[float] = []
    col_x1: List[float] = []
    spans_spec: List[BeamSpanSpec] = []
    cur_x = 0.0

    for k, sp in enumerate(line_spans):
        cw_l = col_widths[k]
        cw_r = col_widths[k + 1]
        col_x0.append(cur_x)
        col_x1.append(cur_x + cw_l)

        span_cc_mm = max(1200.0, round(float(sp.get("span_m", 4.0) or 4.0) * 1000.0))
        clear_mm = max(800.0, span_cc_mm - 0.5 * (cw_l + cw_r))
        x_cl0 = cur_x + cw_l
        x_cl1 = x_cl0 + clear_mm

        # Chia 3 vùng cốt đai chuẩn mẫu 1.pdf / 2.pdf: 50 | L_gối | L_nhịp | L_gối | 50
        edge_gap = 50.0 if clear_mm >= 600.0 else 0.0
        usable = max(100.0, clear_mm - 2.0 * edge_gap)
        l_sup = _round_50(clear_mm / 4.0, minimum=150.0)
        if 2.0 * l_sup >= usable - 100.0:
            l_sup = _round_50(usable / 3.0, minimum=100.0)
        l_mid = max(0.0, usable - 2.0 * l_sup)

        sd, s_sup, s_mid = parse_stirrup_label((sp.get("shear") or {}).get("label", ""), 8, 150, 200)

        # Cắt thanh tăng cường bụng nhịp (0.75L thông thủy -> 2 bên mép cột cách ~0.125L làm tròn 50mm)
        bm_z = sp.get("bot_mid") or {}
        has_bot_add = int(bm_z.get("add_count", 0) or 0) > 0 and int(bm_z.get("add_diam_mm", 0) or 0) > 0
        bot_cut_l = _round_50(0.15 * clear_mm, minimum=200.0) if has_bot_add else 0.0
        bot_cut_r = bot_cut_l
        bot_add_len = max(0.0, clear_mm - bot_cut_l - bot_cut_r) if has_bot_add else 0.0

        tl_z = sp.get("top_left") or {}
        tr_z = sp.get("top_right") or {}
        top_add_l = _round_50(clear_mm / 3.0, minimum=450.0) if (int(tl_z.get("add_count", 0) or 0) > 0) else 0.0
        top_add_r = _round_50(clear_mm / 3.0, minimum=450.0) if (int(tr_z.get("add_count", 0) or 0) > 0) else 0.0

        spans_spec.append(
            BeamSpanSpec(
                span_idx=k,
                beam_id=str(sp.get("beam_id", f"{beam_code}-{k+1}")),
                b_mm=int(sp.get("b_mm", 200) or 200),
                h_mm=int(sp.get("h_mm", 400) or 400),
                span_cc_mm=span_cc_mm,
                clear_span_mm=clear_mm,
                x_clear_start_mm=x_cl0,
                x_clear_end_mm=x_cl1,
                edge_gap_mm=edge_gap,
                stirrup_sup_l_mm=l_sup,
                stirrup_mid_mm=l_mid,
                stirrup_sup_r_mm=l_sup,
                stirrup_diam_mm=int(sd),
                s_sup_mm=int(s_sup),
                s_mid_mm=int(s_mid),
                bot_add_cut_l_mm=bot_cut_l,
                bot_add_len_mm=bot_add_len,
                bot_add_cut_r_mm=bot_cut_r,
                top_add_l_len_mm=top_add_l,
                top_add_r_len_mm=top_add_r,
            )
        )
        cur_x = x_cl1

    col_x0.append(cur_x)
    col_x1.append(cur_x + col_widths[-1])
    total_len = col_x1[-1]

    b_ref = max(sp.b_mm for sp in spans_spec)
    h_ref = max(sp.h_mm for sp in spans_spec)
    cov_end = 30.0
    hook_v = max(160.0, float(h_ref) - 70.0)

    # Đánh số hiệu thanh thép tuần tự chuẩn mẫu 1.pdf / 2.pdf + ánh xạ BBS
    bars: List[BeamBarSpec] = []
    mark_seq = 1
    elem_keys = [beam_code] + [sp.beam_id for sp in spans_spec]

    t_mc = max(2, int((first.get("top_left") or {}).get("main_count", 2) or 2))
    t_md = max(12, int((first.get("top_left") or {}).get("main_diam_mm", 16) or 16))
    b_mc = max(2, int((first.get("bot_mid") or {}).get("main_count", 2) or 2))
    b_md = max(12, int((first.get("bot_mid") or {}).get("main_diam_mm", 16) or 16))

    # 01: Thép trên chạy suốt toàn tuyến
    mk_top_main = _fmt_mark(mark_seq)
    mark_seq += 1
    bars.append(
        BeamBarSpec(
            mark_no=mk_top_main,
            bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("trên", "suốt"), t_md),
            role="top_main",
            count=t_mc,
            diam_mm=t_md,
            x_start_mm=col_x0[0] + cov_end,
            x_end_mm=col_x1[-1] - cov_end,
            is_top=True,
            layer_idx=1,
            hook_left_mm=hook_v,
            hook_right_mm=hook_v,
        )
    )

    # Tăng cường gối trái (nhịp 0), các gối giữa (k=1..n-1) và gối phải (nhịp cuối)
    top_add_mark_by_support: Dict[int, Tuple[int, int, str]] = {}

    # Gối biên trái (support 0)
    tl0 = first.get("top_left") or {}
    tl0_ac, tl0_ad = int(tl0.get("add_count", 0) or 0), int(tl0.get("add_diam_mm", 0) or 0)
    if tl0_ac > 0 and tl0_ad > 0:
        mk = _fmt_mark(mark_seq)
        mark_seq += 1
        top_add_mark_by_support[0] = (tl0_ac, tl0_ad, mk)
        bars.append(
            BeamBarSpec(
                mark_no=mk,
                bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("gối",), tl0_ad),
                role="top_add_left",
                count=tl0_ac,
                diam_mm=tl0_ad,
                x_start_mm=col_x0[0] + cov_end + 15.0,
                x_end_mm=spans_spec[0].x_clear_start_mm + spans_spec[0].top_add_l_len_mm,
                is_top=True,
                layer_idx=2,
                hook_left_mm=max(130.0, hook_v - 40.0),
                hook_right_mm=0.0,
                span_idx=0,
                support_idx=0,
            )
        )

    # Các gối giữa (support 1..n_sp-1): chạy thẳng xuyên cột sang 2 bên
    for k in range(1, n_sp):
        zk = line_spans[k].get("top_left") or {}
        ac, ad = int(zk.get("add_count", 0) or 0), int(zk.get("add_diam_mm", 0) or 0)
        if ac > 0 and ad > 0:
            mk = _fmt_mark(mark_seq)
            mark_seq += 1
            top_add_mark_by_support[k] = (ac, ad, mk)
            x_s = spans_spec[k - 1].x_clear_end_mm - spans_spec[k - 1].top_add_r_len_mm
            x_e = spans_spec[k].x_clear_start_mm + spans_spec[k].top_add_l_len_mm
            bars.append(
                BeamBarSpec(
                    mark_no=mk,
                    bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("gối",), ad),
                    role="top_add_mid",
                    count=ac,
                    diam_mm=ad,
                    x_start_mm=x_s,
                    x_end_mm=x_e,
                    is_top=True,
                    layer_idx=2,
                    hook_left_mm=0.0,
                    hook_right_mm=0.0,
                    span_idx=k,
                    support_idx=k,
                )
            )

    # Gối biên phải (support n_sp): nếu giống hệt gối biên trái ở dầm đơn 1 nhịp -> tái dùng chung số hiệu 02 (như 1.pdf)
    trn = line_spans[-1].get("top_right") or {}
    trn_ac, trn_ad = int(trn.get("add_count", 0) or 0), int(trn.get("add_diam_mm", 0) or 0)
    if trn_ac > 0 and trn_ad > 0:
        if (
            n_sp == 1
            and 0 in top_add_mark_by_support
            and top_add_mark_by_support[0][0] == trn_ac
            and top_add_mark_by_support[0][1] == trn_ad
        ):
            mk_r = top_add_mark_by_support[0][2]
        else:
            mk_r = _fmt_mark(mark_seq)
            mark_seq += 1
        top_add_mark_by_support[n_sp] = (trn_ac, trn_ad, mk_r)
        bars.append(
            BeamBarSpec(
                mark_no=mk_r,
                bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("gối",), trn_ad),
                role="top_add_right",
                count=trn_ac,
                diam_mm=trn_ad,
                x_start_mm=spans_spec[-1].x_clear_end_mm - spans_spec[-1].top_add_r_len_mm,
                x_end_mm=col_x1[-1] - cov_end - 15.0,
                is_top=True,
                layer_idx=2,
                hook_left_mm=0.0,
                hook_right_mm=max(130.0, hook_v - 40.0),
                span_idx=n_sp - 1,
                support_idx=n_sp,
            )
        )

    # Thép dưới chạy suốt toàn tuyến
    mk_bot_main = _fmt_mark(mark_seq)
    mark_seq += 1
    bars.append(
        BeamBarSpec(
            mark_no=mk_bot_main,
            bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("dưới", "suốt"), b_md),
            role="bot_main",
            count=b_mc,
            diam_mm=b_md,
            x_start_mm=col_x0[0] + cov_end,
            x_end_mm=col_x1[-1] - cov_end,
            is_top=False,
            layer_idx=1,
            hook_left_mm=max(150.0, hook_v - 20.0),
            hook_right_mm=max(150.0, hook_v - 20.0),
        )
    )

    # Thép dưới tăng cường giữa từng nhịp
    bot_add_mark_by_span: Dict[int, Tuple[int, int, str]] = {}
    for k, (sp, sp_spec) in enumerate(zip(line_spans, spans_spec)):
        bm_z = sp.get("bot_mid") or {}
        ac, ad = int(bm_z.get("add_count", 0) or 0), int(bm_z.get("add_diam_mm", 0) or 0)
        if ac > 0 and ad > 0 and sp_spec.bot_add_len_mm > 100.0:
            mk_b = _fmt_mark(mark_seq)
            mark_seq += 1
            bot_add_mark_by_span[k] = (ac, ad, mk_b)
            bars.append(
                BeamBarSpec(
                    mark_no=mk_b,
                    bbs_mark=_lookup_bbs_mark(bbs_items, elem_keys, ("nhịp",), ad),
                    role="bot_add",
                    count=ac,
                    diam_mm=ad,
                    x_start_mm=sp_spec.x_clear_start_mm + sp_spec.bot_add_cut_l_mm,
                    x_end_mm=sp_spec.x_clear_end_mm - sp_spec.bot_add_cut_r_mm,
                    is_top=False,
                    layer_idx=2,
                    span_idx=k,
                )
            )

    # Sinh danh sách Mặt cắt ngang MC 1-1..n-n dọc theo từng nhịp (3 mặt cắt/nhịp: gối trái, giữa nhịp, gối phải)
    cut_sections: List[BeamCutSectionSpec] = []
    cut_seq = 1
    for k, sp_spec in enumerate(spans_spec):
        tl_info = top_add_mark_by_support.get(k, (0, 0, ""))
        tr_info = top_add_mark_by_support.get(k + 1, (0, 0, ""))
        bm_info = bot_add_mark_by_span.get(k, (0, 0, ""))

        x_cut_l = sp_spec.x_clear_start_mm + min(300.0, 0.14 * sp_spec.clear_span_mm)
        x_cut_m = 0.5 * (sp_spec.x_clear_start_mm + sp_spec.x_clear_end_mm)
        x_cut_r = sp_spec.x_clear_end_mm - min(300.0, 0.14 * sp_spec.clear_span_mm)

        zone_defs = [
            ("support_left", x_cut_l, sp_spec.stirrup_sup_label, tl_info, (0, 0, "")),
            ("mid_span", x_cut_m, sp_spec.stirrup_mid_label, (0, 0, ""), bm_info),
            ("support_right", x_cut_r, sp_spec.stirrup_sup_label, tr_info, (0, 0, "")),
        ]
        # Với tuyến nhiều nhịp (n >= 2), gối giữa chỉ cần cắt 1 lần ở nhịp sau hoặc nhịp trước để gọn như 2.pdf
        for z_kind, x_c, st_lbl, t_add, b_add in zone_defs:
            if n_sp >= 2 and k > 0 and z_kind == "support_left":
                continue
            dots, top_one, bot_one = compute_beam_section_bars_mm(
                b_mm=sp_spec.b_mm,
                h_mm=sp_spec.h_mm,
                top_main_n=t_mc,
                top_main_d=t_md,
                top_main_mark=mk_top_main,
                top_add_n=t_add[0],
                top_add_d=t_add[1],
                top_add_mark=t_add[2],
                bot_main_n=b_mc,
                bot_main_d=b_md,
                bot_main_mark=mk_bot_main,
                bot_add_n=b_add[0],
                bot_add_d=b_add[1],
                bot_add_mark=b_add[2],
                stirrup_diam_mm=sp_spec.stirrup_diam_mm,
            )
            cut_sections.append(
                BeamCutSectionSpec(
                    cut_index=cut_seq,
                    cut_name=f"MC {cut_seq}-{cut_seq}",
                    x_cut_mm=x_c,
                    span_idx=k,
                    zone_kind=z_kind,
                    b_mm=sp_spec.b_mm,
                    h_mm=sp_spec.h_mm,
                    elevation_m=elev_m,
                    stirrup_label=st_lbl,
                    top_main_count=t_mc,
                    top_main_diam=t_md,
                    top_main_mark=mk_top_main,
                    top_add_count=t_add[0],
                    top_add_diam=t_add[1],
                    top_add_mark=t_add[2],
                    bot_main_count=b_mc,
                    bot_main_diam=b_md,
                    bot_main_mark=mk_bot_main,
                    bot_add_count=b_add[0],
                    bot_add_diam=b_add[1],
                    bot_add_mark=b_add[2],
                    bars=dots,
                    top_in_one_layer=top_one,
                    bot_in_one_layer=bot_one,
                )
            )
            cut_seq += 1

    return BeamDetailingSpec(
        line_id=line_id,
        beam_code=beam_code,
        story_name=story_name,
        elevation_m=elev_m,
        b_mm=b_ref,
        h_mm=h_ref,
        is_continuous=(n_sp >= 2),
        support_names=sup_names,
        col_widths_mm=col_widths,
        col_x0_mm=col_x0,
        col_x1_mm=col_x1,
        total_length_mm=total_len,
        spans=spans_spec,
        bars=bars,
        cut_sections=cut_sections,
    )


def split_beam_spec_into_rows(
    spec: BeamDetailingSpec,
    max_row_length_mm: float = 8600.0,
) -> List[BeamRowSegment]:
    """Tự động ngắt tuyến dầm dài vượt khổ giấy A3 (tỷ lệ 1/25) thành các dòng có nét cắt gãy (chuẩn 2.pdf)."""
    if spec.total_length_mm <= max_row_length_mm or len(spec.spans) <= 1:
        return [
            BeamRowSegment(
                row_index=0,
                x_min_mm=0.0,
                x_max_mm=spec.total_length_mm,
                break_left=False,
                break_right=False,
                span_indices=[sp.span_idx for sp in spec.spans],
                cut_sections=list(spec.cut_sections),
            )
        ]

    rows: List[BeamRowSegment] = []
    cur_spans: List[int] = []
    row_x_start = 0.0

    for idx, sp in enumerate(spec.spans):
        next_x_end = spec.col_x1_mm[idx + 1]
        if cur_spans and (next_x_end - row_x_start) > max_row_length_mm:
            # Đóng dòng hiện tại tại cột sau của nhịp cuối trong dòng
            last_idx = cur_spans[-1]
            row_x_end = spec.col_x1_mm[last_idx + 1]
            row_cuts = [c for c in spec.cut_sections if c.span_idx in cur_spans]
            rows.append(
                BeamRowSegment(
                    row_index=len(rows),
                    x_min_mm=row_x_start,
                    x_max_mm=row_x_end,
                    break_left=(len(rows) > 0),
                    break_right=True,
                    span_indices=list(cur_spans),
                    cut_sections=row_cuts,
                )
            )
            # Dòng mới bắt đầu từ đúng cột chia (nhắc lại cột gối giữa có nét gãy ở đầu trái)
            row_x_start = spec.col_x0_mm[idx]
            cur_spans = [idx]
        else:
            cur_spans.append(idx)

    if cur_spans:
        row_cuts = [c for c in spec.cut_sections if c.span_idx in cur_spans]
        rows.append(
            BeamRowSegment(
                row_index=len(rows),
                x_min_mm=row_x_start,
                x_max_mm=spec.total_length_mm,
                break_left=(len(rows) > 0),
                break_right=False,
                span_indices=list(cur_spans),
                cut_sections=row_cuts,
            )
        )
    return rows


# ==============================================================================
# 4. DỰNG SPEC MẶT BẰNG & MẶT CẮT CỘT (C1, C2, C3... CHUẨN c.pdf)
# ==============================================================================
def build_column_section_spec(
    col_rec: Dict[str, Any],
    type_code: Optional[str] = None,
    bbs_items: Optional[Sequence[Any]] = None,
) -> ColumnSectionSpec:
    """Sinh tọa độ cốt thép dọc, đai bao 135° & đai C (khi >= 6 thanh) cho mặt cắt ngang Cột."""
    b_mm = max(150, int(col_rec.get("b_mm", 200) or 200))
    h_mm = max(150, int(col_rec.get("h_mm", 200) or 200))
    n_bars = max(4, int(col_rec.get("rebar_count", 4) or 4))
    if n_bars % 2 != 0:
        n_bars += 1
    d_bar = max(12, int(col_rec.get("rebar_diam_mm", 16) or 16))
    sd, s_sup, s_mid = parse_stirrup_label(str(col_rec.get("stirrup_label", "Ø8a100/200")), 8, 100, 200)

    cover = float(MIN_CONCRETE_COVER_MM.get("column", 25))
    m_off = cover + float(sd) + float(d_bar) / 2.0

    # Phân bổ thanh dọc đều 4 góc + thanh trung gian theo cạnh dài ưu tiên trước
    coords: List[Tuple[float, float]] = [
        (m_off, m_off),
        (b_mm - m_off, m_off),
        (m_off, h_mm - m_off),
        (b_mm - m_off, h_mm - m_off),
    ]
    rem = max(0, n_bars - 4)
    n_x_mid = 0  # Thanh giữa trên cạnh ngang b_mm (trên & dưới)
    n_y_mid = 0  # Thanh giữa trên cạnh đứng h_mm (trái & phải)
    while rem >= 2:
        if b_mm >= h_mm:
            if n_x_mid <= n_y_mid + (1 if b_mm >= 1.2 * h_mm else 0):
                n_x_mid += 1
            else:
                n_y_mid += 1
        else:
            if n_y_mid <= n_x_mid + (1 if h_mm >= 1.2 * b_mm else 0):
                n_y_mid += 1
            else:
                n_x_mid += 1
        rem -= 2

    c_ties: List[Tuple[Tuple[float, float], Tuple[float, float]]] = []
    if n_x_mid > 0:
        for i in range(1, n_x_mid + 1):
            xv = m_off + i * (b_mm - 2.0 * m_off) / (n_x_mid + 1)
            coords.extend([(xv, m_off), (xv, h_mm - m_off)])
            c_ties.append(((xv, m_off), (xv, h_mm - m_off)))
    if n_y_mid > 0:
        for i in range(1, n_y_mid + 1):
            yv = m_off + i * (h_mm - 2.0 * m_off) / (n_y_mid + 1)
            coords.extend([(m_off, yv), (b_mm - m_off, yv)])
            c_ties.append(((m_off, yv), (b_mm - m_off, yv)))

    cid = str(col_rec.get("col_id", type_code or "C1"))
    t_code = type_code or (cid.split("-T")[0] if "-T" in cid else cid)
    return ColumnSectionSpec(
        type_code=t_code,
        b_mm=b_mm,
        h_mm=h_mm,
        rebar_count=len(coords),
        rebar_diam_mm=d_bar,
        stirrup_diam_mm=int(sd),
        s_sup_mm=int(s_sup),
        s_mid_mm=int(s_mid),
        stirrup_label=f"Ø{sd}a{s_sup}-{s_mid}",
        bar_coords_mm=coords,
        top_row_count=2 + n_x_mid,
        bot_row_count=2 + n_x_mid,
        mid_side_count=2 * n_y_mid,
        c_ties_segments_mm=c_ties,
        bbs_main_mark=_lookup_bbs_mark(bbs_items, [cid, t_code], ("dọc",), d_bar),
        bbs_stirrup_mark=_lookup_bbs_mark(bbs_items, [cid, t_code], ("đai",), int(sd)),
    )


def build_column_story_sheet_spec(
    info: ProjectInfo,
    column_results: Sequence[Dict[str, Any]],
    story_index: int = 0,
    bbs_items: Optional[Sequence[Any]] = None,
) -> ColumnStorySheetSpec:
    """Gom toàn bộ cột của 1 tầng theo nhóm (C1, C2, C3...) + tọa độ mặt bằng ép biên SSOT."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]

    # Map axis_id -> column design result của tầng story
    st_cols: Dict[str, Dict[str, Any]] = {}
    for c in column_results or []:
        if str(c.get("story_name", "")) != story.name:
            continue
        ax = str(c.get("axis_label", "") or "").strip()
        if not ax:
            cid = str(c.get("col_id", ""))
            if cid.startswith("C") and "-T" in cid:
                ax = cid[1:].split("-T")[0]
        if ax:
            st_cols[ax] = c

    # Gom nhóm theo chữ ký (b_mm, h_mm, rebar_count, rebar_diam_mm, stirrup_label) để đánh tên C1, C2, C3...
    sig_to_spec: Dict[Tuple[int, int, int, int, str], ColumnSectionSpec] = {}
    plan_items: List[ColumnPlanItemSpec] = []
    type_seq = 1

    for xl in info.grid.x_labels:
        for yl in info.grid.y_labels:
            ax = make_column_axis_id(xl, yl)
            if hasattr(info, "is_column_active") and not info.is_column_active(ax, story_index=s_idx):
                continue
            if hasattr(info, "get_oriented_column_section_mm"):
                cb, ch = info.get_oriented_column_section_mm(story, ax, story_index=s_idx)
            else:
                cb, ch = info.get_column_section_mm(story, ax)

            rec = st_cols.get(ax) or {
                "col_id": f"C{ax}-T{s_idx + 1}",
                "b_mm": int(cb),
                "h_mm": int(ch),
                "rebar_count": 4,
                "rebar_diam_mm": 16,
                "stirrup_label": "Ø8a100/200",
            }
            rec_eff = dict(rec)
            rec_eff["b_mm"] = int(cb)
            rec_eff["h_mm"] = int(ch)
            sd, s1, s2 = parse_stirrup_label(str(rec_eff.get("stirrup_label", "Ø8a100/200")), 8, 100, 200)
            sig = (int(cb), int(ch), int(rec_eff.get("rebar_count", 4) or 4), int(rec_eff.get("rebar_diam_mm", 16) or 16), f"Ø{sd}a{s1}-{s2}")

            if sig not in sig_to_spec:
                t_code = f"C{type_seq}"
                type_seq += 1
                spec_c = build_column_section_spec(rec_eff, type_code=t_code, bbs_items=bbs_items)
                sig_to_spec[sig] = spec_c
            spec_c = sig_to_spec[sig]
            spec_c.axis_ids.append(ax)

            pl = resolve_column_placement(info, ax, int(cb), int(ch), use_eccentric=True, story_index=s_idx)
            x0_mm = round(float(pl["x0_m"]) * 1000.0, 1)
            y0_mm = round(float(pl["y0_m"]) * 1000.0, 1)
            x1_mm = round(float(pl["x1_m"]) * 1000.0, 1)
            y1_mm = round(float(pl["y1_m"]) * 1000.0, 1)
            plan_items.append(
                ColumnPlanItemSpec(
                    axis_id=ax,
                    type_code=spec_c.type_code,
                    b_mm=int(cb),
                    h_mm=int(ch),
                    x0_mm=x0_mm,
                    y0_mm=y0_mm,
                    x1_mm=x1_mm,
                    y1_mm=y1_mm,
                    cx_mm=0.5 * (x0_mm + x1_mm),
                    cy_mm=0.5 * (y0_mm + y1_mm),
                )
            )

    return ColumnStorySheetSpec(
        story_index=s_idx,
        story_name=story.name,
        concrete_grade=str(info.materials.concrete_grade or "B25"),
        x_coords_mm=[round(float(v) * 1000.0, 1) for v in info.grid.x_coords_m],
        y_coords_mm=[round(float(v) * 1000.0, 1) for v in info.grid.y_coords_m],
        x_labels=[str(v) for v in info.grid.x_labels],
        y_labels=[str(v) for v in info.grid.y_labels],
        plan_items=plan_items,
        section_types=list(sig_to_spec.values()),
    )
