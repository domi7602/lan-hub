const state = {
  devices: [],
  adbDevices: [],
  selectedSerial: "",
  screenResolution: [1080, 2400],
  ws: null,
  shareWs: null,
  sshWs: null,
  streaming: false,
  packages: [],
  dragStart: null,
  hubIp: "127.0.0.1",
};

const el = (id) => document.getElementById(id);

function showToast(msg, duration = 3200) {
  const t = el("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add("hidden"), duration);
}

function deviceIcon(type) {
  switch (type) {
    case "smartphone": return "📱";
    case "laptop": return "💻";
    case "router": return "🌐";
    case "server": return "🖥️";
    default: return "🔌";
  }
}

async function apiJson(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `HTTP ${res.status}`);
  }
  return data;
}

// ---------------- LAN Scanner ----------------

async function scanNetwork() {
  const btn = el("btn-scan");
  btn.disabled = true;
  btn.textContent = "⏳ Scanne...";
  try {
    const data = await apiJson("/api/network/scan?sweep=true");
    state.devices = data.devices || [];
    const net = data.network || {};
    if (net.local_ip) {
      state.hubIp = net.local_ip;
      updateShareQr();
    }
    el("net-summary").textContent =
      `Eigene IP: ${net.local_ip}/${net.prefix_len} (${net.interface || "-"}) · Gateway: ${net.gateway || "-"}`;
    renderMdnsBanner(data.mdns_adb);
    renderDevices();
  } catch (err) {
    showToast("Scan-Fehler: " + err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "🔄 Netzwerk scannen";
  }
}

function renderMdnsBanner(mdns) {
  const banner = el("mdns-banner");
  if (!mdns) {
    banner.classList.add("hidden");
    return;
  }
  const connects = mdns.connect || [];
  const pairings = mdns.pairing || [];
  if (connects.length === 0 && pairings.length === 0) {
    banner.classList.add("hidden");
    return;
  }
  banner.innerHTML = "";
  const text = document.createElement("span");
  text.textContent = `📡 Wireless-ADB im LAN gefunden (${connects.length} Connect, ${pairings.length} Pairing)`;
  banner.appendChild(text);

  if (connects.length > 0) {
    const c = connects[0];
    const b = document.createElement("button");
    b.className = "btn btn-primary btn-sm";
    b.textContent = `Mit ${c.ip}:${c.port} verbinden`;
    b.onclick = () => {
      el("connect-host").value = c.ip;
      el("connect-port").value = c.port;
      connectAdb();
    };
    banner.appendChild(b);
  }
  if (pairings.length > 0) {
    const p = pairings[0];
    const b = document.createElement("button");
    b.className = "btn btn-secondary btn-sm";
    b.textContent = `Pairing ${p.ip}:${p.port} übernehmen`;
    b.onclick = () => {
      el("pair-details").open = true;
      el("pair-host").value = p.ip;
      el("pair-port").value = p.port;
      el("pair-code").focus();
    };
    banner.appendChild(b);
  }
  banner.classList.remove("hidden");
}

function renderDevices() {
  const list = el("devices-list");
  const query = el("search-input").value.trim().toLowerCase();
  const onlyOnline = el("only-online").checked;

  const filtered = state.devices.filter((d) => {
    if (onlyOnline && !d.online) return false;
    if (!query) return true;
    const hay = `${d.ip} ${d.mac} ${d.hostname} ${d.custom_name} ${d.vendor}`.toLowerCase();
    return hay.includes(query);
  });

  el("device-count").textContent = filtered.length;
  if (filtered.length === 0) {
    list.innerHTML = `<div class="empty-state">Keine passenden Geräte gefunden.</div>`;
    return;
  }

  list.innerHTML = "";
  for (const d of filtered) {
    const card = document.createElement("div");
    card.className = `device-card ${d.online ? "" : "offline"}`;

    const displayName = d.custom_name || d.hostname || d.vendor || d.ip;
    const portsHtml = (d.ports || [])
      .map((p) => {
        if (p.port === 80 || p.port === 8080) {
          return `<a class="port-tag" href="http://${d.ip}:${p.port}" target="_blank">${p.service} (${p.port}) ↗</a>`;
        }
        if (p.port === 443) {
          return `<a class="port-tag" href="https://${d.ip}" target="_blank">HTTPS (443) ↗</a>`;
        }
        return `<span class="port-tag">${p.service} (${p.port})</span>`;
      })
      .join("");

    card.innerHTML = `
      <div class="device-top">
        <div class="device-title">
          <span class="device-icon">${deviceIcon(d.device_type)}</span>
          <div>
            <div class="device-name" title="Klicken zum Umbenennen">${escapeHtml(displayName)}</div>
            <div class="small muted">${escapeHtml(d.ip)} ${d.is_self ? "· (Dieser PC)" : ""} ${d.is_gateway ? "· (Gateway)" : ""}</div>
          </div>
        </div>
        <span class="status-dot ${d.online ? "dot-on" : "dot-off"}" title="${d.online ? "Online" : "Offline"}"></span>
      </div>
      <div class="device-meta">
        <span>MAC: ${d.mac || "-"} · ${escapeHtml(d.vendor)}</span>
        <span>${d.latency_ms != null ? `Ping: ${d.latency_ms} ms` : `Status: ${d.arp_state || "Offline"}`}</span>
      </div>
      ${portsHtml ? `<div class="ports-row">${portsHtml}</div>` : ""}
      <div class="device-actions"></div>
    `;

    card.querySelector(".device-name").onclick = async () => {
      const next = prompt("Gerätename festlegen:", d.custom_name || displayName);
      if (next === null) return;
      await apiJson("/api/network/device-meta", {
        method: "POST",
        body: JSON.stringify({ key: d.mac || d.ip, name: next.trim(), type: d.device_type }),
      });
      d.custom_name = next.trim();
      renderDevices();
    };

    const actions = card.querySelector(".device-actions");
    if (d.device_type === "smartphone" || d.ports.some((p) => p.port === 5555)) {
      const adbBtn = document.createElement("button");
      adbBtn.className = "btn btn-primary btn-sm";
      adbBtn.textContent = "📱 Als Remote verbinden";
      adbBtn.onclick = () => {
        el("connect-host").value = d.ip;
        el("pair-host").value = d.ip;
        connectAdb();
      };
      actions.appendChild(adbBtn);
    }

    if (d.ports.some((p) => p.port === 22)) {
      const sshBtn = document.createElement("button");
      sshBtn.className = "btn btn-secondary btn-sm";
      sshBtn.textContent = "💻 SSH";
      sshBtn.onclick = () => {
        el("ssh-host").value = d.ip;
        switchTab("ssh");
        el("ssh-user").focus();
      };
      actions.appendChild(sshBtn);
    }

    if (d.mac && !d.is_self) {
      const wolBtn = document.createElement("button");
      wolBtn.className = "btn btn-secondary btn-sm";
      wolBtn.textContent = "⚡ Wake-on-LAN";
      wolBtn.onclick = async () => {
        try {
          const res = await apiJson("/api/network/wol", {
            method: "POST",
            body: JSON.stringify({ mac: d.mac }),
          });
          showToast(res.message);
        } catch (e) {
          showToast("WoL-Fehler: " + e.message);
        }
      };
      actions.appendChild(wolBtn);
    }

    list.appendChild(card);
  }
}

function escapeHtml(str) {
  return String(str || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// ---------------- ADB / Smartphone Remote ----------------

async function refreshAdbStatus() {
  try {
    const data = await apiJson("/api/adb/status");
    const pill = el("adb-status-pill");
    const missingBox = el("adb-missing-box");

    if (!data.adb_installed) {
      pill.className = "pill pill-danger";
      pill.textContent = "ADB fehlt";
      missingBox.classList.remove("hidden");
      return;
    }

    missingBox.classList.add("hidden");
    state.adbDevices = data.devices || [];
    renderMdnsBanner(data.mdns);

    const select = el("adb-device-select");
    const prev = state.selectedSerial;
    select.innerHTML = "";

    if (state.adbDevices.length === 0) {
      pill.className = "pill pill-warn";
      pill.textContent = "Kein Smartphone verbunden";
      const opt = document.createElement("option");
      opt.value = "";
      opt.textContent = "Kein Smartphone verbunden";
      select.appendChild(opt);
      state.selectedSerial = "";
      updateSelectedDeviceUI(null);
      return;
    }

    pill.className = "pill pill-ok";
    pill.textContent = `${state.adbDevices.length} Gerät(e) bereit`;

    for (const dev of state.adbDevices) {
      const opt = document.createElement("option");
      opt.value = dev.serial;
      const label = dev.model_name || dev.model || dev.serial;
      opt.textContent = `${label} (${dev.serial}) [${dev.state}]`;
      select.appendChild(opt);
    }

    if (prev && state.adbDevices.some((d) => d.serial === prev)) {
      select.value = prev;
    } else {
      select.value = state.adbDevices[0].serial;
    }
    state.selectedSerial = select.value;
    const active = state.adbDevices.find((d) => d.serial === state.selectedSerial);
    updateSelectedDeviceUI(active);
  } catch (err) {
    showToast("ADB-Status Fehler: " + err.message);
  }
}

function updateSelectedDeviceUI(dev) {
  const meta = el("phone-meta");
  const standby = el("standby-overlay");
  if (!dev || dev.state !== "device") {
    meta.textContent = dev ? `Gerät ${dev.serial}: Status "${dev.state}" (bitte auf dem Handy autorisieren)` : "Kein Gerät ausgewählt";
    standby.classList.add("hidden");
    return;
  }

  if (dev.resolution && dev.resolution.includes("x")) {
    const [w, h] = dev.resolution.split("x").map(Number);
    if (w > 0 && h > 0) state.screenResolution = [w, h];
  }

  const screenTxt = dev.screen_on === true ? "🟢 Bildschirm AN" : dev.screen_on === false ? "🌙 Standby (Bildschirm AUS)" : "Status unbekannt";
  meta.innerHTML = `
    <strong>${escapeHtml(dev.manufacturer || "")} ${escapeHtml(dev.model_name || dev.model || dev.serial)}</strong><br/>
    Android ${escapeHtml(dev.android_version || "?")} · Akku: ${dev.battery != null ? dev.battery + "%" : "?"} · Auflösung: ${dev.resolution || "?"} · ${screenTxt}
  `;

  if (dev.screen_on === false) {
    standby.classList.remove("hidden");
  } else {
    standby.classList.add("hidden");
  }
}

async function pairAdb() {
  const host = el("pair-host").value.trim();
  const port = Number(el("pair-port").value);
  const code = el("pair-code").value.trim();
  if (!host || !port || !code) {
    showToast("Bitte IP, Pairing-Port und 6-stelligen Code eingeben.");
    return;
  }
  try {
    const res = await apiJson("/api/adb/pair", {
      method: "POST",
      body: JSON.stringify({ host, port, code }),
    });
    showToast(res.message);
    if (res.ok) {
      el("connect-host").value = host;
      await refreshAdbStatus();
    }
  } catch (e) {
    showToast("Pairing-Fehler: " + e.message);
  }
}

async function connectAdb() {
  const host = el("connect-host").value.trim();
  const port = Number(el("connect-port").value) || 5555;
  if (!host) {
    showToast("Bitte Smartphone-IP eingeben.");
    return;
  }
  try {
    const res = await apiJson("/api/adb/connect", {
      method: "POST",
      body: JSON.stringify({ host, port }),
    });
    showToast(res.message);
    await refreshAdbStatus();
    if (res.ok) {
      await takeSnapshot();
    }
  } catch (e) {
    showToast("Verbindungsfehler: " + e.message);
  }
}

async function disconnectAdb() {
  if (!state.selectedSerial) return;
  stopStream();
  await apiJson(`/api/adb/disconnect/${encodeURIComponent(state.selectedSerial)}`, { method: "POST" });
  showToast("Verbindung getrennt.");
  await refreshAdbStatus();
}

async function takeSnapshot() {
  if (!state.selectedSerial) return;
  try {
    const res = await fetch(`/api/adb/${encodeURIComponent(state.selectedSerial)}/screenshot?t=${Date.now()}`);
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      showToast(err.detail || "Screenshot fehlgeschlagen");
      return;
    }
    const blob = await res.blob();
    displayScreenBlob(blob);
  } catch (e) {
    showToast("Screenshot-Fehler: " + e.message);
  }
}

function displayScreenBlob(blob) {
  const img = el("phone-screen");
  const placeholder = el("phone-placeholder");
  const oldUrl = img.dataset.objUrl;
  const url = URL.createObjectURL(blob);
  img.src = url;
  img.dataset.objUrl = url;
  img.classList.add("visible");
  placeholder.classList.add("hidden");
  if (oldUrl) URL.revokeObjectURL(oldUrl);
}

function startStream() {
  if (!state.selectedSerial) {
    showToast("Bitte zuerst ein Smartphone verbinden.");
    return;
  }
  stopStream();
  const fps = el("stream-fps").value || "2";
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/screen/${encodeURIComponent(state.selectedSerial)}?fps=${fps}`);
  ws.binaryType = "blob";

  ws.onopen = () => {
    state.streaming = true;
    el("btn-stream-toggle").textContent = "⏹ Live-Stream stoppen";
  };

  ws.onmessage = (ev) => {
    if (ev.data instanceof Blob) {
      displayScreenBlob(ev.data);
    } else {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.error) showToast(msg.error);
      } catch {}
    }
  };

  ws.onclose = () => {
    state.streaming = false;
    el("btn-stream-toggle").textContent = "▶ Live-Stream starten";
  };

  state.ws = ws;
}

function stopStream() {
  if (state.ws) {
    state.ws.close();
    state.ws = null;
  }
  state.streaming = false;
  el("btn-stream-toggle").textContent = "▶ Live-Stream starten";
}

function mapPointerToDevice(clientX, clientY) {
  const img = el("phone-screen");
  const rect = img.getBoundingClientRect();
  const [devW, devH] = state.screenResolution;
  const x = Math.round(((clientX - rect.left) / rect.width) * devW);
  const y = Math.round(((clientY - rect.top) / rect.height) * devH);
  return [
    Math.max(0, Math.min(devW, x)),
    Math.max(0, Math.min(devH, y)),
  ];
}

async function sendKey(keycode) {
  if (!state.selectedSerial) {
    showToast("Kein Smartphone verbunden.");
    return;
  }
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/key`, {
    method: "POST",
    body: JSON.stringify({ keycode }),
  });
  if (!res.ok) showToast(res.error || "Tastenfehler");
  // Bei Wakeup/Power Status & Bild kurz danach aktualisieren
  if (String(keycode) === "224" || String(keycode) === "26") {
    setTimeout(async () => {
      await refreshAdbStatus();
      await takeSnapshot();
    }, 550);
  } else if (!state.streaming) {
    setTimeout(takeSnapshot, 300);
  }
}

async function sendUnlockSwipe() {
  if (!state.selectedSerial) return;
  const [w, h] = state.screenResolution;
  await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/swipe`, {
    method: "POST",
    body: JSON.stringify({
      x1: Math.round(w * 0.5),
      y1: Math.round(h * 0.82),
      x2: Math.round(w * 0.5),
      y2: Math.round(h * 0.25),
      duration_ms: 280,
    }),
  });
  setTimeout(takeSnapshot, 450);
}

async function unlockWithPin() {
  if (!state.selectedSerial) return;
  const pin = el("unlock-pin").value || "";
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/unlock`, {
    method: "POST",
    body: JSON.stringify({ pin }),
  });
  if (!res.ok) {
    showToast(res.error || "Entsperren fehlgeschlagen");
  } else {
    el("standby-overlay").classList.add("hidden");
    setTimeout(async () => {
      await refreshAdbStatus();
      await takeSnapshot();
    }, 550);
  }
}

async function reconnectMdns() {
  try {
    const res = await apiJson("/api/adb/reconnect", { method: "POST" });
    showToast(res.ok ? "Per mDNS neu verbunden!" : "Kein Wireless-ADB über mDNS gefunden.");
    await refreshAdbStatus();
  } catch (e) {
    showToast("Reconnect-Fehler: " + e.message);
  }
}

async function sendText() {
  if (!state.selectedSerial) return;
  const input = el("remote-text");
  const text = input.value;
  if (!text) return;
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/text`, {
    method: "POST",
    body: JSON.stringify({ text }),
  });
  if (!res.ok) {
    showToast(res.error || "Text konnte nicht gesendet werden");
  } else {
    input.value = "";
    if (!state.streaming) setTimeout(takeSnapshot, 300);
  }
}

async function loadPackages() {
  if (!state.selectedSerial) return;
  const data = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/packages`);
  state.packages = data.packages || [];
  renderPackages();
}

function renderPackages() {
  const box = el("apps-list");
  const q = el("app-filter").value.trim().toLowerCase();
  const list = state.packages.filter((p) => p.toLowerCase().includes(q));
  if (list.length === 0) {
    box.innerHTML = `<span class="muted small">Keine Apps gefunden.</span>`;
    return;
  }
  box.innerHTML = "";
  for (const pkg of list.slice(0, 60)) {
    const row = document.createElement("div");
    row.className = "app-item";
    row.innerHTML = `<span>${escapeHtml(pkg)}</span><button class="btn btn-primary btn-sm">Starten</button>`;
    row.querySelector("button").onclick = async () => {
      await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/launch`, {
        method: "POST",
        body: JSON.stringify({ package: pkg }),
      });
      showToast(`${pkg} gestartet`);
      if (!state.streaming) setTimeout(takeSnapshot, 700);
    };
    box.appendChild(row);
  }
}

// ---------------- Tabs & Neue Module (UI-Baum, scrcpy, Web-Drop, SSH, Bridge) ----------------

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-content").forEach((c) => {
    c.classList.toggle("hidden", c.id !== `tab-${tabName}`);
  });
  if (tabName === "share") {
    updateShareQr();
    initShareWs();
  } else if (tabName === "bridge") {
    loadBridgeStatus();
  }
}

async function loadUiTree() {
  if (!state.selectedSerial) return;
  const box = el("ui-tree-list");
  box.innerHTML = `<span class="muted small">Lese UI-Baum...</span>`;
  try {
    const data = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/ui-tree`);
    if (!data.ok) {
      box.innerHTML = `<span class="muted small">${escapeHtml(data.error)}</span>`;
      return;
    }
    const elems = data.elements || [];
    if (elems.length === 0) {
      box.innerHTML = `<span class="muted small">Keine interaktiven Elemente gefunden.</span>`;
      return;
    }
    box.innerHTML = "";
    for (const item of elems.slice(0, 60)) {
      const label = item.text || item.content_desc || item.resource_id.split("/").pop() || item.class.split(".").pop();
      const row = document.createElement("div");
      row.className = "app-item";
      row.innerHTML = `<span>${escapeHtml(label)} <em class="muted">(${item.center[0]},${item.center[1]})</em></span><button class="btn btn-primary btn-sm">Tap</button>`;
      row.querySelector("button").onclick = async () => {
        await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/tap`, {
          method: "POST",
          body: JSON.stringify({ x: item.center[0], y: item.center[1], auto_wake: true }),
        });
        if (!state.streaming) setTimeout(takeSnapshot, 350);
      };
      box.appendChild(row);
    }
  } catch (e) {
    box.innerHTML = `<span class="muted small">Fehler: ${escapeHtml(e.message)}</span>`;
  }
}

async function tapElementByQuery() {
  if (!state.selectedSerial) return;
  const q = el("tap-element-query").value.trim();
  if (!q) return;
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/tap-element`, {
    method: "POST",
    body: JSON.stringify({ query: q }),
  });
  if (!res.ok) showToast(res.error || "Element nicht gefunden");
  else {
    showToast(`Geklickt: ${q}`);
    if (!state.streaming) setTimeout(takeSnapshot, 350);
  }
}

async function startScrcpy() {
  if (!state.selectedSerial) return;
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/scrcpy/start`, { method: "POST" });
  showToast(res.ok ? res.message : res.error);
}

async function stopScrcpy() {
  if (!state.selectedSerial) return;
  const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/scrcpy/stop`, { method: "POST" });
  showToast(res.message || "Gestoppt");
}

function updateShareQr() {
  const port = location.port ? `:${location.port}` : "";
  const url = `http://${state.hubIp}${port}/?tab=share`;
  el("share-url-badge").textContent = url;
  el("share-qr-url").textContent = url;
  el("share-qr-img").src = `/api/share/qr.svg?url=${encodeURIComponent(url)}`;
}

function initShareWs() {
  if (state.shareWs && state.shareWs.readyState <= 1) return;
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/share`);
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "init") {
        if (msg.clipboard) el("clipboard-text").value = msg.clipboard.text || "";
        renderSharedFiles(msg.files || []);
      } else if (msg.type === "clipboard" && msg.clipboard) {
        el("clipboard-text").value = msg.clipboard.text || "";
      } else if (msg.type === "files") {
        renderSharedFiles(msg.files || []);
      }
    } catch {}
  };
  state.shareWs = ws;
}

function renderSharedFiles(files) {
  const box = el("shared-files-list");
  if (!files.length) {
    box.innerHTML = `<span class="muted small">Noch keine geteilten Dateien.</span>`;
    return;
  }
  box.innerHTML = "";
  for (const f of files) {
    const kb = Math.max(1, Math.round(f.size / 1024));
    const row = document.createElement("div");
    row.className = "app-item";
    row.innerHTML = `
      <span>📄 ${escapeHtml(f.name)} <em class="muted">(${kb} KB)</em></span>
      <div style="display:flex;gap:6px;">
        <a class="btn btn-primary btn-sm" href="/api/share/download/${encodeURIComponent(f.name)}" download>⬇ Download</a>
        <button class="btn btn-secondary btn-sm">🗑</button>
      </div>`;
    row.querySelector("button").onclick = async () => {
      await apiJson(`/api/share/files/${encodeURIComponent(f.name)}`, { method: "DELETE" });
    };
    box.appendChild(row);
  }
}

async function uploadFiles(fileList) {
  for (const file of fileList) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/share/upload", { method: "POST", body: fd });
    if (res.ok) showToast(`Hochgeladen: ${file.name}`);
  }
}

function connectSsh() {
  disconnectSsh();
  const host = el("ssh-host").value.trim();
  const port = Number(el("ssh-port").value) || 22;
  const username = el("ssh-user").value.trim();
  const password = el("ssh-pass").value;
  if (!host || !username) {
    showToast("Host und Benutzername eingeben.");
    return;
  }
  const term = el("ssh-terminal");
  term.textContent = `Verbinde mit ${username}@${host}:${port}...\n`;
  el("ssh-status").className = "pill pill-warn";
  el("ssh-status").textContent = "Verbinde...";

  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const ws = new WebSocket(`${proto}//${location.host}/ws/ssh`);
  ws.onopen = () => {
    ws.send(JSON.stringify({ host, port, username, password, cols: 100, rows: 28 }));
  };
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.type === "status") {
      el("ssh-status").className = "pill pill-ok";
      el("ssh-status").textContent = `Verbunden (${host})`;
    }
    if (msg.type === "error") {
      el("ssh-status").className = "pill pill-danger";
      el("ssh-status").textContent = "Fehler";
    }
    if (msg.data) {
      term.textContent += msg.data;
      term.scrollTop = term.scrollHeight;
    }
  };
  ws.onclose = () => {
    el("ssh-status").className = "pill pill-warn";
    el("ssh-status").textContent = "Getrennt";
  };
  state.sshWs = ws;
}

function disconnectSsh() {
  if (state.sshWs) {
    state.sshWs.close();
    state.sshWs = null;
  }
}

async function loadBridgeStatus() {
  try {
    const res = await apiJson("/api/bridge/status");
    const hubUrl = res.hub_url || `http://${state.hubIp}:8765`;
    el("bridge-snippet").textContent =
`pkg install -y termux-api curl jq
# Einmaliger Status-Report an den LAN Hub:
curl -X POST "${hubUrl}/api/bridge/report" \\
  -H "Content-Type: application/json" \\
  -d "{\\"device_name\\":\\"Poco\\",\\"battery\\":$(termux-battery-status),\\"location\\":$(termux-location -p network)}"`;

    const devs = Object.values((res.data && res.data.devices) || {});
    const box = el("bridge-devices-list");
    if (!devs.length) {
      box.innerHTML = `<span class="muted small">Noch keine Daten vom Smartphone empfangen.</span>`;
      return;
    }
    box.innerHTML = "";
    for (const d of devs) {
      const card = document.createElement("div");
      card.className = "device-card";
      const when = d.updated_at ? new Date(d.updated_at * 1000).toLocaleTimeString() : "-";
      const bat = d.battery && d.battery.percentage != null ? `${d.battery.percentage}% (${d.battery.status || ""})` : "-";
      const loc = d.location && d.location.latitude != null ? `${d.location.latitude}, ${d.location.longitude}` : "-";
      card.innerHTML = `
        <strong>🛰️ ${escapeHtml(d.device_name)}</strong>
        <span class="small muted">Aktualisiert: ${when}</span>
        <span class="small">Akku: ${escapeHtml(bat)}</span>
        <span class="small">Standort: ${escapeHtml(loc)}</span>
        ${d.note ? `<span class="small">Notiz: ${escapeHtml(d.note)}</span>` : ""}
      `;
      box.appendChild(card);
    }
  } catch (e) {
    showToast("Bridge-Fehler: " + e.message);
  }
}

// ---------------- Event Bindings ----------------

function initEvents() {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.onclick = () => switchTab(btn.dataset.tab);
  });

  el("btn-scan").onclick = scanNetwork;
  el("btn-adb-refresh").onclick = refreshAdbStatus;
  el("search-input").oninput = renderDevices;
  el("only-online").onchange = renderDevices;

  el("btn-pair").onclick = pairAdb;
  el("btn-connect").onclick = connectAdb;
  el("btn-reconnect").onclick = reconnectMdns;
  el("btn-disconnect").onclick = disconnectAdb;
  el("adb-device-select").onchange = (e) => {
    state.selectedSerial = e.target.value;
    const dev = state.adbDevices.find((d) => d.serial === state.selectedSerial);
    updateSelectedDeviceUI(dev);
    if (state.streaming) startStream();
    else takeSnapshot();
  };

  el("btn-stream-toggle").onclick = () => {
    if (state.streaming) stopStream();
    else startStream();
  };
  el("btn-snapshot").onclick = takeSnapshot;
  el("stream-fps").onchange = () => {
    if (state.streaming) startStream();
  };

  el("btn-wake-overlay").onclick = () => sendKey(224);
  el("btn-wake-swipe").onclick = async () => {
    await sendKey(224);
    setTimeout(sendUnlockSwipe, 400);
  };
  el("btn-unlock-swipe").onclick = sendUnlockSwipe;
  el("btn-unlock-pin").onclick = unlockWithPin;

  document.querySelectorAll(".key-btn, .nav-btn").forEach((btn) => {
    btn.onclick = () => sendKey(btn.dataset.key);
  });

  el("btn-send-text").onclick = sendText;
  el("remote-text").onkeydown = (e) => {
    if (e.key === "Enter") sendText();
  };

  el("btn-load-apps").onclick = loadPackages;
  el("app-filter").oninput = renderPackages;

  el("btn-ui-tree").onclick = loadUiTree;
  el("btn-tap-element").onclick = tapElementByQuery;
  el("btn-scrcpy-start").onclick = startScrcpy;
  el("btn-scrcpy-stop").onclick = stopScrcpy;

  el("btn-clipboard-send").onclick = async () => {
    await apiJson("/api/share/clipboard", {
      method: "POST",
      body: JSON.stringify({ text: el("clipboard-text").value }),
    });
    showToast("Zwischenablage synchronisiert");
  };
  el("btn-clipboard-copy").onclick = async () => {
    await navigator.clipboard.writeText(el("clipboard-text").value);
    showToast("In lokale Zwischenablage kopiert");
  };
  el("file-upload-input").onchange = (e) => uploadFiles(e.target.files);
  const dz = el("dropzone");
  dz.ondragover = (e) => { e.preventDefault(); dz.classList.add("dragover"); };
  dz.ondragleave = () => dz.classList.remove("dragover");
  dz.ondrop = (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    uploadFiles(e.dataTransfer.files);
  };

  el("btn-ssh-connect").onclick = connectSsh;
  el("btn-ssh-disconnect").onclick = disconnectSsh;
  el("btn-ssh-send").onclick = () => {
    if (!state.sshWs || state.sshWs.readyState !== 1) return;
    state.sshWs.send(JSON.stringify({ type: "input", data: el("ssh-cmd-input").value + "\n" }));
    el("ssh-cmd-input").value = "";
  };
  el("ssh-cmd-input").onkeydown = (e) => {
    if (e.key === "Enter") el("btn-ssh-send").click();
  };
  el("ssh-terminal").onkeydown = (e) => {
    if (!state.sshWs || state.sshWs.readyState !== 1) return;
    e.preventDefault();
    let ch = e.key;
    if (ch === "Enter") ch = "\r";
    else if (ch === "Backspace") ch = "\x7f";
    else if (ch === "Tab") ch = "\t";
    else if (ch.length > 1) return;
    state.sshWs.send(JSON.stringify({ type: "input", data: ch }));
  };

  el("btn-bridge-refresh").onclick = loadBridgeStatus;
  el("btn-copy-bridge").onclick = async () => {
    await navigator.clipboard.writeText(el("bridge-snippet").textContent);
    showToast("Termux-Befehl kopiert");
  };

  const urlTab = new URLSearchParams(location.search).get("tab");
  if (urlTab) switchTab(urlTab);

  // Touch / Swipe auf dem Smartphone-Bildschirm
  const wrap = el("phone-screen-wrap");
  wrap.addEventListener("pointerdown", (e) => {
    if (!state.selectedSerial || !el("phone-screen").classList.contains("visible")) return;
    state.dragStart = { x: e.clientX, y: e.clientY };
  });

  wrap.addEventListener("pointerup", async (e) => {
    if (!state.dragStart || !state.selectedSerial) return;
    const start = state.dragStart;
    state.dragStart = null;
    const dx = e.clientX - start.x;
    const dy = e.clientY - start.y;
    const dist = Math.hypot(dx, dy);

    const autoWake = el("auto-wake").checked;

    if (dist > 16) {
      const [x1, y1] = mapPointerToDevice(start.x, start.y);
      const [x2, y2] = mapPointerToDevice(e.clientX, e.clientY);
      const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/swipe`, {
        method: "POST",
        body: JSON.stringify({ x1, y1, x2, y2, duration_ms: 240, auto_wake: autoWake }),
      });
      if (!res.ok) showToast(res.error || "Swipe fehlgeschlagen");
    } else {
      const [x, y] = mapPointerToDevice(e.clientX, e.clientY);
      const res = await apiJson(`/api/adb/${encodeURIComponent(state.selectedSerial)}/tap`, {
        method: "POST",
        body: JSON.stringify({ x, y, auto_wake: autoWake }),
      });
      if (!res.ok) showToast(res.error || "Tap fehlgeschlagen");
    }

    if (!state.streaming) setTimeout(takeSnapshot, 320);
  });
}

initEvents();
scanNetwork();
refreshAdbStatus();
