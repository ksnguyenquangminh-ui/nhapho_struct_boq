"""
core/design/slab_continuity.py
Cân bằng mô-men âm gối chung giữa các ô bản sàn liên tục (nhịp chênh lớn) và mép giao ban công
theo quy tắc phân phối lại đàn hồi–dẻo (TCVN 5574:2018 §8.1.2 & lý thuyết bản sàn liên tục Marcus).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

from config.boq_norms import MIN_CONCRETE_COVER_MM
from config.materials import get_concrete, get_rebar


def _select_slab_rebar_tcvn(
    as_req_mm2_m: float,
    h_mm: int,
    is_top: bool = True,
) -> Tuple[int, int, float, str]:
    """
    Chọn đường kính & bước cốt thép bản sàn chuẩn TCVN 5574:2018 §10.3.3:
    - Đường kính thông dụng bản sàn: Ø8, Ø10, Ø12, Ø14.
    - Bước thép tối đa: s_max = 200 mm (với h <= 150 mm) hoặc min(1.5*h, 200 mm).
    - Trả về (diam_mm, spacing_mm, As_prov_mm2_m, label).
    """
    s_max = 200 if h_mm <= 150 else min(int(1.5 * h_mm), 200)
    diams = (8, 10, 12, 14) if is_top else (8, 10, 12, 14)
    spacings = (200, 180, 150, 120, 100, 80)

    cands: List[Tuple[float, int, int, int, int, str]] = []
    for d in diams:
        a1 = math.pi * (d ** 2) / 4.0
        for s in spacings:
            if s > s_max:
                continue
            as_m = a1 * (1000.0 / float(s))
            if as_m >= as_req_mm2_m - 1e-6:
                cands.append((as_m, d, -s, d, s, f"Ø{d}a{s}"))

    if cands:
        cands.sort(key=lambda x: (x[0], x[1], x[2]))
        as_m, _, _, d_ok, s_ok, lbl_ok = cands[0]
        return d_ok, s_ok, round(as_m, 1), lbl_ok

    as_max = (math.pi * (14.0 ** 2) / 4.0) * (1000.0 / 80.0)
    return 14, 80, round(as_max, 1), "Ø14a80"


def _parse_bay_ix_iy(bay_key: str) -> Tuple[int, int] | None:
    s = str(bay_key or "").strip()
    if not s or s.startswith("BC"):
        return None
    parts = s.split("-")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]), int(parts[1])
    return None


def _read_slot_moment_kNm_m(rec: Dict[str, Any], slot_key: str) -> float:
    slot = rec.get(slot_key)
    if isinstance(slot, dict):
        for k in ("moment_kNm_m", "M_kNm_m", "moment_kNm"):
            v = slot.get(k)
            if v is not None and abs(float(v)) > 1e-6:
                return abs(float(v))
    forces = rec.get("forces")
    if isinstance(forces, dict):
        fk = "MI_sup_kNm_m" if slot_key == "top_short" else "MII_sup_kNm_m"
        v = forces.get(fk)
        if v is not None:
            return abs(float(v))
    return 0.0


def _read_slot_as_prov(slot: Dict[str, Any]) -> Tuple[str, float]:
    for k in ("As_prov_mm2_m", "As_prov_mm2", "As_prov"):
        if k in slot:
            return k, float(slot.get(k, 0.0) or 0.0)
    return "As_prov_mm2_m", 0.0


def _rebar_moment_cap_kNm_m(as_prov_mm2_m: float, h_mm: int, Rb_MPa: float, Rs_MPa: float) -> float:
    cover = float(MIN_CONCRETE_COVER_MM.get("slab", 15))
    h0 = max(45.0, float(h_mm) - cover - 5.0)
    if as_prov_mm2_m <= 1e-6:
        return 0.0
    x = min(0.55 * h0, (Rs_MPa * as_prov_mm2_m) / max(Rb_MPa * 1000.0, 1.0))
    return (Rs_MPa * as_prov_mm2_m * (h0 - 0.5 * x)) / 1e6


def _upgrade_slab_top_slot(
    rec: Dict[str, Any],
    slot_key: str,
    m_target_kNm_m: float,
    Rb_MPa: float,
    Rs_MPa: float,
    peer_label: str,
) -> Dict[str, Any] | None:
    """Nâng cấp thép mũ tại slot_key ('top_short' hoặc 'top_long') nếu thép hiện tại chưa đủ chịu m_target."""
    slot = rec.get(slot_key)
    if not isinstance(slot, dict):
        return None
    h_mm = int(rec.get("thickness_mm", 120) or 120)
    as_prov_key, as_prov_cur = _read_slot_as_prov(slot)
    m_cap_cur = _rebar_moment_cap_kNm_m(as_prov_cur, h_mm, Rb_MPa, Rs_MPa)
    if m_cap_cur >= m_target_kNm_m - 1e-3:
        return None

    cover = float(MIN_CONCRETE_COVER_MM.get("slab", 15))
    h0 = max(45.0, float(h_mm) - cover - 5.0)
    alpha_m = (m_target_kNm_m * 1e6) / max(Rb_MPa * 1000.0 * (h0 ** 2), 1.0)
    if alpha_m >= 0.49:
        xi = 0.55
    else:
        xi = 1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * alpha_m))
    as_req_key = next((k for k in ("As_req_mm2_m", "As_req_mm2", "As_req") if k in slot), "As_req_mm2_m")
    as_calc_key = next((k for k in ("As_calc_mm2_m", "As_calc_mm2", "As_calc") if k in slot), "As_calc_mm2_m")
    as_req_cur = float(slot.get(as_req_key, 0.0) or 0.0)
    as_req_new = max(as_req_cur, round((xi * Rb_MPa * 1000.0 * h0) / max(Rs_MPa, 1.0), 1))
    d_new, s_new, as_new, lbl_new = _select_slab_rebar_tcvn(as_req_new, h_mm, is_top=True)

    old_lbl = str(slot.get("label", ""))
    if "moment_kNm_m" in slot:
        slot["moment_kNm_m"] = round(max(float(slot.get("moment_kNm_m", 0.0) or 0.0), m_target_kNm_m), 2)
    forces = rec.get("forces")
    if isinstance(forces, dict):
        fk = "MI_sup_kNm_m" if slot_key == "top_short" else "MII_sup_kNm_m"
        if fk in forces:
            forces[fk] = round(max(float(forces.get(fk, 0.0) or 0.0), m_target_kNm_m), 2)

    slot[as_calc_key] = round(max(float(slot.get(as_calc_key, 0.0) or 0.0), as_req_new), 1)
    slot[as_req_key] = round(as_req_new, 1)
    d_key = next((k for k in ("diam_mm", "bar_diam_mm") if k in slot), "diam_mm")
    slot[d_key] = int(d_new)
    slot["spacing_mm"] = int(s_new)
    slot[as_prov_key] = round(float(as_new), 1)
    slot["label"] = str(lbl_new)
    rec["continuity_balanced"] = True
    prev_n = str(rec.get("continuity_note", "") or "")
    add_n = f"Cân bằng gối chung với {peer_label}: M_cb={m_target_kNm_m:.2f} kNm/m ({old_lbl} → {lbl_new})"
    rec["continuity_note"] = f"{prev_n}; {add_n}".strip("; ")
    return {
        "story_name": str(rec.get("story_name", "")),
        "panel_id": str(rec.get("full_panel_id", rec.get("panel_id", ""))),
        "peer_id": peer_label,
        "slot": "Mũ cạnh ngắn" if slot_key == "top_short" else "Mũ cạnh dài",
        "M_bal_kNm_m": round(m_target_kNm_m, 2),
        "old_rebar": old_lbl,
        "new_rebar": str(lbl_new),
    }


def apply_continuous_slab_support_balancing(
    info: Any,
    slab_results: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Cân bằng mô-men âm gối chung giữa các ô sàn liền kề theo từng mặt bằng tầng:
    - Với 2 ô sàn kề nhau có mô-men gối M_A, M_B: M_cb = max(0.80 * max(M_A, M_B), 0.50 * (M_A + M_B)).
    - Chỉ nâng cấp thép mũ của ô bé hơn khi khả năng chịu uốn hiện tại của thép mũ đã chọn < M_cb.
    """
    if not slab_results:
        return []
    conc = get_concrete(info.materials.concrete_grade)
    reb = get_rebar(info.materials.slab_rebar_grade)
    Rb_MPa, Rs_MPa = float(conc.Rb), float(reb.Rs)

    by_story: Dict[str, Dict[Tuple[int, int], Dict[str, Any]]] = {}
    for rec in slab_results:
        coord = _parse_bay_ix_iy(rec.get("bay_key", ""))
        if coord is None:
            continue
        st_nm = str(rec.get("story_name", ""))
        by_story.setdefault(st_nm, {})[coord] = rec

    upgrades: List[Dict[str, Any]] = []
    for st_nm, grid_map in by_story.items():
        for (ix, iy), rec_a in grid_map.items():
            for dx, dy, span_axis in ((1, 0, "X"), (0, 1, "Y")):
                rec_b = grid_map.get((ix + dx, iy + dy))
                if rec_b is None:
                    continue

                def _slot_for_axis(r: Dict[str, Any]) -> str:
                    lx_v = float(r.get("lx_m", 1.0) or 1.0)
                    ly_v = float(r.get("ly_m", 1.0) or 1.0)
                    if span_axis == "X":
                        return "top_short" if lx_v <= ly_v + 1e-6 else "top_long"
                    return "top_short" if ly_v < lx_v - 1e-6 else "top_long"

                sk_a = _slot_for_axis(rec_a)
                sk_b = _slot_for_axis(rec_b)
                m_a = _read_slot_moment_kNm_m(rec_a, sk_a)
                m_b = _read_slot_moment_kNm_m(rec_b, sk_b)
                if max(m_a, m_b) <= 1e-3:
                    continue
                m_bal = max(0.80 * max(m_a, m_b), 0.50 * (m_a + m_b))

                id_a = str(rec_a.get("full_panel_id", rec_a.get("panel_id", "")))
                id_b = str(rec_b.get("full_panel_id", rec_b.get("panel_id", "")))
                if m_a < m_bal - 0.05:
                    up = _upgrade_slab_top_slot(rec_a, sk_a, m_bal, Rb_MPa, Rs_MPa, id_b)
                    if up is not None:
                        upgrades.append(up)
                if m_b < m_bal - 0.05:
                    up = _upgrade_slab_top_slot(rec_b, sk_b, m_bal, Rb_MPa, Rs_MPa, id_a)
                    if up is not None:
                        upgrades.append(up)

    return upgrades


def build_slab_continuity_memo(info: Any, slab_results: List[Dict[str, Any]]) -> str:
    """Sinh thuyết minh Cân bằng mô-men gối bản sàn liên tục (TCVN 5574:2018 §8.1.2)."""
    bal_recs = [r for r in (slab_results or []) if r.get("continuity_balanced")]
    if not bal_recs:
        return (
            "#### 📐 Thuyết minh Cân bằng Mô-men gối Bản sàn liên tục (TCVN 5574:2018 §8.1.2)\n\n"
            "- **Phương pháp:** Kiểm tra đồng thời mô-men âm gối chung $M_{\\text{cb}} = \\max(0.80\\max(M_A, M_B),\\; 0.50(M_A + M_B))$ "
            "giữa các ô sàn liền kề trên từng mặt bằng tầng.\n"
            "- **Kết luận:** Thép mũ bố trí tại toàn bộ các gối chung giữa các ô sàn hiện hành đều đã đủ khả năng chịu $M_{\\text{cb}}$ (không phát sinh gối thiếu thép do chênh nhịp)."
        )
    lines = [
        "#### 📐 Thuyết minh Cân bằng Mô-men gối Bản sàn liên tục (TCVN 5574:2018 §8.1.2)",
        "",
        "- **Cơ sở tính toán:** Tại cạnh dầm chung giữa 2 ô sàn liền kề có chênh lệch nhịp lớn, áp dụng phân phối lại đàn hồi–dẻo "
        "$M_{\\text{cb}} = \\max(0.80\\max(M_A, M_B),\\; 0.50(M_A + M_B))$ và tự động nâng thép mũ kéo liên tục qua dầm chung.",
        f"- **Đã tự động nâng cấp cân bằng {len(bal_recs)} ô sàn:**",
    ]
    for r in bal_recs[:12]:
        pid = str(r.get("full_panel_id", r.get("panel_id", "")))
        lines.append(f"  - **{r.get('story_name', '')} — {pid}:** {r.get('continuity_note', '')}")
    return "\n".join(lines)
