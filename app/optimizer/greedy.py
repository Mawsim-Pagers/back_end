"""Fallback and baseline schedulers."""
import math
from datetime import timedelta

from app.config import TRUCK_T
from app.optimizer.types import Allocation, DayCapacity, DeclInput, Plan


def fcfs(decls: list[DeclInput], caps: list[DayCapacity]) -> Plan:
    """What happens today: every farmer brings the whole harvest the day it is ready."""
    days = {c.day for c in caps}
    allocs = []
    for dc in decls:
        d = dc.start if dc.start in days else min(days)
        allocs.append(Allocation(dc.id, dc.supplier, d, max(1, math.ceil(dc.predicted_t / TRUCK_T)), dc.predicted_t))
    return Plan(allocs, {}, "FCFS")


def greedy(decls: list[DeclInput], caps: list[DayCapacity]) -> Plan:
    """Earliest-deadline-first fill of reception capacity, used if CP-SAT fails."""
    room = {c.day: c.reception_t for c in caps}
    allocs, unassigned = [], {}
    for dc in sorted(decls, key=lambda d: (d.start + timedelta(hours=d.max_wait_h), -d.predicted_t)):
        remaining = dc.predicted_t
        for off in range(dc.window_days + 2):
            d = dc.start + timedelta(days=off)
            if d not in room or remaining <= 0:
                continue
            n = min(math.ceil(remaining / TRUCK_T), int(room[d] // TRUCK_T))
            if n <= 0:
                continue
            tons = min(remaining, n * TRUCK_T)
            room[d] -= n * TRUCK_T
            remaining -= tons
            allocs.append(Allocation(dc.id, dc.supplier, d, n, round(tons, 1), late=off >= dc.window_days))
        if remaining > 0:
            unassigned[dc.id] = round(remaining, 1)
    return Plan(allocs, unassigned, "GREEDY")
