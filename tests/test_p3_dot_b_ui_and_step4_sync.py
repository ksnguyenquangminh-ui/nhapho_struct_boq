"""Kiểm thử Đợt B: Giao diện 3 tab Bước 3, chọn nguồn nội lực 2D vs 3D & đồng bộ sang Bước 4."""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest

from core.loads.dead_live_load import get_default_finishing_layers
from models.project_model import ProjectInfo
from models.geometry_model import BuildingGeometry, SlabPanel
from models.result_model import ProjectResults
from ui.components.p4_design_helpers import _compute_structural_sig_p4, _compute_sync_sig
from ui.pages.p3_analysis import _compute_base_structural_sig, _compute_structural_model_sig
from ui.pages.p4_rebar_design import _run_all_step4_design
from ui.pages.p6_export import _compute_structural_sig

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_project_info_analysis_mode_roundtrip_and_backward_compat() -> None:
    """File JSON dự án cũ (không có analysis_mode) phải mặc định 2D; file mới giữ nguyên 3D."""
    p_default = ProjectInfo()
    assert p_default.analysis_mode == "2D"
    assert p_default.rigid_diaphragm_3d is True

    raw_old = p_default.to_dict()
    raw_old.pop("analysis_mode", None)
    raw_old.pop("rigid_diaphragm_3d", None)
    p_old = ProjectInfo.from_dict(raw_old)
    assert p_old.analysis_mode == "2D"
    assert p_old.rigid_diaphragm_3d is True

    p_3d = ProjectInfo(analysis_mode="3D", rigid_diaphragm_3d=False)
    p_3d_loaded = ProjectInfo.from_dict(p_3d.to_dict())
    assert p_3d_loaded.analysis_mode == "3D"
    assert p_3d_loaded.rigid_diaphragm_3d is False


def test_step3_4_6_signatures_sync_and_stale_on_mode_switch() -> None:
    """Đổi nguồn 2D <-> 3D phải làm đổi chữ ký đồng bộ Bước 3-4-6 nhưng giữ nguyên chữ ký gốc hình học."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()

    sig3_2d = _compute_structural_model_sig(info, layers)
    sig4_2d = _compute_structural_sig_p4(info, layers)
    sig6_2d = _compute_structural_sig(info, layers)
    sync4_2d = _compute_sync_sig(info, layers)
    base_2d = _compute_base_structural_sig(info, layers)
    assert sig3_2d == sig4_2d == sig6_2d

    info.analysis_mode = "3D"
    sig3_3d = _compute_structural_model_sig(info, layers)
    sig4_3d = _compute_structural_sig_p4(info, layers)
    sig6_3d = _compute_structural_sig(info, layers)
    sync4_3d = _compute_sync_sig(info, layers)
    base_3d = _compute_base_structural_sig(info, layers)

    assert sig3_3d == sig4_3d == sig6_3d
    assert sig3_3d != sig3_2d
    assert sync4_3d != sync4_2d
    assert base_3d == base_2d


def test_step4_design_respects_2d_and_3d_analysis_mode(monkeypatch) -> None:
    """_run_all_step4_design phải tự chạy và lấy đúng nội lực 2D hoặc 3D theo info.analysis_mode."""
    class _FakeSessionState(dict):
        def __getattr__(self, name):
            try:
                return self[name]
            except KeyError as exc:
                raise AttributeError(name) from exc

        def __setattr__(self, name, value):
            self[name] = value

    fake_ss = _FakeSessionState()
    fake_ss["slab_layers"] = get_default_finishing_layers()
    monkeypatch.setattr(st, "session_state", fake_ss)

    info = ProjectInfo()
    info.ensure_story_layouts()
    geom = BuildingGeometry()
    results = ProjectResults()

    info.analysis_mode = "2D"
    _run_all_step4_design(info, geom, results, ver=0)
    ba_2d = fake_ss["building_analysis"]
    assert ba_2d.analysis_mode == "2D"
    assert len(results.beam_results) > 0
    assert len(results.column_results) > 0
    assert len(results.foundation_results) > 0

    info.analysis_mode = "3D"
    info.rigid_diaphragm_3d = True
    _run_all_step4_design(info, geom, results, ver=0)
    ba_3d = fake_ss["building_analysis"]
    assert ba_3d.analysis_mode == "3D"
    assert fake_ss["_p3_active_mode"] == "3D"
    assert fake_ss["_p3_solved_sig"] == _compute_structural_sig_p4(info, fake_ss["slab_layers"])
    assert len(results.beam_results) == len(ba_3d.all_beam_envelopes)
    assert len(results.column_results) == len(ba_3d.all_column_envelopes)
    assert len(results.foundation_results) == len(ba_3d.all_support_envelopes)


def test_p3_ui_3tabs_switch_source_to_3d_and_pass_to_step4() -> None:
    """AppTest: Mở Bước 3, giải 3D ở Tab 2, xem So sánh Tab 3, chọn nguồn 3D & xác nhận sang Bước 4."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=120.0)
    at.run(timeout=120.0)
    assert len(at.exception) == 0

    ver = int(at.session_state["project_version"]) if "project_version" in at.session_state else 0
    for _hb in at.button:
        if _hb.key == f"home_enter_design_btn_{ver}":
            _hb.click().run(timeout=120.0)
            assert len(at.exception) == 0
            break

    def _click(key: str) -> None:
        for b in at.button:
            if b.key == key:
                assert not b.disabled, f"Button {key} bi disable"
                b.click().run(timeout=120.0)
                assert len(at.exception) == 0, f"Exception sau click {key}: {at.exception}"
                return
        raise AssertionError(f"Khong tim thay button key={key}; avail={[b.key for b in at.button if b.key]}")

    def _select_tab(tab_key: str, exact_label: str) -> None:
        # 1. Hỗ trợ st.segmented_control (Streamlit >= 1.40 / 1.67 -> element button_group)
        for attr in ("segmented_control",):
            seq = getattr(at, attr, None)
            if seq is not None:
                for w in seq:
                    if getattr(w, "key", None) == tab_key:
                        if hasattr(w, "select"):
                            w.select(exact_label).run(timeout=120.0)
                        else:
                            w.set_value(exact_label).run(timeout=120.0)
                        assert len(at.exception) == 0, f"Exception khi chon tab {exact_label}: {at.exception}"
                        return
        try:
            for w in at.get("button_group"):
                if getattr(w, "key", None) == tab_key:
                    if hasattr(w, "select"):
                        w.select(exact_label).run(timeout=120.0)
                    else:
                        w.set_value(exact_label).run(timeout=120.0)
                    assert len(at.exception) == 0, f"Exception khi chon tab {exact_label}: {at.exception}"
                    return
        except Exception:
            pass
        # 2. Hỗ trợ fallback st.radio
        for r in at.radio:
            if r.key == tab_key:
                r.set_value(exact_label).run(timeout=120.0)
                assert len(at.exception) == 0, f"Exception khi chon tab {exact_label}: {at.exception}"
                return
        # 3. Fallback trực tiếp qua session_state đúng chuẩn render_lazy_tab_bar
        at.session_state[tab_key] = exact_label
        at.session_state[f"_last_{tab_key}"] = exact_label
        at.run(timeout=120.0)
        assert len(at.exception) == 0, f"Exception khi chon tab {exact_label}: {at.exception}"

    # Đi nhanh Bước 1 -> Bước 2 -> Bước 3
    _click(f"p1_btn_confirm_project_info_{ver}")
    _click(f"p1_btn_next_input_inline_{ver}")
    def _click_label(substr: str) -> None:
        for b in at.button:
            if substr in str(getattr(b, "label", "") or ""):
                assert not b.disabled, f"Button label~='{substr}' bi disable"
                b.click().run(timeout=120.0)
                assert len(at.exception) == 0, f"Exception sau click label~='{substr}': {at.exception}"
                return
        raise AssertionError(f"Khong tim thay button label~='{substr}'; avail={[(b.key, getattr(b, 'label', '')) for b in at.button]}")

    for sid in ("col", "beam", "slab", "wall", "stair", "substructure"):
        if sid == "col":
            _click(f"btn_confirm_draw_col_all_{ver}_0")
        elif sid == "beam":
            _click(f"btn_confirm_draw_beam_all_{ver}_0")
        elif sid == "slab":
            for sb in at.selectbox:
                if sb.key == f"p1_story_sel_slab_{ver}":
                    sb.select(0).run(timeout=120.0)
                    assert len(at.exception) == 0
                    break
            _click_label("Áp")
        elif sid == "substructure":
            _click_label("Đề xuất sơ bộ")
        _click(f"confirm_btn_step1_{sid}")
        _click(f"nav_next_step1_{sid}")
    _click(f"nhapho_prelim_apply_v2_{ver}")
    _click(f"ov_next_step2_{ver}")
    for sid in ("slab", "wall", "wind", "seismic", "basement"):
        _click(f"p2_conf_btn_{sid}_{ver}")
        _click(f"p2_nav_next_{sid}_{ver}")
    _click(f"confirm_btn_step2_{ver}")
    _click(f"nav_next_step2_{ver}")

    # Tại Bước 3: chuyển sang Tab 2 (Khung không gian 3D) & giải 3D
    _select_tab(f"p3_main_mode_tab_{ver}", "🧊 2. Khung không gian (3D)")
    _click(f"btn_p3_solve_3d_{ver}")
    assert "building_analysis_3d" in at.session_state
    assert at.session_state["building_analysis_3d"].analysis_mode == "3D"

    # Chuyển sang Tab 3 (So sánh 2D vs 3D & Khuyến nghị)
    _select_tab(f"p3_main_mode_tab_{ver}", "⚖️ 3. So sánh 2D vs 3D & Khuyến nghị")

    # Chọn nguồn nội lực 3D chuyển sang Bước 4-5-6
    src_radio = next((r for r in at.radio if r.key == f"p3_export_source_mode_{ver}"), None)
    assert src_radio is not None
    src_radio.set_value("3D").run(timeout=120.0)
    assert len(at.exception) == 0
    assert at.session_state["project_info"].analysis_mode == "3D"
    assert at.session_state["building_analysis"].analysis_mode == "3D"

    # Xác nhận Bước 3 -> Bước 4 -> Chạy thiết kế Bước 4 bằng nguồn 3D
    btn_keys = {b.key for b in at.button if b.key}
    if "confirm_btn_step3" in btn_keys:
        _click("confirm_btn_step3")
    else:
        _click("confirm_solve_btn_step3")
    _click("nav_next_step3")

    btn_keys_p4 = {b.key for b in at.button if b.key}
    if "confirm_run_btn_step4" in btn_keys_p4:
        _click("confirm_run_btn_step4")
    else:
        _click("confirm_btn_step4")

    assert at.session_state["building_analysis"].analysis_mode == "3D"
    assert len(at.session_state["results"].beam_results) > 0
    assert len(at.session_state["results"].column_results) > 0
