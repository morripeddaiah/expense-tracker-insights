const state = {
  month: new Date().toISOString().slice(0, 7),
  trendChart: null,
  categoryChart: null,
};

const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 2,
});

function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3000);
}

async function api(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) return null;
  return res.json();
}

function buildFilterParams() {
  const params = new URLSearchParams();
  const search = document.getElementById("filterSearch").value.trim();
  const txType = document.getElementById("filterType").value;
  const category = document.getElementById("filterCategory").value.trim();
  if (search) params.set("search", search);
  if (txType) params.set("tx_type", txType);
  if (category) params.set("category", category);
  return params;
}

async function refreshAll() {
  await Promise.all([loadAnalytics(), loadTransactions(), loadRecurring()]);
}

async function loadAnalytics() {
  const data = await api(`/api/analytics?month=${encodeURIComponent(state.month)}`);
  const s = data.summary;

  document.getElementById("kpiIncome").textContent = inr.format(s.income);
  document.getElementById("kpiExpenses").textContent = inr.format(s.expenses);
  const savingsEl = document.getElementById("kpiSavings");
  savingsEl.textContent = inr.format(s.net_savings);
  savingsEl.className = `kpi-value ${s.net_savings >= 0 ? "positive" : "negative"}`;

  document.getElementById("kpiSavingsRate").textContent = `${s.savings_rate_pct}%`;
  document.getElementById("kpiTxCount").textContent = `${s.transaction_count} transactions`;
  document.getElementById("kpiDailyAvg").textContent = `Daily avg: ${inr.format(s.daily_average_expense)}`;

  const momText =
    s.mom_expense_change_pct === null
      ? "vs last month: No prior baseline"
      : `vs last month: ${s.mom_expense_change_pct > 0 ? "+" : ""}${s.mom_expense_change_pct}%`;
  document.getElementById("kpiMomChange").textContent = momText;
  document.getElementById("breakdownMonthBadge").textContent = data.month;

  renderInsights(data.insights);
  renderBudgets(data.budgets);
  renderCharts(data.monthly_trend, data.category_breakdown);
}

function renderInsights(insights) {
  const ul = document.getElementById("insightsList");
  ul.innerHTML = insights
    .map(
      (item) =>
        `<li class="insight-item ${escapeHtml(item.level)}">${escapeHtml(item.message)}</li>`
    )
    .join("");
}

function renderBudgets(budgets) {
  const container = document.getElementById("budgetsList");
  if (!budgets.length) {
    container.innerHTML = `<p class="kpi-sub">No category budgets set yet.</p>`;
    return;
  }
  container.innerHTML = budgets
    .map((b) => {
      const pctWidth = Math.min(b.utilization_pct, 100);
      return `
        <div class="budget-item">
          <div class="budget-top">
            <strong>${escapeHtml(b.category)}</strong>
            <span>${inr.format(b.spent)} / ${inr.format(b.monthly_limit)} (${b.utilization_pct}%)</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill ${escapeHtml(b.status)}" style="width:${pctWidth}%"></div>
          </div>
          <div class="budget-meta">
            <span>${b.remaining >= 0 ? `Remaining: ${inr.format(b.remaining)}` : `Over by ${inr.format(Math.abs(b.remaining))}`}</span>
            <button class="btn btn-danger-sm" onclick="deleteBudget(${b.id})">Remove</button>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderCharts(trend, breakdown) {
  if (typeof window.Chart === "undefined") return;

  const trendCtx = document.getElementById("trendChart").getContext("2d");
  if (state.trendChart) state.trendChart.destroy();
  state.trendChart = new Chart(trendCtx, {
    type: "bar",
    data: {
      labels: trend.map((t) => t.month),
      datasets: [
        {
          label: "Income",
          data: trend.map((t) => t.income),
          backgroundColor: "rgba(34, 197, 94, 0.75)",
          borderRadius: 6,
        },
        {
          label: "Expenses",
          data: trend.map((t) => t.expenses),
          backgroundColor: "rgba(239, 68, 68, 0.75)",
          borderRadius: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { labels: { color: "#cbd5e1" } } },
      scales: {
        x: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.08)" } },
        y: { ticks: { color: "#94a3b8" }, grid: { color: "rgba(148,163,184,0.08)" } },
      },
    },
  });

  const catCtx = document.getElementById("categoryChart").getContext("2d");
  if (state.categoryChart) state.categoryChart.destroy();
  const palette = ["#38bdf8", "#818cf8", "#f472b6", "#fbbf24", "#34d399", "#fb7185", "#a78bfa"];
  state.categoryChart = new Chart(catCtx, {
    type: "doughnut",
    data: {
      labels: breakdown.length ? breakdown.map((c) => c.category) : ["No Expenses"],
      datasets: [
        {
          data: breakdown.length ? breakdown.map((c) => c.total) : [1],
          backgroundColor: breakdown.length ? palette : ["#1e293b"],
          borderColor: "#111827",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { position: "bottom", labels: { color: "#cbd5e1", boxWidth: 12 } },
      },
    },
  });
}

async function loadTransactions() {
  const params = buildFilterParams();
  const rows = await api(`/api/transactions?${params.toString()}`);
  const tbody = document.getElementById("txTableBody");

  if (!rows.length) {
    tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:#94a3b8;">No matching transactions.</td></tr>`;
    return;
  }

  tbody.innerHTML = rows
    .map(
      (tx) => `
      <tr>
        <td>${escapeHtml(tx.tx_date)}</td>
        <td><strong>${escapeHtml(tx.title)}</strong>${tx.recurring_id ? ' <span class="badge">Auto</span>' : ""}</td>
        <td>${escapeHtml(tx.category)}</td>
        <td><span class="pill ${escapeHtml(tx.tx_type)}">${escapeHtml(tx.tx_type)}</span></td>
        <td class="num ${tx.tx_type === "income" ? "positive" : "negative"}">
          ${tx.tx_type === "income" ? "+" : "-"}${inr.format(tx.amount)}
        </td>
        <td>${escapeHtml(tx.notes || "—")}</td>
        <td class="num"><button class="btn btn-danger-sm" onclick="deleteTransaction(${tx.id})">Delete</button></td>
      </tr>
    `
    )
    .join("");
}

async function loadRecurring() {
  const rules = await api("/api/recurring");
  const container = document.getElementById("recurringList");
  if (!rules.length) {
    container.innerHTML = `<p class="kpi-sub">No recurring rules configured.</p>`;
    return;
  }
  container.innerHTML = rules
    .map(
      (r) => `
      <div class="recurring-item">
        <div class="recurring-top">
          <strong>${escapeHtml(r.title)}</strong>
          <span>${inr.format(r.amount)} (${escapeHtml(r.frequency)})</span>
        </div>
        <div class="recurring-meta">
          <span>${escapeHtml(r.category)} • Next: ${escapeHtml(r.next_run_date)}</span>
          <div>
            <button class="btn btn-secondary btn-sm" onclick="toggleRecurring(${r.id}, ${!r.active})">
              ${r.active ? "Pause" : "Resume"}
            </button>
            <button class="btn btn-danger-sm" onclick="deleteRecurring(${r.id})">Del</button>
          </div>
        </div>
      </div>
    `
    )
    .join("");
}

window.deleteTransaction = async (id) => {
  await api(`/api/transactions/${id}`, { method: "DELETE" });
  showToast("Transaction deleted");
  await refreshAll();
};

window.deleteBudget = async (id) => {
  await api(`/api/budgets/${id}`, { method: "DELETE" });
  showToast("Budget removed");
  await loadAnalytics();
};

window.toggleRecurring = async (id, active) => {
  await api(`/api/recurring/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ active }),
  });
  showToast(active ? "Recurring rule resumed" : "Recurring rule paused");
  await loadRecurring();
};

window.deleteRecurring = async (id) => {
  await api(`/api/recurring/${id}`, { method: "DELETE" });
  showToast("Recurring rule deleted");
  await loadRecurring();
};

document.addEventListener("DOMContentLoaded", () => {
  const todayStr = new Date().toISOString().slice(0, 10);
  document.getElementById("monthPicker").value = state.month;
  document.getElementById("txDate").value = todayStr;
  document.getElementById("recNextDate").value = todayStr;

  document.getElementById("monthPicker").addEventListener("change", (e) => {
    state.month = e.target.value || state.month;
    loadAnalytics();
  });

  document.getElementById("txForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/transactions", {
      method: "POST",
      body: JSON.stringify({
        tx_type: document.getElementById("txType").value,
        tx_date: document.getElementById("txDate").value,
        title: document.getElementById("txTitle").value,
        amount: Number(document.getElementById("txAmount").value),
        category: document.getElementById("txCategory").value,
        notes: document.getElementById("txNotes").value,
      }),
    });
    e.target.reset();
    document.getElementById("txDate").value = todayStr;
    showToast("Transaction saved");
    await refreshAll();
  });

  document.getElementById("budgetForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/budgets", {
      method: "PUT",
      body: JSON.stringify({
        category: document.getElementById("budgetCategory").value,
        monthly_limit: Number(document.getElementById("budgetLimit").value),
      }),
    });
    e.target.reset();
    showToast("Monthly budget saved");
    await loadAnalytics();
  });

  document.getElementById("recurringForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/recurring", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("recTitle").value,
        amount: Number(document.getElementById("recAmount").value),
        tx_type: document.getElementById("recType").value,
        frequency: document.getElementById("recFreq").value,
        category: document.getElementById("recCategory").value,
        next_run_date: document.getElementById("recNextDate").value,
      }),
    });
    e.target.reset();
    document.getElementById("recNextDate").value = todayStr;
    showToast("Recurring rule added");
    await loadRecurring();
  });

  document.getElementById("processRecurringBtn").addEventListener("click", async () => {
    const res = await api("/api/recurring/process", { method: "POST" });
    showToast(`Processed ${res.processed_count} due recurring transaction(s)`);
    await refreshAll();
  });

  document.getElementById("exportCsvBtn").addEventListener("click", () => {
    const params = buildFilterParams();
    window.location.href = `/api/transactions/export?${params.toString()}`;
  });

  document.getElementById("resetDemoBtn").addEventListener("click", async () => {
    await api("/api/demo/reset", { method: "POST" });
    showToast("Sample dataset restored");
    await refreshAll();
  });

  ["filterSearch", "filterType", "filterCategory"].forEach((id) => {
    document.getElementById(id).addEventListener("input", () => loadTransactions());
  });

  refreshAll().catch((err) => showToast(`Error: ${err.message}`));
});
