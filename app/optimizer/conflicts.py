"""Turn a plan into per-day bars and readable conflicts with suggested alternatives."""
from datetime import timedelta

from app.config import TRUCK_T
from app.optimizer.types import DayCapacity, DeclInput, Plan


def day_bars(plan: Plan, caps: list[DayCapacity]) -> list[dict]:
    out = []
    for c in caps:
        allocs = [a for a in plan.allocations if a.day == c.day]
        intake = sum(a.tons for a in allocs)
        out.append({
            "date": c.day.isoformat(),
            "reception_capacity_t": c.reception_t,
            "processing_capacity_t": c.processing_t,
            "note": c.note,
            "intake_t": round(intake, 1),
            "reception_load_pct": round(100 * intake / max(c.reception_t, 1), 1),
            "processing_load_pct": round(100 * intake / max(c.processing_t, 1), 1),
            "allocations": [
                {"declaration_id": a.decl_id, "supplier": a.supplier, "trucks": a.trucks, "tons": a.tons, "late": a.late}
                for a in sorted(allocs, key=lambda a: -a.tons)
            ],
        })
    return out


def find_conflicts(plan: Plan, decls: list[DeclInput], caps: list[DayCapacity]) -> list[dict]:
    by_id = {d.id: d for d in decls}
    bars = {b["date"]: b for b in day_bars(plan, caps)}
    room = {c.day: c.reception_t - bars[c.day.isoformat()]["intake_t"] for c in caps}
    conflicts = []
    for c in caps:
        b = bars[c.day.isoformat()]
        for kind, limit in (("RECEPTION_OVERLOAD", c.reception_t), ("PROCESSING_OVERLOAD", c.processing_t)):
            excess = b["intake_t"] - limit
            if excess <= 0 or (kind == "PROCESSING_OVERLOAD" and b["intake_t"] - c.reception_t >= 0):
                continue
            biggest = b["allocations"][0] if b["allocations"] else None
            alts = []
            if biggest:
                dc = by_id[biggest["declaration_id"]]
                for off in (-1, 1, 2):
                    d2 = c.day + timedelta(days=off)
                    in_window = dc.start <= d2 < dc.start + timedelta(days=dc.window_days)
                    if in_window and room.get(d2, 0) >= TRUCK_T:
                        n = int(min(excess, room[d2]) // TRUCK_T) or 1
                        alts.append(f"Move {n} trucks of {biggest['supplier']} to {d2:%d %b}")
                        break
            alts.append(f"Add an extra shift on {c.day:%d %b} (+{round(excess)} t)")
            alts.append("Split the largest loads across two days")
            reason = f" ({c.note})" if c.note else ""
            label = "Reception" if kind == "RECEPTION_OVERLOAD" else "Processing"
            conflicts.append({
                "type": kind, "date": c.day.isoformat(), "declaration_id": biggest["declaration_id"] if biggest else None,
                "message": f"{c.day:%d %b}: {label} over capacity by {round(excess)} t{reason}",
                "alternatives": alts[:3],
            })
    for a in plan.allocations:
        if a.late:
            d = by_id[a.decl_id]
            conflicts.append({
                "type": "QUALITY_WINDOW", "date": a.day.isoformat(), "declaration_id": a.decl_id,
                "message": f"{a.supplier}: {a.tons:.0f} t arrive after the {d.max_wait_h} h quality window",
                "alternatives": [f"Ask {a.supplier} to delay harvest by {(a.day - d.start).days} day(s)",
                                 f"Add an extra shift on {d.start:%d %b}", "Accept a quality penalty on this load"],
            })
    for decl_id, tons in plan.unassigned.items():
        d = by_id[decl_id]
        conflicts.append({
            "type": "UNASSIGNED", "date": d.start.isoformat(), "declaration_id": decl_id,
            "message": f"{d.supplier}: {tons:.0f} t cannot fit in the planning period",
            "alternatives": ["Extend the planning period", "Raise reception capacity", "Redirect to another factory"],
        })
    return conflicts
