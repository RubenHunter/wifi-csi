import {
  HAIRLINE, INK, byId, fitCanvas, loadConfig, openFeed, setText,
} from "/shared.js";

const FULL_SCALE = 0.3; // motion, rad, at which the needle reaches the rim
const LEVELS = { still: "low", stir: "mid", motion: "high" };
const TOP = -Math.PI / 2;
const TURN = Math.PI * 2;

const canvas = byId("radar");
const word = byId("word");
let last = null;

const clamp01 = (v) => Math.max(0, Math.min(1, v));

function drawGrid(g, cx, cy, radius) {
  g.lineWidth = 1;
  g.strokeStyle = HAIRLINE;
  for (const f of [0.33, 0.66, 1]) {
    g.beginPath();
    g.arc(cx, cy, radius * f, 0, TURN);
    g.stroke();
  }
  g.strokeStyle = INK;
  g.beginPath();
  g.moveTo(cx - radius, cy);
  g.lineTo(cx + radius, cy);
  g.moveTo(cx, cy - radius);
  g.lineTo(cx, cy + radius);
  g.stroke();
}

// One arc per tone. Weight and opacity follow its share of the peak variance.
function drawTones(g, cx, cy, radius, variances) {
  const peak = Math.max(...variances) || 1;
  const step = TURN / variances.length;
  variances.forEach((v, i) => {
    const level = clamp01(v / peak);
    g.globalAlpha = 0.2 + 0.8 * level;
    g.lineWidth = 1 + 5 * level;
    g.beginPath();
    g.arc(cx, cy, radius, TOP + i * step, TOP + (i + 1) * step);
    g.stroke();
  });
  g.globalAlpha = 1;
}

function drawNeedle(g, cx, cy, radius, motion) {
  const level = clamp01(motion / FULL_SCALE);
  const angle = level * Math.PI;
  g.lineWidth = 1.5;
  g.beginPath();
  g.moveTo(cx, cy);
  g.lineTo(cx + Math.sin(angle) * radius * level, cy - Math.cos(angle) * radius * level);
  g.stroke();
}

function draw(msg) {
  const { g, w, h } = fitCanvas(canvas);
  const cx = w / 2;
  const cy = h / 2;
  const radius = Math.min(w, h) / 2 - 14;
  drawGrid(g, cx, cy, radius);
  if (!msg) return;
  drawTones(g, cx, cy, radius * 0.82, msg.subvar);
  drawNeedle(g, cx, cy, radius, msg.motion);
}

function renderLinks(links) {
  const max = Math.max(1e-9, ...links.map((link) => link.value));
  byId("links").replaceChildren(...links.map((link) => {
    const name = document.createElement("span");
    name.textContent = link.label;
    const fill = document.createElement("span");
    fill.style.width = `${clamp01(link.value / max) * 100}%`;
    const track = document.createElement("span");
    track.className = "track";
    track.append(fill);
    const li = document.createElement("li");
    li.append(name, track);
    return li;
  }));
}

function levelName(motion, thresholds) {
  if (motion >= thresholds.state_high) return "motion";
  if (motion >= thresholds.state_low) return "stir";
  return "still";
}

function blank() {
  setText("status", "no signal");
  setText("word", "no signal");
  word.removeAttribute("data-level");
  for (const id of ["motion", "rate", "rssi", "channel"]) setText(id, "—");
  renderLinks([]);
}

function render(msg) {
  const name = levelName(msg.motion, msg.thresholds);
  setText("status", "live");
  setText("word", name);
  word.dataset.level = LEVELS[name];
  setText("motion", msg.motion.toFixed(3));
  setText("rate", msg.fps.toFixed(1));
  setText("rssi", msg.rssi);
  setText("channel", msg.ch);
  renderLinks(msg.links);
}

function onMessage(msg) {
  last = msg;
  if (msg) render(msg);
  else blank();
  draw(msg);
}

const cfg = await loadConfig();
new ResizeObserver(() => draw(last)).observe(canvas.parentElement);
openFeed(cfg, onMessage);
