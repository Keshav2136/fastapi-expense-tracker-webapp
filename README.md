# Expense Tracker API (Python / FastAPI)

FastAPI + SQLite (stdlib) expense tracker. Amounts are integer cents,
never floats, so totals are exact.

## Run
```sh
pip install -r requirements.txt
uvicorn app.main:app --port 8001
pip install -r requirements-dev.txt && pytest -q
```
Database path via `EXPENSE_DB` env var (default `expenses.db`).

## Endpoints
- `GET /healthz`
- `POST /expenses` `{"title":"Groceries","category":"food","amount_cents":125000,"spent_on":"2026-12-03"}` -> 201
- `GET /expenses?category=food&month=2026-12&limit=50&offset=0`
- `GET|PUT|DELETE /expenses/{id}`
- `GET /summary?month=2026-12` -> monthly total + per-category breakdown

## Honest limits
Starter-grade: no auth/multi-user, SQLite single file, no migrations,
no recurring expenses or budgets. Not production.
