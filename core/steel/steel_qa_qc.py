"""Cổng Kiểm toán Chất lượng Hồ sơ (QA/QC Gatekeeper) cho 2 phân hệ Kết cấu Thép:
Khung Zamil (Nhà xưởng) và Nhà phố Khung thép + Sàn Deck."""

from __future__ import annotations

from typing import Any, Dict, List

from core.steel.steel_modal_and_optimizer import (
    check_townhouse_sanity_guard,
    check_zamil_sanity_guard,
)
from models.project_model import ProjectInfo


def _summarize_qa_checks(checks: List[Dict[str, Any]]) -> Dict[str, Any]:
    fail_n = sum(1 for c in checks if c["status"] == "FAIL")
    warn_n = sum(1 for c in checks if c["status"] == "WARN")
    pass_n = sum(1 for c in checks if c["status"] == "PASS")
    return {
        "checks": checks,
        "pass_count": pass_n,
        "warn_count": warn_n,
        "fail_count": fail_n,
        "total_count": len(checks),
        "can_release": fail_n == 0,
        "overall_status": "ĐẠT CHUẨN PHÁT HÀNH" if fail_n == 0 else f"CHẶN PHÁT HÀNH ({fail_n} lỗi cần xử lý)",
    }


def evaluate_zamil_qa_qc(
    info: ProjectInfo,
    fem: Dict[str, Any],
    fem_3d: Dict[str, Any],
    design: Dict[str, Any],
    conn_boq: Dict[str, Any],
    shop_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Đánh giá 6 chốt kiểm toán QA/QC bắt buộc trước khi phát hành hồ sơ Khung Zamil."""
    cfg = info.steel_zamil
    alerts = check_zamil_sanity_guard(cfg)
    err_alerts = [a for a in alerts if a["severity"] == "error"]
    warn_alerts = [a for a in alerts if a["severity"] == "warning"]

    srv = fem["serviceability"]
    pd_info = design.get("p_delta") or {}
    des_src = str(design.get("force_source", "2D")).upper()
    cb_src = str(conn_boq.get("force_source", des_src)).upper()
    cnc_ok = all(p.get("spacing_ok", True) for p in shop_data.get("plates", []))

    checks = [
        {
            "code": "QC-ZM-01",
            "title": "Sanity Guard Hình học & Cấu tạo Bước 1",
            "status": "FAIL" if err_alerts else ("WARN" if warn_alerts else "PASS"),
            "detail": (
                f"{len(err_alerts)} lỗi đỏ: {', '.join(a['code'] for a in err_alerts)}"
                if err_alerts
                else (f"{len(warn_alerts)} lưu ý: {', '.join(a['code'] for a in warn_alerts)}" if warn_alerts else "0 lỗi hình học / độ mảnh cấu tạo.")
            ),
        },
        {
            "code": "QC-ZM-02",
            "title": "Cân bằng tĩnh học FEM 2D & 3D (ΣF = 0)",
            "status": "PASS" if (fem.get("equilibrium_ok") and fem_3d.get("equilibrium_ok")) else "FAIL",
            "detail": f"2D={'ĐẠT' if fem.get('equilibrium_ok') else 'LỆCH'} • 3D Tension-Only={'ĐẠT' if fem_3d.get('equilibrium_ok') else 'LỆCH'}",
        },
        {
            "code": "QC-ZM-03",
            "title": "Chuyển vị vai cột & Độ võng kèo SLS (TCVN 5575 Bảng 1)",
            "status": "PASS" if (srv.get("drift_ok") and srv.get("defl_ok")) else "FAIL",
            "detail": f"Δ_vai = {srv['drift_max_mm']}/{srv['drift_limit_mm']} mm • Võng kèo = {srv['defl_max_mm']}/{srv['defl_limit_mm']} mm",
        },
        {
            "code": "QC-ZM-04",
            "title": "Bền – Ổn định ULS & Ổn định bậc 2 P-Δ (TCVN 5575:2024)",
            "status": "PASS" if (design.get("overall_ok") and pd_info.get("ok", True)) else "FAIL",
            "detail": f"Max D/C = {design['max_dc_ratio']:.3f} • θ = {pd_info.get('theta_max', 0.0):.3f}, B2 = {pd_info.get('B2', 1.0):.2f}",
        },
        {
            "code": "QC-ZM-05",
            "title": "Liên kết Component Method & Khoảng cách lỗ CNC (Bảng 38)",
            "status": "PASS" if (conn_boq.get("all_connections_ok") and cnc_ok) else "FAIL",
            "detail": f"Liên kết={'ĐẠT' if conn_boq.get('all_connections_ok') else 'KHÔNG ĐẠT'} • Lỗ CNC Bảng 38={'ĐẠT' if cnc_ok else 'SOÁT'}",
        },
        {
            "code": "QC-ZM-06",
            "title": "Đồng bộ nguồn nội lực 2D/3D (Bước 3 → 4 → 5 → 6)",
            "status": "PASS" if des_src == cb_src else "FAIL",
            "detail": f"Thiết kế Bước 4: {des_src} • Liên kết/BOQ Bước 5: {cb_src}",
        },
        {
            "code": "QC-ZM-07",
            "title": "Móng, Cổ móng & Đà kiềng (TCVN 9362 / 10304 / 5574)",
            "status": "PASS" if (conn_boq.get("foundation") or {}).get("overall_ok", True) else "FAIL",
            "detail": (
                f"{(conn_boq.get('foundation') or {}).get('foundation_type', 'Móng đơn')} "
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('L_m', 0):.2f}×"
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('B_m', 0):.2f}×"
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('H_m', 0):.2f}m • "
                f"Cổ {((conn_boq.get('foundation') or {}).get('pedestal') or {}).get('L_mm', 0)}×"
                f"{((conn_boq.get('foundation') or {}).get('pedestal') or {}).get('B_mm', 0)} • "
                f"Trạng thái={(conn_boq.get('foundation') or {}).get('status', 'ĐẠT')}"
            ),
        },
    ]
    return _summarize_qa_checks(checks)


def evaluate_townhouse_steel_qa_qc(
    info: ProjectInfo,
    fem: Dict[str, Any],
    fem_3d: Dict[str, Any],
    design: Dict[str, Any],
    conn_boq: Dict[str, Any],
    modal: Dict[str, Any],
    shop_data: Dict[str, Any],
) -> Dict[str, Any]:
    """Đánh giá 7 chốt kiểm toán QA/QC bắt buộc trước khi phát hành hồ sơ Nhà phố Khung thép + Sàn Deck."""
    cfg = info.steel_townhouse
    alerts = check_townhouse_sanity_guard(cfg)
    err_alerts = [a for a in alerts if a["severity"] == "error"]
    warn_alerts = [a for a in alerts if a["severity"] == "warning"]

    srv = fem["serviceability"]
    pd_info = design.get("p_delta") or {}
    des_src = str(design.get("force_source", "2D")).upper()
    cb_src = str(conn_boq.get("force_source", des_src)).upper()
    cnc_ok = all(p.get("spacing_ok", True) for p in shop_data.get("plates", []))
    deck_ok = bool((design.get("deck") or {}).get("ok", True))

    checks = [
        {
            "code": "QC-TH-01",
            "title": "Sanity Guard Hình học, Sàn Deck & Cột Bước 1",
            "status": "FAIL" if err_alerts else ("WARN" if warn_alerts else "PASS"),
            "detail": (
                f"{len(err_alerts)} lỗi đỏ: {', '.join(a['code'] for a in err_alerts)}"
                if err_alerts
                else (f"{len(warn_alerts)} lưu ý: {', '.join(a['code'] for a in warn_alerts)}" if warn_alerts else "0 lỗi cấu tạo / nhịp sàn Deck.")
            ),
        },
        {
            "code": "QC-TH-02",
            "title": "Cân bằng tĩnh học FEM 2 phương & 3D (ΣF = 0)",
            "status": "PASS" if (fem.get("equilibrium_ok") and fem_3d.get("equilibrium_ok")) else "FAIL",
            "detail": f"2D X/Y={'ĐẠT' if fem.get('equilibrium_ok') else 'LỆCH'} • 3D 6-DOF={'ĐẠT' if fem_3d.get('equilibrium_ok') else 'LỆCH'}",
        },
        {
            "code": "QC-TH-03",
            "title": "Chuyển vị đỉnh & Lệch tầng SLS [H/300] (TCVN 5575 Bảng 1)",
            "status": "PASS" if (srv.get("drift_x_ok") and srv.get("drift_y_ok")) else "FAIL",
            "detail": f"Đỉnh X = {srv['top_drift_x_mm']} mm • Đỉnh Y = {srv['top_drift_y_mm']} mm (GH {srv.get('top_limit_mm', 0.0)} mm)",
        },
        {
            "code": "QC-TH-04",
            "title": "Sàn Deck 2 GĐ, Dầm liên hợp Stud, Cột 2P & P-Δ",
            "status": "PASS" if (design.get("overall_ok") and deck_ok and pd_info.get("ok", True)) else "FAIL",
            "detail": f"Max D/C = {design['max_dc_ratio']:.3f} • Sàn Deck={design['deck']['status']} • B2 = {pd_info.get('B2_max', 1.0):.2f}",
        },
        {
            "code": "QC-TH-05",
            "title": "Liên kết Component Method & Khoảng cách lỗ CNC (Bảng 38)",
            "status": "PASS" if (conn_boq.get("all_connections_ok") and cnc_ok) else "FAIL",
            "detail": f"4 liên kết={'ĐẠT' if conn_boq.get('all_connections_ok') else 'KHÔNG ĐẠT'} • Lỗ CNC Bảng 38={'ĐẠT' if cnc_ok else 'SOÁT'}",
        },
        {
            "code": "QC-TH-06",
            "title": "Đồng bộ nguồn nội lực 2D/3D (Bước 3 → 4 → 5 → 6)",
            "status": "PASS" if des_src == cb_src else "FAIL",
            "detail": f"Thiết kế Bước 4: {des_src} • Liên kết/BOQ Bước 5: {cb_src}",
        },
        {
            "code": "QC-TH-07",
            "title": "Dao động riêng Modal & Gió động G_f (TCVN 2737 §10.2.7)",
            "status": "PASS" if modal.get("gf_ok", True) else "WARN",
            "detail": f"T1_X={modal['T1_X_s']}s (f1={modal.get('f1_min_Hz', 1.0)} Hz) • G_f áp dụng={modal.get('gf_applied', 0.85):.2f} / YC={modal.get('recommended_Gf', 0.85):.2f}",
        },
        {
            "code": "QC-TH-08",
            "title": "Móng, Cổ móng & Đà kiềng (TCVN 9362 / 10304 / 5574)",
            "status": "PASS" if (conn_boq.get("foundation") or {}).get("overall_ok", True) else "FAIL",
            "detail": (
                f"{(conn_boq.get('foundation') or {}).get('foundation_type', 'Móng đơn')} "
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('L_m', 0):.2f}×"
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('B_m', 0):.2f}×"
                f"{((conn_boq.get('foundation') or {}).get('footing') or {}).get('H_m', 0):.2f}m • "
                f"Cổ {((conn_boq.get('foundation') or {}).get('pedestal') or {}).get('L_mm', 0)}×"
                f"{((conn_boq.get('foundation') or {}).get('pedestal') or {}).get('B_mm', 0)} • "
                f"Trạng thái={(conn_boq.get('foundation') or {}).get('status', 'ĐẠT')}"
            ),
        },        {
            "code": "QC-TH-09",
            "title": "Dao động bước chân Sàn Deck & Động đất TCVN 9386",
            "status": (
                "FAIL"
                if ((design.get("seismic") or {}).get("enabled", False) and not (design.get("seismic") or {}).get("overall_ok", True))
                else (
                    "PASS"
                    if ((design.get("footfall_vibration") or {}).get("ok", True) and (design.get("openings") or {}).get("ok", True))
                    else "WARN"
                )
            ),
            "detail": (
                f"Bước chân: fn={(design.get('footfall_vibration') or {}).get('fn_Hz', 0):.2f}Hz, "
                f"ap/g={(design.get('footfall_vibration') or {}).get('ap_over_g_pct', 0):.3f}% • "
                f"Động đất: {(design.get('seismic') or {}).get('status', 'ĐẠT')}"
            ),
        },
    ]
    return _summarize_qa_checks(checks)
