/* Look 2, Board: each level of the map is a board of small covers joined by labelled strings, laid out
   from left to right in the order things flow. Drag a cover to put it where you like (the board keeps
   it there), click it to read about it, and "Go inside" to open the board of the parts inside it.
   Parts outside this board that it works with stand at its edges as dashed outlines. */
"use strict";
window.LOOK = (function () {
  const CW = 252, COLW = 384, ROWH = 262, MINK = .62;
  let A, cam, view, world, svg, cards = {}, pos = {}, wires = [], cur = {at: null, part: ""}, built = false, frame = null;
  let drag = null, dragged = false, drawn = 0;

  // ---------- one level of the map as a board
  function level(at) {
    const nodes = A.kids(at), set = new Set(nodes), up = new Set([""].concat(A.path(at)));
    const inner = [], outer = [];
    A.links(A.shown(at)).forEach(function (l) {
      const ia = set.has(l.a), ib = set.has(l.b);
      if (ia && ib) inner.push(l);
      else if ((ia && !up.has(l.b)) || (ib && !up.has(l.a))) outer.push(l);
    });
    return {nodes: nodes, inner: inner, outer: outer};
  }
  function layered(lv, H) {              // left to right in the order things flow; a loop is cut where it closes
    const out = {}, layer = {}, seen = {}, order = [], back = new Set();
    lv.nodes.forEach(function (n) { out[n] = []; });
    lv.inner.forEach(function (l) { out[l.a].push(l.b); });
    function dfs(n) {
      seen[n] = 1;
      out[n].forEach(function (m) { if (seen[m] === 1) back.add(n + ">" + m); else if (!seen[m]) dfs(m); });
      seen[n] = 2; order.push(n);
    }
    lv.nodes.forEach(function (n) { if (!seen[n]) dfs(n); });
    order.reverse().forEach(function (n) {
      layer[n] = layer[n] || 0;
      out[n].forEach(function (m) { if (!back.has(n + ">" + m)) layer[m] = Math.max(layer[m] || 0, layer[n] + 1); });
    });
    // In the order things flow, read like a page: one row for a few covers, a grid for more.
    const flow = lv.nodes.slice().sort(function (a, b) {
      return layer[a] - layer[b] || lv.nodes.indexOf(a) - lv.nodes.indexOf(b);
    });
    const n = flow.length, C = n <= 4 ? n : Math.ceil(Math.sqrt(n * 1.8));
    const p = {}, rowTop = [0];           // a row is as tall as its tallest cover, so covers that open deep fit
    flow.forEach(function (id, i) {
      const r = Math.floor(i / C);
      rowTop[r + 1] = Math.max(rowTop[r + 1] || 0, rowTop[r] + Math.max(ROWH - 92, H[id] || 0) + 92);
    });
    flow.forEach(function (id, i) { p[id] = {x: (i % C) * COLW, y: rowTop[Math.floor(i / C)]}; });
    const maxX = (C - 1) * COLW;
    const ghosts = {};                    // outside parts: those sending in on the left, the rest on the right
    lv.outer.forEach(function (l) {
      const g = lv.nodes.indexOf(l.a) < 0 ? l.a : l.b, inward = g === l.a, mate = inward ? l.b : l.a;
      if (!ghosts[g]) ghosts[g] = {x: inward ? -COLW * .82 : maxX + COLW, ys: []};
      if (!inward) ghosts[g].x = maxX + COLW;
      ghosts[g].ys.push(p[mate].y);
    });
    const side = {};
    Object.keys(ghosts).forEach(function (g) {
      const q = ghosts[g];
      q.y = q.ys.reduce(function (s, v) { return s + v; }, 0) / q.ys.length;
      (side[q.x] = side[q.x] || []).push(g);
    });
    Object.keys(side).forEach(function (x) {        // keep the outlines on one side from overlapping
      const list = side[x].sort(function (a, b) { return ghosts[a].y - ghosts[b].y; });
      for (let i = 1; i < list.length; i++) ghosts[list[i]].y = Math.max(ghosts[list[i]].y, ghosts[list[i - 1]].y + 120);
    });
    Object.keys(ghosts).forEach(function (g) { p[g] = {x: ghosts[g].x, y: ghosts[g].y, ghost: true}; });
    return p;
  }
  function saved(at) {
    try { return JSON.parse(localStorage.getItem("map-look-board:" + (at || "_top")) || "{}"); } catch (e) { return {}; }
  }
  function save() {
    const keep = {};
    Object.keys(pos).forEach(function (id) { if (!pos[id].ghost) keep[id] = {x: pos[id].x, y: pos[id].y}; });
    try { localStorage.setItem("map-look-board:" + (cur.at || "_top"), JSON.stringify(keep)); } catch (e) { /* private window */ }
  }

  // ---------- drawing a board
  function inner(id) {                   // the blocks inside a cover, as deep as the slider opens them
    return '<div class="in">' + A.P[id].children.map(function (c) {
      const q = A.P[c], hid = A.opens(c) ? 0 : q.children.length;
      return '<div class="sub"><b>' + A.esc(q.name) + "</b>" + (hid ? "<small>+" + hid + "</small>" : "") +
             (A.opens(c) ? inner(c) : "") + "</div>";
    }).join("") + "</div>";
  }
  function build(at) {
    const lv = level(at), ghosts = [];
    lv.outer.forEach(function (l) {
      const g = lv.nodes.indexOf(l.a) < 0 ? l.a : l.b;
      if (ghosts.indexOf(g) < 0) ghosts.push(g);
    });
    world.innerHTML = "";
    cards = {};
    svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "strings");
    world.appendChild(svg);
    const top = at ? A.P[at] : null;
    frame = document.createElement("div");
    frame.className = "title";
    frame.innerHTML = "<h2>" + A.esc(top ? top.name : A.D.title) + "</h2><p>" + A.esc(top ? top.line : A.D.build) + "</p>";
    world.appendChild(frame);
    lv.nodes.concat(ghosts).forEach(function (id) {
      const p = A.P[id], el = document.createElement("div"), ghost = ghosts.indexOf(id) >= 0;
      el.className = ghost ? "card ghost" : "card";
      el.setAttribute("data-id", id);
      el.setAttribute("data-nopan", "");
      el.tabIndex = 0;
      el.setAttribute("role", "button");
      el.setAttribute("aria-label", p.name);
      el.style.cssText = "--c:" + p.own + ";--f:" + p.ownInk;
      if (ghost) {
        const where = p.parent ? A.P[p.parent].name : A.D.title;
        el.innerHTML = "<h3>" + A.esc(p.name) + "</h3><p>Outside this board, in " + A.esc(where) + "</p>";
      } else {
        const f = A.frac(p), n = A.count(p);
        el.innerHTML = (f === null ? "" : A.moon(f, 70, "art")) +
          '<div class="row">' + (f === null ? '<span class="pg">Not built yet</span>' : '<span class="pg">' + A.moon(f, 8) + (n ? n + " steps" : "In your code") + "</span>") + "</div>" +
          "<h3>" + A.esc(p.name) + "</h3>" + (p.line ? "<p>" + A.esc(p.line) + "</p>" : "") +
          (p.children.length ? (A.opens(id) ? inner(id) : '<p class="more">' + p.children.length +
            (p.children.length === 1 ? " part" : " parts") + " inside</p>") +
            '<button type="button" class="open" data-open>Go inside</button>' : "");
      }
      world.appendChild(el);
      cards[id] = el;
    });
    const H = {};
    Object.keys(cards).forEach(function (id) { H[id] = cards[id].offsetHeight; });
    pos = layered(lv, H);
    const mine = saved(at);
    Object.keys(mine).forEach(function (id) { if (pos[id] && !pos[id].ghost) { pos[id].x = mine[id].x; pos[id].y = mine[id].y; } });
    Object.keys(cards).forEach(function (id) { put(id); pos[id].w = cards[id].offsetWidth; pos[id].h = cards[id].offsetHeight; });
    const b = box();
    frame.style.left = b.x + "px";
    frame.style.top = (b.y - 118) + "px";
    wires = lv.inner.concat(lv.outer).map(function (l) { return {l: l}; });
    world.classList.add("many");          // a string's label shows when you point at it or at its covers
    wires.forEach(function (w) {
      w.g = ns("g", {"class": "string"});
      w.path = ns("path", {"class": "s"});
      w.hit = ns("path", {"class": "hit"});
      w.head = ns("path", {"class": "arrow"});
      w.g.appendChild(w.path); w.g.appendChild(w.hit); w.g.appendChild(w.head);
      w.g.addEventListener("mouseenter", function () { w.lb.classList.add("hot"); w.g.classList.add("hover"); });
      w.g.addEventListener("mouseleave", function () { w.g.classList.remove("hover"); if (!w.g.classList.contains("hot")) w.lb.classList.remove("hot"); });
      svg.appendChild(w.g);
      w.lb = document.createElement("div");
      w.lb.className = "tag";
      w.lb.textContent = w.l.items[0].label + (w.l.items.length > 1 ? " (+" + (w.l.items.length - 1) + ")" : "");
      w.lb.title = w.l.items.map(function (c) { return c.label + (c.note ? " (" + c.note + ")" : ""); }).join("\n");
      world.appendChild(w.lb);
      w.ghost = !!(pos[w.l.a].ghost || pos[w.l.b].ghost);
      w.g.classList.toggle("out", w.ghost);
    });
    restring();
    built = true;
  }
  function put(id) { cards[id].style.left = pos[id].x + "px"; cards[id].style.top = pos[id].y + "px"; }
  function box() {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    Object.keys(pos).forEach(function (id) {
      const p = pos[id];
      x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x + (p.w || CW)); y1 = Math.max(y1, p.y + (p.h || 170));
    });
    return {x: x0, y: y0, w: x1 - x0, h: y1 - y0};
  }
  function ns(tag, attrs) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    return el;
  }
  function restring(only) {             // strings leave a cover from the side facing the other one
    wires.forEach(function (w) {
      if (only && w.l.a !== only && w.l.b !== only) return;
      const a = pos[w.l.a], b = pos[w.l.b];
      const ac = {x: a.x + a.w / 2, y: a.y + a.h / 2}, bc = {x: b.x + b.w / 2, y: b.y + b.h / 2};
      const twin = wires.some(function (v) { return v.l.a === w.l.b && v.l.b === w.l.a; }) ? (w.l.a < w.l.b ? -16 : 16) : 0;
      let p0, p1, n0, n1;
      if (bc.x - ac.x > (a.w + b.w) / 2 * .8) { p0 = {x: a.x + a.w, y: ac.y + twin}; p1 = {x: b.x, y: bc.y + twin}; n0 = [1, 0]; n1 = [-1, 0]; }
      else if (ac.x - bc.x > (a.w + b.w) / 2 * .8) { p0 = {x: a.x, y: ac.y + twin}; p1 = {x: b.x + b.w, y: bc.y + twin}; n0 = [-1, 0]; n1 = [1, 0]; }
      else if (bc.y > ac.y) { p0 = {x: ac.x + twin, y: a.y + a.h}; p1 = {x: bc.x + twin, y: b.y}; n0 = [0, 1]; n1 = [0, -1]; }
      else { p0 = {x: ac.x + twin, y: a.y}; p1 = {x: bc.x + twin, y: b.y + b.h}; n0 = [0, -1]; n1 = [0, 1]; }
      const d = Math.max(50, Math.hypot(p1.x - p0.x, p1.y - p0.y) * .42);
      const c0 = {x: p0.x + n0[0] * d, y: p0.y + n0[1] * d}, c1 = {x: p1.x + n1[0] * d, y: p1.y + n1[1] * d};
      w.path.setAttribute("d", "M" + p0.x + " " + p0.y + "C" + c0.x + " " + c0.y + " " + c1.x + " " + c1.y + " " + p1.x + " " + p1.y);
      w.hit.setAttribute("d", w.path.getAttribute("d"));
      const ux = -n1[0], uy = -n1[1], s = 9;
      w.head.setAttribute("d", "M" + p1.x + " " + p1.y + "L" + (p1.x - ux * s - uy * s * .55) + " " + (p1.y - uy * s + ux * s * .55) +
                               "L" + (p1.x - ux * s + uy * s * .55) + " " + (p1.y - uy * s - ux * s * .55) + "z");
      const m = {x: .125 * p0.x + .375 * c0.x + .375 * c1.x + .125 * p1.x, y: .125 * p0.y + .375 * c0.y + .375 * c1.y + .125 * p1.y};
      w.lb.style.left = m.x + "px"; w.lb.style.top = m.y + "px";
    });
  }
  function select(id) {
    Object.keys(cards).forEach(function (k) { cards[k].classList.toggle("sel", k === id); });
    hot(id);
  }
  function hot(id) {
    wires.forEach(function (w) {
      const on = !!id && (w.l.a === id || w.l.b === id);
      w.g.classList.toggle("hot", on); w.lb.classList.toggle("hot", on);
    });
  }
  function fit(animate) {
    const b = box();
    b.y -= 120; b.h += 120;              // the board's title
    let t = cam.fit(b, 34, 1.1);
    if (t.k < MINK) {                     // too big to read whole: start at its left edge, readable
      const a = cam.area();
      t = {k: MINK, x: a.x + 34 - b.x * MINK, y: a.y + Math.max(34, (a.h - b.h * MINK) / 2) - b.y * MINK};
    }
    cam.fly(t, animate ? 600 : 0);
  }
  function reveal(id) {                  // a cover you opened isn't left under the sheet
    if (!id || !cards[id]) return;
    const a = cam.area(), p = pos[id];
    const sx = p.x * cam.k + cam.x, sy = p.y * cam.k + cam.y, sw = p.w * cam.k, sh = p.h * cam.k;
    let dx = 0, dy = 0;
    if (sx + sw > a.x + a.w - 20) dx = a.x + a.w - 20 - (sx + sw);
    if (sx + dx < a.x + 20) dx = a.x + 20 - sx;
    if (sy + sh > a.y + a.h) dy = a.y + a.h - (sy + sh);
    if (sy + dy < a.y) dy = a.y - sy;
    if (dx || dy) cam.fly({x: cam.x + dx, y: cam.y + dy, k: cam.k}, 420);
  }

  // ---------- moving between boards
  function anim(el, frames, opts) {
    if (A.REDUCED || !el.animate) return Promise.resolve();
    return el.animate(frames, Object.assign({easing: "cubic-bezier(.3,.7,.2,1)", fill: "backwards"}, opts)).finished.catch(function () {});
  }
  function show(s, animate) {
    const prev = cur, deep = drawn !== A.depth();
    cur = s;
    drawn = A.depth();
    if (built && animate && s.at === prev.at && !deep) { select(s.part); reveal(s.part); return; }
    if (!built || !animate || A.REDUCED) { build(s.at); fit(false); select(s.part); reveal(s.part); return; }
    if (s.at === prev.at) {               // the slider moved: the covers open or close where they stand
      build(s.at); fit(true); select(s.part);
      Object.keys(cards).forEach(function (id) { anim(cards[id], [{opacity: .4}, {opacity: 1}], {duration: 320}); });
      return;
    }
    const deeper = s.at && A.inside(s.at, prev.at || "") && s.at !== prev.at;
    const via = deeper ? A.path(s.at)[A.path(prev.at || "").length] : (prev.at ? A.path(prev.at)[A.path(s.at).length] : "");
    const outs = Object.keys(cards).map(function (id) {
      const el = cards[id];
      if (deeper && id === via) return anim(el, [{transform: "scale(1)", opacity: 1}, {transform: "scale(1.9)", opacity: 0}], {duration: 360, fill: "forwards"});
      return anim(el, [{transform: "scale(1)", opacity: 1}, {transform: "scale(.9)", opacity: 0}], {duration: 220, fill: "forwards"});
    });
    outs.push(anim(svg, [{opacity: 1}, {opacity: 0}], {duration: 160, fill: "forwards"}));
    wires.forEach(function (w) { outs.push(anim(w.lb, [{opacity: 1}, {opacity: 0}], {duration: 160, fill: "forwards"})); });
    outs.push(anim(frame, [{opacity: 1}, {opacity: 0}], {duration: 160, fill: "forwards"}));
    Promise.all(outs).then(function () {
      build(s.at); fit(false); select(s.part); reveal(s.part);
      const ids = Object.keys(cards);
      ids.forEach(function (id, n) {
        if (!deeper && id === via) {
          anim(cards[id], [{transform: "scale(1.9)", opacity: 0}, {transform: "scale(1)", opacity: 1}], {duration: 420});
          cards[id].classList.add("back");          // the cover you came out of glows for a moment
        } else {
          anim(cards[id], [{transform: "translateY(18px) scale(.92)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 380, delay: 60 + n * 40});
        }
      });
      anim(svg, [{opacity: 0}, {opacity: 1}], {duration: 300, delay: 200 + ids.length * 40});
      wires.forEach(function (w) { anim(w.lb, [{opacity: 0}, {opacity: 1}], {duration: 300, delay: 200 + ids.length * 40}); });
      anim(frame, [{opacity: 0, transform: "translateY(-8px)"}, {opacity: 1, transform: "none"}], {duration: 400});
    });
  }
  function home() {
    if (!cur.at && !cur.part) { fit(true); return; }
    A.go({at: "", part: ""});
  }

  function init(api) {
    A = api;
    view = document.getElementById("view");
    world = document.getElementById("world");
    cam = A.Camera(view, world, {min: .3, max: 1.8});
    cam.onchange = function (c) {
      const g = 26 * c.k;
      view.style.backgroundSize = g + "px " + g + "px";
      view.style.backgroundPosition = c.x + "px " + c.y + "px";
    };
    LOOK.camera = cam;
    world.addEventListener("pointerdown", function (e) {
      const el = e.target.closest(".card");
      if (!el || e.target.closest("button") || el.classList.contains("ghost")) return;
      const id = el.getAttribute("data-id");
      drag = {id: id, sx: e.clientX, sy: e.clientY, ox: pos[id].x, oy: pos[id].y, pid: e.pointerId};
      dragged = false;
    });
    world.addEventListener("pointermove", function (e) {
      if (!drag || e.pointerId !== drag.pid) return;
      const dx = (e.clientX - drag.sx) / cam.k, dy = (e.clientY - drag.sy) / cam.k;
      if (!dragged && Math.hypot(dx, dy) * cam.k < 5) return;
      if (!dragged) { dragged = true; world.setPointerCapture(e.pointerId); cards[drag.id].classList.add("lift"); A.hint(); }
      pos[drag.id].x = drag.ox + dx; pos[drag.id].y = drag.oy + dy;
      put(drag.id); restring(drag.id);
    });
    function drop() {
      if (!drag) return;
      if (dragged) { cards[drag.id].classList.remove("lift"); save(); }
      drag = null;
    }
    world.addEventListener("pointerup", drop);
    world.addEventListener("pointercancel", drop);
    world.addEventListener("click", function (e) {
      if (dragged) { dragged = false; return; }
      const el = e.target.closest(".card");
      if (!el) return;
      const id = el.getAttribute("data-id");
      if (el.classList.contains("ghost")) { A.go({at: A.P[id].parent, part: id}); return; }
      if (e.target.closest("[data-open]")) { A.go({at: id, part: ""}); return; }
      A.go({at: cur.at, part: id});
    });
    world.addEventListener("dblclick", function (e) {
      const el = e.target.closest(".card");
      if (el && !el.classList.contains("ghost") && A.P[el.getAttribute("data-id")].children.length) A.go({at: el.getAttribute("data-id"), part: ""});
    });
    world.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("card")) { e.preventDefault(); e.target.click(); }
    });
    world.addEventListener("pointerover", function (e) {     // pointing at a cover shows its strings
      const el = e.target.closest(".card");
      if (el && !cur.part && !drag) hot(el.getAttribute("data-id"));
    });
    world.addEventListener("pointerout", function (e) {
      const el = e.target.closest(".card");
      if (el && !cur.part && !el.contains(e.relatedTarget)) hot("");
    });
    view.addEventListener("click", function (e) {
      if (!e.target.closest(".card") && cur.part) A.go({at: cur.at, part: ""});
    });
    const css = document.createElement("style");
    css.textContent = CSS;
    document.head.appendChild(css);
  }

  const CSS = `
.look-board .view{background-color:var(--side);background-image:radial-gradient(circle,var(--dot) 1.3px,transparent 1.7px)}
.card{position:absolute;width:${CW}px;border-radius:22px;padding:14px 16px 16px;background:var(--c);color:var(--f);cursor:pointer;
overflow:hidden;filter:var(--cover-filter);box-shadow:0 2px 0 #00000026;transition:box-shadow .25s,transform .25s;touch-action:none;user-select:none}
.card:hover{transform:translateY(-3px) rotate(-.5deg)}
.card.lift{transform:scale(1.04) rotate(-1.2deg);box-shadow:0 18px 40px #00000059;z-index:3;cursor:grabbing}
.card.sel{box-shadow:0 0 0 3px var(--side),0 0 0 6px var(--lamp)}
.card.back{animation:back 1.6s .4s ease-out}
@keyframes back{from{box-shadow:0 0 0 3px var(--side),0 0 0 7px var(--lamp)}to{box-shadow:0 0 0 3px transparent,0 0 0 18px transparent}}
.card .art{position:absolute;right:-46px;top:-46px;width:150px;height:150px;opacity:.2}
.card .art .disc{fill:none;stroke:var(--f);stroke-width:1.2}.card .art .lit{fill:var(--f);opacity:.5}
.card .row{display:flex;justify-content:space-between;align-items:center;position:relative}
.card .pg{display:flex;align-items:center;gap:7px;font-size:12px;font-weight:600;opacity:.92}
.card .pg .moon{background:#0000002e;border-radius:50%;padding:3px;box-sizing:content-box}
.card .pg .moon .disc{fill:none;stroke:#FFF6DE;stroke-width:1.4}.card .pg .moon .lit{fill:#FFF1C9}
.card h3{position:relative;font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-weight:700;font-size:25px;line-height:1.04;margin-top:10px}
.card p{position:relative;font-size:13.5px;line-height:1.36;margin:6px 0 0;opacity:.92}
.card .in{position:relative;display:flex;flex-wrap:wrap;gap:6px;margin-top:11px}
.card .sub{border-radius:12px;padding:6px 10px;background:color-mix(in srgb,var(--f) 15%,transparent);font-size:12.5px;line-height:1.25}
.card .sub b{font-weight:650}.card .sub small{margin-left:5px;font-size:11px;opacity:.75}
.card .sub .in{margin-top:5px;gap:4px}
.card .sub .sub{border-radius:999px;padding:2px 8px;font-size:11.5px;background:color-mix(in srgb,var(--f) 16%,transparent)}
.card .sub .sub b{font-weight:550}
.card .more{font-size:12.5px;font-weight:600;opacity:.8}
.card .open{position:relative;margin-top:12px;border:0;border-radius:999px;padding:6px 14px;font-size:13px;font-weight:600;
background:var(--f);color:var(--c)}
.card.ghost{width:200px;background:none;color:var(--mist);border:1.5px dashed var(--line);filter:none;box-shadow:none;padding:12px 14px}
.card.ghost h3{font-size:19px;margin:0;color:var(--text)}.card.ghost p{font-size:12.5px}
.card.ghost:hover{border-color:var(--c);transform:none}
.title{position:absolute;pointer-events:none;width:max-content;max-width:640px}
.title h2{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-size:48px;line-height:1;font-weight:600;color:var(--text);opacity:.9}
.title p{font-family:"Sitka Text",Georgia,serif;font-size:16px;color:var(--mist);margin:8px 0 0}
.strings{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.string .s{fill:none;stroke:var(--string);stroke-width:2;opacity:.75;transition:stroke .2s}
.string .arrow{fill:var(--string);opacity:.85}
.string.out .s{stroke-dasharray:5 6;opacity:.55}
.string .hit{fill:none;stroke:transparent;stroke-width:16;pointer-events:stroke;cursor:help}
.string.hot .s,.string.hover .s{stroke:var(--lamp);opacity:1;stroke-width:2.6}.string.hot .arrow,.string.hover .arrow{fill:var(--lamp);opacity:1}
.many .string:not(.hot):not(.hover) .s{opacity:.45}
.many .tag{opacity:0;pointer-events:none;transition:opacity .2s}.many .tag.hot{opacity:1}
.tag{position:absolute;transform:translate(-50%,-50%);white-space:nowrap;font-size:12px;background:var(--side);color:var(--mist);
border:1px solid var(--line);border-radius:999px;padding:2px 9px;pointer-events:auto;cursor:help;max-width:210px;overflow:hidden;text-overflow:ellipsis}
.tag.hot{color:var(--text);border-color:var(--lamp);z-index:2}
`;
  return {init: init, show: show, home: home, camera: null,
          hint: "Drag a cover to put it somewhere else, or the board to move around. Point at a cover to see its strings."};
})();
