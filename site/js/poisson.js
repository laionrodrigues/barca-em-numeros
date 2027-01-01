// Browser copy of src/barca/poisson.py. tests/js/poisson.test.mjs keeps both in sync.

export function expectedGoals(params, home, away, neutral = false) {
  const h = params.teams[home] ?? params.default_team;
  const a = params.teams[away] ?? params.default_team;
  const adv = neutral ? 0 : params.home_adv;
  return [
    Math.exp(params.mu + adv + h.attack - a.defence),
    Math.exp(params.mu + a.attack - h.defence),
  ];
}

function pmf(lambda, maxGoals) {
  const p = [Math.exp(-lambda)];
  for (let k = 1; k <= maxGoals; k++) p.push((p[k - 1] * lambda) / k);
  return p;
}

// m[h][a] = P(home scores h, away scores a), truncated at maxGoals and renormalised.
export function scoreMatrix(lamHome, lamAway, maxGoals = 10) {
  const ph = pmf(lamHome, maxGoals);
  const pa = pmf(lamAway, maxGoals);
  const m = ph.map((x) => pa.map((y) => x * y));
  const total = m.flat().reduce((s, p) => s + p, 0);
  return m.map((row) => row.map((p) => p / total));
}

// [home win, draw, away win]
export function outcomeProbs(lamHome, lamAway) {
  const m = scoreMatrix(lamHome, lamAway);
  let home = 0, draw = 0, away = 0;
  m.forEach((row, h) => row.forEach((p, a) => {
    if (h > a) home += p;
    else if (h === a) draw += p;
    else away += p;
  }));
  return [home, draw, away];
}

// The k most likely scorelines as [home goals, away goals, probability].
export function topScores(lamHome, lamAway, k = 5) {
  const cells = [];
  scoreMatrix(lamHome, lamAway).forEach((row, h) => row.forEach((p, a) => cells.push([h, a, p])));
  cells.sort((x, y) => y[2] - x[2] || x[0] - y[0] || x[1] - y[1]);
  return cells.slice(0, k);
}
