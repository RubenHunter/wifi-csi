const cfg = await fetch("/config.json").then((r) => r.json());
const proto = location.protocol === "https:" ? "wss" : "ws";
const url = `${proto}://${location.hostname}:${cfg.ws_port}${cfg.ws_path}`;

const status = document.getElementById("status");
const word = document.getElementById("word");
const canvas = document.getElementById("radar");
if (cfg.experimental) document.getElementById("flag").hidden = false;

let last = null;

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

function draw(msg) {
  const { g, w, h } = fit();
  g.clearRect(0, 0, w, h);
  g.fillStyle = "#ffffff";
  g.fillRect(0, 0, w, h);
  const cx = w / 2;
  const cy = h / 2;
  const R = Math.min(w, h) / 2 - 14;
  g.lineWidth = 1;
  g.strokeStyle = "#e7e5e4";
  for (const f of [0.33, 0.66, 1]) {
    g.beginPath();
    g.arc(cx, cy, R * f, 0, Math.PI * 2);
    g.stroke();
  }
  g.strokeStyle = "#1c1917";
  g.beginPath();
  g.moveTo(cx - R, cy);
  g.lineTo(cx + R, cy);
  g.moveTo(cx, cy - R);
  g.lineTo(cx, cy + R);
  g.stroke();
  const sub = msg && msg.subvar;
  if (sub && sub.length) {
    let max = 0;
    for (const v of sub) if (v > max) max = v;
    const scale = max > 0 ? max : 1;
    const n = sub.length;
    for (let i = 0; i < n; i++) {
      const mag = Math.max(0, Math.min(1, sub[i] / scale));
      const a0 = -Math.PI / 2 + (i / n) * Math.PI * 2;
      const a1 = a0 + (Math.PI * 2) / n;
      g.globalAlpha = 0.2 + 0.8 * mag;
      g.lineWidth = 1 + 5 * mag;
      g.beginPath();
      g.arc(cx, cy, R * 0.82, a0, a1);
      g.stroke();
    }
    g.globalAlpha = 1;
  }
  if (!msg || msg.motion == null) return;
  const full = 0.3;
  const mot = Math.max(0, Math.min(1, Number(msg.motion) / full));
  g.lineWidth = 1.5;
  g.beginPath();
  g.moveTo(cx, cy);
  g.lineTo(cx + Math.sin(mot * Math.PI) * R * mot, cy - Math.cos(mot * Math.PI) * R * mot);
  g.stroke();
}

function renderLinks(links) {
  const ul = document.getElementById("links");
  ul.replaceChildren();
  if (!Array.isArray(links)) return;
  let max = 1e-9;
  for (const link of links) max = Math.max(max, Number(link.value) || 0);
  for (const link of links) {
    const li = document.createElement("li");
    const name = document.createElement("span");
    name.textContent = link.label ?? "";
    const track = document.createElement("span");
    track.className = "track";
    const fill = document.createElement("span");
    const v = Number(link.value) || 0;
    fill.style.width = Math.max(0, Math.min(100, (v / max) * 100)) + "%";
    track.append(fill);
    li.append(name, track);
    ul.append(li);
  }
}

function blank() {
  status.textContent = "no signal";
  word.textContent = "no signal";
  word.removeAttribute("data-level");
  for (const id of ["motion", "rate", "rssi", "channel"]) {
    document.getElementById(id).textContent = "—";
  }
  document.getElementById("links").replaceChildren();
  last = null;
  draw(null);
}

function band(motion, thr) {
  const low = Number(thr && thr.state_low);
  const high = Number(thr && thr.state_high);
  if (motion >= high) return "motion";
  if (motion >= low) return "stir";
  return "still";
}

function onMsg(msg) {
  if (!msg || msg.stale === true || msg.motion == null) {
    blank();
    return;
  }
  last = msg;
  const motion = Number(msg.motion);
  const name = band(motion, msg.thresholds);
  status.textContent = "live";
  word.textContent = name;
  word.dataset.level = name === "motion" ? "high" : name === "stir" ? "mid" : "low";
  document.getElementById("motion").textContent = motion.toFixed(3);
  document.getElementById("rate").textContent = Number(msg.fps).toFixed(1);
  document.getElementById("rssi").textContent = String(msg.rssi);
  document.getElementById("channel").textContent = String(msg.ch);
  renderLinks(msg.links);
  draw(msg);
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

new ResizeObserver(() => draw(last)).observe(canvas.parentElement);
draw(null);
connect();
