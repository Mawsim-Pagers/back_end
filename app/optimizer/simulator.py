"""Hour-by-hour gate queue simulator. Both FCFS and the optimized plan go through it, so the comparison is fair.

Trucks of a day arrive spread over 06:00-18:00. The gate unloads at reception_t/24 t per hour,
but only while the yard (received, not yet processed) has room; processing drains the yard at processing_t/24.
"""
from collections import deque
from datetime import datetime, time, timedelta

from app.config import LOSS_AT_50H, PRICE_DA_PER_KG, TRUCK_T, YARD_BUFFER_T
from app.optimizer.types import DayCapacity, DeclInput, Plan

ARRIVAL_START_H, ARRIVAL_END_H = 6, 18


def simulate(plan: Plan, decls: list[DeclInput], caps: list[DayCapacity]) -> dict:
    cap = {c.day: c for c in caps}
    start_by_id = {d.id: d for d in decls}
    arrivals = []  # (arrival datetime, tons, decl_id, hours since readiness at arrival)
    per_day_load: dict = {}
    for a in plan.allocations:
        per_day_load[a.day] = per_day_load.get(a.day, 0) + a.tons
        n = max(a.trucks, 1)
        span = ARRIVAL_END_H - ARRIVAL_START_H
        for t in range(n):
            at = datetime.combine(a.day, time(ARRIVAL_START_H)) + timedelta(hours=span * (t + 0.5) / n)
            tons = a.tons / n
            since_ready = (at - datetime.combine(start_by_id[a.decl_id].start, time(ARRIVAL_START_H))).total_seconds() / 3600
            arrivals.append((at, tons, a.decl_id, since_ready))
    arrivals.sort()
    if not arrivals:
        return _empty()

    clock = datetime.combine(caps[0].day, time(0))
    horizon = datetime.combine(caps[-1].day, time(0)) + timedelta(days=10)
    queue: deque = deque()
    yard, ai = 0.0, 0
    waits, losses, over_window = [], 0.0, 0
    while clock < horizon and (ai < len(arrivals) or queue):
        while ai < len(arrivals) and arrivals[ai][0] <= clock:
            queue.append([*arrivals[ai], arrivals[ai][1]])  # last item = tons left to unload
            ai += 1
        c = cap.get(clock.date()) or caps[-1]
        yard = max(0.0, yard - c.processing_t / 24)
        budget = min(c.reception_t / 24, max(0.0, YARD_BUFFER_T + c.processing_t / 24 - yard))
        while queue and budget > 0:
            truck = queue[0]
            take = min(budget, truck[4])
            truck[4] -= take
            budget -= take
            yard += take
            if truck[4] <= 1e-6:
                queue.popleft()
                wait_h = (clock + timedelta(hours=1) - truck[0]).total_seconds() / 3600
                waits.append(wait_h)
                losses += truck[1] * min(LOSS_AT_50H, LOSS_AT_50H * wait_h / 50)
                window = start_by_id[truck[2]].max_wait_h
                if truck[3] + wait_h > window:
                    over_window += 1
        clock += timedelta(hours=1)

    overload = sum(max(0.0, t - cap[d].reception_t) for d, t in per_day_load.items() if d in cap)
    trucks = len(waits)
    total_t = sum(a[1] for a in arrivals)
    util = {
        d.isoformat(): {
            "intake_t": round(per_day_load.get(d, 0), 1),
            "reception_pct": round(100 * per_day_load.get(d, 0) / max(cap[d].reception_t, 1), 1),
            "processing_pct": round(100 * min(per_day_load.get(d, 0), cap[d].processing_t) / max(cap[d].processing_t, 1), 1),
        }
        for d in cap
    }
    return {
        "trucks": trucks,
        "tons": round(total_t, 1),
        "avg_wait_h": round(sum(waits) / trucks, 1) if trucks else 0,
        "max_wait_h": round(max(waits), 1) if waits else 0,
        "truck_hours_waiting": round(sum(waits), 0),
        "trucks_waiting_over_24h": sum(1 for w in waits if w > 24),
        "deliveries_past_quality_window": over_window,
        "reception_overload_t": round(overload, 1),
        "estimated_loss_t": round(losses, 1),
        "estimated_loss_da": round(losses * 1000 * PRICE_DA_PER_KG),
        "utilization_by_day": util,
    }


def _empty() -> dict:
    return {k: 0 for k in ("trucks", "tons", "avg_wait_h", "max_wait_h", "truck_hours_waiting", "trucks_waiting_over_24h",
                           "deliveries_past_quality_window", "reception_overload_t", "estimated_loss_t", "estimated_loss_da")} | {"utilization_by_day": {}}
