import ast
import re
from pathlib import Path

# ==============================================================================
# 1. models/project_model.py: THEM foundation_neck_height_m + CHUAN TEN TANG 1..N
# ==============================================================================
p_pm = Path("models/project_model.py")
s_pm = p_pm.read_text(encoding="utf-8-sig")

if "foundation_neck_height_m" not in s_pm:
    t_soil = "    foundation_depth_m: float = 1.5\n"
    r_soil = "    foundation_depth_m: float = 1.5\n    foundation_neck_height_m: float = 1.0\n"
    assert t_soil in s_pm, "Khong tim thay foundation_depth_m trong SoilConfig!"
    s_pm = s_pm.replace(t_soil, r_soil, 1)

old_def_stories = '''            StoryConfig("Tầng Trệt", 3.8, "A1_PHONG_O", False),
            StoryConfig("Lầu 1", 3.4, "A1_PHONG_O", False),
            StoryConfig("Lầu 2", 3.4, "A1_PHONG_O", False),
            StoryConfig("Tầng Tum / Mái", 3.2, "I1_SAN_THUONG", True),'''
new_def_stories = '''            StoryConfig("Tầng 1", 3.8, "A1_PHONG_O", False),
            StoryConfig("Tầng 2", 3.4, "A1_PHONG_O", False),
            StoryConfig("Tầng 3", 3.4, "A1_PHONG_O", False),
            StoryConfig("Tầng 4", 3.2, "I1_SAN_THUONG", True),'''
if old_def_stories in s_pm:
    s_pm = s_pm.replace(old_def_stories, new_def_stories, 1)

if "def get_story_scope_note(" not in s_pm:
    helper_story_names = '''

def make_default_story_name(story_index: int) -> str:
    """Tên tầng chuẩn thống nhất: Tầng 1, Tầng 2, Tầng 3, ... (không dùng Tầng Trệt / Lầu X)."""
    return f"Tầng {int(story_index) + 1}"


def get_story_scope_note(stories: List[StoryConfig], story_index: int) -> str:
    """Ghi chú phạm vi chiều cao mỗi tầng (VD: Tầng 1 → Tầng 2, ..., Tầng 4 → Tầng Mái)."""
    if not stories or story_index < 0 or story_index >= len(stories):
        return ""
    cur_name = str(stories[story_index].name).strip() or make_default_story_name(story_index)
    if story_index + 1 < len(stories):
        nxt_name = str(stories[story_index + 1].name).strip() or make_default_story_name(story_index + 1)
        return f"{cur_name} → {nxt_name}"
    return f"{cur_name} → Tầng Mái"
'''
    s_pm = s_pm.rstrip() + "\n" + helper_story_names

ast.parse(s_pm)
p_pm.write_text(s_pm, encoding="utf-8", newline="\n")
print("[OK] 1/5 Da cap nhat models/project_model.py (foundation_neck_height_m + Tang 1..N + scope note)")

# ==============================================================================
# 2. ui/pages/p1_project_setup.py: DONG CO MONG + COT GHI CHU PHAM VI + TANG 1..N
# ==============================================================================
p_p1 = Path("ui/pages/p1_project_setup.py")
s_p1 = p_p1.read_text(encoding="utf-8-sig")

if "get_story_scope_note" not in s_p1:
    s_p1 = s_p1.replace(
        "    resolve_effective_building_grade,\n",
        "    get_story_scope_note,\n    make_default_story_name,\n    resolve_effective_building_grade,\n",
        1,
    )
    assert "get_story_scope_note" in s_p1, "Khong chen duoc import get_story_scope_note trong p1_project_setup.py!"

# 2a. Cap nhat _resize_stories_count theo chuan Tang 1..N (Cach A)
pat_resize = re.compile(r"(?m)^def _resize_stories_count\(.*?(?=^def |\Z)", re.S)
assert pat_resize.search(s_p1), "Khong tim thay def _resize_stories_count trong p1_project_setup.py!"
new_resize = '''def _resize_stories_count(info: ProjectInfo, target_n: int) -> None:
    """Điều chỉnh số tầng cao (1–7) theo chuẩn thống nhất Tầng 1, Tầng 2, ..., Tầng N (Cách A)."""
    target_n = max(1, min(7, int(target_n)))
    cur = list(info.stories)
    cur_n = len(cur)
    if target_n == cur_n:
        return

    auto_pat = re.compile(r"^(Tầng Trệt|Lầu\\s+\\d+|Tầng\\s+\\d+|Tầng Tum\\s*/\\s*Mái|Tầng Mái)$", re.I)

    def _is_auto_name(nm: str) -> bool:
        return bool(auto_pat.match((nm or "").strip()))

    if target_n < cur_n:
        kept = cur[:target_n]
        for idx, st_item in enumerate(kept):
            st_item.is_roof = idx == target_n - 1
            if _is_auto_name(st_item.name):
                st_item.name = make_default_story_name(idx)
        info.stories = kept
        return

    has_roof_top = cur_n >= 2 and cur[-1].is_roof
    base = cur[:-1] if has_roof_top else cur
    roof_item = cur[-1] if has_roof_top else None

    for _ in range(target_n - cur_n):
        fl_idx = len(base)
        base.append(
            StoryConfig(
                name=make_default_story_name(fl_idx),
                height_m=3.8 if fl_idx == 0 else 3.4,
                usage="A1_PHONG_O",
                is_roof=False,
                front_cantilever_h_mm=info.preliminary.slab_h_mm,
                rear_cantilever_h_mm=info.preliminary.slab_h_mm,
            )
        )

    if roof_item is not None:
        base.append(roof_item)

    for idx, st_item in enumerate(base):
        st_item.is_roof = idx == len(base) - 1
        if _is_auto_name(st_item.name):
            st_item.name = make_default_story_name(idx)

    info.stories = base


'''
s_p1 = pat_resize.sub(new_resize, s_p1, count=1)

# 2b. Cap nhat bang nhap chieu cao tang: them dong 0 "Co mong" + cot "Ghi chu pham vi"
old_tbl_block = '''            usage_keys = list(LIVE_LOAD_PRESETS.keys())
            df_stories = pd.DataFrame(
                [
                    {
                        "✍️ Tên tầng": s.name,
                        "✍️ Chiều cao (m)": s.height_m,
                        "✍️ Công năng chính": s.usage,
                        "✍️ Là tầng mái": s.is_roof,
                    }
                    for s in info.stories
                ]
            )

            edited_df = st.data_editor(
                df_stories,
                num_rows="dynamic",
                use_container_width=True,
                column_config={
                    "✍️ Chiều cao (m)": st.column_config.NumberColumn(min_value=2.2, max_value=6.0, step=0.1),
                    "✍️ Công năng chính": st.column_config.SelectboxColumn(options=usage_keys),
                },
                key=f"stories_editor_{ver}_{st.session_state.get('story_cnt_rev', 0)}",
            )

            old_stories = info.stories
            new_stories: List[StoryConfig] = []
            for row_i, (_, row) in enumerate(edited_df.iterrows()):
                if pd.notna(row["✍️ Tên tầng"]) and str(row["✍️ Tên tầng"]).strip():
                    s_name = str(row["✍️ Tên tầng"]).strip()
                    prev = old_stories[row_i] if row_i < len(old_stories) else None
                    new_stories.append(
                        StoryConfig(
                            name=s_name,
                            height_m=float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else 3.4,
                            usage=str(row["✍️ Công năng chính"]) if pd.notna(row["✍️ Công năng chính"]) else "A1_PHONG_O",
                            is_roof=bool(row["✍️ Là tầng mái"]) if pd.notna(row["✍️ Là tầng mái"]) else False,
                            front_cantilever_m=prev.front_cantilever_m if prev else 0.0,
                            rear_cantilever_m=prev.rear_cantilever_m if prev else 0.0,
                            front_cantilever_h_mm=prev.front_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                            rear_cantilever_h_mm=prev.rear_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                            bay_modes=dict(prev.bay_modes) if prev else {},
                            bay_thickness_mm=dict(prev.bay_thickness_mm) if prev else {},
                            column_sections=copy.deepcopy(prev.column_sections) if prev else {},
                            beams=list(prev.beams) if prev else [],
                            walls=list(prev.walls) if prev else [],
                            bay_loads=copy.deepcopy(prev.bay_loads) if prev else {},
                            slab_partition_walls=copy.deepcopy(prev.slab_partition_walls) if prev else [],
                        )
                    )
            if len(new_stories) > 7:
                st.warning("Ứng dụng tối ưu cho nhà phố dưới 7 tầng. Đang giữ 7 tầng đầu tiên.")
                new_stories = new_stories[:7]
            if new_stories:
                n_changed = len(new_stories) != len(old_stories)
                info.stories = new_stories
                info.ensure_story_layouts()
                if n_changed:
                    _invalidate_prelim_cache()
                    st.rerun()'''

new_tbl_block = '''            usage_keys = list(LIVE_LOAD_PRESETS.keys())
            _NECK_USAGE_OPT = "— (Cổ móng / Ngầm)"
            first_st_name = info.stories[0].name if info.stories else "Tầng 1"
            cur_neck_h = max(0.0, round(float(getattr(info.soil, "foundation_neck_height_m", 1.0) or 0.0), 2))

            story_rows_ui = [
                {
                    "✍️ Tên tầng": "Cổ móng",
                    "✍️ Chiều cao (m)": cur_neck_h,
                    "🤖 Ghi chú phạm vi": f"Móng → {first_st_name}",
                    "✍️ Công năng chính": _NECK_USAGE_OPT,
                    "✍️ Là tầng mái": False,
                }
            ]
            for idx_s, s in enumerate(info.stories):
                story_rows_ui.append(
                    {
                        "✍️ Tên tầng": s.name,
                        "✍️ Chiều cao (m)": float(s.height_m),
                        "🤖 Ghi chú phạm vi": get_story_scope_note(info.stories, idx_s),
                        "✍️ Công năng chính": s.usage,
                        "✍️ Là tầng mái": bool(s.is_roof),
                    }
                )
            df_stories = pd.DataFrame(story_rows_ui)

            edited_df = st.data_editor(
                df_stories,
                num_rows="fixed",
                use_container_width=True,
                disabled=["🤖 Ghi chú phạm vi"],
                column_config={
                    "✍️ Tên tầng": st.column_config.TextColumn(
                        help="Dòng 1 là Cổ móng (Móng → Tầng 1); các tầng thân mặc định Tầng 1, Tầng 2, ..., Tầng N."
                    ),
                    "✍️ Chiều cao (m)": st.column_config.NumberColumn(
                        min_value=0.0,
                        max_value=6.0,
                        step=0.1,
                        format="%.2f",
                        help="Cổ móng: 0.00–3.50 m (từ mặt đài móng lên cốt ±0.00). Các tầng thân: 2.20–6.00 m.",
                    ),
                    "🤖 Ghi chú phạm vi": st.column_config.TextColumn(
                        help="Phạm vi đo chiều cao đoạn cột tương ứng với từng dòng."
                    ),
                    "✍️ Công năng chính": st.column_config.SelectboxColumn(
                        options=[_NECK_USAGE_OPT] + usage_keys,
                    ),
                },
                key=f"stories_editor_{ver}_{st.session_state.get('story_cnt_rev', 0)}",
            )
            st.caption(
                "📌 **Quy ước chiều cao:** **Cổ móng** là đoạn cổ cột từ mặt đài/đế móng lên cốt nền ±0.00 "
                "(đưa vào mô hình nội lực FEM Bước 3 & BOQ Bước 5; không tính tải gió và không cộng vào chiều cao đón gió H). "
                "Các dòng **Tầng 1 → Tầng N** là chiều cao thông tầng từ mặt sàn dưới đến mặt sàn trên."
            )

            old_stories = info.stories
            new_stories: List[StoryConfig] = []
            neck_changed = False
            names_changed = False

            for row_i, (_, row) in enumerate(edited_df.iterrows()):
                if row_i == 0:
                    raw_nh = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else cur_neck_h
                    new_neck_h = max(0.0, min(3.5, round(raw_nh, 2)))
                    if abs(new_neck_h - cur_neck_h) > 1e-4:
                        info.soil.foundation_neck_height_m = new_neck_h
                        neck_changed = True
                    continue

                st_idx = row_i - 1
                prev = old_stories[st_idx] if st_idx < len(old_stories) else None
                raw_nm = str(row["✍️ Tên tầng"]).strip() if pd.notna(row["✍️ Tên tầng"]) else ""
                s_name = raw_nm or (prev.name if prev else make_default_story_name(st_idx))
                if prev is not None and s_name != prev.name:
                    names_changed = True
                raw_h = float(row["✍️ Chiều cao (m)"]) if pd.notna(row["✍️ Chiều cao (m)"]) else (prev.height_m if prev else 3.4)
                h_story = max(2.2, min(6.0, round(raw_h, 2)))
                raw_u = str(row["✍️ Công năng chính"]) if pd.notna(row["✍️ Công năng chính"]) else "A1_PHONG_O"
                usage_val = raw_u if raw_u in usage_keys else (prev.usage if prev else "A1_PHONG_O")
                new_stories.append(
                    StoryConfig(
                        name=s_name,
                        height_m=h_story,
                        usage=usage_val,
                        is_roof=bool(row["✍️ Là tầng mái"]) if pd.notna(row["✍️ Là tầng mái"]) else False,
                        front_cantilever_m=prev.front_cantilever_m if prev else 0.0,
                        rear_cantilever_m=prev.rear_cantilever_m if prev else 0.0,
                        front_cantilever_h_mm=prev.front_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        rear_cantilever_h_mm=prev.rear_cantilever_h_mm if prev else info.preliminary.slab_h_mm,
                        bay_modes=dict(prev.bay_modes) if prev else {},
                        bay_thickness_mm=dict(prev.bay_thickness_mm) if prev else {},
                        column_sections=copy.deepcopy(prev.column_sections) if prev else {},
                        beams=list(prev.beams) if prev else [],
                        walls=list(prev.walls) if prev else [],
                        bay_loads=copy.deepcopy(prev.bay_loads) if prev else {},
                        slab_partition_walls=copy.deepcopy(prev.slab_partition_walls) if prev else [],
                    )
                )

            if new_stories:
                n_changed = len(new_stories) != len(old_stories)
                info.stories = new_stories
                info.ensure_story_layouts()
                if n_changed or neck_changed or names_changed:
                    _invalidate_prelim_cache()
                    st.rerun()'''

assert old_tbl_block in s_p1, "Khong tim thay block df_stories trong ui/pages/p1_project_setup.py!"
s_p1 = s_p1.replace(old_tbl_block, new_tbl_block, 1)
ast.parse(s_p1)
p_p1.write_text(s_p1, encoding="utf-8", newline="\n")
print("[OK] 2/5 Da cap nhat bang Tang & Co mong trong ui/pages/p1_project_setup.py")

# ==============================================================================
# 3. DONG BO CHIEU CAO CO MONG SANG BOQ (concrete / formwork / rebar)
# ==============================================================================
p_boq_init = Path("core/boq/__init__.py")
s_boq_init = p_boq_init.read_text(encoding="utf-8-sig")
if "def get_effective_neck_height_m(" not in s_boq_init:
    neck_helper = '''

def get_effective_neck_height_m(info: ProjectInfo, avg_H_found: float = 0.5) -> float:
    """Chiều cao Cổ móng hiệu lực (m): lấy trực tiếp từ thông số Cổ móng ở Bước 1 (tương thích ngược file cũ)."""
    raw_neck = getattr(getattr(info, "soil", None), "foundation_neck_height_m", None)
    if raw_neck is not None:
        return max(0.0, round(float(raw_neck), 2))
    return max(0.3, round(float(info.soil.foundation_depth_m) - float(avg_H_found), 2))
'''
    s_boq_init = s_boq_init.rstrip() + "\n" + neck_helper
    ast.parse(s_boq_init)
    p_boq_init.write_text(s_boq_init, encoding="utf-8", newline="\n")

for boq_fn in ("core/boq/concrete_boq.py", "core/boq/formwork_boq.py", "core/boq/rebar_boq.py"):
    pf = Path(boq_fn)
    sf = pf.read_text(encoding="utf-8-sig")
    if "get_effective_neck_height_m" not in sf:
        sf = sf.replace("    get_tie_beam_lengths,\n", "    get_effective_neck_height_m,\n    get_tie_beam_lengths,\n", 1)
    old_hn = "h_neck_m = max(0.3, round(info.soil.foundation_depth_m - avg_H_found, 2))"
    if old_hn in sf:
        sf = sf.replace(old_hn, "h_neck_m = get_effective_neck_height_m(info, avg_H_found)", 1)
    ast.parse(sf)
    pf.write_text(sf, encoding="utf-8", newline="\n")
print("[OK] 3/5 Da dong bo chieu cao Co mong tu Buoc 1 sang BOQ (BT, VK, Thep)")

# ==============================================================================
# 4. CAP NHAT 2 DONG ASSERT TEN TANG TRONG tests/test_v2_upgrade.py
# ==============================================================================
p_t2 = Path("tests/test_v2_upgrade.py")
s_t2 = p_t2.read_text(encoding="utf-8-sig")
s_t2 = s_t2.replace(
    '    assert any(s.story_name == "Lầu 1" and s.id in ("S1", "S1-1") for s in slabs)\n'
    '    assert any(s.story_name == "Lầu 1" and s.id == "S1-2" for s in slabs)',
    '    assert any(s.story_name == info.stories[1].name and s.id in ("S1", "S1-1") for s in slabs)\n'
    '    assert any(s.story_name == info.stories[1].name and s.id == "S1-2" for s in slabs)',
)
ast.parse(s_t2)
p_t2.write_text(s_t2, encoding="utf-8", newline="\n")
print("[OK] 4/5 Da cap nhat test_v2_upgrade.py theo ten tang moi")

# ==============================================================================
# 5. TAO BO TEST MOI tests/test_story_neck_naming.py
# ==============================================================================
p_tn = Path("tests/test_story_neck_naming.py")
tn_src = '''"""Kiểm thử chuẩn đặt tên Tầng 1..N (Cách A), cột Ghi chú phạm vi và đồng bộ chiều cao Cổ móng."""

from core.boq import get_effective_neck_height_m
from models.geometry_model import BuildingGeometry
from models.project_model import (
    ProjectInfo,
    classify_building_grade_tt34,
    get_story_scope_note,
)
from models.result_model import ProjectResults
from ui.pages.p1_project_setup import _resize_stories_count
from utils.project_io import load_project_from_bytes, serialize_project_bytes


def test_default_4_story_names_and_scope_notes():
    info = ProjectInfo()
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4"]
    notes = [get_story_scope_note(info.stories, i) for i in range(len(info.stories))]
    assert notes == [
        "Tầng 1 → Tầng 2",
        "Tầng 2 → Tầng 3",
        "Tầng 3 → Tầng 4",
        "Tầng 4 → Tầng Mái",
    ]
    assert info.soil.foundation_neck_height_m == 1.0


def test_resize_stories_keeps_clean_tang_1_to_n_naming():
    info = ProjectInfo()
    _resize_stories_count(info, 3)
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3"]
    assert info.stories[-1].is_roof is True
    assert get_story_scope_note(info.stories, 2) == "Tầng 3 → Tầng Mái"

    _resize_stories_count(info, 5)
    assert [s.name for s in info.stories] == ["Tầng 1", "Tầng 2", "Tầng 3", "Tầng 4", "Tầng 5"]
    assert [s.is_roof for s in info.stories] == [False, False, False, False, True]


def test_neck_height_persists_syncs_boq_and_not_added_to_above_ground_H():
    info = ProjectInfo()
    h_before = info.total_height_m
    grade_before, _, _ = classify_building_grade_tt34(info)

    info.soil.foundation_neck_height_m = 1.35
    assert info.total_height_m == h_before
    assert classify_building_grade_tt34(info)[0] == grade_before
    assert get_effective_neck_height_m(info, avg_H_found=0.5) == 1.35

    raw = serialize_project_bytes(info, BuildingGeometry(), ProjectResults())
    loaded, _, _ = load_project_from_bytes(raw)
    assert loaded.soil.foundation_neck_height_m == 1.35
'''
ast.parse(tn_src)
p_tn.write_text(tn_src, encoding="utf-8", newline="\n")
print("[OK] 5/5 Da tao tests/test_story_neck_naming.py")
