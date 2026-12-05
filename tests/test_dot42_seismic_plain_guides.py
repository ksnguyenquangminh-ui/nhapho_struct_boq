"""Kiểm thử hồi quy Đợt 42 — Giải thích thông số Động đất dễ hiểu cho người bình thường & Hướng dẫn đọc 2 biểu đồ."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from core.loads.dead_live_load import get_default_finishing_layers
from core.loads.seismic_load import calc_seismic_loads_by_story
from models.project_model import ProjectInfo
from ui.components.p2_load_guides_and_wind_viz import build_seismic_live_chart_summary
from ui.components.p2_seismic_tab import _plot_seismic_spectrum, _plot_seismic_story_forces

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_dot42_seismic_charts_have_resonance_band_and_plain_hover():
    """Biểu đồ phổ phản ứng có tô vùng cộng hưởng T_B–T_C; biểu đồ lực ngang có hover quy đổi tấn lực."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    layers = get_default_finishing_layers()
    eq_x = calc_seismic_loads_by_story(info, direction="X", finishing_layers=layers)
    eq_y = calc_seismic_loads_by_story(info, direction="Y", finishing_layers=layers)

    fig_sp = _plot_seismic_spectrum(eq_x, dark_bg=True)
    assert len(fig_sp.layout.shapes) >= 1, "Thiếu vùng tô cộng hưởng (vrect) trên biểu đồ phổ phản ứng"
    assert any("Vùng cộng hưởng" in str(a.text or "") for a in fig_sp.layout.annotations)
    assert any("Nhà bạn" in str(tr.name or "") or "nhà bạn" in str(tr.name or "") for tr in fig_sp.data)

    fig_fr = _plot_seismic_story_forces(eq_x, eq_y, dark_bg=True)
    assert len(fig_fr.data) == 3
    assert all("tấn lực" in str(getattr(tr, "hovertemplate", "") or "") for tr in fig_fr.data)


def test_dot42_live_chart_summary_covers_all_three_spectrum_zones():
    """Hàm đọc hộ kết quả 2 biểu đồ phân loại đúng cả 3 vùng: nhà rất cứng (<TB), cộng hưởng (TB..TC) và nhà mềm (>TC)."""
    row_top = SimpleNamespace(story_name="Tầng 4 (Mái)", force_kN=62.5)
    for t1_val, exp_code in ((0.10, "stiff"), (0.40, "plateau"), (0.95, "flexible")):
        dummy = SimpleNamespace(
            T1_used_s=t1_val,
            TB=0.15,
            TC=0.60,
            Sd_T1_g=0.075,
            base_shear_Fb_kN=145.0,
            base_shear_ratio_pct=6.8,
            semi_basement_row=None,
            story_rows=[row_top],
        )
        res = build_seismic_live_chart_summary(dummy, dummy)
        assert res["zone_code"] == exp_code
        assert "tấn lực" in res["force_text"]
        assert "Tầng 4 (Mái)" in res["force_text"]


def test_dot42_seismic_tab_wires_guides_and_preserves_dot33_dot34_contracts():
    """Tab Động đất gắn đủ khối cách đọc 2 biểu đồ + từ điển thông số và vẫn giữ đúng mọi hợp đồng cũ."""
    src = (REPO_ROOT / "ui/components/p2_seismic_tab.py").read_text(encoding="utf-8")
    assert "render_seismic_charts_reading_guide(" in src
    assert "render_seismic_plain_language_glossary(" in src
    assert "SEISMIC_ACTIVATION_GUIDE_MD" in src
    assert src.count("calc_seismic_loads_by_story(") == 2
    assert 'key=f"p2_eq_phi_{ver}"' in src
    assert "render_wind_vs_seismic_panel(" in src
