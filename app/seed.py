"""Seed realistic sample data for demos and first-time launch."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from app.database import get_connection


def _shift_month(anchor: date, delta_months: int, day: int) -> date:
    """Return a date shifted by delta_months, clamping day to the target month's length."""
    total_months = (anchor.year * 12 + (anchor.month - 1)) + delta_months
    year = total_months // 12
    month = (total_months % 12) + 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


def seed_sample_data(force: bool = False) -> dict[str, int]:
    """Populate realistic multi-month transactions, budgets, and recurring rules."""
    with get_connection() as conn:
        existing_count = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        if existing_count > 0 and not force:
            return {"inserted_transactions": 0, "inserted_budgets": 0, "inserted_recurring": 0}

        if force:
            conn.execute("DELETE FROM transactions")
            conn.execute("DELETE FROM budgets")
            conn.execute("DELETE FROM recurring_rules")

        today = date.today()
        sample_budgets = [
            ("Food & Dining", 8500.0),
            ("Groceries", 7000.0),
            ("Transport", 4000.0),
            ("Utilities", 3500.0),
            ("Entertainment", 3000.0),
            ("Shopping", 5000.0),
        ]
        conn.executemany(
            "INSERT INTO budgets (category, monthly_limit) VALUES (?, ?)",
            sample_budgets,
        )

        next_month_first = _shift_month(today, 1, 1)
        next_week = today + timedelta(days=5)
        recurring_rows = [
            ("Monthly Salary", 75000.0, "income", "Salary", "monthly", next_month_first.isoformat(), 1, "Primary paycheck"),
            ("Apartment Rent", 18000.0, "expense", "Housing", "monthly", next_month_first.isoformat(), 1, "Monthly rent transfer"),
            ("Cloud & AI Subscriptions", 1299.0, "expense", "Utilities", "monthly", _shift_month(today, 1, 10).isoformat(), 1, "Hosting & tools"),
            ("Weekend Groceries", 1450.0, "expense", "Groceries", "weekly", next_week.isoformat(), 1, "Weekly produce & staples"),
        ]
        conn.executemany(
            """
            INSERT INTO recurring_rules (title, amount, tx_type, category, frequency, next_run_date, active, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            recurring_rows,
        )

        tx_rows: list[tuple[str, float, str, str, str, str]] = []
        for offset in (-3, -2, -1, 0):
            salary_dt = _shift_month(today, offset, 1)
            if salary_dt <= today:
                tx_rows.append(("Monthly Salary", 75000.0, "income", "Salary", salary_dt.isoformat(), "Direct deposit"))
            rent_dt = _shift_month(today, offset, 3)
            if rent_dt <= today:
                tx_rows.append(("Apartment Rent", 18000.0, "expense", "Housing", rent_dt.isoformat(), "Monthly rent"))

            monthly_items = [
                ("Freelance API Project", 12000.0 + (offset * -1000), "income", "Freelance", 14, "Client milestone"),
                ("FreshMart Groceries", 2450.0 + (offset * 150), "expense", "Groceries", 6, "Weekly haul"),
                ("Organic Market", 1980.0, "expense", "Groceries", 18, "Household supplies"),
                ("Metro & Cab Commute", 1650.0, "expense", "Transport", 9, "Daily transit"),
                ("Cafe & Dinner Out", 2400.0 + (offset * -250), "expense", "Food & Dining", 12, "Team lunch & dinner"),
                ("Coffee & Snacks", 1320.0, "expense", "Food & Dining", 20, "Workday coffee"),
                ("Electricity & Fiber Bill", 2650.0, "expense", "Utilities", 11, "Monthly utilities"),
                ("Cinema & Streaming", 1490.0, "expense", "Entertainment", 16, "Weekend movie"),
                ("Tech Accessories", 2950.0 if offset == 0 else 1850.0, "expense", "Shopping", 19, "Desk setup"),
            ]
            for title, amt, tx_type, cat, day_num, note in monthly_items:
                dt = _shift_month(today, offset, day_num)
                if dt <= today:
                    tx_rows.append((title, float(amt), tx_type, cat, dt.isoformat(), note))

        conn.executemany(
            """
            INSERT INTO transactions (title, amount, tx_type, category, tx_date, notes)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            tx_rows,
        )

    return {
        "inserted_transactions": len(tx_rows),
        "inserted_budgets": len(sample_budgets),
        "inserted_recurring": len(recurring_rows),
    }
