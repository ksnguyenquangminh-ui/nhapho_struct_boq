"""Kiểm thử Đợt 48B (cập nhật Đợt 55): 1 Hồ sơ Dự án Chung (SSOT) -> 2 Nhánh (Thiết kế Nhà Phố & Thiết kế Nhà Thép) + Sidebar động."""

from __future__ import annotations

import ast
import io
from pathlib import Path

import ezdxf
from streamlit.testing.v1 import AppTest

from core.project_profile import (
    STEEL_WORKFLOW_MODULES,
    WORKSPACE_BRANCH_HOME,
    WORKSPACE_BRANCH_STEEL,
    WORKSPACE_BRANCH_TOWNHOUSE,
)
from exporters.dxf_sheet_kc01_notes import export_kc01_general_notes_dxf_bytes
from models.project_model import ProjectInfo
from ui.components.workflow_status import STEPS, _compute_sigs_light

APP_FILE = Path(__file__).resolve().parents[1] / "app.py"


def test_dot48b_shared_profile_serialization_and_legacy_json_compat() -> None:
    """Các trường Hồ sơ Dự án Chung lưu/nạp chuẩn và bỏ qua an toàn khóa site_management từ tệp cũ."""
    info = ProjectInfo(
        project_name="Nhà phố 5 tầng Nguyễn Gia",
        location="TP. Hồ Chí Minh",
        address="128 Đường số 5, Phú Thọ Hòa",
        project_type="Xây mới nhà phố",
        client_name="Ông Trần Văn B",
        client_phone="0909123456",
        design_unit="CTy TNHH Nguyễn Gia",
        engineer_name="KS. Nguyễn Quang Minh",
        contractor_name="CTy Thi Công Nguyễn Gia",
        supervisor_name="TVGS ABC",
        permit_number="99/GPXD-2026",
        prelim_area_m2=365.0,
    )
    raw = info.to_dict()
    raw["site_management"] = {"mode": "standalone", "quote_items": []}
    reloaded = ProjectInfo.from_dict(raw)

    assert reloaded.project_name == "Nhà phố 5 tầng Nguyễn Gia"
    assert reloaded.address == "128 Đường số 5, Phú Thọ Hòa"
    assert reloaded.supervisor_name == "TVGS ABC"
    assert reloaded.permit_number == "99/GPXD-2026"
    assert reloaded.prelim_area_m2 == 365.0
    assert not hasattr(reloaded, "site_management")


def test_dot48b_admin_fields_do_not_invalidate_fem_struct_sig() -> None:
    """Sửa thông tin hành chính ở Hồ sơ Dự án Chung không làm báo cũ oan chữ ký kết cấu struct_sig."""
    info = ProjectInfo()
    _, sig1 = _compute_sigs_light(info, [])

    info.project_name = "Tên mới Đợt 55"
    info.address = "Địa chỉ mới"
    info.supervisor_name = "Đơn vị giám sát mới"
    info.contractor_name = "Nhà thầu mới"
    info.permit_number = "888/GPXD"
    info.prelim_area_m2 = 400.0
    _, sig2 = _compute_sigs_light(info, [])

    assert sig1 == sig2


def test_dot48b_e2e_shared_profile_to_townhouse_and_steel_branches() -> None:
    """E2E: Hồ sơ Dự án Chung -> Thiết kế Nhà Thép (sidebar 6 mô-đun thép) -> Thiết kế Nhà Phố (sidebar 6 bước kết cấu)."""
    at = AppTest.from_file(str(APP_FILE), default_timeout=90.0).run(timeout=90.0)
    assert not at.exception, f"Boot home exception: {at.exception}"
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_HOME
    assert len(STEPS) == 6

    name_inp = next(t for t in at.text_input if t.key == "home_proj_name_0")
    name_inp.set_value("Công trình Kết cấu Đợt 55").run(timeout=90.0)
    assert not at.exception

    next(b for b in at.button if b.key == "home_enter_steel_btn_0").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_STEEL
    for idx in range(len(STEEL_WORKFLOW_MODULES)):
        assert any(b.key == f"sb_steel_mod_{idx}" for b in at.button)
    assert not any(b.key == "sb_nav_step_0" for b in at.button)
    assert any(b.key == "ctx_btn_home" for b in at.button)

    next(b for b in at.button if b.key == "ctx_btn_switch_branch").click().run(timeout=90.0)
    assert not at.exception
    assert at.session_state["workspace_branch"] == WORKSPACE_BRANCH_TOWNHOUSE
    for idx in range(6):
        assert any(b.key == f"sb_nav_step_{idx}" for b in at.button)
    assert not any(b.key == "sb_nav_step_6" for b in at.button)
    assert not any(t.key == "t1_proj_name_0" for t in at.text_input)


def test_dot55_kc01_tcvn6084_and_steel_page_widgets_have_help() -> None:
    """Giữ kiểm tra KC-01 dẫn chiếu TCVN 6084:2012 và mọi widget nhập liệu/button trang mới có help=."""
    raw = export_kc01_general_notes_dxf_bytes(ProjectInfo(project_name="KC01 55"))
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8", errors="ignore")))
    all_txt = " ".join(e.dxf.text for e in doc.modelspace().query("TEXT"))
    assert "TCVN 6084:2012" in all_txt

    p_ui = Path("ui/pages/p_steel_design.py")
    tree = ast.parse(p_ui.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"button", "selectbox", "number_input", "text_input"}:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"Widget st.{node.func.attr} tại dòng {node.lineno} thiếu help="
