/* What the looks of the map share (SPEC.md 5.8, part 7): the map's data, the camera (drag, scroll, pinch,
   smooth flights), the sheet of the part you opened, where you are (kept in the address, so Back works
   without a reload), the depth slider, and the switch between looks, in place.

   A look registers itself with MapLooks.look(name, factory). The factory makes a fresh look each time it
   is chosen: {init(api), show(state, animate), home(), hint}. The page holds one stage:
     <section class="mp-stage look-NAME" data-look="NAME" data-route="query|hash" data-key="...">
   with the map's data as JSON (script.mp-data), the view, the bar, the sheet, the dock, and one
   <template data-part="ID"> per part: the card the sheet shows, written by the server. */
"use strict";
window.MapLooks = (function () {
  const factories = {};
  function look(name, make) { factories[name] = make; }

  let stage = null, D = null, P = {}, SHOT = false, REDUCED = false, route = "hash";
  let state = {at: "", part: ""}, cur = null, curName = "", api = null, styleEl = null;
  let MAXD = 1, depth = 2;
  function q(sel) { return stage.querySelector(sel); }

  // ---------- the map
  function kids(id) { return id ? P[id].children : D.top; }
  function path(id) { const out = []; while (id) { out.unshift(id); id = P[id].parent; } return out; }
  function inside(id, anc) {              // id is anc, or inside it
    if (!anc) return true;
    while (id) { if (id === anc) return true; id = P[id].parent; }
    return false;
  }
  function shown(at) {                    // the parts you see from inside `at`: the top ones, and every level down to at's
    const s = new Set(D.top);
    path(at).forEach(function (a) { P[a].children.forEach(function (c) { s.add(c); }); });
    return s;
  }
  function lift(id, S) { while (id && !S.has(id)) id = P[id].parent; return id; }
  function links(S) {                     // connections between the parts in S, a part standing for the parts inside it
    const out = new Map();
    D.connections.forEach(function (c) {
      const a = lift(c.a, S), b = lift(c.b, S);
      if (!a || !b || a === b || inside(a, b) || inside(b, a)) return;
      const k = a + ">" + b;
      if (!out.has(k)) out.set(k, {a: a, b: b, items: []});
      out.get(k).items.push(c);
    });
    return Array.from(out.values());
  }
  function frac(p) {                      // how far it is, for its moon; null when nothing builds it and it isn't there yet
    if (!p) return D.whole.total ? D.whole.done / D.whole.total : 0;
    return p.total ? p.done / p.total : (p.code.length ? 1 : null);
  }
  function count(p) {
    if (!p) return D.whole.done + " of " + D.whole.total;
    return p.total ? p.done + " of " + p.total : "";
  }
  function size(id) { let n = 1; P[id].children.forEach(function (c) { n += size(c); }); return n; }

  // ---------- how deep a block opens (the slider): at 1 you see the blocks, at 2 the blocks inside each
  // block by name, at 3 those open too. Going into a block always opens it, one level more each time.
  function stored(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function onPath(id) { return !!id && inside(state.at, id); }   // you are in it, or in a part inside it
  function rel(id) {                      // how many levels a part sits below the block you are in
    let n = 0;
    while (id && !onPath(id)) { n++; id = P[id].parent; }
    return n;
  }
  function opens(id) { return P[id].children.length > 0 && rel(id) < depth; }
  function visible(id) { const p = P[id]; return !p.parent || opens(p.parent); }
  function setDepth(d) {
    d = Math.min(MAXD, Math.max(1, d));
    if (d === depth) return;
    depth = d;
    try { localStorage.setItem("map-depth", String(d)); } catch (e) { /* a private window */ }
    const s = q(".depth input");
    if (s) { s.value = d; q(".depth output").textContent = d; }
    cur.show(state, true);
  }
  function slider() {                     // the slider sits in the bar, beside the zoom
    if (MAXD < 2 || q(".depth")) return;
    const box = document.createElement("div");
    box.className = "depth";
    box.innerHTML = '<label for="mp-depth" title="How many levels each block opens">Depth</label>' +
      '<input type="range" id="mp-depth" min="1" max="' + MAXD + '" step="1" value="' + depth + '">' +
      '<output for="mp-depth">' + depth + "</output>";
    q(".bar").insertBefore(box, q(".zoom"));
    box.querySelector("input").addEventListener("input", function (e) { setDepth(parseInt(e.target.value, 10)); });
  }

  // ---------- drawing
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (ch) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[ch]; });
  }
  function moon(f, r, cls) {             // drawings.moon: the lit part grows from a sliver to full
    const c = r + 1.5, w = 2 * c;
    let lit = "";
    if (f !== null && f >= 1) lit = '<circle cx="' + c + '" cy="' + c + '" r="' + r + '" class="lit"/>';
    else if (f > 0) {
      const rx = (r * Math.abs(1 - 2 * f)).toFixed(2), s = f > .5 ? 1 : 0;
      lit = '<path class="lit" d="M' + c + " " + (c - r) + "A" + r + " " + r + " 0 0 1 " + c + " " + (c + r) +
            "A" + rx + " " + r + " 0 0 " + s + " " + c + " " + (c - r) + 'z"/>';
    }
    return '<svg class="moon' + (f === null ? " none" : "") + (cls ? " " + cls : "") + '" viewBox="0 0 ' + w + " " + w +
           '" width="' + w + '" height="' + w + '" aria-hidden="true"><circle cx="' + c + '" cy="' + c + '" r="' + r +
           '" class="disc"/>' + lit + "</svg>";
  }
  function clip(rect, from, to) {        // where the line from `from` to `to` leaves rect (its centre is `from`)
    const dx = to.x - from.x, dy = to.y - from.y;
    const sx = dx ? (rect.w / 2) / Math.abs(dx) : Infinity, sy = dy ? (rect.h / 2) / Math.abs(dy) : Infinity;
    const s = Math.min(sx, sy, 1);
    return {x: from.x + dx * s, y: from.y + dy * s};
  }
  // A look's CSS applies only inside its stage: every selector is put under .look-NAME (a :root.day one
  // keeps :root.day in front), so nothing a look draws can change the page around the map.
  function scope(css, pre) {
    css = css.replace(/\/\*[\s\S]*?\*\//g, "");
    let out = "", i = 0;
    while (i < css.length) {
      const open = css.indexOf("{", i);
      if (open < 0) break;
      const head = css.slice(i, open).trim();
      let level = 1, j = open + 1;
      while (j < css.length && level) { if (css[j] === "{") level++; else if (css[j] === "}") level--; j++; }
      const body = css.slice(open + 1, j - 1);
      if (/^@(media|supports)/.test(head)) out += head + "{" + scope(body, pre) + "}\n";
      else if (head.charAt(0) === "@") out += head + "{" + body + "}\n";
      else out += head.split(",").map(function (s) { return under(s.trim(), pre); }).join(",") + "{" + body + "}\n";
      i = j;
    }
    return out;
  }
  function under(sel, pre) {
    if (sel.indexOf(pre) >= 0) return sel;
    if (sel.indexOf(":root") === 0) {
      const sp = sel.indexOf(" ");
      return sp < 0 ? sel + " " + pre : sel.slice(0, sp) + " " + pre + sel.slice(sp);
    }
    return pre + " " + sel;
  }

  // ---------- the camera: screen = world * k + (x, y)
  function Camera(view, world, opts) {
    opts = opts || {};
    const cam = {x: 0, y: 0, k: 1, min: opts.min || .25, max: opts.max || 2.2, moved: false, onchange: null};
    let anim = 0;
    cam.apply = function () {
      world.style.transform = "translate(" + cam.x + "px," + cam.y + "px) scale(" + cam.k + ")";
      if (cam.onchange) cam.onchange(cam);
    };
    cam.set = function (x, y, k) { cam.x = x; cam.y = y; cam.k = k; cam.apply(); };
    cam.area = function () {
      const r = view.getBoundingClientRect(), open = stage.classList.contains("has-sheet");
      const side = open && r.width > 760 ? 396 : 0;
      const low = open && r.width <= 760 ? r.height * .58 : 0;
      return {x: 0, y: 56, w: r.width - side, h: r.height - 56 - 56 - low};
    };
    cam.fit = function (b, pad, maxK) {   // the camera that shows box b whole, inside the free area
      const a = cam.area();
      pad = pad === undefined ? 30 : pad;
      const k = Math.max(cam.min, Math.min((a.w - 2 * pad) / b.w, (a.h - 2 * pad) / b.h, maxK || cam.max));
      return {k: k, x: a.x + (a.w - b.w * k) / 2 - b.x * k, y: a.y + (a.h - b.h * k) / 2 - b.y * k};
    };
    cam.fly = function (t, ms) {          // glide to camera t, zooming on a log scale so it feels even
      cancelAnimationFrame(anim);
      ms = ms === undefined ? 720 : ms;
      if (REDUCED || !ms) { cam.set(t.x, t.y, t.k); return; }
      const a = cam.area(), cx = a.x + a.w / 2, cy = a.y + a.h / 2;
      const w0 = {x: (cx - cam.x) / cam.k, y: (cy - cam.y) / cam.k, k: cam.k};
      const w1 = {x: (cx - t.x) / t.k, y: (cy - t.y) / t.k, k: t.k};
      const start = performance.now();
      function step() {
        const u = Math.max(0, Math.min(1, (performance.now() - start) / ms));
        const e = u < .5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
        const k = w0.k * Math.pow(w1.k / w0.k, e);
        cam.set(cx - (w0.x + (w1.x - w0.x) * e) * k, cy - (w0.y + (w1.y - w0.y) * e) * k, k);
        if (u < 1) anim = requestAnimationFrame(step);
      }
      anim = requestAnimationFrame(step);
    };
    cam.zoomAt = function (sx, sy, f, ms) {
      const k = Math.max(cam.min, Math.min(cam.max, cam.k * f));
      const t = {k: k, x: sx - (sx - cam.x) * (k / cam.k), y: sy - (sy - cam.y) * (k / cam.k)};
      if (ms) cam.fly(t, ms); else cam.set(t.x, t.y, t.k);
    };
    cam.toWorld = function (sx, sy) {
      const r = view.getBoundingClientRect();
      return {x: (sx - r.left - cam.x) / cam.k, y: (sy - r.top - cam.y) / cam.k};
    };

    // drag to move, two fingers to zoom; a drag is never also a click
    const pts = new Map();
    let last = null, start = null, pinch = 0;
    view.addEventListener("pointerdown", function (e) {
      if (e.button !== 0 || e.target.closest("[data-nopan]")) return;
      pts.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (pts.size === 1) { last = start = {x: e.clientX, y: e.clientY}; cam.moved = false; }
      if (pts.size === 2) { const v = Array.from(pts.values()); pinch = Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y); }
      cancelAnimationFrame(anim);
    });
    view.addEventListener("pointermove", function (e) {
      if (!pts.has(e.pointerId)) return;
      pts.set(e.pointerId, {x: e.clientX, y: e.clientY});
      if (pts.size === 2) {
        const v = Array.from(pts.values()), d = Math.hypot(v[0].x - v[1].x, v[0].y - v[1].y);
        const r = view.getBoundingClientRect();
        if (pinch) cam.zoomAt((v[0].x + v[1].x) / 2 - r.left, (v[0].y + v[1].y) / 2 - r.top, d / pinch);
        pinch = d; cam.moved = true; return;
      }
      if (!cam.moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 5) return;
      if (!cam.moved) { cam.moved = true; view.setPointerCapture(e.pointerId); view.classList.add("panning"); hint(); }
      cam.set(cam.x + e.clientX - last.x, cam.y + e.clientY - last.y, cam.k);
      last = {x: e.clientX, y: e.clientY};
    });
    function up(e) {
      pts.delete(e.pointerId);
      if (pts.size < 2) pinch = 0;
      if (!pts.size) view.classList.remove("panning");
    }
    view.addEventListener("pointerup", up);
    view.addEventListener("pointercancel", up);
    view.addEventListener("click", function (e) {
      if (cam.moved) { e.stopPropagation(); e.preventDefault(); cam.moved = false; }
    }, true);
    view.addEventListener("wheel", function (e) {
      e.preventDefault();
      cancelAnimationFrame(anim);
      const r = view.getBoundingClientRect();
      cam.zoomAt(e.clientX - r.left, e.clientY - r.top, Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016)));
      hint();
    }, {passive: false});
    return cam;
  }

  // ---------- the sheet of the part you opened: its card, as the server wrote it
  function sheet(id) {
    const panel = q(".panel");
    if (!id) {
      panel.classList.remove("open"); stage.classList.remove("has-sheet");
      return;
    }
    const t = q('template[data-part="' + CSS.escape(id) + '"]');
    panel.replaceChildren(t ? t.content.cloneNode(true) : document.createTextNode(""));
    panel.style.setProperty("--h", P[id].hue);
    panel.scrollTop = 0;
    panel.classList.add("open"); stage.classList.add("has-sheet");
  }

  // ---------- where you are: ?in=<part>&part=<part> in the app (#in=... in the design pages), so Back,
  // Forward and a reload all keep your place
  function params() { return new URLSearchParams(route === "query" ? location.search : location.hash.slice(1)); }
  function read() {
    const h = params(), ok = function (v) { return v && P[v] ? v : ""; };
    let at = ok(h.get("in"));
    if (at && !P[at].children.length) at = P[at].parent || "";      // you can only be inside a part with parts
    return {at: at, part: ok(h.get("part"))};
  }
  function write(s) {
    const h = params();
    ["in", "part", "done", "err", "edit", "shot"].forEach(function (k) { h.delete(k); });
    if (s.at) h.set("in", s.at);
    if (s.part) h.set("part", s.part);
    if (route === "query") return location.pathname + "?" + h.toString();
    if (document.documentElement.classList.contains("day")) h.set("theme", "day"); else h.delete("theme");
    return "#" + h.toString();
  }
  function go(s, replace) {
    s = {at: s.at || "", part: s.part || ""};
    if (s.at === state.at && s.part === state.part) return;
    history[replace ? "replaceState" : "pushState"](null, "", write(s));
    show(s, true);
  }
  function show(s, animate) {
    state = s;
    where(s.at);
    sheet(s.part);
    level(s);
    cur.show(s, animate);
  }
  function where(at) {
    const ids = [""].concat(path(at));
    q(".where").innerHTML = ids.map(function (id, n) {
      return (n ? "<i>/</i>" : "") + '<a data-go="' + id + '" class="' + (id === at ? "here" : "") + '">' +
             esc(id ? P[id].name : D.title) + "</a>";
    }).join("");
  }
  function level(s) {                     // forms on the page about the level you're at follow you there
    document.querySelectorAll("[data-mp-level]").forEach(function (box) {
      box.querySelectorAll('input[name="at"],input[name="inside"]').forEach(function (i) { i.value = s.at; });
      box.querySelectorAll('input[name="part"]').forEach(function (i) { i.value = s.part; });
      box.querySelectorAll("[data-mp-level-name]").forEach(function (n) { n.textContent = s.at ? " inside " + P[s.at].name : ""; });
      box.querySelectorAll("a[data-mp-edit]").forEach(function (a) { a.href = write({at: s.at, part: ""}) + "&edit=text"; });
    });
  }

  // ---------- the looks, switched in place
  function use(name) {
    if (!factories[name]) name = Object.keys(factories)[0];
    if (styleEl) { styleEl.remove(); styleEl = null; }
    if (curName) stage.classList.remove("look-" + curName);
    const old = q(".view"), view = document.createElement("div"), world = document.createElement("div");
    view.className = "view"; view.tabIndex = -1;
    world.className = "world";
    view.appendChild(world);
    old.replaceWith(view);                  // a fresh view: nothing the last look hung on it stays
    curName = name;
    stage.classList.add("look-" + name);
    stage.setAttribute("data-look", name);
    stage.querySelectorAll("[data-look-pick]").forEach(function (b) {
      const on = b.getAttribute("data-look-pick") === name;
      b.classList.toggle("on", on); b.setAttribute("aria-pressed", on ? "true" : "false");
    });
    cur = factories[name]();
    api = Object.assign({}, base, {view: view, world: world, camera: null});
    cur.init(api);
    q(".hint").textContent = cur.hint || "Drag to move around, scroll to zoom, click a part to open it. Esc goes back.";
    cur.show(state, false);
  }
  function pick(name) {                   // a look picked on the dock; the app remembers it in the background
    if (name === curName) return;
    use(name);
    const form = q("form.dock");
    if (form && window.fetch) {
      const data = new URLSearchParams(new FormData(form));
      data.set("value", name);
      fetch(form.action, {method: "POST", body: data, redirect: "manual"}).catch(function () {});
    }
  }

  // ---------- small things
  let hinted = false;
  function hint() { if (!hinted) { hinted = true; q(".hint").classList.add("gone"); } }
  let toastTimer = 0;
  function toast(text) {
    const t = q(".toast");
    t.textContent = text; t.classList.add("on");
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove("on"); }, 2200);
  }
  function theme(day) {                   // the design pages' own day/night button; the app sets its theme itself
    document.documentElement.classList.toggle("day", day);
    const b = q("[data-theme-toggle]");
    if (b) b.textContent = day ? "Night" : "Day";
  }
  function big(on) {                      // the map fills the window, and back
    stage.classList.toggle("big", on);
    document.documentElement.classList.toggle("mp-big", on);
    const b = q('[data-zoom="big"]');
    if (b) { b.setAttribute("aria-pressed", on ? "true" : "false"); b.title = on ? "Back into the page" : "Fill the window"; }
    requestAnimationFrame(function () { cur.show(state, false); });
  }
  function zoomBy(f) {
    const cam = api.camera;
    if (!cam) return;
    const a = cam.area();
    cam.zoomAt(a.x + a.w / 2, a.y + a.h / 2, f, 260);
    hint();
  }
  function typing(t) { return !!(t && t.closest && t.closest("input,textarea,select,[contenteditable]")); }

  const base = {kids: kids, path: path, inside: inside, shown: shown, links: links, frac: frac, count: count, size: size,
                esc: esc, moon: moon, clip: clip, Camera: Camera, go: go, hint: hint, toast: toast,
                state: function () { return state; }, depth: function () { return depth; }, rel: rel, opens: opens,
                visible: visible,
                style: function (css) {
                  styleEl = document.createElement("style");
                  styleEl.setAttribute("data-map-look", curName);
                  styleEl.textContent = scope(css, ".look-" + curName);
                  document.head.appendChild(styleEl);
                }};

  function start(el) {
    stage = el;
    D = JSON.parse(q("script.mp-data").textContent);
    P = {};
    D.parts.forEach(function (p) { P[p.id] = p; });
    route = stage.getAttribute("data-route") || "hash";
    // No motion when the system asks for less, and none in the pictures taken for the design (shot=1).
    SHOT = params().has("shot");
    REDUCED = SHOT || matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (SHOT) document.documentElement.classList.add("still");
    MAXD = 1 + D.parts.reduce(function (m, p) { return Math.max(m, p.depth); }, 0);
    depth = Math.min(MAXD, Math.max(1, parseInt(params().get("depth"), 10) || parseInt(stored("map-depth"), 10) || 2));
    Object.assign(base, {D: D, P: P, REDUCED: REDUCED, key: stage.getAttribute("data-key") || ""});
    if (route === "hash") theme(params().get("theme") === "day");
    slider();
    state = read();
    where(state.at); sheet(state.part); level(state);
    use(stage.getAttribute("data-look") || "rooms");
    if (route === "query" && !SHOT && window.scrollY === 0) {   // the map is what you came to this tab for
      const top = document.querySelector("nav.seg2") || stage;
      const y = top.getBoundingClientRect().top + window.scrollY - 12;
      if (y > 0) window.scrollTo(0, y);
    }

    window.addEventListener("popstate", function () { show(read(), true); });
    window.addEventListener("hashchange", function () {
      if (route !== "hash") return;
      const s = read();
      if (s.at !== state.at || s.part !== state.part) show(s, true);
    });
    stage.addEventListener("click", function (e) {
      const g = e.target.closest("[data-go]");
      if (g) { e.preventDefault(); go({at: g.getAttribute("data-go"), part: g.getAttribute("data-part") || ""}); return; }
      if (e.target.closest("[data-close]")) { go({at: state.at, part: ""}); return; }
      const lk = e.target.closest("[data-look-pick]");
      if (lk) { e.preventDefault(); pick(lk.getAttribute("data-look-pick")); return; }
      const z = e.target.closest("[data-zoom]");
      if (z) {
        const how = z.getAttribute("data-zoom");
        if (how === "home") cur.home(); else if (how === "big") big(!stage.classList.contains("big"));
        else zoomBy(how === "in" ? 1.35 : 1 / 1.35);
        return;
      }
      if (e.target.closest("[data-theme-toggle]")) {
        theme(!document.documentElement.classList.contains("day"));
        history.replaceState(null, "", write(state));
        return;
      }
      const m = e.target.closest("[data-mock]");
      if (m) toast("In the app, " + m.getAttribute("data-mock").toLowerCase() + " opens its form here.");
    });
    document.addEventListener("keydown", function (e) {
      if (typing(e.target)) return;
      if (e.key === "Escape") {
        if (state.part) go({at: state.at, part: ""});
        else if (state.at) go({at: P[state.at].parent, part: ""});
        else if (stage.classList.contains("big")) big(false);
      } else if (e.key === "+" || e.key === "=") zoomBy(1.3);
      else if (e.key === "-") zoomBy(1 / 1.3);
    });
    let t = 0;
    window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(function () { cur.show(state, false); }, 120); });
  }
  function boot() {                       // the last line of the script: every look has registered by now
    const go = function () { const s = document.querySelector(".mp-stage"); if (s) start(s); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
  }
  return {look: look, boot: boot};
})();
