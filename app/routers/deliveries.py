"""Supply Manager: declarations ("Add Deliveries" modal) and scheduled deliveries."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import ANY_ROLE, MANAGERS
from app.db import get_db
from app.models import DeclarationStatus, Delivery, DeliveryStatus, HarvestDeclaration, Supplier
from app.schemas_ops import DeliveryListRow, DeliveryRow
from app.schemas import DeclarationIn, DeclarationOut, DeclarationPatch, DeliveryPatch, PredictionOut
from app.services import kpis
from app.services.scheduling import refresh_prediction, supplier_name

router = APIRouter(tags=["deliveries"])


def decl_out(d: HarvestDeclaration) -> DeclarationOut:
    return DeclarationOut(
        id=d.id, supplier_id=d.supplier_id, supplier=supplier_name(d.supplier), declared_t=d.declared_t,
        readiness_date=d.readiness_date, earliest_delivery_date=d.earliest_delivery_date, max_wait_h=d.max_wait_h,
        status=d.status, notes=d.notes, prediction=PredictionOut.model_validate(d.prediction) if d.prediction else None,
    )


# ---------------- declarations
@router.get("/declarations", response_model=list[DeclarationOut], dependencies=[Depends(ANY_ROLE)])
def list_declarations(status: str | None = None, db: Session = Depends(get_db)):
    q = (select(HarvestDeclaration).options(selectinload(HarvestDeclaration.supplier), selectinload(HarvestDeclaration.prediction))
         .order_by(HarvestDeclaration.earliest_delivery_date))
    if status:
        q = q.where(HarvestDeclaration.status == status.upper())
    return [decl_out(d) for d in db.scalars(q)]


@router.post("/declarations", response_model=DeclarationOut, status_code=201, dependencies=[Depends(MANAGERS)])
@router.post("/deliveries", response_model=DeclarationOut, status_code=201, dependencies=[Depends(MANAGERS)],
             summary="Add Deliveries modal: creates a harvest declaration + ML prediction (PENDING until scheduled)")
def create_declaration(body: DeclarationIn, db: Session = Depends(get_db)):
    sup = db.get(Supplier, body.supplier_id)
    if sup is None:
        raise HTTPException(404, "Supplier not found")
    d = HarvestDeclaration(supplier=sup, declared_t=body.declared_t, earliest_delivery_date=body.earliest_delivery_date,
                           readiness_date=body.readiness_date or body.earliest_delivery_date, max_wait_h=body.max_wait_h, notes=body.notes)
    db.add(d)
    db.flush()
    refresh_prediction(db, d)
    db.commit()
    return decl_out(d)


@router.patch("/declarations/{did}", response_model=DeclarationOut, dependencies=[Depends(MANAGERS)])
def update_declaration(did: int, body: DeclarationPatch, db: Session = Depends(get_db)):
    d = db.get(HarvestDeclaration, did) or _404("Declaration")
    if d.status != DeclarationStatus.PENDING:
        raise HTTPException(409, "Declaration is already scheduled; edit its deliveries instead")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    refresh_prediction(db, d)
    db.commit()
    return decl_out(d)


@router.delete("/declarations/{did}", status_code=204, dependencies=[Depends(MANAGERS)])
def delete_declaration(did: int, db: Session = Depends(get_db)):
    d = db.get(HarvestDeclaration, did) or _404("Declaration")
    db.delete(d)
    db.commit()
    return Response(status_code=204)


# ---------------- deliveries
@router.get("/deliveries", response_model=list[DeliveryListRow], dependencies=[Depends(ANY_ROLE)],
            summary="Deliveries table. include_pending=true also lists pending declarations as status PENDING")
def list_deliveries(date_: date | None = Query(None, alias="date"), status: str | None = None, search: str | None = None,
                    from_: date | None = Query(None, alias="from"), to: date | None = None, include_pending: bool = False, db: Session = Depends(get_db)):
    q = select(Delivery).options(selectinload(Delivery.supplier), selectinload(Delivery.inspection)).order_by(Delivery.planned_at)
    if date_:
        from_, to = date_, date_
    if from_:
        q = q.where(Delivery.planned_at >= datetime.combine(from_, time(0)))
    if to:
        q = q.where(Delivery.planned_at < datetime.combine(to + timedelta(days=1), time(0)))
    if status:
        q = q.where(Delivery.status == status.upper())
    rows = [kpis.delivery_row(r) | {"kind": "delivery"} for r in db.scalars(q)]
    if include_pending and (not status or status.upper() == "PENDING"):
        for d in db.scalars(select(HarvestDeclaration).options(selectinload(HarvestDeclaration.supplier), selectinload(HarvestDeclaration.prediction))
                            .where(HarvestDeclaration.status == DeclarationStatus.PENDING)):
            rows.append({"kind": "declaration", "id": d.id, "supplier_id": d.supplier_id, "supplier": supplier_name(d.supplier),
                         "planned_at": datetime.combine(d.earliest_delivery_date, time(6)).isoformat(), "expected_t": d.declared_t,
                         "predicted_t": d.prediction.predicted_t if d.prediction else None, "status": "PENDING"})
    if search:
        rows = [r for r in rows if search.lower() in r["supplier"].lower()]
    return rows


@router.patch("/deliveries/{did}", response_model=DeliveryRow, dependencies=[Depends(MANAGERS)])
def update_delivery(did: int, body: DeliveryPatch, db: Session = Depends(get_db)):
    d = db.get(Delivery, did) or _404("Delivery")
    if d.status in (DeliveryStatus.AT_GATE, DeliveryStatus.ACCEPTED, DeliveryStatus.REFUSED):
        raise HTTPException(409, f"Delivery is {d.status}; it can no longer be edited")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(d, k, v)
    db.commit()
    return kpis.delivery_row(d)


@router.delete("/deliveries/{did}", status_code=204, dependencies=[Depends(MANAGERS)])
def delete_delivery(did: int, db: Session = Depends(get_db)):
    d = db.get(Delivery, did) or _404("Delivery")
    if d.status in (DeliveryStatus.AT_GATE, DeliveryStatus.ACCEPTED, DeliveryStatus.REFUSED):
        raise HTTPException(409, "Delivery already reached the gate")
    if d.declaration_id:  # put the tonnage back into the pending pool if nothing else is scheduled for it
        decl = db.get(HarvestDeclaration, d.declaration_id)
        others = db.scalars(select(Delivery).where(Delivery.declaration_id == d.declaration_id, Delivery.id != d.id)).first()
        if decl and not others:
            decl.status = DeclarationStatus.PENDING
    db.delete(d)
    db.commit()
    return Response(status_code=204)


def _404(what: str):
    raise HTTPException(404, f"{what} not found")
