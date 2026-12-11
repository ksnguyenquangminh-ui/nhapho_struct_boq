"""Kiểm thử hồi quy Đợt 101:
1. Giải phóng liên kết đầu dầm (End Releases: semi_fixed / pin_pin / fixed_fixed / cantilever) SSOT từ CAD -> StoryBeam -> Bước 3 _analyze_secondary_beam.
2. Check Model phát hiện lỗi đỏ CHK-REL-INSTAB (Console gán Khớp 2 đầu) & cảnh báo CHK-REL-TORSION (Dầm phụ gán Ngàm 2 đầu vào dầm đỡ).
3. Công tắc phạm vi chỉnh sửa kiểu ETABS (1 Tầng / Tầng điển hình / Mọi tầng) đồng bộ Cột, Dầm, Sàn không ghi đè Tầng Mái ở chế độ Tầng điển hình.
4. Sơ đồ FEM hội tụ 1 nút (resolveAnalyticalBeamEndpoints + fem-converged-joint + fem-release-dot) & đủ help= trên cả 3 panel CAD.
"""

from __future__ import annotations

import ast
from pathlib import Path

from core.analysis.building_analysis import _analyze_secondary_beam
from core.geometry.beam_cad_sync import apply_story_beam_cad_commit, build_story_beam_cad_payload
from core.geometry.cad_model_checker import check_story_cad_model
from core.geometry.cad_story_scope import (
    EDIT_SCOPE_ALL,
    EDIT_SCOPE_ONE,
    EDIT_SCOPE_TYPICAL,
    propagate_beam_commit_by_scope,
    propagate_column_commit_by_scope,
    propagate_slab_commit_by_scope,
    resolve_target_story_indices,
)
from core.geometry.slab_cad_sync import BALCONY_BEAM_PREFIX, apply_story_slab_cad_commit, build_story_slab_cad_payload
from models.project_model import ProjectInfo, StoryBeam

ROOT = Path(__file__).resolve().parent.parent


def test_dot101_end_releases_roundtrip_and_step3_internal_forces() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    W = round(float(info.grid.total_width_m), 3)
    L = round(float(info.grid.total_length_m), 3)

    draft = {}
    pl = build_story_beam_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    beams = list(pl["beams"])
    beams.extend(
        [
            {
                "beam_id": "DP-PIN",
                "label": "DP-Pin",
                "beam_type": "Dầm phụ",
                "position_role": "Dầm giữa",
                "end_release": "pin_pin",
                "is_secondary": True,
                "active": True,
                "x1_m": 0.1, "y1_m": 2.0, "x2_m": round(W - 0.1, 3), "y2_m": 2.0,
                "b_mm": 200, "h_mm": 350,
            },
            {
                "beam_id": "DP-FIX",
                "label": "DP-Fix",
                "beam_type": "Dầm phụ",
                "position_role": "Dầm giữa",
                "end_release": "fixed_fixed",
                "is_secondary": True,
                "active": True,
                "x1_m": 0.1, "y1_m": 6.0, "x2_m": round(W - 0.1, 3), "y2_m": 6.0,
                "b_mm": 200, "h_mm": 350,
            },
            {
                "beam_id": "DCX-CS",
                "label": "DCX-1",
                "beam_type": "Dầm console",
                "position_role": "Dầm giữa",
                "end_release": "cantilever",
                "is_secondary": True,
                "active": True,
                "x1_m": 0.1, "y1_m": L, "x2_m": 0.1, "y2_m": round(L + 1.2, 3),
                "b_mm": 200, "h_mm": 350,
            },
        ]
    )

    apply_story_beam_cad_commit(info, 0, beams, [], draft, lock_after_commit=True)

    reloaded = ProjectInfo.from_dict(info.to_dict())
    bm_map = {b.beam_id: b for b in reloaded.stories[0].beams}
    assert bm_map["DP-PIN"].end_release == "pin_pin"
    assert bm_map["DP-FIX"].end_release == "fixed_fixed"
    assert bm_map["DCX-CS"].end_release == "cantilever"

    env_pin, det_pin = _analyze_secondary_beam(reloaded, reloaded.stories[0], 0, bm_map["DP-PIN"], gamma_n=1.0, use_wall_layout=False)
    env_fix, det_fix = _analyze_secondary_beam(reloaded, reloaded.stories[0], 0, bm_map["DP-FIX"], gamma_n=1.0, use_wall_layout=False)
    env_cs, det_cs = _analyze_secondary_beam(reloaded, reloaded.stories[0], 0, bm_map["DCX-CS"], gamma_n=1.0, use_wall_layout=False)

    assert env_pin.M_left_neg_kNm == 0.0 and env_pin.M_right_neg_kNm == 0.0
    assert env_pin.M_mid_pos_kNm > 0.0 and det_pin["end_release"] == "pin_pin"

    assert env_fix.M_left_neg_kNm > env_fix.M_mid_pos_kNm > 0.0
    assert abs(env_fix.M_left_neg_kNm / env_fix.M_mid_pos_kNm - 2.0) < 0.08
    assert det_fix["end_release"] == "fixed_fixed"

    assert env_cs.M_left_neg_kNm > 0.0 and env_cs.M_right_neg_kNm == 0.0 and env_cs.M_mid_pos_kNm == 0.0
    assert "console" in env_cs.governing_combo.lower()


def test_dot101_check_model_catches_release_instability_and_torsion() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    st0 = info.stories[0]
    W = float(info.grid.total_width_m)
    L = float(info.grid.total_length_m)
    st0.beams.extend(
        [
            StoryBeam("DCX-BAD", "DCX-Bad", "Dầm console", 0.1, L, 0.1, L + 1.2, 200, 350, True, True, "Dầm giữa", end_release="pin_pin"),
            StoryBeam("DP-TOR", "DP-Tor", "Dầm phụ", 0.1, 2.0, W - 0.1, 2.0, 200, 350, True, True, "Dầm giữa", end_release="fixed_fixed"),
        ]
    )
    chk = check_story_cad_model(info, 0)
    codes = {it["code"] for it in chk["issues"]}
    assert "CHK-REL-INSTAB" in codes
    assert "CHK-REL-TORSION" in codes


def test_dot101_etabs_edit_scope_one_typical_and_all() -> None:
    info = ProjectInfo()
    info.ensure_story_layouts()
    assert len(info.stories) >= 3
    roof_idx = len(info.stories) - 1
    assert info.stories[roof_idx].is_roof is True

    assert resolve_target_story_indices(info, 0, EDIT_SCOPE_ONE) == [0]
    typ_idxs = resolve_target_story_indices(info, 0, EDIT_SCOPE_TYPICAL)
    assert 0 in typ_idxs and 1 in typ_idxs and roof_idx not in typ_idxs
    all_idxs = resolve_target_story_indices(info, 0, EDIT_SCOPE_ALL)
    assert roof_idx in all_idxs and len(all_idxs) == len(info.stories)

    info.stories[0].beams.append(
        StoryBeam("DP-TYP", "DP-T", "Dầm phụ", 0.1, 2.0, 4.4, 2.0, 200, 350, True, True, "Dầm giữa", end_release="pin_pin")
    )
    synced_bm = propagate_beam_commit_by_scope(info, 0, EDIT_SCOPE_TYPICAL, lock_state=True)
    assert 1 in synced_bm and roof_idx not in synced_bm
    assert any(b.end_release == "pin_pin" and b.label == "DP-T" for b in info.stories[1].beams)
    assert not any(b.label == "DP-T" for b in info.stories[roof_idx].beams)

    draft = {}
    pl_sl = build_story_slab_cad_payload(info, 0, "Sàn Tầng 2", [], draft, locked=False)
    panels = list(pl_sl["panels"])
    bc = next(p for p in panels if p["bay_key"] == "BC-FRONT")
    bc["active"] = True
    bc["cantilever_m"] = 1.2
    bc["bc_start_m"] = 0.0
    bc["bc_length_m"] = 4.5
    bc["has_console_beams"] = True
    bc["has_edge_beam"] = True
    apply_story_slab_cad_commit(info, 0, panels, [], [], draft, lock_after_commit=True)
    synced_sl, extra_bc = propagate_slab_commit_by_scope(info, 0, EDIT_SCOPE_TYPICAL, lock_state=True)
    assert 1 in synced_sl and roof_idx not in synced_sl and extra_bc >= 3
    assert info.stories[1].front_cantilever_m == 1.2
    assert any(b.beam_id.startswith(BALCONY_BEAM_PREFIX) and b.end_release == "cantilever" for b in info.stories[1].beams)
    assert info.stories[roof_idx].front_cantilever_m == 0.0

    ax0 = next(iter(info.stories[0].column_sections.keys()))
    info.stories[0].column_sections[ax0] = [250, 400]
    synced_col = propagate_column_commit_by_scope(info, 0, EDIT_SCOPE_ALL, lock_state=True)
    assert roof_idx in synced_col
    assert list(info.stories[roof_idx].column_sections[ax0]) == [250, 400]


def test_dot101_frontend_converged_nodes_releases_scope_and_panel_help() -> None:
    osnap_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_osnap_tools.js").read_text(encoding="utf-8")
    pro_js = (ROOT / "ui/components/struct_cad_editor/frontend/cad_autocad_pro.js").read_text(encoding="utf-8")
    index_html = (ROOT / "ui/components/struct_cad_editor/frontend/index.html").read_text(encoding="utf-8")

    for tok in ("resolveAnalyticalBeamEndpoints", "fem-converged-joint", "fem-release-dot", "CHK-REL-INSTAB", "CHK-REL-TORSION"):
        assert tok in osnap_js, f"Thiếu '{tok}' trong cad_osnap_tools.js"
    assert "batBmRel" in pro_js
    for tok in ("selEditScope", "Tầng điển hình", "BEAM_RELEASE_OPTS", "insBmRel", "edit_scope"):
        assert tok in index_html, f"Thiếu '{tok}' trong index.html"

    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "radio", "slider"}
    for rel in ("ui/components/p1_col_draw_panel.py", "ui/components/p1_beam_draw_panel.py", "ui/components/p1_slab_draw_panel.py"):
        fp = ROOT / rel
        tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
        missing = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in widgets:
                if "help" not in {kw.arg for kw in node.keywords if kw.arg}:
                    missing.append((node.lineno, node.func.attr))
        assert not missing, f"Widget thiếu help= trong {rel}: {missing}"
