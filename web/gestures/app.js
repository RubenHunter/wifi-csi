const cfg = await fetch("/config.json").then((r) => r.json());
const proto = location.protocol === "https:" ? "wss" : "ws";
const url = `${proto}://${location.hostname}:${cfg.ws_port}${cfg.ws_path}`;

const INK = "#1c1917";
const ACCENT = "#9a3412";
const HAIR = "#e7e5e4";
const LABELS = new Set(["still", "wave", "bend"]);

const canvas = document.getElementById("game");
const status = document.getElementById("status");
const overlay = document.getElementById("overlay");
const promptEl = document.getElementById("prompt");
const feedbackEl = document.getElementById("feedback");
const shieldEl = document.getElementById("hud-shield").firstElementChild;

if (cfg.experimental) document.getElementById("flag").hidden = false;
if (cfg.experimental && cfg.zone) {
  const slot = document.getElementById("zones");
  for (const label of ["LEFT", "CENTER", "RIGHT"]) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = label;
    btn.onclick = () => {
      if (socket && socket.readyState === 1) socket.send(`zone ${label}`);
    };
    slot.append(btn);
  }
  slot.append(" experimental. left/right not proven.");
  slot.hidden = false;
}

let ctx, W = 1, H = 1;
function layout() {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const r = canvas.parentElement.getBoundingClientRect();
  W = Math.max(1, r.width);
  H = Math.max(1, r.height);
  canvas.width = Math.round(W * dpr);
  canvas.height = Math.round(H * dpr);
  ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}
new ResizeObserver(layout).observe(canvas.parentElement);
layout();

let AC = null;
function beep(freq, dur, type, vol) {
  try {
    AC = AC || new (window.AudioContext || window.webkitAudioContext)();
    const o = AC.createOscillator();
    const g = AC.createGain();
    o.type = type || "sine";
    o.frequency.value = freq;
    g.gain.setValueAtTime(vol || 0.12, AC.currentTime);
    g.gain.exponentialRampToValueAtTime(0.001, AC.currentTime + dur);
    o.connect(g);
    g.connect(AC.destination);
    o.start();
    o.stop(AC.currentTime + dur);
  } catch { return; }
}

let game = null;
let mode = "pop";
let seen = 0;
let socket = null;

function showOverlay(title, sub, startLabel, scoreTxt) {
  document.getElementById("ov-title").textContent = title;
  document.getElementById("ov-sub").textContent = sub;
  document.getElementById("start").textContent = startLabel;
  document.getElementById("scoreline").hidden = !scoreTxt;
  document.getElementById("score-txt").textContent = scoreTxt || "";
  overlay.hidden = false;
  promptEl.hidden = true;
  feedbackEl.hidden = true;
}

function switchMode(next) {
  mode = next;
  game = null;
  document.getElementById("btn-pop").classList.toggle("on", next === "pop");
  document.getElementById("btn-simon").classList.toggle("on", next === "simon");
  document.getElementById("hud-score").textContent = "0";
  document.getElementById("hud-time").textContent = next === "pop" ? "30" : "—";
  shieldEl.style.width = "0%";
  showOverlay(
    next === "pop" ? "WAVE-POP" : "SIMON",
    next === "pop" ? "wave blasts. bend shields." : "wave or bend, before the window closes.",
    "start",
  );
}

document.getElementById("btn-pop").onclick = () => switchMode("pop");
document.getElementById("btn-simon").onclick = () => switchMode("simon");
document.getElementById("start").onclick = () => {
  overlay.hidden = true;
  game = mode === "pop" ? new PopGame() : new SimonGame();
};
document.getElementById("btn-cal").onclick = () => {
  if (socket && socket.readyState === 1) socket.send("calibrate");
};

class PopGame {
  constructor() {
    this.score = 0;
    this.endAt = performance.now() / 1000 + 30;
    this.meteors = [];
    this.spawnEvery = 0.9;
    this.spawnAt = 0;
    this.shieldUntil = 0;
    this.fx = [];
    this.flashUntil = 0;
    this.over = false;
    this.x = W / 2;
  }

  onGesture(g) {
    if (this.over) return;
    const now = performance.now() / 1000;
    if (g === "wave") this.blast(now);
    else if (g === "bend") {
      this.shieldUntil = now + 1.6;
      beep(220, 0.25, "sine", 0.16);
    }
  }

  groundY() { return H * 0.85; }

  blast(now) {
    beep(660, 0.12, "triangle", 0.16);
    const gy = this.groundY();
    this.fx.push({ x: this.x, y: gy, t0: now, dur: 0.35 });
    for (const m of this.meteors) {
      if (Math.abs(m.x - this.x) < 95 && Math.abs(m.y - gy) < 120) {
        if (m.kind === "bomb") {
          this.score -= 15;
          this.flashUntil = now + 0.5;
          beep(140, 0.35, "square", 0.18);
        } else {
          this.score += 10;
        }
        m.dead = true;
      }
    }
  }

  tick(now, dt) {
    if (this.over) return;
    let target = null;
    let best = 1e9;
    for (const m of this.meteors) {
      if (m.dead) continue;
      const d = Math.abs(m.x - this.x);
      if (d < best) { best = d; target = m; }
    }
    if (target) {
      this.x += Math.max(-1, Math.min(1, (target.x - this.x) / 60)) * 150 * dt;
      this.x = Math.max(40, Math.min(W - 40, this.x));
    }
    if (now >= this.endAt) {
      this.over = true;
      document.getElementById("score-num").textContent = String(this.score);
      shieldEl.style.width = "0%";
      showOverlay("time", "wave pops. a bomb in the blast subtracts.", "again", "score");
      return;
    }
    if (now >= this.spawnAt) {
      this.spawnAt = now + this.spawnEvery;
      this.spawnEvery = Math.max(0.5, this.spawnEvery - 0.012);
      this.meteors.push({
        x: W * 0.15 + Math.random() * W * 0.7,
        y: -30,
        vy: H * (0.22 + Math.random() * 0.28),
        r: 13 + Math.random() * 14,
        kind: Math.random() < 0.28 ? "bomb" : "meteor",
        wob: Math.random() * 6.28,
        dead: false,
      });
    }
    const shielded = now < this.shieldUntil;
    const gy = this.groundY();
    for (const m of this.meteors) {
      m.y += m.vy * dt;
      m.wob += dt * 2;
      m.x += Math.sin(m.wob) * 24 * dt;
      if (m.dead) continue;
      if (m.y > gy - 6) {
        if (m.kind === "bomb" && !shielded) {
          this.score -= 20;
          this.flashUntil = now + 0.5;
          beep(140, 0.35, "square", 0.18);
        }
        m.dead = true;
      }
    }
    this.meteors = this.meteors.filter((m) => !m.dead && m.y < H + 40);
    this.fx = this.fx.filter((f) => (now - f.t0) / f.dur < 1);
  }

  draw(now) {
    const gy = this.groundY();
    ctx.strokeStyle = HAIR;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, gy);
    ctx.lineTo(W, gy);
    ctx.stroke();
    const shielded = now < this.shieldUntil;
    if (shielded) {
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(this.x, gy, 46, Math.PI, Math.PI * 2);
      ctx.stroke();
    }
    ctx.fillStyle = INK;
    ctx.beginPath();
    ctx.moveTo(this.x, gy - 28);
    ctx.lineTo(this.x - 12, gy);
    ctx.lineTo(this.x + 12, gy);
    ctx.closePath();
    ctx.fill();
    for (const m of this.meteors) {
      if (m.kind === "bomb") {
        ctx.strokeStyle = INK;
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        for (let i = 0; i < 8; i++) {
          const a = (i / 8) * 6.28;
          const rr = i % 2 ? m.r : m.r * 0.55;
          const px = m.x + Math.cos(a) * rr;
          const py = m.y + Math.sin(a) * rr;
          if (i) ctx.lineTo(px, py);
          else ctx.moveTo(px, py);
        }
        ctx.closePath();
        ctx.stroke();
      } else {
        ctx.fillStyle = ACCENT;
        ctx.beginPath();
        ctx.arc(m.x, m.y, m.r, 0, 6.28);
        ctx.fill();
      }
    }
    for (const f of this.fx) {
      const u = (now - f.t0) / f.dur;
      ctx.strokeStyle = ACCENT;
      ctx.globalAlpha = 1 - u;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(f.x, f.y, 10 + 100 * u, 0, 6.28);
      ctx.stroke();
      ctx.globalAlpha = 1;
    }
    if (now < this.flashUntil) {
      ctx.fillStyle = "rgba(154, 52, 18, 0.08)";
      ctx.fillRect(0, 0, W, H);
    }
  }
}

class SimonGame {
  constructor() {
    this.seq = ["wave", "wave", "wave", "wave", "bend", "bend", "bend", "bend"];
    for (let i = this.seq.length - 1; i > 0; i--) {
      const j = (Math.random() * (i + 1)) | 0;
      [this.seq[i], this.seq[j]] = [this.seq[j], this.seq[i]];
    }
    this.idx = 0;
    this.phase = "wait";
    this.phaseEnd = 0;
    this.score = 0;
    this.streak = 0;
    this.best = 0;
    this.correct = 0;
    this.countdown = 3;
    this.countAt = performance.now() / 1000;
    this.over = false;
    this.window = 1.8;
    this.fb = "";
    this.fbBad = false;
    this.fbUntil = 0;
  }

  onGesture(g) {
    if (this.over || this.phase !== "show") return;
    if (g !== "wave" && g !== "bend") return;
    const now = performance.now() / 1000;
    if (g === this.seq[this.idx]) {
      this.streak += 1;
      this.best = Math.max(this.best, this.streak);
      this.score += 10 * this.streak;
      this.correct += 1;
      beep(660, 0.12, "sine", 0.16);
      this.fb = "ok";
      this.fbBad = false;
      this.fbUntil = now + 0.6;
      this.phase = "gap";
      this.phaseEnd = now + 0.9;
      promptEl.hidden = true;
    } else {
      this.streak = 0;
      beep(160, 0.25, "square", 0.16);
      this.fb = "miss";
      this.fbBad = true;
      this.fbUntil = now + 0.8;
    }
  }

  tick(now) {
    if (this.over) return;
    if (this.countdown > 0) {
      if (now - this.countAt >= 0.6) {
        this.countdown -= 1;
        this.countAt = now;
        if (this.countdown === 0) {
          this.phase = "show";
          this.phaseEnd = now + this.window;
          promptEl.textContent = this.seq[0];
          promptEl.hidden = false;
          beep(520, 0.12, "triangle", 0.14);
        }
      }
      return;
    }
    if (this.phase === "show" && now >= this.phaseEnd) {
      this.streak = 0;
      this.fb = "miss";
      this.fbBad = true;
      this.fbUntil = now + 0.8;
      beep(160, 0.25, "square", 0.16);
      this.phase = "gap";
      this.phaseEnd = now + 0.9;
      promptEl.hidden = true;
    } else if (this.phase === "gap" && now >= this.phaseEnd) {
      this.idx += 1;
      if (this.idx >= this.seq.length) {
        this.over = true;
        document.getElementById("score-num").textContent = String(this.score);
        promptEl.hidden = true;
        feedbackEl.hidden = true;
        showOverlay(
          "SIMON",
          `${this.correct}/${this.seq.length} · streak ${this.best}`,
          "again",
          "score",
        );
        return;
      }
      this.phase = "show";
      this.phaseEnd = now + this.window;
      promptEl.textContent = this.seq[this.idx];
      promptEl.hidden = false;
    }
  }

  draw(now) {
    if (this.countdown > 0) {
      ctx.fillStyle = INK;
      ctx.font = "64px Georgia, serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(String(this.countdown), W / 2, H / 2);
      return;
    }
    if (this.phase === "show") {
      const frac = Math.max(0, (this.phaseEnd - now) / this.window);
      ctx.strokeStyle = ACCENT;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(W / 2, H * 0.42, 28, -Math.PI / 2, -Math.PI / 2 + frac * Math.PI * 2);
      ctx.stroke();
    }
    if (this.fbUntil && now < this.fbUntil) {
      feedbackEl.textContent = this.fb;
      feedbackEl.className = this.fbBad ? "bad" : "";
      feedbackEl.hidden = false;
    } else if (this.fbUntil) {
      feedbackEl.hidden = true;
      this.fbUntil = 0;
    }
  }
}

function paint(now) {
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, W, H);
  if (game && !overlay.hidden) return;
  if (game) game.draw(now);
}

let lastT = performance.now() / 1000;
function loop() {
  const now = performance.now() / 1000;
  const dt = Math.min(0.05, now - lastT);
  lastT = now;
  if (game && !game.over) {
    game.tick(now, dt);
    if (game instanceof PopGame && !game.over) {
      document.getElementById("hud-score").textContent = String(game.score);
      document.getElementById("hud-time").textContent = String(Math.max(0, Math.ceil(game.endAt - now)));
      shieldEl.style.width = `${Math.max(0, (game.shieldUntil - now) / 1.6) * 100}%`;
    } else if (game instanceof SimonGame && !game.over) {
      document.getElementById("hud-score").textContent = String(game.score);
      document.getElementById("hud-time").textContent = game.countdown > 0
        ? String(game.countdown)
        : `${game.idx + 1}/${game.seq.length}`;
    }
  }
  paint(now);
  requestAnimationFrame(loop);
}

function blank() {
  status.textContent = "no signal";
  document.getElementById("r-class").textContent = "—";
  document.getElementById("r-fps").textContent = "—";
}

function onMsg(msg) {
  if (!msg || msg.stale === true || msg.state == null) {
    blank();
    return;
  }
  status.textContent = "live";
  document.getElementById("r-class").textContent = LABELS.has(msg.state) ? msg.state : "still";
  document.getElementById("r-fps").textContent = Number(msg.fps).toFixed(1);
  if (!msg.events) return;
  for (const ev of msg.events) {
    if (!ev || !(ev.n > seen)) continue;
    seen = ev.n;
    if (LABELS.has(ev.gesture) && ev.gesture !== "still" && game) game.onGesture(ev.gesture);
  }
}

function connect() {
  seen = 0;
  socket = new WebSocket(url);
  socket.onclose = () => {
    blank();
    setTimeout(connect, 900);
  };
  socket.onmessage = (ev) => {
    try { onMsg(JSON.parse(ev.data)); } catch { return; }
  };
}

switchMode("pop");
connect();
requestAnimationFrame(loop);
