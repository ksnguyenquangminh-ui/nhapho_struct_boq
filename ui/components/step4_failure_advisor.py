"""
Bộ phát hiện cấu kiện KHÔNG ĐẠT khả năng chịu tải ở Bước 4, đề xuất nâng kích thước kèm
nguyên nhân & giải pháp theo TCVN, và đồng bộ ngược kích thước mới về Thông số đầu vào Bước 1.
"""

import hashlib
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import streamlit as st

from core.design.advanced_tcvn_checks import check_beam_sls_tcvn5574, check_column_biaxial_tcvn5574
from core.design.preliminary_sizing import calc_preliminary_sizing
from core.loads.dead_live_load import get_default_finishing_layers
from core.geotech_soil import calc_bearing_from_geotech, calc_pile_capacity_spt
from models.project_model import ProjectInfo, make_beam_full_id, make_column_axis_id, make_column_full_id
from models.result_model import ProjectResults
from ui.ui_helpers import render_action_button_marker

_SLAB_H_CANDIDATES = [100, 110, 120, 130, 140, 150, 160, 180, 200, 220]
_BEAM_B_CANDIDATES = [200, 220, 250, 300, 350]
_BEAM_H_CANDIDATES = [300, 350, 400, 450, 500, 550, 600, 650, 700, 800]
_COL_B_CANDIDATES = [200, 220, 250, 300, 350, 400]
_COL_H_CANDIDATES = [250, 300, 350, 400, 450, 500, 550, 600]
_KEEP_LABEL = "Giữ nguyên (không đổi)"


def compute_step4_results_sig(results: ProjectResults) -> str:
    """Tạo chữ ký gọn của bộ kết quả Bước 4 hiện tại để quản lý trạng thái 'Bỏ qua cảnh báo'."""
    payload = {
        "slabs": [(r.get("story_name"), r.get("panel_id"), r.get("thickness_mm"), r.get("overall_status")) for r in (results.slab_results or [])],
        "beams": [(r.get("beam_id"), r.get("b_mm"), r.get("h_mm"), r.get("overall_status")) for r in (results.beam_results or [])],
        "cols": [(r.get("col_id"), r.get("b_mm"), r.get("h_mm"), r.get("rebar_label"), r.get("overall_status")) for r in (results.column_results or [])],
        "fnds": [(r.get("foundation_id"), r.get("L_m"), r.get("B_m"), r.get("H_m"), r.get("pile_count"), r.get("overall_status")) for r in (results.foundation_results or [])],
        "stairs": [(r.get("stair_id"), r.get("waist_thickness_mm"), r.get("landing_beam_h_mm"), r.get("overall_status")) for r in (results.stair_results or [])],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.md5(raw).hexdigest()


def _is_fail_status(val: Any) -> bool:
    txt = str(val or "").upper()
    return ("KHÔNG ĐẠT" in txt) or ("KHONG DAT" in txt) or ("VƯỢT" in txt)


def _build_section_options(
    cur_b: int,
    cur_h: int,
    b_list: List[int],
    h_list: List[int],
    rec_b: int,
    rec_h: int,
) -> Tuple[List[str], str]:
    pairs: List[Tuple[int, int]] = []
    for b in b_list:
        for h in h_list:
            if h < b:
                continue
            if b >= cur_b and h >= cur_h and (b > cur_b or h > cur_h):
                if (b - cur_b) <= 150 and (h - cur_h) <= 300:
                    pairs.append((b, h))
    rec_pair = (max(cur_b, rec_b), max(cur_h, rec_h))
    if rec_pair not in pairs:
        pairs.append(rec_pair)
    pairs = sorted(set(pairs), key=lambda p: (p[0] * p[1], p[1], p[0]))[:12]
    rec_lbl = f"{rec_pair[0]}×{rec_pair[1]} mm"
    opts = [f"{b}×{h} mm" for b, h in pairs] + [_KEEP_LABEL]
    return opts, rec_lbl


def _resolve_story_index(info: ProjectInfo, story_name: str) -> int:
    for idx, st_cfg in enumerate(info.stories):
        if st_cfg.name == story_name:
            return idx
    return -1


def _set_bay_thickness_on_story(info: ProjectInfo, story_idx: int, bay_key: str, new_h_mm: int) -> bool:
    """Ghi chiều dày sàn mới vào đúng thuộc tính lưu trữ của StoryConfig / ProjectInfo ở Bước 1."""
    if story_idx < 0 or story_idx >= len(info.stories):
        return False
    story = info.stories[story_idx]
    h_val = int(new_h_mm)
    if bay_key == "BC-FRONT":
        story.front_cantilever_h_mm = h_val
        return True
    if bay_key == "BC-REAR":
        story.rear_cantilever_h_mm = h_val
        return True
    if bay_key == "BC-LEFT":
        story.left_cantilever_h_mm = h_val
        return True
    if bay_key == "BC-RIGHT":
        story.right_cantilever_h_mm = h_val
        return True
    if bay_key == "BC-LEFT":
        story.left_cantilever_h_mm = h_val
        return True
    if bay_key == "BC-RIGHT":
        story.right_cantilever_h_mm = h_val
        return True

    # Tìm đúng tên trường dict lưu chiều dày theo ô của StoryConfig
    for attr in ("bay_thickness_mm", "bay_thicknesses_mm", "bay_thicknesses", "slab_thickness_map"):
        if hasattr(story, attr):
            cur_map = getattr(story, attr)
            if isinstance(cur_map, dict):
                cur_map[bay_key] = h_val
                return True
    # Dự phòng: nâng chiều dày sàn sơ bộ chung
    info.preliminary.slab_h_mm = max(int(info.preliminary.slab_h_mm), h_val)
    return True


def collect_failed_elements(info: ProjectInfo, results: ProjectResults) -> List[Dict[str, Any]]:
    """
    Quét toàn bộ 5 nhóm cấu kiện ở Bước 4 (Sàn, Dầm, Cột, Móng, Cầu thang) để lập danh sách
    các cấu kiện KHÔNG ĐẠT kèm kích thước đề xuất, danh sách lựa chọn và nguyên nhân – giải pháp.
    """
    failed: List[Dict[str, Any]] = []

    # 1. BẢN SÀN BTCT
    for r in (results.slab_results or []):
        f_est = float(r.get("est_deflection_mm", 0.0) or 0.0)
        f_all = float(r.get("allow_deflection_mm", 999.0) or 999.0)
        defl_fail = f_est > f_all + 1e-4
        if not (_is_fail_status(r.get("overall_status")) or defl_fail):
            continue

        cur_h = int(r.get("thickness_mm", 120) or 120)
        step_up = 30 if (defl_fail and f_est > 1.25 * max(f_all, 1.0)) else 20
        rec_h = min(220, max(cur_h + 10, int(math.ceil((cur_h + step_up) / 10.0) * 10)))
        h_opts = [f"h = {h} mm" for h in _SLAB_H_CANDIDATES if h > cur_h]
        if f"h = {rec_h} mm" not in h_opts:
            h_opts.append(f"h = {rec_h} mm")
            h_opts = sorted(set(h_opts), key=lambda s: int(re.search(r"\d+", s).group()))
        h_opts.append(_KEEP_LABEL)

        reasons: List[str] = []
        if defl_fail:
            reasons.append(f"Độ võng f = {f_est:.1f} mm > [f] = {f_all:.1f} mm (bản sàn quá mảnh so với nhịp {r.get('lx_m', 0):.2f}×{r.get('ly_m', 0):.2f} m).")
        if _is_fail_status(r.get("overall_status")) and not defl_fail:
            reasons.append("Không đạt điều kiện bền uốn (αm > αR) hoặc vượt hàm lượng cốt thép theo TCVN 5574:2018.")
        solution = (
            f"Nâng chiều dày bản sàn từ {cur_h} mm lên {rec_h} mm"
            + (" (hoặc bổ sung dầm phụ DP chia nhỏ ô sàn ở Bước 1)." if defl_fail and "BC" not in str(r.get("panel_id", "")).upper() else ".")
        )

        pid = str(r.get("panel_id", "S1"))
        st_name = str(r.get("story_name", ""))
        failed.append(
            {
                "uid": f"SLAB|{st_name}|{pid}",
                "kind": "slab",
                "group": "📐 Bản sàn",
                "element_id": str(r.get("full_panel_id") or pid),
                "story_name": st_name,
                "current_size": f"h = {cur_h} mm",
                "recommended_size": f"h = {rec_h} mm",
                "options": h_opts,
                "reason": " ".join(reasons),
                "solution": solution,
                "meta": {"story_name": st_name, "panel_id": pid, "cur_h": cur_h},
            }
        )

    # 2. HỆ DẦM (DC + DD + DP) — KIỂM TRA ĐỒNG THỜI BỀN TTGH1 (ULS) & VÕNG/NỨT TTGH2 (SLS)
    from config.load_standards import IMPORTANCE_FACTORS as _IMP_F_ADV
    _gn_adv = float(_IMP_F_ADV.get(getattr(info, "importance_class", ""), 1.0))
    for r in (results.beam_results or []):
        uls_fail = _is_fail_status(r.get("overall_status"))
        sls = check_beam_sls_tcvn5574(
            r,
            info.materials.concrete_grade,
            info.materials.main_rebar_grade,
            gamma_n=_gn_adv,
        )
        sls_fail = not bool(sls.get("overall_ok", True))
        if not (uls_fail or sls_fail):
            continue

        cur_b = int(r.get("b_mm", 200) or 200)
        cur_h = int(r.get("h_mm", 400) or 400)
        tl = r.get("top_left") or {}
        bm = r.get("bot_mid") or {}
        tr = r.get("top_right") or {}
        sh = r.get("shear") or {}
        tor = r.get("torsion") or {}

        reasons = []
        need_wider_b = False
        if uls_fail:
            if not bool(tl.get("ok", True)) or not bool(bm.get("ok", True)) or not bool(tr.get("ok", True)) or any(
                _is_fail_status(z.get("rebar_label")) for z in (tl, bm, tr)
            ):
                reasons.append("Vượt khả năng chịu uốn (αm > αR), thiếu diện tích thép hoặc hở thông thủy lớp 1 quá chật.")
            if not bool(sh.get("ok", True)) or float(sh.get("V_max_kN", 0.0) or 0.0) > float(sh.get("Qu_capacity_kN", 1e9) or 1e9) + 0.1:
                reasons.append(f"Không đạt chịu cắt (V = {sh.get('V_max_kN', 0)} > Qu = {sh.get('Qu_capacity_kN', 0)} kN) hoặc vượt ứng suất nén nghiêng.")
                need_wider_b = True
            if not bool(tor.get("ok", True)):
                reasons.append(f"Không đạt chịu xoắn dầm biên ban công (T = {tor.get('T_max_kNm', 0)} kNm > giới hạn bê tông).")
                need_wider_b = True

        if sls_fail:
            if not bool(sls.get("defl_ok", True)):
                reasons.append(
                    f"Vượt độ võng dài hạn TTGH2 (f = {sls['f_long_mm']:.2f} mm > [f] = L/250 = {sls['f_allow_mm']:.2f} mm — Phụ lục G TCVN 2737:2023)."
                )
            if not bool(sls.get("crack_ok", True)):
                reasons.append(
                    f"Vượt bề rộng khe nứt TTGH2 (a_crc,dh = {sls['a_crc_long_max_mm']:.3f} mm [≤0.30]; "
                    f"a_crc,nh = {sls['a_crc_short_max_mm']:.3f} mm [≤0.40] — TCVN 5574:2018)."
                )

        if not reasons:
            reasons.append("Tiết diện dầm không đủ khả năng chịu lực hoặc biến dạng theo TCVN 5574:2018.")

        defl_severe = (
            (not bool(sls.get("defl_ok", True)))
            and float(sls.get("f_long_mm", 0.0)) > 1.25 * max(float(sls.get("f_allow_mm", 1.0)), 1.0)
        )
        if sls_fail and (not uls_fail) and (not defl_severe):
            rec_h = min(800, cur_h + 50)
        else:
            rec_h = min(800, cur_h + 100 if cur_h <= 450 else cur_h + 50)
        rec_b = min(350, max(cur_b, 250 if (need_wider_b and cur_b < 250) else cur_b))
        opts, rec_lbl = _build_section_options(cur_b, cur_h, _BEAM_B_CANDIDATES, _BEAM_H_CANDIDATES, rec_b, rec_h)
        if sls_fail and not uls_fail:
            solution = (
                f"Tăng chiều cao dầm lên {rec_lbl} để tăng độ cứng uốn dài hạn D_eff, kéo độ võng f ≤ L/250 và bề rộng khe nứt a_crc về ngưỡng an toàn."
            )
        else:
            solution = (
                f"Tăng tiết diện dầm lên {rec_lbl} để tăng cánh tay đòn h₀, hạ αm, tăng sức kháng cắt/xoắn và khống chế võng – nứt TTGH2."
            )

        bid = str(r.get("beam_id", ""))
        st_name = str(r.get("story_name", ""))
        failed.append(
            {
                "uid": f"BEAM|{bid}",
                "kind": "beam",
                "group": f"➖ {r.get('beam_type', 'Dầm')}",
                "element_id": bid,
                "story_name": st_name,
                "current_size": f"{cur_b}×{cur_h} mm",
                "recommended_size": rec_lbl,
                "options": opts,
                "reason": " ".join(reasons),
                "solution": solution,
                "meta": {"beam_id": bid, "story_name": st_name, "cur_b": cur_b, "cur_h": cur_h},
            }
        )

    # 3. HỆ CỘT (KIỂM TRA CẢ KẾT LUẬN ĐƠN PHƯƠNG & NÉN LỆCH TÂM XIÊN 2 PHƯƠNG)
    for r in (results.column_results or []):
        bx = check_column_biaxial_tcvn5574(r, info.materials.concrete_grade, info.materials.main_rebar_grade)
        stat_fail = _is_fail_status(r.get("overall_status"))
        biax_fail = not bool(bx.get("ok", True))
        if not (stat_fail or biax_fail):
            continue

        cur_b = int(r.get("b_mm", 200) or 200)
        cur_h = int(r.get("h_mm", 300) or 300)
        nu_v = float(bx.get("nu_axial", 0.0) or 0.0)
        dc_v = float(bx.get("dc_bresler", 0.0) or 0.0)
        mu_p = float(r.get("mu_total_pct", 0.0) or 0.0)

        reasons = []
        if nu_v > 0.65:
            reasons.append(f"Hệ số nén quy đổi cao (ν = {nu_v:.2f} > 0.65 — nguy cơ nén giòn bê tông).")
        if biax_fail:
            reasons.append(f"Không đạt nén lệch tâm xiên 2 phương (D/C xiên = {dc_v:.2f} > 1.00; rx={bx['rx']:.2f}, ry={bx['ry']:.2f}).")
        if mu_p > 5.0 or (stat_fail and not reasons):
            reasons.append(f"Hàm lượng thép dọc vượt ngưỡng cấu tạo (μ = {mu_p:.2f}%) hoặc độ mảnh lớn (λ = {r.get('slenderness_lambda', 0)}).")

        # Tìm trực tiếp tiết diện cột nhỏ nhất đạt đồng thời ν <= 0.65 và D/C xiên <= 0.90 (dự phòng 12% hút mô-men FEM) ở μ <= 3.0%
        from core.design.column_design import get_rebar_area_mm2

        bump_b = (float(bx.get("ry", 0.0)) >= float(bx.get("rx", 0.0)) * 0.85) or (cur_b <= 200 and nu_v > 0.65)
        rec_b = min(400, (250 if cur_b <= 220 else cur_b + 50) if bump_b else cur_b)
        rec_h = min(600, max(rec_b, cur_h + 50 if cur_h < 500 else cur_h + 100))

        cand_secs = [
            (cb, ch)
            for cb in _COL_B_CANDIDATES
            for ch in _COL_H_CANDIDATES
            if ch >= cb and cb >= cur_b and ch >= cur_h and (cb > cur_b or ch > cur_h)
        ]
        cand_secs.sort(key=lambda p: (p[0] * p[1], p[0], p[1]))
        for cb, ch in cand_secs:
            v_cnts = [4, 6] if max(cb, ch) <= 350 else [4, 6, 8]
            # Lấy bố trí thép mục tiêu <= 3.0% để kiểm chứng khả năng đạt thoáng trong 1 lượt
            feas_bars = [
                (get_rebar_area_mm2(db, nb), nb, db)
                for nb in v_cnts
                for db in (14, 16, 18, 20, 22, 25)
                if (get_rebar_area_mm2(db, nb) / (cb * ch)) * 100.0 <= 3.0
            ]
            if not feas_bars:
                continue
            _, nb_t, db_t = max(feas_bars, key=lambda x: x[0])
            tr_rec = dict(r)
            tr_rec["b_mm"] = cb
            tr_rec["h_mm"] = ch
            tr_rec["rebar_count"] = nb_t
            tr_rec["rebar_diam_mm"] = db_t
            tr_rec["governing_dir"] = "Xiên 2P (X+Y)"
            tr_rec["Mx_max_kNm"] = float(r.get("Mx_max_kNm", r.get("M_design_kNm", 0.0)) or 0.0) * 1.12
            tr_rec["My_max_kNm"] = float(r.get("My_max_kNm", 0.0) or 0.0) * 1.12
            bx_t = check_column_biaxial_tcvn5574(tr_rec, info.materials.concrete_grade, info.materials.main_rebar_grade)
            if bool(bx_t.get("ok", False)) and float(bx_t.get("dc_bresler", 9.9)) <= 0.92 and float(bx_t.get("nu_axial", 9.9)) <= 0.65:
                rec_b, rec_h = cb, ch
                break

        opts, rec_lbl = _build_section_options(cur_b, cur_h, _COL_B_CANDIDATES, _COL_H_CANDIDATES, rec_b, rec_h)
        solution = f"Tăng tiết diện cột lên {rec_lbl} (cân nhắc giữ đồng bộ cột các tầng bên dưới) để giảm ν, giảm độ mảnh và hạ D/C ≤ 1.0."

        cid = str(r.get("col_id", ""))
        st_name = str(r.get("story_name", ""))
        ax_lbl = str(r.get("axis_label", "") or "")
        failed.append(
            {
                "uid": f"COL|{cid}",
                "kind": "column",
                "group": "▮ Cột khung",
                "element_id": cid,
                "story_name": st_name,
                "current_size": f"{cur_b}×{cur_h} mm",
                "recommended_size": rec_lbl,
                "options": opts,
                "reason": " ".join(reasons),
                "solution": solution,
                "meta": {"col_id": cid, "story_name": st_name, "axis_label": ax_lbl, "cur_b": cur_b, "cur_h": cur_h},
            }
        )

    # 4. NỀN MÓNG (ĐƠN / BĂNG / CỌC ÉP)
    for r in (results.foundation_results or []):
        if not _is_fail_status(r.get("overall_status")):
            continue
        fid = str(r.get("foundation_id", "M1"))
        ftype = str(r.get("foundation_type", info.soil.foundation_type))
        cur_H_mm = int(round(float(r.get("H_m", 0.6) or 0.6) * 1000))
        cur_L = float(r.get("L_m", 1.5) or 1.5)
        cur_B = float(r.get("B_m", 1.5) or 1.5)
        punch_f = float(r.get("punch_force_kN", 0.0) or 0.0)
        punch_c = float(r.get("punch_capacity_kN", 1e9) or 1e9)
        punch_fail = punch_f > punch_c + 0.1

        reasons = []
        if punch_fail:
            reasons.append(f"Không đạt chọc thủng (F = {punch_f:.1f} > F_ct = {punch_c:.1f} kN).")

        if ftype == "Móng cọc ép":
            p_max = float(r.get("P_max_pile_kN", 0.0) or 0.0)
            p_all = float(r.get("P_allow_pile_kN", 1e9) or 1e9)
            cur_sec = int(info.soil.pile_section_mm or 250)
            cur_lp = float(getattr(info.soil, "pile_length_m", 12.0) or 12.0)
            if p_max > p_all + 0.1:
                reasons.append(f"Tải đầu cọc vượt sức chịu tải thiết kế (P_max = {p_max:.1f} > P_tk = {p_all:.1f} kN).")
            if not reasons:
                reasons.append("Đài cọc vượt giới hạn chịu lực hoặc kích thước cấu tạo.")

            next_sec = 250 if cur_sec < 250 else 300
            next_lp = min(35.0, cur_lp + 3.0)
            cur_np = max(1, int(r.get("pile_count", 2) or 2))
            opt_np = f"Tăng số cọc lên {min(10, cur_np + 1)} cọc (H={cur_H_mm}mm)"
            opt_lp = f"Tăng dài cọc Lp={next_lp:.0f}m (cọc {cur_sec}×{cur_sec})"
            opt_sec = f"Nâng tiết diện cọc {next_sec}×{next_sec}mm, Lp={next_lp:.0f}m"
            opt_cap_h = f"Tăng chiều cao đài H={cur_H_mm + 200}mm"
            opts = [opt_np, opt_lp, opt_sec, opt_cap_h, _KEEP_LABEL]
            rec_lbl = opt_cap_h if (punch_fail and p_max <= p_all) else opt_np
            solution = f"Khuyến nghị {rec_lbl} để tăng sức chịu tải cọc/đài theo TCVN 10304:2025."
            cur_size = f"{cur_np} cọc {cur_sec} • H={cur_H_mm}mm"
        else:
            p_base = float(r.get("p_base_std_kPa", 0.0) or 0.0)
            r_all = float(r.get("R0_allow_kPa", 1e9) or 1e9)
            cur_df = float(info.soil.foundation_depth_m or 1.5)
            if p_base > r_all + 0.1:
                reasons.append(f"Áp lực đáy móng vượt cường độ đất nền (p = {p_base:.1f} > R = {r_all:.1f} kPa).")
            if not reasons:
                reasons.append("Móng nông vượt giới hạn kích thước tối đa hoặc chịu uốn/chọc thủng.")

            opt_df = f"Tăng sâu chôn móng Df={min(3.5, round(cur_df + 0.4, 1)):.1f}m"
            opt_strip = "Chuyển giải pháp -> Móng băng"
            opt_pile = "Chuyển giải pháp -> Móng cọc ép"
            opts = ([opt_strip, opt_pile, opt_df] if ftype == "Móng đơn" else [opt_pile, opt_df]) + [_KEEP_LABEL]
            rec_lbl = opt_strip if (ftype == "Móng đơn" and p_base <= 1.5 * r_all) else opt_pile
            solution = f"Đất nền yếu so với tải trọng chân cột — khuyến nghị {rec_lbl} để đảm bảo ổn định nền móng."
            cur_size = f"{cur_L:.2f}×{cur_B:.2f}×{cur_H_mm}mm (Df={cur_df:.1f}m)"

        failed.append(
            {
                "uid": f"FND|{fid}",
                "kind": "foundation",
                "group": f"⚓ {ftype}",
                "element_id": f"{fid} ({r.get('axis_id', '')})",
                "story_name": "Phần Móng",
                "current_size": cur_size,
                "recommended_size": rec_lbl,
                "options": opts,
                "reason": " ".join(reasons),
                "solution": solution,
                "meta": {"foundation_id": fid, "foundation_type": ftype, "cur_H_mm": cur_H_mm, "cur_pile_count": int(r.get("pile_count", 2) or 2)},
            }
        )

    # 5. CẦU THANG BỘ
    for r in (results.stair_results or []):
        if not _is_fail_status(r.get("overall_status")):
            continue
        cur_w = int(info.stairwell.waist_mm or r.get("waist_thickness_mm", 120) or 120)
        cur_dcn = int(info.stairwell.landing_beam_h_mm or r.get("landing_beam_h_mm", 300) or 300)
        rec_w = min(200, cur_w + 20)
        rec_dcn = min(500, cur_dcn + 50)
        opts = [
            f"Bản {rec_w}mm | DCN 200×{cur_dcn}",
            f"Bản {rec_w}mm | DCN 200×{rec_dcn}",
            f"Bản {min(200, cur_w + 30)}mm | DCN 200×{rec_dcn}",
            _KEEP_LABEL,
        ]
        rec_lbl = opts[1]
        failed.append(
            {
                "uid": "STAIR|THANG-1",
                "kind": "stair",
                "group": "🪜 Cầu thang",
                "element_id": str(r.get("stair_id", "THANG-1")),
                "story_name": str(r.get("story_name", "Toàn thang")),
                "current_size": f"Bản {cur_w}mm | DCN 200×{cur_dcn}",
                "recommended_size": rec_lbl,
                "options": opts,
                "reason": (
                    f"Võng bản thang f = {r.get('est_deflection_mm', 0)} / [f] = {r.get('allow_deflection_mm', 0)} mm "
                    f"hoặc bản thang / dầm chiếu nghỉ không đạt chịu lực."
                ),
                "solution": f"Tăng chiều dày bản thang lên {rec_w} mm và chiều cao DCN lên {rec_dcn} mm.",
                "meta": {"cur_w": cur_w, "cur_dcn": cur_dcn},
            }
        )

    return failed


def apply_failed_size_upgrades(
    info: ProjectInfo,
    failed_items: List[Dict[str, Any]],
    selected_map: Dict[str, str],
) -> List[str]:
    """
    Điền trực tiếp các kích thước người dùng đã chọn vào Thông số đầu vào Bước 1 (ProjectInfo).
    Trả về danh sách mô tả các thay đổi đã áp dụng.
    """
    applied_logs: List[str] = []
    if any(not st.beams for st in info.stories):
        info.ensure_story_layouts()

    # Ánh xạ panel_id -> bay_key của Bước 1 để cập nhật chính xác từng ô sàn
    slab_bay_lookup: Dict[Tuple[str, str], Tuple[int, str]] = {}
    for s_idx, story in enumerate(info.stories):
        main_cnt, roof_cnt = 0, 0
        for ix in range(len(info.grid.x_spans_m)):
            for iy in range(len(info.grid.y_spans_m)):
                mode = info.get_bay_mode(story, ix, iy)
                sw_full_here = (
                    info.is_stairwell_on_story(s_idx)
                    and bool(info.stairwell.full_bay)
                    and info.stairwell.bay_ix == ix
                    and info.stairwell.bay_iy == iy
                )
                if mode in ("Trống", "Cầu thang") or sw_full_here:
                    continue
                if mode == "Sân thượng":
                    roof_cnt += 1
                    base_pid = f"ST{roof_cnt}"
                else:
                    main_cnt += 1
                    base_pid = f"S{main_cnt}"
                slab_bay_lookup[(story.name, base_pid)] = (s_idx, f"{ix}-{iy}")
        if story.front_cantilever_m > 0:
            slab_bay_lookup[(story.name, "BC-Truoc")] = (s_idx, "BC-FRONT")
        if story.rear_cantilever_m > 0:
            slab_bay_lookup[(story.name, "BC-Sau")] = (s_idx, "BC-REAR")
        if float(getattr(story, "left_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Trai")] = (s_idx, "BC-LEFT")
            slab_bay_lookup[(story.name, "BC-Trái")] = (s_idx, "BC-LEFT")
        if float(getattr(story, "right_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Phai")] = (s_idx, "BC-RIGHT")
            slab_bay_lookup[(story.name, "BC-Phải")] = (s_idx, "BC-RIGHT")
        if float(getattr(story, "left_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Trai")] = (s_idx, "BC-LEFT")
            slab_bay_lookup[(story.name, "BC-Trái")] = (s_idx, "BC-LEFT")
        if float(getattr(story, "right_cantilever_m", 0.0) or 0.0) > 0:
            slab_bay_lookup[(story.name, "BC-Phai")] = (s_idx, "BC-RIGHT")
            slab_bay_lookup[(story.name, "BC-Phải")] = (s_idx, "BC-RIGHT")

    for item in failed_items:
        uid = item["uid"]
        choice = str(selected_map.get(uid, _KEEP_LABEL) or _KEEP_LABEL).strip()
        if not choice or choice == _KEEP_LABEL:
            continue

        kind = item["kind"]
        meta = item["meta"]

        if kind == "slab":
            m = re.search(r"(\d+)", choice)
            if not m:
                continue
            new_h = int(m.group(1))
            st_name = meta["story_name"]
            pid = meta["panel_id"]
            base_pid = re.sub(r"-\d+$", "", pid)
            pid_up = pid.upper()
            if "TRUOC" in pid_up or "TRƯỚC" in pid_up or "FRONT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-FRONT")
            elif "SAU" in pid_up or "REAR" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-REAR")
            elif "TRAI" in pid_up or "TRÁI" in pid_up or "LEFT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-LEFT")
            elif "PHAI" in pid_up or "PHẢI" in pid_up or "RIGHT" in pid_up:
                mapped = (_resolve_story_index(info, st_name), "BC-RIGHT")
            else:
                mapped = slab_bay_lookup.get((st_name, pid)) or slab_bay_lookup.get((st_name, base_pid))
            if mapped is not None:
                s_idx, b_key = mapped
                _set_bay_thickness_on_story(info, s_idx, b_key, new_h)
            else:
                info.preliminary.slab_h_mm = max(int(info.preliminary.slab_h_mm), new_h)
            applied_logs.append(f"Sàn {item['element_id']} ({st_name}): {item['current_size']} → {choice}")

        elif kind == "beam":
            m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", choice)
            if not m:
                continue
            new_b, new_h = int(m.group(1)), int(m.group(2))
            bid = meta["beam_id"]
            updated_bm = False
            for s_idx, story in enumerate(info.stories):
                for bm in story.beams:
                    if bm.active and make_beam_full_id(bm.label, s_idx) == bid:
                        bm.b_mm = new_b
                        bm.h_mm = new_h
                        updated_bm = True
                        break
                if updated_bm:
                    break
            if updated_bm:
                applied_logs.append(f"Dầm {bid}: {item['current_size']} → {choice}")

        elif kind == "column":
            m = re.search(r"(\d+)\s*[×xX]\s*(\d+)", choice)
            if not m:
                continue
            new_b, new_h = int(m.group(1)), int(m.group(2))
            cid = meta["col_id"]
            st_idx = _resolve_story_index(info, meta["story_name"])
            ax_lbl = str(meta.get("axis_label") or "").strip()
            if st_idx >= 0:
                story = info.stories[st_idx]
                if not ax_lbl:
                    for xl in info.grid.x_labels:
                        for yl in info.grid.y_labels:
                            if make_column_full_id(xl, yl, st_idx) == cid:
                                ax_lbl = make_column_axis_id(xl, yl)
                                break
                        if ax_lbl:
                            break
                if ax_lbl:
                    story.column_sections[ax_lbl] = (new_b, new_h)
                    # Đảm bảo nguyên tắc cấu tạo: cột các tầng dưới trên cùng trục >= cột tầng trên
                    for low_idx in range(st_idx):
                        low_st = info.stories[low_idx]
                        lb, lh = info.get_column_section_mm(low_st, ax_lbl)
                        if lb < new_b or lh < new_h:
                            low_st.column_sections[ax_lbl] = (max(lb, new_b), max(lh, new_h))
                    applied_logs.append(f"Cột {cid}: {item['current_size']} → {choice}")

        elif kind == "foundation":
            fid = meta["foundation_id"]
            if "Móng băng" in choice:
                info.soil.foundation_type = "Móng băng"
                applied_logs.append(f"Móng {fid}: Chuyển giải pháp sang Móng băng")
            elif "Móng cọc ép" in choice:
                info.soil.foundation_type = "Móng cọc ép"
                applied_logs.append(f"Móng {fid}: Chuyển giải pháp sang Móng cọc ép")
            elif "Df=" in choice:
                m_df = re.search(r"Df\s*=\s*([0-9.]+)", choice)
                if m_df:
                    info.soil.foundation_depth_m = float(m_df.group(1))
                    if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report" and info.soil.soil_layers:
                        bear = calc_bearing_from_geotech(info.soil.soil_layers, info.soil.foundation_depth_m)
                        info.soil.soil_bearing_R0_kPa = float(bear["R_kPa"])
                    applied_logs.append(f"Móng {fid}: Chiều sâu chôn móng Df → {info.soil.foundation_depth_m:.1f} m")
            elif "Lp=" in choice:
                m_sec = re.search(r"(\d+)\s*[×xX]\s*\d+", choice)
                m_lp = re.search(r"Lp\s*=\s*([0-9.]+)", choice)
                if m_sec:
                    info.soil.pile_section_mm = int(m_sec.group(1))
                if m_lp:
                    info.soil.pile_length_m = float(m_lp.group(1))
                if getattr(info.soil, "soil_input_mode", "quick_tcvn") == "geotech_report" and info.soil.soil_layers:
                    p_res = calc_pile_capacity_spt(
                        info.soil.soil_layers,
                        df_m=info.soil.foundation_depth_m,
                        pile_len_m=info.soil.pile_length_m,
                        pile_sec_mm=info.soil.pile_section_mm,
                        safety_factor=float(getattr(info.soil, "pile_safety_factor", 2.5)),
                        importance_class=info.importance_class,
                    )
                    info.soil.pile_capacity_kN = float(p_res["P_design_kN"])
                else:
                    # Quy đổi sức chịu tải ước tính tăng theo tiết diện / chiều dài cọc khi chọn nhanh
                    scale_p = (info.soil.pile_section_mm / 250.0) ** 1.4
                    new_ptk = round(max(float(info.soil.pile_capacity_kN) + 75.0, 350.0 * scale_p) / 25.0) * 25.0
                    info.soil.pile_capacity_kN = min(1200.0, float(new_ptk))
                    info.soil.quick_pile_capacity_kN = float(info.soil.pile_capacity_kN)
                applied_logs.append(
                    f"Móng cọc {fid}: Cọc {info.soil.pile_section_mm}×{info.soil.pile_section_mm}, "
                    f"Lp = {info.soil.pile_length_m:.0f} m (P_tk = {info.soil.pile_capacity_kN:.0f} kN)"
                )
            elif "số cọc lên" in choice:
                m_np = re.search(r"lên\s*(\d+)\s*cọc", choice)
                if m_np:
                    new_np = int(m_np.group(1))
                    prev = info.foundation_prelim_dims.get(fid)
                    cur_h_c = int(prev[1]) if (prev and len(prev) >= 2) else int(meta.get("cur_H_mm", 700))
                    info.foundation_prelim_dims[fid] = (new_np, cur_h_c)
                    applied_logs.append(f"Móng {fid}: Số cọc đài → {new_np} cọc (H = {cur_h_c} mm)")
            elif "H=" in choice:
                m_h = re.search(r"H\s*=\s*(\d+)", choice)
                if m_h:
                    new_h_cap = int(m_h.group(1))
                    prev = info.foundation_prelim_dims.get(fid)
                    prev_b = int(prev[0]) if (prev and len(prev) >= 2) else int(meta.get("cur_pile_count", 3))
                    info.foundation_prelim_dims[fid] = (prev_b, new_h_cap)
                    applied_logs.append(f"Móng {fid}: Chiều cao đài sơ bộ → H = {new_h_cap} mm")

        elif kind == "stair":
            m_w = re.search(r"Bản\s*(\d+)", choice)
            m_dcn = re.search(r"200[×xX](\d+)", choice)
            if m_w:
                info.stairwell.waist_mm = int(m_w.group(1))
            if m_dcn:
                info.stairwell.landing_beam_h_mm = int(m_dcn.group(1))
            applied_logs.append(f"Cầu thang: Bản {info.stairwell.waist_mm} mm | DCN 200×{info.stairwell.landing_beam_h_mm} mm")

    return applied_logs


STALE_RECALC_SENTINEL = "__STALE_NEED_RECALC__"


def invalidate_all_design_runs_for_recalc(session_state: Any, clear_p1_widgets: bool = True) -> None:
    """
    Đánh dấu toàn bộ dây chuyền Bước 2 (Tải trọng) → Bước 6 (Xuất hồ sơ) cần tính lại:
    - Xóa toàn bộ cache tải trọng & truyền tải Bước 2 và gỡ Bước 2 khỏi _visited_steps.
    - Gán sentinel STALE cho chữ ký Bước 3, 4, 5 để mọi nút chạy chuyển về MÀU ĐỎ và Bước 6 khóa xuất nháp cũ.
    """
    from ui.components.sidebar import STEPS

    # 1. Xóa cache Bước 1 (sơ bộ), Bước 2 (truyền tải / tải trọng), Bước 3 & Bước 6 (xuất hồ sơ)
    for k in (
        "_lt_cache_key",
        "_lt_cache_report",
        "_prelim_cache_key",
        "_prelim_cache_report",
        "_p6_export_cache_sig",
        "_p6_export_cache_bundle",
        "_p6_dl_done",
        "_p3_eq_cache_id",
        "boq_bbs_sync_info",
    ):
        session_state.pop(k, None)

    # Gỡ Bước 2 (Tải trọng) & Bước 5-6 khỏi danh sách đã hoàn tất để người dùng soát lại tải trọng mới
    visited = session_state.get("_visited_steps")
    if isinstance(visited, set):
        for st_idx in (1, 2, 3, 4, 5):
            if st_idx < len(STEPS):
                visited.discard(STEPS[st_idx])

    # 2. Đặt sentinel STALE cho chữ ký Bước 3, 4, 5 (không để None để p6_export nhận diện chuẩn)
    for sig_k in (
        "_p3_solved_sig",
        "p4_slab_sync_sig",
        "p4_beam_sync_sig",
        "p4_col_sync_sig",
        "p4_fnd_sync_sig",
        "boq_sync_sig",
    ):
        session_state[sig_k] = STALE_RECALC_SENTINEL

    # 3. Xóa cache khóa widget Tab 1 / Tab 2 nếu cần nạp giá trị mới từ info
    for k in list(session_state.keys()):
        if not isinstance(k, str):
            continue
        if k.startswith("_lt_cache") or k.startswith("_p2_cache") or k.startswith("p2_sync_sig"):
            session_state.pop(k, None)
        elif clear_p1_widgets and (
            k.startswith("soil_ftype_")
            or k.startswith("soil_df_")
            or k.startswith("pile_sec_")
            or k.startswith("pile_len_q_")
            or k.startswith("geo_pile_len_")
            or k.startswith("pile_cap_q_")
            or k.startswith("slab_input_editor_")
        ):
            session_state.pop(k, None)


def sync_upgrades_to_step1_draft(
    info: ProjectInfo,
    session_state: Any,
    failed_items: List[Dict[str, Any]],
    selected_map: Dict[str, str],
    foundation_type_changed: bool = False,
) -> Dict[str, Tuple[int, int]]:
    """
    Điền trực tiếp toàn bộ kích thước vừa nâng cấp từ Bước 4 vào bản nháp `prelim_draft_selections`
    của Tab Thông số đầu vào (Bước 1), giữ nguyên `prelim_applied_snapshot` cũ để nút
    '🔴 Có N thay đổi chưa lưu — Nhấn để Xác nhận Áp dụng lại' tự bật màu đỏ chờ người dùng xác nhận.
    """
    k_ecc = float(session_state.get("prelim_k_ecc", 1.25))
    layers = session_state.get("slab_layers", get_default_finishing_layers())

    # Bảo toàn snapshot cũ (trước khi nâng cấp) để nút Áp dụng ở Bước 1 báo đỏ đúng số cấu kiện thay đổi
    old_draft = dict(session_state.get("prelim_draft_selections") or {})
    if session_state.get("prelim_applied_snapshot") is None and old_draft:
        session_state["prelim_applied_snapshot"] = {
            k: (int(v[0]), int(v[1])) for k, v in old_draft.items()
        }

    # Tính lại bảng chi tiết sơ bộ theo info vừa nâng cấp để lấy đúng el.cur_b_mm, el.cur_h_mm mới nhất
    prelim_rep = calc_preliminary_sizing(info, finishing_layers=layers, k_col_eccentricity=k_ecc)
    new_draft: Dict[str, Tuple[int, int]] = {}
    for el in prelim_rep.detailed_elements:
        if foundation_type_changed and el.category == "Móng":
            new_draft[el.uid] = (int(el.rec_b_mm), int(el.rec_h_mm))
        else:
            new_draft[el.uid] = (int(el.cur_b_mm), int(el.cur_h_mm))

    session_state["prelim_draft_selections"] = new_draft
    session_state["prelim_custom_applied"] = True
    session_state["last_prelim_k_ecc"] = k_ecc
    session_state["prelim_reset_rev"] = int(session_state.get("prelim_reset_rev", 0)) + 1
    session_state["layout_rev"] = int(session_state.get("layout_rev", 0)) + 1
    session_state["p1_sw_sync_rev"] = int(session_state.get("p1_sw_sync_rev", 0)) + 1

    # Nếu chỉ đổi thông số cầu thang hoặc chiều sâu/chiều dài cọc (không làm khác draft) -> buộc nút Áp dụng bật đỏ
    if session_state.get("prelim_applied_snapshot") == new_draft:
        session_state["prelim_applied_snapshot"] = None

    # Xác định sub-tab SỚM NHẤT bị thay đổi ở Bước 1 để người dùng xác nhận tuần tự không bỏ sót
    picked_items = [
        it for it in failed_items
        if str(selected_map.get(it["uid"], _KEEP_LABEL) or _KEEP_LABEL).strip() not in ("", _KEEP_LABEL)
    ]
    _kind_to_sub = {
        "column": "col",
        "col": "col",
        "beam": "beam",
        "slab": "slab",
        "stair": "stair",
        "foundation": "substructure",
        "substructure": "substructure",
    }
    _sub_order = ["col", "beam", "slab", "stair", "substructure", "overview_3d"]
    _picked_subs = [_kind_to_sub[it["kind"]] for it in picked_items if it.get("kind") in _kind_to_sub]
    if _picked_subs:
        _earliest_sub = min(_picked_subs, key=lambda s: _sub_order.index(s))
        session_state["_p1_force_input_subtab"] = _earliest_sub

    for it in picked_items:
        st_idx = _resolve_story_index(info, str(it.get("story_name", "")))
        if st_idx >= 0:
            session_state["_p1_force_story_idx"] = st_idx
            break

    return new_draft


def redirect_to_step1_input_tab(
    session_state: Any,
    target_subtab: Optional[str] = None,
    alerts: Optional[List[Dict[str, str]]] = None,
) -> None:
    """
    Chuyển hướng ứng dụng về Bước 1 -> Tab Thông số đầu vào -> đúng sub-tab đầu tiên vừa tăng tiết diện:
    - Hủy xác nhận từ đúng sub-tab bị sửa trở đi (col -> overview_3d), toàn bộ sub-tab Bước 2 (step2_slab..step2_wind)
      và các bước chính Bước 2 -> Bước 6 để buộc xác nhận tuần tự và tính toán lại toàn bộ tải trọng & nội lực.
    """
    from ui.components.sidebar import STEPS
    import core.workflow_state as _wf_mod

    _alias = {
        "column": "col",
        "col": "col",
        "beam": "beam",
        "slab": "slab",
        "stair": "stair",
        "foundation": "substructure",
        "substructure": "substructure",
        "all": "overview_3d",
        "overview_3d": "overview_3d",
    }
    raw_sub = target_subtab or session_state.get("_p1_force_input_subtab") or "col"
    sub_id = _alias.get(str(raw_sub), "col")

    session_state["nav_step"] = STEPS[0]
    session_state["_p1_force_open_input_tab"] = True
    session_state["_p1_force_input_subtab"] = sub_id
    session_state["_need_scroll_top"] = True
    session_state["_scroll_top_nonce"] = int(session_state.get("_scroll_top_nonce", 0)) + 1

    wf = _wf_mod.get_workflow_state(session_state)
    wf["active_step"] = "step1"
    wf["active_p1_top_tab"] = "inputs"
    wf["active_p1_subtab"] = sub_id
    wf["active_p2_subtab"] = "slab"
    if alerts is not None:
        wf["design_feedback_alerts"] = alerts

    ordered_nodes = _wf_mod.ORDERED_NODES
    step2_sub_nodes = getattr(_wf_mod, "STEP2_SUBTAB_NODES", ("step2_slab", "step2_wall", "step2_wind", "step2"))
    reset_node = f"step1_{sub_id}" if f"step1_{sub_id}" in ordered_nodes else "step1_col"
    idx_reset = ordered_nodes.index(reset_node)
    for nid in ordered_nodes[idx_reset:]:
        wf["committed_hashes"].pop(nid, None)
        wf["dirty_flags"][nid] = False
    for p2_nid in step2_sub_nodes:
        wf["committed_hashes"].pop(p2_nid, None)
        wf["dirty_flags"][p2_nid] = False


def sync_upsize_plan_and_return_to_step1(
    info: ProjectInfo,
    session_state: Any,
    plan: Any,
    source_label: str = "Bước 4",
) -> None:
    """
    Hàm dùng chung cho mọi nút đề xuất tăng tiết diện (Bước 3 Drift, Bước 4 Dầm, Bước 4 Cột):
    1. Đồng bộ tiết diện mới vào prelim_draft_selections của Bước 1 (giữ snapshot cũ để báo Đỏ).
    2. Hủy toàn bộ cache & chữ ký Bước 2 -> Bước 6.
    3. Hủy xác nhận từ sub-tab sớm nhất vừa thay đổi ở Bước 1 trở đi + toàn bộ Bước 2 -> Bước 6.
    4. Tự động chuyển về Bước 1 (Thông số đầu vào) để người dùng xác nhận tuần tự qua từng bước.
    """
    k_ecc = float(session_state.get("prelim_k_ecc", 1.25))
    layers = session_state.get("slab_layers", get_default_finishing_layers())

    old_draft = dict(session_state.get("prelim_draft_selections") or {})
    if session_state.get("prelim_applied_snapshot") is None and old_draft:
        session_state["prelim_applied_snapshot"] = {
            k: (int(v[0]), int(v[1])) for k, v in old_draft.items()
        }

    prelim_rep = calc_preliminary_sizing(info, finishing_layers=layers, k_col_eccentricity=k_ecc)
    new_draft = {el.uid: (int(el.cur_b_mm), int(el.cur_h_mm)) for el in prelim_rep.detailed_elements}
    session_state["prelim_draft_selections"] = new_draft
    session_state["prelim_custom_applied"] = True
    session_state["last_prelim_k_ecc"] = k_ecc
    session_state["prelim_reset_rev"] = int(session_state.get("prelim_reset_rev", 0)) + 1
    session_state["layout_rev"] = int(session_state.get("layout_rev", 0)) + 1
    session_state["p1_sw_sync_rev"] = int(session_state.get("p1_sw_sync_rev", 0)) + 1
    if session_state.get("prelim_applied_snapshot") == new_draft:
        session_state["prelim_applied_snapshot"] = None

    changes = list(getattr(plan, "changes", None) or [])
    has_col = any("Cột" in str(getattr(c, "element_kind", "")) for c in changes)
    has_beam = any("Dầm" in str(getattr(c, "element_kind", "")) for c in changes)
    target_sub = "col" if has_col else ("beam" if has_beam else "overview_3d")

    for c in changes:
        st_idx = int(getattr(c, "story_index", -1))
        if st_idx >= 0:
            session_state["_p1_force_story_idx"] = st_idx
            break

    alerts = [
        {
            "element": f"{getattr(c, 'display_id', '')} ({getattr(c, 'story_name', '')})",
            "issue": str(getattr(c, "reason", "")) or f"Tăng tiết diện từ {source_label}",
            "suggestion": f"Đã cập nhật {getattr(c, 'old_b_mm', 0)}×{getattr(c, 'old_h_mm', 0)} → {getattr(c, 'new_b_mm', 0)}×{getattr(c, 'new_h_mm', 0)} mm",
        }
        for c in changes[:10]
    ]

    invalidate_all_design_runs_for_recalc(session_state, clear_p1_widgets=True)
    redirect_to_step1_input_tab(session_state, target_subtab=target_sub, alerts=alerts)

    summary_lines = [
        f"{getattr(c, 'display_id', '')}: {getattr(c, 'old_b_mm', 0)}×{getattr(c, 'old_h_mm', 0)} → {getattr(c, 'new_b_mm', 0)}×{getattr(c, 'new_h_mm', 0)} mm"
        for c in changes[:6]
    ]
    tail = f" (+{len(changes) - 6} cấu kiện khác)" if len(changes) > 6 else ""
    session_state["_workflow_flash_msg"] = (
        f"🔄 Đã cập nhật tăng tiết diện cho **{len(changes)} cấu kiện** từ **{source_label}** "
        f"({'; '.join(summary_lines)}{tail}). "
        f"Vui lòng xác nhận tuần tự từng tab ở **Bước 1 (Thông số đầu vào)** để tính toán lại đồng bộ **Tải trọng (Bước 2) → Nội lực (Bước 3) → Cốt thép (Bước 4)**."
    )


def render_step4_failure_advisor_panel(
    info: ProjectInfo,
    results: ProjectResults,
    failed_items: List[Dict[str, Any]],
    res_sig: str,
    ver: int,
) -> None:
    """Hiển thị bảng cấu kiện KHÔNG ĐẠT cho phép chọn kích thước mới + đọc nguyên nhân/giải pháp + 2 nút Áp dụng / Bỏ qua."""
    show_key = f"_p4_show_fail_panel_{ver}"
    dismiss_key = f"_p4_fail_dismissed_sig_{ver}"
    if not failed_items or not st.session_state.get(show_key, False):
        return

    with st.container(border=True):
        st.error(
            f"❌ **Cảnh báo ĐỎ: {len(failed_items)} Cấu kiện KHÔNG ĐẠT khả năng chịu tải / biến dạng (TCVN 5574:2018) — Đề xuất Nâng Kích Thước**"
        )
        st.caption(
            "Chọn kích thước nâng cấp phù hợp cho từng cấu kiện bên dưới (hoặc để *Giữ nguyên*), "
            "đọc nguyên nhân & giải pháp ở cột khuyến nghị, sau đó bấm **Áp dụng** để điền tự động về **Bước 1** "
            "hoặc bấm **Bỏ qua** để tiếp tục các bước tiếp theo."
        )

        # Bộ lọc nhanh theo nhóm nếu có nhiều hơn 1 nhóm cấu kiện lỗi
        groups = list(dict.fromkeys(it["group"] for it in failed_items))
        if len(groups) > 1:
            sel_groups = st.multiselect(
                "✍️ Lọc theo nhóm cấu kiện không đạt:",
                groups,
                default=groups,
                key=f"p4_fail_grp_flt_{ver}_{res_sig[:8]}", help="Chọn nhóm cấu kiện (Sàn, Dầm, Cột, Móng, Cầu thang) để tập trung xử lý các mục đang báo không đạt."
            )
            shown_items = [it for it in failed_items if it["group"] in sel_groups]
        else:
            shown_items = failed_items

        # Tiêu đề bảng
        h1, h2, h3, h4 = st.columns([1.15, 0.95, 1.35, 2.35], gap="small")
        h1.markdown("**🤖 Cấu kiện & Tầng**")
        h2.markdown("**🤖 Kích thước hiện tại**")
        h3.markdown("**✍️ Chọn kích thước nâng cấp**")
        h4.markdown("**💡 Khuyến nghị (Nguyên nhân & Giải pháp)**")
        st.divider()

        selected_map: Dict[str, str] = {}
        for idx, item in enumerate(shown_items):
            c1, c2, c3, c4 = st.columns([1.15, 0.95, 1.35, 2.35], gap="small")
            with c1:
                st.markdown(f"**{item['element_id']}**\n\n{item['group']} • {item['story_name']}")
            with c2:
                st.markdown(f"`{item['current_size']}`\n\n❌ **KHÔNG ĐẠT**")
            with c3:
                opts = item["options"]
                def_idx = opts.index(item["recommended_size"]) if item["recommended_size"] in opts else 0
                selected_map[item["uid"]] = st.selectbox(
                    f"Kích thước {item['element_id']}",
                    opts,
                    index=def_idx,
                    label_visibility="collapsed",
                    key=f"p4_fail_pick_{ver}_{res_sig[:8]}_{idx}", help="Chọn kích thước tiết diện nâng cấp cho cấu kiện không đạt (mặc định là phương án đạt chuẩn nhỏ nhất hệ thống đề xuất)."
                )
            with c4:
                st.markdown(
                    f"**Nguyên nhân:** {item['reason']}\n\n"
                    f"**Giải pháp:** {item['solution']}"
                )
            if idx < len(shown_items) - 1:
                st.markdown("<hr style='margin: 6px 0; opacity: 0.25;'>", unsafe_allow_html=True)

        st.divider()
        b_apply, b_skip = st.columns([1.3, 1.0], gap="medium")
        with b_apply:
            render_action_button_marker(False)
            if st.button(
                "🔴 Đồng ý tăng tiết diện & Quay về Bước 1 (Thông số đầu vào)",
                type="primary",
                width="stretch",
                key=f"p4_fail_apply_btn_{ver}_{res_sig[:8]}", help='Thực hiện thao tác: Đồng ý tăng tiết diện & Quay về Bước 1 (Thông số đầu vào).',
            ):
                old_ftype = str(info.soil.foundation_type)
                logs = apply_failed_size_upgrades(info, shown_items, selected_map)
                if logs:
                    ftype_changed = str(info.soil.foundation_type) != old_ftype
                    sync_upgrades_to_step1_draft(
                        info,
                        st.session_state,
                        shown_items,
                        selected_map,
                        foundation_type_changed=ftype_changed,
                    )
                    _alerts = [
                        {
                            "element": f"{it['element_id']} ({it['story_name']})",
                            "issue": it["reason"],
                            "suggestion": f"Đã nâng: {it['current_size']} → {selected_map.get(it['uid'], it['recommended_size'])}",
                        }
                        for it in shown_items
                        if str(selected_map.get(it["uid"], _KEEP_LABEL) or _KEEP_LABEL).strip() not in ("", _KEEP_LABEL)
                    ][:10]
                    invalidate_all_design_runs_for_recalc(st.session_state, clear_p1_widgets=True)
                    redirect_to_step1_input_tab(st.session_state, alerts=_alerts)
                    st.session_state[show_key] = False
                    st.session_state.pop(dismiss_key, None)
                    summary_txt = "; ".join(logs[:6]) + (f" (+{len(logs) - 6} cấu kiện khác)" if len(logs) > 6 else "")
                    st.session_state["_workflow_flash_msg"] = (
                        f"🔄 Đã điền kích thước nâng cấp cho **{len(logs)} cấu kiện** vào **Thông số đầu vào** ({summary_txt}). "
                        f"Vui lòng xác nhận tuần tự qua từng tab ở **Bước 1** để tính toán lại đồng bộ **Bước 2 (Tải trọng) → Bước 3 (Nội lực) → Bước 4 (Cốt thép)**."
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()
                else:
                    st.info("Chưa có kích thước nào được thay đổi (đang để 'Giữ nguyên').")
        with b_skip:
            if st.button(
                "⏭️ Bỏ qua cảnh báo & tiếp tục thiết kế",
                width="stretch",
                key=f"p4_fail_skip_btn_{ver}_{res_sig[:8]}", help='Thực hiện thao tác: Bỏ qua cảnh báo & tiếp tục thiết kế (kiểm tra lại thông số sau khi thay đổi).',
            ):
                st.session_state[show_key] = False
                st.session_state[dismiss_key] = res_sig
                st.rerun()
