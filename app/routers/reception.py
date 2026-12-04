from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import DEMO_NOW, DEMO_TODAY
from app.core.security import RECEPTION
from app.db import get_db
from app.models import Delivery, DeliveryStatus, Supplier, User
from app.schemas_ops import DeliveryRow, ReceptionDetail
from app.schemas import ArrivalIn, DecisionIn, QualityIn, UnscheduledIn
from app.services import gate, kpis

router = APIRouter(prefix="/reception", tags=["reception"])


def _detail(d: Delivery) -> dict:
    i = d.inspection
    return kpis.delivery_row(d) | {
        "inspection": None if i is None else {
            "step": i.step, "arrival_at": i.arrival_at.isoformat(), "actual_t": i.actual_t, "good_condition": i.good_condition,
            "quality_notes": i.quality_notes, "decision": i.decision, "refusal_reason": i.refusal_reason, "wait_min": i.wait_min,
        },
        "next_step": {DeliveryStatus.AT_GATE: (2 if i and i.step == 1 else 3)}.get(d.status, None if d.status in ("ACCEPTED", "REFUSED") else 1),
    }


@router.get("/deliveries", response_model=list[DeliveryRow], dependencies=[Depends(RECEPTION)])
def today(date_: date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    return [kpis.delivery_row(r) for r in kpis.deliveries_on(db, date_ or DEMO_TODAY)]


@router.get("/deliveries/{did}", response_model=ReceptionDetail, dependencies=[Depends(RECEPTION)])
def detail(did: int, db: Session = Depends(get_db)):
    return _detail(_get(db, did))


@router.post("/unscheduled", response_model=ReceptionDetail, status_code=201, summary="Add unscheduled arrival (truck shows up without a slot)")
def unscheduled(body: UnscheduledIn, db: Session = Depends(get_db), user: User = Depends(RECEPTION)):
    if db.get(Supplier, body.supplier_id) is None:
        raise HTTPException(404, "Supplier not found")
    d = Delivery(supplier_id=body.supplier_id, planned_at=body.arrival_at or DEMO_NOW, expected_t=body.expected_t,
                 trucks=max(1, round(body.expected_t / 20)), status=DeliveryStatus.EXPECTED, is_unscheduled=True)
    db.add(d)
    db.commit()
    return _detail(d)


@router.post("/deliveries/{did}/arrival", response_model=ReceptionDetail, summary="Step 1: weighbridge tons + arrival time")
def arrival(did: int, body: ArrivalIn, db: Session = Depends(get_db), user: User = Depends(RECEPTION)):
    d = _get(db, did)
    gate.record_arrival(db, d, body.actual_t, body.arrival_at, user.id)
    return _detail(d)


@router.post("/deliveries/{did}/quality", response_model=ReceptionDetail, summary="Step 2: quality verification", dependencies=[Depends(RECEPTION)])
def quality(did: int, body: QualityIn, db: Session = Depends(get_db)):
    d = _get(db, did)
    gate.record_quality(db, d, body.good_condition, body.notes)
    return _detail(d)


@router.post("/deliveries/{did}/decision", response_model=ReceptionDetail, summary="Step 3: accept or refuse", dependencies=[Depends(RECEPTION)])
def decision(did: int, body: DecisionIn, db: Session = Depends(get_db)):
    d = _get(db, did)
    gate.record_decision(db, d, body.decision, body.reason, DEMO_NOW)
    return _detail(d)


def _get(db: Session, did: int) -> Delivery:
    d = db.get(Delivery, did)
    if d is None:
        raise HTTPException(404, "Delivery not found")
    return d
