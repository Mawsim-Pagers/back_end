API = "/api/v1"


def test_overview_matches_figma(client, manager):
    o = client.get(f"{API}/overview", params={"date": "2026-12-03"}, headers=manager).json()
    assert o["expected_supply_t"] == 1280
    assert o["received_supply_t"] == 920
    assert o["received_pct"] == 71.9
    assert (o["confirmed_deliveries"], o["total_deliveries"]) == (12, 19)


def test_roles_are_enforced(client, reception, manager):
    assert client.get(f"{API}/overview", headers=reception).status_code == 403
    assert client.patch(f"{API}/capacities/2026-12-20", json={"reception_t": 1000}, headers=manager).status_code == 403
    assert client.get(f"{API}/suppliers").status_code == 401


def test_scheduler_beats_fcfs(client, manager):
    ctx = client.get(f"{API}/scheduler/context", headers=manager).json()
    assert ctx["pending_declarations"] == 13
    run = client.post(f"{API}/scheduler/runs", json={"start": "2026-12-12", "end": "2026-12-19"}, headers=manager).json()
    f, o = run["comparison"]["fcfs"], run["comparison"]["optimized"]
    assert o["truck_hours_waiting"] < f["truck_hours_waiting"]
    assert o["reception_overload_t"] < f["reception_overload_t"]
    assert o["estimated_loss_t"] < f["estimated_loss_t"]
    rid = run["run_id"]
    day = next(d for d in run["days"] if d["allocations"])
    a = day["allocations"][0]
    moved = client.patch(f"{API}/scheduler/runs/{rid}", headers=manager,
                         json={"declaration_id": a["declaration_id"], "from_date": day["date"], "to_date": "2026-12-19", "trucks": 1}).json()
    assert moved["solver_status"] == "MANUAL_EDIT"
    c = client.post(f"{API}/scheduler/runs/{rid}/confirm", headers=manager).json()
    assert c["deliveries_created"] > 0
    assert client.get(f"{API}/scheduler/context", headers=manager).json()["pending_declarations"] == 0
    assert client.post(f"{API}/scheduler/runs/{rid}/confirm", headers=manager).status_code == 409


def test_gate_flow_and_kpis(client, reception, manager):
    rows = client.get(f"{API}/reception/deliveries", params={"date": "2026-12-03"}, headers=reception).json()
    exp = next(r for r in rows if r["reception_status"] == "EXPECTED")
    did = exp["id"]
    # out of order -> 409
    assert client.post(f"{API}/reception/deliveries/{did}/decision", json={"decision": "ACCEPTED"}, headers=reception).status_code == 409
    r = client.post(f"{API}/reception/deliveries/{did}/arrival", json={"actual_t": 50, "arrival_at": "2026-12-03T09:30:00"}, headers=reception)
    assert r.status_code == 200 and r.json()["next_step"] == 2
    assert client.post(f"{API}/reception/deliveries/{did}/quality", json={"good_condition": True}, headers=reception).json()["next_step"] == 3
    assert client.post(f"{API}/reception/deliveries/{did}/decision", json={"decision": "REFUSED"}, headers=reception).status_code == 422
    done = client.post(f"{API}/reception/deliveries/{did}/decision", json={"decision": "ACCEPTED"}, headers=reception).json()
    assert done["status"] == "ACCEPTED"
    o = client.get(f"{API}/overview", headers=manager).json()
    assert o["received_supply_t"] == 970 and o["confirmed_deliveries"] == 13


def test_crud_and_prediction(client, manager):
    s = client.post(f"{API}/suppliers", headers=manager, json={"family_name": "Test", "first_name": "Farm", "basin": "Besbes, El Tarf",
                                                                "land_size_ha": 10, "contract_signed": False}).json()
    d = client.post(f"{API}/deliveries", headers=manager, json={"supplier_id": s["id"], "declared_t": 900,
                                                                 "earliest_delivery_date": "2026-12-14"}).json()
    p = d["prediction"]
    assert p["predicted_t"] < 900 and 0 <= p["reliability"] <= 1 and p["drivers"]
    assert client.delete(f"{API}/suppliers/{s['id']}", headers=manager).status_code == 204


def test_forecast_and_analytics(client, manager):
    f = client.get(f"{API}/forecast", params={"site": "Guelma"}, headers=manager).json()
    assert len(f["hourly"]) == 8 and len(f["outlook"]) == 7 and f["ai_overview"]
    a = client.get(f"{API}/analytics/performance", headers=manager).json()
    assert a["deliveries"] > 50
