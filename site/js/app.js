import { detectLang, t } from "./i18n.js";
import { expectedGoals, outcomeProbs, topScores } from "./poisson.js";
import { startMotion } from "./motion.js";

const BARCA = "FC Barcelona";
const RIVAL = "Real Madrid CF";
const FILES = ["meta", "params", "titles", "league", "scorers", "champions", "cups", "next", "history", "backtest"];
const SERIES = [["laliga", "comp_laliga", "#1e63b0"], ["champions", "comp_champions", "#a50044"],
  ["copa_del_rey", "comp_copa", "#b07800"], ["supercopa", "comp_supercopa", "#2a8a6a"]]; // validated: colour-blind safe, >= 3:1 on white
const TIP_CHARTS = ["points-hist", "evolution", "calibration"];
const COMP_ORDER = ["PD", "PL", "BL1", "SA", "FL1", "DED", "PPL", "CL"];
const SIMS = 10000; // build default (python -m barca.build --sims)

const $ = (id) => document.getElementById(id);
const data = {};
let lang = detectLang(readStoredLang(), navigator.language);

function readStoredLang() {
  try { return localStorage.getItem("lang"); } catch { return null; }
}

const locale = () => (lang === "pt" ? "pt-BR" : "en-GB");
const tr = (key, vars) => t(lang, key, vars);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

function pct(p) {
  if (p > 0 && p < 0.005) return "<1%";
  if (p < 1 && p > 0.995) return ">99%";
  return new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 0 }).format(p);
}
const num = (x, digits = 0) => new Intl.NumberFormat(locale(), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(x);
const date = (iso) => new Intl.DateTimeFormat(locale(), { day: "numeric", month: "long", year: "numeric" })
  .format(new Date(`${iso.slice(0, 10)}T12:00:00Z`));
const short = (name) => data.params?.teams[name]?.short ?? name;
const rankHead = (label = "col_pos_label") =>
  `<th scope="col" class="rank" title="${esc(tr(label))}"><span aria-hidden="true">${esc(tr("col_rank"))}</span><span class="sr-only">${esc(tr(label))}</span></th>`;
const pcell = (p) => `<td class="p" style="--p:${p.toFixed(4)}">${pct(p)}</td>`;
const unavailable = (el) => { el.innerHTML = `<p class="unavailable">${esc(tr("unavailable"))}</p>`; };

async function load() {
  const results = await Promise.allSettled(FILES.map((f) =>
    fetch(`data/${f}.json`, { cache: "no-cache" }).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); })));
  FILES.forEach((f, i) => { data[f] = results[i].status === "fulfilled" ? results[i].value : null; });
}

function renderStatic() {
  document.documentElement.lang = lang === "pt" ? "pt-BR" : "en";
  document.title = tr("page_title");
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = tr(el.dataset.i18n); });
  document.querySelector(".nav").setAttribute("aria-label", tr("nav_label"));
  $("lang-toggle").textContent = tr("lang_switch");
  $("lang-toggle").setAttribute("aria-label", tr("lang_switch_label"));
  $("data-date").textContent = data.meta?.data_through ? tr("data_through", { date: date(data.meta.data_through) }) : "";
  const banner = $("warning-banner");
  banner.hidden = !(data.meta?.warnings?.length || FILES.some((f) => !data[f]));
  banner.textContent = tr("warning_banner", { date: data.meta?.data_through ? date(data.meta.data_through) : "?" });
  $("demo-banner").hidden = !data.meta?.demo;
  $("comp-tabs").setAttribute("aria-label", tr("tabs_label"));
  const notes = [];
  if (data.meta?.cups_updated) notes.push(tr("cups_updated", { date: date(data.meta.cups_updated) }));
  notes.push(tr("sims_note", { n: num(SIMS) }));
  $("cups-note").textContent = notes.join(" ");
}

/* ---------- Match predictor ---------- */

function fillPickers() {
  const groups = {};
  for (const [name, team] of Object.entries(data.params.teams)) {
    if (!team.competitions?.length) continue;
    const comp = team.competitions.find((c) => c !== "CL") ?? "CL";
    (groups[comp] ??= []).push(name);
  }
  const html = COMP_ORDER.filter((c) => groups[c]).map((c) =>
    `<optgroup label="${esc(tr(`comp_${c}`))}">${groups[c]
      .sort((x, y) => short(x).localeCompare(short(y), locale()))
      .filter((n) => n !== BARCA)
      .map((n) => `<option value="${esc(n)}">${esc(short(n))}</option>`).join("")}</optgroup>`).join("");
  const names = Object.values(groups).flat();
  const b = $("team-b").value || (names.includes(RIVAL) ? RIVAL : names.find((n) => n !== BARCA));
  $("team-a").textContent = short(BARCA);
  $("team-b").innerHTML = html;
  $("team-b").value = b;
}

function renderPrediction() {
  const out = $("prediction");
  if (!data.params) { $("pickers").hidden = true; return unavailable(out); }
  const a = BARCA, b = $("team-b").value, venue = $("venue").value;
  const [home, away] = venue === "b" ? [b, a] : [a, b];
  const [lh, la] = expectedGoals(data.params, home, away, venue === "n");
  const [ph, pd, pa] = outcomeProbs(lh, la);
  const swap = venue === "b";
  const [winA, winB] = swap ? [pa, ph] : [ph, pa];
  const [xgA, xgB] = swap ? [la, lh] : [lh, la];
  const seg = (cls, p) => `<div class="seg ${cls}" style="flex-basis:${(p * 100).toFixed(2)}%">${p >= 0.09 ? pct(p) : ""}</div>`;
  const scores = topScores(lh, la).map(([h, g, p]) => {
    const [sa, sb] = swap ? [g, h] : [h, g];
    return `<li><b>${sa}–${sb}</b><span>${pct(p)}</span></li>`;
  }).join("");
  out.innerHTML = `
    <div class="outcome">
      <div class="outcome-bar">${seg("home", winA)}${seg("draw", pd)}${seg("away", winB)}</div>
      <div class="outcome-labels">
        <span>${esc(tr("win_of", { team: short(a) }))}: ${pct(winA)}</span>
        <span>${esc(tr("draw"))}: ${pct(pd)}</span>
        <span>${esc(tr("win_of", { team: short(b) }))}: ${pct(winB)}</span>
      </div>
    </div>
    <div class="details">
      <div><h3>${esc(tr("expected_goals"))}</h3><p class="xg">${num(xgA, 1)} – ${num(xgB, 1)}</p></div>
      <div><h3>${esc(tr("likely_scores"))}</h3><ul class="scores">${scores}</ul></div>
    </div>`;
}

/* ---------- Titles ---------- */

function renderTitles() {
  const el = $("titles");
  if (!data.titles) return unavailable(el);
  const comps = [["laliga", "comp_laliga"], ["champions", "comp_champions"],
    ["copa_del_rey", "comp_copa"], ["supercopa", "comp_supercopa"]];
  const meter = (p) => `<div class="meter" aria-hidden="true"><i style="width:${(p * 100).toFixed(1)}%"></i></div>`;
  el.innerHTML = `<div class="titles-grid">
    <div class="hero-any">
      <div class="pct" data-p="${data.titles.at_least_one}">${pct(data.titles.at_least_one)}</div>
      <p>${esc(tr("hero_any"))}</p>
    </div>
    <div class="trophies">${comps.map(([key, label]) => `
      <div class="trophy">
        <div class="pct" data-p="${data.titles[key]}">${pct(data.titles[key])}</div>
        <div class="name">${esc(tr(label))}</div>${meter(data.titles[key])}
      </div>`).join("")}</div>
  </div>`;
}

function renderHistogram() {
  const el = $("points-hist");
  const dist = data.league?.focus?.points_dist;
  if (!dist) return unavailable(el);
  const pts = Object.keys(dist).map(Number).sort((x, y) => x - y);
  const lo = pts[0], hi = pts[pts.length - 1];
  const W = 720, H = 200, pad = 24, n = hi - lo + 1, bw = (W - 2 * pad) / n;
  const max = Math.max(...Object.values(dist));
  const mode = pts.find((p) => dist[p] === max);
  const bars = pts.map((p) => {
    const h = (dist[p] / max) * (H - 2 * pad);
    const x = pad + (p - lo) * bw;
    const label = `${p} ${tr("points_axis")}: ${pct(dist[p])}`;
    return `<rect class="bar${p === mode ? " mode" : ""}" tabindex="0" x="${(x + 1).toFixed(1)}" y="${(H - pad - h).toFixed(1)}" width="${Math.max(bw - 2, 1).toFixed(1)}" height="${h.toFixed(1)}" rx="2" data-tip="${esc(label)}" aria-label="${esc(label)}"></rect>`;
  }).join("");
  const step = n > 30 ? 5 : n > 12 ? 2 : 1;
  const ticks = [];
  for (let p = Math.ceil(lo / step) * step; p <= hi; p += step) {
    ticks.push(`<text class="axis" x="${(pad + (p - lo + 0.5) * bw).toFixed(1)}" y="${H - 6}" text-anchor="middle">${p}</text>`);
  }
  const mx = pad + (mode - lo + 0.5) * bw;
  const anchor = mx > W * 0.75 ? "end" : mx < W * 0.25 ? "start" : "middle";
  const label = `<text class="mode-label" x="${mx.toFixed(1)}" y="${pad - 8}" text-anchor="${anchor}">${esc(tr("hist_mode", { n: mode }))}</text>`;
  const barca = data.league.teams.find((r) => r.name === BARCA);
  $("hist-now").textContent = barca ? tr("hist_now", { pts: barca.points, played: barca.played }) : "";
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(tr("points_hist_title"))}">
    <line class="base" x1="${pad}" x2="${W - pad}" y1="${H - pad}" y2="${H - pad}"></line>${bars}${ticks.join("")}${label}</svg>`;
}

function renderLeague() {
  const el = $("league");
  if (!data.league) return unavailable(el);
  const rows = data.league.teams.map((r, i) => `
    <tr${r.name === BARCA ? ' class="barca"' : ""}>
      <td class="rank">${i + 1}</td><td class="left">${esc(r.short ?? r.name)}</td><td>${r.played}</td><td>${r.points}</td><td>${num(r.exp_points)}</td>
      ${pcell(r.p_title)}${pcell(r.p_top4)}${pcell(r.p_relegation)}
    </tr>`).join("");
  el.innerHTML = `<table><thead><tr>${rankHead()}${["col_team", "col_played", "col_points", "col_exp_points", "col_title", "col_top4", "col_relegation"]
    .map((k, i) => `<th scope="col"${i === 0 ? ' class="left"' : ""}>${esc(tr(k))}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
}

function renderScorers() {
  const el = $("scorers");
  if (!data.scorers?.players?.length) return unavailable(el);
  const rows = data.scorers.players.map((s) => `
    <tr${s.team === BARCA ? ' class="barca"' : ""}>
      <td>${esc(s.player)}</td><td class="left">${esc(s.club)}</td><td>${s.goals}</td>
      <td>${num(s.exp_final)}</td><td>${num(s.p10)}–${num(s.p90)}</td>${pcell(s.p_pichichi)}
    </tr>`).join("");
  el.innerHTML = `<table><thead><tr>${["col_player", "col_club", "col_goals", "col_projection", "col_range", "col_pichichi"]
    .map((k, i) => `<th scope="col"${i === 1 ? ' class="left"' : ""}>${esc(tr(k))}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
}

function renderChampions() {
  const el = $("champions");
  if (!data.champions?.teams?.length) return unavailable(el);
  const rows = data.champions.teams.map((r, i) => `
    <tr${r.name === BARCA ? ' class="barca"' : ""}>
      <td class="rank">${i + 1}</td><td class="left">${esc(short(r.name))}</td><td>${r.played}</td><td>${r.points}</td>
      ${pcell(r.p_top8)}${pcell(r.p_top24)}${pcell(r.p_win)}
    </tr>`).join("");
  const { stage, ties } = data.champions;
  const ko = ties?.length ? `<h3>${esc(tr(`ko_stage_${stage}`))}</h3>
    <div class="table-wrap"><table class="ties"><tbody>${tiesRows(ties)}</tbody></table></div>` : "";
  el.innerHTML = `${ko}<table><thead><tr>${rankHead()}${["col_team", "col_played", "col_points", "col_top8", "col_top24", "col_title"]
    .map((k, i) => `<th scope="col"${i === 0 ? ' class="left"' : ""}>${esc(tr(k))}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
}

function tiesRows(ties) {
  const side = (name) => `<span${name === BARCA ? ' class="barca-name"' : ""}>${esc(short(name))}</span>`;
  return ties.map((t) => `
    <tr${[t.home, t.away].includes(BARCA) ? ' class="barca"' : ""}>
      <td class="left">${side(t.home)}</td><td>${pct(t.p_home)}</td>
      <td class="vs" aria-hidden="true">×</td>
      <td class="left">${pct(1 - t.p_home)}</td><td class="left">${side(t.away)}</td>
    </tr>`).join("");
}

function renderCup(key) {
  const el = $(key);
  if (!data.cups) return unavailable(el);
  const cup = data.cups[key];
  if (!cup?.ties?.length) { el.innerHTML = `<p class="unavailable">${esc(tr("cup_empty"))}</p>`; return; }
  const ties = tiesRows(cup.ties);
  const odds = cup.teams.map((r) => `
    <tr${r.name === BARCA ? ' class="barca"' : ""}><td>${esc(short(r.name))}</td>${pcell(r.p_win)}</tr>`).join("");
  el.innerHTML = `
    <h3>${esc(tr("ties_title"))}</h3>
    <div class="table-wrap"><table class="ties"><tbody>${ties}</tbody></table></div>
    <h3>${esc(tr("cup_odds_title"))}</h3>
    <div class="table-wrap"><table class="cup-odds"><thead><tr><th scope="col">${esc(tr("col_team"))}</th><th scope="col">${esc(tr("col_title"))}</th></tr></thead>
    <tbody>${odds}</tbody></table></div>`;
}

/* ---------- Next matches, evolution, accuracy ---------- */

function renderNext() {
  const el = $("next-matches");
  if (!data.next) return unavailable(el);
  const day = (iso) => {
    const s = new Intl.DateTimeFormat(locale(), { weekday: "short", day: "numeric", month: "short" }).format(new Date(iso));
    return s[0].toUpperCase() + s.slice(1);
  };
  const cards = data.next.matches.map((m) => {
    const home = m.home === BARCA;
    const [win, lose] = home ? [m.p_home, m.p_away] : [m.p_away, m.p_home];
    const seg = (cls, p) => `<div class="seg ${cls}" style="flex-basis:${(p * 100).toFixed(2)}%"></div>`;
    return `<article class="fixture">
      <p class="when">${esc(day(m.date))} · ${esc(tr(`comp_${m.competition}`))}</p>
      <p class="opponent">${esc(short(home ? m.away : m.home))} <span>(${esc(tr(home ? "at_home" : "away_game"))})</span></p>
      <div class="outcome-bar" role="img" aria-label="${esc(`${tr("win_of", { team: "Barça" })} ${pct(win)}, ${tr("draw")} ${pct(m.p_draw)}`)}">${seg("home", win)}${seg("draw", m.p_draw)}${seg("away", lose)}</div>
      <p class="odds"><b>${pct(win)}</b> ${esc(tr("win_short"))} · ${pct(m.p_draw)} ${esc(tr("draw_short"))} · ${pct(lose)} ${esc(tr("loss_short"))}</p>
    </article>`;
  }).join("");
  const cupTies = [["copa_del_rey", "comp_copa"], ["supercopa", "comp_supercopa"]].flatMap(([key, label]) =>
    (data.cups?.[key]?.ties ?? []).filter((t) => !t.winner && [t.home, t.away].includes(BARCA)).map((t) =>
      `<p class="note">${esc(tr("next_cup", { comp: tr(label), home: short(t.home), away: short(t.away),
        p: pct(t.home === BARCA ? t.p_home : 1 - t.p_home) }))}</p>`)).join("");
  el.innerHTML = (cards ? `<div class="fixtures">${cards}</div>` : `<p class="note">${esc(tr("next_empty"))}</p>`) + cupTies;
}

function renderEvolution() {
  const el = $("evolution");
  const points = data.history?.points;
  if (!points?.length) return unavailable(el);
  const narrow = el.clientWidth < 560; // phones: draw at real size, names go in a legend under the chart
  const W = narrow ? Math.max(el.clientWidth, 300) : 720, H = narrow ? 200 : 220, padL = 40, padR = narrow ? 12 : 170, padT = 12, padB = 26;
  const t = (d) => new Date(d).getTime();
  const t0 = t(points[0].date), t1 = Math.max(t(points[points.length - 1].date), t0 + 864e5);
  const x = (d) => padL + ((t(d) - t0) / (t1 - t0)) * (W - padL - padR);
  const y = (p) => padT + (1 - p) * (H - padT - padB);
  const grid = [0, 0.25, 0.5, 0.75, 1].map((p) => `<line class="grid" x1="${padL}" x2="${W - padR}" y1="${y(p)}" y2="${y(p)}"></line>
    <text class="axis" x="${padL - 6}" y="${y(p) + 4}" text-anchor="end">${p * 100}%</text>`).join("");
  const month = new Intl.DateTimeFormat(locale(), { month: "short" });
  const ticks = [];
  for (let d = new Date(points[0].date); d.getTime() <= t1; d.setMonth(d.getMonth() + 1, 1)) {
    const tx = x(d.toISOString());
    if (d.getTime() >= t0 && tx - (ticks.at(-1)?.x ?? -1e9) > 40) ticks.push({ x: tx, html: `<text class="axis" x="${x(d.toISOString()).toFixed(1)}" y="${H - 6}" text-anchor="middle">${esc(month.format(d))}</text>` });
  }
  const labels = [];
  const lines = SERIES.map(([key, label, color]) => {
    const pts = points.filter((p) => p[key] != null);
    if (!pts.length) return "";
    const last = pts[pts.length - 1];
    labels.push({ y: y(last[key]), text: `${tr(label)} ${pct(last[key])}`, color });
    const dots = pts.map((p) => `<circle class="dot" cx="${x(p.date).toFixed(1)}" cy="${y(p[key]).toFixed(1)}" r="${pts.length === 1 ? 4 : 3}" fill="${color}" tabindex="0"
      data-tip="${esc(`${tr(label)}, ${date(p.date)}: ${pct(p[key])}`)}"></circle>`).join("");
    const path = pts.map((p, i) => `${i ? "L" : "M"}${x(p.date).toFixed(1)},${y(p[key]).toFixed(1)}`).join("");
    return `<path class="line" d="${path}" stroke="${color}"></path>${dots}`;
  }).join("");
  labels.sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i++) labels[i].y = Math.max(labels[i].y, labels[i - 1].y + 15); // keep end labels apart
  const ends = labels.map((l) => `<text class="end-label" x="${W - padR + 8}" y="${(l.y + 4).toFixed(1)}" fill="${l.color}">${esc(l.text)}</text>`).join("");
  const legend = narrow ? `<ul class="legend">${labels.map((l) => `<li><i style="background:${l.color}"></i>${esc(l.text)}</li>`).join("")}</ul>` : "";
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(tr("evo_title"))}">${grid}${ticks.map((k) => k.html).join("")}${lines}${narrow ? "" : ends}</svg>${legend}`;
}

function renderBacktest() {
  const el = $("backtest");
  const bt = data.backtest;
  if (!bt) return unavailable(el);
  document.querySelector('[data-i18n="bt_lead"]').textContent = tr("bt_lead", { from: date(bt.from) });
  const S = 300, pad = 46;
  const sc = (p) => pad + p * (S - 2 * pad);
  const yy = (p) => S - sc(p);
  const bins = bt.calibration.filter((b) => b.n >= 30);
  const grid = [0, 0.25, 0.5, 0.75, 1].map((p) => `
    <line class="grid" x1="${pad}" x2="${S - pad}" y1="${yy(p)}" y2="${yy(p)}"></line>
    <text class="axis" x="${pad - 6}" y="${yy(p) + 4}" text-anchor="end">${p * 100}%</text>
    <text class="axis" x="${sc(p)}" y="${S - pad + 16}" text-anchor="middle">${p * 100}%</text>`).join("");
  const dots = bins.map((b) => `<circle class="dot calib" cx="${sc(b.p).toFixed(1)}" cy="${yy(b.freq).toFixed(1)}" r="6" tabindex="0"
    data-tip="${esc(tr("bt_point", { p: pct(b.p), f: pct(b.freq), n: num(b.n) }))}"></circle>`).join("");
  el.innerHTML = `
    <div class="bt-stats">
      <div><div class="big">${num(bt.n)}</div><p>${esc(tr("bt_games"))}</p></div>
      <div><div class="big">${pct(bt.accuracy)}</div><p>${esc(tr("bt_accuracy"))}</p></div>
      <div><div class="big">${num(bt.log_loss, 3)}</div><p>${esc(tr("bt_logloss", { base: num(bt.baseline_log_loss, 3) }))}</p></div>
    </div>
    <h3>${esc(tr("bt_calib_title"))}</h3>
    <p class="note">${esc(tr("bt_calib_caption"))}</p>
    <div id="calibration" class="chart calib-chart">
      <svg viewBox="0 0 ${S} ${S}" role="img" aria-label="${esc(tr("bt_calib_title"))}">${grid}
        <line class="diag" x1="${sc(0)}" y1="${yy(0)}" x2="${sc(1)}" y2="${yy(1)}"></line>${dots}
        <text class="axis-title" x="${S / 2}" y="${S - 2}" text-anchor="middle">${esc(tr("bt_axis_x"))}</text>
        <text class="axis-title" x="12" y="${S / 2}" text-anchor="middle" transform="rotate(-90 12 ${S / 2})">${esc(tr("bt_axis_y"))}</text>
      </svg>
    </div>`;
}

function selectTab(tab) {
  document.querySelectorAll('#comp-tabs [role="tab"]').forEach((b) => {
    const on = b === tab;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
    $(b.getAttribute("aria-controls")).hidden = !on;
  });
}

/* ---------- Wiring ---------- */

function renderAll() {
  renderStatic();
  if (data.params) fillPickers();
  renderPrediction();
  renderTitles();
  renderHistogram();
  renderLeague();
  renderScorers();
  renderChampions();
  renderCup("copa_del_rey");
  renderCup("supercopa");
  renderNext();
  renderEvolution();
  renderBacktest();
}

function showTip(target, x, y) {
  const tip = $("tooltip");
  tip.textContent = target.dataset.tip;
  tip.hidden = false;
  tip.style.left = `${x + 12}px`;
  tip.style.top = `${y - 36}px`;
}

function wire() {
  for (const id of ["team-b", "venue"]) $(id).addEventListener("change", renderPrediction);
  $("lang-toggle").addEventListener("click", () => {
    lang = lang === "pt" ? "en" : "pt";
    try { localStorage.setItem("lang", lang); } catch { /* private mode: choice lasts for this visit */ }
    renderAll();
  });
  const tabs = [...document.querySelectorAll('#comp-tabs [role="tab"]')];
  $("comp-tabs").addEventListener("click", (e) => { if (tabs.includes(e.target)) selectTab(e.target); });
  $("comp-tabs").addEventListener("keydown", (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = tabs[(tabs.indexOf(document.activeElement) + step + tabs.length) % tabs.length];
    selectTab(next);
    next.focus();
  });
  // charts are re-rendered (language switch), so listen on the page and look for a chart parent
  const inChart = (e) => e.target.closest?.(TIP_CHARTS.map((id) => `#${id}`).join(","));
  document.addEventListener("mousemove", (e) => {
    if (inChart(e) && e.target.dataset?.tip) showTip(e.target, e.clientX, e.clientY);
    else $("tooltip").hidden = true;
  });
  document.addEventListener("focusin", (e) => {
    if (!inChart(e) || !e.target.dataset?.tip) return;
    const r = e.target.getBoundingClientRect();
    showTip(e.target, r.left, r.top);
  });
  document.addEventListener("focusout", () => { $("tooltip").hidden = true; });
}

wire();
renderStatic();
await load();
renderAll();
startMotion();
