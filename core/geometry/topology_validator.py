"""Bộ kiểm định Tô-pô Kết cấu Cột–Dầm–Sàn theo từng tầng (TCVN 5574:2018).

Phát hiện chính xác và phân tách giữa:
- Cụm dầm / ô sàn lơ lửng (không nối tới cột hoạt động nào) -> LỖI ĐỎ.
- Dầm vượt nhịp qua nút bỏ cột (bridging) -> Hợp lệ, tính đúng nhịp vượt thực L_eff.
- Dầm công-xôn (cantilever, 1 đầu ngàm cột, 1 đầu tự do, L_cs <= 3.0m) -> Hợp lệ, gắn cờ công-xôn.
- Sàn công-xôn trong lưới (chỉ có 1 cạnh dầm đỡ hợp lệ, L_cs <= 2.0m) -> Hợp lệ, chuyển edge_condition="cong_xon".
- Cột tầng trên đứng lên nút bỏ cột tầng dưới (không khai báo Cột cấy) -> LỖI ĐỎ.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from core.geometry.layout_resolver import get_effective_continuous_beam_span_m
from models.project_model import ProjectInfo, make_column_axis_id

MAX_CANTILEVER_BEAM_M: float = 3.0
WARN_CANTILEVER_BEAM_M: float = 2.0
MAX_CANTILEVER_SLAB_M: float = 2.0


@dataclass
class BeamTopologyInfo:
    beam_id: str
    label: str
    role: str                    # "normal" | "bridging" | "cantilever" | "floating"
    is_cantilever: bool
    effective_span_m: float
    note: str = ""


@dataclass
class SlabTopologyInfo:
    bay_key: str
    n_supported_edges: int
    role: str                    # "normal" | "cantilever_slab" | "floating"
    edge_condition_override: Optional[str] = None
    cantilever_span_m: float = 0.0
    note: str = ""


@dataclass
class StoryTopologyReport:
    story_index: int
    story_name: str
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    beam_roles: Dict[str, BeamTopologyInfo] = field(default_factory=dict)
    slab_roles: Dict[str, SlabTopologyInfo] = field(default_factory=dict)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors)


@dataclass
class ProjectTopologyReport:
    story_reports: List[StoryTopologyReport] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    @property
    def has_errors(self) -> bool:
        return bool(self.errors) or any(sr.has_errors for sr in self.story_reports)


def _nearest_grid_node(x_m: float, y_m: float, x_coords: List[float], y_coords: List[float], tol: float = 0.08) -> Optional[Tuple[int, int]]:
    ix_hit = next((i for i, xv in enumerate(x_coords) if abs(x_m - xv) <= tol), None)
    iy_hit = next((j for j, yv in enumerate(y_coords) if abs(y_m - yv) <= tol), None)
    if ix_hit is None or iy_hit is None:
        return None
    return (ix_hit, iy_hit)


def validate_story_topology(info: ProjectInfo, story_index: int) -> StoryTopologyReport:
    """Kiểm định tô-pô Cột–Dầm–Sàn cho 1 tầng cụ thể (story_index = 0..N-1)."""
    info.ensure_story_layouts()
    s_idx = max(0, min(int(story_index), len(info.stories) - 1))
    story = info.stories[s_idx]
    rep = StoryTopologyReport(story_index=s_idx, story_name=story.name)

    x_coords = [float(v) for v in info.grid.x_coords_m]
    y_coords = [float(v) for v in info.grid.y_coords_m]
    x_labels = list(info.grid.x_labels)
    y_labels = list(info.grid.y_labels)
    nx, ny = len(x_labels), len(y_labels)

    # 1. Tập nút cột hoạt động đỡ trực tiếp tầng s_idx
    active_col_nodes: Set[Tuple[int, int]] = set()
    for ix in range(nx):
        for iy in range(ny):
            ax = make_column_axis_id(x_labels[ix], y_labels[iy])
            if info.is_column_active(ax, story_index=s_idx):
                active_col_nodes.add((ix, iy))

    # 2. Xây đồ thị dầm lưới active trên tầng s_idx
    active_grid_beams = [b for b in story.beams if b.active and not b.is_secondary]
    active_sec_beams = [b for b in story.beams if b.active and b.is_secondary]
    adj: Dict[Tuple[int, int], List[Tuple[Tuple[int, int], Any]]] = {}
    beam_endpoints: Dict[str, Tuple[Optional[Tuple[int, int]], Optional[Tuple[int, int]]]] = {}

    for bm in active_grid_beams:
        n1 = _nearest_grid_node(float(bm.x1_m), float(bm.y1_m), x_coords, y_coords)
        n2 = _nearest_grid_node(float(bm.x2_m), float(bm.y2_m), x_coords, y_coords)
        beam_endpoints[bm.beam_id] = (n1, n2)
        if n1 is not None and n2 is not None and n1 != n2:
            adj.setdefault(n1, []).append((n2, bm))
            adj.setdefault(n2, []).append((n1, bm))

    # BFS từ các nút cột hoạt động để tìm tất cả nút có đường truyền lực về cột
    supported_nodes: Set[Tuple[int, int]] = set()
    q = deque()
    for cn in active_col_nodes:
        if cn in adj:
            supported_nodes.add(cn)
            q.append(cn)
    while q:
        u = q.popleft()
        for v, _bm in adj.get(u, []):
            if v not in supported_nodes:
                supported_nodes.add(v)
                q.append(v)

    # 2b. Lượt 1: Nhận diện các nút được đỡ bởi dầm vượt nhịp thẳng hàng nối 2 cột hoạt động
    def _has_col_along_line(n_a: Tuple[int, int], n_b: Tuple[int, int]) -> Tuple[bool, bool]:
        is_h = (n_a[1] == n_b[1])
        has_neg, has_pos = False, False
        if is_h:
            iy_f = n_a[1]
            cur = min(n_a[0], n_b[0])
            while True:
                if (cur, iy_f) in active_col_nodes:
                    has_neg = True
                    break
                if next((b for nb, b in adj.get((cur, iy_f), []) if nb == (cur - 1, iy_f)), None) is None:
                    break
                cur -= 1
            cur = max(n_a[0], n_b[0])
            while True:
                if (cur, iy_f) in active_col_nodes:
                    has_pos = True
                    break
                if next((b for nb, b in adj.get((cur, iy_f), []) if nb == (cur + 1, iy_f)), None) is None:
                    break
                cur += 1
        else:
            ix_f = n_a[0]
            cur = min(n_a[1], n_b[1])
            while True:
                if (ix_f, cur) in active_col_nodes:
                    has_neg = True
                    break
                if next((b for nb, b in adj.get((ix_f, cur), []) if nb == (ix_f, cur - 1)), None) is None:
                    break
                cur -= 1
            cur = max(n_a[1], n_b[1])
            while True:
                if (ix_f, cur) in active_col_nodes:
                    has_pos = True
                    break
                if next((b for nb, b in adj.get((ix_f, cur), []) if nb == (ix_f, cur + 1)), None) is None:
                    break
                cur += 1
        return has_neg, has_pos

    primary_supported_nodes: Set[Tuple[int, int]] = set(active_col_nodes)
    for bm in active_grid_beams:
        n1, n2 = beam_endpoints.get(bm.beam_id, (None, None))
        if n1 is not None and n2 is not None:
            hn, hp = _has_col_along_line(n1, n2)
            if hn and hp:
                primary_supported_nodes.add(n1)
                primary_supported_nodes.add(n2)

    # 3. Lượt 2: Phân loại từng đoạn dầm lưới active
    valid_beam_ids: Set[str] = set()
    for bm in active_grid_beams:
        n1, n2 = beam_endpoints.get(bm.beam_id, (None, None))
        b_len = round(float(bm.length_m), 2)
        if n1 is None or n2 is None:
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(bm.beam_id, bm.label, "normal", False, b_len)
            valid_beam_ids.add(bm.beam_id)
            continue

        # Dầm thuộc cụm không nối tới bất kỳ cột nào -> LỖI ĐỎ lơ lửng
        if (n1 not in supported_nodes) and (n2 not in supported_nodes):
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                bm.beam_id, bm.label, "floating", False, b_len, "Không nối tới cột hoạt động nào"
            )
            rep.errors.append(
                f"❌ **{story.name} — Dầm `{bm.label}` ({bm.beam_id})** đang lơ lửng (không nối tới bất kỳ cột hoạt động nào). Hãy tắt đoạn dầm này hoặc bật lại cột đỡ."
            )
            continue

        c1_ok = n1 in active_col_nodes
        c2_ok = n2 in active_col_nodes
        if c1_ok and c2_ok:
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(bm.beam_id, bm.label, "normal", False, b_len)
            valid_beam_ids.add(bm.beam_id)
            continue

        # Nếu cả 2 đầu đều thuộc primary_supported_nodes (cột hoặc gác lên dầm vượt nhịp) nhưng không phải chính dầm vượt nhịp
        hn_cur, hp_cur = _has_col_along_line(n1, n2)
        if (n1 in primary_supported_nodes) and (n2 in primary_supported_nodes) and not (hn_cur and hp_cur):
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                bm.beam_id, bm.label, "normal", False, b_len,
                "Dầm kê lên dầm vượt nhịp tại nút bỏ cột"
            )
            valid_beam_ids.add(bm.beam_id)
            continue

        # Kiểm tra xem đoạn dầm có nằm trên 1 nhịp vượt giữa 2 cột hoạt động thẳng hàng hay không
        eff_span, is_bridged = get_effective_continuous_beam_span_m(info, bm, story_index=s_idx)
        # Xác nhận thực sự có đủ dầm active liên tiếp nối tới cả 2 đầu cột của nhịp vượt
        is_horiz = (n1[1] == n2[1])
        has_col_neg = False
        has_col_pos = False
        if is_horiz:
            iy_f = n1[1]
            # Đi về phía -X từ min(n1[0], n2[0])
            cur_ix = min(n1[0], n2[0])
            while True:
                if (cur_ix, iy_f) in active_col_nodes:
                    has_col_neg = True
                    break
                prev_bm = next((b for nb, b in adj.get((cur_ix, iy_f), []) if nb == (cur_ix - 1, iy_f)), None)
                if prev_bm is None:
                    break
                cur_ix -= 1
            # Đi về phía +X từ max(n1[0], n2[0])
            cur_ix = max(n1[0], n2[0])
            while True:
                if (cur_ix, iy_f) in active_col_nodes:
                    has_col_pos = True
                    break
                next_bm = next((b for nb, b in adj.get((cur_ix, iy_f), []) if nb == (cur_ix + 1, iy_f)), None)
                if next_bm is None:
                    break
                cur_ix += 1
        else:
            ix_f = n1[0]
            cur_iy = min(n1[1], n2[1])
            while True:
                if (ix_f, cur_iy) in active_col_nodes:
                    has_col_neg = True
                    break
                prev_bm = next((b for nb, b in adj.get((ix_f, cur_iy), []) if nb == (ix_f, cur_iy - 1)), None)
                if prev_bm is None:
                    break
                cur_iy -= 1
            cur_iy = max(n1[1], n2[1])
            while True:
                if (ix_f, cur_iy) in active_col_nodes:
                    has_col_pos = True
                    break
                next_bm = next((b for nb, b in adj.get((ix_f, cur_iy), []) if nb == (ix_f, cur_iy + 1)), None)
                if next_bm is None:
                    break
                cur_iy += 1

        if has_col_neg and has_col_pos:
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                bm.beam_id, bm.label, "bridging", False, round(float(eff_span), 2),
                f"Dầm vượt nhịp qua nút bỏ cột (L_vượt = {eff_span:.2f} m)"
            )
            valid_beam_ids.add(bm.beam_id)
        elif has_col_neg or has_col_pos:
            # 1 đầu nối cột, 1 đầu tự do -> Dầm công-xôn (Cantilever)
            l_cs = round(float(eff_span if eff_span > b_len else b_len), 2)
            if l_cs > MAX_CANTILEVER_BEAM_M + 1e-6:
                rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                    bm.beam_id, bm.label, "cantilever", True, l_cs,
                    f"Dầm công-xôn vươn {l_cs:.2f}m vượt giới hạn {MAX_CANTILEVER_BEAM_M:.1f}m"
                )
                rep.errors.append(
                    f"❌ **{story.name} — Dầm công-xôn `{bm.label}` ({bm.beam_id})** vươn **{l_cs:.2f} m > {MAX_CANTILEVER_BEAM_M:.1f} m** (không có cột đỡ đầu ngoài). Hãy bổ sung cột đỡ hoặc bỏ đoạn dầm dư."
                )
            else:
                rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                    bm.beam_id, bm.label, "cantilever", True, l_cs,
                    f"Dầm công-xôn hợp lệ (L_cs = {l_cs:.2f} m)"
                )
                valid_beam_ids.add(bm.beam_id)
                if l_cs > WARN_CANTILEVER_BEAM_M + 1e-6:
                    rep.warnings.append(
                        f"⚠️ **{story.name} — Dầm công-xôn `{bm.label}`** vươn **{l_cs:.2f} m** (nhịp vươn lớn): hệ thống sẽ tính thép lớp trên chạy suốt & kiểm tra võng công-xôn 2L_cs."
                    )
        else:
            # Không có cột thẳng hàng nào nhưng vẫn nối qua dầm vuông góc (dầm khóa đầu mút 2 dầm công-xôn)
            valid_beam_ids.add(bm.beam_id)
            rep.beam_roles[bm.beam_id] = BeamTopologyInfo(
                bm.beam_id, bm.label, "bridging", False, b_len,
                "Dầm khóa biên đỡ bởi dầm vuông góc (khuyến nghị chạy FEM 3D)"
            )
            rep.warnings.append(
                f"ℹ️ **{story.name} — Dầm `{bm.label}`** nối giữa 2 nút không có cột (dầm khóa đầu công-xôn): khuyến nghị dùng **FEM 3D** ở Bước 3 để xét chính xác truyền lực không gian."
            )

    for bm in active_sec_beams:
        valid_beam_ids.add(bm.beam_id)
        rep.beam_roles[bm.beam_id] = BeamTopologyInfo(bm.beam_id, bm.label, "normal", False, round(float(bm.length_m), 2))

    # 4. Kiểm định từng ô sàn active dựa trên 4 cạnh dầm hợp lệ xung quanh
    for ix, lx in enumerate(info.grid.x_spans_m):
        for iy, ly in enumerate(info.grid.y_spans_m):
            bay_key = f"{ix}-{iy}"
            mode = info.get_bay_mode(story, ix, iy)
            if mode in ("Trống", "Cầu thang"):
                continue

            bot_id = f"BX-{y_labels[iy]}-{ix}"
            top_id = f"BX-{y_labels[iy + 1]}-{ix}"
            left_id = f"BY-{x_labels[ix]}-{iy}"
            right_id = f"BY-{x_labels[ix + 1]}-{iy}"

            bot_ok = bot_id in valid_beam_ids
            top_ok = top_id in valid_beam_ids
            left_ok = left_id in valid_beam_ids
            right_ok = right_id in valid_beam_ids
            n_sup = int(bot_ok) + int(top_ok) + int(left_ok) + int(right_ok)

            if n_sup == 0:
                rep.slab_roles[bay_key] = SlabTopologyInfo(bay_key, 0, "floating", None, 0.0, "Ô sàn không có cạnh dầm hợp lệ nào đỡ")
                rep.errors.append(
                    f"❌ **{story.name} — Ô sàn `{bay_key}`** đang lơ lửng (0 cạnh dầm đỡ hợp lệ). Hãy chuyển ô này sang `Trống` hoặc bố trí dầm/cột đỡ."
                )
            elif n_sup == 1:
                # 1 cạnh đỡ -> Sàn công-xôn trong lưới
                l_cs = float(ly) if (bot_ok or top_ok) else float(lx)
                if l_cs > MAX_CANTILEVER_SLAB_M + 1e-6:
                    rep.slab_roles[bay_key] = SlabTopologyInfo(
                        bay_key, 1, "floating", "cong_xon", round(l_cs, 2),
                        f"Sàn công-xôn vươn {l_cs:.2f}m > {MAX_CANTILEVER_SLAB_M:.1f}m không có dầm công-xôn đỡ"
                    )
                    rep.errors.append(
                        f"❌ **{story.name} — Ô sàn `{bay_key}`** chỉ có 1 cạnh dầm đỡ (sàn công-xôn vươn **{l_cs:.2f} m > {MAX_CANTILEVER_SLAB_M:.1f} m**). Hãy bổ sung dầm công-xôn hai bên hoặc chuyển ô sàn sang `Trống`."
                    )
                else:
                    rep.slab_roles[bay_key] = SlabTopologyInfo(
                        bay_key, 1, "cantilever_slab", "cong_xon", round(l_cs, 2),
                        f"Sàn công-xôn hợp lệ (L_cs = {l_cs:.2f} m) — tự động tính thép lớp trên"
                    )
                    rep.warnings.append(
                        f"ℹ️ **{story.name} — Ô sàn `{bay_key}`** chỉ có 1 cạnh đỡ (vươn {l_cs:.2f} m): hệ thống tự chuyển sang sơ đồ **Sàn công-xôn (`cong_xon`)** để tính thép lớp trên & kiểm tra võng 2L_cs."
                    )
            elif n_sup == 2:
                # 2 cạnh đối diện (1 phương) hoặc 2 cạnh kề
                ov_ec = "4_khop" if ((bot_ok and top_ok) or (left_ok and right_ok)) else "2_ngam_ke"
                rep.slab_roles[bay_key] = SlabTopologyInfo(bay_key, 2, "normal", ov_ec, 0.0, "Ô sàn 2 cạnh đỡ")
            elif n_sup == 3:
                rep.slab_roles[bay_key] = SlabTopologyInfo(bay_key, 3, "normal", "3_ngam_1_khop", 0.0, "Ô sàn 3 cạnh đỡ")
            else:
                rep.slab_roles[bay_key] = SlabTopologyInfo(bay_key, 4, "normal", None, 0.0, "Ô sàn 4 cạnh đỡ")

    return rep


def validate_project_topology(info: ProjectInfo) -> ProjectTopologyReport:
    """Kiểm định tô-pô Cột–Dầm–Sàn toàn công trình (tất cả các tầng + kiểm tra cột lơ lửng)."""
    info.ensure_story_layouts()
    proj_rep = ProjectTopologyReport()
    for s_idx in range(len(info.stories)):
        sr = validate_story_topology(info, s_idx)
        proj_rep.story_reports.append(sr)
        proj_rep.errors.extend(sr.errors)
        proj_rep.warnings.extend(sr.warnings)

    # Kiểm tra cột tầng trên đứng trên nút đã bỏ cột ở tầng dưới (cột lơ lửng)
    for fl in info.find_floating_columns():
        proj_rep.errors.append(
            f"❌ **Cột lơ lửng tại trục `{fl['axis_id']}`:** {fl['upper_story_name']} có cột nhưng {fl['lower_story_name']} đã bỏ cột. Hãy bỏ cột tầng trên hoặc khai báo **Cột cấy trên Dầm chuyển**."
        )
    return proj_rep
