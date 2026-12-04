"""Response models for scheduler, forecast, and analytics endpoints."""
from typing import Literal

from pydantic import BaseModel, Field


# ---------- scheduler
class PeriodOut(BaseModel):
    start: str = Field(description="Period start date (ISO 8601)")
    end: str = Field(description="Period end date (ISO 8601)")


class FactoryCapacityOut(BaseModel):
    reception_t_per_day: float | None = Field(description="Daily reception capacity in tons")
    processing_t_per_day: float | None = Field(description="Daily processing capacity in tons")


class ContextDayOut(BaseModel):
    date: str = Field(description="Capacity date (ISO 8601)")
    reception_t: float = Field(description="Reception capacity in tons")
    processing_t: float = Field(description="Processing capacity in tons")
    note: str | None


class SchedulerContextOut(BaseModel):
    start: str = Field(description="Planning start date (ISO 8601)")
    end: str = Field(description="Planning end date (ISO 8601)")
    pending_declarations: int
    unscheduled_declared_t: float = Field(description="Unscheduled declared supply in tons")
    unscheduled_predicted_t: float = Field(description="Unscheduled predicted supply in tons")
    factory_capacity: FactoryCapacityOut
    days: list[ContextDayOut]


class AllocationOut(BaseModel):
    declaration_id: int
    supplier: str
    trucks: int
    tons: float = Field(description="Allocated supply in tons")
    late: bool


class DayBarOut(BaseModel):
    date: str = Field(description="Schedule date (ISO 8601)")
    reception_capacity_t: float = Field(description="Reception capacity in tons")
    processing_capacity_t: float = Field(description="Processing capacity in tons")
    note: str | None
    intake_t: float = Field(description="Scheduled intake in tons")
    reception_load_pct: float = Field(description="Reception capacity used (percent)")
    processing_load_pct: float = Field(description="Processing capacity used (percent)")
    allocations: list[AllocationOut]


class ConflictOut(BaseModel):
    type: Literal["RECEPTION_OVERLOAD", "PROCESSING_OVERLOAD", "QUALITY_WINDOW", "UNASSIGNED"]
    date: str = Field(description="Conflict date (ISO 8601)")
    declaration_id: int | None
    message: str
    alternatives: list[str]


class DayUtilization(BaseModel):
    intake_t: float = Field(description="Scheduled intake in tons")
    reception_pct: float = Field(description="Reception capacity used (percent)")
    processing_pct: float = Field(description="Processing capacity used (percent)")


class SimulationMetricsOut(BaseModel):
    trucks: int
    tons: float = Field(description="Simulated supply in tons")
    avg_wait_h: float = Field(description="Average truck wait in hours")
    max_wait_h: float = Field(description="Maximum truck wait in hours")
    truck_hours_waiting: float = Field(description="Total truck-hours spent waiting")
    trucks_waiting_over_24h: int
    deliveries_past_quality_window: int
    reception_overload_t: float = Field(description="Reception overload in tons")
    estimated_loss_t: float = Field(description="Estimated produce loss in tons")
    estimated_loss_da: float = Field(description="Estimated produce loss in Algerian dinars")
    utilization_by_day: dict[str, DayUtilization] = Field(description="Utilization keyed by ISO date")


class GainOut(BaseModel):
    wait_hours_saved: int = Field(description="Truck-hours saved versus FCFS")
    wait_reduction_pct: float = Field(description="Waiting-time reduction versus FCFS (percent)")
    loss_avoided_t: float = Field(description="Produce loss avoided in tons")
    loss_avoided_da: float = Field(description="Produce loss avoided in Algerian dinars")
    overload_removed_t: float = Field(description="Reception overload removed in tons")


class RunComparisonOut(BaseModel):
    fcfs: SimulationMetricsOut
    optimized: SimulationMetricsOut
    gain: GainOut


class ScheduleRunOut(BaseModel):
    run_id: int
    status: Literal["DRAFT", "CONFIRMED"]
    solver_status: str
    period: PeriodOut
    days: list[DayBarOut]
    conflicts: list[ConflictOut]
    unassigned: dict[str, float] = Field(description="Unassigned tons keyed by declaration ID")
    comparison: RunComparisonOut
    fcfs_days: list[DayBarOut]


class ConfirmRunOut(BaseModel):
    run_id: int
    status: Literal["DRAFT", "CONFIRMED"]
    deliveries_created: int


# ---------- forecast and model card
class ForecastTodayOut(BaseModel):
    condition: str
    favorable_harvest_window: bool
    summary: str
    t_max: float = Field(description="Maximum temperature in degrees Celsius")
    t_min: float = Field(description="Minimum temperature in degrees Celsius")
    humidity_pct: float = Field(description="Mean relative humidity (percent)")
    rain_mm: float = Field(description="Precipitation in millimeters")


class ForecastHourOut(BaseModel):
    hour: int = Field(description="Hour of day (0-23)")
    label: str
    temp_c: float = Field(description="Temperature in degrees Celsius")


class ForecastOutlookOut(BaseModel):
    date: str = Field(description="Forecast date (ISO 8601)")
    weekday: str
    condition: str
    favorable: bool
    t_max: float = Field(description="Maximum temperature in degrees Celsius")
    t_min: float = Field(description="Minimum temperature in degrees Celsius")
    rain_mm: float = Field(description="Precipitation in millimeters")


class ForecastOut(BaseModel):
    site: str
    date: str = Field(description="Forecast date (ISO 8601)")
    source: str
    today: ForecastTodayOut
    hourly: list[ForecastHourOut]
    outlook: list[ForecastOutlookOut]
    ai_overview: str


class ModelMetricsOut(BaseModel):
    model_version: str
    status: str | None = None
    data: str | None = None
    rows_train: int | None = None
    rows_test: int | None = None
    mae_t_model: float | None = Field(None, description="Model mean absolute error in tons")
    mae_t_trust_declaration: float | None = Field(None, description="Declaration baseline mean absolute error in tons")
    reliability_auc: float | None = None
    reliability_brier: float | None = None
    mae_reduction_pct: float | None = Field(None, description="Mean absolute error reduction (percent)")


# ---------- analytics and demo
class PerformanceDayOut(BaseModel):
    date: str = Field(description="Delivery date (ISO 8601)")
    expected_t: float = Field(description="Expected supply in tons")
    accepted_t: float = Field(description="Accepted supply in tons")
    refused_t: float = Field(description="Refused supply in tons")
    reception_utilization_pct: float = Field(description="Reception capacity used (percent)")


class SupplierReliabilityOut(BaseModel):
    id: int
    supplier: str
    reliability: float
    history_ratio: float | None


class PerformanceOut(BaseModel):
    from_: str = Field(alias="from", description="Range start date (ISO 8601)")
    to: str = Field(description="Range end date (ISO 8601)")
    expected_t: float = Field(description="Expected supply in tons")
    accepted_t: float = Field(description="Accepted supply in tons")
    refused_t: float = Field(description="Refused supply in tons")
    deliveries: int
    inspected: int
    avg_gate_wait_min: int | None = Field(description="Average gate wait in minutes")
    by_day: list[PerformanceDayOut]
    least_reliable_suppliers: list[SupplierReliabilityOut]


class ScheduleComparisonOut(BaseModel):
    run_id: int
    fcfs: SimulationMetricsOut
    optimized: SimulationMetricsOut
    gain: GainOut
    assumptions: list[str]


class DemoResetOut(BaseModel):
    status: str
    today: str = Field(description="Demo current date (ISO 8601)")
    plan: list[str] = Field(description="Planning start and end dates (ISO 8601)")
