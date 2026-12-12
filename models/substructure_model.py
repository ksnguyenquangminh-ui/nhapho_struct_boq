"""
models/substructure_model.py
Mô hình dữ liệu tập trung cho Phần ngầm (Móng - Giằng móng theo cặp - Đà kiềng).

Quy tắc kỹ thuật:
- Cao độ Đà kiềng (ĐK) = cao độ sàn Tầng 1 (level1_z_m, mặc định 0.000 m).
- Cao độ Giằng móng (GM) = level1_z_m - h_co_cot (cao độ dưới cổ cột).
- Khi h_co_cot == 0: Giằng móng và Đà kiềng cùng chung 1 cao độ -> đoạn nào đã bố trí
  Giằng móng sẽ tự động loại bỏ Đà kiềng trùng vị trí ở cả 2D, 3D, FEM và BOQ.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


TIE_DIRECTION_MODES: Dict[str, str] = {
    "none": "Không bố trí giằng móng",
    "X": "Giằng móng theo phương X",
    "Y": "Giằng móng theo phương Y",
    "XY": "Giằng móng theo cả 2 phương (X + Y)",
}


def canonical_edge_key(node_a: str, node_b: str) -> Tuple[str, str]:
    """Khóa cạnh vô hướng chuẩn hóa để so khớp A1-A2 và A2-A1 là cùng một nhịp."""
    a, b = str(node_a).strip(), str(node_b).strip()
    return (a, b) if a <= b else (b, a)


def default_x_labels(n_nodes: int) -> List[str]:
    """Nhãn trục dọc theo X mặc định: 1, 2, 3, ..."""
    return [str(i + 1) for i in range(n_nodes)]


def default_y_labels(n_nodes: int) -> List[str]:
    """Nhãn trục dọc theo Y mặc định: A, B, C, ..."""
    labels: List[str] = []
    for i in range(n_nodes):
        idx = i
        s = ""
        while True:
            s = chr(ord("A") + (idx % 26)) + s
            idx = idx // 26 - 1
            if idx < 0:
                break
        labels.append(s)
    return labels


def _cumulative_coords(spans: Sequence[float]) -> List[float]:
    coords = [0.0]
    acc = 0.0
    for s in spans:
        acc += float(s)
        coords.append(round(acc, 6))
    return coords


@dataclass
class GridSegment:
    """Một nhịp kết nối giữa hai tim móng liền kề trên lưới trục."""

    segment_id: str        # VD: "A1-A2" hoặc "A1-B1"
    node_start: str        # VD: "A1"
    node_end: str          # VD: "A2"
    axis_dir: str          # "X" hoặc "Y"
    axis_line: str         # VD: "A" (nếu chạy theo X) hoặc "1" (nếu chạy theo Y)
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    length_m: float


@dataclass
class TieBeamPairSpec:
    """Thông số giằng móng cho từng cặp móng riêng lẻ."""

    pair_id: str
    node_start: str
    node_end: str
    axis_dir: str          # "X" hoặc "Y"
    axis_line: str
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    length_m: float
    enabled: bool = True
    b_mm: int = 200
    h_mm: int = 400
    name: str = "GM1"
    z_m: float = 0.0
    dx_off_m: float = 0.0
    dy_off_m: float = 0.0
    position_role: str = ""
    position_mode: str = "auto"

    @property
    def edge_key(self) -> Tuple[str, str]:
        return canonical_edge_key(self.node_start, self.node_end)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TieBeamPairSpec":
        allowed = set(cls.__dataclass_fields__.keys())
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class PlinthBeamSpec:
    """Thông số đà kiềng (nhập liệu và bố trí tương tự hệ dầm tầng)."""

    segment_id: str
    node_start: str
    node_end: str
    axis_dir: str          # "X" hoặc "Y"
    axis_line: str
    x1_m: float
    y1_m: float
    x2_m: float
    y2_m: float
    length_m: float
    enabled: bool = True
    b_mm: int = 200
    h_mm: int = 350
    name: str = "DK1"
    z_m: float = 0.0
    dx_off_m: float = 0.0
    dy_off_m: float = 0.0
    position_role: str = ""
    position_mode: str = "auto"
    stair_beam_role: str = ""

    @property
    def edge_key(self) -> Tuple[str, str]:
        return canonical_edge_key(self.node_start, self.node_end)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlinthBeamSpec":
        allowed = set(cls.__dataclass_fields__.keys())
        return cls(**{k: v for k, v in data.items() if k in allowed})


@dataclass
class SubstructureBeamConfig:
    """Cấu hình toàn bộ hệ giằng móng & đà kiềng trong tab Phần ngầm."""

    tie_direction_mode: str = "XY"   # "none" | "X" | "Y" | "XY"
    default_tie_b_mm: int = 200
    default_tie_h_mm: int = 400
    default_plinth_b_mm: int = 200
    default_plinth_h_mm: int = 350
    plinth_elevation_m: float = 0.0  # Cos cao độ Đà kiềng (mặc định ±0.000 m bằng cos chân Tầng 1)
    tie_pairs: List[TieBeamPairSpec] = field(default_factory=list)
    plinth_beams: List[PlinthBeamSpec] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tie_direction_mode": self.tie_direction_mode,
            "default_tie_b_mm": self.default_tie_b_mm,
            "default_tie_h_mm": self.default_tie_h_mm,
            "default_plinth_b_mm": self.default_plinth_b_mm,
            "default_plinth_h_mm": self.default_plinth_h_mm,
            "plinth_elevation_m": round(float(self.plinth_elevation_m), 4),
            "tie_pairs": [p.to_dict() for p in self.tie_pairs],
            "plinth_beams": [b.to_dict() for b in self.plinth_beams],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SubstructureBeamConfig":
        return cls(
            tie_direction_mode=data.get("tie_direction_mode", "XY"),
            default_tie_b_mm=int(data.get("default_tie_b_mm", 200)),
            default_tie_h_mm=int(data.get("default_tie_h_mm", 400)),
            default_plinth_b_mm=int(data.get("default_plinth_b_mm", 200)),
            default_plinth_h_mm=int(data.get("default_plinth_h_mm", 350)),
            plinth_elevation_m=round(float(data.get("plinth_elevation_m", 0.0) or 0.0), 4),
            tie_pairs=[TieBeamPairSpec.from_dict(x) for x in data.get("tie_pairs", [])],
            plinth_beams=[PlinthBeamSpec.from_dict(x) for x in data.get("plinth_beams", [])],
        )


@dataclass
class ResolvedSubstructure:
    """
    Kết quả Phần ngầm đã xử lý cao độ & khử trùng.
    Mọi module (2D CAD, 3D Viewer, FEM, BOQ/BBS) chỉ đọc từ đối tượng này.
    """

    neck_column_height_m: float
    level1_z_m: float
    z_plinth_m: float
    z_tie_m: float
    same_elevation: bool
    active_tie_beams: List[TieBeamPairSpec]
    active_plinth_beams: List[PlinthBeamSpec]
    suppressed_plinth_beams: List[PlinthBeamSpec]

    def boq_summary(self) -> Dict[str, Any]:
        """Tổng hợp chiều dài & thể tích bê tông cho module BOQ."""
        tie_len_x = sum(t.length_m for t in self.active_tie_beams if t.axis_dir == "X")
        tie_len_y = sum(t.length_m for t in self.active_tie_beams if t.axis_dir == "Y")
        tie_vol = sum(t.length_m * (t.b_mm / 1000.0) * (t.h_mm / 1000.0) for t in self.active_tie_beams)

        plinth_len_x = sum(p.length_m for p in self.active_plinth_beams if p.axis_dir == "X")
        plinth_len_y = sum(p.length_m for p in self.active_plinth_beams if p.axis_dir == "Y")
        plinth_vol = sum(p.length_m * (p.b_mm / 1000.0) * (p.h_mm / 1000.0) for p in self.active_plinth_beams)

        return {
            "tie_count": len(self.active_tie_beams),
            "tie_length_x_m": round(tie_len_x, 3),
            "tie_length_y_m": round(tie_len_y, 3),
            "tie_length_total_m": round(tie_len_x + tie_len_y, 3),
            "tie_concrete_m3": round(tie_vol, 4),
            "plinth_count": len(self.active_plinth_beams),
            "plinth_length_x_m": round(plinth_len_x, 3),
            "plinth_length_y_m": round(plinth_len_y, 3),
            "plinth_length_total_m": round(plinth_len_x + plinth_len_y, 3),
            "plinth_concrete_m3": round(plinth_vol, 4),
            "suppressed_plinth_count": len(self.suppressed_plinth_beams),
            "same_elevation": self.same_elevation,
            "z_tie_m": round(self.z_tie_m, 3),
            "z_plinth_m": round(self.z_plinth_m, 3),
        }


def generate_grid_segments(
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    active_axes: Optional[Sequence[str]] = None,
) -> List[GridSegment]:
    """Sinh các đoạn giằng móng / đà kiềng nối các cột hoạt động liền kề theo phương X và phương Y."""
    x_coords = _cumulative_coords(x_spans)
    y_coords = _cumulative_coords(y_spans)

    xl = list(x_labels) if x_labels and len(x_labels) == len(x_coords) else default_x_labels(len(x_coords))
    yl = list(y_labels) if y_labels and len(y_labels) == len(y_coords) else default_y_labels(len(y_coords))
    act_set = set(active_axes) if active_axes is not None else None

    segments: List[GridSegment] = []

    # Các nhịp theo phương X (nằm trên từng trục ngang A, B, ...) — tự nối liền vượt qua giao trục bỏ cột
    for iy, ylab in enumerate(yl):
        y_val = y_coords[iy]
        act_ixs = [
            ix for ix in range(len(xl))
            if (act_set is None or f"{xl[ix]}-{ylab}" in act_set)
        ]
        for k in range(len(act_ixs) - 1):
            ix1, ix2 = act_ixs[k], act_ixs[k + 1]
            n1 = f"{ylab}{xl[ix1]}"
            n2 = f"{ylab}{xl[ix2]}"
            seg_len = round(abs(x_coords[ix2] - x_coords[ix1]), 4)
            segments.append(
                GridSegment(
                    segment_id=f"{n1}-{n2}",
                    node_start=n1,
                    node_end=n2,
                    axis_dir="X",
                    axis_line=ylab,
                    x1_m=x_coords[ix1],
                    y1_m=y_val,
                    x2_m=x_coords[ix2],
                    y2_m=y_val,
                    length_m=seg_len,
                )
            )

    # Các nhịp theo phương Y (nằm trên từng trục đứng 1, 2, ...) — tự nối liền vượt qua giao trục bỏ cột
    for ix, xlab in enumerate(xl):
        x_val = x_coords[ix]
        act_iys = [
            iy for iy in range(len(yl))
            if (act_set is None or f"{xlab}-{yl[iy]}" in act_set)
        ]
        for k in range(len(act_iys) - 1):
            iy1, iy2 = act_iys[k], act_iys[k + 1]
            n1 = f"{yl[iy1]}{xlab}"
            n2 = f"{yl[iy2]}{xlab}"
            seg_len = round(abs(y_coords[iy2] - y_coords[iy1]), 4)
            segments.append(
                GridSegment(
                    segment_id=f"{n1}-{n2}",
                    node_start=n1,
                    node_end=n2,
                    axis_dir="Y",
                    axis_line=xlab,
                    x1_m=x_val,
                    y1_m=y_coords[iy1],
                    x2_m=x_val,
                    y2_m=y_coords[iy2],
                    length_m=seg_len,
                )
            )

    return segments


def _is_dir_enabled(direction_mode: str, axis_dir: str) -> bool:
    mode = (direction_mode or "none").upper()
    if mode == "XY":
        return True
    if mode == "X":
        return axis_dir == "X"
    if mode == "Y":
        return axis_dir == "Y"
    return False


def sync_substructure_with_grid(
    config: SubstructureBeamConfig,
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    active_axes: Optional[Sequence[str]] = None,
) -> SubstructureBeamConfig:
    """
    Đồng bộ danh sách cặp giằng móng và đà kiềng mỗi khi Tab 1 thay đổi lưới trục, nhịp hoặc cột vẽ.
    Giữ lại các cấu hình cặp đã tồn tại.
    """
    segments = generate_grid_segments(x_spans, y_spans, x_labels, y_labels, active_axes=active_axes)
    old_ties = {p.edge_key: p for p in config.tie_pairs}
    old_plinths = {b.edge_key: b for b in config.plinth_beams}

    synced_ties: List[TieBeamPairSpec] = []
    synced_plinths: List[PlinthBeamSpec] = []

    for seg in segments:
        key = canonical_edge_key(seg.node_start, seg.node_end)

        prev_tie = old_ties.get(key)
        synced_ties.append(
            TieBeamPairSpec(
                pair_id=seg.segment_id,
                node_start=seg.node_start,
                node_end=seg.node_end,
                axis_dir=seg.axis_dir,
                axis_line=seg.axis_line,
                x1_m=seg.x1_m,
                y1_m=seg.y1_m,
                x2_m=seg.x2_m,
                y2_m=seg.y2_m,
                length_m=seg.length_m,
                enabled=prev_tie.enabled if prev_tie is not None else _is_dir_enabled(config.tie_direction_mode, seg.axis_dir),
                b_mm=prev_tie.b_mm if prev_tie is not None else config.default_tie_b_mm,
                h_mm=prev_tie.h_mm if prev_tie is not None else config.default_tie_h_mm,
                name=prev_tie.name if prev_tie is not None else f"GM{seg.axis_dir}1",
                position_mode=getattr(prev_tie, "position_mode", "auto") if prev_tie is not None else "auto",
            )
        )

        prev_plinth = old_plinths.get(key)
        synced_plinths.append(
            PlinthBeamSpec(
                segment_id=seg.segment_id,
                node_start=seg.node_start,
                node_end=seg.node_end,
                axis_dir=seg.axis_dir,
                axis_line=seg.axis_line,
                x1_m=seg.x1_m,
                y1_m=seg.y1_m,
                x2_m=seg.x2_m,
                y2_m=seg.y2_m,
                length_m=seg.length_m,
                enabled=prev_plinth.enabled if prev_plinth is not None else True,
                b_mm=prev_plinth.b_mm if prev_plinth is not None else config.default_plinth_b_mm,
                h_mm=prev_plinth.h_mm if prev_plinth is not None else config.default_plinth_h_mm,
                name=prev_plinth.name if prev_plinth is not None else f"DK{seg.axis_dir}1",
                position_mode=getattr(prev_plinth, "position_mode", "auto") if prev_plinth is not None else "auto",
            )
        )

    config.tie_pairs = synced_ties
    extra_cad_plinths = [
        p for p in (config.plinth_beams or [])
        if str(getattr(p, "segment_id", "")).startswith("DK-CAD-")
    ]
    config.plinth_beams = synced_plinths + extra_cad_plinths
    return config


def apply_tie_direction_preset(
    config: SubstructureBeamConfig,
    direction_mode: str,
    x_spans: Sequence[float],
    y_spans: Sequence[float],
    x_labels: Optional[Sequence[str]] = None,
    y_labels: Optional[Sequence[str]] = None,
    active_axes: Optional[Sequence[str]] = None,
) -> SubstructureBeamConfig:
    """
    Áp dụng lựa chọn nhanh phương giằng móng (none / X / Y / XY):
    Đồng bộ đủ cả giằng móng và đà kiềng theo các cột hoạt động, sau đó bật/tắt
    toàn bộ cặp giằng móng theo phương vừa chọn (giữ nguyên tiết diện đã chỉnh).
    """
    config.tie_direction_mode = direction_mode
    sync_substructure_with_grid(config, x_spans, y_spans, x_labels, y_labels, active_axes=active_axes)
    for pair in config.tie_pairs:
        pair.enabled = _is_dir_enabled(direction_mode, pair.axis_dir)
    return config


def resolve_substructure_beams(
    config: SubstructureBeamConfig,
    neck_column_height_m: float,
    level1_z_m: float = 0.0,
) -> ResolvedSubstructure:
    """
    Hàm cốt lõi xử lý cao độ & khử trùng Đà kiềng / Giằng móng:
    - Đà kiềng luôn nhận cao độ Tầng 1 (level1_z_m).
    - Giằng móng luôn nhận cao độ dưới cổ cột (level1_z_m - neck_column_height_m).
    - Nếu neck_column_height_m == 0: tự động loại bỏ các đoạn Đà kiềng trùng
      với vị trí đã bố trí Giằng móng.
    """
    h_neck = max(0.0, float(neck_column_height_m))
    base_l1_z = round(float(level1_z_m), 4)
    cfg_z_dk = round(float(getattr(config, "plinth_elevation_m", 0.0) or 0.0), 4)
    z_plinth = cfg_z_dk if abs(base_l1_z) <= 1e-6 else base_l1_z
    z_tie = round(base_l1_z - h_neck, 4)
    same_elev = abs(z_plinth - z_tie) <= 1e-6

    active_ties: List[TieBeamPairSpec] = []
    for t in config.tie_pairs:
        if t.enabled:
            active_ties.append(TieBeamPairSpec(**{**t.to_dict(), "z_m": z_tie}))

    tie_edges = {t.edge_key for t in active_ties}

    active_plinths: List[PlinthBeamSpec] = []
    suppressed_plinths: List[PlinthBeamSpec] = []

    for p in config.plinth_beams:
        if not p.enabled:
            continue
        p_copy = PlinthBeamSpec(**{**p.to_dict(), "z_m": z_plinth})
        if same_elev and p_copy.edge_key in tie_edges:
            suppressed_plinths.append(p_copy)
        else:
            active_plinths.append(p_copy)

    return ResolvedSubstructure(
        neck_column_height_m=h_neck,
        level1_z_m=z_plinth,
        z_plinth_m=z_plinth,
        z_tie_m=z_tie,
        same_elevation=same_elev,
        active_tie_beams=active_ties,
        active_plinth_beams=active_plinths,
        suppressed_plinth_beams=suppressed_plinths,
    )


# ---------------------------------------------------------------------------
# Cầu nối lưu trữ JSON an toàn trên ProjectInfo.soil.foundation_layout
# ---------------------------------------------------------------------------

def _infer_tie_dir_mode_from_soil(soil: Any) -> str:
    if not bool(getattr(soil, "tie_beam_enabled", True)):
        return "none"
    raw = str(getattr(soil, "tie_beam_directions", "") or "").upper()
    has_x = "X" in raw
    has_y = "Y" in raw
    if has_x and has_y:
        return "XY"
    if has_x:
        return "X"
    if has_y:
        return "Y"
    return "XY"


def get_or_sync_substructure_config(info: Any) -> SubstructureBeamConfig:
    """
    Lấy cấu hình Phần ngầm (giằng móng theo cặp + đà kiềng) từ info.soil.foundation_layout,
    đồng bộ ngay với lưới trục X/Y hiện tại của dự án.
    """
    soil = getattr(info, "soil", None)
    grid = getattr(info, "grid", None)
    x_spans = list(getattr(grid, "x_spans_m", [4.0, 4.0])) if grid is not None else [4.0, 4.0]
    y_spans = list(getattr(grid, "y_spans_m", [4.5])) if grid is not None else [4.5]
    x_labels = list(getattr(grid, "x_labels", [])) if grid is not None else None
    y_labels = list(getattr(grid, "y_labels", [])) if grid is not None else None

    lay = getattr(soil, "foundation_layout", None) if soil is not None else None
    if isinstance(lay, dict) and isinstance(lay.get("substructure_v2"), dict):
        cfg = SubstructureBeamConfig.from_dict(lay["substructure_v2"])
    else:
        cfg = SubstructureBeamConfig(
            tie_direction_mode=_infer_tie_dir_mode_from_soil(soil),
            default_tie_b_mm=int(getattr(soil, "tie_beam_b_mm", 200) or 200),
            default_tie_h_mm=int(getattr(soil, "tie_beam_h_mm", 400) or 400),
            default_plinth_b_mm=int(getattr(soil, "tie_beam_b_mm", 200) or 200),
            default_plinth_h_mm=int(getattr(soil, "tie_beam_h_mm", 350) or 350),
        )

    active_axes = info.get_active_column_axes() if hasattr(info, "get_active_column_axes") else None
    sync_substructure_with_grid(cfg, x_spans, y_spans, x_labels=x_labels, y_labels=y_labels, active_axes=active_axes)
    _apply_column_edge_offsets_to_substructure(info, cfg)
    save_substructure_config(info, cfg)
    return cfg


def _apply_column_edge_offsets_to_substructure(info: Any, cfg: SubstructureBeamConfig) -> None:
    """Căn biên tự động cho Giằng móng & Đà kiềng dựa vào vị trí của 2 cột mà đoạn đó đi qua."""
    grid = getattr(info, "grid", None)
    if grid is None:
        return
    try:
        from core.geometry.layout_resolver import resolve_substructure_beam_placement
    except Exception:
        return

    xl = list(getattr(grid, "x_labels", []) or [])
    yl = list(getattr(grid, "y_labels", []) or [])
    node_to_axis = {f"{y_l}{x_l}": f"{x_l}-{y_l}" for x_l in xl for y_l in yl}

    for seg in list(cfg.tie_pairs) + list(cfg.plinth_beams):
        ax1 = node_to_axis.get(str(seg.node_start), "")
        ax2 = node_to_axis.get(str(seg.node_end), "")
        pl = resolve_substructure_beam_placement(
            info,
            seg.axis_dir,
            ax1,
            ax2,
            float(seg.x1_m),
            float(seg.y1_m),
            float(seg.x2_m),
            float(seg.y2_m),
            int(seg.b_mm),
            position_mode=str(getattr(seg, "position_mode", "auto") or "auto"),
        )
        seg.dx_off_m = float(pl["dx_off_m"])
        seg.dy_off_m = float(pl["dy_off_m"])
        seg.position_role = str(pl["position_role"])


def save_substructure_config(info: Any, cfg: SubstructureBeamConfig) -> ResolvedSubstructure:
    """
    Lưu cấu hình Phần ngầm vào ProjectInfo.soil.foundation_layout và trả về
    ResolvedSubstructure đã tự động gán cao độ, căn biên theo cột & khử trùng khi cổ cột = 0.
    """
    _apply_column_edge_offsets_to_substructure(info, cfg)
    soil = getattr(info, "soil", None)
    neck_h = sync_foundation_depth_with_neck(info)
    resolved = resolve_substructure_beams(cfg, neck_column_height_m=neck_h, level1_z_m=0.0)

    if soil is not None:
        if not isinstance(getattr(soil, "foundation_layout", None), dict):
            soil.foundation_layout = {}
        soil.foundation_layout["substructure_v2"] = cfg.to_dict()
        soil.foundation_layout["substructure_resolved_summary"] = resolved.boq_summary()
        # Đồng bộ ngược các cờ cũ để tương thích hoàn toàn với FEM/BOQ/3D hiện hữu
        has_any_tie = len(resolved.active_tie_beams) > 0
        has_any_plinth = len(resolved.active_plinth_beams) > 0
        soil.tie_beam_enabled = bool(has_any_tie or has_any_plinth)
        if has_any_tie:
            soil.tie_beam_b_mm = int(resolved.active_tie_beams[0].b_mm)
            soil.tie_beam_h_mm = int(resolved.active_tie_beams[0].h_mm)
        elif has_any_plinth:
            soil.tie_beam_b_mm = int(resolved.active_plinth_beams[0].b_mm)
            soil.tie_beam_h_mm = int(resolved.active_plinth_beams[0].h_mm)
        soil.foundation_layout["show_tie_beams"] = bool(soil.tie_beam_enabled)
        soil.foundation_layout["tie_beam_b_mm"] = int(soil.tie_beam_b_mm)
        soil.foundation_layout["tie_beam_h_mm"] = int(soil.tie_beam_h_mm)

    return resolved


def sync_foundation_depth_with_neck(info: Any) -> float:
    """
    Đồng bộ Chiều sâu chôn móng (Df) = Chiều dài cổ cột (foundation_neck_height_m)
    lấy từ Tab 1 (Thông tin dự án). Trả về giá trị Df = H_cổ (m).
    """
    soil = getattr(info, "soil", None)
    if soil is None:
        return 0.0

    bm = getattr(info, "basement", None)
    has_bm = bool(bm is not None and getattr(bm, "enabled", False))
    if has_bm:
        ch_bm = max(1.80, float(getattr(bm, "clear_height_m", 2.40) or 2.40))
        tb_bm = max(0.20, float(getattr(bm, "bottom_slab_mm", 300) or 300) / 1000.0)
        neck_h = round(ch_bm + tb_bm, 4)
    else:
        neck_h = max(0.0, float(getattr(soil, "foundation_neck_height_m", 0.0) or 0.0))
    # Đồng bộ tất cả tên trường chiều sâu chôn móng có thể tồn tại trên SoilConfig
    for attr in ("df_m", "Df_m", "embedment_depth_m", "foundation_depth_m", "burial_depth_m"):
        if hasattr(soil, attr):
            setattr(soil, attr, round(neck_h, 4))

    lay = getattr(soil, "foundation_layout", None)
    if not isinstance(lay, dict):
        soil.foundation_layout = {}
        lay = soil.foundation_layout
    lay["df_m"] = round(neck_h, 4)
    lay["neck_column_height_m"] = round(neck_h, 4)
    lay["basement_enabled"] = has_bm
    return round(neck_h, 4)
