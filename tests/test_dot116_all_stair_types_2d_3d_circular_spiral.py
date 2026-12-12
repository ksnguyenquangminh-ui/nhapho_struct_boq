"""Kiểm thử Đợt 116: Chuẩn hóa mô hình 2D/3D/Bước 4 cho toàn bộ 9 dạng cầu thang + bổ sung Thang tròn & Thang xoắn ốc."""

from __future__ import annotations

from pathlib import Path

from core.design.stair_design import STAIR_TYPE_OPTIONS, design_staircase
from core.geometry.aux_cad_sync import apply_story_stair_cad_commit, build_story_stair_cad_payload
from core.loads.dead_live_load import calc_stairwell_plan_loads
from models.project_model import ProjectInfo
from ui.components.model_3d_scene import _build_scene_core
from ui.components.rebar_drawings_stair import plot_stair_rebar_plan_2d

ROOT = Path(__file__).resolve().parent.parent


def test_dot116_circular_and_spiral_stair_loads_design_and_rebar_plan() -> None:
    assert "thang_tron" in STAIR_TYPE_OPTIONS
    assert "thang_xoan_oc" in STAIR_TYPE_OPTIONS

    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stairwell.enabled = True
    info.stairwell.full_bay = False
    info.stairwell.width_m = 2.6
    info.stairwell.length_m = 2.6

    for st_code in STAIR_TYPE_OPTIONS:
        info.stairwell.stair_type_code = st_code
        ld = calc_stairwell_plan_loads(3.4, info.stairwell, well_area_m2=6.76, well_span_dcn_m=2.6)
        assert ld["stair_type_code"] == st_code
        assert ld["G_tot_d_kN"] > 0 and ld["P_des_kN"] > 0

        res = design_staircase(
            "TH-1", "T1-T3", 3.4, 21, 260.0, 1.05, 1.1, 2.6, 140,
            "B25", "CB300-V", "CB400-V", "CB240-T",
            stair_type_code=st_code,
        )
        d = res.to_dict()
        assert d["stair_type_code"] == st_code
        assert d["M_span_kNm_m"] > 0 and d["M_sup_kNm_m"] > 0
        if st_code in ("1_ve_thang", "thang_tron", "thang_xoan_oc"):
            assert d["has_landing_beam"] is False
            assert ld["n_dcn"] == 0
        else:
            assert d["has_landing_beam"] is True

        d["well_width_m"] = 2.6
        fig = plot_stair_rebar_plan_2d(info, d, dark_bg=True)
        assert fig is not None and len(fig.data) >= 1


def test_dot116_3d_scene_and_2d_cad_match_all_stair_types() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.stairwell.enabled = True
    info.stairwell.full_bay = False
    info.stairwell.width_m = 2.6
    info.stairwell.length_m = 3.6

    # Kiểm tra commit & dựng 3D không lỗi cho mọi dạng thang đặc thù (L, 3 vế, tròn, xoắn ốc)
    for st_code in ("1_ve_thang", "2_ve_chu_L", "3_ve_chu_U", "3_ve_chu_U_2cn_chia_bac", "thang_tron", "thang_xoan_oc"):
        pl = build_story_stair_cad_payload(info, 0, "Sàn Tầng 2", locked=False)
        sw_ed = dict(pl["stair"], enabled=True, stair_type_code=st_code, width_m=2.6, length_m=3.6)
        apply_story_stair_cad_commit(info, sw_ed, pl["elevator"])
        assert info.stairwell.stair_type_code == st_code

        scene = _build_scene_core(info, show_stairs=True)
        stair_items = [it for it in scene[1] if isinstance(it, dict) and it.get("group") == "stair"]
        assert len(stair_items) >= 1
        it0 = stair_items[0]
        if st_code in ("thang_tron", "thang_xoan_oc"):
            assert len(it0.get("boxes") or []) >= 12
        elif st_code == "1_ve_thang":
            assert len(it0.get("ramps") or []) == 1
        elif st_code == "2_ve_chu_L":
            assert len(it0.get("ramps") or []) == 2 and len(it0.get("boxes") or []) == 1
        elif st_code.startswith("3_ve_chu_U"):
            assert len(it0.get("ramps") or []) == 3 and len(it0.get("boxes") or []) == 2

    # Kiểm tra hợp đồng vẽ chuẩn cả 9 dạng thang trên frontend CAD 2D
    laux = (ROOT / "ui/components/struct_cad_editor/frontend/layer_aux_cad.js").read_text(encoding="utf-8")
    luni = (ROOT / "ui/components/struct_cad_editor/frontend/layer_unified_scene.js").read_text(encoding="utf-8")
    for tok in (
        'stc === "1_ve_thang"',
        'stc === "2_ve_chu_L"',
        '"3_ve_chu_U_2cn_chia_bac"',
        '"3_ve_chu_U_1cn_chia_bac"',
        'stc === "thang_tron"',
        'stc === "thang_xoan_oc"',
        'drawWinderCorner',
        'XOẮN ỐC',
    ):
        assert tok in laux, f"Thiếu '{tok}' trong layer_aux_cad.js"
    assert '"thang_tron"' in luni and '"thang_xoan_oc"' in luni
