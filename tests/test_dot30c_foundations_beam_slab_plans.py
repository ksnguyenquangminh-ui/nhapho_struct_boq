"""Bộ kiểm định Đợt 30C: MB & Chi tiết Móng (mbt1.pdf, m.pdf), MB Dầm (mbd.pdf), MB Thép Sàn tách 2 tờ Lớp Dưới/Trên (3.pdf, s.pdf) & đồng bộ Bước 4 Plotly."""

import io

import ezdxf

from core.cad.plan_detailing_specs import (
    build_beam_plan_spec,
    build_foundation_plan_spec,
    build_slab_plan_spec,
)
from exporters.dxf_sheet_beam_slab_plans import export_beam_slab_plans_dxf_bytes
from exporters.dxf_sheet_foundations import export_foundations_dxf_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults
from ui.components.rebar_drawings_2d import plot_foundation_plan_2d, plot_slab_rebar_plan_2d


def _make_sample_project_and_results():
    info = ProjectInfo(project_name="Nhà Phố Nguyễn Gia 30C", client_name="Anh Minh", location="TP.HCM")
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.pile_section_mm = 250
    info.ensure_story_layouts()

    st0 = info.stories[0]
    st0.front_cantilever_m = 1.2
    st0.rear_cantilever_m = 0.8
    if hasattr(st0, "left_cantilever_m"):
        st0.left_cantilever_m = 0.6
    # Thêm lỗ mở giếng trời bán phần để kiểm tra gia cường 2Ø12
    st0.slab_openings = [
        {"label": "Giếng trời", "x0_m": 0.6, "y0_m": 0.6, "x1_m": 1.6, "y1_m": 1.8, "enabled": True}
    ]

    results = ProjectResults()
    results.foundation_results = [
        {
            "foundation_id": "M1",
            "axis_id": "1-A",
            "foundation_type": "Móng cọc ép",
            "L_m": 2.1,
            "B_m": 1.1,
            "H_m": 0.7,
            "pile_count": 3,
            "pile_section_mm": 250,
            "rebar_x_label": "Ø12a120",
            "rebar_y_label": "Ø12a120",
            "top_rebar_x_label": "Ø12a240",
            "top_rebar_y_label": "Ø12a240",
        },
        {
            "foundation_id": "M2",
            "axis_id": "2-A",
            "foundation_type": "Móng cọc ép",
            "L_m": 1.3,
            "B_m": 1.1,
            "H_m": 0.65,
            "pile_count": 2,
            "pile_section_mm": 250,
            "rebar_x_label": "Ø12a150",
            "rebar_y_label": "Ø12a150",
            "top_rebar_x_label": "Ø10a200",
            "top_rebar_y_label": "Ø10a200",
        },
    ]
    results.slab_results = [
        {
            "story_name": "Sàn Tầng 2",
            "panel_id": "S1",
            "thickness_mm": 120,
            "bot_short": {"label": "Ø10a150"},
            "bot_long": {"label": "Ø10a200"},
            "top_short": {"label": "Ø10a150", "As_prov_mm2_m": 523.6},
            "top_long": {"label": "Ø10a200", "As_prov_mm2_m": 392.7},
        }
    ]
    return info, results


def test_dot30c_ssot_foundation_beam_slab_specs():
    info, results = _make_sample_project_and_results()

    f_spec = build_foundation_plan_spec(info, results)
    assert len(f_spec.instances) >= 4
    assert len(f_spec.foundation_types) >= 2
    assert len(f_spec.tie_beam_sections) >= 2
    assert any(ft.pile_count == 3 for ft in f_spec.foundation_types)

    b_spec = build_beam_plan_spec(info, story_index=0)
    assert len(b_spec.beams) >= 4
    assert len(b_spec.columns) >= 4
    assert any(op.kind == "slab_opening" and op.has_edge_rebar_2d12 for op in b_spec.openings)
    assert len(b_spec.balconies) >= 2

    s_spec = build_slab_plan_spec(info, results.slab_results, story_index=0)
    assert len(s_spec.panels) >= 1
    assert len(s_spec.top_caps) >= 2


def test_dot30c_dxf_foundations_mbt1_and_m_sheets():
    info, results = _make_sample_project_and_results()
    dxf_bytes = export_foundations_dxf_bytes(info, results)
    assert len(dxf_bytes) > 12000

    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    layouts = set(doc.layouts.names())
    assert "KC-02" in layouts
    assert "KC-03" in layouts

    msp = doc.modelspace()
    inserts = {e.dxf.name for e in msp.query("INSERT")}
    assert {"BLK_TRUC", "BLK_CAODO", "BLK_SOHIEU", "BLK_KHUNGTEN_A3_NG"}.issubset(inserts)

    hatches = list(msp.query("HATCH"))
    assert any(str(h.dxf.pattern_name).upper() == "AR-CONC" for h in hatches)
    assert any(h.dxf.layer == "KC_COT_SOLID" for h in hatches)

    texts = "\n".join(e.dxf.text for e in msp.query("TEXT"))
    assert "MẶT BẰNG BỐ TRÍ MÓNG - GIẰNG MÓNG - ĐÀ KIỀNG" in texts
    assert "MC GỐI" in texts and "MC NHỊP" in texts
    assert "CỌC BTCT NEO VÀO ĐÀI MÓNG H=100" in texts
    assert "VỊ TRÍ ĐOẠN NỐI THÉP" in texts
    assert len(list(msp.query("DIMENSION"))) >= 12


def test_dot30c_dxf_beam_plan_and_split_slab_bottom_top_sheets():
    info, results = _make_sample_project_and_results()
    dxf_bytes = export_beam_slab_plans_dxf_bytes(info, results)
    assert len(dxf_bytes) > 15000

    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    kc_layouts = [n for n in doc.layouts.names() if n.startswith("KC-")]
    # Tối thiểu 3 tờ: 1 MB Dầm + 1 MB Thép Sàn Lớp Dưới + 1 MB Thép Sàn Lớp Trên
    assert len(kc_layouts) >= 3

    msp = doc.modelspace()
    texts = "\n".join(e.dxf.text for e in msp.query("TEXT"))
    assert "MẶT BẰNG BỐ TRÍ DẦM" in texts
    assert "MẶT BẰNG BỐ TRÍ THÉP SÀN LỚP DƯỚI" in texts
    assert "MẶT BẰNG BỐ TRÍ THÉP SÀN LỚP TRÊN" in texts
    assert "GC 2Ø12" in texts

    hatches = {str(h.dxf.pattern_name).upper() for h in msp.query("HATCH")}
    assert "AR-SAND" in hatches
    assert "ANSI31" in hatches
    assert len(list(msp.query("DIMENSION"))) >= 12


def test_dot30c_step4_plotly_sync_foundation_plan_and_slab_split_modes():
    info, results = _make_sample_project_and_results()

    fig_fnd = plot_foundation_plan_2d(info, results)
    assert len(fig_fnd.layout.shapes) >= 6

    fig_bot = plot_slab_rebar_plan_2d(info, results.slab_results, story_idx=0, layer_mode="Lớp dưới (Nhịp)")
    fig_top = plot_slab_rebar_plan_2d(info, results.slab_results, story_idx=0, layer_mode="Lớp trên (Mũ gối)")
    assert len(fig_bot.data) >= 1
    assert len(fig_top.data) >= 1
    assert any("2Ø12" in str(a.text) for a in fig_bot.layout.annotations)
