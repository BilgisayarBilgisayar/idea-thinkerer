// Home's looks (runner/homelooks.py): draws the look you picked from Home's data, keeps it up to date as the
// app's live script renews Home's cards, and switches looks in place from the dock. The cards themselves
// show only when the script can't run, or a look fails to draw.
import type { HomeData, Look } from "./common.js";
import { tonight } from "./tonight.js";
import { loop } from "./loop.js";

const LOOKS: Record<string, Look> = { loop, tonight };
const DEFAULT = "loop";

// A look by its name; anything else (an old pick, "cards" or "letter") is the default.
function pick(name: string | null): string {
  return name && Object.prototype.hasOwnProperty.call(LOOKS, name) ? name : DEFAULT;
}

function boot(): void {
  const root = document.querySelector<HTMLElement>(".hl");
  const view = root?.querySelector<HTMLElement>(".hl-view");
  const live = root?.querySelector<HTMLElement>("[data-live=home]");
  const compose = root?.querySelector<HTMLElement>(".hl-compose");
  if (!root || !view || !live || !compose) return;
  const home = compose.parentElement!;            // where the new idea box sits in the cards
  let look = pick(root.getAttribute("data-look"));
  let pending = false;
  let width = 0;

  function data(): HomeData | null {
    const s = live!.querySelector("script.hl-data");
    try {
      return s ? (JSON.parse(s.textContent || "") as HomeData) : null;
    } catch {
      return null;
    }
  }

  // Someone typing in the new idea box (or using a form the look drew): moving the box would lose their
  // place, so the look is redrawn when they leave it.
  function busy(): boolean {
    const a = document.activeElement;
    return !!a && a !== document.body && (compose!.contains(a) || view!.contains(a)) && /^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(a.tagName);
  }

  function draw(): void {
    if (busy()) { pending = true; return; }
    pending = false;
    width = view!.clientWidth;
    const which = LOOKS[look];
    root!.classList.remove("hl-failed");
    const d = data();
    try {
      if (!d) throw new Error("Home's data is missing");
      compose!.remove();
      view!.replaceChildren();
      which.render(d, view!, compose!);
      if (!compose!.isConnected) view!.appendChild(compose!);
    } catch (e) {                                   // never an empty Home: the cards stand in
      console.error(e);
      root!.classList.add("hl-failed");
      if (compose!.parentElement !== home) home.appendChild(compose!);
    }
  }

  function use(name: string): void {
    look = pick(name);
    root!.setAttribute("data-look", look);
    root!.querySelectorAll<HTMLButtonElement>("[data-home-look]").forEach((b) => {
      const on = b.getAttribute("data-home-look") === look;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    draw();
  }

  root.addEventListener("click", (e) => {
    const b = (e.target as Element).closest<HTMLButtonElement>("[data-home-look]");
    if (!b || !b.form) return;
    e.preventDefault();
    const name = pick(b.getAttribute("data-home-look"));
    if (name === look) return;
    use(name);
    const body = new URLSearchParams(new FormData(b.form) as unknown as Record<string, string>);
    body.set("value", name);                         // the app remembers the pick, as the map's
    fetch(b.form.action, { method: "POST", body, redirect: "manual" }).catch(() => undefined);
  });

  new MutationObserver(() => draw()).observe(live, { childList: true });
  root.addEventListener("focusout", () => {
    setTimeout(() => { if (pending) draw(); }, 0);
  });
  let timer = 0;
  window.addEventListener("resize", () => {
    clearTimeout(timer);
    timer = window.setTimeout(() => { if (Math.abs(view!.clientWidth - width) > 40) draw(); }, 200);
  });
  root.classList.add("hl-js");
  draw();
}

boot();
