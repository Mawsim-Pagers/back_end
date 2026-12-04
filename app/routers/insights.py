"""Forecast screen, analytics, ML info and demo reset."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import DEMO_TODAY, PLAN_END, PLAN_START
from app.core.security import ANY_ROLE, MANAGERS
from app.db import get_db
from app.ml.predict import metrics as model_metrics
from app.ml.predict import predict_wait_time
from app.models import DeclarationStatus, Delivery, DeliveryStatus, HarvestDeclaration, ScheduleRun, Supplier
from app.schemas_plan import DemoResetOut, ForecastOut, ModelMetricsOut, PerformanceOut, ScheduleComparisonOut
from app.services import capacity, geo, weather

router = APIRouter(tags=["insights"])


@router.get("/forecast", response_model=ForecastOut, dependencies=[Depends(ANY_ROLE)])
def get_forecast(site: str = "Guelma", start: date | None = None, db: Session = Depends(get_db)):
    """site: one of GET /forecast/sites (wilaya). Pending tons for that wilaya feed the AI overview text."""
    pending = sum(d.declared_t for d in db.scalars(select(HarvestDeclaration).options(selectinload(HarvestDeclaration.supplier))
                                                    .where(HarvestDeclaration.status == DeclarationStatus.PENDING))
                  if geo.weather_site(d.supplier.basin) == site)
    try:
        return weather.forecast(site, start or DEMO_TODAY + timedelta(days=1), pending)
    except KeyError:
        raise HTTPException(404, f"Unknown site. Use one of {weather.sites()}")


@router.get("/forecast/sites", response_model=list[str], dependencies=[Depends(ANY_ROLE)])
def forecast_sites():
    return weather.sites()


@router.get("/ml/model", response_model=ModelMetricsOut, dependencies=[Depends(ANY_ROLE)], summary="Model card: synthetic validation metrics")
def model_card():
    return model_metrics()


_TONNES_PER_TRUCK = 26.0


@router.get("/ml/gate-wait", dependencies=[Depends(ANY_ROLE)], summary="AI gate-queue model: predicted truck wait per day")
def gate_wait(from_: date | None = Query(None, alias="from"), to: date | None = None, db: Session = Depends(get_db)):
    """Runs the Gate Queue & Wait-Time model (predict_wait_time) for each day in [from, to].
    Load = planned deliveries + pending declarations whose earliest delivery date is that day.
    Past days also carry the average wait measured by reception (inspection.wait_min)."""
    start, end = from_ or DEMO_TODAY - timedelta(days=3), to or DEMO_TODAY + timedelta(days=7)
    if end < start:
        raise HTTPException(422, "'to' must be on or after 'from'")
    if (end - start).days > 60:
        raise HTTPException(422, "Range limited to 60 days")

    # Look one day back so the first day can inherit carryover from the day before.
    load_start = start - timedelta(days=1)
    deliveries = list(db.scalars(select(Delivery).options(selectinload(Delivery.inspection))
                                 .where(Delivery.planned_at >= datetime.combine(load_start, time(0)),
                                        Delivery.planned_at < datetime.combine(end + timedelta(days=1), time(0)))))
    pending = list(db.scalars(select(HarvestDeclaration)
                              .where(HarvestDeclaration.status == DeclarationStatus.PENDING,
                                     HarvestDeclaration.earliest_delivery_date >= load_start,
                                     HarvestDeclaration.earliest_delivery_date <= end)))

    by_day: dict[date, list[Delivery]] = {}
    for d in deliveries:
        by_day.setdefault(d.planned_at.date(), []).append(d)
    pending_by_day: dict[date, float] = {}
    for p in pending:
        pending_by_day[p.earliest_delivery_date] = pending_by_day.get(p.earliest_delivery_date, 0.0) + p.declared_t

    out, carryover = [], 0.0
    day = load_start
    while day <= end:
        cap = capacity.get_day(db, day)
        rows = by_day.get(day, [])
        scheduled_t = sum(r.expected_t for r in rows if not r.is_unscheduled)
        pending_t = pending_by_day.get(day, 0.0)
        unscheduled = sum(r.trucks for r in rows if r.is_unscheduled)
        trucks = sum(r.trucks for r in rows) + round(pending_t / _TONNES_PER_TRUCK)
        load_t = scheduled_t + pending_t
        morning_t = sum(r.expected_t for r in rows if r.planned_at.hour < 10)
        peak_share = morning_t / scheduled_t if scheduled_t else 0.55

        waits = [r.inspection.wait_min for r in rows if r.inspection and r.inspection.wait_min is not None]

        if day >= start:
            if load_t <= 0 and unscheduled == 0 and carryover <= 0:
                pred = None
            else:
                pred = predict_wait_time(
                    scheduled_tonnes=load_t,
                    reception_capacity_t=cap.reception_t,
                    processing_capacity_t=cap.processing_t,
                    truck_count=max(trucks, 1),
                    carryover_tonnes=carryover,
                    peak_hour_share=peak_share,
                    unscheduled_trucks=unscheduled,
                )
            drivers = list(pred.drivers) if pred else ["No deliveries planned"]
            if pending_t > 0:
                drivers.append(f"{pending_t:.0f} t of pending declarations could arrive this day")
            out.append({
                "date": day.isoformat(),
                "expected_wait_hours": pred.expected_wait_hours if pred else 0.0,
                "congestion_level": pred.congestion_level if pred else "NONE",
                "drivers": drivers,
                "scheduled_tonnes": round(scheduled_t, 1),
                "pending_tonnes": round(pending_t, 1),
                "truck_count": trucks,
                "reception_capacity_t": cap.reception_t,
                "processing_capacity_t": cap.processing_t,
                "actual_wait_hours": round(sum(waits) / len(waits) / 60, 1) if waits and day <= DEMO_TODAY else None,
                "measured_trucks": len(waits) if day <= DEMO_TODAY else 0,
            })
        # Tonnes the processing line could not absorb roll over into the next day's yard.
        carryover = max(0.0, carryover + load_t - cap.processing_t)
        day += timedelta(days=1)
    return out


@router.get("/analytics/performance", response_model=PerformanceOut, dependencies=[Depends(MANAGERS)])
def performance(from_: date | None = Query(None, alias="from"), to: date | None = None, db: Session = Depends(get_db)):
    start, end = from_ or DEMO_TODAY - timedelta(days=7), to or DEMO_TODAY
    rows = list(db.scalars(select(Delivery).options(selectinload(Delivery.supplier), selectinload(Delivery.inspection))
                           .where(Delivery.planned_at >= datetime.combine(start, time(0)),
                                  Delivery.planned_at < datetime.combine(end + timedelta(days=1), time(0)))))
    done = [r for r in rows if r.inspection and r.inspection.decision]
    by_day: dict[str, dict] = {}
    for r in rows:
        k = r.planned_at.date().isoformat()
        b = by_day.setdefault(k, {"date": k, "expected_t": 0.0, "accepted_t": 0.0, "refused_t": 0.0})
        b["expected_t"] += r.expected_t
        if r.status == DeliveryStatus.ACCEPTED and r.inspection:
            b["accepted_t"] += r.inspection.actual_t
        if r.status == DeliveryStatus.REFUSED and r.inspection:
            b["refused_t"] += r.inspection.actual_t
    for b in by_day.values():
        cap = capacity.get_day(db, date.fromisoformat(b["date"]))
        b["reception_utilization_pct"] = round(100 * (b["accepted_t"] + b["refused_t"]) / max(cap.reception_t, 1), 1)
    waits = [r.inspection.wait_min for r in done if r.inspection.wait_min is not None]
    sups = db.scalars(select(Supplier).where(Supplier.reliability.is_not(None)).order_by(Supplier.reliability))
    return {
        "from": start.isoformat(), "to": end.isoformat(),
        "expected_t": round(sum(r.expected_t for r in rows), 1),
        "accepted_t": round(sum(r.inspection.actual_t for r in done if r.status == DeliveryStatus.ACCEPTED), 1),
        "refused_t": round(sum(r.inspection.actual_t for r in done if r.status == DeliveryStatus.REFUSED), 1),
        "deliveries": len(rows), "inspected": len(done),
        "avg_gate_wait_min": round(sum(waits) / len(waits)) if waits else None,
        "by_day": sorted(by_day.values(), key=lambda b: b["date"]),
        "least_reliable_suppliers": [{"id": s.id, "supplier": f"{s.family_name} {s.first_name}".strip(), "reliability": s.reliability,
                                      "history_ratio": s.history_ratio} for s in list(sups)[:5]],
    }


@router.get("/analytics/schedule-comparison", response_model=ScheduleComparisonOut, dependencies=[Depends(MANAGERS)], summary="FCFS vs optimized for a run (latest if omitted)")
def schedule_comparison(run_id: int | None = None, db: Session = Depends(get_db)):
    run = db.get(ScheduleRun, run_id) if run_id else db.scalars(select(ScheduleRun).order_by(ScheduleRun.id.desc())).first()
    if run is None:
        raise HTTPException(404, "No schedule run yet: POST /scheduler/runs first")
    from app.routers.scheduler import _gain
    return {"run_id": run.id, "fcfs": run.fcfs_metrics, "optimized": run.opt_metrics, "gain": _gain(run.fcfs_metrics, run.opt_metrics),
            "assumptions": ["Same ML-predicted tonnage in both scenarios", "FCFS: each farmer delivers everything on readiness day",
                            "Gate unloads at reception capacity/24 per hour; yard buffer then processing",
                            "Loss = weight/quality loss growing to 30% at 50 h wait (El Tarf 2020)", "Price 12.5 DA/kg"]}


@router.post("/demo/reset", response_model=DemoResetOut, dependencies=[Depends(MANAGERS)], summary="Restore the seeded demo data")
def demo_reset():
    from app.seed import seed
    seed(train_model=False)
    return {"status": "reset", "today": DEMO_TODAY.isoformat(), "plan": [PLAN_START.isoformat(), PLAN_END.isoformat()]}
