"""Kiểm thử Thuyết minh chi tiết tính toán nội lực Khung không gian 3D & đồng bộ Word/PDF (Đợt 6B / 6.7)."""

import io

from docx import Document

from core.analysis.building_analysis import analyze_full_building
from core.analysis.space_frame_analysis import analyze_full_building_3d
from core.analysis.space_frame_audit_report import (
    build_3d_beam_hand_check,
    build_3d_column_hand_check,
    build_3d_joint_equilibrium_check,
    build_3d_members_audit_rows,
    build_3d_nodes_audit_rows,
    build_3d_stiffness_summary_rows,
    build_space_frame_calc_memo,
    export_space_frame_audit_word_bytes,
    pick_default_3d_combo,
    pick_default_3d_wind_combo,
    pick_governing_3d_beam_id,
    pick_governing_3d_col_id,
)
from core.loads.dead_live_load import get_default_finishing_layers
from exporters.pdf_report_exporter import export_report_to_pdf_bytes
from exporters.word_report_exporter import export_report_to_word_bytes
from models.project_model import ProjectInfo
from models.result_model import ProjectResults


def test_dot6_3d_hand_checks_and_joint_equilibrium_standard_and_basement() -> None:
    """Phép thay số 12×12 dầm 3D, cột 3D 2 phương và cân bằng nút 6 DOF phải khớp tuyệt đối FEM 3D."""
    layers = get_default_finishing_layers()
    p_bm = ProjectInfo()
    p_bm.basement.enabled = True
    p_bm.basement.mode = "ban_ham"
    p_bm.elevator.enabled = True
    p_bm.elevator.shaft_type = "vach_btct"
    if hasattr(p_bm, "sync_substructure_with_grid"):
        p_bm.sync_substructure_with_grid()

    for info in (ProjectInfo(), p_bm):
        res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
        res3d = analyze_full_building_3d(
            info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d
        )
        sf_mod = res3d.space_frame_model

        stiff = build_3d_stiffness_summary_rows(sf_mod)
        assert len(stiff) >= 2

        c_main = pick_default_3d_combo(sf_mod, "ULS-1")
        c_wind = pick_default_3d_wind_combo(sf_mod, c_main)
        assert c_main == "ULS-1"
        assert c_wind.startswith("ULS-")

        nodes_rows = build_3d_nodes_audit_rows(sf_mod, c_main)
        mems_rows = build_3d_members_audit_rows(sf_mod, c_main)
        assert len(nodes_rows) == len(sf_mod["solve_nodes"]) and len(nodes_rows) >= res3d.space_frame_summary["n_nodes"]
        assert len(mems_rows) >= 20

        b_id = pick_governing_3d_beam_id(sf_mod, c_main)
        c_id = pick_governing_3d_col_id(sf_mod, c_wind)
        assert b_id and c_id

        bhc = build_3d_beam_hand_check(sf_mod, b_id, c_main)
        assert bhc["ok"] is True, f"Beam 3D hand check failed: err={bhc.get('max_err')}"
        assert bhc["max_err"] < 0.05

        chc = build_3d_column_hand_check(sf_mod, c_id, c_wind)
        assert chc["ok"] is True, f"Col 3D hand check failed: err={chc.get('max_err')}"
        assert chc["max_err"] < 0.05

        jhc = build_3d_joint_equilibrium_check(sf_mod, c_main)
        assert jhc["ok"] is True, f"Joint 3D equilibrium failed: err={jhc.get('free_dof_err')}"
        assert jhc["free_dof_err"] < 0.02

        memo = build_space_frame_calc_memo(info, res3d, combo_code=c_main, beam_id=b_id, col_id=c_id, col_combo_code=c_wind)
        assert "THUYẾT MINH CHI TIẾT TÍNH TOÁN NỘI LỰC KHUNG KHÔNG GIAN 3D" in memo
        assert b_id in memo and c_id in memo and "KHỚP TUYỆT ĐỐI" in memo


def test_dot6_3d_audit_word_and_report_exporters_sync() -> None:
    """Xuất file Word thẩm tra 3D riêng + đồng bộ vào Word & PDF báo cáo tổng hợp."""
    info = ProjectInfo()
    info.analysis_mode = "3D"
    layers = get_default_finishing_layers()
    res2d = analyze_full_building(info, layers, include_wind=True, use_wall_layout=True)
    res3d = analyze_full_building_3d(
        info, layers, include_wind=True, use_wall_layout=True, rigid_diaphragm=True, res2d_ref=res2d
    )

    standalone_docx = export_space_frame_audit_word_bytes(info, res3d)
    assert len(standalone_docx) > 8000
    d_st = Document(io.BytesIO(standalone_docx))
    txt_st = "\n".join(p.text for p in d_st.paragraphs)
    assert "KHUNG KHÔNG GIAN 3D" in txt_st and "Bảng A." in txt_st

    full_docx = export_report_to_word_bytes(info, ProjectResults(), building_analysis=res3d, finishing_layers=layers)
    assert len(full_docx) > 10000
    d_full = Document(io.BytesIO(full_docx))
    txt_full = "\n".join(p.text for p in d_full.paragraphs)
    assert "3.0.3D." in txt_full and "Bảng 3.0.3Da." in txt_full

    full_pdf = export_report_to_pdf_bytes(info, ProjectResults(), building_analysis=res3d, finishing_layers=layers)
    assert full_pdf[:4] == b"%PDF" and len(full_pdf) > 5000
