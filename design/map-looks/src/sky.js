/* Look 3, Night sky: where you are is a moon in the middle, and the parts inside it go round it, each a
   moon lit as far as it's built. A part with parts of its own wears a ring. Click a moon to bring it to
   the middle, and its own parts come out around it; the parts it works with elsewhere wait at the edge.
   While you're away from the map, the moons drift slowly round. */
"use strict";
window.LOOK = (function () {
  const RC = 64, TURN = 420;              // the middle moon's radius; seconds for one slow turn
  let A, cam, view, world, svg, stars, bodies = {}, place = {}, wires = [], cur = {at: null, part: ""}, built = false;
  let spin = 0, idle = true, busy = false, last = 0, RX = 300, RY = 230, drawn = 0;
  const GX = 160, GY = 120;               // how far beyond the ring the parts outside wait

  function radius(id) { return 25 + 6 * Math.min(A.size(id) - 1, 4); }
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
  function orbit(lv) {                   // where each moon is, at the current turn of the sky
    const p = {}, n = lv.nodes.length;
    RX = Math.max(300, n * 58); RY = Math.max(230, n * 34);   // a wide oval, like an orbit seen at a slant
    lv.nodes.forEach(function (id, i) {
      const a = -Math.PI / 2 + spin + i * 2 * Math.PI / n;
      p[id] = {x: Math.cos(a) * RX, y: Math.sin(a) * RY, a: a, r: radius(id)};
    });
    const ghosts = {};
    lv.outer.forEach(function (l) {
      const g = p[l.a] ? l.b : l.a, mate = p[l.a] ? l.a : l.b;
      (ghosts[g] = ghosts[g] || []).push(p[mate].a);
    });
    Object.keys(ghosts).forEach(function (g, i) {
      const as = ghosts[g], a = Math.atan2(as.reduce(function (s, v) { return s + Math.sin(v); }, 0),
                                           as.reduce(function (s, v) { return s + Math.cos(v); }, 0)) + (i % 2 ? .16 : -.16);
      p[g] = {x: Math.cos(a) * (RX + GX), y: Math.sin(a) * (RY + GY), a: a, r: 13, ghost: true};
    });
    return p;
  }

  // ---------- drawing a sky
  function body(id, at) {
    const center = id === at, p = id ? A.P[id] : null, el = document.createElement("div");
    const r = center ? RC : place[id].r, f = A.frac(p);
    el.className = "body" + (center ? " center" : "") + (place[id] && place[id].ghost ? " ghost" : "") + (p && p.children.length ? " ringed" : "") +
                   (p && !center && place[id] && !place[id].ghost && A.opens(id) ? " open" : "");
    el.setAttribute("data-id", id);
    el.tabIndex = 0;
    el.setAttribute("role", "button");
    el.setAttribute("aria-label", p ? p.name : A.D.title);
    el.style.setProperty("--h", p ? p.own : "var(--lamp)");
    el.style.setProperty("--r", r + "px");
    const open = !!p && !center && !place[id].ghost && A.opens(id);   // the slider lets you see inside it
    const sub = center ? (A.count(p) ? A.count(p) + " steps built" : "") :
      place[id].ghost ? "in " + (p.parent ? A.P[p.parent].name : A.D.title) :
      open ? "" :
      p.children.length ? p.children.length + (p.children.length === 1 ? " part" : " parts") + " inside" :
      A.count(p) ? A.count(p) + " steps" : "";
    el.innerHTML = (p && p.children.length && !open && !center && !place[id].ghost ? '<span class="ring"></span>' : "") +
      (open ? satellites(id, r) : "") +
      '<span class="orb">' + A.moon(f === null ? null : f, r) + "</span>" +
      '<span class="lab"><span class="name">' + A.esc(p ? p.name : A.D.title) + "</span>" +
      (center && (p ? p.line : A.D.build) ? '<span class="say">' + A.esc(p ? p.line : A.D.build) + "</span>" : "") +
      (open ? '<span class="kids">' + names(id) + "</span>" : "") +
      (sub ? '<span class="sub">' + A.esc(sub) + "</span>" : "") + "</span>";
    return el;
  }
  function satellites(id, r) {           // its own parts circle it, small moons lit as far as they're built
    const kids = A.P[id].children, n = kids.length;
    return kids.map(function (c, i) {
      const a = (-90 + i * 360 / n + (n === 2 ? 90 : 0)) * Math.PI / 180, q = A.P[c], d = r + 17;
      return '<span class="sat" style="left:' + (Math.cos(a) * d).toFixed(1) + "px;top:" + (Math.sin(a) * d).toFixed(1) +
             "px;--h:" + q.own + '" title="' + A.esc(q.name) + '">' + A.moon(A.frac(q), A.opens(c) ? 7.5 : 6) + "</span>";
    }).join("");
  }
  function names(id) {                   // and their names under it; a part that opens too lists its own
    return A.P[id].children.map(function (c) {
      return A.esc(A.P[c].name) + (A.opens(c) ? " <i>(" + names(c) + ")</i>" : "");
    }).join('<i> · </i>');
  }
  function build(at) {
    const lv = level(at);
    place = orbit(lv);
    place[at] = {x: 0, y: 0, r: RC};
    world.innerHTML = "";
    bodies = {};
    svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("class", "sky-lines");
    world.appendChild(svg);
    const ring = ns("ellipse", {cx: 0, cy: 0, rx: RX, ry: RY, "class": "track"});
    svg.appendChild(ring);
    wires = lv.inner.concat(lv.outer).map(function (l) {
      const w = {l: l, ghost: !!(place[l.a].ghost || place[l.b].ghost)};
      w.line = ns("path", {"class": "ln" + (w.ghost ? " out" : "")});
      svg.appendChild(w.line);
      w.lb = document.createElement("div");
      w.lb.className = "say-line";
      w.lb.textContent = l.items.map(function (c) { return c.label; }).join("; ");
      world.appendChild(w.lb);
      return w;
    });
    [at].concat(Object.keys(place).filter(function (id) { return id !== at; })).forEach(function (id) {
      const el = body(id, at);
      world.appendChild(el);
      bodies[id] = el;
    });
    move();
    built = true;
  }
  function ns(tag, attrs) {
    const el = document.createElementNS("http://www.w3.org/2000/svg", tag);
    Object.keys(attrs).forEach(function (k) { el.setAttribute(k, attrs[k]); });
    return el;
  }
  function move() {                      // put every moon and line where the sky has turned to
    Object.keys(bodies).forEach(function (id) {
      bodies[id].style.left = place[id].x + "px";
      bodies[id].style.top = place[id].y + "px";
    });
    wires.forEach(function (w) {
      const a = place[w.l.a], b = place[w.l.b], dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy) || 1;
      const p0 = {x: a.x + dx / d * (a.r + 7), y: a.y + dy / d * (a.r + 7)};
      const p1 = {x: b.x - dx / d * (b.r + 9), y: b.y - dy / d * (b.r + 9)};
      const bend = w.l.a < w.l.b ? .08 : -.08;   // two lines between the same moons bow apart
      const c = {x: (p0.x + p1.x) / 2 - dy * bend, y: (p0.y + p1.y) / 2 + dx * bend};
      const ux = (p1.x - c.x), uy = (p1.y - c.y), n = Math.hypot(ux, uy) || 1, s = 8;
      const hx = ux / n, hy = uy / n;
      w.line.setAttribute("d", "M" + p0.x + " " + p0.y + "Q" + c.x + " " + c.y + " " + p1.x + " " + p1.y +
        "M" + (p1.x - hx * s - hy * s * .5) + " " + (p1.y - hy * s + hx * s * .5) + "L" + p1.x + " " + p1.y +
        "L" + (p1.x - hx * s + hy * s * .5) + " " + (p1.y - hy * s - hx * s * .5));
      w.lb.style.left = (.25 * p0.x + .5 * c.x + .25 * p1.x) + "px";
      w.lb.style.top = (.25 * p0.y + .5 * c.y + .25 * p1.y) + "px";
    });
  }
  function select(id) {
    Object.keys(bodies).forEach(function (k) { bodies[k].classList.toggle("sel", k === id && k !== cur.at); });
    hot(id);
  }
  function hot(id) {
    wires.forEach(function (w) {
      const on = !!id && (w.l.a === id || w.l.b === id);
      w.line.classList.toggle("hot", on); w.lb.classList.toggle("on", on);
    });
  }
  function fit(animate) {
    const ghosts = Object.keys(place).some(function (id) { return place[id].ghost; });
    const ox = RX + (ghosts ? GX + 80 : 90), oy = RY + (ghosts ? GY + 30 : 50);
    cam.fly(cam.fit({x: -ox, y: -oy, w: 2 * ox, h: 2 * oy + 70}, 12, 1.4), animate ? 650 : 0);
  }

  // ---------- the sky turning, only while nobody is using it
  function tick() {
    const now = performance.now();
    if (idle && !busy && !cur.part && !A.REDUCED && built) {
      const dt = last ? Math.max(0, Math.min(.1, (now - last) / 1000)) : 0;
      spin += dt * 2 * Math.PI / TURN;
      const lv = level(cur.at);
      const p = orbit(lv);
      Object.keys(p).forEach(function (id) { place[id] = p[id]; });
      move();
    }
    last = now;
    requestAnimationFrame(tick);
  }

  // ---------- moving between skies
  function anim(el, frames, opts) {
    if (A.REDUCED || !el.animate) return Promise.resolve();
    return el.animate(frames, Object.assign({easing: "cubic-bezier(.3,.7,.2,1)", fill: "backwards"}, opts)).finished.catch(function () {});
  }
  function show(s, animate) {
    const prev = cur, deep = drawn !== A.depth();
    cur = s;
    drawn = A.depth();
    if (built && animate && s.at === prev.at && deep) {   // the slider moved: the moons open where they are
      build(s.at); select(s.part);
      Object.keys(bodies).forEach(function (id) { anim(bodies[id], [{opacity: .35}, {opacity: 1}], {duration: 380}); });
      return;
    }
    if (built && animate && s.at === prev.at) { select(s.part); fit(true); return; }
    if (!built || !animate || A.REDUCED) { build(s.at); fit(false); select(s.part); return; }
    busy = true;
    const deeper = s.at && A.inside(s.at, prev.at || "") && A.P[s.at].parent === (prev.at || "");
    const upward = prev.at && A.P[prev.at].parent === s.at;
    const outs = [];
    Object.keys(bodies).forEach(function (id) {
      const el = bodies[id], q = place[id];
      if (deeper && id === s.at) {          // the moon you picked glides to the middle and grows
        const k = RC / q.r;
        outs.push(anim(el, [{transform: "none"}, {transform: "translate(" + -q.x + "px," + -q.y + "px) scale(" + k + ")"}], {duration: 620, fill: "forwards"}));
      } else if (upward && id === prev.at) { // the middle moon shrinks away as you step out
        outs.push(anim(el, [{transform: "none", opacity: 1}, {transform: "scale(.4)", opacity: 0}], {duration: 380, delay: 200, fill: "forwards"}));
      } else if (upward) {                   // its parts fall back into it
        outs.push(anim(el, [{transform: "none", opacity: 1}, {transform: "translate(" + -q.x + "px," + -q.y + "px) scale(.2)", opacity: 0}], {duration: 380, fill: "forwards"}));
      } else {                               // everything else drifts off
        outs.push(anim(el, [{transform: "none", opacity: 1}, {transform: "translate(" + q.x * .35 + "px," + q.y * .35 + "px) scale(.85)", opacity: 0}], {duration: 380, fill: "forwards"}));
      }
    });
    outs.push(anim(svg, [{opacity: 1}, {opacity: 0}], {duration: 220, fill: "forwards"}));
    wires.forEach(function (w) { outs.push(anim(w.lb, [{opacity: 1}, {opacity: 0}], {duration: 200, fill: "forwards"})); });
    Promise.all(outs).then(function () {
      build(s.at); fit(false); select(s.part);
      const ids = Object.keys(bodies).filter(function (id) { return id !== s.at; });
      if (upward && bodies[prev.at]) {       // the moon you were in goes back to its place in the ring
        const q = place[prev.at], k = RC / q.r;
        anim(bodies[prev.at], [{transform: "translate(" + -q.x + "px," + -q.y + "px) scale(" + k + ")"}, {transform: "none"}], {duration: 620});
        anim(bodies[s.at], [{transform: "scale(.5)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 520});
      }
      ids.forEach(function (id, n) {
        if (upward && id === prev.at) return;
        const q = place[id];
        if (upward) anim(bodies[id], [{transform: "translate(" + q.x * .4 + "px," + q.y * .4 + "px)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 560, delay: 120 + n * 30});
        else anim(bodies[id], [{transform: "translate(" + -q.x + "px," + -q.y + "px) scale(.2)", opacity: 0}, {transform: "none", opacity: 1}], {duration: 640, delay: 40 + n * 45});
      });
      anim(svg, [{opacity: 0}, {opacity: 1}], {duration: 500, delay: 420});
      wires.forEach(function (w) { anim(w.lb, [{opacity: 0}, {opacity: 1}], {duration: 400, delay: 420}); });
      setTimeout(function () { busy = false; }, 700);
    });
  }
  function home() {
    if (!cur.at && !cur.part) { fit(true); return; }
    A.go({at: "", part: ""});
  }

  function starfield() {                 // a still sky behind it all; it shifts a little as you move
    const r = view.getBoundingClientRect(), w = r.width + 400, h = r.height + 400;
    let seed = 7, out = "";
    const rnd = function () { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
    for (let i = 0; i < 170; i++) {
      out += '<circle cx="' + (rnd() * w).toFixed(1) + '" cy="' + (rnd() * h).toFixed(1) + '" r="' + (.5 + rnd() * rnd() * 1.4).toFixed(2) +
             '" opacity="' + (.25 + rnd() * .6).toFixed(2) + '"/>';
    }
    stars.setAttribute("viewBox", "0 0 " + w + " " + h);
    stars.setAttribute("width", w); stars.setAttribute("height", h);
    stars.innerHTML = out;
  }

  function init(api) {
    A = api;
    view = document.getElementById("view");
    world = document.getElementById("world");
    stars = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    stars.setAttribute("class", "stars");
    stars.setAttribute("aria-hidden", "true");
    view.insertBefore(stars, world);
    starfield();
    cam = A.Camera(view, world, {min: .3, max: 2.2});
    cam.onchange = function (c) {
      stars.style.transform = "translate(" + ((c.x * .05) % 200 - 200) + "px," + ((c.y * .05) % 200 - 200) + "px)";
      world.style.setProperty("--inv", 1 / c.k);       // names stay readable when you zoom out
    };
    LOOK.camera = cam;
    view.addEventListener("pointerenter", function () { idle = false; });
    view.addEventListener("pointerleave", function () { idle = true; last = 0; });
    world.addEventListener("click", function (e) {
      const el = e.target.closest(".body");
      if (!el) return;
      const id = el.getAttribute("data-id");
      if (id === cur.at) { if (id) A.go({at: cur.at, part: id}); return; }
      const p = A.P[id];
      if (el.classList.contains("ghost")) A.go({at: p.parent, part: id});
      else if (p.children.length) A.go({at: id, part: ""});
      else A.go({at: cur.at, part: id});
    });
    world.addEventListener("pointerover", function (e) {
      const el = e.target.closest(".body");
      if (el && !cur.part) hot(el.getAttribute("data-id"));
    });
    world.addEventListener("pointerout", function (e) {
      const el = e.target.closest(".body");
      if (el && !cur.part && !el.contains(e.relatedTarget)) hot("");
    });
    world.addEventListener("keydown", function (e) {
      if ((e.key === "Enter" || e.key === " ") && e.target.classList.contains("body")) { e.preventDefault(); e.target.click(); }
    });
    view.addEventListener("click", function (e) {
      if (!e.target.closest(".body") && cur.part) A.go({at: cur.at, part: ""});
    });
    const css = document.createElement("style");
    css.textContent = CSS;
    document.head.appendChild(css);
    requestAnimationFrame(tick);
  }

  const CSS = `
.look-sky .view{background:radial-gradient(ellipse at 50% 45%,var(--sky2),var(--sky1) 75%)}
.stars{position:absolute;left:0;top:0;fill:var(--star);pointer-events:none}
:root.day .stars{opacity:.35}
.sky-lines{position:absolute;left:0;top:0;width:1px;height:1px;overflow:visible;pointer-events:none}
.sky-lines .track{fill:none;stroke:var(--line);stroke-width:1.2;stroke-dasharray:2 7}
.sky-lines .ln{fill:none;stroke:var(--star);stroke-width:1.3;opacity:.4;stroke-linecap:round;stroke-linejoin:round;transition:stroke .2s,opacity .2s}
.sky-lines .ln.out{stroke-dasharray:3 6;opacity:.3}
.sky-lines .ln.hot{stroke:var(--lamp);opacity:1;stroke-width:2}
.body{position:absolute;width:0;height:0;cursor:pointer;transform-origin:0 0}
.body .orb{position:absolute;left:calc(-1 * var(--r) - 1.5px);top:calc(-1 * var(--r) - 1.5px);border-radius:50%;
filter:drop-shadow(0 0 14px color-mix(in srgb,var(--h) 55%,transparent));transition:filter .25s,transform .25s}
.body .orb svg{display:block}
.body .moon .disc{fill:color-mix(in srgb,var(--h) 16%,var(--side));stroke:var(--h);stroke-width:1.6}
.body .moon .lit{fill:var(--moon-lit)}
.body .moon.none .disc{fill:color-mix(in srgb,var(--h) 6%,var(--side));stroke-dasharray:3 4}
.body:hover .orb{transform:scale(1.08);filter:drop-shadow(0 0 22px color-mix(in srgb,var(--h) 80%,transparent))}
.body .ring{position:absolute;left:calc(-1 * var(--r) - 15px);top:calc(-.3 * var(--r) - 5px);width:calc(2 * var(--r) + 30px);
height:calc(.6 * var(--r) + 10px);border:1.6px solid color-mix(in srgb,var(--h) 75%,transparent);border-radius:50%;transform:rotate(-16deg);
pointer-events:none}
.body .lab{position:absolute;top:calc(var(--r) + 8px);left:0;transform:translateX(-50%);display:flex;flex-direction:column;
align-items:center;text-align:center;pointer-events:none}
.body .name{white-space:nowrap;font-family:"Sitka Heading",Georgia,serif;font-size:max(17px,calc(12.5px * var(--inv,1)));
font-weight:600;line-height:1.2;color:var(--text);text-shadow:0 1px 8px var(--side)}
.body .sub{white-space:nowrap;font-size:max(12px,calc(10px * var(--inv,1)));color:var(--mist);margin-top:1px}
.body.center .name{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-size:max(31px,calc(19px * var(--inv,1)))}
.body.center .say{width:max(330px,calc(240px * var(--inv,1)));font-family:"Sitka Text",Georgia,serif;
font-size:max(14.5px,calc(11.5px * var(--inv,1)));line-height:1.4;color:var(--mist);margin-top:3px}
.body.center .sub{margin-top:6px}
.body.center::before{content:"";position:absolute;left:-230px;top:-140px;width:460px;height:400px;pointer-events:none;
background:radial-gradient(closest-side,var(--sky2) 62%,transparent)}
.body.center .orb{filter:drop-shadow(0 0 30px color-mix(in srgb,var(--h) 50%,transparent))}
.body.ghost .orb{filter:none;opacity:.7}.body.ghost .name{font-size:max(14px,calc(11px * var(--inv,1)));color:var(--mist);font-weight:500}
.body.ghost .sub{color:var(--dim)}
.body.sel .orb{filter:drop-shadow(0 0 6px var(--lamp)) drop-shadow(0 0 22px color-mix(in srgb,var(--lamp) 70%,transparent))}
.body.sel .name{color:var(--lamptext)}
.body .sat{position:absolute;transform:translate(-50%,-50%);pointer-events:none;line-height:0;
filter:drop-shadow(0 0 5px color-mix(in srgb,var(--h) 70%,transparent))}
.body .sat .moon .disc{fill:color-mix(in srgb,var(--h) 24%,var(--side));stroke:var(--h);stroke-width:1.3}
.body.open .lab{top:calc(var(--r) + 29px)}
.body .kids{width:max-content;max-width:max(240px,calc(200px * var(--inv,1)));white-space:normal;margin-top:3px;
font-size:max(12px,calc(10px * var(--inv,1)));line-height:1.35;color:var(--mist);text-align:center;text-shadow:0 1px 6px var(--side)}
.body .kids i{font-style:normal;color:var(--dim)}
.say-line{position:absolute;transform:translate(-50%,-50%);white-space:nowrap;font-size:max(12.5px,calc(12px * var(--inv,1)));color:var(--text);background:var(--card);
border:1px solid color-mix(in srgb,var(--lamp) 60%,transparent);border-radius:999px;padding:2px 9px;opacity:0;pointer-events:none;transition:opacity .2s}
.say-line.on{opacity:1}
`;
  return {init: init, show: show, home: home, camera: null,
          hint: "Click a moon to bring it to the middle; point at one to see what it works with. Esc goes back."};
})();
