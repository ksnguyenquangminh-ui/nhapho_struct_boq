from pathlib import Path

PROJECT_FILES = {
    "requirements.txt": """streamlit>=1.38.0
numpy>=1.26.0
pandas>=2.2.0
scipy>=1.13.0
plotly>=5.22.0
openpyxl>=3.1.5
python-docx>=1.1.2
ezdxf>=1.3.0
pytest>=8.3.0
""",
    "README.md": """# Ứng dụng Thiết kế Kết cấu & Bóc tách Khối lượng Nhà phố (< 7 tầng)

## Cách chạy nhanh trong VS Code
1. Tạo môi trường ảo: `python -m venv venv`
2. Kích hoạt môi trường ảo (Windows PowerShell): `.\\venv\\Scripts\\Activate.ps1`
3. Cài thư viện: `pip install -r requirements.txt`
4. Chạy ứng dụng web: `streamlit run app.py`
""",
    ".vscode/settings.json": """{
  "python.defaultInterpreterPath": "${workspaceFolder}/venv/Scripts/python.exe",
  "python.analysis.extraPaths": ["${workspaceFolder}"]
}
""",
    "app.py": '''"""Điểm khởi chạy chính của ứng dụng Web Kết cấu & BOQ Nhà phố."""
import streamlit as st

st.set_page_config(
    page_title="Kết cấu & BOQ Nhà phố",
    page_icon="🏗️",
    layout="wide",
)

st.title("🏗️ Hệ thống Thiết kế Kết cấu & Bóc tách Khối lượng Nhà phố")
st.caption("Quy mô nhà phố dân dụng dưới 7 tầng | Tiêu chuẩn áp dụng: TCVN 5574:2018 & TCVN 2737:2023")

st.info("Khung dự án đã khởi tạo thành công. Chọn từng module ở bước tiếp theo để phát triển.")
''',
    # 1. Config
    "config/__init__.py": "",
    "config/materials.py": '"""Bảng tra cường độ Bê tông (B15-B35) và Cốt thép (CB240-T, CB300-V, CB400-V) theo TCVN 5574:2018."""\n',
    "config/rebar_catalog.py": '"""Danh mục đường kính cốt thép (D6-D25), diện tích mặt cắt (mm2) và trọng lượng riêng (kg/m)."""\n',
    "config/load_standards.py": '"""Hệ số vượt tải, hoạt tải nhà ở, thông số áp lực gió theo TCVN 2737:2023."""\n',
    "config/boq_norms.py": '"""Hệ số nối chồng, móc neo, hao hụt vật liệu và quy tắc đo bóc khối lượng."""\n',
    # 2. Models
    "models/__init__.py": "",
    "models/project_model.py": '"""Dataclass lưu thông tin chung dự án, số tầng, lưới trục, chiều cao tầng."""\n',
    "models/geometry_model.py": '"""Dataclass định nghĩa cấu kiện: Sàn, Dầm, Cột, Cầu thang, Móng."""\n',
    "models/result_model.py": '"""Dataclass lưu kết quả nội lực (M, Q, N), bố trí thép và tổng hợp BOQ."""\n',
    # 3. Core - Loads
    "core/__init__.py": "",
    "core/loads/__init__.py": "",
    "core/loads/dead_live_load.py": '"""Tính tĩnh tải các lớp cấu tạo sàn, tải tường xây trên dầm và hoạt tải sử dụng."""\n',
    "core/loads/wind_load.py": '"""Tính tải trọng gió tĩnh tác dụng lên khung nhà phố dưới 7 tầng."""\n',
    "core/loads/load_combinations.py": '"""Tổ hợp tải trọng cơ bản theo TTGH1 (bền) và TTGH2 (biến dạng/nứt)."""\n',
    # 3. Core - Analysis
    "core/analysis/__init__.py": "",
    "core/analysis/slab_analysis.py": '"""Phân tích nội lực ô sàn 1 phương và 2 phương."""\n',
    "core/analysis/beam_analysis.py": '"""Phân tích nội lực dầm đơn và dầm liên tục nhiều nhịp."""\n',
    "core/analysis/frame_solver.py": '"""Bộ giải khung phẳng 2D theo phương pháp phần tử hữu hạn (độ cứng trực tiếp)."""\n',
    "core/analysis/load_transfer.py": '"""Truyền tải trọng từ Sàn -> Dầm -> Cột -> Tải chân cột xuống Móng."""\n',
    # 3. Core - Design
    "core/design/__init__.py": "",
    "core/design/slab_design.py": '"""Tính toán & bố trí cốt thép sàn lớp dưới, thép mũ lớp trên, kiểm tra độ võng."""\n',
    "core/design/beam_design.py": '"""Tính toán thép dọc chịu uốn, thép đai chịu cắt, chiều dài neo và cắt thép dầm."""\n',
    "core/design/column_design.py": '"""Tính toán thép cột chịu nén lệch tâm và kiểm tra hàm lượng cốt thép."""\n',
    "core/design/stair_design.py": '"""Tính toán cốt thép bản thang, dầm chiếu nghỉ và dầm chiếu tới."""\n',
    "core/design/foundation_design.py": '"""Tính toán móng đơn, móng băng và đài cọc ép (chịu uốn, chọc thủng, tải cọc)."""\n',
    "core/design/aux_elements.py": '"""Tính toán cấu kiện phụ: lanh tô, ban công/ô văng, bể nước ngầm, bể tự hoại."""\n',
    # 3. Core - BOQ
    "core/boq/__init__.py": "",
    "core/boq/earthwork_boq.py": '"""Bóc tách khối lượng đào đất hố móng, đắp đất, vận chuyển và bê tông lót."""\n',
    "core/boq/concrete_boq.py": '"""Bóc tách khối lượng bê tông (m3) từng cấu kiện có trừ giao nhau."""\n',
    "core/boq/rebar_boq.py": '"""Thống kê chi tiết hình dạng, chiều dài, nối chồng và khối lượng cốt thép (kg)."""\n',
    "core/boq/formwork_boq.py": '"""Bóc tách diện tích ván khuôn (m2) cho móng, cột, dầm, sàn, cầu thang."""\n',
    "core/boq/boq_aggregator.py": '"""Tổng hợp bảng khối lượng toàn công trình theo từng tầng và hạng mục."""\n',
    # 4. Exporters
    "exporters/__init__.py": "",
    "exporters/excel_boq_exporter.py": '"""Xuất bảng thống kê cốt thép và BOQ ra file Excel (.xlsx)."""\n',
    "exporters/word_report_exporter.py": '"""Xuất thuyết minh tính toán kết cấu ra file Word (.docx)."""\n',
    "exporters/dxf_sketch_exporter.py": '"""Xuất bản vẽ sơ đồ mặt cắt bố trí thép cơ bản sang AutoCAD (.dxf)."""\n',
    # 5. Utils
    "utils/__init__.py": "",
    "utils/plotting.py": '"""Vẽ biểu đồ nội lực (M, Q, N), sơ đồ lưới trục và mặt cắt bố trí thép."""\n',
    "utils/validators.py": '"""Kiểm tra tính hợp lệ dữ liệu đầu vào và cảnh báo vi phạm cấu tạo TCVN."""\n',
    "utils/project_io.py": '"""Lưu trữ và đọc lại dữ liệu công trình dưới dạng file JSON."""\n',
    # 6. UI
    "ui/__init__.py": "",
    "ui/components/__init__.py": "",
    "ui/components/sidebar.py": '"""Thanh điều hướng quy trình 6 bước và quản lý file dự án."""\n',
    "ui/components/metric_cards.py": '"""Hiển thị thẻ chỉ số nhanh: tổng m2 sàn, định mức kg thép/m2, trạng thái kiểm tra."""\n',
    "ui/pages/__init__.py": "",
    "ui/pages/p1_project_setup.py": '"""Trang 1: Khai báo thông tin công trình, vật liệu, lưới trục, chiều cao tầng."""\n',
    "ui/pages/p2_loads.py": '"""Trang 2: Nhập và kiểm tra tải trọng sàn, tường xây, tải gió và tổ hợp."""\n',
    "ui/pages/p3_analysis.py": '"""Trang 3: Chạy tính toán nội lực và trực quan hóa biểu đồ M, Q, N."""\n',
    "ui/pages/p4_rebar_design.py": '"""Trang 4: Thiết kế cốt thép Sàn, Cầu thang, Dầm, Cột, Móng, Cấu kiện phụ."""\n',
    "ui/pages/p5_boq.py": '"""Trang 5: Bảng bóc tách và tổng hợp khối lượng Bê tông - Thép - Ván khuôn."""\n',
    "ui/pages/p6_export.py": '"""Trang 6: Xuất file Excel BOQ, Thuyết minh Word và bản vẽ DXF."""\n',
    # 7. Data
    "data/projects/.gitkeep": "",
    # 8. Tests
    "tests/__init__.py": "",
    "tests/test_slab_design.py": '"""Unit test kiểm chứng module tính thép sàn."""\n',
    "tests/test_beam_design.py": '"""Unit test kiểm chứng module tính thép dầm."""\n',
    "tests/test_column_design.py": '"""Unit test kiểm chứng module tính thép cột."""\n',
    "tests/test_boq.py": '"""Unit test kiểm chứng module bóc tách khối lượng."""\n',
}


def scaffold_project(base_dir: Path) -> None:
    created = 0
    skipped = 0
    for rel_path, content in PROJECT_FILES.items():
        file_path = base_dir / rel_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        if not file_path.exists():
            file_path.write_text(content, encoding="utf-8")
            created += 1
        else:
            skipped += 1

    print(f"Hoan tat! Da tao moi {created} file, bo qua {skipped} file da ton tai.")


if __name__ == "__main__":
    scaffold_project(Path(__file__).resolve().parent)