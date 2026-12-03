const API = "/api/environments";
const rowsEl = document.getElementById("environment-rows");
const stateFilter = document.getElementById("state-filter");
const searchInput = document.getElementById("search-input");
const statePanel = document.getElementById("state-panel");
const riskPanel = document.getElementById("risk-panel");
const riskButton = document.getElementById("generate-risk");
let sortBy = "state";
let sortOrder = "asc";
let timer;
let toastTimer;
let inFlight = false;

function fmtMoney(n) { return "$" + Number(n).toFixed(2); }
function duration(seconds) {
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m`;
  const hours = Math.floor(minutes / 60);
  return `${hours}h ${String(minutes % 60).padStart(2, "0")}m`;
}
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;","\"":"&quot;","'":"&#39;"}[c]));
}
function showToast(message, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.className = `toast show${isError ? " error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.className = "toast"; }, 3000);
}
function setLoading() {
  document.getElementById("last-updated").textContent = "Updating…";
  if (!rowsEl.children.length) {
    statePanel.hidden = false;
    statePanel.innerHTML = "<strong>Loading environments</strong>Fetching the latest workshop data…";
  }
}
function renderRow(e) {
  const initials = e.learner.split(" ").map(x => x[0]).join("");
  const fail = e.failure_reason ? `<span class="failure-reason">${escapeHtml(e.failure_reason)}</span>` : "";
  const stalled = e.state === "in_use" && e.step_elapsed_seconds >= 1200;
  const action = e.state === "failed" ? `<button class="action-button" data-reprovision="${e.id}" aria-label="Reprovision ${escapeHtml(e.learner)}">Reprovision</button>` : "";
  return `<tr class="${e.state === "failed" ? "row-failed" : ""}">
    <td><div class="learner-cell"><span class="learner-avatar" aria-hidden="true">${escapeHtml(initials)}</span><div><div class="learner-name">${escapeHtml(e.learner)}</div><div class="learner-id">${escapeHtml(e.id)}</div></div></div></td>
    <td><span class="status status-${escapeHtml(e.state)}">${escapeHtml(e.state.replace("_", " "))}</span></td>
    <td><span class="step-name">${escapeHtml(e.current_step)}</span>${fail}</td>
    <td><div class="progress-cell"><span class="progress-track"><i style="width:${Math.max(0, Math.min(100, e.progress))}%"></i></span><span class="progress-value">${e.progress}%</span></div></td>
    <td><span class="elapsed ${stalled ? "stuck" : ""}" title="${stalled ? "Learner may be stalled" : "Time since this step began"}">${e.state === "in_use" ? duration(e.step_elapsed_seconds) : "—"}${stalled ? " ·" : ""}</span></td>
    <td class="region">${escapeHtml(e.region)}</td><td class="spend">${fmtMoney(e.estimated_spend)}</td><td>${action}</td></tr>`;
}
function renderSummary(s) {
  document.getElementById("active-count").textContent = `${s.active} / ${s.total}`;
  document.getElementById("in-use-count").textContent = `${s.in_use} in use`;
  document.getElementById("failure-count").textContent = s.failures;
  document.getElementById("spend-value").textContent = fmtMoney(s.estimated_spend);
  document.getElementById("completion-value").textContent = `${s.average_completion}%`;
  document.getElementById("total-learners").textContent = `${s.total} learners`;
  document.getElementById("active-bar").style.width = `${Math.round((s.active / Math.max(1, s.total)) * 100)}%`;
}
function renderRisk(data) {
  document.getElementById("risk-summary").textContent = data.summary;
  const mode = data.mode === "ai" ? "AI-assisted summary" : "Rule-based summary";
  document.getElementById("risk-note").textContent = data.notice ? `${mode} · ${data.notice}` : `${mode} · Based on failed labs and learners on a step for 20+ minutes.`;
  const alerts = document.getElementById("risk-alerts");
  alerts.innerHTML = data.alerts.map(alert => `<li class="risk-alert">
    <div class="risk-alert-top"><span class="risk-severity severity-${escapeHtml(alert.severity)}">${escapeHtml(alert.severity)}</span><strong>${escapeHtml(alert.learner)} <span>${escapeHtml(alert.id)}</span></strong><span class="risk-state">${escapeHtml(alert.state.replace("_", " "))}</span></div>
    <p>${escapeHtml(alert.reason)}</p><div class="risk-context">${escapeHtml(alert.current_step)}${alert.state === "in_use" ? ` · ${duration(alert.step_elapsed_seconds)} on step` : ""}</div>
    <div class="risk-action"><strong>Suggested next step</strong> ${escapeHtml(alert.suggested_action)}</div>
  </li>`).join("");
  riskPanel.hidden = false;
}
async function generateRiskSummary() {
  riskButton.disabled = true;
  riskButton.textContent = "Generating…";
  riskPanel.hidden = false;
  document.getElementById("risk-summary").textContent = "Reviewing learners who may need help…";
  document.getElementById("risk-note").textContent = "This runs only when requested.";
  document.getElementById("risk-alerts").innerHTML = "";
  try {
    const response = await fetch("/api/at-risk", {method:"POST", headers:{"Accept":"application/json"}});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || `Server returned ${response.status}`);
    renderRisk(data);
  } catch (error) {
    riskPanel.hidden = true;
    showToast(`Couldn’t generate at-risk summary: ${error.message}`, true);
  } finally {
    riskButton.disabled = false;
    riskButton.textContent = "Generate at-risk summary";
  }
}
async function refresh({quiet = false} = {}) {
  if (inFlight) return;
  inFlight = true;
  if (!quiet) setLoading();
  const params = new URLSearchParams({sort: sortBy, order: sortOrder});
  if (stateFilter.value) params.set("state", stateFilter.value);
  if (searchInput.value.trim()) params.set("q", searchInput.value.trim());
  try {
    const response = await fetch(`${API}?${params}`, {headers: {"Accept":"application/json"}});
    if (!response.ok) throw new Error(`Server returned ${response.status}`);
    const data = await response.json();
    renderSummary(data.summary);
    rowsEl.innerHTML = data.environments.map(renderRow).join("");
    const empty = data.count === 0;
    statePanel.hidden = !empty;
    if (empty) statePanel.innerHTML = `<strong>No environments match</strong>Try a different search or state filter.<br><button class="button button-secondary" id="clear-filters">Clear filters</button>`;
    document.getElementById("row-total").textContent = data.count;
    document.getElementById("showing-count").textContent = `Showing ${data.count} of ${data.summary.total} environments`;
    document.getElementById("last-updated").textContent = `Updated ${new Date(data.updated_at).toLocaleTimeString([], {hour:"2-digit", minute:"2-digit", second:"2-digit"})}`;
  } catch (error) {
    statePanel.hidden = false;
    statePanel.innerHTML = `<strong>Couldn’t load workshop data</strong>${escapeHtml(error.message)}<br><button class="button button-secondary" id="retry-load">Try again</button>`;
    document.getElementById("last-updated").textContent = "Connection error";
    if (!quiet) showToast("Couldn’t reach the dashboard server", true);
  } finally { inFlight = false; }
}
function queueRefresh() { clearTimeout(timer); timer = setTimeout(() => refresh({quiet:true}), 150); }

stateFilter.addEventListener("change", () => refresh());
searchInput.addEventListener("input", queueRefresh);
document.getElementById("refresh-button").addEventListener("click", () => refresh());
riskButton.addEventListener("click", generateRiskSummary);
document.getElementById("close-risk").addEventListener("click", () => { riskPanel.hidden = true; });
document.querySelectorAll(".sort-button").forEach(button => button.addEventListener("click", () => {
  const selected = button.dataset.sort;
  sortOrder = sortBy === selected && sortOrder === "asc" ? "desc" : "asc";
  sortBy = selected;
  refresh();
}));
document.querySelectorAll("[data-state-filter]").forEach(button => button.addEventListener("click", () => {
  stateFilter.value = button.dataset.stateFilter;
  refresh();
  document.getElementById("environments").scrollIntoView({behavior:"smooth", block:"start"});
}));
rowsEl.addEventListener("click", async event => {
  const button = event.target.closest("[data-reprovision]");
  if (!button) return;
  button.disabled = true;
  button.textContent = "Starting…";
  try {
    const response = await fetch(`${API}/${button.dataset.reprovision}/reprovision`, {method:"POST"});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Action failed");
    showToast(`${data.id} reprovisioning started`);
    await refresh({quiet:true});
  } catch (error) {
    showToast(error.message, true);
    button.disabled = false;
    button.textContent = "Reprovision";
  }
});
statePanel.addEventListener("click", event => {
  if (event.target.id === "clear-filters") { stateFilter.value = ""; searchInput.value = ""; refresh(); }
  if (event.target.id === "retry-load") refresh();
});
document.addEventListener("keydown", event => {
  if (event.key === "/" && !["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) { event.preventDefault(); searchInput.focus(); }
  if (event.key === "Escape" && document.activeElement === searchInput) { searchInput.value = ""; stateFilter.value = ""; refresh(); searchInput.blur(); }
});
refresh();
setInterval(() => refresh({quiet:true}), 5000);
