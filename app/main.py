"""FastAPI entrypoint for the Expense Tracker & Budgeting App."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import services
from app.database import init_db
from app.models import (
    BudgetUpsert,
    RecurringRuleCreate,
    RecurringRuleToggle,
    TransactionCreate,
    TransactionUpdate,
)
from app.seed import seed_sample_data

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    seed_sample_data(force=False)
    services.process_due_recurring()
    yield


app = FastAPI(
    title="FinPulse — Expense Tracker & Budgeting API",
    description="Personal finance tracker with category budgets, recurring transactions, and spending insights.",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_dashboard() -> FileResponse:
    """Serve the single-page web dashboard."""
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/transactions")
def get_transactions(
    tx_type: Optional[str] = Query(default=None, pattern="^(expense|income)$"),
    category: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
):
    return services.list_transactions(
        tx_type=tx_type,
        category=category,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )


@app.post("/api/transactions", status_code=201)
def add_transaction(payload: TransactionCreate):
    return services.create_transaction(payload)


@app.patch("/api/transactions/{tx_id}")
def patch_transaction(tx_id: int, payload: TransactionUpdate):
    updated = services.update_transaction(tx_id, payload)
    if not updated:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return updated


@app.delete("/api/transactions/{tx_id}", status_code=204)
def remove_transaction(tx_id: int) -> Response:
    if not services.delete_transaction(tx_id):
        raise HTTPException(status_code=404, detail="Transaction not found")
    return Response(status_code=204)


@app.get("/api/transactions/export")
def export_csv(
    tx_type: Optional[str] = Query(default=None, pattern="^(expense|income)$"),
    category: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
) -> Response:
    rows = services.list_transactions(
        tx_type=tx_type,
        category=category,
        start_date=start_date,
        end_date=end_date,
        search=search,
    )
    csv_data = services.export_transactions_csv(rows)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="transactions_export.csv"'},
    )


@app.get("/api/budgets")
def get_budgets(month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$")):
    return services.list_budgets(month=month)


@app.put("/api/budgets")
def save_budget(payload: BudgetUpsert):
    return services.upsert_budget(payload)


@app.delete("/api/budgets/{budget_id}", status_code=204)
def remove_budget(budget_id: int) -> Response:
    if not services.delete_budget(budget_id):
        raise HTTPException(status_code=404, detail="Budget not found")
    return Response(status_code=204)


@app.get("/api/recurring")
def get_recurring_rules():
    return services.list_recurring_rules()


@app.post("/api/recurring", status_code=201)
def add_recurring_rule(payload: RecurringRuleCreate):
    return services.create_recurring_rule(payload)


@app.patch("/api/recurring/{rule_id}")
def set_recurring_state(rule_id: int, payload: RecurringRuleToggle):
    updated = services.toggle_recurring_rule(rule_id, payload.active)
    if not updated:
        raise HTTPException(status_code=404, detail="Recurring rule not found")
    return updated


@app.delete("/api/recurring/{rule_id}", status_code=204)
def remove_recurring_rule(rule_id: int) -> Response:
    if not services.delete_recurring_rule(rule_id):
        raise HTTPException(status_code=404, detail="Recurring rule not found")
    return Response(status_code=204)


@app.post("/api/recurring/process")
def run_recurring_processor(as_of: Optional[date] = None):
    created = services.process_due_recurring(as_of=as_of)
    return {"processed_count": len(created), "created_transactions": created}


@app.get("/api/analytics")
def get_analytics(month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$")):
    return services.get_analytics(month=month)


@app.post("/api/demo/reset")
def reset_demo_data():
    return seed_sample_data(force=True)
