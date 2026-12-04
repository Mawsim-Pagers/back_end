# HarvestFlow backend (FastAPI)

Tomato supply prediction (ML), capacity-constrained delivery scheduling (OR-Tools CP-SAT) and factory gate tracking for the Flutter desktop app.

## Run
```powershell
cd project/backend
uv sync
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- On the first start the database (`harvestflow.db`) is created, the model is trained and demo data is seeded.
- API docs: http://localhost:8000/docs. OpenAPI JSON: http://localhost:8000/openapi.json.
- To re-seed: `uv run python -m app.seed`, or call `POST /api/v1/demo/reset` (it takes a few seconds).
- Tests: `uv run pytest`.

### Reaching the API from the Flutter PC
- **Same laptop:** use `http://127.0.0.1:8000/api/v1`.
- **Another PC on the same Wi-Fi:**
  1. Run `.\run.ps1`. It prints the URL the Flutter app should use, e.g. `http://192.168.1.20:8000/api/v1`.
  2. If the connection is refused, allow the port once in an admin PowerShell:
     `New-NetFirewallRule -DisplayName 'HarvestFlow API' -Direction Inbound -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private`
- **Hosted:** use `docker build -t harvestflow-api .` then `docker run -p 8000:8000 harvestflow-api`. This works on any container host (Render, Fly.io, a VM).

### Dart models
Every response is typed in OpenAPI, so you can generate the Flutter client from `http://<host>:8000/openapi.json` (e.g. `openapi-generator-cli generate -g dart-dio`). Alternatively, copy the shapes from `/docs`.

**Demo accounts** (password `harvest123`):

| User | Role | Screens |
|---|---|---|
| `tariq` | DIRECTOR | everything, plus capacity edits |
| `amina` | SUPPLY_MANAGER | overview, suppliers, deliveries, scheduler, forecast |
| `karim` | RECEPTION | reception deliveries + the 3-step inspection |

Send the token as `Authorization: Bearer <access_token>`. The demo clock is fixed at **Thu 3 Dec 2026 09:42** (`GET /api/v1/clock`). Change it with `HF_DEMO_NOW`.

## Endpoints for each Figma screen (prefix `/api/v1`)
| Screen | Calls |
|---|---|
| Login | `POST /auth/login` → `{access_token, user{role,...}}`; `GET /auth/me` |
| Header | `GET /clock` |
| Overview (Manager / Director) | `GET /overview?date=` → KPI cards, `capacity`, `alerts`, `incoming`; Director edits capacity with `PATCH /capacities/{date}` |
| Suppliers | `GET /suppliers?search=&contract=Signed\|Pending`, `POST /suppliers`, `PATCH /suppliers/{id}`, `DELETE /suppliers/{id}`, `GET /basins` (farm commune dropdown) |
| Deliveries (Manager) | `GET /deliveries?date=&status=&search=&include_pending=true`, `PATCH /deliveries/{id}`, `DELETE /deliveries/{id}`. Add Delivery modal: `POST /deliveries` `{supplier_id, declared_t, earliest_delivery_date, max_wait_h}` creates a **declaration** + an ML prediction |
| Delivery Scheduler | `GET /scheduler/context?start=2026-12-12&end=2026-12-19` (cards). Then `POST /scheduler/runs {start,end}` → `days[]` (bars + allocations), `conflicts[]`, `comparison{fcfs, optimized, gain}`. **Modify** = `PATCH /scheduler/runs/{id}` `{declaration_id, from_date, to_date, trucks}`. **Confirm** = `POST /scheduler/runs/{id}/confirm` |
| Forecast | `GET /forecast?site=Guelma` → `today`, `hourly[8]`, `outlook[7]`, `ai_overview`; `GET /forecast/sites` |
| Reception Supervisor | `GET /reception/deliveries?date=` (use `reception_status`: EXPECTED / AT_GATE / ACCEPTED / REFUSED), `POST /reception/unscheduled`, `GET /reception/deliveries/{id}` (modal header + `next_step`) |
| Inspection modal | step 1 `POST /reception/deliveries/{id}/arrival {actual_t, arrival_at}` → step 2 `.../quality {good_condition}` → step 3 `.../decision {decision: ACCEPTED\|REFUSED, reason}`. A step out of order returns **409**; a refusal with no reason returns **422** |
| Analytics / pitch | `GET /analytics/performance?from=&to=`, `GET /analytics/schedule-comparison?run_id=`, `GET /ml/model` (model card) |

## Demo scenario (synthetic, fixed seed)
- **3 Dec:**
  - 19 deliveries, 1,280 t expected; 12 accepted, 920 t received (71.9%).
  - 2 at the gate (one at each inspection step), 1 refused, 4 expected.
- **12–19 Dec:**
  - 13 pending declarations, about 11,650 t declared. ML predicts about 5,050 t will really come.
  - Line 2 maintenance on 15 Dec.
  - The optimizer removes all reception overload (675 t under FCFS) and cuts truck waiting by about 45%. No truck waits more than 24 h (17 do under FCFS), and about 2.2 M DA of losses are avoided. One processing conflict on 15 Dec remains, with a suggested move.
- **The model** is trained on synthetic history calibrated to published Algerian figures: 60–100 t/ha declared vs about 40 t/ha real, and a 53% contract default rate. See `GET /ml/model`. It is not a real-world accuracy claim.

## Layout
`app/routers` (HTTP) → `app/services` (capacity, KPIs/alerts, gate state machine, weather, scheduling glue) → `app/optimizer` (CP-SAT, greedy/FCFS, queue simulator, conflicts) and `app/ml` (synthetic history, training, prediction). The data files in `data/` were copied from `harvestflow-research/datasets`.
