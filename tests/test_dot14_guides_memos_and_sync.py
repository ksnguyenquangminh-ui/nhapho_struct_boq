"""Kiểm thử Đợt 14: Hướng dẫn & Thuyết minh Động đất + 3 bài toán nâng cao (2D/3D/Word), Hand-Check Timoshenko & đồng bộ BOQ-BBS."""

import io
from pathlib import Path

from docx import Document

from core.analysis.advanced_and_seismic_guides import (
    ADVANCED_MECHANICS_GUIDES,
    SEISMIC_ACTIVATION_GUIDE_MD,
)
from core.analysis.building_analysis import analyze_full_building
from core.analysis.fem_audit_report import (
    build_beam_hand_check,
    build_column_hand_check,
    build_comprehensive_analysis_memo,
    build_joint_hand_check,
)
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_audit_report import (
    build_3d_beam_hand_check,
    build_3d_column_hand_check,
    build_3d_joint_equilibrium_check,
    build_space_frame_calc_memo,
    export_space_frame_audit_word_bytes,
    pick_default_3d_combo,
    pick_default_3d_wind_combo,
    pick_governing_3d_beam_id,
    pick_governing_3d_col_id,
)
from core.analysis.verification import verify_joint_equilibrium
from core.boq import BOQSettings
from core.boq.boq_aggregator import aggregate_project_boq
from core.design.aux_elements import design_lintel
from core.loads.dead_live_load import get_default_finishing_layers
from core.rebar_bbs_generator import generate_project_bbs_items
from exporters.word_report_exporter import export_analysis_audit_word_bytes
from models.project_model import ProjectInfo, get_effective_tie_beam_dims
from models.result_model import ProjectResults


def test_dot14_guides_content_and_ui_wiring():
    """Hướng dẫn Động đất & 3 bài toán nâng cao đủ 4 nội dung cốt lõi và gắn đúng vị trí bật/tắt Bước 2 & 3."""
    assert "Khi nào CẦN bật" in SEISMIC_ACTIVATION_GUIDE_MD
    assert "Cột khỏe – Dầm yếu" in SEISMIC_ACTIVATION_GUIDE_MD
    assert "135^\\circ" in SEISMIC_ACTIVATION_GUIDE_MD

    for key in ("timoshenko_rigid_zones", "rsa_cqc", "global_stability"):
        md = ADVANCED_MECHANICS_GUIDES[key]
        assert "1. Các thông số này là gì?" in md
        assert "2. Ảnh hưởng đến tính toán kết cấu" in md
        assert "3. Khi nào NÊN đưa vào tính toán" in md
        assert "4. Yêu cầu cấu tạo kết cấu đặc biệt" in md

    root = Path(__file__).resolve().parent.parent
    assert "SEISMIC_ACTIVATION_GUIDE_MD" in (root / "ui/components/p2_seismic_tab.py").read_text(encoding="utf-8")
    assert "SEISMIC_ACTIVATION_GUIDE_MD" in (root / "ui/pages/p3_analysis.py").read_text(encoding="utf-8")
    assert "ADVANCED_MECHANICS_GUIDES" in (root / "ui/components/p3_advanced_panel.py").read_text(encoding="utf-8")


def test_dot14_timoshenko_hand_checks_and_full_2d_3d_word_memos():
    """Bật Động đất + cả 3 bài toán nâng cao -> Hand-Check 2D/3D/Nút đều ĐẠT và Thuyết minh 2D/3D/Word đủ cả 4 phần."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    info.seismic.enabled = True
    info.enable_timoshenko_rigid_zones = True
    info.rigid_zone_factor = 0.50
    info.enable_seismic_rsa_cqc = True
    info.rsa_combination_rule = "CQC"
    info.enable_global_stability_check = True
    layers = get_default_finishing_layers()

    r2 = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True, include_seismic=True)
    r3 = analyze_full_building_3d(info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=r2, include_seismic=True)

    # 1. Hand-Check 2D (Beam + Column + Joint + 6-layer verify_joint_equilibrium) đều ĐẠT khi bật Timoshenko + Vùng nút cứng
    b0 = next(iter(r2.frame_bundles.values()))
    bm0 = next(m for m in b0.members if m.member_type == "beam")
    col0 = next(m for m in b0.members if m.member_type == "column")
    h2b = build_beam_hand_check(b0, bm0.id, "ULS-1")
    h2c = build_column_hand_check(b0, col0.id, "ULS-1")
    h2j = build_joint_hand_check(b0, "ULS-1")
    vj2 = verify_joint_equilibrium(b0, "ULS-1")
    assert h2b["ok"] is True, f"2D beam hand-check failed: err={h2b.get('max_err')}"
    assert h2c["ok"] is True, f"2D col hand-check failed: err={h2c.get('max_err')}"
    assert h2j["ok"] is True, f"2D joint hand-check failed: err={h2j.get('max_err')}"
    assert all(j.ok for j in vj2), "verify_joint_equilibrium failed with Timoshenko+Rigid Zones ON"

    # 2. Hand-Check 3D (Beam + Column + Joint) đều ĐẠT khi bật Timoshenko + Vùng nút cứng
    sf = r3.space_frame_model
    cm = pick_default_3d_combo(sf, "ULS-1")
    cw = pick_default_3d_wind_combo(sf, cm)
    h3b = build_3d_beam_hand_check(sf, pick_governing_3d_beam_id(sf, cm), cm)
    h3c = build_3d_column_hand_check(sf, pick_governing_3d_col_id(sf, cw), cw)
    h3j = build_3d_joint_equilibrium_check(sf, cm)
    assert h3b["ok"] is True, f"3D beam hand-check failed: err={h3b.get('max_err')}"
    assert h3c["ok"] is True, f"3D col hand-check failed: err={h3c.get('max_err')}"
    assert h3j["ok"] is True, f"3D joint hand-check failed: err={h3j.get('free_dof_err')}"

    # 3. Thuyết minh 2D & 3D đều có đầy đủ phần Động đất + 3 bài toán nâng cao + Cấu tạo đặc biệt
    memo_2d = build_comprehensive_analysis_memo(info, b0, full_building=r2, combo_code="ULS-1")
    memo_3d = build_space_frame_calc_memo(info, r3, combo_code=cm)
    for label, txt in (("2D", memo_2d), ("3D", memo_3d)):
        assert "THUYẾT MINH TÍNH TOÁN TẢI TRỌNG ĐỘNG ĐẤT" in txt, f"{label} thiếu thuyết minh Động đất"
        assert "THUYẾT MINH CÁC BÀI TOÁN KẾT CẤU NÂNG CAO" in txt, f"{label} thiếu thuyết minh bài toán nâng cao"
        assert "Timoshenko" in txt and "Vùng nút cứng" in txt, f"{label} thiếu Timoshenko/Rigid Zones"
        assert "Cột khỏe – Dầm yếu" in txt, f"{label} thiếu cấu tạo DCM"
        assert "Chống lật" in txt or "chống lật" in txt, f"{label} thiếu ổn định lật/trượt"
    assert "RSA" in memo_3d and "CQC" in memo_3d

    # 4. Xuất Word Kiểm chứng 2D & 3D đều chứa đầy đủ các phần thuyết minh mới
    w2 = Document(io.BytesIO(export_analysis_audit_word_bytes(info, b0, full_building=r2, combo_code="ULS-1")))
    w3 = Document(io.BytesIO(export_space_frame_audit_word_bytes(info, r3, combo_code=cm)))
    w2_txt = "\n".join(p.text for p in w2.paragraphs)
    w3_txt = "\n".join(p.text for p in w3.paragraphs)
    assert "THUYẾT MINH TÍNH TOÁN TẢI TRỌNG ĐỘNG ĐẤT" in w2_txt
    assert "THUYẾT MINH CÁC BÀI TOÁN KẾT CẤU NÂNG CAO" in w2_txt
    assert "THUYẾT MINH TÍNH TOÁN TẢI TRỌNG ĐỘNG ĐẤT" in w3_txt
    assert "THUYẾT MINH CÁC BÀI TOÁN KẾT CẤU NÂNG CAO" in w3_txt


def test_dot14_lintels_boq_bbs_sync():
    """Thay đổi num_lintels_per_floor trong BOQSettings đồng bộ trực tiếp cả BOQ lẫn BBS 11.7m."""
    info = ProjectInfo()
    info.ensure_story_layouts()
    res = ProjectResults()
    lin = design_lintel(
        lintel_id="LT-1",
        clear_span_m=1.6,
        wall_thickness_mm=200,
        wall_height_above_m=1.2,
        lintel_h_mm=200,
        concrete_grade=info.materials.concrete_grade,
        main_rebar_grade=info.materials.main_rebar_grade,
        stirrup_rebar_grade=info.materials.stirrup_rebar_grade,
    )
    res.aux_results = [lin.to_dict()]
    tb_b, tb_h = get_effective_tie_beam_dims(info)

    for n_lin in (4, 8):
        cfg = BOQSettings(num_lintels_per_floor=n_lin)
        boq = aggregate_project_boq(info, res, cfg)
        bbs = generate_project_bbs_items(info, res, tie_beam_b_mm=tb_b, tie_beam_h_mm=tb_h, num_lintels_per_floor=n_lin)
        lin_boq = sum(it.net_qty for it in boq.rebar_items if "Lanh tô" in it.element_name)
        lin_bbs = sum(float(it.total_weight_kg) for it in bbs if "Lanh tô" in it.element_name)
        assert lin_boq > 0 and lin_bbs > 0
        diff_pct = abs(lin_bbs - lin_boq) / max(lin_boq, 1e-6) * 100.0
        assert diff_pct < 15.0, f"Lintel BOQ={lin_boq:.2f} vs BBS={lin_bbs:.2f} lệch {diff_pct:.1f}% với n={n_lin}"
