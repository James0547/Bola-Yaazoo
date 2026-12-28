const API = "/api";

function getToken() { return localStorage.getItem("by_token"); }
function getUser() {
  const raw = localStorage.getItem("by_user");
  return raw ? JSON.parse(raw) : null;
}

function saveSession(token, user) {
  localStorage.setItem("by_token", token);
  localStorage.setItem("by_user", JSON.stringify(user));
}

function clearSession() {
  localStorage.removeItem("by_token");
  localStorage.removeItem("by_user");
}

function logout() {
  clearSession();
  window.location.href = "/login.html";
}

async function apiFetch(path, options = {}) {
  const token = getToken();
  const headers = options.headers || {};
  if (token) headers["Authorization"] = "Bearer " + token;
  if (!(options.body instanceof FormData) && options.body && typeof options.body !== "string") {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  options.headers = headers;

  const res = await fetch(API + path, options);
  let data = null;
  try { data = await res.json(); } catch (_) {}

  if (res.status === 401) {
    clearSession();
    window.location.href = "/login.html";
    throw new Error("Session expired");
  }
  if (!res.ok) {
    const detail = (data && (data.detail || data.message)) || "Request failed";
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return data;
}

function requireAuth(roles = null) {
  const user = getUser();
  if (!user || !getToken()) {
    window.location.href = "/login.html";
    return null;
  }
  if (roles && !roles.includes(user.role)) {
    window.location.href = "/login.html";
    return null;
  }
  return user;
}

function showAlert(el, type, msg) {
  if (!el) { console.log(`[${type}] ${msg}`); return; }
  el.innerHTML = `<div class="alert alert-${type}">${msg}</div>`;
}

function renderNavbar(user) {
  const nav = document.getElementById("navbar");
  if (!nav || !user) return;
  const label = {
    admin: "Admin",
    collector: "Collector",
    house_owner: "House Owner",
  }[user.role] || user.role;

  const onlineBadge = navigator.onLine
    ? `<span style="color:#065F46;font-size:.8rem;">● Online</span>`
    : `<span style="color:#991B1B;font-size:.8rem;">● Offline (cached)</span>`;

  nav.innerHTML = `
    <div class="brand">🌿 Bola Yaazoo</div>
    <div class="user-info">
      <span>${user.full_name} <span class="badge badge-approved">${label}</span></span>
      ${onlineBadge}
      <button class="btn btn-ghost btn-sm" onclick="logout()">Logout</button>
    </div>
  `;
}

// Live status updates when network changes
window.addEventListener("online", () => {
  const user = getUser();
  if (user) renderNavbar(user);
});
window.addEventListener("offline", () => {
  const user = getUser();
  if (user) renderNavbar(user);
});

function fmtDate(iso) {
  if (!iso) return "-";
  const d = new Date(iso);
  return d.toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

function uploadUrl(path) {
  if (!path) return "";
  return path.startsWith("http") ? path : path;
}

// ---------- Cached API (localStorage, 5-minute TTL) ----------
const CACHE_PREFIX = "by_cache_";
const CACHE_TTL = 5 * 60 * 1000;   // 5 minutes

function cacheSet(key, data) {
  try {
    localStorage.setItem(CACHE_PREFIX + key, JSON.stringify({ ts: Date.now(), data }));
  } catch (e) { /* storage full — ignore */ }
}

function cacheGet(key) {
  try {
    const raw = localStorage.getItem(CACHE_PREFIX + key);
    if (!raw) return null;
    const obj = JSON.parse(raw);
    if (Date.now() - obj.ts > CACHE_TTL) return null;
    return obj.data;
  } catch (e) { return null; }
}

function cacheClear(key) {
  if (key) localStorage.removeItem(CACHE_PREFIX + key);
  else {
    Object.keys(localStorage)
      .filter(k => k.startsWith(CACHE_PREFIX))
      .forEach(k => localStorage.removeItem(k));
  }
}

async function cachedApiFetch(path, options = {}) {
  const key = path;
  const method = (options.method || "GET").toUpperCase();

  if (method === "GET") {
    const cached = cacheGet(key);
    if (cached && !options.forceRefresh) {
      // serve cached immediately, refresh in background
      apiFetch(path, options)
        .then(fresh => cacheSet(key, fresh))
        .catch(() => {});
      return cached;
    }
  }

  const data = await apiFetch(path, options);

  if (method === "GET") cacheSet(key, data);
  else cacheClear();

  return data;
}

function isOnline() { return navigator.onLine; }

function offlineAwareFetch(path, options = {}) {
  return cachedApiFetch(path, options);
}