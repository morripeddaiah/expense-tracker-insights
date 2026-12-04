---
title: FinPulse Expense Tracker
emoji: 💰
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# FinPulse — Expense Tracker & Budgeting Insights

A personal finance web application built with **FastAPI**, **SQLite**, and an interactive **Chart.js** dashboard. It tracks income and expenses, automates recurring transactions, monitors monthly category budgets, and surfaces actionable spending insights.

## Features

- **Transaction Ledger & Filtering**: Create, edit, delete, search, and filter transactions by type (`income` / `expense`) and category.
- **Interactive Analytics Dashboard**:
  - KPI summary cards (Monthly Income, Expenses, Net Savings, Savings Rate, Daily Average, Month-over-Month change).
  - 6-Month Cashflow Trend bar chart (Income vs. Expenses).
  - Category Expense Breakdown doughnut chart.
- **Automated Recurring Transactions**: Schedule `daily`, `weekly`, `monthly`, or `yearly` rules with automatic catch-up processing and pause/resume controls.
- **Monthly Category Budgets**: Set monthly spending caps per category with real-time utilization bars (`healthy`, `warning` >= 80%, `exceeded` >= 100%).
- **Actionable Insights Engine**: Generates human-readable alerts for budget overruns, month-over-month spending shifts, top categories, and savings rate.
- **CSV Export & Demo Seeding**: Export filtered transactions as CSV and reset/seed realistic 4-month sample data anytime.

## Tech Stack

- **Backend**: Python 3.12, FastAPI, Pydantic v2, SQLite
- **Frontend**: Vanilla JavaScript (ES6+), HTML5, CSS3, Chart.js
- **Testing**: Pytest + FastAPI `TestClient`

## Project Structure

```text
expense-tracker-insights/
├── app/
│   ├── __init__.py
│   ├── database.py      # SQLite schema & connection context manager
│   ├── main.py          # FastAPI routes & static dashboard serving
│   ├── models.py        # Pydantic request/response schemas
│   ├── seed.py          # Multi-month demo data generator
│   └── services.py      # CRUD, recurring scheduler, analytics & CSV export
├── static/
│   ├── index.html       # Responsive dashboard UI
│   ├── styles.css       # Dark FinTech styling
│   └── app.js           # API client, Chart.js rendering & UI state
├── tests/
│   └── test_api.py      # Automated API & business-logic test suite
├── requirements.txt
└── README.md
```

## Getting Started

1. **Create a virtual environment & install dependencies**

   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Run the application**

   ```bash
   uvicorn app.main:app --reload
   ```

   Open `http://127.0.0.1:8000` in your browser (Swagger API docs available at `http://127.0.0.1:8000/docs`).

3. **Run tests**

   ```bash
   pytest -v
   ```
