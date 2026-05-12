const state = {
  devices: [],
  events: [],
  selectedDeviceId: null,
};

const refs = {
  deviceGrid: document.getElementById("deviceGrid"),
  emptyState: document.getElementById("emptyState"),
  deviceCount: document.getElementById("deviceCount"),
  eventList: document.getElementById("eventList"),
  reloadButton: document.getElementById("reloadButton"),
  configDrawer: document.getElementById("configDrawer"),
  closeDrawerButton: document.getElementById("closeDrawerButton"),
  configForm: document.getElementById("configForm"),
  configTarget: document.getElementById("configTarget"),
  deviceCardTemplate: document.getElementById("deviceCardTemplate"),
};

function configSummary(config) {
  return `${config.baudrate} / ${config.bytesize}${config.parity}${config.stopbits} / xonxoff:${config.xonxoff ? "on" : "off"} / rtscts:${config.rtscts ? "on" : "off"}`;
}

function applySnapshot(snapshot) {
  state.devices = snapshot.devices || [];
  state.events = snapshot.events || [];
  renderDevices();
  renderEvents();
}

function renderDevices() {
  refs.deviceGrid.innerHTML = "";
  refs.deviceCount.textContent = String(state.devices.length);
  refs.emptyState.classList.toggle("hidden", state.devices.length > 0);

  state.devices.forEach((device) => {
    const fragment = refs.deviceCardTemplate.content.cloneNode(true);
    const card = fragment.querySelector(".device-card");
    const title = fragment.querySelector("h3");
    const devicePath = fragment.querySelector(".device-path");
    const metaLine = fragment.querySelector(".meta-line");
    const secondaryMeta = fragment.querySelector(".meta-line.secondary");
    const status = fragment.querySelector(".status-badge");
    const configPill = fragment.querySelector(".config-pill");
    const configButton = fragment.querySelector(".config-button");
    const connectButton = fragment.querySelector(".connect-button");

    title.textContent = device.displayName;
    devicePath.textContent = device.path;
    metaLine.textContent = `VID ${device.vid || "-"} / PID ${device.pid || "-"} / 序列号 ${device.serialNumber || "-"}`;
    secondaryMeta.textContent = `${device.manufacturer || "未知厂商"} | ${device.description || "无描述"}`;
    status.textContent = device.isConnected ? "占用中" : "空闲";
    status.classList.toggle("busy", device.isConnected);
    configPill.textContent = `${device.hasSavedConfig ? "已加载保存配置" : "默认配置"} · ${configSummary(device.config)}`;
    connectButton.disabled = device.isConnected;
    connectButton.textContent = device.isConnected ? "已占用" : "连接";

    configButton.addEventListener("click", () => openDrawer(device.id));
    connectButton.addEventListener("click", () => connectDevice(device.id));

    refs.deviceGrid.appendChild(card);
  });
}

function renderEvents() {
  refs.eventList.innerHTML = "";
  if (!state.events.length) {
    refs.eventList.innerHTML = '<div class="empty-state">暂无事件</div>';
    return;
  }

  state.events.forEach((event) => {
    const item = document.createElement("article");
    item.className = "event-item";
    item.innerHTML = `<time>${event.time}</time><div>${event.message}</div>`;
    refs.eventList.appendChild(item);
  });
}

function openDrawer(deviceId) {
  state.selectedDeviceId = deviceId;
  const device = state.devices.find((item) => item.id === deviceId);
  if (!device) {
    return;
  }

  refs.configTarget.textContent = `${device.displayName} · ${device.path}`;
  refs.configForm.alias.value = device.alias || "";
  refs.configForm.baudrate.value = String(device.config.baudrate);
  refs.configForm.bytesize.value = String(device.config.bytesize);
  refs.configForm.parity.value = device.config.parity;
  refs.configForm.stopbits.value = String(device.config.stopbits);
  refs.configForm.timeout.value = String(device.config.timeout);
  refs.configForm.xonxoff.checked = Boolean(device.config.xonxoff);
  refs.configForm.rtscts.checked = Boolean(device.config.rtscts);
  refs.configForm.dsrdtr.checked = Boolean(device.config.dsrdtr);
  refs.configDrawer.classList.remove("hidden");
  refs.configDrawer.setAttribute("aria-hidden", "false");
}

function closeDrawer() {
  refs.configDrawer.classList.add("hidden");
  refs.configDrawer.setAttribute("aria-hidden", "true");
}

async function saveConfig(event) {
  event.preventDefault();
  if (!state.selectedDeviceId) {
    return;
  }
  const payload = {
    alias: refs.configForm.alias.value.trim() || null,
    config: {
      baudrate: Number(refs.configForm.baudrate.value),
      bytesize: Number(refs.configForm.bytesize.value),
      parity: refs.configForm.parity.value,
      stopbits: Number(refs.configForm.stopbits.value),
      timeout: Number(refs.configForm.timeout.value),
      xonxoff: refs.configForm.xonxoff.checked,
      rtscts: refs.configForm.rtscts.checked,
      dsrdtr: refs.configForm.dsrdtr.checked,
    },
  };

  const response = await fetch(`/api/devices/${state.selectedDeviceId}/config`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    alert("保存配置失败");
    return;
  }
  closeDrawer();
  await loadSnapshot();
}

async function connectDevice(deviceId) {
  const response = await fetch(`/api/devices/${deviceId}/connect`, { method: "POST" });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({ detail: "连接失败" }));
    alert(payload.detail || "连接失败");
    return;
  }
  const payload = await response.json();
  window.location.href = `/terminal/${deviceId}?session=${payload.sessionId}`;
}

async function loadSnapshot() {
  const response = await fetch("/api/devices");
  if (!response.ok) {
    return;
  }
  applySnapshot(await response.json());
}

function connectEventsSocket() {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${window.location.host}/ws/events`);
  socket.addEventListener("message", (event) => {
    applySnapshot(JSON.parse(event.data));
  });
  socket.addEventListener("close", () => {
    window.setTimeout(connectEventsSocket, 1500);
  });
}

refs.reloadButton.addEventListener("click", loadSnapshot);
refs.closeDrawerButton.addEventListener("click", closeDrawer);
refs.configDrawer.addEventListener("click", (event) => {
  if (event.target === refs.configDrawer) {
    closeDrawer();
  }
});
refs.configForm.addEventListener("submit", saveConfig);

loadSnapshot();
connectEventsSocket();
