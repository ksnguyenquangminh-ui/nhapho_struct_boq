"""Kiểm thử Đợt 88: Chọn tầng MEP dạng danh sách thả xuống đủ 7–12 tầng, bỏ hình 2 dư thừa & 3D tương tác trong CAD Editor."""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import ui.pages.p_mep_common as p_mep_common
from core.mep import build_mep_input_standalone
from models.project_model import ProjectInfo, StoryConfig

ROOT = Path(__file__).resolve().parents[1]


def test_dot88_story_options_and_auto_sync_for_7_story_building(monkeypatch) -> None:
    """Đổi nhà từ 5 tầng lên 7 tầng phải tự động Smart Sync và hiện đủ 7 tầng trong danh sách chọn."""
    fake_ss = {}
    monkeypatch.setattr(p_mep_common, "st", SimpleNamespace(session_state=fake_ss))

    info = ProjectInfo()
    info.stories = [StoryConfig(name=f"Tầng {i + 1}", height_m=3.3) for i in range(5)]
    mep5 = p_mep_common._get_or_init_mep_input(info, ver=0)
    opts5, _ = p_mep_common._get_mep_story_options(mep5)
    assert len(opts5) == 5

    # Người dùng tăng công trình lên 7 tầng
    info.stories = [StoryConfig(name=f"Tầng {i + 1}", height_m=3.3) for i in range(7)]
    mep7 = p_mep_common._get_or_init_mep_input(info, ver=0)
    opts7, lbls7 = p_mep_common._get_mep_story_options(mep7)
    assert mep7.num_stories == 7
    assert opts7 == [0, 1, 2, 3, 4, 5, 6]
    assert "Tầng 7" in lbls7[6]

    # Chế độ nhập độc lập cũng hỗ trợ 7 và 8 tầng
    mep_sa8 = build_mep_input_standalone(num_stories=8)
    opts_sa8, _ = p_mep_common._get_mep_story_options(mep_sa8)
    assert mep_sa8.num_stories == 8
    assert len(opts_sa8) == 8


def test_dot88_step1_uses_dropdown_removes_fig2_and_has_widget_help() -> None:
    """Bước 1 MEP dùng selectbox chọn tầng, bỏ hình Plotly phân khu dư thừa và mọi widget đều có help=."""
    p = ROOT / "ui/pages/p_mep_step1_setup.py"
    src = p.read_text(encoding="utf-8")
    assert "plot_room_zoning_floor_plan" not in src
    assert "mep_fl_sel_" in src
    assert "mep_fl_tab_" not in src

    tree = ast.parse(src, filename=str(p))
    widgets = {"button", "selectbox", "number_input", "checkbox", "text_input", "popover"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id == "st" and node.func.attr in widgets:
                kw = {k.arg for k in node.keywords}
                assert "help" in kw, f"Thiếu help= tại {p.name}:L{node.lineno} (st.{node.func.attr})"


def test_dot88_cad_editor_has_interactive_3d_mode_and_improved_2d_controls() -> None:
    """Trình biên tập Hình 3 có chế độ 3D Tương tác (Three.js + cad3d.js) và nút Xoay ngang / Bật-tắt dây."""
    html = (ROOT / "ui/components/mep_cad_editor/frontend/index.html").read_text(encoding="utf-8")
    js3d = (ROOT / "ui/components/mep_cad_editor/frontend/cad3d.js").read_text(encoding="utf-8")

    assert "3D Tương tác" in html
    assert "three.min.js" in html
    assert "./cad3d.js" in html
    assert "btnMode3D" in html
    assert "btnLandscape" in html
    assert "btnToggleWires" in html
    assert "inpHudZ" in html

    assert "createCad3DEngine" in js3d
    assert "Raycaster" in js3d
    assert "drag_z" in js3d
    assert "onPlaceAt" in js3d
