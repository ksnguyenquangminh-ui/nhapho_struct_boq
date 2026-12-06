"""Lưu trữ, đóng gói di động (.json), quản lý phiên bản schema và migration tự động cho cả Local & Web Cloud."""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

logger = logging.getLogger(__name__)

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "data" / "projects"
CURRENT_SCHEMA_VERSION = "1.2"
PROJECT_FILE_EXT = ".boq"
SUPPORTED_PROJECT_EXTS = (".boq", ".json")


def _parse_schema_version(raw_ver: Any) -> Tuple[int, int]:
    """Chuyển chuỗi/số phiên bản (VD '0.9', '1', '1.2') thành tuple (major, minor) để so sánh an toàn."""
    if raw_ver is None:
        return (1, 0)
    s = str(raw_ver).strip().lstrip("vV")
    m = re.match(r"^(\d+)(?:\.(\d+))?", s)
    if not m:
        return (1, 0)
    major = int(m.group(1))
    minor = int(m.group(2)) if m.group(2) is not None else 0
    return (major, minor)


def _format_schema_version(ver: Tuple[int, int]) -> str:
    return f"{ver[0]}.{ver[1]}"


def _strip_known_project_ext(name: str) -> str:
    raw = (name or "").strip()
    low = raw.lower()
    for ext in SUPPORTED_PROJECT_EXTS:
        if low.endswith(ext):
            return raw[: -len(ext)].strip()
    return raw


def _sanitize_filename(name: str) -> str:
    base = _strip_known_project_ext(name)
    cleaned = re.sub(r"[^\w\s-]", "", base, flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "_", cleaned).strip("_")
    return cleaned or "du_an_nha_pho"


def get_suggested_project_filename(
    project_info: ProjectInfo,
    custom_name: str | None = None,
    ext: str = PROJECT_FILE_EXT,
) -> str:
    """Trả về tên file .boq gợi ý an toàn (hỗ trợ tên do người dùng tự đặt)."""
    raw_name = custom_name if (custom_name is not None and str(custom_name).strip()) else getattr(project_info, "project_name", "")
    clean_ext = ext if str(ext).startswith(".") else f".{ext}"
    return f"{_sanitize_filename(str(raw_name))}{clean_ext}"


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


# ------------------------------------------------------------------------------
# CHUỖI MIGRATION TỪNG PHIÊN BẢN SCHEMA (.json)
# ------------------------------------------------------------------------------
def _migrate_pre_1_0_to_1_0(payload: Dict[str, Any], notes: List[str]) -> Dict[str, Any]:
    """Chuẩn hóa khóa đổi tên từ bản thử nghiệm <1.0 sang chuẩn 1.0."""
    p_info = payload.get("project_info") or {}
    legacy_renames = {
        "story_list": "stories",
        "grid_system": "grid",
        "soil_config": "soil",
        "material": "materials",
        "stair_config": "stairwell",
    }
    renamed = []
    for old_k, new_k in legacy_renames.items():
        if old_k in p_info and new_k not in p_info:
            p_info[new_k] = p_info.pop(old_k)
            renamed.append(f"{old_k}→{new_k}")
    if renamed:
        notes.append(f"v<1.0→1.0: Ánh xạ khóa cũ ({', '.join(renamed)}).")
    payload["project_info"] = p_info
    payload["schema_version"] = "1.0"
    return payload


def _migrate_1_0_to_1_1(payload: Dict[str, Any], notes: List[str]) -> Dict[str, Any]:
    """Chuẩn hóa danh sách tầng, chế độ ô sàn và các trường cấu trúc từ 1.0 lên 1.1."""
    p_info = payload.get("project_info") or {}
    stories = p_info.get("stories")
    if not isinstance(stories, list):
        p_info["stories"] = []
        notes.append("v1.0→1.1: Khôi phục trường 'stories' rỗng để tự đồng bộ lưới tầng.")
    else:
        fixed_stories = 0
        for st_dict in stories:
            if not isinstance(st_dict, dict):
                continue
            changed = False
            if not isinstance(st_dict.get("bay_modes"), dict):
                st_dict["bay_modes"] = {}
                changed = True
            if not isinstance(st_dict.get("column_sections"), dict):
                st_dict["column_sections"] = {}
                changed = True
            if not isinstance(st_dict.get("beams"), list):
                st_dict["beams"] = []
                changed = True
            if changed:
                fixed_stories += 1
        if fixed_stories:
            notes.append(f"v1.0→1.1: Chuẩn hóa cấu trúc tầng cho {fixed_stories} tầng.")

    if not isinstance(p_info.get("finishing_presets"), dict):
        p_info["finishing_presets"] = {}
    if not isinstance(p_info.get("special_loads"), list):
        p_info["special_loads"] = []

    payload["project_info"] = p_info
    payload["schema_version"] = "1.1"
    return payload


def _migrate_1_1_to_1_2(payload: Dict[str, Any], notes: List[str]) -> Dict[str, Any]:
    """Chuẩn hóa metadata phần ngầm (substructure_v2) & kích thước móng sơ bộ từ 1.1 lên 1.2."""
    p_info = payload.get("project_info") or {}
    if "foundation_prelim_dims" in p_info and not isinstance(p_info.get("foundation_prelim_dims"), dict):
        p_info["foundation_prelim_dims"] = {}
        notes.append("v1.1→1.2: Chuẩn hóa trường 'foundation_prelim_dims' về dạng từ điển.")

    # Nếu file 1.1 cũ lưu substructure_v2 không hợp lệ (không phải dict/None), đặt lại None để tự đồng bộ sạch
    if "substructure_v2" in p_info and p_info["substructure_v2"] is not None and not isinstance(p_info["substructure_v2"], dict):
        p_info["substructure_v2"] = None
        notes.append("v1.1→1.2: Đặt lại 'substructure_v2' không hợp lệ để tự đồng bộ theo cấu hình nền móng.")

    # Bảo đảm kết quả Bước 4 có kiểu dict hợp lệ
    if not isinstance(payload.get("results"), dict):
        payload["results"] = {}
    if not isinstance(payload.get("geometry"), dict):
        payload["geometry"] = {}

    payload["project_info"] = p_info
    payload["schema_version"] = "1.2"
    return payload


MIGRATION_STEPS: List[Tuple[Tuple[int, int], str, Callable[[Dict[str, Any], List[str]], Dict[str, Any]]]] = [
    ((1, 0), "1.0", _migrate_pre_1_0_to_1_0),
    ((1, 1), "1.1", _migrate_1_0_to_1_1),
    ((1, 2), "1.2", _migrate_1_1_to_1_2),
]


def migrate_project_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Chuẩn hóa & chuyển đổi payload JSON từ mọi phiên bản cũ/mới về cấu trúc hiện hành (không đột biến input)."""
    if not isinstance(raw, dict):
        raise ValueError("Nội dung JSON không phải đối tượng dự án hợp lệ.")

    working = copy.deepcopy(raw)
    notes: List[str] = []

    # Hỗ trợ cả file chỉ lưu trực tiếp ProjectInfo (không bọc khóa project_info)
    if "project_info" not in working:
        if any(k in working for k in ("grid", "grid_system", "stories", "story_list", "project_name", "materials", "material")):
            inferred_ver = str(working.get("schema_version", "0.9"))
            working = {
                "schema_version": inferred_ver,
                "project_info": working,
                "geometry": {},
                "results": {},
            }
            notes.append(f"Bọc cấu trúc ProjectInfo thuần (v{inferred_ver}) sang định dạng chuẩn có 'project_info/geometry/results'.")
        else:
            raise ValueError("File JSON thiếu cấu trúc dữ liệu dự án ('project_info').")

    p_info = working.get("project_info")
    if not isinstance(p_info, dict):
        raise ValueError("Trường 'project_info' trong file JSON không hợp lệ.")

    source_ver_str = str(working.get("schema_version") or "1.0").strip()
    cur_tuple = _parse_schema_version(source_ver_str)
    target_tuple = _parse_schema_version(CURRENT_SCHEMA_VERSION)

    geom = working.get("geometry")
    res = working.get("results")
    working["geometry"] = geom if isinstance(geom, dict) else {}
    working["results"] = res if isinstance(res, dict) else {}

    is_future_version = cur_tuple > target_tuple
    migrated = False

    if is_future_version:
        msg = (
            f"File dự án có schema v{source_ver_str} mới hơn phiên bản ứng dụng (v{CURRENT_SCHEMA_VERSION}); "
            "đã nạp an toàn và tự bỏ qua các trường mới chưa hỗ trợ."
        )
        notes.append(msg)
        logger.warning(msg)
    else:
        for step_target, step_ver_str, step_fn in MIGRATION_STEPS:
            if cur_tuple < step_target:
                working = step_fn(working, notes)
                cur_tuple = step_target
                migrated = True
        if migrated and not notes:
            notes.append(f"Đã nâng cấp schema tự động từ v{source_ver_str} lên v{CURRENT_SCHEMA_VERSION}.")

    return {
        "schema_version": CURRENT_SCHEMA_VERSION,
        "source_schema_version": source_ver_str,
        "migrated": migrated,
        "is_future_version": is_future_version,
        "migration_notes": notes,
        "project_info": working["project_info"],
        "geometry": working["geometry"],
        "results": working["results"],
    }


def build_project_payload(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
) -> Dict[str, Any]:
    return {
        "format": "nhapho_struct_boq",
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


def load_project_with_meta(
    raw_bytes: bytes,
) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults, Dict[str, Any]]:
    """Đọc, migration và trả về dự án kèm metadata phiên bản schema."""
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
    meta = {
        "source_schema_version": migrated["source_schema_version"],
        "target_schema_version": migrated["schema_version"],
        "migrated": bool(migrated["migrated"]),
        "is_future_version": bool(migrated["is_future_version"]),
        "migration_notes": list(migrated["migration_notes"]),
    }
    return info, geometry, results, meta


def load_project_from_bytes(raw_bytes: bytes) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults]:
    """Đọc, kiểm tra và chuyển đổi dự án từ nội dung file .json (hỗ trợ cả UTF-8 có BOM)."""
    info, geometry, results, _ = load_project_with_meta(raw_bytes)
    return info, geometry, results


def list_saved_projects() -> List[Path]:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    files = [
        p for p in PROJECTS_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_PROJECT_EXTS
    ]
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


def save_project_to_path(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
    target_path: Path | str,
) -> Path:
    """Lưu file dự án trực tiếp vào bất kỳ đường dẫn ổ đĩa/thư mục nào người dùng chọn từ hộp thoại Save As."""
    p = Path(target_path)
    if p.suffix.lower() not in SUPPORTED_PROJECT_EXTS:
        p = p.with_suffix(PROJECT_FILE_EXT)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(serialize_project_bytes(project_info, geometry, results))
    return p


def save_project(
    project_info: ProjectInfo,
    geometry: BuildingGeometry,
    results: ProjectResults,
    filename: str | None = None,
) -> Path:
    PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
    file_stem = _sanitize_filename(filename or project_info.project_name)
    target_path = PROJECTS_DIR / f"{file_stem}{PROJECT_FILE_EXT}"

    return save_project_to_path(project_info, geometry, results, target_path)


def load_project_file_with_meta(
    file_path: Path,
) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults, Dict[str, Any]]:
    return load_project_with_meta(file_path.read_bytes())


def load_project(file_path: Path) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults]:
    return load_project_from_bytes(file_path.read_bytes())
