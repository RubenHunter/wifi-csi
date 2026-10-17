const cfg = await fetch("/config.json").then((r) => r.json());
const proto = location.protocol === "https:" ? "wss" : "ws";
const url = `${proto}://${location.hostname}:${cfg.ws_port}${cfg.ws_path}`;

const status = document.getElementById("status");
const canvas = document.getElementById("trace");
if (cfg.experimental) document.getElementById("flag").hidden = false;

let lastWave = null;

function fit() {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const w = Math.max(1, canvas.clientWidth);
  const h = Math.max(1, canvas.clientHeight);
  const bw = Math.round(w * dpr);
  const bh = Math.round(h * dpr);
  if (canvas.width !== bw || canvas.height !== bh) {
    canvas.width = bw;
    canvas.height = bh;
  }
  const g = canvas.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { g, w, h };
}

function draw(wave) {
  const { g, w, h } = fit();
  g.clearRect(0, 0, w, h);
  g.fillStyle = "#ffffff";
  g.fillRect(0, 0, w, h);
  g.strokeStyle = "#1c1917";
  g.lineWidth = 1.5;
  g.beginPath();
  const mid = () => {
    g.moveTo(0, h / 2);
    g.lineTo(w, h / 2);
    g.stroke();
  };
  if (!wave || wave.length < 2) {
    mid();
    return;
  }
  let min = wave[0];
  let max = wave[0];
  for (let i = 1; i < wave.length; i++) {
    const v = wave[i];
    if (v < min) min = v;
    if (v > max) max = v;
  }
  if (max === min) {
    mid();
    return;
  }
  const span = max - min;
  for (let i = 0; i < wave.length; i++) {
    const x = (i / (wave.length - 1)) * (w - 1);
    const t = (wave[i] - min) / span;
    const y = (1 - t) * (h - 2) + 1;
    if (i === 0) g.moveTo(x, y);
    else g.lineTo(x, y);
  }
  g.stroke();
}

function blank() {
  status.textContent = "no signal";
  document.getElementById("bpm").textContent = "—";
  document.getElementById("presence").textContent = "—";
  lastWave = null;
  draw(null);
}

function onMsg(msg) {
  if (!msg || msg.stale === true || !Array.isArray(msg.wave)) {
    blank();
    return;
  }
  status.textContent = "live";
  document.getElementById("bpm").textContent = Number(msg.bpm).toFixed(0);
  document.getElementById("presence").textContent = msg.presence ? "present" : "absent";
  lastWave = msg.wave;
  draw(msg.wave);
}

function connect() {
  const ws = new WebSocket(url);
  ws.onclose = () => {
    blank();
    setTimeout(connect, 900);
  };
  ws.onmessage = (ev) => {
    try { onMsg(JSON.parse(ev.data)); } catch { return; }
  };
}

new ResizeObserver(() => draw(lastWave)).observe(canvas);
draw(null);
connect();
