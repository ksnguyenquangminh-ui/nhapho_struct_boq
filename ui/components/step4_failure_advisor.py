"""
Bộ phát hiện cấu kiện KHÔNG ĐẠT khả năng chịu tải ở Bước 4, đề xuất nâng kích thước kèm
nguyên nhân & giải pháp theo TCVN, và đồng bộ ngược kích thước mới về Thông số đầu vào Bước 1.
"""

import hashlib
import json
import math
import re
from typing import (
    Any,
    Dict,
    List,
    Tuple,
)


from core.design.advanced_tcvn_checks import check_beam_sls_tcvn5574, check_column_biaxial_tcvn5574
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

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


# Facade re-export giữ tương thích 100% đường dẫn import cũ
from ui.components.step4_failure_actions import (  # noqa: F401
    apply_failed_size_upgrades,
    STALE_RECALC_SENTINEL,
    invalidate_all_design_runs_for_recalc,
    sync_upgrades_to_step1_draft,
    redirect_to_step1_input_tab,
    sync_upsize_plan_and_return_to_step1,
    render_step4_failure_advisor_panel,
)
