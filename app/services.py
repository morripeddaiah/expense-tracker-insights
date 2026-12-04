"""Core business logic for transactions, budgets, recurring rules, and insights."""

from __future__ import annotations

import calendar
import csv
import io
from datetime import date, timedelta
from typing import Any, Optional

from app.database import get_connection
from app.models import (
    BudgetUpsert,
    RecurringRuleCreate,
    TransactionCreate,
    TransactionUpdate,
)


def _advance_date(current: date, frequency: str) -> date:
    """Compute the next occurrence date for a recurring rule."""
    if frequency == "daily":
        return current + timedelta(days=1)
    if frequency == "weekly":
        return current + timedelta(weeks=1)
    if frequency == "monthly":
        year = current.year + (current.month // 12)
        month = (current.month % 12) + 1
        last_day = calendar.monthrange(year, month)[1]
        return date(year, month, min(current.day, last_day))
    if frequency == "yearly":
        year = current.year + 1
        last_day = calendar.monthrange(year, current.month)[1]
        return date(year, current.month, min(current.day, last_day))
    raise ValueError(f"Unsupported frequency: {frequency}")


def _previous_month(month_str: str) -> str:
    """Return YYYY-MM for the month preceding month_str."""
    year, month = map(int, month_str.split("-"))
    if month == 1:
        return f"{year - 1:04d}-12"
    return f"{year:04d}-{month - 1:02d}"


def _recent_months(anchor_month: str, count: int = 6) -> list[str]:
    """Return a chronological list of `count` YYYY-MM strings ending at anchor_month."""
    months = [anchor_month]
    cur = anchor_month
    for _ in range(count - 1):
        cur = _previous_month(cur)
        months.append(cur)
    months.reverse()
    return months


def list_transactions(
    tx_type: Optional[str] = None,
    category: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    search: Optional[str] = None,
) -> list[dict[str, Any]]:
    """Return transactions matching optional filter criteria, newest first."""
    clauses: list[str] = []
    params: list[Any] = []

    if tx_type:
        clauses.append("tx_type = ?")
        params.append(tx_type)
    if category:
        clauses.append("LOWER(category) = LOWER(?)")
        params.append(category.strip())
    if start_date:
        clauses.append("tx_date >= ?")
        params.append(start_date)
    if end_date:
        clauses.append("tx_date <= ?")
        params.append(end_date)
    if search:
        clauses.append("(LOWER(title) LIKE LOWER(?) OR LOWER(notes) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?))")
        term = f"%{search.strip()}%"
        params.extend([term, term, term])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"SELECT * FROM transactions {where_sql} ORDER BY tx_date DESC, id DESC"

    with get_connection() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def create_transaction(payload: TransactionCreate, recurring_id: Optional[int] = None) -> dict[str, Any]:
    """Insert a new transaction and return the created record."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO transactions (title, amount, tx_type, category, tx_date, notes, recurring_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title.strip(),
                round(payload.amount, 2),
                payload.tx_type,
                payload.category.strip(),
                payload.tx_date.isoformat(),
                payload.notes.strip(),
                recurring_id,
            ),
        )
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return dict(row)


def update_transaction(tx_id: int, payload: TransactionUpdate) -> Optional[dict[str, Any]]:
    """Update fields on an existing transaction; return None if not found."""
    updates: list[str] = []
    params: list[Any] = []
    data = payload.model_dump(exclude_unset=True)

    for key, value in data.items():
        if value is None:
            continue
        if key == "tx_date":
            updates.append("tx_date = ?")
            params.append(value.isoformat())
        elif key == "amount":
            updates.append("amount = ?")
            params.append(round(float(value), 2))
        elif isinstance(value, str):
            updates.append(f"{key} = ?")
            params.append(value.strip())
        else:
            updates.append(f"{key} = ?")
            params.append(value)

    with get_connection() as conn:
        existing = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
        if not existing:
            return None
        if updates:
            params.append(tx_id)
            conn.execute(f"UPDATE transactions SET {', '.join(updates)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    return dict(row)


def delete_transaction(tx_id: int) -> bool:
    """Delete a transaction by ID and return whether a row was removed."""
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM transactions WHERE id = ?", (tx_id,))
    return cur.rowcount > 0


def export_transactions_csv(transactions: list[dict[str, Any]]) -> str:
    """Serialize transactions into CSV format."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["ID", "Date", "Type", "Category", "Title", "Amount", "Notes", "RecurringRuleID"])
    for tx in transactions:
        writer.writerow(
            [
                tx["id"],
                tx["tx_date"],
                tx["tx_type"],
                tx["category"],
                tx["title"],
                f"{tx['amount']:.2f}",
                tx["notes"],
                tx["recurring_id"] or "",
            ]
        )
    return buf.getvalue()


def list_budgets(month: Optional[str] = None) -> list[dict[str, Any]]:
    """Return all category budgets with current-month spending utilization."""
    target_month = month or date.today().strftime("%Y-%m")
    with get_connection() as conn:
        budgets = conn.execute("SELECT * FROM budgets ORDER BY category ASC").fetchall()
        spend_rows = conn.execute(
            """
            SELECT LOWER(category) AS cat_key, COALESCE(SUM(amount), 0) AS spent
            FROM transactions
            WHERE tx_type = 'expense' AND substr(tx_date, 1, 7) = ?
            GROUP BY LOWER(category)
            """,
            (target_month,),
        ).fetchall()

    spend_map = {row["cat_key"]: float(row["spent"]) for row in spend_rows}
    results: list[dict[str, Any]] = []
    for b in budgets:
        limit = float(b["monthly_limit"])
        spent = round(spend_map.get(b["category"].lower(), 0.0), 2)
        remaining = round(limit - spent, 2)
        utilization_pct = round((spent / limit) * 100, 1) if limit > 0 else 0.0
        if utilization_pct >= 100:
            status = "exceeded"
        elif utilization_pct >= 80:
            status = "warning"
        else:
            status = "healthy"
        results.append(
            {
                "id": b["id"],
                "category": b["category"],
                "monthly_limit": round(limit, 2),
                "spent": spent,
                "remaining": remaining,
                "utilization_pct": utilization_pct,
                "status": status,
            }
        )
    return results


def upsert_budget(payload: BudgetUpsert) -> dict[str, Any]:
    """Create or update a monthly category budget."""
    category = payload.category.strip()
    limit = round(payload.monthly_limit, 2)
    with get_connection() as conn:
        existing = conn.execute(
            "SELECT id FROM budgets WHERE LOWER(category) = LOWER(?)", (category,)
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE budgets SET category = ?, monthly_limit = ?, updated_at = datetime('now') WHERE id = ?",
                (category, limit, existing["id"]),
            )
            budget_id = existing["id"]
        else:
            cur = conn.execute(
                "INSERT INTO budgets (category, monthly_limit) VALUES (?, ?)",
                (category, limit),
            )
            budget_id = cur.lastrowid

    all_budgets = list_budgets()
    return next(b for b in all_budgets if b["id"] == budget_id)


def delete_budget(budget_id: int) -> bool:
    """Delete a budget rule by ID."""
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM budgets WHERE id = ?", (budget_id,))
    return cur.rowcount > 0


def list_recurring_rules() -> list[dict[str, Any]]:
    """Return all recurring transaction rules."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM recurring_rules ORDER BY next_run_date ASC, id DESC").fetchall()
    return [{**dict(r), "active": bool(r["active"])} for r in rows]


def create_recurring_rule(payload: RecurringRuleCreate) -> dict[str, Any]:
    """Create a recurring rule."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO recurring_rules (title, amount, tx_type, category, frequency, next_run_date, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.title.strip(),
                round(payload.amount, 2),
                payload.tx_type,
                payload.category.strip(),
                payload.frequency,
                payload.next_run_date.isoformat(),
                payload.notes.strip(),
            ),
        )
        row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {**dict(row), "active": bool(row["active"])}


def toggle_recurring_rule(rule_id: int, active: bool) -> Optional[dict[str, Any]]:
    """Pause or resume a recurring rule."""
    with get_connection() as conn:
        cur = conn.execute("UPDATE recurring_rules SET active = ? WHERE id = ?", (int(active), rule_id))
        if cur.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM recurring_rules WHERE id = ?", (rule_id,)).fetchone()
    return {**dict(row), "active": bool(row["active"])}


def delete_recurring_rule(rule_id: int) -> bool:
    """Delete a recurring rule by ID."""
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM recurring_rules WHERE id = ?", (rule_id,))
    return cur.rowcount > 0


def process_due_recurring(as_of: Optional[date] = None) -> list[dict[str, Any]]:
    """Generate transactions for all active recurring rules whose next_run_date <= as_of."""
    cutoff = as_of or date.today()
    generated: list[dict[str, Any]] = []

    with get_connection() as conn:
        rules = conn.execute(
            "SELECT * FROM recurring_rules WHERE active = 1 AND next_run_date <= ?",
            (cutoff.isoformat(),),
        ).fetchall()

        for rule in rules:
            next_dt = date.fromisoformat(rule["next_run_date"])
            steps = 0
            while next_dt <= cutoff and steps < 3650:
                cur = conn.execute(
                    """
                    INSERT INTO transactions (title, amount, tx_type, category, tx_date, notes, recurring_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rule["title"],
                        round(float(rule["amount"]), 2),
                        rule["tx_type"],
                        rule["category"],
                        next_dt.isoformat(),
                        rule["notes"] or f"Auto-generated ({rule['frequency']})",
                        rule["id"],
                    ),
                )
                created = conn.execute("SELECT * FROM transactions WHERE id = ?", (cur.lastrowid,)).fetchone()
                generated.append(dict(created))
                next_dt = _advance_date(next_dt, rule["frequency"])
                steps += 1

            conn.execute(
                "UPDATE recurring_rules SET next_run_date = ? WHERE id = ?",
                (next_dt.isoformat(), rule["id"]),
            )

    return generated


def get_analytics(month: Optional[str] = None) -> dict[str, Any]:
    """Compute monthly summary KPIs, category breakdown, 6-month trend, budgets, and insights."""
    target_month = month or date.today().strftime("%Y-%m")
    prev_month = _previous_month(target_month)
    trend_months = _recent_months(target_month, count=6)

    with get_connection() as conn:
        totals_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount ELSE 0 END), 0) AS income,
                COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount ELSE 0 END), 0) AS expenses,
                COUNT(*) AS tx_count
            FROM transactions
            WHERE substr(tx_date, 1, 7) = ?
            """,
            (target_month,),
        ).fetchone()

        prev_row = conn.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS prev_expenses
            FROM transactions
            WHERE tx_type = 'expense' AND substr(tx_date, 1, 7) = ?
            """,
            (prev_month,),
        ).fetchone()

        category_rows = conn.execute(
            """
            SELECT category, COALESCE(SUM(amount), 0) AS total, COUNT(*) AS count
            FROM transactions
            WHERE tx_type = 'expense' AND substr(tx_date, 1, 7) = ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (target_month,),
        ).fetchall()

        placeholders = ",".join("?" for _ in trend_months)
        trend_rows = conn.execute(
            f"""
            SELECT
                substr(tx_date, 1, 7) AS ym,
                COALESCE(SUM(CASE WHEN tx_type = 'income' THEN amount ELSE 0 END), 0) AS income,
                COALESCE(SUM(CASE WHEN tx_type = 'expense' THEN amount ELSE 0 END), 0) AS expenses
            FROM transactions
            WHERE substr(tx_date, 1, 7) IN ({placeholders})
            GROUP BY substr(tx_date, 1, 7)
            """,
            trend_months,
        ).fetchall()

    income = round(float(totals_row["income"]), 2)
    expenses = round(float(totals_row["expenses"]), 2)
    net_savings = round(income - expenses, 2)
    savings_rate = round((net_savings / income) * 100, 1) if income > 0 else 0.0
    prev_expenses = round(float(prev_row["prev_expenses"]), 2)

    mom_change_pct: Optional[float] = None
    if prev_expenses > 0:
        mom_change_pct = round(((expenses - prev_expenses) / prev_expenses) * 100, 1)

    year, mon = map(int, target_month.split("-"))
    days_in_month = calendar.monthrange(year, mon)[1]
    today = date.today()
    elapsed_days = today.day if target_month == today.strftime("%Y-%m") else days_in_month
    daily_avg = round(expenses / max(elapsed_days, 1), 2)

    category_breakdown = [
        {
            "category": row["category"],
            "total": round(float(row["total"]), 2),
            "count": int(row["count"]),
            "share_pct": round((float(row["total"]) / expenses) * 100, 1) if expenses > 0 else 0.0,
        }
        for row in category_rows
    ]

    trend_lookup = {row["ym"]: row for row in trend_rows}
    monthly_trend = [
        {
            "month": ym,
            "income": round(float(trend_lookup[ym]["income"]), 2) if ym in trend_lookup else 0.0,
            "expenses": round(float(trend_lookup[ym]["expenses"]), 2) if ym in trend_lookup else 0.0,
        }
        for ym in trend_months
    ]

    budgets = list_budgets(target_month)
    insights = _build_insights(
        target_month=target_month,
        income=income,
        expenses=expenses,
        savings_rate=savings_rate,
        mom_change_pct=mom_change_pct,
        category_breakdown=category_breakdown,
        budgets=budgets,
    )

    return {
        "month": target_month,
        "summary": {
            "income": income,
            "expenses": expenses,
            "net_savings": net_savings,
            "savings_rate_pct": savings_rate,
            "mom_expense_change_pct": mom_change_pct,
            "daily_average_expense": daily_avg,
            "transaction_count": int(totals_row["tx_count"]),
        },
        "category_breakdown": category_breakdown,
        "monthly_trend": monthly_trend,
        "budgets": budgets,
        "insights": insights,
    }


def _build_insights(
    target_month: str,
    income: float,
    expenses: float,
    savings_rate: float,
    mom_change_pct: Optional[float],
    category_breakdown: list[dict[str, Any]],
    budgets: list[dict[str, Any]],
) -> list[dict[str, str]]:
    """Generate human-readable spending and budgeting insights."""
    insights: list[dict[str, str]] = []

    if mom_change_pct is not None:
        if mom_change_pct > 10:
            insights.append(
                {
                    "level": "warning",
                    "message": f"Expenses in {target_month} are up {mom_change_pct:.1f}% compared to last month.",
                }
            )
        elif mom_change_pct < -5:
            insights.append(
                {
                    "level": "positive",
                    "message": f"Great discipline: spending dropped {abs(mom_change_pct):.1f}% compared to last month.",
                }
            )

    if category_breakdown:
        top = category_breakdown[0]
        insights.append(
            {
                "level": "info",
                "message": f"Top spending category is {top['category']} at ₹{top['total']:,.2f} ({top['share_pct']}% of expenses).",
            }
        )

    for b in budgets:
        if b["status"] == "exceeded":
            insights.append(
                {
                    "level": "danger",
                    "message": f"{b['category']} budget exceeded ({b['utilization_pct']}% used: ₹{b['spent']:,.2f} / ₹{b['monthly_limit']:,.2f}).",
                }
            )
        elif b["status"] == "warning":
            insights.append(
                {
                    "level": "warning",
                    "message": f"{b['category']} is nearing its monthly cap ({b['utilization_pct']}% used).",
                }
            )

    if income > 0:
        if savings_rate >= 25:
            insights.append(
                {
                    "level": "positive",
                    "message": f"Strong savings rate of {savings_rate}% this month.",
                }
            )
        elif savings_rate < 0:
            insights.append(
                {
                    "level": "danger",
                    "message": "Monthly expenses exceed recorded income — consider trimming discretionary categories.",
                }
            )

    if not insights and expenses == 0 and income == 0:
        insights.append(
            {
                "level": "info",
                "message": "No transactions recorded for this month yet. Add an entry or load sample data to see insights.",
            }
        )

    return insights
