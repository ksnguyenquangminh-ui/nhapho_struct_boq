"""Kiểm thử gỡ bỏ các ô nhập Đà kiềng dư thừa ở Bước 5 và đồng bộ BOQ Đà kiềng theo Bước 1 & Bước 4."""

from pathlib import Path

from core.boq import BOQSettings
from core.boq.earthwork_boq import calc_earthwork_boq
from core.boq.rebar_boq import calc_rebar_boq
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_p5_boq_ui_has_no_redundant_tie_beam_inputs():
    src = Path("ui/pages/p5_boq.py").read_text(encoding="utf-8")
    assert "Bề rộng Đà kiềng (mm)" not in src
    assert "Chiều cao Đà kiềng (mm)" not in src
    assert "Thép dọc Đà kiềng (4 thanh)" not in src


def test_rebar_boq_uses_step4_tie_beam_design_not_stale_settings():
    """Nếu Bước 4 thiết kế đà kiềng 4Ø16, BOQ không được bị đè sai thành 4Ø25 từ BOQSettings cũ."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    res.tie_beam_results = [
        {
            "beam_id": "DK-A(1-2)",
            "b_mm": 200,
            "h_mm": 350,
            "top_left": {"main_count": 2, "main_diam_mm": 16, "add_count": 0},
            "bot_mid": {"main_count": 2, "main_diam_mm": 16, "add_count": 0},
            "top_right": {"main_count": 2, "main_diam_mm": 16, "add_count": 0},
        }
    ]
    stale_cfg = BOQSettings(tie_beam_rebar_count=4, tie_beam_rebar_diam_mm=25)
    normal_cfg = BOQSettings(tie_beam_rebar_count=4, tie_beam_rebar_diam_mm=16)

    items_stale, _ = calc_rebar_boq(info, res, stale_cfg)
    items_norm, _ = calc_rebar_boq(info, res, normal_cfg)

    dk_stale = next(it for it in items_stale if "Đà kiềng" in it.element_name or "Giằng móng" in it.element_name)
    dk_norm = next(it for it in items_norm if "Đà kiềng" in it.element_name or "Giằng móng" in it.element_name)
    assert abs(dk_stale.net_qty - dk_norm.net_qty) < 1e-6
    assert "4Ø16" in dk_stale.element_name


def test_earthwork_boq_syncs_tie_beam_section_from_substructure_v2(monkeypatch):
    """Đào rãnh đà kiềng phải bám theo tiết diện thực từ Bước 1 (Phần ngầm) khi có substructure_v2."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    monkeypatch.setattr(
        "core.boq.earthwork_boq.get_substructure_boq_details",
        lambda _info, _cols: {
            "has_v2": True,
            "plinth": {"segments": [{"b_mm": 300, "h_mm": 500}]},
            "tie": {"segments": []},
        },
    )

    res = ProjectResults()
    items, _ = calc_earthwork_boq(info, res, BOQSettings(tie_beam_b_mm=200, tie_beam_h_mm=350))
    dk_exc = next(it for it in items if "Đào rãnh đà kiềng" in it.element_name)
    assert "rộng 0.60m × sâu 0.60m" in dk_exc.formula_note
