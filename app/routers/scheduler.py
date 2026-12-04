from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import PLAN_END, PLAN_START
from app.core.security import MANAGERS
from app.db import get_db
from app.models import RunStatus, ScheduleRun, User
from app.optimizer.cp_sat import solve
from app.optimizer.types import Allocation
from app.schemas import MoveIn, RunIn
from app.schemas_plan import ConfirmRunOut, ScheduleRunOut, SchedulerContextOut
from app.services import capacity, scheduling

router = APIRouter(prefix="/scheduler", tags=["scheduler"])


@router.get("/context", response_model=SchedulerContextOut, dependencies=[Depends(MANAGERS)])
def context(start: date = PLAN_START, end: date = PLAN_END, db: Session = Depends(get_db)):
    decls = scheduling.pending_declarations(db, start, end)
    inputs = scheduling.to_inputs(db, decls, start)
    db.commit()
    caps = capacity.get_range(db, start, end)
    return {
        "start": start.isoformat(), "end": end.isoformat(),
        "pending_declarations": len(decls),
        "unscheduled_declared_t": round(sum(d.declared_t for d in inputs), 1),
        "unscheduled_predicted_t": round(sum(d.predicted_t for d in inputs), 1),
        "factory_capacity": {"reception_t_per_day": caps[0].reception_t if caps else None,
                             "processing_t_per_day": caps[0].processing_t if caps else None},
        "days": [{"date": c.day.isoformat(), "reception_t": c.reception_t, "processing_t": c.processing_t, "note": c.note} for c in caps],
    }


def _run_out(run: ScheduleRun) -> dict:
    p = run.proposal
    return {
        "run_id": run.id, "status": run.status, "solver_status": run.solver_status,
        "period": {"start": run.period_start.isoformat(), "end": run.period_end.isoformat()},
        "days": p["days"], "conflicts": run.conflicts, "unassigned": p["plan"]["unassigned"],
        "comparison": {"fcfs": run.fcfs_metrics, "optimized": run.opt_metrics, "gain": _gain(run.fcfs_metrics, run.opt_metrics)},
        "fcfs_days": p.get("fcfs_days", []),
    }


def _gain(f: dict, o: dict) -> dict:
    def pct(k):
        return round(100 * (f[k] - o[k]) / f[k], 1) if f.get(k) else 0.0
    return {"wait_hours_saved": round(f.get("truck_hours_waiting", 0) - o.get("truck_hours_waiting", 0)),
            "wait_reduction_pct": pct("truck_hours_waiting"), "loss_avoided_t": round(f.get("estimated_loss_t", 0) - o.get("estimated_loss_t", 0), 1),
            "loss_avoided_da": f.get("estimated_loss_da", 0) - o.get("estimated_loss_da", 0),
            "overload_removed_t": round(f.get("reception_overload_t", 0) - o.get("reception_overload_t", 0), 1)}


def _evaluate_store(db: Session, run: ScheduleRun, plan, inputs, caps):
    ev = scheduling.evaluate(plan, inputs, caps)
    run.proposal = {"plan": scheduling.plan_to_json(plan), "days": ev["days"], "fcfs_days": ev["fcfs_days"],
                    "inputs": [{"id": d.id, "supplier": d.supplier, "predicted_t": d.predicted_t, "declared_t": d.declared_t,
                                "start": d.start.isoformat(), "max_wait_h": d.max_wait_h, "reliability": d.reliability} for d in inputs]}
    run.conflicts, run.fcfs_metrics, run.opt_metrics, run.solver_status = ev["conflicts"], ev["fcfs"], ev["optimized"], plan.solver_status


@router.post("/runs", response_model=ScheduleRunOut, summary="Run the optimizer (and the FCFS baseline) on pending declarations")
def create_run(body: RunIn, db: Session = Depends(get_db), user: User = Depends(MANAGERS)):
    if body.end < body.start or (body.end - body.start).days > 31:
        raise HTTPException(422, "Planning period must be 1 to 31 days")
    decls = scheduling.pending_declarations(db, body.start, body.end)
    if not decls:
        raise HTTPException(409, "No pending declarations in this period")
    inputs = scheduling.to_inputs(db, decls, body.start)
    caps = scheduling.capacities_after_reservations(db, body.start, body.end)
    plan = solve(inputs, caps)
    run = ScheduleRun(period_start=body.start, period_end=body.end, solver_status=plan.solver_status, proposal={}, created_by=user.id)
    _evaluate_store(db, run, plan, inputs, caps)
    db.add(run)
    db.commit()
    return _run_out(run)


@router.get("/runs/{rid}", response_model=ScheduleRunOut, dependencies=[Depends(MANAGERS)])
def get_run(rid: int, db: Session = Depends(get_db)):
    return _run_out(db.get(ScheduleRun, rid) or _404())


@router.patch("/runs/{rid}", response_model=ScheduleRunOut, dependencies=[Depends(MANAGERS)], summary="Modify: move trucks of one declaration to another day")
def modify_run(rid: int, body: MoveIn, db: Session = Depends(get_db)):
    run = db.get(ScheduleRun, rid) or _404()
    if run.status != RunStatus.DRAFT:
        raise HTTPException(409, "Run already confirmed")
    if not (run.period_start <= body.to_date <= run.period_end):
        raise HTTPException(422, "Target day outside the planning period")
    plan = scheduling.plan_from_json(run.proposal["plan"])
    src = next((a for a in plan.allocations if a.decl_id == body.declaration_id and a.day == body.from_date), None)
    if src is None:
        raise HTTPException(404, "No allocation for this declaration on from_date")
    n = min(body.trucks or src.trucks, src.trucks)
    tons = src.tons if n == src.trucks else round(src.tons * n / src.trucks, 1)
    src.trucks -= n
    src.tons = round(src.tons - tons, 1)
    dst = next((a for a in plan.allocations if a.decl_id == body.declaration_id and a.day == body.to_date), None)
    if dst:
        dst.trucks += n
        dst.tons = round(dst.tons + tons, 1)
    else:
        plan.allocations.append(Allocation(src.decl_id, src.supplier, body.to_date, n, tons))
    plan.allocations = [a for a in plan.allocations if a.trucks > 0]
    inputs = [scheduling.DeclInput(i["id"], i["supplier"], i["predicted_t"], i["declared_t"], date.fromisoformat(i["start"]),
                                   i["max_wait_h"], i["reliability"]) for i in run.proposal["inputs"]]
    by_id = {d.id: d for d in inputs}
    for a in plan.allocations:
        a.late = (a.day - by_id[a.decl_id].start).days >= by_id[a.decl_id].window_days or a.day < by_id[a.decl_id].start
    plan.solver_status = "MANUAL_EDIT"
    caps = scheduling.capacities_after_reservations(db, run.period_start, run.period_end)
    _evaluate_store(db, run, plan, inputs, caps)
    db.commit()
    return _run_out(run)


@router.post("/runs/{rid}/confirm", response_model=ConfirmRunOut, dependencies=[Depends(MANAGERS)], summary="Confirm: create the scheduled deliveries")
def confirm_run(rid: int, db: Session = Depends(get_db)):
    run = db.get(ScheduleRun, rid) or _404()
    if run.status != RunStatus.DRAFT:
        raise HTTPException(409, "Run already confirmed")
    created = scheduling.confirm(db, scheduling.plan_from_json(run.proposal["plan"]), run.id)
    run.status = RunStatus.CONFIRMED
    db.commit()
    return {"run_id": run.id, "status": run.status, "deliveries_created": len(created)}


def _404():
    raise HTTPException(404, "Schedule run not found")
