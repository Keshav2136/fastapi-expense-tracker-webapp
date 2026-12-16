import os
import tempfile
import uuid

os.environ.setdefault("EXPENSE_DB", os.path.join(tempfile.mkdtemp(), "test.db"))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

c = TestClient(app)
MONTH = "2026-09"  # isolated month so totals are deterministic


def test_dashboard_and_form_flow():
    title = f"web-expense-{uuid.uuid4().hex[:8]}"
    r = c.get("/", params={"month": MONTH})
    assert r.status_code == 200
    assert "text/html" in r.headers["content-type"]
    assert 'action="/web/expenses"' in r.text and "Add an expense" in r.text

    r = c.post("/web/expenses",
               data={"title": title, "category": "Food", "amount": "1250.50",
                     "spent_on": f"{MONTH}-03"},
               follow_redirects=False)
    assert r.status_code == 303
    assert r.headers["location"] == f"/?month={MONTH}"

    # decimal form amount stored as integer cents, visible in API + dashboard
    rows = c.get("/expenses", params={"month": MONTH}).json()
    mine = [e for e in rows if e["title"] == title]
    assert len(mine) == 1 and mine[0]["amount_cents"] == 125050
    assert mine[0]["category"] == "food"
    page = c.get("/", params={"month": MONTH}).text
    assert title in page and "1,250.50" in page and "By category" in page
    eid = mine[0]["id"]

    # edit via form
    assert title in c.get(f"/web/expenses/{eid}/edit").text
    r = c.post(f"/web/expenses/{eid}/edit",
               data={"title": title, "category": "groceries", "amount": "1300",
                     "spent_on": f"{MONTH}-04"},
               follow_redirects=False)
    assert r.status_code == 303
    got = c.get(f"/expenses/{eid}").json()
    assert got["amount_cents"] == 130000 and got["category"] == "groceries"

    # category filter on the dashboard
    assert title in c.get("/", params={"month": MONTH, "category": "groceries"}).text
    assert title not in c.get("/", params={"month": MONTH, "category": "travel"}).text

    # delete via form
    assert c.post(f"/web/expenses/{eid}/delete",
                  follow_redirects=False).status_code == 303
    assert c.get(f"/expenses/{eid}").status_code == 404


def test_web_validation_and_escaping():
    base = {"title": "x", "category": "food", "spent_on": f"{MONTH}-01"}
    for amount in ("0", "-5", "1.234", "abc"):
        assert c.post("/web/expenses", data={**base, "amount": amount}).status_code == 400
    assert c.post("/web/expenses",
                  data={**base, "amount": "10", "spent_on": "2026-02-30"}).status_code == 400
    assert c.get("/web/expenses/999999/edit").status_code == 404
    assert c.post("/web/expenses/999999/delete").status_code == 404

    payload = f"<script>alert('{uuid.uuid4().hex[:6]}')</script>"
    c.post("/web/expenses",
           data={"title": payload, "category": "food", "amount": "9.99",
                 "spent_on": f"{MONTH}-05"},
           follow_redirects=False)
    page = c.get("/", params={"month": MONTH}).text
    assert payload not in page and "&lt;script&gt;" in page
