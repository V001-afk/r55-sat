/* app.js - the page: buttons, results table, and drawing the party.
 * The maths lives in ramsey.js; heavy work runs in worker.js. */
"use strict";

const $ = (id) => document.getElementById(id);
const fmt = (x) => x.toLocaleString("en-GB");
const ms = (t) => (t < 1000 ? `${t.toFixed(0)} ms` : `${(t / 1000).toFixed(2)} s`);

// ---------------------------------------------------------------------
// Background worker (falls back to the main thread if workers are blocked,
// e.g. when the page is opened straight from a file)
// ---------------------------------------------------------------------
let worker = null;
let current = null;               // the job waiting for an answer

function startWorker() {
  try {
    worker = new Worker("worker.js");
    worker.onmessage = (e) => {
      if (!current) return;
      current.handler(e.data);
      if (e.data.type === "solved" || e.data.type === "checked") {
        const done = current; current = null; done.resolve(e.data);
      }
    };
    worker.onerror = (e) => {      // worker failed to load: do it inline
      e.preventDefault();
      worker = null;
      if (current) {
        const job = current; current = null;
        job.resolve(runInline(job.job, job.handler));
      }
    };
  } catch (_) {
    worker = null;
  }
}
startWorker();

/** Send a job; reports come back through handler(msg). */
function runJob(job, handler) {
  return new Promise((resolve) => {
    if (worker) {
      current = { job, handler, resolve };
      worker.postMessage(job);
      return;
    }
    // Fallback: same work on this thread (the page pauses briefly).
    setTimeout(() => resolve(runInline(job, handler)), 20);
  });
}

function runInline(job, handler) {
  const R = window.Ramsey;
  if (job.type === "check") {
    const t = performance.now();
    const msg = { type: "checked", ...job, ...R.verifyParty(job.n, job.k, job.friends),
                  ms: performance.now() - t };
    handler(msg); return msg;
  }
  const { n, k } = job, m = Math.floor(n / 2);
  const cnf = R.circulantClauses(n, k);
  let t = performance.now();
  const res = R.solve(cnf, m);
  const solveMs = performance.now() - t;
  let check = null;
  if (res.sat) {
    t = performance.now();
    check = { ...R.verifyParty(n, k, res.friends), ms: performance.now() - t };
  }
  const msg = { type: "solved", n, k, unknowns: m, rules: cnf.count, sat: res.sat,
                friends: res.friends, nodes: res.nodes, solveMs, check };
  handler(msg); return msg;
}

// ---------------------------------------------------------------------
// 1. Search
// ---------------------------------------------------------------------
const results = new Map();        // n -> solved message

function parseSizes(text, k) {
  const ns = text.split(/[\s,]+/).map(Number).filter((x) => Number.isInteger(x));
  return [...new Set(ns)].filter((n) => n >= Math.max(k, 3) && n <= 60);
}

function rowHtml(n, cells) {
  return `<td>${n}</td>` + cells.map((c) => `<td>${c}</td>`).join("");
}

async function runSearch() {
  const k = +$("k").value;
  const sizes = parseSizes($("sizes").value, k);
  if (!sizes.length) { alert("Enter party sizes between 3 and 60, e.g. 41 42 43"); return; }
  $("run").disabled = true;
  $("conclusion").hidden = true;
  results.clear();
  const tbody = $("rows");
  tbody.innerHTML = "";
  const rows = {};
  for (const n of sizes) {
    const tr = document.createElement("tr");
    tr.innerHTML = rowHtml(n, [Math.floor(n / 2), "", `<span class="muted">waiting</span>`, "", ""]);
    tbody.appendChild(tr);
    rows[n] = tr;
  }
  for (const n of sizes) {
    const tr = rows[n];
    tr.cells[3].innerHTML = `<span class="badge working">solving…</span>`;
    const msg = await runJob({ type: "solve", n, k }, (m) => {
      if (m.type === "encoded") tr.cells[2].textContent = fmt(m.rules);
      if (m.type === "progress" && m.stage === "solve")
        tr.cells[4].textContent = `${fmt(m.nodes)} steps…`;
      if (m.type === "progress" && m.stage === "check")
        tr.cells[5].textContent = `${Math.round((100 * m.checked) / m.total)}%…`;
    });
    results.set(n, msg);
    tr.cells[2].textContent = fmt(msg.rules);
    tr.cells[3].innerHTML = msg.sat
      ? `<span class="badge found">found</span>`
      : `<span class="badge none">none exists</span>`;
    tr.cells[4].textContent = `${ms(msg.solveMs)} · ${fmt(msg.nodes)} steps`;
    if (msg.sat) {
      const c = msg.check;
      tr.cells[5].innerHTML = c.ok
        ? `<span class="pass">all ${fmt(c.checked)} pass</span> <span class="muted">(${ms(c.ms)})</span>`
        : `<span class="failtxt">FAILED at ${c.badGroup.join(", ")}</span>`;
      tr.classList.add("clickable");
      tr.onclick = () => showParty(n, k, msg.friends, tr);
      if (!document.querySelector(".results tr.selected")) showParty(n, k, msg.friends, tr);
    } else {
      tr.cells[5].innerHTML = `<span class="muted">nothing to check</span>`;
    }
  }
  showConclusion(k, sizes);
  $("run").disabled = false;
}

function showConclusion(k, sizes) {
  const found = sizes.filter((n) => results.get(n).sat);
  const none = sizes.filter((n) => !results.get(n).sat);
  const parts = [];
  if (found.length) {
    const best = Math.max(...found);
    parts.push(`<b>R(${k},${k}) &ge; ${best + 1}</b>: a ${best}-guest party with no ${k} mutual friends or strangers exists.`);
  }
  if (none.length) parts.push(`No symmetric party for ${none.join(", ")} guests.`);
  if (k === 5) parts.push(`<span class="muted">Known today: 43 &le; R(5,5) &le; 46.</span>`);
  if (k === 4) parts.push(`<span class="muted">Known: R(4,4) = 18.</span>`);
  if (k === 3) parts.push(`<span class="muted">Known: R(3,3) = 6.</span>`);
  $("conclusion").innerHTML = parts.join("<br>");
  $("conclusion").hidden = false;
}

// ---------------------------------------------------------------------
// 2. Drawing the party on a circle
// ---------------------------------------------------------------------
const view = { n: 41, friends: [], bad: null };

function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

function draw() {
  const canvas = $("circle");
  const size = canvas.clientWidth || 560;
  const dpr = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(size * dpr)) {
    canvas.width = Math.round(size * dpr);
    canvas.height = Math.round(size * dpr);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, size, size);

  const { n, friends, bad } = view;
  const isFriend = new Set(friends);
  const c = size / 2, r = size * 0.42;
  const pos = [];
  for (let i = 0; i < n; i++) {
    const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
    pos.push([c + r * Math.cos(a), c + r * Math.sin(a)]);
  }
  const showStr = $("showStrangers").checked;
  const badSet = new Set(bad || []);

  ctx.lineCap = "round";
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      const friend = isFriend.has(Ramsey.dist(i, j, n));
      if (!friend && !showStr) continue;
      ctx.strokeStyle = friend ? css("--friend") : css("--stranger");
      ctx.globalAlpha = friend ? 0.45 : 0.22;
      ctx.lineWidth = friend ? 0.8 : 0.6;
      ctx.beginPath(); ctx.moveTo(...pos[i]); ctx.lineTo(...pos[j]); ctx.stroke();
    }
  }
  // The bad group, if any: all its pairs in red.
  if (bad) {
    ctx.globalAlpha = 1; ctx.strokeStyle = css("--bad"); ctx.lineWidth = 3;
    for (let a = 0; a < bad.length; a++)
      for (let b = a + 1; b < bad.length; b++) {
        ctx.beginPath(); ctx.moveTo(...pos[bad[a]]); ctx.lineTo(...pos[bad[b]]); ctx.stroke();
      }
  }
  // People.
  ctx.globalAlpha = 1;
  const dot = Math.max(3, Math.min(8, 140 / n));
  ctx.font = `${Math.max(9, Math.min(12, 300 / n))}px system-ui, sans-serif`;
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  for (let i = 0; i < n; i++) {
    ctx.fillStyle = badSet.has(i) ? css("--bad") : "#e6ebf3";
    ctx.beginPath(); ctx.arc(pos[i][0], pos[i][1], badSet.has(i) ? dot + 2 : dot, 0, 2 * Math.PI); ctx.fill();
    const a = -Math.PI / 2 + (2 * Math.PI * i) / n;
    ctx.fillStyle = css("--muted");
    ctx.fillText(String(i), c + (r + 16) * Math.cos(a), c + (r + 16) * Math.sin(a));
  }
}

function showParty(n, k, friends, tr) {
  document.querySelectorAll(".results tr.selected").forEach((x) => x.classList.remove("selected"));
  if (tr) tr.classList.add("selected");
  view.n = n; view.friends = friends.slice(); view.bad = null;
  const pairs = n * friends.length - (n % 2 === 0 && friends.includes(n / 2) ? n / 2 : 0);
  $("vizCaption").innerHTML = `<b>${n} guests</b>, ${fmt(pairs)} friend pairs. Friends sit
    ${friends.join(", ")} seats apart. No ${k} are all friends or all strangers.`;
  // Load it into the builder too, so it can be edited.
  $("ownN").value = n; $("ownK").value = k;
  buildChips(friends);
  $("checkResult").textContent = "";
  draw();
}

// ---------------------------------------------------------------------
// 3. Build your own party
// ---------------------------------------------------------------------
function buildChips(selected) {
  const n = clampN(+$("ownN").value);
  const m = Math.floor(n / 2);
  const on = new Set(selected.filter((d) => d <= m));
  const box = $("distances");
  box.innerHTML = "";
  for (let d = 1; d <= m; d++) {
    const chip = document.createElement("div");
    chip.className = "chip" + (on.has(d) ? " on" : "");
    chip.textContent = d;
    chip.title = `People ${d} seats apart are ${on.has(d) ? "friends" : "strangers"}`;
    chip.onclick = () => { chip.classList.toggle("on"); ownChanged(); };
    box.appendChild(chip);
  }
}

function clampN(n) { return Math.max(5, Math.min(60, Number.isFinite(n) ? Math.round(n) : 41)); }

function ownFriends() {
  return [...document.querySelectorAll("#distances .chip.on")].map((c) => +c.textContent);
}

function ownChanged() {
  document.querySelectorAll(".results tr.selected").forEach((x) => x.classList.remove("selected"));
  view.n = clampN(+$("ownN").value);
  view.friends = ownFriends();
  view.bad = null;
  $("vizCaption").innerHTML = `<b>Your party:</b> ${view.n} guests, friends at
    distances ${view.friends.join(", ") || "(none)"}. Press <b>Check it</b>.`;
  $("checkResult").textContent = "";
  draw();
}

async function checkOwn() {
  const n = clampN(+$("ownN").value), k = +$("ownK").value;
  $("ownN").value = n;
  const friends = ownFriends();
  $("check").disabled = true;
  $("checkResult").innerHTML = `<span class="muted">Checking all ${fmt(Ramsey.choose(n, k))} groups of ${k}…</span>`;
  const msg = await runJob({ type: "check", n, k, friends }, () => {});
  $("check").disabled = false;
  view.n = n; view.friends = friends; view.bad = msg.ok ? null : msg.badGroup;
  $("vizCaption").innerHTML = `<b>Your party:</b> ${n} guests, friends at distances
    ${friends.join(", ") || "(none)"}. ` + (msg.ok
      ? `<span class="pass">Every group of ${k} is mixed.</span>`
      : `<span class="failtxt">Red: ${k} mutual ${msg.kind}.</span>`);
  if (msg.ok) {
    $("checkResult").innerHTML = `<span class="pass">&#10003; Works.</span> All ${fmt(msg.checked)}
      groups of ${k} are mixed, so R(${k},${k}) &gt; ${n}. <span class="muted">(${ms(msg.ms)})</span>`;
  } else {
    $("checkResult").innerHTML = `<span class="failtxt">&#10007; Fails.</span> Guests
      ${msg.badGroup.join(", ")} are ${k} mutual ${msg.kind}, shown in red.
      <span class="muted">(${fmt(msg.checked)} groups were fine before it)</span>`;
  }
  draw();
}

// ---------------------------------------------------------------------
// Install as an app (Chrome / Edge show this when the app is installable)
// ---------------------------------------------------------------------
let installPrompt = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  installPrompt = e;
  $("install").hidden = false;
});
$("install").onclick = async () => {
  if (!installPrompt) return;
  installPrompt.prompt();
  await installPrompt.userChoice;
  installPrompt = null;
  $("install").hidden = true;
};
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}

// ---------------------------------------------------------------------
// Wire up
// ---------------------------------------------------------------------
$("run").onclick = runSearch;
$("check").onclick = checkOwn;
$("showStrangers").onchange = draw;
$("ownN").onchange = () => { buildChips(ownFriends()); ownChanged(); };
$("ownK").onchange = () => { $("checkResult").textContent = ""; };
window.addEventListener("resize", draw);

buildChips([1, 5, 8, 12, 13, 14, 17, 18, 19, 20]);
view.friends = ownFriends();
draw();
