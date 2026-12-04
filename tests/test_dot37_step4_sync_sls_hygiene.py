"""Kiểm thử hồi quy Đợt 37 — Vá lỗi & Nâng cấp Bước 4 (Thiết kế Cốt thép)."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.design.preliminary_sizing import calc_preliminary_sizing
from core.design.tcvn_sls_crack_checks import check_beam_sls_tcvn5574
from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.p3_advanced_panel import get_advanced_mechanics_opts_tuple
from ui.components.step4_failure_advisor import (
    _set_bay_thickness_on_story,
    apply_failed_size_upgrades,
)
from ui.pages import p4_rebar_design

REPO_ROOT = Path(__file__).resolve().parent.parent


class _FakeSessionState(dict):
    """Mô phỏng st.session_state hỗ trợ truy cập cả attribute và dict key."""

    def __getattr__(self, key):
        if key in self:
            return self[key]
        raise AttributeError(key)

    def __setattr__(self, key, value):
        self[key] = value


def test_dot37_p3_solved_opts_4tuple_sync(monkeypatch):
    """_run_all_step4_design phải lưu _p3_solved_opts chuẩn 4 phần tử khớp Bước 3."""
    info = ProjectInfo()
    info.enable_timoshenko_rigid_zones = True
    info.rigid_zone_factor = 0.65
    info.use_eccentric_fem_coords = True
    info.enable_global_stability_check = True
    info.analysis_mode = "2D"
    info.ensure_story_layouts()

    fake_ss = _FakeSessionState(p3_inc_wind_0=True, p3_use_wall_0=True, p3_inc_seismic_0=False)
    monkeypatch.setattr(p4_rebar_design, "st", SimpleNamespace(session_state=fake_ss))

    geom = BuildingGeometry()
    results = ProjectResults()
    p4_rebar_design._run_all_step4_design(info, geom, results, ver=0)

    expected_adv = get_advanced_mechanics_opts_tuple(info, include_seismic=False)
    expected_opts = (True, True, False, expected_adv)

    assert isinstance(fake_ss["_p3_solved_opts"], tuple)
    assert len(fake_ss["_p3_solved_opts"]) == 4
    assert fake_ss["_p3_solved_opts"] == expected_opts
    assert fake_ss["_p3_solved_2d_opts"] == expected_opts
    assert len(expected_adv) == 9
    assert expected_adv[0] is True
    assert expected_adv[1] == pytest.approx(0.65)
    assert expected_adv[6] is True


def test_dot37_failure_advisor_supports_bc_left_and_bc_right():
    """Trợ lý nâng kích thước phải hỗ trợ nâng dày cho BC-LEFT và BC-RIGHT."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    st0 = info.stories[0]
    st0.front_cantilever_m = 1.2
    st0.rear_cantilever_m = 1.0
    st0.left_cantilever_m = 1.4
    st0.right_cantilever_m = 1.5
    st0.front_cantilever_h_mm = 120
    st0.rear_cantilever_h_mm = 120
    st0.left_cantilever_h_mm = 120
    st0.right_cantilever_h_mm = 120

    assert _set_bay_thickness_on_story(info, 0, "BC-LEFT", 150) is True
    assert _set_bay_thickness_on_story(info, 0, "BC-RIGHT", 160) is True
    assert st0.left_cantilever_h_mm == 150
    assert st0.right_cantilever_h_mm == 160

    failed_items = [
        {
            "uid": "slab_left",
            "kind": "slab",
            "element_id": "BC-Trai",
            "story_name": st0.name,
            "current_size": "h = 150 mm",
            "recommended_size": "h = 180 mm",
            "meta": {"story_name": st0.name, "panel_id": "BC-Trai"},
        },
        {
            "uid": "slab_right",
            "kind": "slab",
            "element_id": "BC-Phai",
            "story_name": st0.name,
            "current_size": "h = 160 mm",
            "recommended_size": "h = 190 mm",
            "meta": {"story_name": st0.name, "panel_id": "BC-Phải"},
        },
    ]
    logs = apply_failed_size_upgrades(
        info,
        failed_items,
        {"slab_left": "h = 180 mm", "slab_right": "h = 190 mm"},
    )
    assert len(logs) == 2
    assert st0.left_cantilever_h_mm == 180
    assert st0.right_cantilever_h_mm == 190

    prelim = calc_preliminary_sizing(info)
    by_uid = {el.uid: el for el in prelim.detailed_elements}
    assert by_uid["SLAB:0:BC-LEFT"].cur_h_mm == 180
    assert by_uid["SLAB:0:BC-RIGHT"].cur_h_mm == 190


def test_dot37_foundation_base_loads_filters_by_story_index(monkeypatch):
    """Lọc cột chân móng ở Bước 4 phải truyền đúng story_index=(-1 nếu có hầm else 0)."""
    # 1. Kiểm tra tĩnh AST: mọi lời gọi is_column_active() trong p4_rebar_design.py đều truyền story_index
    p4_src = (REPO_ROOT / "ui/pages/p4_rebar_design.py").read_text(encoding="utf-8")
    p4_tree = ast.parse(p4_src)
    active_calls = [
        node
        for node in ast.walk(p4_tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "is_column_active"
    ]
    assert len(active_calls) >= 2
    for call_node in active_calls:
        kw_names = {kw.arg for kw in call_node.keywords}
        assert "story_index" in kw_names or len(call_node.args) >= 2, (
            f"is_column_active tại dòng {call_node.lineno} thiếu tham số story_index"
        )

    # 2. Kiểm tra runtime: tắt cột riêng ở Tầng 2 (tầng 1 vẫn bật) -> móng vẫn giữ cột đó
    info = ProjectInfo()
    info.ensure_story_layouts()
    target_ax = f"{info.grid.x_labels[0]}-{info.grid.y_labels[1]}"
    info.stories[1].column_layout[target_ax] = {"active": False}

    fake_ss = _FakeSessionState(p3_inc_wind_0=True, p3_use_wall_0=True, p3_inc_seismic_0=False)
    monkeypatch.setattr(p4_rebar_design, "st", SimpleNamespace(session_state=fake_ss))

    p4_rebar_design._run_all_step4_design(info, BuildingGeometry(), ProjectResults(), ver=0)
    base_axes = {row["axis_id"] for row in fake_ss["all_column_base_loads"]}
    assert target_ax in base_axes

    # 3. Kiểm tra runtime khi bật Tầng hầm: lọc chân móng phải gọi với story_index=-1
    info_bm = ProjectInfo()
    info_bm.basement.enabled = True
    info_bm.ensure_story_layouts()
    bm_calls = []
    orig_bm_active = info_bm.is_column_active

    def _spy_bm_active(axis_id, story_index=None):
        bm_calls.append((axis_id, story_index))
        return orig_bm_active(axis_id, story_index=story_index)

    monkeypatch.setattr(info_bm, "is_column_active", _spy_bm_active)
    fake_ss_bm = _FakeSessionState(p3_inc_wind_0=True, p3_use_wall_0=True, p3_inc_seismic_0=False)
    monkeypatch.setattr(p4_rebar_design, "st", SimpleNamespace(session_state=fake_ss_bm))

    p4_rebar_design._run_all_step4_design(info_bm, BuildingGeometry(), ProjectResults(), ver=0)
    assert any(st_i == -1 for _ax, st_i in bm_calls)


def test_dot37_beam_sls_bridging_and_cantilever():
    """Kiểm tra TTGH2: dầm vượt nhịp dùng effective_span_m; dầm công-xôn dùng s_m=0.25 & [f]=2L_cs/250."""
    # 1. Dầm vượt nhịp (nhịp lưới 3.5m, nhịp thực sau bỏ cột giữa 7.0m)
    base_rec = {
        "beam_id": "D1-T1",
        "story_name": "Tầng 1",
        "b_mm": 220,
        "h_mm": 500,
        "span_m": 3.5,
        "is_continuous": False,
        "top_left": {"moment_kNm": 65.0, "main_count": 3, "main_diam_mm": 18, "As_prov_mm2": 763.4},
        "bot_mid": {"moment_kNm": 115.0, "main_count": 3, "main_diam_mm": 18, "As_prov_mm2": 763.4},
        "top_right": {"moment_kNm": 65.0, "main_count": 3, "main_diam_mm": 18, "As_prov_mm2": 763.4},
    }
    res_short = check_beam_sls_tcvn5574(base_rec, "B25", "CB400-V")
    bridging_rec = dict(base_rec, effective_span_m=7.0, topology_role="bridging")
    res_bridge = check_beam_sls_tcvn5574(bridging_rec, "B25", "CB400-V")

    assert res_bridge["L_m"] == pytest.approx(7.0)
    assert res_bridge["f_allow_mm"] == pytest.approx(7000.0 / 250.0, abs=0.02)
    assert res_bridge["f_allow_formula"] == "L/250"
    assert res_bridge["f_long_mm"] > 3.5 * res_short["f_long_mm"]
    assert "Dầm vượt nhịp" in res_bridge["memo_md"]

    # 2. Dầm công-xôn (L_cs = 2.0m, mô-men âm lớn ở ngàm, mô-men dương nhịp = 0)
    cant_rec = {
        "beam_id": "DCS-T2",
        "story_name": "Tầng 2",
        "b_mm": 200,
        "h_mm": 400,
        "span_m": 2.0,
        "effective_span_m": 2.0,
        "is_cantilever": True,
        "topology_role": "cantilever",
        "is_continuous": True,
        "top_left": {"moment_kNm": 95.0, "main_count": 3, "main_diam_mm": 18, "As_prov_mm2": 763.4},
        "bot_mid": {"moment_kNm": 0.0, "main_count": 2, "main_diam_mm": 16, "As_prov_mm2": 402.1},
        "top_right": {"moment_kNm": 0.0, "main_count": 2, "main_diam_mm": 16, "As_prov_mm2": 402.1},
    }
    res_cant = check_beam_sls_tcvn5574(cant_rec, "B25", "CB400-V")

    assert res_cant["is_cantilever"] is True
    assert res_cant["L_m"] == pytest.approx(2.0)
    assert res_cant["f_allow_formula"] == "2L_cs/250"
    assert res_cant["f_allow_mm"] == pytest.approx((2.0 * 2000.0) / 250.0, abs=0.02)
    expected_f_cant = round(0.25 * (2000.0 ** 2) * res_cant["sup"]["curv_long_1_mm"], 2)
    assert res_cant["f_long_mm"] == pytest.approx(expected_f_cant, abs=0.02)
    assert res_cant["f_long_mm"] > 0.0
    assert "Dầm công-xôn" in res_cant["memo_md"]
    assert "2L_cs/250" in res_cant["memo_md"]


def test_dot37_p4_code_hygiene_no_unused_imports_or_duplicate_docstring():
    """p4_rebar_design.py và p4_found_stair_aux_tab.py phải sạch docstring lặp và import thừa."""
    targets = [
        REPO_ROOT / "ui/pages/p4_rebar_design.py",
        REPO_ROOT / "ui/components/p4_found_stair_aux_tab.py",
    ]
    for path in targets:
        src = path.read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src, filename=str(path))

        str_exprs = [
            stmt.lineno
            for stmt in tree.body
            if isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ]
        assert len(str_exprs) <= 1, f"{path.name} có docstring lặp tại dòng {str_exprs}"

        used_names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        unused = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    name = alias.asname or alias.name.split(".")[0]
                    if name not in used_names and "noqa: F401" not in lines[node.lineno - 1]:
                        unused.append((node.lineno, name))
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    name = alias.asname or alias.name
                    if name not in used_names:
                        seg = "\n".join(lines[node.lineno - 1 : (node.end_lineno or node.lineno)])
                        alias_ln = getattr(alias, "lineno", node.lineno)
                        if "noqa: F401" not in lines[alias_ln - 1] and "noqa: F401" not in seg.splitlines()[0]:
                            unused.append((alias_ln, name))
        assert unused == [], f"{path.name} còn import thừa: {unused}"
def test_dot37b_step4_recognizes_bridging_beams_by_label_and_runs_sls(monkeypatch):
    """Bước 4 phải khớp beam_roles theo label (DD-1(A-B)) để nhận diện đúng Dầm vượt nhịp & chạy TTGH2."""
    from models.project_model import make_column_axis_id

    info = ProjectInfo()
    info.ensure_story_layouts()
    top_idx = len(info.stories) - 1
    mid_ax = make_column_axis_id(info.grid.x_labels[0], info.grid.y_labels[1])
    info.stories[top_idx].column_layout[mid_ax] = {"active": False}
    info.ensure_story_layouts()

    fake_ss = _FakeSessionState(p3_inc_wind_0=True, p3_use_wall_0=True, p3_inc_seismic_0=False)
    monkeypatch.setattr(p4_rebar_design, "st", SimpleNamespace(session_state=fake_ss))

    results = ProjectResults()
    p4_rebar_design._run_all_step4_design(info, BuildingGeometry(), results, ver=0)

    bridging = [b for b in results.beam_results if b.get("topology_role") == "bridging"]
    assert len(bridging) >= 2, "Bước 4 không nhận diện được dầm vượt nhịp sau khi bỏ cột tầng trên cùng"
    for b in bridging:
        assert float(b.get("effective_span_m", 0.0)) > float(b.get("span_m", 0.0)) + 1.0
        assert b.get("sls_long_span_checked") is True
        assert float(b.get("sls_f_mm", 0.0)) > 0.0
        assert float(b.get("sls_f_allow_mm", 0.0)) == pytest.approx(
            float(b["effective_span_m"]) * 1000.0 / 250.0, abs=0.05
        )


def test_dot37b_3d_scene_renders_all_4_balcony_sides():
    """Mô hình 3D phải tạo đủ 4 cánh ban công (Trước, Sau, Trái, Phải) trong catalog."""
    from ui.components.model_3d_scene import _build_scene_core

    info = ProjectInfo()
    info.ensure_story_layouts()
    st1 = info.stories[1]
    st1.front_cantilever_m, st1.front_cantilever_h_mm = 1.2, 130
    st1.rear_cantilever_m, st1.rear_cantilever_h_mm = 1.0, 120
    st1.left_cantilever_m, st1.left_cantilever_h_mm = 1.1, 140
    st1.right_cantilever_m, st1.right_cantilever_h_mm = 0.9, 130

    payload = _build_scene_core(info)
    uids = {x.get("uid") for x in payload[1] if isinstance(x, dict)}
    assert "BC-F-S2" in uids
    assert "BC-R-S2" in uids
    assert "BC-L-S2" in uids
    assert "BC-RGT-S2" in uids
