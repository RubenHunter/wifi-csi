import {
  ACCENT, HAIRLINE, INK, byId, fitCanvas, loadConfig, openFeed, setText,
} from "/shared.js";

const LABELS = new Set(["still", "wave", "bend"]);
const ZONES = ["LEFT", "CENTER", "RIGHT"];
const POP_S = 30;
const SHIELD_S = 1.6;
const HIT_FLASH_S = 0.5;
const TURN = Math.PI * 2;

const canvas = byId("game");
const overlay = byId("overlay");
const promptEl = byId("prompt");
const feedbackEl = byId("feedback");
const shieldEl = byId("hud-shield").firstElementChild;

const nowS = () => performance.now() / 1000;

let ctx, W = 1, H = 1;
function layout() {
  ({ g: ctx, w: W, h: H } = fitCanvas(canvas));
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

function showOverlay(title, sub, startLabel, scoreTxt) {
  setText("ov-title", title);
  setText("ov-sub", sub);
  setText("start", startLabel);
  byId("scoreline").hidden = !scoreTxt;
  setText("score-txt", scoreTxt || "");
  overlay.hidden = false;
  promptEl.hidden = true;
  feedbackEl.hidden = true;
}

function switchMode(next) {
  mode = next;
  game = null;
  byId("btn-pop").classList.toggle("on", next === "pop");
  byId("btn-simon").classList.toggle("on", next === "simon");
  setText("hud-score", "0");
  setText("hud-time", next === "pop" ? String(POP_S) : "—");
  shieldEl.style.width = "0%";
  showOverlay(
    next === "pop" ? "WAVE-POP" : "SIMON",
    next === "pop" ? "wave blasts. bend shields." : "wave or bend, before the window closes.",
    "start",
  );
}

byId("btn-pop").onclick = () => switchMode("pop");
byId("btn-simon").onclick = () => switchMode("simon");
byId("start").onclick = () => {
  overlay.hidden = true;
  game = mode === "pop" ? new PopGame() : new SimonGame();
};

class PopGame {
  constructor() {
    this.score = 0;
    this.endAt = nowS() + POP_S;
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
    const now = nowS();
    if (g === "wave") this.blast(now);
    else if (g === "bend") {
      this.shieldUntil = now + SHIELD_S;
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
          this.flashUntil = now + HIT_FLASH_S;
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
      setText("score-num", String(this.score));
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
        wob: Math.random() * TURN,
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
          this.flashUntil = now + HIT_FLASH_S;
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
    ctx.strokeStyle = HAIRLINE;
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
          const a = (i / 8) * TURN;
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
        ctx.arc(m.x, m.y, m.r, 0, TURN);
        ctx.fill();
      }
    }
    for (const f of this.fx) {
      const u = (now - f.t0) / f.dur;
      ctx.strokeStyle = ACCENT;
      ctx.globalAlpha = 1 - u;
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(f.x, f.y, 10 + 100 * u, 0, TURN);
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
    this.countAt = nowS();
    this.over = false;
    this.window = 1.8;
    this.fb = "";
    this.fbBad = false;
    this.fbUntil = 0;
  }

  onGesture(g) {
    if (this.over || this.phase !== "show") return;
    if (g !== "wave" && g !== "bend") return;
    const now = nowS();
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
        setText("score-num", String(this.score));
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
  layout();
  if (game && overlay.hidden) game.draw(now);
}

let lastT = nowS();
function loop() {
  const now = nowS();
  const dt = Math.min(0.05, now - lastT);
  lastT = now;
  if (game && !game.over) {
    game.tick(now, dt);
    if (game instanceof PopGame && !game.over) {
      setText("hud-score", String(game.score));
      setText("hud-time", String(Math.max(0, Math.ceil(game.endAt - now))));
      shieldEl.style.width = `${Math.max(0, (game.shieldUntil - now) / SHIELD_S) * 100}%`;
    } else if (game instanceof SimonGame && !game.over) {
      setText("hud-score", String(game.score));
      setText("hud-time", game.countdown > 0
        ? String(game.countdown)
        : `${game.idx + 1}/${game.seq.length}`);
    }
  }
  paint(now);
  requestAnimationFrame(loop);
}

function onMessage(msg) {
  setText("status", msg ? "live" : "no signal");
  setText("r-class", msg ? msg.state : "—");
  setText("r-fps", msg ? msg.fps.toFixed(1) : "—");
  if (!msg) return;
  for (const ev of msg.events) {
    if (ev.n <= seen) continue;
    seen = ev.n;
    if (LABELS.has(ev.gesture) && ev.gesture !== "still" && game) game.onGesture(ev.gesture);
  }
}

function showZones(send) {
  const slot = byId("zones");
  for (const label of ZONES) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.textContent = label;
    btn.onclick = () => send(`zone ${label}`);
    slot.append(btn);
  }
  slot.append(" experimental. left/right not proven.");
  slot.hidden = false;
}

switchMode("pop");
requestAnimationFrame(loop);

const cfg = await loadConfig();
// The server numbers events from 1 again after a restart.
const send = openFeed(cfg, onMessage, () => { seen = 0; });
byId("btn-cal").onclick = () => send("calibrate");
if (cfg.experimental && cfg.zone) showZones(send);
