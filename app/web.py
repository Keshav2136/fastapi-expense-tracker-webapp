"""Server-rendered web UI for the Expense Tracker.

Plain HTML forms + inline CSS only: no JavaScript, no external assets,
no template engine. The JSON API in ``app.main`` is unchanged; these
routes share the same database (SQLite by default, Postgres via
``DATABASE_URL``) through the ``db`` callable passed to
:func:`create_web_router`.

Forms take a decimal amount (e.g. ``1250.50``); it is converted with
:class:`~decimal.Decimal` to integer cents, matching the API.
"""
import html
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Form
from fastapi.responses import HTMLResponse, RedirectResponse

MONTH_RE = re.compile(r"^\d{4}-\d{2}$")

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',sans-serif;
background:#f3f7f4;color:#1d2a22}header{background:#1e5c3a;color:#fff;padding:1.2rem 1rem}
.wrap{max-width:920px;margin:0 auto;padding:0 1rem}header h1{margin:0;font-size:1.5rem}
header p{margin:.25rem 0 0;opacity:.85}main{padding:1.25rem 0 3rem}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:.75rem;margin-bottom:1rem}
.card{background:#fff;border:1px solid #d9e6dd;border-radius:10px;padding:1rem}
.card b{display:block;font-size:1.5rem}.card span{color:#5c6f63;font-size:.85rem}
section{background:#fff;border:1px solid #d9e6dd;border-radius:10px;padding:1rem;margin-bottom:1rem}
h2{margin:.1rem 0 .8rem;font-size:1.05rem}form.row{display:flex;gap:.5rem;flex-wrap:wrap;align-items:end}
label{display:flex;flex-direction:column;gap:.25rem;font-size:.85rem;color:#5c6f63}
label.grow{flex:1;min-width:180px}input,select{padding:.55rem .6rem;border:1px solid #bccfc2;
border-radius:8px;font:inherit;background:#fff;color:#1d2a22}
button,.btn{padding:.55rem 1rem;border:0;border-radius:8px;background:#1e5c3a;color:#fff;
font:inherit;cursor:pointer;text-decoration:none;display:inline-block}
button.secondary,.btn.secondary{background:#e6f0e9;color:#1e5c3a}
button.danger{background:#fdecec;color:#a11}table{width:100%;border-collapse:collapse}
th,td{text-align:left;padding:.55rem .4rem;border-bottom:1px solid #edf3ee;vertical-align:middle}
th{color:#5c6f63;font-size:.8rem;text-transform:uppercase;letter-spacing:.04em}
td.num,th.num{text-align:right}.actions{display:flex;gap:.35rem;flex-wrap:wrap}.actions form{margin:0}
.bar{background:#e6f0e9;border-radius:99px;height:.6rem;min-width:90px}
.bar i{display:block;height:100%;background:#2e8b57;border-radius:99px}
.error{background:#fdecec;border:1px solid #f3b8b8;color:#8a1414;border-radius:10px;padding:.8rem 1rem;margin-bottom:1rem}
.empty{color:#5c6f63;padding:1rem 0}footer{color:#5c6f63;font-size:.85rem;padding-bottom:2rem}
a{color:#1e5c3a}
"""


def esc(value) -> str:
    return html.escape(str(value), quote=True)


def money(cents: int) -> str:
    return f"{cents / 100:,.2f}"


def parse_amount(raw: str) -> int | None:
    """Decimal string -> integer cents, or None if not a valid amount."""
    try:
        value = Decimal(raw.strip())
    except (InvalidOperation, AttributeError):
        return None
    if value <= 0 or -value.as_tuple().exponent > 2:
        return None
    return int(value * 100)


def page(title: str, body: str) -> HTMLResponse:
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} · Expense Tracker</title><style>{CSS}</style></head>
<body><header><div class="wrap"><h1>Expense Tracker</h1>
<p>Server-rendered dashboard · JSON API at <a style="color:#c9ecd6" href="/docs">/docs</a></p>
</div></header><main class="wrap">{body}</main>
<footer class="wrap">FastAPI + SQLite/Postgres · amounts stored as integer cents · HTML forms, no JavaScript</footer>
</body></html>"""
    return HTMLResponse(doc)


def error_page(message: str, status: int = 400) -> HTMLResponse:
    body = (f'<div class="error">{esc(message)}</div>'
            '<p><a class="btn secondary" href="/">Back to dashboard</a></p>')
    resp = page("Error", body)
    resp.status_code = status
    return resp


def valid_month(month: str) -> bool:
    if not MONTH_RE.match(month or ""):
        return False
    try:
        date(int(month[:4]), int(month[5:7]), 1)
    except ValueError:
        return False
    return True


def create_web_router(db) -> APIRouter:
    router = APIRouter(tags=["web"])

    @router.get("/", response_class=HTMLResponse)
    def dashboard(month: str = "", category: str = ""):
        month = month if valid_month(month) else date.today().strftime("%Y-%m")
        category = category.strip().lower()
        with db() as conn:
            by_category = conn.execute(
                """SELECT category, COUNT(*) AS count, SUM(amount_cents) AS total_cents
                   FROM expenses WHERE substr(spent_on,1,7)=?
                   GROUP BY category ORDER BY total_cents DESC""", (month,),
            ).fetchall()
            categories = [r["category"] for r in conn.execute(
                "SELECT DISTINCT category FROM expenses ORDER BY category")]
            clauses, params = ["substr(spent_on,1,7)=?"], [month]
            if category:
                clauses.append("category=?")
                params.append(category)
            rows = conn.execute(
                f"SELECT * FROM expenses WHERE {' AND '.join(clauses)}"
                " ORDER BY spent_on DESC, id DESC LIMIT 200", params,
            ).fetchall()

        total = sum(r["total_cents"] for r in by_category)
        count = sum(r["count"] for r in by_category)
        top = by_category[0]["category"] if by_category else "—"

        cards = f"""<div class="cards">
          <div class="card"><b>{money(total)}</b><span>spent in {esc(month)}</span></div>
          <div class="card"><b>{count}</b><span>expenses this month</span></div>
          <div class="card"><b>{len(by_category)}</b><span>categories</span></div>
          <div class="card"><b>{esc(top)}</b><span>top category</span></div>
        </div>"""

        month_form = f"""<section><h2>Month</h2>
        <form class="row" method="get" action="/">
          <label>Month<input type="month" name="month" value="{esc(month)}"></label>
          <button type="submit">View</button>
          <a class="btn secondary" href="/">This month</a>
        </form></section>"""

        add_form = f"""<section><h2>Add an expense</h2>
        <form class="row" method="post" action="/web/expenses">
          <label class="grow">Title
            <input name="title" required maxlength="120" placeholder="Groceries"></label>
          <label>Category
            <input name="category" required maxlength="40" placeholder="food"
                   list="categories"></label>
          <datalist id="categories">
            {''.join(f'<option value="{esc(c)}">' for c in categories)}</datalist>
          <label>Amount
            <input name="amount" required inputmode="decimal" placeholder="1250.00"></label>
          <label>Date<input type="date" name="spent_on" required
                             value="{date.today().isoformat()}"></label>
          <button type="submit">Add expense</button>
        </form></section>"""

        if by_category:
            trs = "".join(
                f"""<tr><td>{esc(r['category'])}</td><td class="num">{r['count']}</td>
                <td><div class="bar"><i style="width:{round(100 * r['total_cents'] / total)}%"></i></div></td>
                <td class="num">{money(r['total_cents'])}</td></tr>"""
                for r in by_category
            )
            breakdown = (f"<section><h2>By category · {esc(month)}</h2><table>"
                         "<thead><tr><th>Category</th><th class='num'>Count</th>"
                         "<th>Share</th><th class='num'>Total</th></tr></thead>"
                         f"<tbody>{trs}</tbody></table></section>")
        else:
            breakdown = (f'<section><h2>By category · {esc(month)}</h2>'
                         '<p class="empty">Nothing spent this month yet.</p></section>')

        cat_options = '<option value="">all categories</option>' + "".join(
            f'<option value="{esc(c)}"{" selected" if c == category else ""}>{esc(c)}</option>'
            for c in categories
        )
        filter_form = f"""<section><h2>Expenses</h2>
        <form class="row" method="get" action="/">
          <input type="hidden" name="month" value="{esc(month)}">
          <label>Category<select name="category">{cat_options}</select></label>
          <button type="submit">Filter</button>
        </form>"""
        if rows:
            trs = "".join(
                f"""<tr><td>{esc(r['spent_on'])}</td><td>{esc(r['title'])}</td>
                <td>{esc(r['category'])}</td><td class="num">{money(r['amount_cents'])}</td>
                <td><div class="actions">
                  <a class="btn secondary" href="/web/expenses/{r['id']}/edit">Edit</a>
                  <form method="post" action="/web/expenses/{r['id']}/delete">
                    <button class="danger" type="submit">Delete</button></form>
                </div></td></tr>"""
                for r in rows
            )
            listing = (filter_form + "<table><thead><tr><th>Date</th><th>Title</th>"
                       "<th>Category</th><th class='num'>Amount</th><th>Actions</th>"
                       f"</tr></thead><tbody>{trs}</tbody></table></section>")
        else:
            listing = filter_form + '<p class="empty">No expenses match.</p></section>'

        return page("Dashboard", cards + month_form + add_form + breakdown + listing)

    def clean_form(title, category, amount, spent_on):
        """Validate form fields; return (values, error_message)."""
        title, category = title.strip(), category.strip().lower()
        cents = parse_amount(amount)
        if not title or len(title) > 120:
            return None, "Title is required (max 120 characters)."
        if not category or len(category) > 40:
            return None, "Category is required (max 40 characters)."
        if cents is None:
            return None, "Amount must be a positive number with at most 2 decimals."
        try:
            spent = date.fromisoformat(spent_on)
        except ValueError:
            return None, "Date must be a valid calendar date."
        return (title, category, cents, spent.isoformat()), None

    @router.post("/web/expenses")
    def create_from_form(title: str = Form(...), category: str = Form(...),
                         amount: str = Form(...), spent_on: str = Form(...)):
        values, error = clean_form(title, category, amount, spent_on)
        if error:
            return error_page(error)
        with db() as conn:
            conn.execute(
                "INSERT INTO expenses(title, category, amount_cents, spent_on)"
                " VALUES (?,?,?,?)", values,
            )
        return RedirectResponse(f"/?month={values[3][:7]}", status_code=303)

    @router.get("/web/expenses/{expense_id}/edit", response_class=HTMLResponse)
    def edit_form(expense_id: int):
        with db() as conn:
            r = conn.execute("SELECT * FROM expenses WHERE id=?", (expense_id,)).fetchone()
        if r is None:
            return error_page("Expense not found.", 404)
        body = f"""<section><h2>Edit expense #{r['id']}</h2>
        <form class="row" method="post" action="/web/expenses/{r['id']}/edit">
          <label class="grow">Title
            <input name="title" required maxlength="120" value="{esc(r['title'])}"></label>
          <label>Category
            <input name="category" required maxlength="40" value="{esc(r['category'])}"></label>
          <label>Amount
            <input name="amount" required inputmode="decimal"
                   value="{r['amount_cents'] / 100:.2f}"></label>
          <label>Date<input type="date" name="spent_on" required
                             value="{esc(r['spent_on'])}"></label>
          <button type="submit">Save</button>
          <a class="btn secondary" href="/?month={esc(r['spent_on'][:7])}">Cancel</a>
        </form></section>"""
        return page("Edit expense", body)

    @router.post("/web/expenses/{expense_id}/edit")
    def edit_from_form(expense_id: int, title: str = Form(...),
                       category: str = Form(...), amount: str = Form(...),
                       spent_on: str = Form(...)):
        values, error = clean_form(title, category, amount, spent_on)
        if error:
            return error_page(error)
        with db() as conn:
            cur = conn.execute(
                "UPDATE expenses SET title=?, category=?, amount_cents=?, spent_on=?"
                " WHERE id=?", (*values, expense_id),
            )
        if cur.rowcount == 0:
            return error_page("Expense not found.", 404)
        return RedirectResponse(f"/?month={values[3][:7]}", status_code=303)

    @router.post("/web/expenses/{expense_id}/delete")
    def delete_from_form(expense_id: int):
        with db() as conn:
            row = conn.execute("SELECT spent_on FROM expenses WHERE id=?",
                               (expense_id,)).fetchone()
            if row is None:
                return error_page("Expense not found.", 404)
            conn.execute("DELETE FROM expenses WHERE id=?", (expense_id,))
            month = row["spent_on"][:7]
        return RedirectResponse(f"/?month={month}", status_code=303)

    return router
