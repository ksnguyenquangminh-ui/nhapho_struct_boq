"""Lưu trữ và đọc lại toàn bộ dữ liệu công trình dưới dạng file JSON."""

import json
import re
from pathlib import Path
from typing import List, Tuple

from models.geometry_model import BuildingGeometry
from models.project_model import ProjectInfo
from models.result_model import ProjectResults

PROJECTS_DIR = Path(__file__).resolve().parent.parent / "data" / "projects"


def _sanitize_filename(name: str) -> str:
    cleaned = re.sub(r"[^\w\s-]", "", name.strip(), flags=re.UNICODE)
    cleaned = re.sub(r"[-\s]+", "_", cleaned)
    return cleaned or "du_an_nha_pho"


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

    payload = {
        "schema_version": "1.0",
        "project_info": project_info.to_dict(),
        "geometry": geometry.to_dict(),
        "results": results.to_dict(),
    }
    target_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target_path


def load_project(file_path: Path) -> Tuple[ProjectInfo, BuildingGeometry, ProjectResults]:
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    info = ProjectInfo.from_dict(raw.get("project_info", {}))
    geometry = BuildingGeometry.from_dict(raw.get("geometry", {}))
    results = ProjectResults.from_dict(raw.get("results", {}))
    return info, geometry, results