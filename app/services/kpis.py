"""Overview KPIs and alerts (computed live, never stored)."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import DEMO_NOW
from app.models import DeclarationStatus, Delivery, DeliveryStatus, HarvestDeclaration
from app.services import capacity
from app.services.gate import reception_status


def deliveries_on(db: Session, d: date) -> list[Delivery]:
    q = (select(Delivery).options(selectinload(Delivery.supplier), selectinload(Delivery.inspection))
         .where(Delivery.planned_at >= datetime.combine(d, time(0)), Delivery.planned_at < datetime.combine(d + timedelta(days=1), time(0)))
         .order_by(Delivery.planned_at))
    return list(db.scalars(q))


def overview(db: Session, d: date) -> dict:
    rows = deliveries_on(db, d)
    cap = capacity.get_day(db, d)
    expected = sum(r.expected_t for r in rows)
    accepted = [r for r in rows if r.status == DeliveryStatus.ACCEPTED]
    received = sum(r.inspection.actual_t for r in accepted if r.inspection)
    at_gate = sum(r.inspection.actual_t for r in rows if r.status == DeliveryStatus.AT_GATE and r.inspection)
    processed = min(received, cap.processing_t)
    return {
        "date": d.isoformat(),
        "expected_supply_t": round(expected, 1),
        "received_supply_t": round(received, 1),
        "received_pct": round(100 * received / expected, 1) if expected else 0.0,
        "confirmed_deliveries": len(accepted),
        "total_deliveries": len(rows),
        "capacity": {
            "reception_used_t": round(received + at_gate, 1), "reception_capacity_t": cap.reception_t,
            "reception_pct": round(100 * (received + at_gate) / max(cap.reception_t, 1), 1),
            "processing_used_t": round(processed, 1), "processing_capacity_t": cap.processing_t,
            "processing_pct": round(100 * processed / max(cap.processing_t, 1), 1),
            "note": cap.note,
        },
        "alerts": alerts(db, d, rows),
        "incoming": [delivery_row(r) for r in rows if r.status not in (DeliveryStatus.ACCEPTED, DeliveryStatus.REFUSED)],
    }


def delivery_row(r: Delivery) -> dict:
    s = r.supplier
    return {
        "id": r.id, "supplier_id": s.id, "supplier": f"{s.family_name} {s.first_name}".strip(),
        "planned_at": r.planned_at.isoformat(), "expected_t": r.expected_t, "trucks": r.trucks,
        "status": r.status, "reception_status": reception_status(r), "is_unscheduled": r.is_unscheduled,
        "declaration_id": r.declaration_id, "run_id": r.run_id,
        "actual_t": r.inspection.actual_t if r.inspection else None,
    }


def alerts(db: Session, d: date, rows: list[Delivery] | None = None) -> list[dict]:
    rows = rows if rows is not None else deliveries_on(db, d)
    out = []
    now = DEMO_NOW if d == DEMO_NOW.date() else datetime.combine(d, time(23, 59))
    for r in rows:
        name = f"{r.supplier.family_name} {r.supplier.first_name}".strip()
        if r.status == DeliveryStatus.AT_GATE and r.inspection and now - r.inspection.arrival_at > timedelta(hours=2):
            h = (now - r.inspection.arrival_at).total_seconds() / 3600
            out.append({"severity": "WARNING", "type": "TRUCK_WAITING", "message": f"{name} has waited {h:.1f} h at the gate"})
        if r.status == DeliveryStatus.REFUSED:
            reason = r.inspection.refusal_reason if r.inspection else ""
            out.append({"severity": "INFO", "type": "LOAD_REFUSED", "message": f"{name}: load refused ({reason})"})
    # next 7 days: scheduled load above capacity
    for k in range(1, 8):
        day = d + timedelta(days=k)
        load = sum(r.expected_t for r in deliveries_on(db, day) if r.status != DeliveryStatus.REFUSED)
        cap = capacity.get_day(db, day)
        if load > cap.reception_t:
            out.append({"severity": "CRITICAL", "type": "OVERLOAD", "message": f"{day:%d %b}: {load:.0f} t scheduled vs {cap.reception_t:.0f} t reception capacity"})
        if cap.note:
            out.append({"severity": "INFO", "type": "DOWNTIME", "message": f"{day:%d %b}: {cap.note}"})
    risky = db.scalars(select(HarvestDeclaration).options(selectinload(HarvestDeclaration.supplier), selectinload(HarvestDeclaration.prediction))
                       .where(HarvestDeclaration.status == DeclarationStatus.PENDING))
    for h in risky:
        # typical farms deliver ~45% of what they declare; alert only on clear outliers
        if h.prediction and h.prediction.predicted_t < 0.35 * h.declared_t:
            out.append({"severity": "WARNING", "type": "DEFAULT_RISK",
                        "message": f"{h.supplier.family_name}: declared {h.declared_t:.0f} t, likely to deliver ~{h.prediction.predicted_t:.0f} t"})
    return out
