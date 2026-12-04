"""Response models for overview, deliveries and reception (describe the existing JSON exactly)."""
from typing import Literal

from pydantic import BaseModel, Field

DeliveryStatusT = Literal["SCHEDULED", "CONFIRMED", "IN_TRANSIT", "EXPECTED", "AT_GATE", "ACCEPTED", "REFUSED"]
ReceptionStatusT = Literal["EXPECTED", "AT_GATE", "ACCEPTED", "REFUSED"]


class ClockOut(BaseModel):
    now: str = Field(description="Demo clock, ISO datetime (Africa/Algiers local time)")
    today: str
    plan_start: str = Field(description="Default scheduler period start (ISO date)")
    plan_end: str


class AlertOut(BaseModel):
    severity: Literal["INFO", "WARNING", "CRITICAL"]
    type: Literal["TRUCK_WAITING", "LOAD_REFUSED", "OVERLOAD", "DOWNTIME", "DEFAULT_RISK"]
    message: str


class DeliveryRow(BaseModel):
    id: int
    supplier_id: int
    supplier: str = Field(description="Display name: family name + first name")
    planned_at: str = Field(description="Planned arrival, ISO datetime")
    expected_t: float = Field(description="Expected tons")
    trucks: int = Field(description="Number of 20 t trucks")
    status: DeliveryStatusT
    reception_status: ReceptionStatusT = Field(description="Simplified status for the reception screen")
    is_unscheduled: bool
    declaration_id: int | None
    run_id: int | None = Field(description="Schedule run that created it, if any")
    actual_t: float | None = Field(description="Weighbridge tons once the truck arrived")


class CapacityUse(BaseModel):
    reception_used_t: float
    reception_capacity_t: float
    reception_pct: float
    processing_used_t: float
    processing_capacity_t: float
    processing_pct: float
    note: str | None = Field(description="Downtime note for the day, e.g. maintenance")


class OverviewOut(BaseModel):
    date: str
    expected_supply_t: float
    received_supply_t: float
    received_pct: float
    confirmed_deliveries: int = Field(description="Accepted deliveries today (the 12 in 12/19)")
    total_deliveries: int
    capacity: CapacityUse
    alerts: list[AlertOut]
    incoming: list[DeliveryRow] = Field(description="Today's deliveries not yet accepted or refused")


class CapacityDay(BaseModel):
    date: str
    reception_t: float
    processing_t: float
    downtime_note: str | None


class CapacityDefaults(BaseModel):
    reception_t: float
    processing_t: float


class CapacitiesOut(BaseModel):
    defaults: CapacityDefaults
    days: list[CapacityDay]


class DeliveryListRow(BaseModel):
    """kind='delivery': a scheduled delivery. kind='declaration': a pending declaration (status PENDING)."""
    kind: Literal["delivery", "declaration"]
    id: int = Field(description="Delivery id, or declaration id when kind='declaration'")
    supplier_id: int
    supplier: str
    planned_at: str
    expected_t: float = Field(description="Expected tons (declared tons for a declaration)")
    status: Literal["SCHEDULED", "CONFIRMED", "IN_TRANSIT", "EXPECTED", "AT_GATE", "ACCEPTED", "REFUSED", "PENDING"]
    predicted_t: float | None = Field(None, description="ML-predicted tons (declarations only)")
    trucks: int | None = None
    reception_status: ReceptionStatusT | None = None
    is_unscheduled: bool | None = None
    declaration_id: int | None = None
    run_id: int | None = None
    actual_t: float | None = None


class InspectionOut(BaseModel):
    step: int = Field(description="1 arrival recorded, 2 quality checked, 3 decided")
    arrival_at: str
    actual_t: float
    good_condition: bool | None
    quality_notes: str | None
    decision: Literal["ACCEPTED", "REFUSED"] | None
    refusal_reason: str | None
    wait_min: int | None = Field(description="Minutes from arrival to decision")


class ReceptionDetail(DeliveryRow):
    inspection: InspectionOut | None
    next_step: int | None = Field(description="Modal step to show next (1, 2, 3); null when decided")


class BasinOut(BaseModel):
    name: str = Field(description="Farm commune, use as supplier.basin")
    wilaya: str
    truck_drive_min: int = Field(description="Truck drive time to the factory in minutes (OSRM car time x1.4)")
