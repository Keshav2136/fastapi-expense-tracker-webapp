"""Expense tracker web app + API: FastAPI.

SQLite by default; set DATABASE_URL to a postgresql:// URL (e.g. a
Supabase pooler string) to use Postgres instead -- see app.db and the
README. Server-rendered dashboard/forms live in app.web; the JSON API
below shares the same database and keeps amounts in integer cents.
Optional API-key/JWT auth (off unless API_KEY or JWT_SECRET is set)
lives in app.auth.
"""
import os
from datetime import date

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from app.auth import OptionalAuthMiddleware
from app.db import connect

DB_PATH = os.environ.get("EXPENSE_DB", "expenses.db")  # legacy default
app = FastAPI(title="Expense Tracker", version="1.2.0")
app.add_middleware(OptionalAuthMiddleware)

SCHEMA = """CREATE TABLE IF NOT EXISTS expenses(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    amount_cents INTEGER NOT NULL CHECK(amount_cents > 0),
    spent_on TEXT NOT NULL)"""


def db():
    return connect("EXPENSE_DB", "expenses.db", SCHEMA)


class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=40)
    amount_cents: int = Field(gt=0)
    spent_on: date

    @field_validator("title", "category")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("must not be blank")
        return v


def row_to_dict(r):
    return dict(r)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.post("/expenses", status_code=201)
def create_expense(body: ExpenseIn):
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO expenses(title, category, amount_cents, spent_on) VALUES (?,?,?,?)",
            (body.title, body.category.lower(), body.amount_cents, body.spent_on.isoformat()),
        )
        row = conn.execute("SELECT * FROM expenses WHERE id=?", (cur.lastrowid,)).fetchone()
    return row_to_dict(row)


@app.get("/expenses")
def list_expenses(
    category: str | None = None,
    month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    clauses, params = [], []
    if category:
        clauses.append("category = ?")
        params.append(category.lower())
    if month:
        clauses.append("substr(spent_on, 1, 7) = ?")
        params.append(month)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with db() as conn:
        rows = conn.execute(
            f"SELECT * FROM expenses{where} ORDER BY spent_on DESC, id DESC LIMIT ? OFFSET ?",
            (*params, limit, offset),
        ).fetchall()
    return [row_to_dict(r) for r in rows]


@app.get("/expenses/{expense_id}")
def get_expense(expense_id: int):
    with db() as conn:
        row = conn.execute("SELECT * FROM expenses WHERE id=?", (expense_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "expense not found")
    return row_to_dict(row)


@app.put("/expenses/{expense_id}")
def update_expense(expense_id: int, body: ExpenseIn):
    with db() as conn:
        cur = conn.execute(
            "UPDATE expenses SET title=?, category=?, amount_cents=?, spent_on=? WHERE id=?",
            (body.title, body.category.lower(), body.amount_cents,
             body.spent_on.isoformat(), expense_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(404, "expense not found")
        row = conn.execute("SELECT * FROM expenses WHERE id=?", (expense_id,)).fetchone()
    return row_to_dict(row)


@app.delete("/expenses/{expense_id}")
def delete_expense(expense_id: int):
    with db() as conn:
        cur = conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "expense not found")
    return {"deleted": expense_id}


@app.get("/summary")
def summary(month: str = Query(pattern=r"^\d{4}-\d{2}$")):
    """Monthly total plus per-category breakdown, all in cents."""
    with db() as conn:
        rows = conn.execute(
            """SELECT category, COUNT(*) AS count, SUM(amount_cents) AS total_cents
               FROM expenses WHERE substr(spent_on, 1, 7) = ?
               GROUP BY category ORDER BY total_cents DESC""",
            (month,),
        ).fetchall()
    by_category = [row_to_dict(r) for r in rows]
    return {
        "month": month,
        "total_cents": sum(r["total_cents"] for r in by_category),
        "count": sum(r["count"] for r in by_category),
        "by_category": by_category,
    }

# Server-rendered web UI (dashboard + HTML forms); JSON API above unchanged.
from app.web import create_web_router  # noqa: E402

app.include_router(create_web_router(db))
