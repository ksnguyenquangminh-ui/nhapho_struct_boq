# _patch_audit_batch4.py
# Batch 4: 2D substructure elevation basement walls/bottom slab + 3D Status Map CH fix + full label sync
from __future__ import annotations

import ast
import datetime
import py_compile
import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path.cwd()
TS = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
BACKUP_DIR = ROOT / "_archive_backups" / f"audit_batch4_{TS}"


def read_utf8(rel_path: str) -> str:
    return (ROOT / rel_path).read_text(encoding="utf-8")


def write_utf8_nobom(rel_path: str, content: str) -> None:
    fp = ROOT / rel_path
    if fp.exists():
        dst = BACKUP_DIR / rel_path
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fp, dst)
    ast.parse(content, filename=rel_path)
    fp.parent.mkdir(parents=True, exist_ok=True)
    with fp.open("w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    py_compile.compile(str(fp), doraise=True)
    print(f"[OK] Patched & verified: {rel_path}")


def replace_once(src: str, old: str, new: str, tag: str) -> str:
    cnt = src.count(old)
    if cnt != 1:
        raise RuntimeError(f"[{tag}] Expected exactly 1 occurrence of anchor, found {cnt}")
    return src.replace(old, new, 1)


# =============================================================================
# 1. models/project_model.py — Add get_sub_column_role_labels()
# =============================================================================
pm_path = "models/project_model.py"
pm_src = read_utf8(pm_path)
if "def get_sub_column_role_labels(" not in pm_src:
    pm_anchor = """        if df_raw > ch_m + 0.40:
            return max(0.60, round(df_raw - ch_m, 3))
        return round(min(max(0.60, df_raw), max(0.90, tb_m + 0.65)), 3)"""
    pm_new = pm_anchor + """

    def get_sub_column_role_labels(self) -> Dict[str, Any]:
        \"\"\"Trả về bộ nhãn chuẩn đồng bộ giữa Cổ móng (khi không hầm) và Cột Tầng hầm / Bán hầm (khi bật hầm).\"\"\"
        elevs = self.get_basement_elevations()
        if elevs.get("enabled"):
            mode_lbl = str(elevs.get("label", "Tầng hầm"))
            ch_m = float(elevs.get("clear_height_m", 2.40) or 2.40)
            tb_m = float(elevs.get("bottom_slab_m", 0.30) or 0.30)
            return {
                "is_basement": True,
                "mode_label": mode_lbl,
                "col_label": f"Cột {mode_lbl}",
                "code_prefix": "CH",
                "height_sym": "H_hầm",
                "height_m": ch_m,
                "bottom_slab_m": tb_m,
                "plinth_label": "Dầm nắp hầm / Đà kiềng",
            }
        nh_m = max(0.0, round(float(getattr(self.soil, "foundation_neck_height_m", 0.0) or 0.0), 3))
        return {
            "is_basement": False,
            "mode_label": "Cổ móng",
            "col_label": "Cổ móng",
            "code_prefix": "CM",
            "height_sym": "H_cổ",
            "height_m": nh_m,
            "bottom_slab_m": 0.0,
            "plinth_label": "Đà kiềng",
        }"""
    pm_src = replace_once(pm_src, pm_anchor, pm_new, "project_model role labels")
    write_utf8_nobom(pm_path, pm_src)
else:
    print("[SKIP] models/project_model.py already has get_sub_column_role_labels")


# =============================================================================
# 2. utils/layered_plan_substructure.py — Draw retaining walls, bottom slab & GL on 2D elevation
# =============================================================================
lps_path = "utils/layered_plan_substructure.py"
lps_src = read_utf8(lps_path)
if "basement_info: Optional[Dict[str, Any]] = None" not in lps_src:
    lps_src = replace_once(
        lps_src,
        """    show_plinth_beams: bool = True,
    height: int = 580,
) -> go.Figure:""",
        """    show_plinth_beams: bool = True,
    height: int = 580,
    basement_info: Optional[Dict[str, Any]] = None,
) -> go.Figure:""",
        "layered_plan_substructure elev signature",
    )
    lps_src = replace_once(
        lps_src,
        """    z_lvl1 = float(resolved.z_plinth_m)          # ±0.000
    neck_h = float(resolved.neck_column_height_m) # = Df
    z_top_fnd = float(resolved.z_tie_m)          # -H_cổ = -Df
    col_stub_top = z_lvl1 + 0.85""",
        """    z_lvl1 = float(resolved.z_plinth_m)          # ±0.000
    neck_h = float(resolved.neck_column_height_m) # = Df (hoặc H_hầm + t_đáy khi bật hầm)
    z_top_fnd = float(resolved.z_tie_m)          # -H_cổ = -Df (hoặc -(H_hầm + t_đáy))
    col_stub_top = z_lvl1 + 0.85

    has_bm = bool(isinstance(basement_info, dict) and basement_info.get("enabled"))
    bm_lbl = str((basement_info or {}).get("label", "Tầng hầm")) if has_bm else "Cổ cột"
    bm_clear_h = float((basement_info or {}).get("clear_height_m", 2.40) or 2.40) if has_bm else 0.0
    bm_bot_t = float((basement_info or {}).get("bottom_slab_m", 0.30) or 0.30) if has_bm else 0.0
    bm_wall_t = max(0.20, float((basement_info or {}).get("wall_thick_m", 0.25) or 0.25)) if has_bm else 0.0
    bm_above_g = max(0.0, float((basement_info or {}).get("above_ground_m", 0.0) or 0.0)) if has_bm else 0.0
    z_bm_floor = round(z_lvl1 - bm_clear_h, 4) if has_bm else z_top_fnd
    z_bm_bot = round(z_bm_floor - bm_bot_t, 4) if has_bm else z_top_fnd
    z_gl_natural = round(z_lvl1 - bm_above_g, 4) if (has_bm and bm_above_g > 0.05) else z_lvl1""",
        "layered_plan_substructure elev basement params",
    )
    lps_src = replace_once(
        lps_src,
        """            # Cổ cột từ đỉnh móng (-H_cổ) lên cốt ±0.000
            if neck_h > 1e-6:
                _add_rect(
                    fig,
                    sc - cw / 2.0,
                    z_top_fnd,
                    sc + cw / 2.0,
                    z_lvl1,
                    line_color="#A5D8FF",
                    fill_color="rgba(77, 171, 247, 0.45)",
                    line_width=1.6,
                    hover=f"Cổ cột {fname}: H_cổ = Df = {neck_h:.2f} m",
                    layer_tag="neck_column",
                )""",
        """            # Cột Tầng hầm (từ mặt sàn hầm lên ±0.000) HOẶC Cổ cột (từ đỉnh móng lên ±0.000)
            if neck_h > 1e-6:
                _col_z_bot = z_bm_floor if has_bm else z_top_fnd
                _col_hover = (
                    f"Cột {bm_lbl} (CH) tại {fname}: H_hầm = {bm_clear_h:.2f} m ({_fmt_elev(_col_z_bot)} → ±0.000 m)"
                    if has_bm
                    else f"Cổ cột {fname}: H_cổ = Df = {neck_h:.2f} m"
                )
                _add_rect(
                    fig,
                    sc - cw / 2.0,
                    _col_z_bot,
                    sc + cw / 2.0,
                    z_lvl1,
                    line_color="#F472B6" if has_bm else "#A5D8FF",
                    fill_color="rgba(244, 114, 182, 0.35)" if has_bm else "rgba(77, 171, 247, 0.45)",
                    line_width=1.7 if has_bm else 1.6,
                    hover=_col_hover,
                    layer_tag="neck_column",
                )""",
        "layered_plan_substructure elev column rect",
    )
    lps_src = replace_once(
        lps_src,
        """    # 5. VẼ GIẰNG MÓNG TRÊN MẶT ĐỨNG (Đỉnh tại z_tie = -H_cổ)""",
        """    # 4b. VẼ TƯỜNG CHẮN ĐẤT BTCT + BẢN ĐÁY HẦM + MẶT ĐẤT TỰ NHIÊN (KHI BẬT BÁN HẦM / TẦNG HẦM)
    if has_bm:
        # Bản đáy hầm chống thấm trải suốt từ mép ngoài vách trái sang mép ngoài vách phải
        _add_rect(
            fig,
            s_min - bm_wall_t,
            z_bm_bot,
            s_max + bm_wall_t,
            z_bm_floor,
            line_color="#C084FC",
            fill_color="rgba(168, 85, 247, 0.28)",
            line_width=2.0,
            name=f"Bản đáy {bm_lbl} (dày {int(round(bm_bot_t * 1000))}mm)",
            hover=f"Bản đáy {bm_lbl} BTCT chống thấm dày {int(round(bm_bot_t * 1000))} mm | Cos {_fmt_elev(z_bm_bot)} → {_fmt_elev(z_bm_floor)} m",
            layer_tag="basement_bottom_slab",
            showlegend=True,
            legendgroup="basement_slab",
        )
        # 2 tường chắn đất biên trái & phải
        _wall_leg = False
        for _wx0, _wx1, _wside in (
            (s_min - bm_wall_t, s_min, "trái"),
            (s_max, s_max + bm_wall_t, "phải"),
        ):
            _add_rect(
                fig,
                _wx0,
                z_bm_floor,
                _wx1,
                z_lvl1,
                line_color="#E879F9",
                fill_color="rgba(217, 70, 239, 0.30)",
                line_width=2.0,
                name=f"Tường chắn đất {bm_lbl} (dày {int(round(bm_wall_t * 1000))}mm)",
                hover=f"Tường chắn đất biên {_wside} dày {int(round(bm_wall_t * 1000))} mm | H = {bm_clear_h:.2f} m",
                layer_tag="basement_retaining_wall",
                showlegend=not _wall_leg,
                legendgroup="basement_wall",
            )
            _wall_leg = True
        fig.add_annotation(
            x=(s_min + s_max) / 2.0,
            y=(z_bm_floor + z_bm_bot) / 2.0,
            text=f"<b>BẢN ĐÁY {bm_lbl.upper()} (t={int(round(bm_bot_t * 1000))}mm)</b>",
            showarrow=False,
            font=dict(size=9.5, color="#F3E8FF", family="Consolas, monospace"),
            bgcolor="rgba(11,15,20,0.82)",
        )
        # Đường nét đứt mặt sàn hầm
        fig.add_trace(
            go.Scatter(
                x=[left_ext, right_ext],
                y=[z_bm_floor, z_bm_floor],
                mode="lines",
                line=dict(color="rgba(217, 70, 239, 0.55)", width=1.1, dash="dash"),
                hoverinfo="skip",
                showlegend=False,
                meta={"layer": "level_line"},
            )
        )
        # Đường mặt đất tự nhiên cho Bán hầm nổi
        if bm_above_g > 0.05:
            fig.add_trace(
                go.Scatter(
                    x=[left_ext, s_min - bm_wall_t, None, s_max + bm_wall_t, right_ext],
                    y=[z_gl_natural, z_gl_natural, None, z_gl_natural, z_gl_natural],
                    mode="lines",
                    line=dict(color="#86EFAC", width=1.6, dash="longdashdot"),
                    name=f"Mặt đất tự nhiên ({_fmt_elev(z_gl_natural)} m)",
                    hoverinfo="skip",
                    showlegend=True,
                    meta={"layer": "ground_line"},
                )
            )

    # 5. VẼ GIẰNG MÓNG TRÊN MẶT ĐỨNG (Đỉnh tại z_tie = -H_cổ)""",
        "layered_plan_substructure elev basement walls & slab",
    )
    lps_src = replace_once(
        lps_src,
        """                name=f"Đà kiềng ({_fmt_elev(z_lvl1)})",
                hover=f"{p.name}: {p.b_mm}×{p.h_mm} mm | Đỉnh {_fmt_elev(z_lvl1)} m",""",
        """                name=f"{'Dầm nắp hầm / ĐK' if has_bm else 'Đà kiềng'} ({_fmt_elev(z_lvl1)})",
                hover=f"{p.name}: {p.b_mm}×{p.h_mm} mm | Đỉnh {_fmt_elev(z_lvl1)} m",""",
        "layered_plan_substructure elev plinth legend",
    )
    lps_src = replace_once(
        lps_src,
        """    # 7. MỐC CAO ĐỘ TAM GIÁC TCVN (BÊN PHẢI) & DIM CHIỀU SÂU CHÔN MÓNG Df = H_cổ (BÊN TRÁI)
    x_mark = s_max + max(0.75, span_total * 0.08)
    _add_elev_triangle_marker(fig, x_mark, z_lvl1, f"{_fmt_elev(z_lvl1)} (Tầng 1 / ĐK)", "#FFA94D", align_left=True)
    if neck_h > 1e-6:
        _add_elev_triangle_marker(fig, x_mark, z_top_fnd, f"{_fmt_elev(z_top_fnd)} (Đỉnh Móng / GM)", "#38D9A9", align_left=True)
    if show_foundations:
        _add_elev_triangle_marker(fig, x_mark, z_bot_fnd_ref, f"{_fmt_elev(z_bot_fnd_ref)} (Đáy Móng)", "#CED4DA", align_left=True)

    # Dim đứng bên trái: Df = H_cổ và Hm
    x_dim_v = s_min - max(0.95, span_total * 0.11)
    vx_d, vy_d = [], []
    if neck_h > 1e-6:
        vx_d.extend([x_dim_v, x_dim_v, None, x_dim_v - tick, x_dim_v + tick, None, x_dim_v - tick, x_dim_v + tick, None])
        vy_d.extend([z_top_fnd, z_lvl1, None, z_lvl1 - tick, z_lvl1 + tick, None, z_top_fnd - tick, z_top_fnd + tick, None])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_lvl1 + z_top_fnd) / 2.0,
            text=f"Df=H_cổ={int(round(neck_h * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color="#74C0FC", family="Consolas, monospace"),
        )""",
        """    # 7. MỐC CAO ĐỘ TAM GIÁC TCVN (BÊN PHẢI) & DIM CHIỀU SÂU (BÊN TRÁI)
    x_mark = s_max + max(0.75, span_total * 0.08)
    _add_elev_triangle_marker(
        fig,
        x_mark,
        z_lvl1,
        f"{_fmt_elev(z_lvl1)} ({'Nắp hầm / Tầng 1' if has_bm else 'Tầng 1 / ĐK'})",
        "#FFA94D",
        align_left=True,
    )
    if has_bm:
        _add_elev_triangle_marker(fig, x_mark, z_bm_floor, f"{_fmt_elev(z_bm_floor)} (Mặt sàn {bm_lbl})", "#E879F9", align_left=True)
    if neck_h > 1e-6:
        _add_elev_triangle_marker(
            fig,
            x_mark,
            z_top_fnd,
            f"{_fmt_elev(z_top_fnd)} ({'Đáy hầm / Đỉnh Móng' if has_bm else 'Đỉnh Móng / GM'})",
            "#38D9A9",
            align_left=True,
        )
    if show_foundations:
        _add_elev_triangle_marker(fig, x_mark, z_bot_fnd_ref, f"{_fmt_elev(z_bot_fnd_ref)} (Đáy Móng)", "#CED4DA", align_left=True)

    # Dim đứng bên trái: H_hầm + t_đáy (khi có hầm) HOẶC Df = H_cổ, và Hm
    x_dim_v = s_min - max(0.95, span_total * 0.11)
    vx_d, vy_d = [], []
    if has_bm:
        vx_d.extend([
            x_dim_v, x_dim_v, None,
            x_dim_v - tick, x_dim_v + tick, None,
            x_dim_v - tick, x_dim_v + tick, None,
            x_dim_v - tick, x_dim_v + tick, None,
        ])
        vy_d.extend([
            z_bm_bot, z_lvl1, None,
            z_lvl1 - tick, z_lvl1 + tick, None,
            z_bm_floor - tick, z_bm_floor + tick, None,
            z_bm_bot - tick, z_bm_bot + tick, None,
        ])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_lvl1 + z_bm_floor) / 2.0,
            text=f"H_hầm={int(round(bm_clear_h * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color="#F472B6", family="Consolas, monospace"),
        )
    elif neck_h > 1e-6:
        vx_d.extend([x_dim_v, x_dim_v, None, x_dim_v - tick, x_dim_v + tick, None, x_dim_v - tick, x_dim_v + tick, None])
        vy_d.extend([z_top_fnd, z_lvl1, None, z_lvl1 - tick, z_lvl1 + tick, None, z_top_fnd - tick, z_top_fnd + tick, None])
        fig.add_annotation(
            x=x_dim_v - 0.18,
            y=(z_lvl1 + z_top_fnd) / 2.0,
            text=f"Df=H_cổ={int(round(neck_h * 1000))}",
            textangle=-90,
            showarrow=False,
            font=dict(size=9.5, color="#74C0FC", family="Consolas, monospace"),
        )""",
        "layered_plan_substructure elev markers & dim",
    )
    lps_src = replace_once(
        lps_src,
        """    title_elev = f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m" """,
        """    title_elev = (
        f"MẶT ĐỨNG PHẦN NGẦM & {bm_lbl.upper()} — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | H_hầm = {bm_clear_h:.2f} m • Đáy hầm = {_fmt_elev(z_bm_bot)} m"
        if has_bm
        else f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m"
    )""",
        "layered_plan_substructure elev title",
    ) if '    title_elev = f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m" ' in lps_src else replace_once(
        lps_src,
        '    title_elev = f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m"',
        '    title_elev = (\n        f"MẶT ĐỨNG PHẦN NGẦM & {bm_lbl.upper()} — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | H_hầm = {bm_clear_h:.2f} m • Đáy hầm = {_fmt_elev(z_bm_bot)} m"\n        if has_bm\n        else f"MẶT ĐỨNG PHẦN NGẦM — TRỤC {axis_label} (PHƯƠNG {cut_dir}) | Df = H_cổ = {neck_h:.2f} m"\n    )',
        "layered_plan_substructure elev title",
    )
    write_utf8_nobom(lps_path, lps_src)
else:
    print("[SKIP] utils/layered_plan_substructure.py already patched")


# =============================================================================
# 3. ui/components/p1_substructure_tab.py — Pass basement_info to elevation plot
# =============================================================================
p1s_path = "ui/components/p1_substructure_tab.py"
p1s_src = read_utf8(p1s_path)
if "basement_info=" not in p1s_src:
    p1s_src = replace_once(
        p1s_src,
        """        if is_elev_mode:
            fig_cad = plot_substructure_elevation_2d(
                x_spans=grid.x_spans_m,
                y_spans=grid.y_spans_m,
                resolved=resolved,
                foundations=foundations_cad,
                cut_direction=cut_dir,
                cut_axis_label=cut_axis,
                x_labels=grid.x_labels,
                y_labels=grid.y_labels,
                show_foundations=show_fnd,
                show_tie_beams=show_tie,
                show_plinth_beams=show_dk,
                height=640,
            )""",
        """        if is_elev_mode:
            _bm_el_info = None
            if hasattr(info, "get_basement_elevations"):
                _bm_raw_e = info.get_basement_elevations()
                if _bm_raw_e.get("enabled"):
                    _bm_el_info = dict(_bm_raw_e)
                    _bm_el_info["wall_thick_m"] = max(0.20, float(getattr(info.basement, "wall_thick_mm", 250) or 250) / 1000.0)
                    _bm_el_info["above_ground_m"] = float(info.get_basement_above_ground_m()) if hasattr(info, "get_basement_above_ground_m") else 0.0
            fig_cad = plot_substructure_elevation_2d(
                x_spans=grid.x_spans_m,
                y_spans=grid.y_spans_m,
                resolved=resolved,
                foundations=foundations_cad,
                cut_direction=cut_dir,
                cut_axis_label=cut_axis,
                x_labels=grid.x_labels,
                y_labels=grid.y_labels,
                show_foundations=show_fnd,
                show_tie_beams=show_tie,
                show_plinth_beams=show_dk,
                height=640,
                basement_info=_bm_el_info,
            )""",
        "p1_substructure_tab pass basement_info",
    )
    write_utf8_nobom(p1s_path, p1s_src)
else:
    print("[SKIP] ui/components/p1_substructure_tab.py already patched")


# =============================================================================
# 4. core/design/status_map_3d.py — Fix CH-... & Dầm nắp hầm status lookup
# =============================================================================
sm_path = "core/design/status_map_3d.py"
sm_src = read_utf8(sm_path)
if "(?:CM|CH)-" not in sm_src:
    sm_src = replace_once(
        sm_src,
        """            elif grp == "neck":
                m = re.search(r"CM-([^\\s]+)", name)
                ax = m.group(1) if m else ""
                rec = neck_by_ax.get(ax) or col_by_id.get(f"C{ax}-T1")
                if rec:
                    st_code, rebar_sum, metric = _eval_column_record(rec)

            elif grp == "beam":
                if name.startswith("Đà kiềng"):""",
        """            elif grp == "neck":
                m = re.search(r"(?:CM|CH)-([^\\s]+)", name)
                ax = m.group(1) if m else ""
                rec = neck_by_ax.get(ax) or col_by_id.get(f"C{ax}-T1")
                if rec:
                    st_code, rebar_sum, metric = _eval_column_record(rec)

            elif grp == "beam":
                if name.startswith("Đà kiềng") or name.startswith("Dầm nắp hầm"):""",
        "status_map_3d CH & plinth fix",
    )
    write_utf8_nobom(sm_path, sm_src)
else:
    print("[SKIP] core/design/status_map_3d.py already patched")


# =============================================================================
# 5. core/qa_qc_gatekeeper.py — Dynamic label for CH vs Cổ móng
# =============================================================================
qa_path = "core/qa_qc_gatekeeper.py"
qa_src = read_utf8(qa_path)
if "_sub_role_qa" not in qa_src:
    qa_src = replace_once(
        qa_src,
        """        for nk in getattr(results, "neck_column_results", None) or []:
            bx_nk = check_column_biaxial_tcvn5574(nk, info.materials.concrete_grade, info.materials.main_rebar_grade)
            if _is_fail_text(nk.get("overall_status")) or not bool(bx_nk.get("ok", True)):
                failed_ids.append(f"Cổ móng {nk.get('col_id')}")""",
        """        _sub_role_qa = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "plinth_label": "Đà kiềng"}
        for nk in getattr(results, "neck_column_results", None) or []:
            bx_nk = check_column_biaxial_tcvn5574(nk, info.materials.concrete_grade, info.materials.main_rebar_grade)
            if _is_fail_text(nk.get("overall_status")) or not bool(bx_nk.get("ok", True)):
                failed_ids.append(f"{_sub_role_qa['col_label']} {nk.get('col_id')}")""",
        "qa_qc_gatekeeper fail label",
    )
    qa_src = replace_once(
        qa_src,
        '                    "detail": f"Toàn bộ {tot_el}/{tot_el} cấu kiện (gồm cả Cổ móng & Đà kiềng) đạt ULS & SLS.",',
        '                    "detail": f"Toàn bộ {tot_el}/{tot_el} cấu kiện (gồm cả {_sub_role_qa[\'col_label\']} & {_sub_role_qa[\'plinth_label\']}) đạt ULS & SLS.",',
        "qa_qc_gatekeeper pass detail",
    )
    write_utf8_nobom(qa_path, qa_src)
else:
    print("[SKIP] core/qa_qc_gatekeeper.py already patched")


# =============================================================================
# 6. utils/plotting_3d_frame.py — Dynamic CH-... preview & legend
# =============================================================================
p3d_path = "utils/plotting_3d_frame.py"
p3d_src = read_utf8(p3d_path)
if "_has_bm_pv" not in p3d_src:
    p3d_src = replace_once(
        p3d_src,
        """    if has_neck and info.stories:
        st0 = info.stories[0]
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb, ch = info.get_column_section_mm(st0, ax)
                members.append(FrameMember3D(f"CM-{ax}", ng[(-1, ix, iy)], ng[(0, ix, iy)], "column", "Cổ móng", cb, ch, 30000.0, axis_dir="Z"))""",
        """    _has_bm_pv = bool(_bm_pv is not None and getattr(_bm_pv, "enabled", False))
    _bm_st_pv = ("Bán hầm" if str(getattr(_bm_pv, "mode", "ban_ham") or "ban_ham") == "ban_ham" else "Tầng hầm") if _has_bm_pv else "Cổ móng"
    if has_neck and info.stories:
        st0 = info.stories[0]
        for iy in range(ny):
            for ix in range(nx):
                ax = make_column_axis_id(x_labels[ix], y_labels[iy])
                cb, ch = info.get_basement_column_section_mm(ax) if (_has_bm_pv and hasattr(info, "get_basement_column_section_mm")) else info.get_column_section_mm(st0, ax)
                _nk_pv_id = f"CH-{ax}" if _has_bm_pv else f"CM-{ax}"
                members.append(FrameMember3D(_nk_pv_id, ng[(-1, ix, iy)], ng[(0, ix, iy)], "column", _bm_st_pv, cb, ch, 30000.0, axis_dir="Z"))""",
        "plotting_3d_frame preview CH",
    )
    p3d_src = replace_once(
        p3d_src,
        '        return "neck" if (mid.startswith("CM-") or m.story_name == "Cổ móng") else "col"',
        '        return "neck" if (mid.startswith("CM-") or mid.startswith("CH-") or m.story_name in ("Cổ móng", "Tầng hầm", "Bán hầm")) else "col"',
        "plotting_3d_frame classify neck/CH",
    )
    p3d_src = replace_once(
        p3d_src,
        """    groups: Dict[str, Tuple[str, str, float]] = {
        "col": ("Cột khung BTCT", "#38BDF8" if dark_bg else "#0284C7", 4.2),
        "neck": ("Cổ móng (CM)", "#C084FC" if dark_bg else "#7E22CE", 4.6),
        "beam_x": ("Dầm chính phương X (DC)", "#F59E0B" if dark_bg else "#D97706", 3.4),
        "beam_y": ("Dầm dọc phương Y (DD)", "#10B981" if dark_bg else "#059669", 3.0),
        "tie": ("Đà kiềng cốt ±0.00 (DK)", "#FB7185" if dark_bg else "#E11D48", 3.2),""",
        """    _ch_bm_m = next((m for m in members if str(m.id).startswith("CH-") or str(m.story_name) in ("Tầng hầm", "Bán hầm")), None)
    _nk_leg_3d = f"Cột {_ch_bm_m.story_name} (CH)" if _ch_bm_m is not None else "Cổ móng (CM)"
    _dk_leg_3d = "Dầm nắp hầm / Đà kiềng cốt ±0.00 (DK)" if _ch_bm_m is not None else "Đà kiềng cốt ±0.00 (DK)"
    groups: Dict[str, Tuple[str, str, float]] = {
        "col": ("Cột khung BTCT", "#38BDF8" if dark_bg else "#0284C7", 4.2),
        "neck": (_nk_leg_3d, "#C084FC" if dark_bg else "#7E22CE", 4.6),
        "beam_x": ("Dầm chính phương X (DC)", "#F59E0B" if dark_bg else "#D97706", 3.4),
        "beam_y": ("Dầm dọc phương Y (DD)", "#10B981" if dark_bg else "#059669", 3.0),
        "tie": (_dk_leg_3d, "#FB7185" if dark_bg else "#E11D48", 3.2),""",
        "plotting_3d_frame dynamic legend",
    )
    write_utf8_nobom(p3d_path, p3d_src)
else:
    print("[SKIP] utils/plotting_3d_frame.py already patched")


# =============================================================================
# 7. utils/plotting_frames.py — Dynamic CH / H_hầm labels on 2D frame preview
# =============================================================================
pf_path = "utils/plotting_frames.py"
pf_src = read_utf8(pf_path)
if "_sub_role_pf" not in pf_src:
    pf_src = replace_once(
        pf_src,
        """    resolved_sub = resolve_substructure_for_project(info)
    neck_h_m = max(0.0, float(resolved_sub.neck_column_height_m))""",
        """    _sub_role_pf = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False, "col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "height_m": 0.0}
    resolved_sub = resolve_substructure_for_project(info)
    neck_h_m = float(_sub_role_pf["height_m"]) if _sub_role_pf.get("is_basement") else max(0.0, float(resolved_sub.neck_column_height_m))""",
        "plotting_frames role height",
    )
    pf_src = replace_once(
        pf_src,
        '            text=f"<b>H_cổ={neck_h_m:.2f}m</b>",',
        '            text=f"<b>{_sub_role_pf[\'height_sym\']}={neck_h_m:.2f}m</b>",',
        "plotting_frames height annotation",
    )
    pf_src = replace_once(
        pf_src,
        """                    name="Cổ móng" if not first_neck_drawn else None,
                    showlegend=(not first_neck_drawn),
                    hovertext=f"Cổ móng CM-{ax_id} ({y_base:+.2f} → ±0.00m) — {cb0}×{ch0} mm",""",
        """                    name=_sub_role_pf["col_label"] if not first_neck_drawn else None,
                    showlegend=(not first_neck_drawn),
                    hovertext=f"{_sub_role_pf['col_label']} {_sub_role_pf['code_prefix']}-{ax_id} ({y_base:+.2f} → ±0.00m) — {cb0}×{ch0} mm",""",
        "plotting_frames trace label",
    )
    write_utf8_nobom(pf_path, pf_src)
else:
    print("[SKIP] utils/plotting_frames.py already patched")


# =============================================================================
# 8. exporters: word_report_chapters.py, word_report_exporter.py, pdf_report_exporter.py, excel_boq_exporter.py
# =============================================================================
wrc_path = "exporters/word_report_chapters.py"
wrc_src = read_utf8(wrc_path)
if "_sub_role_wrc" not in wrc_src:
    wrc_src = replace_once(
        wrc_src,
        '        _nk_h_ba = float(getattr(building_analysis, "foundation_neck_height_m", 0.0) or 0.0)',
        '        _sub_role_wrc = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "plinth_label": "Đà kiềng"}\n        _nk_h_ba = float(getattr(building_analysis, "foundation_neck_height_m", 0.0) or 0.0)',
        "word_report_chapters sub_role_wrc",
    )
    wrc_src = replace_once(
        wrc_src,
        """                    "Hệ Cổ móng & Đà kiềng (FEM ngầm)",
                    f"{_nk_cnt} đốt Cổ móng (H_cổ = {_nk_h_ba:.2f} m) • {_dk_cnt} đoạn Đà kiềng tại cốt ±0.00",""",
        """                    f"Hệ {_sub_role_wrc['col_label']} & {_sub_role_wrc['plinth_label']} (FEM ngầm)",
                    f"{_nk_cnt} đốt {_sub_role_wrc['col_label']} ({_sub_role_wrc['height_sym']} = {_nk_h_ba:.2f} m) • {_dk_cnt} đoạn {_sub_role_wrc['plinth_label']} tại cốt ±0.00",""",
        "word_report_chapters ba_rows",
    )
    wrc_src = replace_once(
        wrc_src,
        '                f"Bảng 3.0c. Nội lực Bao đốt cột Cổ móng (CM-... — Móng → {info.stories[0].name if info.stories else \'Tầng 1\'}):",',
        '                f"Bảng 3.0c. Nội lực Bao đốt cột {_sub_role_wrc[\'col_label\']} ({_sub_role_wrc[\'code_prefix\']}-... — Móng → {info.stories[0].name if info.stories else \'Tầng 1\'}):",',
        "word_report_chapters table 3.0c",
    )
    wrc_src = replace_once(
        wrc_src,
        '    _nk_des_rows = getattr(results, "neck_column_results", None) or []\n    if _nk_des_rows:\n        _add_paragraph(doc, "Bảng 3.3b. Thiết kế Cốt thép đốt cột Cổ móng (CM-... — đồng bộ ≥ thép cột Tầng 1):", size_pt=10.5, bold=True, space_before=5)',
        '    _sub_role_wrc3 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM"}\n    _nk_des_rows = getattr(results, "neck_column_results", None) or []\n    if _nk_des_rows:\n        _add_paragraph(doc, f"Bảng 3.3b. Thiết kế Cốt thép đốt cột {_sub_role_wrc3[\'col_label\']} ({_sub_role_wrc3[\'code_prefix\']}-... — đồng bộ ≥ thép cột Tầng 1):", size_pt=10.5, bold=True, space_before=5)',
        "word_report_chapters table 3.3b",
    )
    write_utf8_nobom(wrc_path, wrc_src)
else:
    print("[SKIP] exporters/word_report_chapters.py already patched")


wre_path = "exporters/word_report_exporter.py"
wre_src = read_utf8(wre_path)
if "_sub_role_wre" not in wre_src:
    wre_src = replace_once(
        wre_src,
        """        (
            "Địa chất & Giải pháp móng",
            f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m) | " """,
        """        (
            "Địa chất & Giải pháp móng",
            (
                f"{info.soil.foundation_type} (Df_eff = {info.get_effective_foundation_embedment_m():.2f} m; "
                f"{info.get_sub_column_role_labels()['col_label']} = {info.get_sub_column_role_labels()['height_m']:.2f} m) | "
                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
                else f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, 'foundation_neck_height_m', 1.0) or 0.0):.2f} m) | "
            )""",
        "word_report_exporter meta row",
    ) if 'f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m) | " ' in wre_src else replace_once(
        wre_src,
        '            f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m) | "',
        '            (\n                f"{info.soil.foundation_type} (Df_eff = {info.get_effective_foundation_embedment_m():.2f} m; {info.get_sub_column_role_labels()[\'col_label\']} = {info.get_sub_column_role_labels()[\'height_m\']:.2f} m) | "\n                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))\n                else f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m; Cổ móng = {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m) | "\n            )',
        "word_report_exporter meta row",
    )
    wre_src = replace_once(
        wre_src,
        '    _neck_h_doc = max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0))',
        '    _sub_role_wre = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"is_basement": False, "col_label": "Cổ móng", "height_m": 1.0}\n    _neck_h_doc = float(_sub_role_wre["height_m"]) if _sub_role_wre.get("is_basement") else max(0.0, float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0))',
        "word_report_exporter sub_role_wre",
    )
    wre_src = replace_once(
        wre_src,
        """                "Cổ móng",
                f"{_neck_h_doc:.2f}",
                f"Móng → {_first_st}",""",
        """                _sub_role_wre["col_label"],
                f"{_neck_h_doc:.2f}",
                f"{'Đáy hầm' if _sub_role_wre.get('is_basement') else 'Móng'} → {_first_st}",""",
        "word_report_exporter scale table row",
    )
    wre_src = replace_once(
        wre_src,
        '        _add_paragraph(doc, "Bảng 0.1. Quy mô chiều cao Cổ móng & các tầng công trình:", size_pt=10.5, bold=True, space_before=6)',
        '        _add_paragraph(doc, f"Bảng 0.1. Quy mô chiều cao {_sub_role_wre[\'col_label\']} & các tầng công trình:", size_pt=10.5, bold=True, space_before=6)',
        "word_report_exporter table 0.1 title",
    )
    write_utf8_nobom(wre_path, wre_src)
else:
    print("[SKIP] exporters/word_report_exporter.py already patched")


pdf_path = "exporters/pdf_report_exporter.py"
pdf_src = read_utf8(pdf_path)
if "get_sub_column_role_labels" not in pdf_src:
    pdf_src = replace_once(
        pdf_src,
        '        f"Quy mô: {info.num_stories} tầng ({grade}), tổng cao H = {info.total_height_m:.2f} m, cổ móng {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m.",',
        '        (\n            f"Quy mô: {info.num_stories} tầng + {info.get_sub_column_role_labels()[\'mode_label\']} ({grade}), tổng cao H = {info.total_height_m:.2f} m, H_hầm = {info.get_sub_column_role_labels()[\'height_m\']:.2f} m."\n            if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))\n            else f"Quy mô: {info.num_stories} tầng ({grade}), tổng cao H = {info.total_height_m:.2f} m, cổ móng {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m."\n        ),',
        "pdf_report_exporter subtitle",
    )
    write_utf8_nobom(pdf_path, pdf_src)
else:
    print("[SKIP] exporters/pdf_report_exporter.py already patched")


xls_path = "exporters/excel_boq_exporter.py"
xls_src = read_utf8(xls_path)
if "get_sub_column_role_labels" not in xls_src:
    xls_src = replace_once(
        xls_src,
        """            "Móng & Cổ móng:",
            f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m | Cổ móng = {_neck_h_ex:.2f} m)",""",
        """            f"Móng & {info.get_sub_column_role_labels()['col_label']}:" if hasattr(info, "get_sub_column_role_labels") else "Móng & Cổ móng:",
            (
                f"{info.soil.foundation_type} (Df_eff = {info.get_effective_foundation_embedment_m():.2f} m | {info.get_sub_column_role_labels()['col_label']} = {info.get_sub_column_role_labels()['height_m']:.2f} m)"
                if (hasattr(info, "get_sub_column_role_labels") and info.get_sub_column_role_labels().get("is_basement"))
                else f"{info.soil.foundation_type} (Df = {info.soil.foundation_depth_m} m | Cổ móng = {_neck_h_ex:.2f} m)"
            ),""",
        "excel_boq_exporter header",
    )
    write_utf8_nobom(xls_path, xls_src)
else:
    print("[SKIP] exporters/excel_boq_exporter.py already patched")


# =============================================================================
# 9. UI pages & components label sync (Steps 2, 3, 4, 6 & 3D Viewer)
# =============================================================================
p2w_path = "ui/components/p2_transfer_wind_tabs.py"
p2w_src = read_utf8(p2w_path)
if "get_sub_column_role_labels" not in p2w_src:
    p2w_src = replace_once(
        p2w_src,
        '        f"BT Cổ móng (H={_sub_sum[\'neck_h_m\']:.2f}m) + {_sub_sum[\'n_tie_beams\']} GM + {_sub_sum[\'n_plinth_beams\']} ĐK = **{_nk_tot:.1f} kN** • "',
        '        f"BT {(info.get_sub_column_role_labels()[\'col_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Cổ móng\')} (H={_sub_sum[\'neck_h_m\']:.2f}m) + {_sub_sum[\'n_tie_beams\']} GM + {_sub_sum[\'n_plinth_beams\']} ĐK = **{_nk_tot:.1f} kN** • "',
        "p2_transfer_wind_tabs sub caption",
    )
    p2w_src = replace_once(
        p2w_src,
        """            f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** "
            f"*(không cộng chiều dài cổ cột âm H_cổ = {_neck_h_wind:.2f} m dưới đất)*." """,
        """            (
                f"Mốc tính cao độ đón gió $z_e$ đo từ mặt đất tự nhiên (gồm phần nổi Bán hầm **+{info.get_basement_above_ground_m():.2f} m** + phần thân **+{info.total_height_m:.2f} m**)."
                if (hasattr(info, "get_basement_above_ground_m") and info.get_basement_above_ground_m() > 0.05)
                else (
                    f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** "
                    f"*(không cộng phần ngầm âm dưới đất)*."
                )
            )""",
        "p2_transfer_wind_tabs wind datum",
    ) if '            f"*(không cộng chiều dài cổ cột âm H_cổ = {_neck_h_wind:.2f} m dưới đất)*." ' in p2w_src else replace_once(
        p2w_src,
        '            f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** "\n            f"*(không cộng chiều dài cổ cột âm H_cổ = {_neck_h_wind:.2f} m dưới đất)*."',
        '            (\n                f"Mốc tính cao độ đón gió $z_e$ đo từ mặt đất tự nhiên (gồm phần nổi Bán hầm **+{info.get_basement_above_ground_m():.2f} m** + phần thân **+{info.total_height_m:.2f} m**)."\n                if (hasattr(info, "get_basement_above_ground_m") and info.get_basement_above_ground_m() > 0.05)\n                else f"Mốc tính cao độ đón gió $z_e$ đo từ cốt **±0.000 m** lên đỉnh mái **+{info.total_height_m:.2f} m** *(không cộng phần ngầm âm H = {_neck_h_wind:.2f} m dưới đất)*."\n            )',
        "p2_transfer_wind_tabs wind datum",
    )
    write_utf8_nobom(p2w_path, p2w_src)
else:
    print("[SKIP] ui/components/p2_transfer_wind_tabs.py already patched")


p3_path = "ui/pages/p3_analysis.py"
p3_src = read_utf8(p3_path)
if "_sub_role_p3" not in p3_src:
    p3_src = replace_once(
        p3_src,
        """        neck_envs = getattr(full_res, "all_neck_column_envelopes", []) or []
        if neck_envs:
            st.subheader("🧱 Bảng Nội lực Bao Cổ móng (CM-... — Móng → Tầng 1)")
            df_nk = pd.DataFrame(
                [
                    {
                        "🤖 Ký hiệu cổ móng": c.member_id,
                        "🤖 Trục": c.axis_label,
                        "🤖 Cao H_cổ (m)": c.height_m,""",
        """        _sub_role_p3 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "height_sym": "H_cổ", "plinth_label": "Đà kiềng"}
        neck_envs = getattr(full_res, "all_neck_column_envelopes", []) or []
        if neck_envs:
            st.subheader(f"🧱 Bảng Nội lực Bao {_sub_role_p3['col_label']} ({_sub_role_p3['code_prefix']}-... — Móng → Tầng 1)")
            df_nk = pd.DataFrame(
                [
                    {
                        f"🤖 Ký hiệu {_sub_role_p3['col_label'].lower()}": c.member_id,
                        "🤖 Trục": c.axis_label,
                        f"🤖 Cao {_sub_role_p3['height_sym']} (m)": c.height_m,""",
        "p3_analysis neck table header",
    )
    p3_src = replace_once(
        p3_src,
        '                "đã tính đủ đốt cột **Cổ móng**, hệ **Đà kiềng** tại cốt ±0.00 và bảo toàn cân bằng tải 4 cấp."',
        '                f"đã tính đủ đốt cột **{(info.get_sub_column_role_labels()[\'col_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Cổ móng\')}**, hệ **{(info.get_sub_column_role_labels()[\'plinth_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Đà kiềng\')}** tại cốt ±0.00 và bảo toàn cân bằng tải 4 cấp."',
        "p3_analysis reaction caption",
    )
    p3_src = replace_once(
        p3_src,
        '    _sub_tag = f" | Phần ngầm: H_cổ={_sub_p3.neck_column_height_m:.2f}m ({len(_sub_p3.active_tie_beams)} GM + {len(_sub_p3.active_plinth_beams)} ĐK)"',
        '    _sr_p3_hdr = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"height_sym": "H_cổ", "is_basement": False, "height_m": _sub_p3.neck_column_height_m}\n    _sub_h_p3 = _sr_p3_hdr["height_m"] if _sr_p3_hdr.get("is_basement") else _sub_p3.neck_column_height_m\n    _sub_tag = f" | Phần ngầm: {_sr_p3_hdr[\'height_sym\']}={_sub_h_p3:.2f}m ({len(_sub_p3.active_tie_beams)} GM + {len(_sub_p3.active_plinth_beams)} ĐK)"',
        "p3_analysis header caption",
    )
    write_utf8_nobom(p3_path, p3_src)
else:
    print("[SKIP] ui/pages/p3_analysis.py already patched")


p3s_path = "ui/components/p3_space_frame_tab.py"
p3s_src = read_utf8(p3s_path)
if "_sub_role_3d_tab" not in p3s_src:
    p3s_src = replace_once(
        p3s_src,
        '        "🧱 Đà kiềng & Cổ móng 3D",',
        '        f"🧱 {(info.get_sub_column_role_labels()[\'plinth_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Đà kiềng\')} & {(info.get_sub_column_role_labels()[\'col_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Cổ móng\')} 3D",',
        "p3_space_frame_tab subtab title",
    )
    p3s_src = replace_once(
        p3s_src,
        '        if neck_envs:\n            st.subheader("🧱 Bao Nội lực Đốt Cổ móng 3D (CM-...)")',
        '        _sub_role_3d_tab = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM"}\n        if neck_envs:\n            st.subheader(f"🧱 Bao Nội lực Đốt {_sub_role_3d_tab[\'col_label\']} 3D ({_sub_role_3d_tab[\'code_prefix\']}-...)")',
        "p3_space_frame_tab neck subheader",
    )
    write_utf8_nobom(p3s_path, p3s_src)
else:
    print("[SKIP] ui/components/p3_space_frame_tab.py already patched")


p4f_path = "ui/components/p4_found_stair_aux_tab.py"
p4f_src = read_utf8(p4f_path)
if "_sub_role_p4f" not in p4f_src:
    p4f_src = replace_once(
        p4f_src,
        '        dk_m4.metric("🤖 Lực kéo giằng max", f"{_max_n_dk:.1f} kN", f"Cao cổ móng {float(getattr(info.soil, \'foundation_neck_height_m\', 1.0) or 0.0):.2f} m")',
        '        _sub_role_p4f = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "height_m": float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0)}\n        dk_m4.metric("🤖 Lực kéo giằng max", f"{_max_n_dk:.1f} kN", f"{_sub_role_p4f[\'col_label\']} {_sub_role_p4f[\'height_m\']:.2f} m")',
        "p4_found_stair_aux_tab dk metric",
    )
    write_utf8_nobom(p4f_path, p4f_src)
else:
    print("[SKIP] ui/components/p4_found_stair_aux_tab.py already patched")


p6_path = "ui/pages/p6_export.py"
p6_src = read_utf8(p6_path)
if "_sub_role_p6" not in p6_src:
    p6_src = replace_once(
        p6_src,
        '        st.caption(f"🧱 Đã thiết kế đồng bộ kết cấu ngầm Bước 4: **{_n_nk} đốt Cổ móng (CM)** · **{_n_dk} đoạn Đà kiềng (DK)**.")',
        '        _sub_role_p6 = info.get_sub_column_role_labels() if hasattr(info, "get_sub_column_role_labels") else {"col_label": "Cổ móng", "code_prefix": "CM", "plinth_label": "Đà kiềng"}\n        st.caption(f"🧱 Đã thiết kế đồng bộ kết cấu ngầm Bước 4: **{_n_nk} đốt {_sub_role_p6[\'col_label\']} ({_sub_role_p6[\'code_prefix\']})** · **{_n_dk} đoạn {_sub_role_p6[\'plinth_label\']} (DK)**.")',
        "p6_export sub caption",
    )
    write_utf8_nobom(p6_path, p6_src)
else:
    print("[SKIP] ui/pages/p6_export.py already patched")


m3d_path = "ui/components/model_3d_viewer.py"
m3d_src = read_utf8(m3d_path)
if "get_sub_column_role_labels" not in m3d_src:
    m3d_src = replace_once(
        m3d_src,
        '        else "👁️ Dựng mô hình khối 3D (Cổ móng, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)"',
        '        else f"👁️ Dựng mô hình khối 3D ({(info.get_sub_column_role_labels()[\'col_label\'] if hasattr(info, \'get_sub_column_role_labels\') else \'Cổ móng\')}, Cột, Dầm, Sàn Tầng 1 → Tầng Mái, Cầu thang & Móng)"',
        "model_3d_viewer expander title",
    )
    write_utf8_nobom(m3d_path, m3d_src)
else:
    print("[SKIP] ui/components/model_3d_viewer.py already patched")


# =============================================================================
# 10. tests/test_audit_batch4_elevation_and_labels.py
# =============================================================================
test_code = '''"""Kiểm thử hồi quy Đợt 4 — Mặt đứng 2D Phần ngầm có Tầng hầm + 3D Status Map CH + Đồng bộ nhãn toàn hệ thống."""

from __future__ import annotations

import io
import zipfile

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.basement_design import design_basement_system
from core.design.status_map_3d import build_3d_status_map
from core.qa_qc_gatekeeper import evaluate_project_qa_qc
from exporters.excel_boq_exporter import export_boq_to_excel_bytes
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from models.substructure_model import (
    get_or_sync_substructure_config,
    resolve_substructure_beams,
    sync_foundation_depth_with_neck,
)
from ui.components.model_3d_viewer import build_building_3d_model_with_catalog
from ui.components.p4_design_helpers import design_neck_columns_and_tie_beams
from utils.layered_plan_substructure import plot_substructure_elevation_2d
from utils.plotting_3d_frame import plot_3d_frame_geometry
from utils.plotting_frames import plot_frame_geometry_preview


def _make_semi_basement_project() -> ProjectInfo:
    info = ProjectInfo()
    info.ensure_story_layouts(force_reset=True)
    info.basement.enabled = True
    info.basement.mode = "ban_ham"
    info.basement.clear_height_m = 2.60
    info.basement.buried_depth_m = 1.60
    info.basement.wall_thick_mm = 250
    info.basement.bottom_slab_mm = 300
    return info


def test_batch4_substructure_elevation_2d_draws_basement_walls_bottom_slab_and_gl():
    info = _make_semi_basement_project()
    df_eff = sync_foundation_depth_with_neck(info)
    sub_cfg = get_or_sync_substructure_config(info)
    resolved = resolve_substructure_beams(sub_cfg, neck_column_height_m=df_eff)

    bm_info = dict(info.get_basement_elevations())
    bm_info["wall_thick_m"] = 0.25
    bm_info["above_ground_m"] = info.get_basement_above_ground_m()

    fig = plot_substructure_elevation_2d(
        x_spans=info.grid.x_spans_m,
        y_spans=info.grid.y_spans_m,
        resolved=resolved,
        foundations=[
            {"x_m": 0.0, "y_m": 0.0, "bx_m": 1.4, "by_m": 1.4, "hm_m": 0.6, "col_b_m": 0.25, "col_h_m": 0.30, "type": "single", "name": "M1"},
            {"x_m": info.grid.total_width_m, "y_m": 0.0, "bx_m": 1.4, "by_m": 1.4, "hm_m": 0.6, "col_b_m": 0.25, "col_h_m": 0.30, "type": "single", "name": "M2"},
        ],
        cut_direction="X",
        cut_axis_label=info.grid.y_labels[0],
        x_labels=info.grid.x_labels,
        y_labels=info.grid.y_labels,
        basement_info=bm_info,
    )
    layers = {(tr.meta or {}).get("layer") for tr in fig.data if getattr(tr, "meta", None)}
    assert "basement_retaining_wall" in layers
    assert "basement_bottom_slab" in layers
    assert "ground_line" in layers
    assert "BÁN HẦM" in str(fig.layout.title.text).upper()


def test_batch4_status_map_3d_and_qa_qc_and_plots_sync_basement_column_labels():
    info = _make_semi_basement_project()
    roles = info.get_sub_column_role_labels()
    assert roles["is_basement"] is True
    assert roles["col_label"] == "Cột Bán hầm"
    assert roles["code_prefix"] == "CH"

    res2d = analyze_full_building(info, include_wind=False)
    res3d = analyze_full_building_3d(info, res2d_ref=res2d, include_wind=False)
    nk_res, dk_res = design_neck_columns_and_tie_beams(info, res3d, [], psi_val=0.8)
    assert nk_res and all(r["col_id"].startswith("CH-") for r in nk_res)

    results = ProjectResults(
        neck_column_results=nk_res,
        tie_beam_results=dk_res,
        aux_results=[design_basement_system(info, full_res=res3d).to_dict()],
    )
    _, catalog = build_building_3d_model_with_catalog(info)
    status_map, _ = build_3d_status_map(info, results, catalog)
    ch_uids = [el["uid"] for el in catalog if el["uid"].startswith("CH-")]
    assert len(ch_uids) > 0
    # Tất cả cột tầng hầm CH-... phải nhận được trạng thái Đạt/Cảnh báo/Không đạt thực (không bị NONE!)
    assert all(status_map[uid]["status"] in ("PASS", "WARN", "FAIL") for uid in ch_uids)

    # Đồ họa khung 2D & 3D dùng nhãn Cột Bán hầm thay vì Cổ móng
    fig_2d = plot_frame_geometry_preview(info, "X", 0, 200, 400, 200, 300)
    assert any("Cột Bán hầm" in str(tr.name or "") for tr in fig_2d.data)
    fig_3d = plot_3d_frame_geometry(info, res3d.space_frame_model)
    assert any("Cột Bán hầm (CH)" in str(tr.name or "") for tr in fig_3d.data)

    # QA/QC & Word / PDF / Excel đều đồng bộ nhãn Cột Bán hầm
    qa = evaluate_project_qa_qc(info, results, building_analysis=res3d)
    qc04 = next(c for c in qa["checks"] if c["code"] == "QC-04")
    assert "Cột Bán hầm" in qc04["detail"]

    boq = aggregate_project_boq(info, results)
    docx_bytes = export_report_to_word_bytes(info, results, building_analysis=res3d, boq_report=boq)
    with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
    assert "Cột Bán hầm" in doc_xml
    assert "CH-" in doc_xml

    xls_bytes = export_boq_to_excel_bytes(info, boq)
    assert len(xls_bytes) > 5000
    pdf_bytes = export_report_to_pdf_bytes(info, results, boq_report=boq)
    assert pdf_bytes.startswith(b"%PDF-")
'''
write_utf8_nobom("tests/test_audit_batch4_elevation_and_labels.py", test_code)
print("\n[DONE] Batch 4 patch applied successfully.")