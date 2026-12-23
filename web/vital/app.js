import { INK, byId, fitCanvas, loadConfig, openFeed, setText } from "/shared.js";

const canvas = byId("trace");
let lastWave = [];

function draw(wave) {
  const { g, w, h } = fitCanvas(canvas);
  g.strokeStyle = INK;
  g.lineWidth = 1.5;
  g.beginPath();
  const min = Math.min(...wave);
  const span = Math.max(...wave) - min;
  if (wave.length < 2 || span === 0) {
    g.moveTo(0, h / 2);
    g.lineTo(w, h / 2);
  } else {
    wave.forEach((v, i) => {
      const x = (i / (wave.length - 1)) * (w - 1);
      const y = (1 - (v - min) / span) * (h - 2) + 1;
      g.lineTo(x, y);
    });
  }
  g.stroke();
}

function onMessage(msg) {
  setText("status", msg ? "live" : "no signal");
  setText("bpm", msg ? msg.bpm.toFixed(0) : "—");
  setText("presence", msg ? (msg.presence ? "present" : "absent") : "—");
  lastWave = msg ? msg.wave : [];
  draw(lastWave);
}

const cfg = await loadConfig();
new ResizeObserver(() => draw(lastWave)).observe(canvas);
openFeed(cfg, onMessage);
