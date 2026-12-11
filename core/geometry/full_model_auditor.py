"""Bộ Kiểm toán Toàn diện Mô hình Kết cấu Bước 1–2 trước khi sang Giải Nội lực FEM Bước 3 — Đợt 102A.

Thuần Python (0 import streamlit, 0 import ui).
Kiểm định 7 nhóm đầu vào:
1. Cột (liên tục đứng, giật ngược tiết diện, cột cấy, rời trục).
2. Dầm (hở gối, trùng thanh, Console thiếu đối trọng, End Releases biến hình/xoắn, Dầm chuyển mỏng).
3. Sàn (lỗ mở, cạnh tự do sàn 4 điểm).
4. Tường (tường đặt trên dầm đã tắt, tường ngăn đặt trên ô sàn Trống).
5. Cầu thang & Thang máy (nằm trong lưới, công thức bậc 2h+b ∈ [560..680] mm, tương thích lồng U3).
6. Phần ngầm (Giằng móng / Đà kiềng khử trùng cao độ, kiểm tra chồng lấn đế móng/đài cọc).
7. Truyền tải Bước 2 ↔ Độ sẵn sàng Bước 3 FEM 2D/3D.
"""

from __future__ import annotations

from typing import Any, Dict, List

from core.analysis.load_transfer import build_full_load_transfer_report
from core.geometry.cad_model_checker import check_story_cad_model
from core.geometry.topology_validator import validate_project_topology
from models.substructure_model import get_or_sync_substructure_config, resolve_substructure_beams


def _check_footing_overlaps(info: Any) -> List[str]:
    """Phát hiện các đế móng đơn / đài cọc bị chồng lấn mặt bằng trong foundation_layout."""
    soil = getattr(info, "soil", None)
    layout = getattr(soil, "foundation_layout", None)
    if not isinstance(layout, dict):
        return []
    ft = str(getattr(soil, "foundation_type", "Móng đơn") or "Móng đơn")
    if ft == "Móng băng":
        return []
    items = [it for it in (layout.get("items") or []) if isinstance(it, dict) and bool(it.get("active", True))]
    if len(items) < 2:
        return []

    boxes: List[tuple[str, float, float, float, float]] = []
    for it in items:
        xc = float(it.get("x_col", 0.0) or 0.0) + float(it.get("ecc_x_m", 0.0) or 0.0)
        yc = float(it.get("y_col", 0.0) or 0.0) + float(it.get("ecc_y_m", 0.0) or 0.0)
        bx = float(it.get("bx_m", it.get("b_m", 1.0)) or 1.0)
        by = float(it.get("by_m", it.get("l_m", 1.0)) or 1.0)
        code = str(it.get("code", it.get("axis", "M")))
        boxes.append((code, xc - 0.5 * bx, yc - 0.5 * by, xc + 0.5 * bx, yc + 0.5 * by))

    warns: List[str] = []
    for i in range(len(boxes)):
        c1, x0a, y0a, x1a, y1a = boxes[i]
        for j in range(i + 1, len(boxes)):
            c2, x0b, y0b, x1b, y1b = boxes[j]
            ox = min(x1a, x1b) - max(x0a, x0b)
            oy = min(y1a, y1b) - max(y0a, y0b)
            if ox > 0.03 and oy > 0.03:
                warns.append(
                    f"[AUD-FND-OVERLAP] Móng {c1} và {c2} đang chồng lấn mặt bằng ({int(ox * 1000)}×{int(oy * 1000)} mm) — cân nhắc gộp móng chung hoặc giảm kích thước."
                )
    return warns


def audit_full_structural_model(
    info: Any,
    finishing_layers: List[Any] | None = None,
) -> Dict[str, Any]:
    """Kiểm toán toàn nhà từ Bước 1 (Cột–Dầm–Sàn–Tường–Thang–Ngầm) sang Bước 2 (Truyền tải) & mức độ sẵn sàng Bước 3 FEM."""
    info.ensure_story_layouts()
    topo = validate_project_topology(info)

    story_summaries: List[Dict[str, Any]] = []
    all_errors: List[str] = list(topo.errors)
    all_warnings: List[str] = list(topo.warnings)
    fem3d_reasons: List[str] = []

    manual_outside_beams: List[Dict[str, Any]] = []
    W = float(info.grid.total_width_m)
    L = float(info.grid.total_length_m)

    for s_idx, st in enumerate(info.stories):
        chk = check_story_cad_model(info, s_idx)
        for it in chk["issues"]:
            msg = f"[{st.name}][{it['code']}] {it['title']}"
            if it["severity"] == "error":
                all_errors.append(msg)
            else:
                all_warnings.append(msg)
        fem3d_reasons.extend(chk.get("fem_reasons") or [])

        active_bms = [b for b in st.beams if b.active]
        sec_bms = [b for b in active_bms if b.is_secondary]
        for sb in sec_bms:
            out_x = (min(sb.x1_m, sb.x2_m) < -0.05) or (max(sb.x1_m, sb.x2_m) > W + 0.05)
            out_y = (min(sb.y1_m, sb.y2_m) < -0.05) or (max(sb.y1_m, sb.y2_m) > L + 0.05)
            if out_x or out_y:
                manual_outside_beams.append(
                    {
                        "story_index": s_idx,
                        "story_name": st.name,
                        "beam_id": sb.beam_id,
                        "label": sb.label,
                        "beam_type": sb.beam_type,
                        "end_release": getattr(sb, "end_release", "semi_fixed"),
                        "section": f"{sb.b_mm}×{sb.h_mm}",
                    }
                )

        active_walls = [w for w in st.walls if int(getattr(w, "thickness_mm", 0) or 0) > 0]
        bm_act_map = {b.beam_id: bool(b.active) for b in st.beams}
        orphan_walls = []
        for w in active_walls:
            bid_w = getattr(w, "beam_id", "") or ""
            if bid_w and bid_w in bm_act_map and not bm_act_map[bid_w]:
                orphan_walls.append(w.segment_id)
                all_warnings.append(
                    f"[{st.name}][AUD-WALL-NOBM] Tường {w.segment_id} ({w.thickness_mm}mm) đang đặt lên dầm {bid_w} đã tắt."
                )

        for pw in getattr(st, "slab_partition_walls", None) or []:
            bk = str(getattr(pw, "bay_key", "") or "")
            if bk and str((st.bay_modes or {}).get(bk, "Sàn chính")) == "Trống":
                all_warnings.append(
                    f"[{st.name}][AUD-PW-VOID] Tường ngăn '{pw.name}' đang khai báo trên ô {bk} có chế độ Trống (lỗ thông tầng)."
                )

        story_summaries.append(
            {
                "story_index": s_idx,
                "story_name": st.name,
                "active_beams": len(active_bms),
                "secondary_beams": len(sec_bms),
                "active_walls": len(active_walls),
                "partition_walls": len(getattr(st, "slab_partition_walls", None) or []),
                "orphan_walls": len(orphan_walls),
                "check_errors": chk["error_count"],
                "check_warnings": chk["warning_count"],
                "fem_advice": chk["fem_mode_advice"],
            }
        )

    # Kiểm tra Cầu thang & Thang máy
    sw = getattr(info, "stairwell", None)
    ev = getattr(info, "elevator", None)
    stair_ok = True
    stair_note = "Chưa bật cầu thang"
    if sw is not None:
        nx_b = max(1, len(info.grid.x_spans_m))
        ny_b = max(1, len(info.grid.y_spans_m))
        in_grid = (0 <= int(sw.bay_ix) < nx_b) and (0 <= int(sw.bay_iy) < ny_b)
        stair_ok = in_grid
        anc_txt = str(getattr(sw, "anchor", "Trái") or "Trái")
        if bool(getattr(sw, "enabled", False)):
            stair_note = f"Ô ({sw.bay_ix}-{sw.bay_iy}), tầng {sw.start_story_index + 1}→{sw.end_story_index + 1}, neo={anc_txt}, dạng={sw.stair_type_code}"
            if not in_grid:
                all_errors.append(f"[AUD-STAIR] Ô cầu thang ({sw.bay_ix},{sw.bay_iy}) nằm ngoài lưới trục.")
            # Kiểm tra công thức bước chân 2h + b (TCVN 13967 / QCVN)
            ref_h_m = float(info.stories[min(int(sw.start_story_index), len(info.stories) - 1)].height_m)
            n_steps = max(1, int(getattr(sw, "num_steps", 21) or 21))
            riser_mm = (ref_h_m * 1000.0) / n_steps
            tread_mm = float(getattr(sw, "tread_mm", 260.0) or 260.0)
            stride_mm = 2.0 * riser_mm + tread_mm
            if riser_mm < 135.0 or riser_mm > 195.0 or stride_mm < 550.0 or stride_mm > 680.0:
                all_warnings.append(
                    f"[AUD-STAIR-STEP] Bậc thang (h={riser_mm:.0f}mm, b={tread_mm:.0f}mm, 2h+b={stride_mm:.0f}mm) nằm ngoài vùng tối ưu 550–680 mm."
                )
        else:
            stair_note = f"Đang tắt (dự kiến ô {sw.bay_ix}-{sw.bay_iy}, neo={anc_txt})"

    if ev is not None and bool(getattr(ev, "enabled", False)):
        if bool(getattr(ev, "inside_stair_u3", False)) and (sw is None or not bool(getattr(sw, "enabled", False))):
            all_warnings.append("[AUD-ELEV] Thang máy đang chọn lồng tâm thang 3 vế nhưng Cầu thang bộ đang tắt.")
        fem3d_reasons.append("Có giếng Thang máy gia đình — nên phân tích FEM 3D (6 DOF) để xét độ cứng lõi.")

    # Kiểm tra Phần ngầm (Giằng móng / Đà kiềng / Cổ móng / Chồng lấn móng)
    sub_cfg = get_or_sync_substructure_config(info)
    neck_h = max(0.0, round(float(getattr(getattr(info, "soil", None), "foundation_neck_height_m", 0.0) or 0.0), 3))
    sub_res = resolve_substructure_beams(sub_cfg, neck_column_height_m=neck_h)
    fnd_overlaps = _check_footing_overlaps(info)
    all_warnings.extend(fnd_overlaps)

    # Kiểm tra đồng bộ Truyền tải Bước 2
    lt = build_full_load_transfer_report(info, finishing_layers=finishing_layers)
    lt_beam_keys = {(b.story_index, b.beam_id) for b in lt.beam_items}
    outside_in_lt = [
        item for item in manual_outside_beams if (item["story_index"], item["beam_id"]) in lt_beam_keys
    ]
    outside_missing_in_lt = [
        item for item in manual_outside_beams if (item["story_index"], item["beam_id"]) not in lt_beam_keys
    ]

    fem3d_modeling_gaps: List[str] = []
    total_sec = sum(s["secondary_beams"] for s in story_summaries)
    if outside_missing_in_lt:
        fem3d_modeling_gaps.append(
            f"Có {len(outside_missing_in_lt)} đoạn dầm console/môi ngoài biên chưa nằm trong bảng truyền tải nội bộ bay."
        )

    dedup_fem3d = list(dict.fromkeys(fem3d_reasons))
    return {
        "ready_for_step2": len(all_errors) == 0,
        "error_count": len(all_errors),
        "warning_count": len(all_warnings),
        "errors": all_errors,
        "warnings": all_warnings,
        "story_summaries": story_summaries,
        "stair": {"ok": stair_ok, "note": stair_note},
        "substructure": {
            "neck_h_m": sub_res.neck_column_height_m,
            "same_elevation": sub_res.same_elevation,
            "active_tie_beams": len(sub_res.active_tie_beams),
            "active_plinth_beams": len(sub_res.active_plinth_beams),
            "suppressed_plinth_beams": len(sub_res.suppressed_plinth_beams),
            "overlap_warnings": len(fnd_overlaps),
        },
        "load_transfer": {
            "total_t1_des_kN": round(float(lt.total_at_t1_cols_des_kN), 2),
            "beam_items_count": len(lt.beam_items),
            "dp_reactions_count": len(lt.secondary_beam_support_reactions),
            "outside_beams_total": len(manual_outside_beams),
            "outside_beams_in_lt": len(outside_in_lt),
            "outside_beams_missing_in_lt": len(outside_missing_in_lt),
        },
        "fem_mode_advice": "3D_RECOMMENDED" if dedup_fem3d else "2D_OK",
        "fem3d_reasons": dedup_fem3d,
        "fem3d_direct_secondary_count": total_sec,
        "fem3d_modeling_gaps": fem3d_modeling_gaps,
    }
