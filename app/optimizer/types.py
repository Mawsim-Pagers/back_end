from dataclasses import dataclass, field
from datetime import date


@dataclass
class DeclInput:
    id: int
    supplier: str
    predicted_t: float
    declared_t: float
    start: date            # earliest day it can arrive (max(readiness, earliest) + drive)
    max_wait_h: int        # quality window after readiness
    reliability: float = 0.5

    @property
    def window_days(self) -> int:
        return max(1, self.max_wait_h // 24)  # 48 h -> readiness day and the day after


@dataclass
class DayCapacity:
    day: date
    reception_t: float
    processing_t: float
    note: str | None = None


@dataclass
class Allocation:
    decl_id: int
    supplier: str
    day: date
    trucks: int
    tons: float
    late: bool = False


@dataclass
class Plan:
    allocations: list[Allocation]
    unassigned: dict[int, float] = field(default_factory=dict)  # decl_id -> tons
    solver_status: str = "OPTIMAL"
