"""Glue between the database and the optimizer."""
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import DEMO_TODAY
from app.ml.predict import predict
from app.models import DeclarationStatus, Delivery, DeliveryStatus, HarvestDeclaration, Prediction, Supplier
from app.optimizer import conflicts as cf
from app.optimizer.greedy import fcfs
from app.optimizer.simulator import simulate
from app.optimizer.types import Allocation, DayCapacity, DeclInput, Plan
from app.services import capacity, geo


def refresh_prediction(db: Session, decl: HarvestDeclaration) -> Prediction:
    sup = decl.supplier
    p = predict(decl.declared_t, sup.land_size_ha, sup.contract_signed, geo.drive_min(sup.basin), sup.history_ratio,
                decl.earliest_delivery_date, DEMO_TODAY)
    row = decl.prediction or Prediction(declaration_id=decl.id)
    row.predicted_t, row.p10_t, row.p90_t = p.predicted_t, p.p10_t, p.p90_t
    row.reliability, row.drivers, row.model_version = p.reliability, p.drivers, p.model_version
    decl.prediction = row
    sup.reliability = p.reliability
    db.flush()
    return row


def pending_declarations(db: Session, start: date, end: date) -> list[HarvestDeclaration]:
    q = (select(HarvestDeclaration).options(selectinload(HarvestDeclaration.supplier), selectinload(HarvestDeclaration.prediction))
         .where(HarvestDeclaration.status == DeclarationStatus.PENDING)
         .where(HarvestDeclaration.earliest_delivery_date <= end))
    return [d for d in db.scalars(q) if max(d.readiness_date, d.earliest_delivery_date) + timedelta(hours=d.max_wait_h) >= start]


def to_inputs(db: Session, decls: list[HarvestDeclaration], start: date) -> list[DeclInput]:
    out = []
    for d in decls:
        pred = d.prediction or refresh_prediction(db, d)
        s = d.supplier
        earliest = max(d.readiness_date, d.earliest_delivery_date, start)
        out.append(DeclInput(d.id, f"{s.family_name} {s.first_name}".strip(), pred.predicted_t, d.declared_t, earliest,
                             d.max_wait_h, pred.reliability))
    return out


def capacities_after_reservations(db: Session, start: date, end: date) -> list[DayCapacity]:
    """Existing scheduled deliveries already use part of each day's capacity."""
    caps = capacity.get_range(db, start, end)
    rows = db.scalars(select(Delivery).where(Delivery.planned_at >= datetime.combine(start, time(0)),
                                             Delivery.planned_at < datetime.combine(end + timedelta(days=1), time(0)),
                                             Delivery.status != DeliveryStatus.REFUSED))
    used: dict[date, float] = {}
    for r in rows:
        used[r.planned_at.date()] = used.get(r.planned_at.date(), 0) + r.expected_t
    return [DayCapacity(c.day, max(0, c.reception_t - used.get(c.day, 0)), max(0, c.processing_t - used.get(c.day, 0)), c.note) for c in caps]


def evaluate(plan: Plan, decls: list[DeclInput], caps: list[DayCapacity]) -> dict:
    fc = fcfs(decls, caps)
    return {
        "days": cf.day_bars(plan, caps),
        "conflicts": cf.find_conflicts(plan, decls, caps),
        "optimized": simulate(plan, decls, caps),
        "fcfs": simulate(fc, decls, caps),
        "fcfs_days": cf.day_bars(fc, caps),
    }


def plan_to_json(plan: Plan) -> dict:
    return {
        "solver_status": plan.solver_status,
        "allocations": [{"declaration_id": a.decl_id, "supplier": a.supplier, "date": a.day.isoformat(), "trucks": a.trucks,
                         "tons": a.tons, "late": a.late} for a in plan.allocations],
        "unassigned": {str(k): v for k, v in plan.unassigned.items()},
    }


def plan_from_json(j: dict) -> Plan:
    allocs = [Allocation(a["declaration_id"], a["supplier"], date.fromisoformat(a["date"]), a["trucks"], a["tons"], a.get("late", False))
              for a in j["allocations"]]
    return Plan(allocs, {int(k): v for k, v in j.get("unassigned", {}).items()}, j.get("solver_status", "MANUAL"))


def confirm(db: Session, plan: Plan, run_id: int) -> list[Delivery]:
    created = []
    slot: dict[date, int] = {}
    decl_ids = {a.decl_id for a in plan.allocations}
    decls = {d.id: d for d in db.scalars(select(HarvestDeclaration).where(HarvestDeclaration.id.in_(decl_ids)))}
    for a in sorted(plan.allocations, key=lambda a: (a.day, -a.tons)):
        k = slot.get(a.day, 0)
        slot[a.day] = k + 1
        at = datetime.combine(a.day, time(6)) + timedelta(minutes=45 * k)
        dlv = Delivery(supplier_id=decls[a.decl_id].supplier_id, declaration_id=a.decl_id, run_id=run_id, planned_at=at,
                       expected_t=a.tons, trucks=a.trucks, status=DeliveryStatus.SCHEDULED)
        db.add(dlv)
        created.append(dlv)
    for d in decls.values():
        d.status = DeclarationStatus.SCHEDULED
    db.flush()
    return created


def supplier_name(s: Supplier) -> str:
    return f"{s.family_name} {s.first_name}".strip()
