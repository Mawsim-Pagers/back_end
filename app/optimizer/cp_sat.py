"""Capacity-constrained delivery-slot allocation with OR-Tools CP-SAT.

x[i,d]  trucks of declaration i on day d (20 t each), only inside its window (+2 "late" days)
u[i]    trucks that cannot be placed in the planning period
Reception: 20*sum_i x[i,d] <= R_d + s_rec[d]
Yard:      b[d] = b[d-1] + intake[d] - p[d],  p[d] <= P_d,  b[d] <= YARD + s_yard[d]
Objective (priority): unassigned > late (quality window broken) > overload > waiting days > yard carry-over.
Every capacity limit is soft, so the solver always answers and the slack becomes a readable conflict.
"""
import math
from datetime import timedelta

from ortools.sat.python import cp_model

from app.config import TRUCK_T, YARD_BUFFER_T
from app.optimizer.types import Allocation, DayCapacity, DeclInput, Plan

W_UNASSIGNED, W_LATE, W_OVER, W_WAIT, W_YARD = 100_000, 20_000, 1_000, 30, 1
LATE_DAYS = 2


def _trucks(t: float) -> int:
    return max(1, math.ceil(t / TRUCK_T))


def solve(decls: list[DeclInput], caps: list[DayCapacity], time_limit_s: float = 5.0) -> Plan:
    days = [c.day for c in caps]
    idx = {d: k for k, d in enumerate(days)}
    m = cp_model.CpModel()
    x: dict[tuple[int, int], cp_model.IntVar] = {}
    late_terms, wait_terms, u = [], [], {}

    for i, dc in enumerate(decls):
        n = _trucks(dc.predicted_t)
        allowed = []
        for off in range(dc.window_days + LATE_DAYS):
            d = dc.start + timedelta(days=off)
            if d in idx:
                v = m.new_int_var(0, n, f"x_{i}_{idx[d]}")
                x[i, idx[d]] = v
                allowed.append(v)
                wait_terms.append(off * v)
                if off >= dc.window_days:
                    late_terms.append(v)
        u[i] = m.new_int_var(0, n, f"u_{i}")
        m.add(sum(allowed) + u[i] == n)

    s_rec, s_yard, yard = [], [], []
    prev = 0
    for k, c in enumerate(caps):
        intake = TRUCK_T * sum(v for (i, kk), v in x.items() if kk == k)
        big = int(TRUCK_T * sum(_trucks(dc.predicted_t) for dc in decls)) + 1
        sr = m.new_int_var(0, big, f"srec_{k}")
        m.add(intake <= int(c.reception_t) + sr)
        p = m.new_int_var(0, int(c.processing_t), f"p_{k}")
        b = m.new_int_var(0, big, f"b_{k}")
        m.add(b == prev + intake - p)
        sy = m.new_int_var(0, big, f"syard_{k}")
        m.add(b <= YARD_BUFFER_T + sy)
        s_rec.append(sr), s_yard.append(sy), yard.append(b)
        prev = b

    m.minimize(
        W_UNASSIGNED * sum(u.values())
        + W_LATE * sum(late_terms)
        + W_OVER * (sum(s_rec) + sum(s_yard))
        + W_WAIT * sum(wait_terms)
        + W_YARD * sum(yard)
    )
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.random_seed = 42
    solver.parameters.num_workers = 8
    status = solver.solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        from app.optimizer.greedy import greedy

        plan = greedy(decls, caps)
        plan.solver_status = "GREEDY_FALLBACK"
        return plan

    allocs, unassigned = [], {}
    for i, dc in enumerate(decls):
        remaining = dc.predicted_t
        cells = sorted(((k, solver.value(v)) for (ii, k), v in x.items() if ii == i), key=lambda t: t[0])
        for k, n in cells:
            if n <= 0:
                continue
            tons = round(min(remaining, n * TRUCK_T), 1)
            remaining -= tons
            off = (days[k] - dc.start).days
            allocs.append(Allocation(dc.id, dc.supplier, days[k], n, tons, late=off >= dc.window_days))
        if solver.value(u[i]) > 0:
            unassigned[dc.id] = round(max(remaining, 0), 1)
    return Plan(allocs, unassigned, "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE")
