from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Role(StrEnum):
    DIRECTOR = "DIRECTOR"
    SUPPLY_MANAGER = "SUPPLY_MANAGER"
    RECEPTION = "RECEPTION"


class DeclarationStatus(StrEnum):
    PENDING = "PENDING"
    SCHEDULED = "SCHEDULED"


class DeliveryStatus(StrEnum):
    SCHEDULED = "SCHEDULED"
    CONFIRMED = "CONFIRMED"
    IN_TRANSIT = "IN_TRANSIT"
    EXPECTED = "EXPECTED"
    AT_GATE = "AT_GATE"
    ACCEPTED = "ACCEPTED"
    REFUSED = "REFUSED"


class RunStatus(StrEnum):
    DRAFT = "DRAFT"
    CONFIRMED = "CONFIRMED"


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(128))
    full_name: Mapped[str] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(32))


class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    family_name: Mapped[str] = mapped_column(String(128))
    first_name: Mapped[str] = mapped_column(String(128), default="")
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    basin: Mapped[str] = mapped_column(String(128))  # farm commune, e.g. "Besbes, El Tarf"
    land_size_ha: Mapped[float] = mapped_column(Float)
    contract_signed: Mapped[bool] = mapped_column(Boolean, default=False)
    expected_season_t: Mapped[float] = mapped_column(Float, default=0)
    history_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)  # past delivered / declared
    history_seasons: Mapped[int] = mapped_column(Integer, default=0)
    reliability: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    declarations: Mapped[list["HarvestDeclaration"]] = relationship(back_populates="supplier", cascade="all, delete-orphan")
    deliveries: Mapped[list["Delivery"]] = relationship(back_populates="supplier", cascade="all, delete-orphan")


class HarvestDeclaration(Base):
    __tablename__ = "harvest_declarations"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"))
    declared_t: Mapped[float] = mapped_column(Float)
    readiness_date: Mapped[date] = mapped_column(Date)
    earliest_delivery_date: Mapped[date] = mapped_column(Date)
    max_wait_h: Mapped[int] = mapped_column(Integer, default=48)
    status: Mapped[str] = mapped_column(String(16), default=DeclarationStatus.PENDING)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    supplier: Mapped[Supplier] = relationship(back_populates="declarations")
    prediction: Mapped["Prediction | None"] = relationship(back_populates="declaration", cascade="all, delete-orphan", uselist=False)


class Prediction(Base):
    __tablename__ = "predictions"
    id: Mapped[int] = mapped_column(primary_key=True)
    declaration_id: Mapped[int] = mapped_column(ForeignKey("harvest_declarations.id", ondelete="CASCADE"), unique=True)
    predicted_t: Mapped[float] = mapped_column(Float)
    p10_t: Mapped[float] = mapped_column(Float)
    p90_t: Mapped[float] = mapped_column(Float)
    reliability: Mapped[float] = mapped_column(Float)
    drivers: Mapped[list] = mapped_column(JSON, default=list)
    model_version: Mapped[str] = mapped_column(String(32))

    declaration: Mapped[HarvestDeclaration] = relationship(back_populates="prediction")


class FactoryCapacity(Base):
    __tablename__ = "factory_capacity"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, unique=True)
    reception_t: Mapped[float] = mapped_column(Float)
    processing_t: Mapped[float] = mapped_column(Float)
    downtime_note: Mapped[str | None] = mapped_column(String(256), nullable=True)


class ScheduleRun(Base):
    __tablename__ = "schedule_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    period_start: Mapped[date] = mapped_column(Date)
    period_end: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default=RunStatus.DRAFT)
    solver_status: Mapped[str] = mapped_column(String(32))
    proposal: Mapped[dict] = mapped_column(JSON)
    conflicts: Mapped[list] = mapped_column(JSON, default=list)
    fcfs_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    opt_metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Delivery(Base):
    __tablename__ = "deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="CASCADE"))
    declaration_id: Mapped[int | None] = mapped_column(ForeignKey("harvest_declarations.id", ondelete="SET NULL"), nullable=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("schedule_runs.id", ondelete="SET NULL"), nullable=True)
    planned_at: Mapped[datetime] = mapped_column(DateTime)
    expected_t: Mapped[float] = mapped_column(Float)
    trucks: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(16), default=DeliveryStatus.SCHEDULED)
    is_unscheduled: Mapped[bool] = mapped_column(Boolean, default=False)

    supplier: Mapped[Supplier] = relationship(back_populates="deliveries")
    inspection: Mapped["Inspection | None"] = relationship(back_populates="delivery", cascade="all, delete-orphan", uselist=False)


class Inspection(Base):
    __tablename__ = "inspections"
    id: Mapped[int] = mapped_column(primary_key=True)
    delivery_id: Mapped[int] = mapped_column(ForeignKey("deliveries.id", ondelete="CASCADE"), unique=True)
    step: Mapped[int] = mapped_column(Integer, default=1)  # 1 arrival done, 2 quality done, 3 decision done
    arrival_at: Mapped[datetime] = mapped_column(DateTime)
    actual_t: Mapped[float] = mapped_column(Float)
    good_condition: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    quality_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(16), nullable=True)
    refusal_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    wait_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inspector_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    delivery: Mapped[Delivery] = relationship(back_populates="inspection")
