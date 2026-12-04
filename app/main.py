from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.config import CORS_ORIGINS
from app.db import Base, SessionLocal, engine
from app.models import User
from app.routers import auth, deliveries, insights, overview, reception, scheduler, suppliers

API = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        empty = db.scalar(select(User).limit(1)) is None
    if empty:
        from app.seed import seed
        seed(train_model=True)
    yield


app = FastAPI(
    title="HarvestFlow API",
    version="0.1.0",
    description="Tomato supply prediction, capacity-constrained delivery scheduling and factory intake tracking. "
                "Demo accounts: tariq (Director), amina (Supply Manager), karim (Reception), password harvest123.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])

for r in (auth.router, overview.router, suppliers.router, deliveries.router, scheduler.router, reception.router, insights.router):
    app.include_router(r, prefix=API)


@app.get("/health")
def health():
    return {"status": "ok"}
