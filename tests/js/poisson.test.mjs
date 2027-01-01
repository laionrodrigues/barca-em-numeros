import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { expectedGoals, outcomeProbs, scoreMatrix, topScores } from "../../site/js/poisson.js";

const data = JSON.parse(readFileSync(new URL("../cases/match_cases.json", import.meta.url), "utf8"));
const close = (a, b) => assert.ok(Math.abs(a - b) <= 1e-12, `${a} vs ${b}`);

test("matches the Python model on every shared case", () => {
  for (const c of data.cases) {
    const [lh, la] = expectedGoals(data.params, c.home, c.away, c.neutral);
    outcomeProbs(lh, la).forEach((p, i) => close(p, c.outcome[i]));
    const top = topScores(lh, la);
    assert.equal(top.length, c.top.length);
    top.forEach((row, i) => row.forEach((v, j) => close(v, c.top[i][j])));
  }
});

test("score matrix is normalised", () => {
  close(scoreMatrix(1.4, 1.1).flat().reduce((s, p) => s + p, 0), 1);
});
