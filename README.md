# HarvestFlow API

FastAPI backend for HarvestFlow. It predicts real tomato supply, schedules deliveries against factory capacity, and tracks trucks at the factory gate.

## Run
```powershell
uv sync
.\run.ps1
```
- Docs: http://127.0.0.1:8000/docs
- Flutter base URL: `http://127.0.0.1:8000/api/v1` on the same PC. From another PC, use the LAN URL that `run.ps1` prints.
- On the first start, the app creates the database and loads demo data.

## Demo accounts
UserName : 'amina'
The password for all three is `harvest123`.

| User | Role |
|---|---|
| `tariq` | Director |
| `amina` | Supply Manager |
| `karim` | Reception |

Log in with `POST /auth/login`, then send `Authorization: Bearer <token>` on every request.

## Main endpoints (`/api/v1`)
| Screen | Endpoint |
|---|---|
| Overview | `GET /overview` |
| Suppliers | `GET/POST /suppliers`, `PATCH/DELETE /suppliers/{id}` |
| Deliveries | `GET /deliveries`, `POST /deliveries` (Add Delivery) |
| Scheduler | `GET /scheduler/context`, `POST /scheduler/runs`, `PATCH /scheduler/runs/{id}` (Modify), `POST /scheduler/runs/{id}/confirm` |
| Forecast | `GET /forecast?site=Guelma` |
| Reception | `GET /reception/deliveries`, then the inspection steps `POST /reception/deliveries/{id}/arrival`, `/quality`, `/decision` |

The full list and every response shape are in `/docs`. You can generate Dart models from `/openapi.json`.

## Useful
- Reset the demo data: `POST /api/v1/demo/reset`
- Run the tests: `uv run pytest`
- The demo data is synthetic, and the demo date is fixed at 3 Dec 2026.

## [Link Drive Demo] (https://drive.google.com/drive/folders/1yn0JvLjzaZmxA2Ergn8gskRJAbaDETV7?usp=drive_link)  
## [link web site project] : https://mawsem-eight.vercel.app
