"""Bộ Kiểm tra Mô hình Chuẩn hóa FEM 2D/3D (Check Model) & Tự động Hàn nút (Auto-Weld) — Đợt 99.

Thuần Python (0 import streamlit, 0 import ui).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from core.geometry.column_cad_sync import _get_story_active_bboxes
from core.geometry.layout_resolver import resolve_beam_placement


def _pt_dist_seg_with_proj(
    px: float, py: float, x1: float, y1: float, x2: float, y2: float
) -> Tuple[float, float, float]:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return math.hypot(px - x1, py - y1), x1, y1
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    qx, qy = x1 + t * dx, y1 + t * dy
    return math.hypot(px - qx, py - qy), qx, qy


def _pt_hits_col(px: float, py: float, col: Dict[str, Any], tol_m: float = 0.05) -> bool:
    return (
        col["x0_m"] - tol_m <= px <= col["x1_m"] + tol_m
        and col["y0_m"] - tol_m <= py <= col["y1_m"] + tol_m
    )


def _beam_is_collinear_continuation(
    b1: Dict[str, Any], b2: Dict[str, Any], joint_x: float, joint_y: float, tol_m: float = 0.22
) -> bool:
    """Kiểm tra b2 có phải là dầm đối trọng thẳng hàng đi về phía ngược lại của dầm console b1 tại (joint_x, joint_y) không."""
    d1_start = math.hypot(b1["x1_eff_m"] - joint_x, b1["y1_eff_m"] - joint_y)
    if d1_start <= tol_m:
        v1x, v1y = b1["x2_eff_m"] - b1["x1_eff_m"], b1["y2_eff_m"] - b1["y1_eff_m"]
    else:
        v1x, v1y = b1["x1_eff_m"] - b1["x2_eff_m"], b1["y1_eff_m"] - b1["y2_eff_m"]
    l1 = math.hypot(v1x, v1y)
    if l1 < 1e-4:
        return False
    u1x, u1y = v1x / l1, v1y / l1

    d2_a = math.hypot(b2["x1_eff_m"] - joint_x, b2["y1_eff_m"] - joint_y)
    d2_b = math.hypot(b2["x2_eff_m"] - joint_x, b2["y2_eff_m"] - joint_y)
    if min(d2_a, d2_b) > tol_m:
        return False
    if d2_a <= d2_b:
        v2x, v2y = b2["x2_eff_m"] - b2["x1_eff_m"], b2["y2_eff_m"] - b2["y1_eff_m"]
    else:
        v2x, v2y = b2["x1_eff_m"] - b2["x2_eff_m"], b2["y1_eff_m"] - b2["y2_eff_m"]
    l2 = math.hypot(v2x, v2y)
    if l2 < 0.30:
        return False
    dot = u1x * (v2x / l2) + u1y * (v2y / l2)
    return dot <= -0.85



def _append_eccentricity_model_checks(
    info: Any,
    story_index: int,
    issues: List[Dict[str, Any]],
    fem_reasons: List[str],
) -> None:
    """Kiểm toán độ lệch tim dầm biên đổi bề rộng (VD: 350↔200) & lệch tim dầm–cột biên (Đợt 103A)."""
    import math
    from core.geometry.column_cad_sync import _get_story_active_bboxes
    from core.geometry.layout_resolver import infer_default_beam_position_role, resolve_beam_placement

    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return
    story = stories[int(story_index)]
    active_cols = _get_story_active_bboxes(info, int(story_index))
    grid_bms = [
        b for b in (getattr(story, "beams", None) or [])
        if getattr(b, "active", True) and not getattr(b, "is_secondary", False)
    ]
    if not grid_bms:
        return

    placed: List[Dict[str, Any]] = []
    for bm in grid_bms:
        pos_r = getattr(bm, "position_role", "") or infer_default_beam_position_role(
            info, bm.x1_m, bm.y1_m, bm.x2_m, bm.y2_m, is_secondary=False
        )
        pl = resolve_beam_placement(
            info, float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m),
            b_mm=int(bm.b_mm), position_role=pos_r, is_secondary=False,
        )
        placed.append(
            {
                "beam_id": str(bm.beam_id),
                "label": str(bm.label),
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "pos_r": pos_r,
                "ori": pl["orientation"],
                "ax1": (round(float(bm.x1_m), 3), round(float(bm.y1_m), 3)),
                "ax2": (round(float(bm.x2_m), 3), round(float(bm.y2_m), 3)),
                "px1": float(pl["x1_m"]),
                "py1": float(pl["y1_m"]),
                "px2": float(pl["x2_m"]),
                "py2": float(pl["y2_m"]),
            }
        )

    seen_pairs = set()
    for i in range(len(placed)):
        a = placed[i]
        for j in range(i + 1, len(placed)):
            b = placed[j]
            if a["ori"] != b["ori"]:
                continue
            if not (set([a["ax1"], a["ax2"]]) & set([b["ax1"], b["ax2"]])):
                continue
            if abs(a["b_mm"] - b["b_mm"]) < 100:
                continue
            step_mm = int(round(
                abs(a["py1"] - b["py1"]) * 1000.0 if a["ori"] == "X" else abs(a["px1"] - b["px1"]) * 1000.0
            ))
            if step_mm >= 45:
                pk = tuple(sorted([a["beam_id"], b["beam_id"]]))
                if pk in seen_pairs:
                    continue
                seen_pairs.add(pk)
                issues.append(
                    {
                        "code": "CHK-ECC-BM-STEP",
                        "severity": "warning",
                        "scope": "beam",
                        "element_id": a["beam_id"],
                        "title": f"Lệch tim dầm biên {step_mm}mm giữa {a['label']} (b={a['b_mm']}) và {b['label']} (b={b['b_mm']})",
                        "detail": "Hai đoạn dầm biên ép phẳng mép đất có bề rộng chênh lệch tạo bước nhảy tim — mô hình FEM giữ trục thẳng và xét lệch tâm cứng (Rigid Offset / Insertion Point).",
                        "fix": "Ưu tiên giải FEM 3D (6 DOF) để xét đủ mô-men xoắn cục bộ T = V·e tại nút chuyển tiết diện.",
                        "fixable": False,
                    }
                )
                fem_reasons.append(f"Bước nhảy tim dầm biên {step_mm}mm ({a['label']} ↔ {b['label']}) — nên giải FEM 3D xét xoắn cục bộ.")

    for a in placed:
        for gx, gy in (a["ax1"], a["ax2"]):
            near_c = next(
                (c for c in active_cols if math.hypot(float(c["x_center_m"]) - gx, float(c["y_center_m"]) - gy) <= 0.42),
                None,
            )
            if near_c is None:
                continue
            ecc_mm = int(round(
                abs(a["py1"] - float(near_c["y_center_m"])) * 1000.0
                if a["ori"] == "X"
                else abs(a["px1"] - float(near_c["x_center_m"])) * 1000.0
            ))
            if ecc_mm > 65:
                issues.append(
                    {
                        "code": "CHK-ECC-BM-COL",
                        "severity": "warning",
                        "scope": "beam",
                        "element_id": a["beam_id"],
                        "title": f"Tim dầm {a['label']} lệch {ecc_mm}mm so với tâm cột {near_c['id']}",
                        "detail": "Dầm và cột biên cùng ép phẳng ranh đất nhưng khác bề rộng — cần liên kết cứng Rigid Offset trong FEM 3D thay vì kéo xéo tim thanh.",
                        "fix": "Chạy FEM 3D (6 DOF) để tính đúng mô-men xoắn nút và uốn lệch tâm cột.",
                        "fixable": False,
                    }
                )
                fem_reasons.append(f"Lệch tim dầm–cột {ecc_mm}mm tại {a['label']}/{near_c['id']} — nên dùng FEM 3D.")
                break


def _apply_eccentricity_checks_to_result(info: Any, story_index: int, res: Dict[str, Any]) -> None:
    """Cập nhật cảnh báo lệch tâm & khuyến nghị FEM 3D vào dict kết quả của check_story_cad_model."""
    issues = res.setdefault("issues", [])
    fem_reasons = list(res.get("fem_reasons") or [])
    _append_eccentricity_model_checks(info, story_index, issues, fem_reasons)
    dedup = list(dict.fromkeys(fem_reasons))
    res["fem_reasons"] = dedup
    res["error_count"] = sum(1 for it in issues if it.get("severity") == "error")
    res["warning_count"] = sum(1 for it in issues if it.get("severity") == "warning")
    if "ok" in res:
        res["ok"] = (res["error_count"] == 0)
    if dedup:
        res["fem_mode_advice"] = "3D_RECOMMENDED"


def check_story_cad_model(info: Any, story_index: int) -> Dict[str, Any]:
    """Chạy bộ Check Model chuẩn FEM 2D/3D cho 1 tầng (story_index >= 0)."""
    stories = getattr(info, "stories", None) or []
    issues: List[Dict[str, Any]] = []
    fem_reasons: List[str] = []
    if not (0 <= int(story_index) < len(stories)):
        return {
            "issues": [],
            "error_count": 0,
            "warning_count": 0,
            "fixable_count": 0,
            "fem_mode_advice": "2D_OK",
            "fem_reasons": [],
        }

    s_idx = int(story_index)
    story = stories[s_idx]
    active_cols = _get_story_active_bboxes(info, s_idx)
    lower_cols = _get_story_active_bboxes(info, s_idx - 1) if s_idx > 0 else []

    beams_eff: List[Dict[str, Any]] = []
    for bm in getattr(story, "beams", None) or []:
        if not getattr(bm, "active", True):
            continue
        pl = resolve_beam_placement(
            info,
            float(bm.x1_m),
            float(bm.y1_m),
            float(bm.x2_m),
            float(bm.y2_m),
            b_mm=int(bm.b_mm),
            position_role=str(getattr(bm, "position_role", "") or ""),
            is_secondary=bool(bm.is_secondary),
        )
        l_m = math.hypot(float(bm.x2_m) - float(bm.x1_m), float(bm.y2_m) - float(bm.y1_m))
        beams_eff.append(
            {
                "beam_id": str(bm.beam_id),
                "label": str(bm.label),
                "beam_type": str(getattr(bm, "beam_type", "Dầm phụ") or "Dầm phụ"),
                "end_release": str(getattr(bm, "end_release", "semi_fixed") or "semi_fixed"),
                "is_secondary": bool(bm.is_secondary),
                "b_mm": int(bm.b_mm),
                "h_mm": int(bm.h_mm),
                "x1_m": float(bm.x1_m),
                "y1_m": float(bm.y1_m),
                "x2_m": float(bm.x2_m),
                "y2_m": float(bm.y2_m),
                "x1_eff_m": pl["x1_m"],
                "y1_eff_m": pl["y1_m"],
                "x2_eff_m": pl["x2_m"],
                "y2_eff_m": pl["y2_m"],
                "length_m": round(l_m, 3),
                "is_skew": (abs(float(bm.x2_m) - float(bm.x1_m)) > 0.12 and abs(float(bm.y2_m) - float(bm.y1_m)) > 0.12),
            }
        )

    seen_sigs: List[Tuple[str, float, float, float, float]] = []
    duplicate_ids: set[str] = set()
    for bm in beams_eff:
        if bm["length_m"] < 0.15:
            issues.append(
                {
                    "code": "CHK-SHORT",
                    "severity": "error",
                    "scope": "beam",
                    "element_id": bm["beam_id"],
                    "title": f"Đoạn dầm {bm['label']} quá ngắn ({int(bm['length_m'] * 1000)} mm)",
                    "detail": "Thanh ngắn < 150 mm dễ gây ma trận độ cứng FEM mất ổn định số học.",
                    "fix": "Bấm 'Tự hàn nút & làm sạch' hoặc xóa đoạn dầm rác này.",
                    "fixable": bm["is_secondary"],
                }
            )
            continue

        dup_of: Optional[str] = None
        for prev_id, px1, py1, px2, py2 in seen_sigs:
            same_dir = math.hypot(bm["x1_eff_m"] - px1, bm["y1_eff_m"] - py1) <= 0.08 and math.hypot(bm["x2_eff_m"] - px2, bm["y2_eff_m"] - py2) <= 0.08
            rev_dir = math.hypot(bm["x1_eff_m"] - px2, bm["y1_eff_m"] - py2) <= 0.08 and math.hypot(bm["x2_eff_m"] - px1, bm["y2_eff_m"] - py1) <= 0.08
            if same_dir or rev_dir:
                dup_of = prev_id
                break
        if dup_of is not None:
            duplicate_ids.add(bm["beam_id"])
            issues.append(
                {
                    "code": "CHK-DUP",
                    "severity": "error",
                    "scope": "beam",
                    "element_id": bm["beam_id"],
                    "title": f"Dầm {bm['label']} trùng vị trí với {dup_of}",
                    "detail": "Hai thanh trùng đè làm nhân đôi trọng lượng bản thân và sai cứng khung FEM.",
                    "fix": "Xóa bớt 1 đoạn hoặc bấm 'Tự hàn nút & làm sạch'.",
                    "fixable": bm["is_secondary"],
                }
            )
        else:
            seen_sigs.append((bm["label"], bm["x1_eff_m"], bm["y1_eff_m"], bm["x2_eff_m"], bm["y2_eff_m"]))

        if bm["is_skew"]:
            fem_reasons.append(f"Có dầm xiên góc ({bm['label']}) — FEM 2D khung phẳng không phân tách đúng uốn–xoắn 2 phương.")

    has_asymmetric_console = False
    for bm in beams_eff:
        if bm["beam_id"] in duplicate_ids or bm["length_m"] < 0.15:
            continue
        end_status: List[Tuple[str, str, float]] = []
        for ex, ey in ((bm["x1_eff_m"], bm["y1_eff_m"]), (bm["x2_eff_m"], bm["y2_eff_m"])):
            hit_col = next((c for c in active_cols if _pt_hits_col(ex, ey, c, tol_m=0.06)), None)
            if hit_col is not None:
                end_status.append(("col", str(hit_col["id"]), 0.0))
                continue
            best_d = 1e9
            best_lbl = ""
            for ob in beams_eff:
                if ob["beam_id"] == bm["beam_id"] or ob["beam_id"] in duplicate_ids or ob["length_m"] < 0.15:
                    continue
                d_seg, _, _ = _pt_dist_seg_with_proj(ex, ey, ob["x1_eff_m"], ob["y1_eff_m"], ob["x2_eff_m"], ob["y2_eff_m"])
                if d_seg < best_d:
                    best_d = d_seg
                    best_lbl = ob["label"]
            for c in active_cols:
                dc = math.hypot(ex - c["x_center_m"], ey - c["y_center_m"])
                if dc < best_d:
                    best_d = dc
                    best_lbl = str(c["id"])
            if best_d <= 0.14:
                end_status.append(("beam", best_lbl, best_d))
            elif best_d <= 0.28:
                end_status.append(("gap", best_lbl, best_d))
            else:
                end_status.append(("free", "", best_d))

        for end_i, (st_k, target_lbl, gap_m) in enumerate(end_status, start=1):
            if st_k == "gap":
                issues.append(
                    {
                        "code": "CHK-GAP",
                        "severity": "error",
                        "scope": "beam",
                        "element_id": bm["beam_id"],
                        "title": f"Đầu {end_i} dầm {bm['label']} bị hở gối {int(gap_m * 1000)} mm (gần {target_lbl})",
                        "detail": "Khe hở nhỏ khiến nút không nối vào khung trong FEM (gây chuyển vị bất thường hoặc mất liên kết).",
                        "fix": "Bấm 'Tự hàn nút & làm sạch' để bắt khít đầu dầm vào gối đỡ.",
                        "fixable": bm["is_secondary"],
                    }
                )

        n_free = sum(1 for s in end_status if s[0] == "free")
        is_console_like = (bm["beam_type"] == "Dầm console") or (n_free == 1 and any(s[0] in ("col", "beam") for s in end_status))
        if is_console_like:
            has_asymmetric_console = True
            root_idx = 0 if end_status[0][0] in ("col", "beam") else (1 if end_status[1][0] in ("col", "beam") else -1)
            if root_idx >= 0:
                rx = bm["x1_eff_m"] if root_idx == 0 else bm["x2_eff_m"]
                ry = bm["y1_eff_m"] if root_idx == 0 else bm["y2_eff_m"]
                root_is_col = (end_status[root_idx][0] == "col")
                has_backspan = any(
                    ob["beam_id"] != bm["beam_id"] and _beam_is_collinear_continuation(bm, ob, rx, ry)
                    for ob in beams_eff
                )
                if not root_is_col and not has_backspan:
                    issues.append(
                        {
                            "code": "CHK-CONS",
                            "severity": "warning",
                            "scope": "beam",
                            "element_id": bm["beam_id"],
                            "title": f"Dầm console {bm['label']} ngàm giữa dầm biên, thiếu dầm đối trọng phía sau",
                            "detail": "Mô-men âm công-xôn truyền hoàn toàn thành mô-men XOẮN lên dầm biên đỡ (rất dễ nứt xoắn nếu dầm biên hẹp).",
                            "fix": "Kéo dầm console ăn thông vào nhịp trong làm đối trọng hoặc dời về đúng vị trí cột.",
                            "fixable": False,
                        }
                    )

        bm_rel = str(bm.get("end_release", "semi_fixed") or "semi_fixed")
        if is_console_like and bm_rel == "pin_pin":
            issues.append(
                {
                    "code": "CHK-REL-INSTAB",
                    "severity": "error",
                    "scope": "beam",
                    "element_id": bm["beam_id"],
                    "title": f"Dầm console {bm['label']} đang gán Khớp 2 đầu (biến hình cơ cấu!)",
                    "detail": "Dầm 1 đầu tự do không thể giải phóng mô-men tại gối ngàm trong ma trận độ cứng FEM.",
                    "fix": "Đổi Liên kết 2 đầu về 'Console — 1 đầu ngàm' trong Inspector CAD.",
                    "fixable": False,
                }
            )
        elif bm["is_secondary"] and not is_console_like and bm_rel == "fixed_fixed":
            if all(s[0] == "beam" for s in end_status):
                issues.append(
                    {
                        "code": "CHK-REL-TORSION",
                        "severity": "warning",
                        "scope": "beam",
                        "element_id": bm["beam_id"],
                        "title": f"Dầm phụ {bm['label']} gán Ngàm 2 đầu vào thân dầm đỡ (nguy cơ xoắn)",
                        "detail": "Mô-men âm đầu dầm phụ gán Ngàm cứng truyền thành xoắn lên dầm biên/dầm đỡ.",
                        "fix": "Khuyến nghị chuyển sang 'Khớp 2 đầu (Pin-Pin)' hoặc 'Bán ngàm mặc định'.",
                        "fixable": False,
                    }
                )

        if bm["beam_type"] == "Dầm chuyển (đỡ cột)":
            req_h = max(450, int(math.ceil((bm["length_m"] * 1000.0 / 8.0) / 50.0) * 50))
            if bm["h_mm"] < req_h:
                issues.append(
                    {
                        "code": "CHK-TRANS",
                        "severity": "warning",
                        "scope": "beam",
                        "element_id": bm["beam_id"],
                        "title": f"Dầm chuyển {bm['label']} ({bm['b_mm']}×{bm['h_mm']}) nhỏ hơn khuyến nghị đỡ cột",
                        "detail": f"Dầm chuyển nhịp L={bm['length_m']:.2f}m cần h ≥ {req_h} mm (L/8, tối thiểu 450 mm) để khống chế võng & cắt cục bộ.",
                        "fix": f"Tăng chiều cao dầm {bm['label']} lên tối thiểu {req_h} mm.",
                        "fixable": False,
                    }
                )
            fem_reasons.append(f"Có Dầm chuyển đỡ cột ({bm['label']}) — nên đối chiếu nội lực bằng FEM 3D (6 DOF).")

    gx = [float(v) for v in info.grid.x_coords_m]
    gy = [float(v) for v in info.grid.y_coords_m]
    for c in active_cols:
        dx_g = min((abs(c["x_center_m"] - xv) for xv in gx), default=0.0)
        dy_g = min((abs(c["y_center_m"] - yv) for yv in gy), default=0.0)
        if dx_g > 0.25 and dy_g > 0.25:
            fem_reasons.append(f"Cột {c['id']} nằm ngoài hệ lưới trục chính — FEM 3D phân phối tải đứng & gió chính xác hơn 2D.")
        if lower_cols:
            match_low = next(
                (
                    lc for lc in lower_cols
                    if lc["x0_m"] <= c["x1_m"] + 0.05 and lc["x1_m"] >= c["x0_m"] - 0.05
                    and lc["y0_m"] <= c["y1_m"] + 0.05 and lc["y1_m"] >= c["y0_m"] - 0.05
                ),
                None,
            )
            if match_low is not None:
                if int(c["b_mm"]) > int(match_low["b_mm"]) or int(c["h_mm"]) > int(match_low["h_mm"]):
                    issues.append(
                        {
                            "code": "CHK-COL-STEP",
                            "severity": "error",
                            "scope": "column",
                            "element_id": str(c["id"]),
                            "title": f"Cột {c['id']} tầng trên ({c['b_mm']}×{c['h_mm']}) lớn hơn tầng dưới ({match_low['b_mm']}×{match_low['h_mm']})",
                            "detail": "Tiết diện cột giật ngược vi phạm quy tắc truyền lực đứng và neo thép dọc TCVN 5574:2018.",
                            "fix": "Giảm tiết diện cột tầng trên hoặc tăng cột tầng dưới tương ứng.",
                            "fixable": False,
                        }
                    )

    for cs in getattr(story, "custom_slabs", None) or []:
        if not isinstance(cs, dict) or not bool(cs.get("active", True)):
            continue
        pts = cs.get("points") or []
        if len(pts) < 3:
            continue
        unsupported_edges = 0
        for i in range(len(pts)):
            p1, p2 = pts[i], pts[(i + 1) % len(pts)]
            elen = math.hypot(float(p2[0]) - float(p1[0]), float(p2[1]) - float(p1[1]))
            if elen < 0.8:
                continue
            emx, emy = 0.5 * (float(p1[0]) + float(p2[0])), 0.5 * (float(p1[1]) + float(p2[1]))
            has_sup = any(
                _pt_dist_seg_with_proj(emx, emy, b["x1_eff_m"], b["y1_eff_m"], b["x2_eff_m"], b["y2_eff_m"])[0] <= 0.25
                for b in beams_eff
            )
            if not has_sup:
                unsupported_edges += 1
        if unsupported_edges >= 2:
            issues.append(
                {
                    "code": "CHK-SLAB-FREE",
                    "severity": "warning",
                    "scope": "slab",
                    "element_id": str(cs.get("id", "CS")),
                    "title": f"Sàn 4 điểm {cs.get('panel_tag', cs.get('id', 'CS'))} có {unsupported_edges} cạnh chưa có dầm đỡ",
                    "detail": "Ô sàn nhiều cạnh tự do có thể không truyền đủ tải trọng vào khung dầm trong mô hình FEM.",
                    "fix": "Vẽ bổ sung dầm phụ hoặc dầm console ở Tab 2. Dầm dọc theo mép ô sàn này.",
                    "fixable": False,
                }
            )

    if has_asymmetric_console:
        fem_reasons.append("Có dầm console vươn ngoài biên — kiểm tra nội lực & xoắn bằng FEM 3D (6 DOF) sẽ sát thực tế hơn.")

    dedup_reasons = list(dict.fromkeys(fem_reasons))
    err_cnt = sum(1 for it in issues if it["severity"] == "error")
    warn_cnt = sum(1 for it in issues if it["severity"] == "warning")
    fix_cnt = sum(1 for it in issues if it.get("fixable"))
    _chk_res = {
        "issues": issues,
        "error_count": err_cnt,
        "warning_count": warn_cnt,
        "fixable_count": fix_cnt,
        "fem_mode_advice": "3D_RECOMMENDED" if dedup_reasons else "2D_OK",
        "fem_reasons": dedup_reasons,
    }
    _apply_eccentricity_checks_to_result(info, story_index, _chk_res)
    return _chk_res


def auto_weld_story_beams(info: Any, story_index: int, tol_m: float = 0.28) -> Dict[str, int]:
    """Tự động hàn các đầu dầm phụ/vẽ thêm bị hở gối (trong khoảng tol_m) vào tâm cột hoặc tim hiệu dụng dầm đỡ & xóa dầm trùng/rác."""
    stories = getattr(info, "stories", None) or []
    if not (0 <= int(story_index) < len(stories)):
        return {"welded_endpoints": 0, "removed_duplicates": 0, "removed_micro": 0}

    s_idx = int(story_index)
    story = stories[s_idx]
    active_cols = _get_story_active_bboxes(info, s_idx)

    # Tính trước tọa độ tim hiệu dụng của toàn bộ dầm để khớp 100% với check_story_cad_model
    eff_map: Dict[str, Tuple[float, float, float, float]] = {}
    for ob in story.beams:
        if not ob.active:
            continue
        pl = resolve_beam_placement(
            info,
            float(ob.x1_m), float(ob.y1_m), float(ob.x2_m), float(ob.y2_m),
            b_mm=int(ob.b_mm),
            position_role=str(getattr(ob, "position_role", "") or ""),
            is_secondary=bool(ob.is_secondary),
        )
        eff_map[str(ob.beam_id)] = (pl["x1_m"], pl["y1_m"], pl["x2_m"], pl["y2_m"])

    grid_beams = [b for b in story.beams if b.active and not b.is_secondary]
    # Bước 1: Dọn sạch dầm rác (< 0.15m) & dầm trùng trước khi hàn đầu mút để không tự dính vào bản sao trùng
    kept: List[Any] = []
    seen_segs: List[Tuple[float, float, float, float]] = [
        eff_map.get(str(b.beam_id), (float(b.x1_m), float(b.y1_m), float(b.x2_m), float(b.y2_m)))
        for b in grid_beams
    ]
    rem_dup = 0
    rem_micro = 0
    for bm in story.beams:
        if not bm.is_secondary:
            kept.append(bm)
            continue
        if bm.length_m < 0.15:
            rem_micro += 1
            continue
        is_dup = False
        for sx1, sy1, sx2, sy2 in seen_segs:
            same_d = math.hypot(bm.x1_m - sx1, bm.y1_m - sy1) <= 0.08 and math.hypot(bm.x2_m - sx2, bm.y2_m - sy2) <= 0.08
            rev_d = math.hypot(bm.x1_m - sx2, bm.y1_m - sy2) <= 0.08 and math.hypot(bm.x2_m - sx1, bm.y2_m - sy1) <= 0.08
            if same_d or rev_d:
                is_dup = True
                break
        if is_dup:
            rem_dup += 1
            continue
        seen_segs.append((float(bm.x1_m), float(bm.y1_m), float(bm.x2_m), float(bm.y2_m)))
        kept.append(bm)

    story.beams = kept

    # Bước 2: Hàn các đầu dầm phụ/console bị hở gối vào tâm cột hoặc tim hiệu dụng dầm đỡ gần nhất
    welded_cnt = 0
    for bm in story.beams:
        if not bm.active or not bm.is_secondary:
            continue
        for is_end in (False, True):
            px = float(bm.x2_m if is_end else bm.x1_m)
            py = float(bm.y2_m if is_end else bm.y1_m)
            if any(_pt_hits_col(px, py, c, tol_m=0.05) for c in active_cols):
                continue

            best_d = tol_m
            snap_pt: Optional[Tuple[float, float]] = None
            for c in active_cols:
                d_c = math.hypot(px - c["x_center_m"], py - c["y_center_m"])
                if 0.01 < d_c <= best_d:
                    best_d = d_c
                    snap_pt = (round(float(c["x_center_m"]), 3), round(float(c["y_center_m"]), 3))
            if snap_pt is None:
                for ob in story.beams:
                    if not ob.active or ob.beam_id == bm.beam_id:
                        continue
                    ex1, ey1, ex2, ey2 = eff_map.get(str(ob.beam_id), (float(ob.x1_m), float(ob.y1_m), float(ob.x2_m), float(ob.y2_m)))
                    d_s, qx, qy = _pt_dist_seg_with_proj(px, py, ex1, ey1, ex2, ey2)
                    if 0.01 < d_s <= best_d:
                        best_d = d_s
                        snap_pt = (round(qx, 3), round(qy, 3))
            if snap_pt is not None:
                if is_end:
                    bm.x2_m, bm.y2_m = snap_pt
                else:
                    bm.x1_m, bm.y1_m = snap_pt
                welded_cnt += 1
    return {
        "welded_endpoints": welded_cnt,
        "removed_duplicates": rem_dup,
        "removed_micro": rem_micro,
    }
