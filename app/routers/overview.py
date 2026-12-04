from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import DEFAULT_PROCESSING_T, DEFAULT_RECEPTION_T, DEMO_NOW, DEMO_TODAY, PLAN_END, PLAN_START
from app.core.security import ANY_ROLE, DIRECTOR, MANAGERS
from app.db import get_db
from app.schemas import CapacityPatch
from app.services import capacity, kpis

router = APIRouter(tags=["overview"])


@router.get("/clock", summary="Demo clock and default planning period (the header shows this date)")
def clock():
    return {"now": DEMO_NOW.isoformat(), "today": DEMO_TODAY.isoformat(), "plan_start": PLAN_START.isoformat(), "plan_end": PLAN_END.isoformat()}


@router.get("/overview", dependencies=[Depends(MANAGERS)])
def get_overview(date_: date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    return kpis.overview(db, date_ or DEMO_TODAY)


@router.get("/alerts", dependencies=[Depends(ANY_ROLE)])
def get_alerts(date_: date | None = Query(None, alias="date"), db: Session = Depends(get_db)):
    return kpis.alerts(db, date_ or DEMO_TODAY)


@router.get("/capacities", dependencies=[Depends(ANY_ROLE)])
def get_capacities(from_: date | None = Query(None, alias="from"), to: date | None = None, db: Session = Depends(get_db)):
    caps = capacity.get_range(db, from_ or DEMO_TODAY, to or PLAN_END)
    return {"defaults": {"reception_t": DEFAULT_RECEPTION_T, "processing_t": DEFAULT_PROCESSING_T},
            "days": [{"date": c.day.isoformat(), "reception_t": c.reception_t, "processing_t": c.processing_t, "downtime_note": c.note} for c in caps]}


@router.patch("/capacities/{day}", dependencies=[Depends(DIRECTOR)])
def set_capacity(day: date, body: CapacityPatch, db: Session = Depends(get_db)):
    row = capacity.upsert(db, day, body.reception_t, body.processing_t, body.downtime_note)
    return {"date": row.date.isoformat(), "reception_t": row.reception_t, "processing_t": row.processing_t, "downtime_note": row.downtime_note}
