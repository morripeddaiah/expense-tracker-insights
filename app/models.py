"""Pydantic request and response schemas for the Expense Tracker API."""

from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field

TransactionType = Literal["expense", "income"]
FrequencyType = Literal["daily", "weekly", "monthly", "yearly"]


class TransactionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    amount: float = Field(..., gt=0, le=10_000_000)
    tx_type: TransactionType
    category: str = Field(..., min_length=1, max_length=50)
    tx_date: date
    notes: str = Field(default="", max_length=500)


class TransactionUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    amount: Optional[float] = Field(default=None, gt=0, le=10_000_000)
    tx_type: Optional[TransactionType] = None
    category: Optional[str] = Field(default=None, min_length=1, max_length=50)
    tx_date: Optional[date] = None
    notes: Optional[str] = Field(default=None, max_length=500)


class TransactionOut(BaseModel):
    id: int
    title: str
    amount: float
    tx_type: TransactionType
    category: str
    tx_date: str
    notes: str
    recurring_id: Optional[int] = None
    created_at: str


class BudgetUpsert(BaseModel):
    category: str = Field(..., min_length=1, max_length=50)
    monthly_limit: float = Field(..., gt=0, le=10_000_000)


class BudgetStatusOut(BaseModel):
    id: int
    category: str
    monthly_limit: float
    spent: float
    remaining: float
    utilization_pct: float
    status: Literal["healthy", "warning", "exceeded"]


class RecurringRuleCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    amount: float = Field(..., gt=0, le=10_000_000)
    tx_type: TransactionType
    category: str = Field(..., min_length=1, max_length=50)
    frequency: FrequencyType
    next_run_date: date
    notes: str = Field(default="", max_length=500)


class RecurringRuleToggle(BaseModel):
    active: bool


class RecurringRuleOut(BaseModel):
    id: int
    title: str
    amount: float
    tx_type: TransactionType
    category: str
    frequency: FrequencyType
    next_run_date: str
    active: bool
    notes: str
    created_at: str
