"""Kiểm thử hồi quy Đợt 58C: Thuyết minh Tính Tải trọng, Nội lực 2D/3D, Tính Thép & Liên kết trên UI và Word 12pt."""

from __future__ import annotations

import io
from pathlib import Path

import docx
from streamlit.testing.v1 import AppTest

from core.steel.steel_space_frame_3d import (
    run_steel_townhouse_space_frame_3d,
    run_zamil_space_frame_3d,
)
from core.steel.townhouse_connections_boq import build_steel_townhouse_connections_and_boq
from core.steel.zamil_connections_boq import build_zamil_connections_and_boq
from exporters.steel_townhouse_exporters import export_steel_townhouse_word_bytes
from exporters.steel_zamil_exporters import export_zamil_word_bytes
from models.project_model import ProjectInfo
from utils.steel_calc_notes import (
    build_steel_townhouse_connections_memo,
    build_steel_townhouse_design_memo,
    build_steel_townhouse_fem_memo,
    build_steel_townhouse_load_memo,
    build_zamil_connections_memo,
    build_zamil_design_memo,
    build_zamil_fem_memo,
    build_zamil_load_memo,
)

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot58c_all_8_steel_calc_memos_and_word_12pt_sync():
    """Cả 8 thuyết minh (Tải, Nội lực 2D/3D, Tính thép, Liên kết) sinh đầy đủ công thức/thay số và nhúng sạch vào Word 12pt."""
    info = ProjectInfo(project_name="Công trình Thép 58C", location="TP. Hồ Chí Minh", wind_zone="II", terrain_category="B")

    # 1. Khung Zamil
    z_cb = build_zamil_connections_and_boq(info)
    z_3d = run_zamil_space_frame_3d(info, fem_2d=z_cb["fem"])
    assert "TCVN 2737:2023" in build_zamil_load_memo(info, z_cb["fem"]["loads"])
    assert "6 DOF" in build_zamil_fem_memo(info, z_cb["fem"], z_3d)
    assert "varphi_b" in build_zamil_design_memo(info, z_cb["design"])
    assert "Bản đế" in build_zamil_connections_memo(info, z_cb)

    z_doc = docx.Document(io.BytesIO(export_zamil_word_bytes(info, fem=z_cb["fem"], design=z_cb["design"], conn_boq=z_cb)))
    z_txt = "\n".join(p.text for p in z_doc.paragraphs)
    assert "KHÔNG GIAN 3D (6 DOF/NÚT)" in z_txt
    assert "φ_x" in z_txt and "φ_b" in z_txt
    assert "Ép cục bộ bê tông cổ móng" in z_txt
    for p in z_doc.paragraphs:
        for r in p.runs:
            if r.text.strip() and r.font.size is not None:
                assert r.font.size.pt >= 12.0

    # 2. Nhà phố Khung thép + Sàn Deck
    t_cb = build_steel_townhouse_connections_and_boq(info)
    t_3d = run_steel_townhouse_space_frame_3d(info, fem_2d=t_cb["fem"])
    assert "Sàn Deck" in build_steel_townhouse_load_memo(info, t_cb["fem"]["loads"])
    assert "ULS-3D-BIAX" in build_steel_townhouse_fem_memo(info, t_cb["fem"], t_3d)
    assert "Giai đoạn 1" in build_steel_townhouse_design_memo(info, t_cb["design"])
    assert "TCVN 5575:2024" in build_steel_townhouse_connections_memo(info, t_cb)

    t_doc = docx.Document(io.BytesIO(export_steel_townhouse_word_bytes(info, fem=t_cb["fem"], design=t_cb["design"], conn_boq=t_cb)))
    t_txt = "\n".join(p.text for p in t_doc.paragraphs)
    assert "KHÔNG GIAN 3D (6 DOF/NÚT)" in t_txt
    assert "Giai đoạn 1 (Thi công đổ BT ướt" in t_txt
    assert "ULS-3D-BIAX" in t_txt
    for p in t_doc.paragraphs:
        for r in p.runs:
            if r.text.strip() and r.font.size is not None:
                assert r.font.size.pt >= 12.0


def test_dot58c_e2e_calc_note_expanders_in_both_steel_branches():
    """E2E: Expander thuyết minh tính nội lực và tính thép hiển thị đúng tại Bước 3 & Bước 4 cả 2 phân hệ Nhà Thép."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "steel_enter_zamil_0").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "zamil_top_step_3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Thuyết minh tính toán chi tiết Bền – Ổn định Thép" in e.label for e in at.expander)

    next(b for b in at.button if b.key == "sb_steel_sub_multi").click().run(timeout=90.0)
    next(b for b in at.button if b.key == "multi_top_step_3_0").click().run(timeout=90.0)
    assert not at.exception
    assert any("Thuyết minh tính toán chi tiết Sàn Deck" in e.label for e in at.expander)
