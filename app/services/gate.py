"""Reception gate state machine: arrival -> quality -> decision. Out-of-order steps raise 409."""
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Delivery, DeliveryStatus, Inspection

OPEN = {DeliveryStatus.SCHEDULED, DeliveryStatus.CONFIRMED, DeliveryStatus.IN_TRANSIT, DeliveryStatus.EXPECTED}


def _conflict(msg: str):
    raise HTTPException(status.HTTP_409_CONFLICT, msg)


def reception_status(d: Delivery) -> str:
    if d.status in OPEN:
        return "EXPECTED"
    return d.status


def record_arrival(db: Session, d: Delivery, actual_t: float, arrival_at: datetime, user_id: int) -> Inspection:
    if d.status not in OPEN:
        _conflict(f"Delivery is {d.status}; arrival can only be recorded once")
    insp = Inspection(delivery_id=d.id, step=1, arrival_at=arrival_at, actual_t=actual_t, inspector_id=user_id)
    d.inspection = insp
    d.status = DeliveryStatus.AT_GATE
    db.commit()
    return insp


def record_quality(db: Session, d: Delivery, good: bool, notes: str | None) -> Inspection:
    insp = d.inspection
    if d.status != DeliveryStatus.AT_GATE or insp is None or insp.step != 1:
        _conflict("Quality check needs a recorded arrival first (step 1)")
    insp.good_condition, insp.quality_notes, insp.step = good, notes, 2
    db.commit()
    return insp


def record_decision(db: Session, d: Delivery, decision: str, reason: str | None, now: datetime) -> Inspection:
    insp = d.inspection
    if d.status != DeliveryStatus.AT_GATE or insp is None or insp.step != 2:
        _conflict("Decision needs the quality check first (step 2)")
    if decision == DeliveryStatus.REFUSED and not reason:
        raise HTTPException(422, "A refusal needs a reason")
    insp.decision, insp.refusal_reason, insp.step, insp.decided_at = decision, reason, 3, now
    insp.wait_min = max(0, int((now - insp.arrival_at).total_seconds() // 60))
    d.status = decision
    db.commit()
    return insp
