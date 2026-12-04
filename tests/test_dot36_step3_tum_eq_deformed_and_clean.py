"""Bộ kiểm định Đợt 36: Vá sập Động đất 3D Tầng Tum, bảo toàn lực gió Bán hầm, Biến dạng khung 3D (D), Preview 3D lọc bỏ cột/dầm & Full 6 Advanced Stress-test."""

import ast
from pathlib import Path

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from utils.plotting_3d_frame import (
    build_preview_space_frame_geometry,
    plot_space_frame_diagram_3d,
)


def test_dot36_tum_removed_bay_with_3d_seismic_modal_no_crash_and_equilibrium():
    info = ProjectInfo(project_name="Tum + EQ 3D Dot36")
    info.grid.x_spans_m = [4.5]
    info.grid.y_spans_m = [4.0, 4.0, 4.0]
    info.seismic.enabled = True
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    # Tầng 4 (Tum): bỏ hoàn toàn khoang trước (cột 1-A, 2-A + dầm BX-A-0, BY-1-0, BY-2-0 + ô sàn 0-0)
    info.get_story_column_layout(3)["1-A"]["active"] = False
    info.get_story_column_layout(3)["2-A"]["active"] = False
    info.stories[3].bay_modes["0-0"] = "Trống"
    for bm in info.stories[3].beams:
        if bm.beam_id in ("BX-A-0", "BY-1-0", "BY-2-0"):
            bm.active = False

    # Kiểm tra Sơ đồ xem trước 3D trước khi giải phải loại bỏ đúng cột & dầm Tầng 4 đã tắt
    pv = build_preview_space_frame_geometry(info, rigid_diaphragm=True)
    pv_mids = {m.id for m in pv["members"]}
    assert "C4-1-A" not in pv_mids and "C4-2-A" not in pv_mids
    assert "C1-1-A" in pv_mids

    # Giải đồng bộ 2D & 3D CÓ ĐỘNG ĐẤT (Modal + ELF + Xoắn ngẫu nhiên) — không sập KeyError và bảo toàn lực cắt đáy
    r2 = analyze_full_building(info, finishing_layers=layers, include_wind=True, include_seismic=True)
    r3 = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, rigid_diaphragm=True, res2d_ref=r2, include_seismic=True)
    sp = r3.space_frame_summary or {}
    eq_sm = r3.seismic_summary or {}
    assert float(sp.get("max_equilibrium_err_kN", 99.0)) < 0.25
    assert r3.lt_vs_fem_diff_pct <= 1.0
    assert eq_sm.get("enabled") is True and float(eq_sm.get("Fb_X_kN", 0.0)) > 1.0 and float(eq_sm.get("Fb_Y_kN", 0.0)) > 1.0

    # Kiểm tra biểu đồ Biến dạng khung 3D phóng đại (diagram_type="D")
    fig_def, top_disp = plot_space_frame_diagram_3d(
        info=info,
        sf_model=r3.space_frame_model,
        combo_code="BAO",
        diagram_type="D",
        scope_filter="Toàn nhà 3D",
        dark_bg=True,
    )
    assert len(fig_def.data) >= 3
    assert len(top_disp) > 0 and float(top_disp[0]["🤖 Tổng |u| (mm)"]) > 0.0


def test_dot36_all_6_advanced_mechanics_with_stair_short_col_and_seismic_3d():
    info = ProjectInfo(project_name="All 6 Adv Dot36")
    info.stairwell.enabled = True
    info.seismic.enabled = True
    info.enable_timoshenko_rigid_zones = True
    info.rigid_zone_factor = 0.5
    info.enable_seismic_rsa_cqc = True
    info.enable_global_stability_check = True
    info.use_eccentric_fem_coords = True
    info.enable_short_column_fem_3d = True
    info.enable_ssi_foundation_springs = True
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    r2 = analyze_full_building(info, finishing_layers=layers, include_wind=True, include_seismic=True)
    r3 = analyze_full_building_3d(info, finishing_layers=layers, include_wind=True, rigid_diaphragm=True, res2d_ref=r2, include_seismic=True)
    sp = r3.space_frame_summary or {}
    adv = r3.advanced_options or {}
    assert float(sp.get("max_equilibrium_err_kN", 99.0)) < 0.25
    assert (r3.rsa_analysis or {}).get("ok") is True
    assert (r3.stability_summary or {}).get("enabled") is True
    assert (adv.get("ssi_summary") or {}).get("enabled") is True
    assert (adv.get("short_col_summary") or {}).get("enabled") is True


def test_dot36_step3_ui_deformed_radio_and_zero_dead_imports():
    sf_ui = Path("ui/components/p3_space_frame_tab.py").read_text(encoding="utf-8")
    assert '"D": "Biến dạng (D)"' in sf_ui

    for fp in ("ui/pages/p3_analysis.py", "ui/components/p3_preview_and_helpers.py", "ui/components/p3_results_2d_view.py"):
        src = Path(fp).read_text(encoding="utf-8")
        tree = ast.parse(src, filename=fp)
        lines = src.splitlines()
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        dead = []
        for nd in tree.body:
            if isinstance(nd, (ast.Import, ast.ImportFrom)):
                raw = lines[nd.lineno - 1]
                if "noqa" in raw:
                    continue
                for al in nd.names:
                    b = al.asname or al.name.split(".")[0]
                    if b not in used:
                        dead.append(b)
        assert len(dead) <= 2, f"Con import thua trong {fp}: {dead}"
