from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DEFAULT_PROCESSING_T, DEFAULT_RECEPTION_T
from app.models import FactoryCapacity
from app.optimizer.types import DayCapacity


def get_day(db: Session, d: date) -> DayCapacity:
    row = db.scalar(select(FactoryCapacity).where(FactoryCapacity.date == d))
    if row is None:
        return DayCapacity(d, DEFAULT_RECEPTION_T, DEFAULT_PROCESSING_T, None)
    return DayCapacity(d, row.reception_t, row.processing_t, row.downtime_note)


def get_range(db: Session, start: date, end: date) -> list[DayCapacity]:
    return [get_day(db, start + timedelta(days=k)) for k in range((end - start).days + 1)]


def upsert(db: Session, d: date, reception_t: float | None, processing_t: float | None, note: str | None) -> FactoryCapacity:
    row = db.scalar(select(FactoryCapacity).where(FactoryCapacity.date == d))
    if row is None:
        row = FactoryCapacity(date=d, reception_t=DEFAULT_RECEPTION_T, processing_t=DEFAULT_PROCESSING_T)
        db.add(row)
    if reception_t is not None:
        row.reception_t = reception_t
    if processing_t is not None:
        row.processing_t = processing_t
    row.downtime_note = note
    db.commit()
    return row
