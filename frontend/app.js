// app.js — talks to the Flask API at the same origin (no CORS needed
// since the backend serves this file directly). Vanilla JS on purpose:
// this project should run with zero build step, just `python3 app.py`.

const API_BASE = "/api";

const state = {
  token: localStorage.getItem("ledger_token") || null,
  user: JSON.parse(localStorage.getItem("ledger_user") || "null"),
};

// ---------------------------------------------------------------------
// API helper
// ---------------------------------------------------------------------

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (state.token) headers["Authorization"] = `Bearer ${state.token}`;

  const res = await fetch(API_BASE + path, { ...options, headers });
  const data = await res.json().catch(() => ({}));

  if (!res.ok) {
    if (res.status === 401 && state.token) {
      // token expired or account deleted elsewhere -- force back to login
      logout();
    }
    throw new Error(data.error || `Request failed (${res.status})`);
  }
  return data;
}

// ---------------------------------------------------------------------
// Toast
// ---------------------------------------------------------------------

let toastTimer = null;
function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
}

// ---------------------------------------------------------------------
// Auth screen wiring
// ---------------------------------------------------------------------

document.getElementById("toggle-to-signup").addEventListener("click", () => {
  document.getElementById("login-form").style.display = "none";
  document.getElementById("signup-form").style.display = "block";
  document.getElementById("toggle-to-signup-wrap").style.display = "none";
  document.getElementById("toggle-to-login-wrap").style.display = "inline";
});

document.getElementById("toggle-to-login").addEventListener("click", () => {
  document.getElementById("signup-form").style.display = "none";
  document.getElementById("login-form").style.display = "block";
  document.getElementById("toggle-to-login-wrap").style.display = "none";
  document.getElementById("toggle-to-signup-wrap").style.display = "inline";
});

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("login-error");
  errorEl.textContent = "";
  try {
    const data = await api("/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.getElementById("login-email").value,
        password: document.getElementById("login-password").value,
      }),
    });
    onAuthSuccess(data);
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

document.getElementById("signup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("signup-error");
  errorEl.textContent = "";
  try {
    const data = await api("/signup", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("signup-name").value,
        email: document.getElementById("signup-email").value,
        password: document.getElementById("signup-password").value,
      }),
    });
    onAuthSuccess(data);
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

function onAuthSuccess(data) {
  state.token = data.token;
  state.user = data.user;
  localStorage.setItem("ledger_token", state.token);
  localStorage.setItem("ledger_user", JSON.stringify(state.user));
  enterApp();
}

function logout() {
  state.token = null;
  state.user = null;
  localStorage.removeItem("ledger_token");
  localStorage.removeItem("ledger_user");
  document.getElementById("app").classList.remove("active");
  document.getElementById("auth-screen").style.display = "flex";
}

document.getElementById("logout-btn").addEventListener("click", logout);

// ---------------------------------------------------------------------
// Navigation
// ---------------------------------------------------------------------

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".view").forEach((v) => v.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`view-${btn.dataset.view}`).classList.add("active");
    if (btn.dataset.view === "dashboard") loadDashboard();
    if (btn.dataset.view === "budgets") loadBudgetsView();
  });
});

function enterApp() {
  document.getElementById("auth-screen").style.display = "none";
  document.getElementById("app").classList.add("active");
  document.getElementById("nav-user-name").textContent = state.user.name;
  document.getElementById("expense-date").value = new Date().toISOString().slice(0, 10);
  loadDashboard();
}

// ---------------------------------------------------------------------
// Dashboard
// ---------------------------------------------------------------------

const CATEGORY_ORDER = ["Food", "Transport", "Shopping", "Bills", "Entertainment", "Health", "Groceries", "Rent", "Other"];

function formatMoney(n) {
  return "₹" + Math.round(n).toLocaleString("en-IN");
}

async function loadDashboard() {
  try {
    const [insights, expenses] = await Promise.all([
      api("/insights"),
      api("/expenses"),
    ]);
    renderSummary(insights.summary);
    renderAlerts(insights.alerts);
    renderPatterns(insights.patterns, insights.summary.insufficient_history);
    renderSuggestions(insights.budget_suggestions);
    renderCategoryBars(expenses, insights.summary.month);
    renderLedger(expenses.slice(0, 10));
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderSummary(summary) {
  document.getElementById("summary-total").textContent = formatMoney(summary.total_spend);
  document.getElementById("summary-categories").textContent = summary.categories_tracked;
  document.getElementById("summary-alerts").textContent = summary.num_alerts;
  document.getElementById("dashboard-month-label").textContent = summary.month
    ? `Showing ${summary.month}`
    : "No expenses recorded yet";
}

function renderAlerts(alerts) {
  const el = document.getElementById("alerts-list");
  if (!alerts.length) {
    el.innerHTML = '<p class="empty-note">No budget alerts — you\'re within limits everywhere.</p>';
    return;
  }
  el.innerHTML = alerts.map((a) => `
    <div class="insight-row">
      <span class="insight-tag tag-${a.severity}">${a.severity}</span>
      <span class="insight-text">${escapeHtml(a.message)}</span>
    </div>
  `).join("");
}

function renderPatterns(patterns, insufficientHistory) {
  const el = document.getElementById("patterns-list");
  if (insufficientHistory) {
    el.innerHTML = '<p class="empty-note">Keep logging — patterns unlock once you have 2 months of history.</p>';
    return;
  }
  if (!patterns.length) {
    el.innerHTML = '<p class="empty-note">No notable swings this month.</p>';
    return;
  }
  el.innerHTML = patterns.map((p) => `
    <div class="insight-row">
      <span class="insight-tag tag-${p.type === 'new_spending' ? 'new' : p.type}">${p.type.replace('_', ' ')}</span>
      <span class="insight-text">${escapeHtml(p.message)}</span>
    </div>
  `).join("");
}

function renderSuggestions(suggestions) {
  const el = document.getElementById("suggestions-list");
  if (!suggestions.length) {
    el.innerHTML = '<p class="empty-note">Add a few expenses to get suggestions.</p>';
    return;
  }
  el.innerHTML = suggestions.map((s) => `
    <div class="insight-row">
      <span class="insight-tag tag-${s.confidence}">${s.confidence}</span>
      <span class="insight-text">${escapeHtml(s.message)}</span>
    </div>
  `).join("");
}

function renderCategoryBars(expenses, month) {
  const el = document.getElementById("category-bars");
  const totals = {};
  expenses.forEach((e) => {
    if (month && !e.date.startsWith(month)) return;
    totals[e.category] = (totals[e.category] || 0) + e.amount;
  });
  const entries = Object.entries(totals).sort((a, b) => b[1] - a[1]);
  if (!entries.length) {
    el.innerHTML = '<p class="empty-note">No expenses recorded yet.</p>';
    return;
  }
  const max = Math.max(...entries.map((e) => e[1]));
  el.innerHTML = entries.map(([cat, amt]) => `
    <div class="category-bar-row">
      <span class="category-bar-label">${escapeHtml(cat)}</span>
      <span class="category-bar-track"><span class="category-bar-fill" style="width:${(amt / max * 100).toFixed(0)}%"></span></span>
      <span class="category-bar-amount">${formatMoney(amt)}</span>
    </div>
  `).join("");
}

function renderLedger(expenses) {
  const el = document.getElementById("ledger-list");
  if (!expenses.length) {
    el.innerHTML = '<p class="empty-note">Nothing recorded yet — add your first expense.</p>';
    return;
  }
  el.innerHTML = expenses.map((e) => `
    <div class="ledger-row">
      <span class="ledger-date">${e.date}</span>
      <span class="ledger-desc">${escapeHtml(e.description || "(no description)")}</span>
      <span class="category-badge">${escapeHtml(e.category)}</span>
      <span class="ledger-amount">${formatMoney(e.amount)}</span>
      <button class="ledger-delete" title="Delete entry" data-id="${e.id}">&times;</button>
    </div>
  `).join("");

  el.querySelectorAll(".ledger-delete").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/expenses/${btn.dataset.id}`, { method: "DELETE" });
        showToast("Entry deleted");
        loadDashboard();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str;
  return div.innerHTML;
}

// ---------------------------------------------------------------------
// Add Expense
// ---------------------------------------------------------------------

let categorizeDebounce = null;
document.getElementById("expense-description").addEventListener("input", (e) => {
  const suggestionEl = document.getElementById("category-suggestion");
  const description = e.target.value.trim();
  clearTimeout(categorizeDebounce);
  if (!description) {
    suggestionEl.style.display = "none";
    return;
  }
  // Light client-side preview only -- the real categorization (and the
  // record of it) happens server-side when the expense is actually saved.
  suggestionEl.style.display = "block";
  suggestionEl.textContent = "The model will suggest a category when you save — pick one below to override it.";
});

document.getElementById("expense-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("expense-error");
  errorEl.textContent = "";
  try {
    const payload = {
      amount: document.getElementById("expense-amount").value,
      description: document.getElementById("expense-description").value,
      date: document.getElementById("expense-date").value,
      category: document.getElementById("expense-category").value,
    };
    const result = await api("/expenses", { method: "POST", body: JSON.stringify(payload) });
    const confidencePct = Math.round(result.confidence * 100);
    showToast(
      payload.category
        ? `Saved — filed under ${result.category}`
        : `Saved — auto-filed under ${result.category} (${confidencePct}% confidence)`
    );
    e.target.reset();
    document.getElementById("expense-date").value = new Date().toISOString().slice(0, 10);
    document.getElementById("category-suggestion").style.display = "none";
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

// ---------------------------------------------------------------------
// Budgets
// ---------------------------------------------------------------------

async function loadBudgetsView() {
  try {
    const [budgets, expenses] = await Promise.all([api("/budgets"), api("/expenses")]);
    renderBudgetsList(budgets, expenses);
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderBudgetsList(budgets, expenses) {
  const el = document.getElementById("budgets-list");
  if (!budgets.length) {
    el.innerHTML = '<p class="empty-note">No budgets set yet — add one below.</p>';
    return;
  }
  const currentMonth = new Date().toISOString().slice(0, 7);
  el.innerHTML = budgets.map((b) => {
    const spent = expenses
      .filter((e) => e.category === b.category && e.date.startsWith(currentMonth))
      .reduce((sum, e) => sum + e.amount, 0);
    const pct = Math.min((spent / b.limit) * 100, 100);
    let status = "ok";
    if (spent >= b.limit) status = "exceeded";
    else if (spent >= b.limit * 0.9) status = "warning";
    return `
      <div class="budget-card">
        <div class="budget-card-top">
          <span class="budget-category">${escapeHtml(b.category)}</span>
          <span class="budget-numbers">${formatMoney(spent)} / ${formatMoney(b.limit)}</span>
        </div>
        <div class="budget-track"><div class="budget-fill ${status}" style="width:${pct}%"></div></div>
      </div>
    `;
  }).join("");
}

document.getElementById("budget-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("budget-error");
  errorEl.textContent = "";
  try {
    await api("/budgets", {
      method: "POST",
      body: JSON.stringify({
        category: document.getElementById("budget-category").value,
        limit: document.getElementById("budget-limit").value,
      }),
    });
    showToast("Budget saved");
    e.target.reset();
    loadBudgetsView();
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

// ---------------------------------------------------------------------
// Import
// ---------------------------------------------------------------------

document.getElementById("import-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errorEl = document.getElementById("import-error");
  const resultEl = document.getElementById("import-result");
  errorEl.textContent = "";
  resultEl.textContent = "";
  try {
    const csvText = document.getElementById("import-csv").value;
    const result = await api("/import/csv", { method: "POST", body: JSON.stringify({ csv_text: csvText }) });
    resultEl.textContent = `Imported ${result.imported} entries` + (result.skipped ? `, skipped ${result.skipped} unparseable row(s).` : ".");
    showToast(`Imported ${result.imported} entries`);
    e.target.reset();
  } catch (err) {
    errorEl.textContent = err.message;
  }
});

// ---------------------------------------------------------------------
// Account
// ---------------------------------------------------------------------

document.getElementById("delete-account-btn").addEventListener("click", async () => {
  if (!confirm("This permanently deletes your account and all expense/budget data. Continue?")) return;
  try {
    await api("/account", { method: "DELETE" });
    showToast("Account deleted");
    logout();
  } catch (err) {
    showToast(err.message, true);
  }
});

// ---------------------------------------------------------------------
// Boot
// ---------------------------------------------------------------------

if (state.token && state.user) {
  enterApp();
} else {
  document.getElementById("auth-screen").style.display = "flex";
}
