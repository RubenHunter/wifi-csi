// Shared by the three pages: config, websocket feed, canvas sizing.

const RECONNECT_MS = 900;
const MAX_DPR = 2;

export const INK = "#1c1917";
export const ACCENT = "#9a3412";
export const HAIRLINE = "#e7e5e4";
export const PAPER = "#ffffff";

export const byId = (id) => document.getElementById(id);

export function setText(id, text) {
  byId(id).textContent = text;
}

export async function loadConfig() {
  const cfg = await fetch("/config.json").then((r) => r.json());
  if (cfg.experimental) byId("flag").hidden = false;
  return cfg;
}

// Reconnects forever. onMessage gets null when there is no live signal.
// Returns a function that sends text if the socket is open.
export function openFeed(cfg, onMessage, onConnect = () => {}) {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const url = `${proto}://${location.hostname}:${cfg.ws_port}${cfg.ws_path}`;
  let socket;
  const connect = () => {
    onConnect();
    socket = new WebSocket(url);
    socket.onclose = () => {
      onMessage(null);
      setTimeout(connect, RECONNECT_MS);
    };
    socket.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      onMessage(msg.stale === true ? null : msg);
    };
  };
  connect();
  return (text) => {
    if (socket.readyState === WebSocket.OPEN) socket.send(text);
  };
}

// Matches the backing store to the CSS size and clears it to paper.
export function fitCanvas(canvas) {
  const dpr = Math.min(MAX_DPR, window.devicePixelRatio || 1);
  const w = Math.max(1, canvas.clientWidth);
  const h = Math.max(1, canvas.clientHeight);
  const pixelW = Math.round(w * dpr);
  const pixelH = Math.round(h * dpr);
  if (canvas.width !== pixelW || canvas.height !== pixelH) {
    canvas.width = pixelW;
    canvas.height = pixelH;
  }
  const g = canvas.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.fillStyle = PAPER;
  g.fillRect(0, 0, w, h);
  return { g, w, h };
}
