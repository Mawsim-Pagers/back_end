from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.security import ANY_ROLE, MANAGERS
from app.db import get_db
from app.models import Supplier
from app.schemas_ops import BasinOut
from app.schemas import SupplierIn, SupplierOut, SupplierPatch
from app.services import geo

router = APIRouter(tags=["suppliers"])


def to_out(s: Supplier) -> SupplierOut:
    return SupplierOut(
        id=s.id, family_name=s.family_name, first_name=s.first_name, phone=s.phone, basin=s.basin,
        land_size_ha=s.land_size_ha, contract_signed=s.contract_signed, contract="Signed" if s.contract_signed else "Pending",
        expected_season_t=s.expected_season_t, history_ratio=s.history_ratio, reliability=s.reliability,
        truck_drive_min=round(geo.drive_min(s.basin)),
    )


@router.get("/basins", response_model=list[BasinOut], dependencies=[Depends(ANY_ROLE)])
def list_basins():
    """Farm communes with truck drive time to the factory (OSRM x1.4)."""
    return geo.basins()


@router.get("/suppliers", response_model=list[SupplierOut], dependencies=[Depends(ANY_ROLE)])
def list_suppliers(search: str | None = None, contract: str | None = None, db: Session = Depends(get_db)):
    q = select(Supplier).order_by(Supplier.family_name)
    if search:
        like = f"%{search}%"
        q = q.where(or_(Supplier.family_name.ilike(like), Supplier.first_name.ilike(like), Supplier.basin.ilike(like)))
    if contract in ("Signed", "Pending"):
        q = q.where(Supplier.contract_signed == (contract == "Signed"))
    return [to_out(s) for s in db.scalars(q)]


@router.get("/suppliers/{sid}", response_model=SupplierOut, dependencies=[Depends(ANY_ROLE)])
def get_supplier(sid: int, db: Session = Depends(get_db)):
    s = db.get(Supplier, sid) or _404()
    return to_out(s)


@router.post("/suppliers", response_model=SupplierOut, status_code=201, dependencies=[Depends(MANAGERS)])
def create_supplier(body: SupplierIn, db: Session = Depends(get_db)):
    s = Supplier(**body.model_dump())
    db.add(s)
    db.commit()
    return to_out(s)


@router.patch("/suppliers/{sid}", response_model=SupplierOut, dependencies=[Depends(MANAGERS)])
def update_supplier(sid: int, body: SupplierPatch, db: Session = Depends(get_db)):
    s = db.get(Supplier, sid) or _404()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    db.commit()
    return to_out(s)


@router.delete("/suppliers/{sid}", status_code=204, dependencies=[Depends(MANAGERS)])
def delete_supplier(sid: int, db: Session = Depends(get_db)):
    s = db.get(Supplier, sid) or _404()
    db.delete(s)
    db.commit()
    return Response(status_code=204)


def _404():
    raise HTTPException(404, "Supplier not found")
