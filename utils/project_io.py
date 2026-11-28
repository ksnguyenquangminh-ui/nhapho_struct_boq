"""Lưu trữ, đóng gói di động (.json) và đọc lại toàn bộ dữ liệu công trình an toàn cho cả Local & Web Cloud."""

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "data" / "projects"
CURRENT_SCHEMA_VERSION = "1.1"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", (name or "").strip(), flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "_", cleaned)
    return cleaned or "du_an_nha_pho"


def get_suggested_project_filename(project_info: ProjectInfo) -> str:
    """Trả về tên file .json gợi ý an toàn cho thao tác tải xuống trên trình duyệt."""
    return f"{_sanitize_filename(getattr(project_info, 'project_name', ''))}.json"


def is_cloud_runtime() -> bool:
    """
    Nhận diện ứng dụng đang chạy trên Web Cloud công khai (Streamlit Community Cloud / container).
    Hỗ trợ biến môi trường NHAPHO_STORAGE_MODE=cloud|local để kiểm thử hoặc ghi đè chủ động.
    """
    override = os.environ.get("NHAPHO_STORAGE_MODE", "").strip().lower()
    if override == "cloud":
        return True
    if override == "local":
        return False

    if Path("/mount/src").exists():
        return True
    for env_k in ("STREAMLIT_SHARING_MODE", "STREAMLIT_CLOUD", "IS_STREAMLIT_CLOUD"):
        if os.environ.get(env_k):
            return True
    if os.environ.get("HOSTNAME", "").lower().startswith("streamlit"):
        return True
    return False


def migrate_project_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Chuẩn hóa & chuyển đổi payload JSON từ các phiên bản cũ/khác về cấu trúc hiện hành."""
    if not isinstance(raw, dict):
        raise ValueError("Nội dung JSON không phải đối tượng dự án hợp lệ.")

    # Hỗ trợ cả file chỉ lưu trực tiếp ProjectInfo (không bọc khóa project_info)
    if "project_info" not in raw:
        if any(k in raw for k in ("grid", "stories", "project_name", "materials")):
            raw = {
                "schema_version": str(raw.get("schema_version", "1.0")),
                "project_info": raw,
                "geometry": {},
                "results": {},
            }
        else:
            raise ValueError("File JSON thiếu cấu trúc dữ liệu dự án ('project_info').")

    p_info = raw.get("project_info")
    if not isinstance(p_info, dict):
        raise ValueError("Trường 'project_info' trong file JSON không hợp lệ.")

    geom = raw.get("geometry")
    res = raw.get("results")
    return {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "source_schema_version": str(raw.get("schema_version", "1.0")),
        "project_info": p_info,
        "geometry": geom if isinstance(geom, dict) else {},
        "results": res if isinstance(res, dict) else {},
    }


def build_project_payload(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
) -> Dict[str, Any]:
    return {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "project_info": project_info.to_dict(),
        "geometry": geometry.to_dict(),
        "results": results.to_dict(),
    }


def serialize_project_bytes(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
) -> bytes:
    """Đóng gói toàn bộ dự án thành bytes UTF-8 JSON để người dùng tải trực tiếp về máy cá nhân."""
    payload = build_project_payload(project_info, geometry, results)
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def load_project_from_bytes(raw_bytes: bytes) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults]:
    """Đọc, kiểm tra và chuyển đổi dự án từ nội dung file .json (hỗ trợ cả UTF-8 có BOM)."""
    if not raw_bytes:
        raise ValueError("File tải lên rỗng.")
    try:
        text = raw_bytes.decode("utf-8-sig")
        raw = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"File không đúng định dạng JSON UTF-8 hợp lệ ({exc}).") from exc

    migrated = migrate_project_payload(raw)
    info = ProjectInfo.from_dict(migrated["project_info"])
    info.ensure_story_layouts()
    geometry = BuildingGeometry.from_dict(migrated["geometry"])
    results = ProjectResults.from_dict(migrated["results"])
    return info, geometry, results


def list_saved_projects() -> List[Path]:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(PROJECTS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)


def save_project(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
    filename: str | None = None,
) -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    file_stem = _sanitize_filename(filename or project_info.project_name)
    target_path = PROJECTS_DIR / f"{file_stem}.json"

    target_path.write_bytes(serialize_project_bytes(project_info, geometry, results))
    return target_path


def load_project(file_path: Path) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults]:
    return load_project_from_bytes(file_path.read_bytes())
