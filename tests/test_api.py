import os
import tempfile

os.environ["EXPENSE_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app)


def test_crud_filters_and_summary():
    assert client.get("/healthz").json() == {"status": "ok"}
    r = client.post("/expenses", json={
        "title": "Groceries", "category": "Food",
        "amount_cents": 125000, "spent_on": "2026-12-03"})
    assert r.status_code == 201, r.text
    first = r.json()
    assert first["category"] == "food"
    client.post("/expenses", json={
        "title": "Metro card", "category": "travel",
        "amount_cents": 50000, "spent_on": "2026-12-10"})
    client.post("/expenses", json={
        "title": "Rent share", "category": "housing",
        "amount_cents": 900000, "spent_on": "2026-11-01"})

    dec = client.get("/expenses", params={"month": "2026-12"}).json()
    assert len(dec) == 2
    food = client.get("/expenses", params={"category": "FOOD"}).json()
    assert len(food) == 1 and food[0]["id"] == first["id"]

    s = client.get("/summary", params={"month": "2026-12"}).json()
    assert s["total_cents"] == 175000 and s["count"] == 2
    assert s["by_category"][0] == {"category": "food", "count": 1, "total_cents": 125000}

    upd = client.put(f"/expenses/{first['id']}", json={
        "title": "Groceries + fruit", "category": "food",
        "amount_cents": 130000, "spent_on": "2026-12-03"})
    assert upd.status_code == 200 and upd.json()["amount_cents"] == 130000
    assert client.delete(f"/expenses/{first['id']}").status_code == 200
    assert client.get(f"/expenses/{first['id']}").status_code == 404


def test_validation():
    bad = client.post("/expenses", json={
        "title": "x", "category": "food", "amount_cents": 0, "spent_on": "2026-12-01"})
    assert bad.status_code == 422
    assert client.get("/summary", params={"month": "Dec"}).status_code == 422
