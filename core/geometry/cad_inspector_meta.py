"""Chuẩn hóa dữ liệu Ràng buộc cao độ & Thông số mô hình FEM 2D/3D cho bảng Thuộc tính CAD (Đợt 112).

Thuần Python (0 import streamlit, 0 import ui.*):
- Cung cấp thông tin cao độ SSOT và ngữ cảnh mô hình FEM cho mọi cấu kiện:
  Dầm / Đà kiềng, Sàn / Ban công / Lỗ mở, Tường / Vách ngăn, Cầu thang / Thang máy, Phần ngầm (Móng / Giằng móng).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _story_top_elevs(stories: List[Any]) -> List[float]:
    tops: List[float] = []
    acc = 0.0
    for st in stories or []:
        acc += float(getattr(st, "height_m", 3.3) or 3.3)
        tops.append(round(acc, 3))
    return tops


def _top_level_name(stories: List[Any], s_idx: int) -> str:
    n = len(stories or [])
    if n <= 0:
        return "Sàn tầng trên"
    idx = max(0, min(int(s_idx), n - 1))
    if idx == n - 1 or bool(getattr(stories[idx], "is_roof", False)):
        return "Sàn Mái"
    nxt_name = str(getattr(stories[idx + 1], "name", f"Tầng {idx + 2}") or f"Tầng {idx + 2}")
    return f"Sàn {nxt_name}"


def _bot_level_name(stories: List[Any], s_idx: int, has_basement: bool) -> str:
    if int(s_idx) <= 0:
        return "Sàn nắp hầm (Cốt ±0.000)" if has_basement else "Cốt ±0.000 (Tầng 1)"
    idx = max(0, min(int(s_idx), len(stories) - 1))
    cur_name = str(getattr(stories[idx], "name", f"Tầng {idx + 1}") or f"Tầng {idx + 1}")
    return f"Sàn {cur_name}"


def build_cad_inspector_meta(
    info: Any,
    story_index: int,
    mode: str,
    resolved: Optional[Any] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Đóng gói ngữ cảnh cao độ & sơ đồ tính FEM 2D/3D cho bảng Thuộc tính cấu kiện CAD."""
    ex = dict(extra or {})
    stories = list(getattr(info, "stories", None) or [])
    tops = _story_top_elevs(stories)
    bm_cfg = getattr(info, "basement", None)
    has_bm = bool(bm_cfg is not None and getattr(bm_cfg, "enabled", False))
    bm_clear_h = round(float(getattr(bm_cfg, "clear_height_m", 2.4) or 2.4), 2) if has_bm else 0.0
    bm_slab_mm = int(getattr(bm_cfg, "bottom_slab_mm", 300) or 300) if has_bm else 0

    soil = getattr(info, "soil", None)
    mat = getattr(info, "materials", None)
    pre = getattr(info, "preliminary", None)
    neck_h = round(max(0.0, float(getattr(soil, "foundation_neck_height_m", 1.0) or 0.0)), 2)
    fnd_depth = round(max(0.5, float(getattr(soil, "foundation_depth_m", 1.5) or 1.5)), 2)
    fnd_type = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    concrete_grade = str(getattr(mat, "concrete_grade", "B25") or "B25")
    rebar_grade = str(getattr(mat, "rebar_grade", "CB300-V") or "CB300-V")
    def_slab_h = int(getattr(pre, "slab_h_mm", 120) or 120)
    use_ecc = bool(getattr(info, "use_eccentric_fem_coords", False))
    use_ssi = bool(getattr(info, "use_ssi_springs", False))
    s_i = int(story_index)
    m_low = str(mode or "").lower()

    meta: Dict[str, Any] = {
        "mode": m_low,
        "story_index": s_i,
        "has_basement": has_bm,
        "basement_clear_h_m": bm_clear_h,
        "basement_bottom_slab_mm": bm_slab_mm,
        "concrete_grade": concrete_grade,
        "rebar_grade": rebar_grade,
        "default_slab_h_mm": def_slab_h,
        "use_eccentric_fem_coords": use_ecc,
        "use_ssi_springs": use_ssi,
        "foundation_type": fnd_type,
        "neck_h_m": neck_h,
        "foundation_depth_m": fnd_depth,
        "total_height_m": round(tops[-1], 2) if tops else 0.0,
    }

    if m_low == "beams":
        if s_i < 0:
            z_dk = round(float(ex.get("plinth_elevation_m", 0.0) or 0.0), 3)
            meta.update(
                {
                    "z_top_m": z_dk,
                    "level_label": "Sàn nắp hầm (Cốt ±0.000)" if has_bm else "Cốt ±0.000 (Đà kiềng Tầng 1)",
                    "below_label": "Đáy tầng hầm" if has_bm else "Đỉnh móng / Đầu cổ móng",
                    "z_below_m": round(-bm_clear_h, 2) if has_bm else round(-neck_h, 2),
                }
            )
        else:
            idx = max(0, min(s_i, len(stories) - 1)) if stories else 0
            z_top = tops[idx] if tops else 3.6
            z_bot = tops[idx - 1] if (tops and idx > 0) else 0.0
            meta.update(
                {
                    "z_top_m": z_top,
                    "level_label": _top_level_name(stories, idx),
                    "z_below_m": z_bot,
                    "below_label": _bot_level_name(stories, idx, has_bm),
                    "story_h_m": round(z_top - z_bot, 2),
                }
            )
    elif m_low == "slabs":
        if s_i < 0:
            flay = getattr(soil, "foundation_layout", None) if soil is not None else None
            gcfg = flay.get("ground_floor_slab") if isinstance(flay, dict) else {}
            is_g_struct = bool(has_bm or (isinstance(gcfg, dict) and gcfg.get("is_structural", False)))
            meta.update(
                {
                    "z_top_m": 0.0,
                    "level_label": "Sàn nắp hầm (Cốt ±0.000)" if has_bm else "Sàn nền Tầng 1 (Cốt ±0.000)",
                    "is_ground_structural": is_g_struct,
                }
            )
        else:
            idx = max(0, min(s_i, len(stories) - 1)) if stories else 0
            z_top = tops[idx] if tops else 3.6
            meta.update(
                {
                    "z_top_m": z_top,
                    "level_label": _top_level_name(stories, idx),
                    "is_ground_structural": True,
                }
            )
    elif m_low == "walls":
        if s_i < 0:
            z_bot = 0.0
            z_top = tops[0] if tops else 3.6
            meta.update(
                {
                    "z_bot_m": z_bot,
                    "bot_label": "Đà kiềng / Nền Tầng 1",
                    "z_top_m": z_top,
                    "top_label": _top_level_name(stories, 0),
                    "is_roof_wall": False,
                }
            )
        else:
            idx = max(0, min(s_i, len(stories) - 1)) if stories else 0
            z_bot = tops[idx] if tops else 3.6
            is_roof = (idx >= len(stories) - 1) or bool(getattr(stories[idx], "is_roof", False))
            if not is_roof and (idx + 1) < len(tops):
                z_top = tops[idx + 1]
                top_lbl = _top_level_name(stories, idx + 1)
            else:
                z_top = round(z_bot + 1.1, 2)
                top_lbl = "Đỉnh tường lan can / Mái"
            meta.update(
                {
                    "z_bot_m": z_bot,
                    "bot_label": _top_level_name(stories, idx),
                    "z_top_m": z_top,
                    "top_label": top_lbl,
                    "is_roof_wall": is_roof,
                }
            )
    elif m_low == "stairs":
        idx = max(0, min(s_i, len(stories) - 1)) if stories else 0
        z_top = tops[idx] if tops else 3.6
        z_bot = tops[idx - 1] if (tops and idx > 0) else 0.0
        ev = getattr(info, "elevator", None)
        pit_d = round(float(getattr(ev, "pit_depth_m", 1.4) or 1.4), 2) if ev is not None else 1.4
        z_base_ev = round(-bm_clear_h, 2) if has_bm else 0.0
        meta.update(
            {
                "z_bot_m": z_bot,
                "bot_label": _bot_level_name(stories, idx, has_bm),
                "z_landing_m": round(0.5 * (z_bot + z_top), 2),
                "z_top_m": z_top,
                "top_label": _top_level_name(stories, idx),
                "story_h_m": round(z_top - z_bot, 2),
                "z_pit_m": round(z_base_ev - pit_d, 2),
                "z_shaft_top_m": round(tops[-1], 2) if tops else z_top,
                "pit_depth_m": pit_d,
            }
        )
    elif m_low == "substructure":
        z_plinth = round(float(getattr(resolved, "z_plinth_m", 0.0) or 0.0), 3) if resolved is not None else 0.0
        z_tie = round(float(getattr(resolved, "z_tie_m", -neck_h) or -neck_h), 3) if resolved is not None else round(-neck_h, 3)
        r_neck = round(float(getattr(resolved, "neck_column_height_m", neck_h) or 0.0), 2) if resolved is not None else neck_h
        same_el = bool(getattr(resolved, "same_elevation", abs(z_plinth - z_tie) <= 1e-4)) if resolved is not None else (r_neck <= 1e-4)
        meta.update(
            {
                "z_plinth_m": z_plinth,
                "z_tie_m": z_tie,
                "neck_h_m": r_neck,
                "same_elevation": same_el,
                "z_fnd_top_m": round(-bm_clear_h, 2) if has_bm else z_tie,
                "z_fnd_depth_m": round(-fnd_depth, 2),
            }
        )

    return meta
