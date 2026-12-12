/* Look 4, Mind palace: the whole map on one dark wall, every part at once. Parts are index cards pinned
   up, the parts inside a part hang around it on pencil lines, and what works with what is red string
   from pin to pin. Click a card: a lamp falls on it, the cards it's tied to pull in close and the rest
   fade into the dark, and its case notes are written out beside it. Grab a card and the web follows. */
"use strict";
MapLooks.look("palace", function () {
  const WIDTH = [248, 200, 176];        // a card's width by how deep it sits
  const REP = 140000, G = .0035, PRE = 900;
  let A, cam, view, world, svg, spot, cards = {}, notes = {}, threads = [], ties = [], cur = {at: "", part: ""};
  let built = false, live = false, drag = null, dragged = false, tween = 0, hover = "", squash = 1.8;

  // ---------- the cards
  function tilt(id) {                   // each card hangs a little crooked, always the same way
    let h = 7;
    for (let i = 0; i < id.length; i++) h = (h * 31 + id.charCodeAt(i)) | 0;
    return (((h % 1000) + 1000) % 1000) / 1000 * 5 - 2.5;
  }
  function tally(done, total) {         // steps as pencil tallies: built ones inked, the rest faint
    let out = "", x = 3;
    for (let g = 0; g * 5 < total; g++) {
      const n = Math.min(5, total - g * 5);
      for (let i = 0; i < Math.min(n, 4); i++) {
        out += '<path d="M' + (x + i * 6) + " 3l-.7 13" + '" class="' + (g * 5 + i < done ? "on" : "off") + '"/>';
      }
      if (n === 5) out += '<path d="M' + (x - 3) + " 14L" + (x + 21) + ' 4" class="' + (g * 5 + 4 < done ? "on" : "off") + '"/>';
      x += Math.min(n, 4) * 6 + 10;
    }
    return '<svg class="tally" viewBox="0 0 ' + x + ' 18" width="' + x + '" height="18" aria-hidden="true">' + out + "</svg>";
  }
  function card(id) {
    const p = A.P[id], el = document.createElement("div"), d = Math.min(p.depth, 2);
    el.setAttribute("data-id", id);
    el.setAttribute("data-nopan", "");
    el.tabIndex = 0;
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", p.name + (p.line ? ": " + p.line : ""));
    el.style.cssText = "width:" + WIDTH[d] + "px;--h:" + p.own + ";--tilt:" + tilt(id).toFixed(2) + "deg";
    return el;
  }
  function fill(id) {                   // what a card says; its parts still in the drawer make a pile behind it
    const p = A.P[id], el = cards[id], hid = A.opens(id) ? 0 : p.children.length;
    let foot;
    if (p.total) foot = tally(p.done, p.total) + '<span class="hand">' + p.done + " of " + p.total + " built</span>" +
                        (p.done === p.total ? '<span class="stamp">Built</span>' : "");
    else if (p.code.length) foot = '<span class="stamp">In your code</span>';
    else foot = '<span class="hand faint">not started</span>';
    const html = '<i class="tape"></i><i class="pin"></i>' +
      "<h3>" + A.esc(p.name) + "</h3>" + (p.line ? "<p>" + A.esc(p.line) + "</p>" : "") +
      '<div class="cfoot">' + foot + "</div>" +
      (hid ? '<span class="hand inside">' + hid + (hid === 1 ? " more card" : " more cards") + " under it</span>" : "");
    const keep = ["sel", "near", "far", "lift"].filter(function (c) { return el.classList.contains(c); });
    el.className = "mcard d" + Math.min(p.depth, 2) + (hid ? " pile" : "") + (keep.length ? " " + keep.join(" ") : "");
    if (el._html !== html) { el.innerHTML = html; el._html = html; }
    notes[id].h = el.offsetHeight;
  }

  // ---------- the web: a small physics of pushing cards, pencil ties and string
  function seed() {                     // a first guess: top parts round the middle, the rest round their part
    const sy = 1 / Math.sqrt(squash);
    A.D.top.forEach(function (id, i) {
      const a = -Math.PI / 2 + i * 2 * Math.PI / A.D.top.length;
      place(id, Math.cos(a) * 560, Math.sin(a) * 560 * sy, a);
    });
    function place(id, x, y, a) {
      notes[id].x = x; notes[id].y = y;
      const kids = A.P[id].children.filter(function (c) { return notes[c]; });
      kids.forEach(function (c, j) {
        const b = a + (j - (kids.length - 1) / 2) * .7;
        place(c, x + Math.cos(b) * 300, y + Math.sin(b) * 240, b);
      });
    }
  }
  function near(id) {                   // the cards a card is tied to: its part, its strings, and the cards under it
    const s = new Set([id]), p = A.P[id];
    if (p.parent && notes[p.parent]) s.add(p.parent);
    threads.forEach(function (t) { if (t.c.a === id) s.add(t.c.b); if (t.c.b === id) s.add(t.c.a); });
    Object.keys(notes).forEach(function (q) { if (A.inside(q, id)) s.add(q); });
    return s;
  }
  function tick(focus) {
    const ids = Object.keys(notes), close = focus ? near(focus) : null;
    ids.forEach(function (i) { const n = notes[i]; n.fx = -n.x * G; n.fy = -n.y * G * squash; });
    for (let a = 0; a < ids.length; a++) {
      for (let b = a + 1; b < ids.length; b++) {
        const p = notes[ids[a]], q = notes[ids[b]];
        const dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || .1, ux = dx / d, uy = dy / d;
        let F = REP / (d * d);
        const ox = (p.w + q.w) / 2 + 34 - Math.abs(dx), oy = (p.h + q.h) / 2 + 30 - Math.abs(dy);
        if (ox > 0 && oy > 0) F += Math.min(ox, oy) * 1.1;
        p.fx -= ux * F; p.fy -= uy * F; q.fx += ux * F; q.fy += uy * F;
      }
    }
    function spring(a, b, rest, k) {
      const p = notes[a], q = notes[b], dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || .1;
      const F = (d - rest) * k, ux = dx / d, uy = dy / d;
      p.fx += ux * F; p.fy += uy * F; q.fx -= ux * F; q.fy -= uy * F;
    }
    ties.forEach(function (t) { spring(t.a, t.b, (notes[t.a].w + notes[t.b].w) / 2 + 70, .045); });
    threads.forEach(function (t) {
      const hot = focus && (t.c.a === focus || t.c.b === focus);
      spring(t.c.a, t.c.b, hot ? 400 : 380, hot ? .025 : .006);
    });
    if (focus) {                        // the web pulls in round the thought you picked; the rest steps back
      const f = notes[focus];
      ids.forEach(function (i) {
        if (close.has(i)) return;
        const n = notes[i], dx = n.x - f.x, dy = n.y - f.y, d = Math.hypot(dx, dy) || .1;
        if (d < 620) { n.fx += dx / d * (620 - d) * .02; n.fy += dy / d * (620 - d) * .02; }
      });
    }
    let e = 0;
    ids.forEach(function (i) {
      const n = notes[i];
      if (n.held) { n.vx = n.vy = 0; return; }
      n.vx = Math.max(-40, Math.min(40, (n.vx + n.fx) * .78));
      n.vy = Math.max(-40, Math.min(40, (n.vy + n.fy) * .78));
      n.x += n.vx; n.y += n.vy; e += Math.abs(n.vx) + Math.abs(n.vy);
    });
    return e;
  }
  function settle(focus, n) {           // where the cards come to rest, worked out ahead
    for (let k = 0; k < n; k++) tick(focus);
    Object.keys(notes).forEach(function (i) { notes[i].vx = notes[i].vy = 0; });
  }

  // ---------- drawing
  function ns(tag, attrs) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs || {}).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    return el;
  }
  function build() {                    // a fresh wall
    const r = cam.area(), aspect = r.w / Math.max(1, r.h);
    squash = Math.max(.45, Math.min(4, aspect * aspect));   // the web takes the screen's shape: wide here, tall on a phone
    world.innerHTML = "";
    spot = document.createElement("div");
    spot.className = "spot";
    world.appendChild(spot);
    svg = ns("svg", {"class": "web"});
    world.appendChild(svg);
    notes = {}; cards = {}; threads = []; ties = [];
    sync();
    seed();
    settle("", PRE);
    built = true;
  }
  function sync() {                     // the cards on the wall: what the slider and where you are let you see
    const want = A.D.parts.filter(function (p) { return A.visible(p.id); }).map(function (p) { return p.id; });
    Object.keys(cards).forEach(function (id) {
      if (want.indexOf(id) < 0) { cards[id].remove(); delete cards[id]; delete notes[id]; }
    });
    want.forEach(function (id, k) {
      if (cards[id]) return;
      const el = card(id), par = notes[A.P[id].parent];
      world.appendChild(el);
      cards[id] = el;
      const a = k * 2.4;                  // a new card comes out from under the card that held it
      notes[id] = {x: par ? par.x + Math.cos(a) * 40 : 0, y: par ? par.y + Math.sin(a) * 30 : 0, vx: 0, vy: 0,
                   w: el.offsetWidth, h: 0};
    });
    want.forEach(fill);
    svg.innerHTML = "";
    threads.forEach(function (t) { t.tag.remove(); });
    ties = want.filter(function (id) { return notes[A.P[id].parent]; }).map(function (id) {
      const t = {a: A.P[id].parent, b: id, el: ns("path", {"class": "tie"})};
      svg.appendChild(t.el);
      return t;
    });
    threads = A.links(new Set(want)).map(function (l) {   // a string to a card under another ties to the card on top
      const c = {a: l.a, b: l.b, label: l.items.map(function (x) { return x.label; }).join("; ")};
      const t = {c: c, g: ns("g", {"class": "thread"})};
      t.shadow = ns("path", {"class": "shade"}); t.yarn = ns("path", {"class": "yarn"});
      t.hit = ns("path", {"class": "hit"}); t.tick = ns("path", {"class": "dir"});
      [t.shadow, t.yarn, t.tick, t.hit].forEach(function (e) { t.g.appendChild(e); });
      svg.appendChild(t.g);
      t.tag = document.createElement("div");
      t.tag.className = "tag";
      t.tag.textContent = c.label.length > 30 ? c.label.slice(0, 28).replace(/\s+\S*$/, "") + "…" : c.label;
      t.tag.title = c.label;
      world.appendChild(t.tag);
      t.g.addEventListener("mouseenter", function () { t.over = true; mark(); });
      t.g.addEventListener("mouseleave", function () { t.over = false; mark(); });
      return t;
    });
    svg.querySelectorAll(".thread").forEach(function (g) { svg.appendChild(g); });   // strings over the pencil ties
  }
  function pin(id) { const n = notes[id]; return {x: n.x, y: n.y - n.h / 2 + 7}; }
  function free(t, p0, c, p1) {         // a spot along the string where its tag covers the least of any card
    const w = (t.tag.classList.contains("on") ? t.tag.offsetWidth : t.tag.textContent.length * 8) / 2 + 6, h = 16;
    const seen = Object.keys(notes).filter(function (id) { return !cards[id].classList.contains("far"); });
    let best = null, least = Infinity;
    for (const u of [.5, .4, .6, .3, .7, .2, .8, .1, .9]) {
      const x = (1 - u) * (1 - u) * p0.x + 2 * (1 - u) * u * c.x + u * u * p1.x,
            y = (1 - u) * (1 - u) * p0.y + 2 * (1 - u) * u * c.y + u * u * p1.y;
      let cover = 0;
      seen.forEach(function (id) {
        const n = notes[id];
        cover += Math.max(0, w + n.w / 2 - Math.abs(x - n.x)) * Math.max(0, h + n.h / 2 - Math.abs(y - n.y));
      });
      if (cover < least) { least = cover; best = {x: x, y: y}; }
      if (!cover) break;
    }
    return best;
  }
  function draw() {
    Object.keys(notes).forEach(function (id) {
      const n = notes[id];
      cards[id].style.left = (n.x - n.w / 2) + "px";
      cards[id].style.top = (n.y - n.h / 2) + "px";
    });
    ties.forEach(function (t) {
      const a = notes[t.a], b = notes[t.b];
      t.el.setAttribute("d", "M" + a.x + " " + a.y + "L" + b.x + " " + b.y);
    });
    threads.forEach(function (t) {
      const p0 = pin(t.c.a), p1 = pin(t.c.b), dx = p1.x - p0.x, dy = p1.y - p0.y, len = Math.hypot(dx, dy) || 1;
      const sag = Math.min(70, len * .12);            // string hangs a little between its pins
      const c = {x: (p0.x + p1.x) / 2, y: (p0.y + p1.y) / 2 + sag};
      const d = "M" + p0.x + " " + p0.y + "Q" + c.x + " " + c.y + " " + p1.x + " " + p1.y;
      t.yarn.setAttribute("d", d); t.hit.setAttribute("d", d);
      t.shadow.setAttribute("d", "M" + (p0.x + 2) + " " + (p0.y + 5) + "Q" + (c.x + 2) + " " + (c.y + 7) + " " + (p1.x + 2) + " " + (p1.y + 5));
      const u = .62, mx = (1 - u) * (1 - u) * p0.x + 2 * (1 - u) * u * c.x + u * u * p1.x,  // which way it runs
            my = (1 - u) * (1 - u) * p0.y + 2 * (1 - u) * u * c.y + u * u * p1.y;
      const tx = 2 * (1 - u) * (c.x - p0.x) + 2 * u * (p1.x - c.x), ty = 2 * (1 - u) * (c.y - p0.y) + 2 * u * (p1.y - c.y);
      const tn = Math.hypot(tx, ty) || 1, hx = tx / tn, hy = ty / tn, s = 7;
      t.tick.setAttribute("d", "M" + (mx - hx * s - hy * s * .6) + " " + (my - hy * s + hx * s * .6) + "L" + mx + " " + my +
                               "L" + (mx - hx * s + hy * s * .6) + " " + (my - hy * s - hx * s * .6));
      const at = free(t, p0, c, p1), lx = at.x, ly = at.y;
      let ang = Math.atan2(dy, dx) * 180 / Math.PI;
      if (ang > 90) ang -= 180; else if (ang < -90) ang += 180;
      ang = Math.max(-14, Math.min(14, ang * .35));        // a slight lean along the string, still easy to read
      t.tag.style.left = lx + "px"; t.tag.style.top = ly + "px";
      t.tag.style.setProperty("--a", ang.toFixed(1) + "deg");
    });
    const f = focus() && notes[focus()];
    if (f) { spot.style.left = f.x + "px"; spot.style.top = f.y + "px"; }
  }
  function mark() {                     // what stands out: the card you picked and what it's tied to
    const f = focus(), close = f ? near(f) : null;
    world.classList.toggle("focused", !!f);
    Object.keys(cards).forEach(function (id) {
      cards[id].classList.toggle("sel", id === f);
      cards[id].classList.toggle("near", !!f && close.has(id) && id !== f);
      cards[id].classList.toggle("far", !!f && !close.has(id));
    });
    threads.forEach(function (t) {
      const hot = !!f && (t.c.a === f || t.c.b === f);
      const lit = hot || t.over || (!!hover && (t.c.a === hover || t.c.b === hover));
      t.g.classList.toggle("hot", hot); t.g.classList.toggle("lit", lit); t.tag.classList.toggle("on", lit);
    });
    ties.forEach(function (t) { t.el.classList.toggle("hot", !!f && (t.a === f || t.b === f)); });
    spot.classList.toggle("on", !!f);
    if (built) draw();                  // tags that just came on find their spot
  }

  // ---------- moving: glide to where the web comes to rest, or follow your hand
  function glide(ms) {                  // work out the resting place for the current focus, then glide there
    const from = {};
    Object.keys(notes).forEach(function (i) { from[i] = {x: notes[i].x, y: notes[i].y}; });
    settle(focus(), 420);
    const to = {};
    Object.keys(notes).forEach(function (i) { to[i] = {x: notes[i].x, y: notes[i].y}; });
    cancelAnimationFrame(tween);
    if (A.REDUCED || !ms) { draw(); return to; }
    Object.keys(notes).forEach(function (i) { notes[i].x = from[i].x; notes[i].y = from[i].y; });
    const start = performance.now();
    (function step() {
      const u = Math.max(0, Math.min(1, (performance.now() - start) / ms)), e = 1 - Math.pow(1 - u, 3);
      Object.keys(notes).forEach(function (i) {
        notes[i].x = from[i].x + (to[i].x - from[i].x) * e; notes[i].y = from[i].y + (to[i].y - from[i].y) * e;
      });
      draw();
      if (u < 1) tween = requestAnimationFrame(step);
    })();
    return to;
  }
  function run() {                      // the web live, while you hold a card and until it settles after
    if (live) return;
    live = true;
    (function frame() {
      const e = tick(focus());
      draw();
      if (drag || e > .25 * Object.keys(notes).length) requestAnimationFrame(frame); else live = false;
    })();
  }
  function bounds(ids, pos) {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    ids.forEach(function (id) {
      const n = notes[id], p = pos ? pos[id] : n;
      x0 = Math.min(x0, p.x - n.w / 2); y0 = Math.min(y0, p.y - n.h / 2 - 14);
      x1 = Math.max(x1, p.x + n.w / 2); y1 = Math.max(y1, p.y + n.h / 2 + 10);
    });
    return {x: x0, y: y0, w: x1 - x0, h: y1 - y0};
  }
  function focus() {                    // the open card, or the part you went into: the nearest one on the wall
    let f = cur.part || cur.at;
    while (f && !notes[f]) f = A.P[f].parent;
    return f || "";
  }

  function show(s, animate) {
    const first = !built;
    cur = s;
    if (first || !animate) build(); else sync();
    mark();
    const to = glide(animate ? 820 : 0), f = focus();
    const ids = f ? Array.from(near(f)) : Object.keys(notes);   // look at the thought and what it's tied to
    cam.fly(cam.fit(bounds(ids, to), 36, f ? 1.2 : 1.05), animate ? 820 : 0);
    if (first && !A.REDUCED) burst();
  }
  function burst() {                    // the one flourish: the pile of cards fans out into the web
    const to = {};
    Object.keys(notes).forEach(function (i) { to[i] = {x: notes[i].x, y: notes[i].y}; });
    const start = performance.now();
    (function step() {
      const t = performance.now() - start;
      let busy = false;
      Object.keys(notes).forEach(function (i, k) {
        const u = Math.max(0, Math.min(1, (t - k * 28) / 900)), e = 1 - Math.pow(1 - u, 4);
        if (u < 1) busy = true;
        notes[i].x = to[i].x * e; notes[i].y = to[i].y * e;
      });
      draw();
      if (busy) requestAnimationFrame(step);
    })();
  }
  function home() { A.go({at: "", part: ""}); if (!cur.at && !cur.part) show(cur, true); }

  function init(api) {
    A = api;
    view = A.view;
    world = A.world;
    cam = A.Camera(view, world, {min: .2, max: 2});
    cam.onchange = function (c) {
      world.style.setProperty("--inv", 1 / c.k);
      view.style.backgroundPosition = c.x + "px " + c.y + "px";
      view.style.backgroundSize = (220 * c.k) + "px " + (220 * c.k) + "px";
    };
    A.camera = cam;
    world.addEventListener("pointerdown", function (e) {
      const el = e.target.closest(".mcard");
      if (!el || e.button !== 0) return;
      const id = el.getAttribute("data-id"), w = cam.toWorld(e.clientX, e.clientY);
      drag = {id: id, pid: e.pointerId, dx: notes[id].x - w.x, dy: notes[id].y - w.y, sx: e.clientX, sy: e.clientY};
      dragged = false;
    });
    world.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.pid) return;
      if (!dragged && Math.hypot(e.clientX - drag.sx, e.clientY - drag.sy) < 5) return;
      if (!dragged) {
        dragged = true; world.setPointerCapture(e.pointerId); cards[drag.id].classList.add("lift");
        notes[drag.id].held = true; cancelAnimationFrame(tween); A.hint();
      }
      const w = cam.toWorld(e.clientX, e.clientY);
      notes[drag.id].x = w.x + drag.dx; notes[drag.id].y = w.y + drag.dy;
      run();
    });
    function drop() {
      if (!drag) return;
      if (dragged) { notes[drag.id].held = false; cards[drag.id].classList.remove("lift"); }
      drag = null;
    }
    world.addEventListener("pointerup", drop);
    world.addEventListener("pointercancel", drop);
    world.addEventListener("click", function (e) {
      if (dragged) { dragged = false; return; }
      const el = e.target.closest(".mcard");
      if (!el) return;
      const id = el.getAttribute("data-id"), p = A.P[id];
      A.go({at: p.children.length ? id : p.parent, part: id});
    });
    world.addEventListener("pointerover", function (e) {
      const el = e.target.closest(".mcard");
      if (el) { hover = el.getAttribute("data-id"); mark(); }
    });
    world.addEventListener("pointerout", function (e) {
      const el = e.target.closest(".mcard");
      if (el && !el.contains(e.relatedTarget)) { hover = ""; mark(); }
    });
    world.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("mcard")) { e.preventDefault(); e.target.click(); }
    });
    view.addEventListener("click", function (e) {
      if (!e.target.closest(".mcard") && cur.part) A.go({at: cur.at, part: ""});   // the wall closes the notes
    });
    A.style(CSS);
  }

  const CSS = `
:root{--wall:#1B1713;--speck1:#ffffff0d;--speck2:#0000004d;--paper:#F1EADA;--paper2:#E6DCC6;--ink:#29241F;--ink2:#4A4237;
--rule:#C9D5E4;--yarn:#B8352B;--yarn-hot:#E0483A;--pinc:#D2402F;--pencil:#8D8574;--stampc:#2E56A6}
:root.day{--wall:#B48F5E;--speck1:#ffffff26;--speck2:#5a3d1a40;--pencil:#5E4E37}
.mp-stage.look-palace{background:var(--wall)}
:root.day .look-palace .hint{color:#3B2A17}
.look-palace .view{background-color:var(--wall);
background-image:radial-gradient(circle at 30% 40%,var(--speck1) 0 1px,transparent 1.6px),radial-gradient(circle at 70% 70%,var(--speck2) 0 1.2px,transparent 1.8px),
radial-gradient(circle at 50% 20%,var(--speck2) 0 .8px,transparent 1.3px);background-size:220px 220px}
.look-palace .view::after{content:"";position:absolute;inset:0;pointer-events:none;
background:radial-gradient(ellipse at 50% 48%,transparent 35%,#0000008c 100%)}
:root.day .look-palace .view::after{background:radial-gradient(ellipse at 50% 48%,transparent 45%,#3a250f59 100%)}
.spot{position:absolute;width:1100px;height:900px;margin:-450px 0 0 -550px;border-radius:50%;pointer-events:none;opacity:0;
background:radial-gradient(closest-side,#F2C46D3d,#F2C46D14 55%,transparent);transition:opacity .6s}
.spot.on{opacity:1}
.web{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.tie{fill:none;stroke:var(--pencil);stroke-width:1.4;stroke-dasharray:1 5;stroke-linecap:round;opacity:.8;transition:opacity .4s}
.tie.hot{opacity:1;stroke-width:2}
.thread{transition:opacity .4s}
.thread .yarn{fill:none;stroke:var(--yarn);stroke-width:2.2;stroke-linecap:round}
.thread .shade{fill:none;stroke:#00000059;stroke-width:2.4;stroke-linecap:round}
.thread .dir{fill:none;stroke:var(--yarn);stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.thread .hit{fill:none;stroke:transparent;stroke-width:16;pointer-events:stroke;cursor:help}
.thread.lit .yarn,.thread.lit .dir{stroke:var(--yarn-hot);stroke-width:3}
.focused .thread:not(.hot):not(.lit){opacity:.16}.focused .tie:not(.hot){opacity:.25}
.mcard{--px:16px;position:absolute;padding:18px var(--px) 12px;background:var(--paper);color:var(--ink);cursor:grab;user-select:none;touch-action:none;
box-shadow:0 1px 0 #00000026,0 10px 22px #00000073;transform:rotate(var(--tilt));
transition:transform .3s cubic-bezier(.3,.7,.2,1),box-shadow .3s,opacity .5s,filter .5s}
.mcard.d0{--px:18px;padding:20px var(--px) 14px}
.mcard.pile{box-shadow:5px 6px 0 -1px var(--paper2),10px 12px 0 -2px #D8CCB2,0 12px 26px #00000080}
.mcard:hover{transform:rotate(0) scale(1.03);z-index:2}
.mcard.lift{transform:rotate(0) scale(1.07);box-shadow:0 26px 50px #000000a6;z-index:4;cursor:grabbing}
.mcard.sel{transform:rotate(0) scale(1.1);z-index:3;box-shadow:0 0 0 3px #F2C46D,0 22px 48px #000000a6}
.mcard.far{opacity:.3;filter:saturate(.3) brightness(.75)}
.mcard .pin{position:absolute;left:50%;top:-6px;width:14px;height:14px;margin-left:-7px;border-radius:50%;
background:radial-gradient(circle at 35% 35%,#FF9A8A,var(--pinc) 45%,#7E1A12);box-shadow:1px 3px 3px #00000066;z-index:1}
.mcard .tape{position:absolute;left:-14px;top:8px;width:58px;height:18px;transform:rotate(-38deg);
background:color-mix(in srgb,var(--h) 70%,transparent);opacity:.85;box-shadow:0 1px 2px #00000033}
.mcard h3{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-weight:600;font-size:25px;line-height:1.05;color:var(--ink);
margin:0 calc(-1 * var(--px)) 4px;padding:0 var(--px) 8px;border-bottom:1px solid #D98A8A}
.mcard.d1 h3{font-size:22px}.mcard.d2 h3{font-size:20px}
.mcard p{font-family:"Courier New",Courier,monospace;font-size:13.5px;line-height:22px;margin:0 calc(-1 * var(--px));padding:0 var(--px);color:var(--ink2);
background:repeating-linear-gradient(transparent 0 21px,var(--rule) 21px 22px);
display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.mcard.d1 p,.mcard.d2 p{font-size:12.5px}
.mcard .cfoot{display:flex;align-items:center;gap:8px;margin-top:8px;min-height:22px;flex-wrap:wrap}
.tally path{fill:none;stroke-linecap:round;stroke-width:1.8}.tally .on{stroke:var(--ink)}.tally .off{stroke:#9B917F;stroke-dasharray:2 2.5}
.hand{font-family:"Segoe Print","Ink Free","Comic Sans MS",cursive;font-size:12.5px;color:#5B4F40;line-height:1.2}
.hand.faint{color:#A0937D}
.mcard .inside{display:block;margin-top:4px;color:#8A3A2C}
.stamp{display:inline-block;font:700 11.5px/1 "Segoe UI Variable Text","Segoe UI",sans-serif;color:var(--stampc);border:2px solid var(--stampc);
border-radius:4px;padding:3px 7px;transform:rotate(-7deg);opacity:.82;letter-spacing:.02em}
.tag{position:absolute;transform:translate(-50%,-50%) rotate(var(--a,0deg));white-space:nowrap;pointer-events:none;
font-family:"Segoe Print","Ink Free",cursive;font-size:max(13px,calc(10.5px * var(--inv,1)));color:#3A2F25;background:#EFE5CF;
padding:1px 9px 2px;box-shadow:0 3px 8px #00000066;opacity:0;transition:opacity .25s;z-index:5}
.tag.on{opacity:1}
/* the case notes: the sheet as a page of the case file, written out line by line */
.look-palace .panel{--text:#29241F;--mist:#6A5F50;--dim:#8A7E6C;--card2:#E6DCC6;--line:#BFB39C;--code:#E6DCC6;--tide:#2E6F5B;background:#F3ECDC;color:var(--ink);border:0;border-radius:3px;box-shadow:0 24px 60px #000000a6;
background-image:repeating-linear-gradient(transparent 0 27px,#D3DCE8 27px 28px);background-position:0 14px}
.look-palace .panel .path,.look-palace .panel .prog{color:#6A5F50}
.look-palace .panel .path a:hover{color:var(--ink)}
.look-palace .panel h2{color:#1F1B17}
.look-palace .panel .line{font-family:"Courier New",Courier,monospace;font-size:15px;line-height:1.55}
.look-palace .panel .prog b{color:var(--ink)}
.look-palace .panel .keep{background:#F7E17A;color:#4A3B10;border-radius:0;transform:rotate(-1.2deg);box-shadow:0 6px 14px #00000033;
font-family:"Segoe Print","Ink Free",cursive;font-size:14px}
.look-palace .panel .keep small{color:#8A6A10;font-family:inherit}
.look-palace .panel h3{font-family:"Segoe Print","Ink Free",cursive;font-size:14px;font-weight:400;color:#8A3A2C}
.look-palace .panel .links a{background:none;border-left:3px solid var(--yarn);border-radius:0;color:var(--ink);
font-family:"Courier New",Courier,monospace;font-size:14px;padding:5px 10px}
.look-palace .panel .links a:hover{background:#0000000d}
.look-palace .panel .links small{color:#5F5446}.look-palace .panel .links .dir{color:#8A3A2C}
.look-palace .panel .chips a{background:#E6DCC6;color:var(--ink)}
.look-palace .panel .steps li{color:#7A6E5E}.look-palace .panel .steps li.done{color:var(--ink)}
.look-palace .panel .steps .ck{color:#2E7D5B}
.look-palace .panel code{background:#E6DCC6;color:var(--ink)}
.look-palace .panel .close{background:#E6DCC6;color:#5F5446}
.look-palace .panel .acts button{border-color:#BFB39C;color:var(--ink)}
.look-palace .panel .acts button.main{background:var(--ink);border-color:var(--ink);color:#F3ECDC}
.look-palace .panel.open>*{animation:palace-written .5s both}
${Array.from({length: 14}, function (_, i) { return ".look-palace .panel.open>:nth-child(" + (i + 1) + "){animation-delay:" + (i * 70) + "ms}"; }).join("\n")}
@keyframes palace-written{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
`;
  return {init: init, show: show, home: home, camera: null,
          hint: "Grab a card and the web follows. Click one to see what it's tied to. Esc goes back."};
});
