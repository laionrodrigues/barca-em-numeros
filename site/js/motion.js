// Entrance motion: each block animates once, the first time it scrolls into view.
// Removing this file and its import leaves the page fully static.

const STAGES = ["titles", "points-hist", "league", "champions", "copa_del_rey", "supercopa", "scorers"];

function countUp(el, ms) {
  const final = el.textContent;
  const target = Math.round(Number(el.dataset.p) * 100);
  const start = performance.now();
  const tick = (now) => {
    const t = Math.min((now - start) / ms, 1);
    const eased = 1 - (1 - t) ** 3;
    el.textContent = t < 1 ? `${Math.round(target * eased)}%` : final;
    if (t < 1) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
}

function enter(el) {
  if (el.id === "titles") {
    el.querySelectorAll(".pct[data-p]").forEach((p, i) => setTimeout(() => countUp(p, 900), i * 90));
  }
  if (el.id === "points-hist") {
    el.querySelectorAll(".bar").forEach((bar, i) => bar.style.setProperty("--i", i));
  }
  requestAnimationFrame(() => el.classList.add("in"));
}

export function startMotion() {
  if (!("IntersectionObserver" in window) || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  document.documentElement.classList.add("motion");
  const seen = new IntersectionObserver((entries) => {
    for (const e of entries) {
      if (!e.isIntersecting) continue;
      seen.unobserve(e.target);
      enter(e.target);
    }
  }, { threshold: 0.2 });
  for (const id of STAGES) {
    const el = document.getElementById(id);
    if (el) { el.dataset.motion = ""; seen.observe(el); }
  }
}
