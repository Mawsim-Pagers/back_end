from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth
class LoginIn(BaseModel):
    username: str = Field(examples=["amina"])
    password: str = Field(examples=["harvest123"])


class UserOut(ORM):
    id: int
    username: str
    full_name: str
    role: Literal["DIRECTOR", "SUPPLY_MANAGER", "RECEPTION"]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- suppliers
class SupplierIn(BaseModel):
    family_name: str = Field(min_length=1, examples=["Bensaid"])
    first_name: str = Field("", examples=["Rachid"])
    phone: str | None = None
    basin: str = Field(examples=["Besbes, El Tarf"], description="Farm commune, see GET /basins")
    land_size_ha: float = Field(gt=0, examples=[18])
    contract_signed: bool = False
    expected_season_t: float = Field(0, ge=0, examples=[420])
    history_ratio: float | None = Field(None, ge=0, le=1.5, description="Past delivered / declared; null = no history")
    history_seasons: int = Field(0, ge=0)


class SupplierPatch(BaseModel):
    family_name: str | None = None
    first_name: str | None = None
    phone: str | None = None
    basin: str | None = None
    land_size_ha: float | None = Field(None, gt=0)
    contract_signed: bool | None = None
    expected_season_t: float | None = Field(None, ge=0)
    history_ratio: float | None = Field(None, ge=0, le=1.5)
    history_seasons: int | None = Field(None, ge=0)


class SupplierOut(ORM):
    id: int
    family_name: str
    first_name: str
    phone: str | None
    basin: str
    land_size_ha: float
    contract_signed: bool
    contract: Literal["Signed", "Pending"]
    expected_season_t: float
    history_ratio: float | None
    reliability: float | None
    truck_drive_min: int


# ---------- declarations ("Add Deliveries" modal)
class DeclarationIn(BaseModel):
    supplier_id: int
    declared_t: float = Field(gt=0, examples=[450])
    earliest_delivery_date: date = Field(examples=["2026-12-13"])
    readiness_date: date | None = Field(None, description="Defaults to earliest_delivery_date")
    max_wait_h: int = Field(48, ge=12, le=72, description="Max acceptable hours from harvest to unloading")
    notes: str | None = None


class DeclarationPatch(BaseModel):
    declared_t: float | None = Field(None, gt=0)
    earliest_delivery_date: date | None = None
    readiness_date: date | None = None
    max_wait_h: int | None = Field(None, ge=12, le=72)
    notes: str | None = None


class PredictionOut(ORM):
    predicted_t: float
    p10_t: float
    p90_t: float
    reliability: float
    drivers: list[str]
    model_version: str


class DeclarationOut(ORM):
    id: int
    supplier_id: int
    supplier: str
    declared_t: float
    readiness_date: date
    earliest_delivery_date: date
    max_wait_h: int
    status: str
    notes: str | None
    prediction: PredictionOut | None


# ---------- deliveries
class DeliveryPatch(BaseModel):
    planned_at: datetime | None = None
    expected_t: float | None = Field(None, gt=0)
    trucks: int | None = Field(None, ge=1)
    status: Literal["SCHEDULED", "CONFIRMED", "IN_TRANSIT", "EXPECTED"] | None = None


class UnscheduledIn(BaseModel):
    supplier_id: int
    expected_t: float = Field(gt=0)
    arrival_at: datetime | None = Field(None, description="Defaults to now")


# ---------- reception (3-step modal)
class ArrivalIn(BaseModel):
    actual_t: float = Field(gt=0, examples=[34.5], description="Weighbridge net tons")
    arrival_at: datetime = Field(examples=["2026-12-03T10:22:00"])


class QualityIn(BaseModel):
    good_condition: bool
    notes: str | None = None


class DecisionIn(BaseModel):
    decision: Literal["ACCEPTED", "REFUSED"]
    reason: str | None = Field(None, examples=["a very high percentage of bad quality goods"])


# ---------- capacity
class CapacityPatch(BaseModel):
    reception_t: float | None = Field(None, ge=0)
    processing_t: float | None = Field(None, ge=0)
    downtime_note: str | None = Field(None, examples=["Line 2 maintenance"])


# ---------- scheduler
class RunIn(BaseModel):
    start: date = Field(examples=["2026-12-12"])
    end: date = Field(examples=["2026-12-19"])


class MoveIn(BaseModel):
    declaration_id: int
    from_date: date
    to_date: date
    trucks: int | None = Field(None, ge=1, description="Trucks to move; all if omitted")
