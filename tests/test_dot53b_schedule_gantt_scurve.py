"""Kiểm thử hồi quy Đợt 53B: Biểu đồ Gantt, Đường cong S-Curve Tab 5 & dẫn chiếu TCVN 6084:2012 trên KC-01."""

from __future__ import annotations

import ast
import io
import pathlib

import ezdxf

from core.site_analytics import build_site_comparison_analytics
from exporters.dxf_sheet_kc01_notes import export_kc01_general_notes_dxf_bytes
from models.project_model import ProjectInfo
from models.site_management_model import (
    AcceptanceRecord,
    DailyDiaryEntry,
    DailyMaterialEntry,
)


def test_dot53b_gantt_and_scurve_with_ahead_ontime_delayed_and_spend():
    info = ProjectInfo(project_name="Nhà phố Test 53B")
    sm = info.site_management
    sm.contract.start_date = "2026-03-01"
    sm.contract.original_value_vnd = 1_000_000_000.0
    sm.quote_items = []
    sm.addenda = []
    sm.acceptance_records = [
        AcceptanceRecord(
            record_no="NT-01",
            stage="Phần Móng & Ngầm",
            title="Nghiệm thu cốt thép đài móng",
            planned_date="2026-03-15",
            inspect_date="2026-03-13",
            status="Đạt",
        ),
        AcceptanceRecord(
            record_no="NT-02",
            stage="Phần Thân",
            title="Nghiệm thu cốt thép dầm sàn tầng 2",
            planned_date="2026-04-01",
            inspect_date="2026-04-06",
            status="Đạt",
        ),
        AcceptanceRecord(
            record_no="NT-03",
            stage="Phần Hoàn Thiện",
            title="Nghiệm thu xây tô hoàn thiện",
            planned_date="2026-04-20",
            inspect_date="",
            status="Chưa thực hiện",
        ),
    ]
    sm.diary_entries = [
        DailyDiaryEntry(
            date="2026-03-15",
            material_entries=[
                DailyMaterialEntry(
                    material_name="Bê tông tươi B25",
                    material_group="Bê tông thương phẩm",
                    unit="m³",
                    quantity=100.0,
                    unit_price_vnd=1_500_000.0,
                    qc_status="Đạt",
                )
            ],
        ),
        DailyDiaryEntry(
            date="2026-04-06",
            material_entries=[
                DailyMaterialEntry(
                    material_name="Thép CB400-V",
                    material_group="Cốt thép xây dựng",
                    unit="kg",
                    quantity=10_000.0,
                    unit_price_vnd=20_000.0,
                    qc_status="Đạt",
                )
            ],
        ),
    ]

    ana = build_site_comparison_analytics(info)
    gantt = ana["gantt_rows"]
    scurve = ana["scurve_rows"]
    kpi = ana["kpi"]

    assert len(gantt) == 3
    assert gantt[0]["Mã trạng thái"] == "ahead"
    assert gantt[0]["Chênh lệch (ngày)"] == -2
    assert gantt[1]["Mã trạng thái"] == "delayed"
    assert gantt[1]["Chênh lệch (ngày)"] == 5
    assert gantt[2]["Mã trạng thái"] == "pending"

    assert kpi["total_milestones"] == 3
    assert kpi["completed_milestones"] == 2
    assert kpi["delayed_milestones"] == 1
    assert kpi["actual_progress_pct"] == 66.7
    assert kpi["planned_progress_pct"] == 66.7

    assert len(scurve) >= 4
    # Ngày cuối kế hoạch 2026-04-20 đạt 100% kế hoạch, không kéo đường thực tế sang tương lai
    last_pt = scurve[-1]
    assert last_pt["Ngày"] == "2026-04-20"
    assert last_pt["Kế hoạch tiến độ (%)"] == 100.0
    assert last_pt["Thực tế hoàn thành (%)"] is None

    # Ngày 2026-04-06 có đủ cả 3 chỉ số (Kế hoạch, Thực tế, Thực chi %)
    pt_apr6 = next(r for r in scurve if r["Ngày"] == "2026-04-06")
    assert pt_apr6["Thực tế hoàn thành (%)"] == 66.7
    assert pt_apr6["Thực chi lũy kế (% Ngân sách)"] == 35.0


def test_dot53b_gantt_and_scurve_handle_empty_acceptance_safely():
    info = ProjectInfo(project_name="Công trình trống 53B")
    info.site_management.acceptance_records = []
    ana = build_site_comparison_analytics(info)
    assert ana["gantt_rows"] == []
    assert ana["scurve_rows"] == []
    assert ana["kpi"]["actual_progress_pct"] == 0.0
    assert ana["kpi"]["planned_progress_pct"] == 0.0


def test_dot53b_kc01_includes_tcvn6084_and_tab5_ui_widgets_have_help():
    raw = export_kc01_general_notes_dxf_bytes(ProjectInfo(project_name="KC01 53B"))
    doc = ezdxf.read(io.StringIO(raw.decode("utf-8", errors="ignore")))
    all_txt = " ".join(e.dxf.text for e in doc.modelspace().query("TEXT"))
    assert "TCVN 6084:2012" in all_txt

    # Kiểm tra toàn bộ widget nhập liệu mới trong p7_analytics_tab.py đều có help=
    p_ui = pathlib.Path("ui/components/p7_analytics_tab.py")
    tree = ast.parse(p_ui.read_text(encoding="utf-8"))
    input_widgets = {"selectbox", "radio", "multiselect", "slider", "number_input", "text_input", "checkbox", "toggle", "date_input"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in input_widgets:
            kw_names = {kw.arg for kw in node.keywords}
            assert "help" in kw_names, f"Widget st.{node.func.attr} tại dòng {node.lineno} thiếu tham số help="
