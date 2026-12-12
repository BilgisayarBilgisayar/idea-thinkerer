/* Look 1, Rooms: the map as a floor plan. Every part is a room, the parts inside it are rooms within it,
   and the whole plan is one picture you move over. Clicking a room walks into it: the camera glides
   until it fills the view, and the rooms inside grow readable. */
"use strict";
window.LOOK = (function () {
  const LEAF_W = 240, LEAF_H = 122, SMALL_W = 182, SMALL_H = 76, HEAD = [100, 86, 78], PAD = 22, GAP = 18;
  let A, cam, view, world, lines, L = {}, boxes = {}, labels = {}, bounds, cur = {at: "", part: ""}, linkset = [];
  let shape = 0, settling = 0;

  // ---------- the plan: rooms packed in columns, the shape closest to the space they go in
  function pack(items, aspect) {
    let best = null;
    for (let cols = 1; cols <= items.length; cols++) {
      const col = [];
      for (let c = 0; c < cols; c++) col.push({h: 0, w: 0, list: []});
      items.forEach(function (it) {
        let c = col[0];
        col.forEach(function (d) { if (d.h < c.h) c = d; });
        c.list.push(it); c.h += it.h + GAP; c.w = Math.max(c.w, it.w);
      });
      const W = col.reduce(function (t, c) { return t + c.w; }, 0) + GAP * (cols - 1);
      const H = Math.max.apply(null, col.map(function (c) { return c.h - GAP; }));
      const area = items.reduce(function (t, it) { return t + it.w * it.h; }, 0);
      const score = Math.abs(Math.log((W / H) / aspect)) + 1.4 * (1 - area / (W * H));
      if (!best || score < best.score) best = {score: score, w: W, h: H, col: col};
    }
    const pos = {};
    let x = 0;
    best.col.forEach(function (c) {
      let y = 0;
      c.list.forEach(function (it) { pos[it.id] = {x: x, y: y, w: c.w}; y += it.h + GAP; });
      x += c.w + GAP;
    });
    return {w: best.w, h: best.h, pos: pos};
  }
  function small(id) { return A.rel(id) >= 2; }     // a block inside a block: its name, and no more
  function measure(id) {
    const p = A.P[id];
    if (!A.opens(id)) {                 // a closed block: a main one has room for its name, line and what's inside
      const more = p.children.length ? 26 : 0;
      p._m = small(id) ? {w: SMALL_W, h: SMALL_H} : p.depth ? {w: LEAF_W, h: LEAF_H + more} : {w: 300, h: 140 + more};
      return p._m;
    }
    const items = p.children.map(function (c) { const m = measure(c); return {id: c, w: m.w, h: m.h}; });
    const pk = pack(items, 1.55), head = HEAD[Math.min(p.depth, 2)];
    p._m = {w: Math.max(pk.w + 2 * PAD, 320), h: pk.h + head + PAD, pk: pk, head: head};
    return p._m;
  }
  function place(id, x, y, w) {
    const p = A.P[id], m = p._m;
    L[id] = {x: x, y: y, w: w, h: m.h};
    if (!A.opens(id)) return;
    const ox = x + (w - m.pk.w) / 2, oy = y + m.head;
    p.children.forEach(function (c) { const q = m.pk.pos[c]; place(c, ox + q.x, oy + q.y, q.w); });
  }
  function layout() {
    L = {};
    const items = A.D.top.map(function (id) { const m = measure(id); return {id: id, w: m.w, h: m.h}; });
    const top = pack(items, Math.max(1.2, shape));
    A.D.top.forEach(function (id) { const q = top.pos[id]; place(id, q.x, q.y, q.w); });
    bounds = {x: 0, y: 0, w: top.w, h: top.h};
  }

  // ---------- drawing the rooms: a room you saw before keeps its place in the page and glides to its new one
  function draw() {
    if (!lines) {
      lines = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      lines.setAttribute("class", "lines");
      world.appendChild(lines);
    }
    const keep = {};
    walk(A.D.top);
    Object.keys(boxes).forEach(function (id) { if (!keep[id]) boxes[id].remove(); });
    boxes = keep;
    function walk(ids) {
      ids.forEach(function (id) {
        const p = A.P[id], r = L[id], open = A.opens(id), tiny = !open && small(id);
        const f = A.frac(p), n = A.count(p), hid = open ? 0 : p.children.length;
        let el = boxes[id];
        if (!el) {
          el = document.createElement("div");
          el.setAttribute("data-id", id);
          el.tabIndex = 0;
          el.setAttribute("role", "button");
          el.setAttribute("aria-label", p.name + (p.line ? ": " + p.line : ""));
          el.classList.add("born");
          world.insertBefore(el, lines);
        }
        el.className = "room d" + Math.min(p.depth, 2) + (open ? " box" : " leaf") + (tiny ? " small" : "") +
                       (el.classList.contains("born") ? " born" : "");
        el.style.cssText = "left:" + r.x + "px;top:" + r.y + "px;width:" + r.w + "px;height:" + r.h + "px;--h:" + p.hue;
        const html = '<div class="head"><h3>' + A.esc(p.name) + "</h3>" +
          (f === null ? "" : '<span class="pg">' + A.moon(f, p.depth ? 9 : 11) + (n && !tiny ? "<small>" + n + "</small>" : "") + "</span>") +
          "</div>" + (p.line && !tiny ? "<p>" + A.esc(p.line) + "</p>" : "") +
          (hid ? '<span class="more">' + (tiny ? "+" + hid : hid + (hid === 1 ? " part" : " parts") + " inside") + "</span>" : "");
        if (el._html !== html) { el.innerHTML = html; el._html = html; }
        keep[id] = el;
        if (open) walk(p.children);
      });
    }
    requestAnimationFrame(function () {   // new rooms fade in where they belong
      Object.keys(keep).forEach(function (id) { keep[id].classList.remove("born"); });
    });
  }

  // ---------- connections between the rooms you can see from where you are
  function ns(tag, attrs) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    return el;
  }
  function center(id) { const r = L[id]; return {x: r.x + r.w / 2, y: r.y + r.h / 2}; }
  function wire() {
    lines.innerHTML = "";
    Object.keys(labels).forEach(function (k) { labels[k].remove(); });
    labels = {};
    linkset = A.links(A.shown(cur.at)).map(function (l) {
      const a = center(l.a), b = center(l.b);
      const p0 = A.clip(L[l.a], a, b), p1 = A.clip(L[l.b], b, a);
      const dx = p1.x - p0.x, dy = p1.y - p0.y, len = Math.hypot(dx, dy) || 1;
      const c = {x: (p0.x + p1.x) / 2 - dy / len * len * .16, y: (p0.y + p1.y) / 2 + dx / len * len * .16};
      const g = ns("g", {"class": "wire", "data-k": l.a + ">" + l.b});
      g.appendChild(ns("path", {d: "M" + p0.x + " " + p0.y + "Q" + c.x + " " + c.y + " " + p1.x + " " + p1.y, "class": "w"}));
      g.appendChild(ns("path", {d: "M" + p0.x + " " + p0.y + "Q" + c.x + " " + c.y + " " + p1.x + " " + p1.y, "class": "hit"}));
      const head = ns("path", {"class": "arrow"});
      g.appendChild(head);
      lines.appendChild(g);
      const lb = document.createElement("div");
      lb.className = "lbl";
      lb.textContent = l.items.map(function (c) { return c.label; }).join("; ");
      const m = {x: .25 * p0.x + .5 * c.x + .25 * p1.x, y: .25 * p0.y + .5 * c.y + .25 * p1.y};
      lb.style.left = m.x + "px"; lb.style.top = m.y + "px";
      world.appendChild(lb);
      labels[l.a + ">" + l.b] = lb;
      g.addEventListener("mouseenter", function () { lb.classList.add("on"); g.classList.add("hot"); });
      g.addEventListener("mouseleave", function () { if (!g.classList.contains("mine")) { lb.classList.remove("on"); g.classList.remove("hot"); } });
      return {l: l, g: g, head: head, p1: p1, c: c, lb: lb};
    });
    mark();
    zoomed();
  }
  function mark() {                     // the wires of the part you opened stand out, with their labels
    const part = cur.part;
    world.classList.toggle("picked", !!part);
    linkset.forEach(function (w) {
      const mine = !!part && (w.l.a === part || w.l.b === part ||
        w.l.items.some(function (c) { return c.a === part || c.b === part; }));
      w.g.classList.toggle("mine", mine); w.g.classList.toggle("hot", mine); w.lb.classList.toggle("on", mine);
    });
  }
  function zoomed() {                   // arrows and labels keep their size on screen; small rooms say less
    const k = cam.k;
    world.style.setProperty("--inv", 1 / k);
    linkset.forEach(function (w) {
      const s = 9 / k, dx = w.p1.x - w.c.x, dy = w.p1.y - w.c.y, n = Math.hypot(dx, dy) || 1;
      const ux = dx / n, uy = dy / n;
      w.head.setAttribute("d", "M" + w.p1.x + " " + w.p1.y + "L" + (w.p1.x - ux * s - uy * s * .55) + " " + (w.p1.y - uy * s + ux * s * .55) +
                               "L" + (w.p1.x - ux * s + uy * s * .55) + " " + (w.p1.y - uy * s - ux * s * .55) + "z");
    });
    Object.keys(boxes).forEach(function (id) {
      const w = L[id].w * k;
      boxes[id].classList.toggle("s", w < 175);
      boxes[id].classList.toggle("xs", w < 84);
    });
  }

  // ---------- where you are
  function show(s, animate) {
    const glide = !!bounds && animate && !A.REDUCED;
    cur = s;
    if (!glide || !shape) {               // the plan takes the screen's shape, without the sheet, so opening one moves nothing
      const r = view.getBoundingClientRect();
      shape = r.width / Math.max(1, r.height - 112);
    }
    world.classList.toggle("glide", glide);
    if (glide) world.classList.add("moving");
    layout(); draw();
    clearTimeout(settling);
    settling = setTimeout(function () { world.classList.remove("glide", "moving"); }, glide ? 640 : 0);
    Object.keys(boxes).forEach(function (id) {
      const near = A.inside(id, s.at) || A.inside(s.at, id);
      boxes[id].classList.toggle("far", !!s.at && !near);
      boxes[id].classList.toggle("sel", id === s.part);
      boxes[id].classList.toggle("here", id === s.at);
    });
    wire();
    const box = s.at ? L[s.at] : bounds;
    cam.fly(cam.fit(box, 26, s.at ? 1.45 : 1.2), animate ? 780 : 0);
  }
  function home() { A.go({at: "", part: ""}); if (!cur.at && !cur.part) show(cur, true); }

  function init(api) {
    A = api;
    world = document.getElementById("world");
    view = document.getElementById("view");
    cam = A.Camera(view, world, {min: .18, max: 2.6});
    cam.onchange = function () { if (lines) zoomed(); };
    LOOK.camera = cam;
    world.addEventListener("click", function (e) {
      const r = e.target.closest(".room");
      if (!r) return;
      const id = r.getAttribute("data-id"), p = A.P[id];
      if (p.children.length) A.go({at: id, part: id === cur.at ? id : ""});   // walk in; click again to read about it
      else A.go({at: p.parent, part: id});
    });
    world.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.closest(".room")) { e.preventDefault(); e.target.click(); }
    });
    view.addEventListener("click", function (e) {
      if (!e.target.closest(".room") && cur.part) A.go({at: cur.at, part: ""});
    });
    const css = document.createElement("style");
    css.textContent = CSS;
    document.head.appendChild(css);
  }

  const CSS = `
.look-rooms .view{background:radial-gradient(ellipse at 30% 20%,color-mix(in srgb,var(--card) 60%,var(--side)),var(--side) 70%)}
.room{position:absolute;border-radius:26px;padding:16px 20px;cursor:pointer;overflow:hidden;
background:color-mix(in srgb,var(--h) 11%,var(--card));border:1.5px solid color-mix(in srgb,var(--h) 42%,transparent);
transition:opacity .5s,border-color .2s,background .2s,box-shadow .3s}
.room.d1{border-radius:20px;padding:13px 16px;background:color-mix(in srgb,var(--h) 18%,var(--card2))}
.room.d2{border-radius:16px;padding:11px 14px;background:color-mix(in srgb,var(--h) 27%,var(--card2))}
.room:hover{border-color:var(--h)}
.room .head{display:flex;justify-content:space-between;align-items:flex-start;gap:10px}
.room h3{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-weight:600;font-size:29px;line-height:1.05}
.room.d1 h3{font-size:21px}.room.d2 h3{font-size:18px}
.room p{font-family:"Sitka Text",Georgia,serif;font-size:14.5px;line-height:1.38;color:var(--mist);margin:6px 0 0;max-width:46ch;
display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.room.leaf p{-webkit-line-clamp:3}
.room .pg{display:flex;align-items:center;gap:6px;flex:none;font-size:12.5px;color:var(--mist);font-variant-numeric:tabular-nums}
.room.s p,.room.s .pg small{display:none}.room.xs .head{visibility:hidden}
.glide .room{transition:opacity .5s,border-color .2s,background .2s,box-shadow .3s,left .55s cubic-bezier(.3,.7,.2,1),
top .55s cubic-bezier(.3,.7,.2,1),width .55s cubic-bezier(.3,.7,.2,1),height .55s cubic-bezier(.3,.7,.2,1)}
.room.born{opacity:0}
.room.small{border-radius:14px;padding:10px 13px}
.room.small h3{font-size:16.5px;line-height:1.12;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.room .more{display:block;margin-top:6px;font-size:12.5px;color:var(--mist)}
.room.small .more{position:absolute;right:11px;bottom:7px;margin:0;font-size:12px}
.room.xs .more{display:none}
.lines{z-index:2;transition:opacity .25s}.lbl{z-index:3}
.moving .lines,.moving .lbl{opacity:0!important}
.room.far{opacity:.3}
.room.here{border-color:var(--h)}
.room.sel{border-color:var(--lamp);box-shadow:0 0 0 1px var(--lamp),0 0 28px color-mix(in srgb,var(--lamp) 35%,transparent)}
.lines{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.wire{pointer-events:auto}
.wire .w{fill:none;stroke:var(--string);stroke-width:1.5;opacity:.34;vector-effect:non-scaling-stroke;transition:stroke .2s,opacity .2s}
.wire .hit{fill:none;stroke:transparent;stroke-width:14;vector-effect:non-scaling-stroke;cursor:help}
.wire .arrow{fill:var(--string);opacity:.45}
.picked .wire:not(.hot) .w{opacity:.13}.picked .wire:not(.hot) .arrow{opacity:.18}
.wire.hot .w{stroke:var(--lamp);opacity:1;stroke-width:2.2}.wire.hot .arrow{fill:var(--lamp);opacity:1}
.lbl{position:absolute;transform:translate(-50%,-50%) scale(var(--inv,1));white-space:nowrap;max-width:none;pointer-events:none;
font-size:12.5px;background:var(--card);color:var(--text);border:1px solid color-mix(in srgb,var(--lamp) 60%,transparent);
border-radius:999px;padding:3px 10px;opacity:0;transition:opacity .2s}
.lbl.on{opacity:1}
`;
  return {init: init, show: show, home: home, camera: null};
})();
