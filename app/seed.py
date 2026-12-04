"""Synthetic demo data (fixed seed). Run: uv run python -m app.seed

- Today (3 Dec): 19 deliveries, 1,280 t expected, 12 accepted = 920 t received (71.9%), 2 at the gate, 1 refused, 4 expected.
- The 7 days before: inspected deliveries, so analytics have history.
- 12-19 Dec: 13 pending harvest declarations grouped on 13-15 Dec, with line maintenance on 15 Dec,
  so first-come-first-served overloads the gate and the optimizer has to spread the trucks.
All names and quantities are synthetic.
"""
import math
from datetime import date, datetime, time, timedelta

import numpy as np

from app.config import ARTIFACT_DIR, DEMO_TODAY
from app.core.security import hash_password
from app.db import Base, SessionLocal, engine
from app.models import (DeclarationStatus, Delivery, DeliveryStatus, FactoryCapacity, HarvestDeclaration, Inspection, Role,
                        Supplier, User)

PASSWORD = "harvest123"
EAST_BASINS = ["Héliopolis, Guelma", "Belkheir, Guelma", "Oued Zenati, Guelma", "Bouchegouf, Guelma", "Dréan, El Tarf",
               "Chebaita Mokhtar, El Tarf", "El Hadjar, Annaba", "Besbes, El Tarf", "Azzaba, Skikda", "Ben Azzouz, Skikda",
               "Berrahal, Annaba", "Echatt, El Tarf", "Ben M'Hidi, El Tarf", "Bouteldja, El Tarf"]

# (family, first, basin, ha, season_t, contract, history_ratio)
FIGMA_SUPPLIERS = [
    ("Bensaid", "Rachid", "Dréan, El Tarf", 18, 420, True, 0.81),
    ("Khelifi", "Nabil", "Héliopolis, Guelma", 12, 285, True, 0.74),
    ("Boumediene", "Salima", "Besbes, El Tarf", 24, 560, False, 0.42),
    ("Zitouni", "Youssef", "Belkheir, Guelma", 15, 340, True, 0.69),
    ("Mebarki", "Karima", "Bouchegouf, Guelma", 9, 210, True, 0.88),
    ("El-Amel Farms", "", "Chebaita Mokhtar, El Tarf", 40, 1500, True, 0.77),
    ("Mitidja Agri Co.", "", "El Hadjar, Annaba", 35, 1300, True, 0.71),
    ("Sidi Bel Abbès Growers", "", "Oued Zenati, Guelma", 55, 2100, False, 0.48),
    ("Oued Souf Harvest", "", "Azzaba, Skikda", 30, 1100, False, 0.36),
]
FAMILY = ["Benali", "Hamdi", "Saadi", "Bouzid", "Mansouri", "Cherif", "Kaci", "Belkacem", "Haddad", "Ait Ahmed", "Rahmani",
          "Brahimi", "Ouali", "Ziani", "Djebbar", "Lounis", "Meziane", "Taleb", "Guerfi", "Amrani", "Bouras"]
FIRST = ["Mohamed", "Ahmed", "Farid", "Samir", "Nadia", "Kamel", "Yacine", "Sofiane", "Lamia", "Hocine", "Amel", "Mourad",
         "Rabah", "Djamel", "Fatima", "Walid", "Nour", "Said", "Hakim", "Leila", "Omar"]

# 12-19 Dec pending declarations: (supplier index, declared t, readiness day offset from 12 Dec, max_wait_h)
PENDING = [
    (0, 800, 0, 48), (1, 600, 0, 48), (2, 1100, 1, 36), (3, 700, 0, 48), (5, 1400, 1, 48), (6, 1200, 0, 48),
    (7, 1800, 2, 36), (8, 900, 2, 24), (12, 700, 2, 48), (13, 600, 2, 48), (14, 900, 3, 48), (15, 500, 4, 48), (4, 450, 3, 48),
]

TODAY_ACCEPTED = [90, 85, 80, 80, 75, 75, 80, 70, 85, 80, 70, 70]
ACCEPTED_SHORTFALL = [2, 2, 2, 1, 2, 2, 1, 2, 2, 1, 2, 1]  # weighbridge vs expected, totals 920 t received


def _trucks(t: float) -> int:
    return max(1, math.ceil(t / 20))


def seed(train_model: bool = True) -> None:
    if train_model or not (ARTIFACT_DIR / "supply_models.joblib").exists():
        from app.ml.train import train
        train()
    from app.ml.predict import reload_models
    reload_models()

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    rng = np.random.default_rng(2026)
    with SessionLocal() as db:
        users = [User(username="tariq", full_name="Tariq Belhadj", role=Role.DIRECTOR),
                 User(username="amina", full_name="Amina Mansouri", role=Role.SUPPLY_MANAGER),
                 User(username="karim", full_name="Karim Ouali", role=Role.RECEPTION)]
        for u in users:
            u.password_hash = hash_password(PASSWORD)
        db.add_all(users)

        sups = [Supplier(family_name=f, first_name=n, basin=b, land_size_ha=ha, expected_season_t=t, contract_signed=c,
                         history_ratio=r, history_seasons=3, phone=f"0661{100000 + i * 7919 % 900000:06d}")
                for i, (f, n, b, ha, t, c, r) in enumerate(FIGMA_SUPPLIERS)]
        for k in range(21):
            ha = float(round(rng.choice([rng.uniform(3, 6), rng.uniform(6, 25), rng.uniform(25, 60)], p=[0.2, 0.5, 0.3]), 1))
            ratio = float(np.clip(rng.beta(2.4, 2.2) + 0.05, 0.1, 1.0))
            sups.append(Supplier(family_name=FAMILY[k], first_name=FIRST[k], basin=EAST_BASINS[k % len(EAST_BASINS)],
                                 land_size_ha=ha, expected_season_t=round(ha * rng.uniform(38, 48)), contract_signed=bool(rng.random() < 0.65),
                                 history_ratio=None if k % 7 == 6 else round(ratio, 2), history_seasons=0 if k % 7 == 6 else int(rng.integers(1, 6)),
                                 phone=f"0770{200000 + k * 4421 % 700000:06d}"))
        db.add_all(sups)
        db.flush()

        db.add(FactoryCapacity(date=date(2026, 12, 15), reception_t=900, processing_t=700, downtime_note="Line 2 planned maintenance"))

        _seed_today(db, sups)
        _seed_history(db, sups, rng)

        plan_start = date(2026, 12, 12)
        for si, declared, off, wait in PENDING:
            d = plan_start + timedelta(days=off)
            db.add(HarvestDeclaration(supplier_id=sups[si].id, declared_t=declared, readiness_date=d, earliest_delivery_date=d,
                                      max_wait_h=wait, status=DeclarationStatus.PENDING))
        db.flush()

        from sqlalchemy import select
        from app.services.scheduling import refresh_prediction
        for decl in db.scalars(select(HarvestDeclaration)):
            refresh_prediction(db, decl)
        for s in sups:  # suppliers without a declaration still get a reliability score
            if s.reliability is None:
                from app.ml.predict import predict
                from app.services.geo import drive_min
                s.reliability = predict(max(s.expected_season_t, 1), s.land_size_ha, s.contract_signed, drive_min(s.basin),
                                        s.history_ratio, DEMO_TODAY + timedelta(days=10), DEMO_TODAY).reliability
        db.commit()


def _dlv(sup: Supplier, at: datetime, t: float, status: str) -> Delivery:
    return Delivery(supplier_id=sup.id, planned_at=at, expected_t=t, trucks=_trucks(t), status=status)


def _seed_today(db, sups: list[Supplier]) -> None:
    d0 = DEMO_TODAY
    reception = db.query(User).filter_by(username="karim").one()
    others = sups[9:]
    for k, (t, short) in enumerate(zip(TODAY_ACCEPTED, ACCEPTED_SHORTFALL)):
        at = datetime.combine(d0, time(4)) + timedelta(minutes=25 * k)
        dv = _dlv(others[k], at, t, DeliveryStatus.ACCEPTED)
        arr = at + timedelta(minutes=10)
        dv.inspection = Inspection(step=3, arrival_at=arr, actual_t=t - short, good_condition=True, decision="ACCEPTED",
                                   decided_at=arr + timedelta(minutes=40), wait_min=40, inspector_id=reception.id)
        db.add(dv)
    el_amel, mitidja, sba, oued_souf = sups[5], sups[6], sups[7], sups[8]
    # refused load (Figma: Oued Souf Harvest, Refused)
    ref = _dlv(oued_souf, datetime.combine(d0, time(8, 15)), 30, DeliveryStatus.REFUSED)
    ref.inspection = Inspection(step=3, arrival_at=datetime.combine(d0, time(8, 5)), actual_t=29.4, good_condition=False,
                                decision="REFUSED", refusal_reason="a very high percentage of bad quality goods",
                                decided_at=datetime.combine(d0, time(8, 50)), wait_min=45, inspector_id=reception.id)
    db.add(ref)
    # at the gate (Figma: El-Amel Farms, At Gate) - one at step 1, one at step 2
    g1 = _dlv(el_amel, datetime.combine(d0, time(10, 15)), 35, DeliveryStatus.AT_GATE)
    g1.inspection = Inspection(step=1, arrival_at=datetime.combine(d0, time(9, 20)), actual_t=34.5, inspector_id=reception.id)
    g2 = _dlv(sups[1], datetime.combine(d0, time(9, 0)), 45, DeliveryStatus.AT_GATE)
    g2.inspection = Inspection(step=2, arrival_at=datetime.combine(d0, time(7, 10)), actual_t=44.1, good_condition=True, inspector_id=reception.id)
    db.add_all([g1, g2])
    # still expected
    db.add_all([_dlv(mitidja, datetime.combine(d0, time(11)), 38, DeliveryStatus.CONFIRMED),
                _dlv(sba, datetime.combine(d0, time(13, 30)), 52, DeliveryStatus.SCHEDULED),
                _dlv(sups[3], datetime.combine(d0, time(15)), 70, DeliveryStatus.IN_TRANSIT),
                _dlv(sups[0], datetime.combine(d0, time(16, 30)), 70, DeliveryStatus.SCHEDULED)])


def _seed_history(db, sups: list[Supplier], rng) -> None:
    reception = db.query(User).filter_by(username="karim").one()
    for back in range(1, 8):
        day = DEMO_TODAY - timedelta(days=back)
        for k in range(int(rng.integers(13, 19))):
            s = sups[int(rng.integers(0, len(sups)))]
            t = float(rng.choice([40, 50, 60, 70, 80, 90]))
            at = datetime.combine(day, time(4)) + timedelta(minutes=50 * k)
            refused = rng.random() < 0.08
            wait = int(rng.integers(20, 150))
            dv = _dlv(s, at, t, DeliveryStatus.REFUSED if refused else DeliveryStatus.ACCEPTED)
            arr = at + timedelta(minutes=int(rng.integers(-30, 60)))
            dv.inspection = Inspection(step=3, arrival_at=arr, actual_t=round(t * float(rng.uniform(0.9, 1.0)), 1), good_condition=not refused,
                                       decision="REFUSED" if refused else "ACCEPTED", refusal_reason="Rotten / green fruit above tolerance" if refused else None,
                                       decided_at=arr + timedelta(minutes=wait), wait_min=wait, inspector_id=reception.id)
            db.add(dv)


if __name__ == "__main__":
    seed(train_model=True)
    print("Seeded. Users: tariq / amina / karim, password", PASSWORD)
