"""Bộ điều phối phân tích toàn công trình: Khung ngang X + Khung dọc Y + Dầm phụ DP + Hợp nhất Cột & Móng 2 phương."""

from dataclasses import dataclass, field
from typing import Any, Dict, List

from config.load_standards import IMPORTANCE_FACTORS
from core.analysis.beam_analysis import (
    BeamEnvelope,
    ColumnEnvelope,
    FrameAnalysisBundle,
    FrameBuildConfig,
    StoryDriftCheck,
    SupportReactionEnvelope,
    _rect_overlap_area,
    _split_slab_load_to_beam_and_col,
    analyze_townhouse_frame,
)
from core.analysis.load_transfer import (
    BuildingLoadTransferReport,
    build_bay_subpanels,
    build_full_load_transfer_report,
    _split_stairwell_region,
    classify_and_split_panel,
    ensure_layouts_preserving_walls,
)
from core.loads.dead_live_load import (
    SlabLayer,
    calc_slab_loads,
    calc_slab_partition_wall_equiv_load,
    calc_stairwell_plan_loads,
    calc_wall_line_load,
    resolve_finishing_layers_for_preset,
)
from models.project_model import ProjectInfo, StoryBeam, StoryConfig, WallSegment, get_wall_height_on_story_beam_m, make_beam_full_id


@dataclass
class FullBuildingAnalysis:
    frame_bundles: Dict[str, FrameAnalysisBundle]       # Khóa: "Khung ngang X — Trục A", "Khung dọc Y — Trục 1"...
    all_beam_envelopes: List[BeamEnvelope]              # Toàn bộ Dầm chính + Dầm dọc + Dầm phụ (active=True)
    all_column_envelopes: List[ColumnEnvelope]          # Toàn bộ Cột duy nhất hợp nhất 2 phương X & Y
    all_support_envelopes: List[SupportReactionEnvelope]
    secondary_beam_loads: List[Dict[str, Any]] = field(default_factory=list)
    max_drift_x_mm: float = 0.0
    max_drift_y_mm: float = 0.0
    drift_limit_mm: float = 0.0
    summary_counts: Dict[str, int] = field(default_factory=dict)
    # Kiểm chứng chéo đồng bộ tổng tải chân cột giữa Tab 2 (Truyền tải) và Tab 3 (FEM)
    total_lt_base_N_des_kN: float = 0.0
    total_fem_base_N_uls1_x_kN: float = 0.0
    total_fem_base_N_uls1_y_kN: float = 0.0
    lt_vs_fem_diff_pct: float = 0.0
    all_neck_column_envelopes: List[ColumnEnvelope] = field(default_factory=list)
    all_tie_beam_envelopes: List[BeamEnvelope] = field(default_factory=list)
    foundation_neck_height_m: float = 0.0
    story_drift_x: List[StoryDriftCheck] = field(default_factory=list)
    story_drift_y: List[StoryDriftCheck] = field(default_factory=list)
    drift_x_ok: bool = True
    drift_y_ok: bool = True
    analysis_mode: str = "2D"
    space_frame_summary: Dict[str, Any] = field(default_factory=dict)
    beam_torsion_kNm: Dict[str, float] = field(default_factory=dict)
    space_frame_model: Dict[str, Any] = field(default_factory=dict)
    include_seismic: bool = False
    seismic_summary: Dict[str, Any] = field(default_factory=dict)
    modal_analysis: Dict[str, Any] = field(default_factory=dict)
    advanced_options: Dict[str, Any] = field(default_factory=dict)
    rsa_analysis: Dict[str, Any] = field(default_factory=dict)
    stability_summary: Dict[str, Any] = field(default_factory=dict)


def _find_dp_wall_segment(info: ProjectInfo, story: StoryConfig, beam: StoryBeam) -> WallSegment | None:
    """Tìm đoạn tường xây đặt trực tiếp trên dầm phụ DP (khớp theo beam_id hoặc label)."""
    for w in info.get_story_walls(story):
        w_dir = str(w.direction).upper()
        if w.beam_id and w.beam_id == beam.beam_id:
            return w
        if w_dir == "DP" and (w.axis_label == beam.label or w.axis_label == beam.beam_id):
            return w
    return None


def _analyze_secondary_beam(
    info: ProjectInfo,
    story: StoryConfig,
    s_idx: int,
    beam: StoryBeam,
    gamma_n: float,
    finishing_layers: List[SlabLayer] | None = None,
    lt_report: BuildingLoadTransferReport | None = None,
    use_wall_layout: bool = True,
) -> tuple[BeamEnvelope, Dict[str, Any]]:
    """
    Tính nội lực bao cho 1 Dầm phụ (DP...) đồng bộ 100% với Tab 2 (`build_bay_subpanels` & `classify_and_split_panel`):
    - Kể đầy đủ tải riêng ô sàn (`SlabLoadConfig`, Preset hoàn thiện), tường ngăn trên sàn, ô cầu thang & tải đặc biệt.
    - Kể đầy đủ tường xây trực tiếp trên dầm phụ DP (nếu có khai báo ở Bước 2).
    - Mô-men dùng UDL tương đương; lực cắt bảo toàn tối thiểu theo phản lực hình học từ Tab 2.
    """
    xs, ys = info.grid.x_coords_m, info.grid.y_coords_m
    mx = 0.5 * (beam.x1_m + beam.x2_m)
    my = 0.5 * (beam.y1_m + beam.y2_m)
    L = max(beam.length_m, 0.3)

    bay_ix = max(
        0,
        min(
            len(info.grid.x_spans_m) - 1,
            next((i for i in range(len(info.grid.x_spans_m)) if xs[i] - 1e-4 <= mx <= xs[i + 1] + 1e-4), 0),
        ),
    )
    bay_iy = max(
        0,
        min(
            len(info.grid.y_spans_m) - 1,
            next((j for j in range(len(info.grid.y_spans_m)) if ys[j] - 1e-4 <= my <= ys[j + 1] + 1e-4), 0),
        ),
    )

    bay_key = f"{bay_ix}-{bay_iy}"
    mode = info.get_bay_mode(story, bay_ix, bay_iy)
    sw_rect = info.get_stairwell_rect_in_bay(s_idx, bay_ix, bay_iy)
    is_horiz = abs(beam.y2_m - beam.y1_m) <= abs(beam.x2_m - beam.x1_m)
    active_all_edges = {b.beam_id for b in story.beams if b.active}
    custom_presets = info.finishing_presets or {}

    g_slab_u, q_slab_u = 0.0, 0.0
    sub_desc_parts: List[str] = []

    if mode != "Trống" or sw_rect is not None:
        bay_area = max(info.grid.x_spans_m[bay_ix] * info.grid.y_spans_m[bay_iy], 1e-6)
        sw_area = max(0.0, (sw_rect[2] - sw_rect[0]) * (sw_rect[3] - sw_rect[1])) if sw_rect is not None else 0.0
        rem_slab_area = 0.0 if mode in ("Trống", "Cầu thang") else max(0.0, bay_area - sw_area)

        slab_gd = slab_qd = 0.0
        if rem_slab_area > 1e-6:
            hs_bay = info.get_bay_thickness_mm(story, bay_ix, bay_iy)
            bay_cfg = info.get_bay_load_config(story, bay_key)
            panel_fin = resolve_finishing_layers_for_preset(bay_cfg.finishing_preset, custom_presets, finishing_layers)
            eff_usage = bay_cfg.usage_code if bay_cfg.usage_code else ("I1_SAN_THUONG" if mode == "Sân thượng" else story.usage)
            qk_ov = bay_cfg.qk_override_kN_m2 if bay_cfg.qk_override_kN_m2 >= 0.0 else None
            sl = calc_slab_loads(
                hs_bay,
                eff_usage,
                panel_fin,
                partition_load_kN_m2=bay_cfg.partition_equiv_kN_m2,
                extra_dead_kN_m2=bay_cfg.extra_dead_kN_m2,
                qk_override_kN_m2=qk_ov,
            )
            pw_res = calc_slab_partition_wall_equiv_load(info.get_bay_partition_walls(story, bay_key), rem_slab_area)
            slab_gd = sl["total_gd"] + pw_res["equiv_gd_kN_m2"]
            slab_qd = sl["qd"]

        # Tải đặc biệt đặt trên ô sàn (nếu có)
        spec_gd_m2 = 0.0
        spec_qd_m2 = 0.0
        for sp_ld in info.get_effective_special_loads():
            if sp_ld.story_index == s_idx and sp_ld.bay_key == bay_key:
                spec_gd_m2 += (max(0.0, float(sp_ld.gk_kN)) * float(sp_ld.gamma_f_g)) / bay_area
                spec_qd_m2 += (max(0.0, float(sp_ld.qk_kN)) * float(sp_ld.gamma_f_q)) / bay_area

        sw_dir = str(info.stairwell.span_direction or "Y").upper()
        sw_type_code = str(getattr(info.stairwell, "stair_type_code", "2_ve_chu_U") or "2_ve_chu_U")
        sw_dcn_span = ((sw_rect[2] - sw_rect[0]) if sw_dir == "Y" else (sw_rect[3] - sw_rect[1])) if sw_rect is not None else None
        st_ld = (
            calc_stairwell_plan_loads(
                story.height_m, info.stairwell, finishing_layers,
                well_area_m2=sw_area, well_span_dcn_m=sw_dcn_span,
            )
            if (sw_rect is not None and sw_area > 1e-6)
            else None
        )

        subpanels = build_bay_subpanels(info, story, bay_ix, bay_iy)
        for sp in subpanels:
            bot_ok = sp["bot_id"] in active_all_edges
            top_ok = sp["top_id"] in active_all_edges
            left_ok = sp["left_id"] in active_all_edges
            right_ok = sp["right_id"] in active_all_edges

            _, a_b, a_t, a_l, a_r = classify_and_split_panel(
                sp["lx_m"], sp["ly_m"], bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok
            )
            edge_area_map = {
                sp["bot_id"]: a_b,
                sp["top_id"]: a_t,
                sp["left_id"]: a_l,
                sp["right_id"]: a_r,
            }
            a_edge_std = edge_area_map.get(beam.beam_id, 0.0)
            a_tot_sp = a_b + a_t + a_l + a_r

            ov_a = (
                _rect_overlap_area(
                    sp["x0"], sp["y0"], sp["x1"], sp["y1"],
                    sw_rect[0], sw_rect[1], sw_rect[2], sw_rect[3],
                )
                if sw_rect is not None
                else 0.0
            )
            sp_rem = max(0.0, sp["area_m2"] - ov_a)
            got_load = False

            if a_edge_std > 1e-9 and a_tot_sp > 1e-9:
                all_four = bot_ok and top_ok and left_ok and right_ok
                if rem_slab_area > 1e-6 and sp_rem > 1e-9:
                    if all_four and ov_a <= 1e-9:
                        sp_par = sp["lx_m"] if is_horiz else sp["ly_m"]
                        sp_perp = sp["ly_m"] if is_horiz else sp["lx_m"]
                        len_ratio = sp_par / max(L, 1e-6)
                        ug_sp, _ = _split_slab_load_to_beam_and_col(slab_gd, sp_par, sp_perp)
                        uq_sp, _ = _split_slab_load_to_beam_and_col(slab_qd, sp_par, sp_perp)
                        g_slab_u += ug_sp * len_ratio
                        q_slab_u += uq_sp * len_ratio
                    else:
                        a_eff = a_edge_std * (sp_rem / a_tot_sp)
                        g_slab_u += (slab_gd * a_eff) / max(L, 1e-6)
                        q_slab_u += (slab_qd * a_eff) / max(L, 1e-6)
                    got_load = True

                if spec_gd_m2 > 0.0 or spec_qd_m2 > 0.0:
                    g_slab_u += (spec_gd_m2 * a_edge_std) / max(L, 1e-6)
                    q_slab_u += (spec_qd_m2 * a_edge_std) / max(L, 1e-6)
                    got_load = True

            if st_ld is not None and ov_a > 1e-9:
                _, st_b, st_t, st_l, st_r = _split_stairwell_region(
                    sp["lx_m"], sp["ly_m"], ov_a,
                    bot_ok=bot_ok, top_ok=top_ok, left_ok=left_ok, right_ok=right_ok,
                    span_direction=sw_dir, stair_type_code=sw_type_code,
                )
                st_edge_a = {
                    sp["bot_id"]: st_b, sp["top_id"]: st_t,
                    sp["left_id"]: st_l, sp["right_id"]: st_r,
                }.get(beam.beam_id, 0.0)

                if st_edge_a > 1e-9:
                    g_slab_u += (st_ld["total_gd"] * st_edge_a) / max(L, 1e-6)
                    q_slab_u += (st_ld["qd"] * st_edge_a) / max(L, 1e-6)
                    got_load = True

            if got_load:
                sp_perp = sp["ly_m"] if is_horiz else sp["lx_m"]
                sub_desc_parts.append(f"{sp_perp:.2f}m")

    # Tường xây trực tiếp trên dầm phụ DP (nếu có khai báo ở Bước 2)
    g_wall_des = 0.0
    wall_dp_note = ""
    if use_wall_layout:
        dp_w_seg = _find_dp_wall_segment(info, story, beam)
        if dp_w_seg is not None and dp_w_seg.thickness_mm > 0:
            h_w = get_wall_height_on_story_beam_m(info, s_idx, beam.h_mm, False, dp_w_seg.custom_height_m)
            wl = calc_wall_line_load(
                h_w,
                dp_w_seg.thickness_mm,
                brick_type=dp_w_seg.brick_type,
                opening_ratio=dp_w_seg.opening_ratio,
            )
            g_wall_des = round(wl["gd_kN_m"], 3)
            wall_dp_note = f" + Tường {dp_w_seg.thickness_mm}mm (H={h_w:.2f}m, cửa {int(dp_w_seg.opening_ratio * 100)}%)"

    # Đợt 106: Nếu thanh là Dầm console (DCX) hoặc Dầm môi (DM) thuộc ban công -> nhận đúng tải bản sàn & lan can
    from core.analysis.balcony_beam_load_transfer import compute_story_balcony_beam_loads

    bc_plan = compute_story_balcony_beam_loads(info, story, s_idx, finishing_layers=finishing_layers)
    bc_rec = bc_plan["by_beam_id"].get(beam.beam_id)
    g_rail_des = 0.0
    g_rail_std = 0.0
    g_slab_std_bc = 0.0
    q_slab_std_bc = 0.0
    bc_tip_p_des_3d = 0.0
    bc_tip_p_std_3d = 0.0
    bc_tip_p_2d_tot = 0.0
    if bc_rec is not None:
        g_slab_u += float(bc_rec["g_slab_des_kN_m"])
        q_slab_u += float(bc_rec["q_slab_des_kN_m"])
        g_rail_des = round(float(bc_rec["g_rail_des_kN_m"]), 3)
        g_rail_std = round(float(bc_rec["g_rail_std_kN_m"]), 3)
        g_slab_std_bc = round(float(bc_rec["g_slab_std_kN_m"]), 3)
        q_slab_std_bc = round(float(bc_rec["q_slab_std_kN_m"]), 3)
        bc_tip_p_des_3d = round(float(bc_rec["tip_p_dead_des_kN"]), 3)
        bc_tip_p_std_3d = round(float(bc_rec["tip_p_dead_std_kN"]), 3)
        bc_tip_p_2d_tot = round(
            (
                float(bc_rec["tip_p_dead_des_kN"])
                + float(bc_rec["tip_p_live_des_kN"])
                + float(bc_rec["dm_2d_tip_dead_des_kN"])
                + float(bc_rec["dm_2d_tip_live_des_kN"])
            ) * gamma_n,
            3,
        )
        if bc_rec.get("desc"):
            sub_desc_parts.append(str(bc_rec["desc"]))

    g_slab_u = round(g_slab_u, 3)
    q_slab_u = round(q_slab_u, 3)
    g_self = round((beam.b_mm / 1000.0) * (beam.h_mm / 1000.0) * 25.0 * 1.1, 3)
    w_tot = round((g_self + g_wall_des + g_slab_u + g_rail_des + q_slab_u) * gamma_n, 3)

    # Đối chiếu lực cắt tối thiểu với phản lực đầu dầm phụ từ Tab 2 (bảo đảm không nhỏ hơn tải hình học)
    v_lt_end = 0.0
    if lt_report is not None:
        for b_lt in lt_report.beam_items:
            if b_lt.story_index == s_idx and b_lt.beam_id == beam.beam_id:
                v_lt_end = float(b_lt.reaction_each_end_des_kN)
                break

    # Giải phóng liên kết đầu dầm (End Releases — Đợt 101): đồng bộ trực tiếp từ CAD sang nội lực Bước 3
    end_rel = str(getattr(beam, "end_release", "semi_fixed") or "semi_fixed")
    b_type_raw = str(getattr(beam, "beam_type", "Dầm phụ") or "Dầm phụ")
    if end_rel == "cantilever" or b_type_raw == "Dầm console":
        m_left_neg = round(w_tot * (L ** 2) / 2.0 + bc_tip_p_2d_tot * L, 2)
        m_right_neg = 0.0
        m_mid = 0.0
        v_max = round(max(w_tot * L + bc_tip_p_2d_tot, v_lt_end), 2)
        gov_combo = "ULS-1 (Dầm console — 1 đầu ngàm)"
        rel_note = "Console (1 đầu ngàm)"
    elif end_rel == "pin_pin":
        m_left_neg = 0.0
        m_right_neg = 0.0
        m_mid = round(w_tot * (L ** 2) / 8.0, 2)
        v_max = round(max(w_tot * L / 2.0, v_lt_end), 2)
        gov_combo = "ULS-1 (Dầm phụ — Khớp 2 đầu)"
        rel_note = "Khớp 2 đầu (Pin-Pin)"
    elif end_rel == "fixed_fixed":
        m_sup_fx = round(w_tot * (L ** 2) / 12.0, 2)
        m_left_neg = m_sup_fx
        m_right_neg = m_sup_fx
        m_mid = round(w_tot * (L ** 2) / 24.0, 2)
        v_max = round(max(w_tot * L / 2.0, v_lt_end), 2)
        gov_combo = "ULS-1 (Dầm phụ — Ngàm 2 đầu)"
        rel_note = "Ngàm 2 đầu (Fixed-Fixed)"
    else:
        # Dầm phụ 1 nhịp gác lên dầm chính b=200mm làm việc gần như tựa khớp đàn hồi (M_nhịp = wL²/8.5)
        m_sup_sf = round(w_tot * (L ** 2) / 16.0, 2)
        m_left_neg = m_sup_sf
        m_right_neg = m_sup_sf
        m_mid = round(w_tot * (L ** 2) / 8.5, 2)
        v_max = round(max(w_tot * L / 2.0, v_lt_end), 2)
        gov_combo = "ULS-1 (Dầm phụ)"
        rel_note = "Bán ngàm mặc định"

    full_id = make_beam_full_id(beam.label, s_idx)
    bay_lbl = (
        f"Ô ({info.grid.x_labels[bay_ix]}-{info.grid.x_labels[bay_ix + 1]})"
        f"×({info.grid.y_labels[bay_iy]}-{info.grid.y_labels[bay_iy + 1]})"
    )
    env = BeamEnvelope(
        member_id=full_id,
        story_name=story.name,
        span_m=L,
        b_mm=beam.b_mm,
        h_mm=beam.h_mm,
        M_left_neg_kNm=m_left_neg,
        M_right_neg_kNm=m_right_neg,
        M_mid_pos_kNm=m_mid,
        V_max_kN=v_max,
        governing_combo=gov_combo,
        beam_type="Dầm phụ",
        axis_label=bay_lbl,
        base_label=beam.label,
        active=beam.active,
    )
    strip_txt = ", ".join(sub_desc_parts) if sub_desc_parts else "Ô trống"
    detail = {
        "beam_id": full_id,
        "beam_type": "Dầm phụ",
        "end_release": end_rel,
        "story_name": story.name,
        "span_m": L,
        "section": f"{beam.b_mm}×{beam.h_mm}",
        "g_self_kN_m": g_self,
        "g_wall_kN_m": g_wall_des,
        "wall_desc": f"{b_type_raw} [{rel_note}] trong {bay_lbl} (dải sàn: {strip_txt}){wall_dp_note}",
        "g_slab_kN_m": g_slab_u,
        "g_rail_kN_m": g_rail_des,
        "g_rail_std_kN_m": g_rail_std,
        "g_slab_std_bc_kN_m": g_slab_std_bc,
        "q_slab_std_bc_kN_m": q_slab_std_bc,
        "bc_tip_p_des_kN": bc_tip_p_des_3d,
        "bc_tip_p_std_kN": bc_tip_p_std_3d,
        "is_balcony_beam_loaded": bool(bc_rec is not None),
        "g_total_TT_kN_m": round(g_self + g_wall_des + g_slab_u + g_rail_des, 3),
        "q_total_HT_kN_m": q_slab_u,
        "q_ULS1_kN_m": w_tot,
    }
    return env, detail


def _sum_frame_base_ry_uls1(bundle: FrameAnalysisBundle) -> float:
    """Tổng phản lực đứng tại các nút chân cột của 1 khung trong tổ hợp ULS-1."""
    sol = bundle.combo_solutions.get("ULS-1")
    if sol is None:
        return 0.0
    base_nids = [n.id for n in bundle.nodes if any(n.restraints)]
    return sum(sol.reactions[nid][1] for nid in base_nids if nid in sol.reactions)


def analyze_full_building(
    info: ProjectInfo,
    finishing_layers: List[SlabLayer] | None = None,
    include_wind: bool = True,
    use_wall_layout: bool = True,
    include_seismic: bool = False,
) -> FullBuildingAnalysis:
    """
    Phân tích toàn bộ hệ kết cấu công trình đồng bộ 100% với Tab 1 & Tab 2:
    - Tính 1 lần báo cáo truyền tải 4 cấp (`build_full_load_transfer_report`) làm nguồn tải chung.
    - Giải FEM 2D toàn bộ khung ngang phương X (trục A, B, C...) -> Toàn bộ Dầm chính (DC-...)
    - Giải FEM 2D toàn bộ khung dọc phương Y (trục 1, 2...) -> Toàn bộ Dầm dọc (DD-...)
    - Giải toàn bộ Dầm phụ (DP...) đồng bộ theo ô con, cầu thang, tải riêng & tường trên DP.
    - Hợp nhất nội lực bao 2 phương (Mx, My, Vx, Vy, N_std, N_max) cho Cột & Móng + đối chiếu bảo toàn Tab 2 ↔ Tab 3.
    """
    ensure_layouts_preserving_walls(info)
    pre = info.preliminary
    gamma_n = float(IMPORTANCE_FACTORS.get(info.importance_class, 1.0))

    lt_report = build_full_load_transfer_report(info, finishing_layers=finishing_layers) if use_wall_layout else None

    frame_bundles: Dict[str, FrameAnalysisBundle] = {}
    all_beams: List[BeamEnvelope] = []
    col_merged: Dict[str, ColumnEnvelope] = {}
    neck_merged: Dict[str, ColumnEnvelope] = {}
    all_tie_beams: List[BeamEnvelope] = []
    sup_merged: Dict[str, SupportReactionEnvelope] = {}

    max_drift_x = 0.0
    max_drift_y = 0.0
    _above_g_ba = float(info.get_basement_above_ground_m()) if hasattr(info, 'get_basement_above_ground_m') else 0.0
    drift_limit = round(((info.total_height_m + _above_g_ba) * 1000.0) / 500.0, 2)
    tot_fem_x_uls1 = 0.0
    tot_fem_y_uls1 = 0.0

    def _merge_col_list(target_map: Dict[str, ColumnEnvelope], env_list: List[ColumnEnvelope], dir_u: str, dir_tag: str) -> None:
        for c in env_list:
            if c.member_id not in target_map:
                target_map[c.member_id] = ColumnEnvelope(
                    member_id=c.member_id,
                    axis_label=c.axis_label,
                    story_name=c.story_name,
                    height_m=c.height_m,
                    b_mm=c.b_mm,
                    h_mm=c.h_mm,
                    N_max_kN=c.N_max_kN,
                    M_corr_Nmax_kNm=c.M_corr_Nmax_kNm,
                    M_max_kNm=c.M_max_kNm,
                    N_corr_Mmax_kN=c.N_corr_Mmax_kN,
                    V_max_kN=c.V_max_kN,
                    governing_combo=f"{c.governing_combo} ({dir_tag})",
                    Mx_max_kNm=c.Mx_max_kNm,
                    My_max_kNm=c.My_max_kNm,
                    N_corr_Mx_kN=c.N_corr_Mx_kN,
                    N_corr_My_kN=c.N_corr_My_kN,
                    Vx_max_kN=c.Vx_max_kN,
                    Vy_max_kN=c.Vy_max_kN,
                    N_lt_kN=c.N_lt_kN,
                    N_min_kN=c.N_min_kN,
                    M_corr_Nmin_kNm=c.M_corr_Nmin_kNm,
                )
            else:
                cur = target_map[c.member_id]
                if c.N_max_kN > cur.N_max_kN:
                    cur.N_max_kN = c.N_max_kN
                    cur.M_corr_Nmax_kNm = c.M_corr_Nmax_kNm
                if dir_u == "X":
                    cur.Mx_max_kNm = max(cur.Mx_max_kNm, c.Mx_max_kNm)
                    cur.N_corr_Mx_kN = c.N_corr_Mx_kN
                    cur.Vx_max_kN = max(cur.Vx_max_kN, c.Vx_max_kN)
                else:
                    cur.My_max_kNm = max(cur.My_max_kNm, c.My_max_kNm)
                    cur.N_corr_My_kN = c.N_corr_My_kN
                    cur.Vy_max_kN = max(cur.Vy_max_kN, c.Vy_max_kN)
                if c.M_max_kNm > cur.M_max_kNm:
                    cur.M_max_kNm = c.M_max_kNm
                    cur.N_corr_Mmax_kN = c.N_corr_Mmax_kN
                    cur.governing_combo = f"{c.governing_combo} ({dir_tag})"
                cur.V_max_kN = max(cur.V_max_kN, c.V_max_kN)
                if c.N_min_kN < cur.N_min_kN:
                    cur.N_min_kN = c.N_min_kN
                    cur.M_corr_Nmin_kNm = c.M_corr_Nmin_kNm
                if cur.N_lt_kN <= 0.0 and c.N_lt_kN > 0.0:
                    cur.N_lt_kN = c.N_lt_kN

    def _merge_columns_and_supports(bundle: FrameAnalysisBundle, dir_u: str, dir_tag: str) -> None:
        all_tie_beams.extend(bundle.tie_beam_envelopes)
        _merge_col_list(neck_merged, bundle.neck_column_envelopes, dir_u, dir_tag)
        for c in bundle.column_envelopes:
            if c.member_id not in col_merged:
                col_merged[c.member_id] = ColumnEnvelope(
                    member_id=c.member_id,
                    axis_label=c.axis_label,
                    story_name=c.story_name,
                    height_m=c.height_m,
                    b_mm=c.b_mm,
                    h_mm=c.h_mm,
                    N_max_kN=c.N_max_kN,
                    M_corr_Nmax_kNm=c.M_corr_Nmax_kNm,
                    M_max_kNm=c.M_max_kNm,
                    N_corr_Mmax_kN=c.N_corr_Mmax_kN,
                    V_max_kN=c.V_max_kN,
                    governing_combo=f"{c.governing_combo} ({dir_tag})",
                    Mx_max_kNm=c.Mx_max_kNm,
                    My_max_kNm=c.My_max_kNm,
                    N_corr_Mx_kN=c.N_corr_Mx_kN,
                    N_corr_My_kN=c.N_corr_My_kN,
                    Vx_max_kN=c.Vx_max_kN,
                    Vy_max_kN=c.Vy_max_kN,
                    N_lt_kN=c.N_lt_kN,
                    N_min_kN=c.N_min_kN,
                    M_corr_Nmin_kNm=c.M_corr_Nmin_kNm,
                )
            else:
                cur = col_merged[c.member_id]
                if c.N_max_kN > cur.N_max_kN:
                    cur.N_max_kN = c.N_max_kN
                    cur.M_corr_Nmax_kNm = c.M_corr_Nmax_kNm
                if dir_u == "X":
                    cur.Mx_max_kNm = max(cur.Mx_max_kNm, c.Mx_max_kNm)
                    cur.N_corr_Mx_kN = c.N_corr_Mx_kN
                    cur.Vx_max_kN = max(cur.Vx_max_kN, c.Vx_max_kN)
                else:
                    cur.My_max_kNm = max(cur.My_max_kNm, c.My_max_kNm)
                    cur.N_corr_My_kN = c.N_corr_My_kN
                    cur.Vy_max_kN = max(cur.Vy_max_kN, c.Vy_max_kN)
                if c.M_max_kNm > cur.M_max_kNm:
                    cur.M_max_kNm = c.M_max_kNm
                    cur.N_corr_Mmax_kN = c.N_corr_Mmax_kN
                    cur.governing_combo = f"{c.governing_combo} ({dir_tag})"
                cur.V_max_kN = max(cur.V_max_kN, c.V_max_kN)
                if c.N_min_kN < cur.N_min_kN:
                    cur.N_min_kN = c.N_min_kN
                    cur.M_corr_Nmin_kNm = c.M_corr_Nmin_kNm
                if cur.N_lt_kN <= 0.0 and c.N_lt_kN > 0.0:
                    cur.N_lt_kN = c.N_lt_kN

        for r in bundle.support_envelopes:
            if r.axis_label not in sup_merged:
                sup_merged[r.axis_label] = SupportReactionEnvelope(
                    node_id=r.node_id,
                    axis_label=r.axis_label,
                    N_max_kN=r.N_max_kN,
                    M_max_kNm=r.M_max_kNm,
                    H_max_kN=r.H_max_kN,
                    governing_combo=f"{r.governing_combo} ({dir_tag})",
                    N_std_kN=r.N_std_kN,
                    Mx_max_kNm=r.Mx_max_kNm,
                    My_max_kNm=r.My_max_kNm,
                    Hx_max_kN=r.Hx_max_kN,
                    Hy_max_kN=r.Hy_max_kN,
                    Mx_std_kNm=r.Mx_std_kNm,
                    My_std_kNm=r.My_std_kNm,
                    N_lt_std_kN=r.N_lt_std_kN,
                    N_lt_des_kN=r.N_lt_des_kN,
                    N_min_kN=r.N_min_kN,
                )
            else:
                cur_r = sup_merged[r.axis_label]
                if r.N_max_kN > cur_r.N_max_kN:
                    cur_r.N_max_kN = r.N_max_kN
                    cur_r.governing_combo = f"{r.governing_combo} ({dir_tag})"
                cur_r.N_std_kN = max(cur_r.N_std_kN, r.N_std_kN)
                if dir_u == "X":
                    cur_r.Mx_max_kNm = max(cur_r.Mx_max_kNm, r.Mx_max_kNm)
                    cur_r.Hx_max_kN = max(cur_r.Hx_max_kN, r.Hx_max_kN)
                    cur_r.Mx_std_kNm = max(cur_r.Mx_std_kNm, r.Mx_std_kNm)
                else:
                    cur_r.My_max_kNm = max(cur_r.My_max_kNm, r.My_max_kNm)
                    cur_r.Hy_max_kN = max(cur_r.Hy_max_kN, r.Hy_max_kN)
                    cur_r.My_std_kNm = max(cur_r.My_std_kNm, r.My_std_kNm)
                cur_r.M_max_kNm = max(cur_r.Mx_max_kNm, cur_r.My_max_kNm)
                cur_r.H_max_kN = max(cur_r.Hx_max_kN, cur_r.Hy_max_kN)
                if cur_r.N_lt_std_kN <= 0.0 and r.N_lt_std_kN > 0.0:
                    cur_r.N_lt_std_kN = r.N_lt_std_kN
                cur_r.N_min_kN = min(cur_r.N_min_kN, r.N_min_kN)
                if cur_r.N_lt_des_kN <= 0.0 and r.N_lt_des_kN > 0.0:
                    cur_r.N_lt_des_kN = r.N_lt_des_kN

    from models.project_model import get_effective_tie_beam_dims
    _dk_b_eff, _dk_h_eff = get_effective_tie_beam_dims(info)

    # 1. Giải toàn bộ Khung ngang phương X (trục A, B, C...) -> Toàn bộ Dầm chính (DC-...)
    for iy, y_lbl in enumerate(info.grid.y_labels):
        cfg_x = FrameBuildConfig(
            direction="X",
            axis_index=iy,
            slab_thickness_mm=pre.slab_h_mm,
            beam_b_mm=pre.main_beam_b_mm,
            beam_h_mm=pre.main_beam_h_mm,
            col_b_mm=pre.col_b_mm,
            col_h_mm=pre.col_h_mm,
            include_wind=include_wind,
            use_wall_layout=use_wall_layout,
            include_seismic=include_seismic,
            use_story_sections=True,
            tie_beam_b_mm=_dk_b_eff,
            tie_beam_h_mm=_dk_h_eff,
        )
        b_x = analyze_townhouse_frame(info, cfg_x, finishing_layers=finishing_layers, lt_report=lt_report)
        frame_bundles[f"Khung ngang X — Trục {y_lbl}"] = b_x
        max_drift_x = max(max_drift_x, b_x.max_wind_drift_mm)
        tot_fem_x_uls1 += _sum_frame_base_ry_uls1(b_x)
        all_beams.extend(bm for bm in b_x.beam_envelopes if bm.active)
        _merge_columns_and_supports(b_x, "X", f"Khung X-{y_lbl}")

    # 2. Giải toàn bộ Khung dọc phương Y (trục 1, 2...) -> Toàn bộ Dầm dọc (DD-...)
    for ix, x_lbl in enumerate(info.grid.x_labels):
        cfg_y = FrameBuildConfig(
            direction="Y",
            axis_index=ix,
            slab_thickness_mm=pre.slab_h_mm,
            beam_b_mm=pre.sec_beam_b_mm,
            beam_h_mm=pre.sec_beam_h_mm,
            col_b_mm=pre.col_b_mm,
            col_h_mm=pre.col_h_mm,
            include_wind=include_wind,
            use_wall_layout=use_wall_layout,
            include_seismic=include_seismic,
            use_story_sections=True,
            tie_beam_b_mm=_dk_b_eff,
            tie_beam_h_mm=_dk_h_eff,
        )
        b_y = analyze_townhouse_frame(info, cfg_y, finishing_layers=finishing_layers, lt_report=lt_report)
        frame_bundles[f"Khung dọc Y — Trục {x_lbl}"] = b_y
        max_drift_y = max(max_drift_y, b_y.max_wind_drift_mm)
        tot_fem_y_uls1 += _sum_frame_base_ry_uls1(b_y)
        all_beams.extend(bm for bm in b_y.beam_envelopes if bm.active)
        _merge_columns_and_supports(b_y, "Y", f"Khung Y-{x_lbl}")

    # 3. Giải toàn bộ Dầm phụ (DP...) trên mặt bằng từng tầng
    sec_loads: List[Dict[str, Any]] = []
    for s_idx, story in enumerate(info.stories):
        for bm in story.beams:
            if bm.is_secondary and bm.active:
                env_dp, det_dp = _analyze_secondary_beam(
                    info,
                    story,
                    s_idx,
                    bm,
                    gamma_n,
                    finishing_layers=finishing_layers,
                    lt_report=lt_report,
                    use_wall_layout=use_wall_layout,
                )
                all_beams.append(env_dp)
                sec_loads.append(det_dp)

    story_rank = {s.name: idx for idx, s in enumerate(info.stories)}
    type_rank = {"Dầm chính": 0, "Dầm dọc": 1, "Dầm phụ": 2}
    all_beams.sort(key=lambda b: (story_rank.get(b.story_name, 99), type_rank.get(b.beam_type, 9), b.member_id))

    all_cols = list(col_merged.values())
    all_cols.sort(key=lambda c: (story_rank.get(c.story_name, 99), c.axis_label))
    all_necks = sorted(neck_merged.values(), key=lambda c: c.axis_label)
    all_tie_beams.sort(key=lambda b: b.member_id)
    neck_h_eff = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))

    all_sups = list(sup_merged.values())
    all_sups.sort(key=lambda r: r.axis_label)

    tot_lt_des = round(lt_report.total_at_t1_cols_des_kN, 2) if lt_report is not None else 0.0
    tot_fem_x_r = round(tot_fem_x_uls1, 2)
    tot_fem_y_r = round(tot_fem_y_uls1, 2)
    diff_pct = (
        round(
            max(abs(tot_fem_x_r - tot_lt_des), abs(tot_fem_y_r - tot_lt_des))
            / max(tot_lt_des, 1e-6)
            * 100.0,
            3,
        )
        if tot_lt_des > 0.0
        else 0.0
    )

    unique_col_secs = sorted({(c.b_mm, c.h_mm) for c in all_cols})
    counts = {
        "n_frames_x": len(info.grid.y_labels),
        "n_frames_y": len(info.grid.x_labels),
        "n_main_beams": sum(1 for b in all_beams if b.beam_type == "Dầm chính"),
        "n_long_beams": sum(1 for b in all_beams if b.beam_type == "Dầm dọc"),
        "n_sec_beams": sum(1 for b in all_beams if b.beam_type == "Dầm phụ"),
        "n_columns": len(all_cols),
        "n_unique_col_sections": len(unique_col_secs),
        "n_neck_columns": len(all_necks),
        "n_tie_beams": len(all_tie_beams),
    }

    x_bundles = [b for b in frame_bundles.values() if b.config.direction.upper() == "X"]
    y_bundles = [b for b in frame_bundles.values() if b.config.direction.upper() == "Y"]
    best_drift_x = (
        max(x_bundles, key=lambda b: b.max_wind_drift_mm).story_drift_checks if x_bundles else []
    )
    best_drift_y = (
        max(y_bundles, key=lambda b: b.max_wind_drift_mm).story_drift_checks if y_bundles else []
    )

    eq_sum_2d: Dict[str, Any] = {}
    if include_seismic:
        eq_x_b = [b.seismic_summary for b in x_bundles if getattr(b, "seismic_summary", None)]
        eq_y_b = [b.seismic_summary for b in y_bundles if getattr(b, "seismic_summary", None)]
        gov_x = max(eq_x_b, key=lambda d: float(d.get("max_dr_nu_ratio", 0.0))) if eq_x_b else {}
        gov_y = max(eq_y_b, key=lambda d: float(d.get("max_dr_nu_ratio", 0.0))) if eq_y_b else {}
        eq_sum_2d = {
            "enabled": True,
            "mode": "2D",
            "Fb_X_kN": float(gov_x.get("base_shear_Fb_kN", 0.0)),
            "Fb_Y_kN": float(gov_y.get("base_shear_Fb_kN", 0.0)),
            "T1_X_s": float(gov_x.get("T1_s", 0.0)),
            "T1_Y_s": float(gov_y.get("T1_s", 0.0)),
            "Sd_X_g": float(gov_x.get("Sd_T1_g", 0.0)),
            "Sd_Y_g": float(gov_y.get("Sd_T1_g", 0.0)),
            "q_factor": float(gov_x.get("q_factor", gov_y.get("q_factor", 3.0))),
            "check_X": gov_x,
            "check_Y": gov_y,
            "max_dr_nu_ratio": max(float(gov_x.get("max_dr_nu_ratio", 0.0)), float(gov_y.get("max_dr_nu_ratio", 0.0))),
            "limit_ratio": float(gov_x.get("limit_ratio", 0.005)),
            "drift_ok": bool(gov_x.get("drift_ok", True)) and bool(gov_y.get("drift_ok", True)),
            "max_theta": max(float(gov_x.get("max_theta", 0.0)), float(gov_y.get("max_theta", 0.0))),
            "pdelta_ok": bool(gov_x.get("pdelta_ok", True)) and bool(gov_y.get("pdelta_ok", True)),
        }

    return FullBuildingAnalysis(
        frame_bundles=frame_bundles,
        all_beam_envelopes=all_beams,
        all_column_envelopes=all_cols,
        all_support_envelopes=all_sups,
        secondary_beam_loads=sec_loads,
        max_drift_x_mm=round(max_drift_x, 2),
        max_drift_y_mm=round(max_drift_y, 2),
        drift_limit_mm=drift_limit,
        summary_counts=counts,
        total_lt_base_N_des_kN=tot_lt_des,
        total_fem_base_N_uls1_x_kN=tot_fem_x_r,
        total_fem_base_N_uls1_y_kN=tot_fem_y_r,
        lt_vs_fem_diff_pct=diff_pct,
        all_neck_column_envelopes=all_necks,
        all_tie_beam_envelopes=all_tie_beams,
        foundation_neck_height_m=neck_h_eff,
        story_drift_x=best_drift_x,
        story_drift_y=best_drift_y,
        drift_x_ok=(round(max_drift_x, 2) <= drift_limit + 1e-4) and all(d.ok for d in best_drift_x),
        drift_y_ok=(round(max_drift_y, 2) <= drift_limit + 1e-4) and all(d.ok for d in best_drift_y),
        include_seismic=bool(include_seismic),
        seismic_summary=eq_sum_2d,
        advanced_options={
            "enable_timoshenko_rigid_zones": bool(getattr(info, "enable_timoshenko_rigid_zones", False)),
            "rigid_zone_factor": float(getattr(info, "rigid_zone_factor", 0.50) or 0.50),
            "enable_seismic_rsa_cqc": bool(getattr(info, "enable_seismic_rsa_cqc", False)),
            "rsa_combination_rule": str(getattr(info, "rsa_combination_rule", "CQC") or "CQC"),
            "rsa_damping_ratio": float(getattr(info, "rsa_damping_ratio", 0.05) or 0.05),
            "enable_global_stability_check": bool(getattr(info, "enable_global_stability_check", False)),
        },
        stability_summary=(
            __import__("core.analysis.advanced_fem_mechanics", fromlist=["evaluate_global_stability"]).evaluate_global_stability(
                info=info,
                finishing_layers=finishing_layers,
                lt_report=lt_report,
                include_wind=bool(include_wind),
                include_seismic=bool(include_seismic),
            )
            if bool(getattr(info, "enable_global_stability_check", False))
            else {}
        ),
    )