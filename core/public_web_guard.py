"""Bộ bảo vệ tài nguyên cho chế độ phát hành web công khai (`PUBLIC_WEB_MODE=1`).

- Kiểm soát kích thước bài toán tối đa (số tầng, số bước lưới, nhịp Zamil) nhằm tránh tràn RAM / treo CPU
  khi nhiều kỹ sư truy cập đồng thời trên máy chủ web.
- Cung cấp hàm chuẩn hóa & kiểm tra trạng thái `PUBLIC_WEB_MODE` thuần Python (không phụ thuộc Streamlit).
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

PUBLIC_WEB_LIMITS: Dict[str, Any] = {
    "btct_max_stories": 6,
    "btct_max_x_bays": 4,
    "btct_max_y_bays": 6,
    "btct_max_grid_nodes_per_story": 35,
    "zamil_max_span_m": 42.0,
    "zamil_max_bays": 14,
    "townhouse_steel_max_stories": 6,
    "townhouse_steel_max_bays_y": 6,
    "max_session_cache_entries": 6,
    "gc_every_n_renders": 12,
}


def is_public_web_mode() -> bool:
    """Trả về True khi biến môi trường PUBLIC_WEB_MODE được bật (1 / true / yes / on)."""
    raw = str(os.environ.get("PUBLIC_WEB_MODE", "")).strip().lower()
    return raw in ("1", "true", "yes", "on")


def get_effective_cache_max_entries(default_max: int) -> int:
    """Thu hẹp số mục cache tối đa trong chế độ PUBLIC_WEB_MODE=1 để giữ RAM ổn định đa người dùng."""
    base = max(1, int(default_max))
    if is_public_web_mode():
        return min(base, int(PUBLIC_WEB_LIMITS["max_session_cache_entries"]))
    return base


def validate_public_web_problem_size(
    info: Any,
    branch: str = "auto",
    enforce: bool = False,
) -> Dict[str, Any]:
    """Kiểm tra kích thước bài toán so với ngưỡng an toàn của chế độ PUBLIC_WEB_MODE=1."""
    web_on = is_public_web_mode()
    active_check = web_on or bool(enforce)
    violations: List[str] = []

    if active_check and info is not None:
        br = str(branch or "auto").lower()
        check_btct = br in ("auto", "btct", "design", "design_townhouse", "home")
        check_steel = br in ("auto", "steel", "design_steel", "steel_zamil", "steel_townhouse")

        if check_btct:
            stories = getattr(info, "stories", None) or []
            n_st = len(stories)
            if n_st > int(PUBLIC_WEB_LIMITS["btct_max_stories"]):
                violations.append(
                    f"BTCT: Số tầng ({n_st}) vượt ngưỡng Web công khai ({PUBLIC_WEB_LIMITS['btct_max_stories']} tầng)."
                )
            grid = getattr(info, "grid", None)
            if grid is not None:
                nx = len(getattr(grid, "x_spans_m", None) or [])
                ny = len(getattr(grid, "y_spans_m", None) or [])
                if nx > int(PUBLIC_WEB_LIMITS["btct_max_x_bays"]):
                    violations.append(
                        f"BTCT: Số nhịp phương X ({nx}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['btct_max_x_bays']} nhịp)."
                    )
                if ny > int(PUBLIC_WEB_LIMITS["btct_max_y_bays"]):
                    violations.append(
                        f"BTCT: Số nhịp phương Y ({ny}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['btct_max_y_bays']} nhịp)."
                    )
                n_nodes = (nx + 1) * (ny + 1)
                if n_nodes > int(PUBLIC_WEB_LIMITS["btct_max_grid_nodes_per_story"]):
                    violations.append(
                        f"BTCT: Số nút cột/tầng ({n_nodes}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['btct_max_grid_nodes_per_story']} nút)."
                    )

        if check_steel:
            zm = getattr(info, "steel_zamil", None)
            if zm is not None and br in ("auto", "steel", "design_steel", "steel_zamil"):
                if float(getattr(zm, "span_m", 0.0) or 0.0) > float(PUBLIC_WEB_LIMITS["zamil_max_span_m"]):
                    violations.append(
                        f"Zamil: Nhịp khung ({zm.span_m} m) vượt ngưỡng Web công khai ({PUBLIC_WEB_LIMITS['zamil_max_span_m']} m)."
                    )
                if int(getattr(zm, "num_bays", 0) or 0) > int(PUBLIC_WEB_LIMITS["zamil_max_bays"]):
                    violations.append(
                        f"Zamil: Số bước gian ({zm.num_bays}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['zamil_max_bays']} gian)."
                    )
            st_cfg = getattr(info, "steel_townhouse", None)
            if st_cfg is not None and br in ("auto", "steel", "design_steel", "steel_townhouse"):
                if int(getattr(st_cfg, "num_stories", 0) or 0) > int(PUBLIC_WEB_LIMITS["townhouse_steel_max_stories"]):
                    violations.append(
                        f"Phố thép: Số tầng ({st_cfg.num_stories}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['townhouse_steel_max_stories']} tầng)."
                    )
                if int(getattr(st_cfg, "num_bays_y", 0) or 0) > int(PUBLIC_WEB_LIMITS["townhouse_steel_max_bays_y"]):
                    violations.append(
                        f"Phố thép: Số bước gian Y ({st_cfg.num_bays_y}) vượt ngưỡng ({PUBLIC_WEB_LIMITS['townhouse_steel_max_bays_y']} gian)."
                    )

    return {
        "ok": len(violations) == 0,
        "public_web_mode": web_on,
        "enforced": active_check,
        "violations": violations,
        "limits": dict(PUBLIC_WEB_LIMITS),
    }


def assert_public_web_size_ok(info: Any, branch: str = "auto", enforce: bool = False) -> Dict[str, Any]:
    """Ném ValueError kèm thông báo tiếng Việt rõ ràng nếu bài toán vượt trần PUBLIC_WEB_MODE=1."""
    res = validate_public_web_problem_size(info, branch=branch, enforce=enforce)
    if not res["ok"]:
        raise ValueError("Bài toán vượt giới hạn tài nguyên PUBLIC_WEB_MODE=1: " + " | ".join(res["violations"]))
    return res
