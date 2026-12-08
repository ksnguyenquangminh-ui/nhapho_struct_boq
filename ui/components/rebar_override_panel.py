"""Giao diện cho phép người dùng tự chọn cốt thép, chạy bài toán kiểm tra lại TCVN 5574:2018 & khôi phục mặc định."""

import re
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

def _invalidate_downstream_after_rebar_edit() -> None:
    """Báo cho Tab 5 (BOQ/BBS) & Tab 6 (Xuất hồ sơ) cập nhật lại sau khi chỉnh tay cốt thép Bước 4."""
    st.session_state.pop("boq_sync_sig", None)
    st.session_state.pop("boq_bbs_sync_info", None)
    st.session_state.pop("_p6_dl_done", None)


from core.design.rebar_user_check import (
    SLAB_BAR_DIAMS,
    STANDARD_SPACINGS_MM,
    STIRRUP_DIAMS,
    apply_user_beam_override,
    apply_user_column_override,
    apply_user_foundation_override,
    apply_user_slab_override,
    apply_user_stair_override,
    is_user_overridden,
    parse_mesh_label,
    parse_stirrup_label,
    restore_auto_default,
)
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

_BEAM_DIAMS = [12, 14, 16, 18, 20, 22, 25]
_BEAM_ADD_DIAMS = [0, 12, 14, 16, 18, 20, 22, 25]
_COL_DIAMS = [12, 14, 16, 18, 20, 22, 25]
_COL_COUNTS = [4, 6, 8, 10, 12, 14, 16]
_FND_DIAMS = [10, 12, 14, 16, 18, 20]
_STIR_SPACINGS_SUP = [75, 100, 125, 150, 175, 200, 250]
_STIR_SPACINGS_MID = [100, 125, 150, 175, 200, 250, 300]


def _ensure_opt(options: List[int], val: int) -> List[int]:
    v = int(val)
    return sorted(set(options) | {v})


def _get_override_bucket(results: ProjectResults, category: str) -> Dict[str, Any]:
    if not isinstance(getattr(results, "rebar_overrides", None), dict):
        results.rebar_overrides = {}
    bucket = results.rebar_overrides.get(category)
    if not isinstance(bucket, dict):
        bucket = {}
        results.rebar_overrides[category] = bucket
    return bucket


def _render_check_report(record: Dict[str, Any]) -> None:
    """Hiển thị kết quả bài toán kiểm tra lại theo TCVN 5574:2018 ngay dưới khung chọn thép."""
    rep = record.get("user_check_report")
    if not isinstance(rep, dict):
        return
    if rep.get("passed"):
        st.success(f"✅ **KIỂM TRA LẠI ĐẠT (TCVN 5574:2018):** {rep.get('note', '')}")
    else:
        st.error(f"❌ **KIỂM TRA LẠI KHÔNG ĐẠT (TCVN 5574:2018):** {rep.get('note', '')} — Cần tăng đường kính / giảm bước thép.")
    checks = rep.get("checks") or []
    if checks:
        st.dataframe(pd.DataFrame(checks), width="stretch", hide_index=True)


def reapply_saved_overrides(info: ProjectInfo, results: ProjectResults, category: str) -> int:
    """Tự động áp dụng & kiểm tra lại các lựa chọn thép người dùng đã lưu sau khi chạy tính toán lại."""
    bucket = _get_override_bucket(results, category)
    if not bucket:
        return 0
    applied = 0

    if category == "slab":
        for r in results.slab_results:
            key = f"{r.get('story_name', '')}::{r.get('panel_id', '')}"
            cfg = bucket.get(key)
            if isinstance(cfg, dict):
                zones = {k: (int(v[0]), int(v[1])) for k, v in cfg.items() if isinstance(v, (list, tuple)) and len(v) == 2}
                if zones:
                    apply_user_slab_override(r, zones, info.materials.concrete_grade, info.materials.slab_rebar_grade)
                    applied += 1

    elif category == "beam":
        for r in results.beam_results:
            cfg = bucket.get(r.get("beam_id", ""))
            if isinstance(cfg, dict):
                apply_user_beam_override(
                    r,
                    tuple(cfg["top_left"]),
                    tuple(cfg["bot_mid"]),
                    tuple(cfg["top_right"]),
                    int(cfg["stirrup_d"]),
                    int(cfg["stirrup_s_sup"]),
                    int(cfg["stirrup_s_mid"]),
                    int(cfg.get("n_legs", 2)),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                    info.materials.stirrup_rebar_grade,
                )
                applied += 1

    elif category == "column":
        for r in results.column_results:
            cfg = bucket.get(r.get("col_id", ""))
            if isinstance(cfg, dict):
                apply_user_column_override(
                    r,
                    int(cfg["rebar_count"]),
                    int(cfg["rebar_diam_mm"]),
                    int(cfg["stirrup_d"]),
                    int(cfg["stirrup_s_sup"]),
                    int(cfg["stirrup_s_mid"]),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                )
                applied += 1

    elif category == "foundation":
        for r in results.foundation_results:
            cfg = bucket.get(r.get("foundation_id", ""))
            if isinstance(cfg, dict):
                apply_user_foundation_override(
                    r,
                    int(cfg["dx_mm"]),
                    int(cfg["sx_mm"]),
                    int(cfg["dy_mm"]),
                    int(cfg["sy_mm"]),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                    extra_beam_rebar=cfg.get("extra_beam_rebar"),
                )
                applied += 1

    elif category == "stair":
        if results.stair_results and isinstance(bucket.get("THANG-1"), dict):
            cfg = bucket["THANG-1"]
            apply_user_stair_override(
                results.stair_results[0],
                int(cfg["bot_d"]),
                int(cfg["bot_s"]),
                int(cfg["top_d"]),
                int(cfg["top_s"]),
                int(cfg["dist_d"]),
                int(cfg["dist_s"]),
                info.materials.concrete_grade,
                info.materials.slab_rebar_grade,
            )
            applied += 1

    return applied


# ==============================================================================
# 1. PANEL CHỌN THÉP BẢN SÀN
# ==============================================================================
def render_slab_override_panel(info: ProjectInfo, results: ProjectResults, sel_idx: int, ver: int) -> None:
    r = results.slab_results[sel_idx]
    slab_key = f"{r.get('story_name', '')}::{r.get('panel_id', '')}"
    uid = re.sub(r"[^a-zA-Z0-9_]", "_", slab_key)
    rev_k = f"ov_slab_rev_{ver}"
    rev = st.session_state.get(rev_k, 0)
    is_custom = is_user_overridden(r)

    with st.expander(
        f"✍️ Tự chọn cốt thép & Kiểm tra lại — {r['story_name']} / {r['panel_id']} "
        f"({'✍️ Đang dùng thép tự chọn' if is_custom else '🤖 Đang dùng mặc định hệ thống'})",
        expanded=is_custom,
    ):
        auto_bk = r.get("_auto_default") or r
        st.caption(
            f"🤖 **Mặc định hệ thống đề xuất:** Dưới L1 `{auto_bk['bot_short']['label']}` | "
            f"Dưới L2 `{auto_bk['bot_long']['label']}` | Mũ L1 `{auto_bk['top_short']['label']}` | "
            f"Mũ L2 `{auto_bk['top_long']['label']}`"
        )

        zone_defs = [
            ("bot_short", "Dưới L1 (ngắn)"),
            ("bot_long", "Dưới L2 (dài)"),
            ("top_short", "Mũ gối L1"),
            ("top_long", "Mũ gối L2"),
        ]
        cols = st.columns(4, gap="small")
        chosen_zones: Dict[str, Any] = {}
        for col, (zk, zlbl) in zip(cols, zone_defs):
            zd = r.get(zk, {})
            d0 = int(zd.get("diam_mm") or parse_mesh_label(zd.get("label", ""), 10, 150)[0])
            s0 = int(zd.get("spacing_mm") or parse_mesh_label(zd.get("label", ""), 10, 150)[1])
            d_opts = _ensure_opt(SLAB_BAR_DIAMS, d0)
            s_opts = _ensure_opt(STANDARD_SPACINGS_MM, s0)
            with col:
                st.markdown(f"**{zlbl}**")
                c_d, c_s = st.columns(2, gap="small")
                with c_d:
                    d_sel = st.selectbox("Ø", d_opts, index=d_opts.index(d0), format_func=lambda x: f"Ø{x}", key=f"ov_s_d_{uid}_{zk}_{ver}_{rev}", help="Đường kính thanh cốt thép (mm) theo TCVN 5574:2018 (bản sàn thường dùng Ø8–Ø12).")
                with c_s:
                    s_sel = st.selectbox("a (mm)", s_opts, index=s_opts.index(s0), key=f"ov_s_s_{uid}_{zk}_{ver}_{rev}", help="Khoảng cách rải thanh thép sàn (mm); TCVN 5574:2018 khuyến nghị 100–200 mm (không quá 1.5·h và 200 mm cho thép chịu lực).")
                chosen_zones[zk] = (int(d_sel), int(s_sel))

        b1, b2, b3 = st.columns([1.3, 1.4, 1.0], gap="small")
        with b1:
            if st.button("✅ Áp dụng & Kiểm tra lại ô sàn này", type="primary", width="stretch", key=f"ov_s_apply_{uid}_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng & Kiểm tra lại ô sàn này.'):
                apply_user_slab_override(r, chosen_zones, info.materials.concrete_grade, info.materials.slab_rebar_grade)
                bucket = _get_override_bucket(results, "slab")
                bucket[slab_key] = {k: [v[0], v[1]] for k, v in chosen_zones.items()}
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with b2:
            if st.button(f"📋 Áp dụng cho tất cả ô sàn {r['story_name']}", width="stretch", key=f"ov_s_story_{uid}_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.'):
                bucket = _get_override_bucket(results, "slab")
                for item in results.slab_results:
                    if item.get("story_name") == r.get("story_name"):
                        apply_user_slab_override(item, chosen_zones, info.materials.concrete_grade, info.materials.slab_rebar_grade)
                        ik = f"{item.get('story_name', '')}::{item.get('panel_id', '')}"
                        bucket[ik] = {k: [v[0], v[1]] for k, v in chosen_zones.items()}
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with b3:
            if st.button("🔄 Khôi phục mặc định", width="stretch", disabled=not is_custom, key=f"ov_s_reset_{uid}_{ver}", help='Thực hiện thao tác: Khôi phục mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                restore_auto_default(r)
                _get_override_bucket(results, "slab").pop(slab_key, None)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        _render_check_report(r)


# ==============================================================================
# 2. PANEL CHỌN THÉP DẦM
# ==============================================================================
def render_beam_override_panel(info: ProjectInfo, results: ProjectResults, sel_b: Dict[str, Any], ver: int) -> None:
    bid = str(sel_b.get("beam_id", "D"))
    uid = re.sub(r"[^a-zA-Z0-9_]", "_", bid)
    rev_k = f"ov_beam_rev_{ver}"
    rev = st.session_state.get(rev_k, 0)
    is_custom = is_user_overridden(sel_b)

    with st.expander(
        f"✍️ Tự chọn cốt thép & Kiểm tra lại — {bid} ({sel_b['b_mm']}×{sel_b['h_mm']} mm) "
        f"({'✍️ Đang dùng thép tự chọn' if is_custom else '🤖 Đang dùng mặc định hệ thống'})",
        expanded=is_custom,
    ):
        auto_bk = sel_b.get("_auto_default") or sel_b
        st.caption(
            f"🤖 **Mặc định hệ thống đề xuất:** Gối trái `{auto_bk['top_left']['rebar_label']}` | "
            f"Nhịp `{auto_bk['bot_mid']['rebar_label']}` | Gối phải `{auto_bk['top_right']['rebar_label']}` | "
            f"Đai `{auto_bk['shear']['label']}`"
        )

        flex_cols = st.columns(3, gap="small")
        chosen_flex: Dict[str, Any] = {}
        for col, (zk, zlbl) in zip(
            flex_cols,
            [("top_left", "Thép trên Gối trái"), ("bot_mid", "Thép dưới Giữa nhịp"), ("top_right", "Thép trên Gối phải")],
        ):
            zd = sel_b.get(zk, {})
            mc0 = max(2, int(zd.get("main_count", 2)))
            md0 = int(zd.get("main_diam_mm", 16))
            ac0 = max(0, int(zd.get("add_count", 0)))
            ad0 = int(zd.get("add_diam_mm", 0)) if ac0 > 0 else 0
            md_opts = _ensure_opt(_BEAM_DIAMS, md0)
            ad_opts = _ensure_opt(_BEAM_ADD_DIAMS, ad0)
            with col:
                with st.container(border=True):
                    st.markdown(f"**{zlbl}**")
                    r1a, r1b = st.columns(2, gap="small")
                    with r1a:
                        mc_sel = st.number_input("SL chạy suốt", 2, 6, mc0, 1, key=f"ov_b_mc_{uid}_{zk}_{ver}_{rev}", help="Số thanh thép dọc chạy suốt toàn nhịp dầm (tối thiểu 2 thanh neo qua gối theo TCVN 5574:2018 §10.3).")
                    with r1b:
                        md_sel = st.selectbox("Ø chạy suốt", md_opts, index=md_opts.index(md0), format_func=lambda x: f"Ø{x}", key=f"ov_b_md_{uid}_{zk}_{ver}_{rev}", help="Đường kính thép dọc chạy suốt dầm (mm); lưu ý cột biên mỏng 200 mm nên ưu tiên ≤ Ø16 để đảm bảo chiều dài neo.")
                    r2a, r2b = st.columns(2, gap="small")
                    with r2a:
                        ac_sel = st.number_input("SL tăng cường", 0, 4, ac0, 1, key=f"ov_b_ac_{uid}_{zk}_{ver}_{rev}", help="Số thanh thép tăng cường cục bộ tại gối (L/4) hoặc bụng nhịp (0.75L) bổ sung cùng thép chạy suốt.")
                    with r2b:
                        default_ad = ad0 if (ac_sel > 0 and ad0 > 0) else (md_sel if ac_sel > 0 else 0)
                        ad_opts2 = _ensure_opt(ad_opts, default_ad)
                        ad_sel = st.selectbox(
                            "Ø tăng cường",
                            ad_opts2,
                            index=ad_opts2.index(default_ad),
                            format_func=lambda x: "—" if x == 0 else f"Ø{x}",
                            disabled=(int(ac_sel) == 0),
                            key=f"ov_b_ad_{uid}_{zk}_{ver}_{rev}", help="Đường kính thanh thép tăng cường dầm (mm); nên chênh lệch không quá 1–2 cấp so với thép chạy suốt."
                        )
                    chosen_flex[zk] = (int(mc_sel), int(md_sel), int(ac_sel), int(ad_sel) if int(ac_sel) > 0 else 0)

        # Thép đai chịu cắt
        sh = sel_b.get("shear", {})
        sd_p, ss_p, sm_p = parse_stirrup_label(sh.get("label", ""), 8, 100, 200)
        sd0 = int(sh.get("diam_mm") or sd_p)
        ss0 = int(sh.get("s_sup_mm") or ss_p)
        sm0 = int(sh.get("s_mid_mm") or sm_p)
        m_leg = re.search(r"(\d+)\s*nh", str(sh.get("label", "")))
        nleg0 = int(sh.get("n_legs") or (int(m_leg.group(1)) if m_leg else 2))

        st1, st2, st3, st4 = st.columns(4, gap="small")
        sd_opts = _ensure_opt(STIRRUP_DIAMS, sd0)
        ss_opts = _ensure_opt(_STIR_SPACINGS_SUP, ss0)
        sm_opts = _ensure_opt(_STIR_SPACINGS_MID, sm0)
        leg_opts = _ensure_opt([2, 3, 4], nleg0)
        with st1:
            sd_sel = st.selectbox("✍️ Đường kính đai", sd_opts, index=sd_opts.index(sd0), format_func=lambda x: f"Ø{x}", key=f"ov_b_sd_{uid}_{ver}_{rev}", help="Đường kính cốt đai dầm (mm): thường dùng Ø6 cho h ≤ 400 mm, Ø8 cho h > 400 mm hoặc lực cắt/xoắn lớn.")
        with st2:
            ss_sel = st.selectbox("✍️ Bước đai gối (mm)", ss_opts, index=ss_opts.index(ss0), key=f"ov_b_ss_{uid}_{ver}_{rev}", help="Khoảng cách cốt đai vùng đầu dầm L/4 gần cột (mm); TCVN 5574:2018 quy định ≤ min(h/2, 150 mm), thường chọn 100–150 mm.")
        with st3:
            sm_sel = st.selectbox("✍️ Bước đai nhịp (mm)", sm_opts, index=sm_opts.index(sm0), key=f"ov_b_sm_{uid}_{ver}_{rev}", help="Khoảng cách cốt đai vùng giữa nhịp L/2 (mm); TCVN 5574:2018 quy định ≤ min(3h/4, 300 mm), thường chọn 150–200 mm.")
        with st4:
            leg_sel = st.selectbox("✍️ Số nhánh đai", leg_opts, index=leg_opts.index(nleg0), key=f"ov_b_leg_{uid}_{ver}_{rev}", help="Số nhánh cốt đai cắt qua tiết diện dầm (n=2 cho dầm b ≤ 350 mm; n=3–4 cho dầm rộng hoặc chịu cắt lớn).")

        is_cont_line = bool(sel_b.get("is_continuous", False)) and bool(sel_b.get("beam_line_id"))
        if is_cont_line:
            bb1, bb_line, bb2 = st.columns([1.25, 1.45, 0.90], gap="small")
        else:
            bb1, bb2 = st.columns([1.6, 1.0], gap="small")
            bb_line = None

        with bb1:
            if st.button("✅ Áp dụng & Kiểm tra nhịp này", type="primary", width="stretch", key=f"ov_b_apply_{uid}_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng & Kiểm tra nhịp này.'):
                apply_user_beam_override(
                    sel_b,
                    chosen_flex["top_left"],
                    chosen_flex["bot_mid"],
                    chosen_flex["top_right"],
                    int(sd_sel),
                    int(ss_sel),
                    int(sm_sel),
                    int(leg_sel),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                    info.materials.stirrup_rebar_grade,
                )
                _get_override_bucket(results, "beam")[bid] = {
                    "top_left": list(chosen_flex["top_left"]),
                    "bot_mid": list(chosen_flex["bot_mid"]),
                    "top_right": list(chosen_flex["top_right"]),
                    "stirrup_d": int(sd_sel),
                    "stirrup_s_sup": int(ss_sel),
                    "stirrup_s_mid": int(sm_sel),
                    "n_legs": int(leg_sel),
                }
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        if is_cont_line and bb_line is not None:
            with bb_line:
                if st.button(
                    "🔗 Áp dụng & Đồng bộ cả tuyến Dầm liên tục",
                    width="stretch",
                    help="Thống nhất thép chạy suốt trên/dưới toàn tuyến & khớp thép tăng cường gối giữa liền kề, sau đó kiểm tra lại từng nhịp",
                    key=f"ov_b_sync_line_{uid}_{ver}",
                ):
                    line_id = sel_b.get("beam_line_id")
                    cur_pos = int(sel_b.get("span_index_in_line", 0))
                    uni_t_mc, uni_t_md = chosen_flex["top_left"][0], chosen_flex["top_left"][1]
                    uni_b_mc, uni_b_md = chosen_flex["bot_mid"][0], chosen_flex["bot_mid"][1]
                    bucket = _get_override_bucket(results, "beam")

                    for sp in results.beam_results:
                        if sp.get("beam_line_id") != line_id:
                            continue
                        sp_id = str(sp.get("beam_id", ""))
                        sp_pos = int(sp.get("span_index_in_line", 0))
                        if sp_id == bid:
                            tl_use = chosen_flex["top_left"]
                            bm_use = chosen_flex["bot_mid"]
                            tr_use = chosen_flex["top_right"]
                            sd_u, ss_u, sm_u, leg_u = int(sd_sel), int(ss_sel), int(sm_sel), int(leg_sel)
                        else:
                            tl_ac = int(sp["top_left"].get("add_count", 0))
                            tl_ad = int(sp["top_left"].get("add_diam_mm", 0))
                            tr_ac = int(sp["top_right"].get("add_count", 0))
                            tr_ad = int(sp["top_right"].get("add_diam_mm", 0))
                            bm_ac = int(sp["bot_mid"].get("add_count", 0))
                            bm_ad = int(sp["bot_mid"].get("add_diam_mm", 0))
                            # Khớp đúng gối giữa liền kề với nhịp đang chỉnh
                            if sp_pos == cur_pos - 1:
                                tr_ac, tr_ad = chosen_flex["top_left"][2], chosen_flex["top_left"][3]
                            elif sp_pos == cur_pos + 1:
                                tl_ac, tl_ad = chosen_flex["top_right"][2], chosen_flex["top_right"][3]

                            tl_use = (uni_t_mc, uni_t_md, tl_ac, tl_ad)
                            bm_use = (uni_b_mc, uni_b_md, bm_ac, bm_ad)
                            tr_use = (uni_t_mc, uni_t_md, tr_ac, tr_ad)
                            sh_sp = sp.get("shear", {})
                            sd_p, ss_p, sm_p = parse_stirrup_label(sh_sp.get("label", ""), 8, 100, 200)
                            sd_u = int(sh_sp.get("diam_mm") or sd_p)
                            ss_u = int(sh_sp.get("s_sup_mm") or ss_p)
                            sm_u = int(sh_sp.get("s_mid_mm") or sm_p)
                            leg_u = int(sh_sp.get("n_legs") or 2)

                        apply_user_beam_override(
                            sp,
                            tl_use,
                            bm_use,
                            tr_use,
                            sd_u,
                            ss_u,
                            sm_u,
                            leg_u,
                            info.materials.concrete_grade,
                            info.materials.main_rebar_grade,
                            info.materials.stirrup_rebar_grade,
                        )
                        bucket[sp_id] = {
                            "top_left": list(tl_use),
                            "bot_mid": list(bm_use),
                            "top_right": list(tr_use),
                            "stirrup_d": sd_u,
                            "stirrup_s_sup": ss_u,
                            "stirrup_s_mid": sm_u,
                            "n_legs": leg_u,
                        }
                    st.session_state[rev_k] = rev + 1
                    _invalidate_downstream_after_rebar_edit()
                    st.rerun()

        with bb2:
            if st.button("🔄 Khôi phục mặc định", width="stretch", disabled=not is_custom, key=f"ov_b_reset_{uid}_{ver}", help='Thực hiện thao tác: Khôi phục mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                restore_auto_default(sel_b)
                _get_override_bucket(results, "beam").pop(bid, None)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        _render_check_report(sel_b)


# ==============================================================================
# 3. PANEL CHỌN THÉP CỘT
# ==============================================================================
def render_column_override_panel(info: ProjectInfo, results: ProjectResults, sel_c: Dict[str, Any], ver: int) -> None:
    cid = str(sel_c.get("col_id", "C"))
    uid = re.sub(r"[^a-zA-Z0-9_]", "_", cid)
    rev_k = f"ov_col_rev_{ver}"
    rev = st.session_state.get(rev_k, 0)
    is_custom = is_user_overridden(sel_c)

    with st.expander(
        f"✍️ Tự chọn cốt thép & Kiểm tra lại — Cột {cid} ({sel_c['b_mm']}×{sel_c['h_mm']} mm) "
        f"({'✍️ Đang dùng thép tự chọn' if is_custom else '🤖 Đang dùng mặc định hệ thống'})",
        expanded=is_custom,
    ):
        auto_bk = sel_c.get("_auto_default") or sel_c
        st.caption(
            f"🤖 **Mặc định hệ thống đề xuất:** Thép dọc `{auto_bk['rebar_label']}` "
            f"(As = {auto_bk['As_total_prov_mm2']:.0f} mm², μ = {auto_bk['mu_total_pct']}%) | Đai `{auto_bk['stirrup_label']}`"
        )

        cnt0 = max(4, int(sel_c.get("rebar_count", 4)))
        d0 = int(sel_c.get("rebar_diam_mm", 16))
        sd_p, ss_p, sm_p = parse_stirrup_label(sel_c.get("stirrup_label", ""), 8, 100, 200)
        sd0 = int(sel_c.get("stirrup_diam_mm") or sd_p)
        ss0 = int(sel_c.get("stirrup_s_sup_mm") or ss_p)
        sm0 = int(sel_c.get("stirrup_s_mid_mm") or sm_p)

        cnt_opts = _ensure_opt(_COL_COUNTS, cnt0)
        d_opts = _ensure_opt(_COL_DIAMS, d0)
        sd_opts = _ensure_opt(STIRRUP_DIAMS, sd0)
        ss_opts = _ensure_opt(_STIR_SPACINGS_SUP, ss0)
        sm_opts = _ensure_opt(_STIR_SPACINGS_MID, sm0)

        c1, c2, c3, c4, c5 = st.columns(5, gap="small")
        with c1:
            cnt_sel = st.selectbox("✍️ Số thanh dọc", cnt_opts, index=cnt_opts.index(cnt0), key=f"ov_c_cnt_{uid}_{ver}_{rev}", help="Tổng số thanh thép chủ đối xứng bố trí chu vi tiết diện cột (tối thiểu 4 thanh, hàm lượng μ trong 0.4%–4.0% theo TCVN 5574:2018).")
        with c2:
            d_sel = st.selectbox("✍️ Đường kính dọc", d_opts, index=d_opts.index(d0), format_func=lambda x: f"Ø{x}", key=f"ov_c_d_{uid}_{ver}_{rev}", help="Đường kính thép chủ cột (mm), tối thiểu Ø12 theo TCVN 5574:2018 (nhà phố phổ biến Ø16–Ø22).")
        with c3:
            sd_sel = st.selectbox("✍️ Đai Ø", sd_opts, index=sd_opts.index(sd0), format_func=lambda x: f"Ø{x}", key=f"ov_c_sd_{uid}_{ver}_{rev}", help="Đường kính cốt đai cột (mm), tối thiểu ≥ max(6 mm, d_max/4) theo TCVN 5574:2018 §10.3.4.")
        with c4:
            ss_sel = st.selectbox("✍️ Bước đai đầu (mm)", ss_opts, index=ss_opts.index(ss0), key=f"ov_c_ss_{uid}_{ver}_{rev}", help="Bước đai vùng nối chồng/đầu cột H/6 (mm); thường chọn 100 mm (cột ngắn chiếu nghỉ bắt buộc a100 suốt thân).")
        with c5:
            sm_sel = st.selectbox("✍️ Bước đai giữa (mm)", sm_opts, index=sm_opts.index(sm0), key=f"ov_c_sm_{uid}_{ver}_{rev}", help="Bước đai vùng giữa thân cột (mm); TCVN 5574:2018 quy định ≤ min(15·d_min, 500 mm), thường chọn 150–200 mm.")

        cfg_payload = {
            "rebar_count": int(cnt_sel),
            "rebar_diam_mm": int(d_sel),
            "stirrup_d": int(sd_sel),
            "stirrup_s_sup": int(ss_sel),
            "stirrup_s_mid": int(sm_sel),
        }

        cb1, cb2, cb3 = st.columns([1.3, 1.5, 1.0], gap="small")
        with cb1:
            if st.button("✅ Áp dụng & Kiểm tra lại cột này", type="primary", width="stretch", key=f"ov_c_apply_{uid}_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng & Kiểm tra lại cột này.'):
                apply_user_column_override(
                    sel_c,
                    int(cnt_sel),
                    int(d_sel),
                    int(sd_sel),
                    int(ss_sel),
                    int(sm_sel),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                )
                _get_override_bucket(results, "column")[cid] = cfg_payload
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with cb2:
            if st.button(f"📋 Áp dụng cho cột cùng tầng & tiết diện ({sel_c['b_mm']}×{sel_c['h_mm']})", width="stretch", key=f"ov_c_batch_{uid}_{ver}", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.'):
                bucket = _get_override_bucket(results, "column")
                for item in results.column_results:
                    if item.get("story_name") == sel_c.get("story_name") and item.get("b_mm") == sel_c.get("b_mm") and item.get("h_mm") == sel_c.get("h_mm"):
                        apply_user_column_override(
                            item,
                            int(cnt_sel),
                            int(d_sel),
                            int(sd_sel),
                            int(ss_sel),
                            int(sm_sel),
                            info.materials.concrete_grade,
                            info.materials.main_rebar_grade,
                        )
                        bucket[item["col_id"]] = dict(cfg_payload)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with cb3:
            if st.button("🔄 Khôi phục mặc định", width="stretch", disabled=not is_custom, key=f"ov_c_reset_{uid}_{ver}", help='Thực hiện thao tác: Khôi phục mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                restore_auto_default(sel_c)
                _get_override_bucket(results, "column").pop(cid, None)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        _render_check_report(sel_c)


# ==============================================================================
# 4. PANEL CHỌN THÉP MÓNG
# ==============================================================================
def render_foundation_override_panel(info: ProjectInfo, results: ProjectResults, sel_fi: int, ver: int) -> None:
    r = results.foundation_results[sel_fi]
    fid = str(r.get("foundation_id", f"M{sel_fi + 1}"))
    uid = re.sub(r"[^a-zA-Z0-9_]", "_", fid)
    rev_k = f"ov_fnd_rev_{ver}"
    rev = st.session_state.get(rev_k, 0)
    is_custom = is_user_overridden(r)

    with st.expander(
        f"✍️ Tự chọn cốt thép & Kiểm tra lại — {fid} (Trục {r.get('axis_id', '')}) "
        f"({'✍️ Đang dùng thép tự chọn' if is_custom else '🤖 Đang dùng mặc định hệ thống'})",
        expanded=is_custom,
    ):
        auto_bk = r.get("_auto_default") or r
        st.caption(
            f"🤖 **Mặc định hệ thống đề xuất:** Thép đáy X `{auto_bk['rebar_x_label']}` | "
            f"Thép đáy Y `{auto_bk['rebar_y_label']}`"
            + (f" | Dầm móng `{auto_bk['extra_beam_rebar']}`" if auto_bk.get("extra_beam_rebar") else "")
        )

        dx0, sx0 = parse_mesh_label(r.get("rebar_x_label", ""), 12, 150)
        dy0, sy0 = parse_mesh_label(r.get("rebar_y_label", ""), 12, 150)
        dx_opts = _ensure_opt(_FND_DIAMS, dx0)
        dy_opts = _ensure_opt(_FND_DIAMS, dy0)
        sx_opts = _ensure_opt(STANDARD_SPACINGS_MM, sx0)
        sy_opts = _ensure_opt(STANDARD_SPACINGS_MM, sy0)

        f1, f2, f3, f4 = st.columns(4, gap="small")
        with f1:
            dx_sel = st.selectbox("✍️ Thép đáy X — Ø", dx_opts, index=dx_opts.index(dx0), format_func=lambda x: f"Ø{x}", key=f"ov_f_dx_{uid}_{ver}_{rev}", help="Đường kính thanh thép lưới đáy móng phương X (mm), thường chọn Ø12–Ø16 theo TCVN 5574:2018.")
        with f2:
            sx_sel = st.selectbox("✍️ Bước a_X (mm)", sx_opts, index=sx_opts.index(sx0), key=f"ov_f_sx_{uid}_{ver}_{rev}", help="Khoảng cách rải thép lưới đáy móng phương X (mm), thường chọn 100–200 mm.")
        with f3:
            dy_sel = st.selectbox("✍️ Thép đáy Y — Ø", dy_opts, index=dy_opts.index(dy0), format_func=lambda x: f"Ø{x}", key=f"ov_f_dy_{uid}_{ver}_{rev}", help="Đường kính thanh thép lưới đáy móng phương Y (mm), thường chọn Ø12–Ø16.")
        with f4:
            sy_sel = st.selectbox("✍️ Bước a_Y (mm)", sy_opts, index=sy_opts.index(sy0), key=f"ov_f_sy_{uid}_{ver}_{rev}", help="Khoảng cách rải thép lưới đáy móng phương Y (mm), thường chọn 100–200 mm.")

        extra_bm_sel = None
        if r.get("foundation_type") == "Móng băng" or r.get("extra_beam_rebar"):
            extra_bm_sel = st.text_input(
                "✍️ Thép dọc & đai Dầm móng băng (tùy chỉnh ghi chú)",
                value=str(r.get("extra_beam_rebar", "")),
                key=f"ov_f_ex_{uid}_{ver}_{rev}", help="Ghi chú tùy chỉnh bố trí thép dọc trên/dưới và đai cho sườn dầm móng băng (cập nhật vào thuyết minh)."
            )

        cfg_payload = {
            "dx_mm": int(dx_sel),
            "sx_mm": int(sx_sel),
            "dy_mm": int(dy_sel),
            "sy_mm": int(sy_sel),
            "extra_beam_rebar": extra_bm_sel,
        }

        fb1, fb2, fb3 = st.columns([1.3, 1.4, 1.0], gap="small")
        with fb1:
            if st.button("✅ Áp dụng & Kiểm tra lại móng này", type="primary", width="stretch", key=f"ov_f_apply_{uid}_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng & Kiểm tra lại móng này.'):
                apply_user_foundation_override(
                    r,
                    int(dx_sel),
                    int(sx_sel),
                    int(dy_sel),
                    int(sy_sel),
                    info.materials.concrete_grade,
                    info.materials.main_rebar_grade,
                    extra_beam_rebar=extra_bm_sel,
                )
                _get_override_bucket(results, "foundation")[fid] = cfg_payload
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with fb2:
            if st.button("📋 Áp dụng cho toàn bộ móng cùng loại", width="stretch", key=f"ov_f_all_{uid}_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng cho toàn bộ móng cùng loại.'):
                bucket = _get_override_bucket(results, "foundation")
                for item in results.foundation_results:
                    if item.get("foundation_type") == r.get("foundation_type"):
                        apply_user_foundation_override(
                            item,
                            int(dx_sel),
                            int(sx_sel),
                            int(dy_sel),
                            int(sy_sel),
                            info.materials.concrete_grade,
                            info.materials.main_rebar_grade,
                            extra_beam_rebar=extra_bm_sel,
                        )
                        bucket[item["foundation_id"]] = dict(cfg_payload)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with fb3:
            if st.button("🔄 Khôi phục mặc định", width="stretch", disabled=not is_custom, key=f"ov_f_reset_{uid}_{ver}", help='Thực hiện thao tác: Khôi phục mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                restore_auto_default(r)
                _get_override_bucket(results, "foundation").pop(fid, None)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        _render_check_report(r)


# ==============================================================================
# 5. PANEL CHỌN THÉP CẦU THANG
# ==============================================================================
def render_stair_override_panel(info: ProjectInfo, results: ProjectResults, r: Dict[str, Any], ver: int) -> None:
    rev_k = f"ov_stair_rev_{ver}"
    rev = st.session_state.get(rev_k, 0)
    is_custom = is_user_overridden(r)

    with st.expander(
        f"✍️ Tự chọn cốt thép & Kiểm tra lại Cầu thang "
        f"({'✍️ Đang dùng thép tự chọn' if is_custom else '🤖 Đang dùng mặc định hệ thống'})",
        expanded=is_custom,
    ):
        auto_bk = r.get("_auto_default") or r
        st.caption(
            f"🤖 **Mặc định hệ thống đề xuất:** Thép dưới `{auto_bk['main_bot_label']}` | "
            f"Mũ gối `{auto_bk['top_sup_label']}` | Phân bố `{auto_bk['dist_rebar_label']}`"
        )

        bd0, bs0 = parse_mesh_label(r.get("main_bot_label", ""), 10, 120)
        td0, ts0 = parse_mesh_label(r.get("top_sup_label", ""), 10, 150)
        dd0, ds0 = parse_mesh_label(r.get("dist_rebar_label", ""), 8, 200)

        sc1, sc2, sc3 = st.columns(3, gap="small")
        with sc1:
            st.markdown("**Thép dưới bản thang**")
            a, b = st.columns(2, gap="small")
            bd_opts = _ensure_opt(SLAB_BAR_DIAMS, bd0)
            bs_opts = _ensure_opt(STANDARD_SPACINGS_MM, bs0)
            bd_sel = a.selectbox("Ø dưới", bd_opts, index=bd_opts.index(bd0), format_func=lambda x: f"Ø{x}", key=f"ov_st_bd_{ver}_{rev}", help="Đường kính thép chịu kéo lớp dưới bản thang nghiêng (mm), thường chọn Ø10–Ø12.")
            bs_sel = b.selectbox("a dưới", bs_opts, index=bs_opts.index(bs0), key=f"ov_st_bs_{ver}_{rev}", help="Khoảng cách rải thép lớp dưới bản thang (mm), thường chọn 100–150 mm.")
        with sc2:
            st.markdown("**Thép mũ gối chiếu nghỉ**")
            a, b = st.columns(2, gap="small")
            td_opts = _ensure_opt(SLAB_BAR_DIAMS, td0)
            ts_opts = _ensure_opt(STANDARD_SPACINGS_MM, ts0)
            td_sel = a.selectbox("Ø mũ", td_opts, index=td_opts.index(td0), format_func=lambda x: f"Ø{x}", key=f"ov_st_td_{ver}_{rev}", help="Đường kính thép mũ gối lớp trên bản thang (mm), thường chọn Ø10–Ø12.")
            ts_sel = b.selectbox("a mũ", ts_opts, index=ts_opts.index(ts0), key=f"ov_st_ts_{ver}_{rev}", help="Khoảng cách rải thép mũ gối bản thang (mm), thường chọn 120–180 mm.")
        with sc3:
            st.markdown("**Thép phân bố ngang**")
            a, b = st.columns(2, gap="small")
            dd_opts = _ensure_opt([6, 8, 10, 12], dd0)
            ds_opts = _ensure_opt(STANDARD_SPACINGS_MM, ds0)
            dd_sel = a.selectbox("Ø pb", dd_opts, index=dd_opts.index(dd0), format_func=lambda x: f"Ø{x}", key=f"ov_st_dd_{ver}_{rev}", help="Đường kính thép phân bố vuông góc phương chịu lực bản thang (mm), thường chọn Ø8–Ø10.")
            ds_sel = b.selectbox("a pb", ds_opts, index=ds_opts.index(ds0), key=f"ov_st_ds_{ver}_{rev}", help="Khoảng cách rải thép phân bố bản thang (mm), thường chọn 180–200 mm.")

        sb1, sb2 = st.columns([1.6, 1.0], gap="small")
        with sb1:
            if st.button("✅ Áp dụng & Kiểm tra lại Cầu thang", type="primary", width="stretch", key=f"ov_st_apply_{ver}", help='Áp dụng và đồng bộ kết quả: Áp dụng & Kiểm tra lại Cầu thang.'):
                apply_user_stair_override(
                    r,
                    int(bd_sel),
                    int(bs_sel),
                    int(td_sel),
                    int(ts_sel),
                    int(dd_sel),
                    int(ds_sel),
                    info.materials.concrete_grade,
                    info.materials.slab_rebar_grade,
                )
                _get_override_bucket(results, "stair")["THANG-1"] = {
                    "bot_d": int(bd_sel),
                    "bot_s": int(bs_sel),
                    "top_d": int(td_sel),
                    "top_s": int(ts_sel),
                    "dist_d": int(dd_sel),
                    "dist_s": int(ds_sel),
                }
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()
        with sb2:
            if st.button("🔄 Khôi phục mặc định", width="stretch", disabled=not is_custom, key=f"ov_st_reset_{ver}", help='Thực hiện thao tác: Khôi phục mặc định (kiểm tra lại thông số sau khi thay đổi).'):
                restore_auto_default(r)
                _get_override_bucket(results, "stair").pop("THANG-1", None)
                st.session_state[rev_k] = rev + 1
                _invalidate_downstream_after_rebar_edit()
                st.rerun()

        _render_check_report(r)
