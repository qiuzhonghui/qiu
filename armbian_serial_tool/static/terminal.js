const output = document.getElementById("terminalOutput");
const input = document.getElementById("terminalInput");
const status = document.getElementById("terminalStatus");
const title = document.getElementById("terminalTitle");
const subtitle = document.getElementById("terminalSubtitle");
const disconnectButton = document.getElementById("disconnectButton");
const backButton = document.getElementById("backButton");

const params = new URLSearchParams(window.location.search);
const sessionId = params.get("session");
const deviceId = window.location.pathname.split("/").pop();
let socket = null;

function appendOutput(text) {
  output.textContent += text;
  if (output.textContent.length > 20000) {
    output.textContent = output.textContent.slice(-20000);
  }
  output.scrollTop = output.scrollHeight;
}

function keyToSequence(event) {
  if (event.key === "Enter") {
    return "";
  }
  if (event.key === "Backspace") {
    return "";
  }
  if (event.key === "Tab") {
    return "	";
  }
  if (event.key === "ArrowUp") {
    return "[A";
  }
  if (event.key === "ArrowDown") {
    return "[B";
  }
  if (event.key === "ArrowRight") {
    return "[C";
  }
  if (event.key === "ArrowLeft") {
    return "[D";
  }
  if (event.key.length === 1) {
    return event.key;
  }
  return "";
}

async function loadDeviceInfo() {
  const response = await fetch("/api/devices");
  if (!response.ok) {
    return;
  }
  const payload = await response.json();
  const device = (payload.devices || []).find((item) => item.id === deviceId);
  if (!device) {
    return;
  }
  title.textContent = `串口终端 · ${device.displayName}`;
  subtitle.textContent = `${device.path} · ${device.config.baudrate} / ${device.config.bytesize}${device.config.parity}${device.config.stopbits}`;
}

function connectSocket() {
  if (!sessionId) {
    status.textContent = "缺少 session 参数";
    return;
  }
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  socket = new WebSocket(`${protocol}://${window.location.host}/ws/terminal/${sessionId}`);
  socket.addEventListener("open", () => {
    status.textContent = "已连接";
    input.focus();
  });
  socket.addEventListener("message", (event) => {
    appendOutput(event.data);
  });
  socket.addEventListener("close", () => {
    status.textContent = "会话已关闭";
  });
}

input.addEventListener("keydown", (event) => {
  if (!socket || socket.readyState !== WebSocket.OPEN) {
    return;
  }
  const payload = keyToSequence(event);
  if (!payload) {
    return;
  }
  event.preventDefault();
  socket.send(payload);
});

input.addEventListener("blur", () => {
  window.setTimeout(() => input.focus(), 10);
});

disconnectButton.addEventListener("click", async () => {
  if (sessionId) {
    await fetch(`/api/sessions/${sessionId}/disconnect`, { method: "POST" });
  }
  if (socket) {
    socket.close();
  }
  window.location.href = "/";
});

backButton.addEventListener("click", () => {
  window.location.href = "/";
});

loadDeviceInfo();
connectSocket();
