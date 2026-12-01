"""tests/test_phase2_substructure_sync.py"""

from models.substructure_model import (
    SubstructureBeamConfig,
    apply_tie_direction_preset,
    resolve_substructure_beams,
    sync_substructure_with_grid,
)


def test_elevation_and_deduplication_when_neck_column_zero():
    # Lưới nhà phố 4.5m (1 nhịp Y: A-B) x (4.0m + 4.5m = 2 nhịp X: 1-2-3)
    x_spans = [4.0, 4.5]
    y_spans = [4.5]

    cfg = SubstructureBeamConfig(tie_direction_mode="X")
    sync_substructure_with_grid(cfg, x_spans, y_spans)

    # Tổng nhịp lưới: 4 nhịp X (A1-A2, A2-A3, B1-B2, B2-B3) + 3 nhịp Y (A1-B1, A2-B2, A3-B3) = 7 nhịp
    assert len(cfg.tie_pairs) == 7
    assert len(cfg.plinth_beams) == 7

    # Trường hợp 1: Cổ cột = 1.2m -> Đà kiềng (0.000) và Giằng móng (-1.200) tách biệt hoàn toàn
    res_with_neck = resolve_substructure_beams(cfg, neck_column_height_m=1.2, level1_z_m=0.0)
    assert res_with_neck.same_elevation is False
    assert res_with_neck.z_plinth_m == 0.0
    assert res_with_neck.z_tie_m == -1.2
    assert len(res_with_neck.active_tie_beams) == 4      # 4 cặp phương X
    assert len(res_with_neck.active_plinth_beams) == 7   # Giữ đủ 7 đoạn đà kiềng
    assert len(res_with_neck.suppressed_plinth_beams) == 0

    # Trường hợp 2: Cổ cột = 0.0m -> Cùng cao độ -> Tự động loại 4 đoạn đà kiềng trùng 4 giằng móng phương X
    res_no_neck = resolve_substructure_beams(cfg, neck_column_height_m=0.0, level1_z_m=0.0)
    assert res_no_neck.same_elevation is True
    assert res_no_neck.z_plinth_m == 0.0
    assert res_no_neck.z_tie_m == 0.0
    assert len(res_no_neck.active_tie_beams) == 4
    assert len(res_no_neck.active_plinth_beams) == 3     # Chỉ còn 3 đoạn đà kiềng phương Y
    assert len(res_no_neck.suppressed_plinth_beams) == 4

    boq = res_no_neck.boq_summary()
    assert boq["tie_length_total_m"] == 17.0             # (4.0 + 4.5) * 2
    assert boq["plinth_length_total_m"] == 13.5          # 4.5 * 3
    assert boq["suppressed_plinth_count"] == 4


def test_per_pair_override_and_grid_sync_preservation():
    x_spans = [4.0, 4.0]
    y_spans = [5.0]

    cfg = SubstructureBeamConfig(tie_direction_mode="XY")
    apply_tie_direction_preset(cfg, "XY", x_spans, y_spans)

    # Tắt riêng 1 cặp giằng móng (A2-B2) và tăng tiết diện cặp A1-A2 lên 250x500
    for p in cfg.tie_pairs:
        if p.pair_id == "A2-B2":
            p.enabled = False
        if p.pair_id == "A1-A2":
            p.b_mm = 250
            p.h_mm = 500

    # Khi h_co_cot = 0 -> A2-B2 không có giằng móng nên ĐÀ KIỀNG tại A2-B2 vẫn phải được giữ lại!
    res = resolve_substructure_beams(cfg, neck_column_height_m=0.0)
    assert len(res.active_tie_beams) == 6
    assert [p.segment_id for p in res.active_plinth_beams] == ["A2-B2"]

    # Người dùng quay về Tab 1 sửa bước nhịp X đầu tiên từ 4.0m -> 4.8m -> đồng bộ lại
    sync_substructure_with_grid(cfg, [4.8, 4.0], y_spans)
    a1_a2 = next(p for p in cfg.tie_pairs if p.pair_id == "A1-A2")
    a2_b2 = next(p for p in cfg.tie_pairs if p.pair_id == "A2-B2")
    assert a1_a2.length_m == 4.8
    assert a1_a2.b_mm == 250 and a1_a2.h_mm == 500       # Bảo toàn tiết diện đã chỉnh
    assert a2_b2.enabled is False                        # Bảo toàn trạng thái tắt của cặp
