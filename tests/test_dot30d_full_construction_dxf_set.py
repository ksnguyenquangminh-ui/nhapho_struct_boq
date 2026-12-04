"""Bộ kiểm định Đợt 30D: Chi tiết Cầu thang, Cấu kiện phụ (Thang máy/Tầng hầm/Lanh tô/Bể ngầm), BBS trên CAD & Trọn bộ KC-01 -> KC-xx sẵn sàng Publish A3."""

import io

import ezdxf

from exporters.cad_standards import FONT_REGULAR_STYLE, STANDARD_BLOCK_NAMES, STANDARD_LAYERS
from exporters.dxf_construction_set import export_full_construction_dxf_bundle
from exporters.dxf_sketch_exporter import export_full_construction_dxf_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def _build_full_project_and_results():
    info = ProjectInfo(
        project_name="Nhà Phố Nguyễn Gia Full 30D",
        client_name="Anh Minh",
        location="Quận Tân Phú, TP.HCM",
    )
    info.soil.foundation_type = "Móng cọc ép"
    info.soil.pile_section_mm = 250
    info.stairwell.enabled = True
    if getattr(info, "elevator", None) is not None:
        info.elevator.enabled = True
        info.elevator.capacity_kg = 450
    if getattr(info, "basement", None) is not None:
        info.basement.enabled = True
    info.ensure_story_layouts()
    info.stories[0].front_cantilever_m = 1.2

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
        }
    ]
    results.column_results = [
        {
            "col_id": f"C{ax}-T1",
            "axis_label": ax,
            "story_name": info.stories[0].name,
            "b_mm": 250,
            "h_mm": 200,
            "height_m": 3.4,
            "rebar_count": 6,
            "rebar_diam_mm": 18,
            "stirrup_label": "Ø8a100/200",
        }
        for ax in ("1-A", "1-B", "2-A", "2-B")
    ]
    results.beam_results = [
        {
            "beam_id": "DN1-T1",
            "story_name": info.stories[0].name,
            "b_mm": 200,
            "h_mm": 350,
            "span_m": 4.0,
            "left_support_name": "A",
            "right_support_name": "B",
            "top_left": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
            "bot_mid": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
            "top_right": {"main_count": 2, "main_diam_mm": 16, "add_count": 1, "add_diam_mm": 16},
            "shear": {"label": "Ø8a150/200"},
        }
    ]
    results.slab_results = [
        {
            "story_name": "Sàn Tầng 2",
            "panel_id": "S1",
            "lx_m": 4.0,
            "ly_m": 4.5,
            "thickness_mm": 120,
            "bot_short": {"label": "Ø10a150"},
            "bot_long": {"label": "Ø10a200"},
            "top_short": {"label": "Ø10a150", "As_prov_mm2_m": 523.6},
            "top_long": {"label": "Ø10a200", "As_prov_mm2_m": 392.7},
        }
    ]
    results.stair_results = [
        {
            "stair_id": "CT1",
            "stair_type_code": "2_ve_chu_U",
            "stair_type_name": "Thang 2 vế chữ U",
            "flight_width_m": 1.05,
            "landing_width_m": 1.10,
            "flight_run_m": 2.40,
            "step_rise_mm": 165,
            "step_tread_mm": 260,
            "total_steps": 21,
            "flight1_steps": 10,
            "waist_thickness_mm": 120,
            "landing_beam_b_mm": 200,
            "landing_beam_h_mm": 300,
            "main_bot_label": "Ø10a150",
            "top_sup_label": "Ø10a150",
            "dist_rebar_label": "Ø8a200",
        }
    ]
    results.aux_results = [
        {
            "kind": "elevator",
            "capacity_kg": 450,
            "shaft_w_m": 1.6,
            "pit_depth_m": 1.4,
            "pit_wall_mm": 200,
            "pit_slab_mm": 250,
            "pit_slab_rebar_label": "2 LỚP Ø12a150",
            "pit_wall_rebar_label": "2 LỚP Ø10a150",
        },
        {
            "kind": "basement",
            "plan_W_m": 4.5,
            "clear_height_m": 2.4,
            "wall_thick_mm": 250,
            "bottom_slab_mm": 300,
            "wall_rebar_v_outer": "Ø12a150 (2 lớp)",
            "slab_rebar_label": "Ø12a150 (2 lớp)",
        },
    ]
    return info, results


def test_dot30d_full_construction_dxf_set_kc01_to_kcxx_publish_ready():
    info, results = _build_full_project_and_results()
    bundle = export_full_construction_dxf_bundle(info, results)
    dxf_bytes = bundle["dxf_bytes"]
    manifest = bundle["sheet_manifest"]

    assert len(dxf_bytes) > 40000
    # Đủ trọn bộ tối thiểu 10 tờ: KC-01 (TM), KC-02 (MB Móng), KC-03 (CT Móng), Cột, MB Dầm, CT Dầm, Sàn Dưới, Sàn Trên, Thang, Phụ, BBS
    assert bundle["sheet_count"] >= 10
    expected_codes = [f"KC-{i + 1:02d}" for i in range(len(manifest))]
    assert [m["sheet_code"] for m in manifest] == expected_codes

    # Kiểm chứng file DXF đọc lại bằng ezdxf: Font Tahoma, 12 Layer, 6 Block, Paper Space Layouts khóa Viewport
    doc = ezdxf.read(io.StringIO(dxf_bytes.decode("utf-8")))
    assert doc.header["$INSUNITS"] == 4
    assert FONT_REGULAR_STYLE in doc.styles
    for ly_name, *_ in STANDARD_LAYERS:
        assert ly_name in doc.layers
    for blk_name in STANDARD_BLOCK_NAMES:
        assert blk_name in doc.blocks

    layout_names = set(doc.layouts.names())
    for item in manifest:
        ln = item["layout_name"]
        assert ln in layout_names
        vps = list(doc.layouts.get(ln).query("VIEWPORT"))
        assert any(vp.dxf.layer == "KC_DEFPOINTS" and (int(vp.dxf.flags) & 16384) for vp in vps)

    texts = "\n".join(e.dxf.text for e in doc.modelspace().query("TEXT"))
    assert "TCVN 2737:2023" in texts
    assert "MẶT BẰNG BỐ TRÍ MÓNG - GIẰNG MÓNG - ĐÀ KIỀNG" in texts
    assert "MẶT BẰNG BỐ TRÍ CỘT" in texts
    assert "MẶT BẰNG BỐ TRÍ DẦM" in texts
    assert "MẶT BẰNG BỐ TRÍ THÉP SÀN LỚP DƯỚI" in texts
    assert "MẶT BẰNG BỐ TRÍ THÉP SÀN LỚP TRÊN" in texts
    assert "TÁCH GÓC LÕM" in texts
    assert "HỐ PÍT THANG MÁY" in texts
    assert "PVC WATERSTOP" in texts
    assert "BẢNG THỐNG KÊ SỐ HIỆU CỐT THÉP" in texts
    assert "BẢNG TỔNG HỢP ĐẶT HÀNG CỐT THÉP" in texts

    # Kiểm tra facade tương thích
    raw_bytes = export_full_construction_dxf_bytes(info, results)
    assert len(raw_bytes) > 40000


def test_dot30d_p6_export_wires_full_construction_dxf_set():
    from pathlib import Path

    p6_src = Path("ui/pages/p6_export.py").read_text(encoding="utf-8")
    assert "export_full_construction_dxf_bundle" in p6_src
    assert 'key=f"p6_dl_dxf_full_{ver}"' in p6_src
    assert "HoSoBanVeThiCong_A3_KC01_" in p6_src
    assert "expanded=False" in p6_src
