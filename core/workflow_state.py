"""
core/workflow_state.py
Bộ điều phối quy trình thiết kế tuần tự 6 bước (Wizard State Machine)
cho ứng dụng nhapho_struct_boq.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Dict, List, Optional, Tuple

# ---------------------------------------------------------------------------
# Định nghĩa cấu trúc 6 bước chính và các tab con của Bước 1 (Thông Số)
# ---------------------------------------------------------------------------

MAIN_STEPS: List[Tuple[str, str]] = [
    ("step1", "1. Thông Số"),
    ("step2", "2. Tải trọng"),
    ("step3", "3. Nội lực"),
    ("step4", "4. Cốt thép"),
    ("step5", "5. BOQ"),
    ("step6", "6. Xuất HS"),
]

STEP1_TOP_TABS: List[Tuple[str, str]] = [
    ("project_info", "Thông tin dự án"),
    ("inputs", "Thông số đầu vào"),
]

STEP1_INPUT_SUBTABS: List[Tuple[str, str]] = [
    ("col", "Cột"),
    ("beam", "Dầm"),
    ("slab", "Sàn"),
    ("wall", "Tường"),
    ("stair", "Cầu thang"),
    ("substructure", "Phần ngầm"),
    ("overview_3d", "Sơ bộ toàn nhà"),
]

STEP2_SUBTABS: List[Tuple[str, str]] = [
    ("slab", "Tải Sàn, Preset & Tải đặc biệt"),
    ("wall", "Tải Tường (Dầm & Sàn)"),
    ("wind", "Tải Gió (TCVN 2737:2023)"),
    ("seismic", "Động đất (TCVN 9386:2012)"),
    ("basement", "Tải trọng Hầm (Đất – Nước)"),
    ("transfer", "Sơ đồ Truyền tải (Sàn → Móng)"),
]

STEP2_SUBTAB_NODES: List[str] = [
    "step2_slab",
    "step2_wall",
    "step2_wind",
    "step2_seismic",
    "step2_basement",
    "step2",
]

# Chuỗi node tuần tự bắt buộc từ đầu đến cuối (không cho phép nhảy cóc)
ORDERED_NODES: List[str] = [
    "step1_project_info",
    "step1_col",
    "step1_beam",
    "step1_slab",
    "step1_wall",
    "step1_stair",
    "step1_substructure",
    "step1_overview_3d",
    "step2",
    "step3",
    "step4",
    "step5",
    "step6",
]

# Ánh xạ bước chính -> node đại diện để xét điều kiện mở khóa
STEP_ENTRY_NODE: Dict[str, str] = {
    "step1": "step1_project_info",
    "step2": "step2",
    "step3": "step3",
    "step4": "step4",
    "step5": "step5",
    "step6": "step6",
}

SESSION_KEY = "ng_workflow_state"
AUTO_TEST_HASH_SENTINEL = "__AUTO_TEST_CONFIRMED__"


def compute_payload_hash(payload: Any) -> str:
    """Tính mã băm SHA-256 ổn định cho dữ liệu đầu vào của một tab."""
    raw = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_default_workflow_state() -> Dict[str, Any]:
    """Khởi tạo cấu trúc state thuần dict (an toàn với Streamlit rerun)."""
    return {
        "active_step": "step1",
        "active_p1_top_tab": "project_info",
        "active_p1_subtab": "col",
        "active_p2_subtab": "slab",
        "committed_hashes": {},        # {node_id: sha256_str}
        "dirty_flags": {},             # {node_id: bool}
        "sync_version": 0,             # Tăng mỗi khi đồng bộ dữ liệu
        "design_feedback_alerts": [],  # Cảnh báo đẩy từ Bước 4 về Bước 1
        "last_message": "",
    }


def get_workflow_state(store: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Lấy workflow state từ st.session_state (hoặc dict truyền vào khi chạy pytest).
    """
    if store is not None:
        if SESSION_KEY not in store:
            store[SESSION_KEY] = create_default_workflow_state()
        return store[SESSION_KEY]

    import streamlit as st

    if SESSION_KEY not in st.session_state:
        st.session_state[SESSION_KEY] = create_default_workflow_state()
    return st.session_state[SESSION_KEY]


def evaluate_node_status(
    node_id: str,
    current_payload: Any,
    store: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Trả về trạng thái của node hiện tại:
    - 'unconfirmed': Chưa nhấn xác nhận lần nào -> Nút ĐỎ, khóa bước sau.
    - 'dirty'      : Đã xác nhận trước đó nhưng thông số vừa bị sửa -> Cảnh báo + Nút ĐỎ, khóa bước sau.
    - 'confirmed'  : Đã xác nhận và khớp dữ liệu hiện tại -> Nút XANH, mở khóa bước sau.
    """
    state = get_workflow_state(store)
    current_hash = compute_payload_hash(current_payload)
    committed_hash = state["committed_hashes"].get(node_id)

    if committed_hash is None:
        state["dirty_flags"][node_id] = False
        return "unconfirmed"

    if committed_hash == AUTO_TEST_HASH_SENTINEL:
        state["committed_hashes"][node_id] = current_hash
        state["dirty_flags"][node_id] = False
        return "confirmed"

    if committed_hash != current_hash:
        state["dirty_flags"][node_id] = True
        return "dirty"

    state["dirty_flags"][node_id] = False
    return "confirmed"


def commit_node(
    node_id: str,
    current_payload: Any,
    on_sync: Optional[Callable[[], None]] = None,
    invalidate_downstream: bool = True,
    store: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """
    Xác nhận thông số cho node hiện tại:
    1. Lưu mã băm mới (nút chuyển Xanh).
    2. Gọi callback đồng bộ dữ liệu sang toàn bộ các bước liên quan.
    3. Nếu dữ liệu thay đổi so với lần xác nhận trước -> đánh dấu vô hiệu hóa
       các bước phía sau để buộc đồng bộ lại kết quả tính toán.
    Trả về danh sách các node phía sau đã bị reset (để caller xóa cache kết quả cũ).
    """
    state = get_workflow_state(store)
    new_hash = compute_payload_hash(current_payload)
    old_hash = state["committed_hashes"].get(node_id)

    state["committed_hashes"][node_id] = new_hash
    state["dirty_flags"][node_id] = False
    state["sync_version"] += 1

    if on_sync is not None:
        on_sync()

    invalidated: List[str] = []
    if invalidate_downstream and old_hash is not None and old_hash != new_hash:
        if node_id in ORDERED_NODES:
            idx = ORDERED_NODES.index(node_id)
            for downstream_id in ORDERED_NODES[idx + 1 :]:
                if downstream_id in state["committed_hashes"]:
                    del state["committed_hashes"][downstream_id]
                    state["dirty_flags"][downstream_id] = False
                    invalidated.append(downstream_id)

    return invalidated


def is_node_confirmed(node_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Kiểm tra node đã được xác nhận và không bị sửa đổi (dirty)."""
    state = get_workflow_state(store)
    return (
        state["committed_hashes"].get(node_id) is not None
        and not state["dirty_flags"].get(node_id, False)
    )


def is_node_unlocked(node_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """
    Node chỉ mở khóa khi TẤT CẢ các node đứng trước nó đều đã ở trạng thái confirmed.
    Đảm bảo nguyên tắc đi tuần tự, không nhảy cóc.
    """
    if node_id not in ORDERED_NODES:
        return False

    idx = ORDERED_NODES.index(node_id)
    if idx == 0:
        return True

    for prev_node in ORDERED_NODES[:idx]:
        if not is_node_confirmed(prev_node, store=store):
            return False
    return True


def is_step_unlocked(step_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Kiểm tra bước chính (step1..step6) có được phép truy cập hay không."""
    entry_node = STEP_ENTRY_NODE.get(step_id)
    if not entry_node:
        return False
    return is_node_unlocked(entry_node, store=store)


def is_p1_top_tab_unlocked(top_tab_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Tab 'Thông số đầu vào' chỉ mở khi 'Thông tin dự án' đã xác nhận (màu xanh)."""
    if top_tab_id == "project_info":
        return True
    if top_tab_id == "inputs":
        return is_node_confirmed("step1_project_info", store=store)
    return False


def is_p1_subtab_unlocked(subtab_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Kiểm tra từng sub-tab (col -> beam -> slab -> stair -> substructure -> overview_3d)."""
    return is_node_unlocked(f"step1_{subtab_id}", store=store)


def is_p2_subtab_unlocked(subtab_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Kiểm tra khóa tuần tự 4 sub-tab Bước 2 (slab -> wall -> wind -> transfer)."""
    order = [sid for sid, _ in STEP2_SUBTABS]
    if subtab_id not in order:
        return False
    idx = order.index(subtab_id)
    if idx == 0:
        return True
    for prev_sid in order[:idx]:
        prev_nid = "step2" if prev_sid == "transfer" else f"step2_{prev_sid}"
        if not is_node_confirmed(prev_nid, store=store):
            return False
    return True


def commit_p2_subtab(
    subtab_id: str,
    current_payload: Any,
    on_sync: Optional[Callable[[], None]] = None,
    store: Optional[Dict[str, Any]] = None,
) -> List[str]:
    """
    Xác nhận một sub-tab của Bước 2 (slab / wall / wind):
    - Lưu mã băm mới (nút chuyển Xanh, mở khóa sub-tab kế tiếp).
    - Nếu dữ liệu thay đổi so với lần xác nhận trước -> vô hiệu hóa các sub-tab Bước 2 sau đó
      cùng node 'step2' -> 'step6' để buộc đồng bộ lại.
    """
    state = get_workflow_state(store)
    node_id = "step2" if subtab_id == "transfer" else f"step2_{subtab_id}"
    new_hash = compute_payload_hash(current_payload)
    old_hash = state["committed_hashes"].get(node_id)

    state["committed_hashes"][node_id] = new_hash
    state["dirty_flags"][node_id] = False
    state["sync_version"] += 1

    if on_sync is not None:
        on_sync()

    invalidated: List[str] = []
    if old_hash is not None and old_hash != new_hash and node_id in STEP2_SUBTAB_NODES:
        s_idx = STEP2_SUBTAB_NODES.index(node_id)
        downstream_ids = list(STEP2_SUBTAB_NODES[s_idx + 1 :])
        if "step2" in ORDERED_NODES:
            st2_idx = ORDERED_NODES.index("step2")
            for nid in ORDERED_NODES[st2_idx + 1 :]:
                if nid not in downstream_ids:
                    downstream_ids.append(nid)
        for did in downstream_ids:
            if did in state["committed_hashes"]:
                del state["committed_hashes"][did]
                state["dirty_flags"][did] = False
                invalidated.append(did)
    return invalidated


def navigate_to_node(node_id: str, store: Optional[Dict[str, Any]] = None) -> bool:
    """Chuyển trạng thái điều hướng sang node mục tiêu nếu đã mở khóa."""
    if not is_node_unlocked(node_id, store=store):
        return False

    state = get_workflow_state(store)
    if node_id == "step1_project_info":
        state["active_step"] = "step1"
        state["active_p1_top_tab"] = "project_info"
    elif node_id.startswith("step1_"):
        state["active_step"] = "step1"
        state["active_p1_top_tab"] = "inputs"
        state["active_p1_subtab"] = node_id.replace("step1_", "", 1)
    else:
        state["active_step"] = node_id
    return True


def get_prev_next_nodes(node_id: str) -> Tuple[Optional[str], Optional[str]]:
    """Lấy (node_trước, node_sau) của một node bất kỳ."""
    if node_id not in ORDERED_NODES:
        return None, None
    idx = ORDERED_NODES.index(node_id)
    prev_node = ORDERED_NODES[idx - 1] if idx > 0 else None
    next_node = ORDERED_NODES[idx + 1] if idx < len(ORDERED_NODES) - 1 else None
    return prev_node, next_node


def push_design_failure_to_step1(
    alerts: List[Dict[str, str]],
    target_subtab: str = "beam",
    store: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Vòng lặp phản hồi từ Bước 4 (Thiết kế thép & móng không đạt) về Bước 1:
    - Lưu danh sách cảnh báo cấu kiện không đạt.
    - Đẩy người dùng về đúng sub-tab tiết diện ở Bước 1 (col/beam/slab/stair/substructure).
    - Xóa xác nhận của các bước tính toán phía sau để buộc kiểm tra lại sau khi đổi tiết diện.
    """
    state = get_workflow_state(store)
    state["design_feedback_alerts"] = alerts

    valid_subtabs = {k for k, _ in STEP1_INPUT_SUBTABS}
    if target_subtab not in valid_subtabs:
        target_subtab = "beam"

    state["active_step"] = "step1"
    state["active_p1_top_tab"] = "inputs"
    state["active_p1_subtab"] = target_subtab

    # Reset xác nhận từ 'overview_3d' trở đi để bắt buộc áp dụng lại và chạy lại bước 2-4
    reset_from = "step1_overview_3d"
    idx = ORDERED_NODES.index(reset_from)
    for node_id in ORDERED_NODES[idx:]:
        state["committed_hashes"].pop(node_id, None)
        state["dirty_flags"][node_id] = False


def clear_design_feedback_alerts(store: Optional[Dict[str, Any]] = None) -> None:
    """Xóa danh sách cảnh báo thiết kế sau khi kỹ sư đã xử lý xong."""
    state = get_workflow_state(store)
    state["design_feedback_alerts"] = []


# ---------------------------------------------------------------------------
# Cầu nối tích hợp trực tiếp với sidebar.py (6 bước thực tế của ứng dụng)
# ---------------------------------------------------------------------------

def is_step1_project_info_confirmed(store: Optional[Dict[str, Any]] = None) -> bool:
    """Tab 1.1 (Thông tin dự án) đã nhấn 'Xác định thông tin dự án' và chưa bị sửa đổi."""
    return is_node_confirmed("step1_project_info", store=store)


def is_step1_all_applied(store: Optional[Dict[str, Any]] = None) -> bool:
    """Tab 1.2 (Sơ bộ toàn nhà) đã nhấn 'Áp dụng toàn bộ cấu kiện' -> mở khóa Bước 2."""
    return (
        is_node_confirmed("step1_project_info", store=store)
        and is_node_confirmed("step1_overview_3d", store=store)
    )


def sync_step2_to_6_gates_from_statuses(
    step_statuses: Dict[str, Dict[str, Any]],
    step_labels: List[str],
    store: Optional[Dict[str, Any]] = None,
) -> Dict[str, bool]:
    """
    Tính bảng mở khóa tuần tự cho 6 bước dựa trên:
    - Bước 1: luôn mở.
    - Bước 2: mở khi Bước 1 đã xác định thông tin dự án + áp dụng toàn bộ cấu kiện.
    - Bước 3: mở khi Bước 2 đã hoàn tất/xác nhận (status == 'done' hoặc node 'step2' confirmed).
    - Bước 4: mở khi Bước 3 đã giải FEM đồng bộ (status == 'done' hoặc node 'step3' confirmed).
    - Bước 5: mở khi Bước 4 đã thiết kế đủ hạng mục (status == 'done' hoặc node 'step4' confirmed).
    - Bước 6: mở khi Bước 5 đã bóc tách BOQ đồng bộ (status == 'done' hoặc node 'step5' confirmed).
    Tuyệt đối không cho phép nhảy cóc bất kỳ bước nào.
    """
    unlocked: Dict[str, bool] = {}
    if len(step_labels) < 6:
        for lbl in step_labels:
            unlocked[lbl] = True
        return unlocked

    s1, s2, s3, s4, s5, s6 = step_labels[:6]
    u1 = True
    u2 = u1 and is_step1_all_applied(store=store)
    u3 = u2 and is_node_confirmed("step2", store=store)
    u4 = u3 and is_node_confirmed("step3", store=store)
    u5 = u4 and is_node_confirmed("step4", store=store)
    u6 = u5 and is_node_confirmed("step5", store=store)

    unlocked[s1] = u1
    unlocked[s2] = u2
    unlocked[s3] = u3
    unlocked[s4] = u4
    unlocked[s5] = u5
    unlocked[s6] = u6
    return unlocked


def unlock_all_nodes_for_loaded_project(
    has_results: bool = False,
    store: Optional[Dict[str, Any]] = None,
) -> None:
    """
    Khi người dùng tạo mới hoặc mở file dự án (.json):
    - Dự án mới: khóa sạch về Bước 1 -> Thông tin dự án.
    - Dự án cũ đã có kết quả lưu sẵn: vẫn yêu cầu rà soát Bước 1 hoặc cho phép xác nhận lại sạch sẽ.
    """
    state = get_workflow_state(store)
    state["active_step"] = "step1"
    state["active_p1_top_tab"] = "project_info"
    state["active_p1_subtab"] = "col"
    state["active_p2_subtab"] = "slab"
    state["committed_hashes"] = {}
    state["dirty_flags"] = {}
    state["design_feedback_alerts"] = []


def mark_all_nodes_confirmed_for_auto_test(store: Optional[Dict[str, Any]] = None) -> None:
    """Mở khóa và đánh dấu đã xác nhận toàn bộ 6 bước (12 node + subtab Bước 2) cho Chế độ Test tự động."""
    state = get_workflow_state(store)
    all_nodes = list(ORDERED_NODES) + [n for n in STEP2_SUBTAB_NODES if n not in ORDERED_NODES]
    for nid in all_nodes:
        state["committed_hashes"][nid] = AUTO_TEST_HASH_SENTINEL
        state["dirty_flags"][nid] = False
    state["active_step"] = "step6"
    state["active_p1_top_tab"] = "inputs"
    state["active_p1_subtab"] = "overview_3d"
    state["active_p2_subtab"] = "transfer"
    state["design_feedback_alerts"] = []
    state["sync_version"] = int(state.get("sync_version", 0)) + 1
