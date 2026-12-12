/* What the three looks share: the map's data, the camera (drag, scroll, pinch, smooth flights), the
   sheet of the part you opened, and where you are, kept in the address so Back works without a reload.
   Each look sets window.LOOK = {init(api), show(state, animate), home()}. */
"use strict";
window.MapLooks = (function () {
  const D = window.MAP_DATA;
  const P = {};
  D.parts.forEach(function (p) { P[p.id] = p; });
  // No motion when the system asks for less, and none in the pictures the generator takes (#shot=1).
  const SHOT = new URLSearchParams(location.hash.slice(1)).has("shot");
  const REDUCED = SHOT || matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (SHOT) document.documentElement.classList.add("still");
  const $ = function (id) { return document.getElementById(id); };
  let state = {at: "", part: ""};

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
  const MAXD = 1 + D.parts.reduce(function (m, p) { return Math.max(m, p.depth); }, 0);
  let depth = Math.min(MAXD, Math.max(1, parseInt(new URLSearchParams(location.hash.slice(1)).get("depth"), 10) ||
                                         parseInt(stored("map-depth"), 10) || 2));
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
    const s = $("depth");
    if (s) { s.value = d; s.nextElementSibling.textContent = d; }
    window.LOOK.show(state, true);
  }
  function slider() {                     // the slider sits in the bar, beside the zoom
    if (MAXD < 2) return;
    const box = document.createElement("div");
    box.className = "depth";
    box.innerHTML = '<label for="depth" title="How many levels each block opens">Depth</label>' +
      '<input type="range" id="depth" min="1" max="' + MAXD + '" step="1" value="' + depth + '">' +
      '<output for="depth">' + depth + "</output>";
    document.querySelector(".bar").insertBefore(box, document.querySelector(".zoom"));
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
      const r = view.getBoundingClientRect();
      const side = document.body.classList.contains("sheet") && r.width > 760 ? 396 : 0;
      const low = document.body.classList.contains("sheet") && r.width <= 760 ? r.height * .58 : 0;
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

  // ---------- the sheet of the part you opened
  function sheet(id) {
    const panel = $("panel");
    if (!id) {
      panel.classList.remove("open"); document.body.classList.remove("sheet");
      return;
    }
    const p = P[id];
    const crumbs = ['<a data-go="">' + esc(D.title) + "</a>"].concat(path(id).slice(0, -1).map(function (a) {
      return '<a data-go="' + a + '">' + esc(P[a].name) + "</a>";
    })).join(" / ");
    const f = frac(p);
    const prog = p.total ? "<b>" + p.done + " of " + p.total + "</b> steps built" + (p.children.length ? ", with the parts inside it" : "")
      : p.code.length ? "Already in your code; this build doesn't change it" : "Nothing builds it yet";
    const out = ['<button class="close" type="button" data-close aria-label="Close">&times;</button>',
                 '<div class="path">' + crumbs + "</div>",
                 '<h2><span class="sw"></span>' + esc(p.name) + "</h2>",
                 p.line ? '<p class="line">' + esc(p.line) + "</p>" : "",
                 '<div class="prog">' + moon(f, 13) + "<span>" + prog + "</span></div>"];
    if (p.note) out.push('<div class="keep"><small>Keep in mind</small>' + esc(p.note) + "</div>");
    if (p.children.length) {
      out.push("<h3>Inside it</h3><div class=\"chips\">" + p.children.map(function (c) {
        return '<a data-go="' + id + '" data-part="' + c + '">' + esc(P[c].name) + "</a>";
      }).join("") + "</div>");
    }
    const mine = D.connections.filter(function (c) { return c.a === id || c.b === id; });
    if (mine.length) {
      out.push('<h3>Works with</h3><ul class="links">' + mine.map(function (c) {
        const other = c.a === id ? c.b : c.a, to = c.a === id;
        return '<li><a data-go="' + (P[other].parent || "") + '" data-part="' + other + '" style="--h:' + P[other].hue + '">' +
               '<span class="dir">' + (to ? "to" : "from") + "</span>" + esc(P[other].name) +
               "<small>" + esc(c.label) + (c.note ? " (" + esc(c.note) + ")" : "") + "</small></a></li>";
      }).join("") + "</ul>");
    }
    if (p.steps.length) {
      out.push('<h3>Built in these steps</h3><ul class="steps">' + p.steps.map(function (s) {
        return '<li class="' + (s.done ? "done" : "") + '"><span class="ck">' + (s.done ? "&#10003;" : "") + "</span>" +
               '<span class="n">' + String(s.n).padStart(2, "0") + "</span><span>" + esc(s.title) +
               (s.own ? "" : " <em>(" + esc(partOf(s, id)) + ")</em>") + (s.optional ? " <em>optional</em>" : "") + "</span></li>";
      }).join("") + "</ul>");
    }
    if (p.code.length) out.push("<h3>Its code</h3><div class=\"chips\">" + p.code.map(function (c) {
      return "<code>" + esc(c) + "</code>"; }).join(" ") + "</div>");
    out.push('<div class="acts"><button type="button" class="main" data-mock="Change this part">Change this part</button>' +
             '<button type="button" data-mock="Add a part inside">Add a part inside</button></div>');
    panel.innerHTML = out.join("");
    panel.style.setProperty("--h", p.hue);
    panel.querySelector(".sw").style.background = p.hue;
    panel.classList.add("open"); document.body.classList.add("sheet");
  }
  function partOf(step, id) {             // which part inside id a step builds, for the sheet
    const hit = D.parts.find(function (q) { return inside(q.id, id) && q.id !== id &&
      q.steps.some(function (s) { return s.n === step.n && s.own; }); });
    return hit ? hit.name : "";
  }

  // ---------- where you are: #in=<part>&part=<part>, so Back and Forward work without a reload
  function read() {
    const h = new URLSearchParams(location.hash.slice(1));
    const ok = function (v) { return v && P[v] ? v : ""; };
    return {at: ok(h.get("in")), part: ok(h.get("part"))};
  }
  function write(s) {
    const q = new URLSearchParams();
    if (s.at) q.set("in", s.at);
    if (s.part) q.set("part", s.part);
    if (document.documentElement.classList.contains("day")) q.set("theme", "day");
    return "#" + q.toString();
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
    window.LOOK.show(s, animate);
  }
  function where(at) {
    const ids = [""].concat(path(at));
    $("where").innerHTML = ids.map(function (id, n) {
      return (n ? "<i>/</i>" : "") + '<a data-go="' + id + '" class="' + (id === at ? "here" : "") + '">' +
             esc(id ? P[id].name : D.title) + "</a>";
    }).join("");
  }

  // ---------- small things
  let hinted = false;
  function hint() { if (!hinted) { hinted = true; $("hint").classList.add("gone"); } }
  let toastTimer = 0;
  function toast(text) {
    const t = $("toast");
    t.textContent = text; t.classList.add("on");
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.classList.remove("on"); }, 2200);
  }
  function theme(day) {
    document.documentElement.classList.toggle("day", day);
    $("theme").textContent = day ? "Night" : "Day";
    if (window.LOOK.theme) window.LOOK.theme(day);
  }

  function start() {
    const api = {D: D, P: P, kids: kids, path: path, inside: inside, shown: shown, links: links, frac: frac,
                 count: count, size: size, esc: esc, moon: moon, clip: clip, Camera: Camera, go: go,
                 state: function () { return state; }, hint: hint, toast: toast, REDUCED: REDUCED,
                 depth: function () { return depth; }, rel: rel, opens: opens, visible: visible};
    theme(new URLSearchParams(location.hash.slice(1)).get("theme") === "day");
    slider();
    window.LOOK.init(api);
    if (window.LOOK.hint) $("hint").textContent = window.LOOK.hint;
    show(read(), false);
    window.addEventListener("popstate", function () { show(read(), true); });
    window.addEventListener("hashchange", function () { const s = read(); if (s.at !== state.at || s.part !== state.part) show(s, true); });
    document.addEventListener("click", function (e) {
      const g = e.target.closest("[data-go]");
      if (g) { e.preventDefault(); go({at: g.getAttribute("data-go"), part: g.getAttribute("data-part") || ""}); return; }
      if (e.target.closest("[data-close]")) { go({at: state.at, part: ""}); return; }
      const m = e.target.closest("[data-mock]");
      if (m) toast("In the app, " + m.getAttribute("data-mock").toLowerCase() + " opens its form here.");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        if (state.part) go({at: state.at, part: ""});
        else if (state.at) go({at: P[state.at].parent, part: ""});
      } else if ((e.key === "+" || e.key === "=") && !e.target.closest("input,textarea")) zoomBy(1.3);
      else if (e.key === "-" && !e.target.closest("input,textarea")) zoomBy(1 / 1.3);
    });
    document.querySelector(".zoom").addEventListener("click", function (e) {
      const b = e.target.closest("button");
      if (!b) return;
      const z = b.getAttribute("data-zoom");
      if (z === "home") window.LOOK.home(); else zoomBy(z === "in" ? 1.35 : 1 / 1.35);
    });
    $("theme").addEventListener("click", function () {
      theme(!document.documentElement.classList.contains("day"));
      history.replaceState(null, "", write(state));
    });
    let t = 0;
    window.addEventListener("resize", function () { clearTimeout(t); t = setTimeout(function () { window.LOOK.show(state, false); }, 120); });
  }
  function zoomBy(f) {
    const cam = window.LOOK.camera;
    if (!cam) return;
    const a = cam.area();
    cam.zoomAt(a.x + a.w / 2, a.y + a.h / 2, f, 260);
    hint();
  }
  return {start: start};
})();
