// Offline queue for collector's "Collected" clicks.
// Stores pending POSTs in localStorage and replays them when online.

const OFFLINE_KEY = "by_offline_queue";

function offlineQueue() {
  try { return JSON.parse(localStorage.getItem(OFFLINE_KEY) || "[]"); }
  catch { return []; }
}

function saveOfflineQueue(q) {
  localStorage.setItem(OFFLINE_KEY, JSON.stringify(q));
}

function queueAction(url, body = null) {
  const q = offlineQueue();
  q.push({ url, body, ts: Date.now() });
  saveOfflineQueue(q);
  updateOfflineBadge();
}

async function flushOfflineQueue() {
  if (!navigator.onLine) return;
  const q = offlineQueue();
  if (!q.length) return;
  const remaining = [];
  for (const item of q) {
    try {
      await apiFetch(item.url, { method: "POST", body: item.body });
    } catch (e) {
      // keep if still failing and recent; drop if older than 1h
      if (Date.now() - item.ts < 3600_000) remaining.push(item);
    }
  }
  saveOfflineQueue(remaining);
  updateOfflineBadge();
  if (remaining.length === 0 && q.length > 0) {
    alert("✅ Synced offline actions with the server");
  }
}

function updateOfflineBadge() {
  const badge = document.getElementById("offlineBadge");
  if (!badge) return;
  const n = offlineQueue().length;
  const online = navigator.onLine;
  if (n === 0 && online) { badge.textContent = ""; return; }
  badge.innerHTML = !online
    ? `📴 Offline — ${n} queued`
    : `⏳ ${n} pending sync`;
  badge.style.color = online ? "#92400E" : "#991B1B";
}

// Try sync on reconnect and every 30s
window.addEventListener("online", flushOfflineQueue);
setInterval(flushOfflineQueue, 30_000);

// Small helper: POST or queue if offline
async function smartPost(url, body) {
  if (navigator.onLine) {
    try {
      return await apiFetch(url, { method: "POST", body });
    } catch (e) {
      // network error → queue and pretend success
      if (!e.message || e.message.includes("Failed to fetch") || e.message.includes("Session")) {
        queueAction(url, body);
        return null;
      }
      throw e;
    }
  }
  queueAction(url, body);
  return null;
}