from datetime import timedelta

from lib.clock import parse_utc, utc


def validate_raci(change_raci: dict) -> dict:
    """Nhận {vai_trò: "A"|"R"|"C"|"I"}. Trả {"valid": bool, "accountable": tên vai trò A hoặc None}.
    Hợp lệ khi có đúng một A và ít nhất một R.
    """
    accountables = [role for role, code in change_raci.items() if code == "A"]
    responsibles = [role for role, code in change_raci.items() if code == "R"]
    valid = len(accountables) == 1 and len(responsibles) >= 1
    return {"valid": valid, "accountable": accountables[0] if valid else None}


def escalation_decision(incident: dict, charter: dict) -> dict:
    """Áp charter cho một sự cố. Trả dict gồm:
    incident_id; decider và exception_approver theo severity; respond_by = detected_at + respond_minutes
    (ISO UTC, hậu tố Z); notify = id consumer đọc ít nhất một cột bị ảnh hưởng, sắp theo id;
    consulted = các vai trò "C" trong change_raci, sắp theo tên;
    evidence = ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"].
    Severity không có trong charter thì báo ValueError.

    Khi bị kẹt, xem Track 5 Ngày 2 (charter) và Ngày 5 (leo thang).
    """
    severity = incident.get("severity")
    tiers = {row["severity"]: row for row in charter.get("escalation", [])}
    if severity not in tiers:
        raise ValueError(f"Severity không có trong charter: {severity}")
    tier = tiers[severity]
    respond_by = utc(parse_utc(incident["detected_at"]) + timedelta(minutes=tier["respond_minutes"]))
    affected_cols = set(incident.get("columns", []))
    notify = sorted(
        consumer["id"]
        for consumer in charter.get("consumers", [])
        if set(consumer.get("columns", [])) & affected_cols
    )
    consulted = sorted(role for role, code in charter.get("change_raci", {}).items() if code == "C")
    return {
        "incident_id": incident["id"],
        "decider": tier["decider"],
        "exception_approver": tier["exception_approver"],
        "respond_by": respond_by,
        "notify": notify,
        "consulted": consulted,
        "evidence": ["results/gate.json", "results/ci/summary.json", "results/lineage/full/events.jsonl"],
    }
