const state = { policy: null, categories: {}, events: [] };
const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) {
    showLogin();
    throw new Error("Oturum gerekli");
  }
  if (!response.ok) throw new Error(data.error || "İstek tamamlanamadı");
  return data;
}

function showLogin() {
  $("#login-view").hidden = false;
  $("#dashboard").hidden = true;
}

function showDashboard() {
  $("#login-view").hidden = true;
  $("#dashboard").hidden = false;
}

function categoryDescription(key) {
  return {
    gambling: "Bahis, casino ve kumar platformları",
    adult: "Yetişkinlere yönelik açık içerik",
    drugs: "Uyuşturucu satış ve tedarik sayfaları",
    phishing: "Kimlik ve ödeme bilgisi avı",
    malware: "Zararlı yazılım dağıtımı",
  }[key] || "Zararlı içerik";
}

function renderPolicy() {
  const { policy, categories } = state;
  $("#categories").innerHTML = Object.entries(categories).map(([key, label]) => `
    <div class="category-card">
      <label><input type="checkbox" value="${key}" ${policy.enabled_categories.includes(key) ? "checked" : ""}> ${label}</label>
      <small>${categoryDescription(key)}</small>
    </div>`).join("");
  $("#enforcement-mode").value = policy.enforcement_mode;
  $("#risk-threshold").value = policy.risk_threshold;
  $("#portal-ip").value = policy.portal_ip;
  $("#threshold-output").textContent = policy.risk_threshold;
  $("#category-count").textContent = policy.enabled_categories.length;
  $("#mode-stat").textContent = policy.enforcement_mode === "silent" ? "Sessiz" : "Uyarı";
}

function timeText(iso) {
  return new Intl.DateTimeFormat("tr-TR", { dateStyle: "short", timeStyle: "short" }).format(new Date(iso));
}

function renderEvents(data) {
  state.events = data.items;
  $("#total-blocks").textContent = data.stats.total;
  $("#events").innerHTML = data.items.length ? data.items.map((event) => `
    <tr><td>${escapeHtml(event.domain)}</td><td>${escapeHtml(state.categories[event.category] || event.category)}</td><td class="score">${event.score}/100</td><td>${timeText(event.created_at)}</td></tr>`).join("") :
    '<tr><td class="empty" colspan="4">Henüz engellenen bir istek yok.</td></tr>';
}

function renderWhitelist(items) {
  $("#whitelist").innerHTML = items.length ? items.map((item) => `
    <li><div><strong>${escapeHtml(item.domain)}</strong>${item.note ? `<br><span>${escapeHtml(item.note)}</span>` : ""}</div>
    <button type="button" data-remove="${escapeHtml(item.domain)}">Kaldır</button></li>`).join("") :
    '<li><span>İzin listesi boş.</span></li>';
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;" }[char]));
}

async function refresh() {
  const [policyData, eventData, whitelistData] = await Promise.all([
    api("/api/policy"), api("/api/events?limit=100"), api("/api/whitelist"),
  ]);
  state.policy = policyData.policy;
  state.categories = policyData.categories;
  renderPolicy();
  renderEvents(eventData);
  renderWhitelist(whitelistData.items);
  showDashboard();
}

$("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("#login-error").textContent = "";
  try {
    await api("/api/auth", { method: "POST", body: JSON.stringify({ token: $("#token").value }) });
    $("#token").value = "";
    await refresh();
  } catch (error) {
    $("#login-error").textContent = error.message;
  }
});

$("#risk-threshold").addEventListener("input", (event) => {
  $("#threshold-output").textContent = event.target.value;
});

$("#save-policy").addEventListener("click", async () => {
  const enabled_categories = [...document.querySelectorAll("#categories input:checked")].map((input) => input.value);
  try {
    const result = await api("/api/policy", { method: "POST", body: JSON.stringify({
      enabled_categories,
      enforcement_mode: $("#enforcement-mode").value,
      risk_threshold: Number($("#risk-threshold").value),
      portal_ip: $("#portal-ip").value,
    }) });
    state.policy = result.policy;
    renderPolicy();
    $("#policy-message").textContent = "Politika DNS motoruna uygulandı.";
  } catch (error) {
    $("#policy-message").textContent = error.message;
  }
});

$("#analyze-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const { decision } = await api("/api/analyze", { method: "POST", body: JSON.stringify({ domain: $("#domain-input").value }) });
    const result = $("#analysis-result");
    result.className = `analysis-result ${decision.action}`;
    result.innerHTML = `<strong>${decision.action === "block" ? "Engellenecek" : "İzin verilecek"} · ${decision.score}/100</strong>
      <span>${escapeHtml(decision.category_label || "Risk kategorisi yok")}</span><p>${escapeHtml(decision.reasons.join(", "))}</p>`;
  } catch (error) {
    $("#analysis-result").textContent = error.message;
  }
});

$("#whitelist-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/whitelist", { method: "POST", body: JSON.stringify({
      domain: $("#whitelist-domain").value,
      note: $("#whitelist-note").value,
    }) });
    event.target.reset();
    renderWhitelist((await api("/api/whitelist")).items);
  } catch (error) {
    alert(error.message);
  }
});

$("#whitelist").addEventListener("click", async (event) => {
  const domain = event.target.dataset.remove;
  if (!domain) return;
  await api(`/api/whitelist/${encodeURIComponent(domain)}`, { method: "DELETE" });
  renderWhitelist((await api("/api/whitelist")).items);
});

$("#refresh-events").addEventListener("click", async () => renderEvents(await api("/api/events?limit=100")));

refresh().catch(() => showLogin());
