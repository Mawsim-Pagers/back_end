"""Forecast screen, analytics, ML info and demo reset."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import DEMO_TODAY, PLAN_END, PLAN_START
from app.core.security import ANY_ROLE, MANAGERS
from app.db import get_db
from app.ml.predict import metrics as model_metrics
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
