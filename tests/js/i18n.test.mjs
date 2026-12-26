import { test } from "node:test";
import assert from "node:assert/strict";
import { STRINGS, detectLang, t } from "../../site/js/i18n.js";

test("pt and en have the same keys and no empty text", () => {
  assert.deepEqual(Object.keys(STRINGS.pt).sort(), Object.keys(STRINGS.en).sort());
  for (const lang of ["pt", "en"]) {
    for (const [key, value] of Object.entries(STRINGS[lang])) assert.ok(value.trim(), `${lang}.${key} is empty`);
  }
});

test("language detection prefers the stored choice", () => {
  assert.equal(detectLang(null, "pt-BR"), "pt");
  assert.equal(detectLang(null, "en-US"), "en");
  assert.equal(detectLang("en", "pt-BR"), "en");
  assert.equal(detectLang("xx", "fr-FR"), "en");
});

test("t substitutes variables", () => {
  assert.ok(t("pt", "sims_note", { n: "10.000" }).includes("10.000"));
  assert.ok(t("en", "sims_note", { n: "10,000" }).includes("10,000"));
});
