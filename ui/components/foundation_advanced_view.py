"""Giao diện Kiểm tra Lún cộng tầng (TCVN 9362:2012) & Móng lệch tâm biên / Đà kiềng gánh lệch tâm tại Bước 4."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from core.design.foundation_settlement_eccentric import (
    calc_foundation_settlement_tcvn9362,
    design_eccentric_footing_and_strap_beam,
    infer_default_edge_eccentricity_m,
    plot_settlement_stress_profile_2d,
    suggest_eccentric_strap_upgrades,
    suggest_settlement_stiffening_upgrades,
)
from models.project_model import ProjectInfo, get_effective_tie_beam_dims
from models.result_model import ProjectResults

_PLOTLY_CFG = {"scrollZoom": True, "doubleClick": "reset", "displayModeBar": "hover", "displaylogo": False}


def _axis_id_to_node_key(axis_id: str) -> str:
    """Chuyển trục kiểu '1-A' sang khóa nút Substructure kiểu 'A1'."""
    parts = [p.strip() for p in str(axis_id or "").replace("Trục", "").split("-") if p.strip()]
    if len(parts) >= 2:
        return f"{parts[1]}{parts[0]}"
    return str(axis_id or "").strip()


def apply_substructure_upgrade_and_redirect_to_step1(
    info: ProjectInfo,
    session_state: Any,
    ver: int,
    new_tie_dims: Optional[Tuple[int, int]] = None,
    new_plinth_dims: Optional[Tuple[int, int]] = None,
    tie_scope: str = "all_enabled",
    target_axis_id: Optional[str] = None,
    alerts: Optional[List[Dict[str, str]]] = None,
    reason_summary: str = "",
) -> Dict[str, Any]:
    """
    Áp dụng kích thước nâng cấp Phần ngầm (Giằng móng / Đà kiềng) vào ProjectInfo & SubstructureBeamConfig,
    rồi chuyển hướng về đúng Bước 1 -> Tab Thông số đầu vào -> 5. Phần ngầm:
    - KHÔNG làm thay đổi hay đóng khóa đỏ các bước trước đó (Thông tin dự án, 1. Cột, 2. Dầm, 3. Sàn, 4. Cầu thang).
    - Chỉ hủy xác nhận từ 5. Phần ngầm (step1_substructure) trở đi (6. Sơ bộ toàn nhà, Bước 2 -> Bước 6).
    """
    from models.substructure_model import (
        apply_tie_direction_preset,
        get_or_sync_substructure_config,
        save_substructure_config,
    )
    from ui.components.step4_failure_advisor import (
        invalidate_all_design_runs_for_recalc,
        redirect_to_step1_input_tab,
    )

    cfg = get_or_sync_substructure_config(info)
    updated_ties = 0
    updated_plinths = 0

    if new_tie_dims is not None:
        nb, nh = int(new_tie_dims[0]), int(new_tie_dims[1])
        # Nếu đang tắt toàn bộ giằng móng -> tự bật phương X (hoặc XY) để gánh lệch tâm/lún lệch
        if cfg.tie_direction_mode == "none" or not any(p.enabled for p in cfg.tie_pairs):
            mode_to_enable = "X" if tie_scope == "dir_x" else "XY"
            apply_tie_direction_preset(
                cfg,
                mode_to_enable,
                info.grid.x_spans_m,
                info.grid.y_spans_m,
                x_labels=info.grid.x_labels,
                y_labels=info.grid.y_labels,
            )

        cfg.default_tie_b_mm = nb
        cfg.default_tie_h_mm = nh
        node_key = _axis_id_to_node_key(target_axis_id or "")

        for p in cfg.tie_pairs:
            if tie_scope == "axis_only" and node_key:
                match = (p.node_start == node_key or p.node_end == node_key)
                if match:
                    p.enabled = True
                    p.b_mm = nb
                    p.h_mm = nh
                    updated_ties += 1
            elif tie_scope == "dir_x":
                if p.axis_dir == "X":
                    p.enabled = True
                    p.b_mm = nb
                    p.h_mm = nh
                    updated_ties += 1
            else:
                if p.enabled:
                    p.b_mm = nb
                    p.h_mm = nh
                    updated_ties += 1

        # Fallback nếu lọc theo trục chưa bắt được cặp nào -> cập nhật toàn bộ cặp đang bật
        if updated_ties == 0:
            for p in cfg.tie_pairs:
                if p.enabled:
                    p.b_mm = nb
                    p.h_mm = nh
                    updated_ties += 1

    if new_plinth_dims is not None:
        pb, ph = int(new_plinth_dims[0]), int(new_plinth_dims[1])
        cfg.default_plinth_b_mm = pb
        cfg.default_plinth_h_mm = ph
        for pl in cfg.plinth_beams:
            if pl.enabled:
                pl.b_mm = pb
                pl.h_mm = ph
                updated_plinths += 1

    save_substructure_config(info, cfg)

    # Nếu nâng toàn bộ GM hoặc nâng theo trục, đảm bảo soil.tie_beam_b/h phản ánh kích thước mới
    if new_tie_dims is not None and getattr(info, "soil", None) is not None:
        info.soil.tie_beam_b_mm = int(new_tie_dims[0])
        info.soil.tie_beam_h_mm = int(new_tie_dims[1])
        if isinstance(info.soil.foundation_layout, dict):
            info.soil.foundation_layout["tie_beam_b_mm"] = int(new_tie_dims[0])
            info.soil.foundation_layout["tie_beam_h_mm"] = int(new_tie_dims[1])

    # Tăng revision để bảng data_editor ở Tab 5 Phần ngầm hiển thị ngay kích thước mới
    session_state[f"sub_tbl_rev_{ver}"] = int(session_state.get(f"sub_tbl_rev_{ver}", 0)) + 1
    session_state[f"sub_fnd_rev_{ver}"] = int(session_state.get(f"sub_fnd_rev_{ver}", 0)) + 1
    session_state["layout_rev"] = int(session_state.get("layout_rev", 0)) + 1
    session_state["prelim_applied_snapshot"] = None

    # Xóa widget chọn b/h kiểm toán cũ ở Bước 4 để lần quay lại sau nạp đúng tiết diện mới
    for k in list(session_state.keys()):
        if isinstance(k, str) and (k.startswith("p4_strap_b_") or k.startswith("p4_strap_h_")):
            session_state.pop(k, None)

    # Hủy cache các bước tính toán phía sau (KHÔNG xóa widget/draft của Cột/Dầm/Sàn/Cầu thang)
    invalidate_all_design_runs_for_recalc(session_state, clear_p1_widgets=False)

    # Chuyển đúng về Bước 1 -> Thông số đầu vào -> 5. Phần ngầm
    # Chỉ hủy xác nhận từ step1_substructure trở đi -> các tab trước giữ nguyên Xanh!
    redirect_to_step1_input_tab(
        session_state,
        target_subtab="substructure",
        alerts=alerts or [],
    )

    change_parts: List[str] = []
    if new_tie_dims is not None:
        change_parts.append(f"Giằng móng **{new_tie_dims[0]}×{new_tie_dims[1]} mm** ({updated_ties} đoạn)")
    if new_plinth_dims is not None:
        change_parts.append(f"Đà kiềng **{new_plinth_dims[0]}×{new_plinth_dims[1]} mm** ({updated_plinths} đoạn)")
    detail_str = " & ".join(change_parts) if change_parts else "thông số Phần ngầm"
    session_state["_workflow_flash_msg"] = (
        f"🔄 Đã cập nhật {detail_str}"
        + (f" ({reason_summary})" if reason_summary else "")
        + ". Các tab trước (Thông tin dự án, Cột, Dầm, Sàn, Cầu thang) **giữ nguyên trạng thái đã xác nhận**. "
        "Vui lòng nhấn xác nhận tại **5. Phần ngầm → 6. Sơ bộ toàn nhà** rồi chạy lại các bước thiết kế tiếp theo."
    )

    return {
        "updated_ties": updated_ties,
        "updated_plinths": updated_plinths,
        "new_tie_dims": new_tie_dims,
        "new_plinth_dims": new_plinth_dims,
    }


def render_foundation_settlement_and_strap_panel(
    info: ProjectInfo,
    results: ProjectResults,
    sel_f: Dict[str, Any],
    ver: int,
) -> None:
    """Hiển thị 2 khối kiểm tra nâng cao ngay trong Tab Thiết kế Móng (Bước 4) kèm bảng đề nghị nâng kích thước."""
    fid = str(sel_f.get("foundation_id", "M1"))
    ax_id = str(sel_f.get("axis_id", ""))
    dark_bg = bool(st.session_state.get("plan_dark_bg", True))

    from models.substructure_model import get_or_sync_substructure_config

    _sub_cfg_cur = get_or_sync_substructure_config(info)
    _gm_b_def, _gm_h_def = get_effective_tie_beam_dims(info)
    _active_plinths = [p for p in _sub_cfg_cur.plinth_beams if p.enabled]
    _dk_b_def = int(_active_plinths[0].b_mm) if _active_plinths else int(_sub_cfg_cur.default_plinth_b_mm)
    _dk_h_def = int(_active_plinths[0].h_mm) if _active_plinths else int(_sub_cfg_cur.default_plinth_h_mm)

    # ==========================================================================
    # 1. KIỂM TRA LÚN CỘNG TẦNG (TCVN 9362:2012 — PHỤ LỤC C & E)
    # ==========================================================================
    settle = calc_foundation_settlement_tcvn9362(info, sel_f, s_allow_mm=80.0)
    with st.expander(
        f"📉 Kiểm tra Lún cộng tầng (TCVN 9362:2012) — Móng {fid}: {settle['status_label']} "
        f"(S = {settle['S_total_mm']:.1f} / {settle['S_allow_mm']:.0f} mm | H_a = {settle['Ha_m']:.2f} m)",
        expanded=(not settle["ok"]),
    ):
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("🤖 Độ lún ổn định S", f"{settle['S_total_mm']:.2f} mm", f"[S] = {settle['S_allow_mm']:.0f} mm ({settle['status_label']})")
        k2.metric("🤖 Tầng chịu nén H_a", f"{settle['Ha_m']:.2f} m", f"{len(settle['layer_rows'])} lớp phân tố")
        k3.metric("🤖 Áp lực gây lún p_gl", f"{settle['p_gl_kPa']:.1f} kPa", f"σ_zg0 = {settle['sigma_zg0_kPa']:.1f} kPa")
        k4.metric("🤖 Kích thước tính lún", f"{settle['L_eff_m']}×{settle['B_eff_m']} m", f"Cao độ đáy -{settle['z_base_m']:.1f} m")

        c_chart, c_tbl = st.columns([1.05, 1.15], gap="small")
        with c_chart:
            st.plotly_chart(
                plot_settlement_stress_profile_2d(settle, dark_bg=dark_bg),
                width="stretch",
                key=f"p4_fnd_settle_fig_{fid}_{ver}",
                config=_PLOTLY_CFG,
            )
        with c_tbl:
            st.caption("📋 Chi tiết cộng lún từng lớp phân tố (TCVN 9362:2012 §4.6.28):")
            st.dataframe(pd.DataFrame(settle["layer_rows"]), width="stretch", hide_index=True, height=345)

        st.markdown(settle["memo_md"])

        rel_diff_fail = False
        rel_diff_val = 0.0
        if len(results.foundation_results) >= 2 and st.checkbox(
            f"📋 Quét kiểm tra Lún & Độ lún lệch tương đối (ΔS/L ≤ 0.002) cho toàn bộ {len(results.foundation_results)} móng",
            value=False,
            key=f"p4_fnd_settle_all_{ver}", help="Bật để chạy kiểm tra lún cộng tầng theo TCVN 9362:2012 và kiểm tra độ lún lệch tương đối ΔS/L ≤ 0.002 giữa các móng."
        ):
            all_s = [calc_foundation_settlement_tcvn9362(info, fr, s_allow_mm=80.0) for fr in results.foundation_results]
            s_max = max(x["S_total_mm"] for x in all_s)
            s_min = min(x["S_total_mm"] for x in all_s)
            min_span_mm = max(2500.0, min(info.grid.x_spans_m + info.grid.y_spans_m) * 1000.0)
            rel_diff_val = (s_max - s_min) / min_span_mm
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "🤖 Móng": x["foundation_id"],
                            "🤖 Trục": x["axis_id"],
                            "🤖 p_gl (kPa)": x["p_gl_kPa"],
                            "🤖 H_a (m)": x["Ha_m"],
                            "🤖 Lún S (mm)": x["S_total_mm"],
                            "🤖 [S] (mm)": x["S_allow_mm"],
                            "🤖 Kết luận": x["status_label"],
                        }
                        for x in all_s
                    ]
                ),
                width="stretch",
                hide_index=True,
            )
            if rel_diff_val <= 0.002:
                st.success(f"✅ Độ lún lệch tương đối lớn nhất: **ΔS/L = ({s_max:.1f} − {s_min:.1f}) / {min_span_mm:.0f} = {rel_diff_val:.5f} ≤ 0.002** → ĐẠT.")
            else:
                rel_diff_fail = True
                st.warning(f"⚠️ Độ lún lệch tương đối **ΔS/L = {rel_diff_val:.5f} > 0.002** — nên tăng độ cứng hệ giằng móng / đà kiềng hoặc cân bằng lại kích thước đáy móng.")

        if rel_diff_fail or (not settle["ok"]):
            with st.container(border=True):
                st.error(
                    "❌ **Đề nghị chọn lại kích thước kết cấu Phần ngầm để khắc phục Lún / Lún lệch tương đối**"
                )
                stiff_opts = suggest_settlement_stiffening_upgrades(_gm_b_def, _gm_h_def, _dk_b_def, _dk_h_def)
                tie_choices = [f"{b}×{h} mm" for b, h in stiff_opts["tie"]] + ["Giữ nguyên"]
                dk_choices = [f"{b}×{h} mm" for b, h in stiff_opts["plinth"]] + ["Giữ nguyên"]

                sh1, sh2, sh3, sh4 = st.columns([1.2, 0.9, 1.3, 1.8], gap="small")
                sh1.markdown("**🤖 Cấu kiện Phần ngầm**")
                sh2.markdown("**🤖 Hiện tại**")
                sh3.markdown("**✍️ Chọn kích thước nâng cấp**")
                sh4.markdown("**💡 Khuyến nghị kỹ thuật**")

                r1c1, r1c2, r1c3, r1c4 = st.columns([1.2, 0.9, 1.3, 1.8], gap="small")
                r1c1.markdown("**Giằng móng (GM)**")
                r1c2.markdown(f"`{_gm_b_def}×{_gm_h_def} mm`")
                pick_gm_st = r1c3.selectbox(
                    "Kích thước GM mới",
                    tie_choices,
                    index=0,
                    label_visibility="collapsed",
                    key=f"p4_settle_pick_gm_{fid}_{ver}", help="Chọn tiết diện nâng cấp cho hệ Giằng móng để áp dụng đồng bộ ngược về Bước 1."
                )
                r1c4.caption("Tăng chiều cao h_GM để tăng độ cứng chống lún lệch giữa các trục cột.")

                r2c1, r2c2, r2c3, r2c4 = st.columns([1.2, 0.9, 1.3, 1.8], gap="small")
                r2c1.markdown("**Đà kiềng (ĐK)**")
                r2c2.markdown(f"`{_dk_b_def}×{_dk_h_def} mm`")
                pick_dk_st = r2c3.selectbox(
                    "Kích thước ĐK mới",
                    dk_choices,
                    index=len(dk_choices) - 1,
                    label_visibility="collapsed",
                    key=f"p4_settle_pick_dk_{fid}_{ver}", help="Chọn tiết diện nâng cấp cho hệ Đà kiềng / Dầm nắp hầm để áp dụng đồng bộ ngược về Bước 1."
                )
                r2c4.caption("Tùy chọn tăng thêm độ cứng hệ Đà kiềng cốt ±0.000 (hoặc chỉnh đáy móng/cọc ở Tab 5).")

                st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
                if st.button(
                    "🔄 Đồng ý cập nhật & Quay về Tab 5. Phần ngầm (Bước 1)",
                    key=f"p4_btn_apply_settle_up_{fid}_{ver}",
                    width="stretch", help='Áp dụng và đồng bộ kết quả: Đồng ý cập nhật & Quay về Tab 5. Phần ngầm (Bước 1).',
                ):
                    nt_dims = None
                    if pick_gm_st != "Giữ nguyên":
                        ps = pick_gm_st.replace(" mm", "").split("×")
                        nt_dims = (int(ps[0]), int(ps[1]))
                    np_dims = None
                    if pick_dk_st != "Giữ nguyên":
                        ps = pick_dk_st.replace(" mm", "").split("×")
                        np_dims = (int(ps[0]), int(ps[1]))
                    al_list = [
                        {
                            "element": f"Hệ Phần ngầm (Móng {fid})",
                            "issue": (
                                f"Độ lún lệch ΔS/L = {rel_diff_val:.5f} > 0.002"
                                if rel_diff_fail
                                else f"Độ lún S = {settle['S_total_mm']:.1f} > [S] = {settle['S_allow_mm']:.0f} mm"
                            ),
                            "suggestion": (
                                f"Đã cập nhật GM: {pick_gm_st} | ĐK: {pick_dk_st}. "
                                "Rà soát thêm kích thước đáy móng/cọc nếu cần rồi xác nhận lại Tab 5. Phần ngầm."
                            ),
                        }
                    ]
                    apply_substructure_upgrade_and_redirect_to_step1(
                        info=info,
                        session_state=st.session_state,
                        ver=ver,
                        new_tie_dims=nt_dims,
                        new_plinth_dims=np_dims,
                        tie_scope="all_enabled",
                        target_axis_id=ax_id,
                        alerts=al_list,
                        reason_summary="Khắc phục lún lệch Phần ngầm",
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()

    # ==========================================================================
    # 2. MÓNG LỆCH TÂM BIÊN RANH ĐẤT & THIẾT KẾ ĐÀ KIỀNG GÁNH LỆCH TÂM (STRAP BEAM)
    # ==========================================================================
    def_e, def_l_strap, e_reason = infer_default_edge_eccentricity_m(info, sel_f)

    _b_opts_s = sorted({200, 220, 250, 300, 350, 400, int(_gm_b_def)})
    _h_opts_s = sorted({350, 400, 450, 500, 550, 600, 700, 800, int(_gm_h_def)})
    with st.expander(
        f"⚖️ Kiểm toán Lệch tâm ranh đất trên Giằng móng ({_gm_b_def}×{_gm_h_def} mm) — Móng biên {fid} (gợi ý e = {def_e:.2f} m)",
        expanded=(def_e >= 0.25),
    ):
        st.caption(
            f"📌 Nhận diện tự động: {e_reason}. "
            "Đây là bước **kiểm toán bổ sung hiệu ứng lệch tâm ranh đất** ngay trên chính thanh Giằng móng đã khai báo của công trình (không phải thêm hệ dầm mới)."
        )
        i1, i2, i3, i4 = st.columns(4, gap="small")
        with i1:
            e_in = st.number_input(
                "✍️ Độ lệch tâm e (m)",
                min_value=0.0,
                max_value=1.20,
                value=float(def_e),
                step=0.05,
                key=f"p4_strap_e_{fid}_{ver}", help="Khoảng lệch tâm e (m) từ tim cột biên vào tâm đế móng sát ranh đất dùng tính mô-men lệch tâm M = N·e truyền vào giằng móng."
            )
        with i2:
            l_in = st.number_input(
                "✍️ Nhịp nối sang cột trong L_đk (m)",
                min_value=1.8,
                max_value=8.0,
                value=float(def_l_strap),
                step=0.1,
                key=f"p4_strap_l_{fid}_{ver}", help="Khoảng cách L_đk (m) từ tim cột biên đến cột trục trong nối bởi thanh giằng móng cân bằng."
            )
        with i3:
            b_in = st.selectbox("✍️ Rộng giằng móng b (mm)", _b_opts_s, index=_b_opts_s.index(int(_gm_b_def)), key=f"p4_strap_b_{fid}_{ver}", help="Bề rộng tiết diện dầm (mm), nhà phố thường chọn 200–250 mm (≥ 1/3·h và phù hợp bề dày tường/cột đỡ).")
        with i4:
            h_in = st.selectbox("✍️ Cao giằng móng h (mm)", _h_opts_s, index=_h_opts_s.index(int(_gm_h_def)), key=f"p4_strap_h_{fid}_{ver}", help="Chiều cao tiết diện dầm (mm), sơ bộ theo TCVN 5574:2018 chọn h ≈ (1/10 ÷ 1/14)·L_nhịp đối với dầm chính.")

        if e_in <= 0.01:
            st.info("ℹ️ Độ lệch tâm `e = 0.00 m` (móng đặt đúng tâm). Tăng `e > 0` nếu cần kiểm tra dịch tâm móng tránh lấn ranh đất.")
        else:
            strap = design_eccentric_footing_and_strap_beam(
                info=info,
                found_rec=sel_f,
                eccentricity_m=e_in,
                strap_span_m=l_in,
                strap_b_mm=int(b_in),
                strap_h_mm=int(h_in),
            )
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("🤖 M⁻ Đà kiềng (căng trên)", f"{strap['M_strap_top_kNm']:.1f} kNm", f"Mu = {strap['Mu_strap_kNm']:.1f} kNm")
            m2.metric("🤖 Thép TRÊN chịu kéo", strap["top_rebar_label"], f"Thép dưới: {strap['bot_rebar_label']}")
            m3.metric("🤖 Cốt đai chịu cắt", strap["stirrup_label"], f"V = {strap['V_strap_kN']:.1f} / Qu = {strap['Qu_strap_kN']:.1f} kN")
            m4.metric("🤖 Kết luận hệ móng+ĐK", strap["status_label"], f"ΔN cột trong = {strap['dN_inner_des_kN']:.1f} kN")

            c_cmp1, c_cmp2 = st.columns(2, gap="small")
            with c_cmp1:
                if strap["no_strap_ok"]:
                    st.info(f"**Không đà kiềng:** {strap['no_strap_desc']} (Đạt)")
                else:
                    st.error(f"**Không đà kiềng:** {strap['no_strap_desc']}")
            with c_cmp2:
                if strap["with_strap_ok"]:
                    st.success(f"**Có đà kiềng gánh ({strap['strap_section']}):** {strap['with_strap_desc']}")
                else:
                    st.warning(f"**Có đà kiềng gánh ({strap['strap_section']}):** {strap['with_strap_desc']}")

            # --- BẢNG ĐỀ NGHỊ CHỌN LẠI KÍCH THƯỚC KẾT CẤU KHI KHÔNG ĐẠT (HOẶC ĐỒNG BỘ TIẾT DIỆN THỬ ĐẠT) ---
            if not strap["strap_ok"]:
                reasons = strap.get("fail_reasons") or ["Tiết diện Giằng móng hiện tại chưa đủ bền chịu mô-men lệch tâm ranh đất"]
                up_opts = suggest_eccentric_strap_upgrades(
                    info=info,
                    found_rec=sel_f,
                    eccentricity_m=e_in,
                    strap_span_m=l_in,
                    cur_b_mm=int(b_in),
                    cur_h_mm=int(h_in),
                )
                with st.container(border=True):
                    st.error(
                        f"❌ **Cảnh báo ĐỎ: Giằng móng gánh lệch tâm ({int(b_in)}×{int(h_in)} mm) — Móng {fid} ({ax_id}) KHÔNG ĐẠT** — "
                        "Đề nghị chọn lại kích thước kết cấu Phần ngầm:"
                    )
                    st.caption("🔍 **Nguyên nhân:** " + " • ".join(reasons))

                    th1, th2, th3, th4 = st.columns([1.15, 0.85, 1.55, 1.35], gap="small")
                    th1.markdown("**🤖 Cấu kiện Phần ngầm**")
                    th2.markdown("**🤖 Hiện tại**")
                    th3.markdown("**✍️ Chọn kích thước Giằng móng mới**")
                    th4.markdown("**✍️ Phạm vi áp dụng**")

                    c1, c2, c3, c4 = st.columns([1.15, 0.85, 1.55, 1.35], gap="small")
                    with c1:
                        st.markdown(f"**Giằng móng (GM)**\n\nMóng biên `{fid}` (trục `{ax_id}`)")
                    with c2:
                        st.markdown(f"`{_gm_b_def}×{_gm_h_def} mm`")
                    with c3:
                        if up_opts:
                            opt_labels = [o["label"] for o in up_opts]
                            sel_opt_idx = st.selectbox(
                                "Chọn tiết diện GM đề xuất",
                                range(len(opt_labels)),
                                format_func=lambda idx_o: opt_labels[idx_o],
                                label_visibility="collapsed",
                                key=f"p4_strap_up_pick_{fid}_{int(b_in)}_{int(h_in)}_{ver}", help="Chọn tiết diện giằng móng đủ khả năng chịu uốn/cắt do móng biên lệch tâm ranh đất."
                            )
                            chosen_opt = up_opts[sel_opt_idx]
                            new_b_pick, new_h_pick = int(chosen_opt["b_mm"]), int(chosen_opt["h_mm"])
                        else:
                            new_b_pick = max(250, int(b_in) + 50)
                            new_h_pick = max(500, int(h_in) + 150)
                            st.warning(f"Đề xuất tối thiểu: **{new_b_pick}×{new_h_pick} mm**")
                    with c4:
                        scope_opts = [
                            ("all_enabled", "Toàn bộ Giằng móng đang bật"),
                            ("dir_x", "Tất cả Giằng móng phương X"),
                            ("axis_only", f"Chỉ nhịp nối móng {fid} ({ax_id})"),
                        ]
                        sel_scope = st.selectbox(
                            "Phạm vi áp dụng GM",
                            [x[0] for x in scope_opts],
                            format_func=lambda k: dict(scope_opts)[k],
                            label_visibility="collapsed",
                            key=f"p4_strap_up_scope_{fid}_{ver}", help="Chọn áp dụng tiết diện giằng móng mới cho riêng đoạn đang xét hay toàn bộ phương giằng móng tương ứng."
                        )

                    st.caption(
                        "📌 Khi nhấn **Đồng ý**, hệ thống sẽ điền kích thước mới vào **Bước 1 → Thông số đầu vào → 5. Phần ngầm** "
                        "để bạn xác nhận và tính lại các bước tiếp theo. **Các tab trước (Thông tin dự án, Cột, Dầm, Sàn, Cầu thang) giữ nguyên trạng thái đã xác nhận (không khóa đỏ).**"
                    )
                    st.markdown('<span class="ng-btn-red" style="display:none"></span>', unsafe_allow_html=True)
                    if st.button(
                        f"🔄 Đồng ý nâng Giằng móng lên {new_b_pick}×{new_h_pick} mm & Quay về Tab 5. Phần ngầm (Bước 1)",
                        key=f"p4_btn_apply_strap_up_{fid}_{ver}",
                        width="stretch", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                    ):
                        alerts_payload = [
                            {
                                "element": f"Giằng móng gánh lệch tâm — Móng {fid} ({ax_id})",
                                "issue": "; ".join(reasons),
                                "suggestion": f"Đã nâng kích thước Giằng móng {_gm_b_def}×{_gm_h_def} → {new_b_pick}×{new_h_pick} mm. Hãy xác nhận lại Tab 5. Phần ngầm.",
                            }
                        ]
                        apply_substructure_upgrade_and_redirect_to_step1(
                            info=info,
                            session_state=st.session_state,
                            ver=ver,
                            new_tie_dims=(new_b_pick, new_h_pick),
                            tie_scope=sel_scope,
                            target_axis_id=ax_id,
                            alerts=alerts_payload,
                            reason_summary=f"Giằng móng gánh lệch tâm Móng {fid}",
                        )
                        try:
                            st.rerun(scope="app")
                        except TypeError:
                            st.rerun()
            elif (int(b_in), int(h_in)) != (int(_gm_b_def), int(_gm_h_def)):
                # Người dùng đã tự tăng thử b_in/h_in đạt chuẩn trên giao diện -> cho phép đồng bộ 1 chạm về Tab 5 Phần ngầm
                st.info(
                    f"💡 Tiết diện thử **{int(b_in)}×{int(h_in)} mm** đã **✅ ĐẠT** (khác tiết diện Giằng móng hiện hành của mô hình là `{_gm_b_def}×{_gm_h_def} mm`)."
                )
                if st.button(
                    f"🔄 Đồng bộ Giằng móng {int(b_in)}×{int(h_in)} mm về Tab 5. Phần ngầm (Bước 1)",
                    key=f"p4_btn_sync_trial_strap_{fid}_{ver}",
                    type="primary",
                    width="stretch", help='Thực hiện thao tác điều khiển trên giao diện thiết kế.',
                ):
                    apply_substructure_upgrade_and_redirect_to_step1(
                        info=info,
                        session_state=st.session_state,
                        ver=ver,
                        new_tie_dims=(int(b_in), int(h_in)),
                        tie_scope="all_enabled",
                        target_axis_id=ax_id,
                        alerts=[
                            {
                                "element": f"Giằng móng — Móng {fid} ({ax_id})",
                                "issue": "Cập nhật theo kích thước kiểm toán lệch tâm ranh đất đã ĐẠT",
                                "suggestion": f"Đã cập nhật {_gm_b_def}×{_gm_h_def} → {int(b_in)}×{int(h_in)} mm.",
                            }
                        ],
                        reason_summary=f"Đồng bộ Giằng móng thử đạt (Móng {fid})",
                    )
                    try:
                        st.rerun(scope="app")
                    except TypeError:
                        st.rerun()

            st.markdown(strap["memo_md"])
