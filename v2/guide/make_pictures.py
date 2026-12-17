"""Pictures of v2's pages for v2\\GUIDE.md: static mock pages with made-up content, in the look the
user picked for the app (design\\DESIGN.md, look 4, night theme), photographed with headless Edge
through v1's own shots.take (no script, nothing from outside the page).

Run from the worktree: python v2\\guide\\make_pictures.py
Writes v2\\guide\\pages\\<page>.html and v2\\guide\\pictures\\<page>.png.
These are pictures for a decision, not v2's code: v2's pages are built after the guide is approved,
and get their own three looks at the end (V2-PROMPT.md section 6, step 6).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                       # the worktree
sys.path.insert(0, str(ROOT / "runner"))
import shots                                    # noqa: E402  (v1's photographer, read-only use)

CSS = """
:root{--bg:#131D33;--side:#0E1629;--card:#192540;--card2:#1F2C4A;--text:#E8ECF4;--mist:#9AA6BE;
--dim:#6E7B95;--lamp:#F2C46D;--tide:#7FCFC6;--bad:#FF968B;--line:#2A3858}
*{box-sizing:border-box}
html,body{margin:0;background:var(--bg);color:var(--text);font:15px/1.45 "Segoe UI Variable Text","Segoe UI",sans-serif}
.serif{font-family:Sitka,"Sitka Text",Georgia,serif}
a{color:var(--tide);text-decoration:underline;text-underline-offset:2px}
.frame{display:flex;gap:28px;padding:14px 28px 28px 14px;min-height:100vh}
.side{width:278px;flex:none;background:var(--side);border-radius:26px;padding:18px 18px 20px;align-self:flex-start}
.brand{display:flex;align-items:center;gap:10px;margin:4px 2px 18px}
.bulb{width:34px;height:34px;border-radius:10px;background:var(--lamp);display:grid;place-items:center}
.brand b{font:italic 600 20px Sitka,Georgia,serif}
.menu a{display:flex;justify-content:space-between;align-items:center;color:var(--text);text-decoration:none;
padding:9px 12px;border-radius:14px;margin:2px 0}
.menu a.on{background:var(--card2)}
.count{background:var(--lamp);color:#1b1b1b;border-radius:999px;font-size:12px;font-weight:700;min-width:22px;height:22px;display:grid;place-items:center;padding:0 6px}
.hr{height:1px;background:var(--line);margin:16px 0}
.row{display:flex;justify-content:space-between;align-items:baseline}
.big{font:600 26px Sitka,Georgia,serif}
.small{font-size:13px;color:var(--mist)}
.tiny{font-size:12px;color:var(--dim)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.chip{border:1px solid var(--line);border-radius:999px;padding:3px 10px;font-size:12px;color:var(--mist)}
.chip.lamp{border-color:var(--lamp);color:var(--lamp)}
.chip.tide{border-color:var(--tide);color:var(--tide)}
.chip.bad{border-color:var(--bad);color:var(--bad)}
.week div{display:flex;gap:12px;font-size:13px;line-height:20px}
.week .p{width:52px;color:var(--mist);font-family:Sitka,Georgia,serif}
.week .pace .p,.week .pace span{color:var(--lamp);font-weight:600}
.week .open .p,.week .open span{color:var(--tide)}
.week .used .p,.week .used span{color:var(--text);font-weight:600}
.now{margin-top:6px}
.btn{display:inline-block;border-radius:999px;padding:8px 16px;font-size:14px;font-weight:600;border:1px solid var(--line);color:var(--text);background:transparent;text-decoration:none}
.btn.main{background:var(--lamp);color:#1b1b1b;border-color:var(--lamp)}
.btn.tide{border-color:var(--tide);color:var(--tide)}
.btn.sm{padding:5px 12px;font-size:13px}
.page{flex:1;min-width:0}
h1{font:600 50px/1.1 Sitka,Georgia,serif;margin:10px 0 18px}
h2{font:600 24px Sitka,Georgia,serif;margin:0 0 12px}
h3{font:600 18px Sitka,Georgia,serif;margin:0 0 8px}
.card{background:var(--card);border-radius:22px;padding:18px 20px}
.card2{background:var(--card2);border-radius:16px;padding:12px 14px}
.grid3{display:grid;grid-template-columns:1fr 1.25fr 1fr;gap:24px}
.col{border-top:2px solid var(--line);padding-top:14px}
.col.lamp{border-color:var(--lamp)}.col.tide{border-color:var(--tide)}
.ask{display:flex;gap:12px;align-items:flex-start;background:var(--card);border-radius:16px;padding:12px 14px;margin-bottom:10px;border-left:4px solid var(--lamp)}
.ask.urgent{border-left-color:var(--bad)}
.ask .what{flex:1}
.ask .app{font-size:12px;color:var(--mist)}
.dot{width:12px;height:12px;border-radius:50%;flex:none;margin-top:5px}
.list div{display:flex;gap:12px;padding:6px 0;font-size:14px}
.list .t{width:44px;color:var(--mist);flex:none}
.input{border:1px solid var(--line);border-radius:22px;padding:14px 16px;color:var(--dim);font:italic 16px Sitka,Georgia,serif;display:flex;justify-content:space-between;align-items:center;gap:12px;background:var(--card)}
.sky{position:relative;height:150px;border-radius:22px;overflow:hidden;
background:linear-gradient(90deg,#3c5b8f 0%,#40639a 35%,#7a6a8f 52%,#c77d55 56%,#1a2440 60%,#0b1226 100%);margin-bottom:22px}
.sky .win{position:absolute;left:37%;right:25%;top:26px;height:96px;border:1.5px dashed rgba(255,255,255,.5);border-bottom:0;border-radius:6px 6px 0 0}
.sky .zone{position:absolute;left:55%;width:6%;top:46px;bottom:28px;background:linear-gradient(#7FCFC6aa,#7FCFC622)}
.sky .nowline{position:absolute;left:53%;top:0;bottom:28px;width:2px;background:var(--lamp)}
.sky .lbl{position:absolute;background:#0E1629cc;border-radius:8px;padding:2px 8px;font-size:12px;font-weight:600}
.sky .axis{position:absolute;left:0;right:0;bottom:0;height:28px;background:#0E1629aa;display:flex;justify-content:space-around;font-size:12px;color:var(--mist);align-items:center}
.dock{display:flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;font-size:13px}
.dock span{padding:5px 12px;border-radius:999px;color:var(--mist)}
.dock span.on{background:var(--card2);color:var(--text)}
.head{display:flex;justify-content:space-between;align-items:center}
.cover{border-radius:26px;padding:26px 30px;position:relative;overflow:hidden;color:#fff}
.cover h1{color:#fff;margin:4px 0 8px}
.cover .line{font:17px/1.5 Sitka,Georgia,serif;max-width:640px;opacity:.95}
.cover .art{position:absolute;right:30px;top:22px;opacity:.95}
.cover .chip{border-color:rgba(255,255,255,.55);color:#fff}
.cobalt{background:#2F4FD8}.tangerine{background:#E0702E}.mint{background:#1A9E7E}.grape{background:#7448C8}
.sun{background:#E9B321;color:#1b1b1b}.pink{background:#E05A8C}.sky2{background:#3D8FD6}.lime{background:#86B52B}
.tabs{display:inline-flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;margin:18px 0}
.tabs span{padding:8px 16px;border-radius:999px;color:var(--mist);font-size:14px}
.tabs span.on{background:var(--card2);color:var(--text)}
.strip{display:flex;gap:14px;align-items:stretch;margin-top:18px}
.strip .card2{flex:1;border-left:4px solid var(--tide)}
.strip .card2.run{border-left-color:var(--lamp)}
.msg{max-width:640px;border-radius:18px;padding:12px 16px;margin-bottom:12px;font:16px/1.5 Sitka,Georgia,serif}
.msg .who{font:12px "Segoe UI Variable Text","Segoe UI",sans-serif;color:var(--mist);margin-bottom:4px}
.msg.you{background:#2F4FD8;margin-left:auto}
.msg.you .who{color:#cfd8ff}
.msg.claude{background:var(--card)}
.msg.reply{border:1.5px solid var(--lamp)}
.tag{display:inline-block;background:#F2C46D33;color:var(--lamp);border-radius:8px;padding:1px 8px;font:600 13px "Segoe UI Variable Text","Segoe UI",sans-serif;margin:6px 0 2px}
.two{display:grid;grid-template-columns:1fr 330px;gap:24px;align-items:start}
.steps div{display:flex;gap:10px;padding:5px 0;font-size:14px;align-items:center}
.tick{width:18px;height:18px;border-radius:50%;border:1.5px solid var(--dim);flex:none;display:grid;place-items:center;font-size:11px}
.tick.done{background:var(--tide);border-color:var(--tide);color:#0E1629}
.tick.nowx{border-color:var(--lamp);box-shadow:0 0 0 3px #F2C46D44}
.track{display:flex;justify-content:space-between;margin:8px 0 20px;position:relative}
.track:before{content:"";position:absolute;left:20px;right:20px;top:11px;height:1px;background:var(--line)}
.track > div{text-align:center;position:relative;font-size:13px;width:110px}
.moon{width:24px;height:24px;border-radius:50%;margin:0 auto 6px;border:1.5px solid var(--mist);background:var(--bg)}
.moon.full{background:#F5E3B0;border-color:#F5E3B0}
.moon.half{background:linear-gradient(90deg,var(--bg) 50%,#F5E3B0 50%)}
.moon.cur{box-shadow:0 0 0 5px #F2C46D33;border-color:var(--lamp)}
.track .cur{color:var(--lamp);font-weight:600}
.cov{border-radius:22px;aspect-ratio:4/5;padding:16px;position:relative;overflow:hidden;color:#fff;display:flex;flex-direction:column;justify-content:flex-end}
.cov h3{color:#fff;font-size:22px;margin:0 0 4px}
.cov .s{font-size:13px;opacity:.92}
.cov .ic{position:absolute;right:-10px;top:-6px;opacity:.35}
.covers{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-bottom:26px}
.covers.small{grid-template-columns:repeat(6,1fr)}
.covers.small .cov{aspect-ratio:1/1}
.covers.small .cov h3{font-size:17px}
.covers.three{grid-template-columns:repeat(3,1fr)}
.covers.three .cov{aspect-ratio:4/3}
.dots{display:flex;gap:3px;margin-top:8px;flex-wrap:wrap}
.dots i{width:7px;height:7px;border-radius:50%;background:rgba(255,255,255,.35)}
.dots i.d{background:#fff}
.badge{position:absolute;left:14px;top:14px;background:var(--lamp);color:#1b1b1b;border-radius:999px;font-size:12px;font-weight:700;padding:3px 10px}
.mapbox{display:flex;gap:16px;align-items:center;margin:8px 0 18px}
.part{border-radius:16px;padding:12px;flex:1;min-width:0;font-size:13px;color:#fff}
.part b{display:block;font:600 16px Sitka,Georgia,serif;margin-bottom:2px}
.arrow{color:var(--mist);font-size:20px}
.fold{border-top:1px solid var(--line);padding:10px 0;color:var(--mist);font-size:14px}
.picker{display:grid;grid-template-columns:1fr 330px;gap:22px}
.stage{background:var(--card);border-radius:22px;padding:18px;position:relative}
.shot{border-radius:14px;overflow:hidden;height:470px;background:#1a120c;position:relative}
.nav{position:absolute;top:50%;width:46px;height:46px;border-radius:50%;background:#0E1629dd;display:grid;place-items:center;font-size:24px;color:var(--text);transform:translateY(-50%)}
.thumbs{display:flex;gap:12px;margin-top:14px}
.thumb{flex:1;height:84px;border-radius:12px;border:2px solid transparent;overflow:hidden;position:relative}
.thumb.on{border-color:var(--lamp)}
.thumb span{position:absolute;left:8px;bottom:6px;font-size:12px;background:#0E1629cc;border-radius:6px;padding:1px 6px}
.box{border:1px solid var(--line);border-radius:14px;padding:10px 12px;color:var(--dim);font:italic 14px Sitka,Georgia,serif;min-height:70px;background:var(--card2)}
.check{display:flex;gap:10px;align-items:center;font-size:14px;margin:10px 0}
.sq{width:20px;height:20px;border-radius:6px;border:1.5px solid var(--mist);display:grid;place-items:center;font-size:13px}
.sq.on{background:var(--lamp);border-color:var(--lamp);color:#1b1b1b}
.pop{background:var(--card2);border-radius:18px;padding:14px;margin-top:12px;border:1px solid var(--lamp)}
.opt{background:var(--card);border-radius:14px;padding:10px 12px;margin-top:8px}
.opt b{display:block}
"""

BULB = ('<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#1b1b1b" stroke-width="1.8">'
        '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z"/></svg>')
FILM = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
        '<rect x="6" y="10" width="52" height="44" rx="5"/><path d="M6 20h52M6 44h52M13 15h6M25 15h6M37 15h6M49 15h4'
        'M13 49h6M25 49h6M37 49h6"/><path d="M27 26l12 6-12 6z" fill="#F2C46D" stroke="none"/></svg>')
TRUSS = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
         '<path d="M6 44h52M6 44l13-22 13 22 13-22 13 22M19 22h26"/><circle cx="6" cy="44" r="3"/>'
         '<path d="M2 52h10M52 52h10M57 44l-5 8h10z"/></svg>')
PIANO = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
         '<rect x="8" y="14" width="48" height="36" rx="4"/><path d="M18 14v36M28 14v36M38 14v36M48 14v36"/>'
         '<path d="M15 14v20h6V14M35 14v20h6V14M45 14v20h6V14" fill="#fff"/></svg>')
DUMBBELL = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
            '<path d="M18 32h28"/><rect x="8" y="22" width="8" height="20" rx="2"/><rect x="48" y="22" width="8" height="20" rx="2"/>'
            '<path d="M4 28v8M60 28v8"/></svg>')
LEAF = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
        '<path d="M12 52C12 26 30 12 54 10c0 26-16 42-42 42z"/><path d="M12 52L38 26"/></svg>')
PEN = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
       '<path d="M10 54l6-18 28-28 12 12-28 28z"/><path d="M38 14l12 12"/></svg>')
SHIELD = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
          '<path d="M32 6l22 8v16c0 14-10 24-22 28C20 54 10 44 10 30V14z"/></svg>')
WAVE = ('<svg width="{s}" height="{s}" viewBox="0 0 64 64" fill="none" stroke="#fff" stroke-width="3">'
        '<path d="M4 36c6-12 10-12 14 0s8 12 12 0 8-12 12 0 8 12 12 0 6-6 6-6"/></svg>')


def icon(svg: str, size: int) -> str:
    return svg.replace("{s}", str(size))


def dial() -> str:
    return """<svg width="180" height="170" viewBox="0 0 180 170">
<circle cx="90" cy="85" r="66" fill="none" stroke="#1F2C4A" stroke-width="10"/>
<path d="M 90 19 A 66 66 0 0 1 151 110" fill="none" stroke="#33467a" stroke-width="10"/>
<path d="M 41 41 A 66 66 0 0 1 75 21" fill="none" stroke="#F2C46D" stroke-width="3" stroke-dasharray="4 4"/>
<path d="M 75 21 A 66 66 0 0 1 98 19" fill="none" stroke="#F2C46D" stroke-width="4"/>
<circle cx="47" cy="37" r="5" fill="#F2C46D"/>
<text x="90" y="92" text-anchor="middle" font-family="Sitka" font-size="26" fill="#E8ECF4">22:06</text>
<text x="90" y="110" text-anchor="middle" font-size="11" fill="#9AA6BE">Monday</text>
<text x="90" y="12" text-anchor="middle" font-size="9" fill="#6E7B95">00</text>
<text x="90" y="166" text-anchor="middle" font-size="9" fill="#6E7B95">12</text>
</svg>"""


def side(active: str, paused: bool = False, resume: bool = False) -> str:
    items = [("Home", "4"), ("Ideas", "1"), ("Apps", ""), ("Settings", "")]
    menu = "".join(f'<a class="{"on" if n == active else ""}">{n}'
                   f'{f"<span class=count>{c}</span>" if c else ""}</a>' for n, c in items)
    week = ("<div><span class=p>98%</span><span class=small>Thu 23:00</span></div>"
            "<div><span class=p>⋮</span><span></span></div>"
            + "".join(f"<div><span class=p>{p}%</span><span class=small>Tue {t}</span></div>"
                      for p, t in (("47", "04:01"), ("46", "02:20"), ("45", "00:40"), ("44", "23:00")))
            + "<div class=pace><span class=p>43%</span><span>22:59, the pace line</span></div>"
            "<div class=open><span class=p>42%</span><span>open now</span></div>"
            "<div class=used><span class=p>41%</span><span>used</span></div>")
    if paused:
        now = ('<div class=row><b>Paused</b><span class="btn main sm">Resume</span></div>'
               '<div class=small>since 18:20 · nothing runs</div>')
        if resume:
            now += ('<div class=pop><b>Resume</b>'
                    '<div class=opt><b>Run now</b><span class=small>The queue starts at once and keeps going '
                    'until the window resets at 23:41, inside your limits (85%, the pace line).</span></div>'
                    '<div class=opt><b>Wait for the usual time</b><span class=small>From 22:41, the last hour '
                    'before the reset, once you have been away from Claude for 20 minutes.</span></div></div>')
    else:
        now = ('<div class=row><b>Now</b><span class="btn sm">Pause</span></div>'
               '<div class=small><b style="color:var(--text)">Watch Companion</b> · Look step 03 · 6 min</div>'
               '<div class=tiny>writing the poster wall\'s tests</div>'
               '<div class=tiny style="margin-top:6px"><a>All activity</a></div>')
    return f"""<aside class=side>
<div class=brand><div class=bulb>{BULB}</div><b>Idea thinkerer</b></div>
<nav class=menu>{menu}</nav>
<div class=hr></div>
<div class=row><span class=small>5-hour window</span><span class=big>46%</span></div>
<div style="text-align:center">{dial()}</div>
<div class=small>Resets at <b style="color:var(--text)">23:41</b>. Idle runs may start from 22:41, up to 85%.</div>
<div class=hr></div>
<div class=row><span class=small>This week</span><span class=big>41%</span></div>
<div class=week style="margin-top:6px">{week}</div>
<div class=chips><span class=chip>Day: Max</span><span class=chip>Night: Max</span><span class=chip>May start a window</span></div>
<div class=small style="margin-top:8px">Gemini: 12% of its week · Cost this week $31</div>
<div class=hr></div>
<div class=now>{now}</div>
</aside>"""


def page(name: str, active: str, body: str, **kw) -> str:
    return (f"<!doctype html><html><head><meta charset=utf-8><title>{name}</title><style>{CSS}</style></head>"
            f"<body><div class=frame>{side(active, **kw)}<main class=page>{body}</main></div></body></html>")


def home() -> str:
    asks = [
        ("urgent", "#1A9E7E", "FEA Teaching Sandbox · stuck at step 09 · 2 h",
         "Step 09 asks: a moment load on a node that only truss bars touch: refuse it, or flag it and go on?",
         "Answer"),
        ("", "#2F4FD8", "Watch Companion · today", "Pick a look for the poster wall: three are drawn, one at a time, "
         "and you can combine them.", "Pick"),
        ("", "#7448C8", "gramirli · since yesterday", "A folder has grown enough for an audit of its own: "
         "<b>src/rules</b>. Add it?", "Add it"),
        ("", "#E0702E", "Personal trainer app · 4 days", "Its proposal waits for your decision.", "Decide"),
    ]
    rows = "".join(f'<div class="ask {u}"><span class=dot style="background:{c}"></span><div class=what>'
                   f'<div class=app>{a}</div>{w}</div><span class="btn sm {"main" if i == 0 else ""}">{b}</span></div>'
                   for i, (u, c, a, w, b) in enumerate(asks))
    return page("Home", "Home", f"""
<h1>Home</h1>
<div class=sky><div class=win></div><div class=zone></div><div class=nowline></div>
<span class=lbl style="left:40%;top:6px">Your 5-hour window, 46% used</span>
<span class=lbl style="left:56%;top:52px;color:var(--tide)">idle runs may start 22:41</span>
<span class=lbl style="left:76%;top:92px">resets 23:41</span>
<span class=lbl style="left:49%;bottom:4px;background:var(--lamp);color:#1b1b1b">now 22:06</span>
<span class=lbl style="left:6%;top:92px">Look step 02 at 21:40</span>
<div class=axis><span>18</span><span>20</span><span></span><span>Tue</span><span>02</span><span>04</span></div></div>
<div class=grid3>
<section class="col tide"><h2>Right now</h2>
<div class=card2 style="border-left:4px solid var(--lamp)"><b>Watch Companion</b><div class=small>Look step 03 of 05:
the poster wall · 6 min · writing its tests</div></div>
<h3 style="margin-top:18px">Last done</h3>
<div class=list>
<div><span class=t>21:40</span><span><b>Watch Companion</b> Look step 02 · tested · 3%</span></div>
<div><span class=t>21:12</span><span><b>Piano Practice</b> answered your message: it waits for tonight</span></div>
<div><span class=t>18:12</span><span><b>FEA Teaching Sandbox</b> step 09 <span class="chip bad">stuck</span></span></div>
</div><div class=small style="margin-top:6px"><a>All activity</a></div></section>
<section class="col lamp"><h2>Four things need you</h2>{rows}
<div class=input style="margin-top:16px"><span>A new idea. A rough line is enough, in Turkish or English…</span>
<span class="btn main" style="font-style:normal">Add idea</span></div></section>
<section class="col tide"><h2>Next</h2>
<div class="serif" style="font-size:16px">The next chance is between 22:41 and 23:29, the last hour before the
reset, once you've been away from Claude for 20 minutes.</div>
<div class=list style="margin-top:12px">
<div><span class=t style="color:var(--tide)">4%</span><span><b>Watch Companion</b> Look step 04</span></div>
<div><span class=t style="color:var(--tide)">6%</span><span><b>FEA Teaching Sandbox</b> brief for steps 10–13
(after your answer)</span></div>
<div><span class=t style="color:var(--tide)">4%</span><span><b>Proposal</b> a watering reminder for the balcony</span></div>
</div><div class=tiny style="margin-top:10px">"Do it now" is on each app's page.</div></section>
</div>""")


def cov(hue: str, art: str, name: str, line: str, done: int = 0, total: int = 0, badge: str = "") -> str:
    dots = ("<div class=dots>" + "".join(f'<i class="{"d" if k < done else ""}"></i>' for k in range(total))
            + "</div>") if total else ""
    return (f'<div class="cov {hue}">{f"<span class=badge>{badge}</span>" if badge else ""}'
            f'<div class=ic>{icon(art, 130)}</div><h3>{name}</h3><div class=s>{line}</div>{dots}</div>')


def apps() -> str:
    return page("Apps", "Apps", f"""
<div class=head><h1>Apps</h1><span class="btn tide">Add a folder</span></div>
<h2>Being worked on</h2>
<div class="covers three">
{cov("cobalt", FILM, "Watch Companion", "A new look · Look step 3 of 5", 2, 5)}
{cov("mint", TRUSS, "FEA Teaching Sandbox", "Building · 8 of 19 steps", 8, 19, "Needs your answer")}
{cov("sun", PIANO, "Piano Practice", "Next version · on hold (you held it) · 1 of 19", 1, 19)}
</div>
<h2>Your apps</h2>
<div class="covers small">
{cov("grape", PEN, "gramirli", "a folder to add to its audits", badge="Needs you")}
{cov("sky2", WAVE, "Building_Acc", "strict privacy · audits current")}
{cov("lime", SHIELD, "order66", "audits current")}
{cov("pink", SHIELD, "council", "audits current")}
</div>
<div class=small>Every app has one page: what is being done on it, its map, its conversation and its history. A new idea stays on the Ideas page until you approve it; then it gets its page here.</div>""")


def idea() -> str:
    parts = [("Workouts", "plans and sets", "#E0702E"), ("Watch", "heart rate and reps", "#7448C8"),
             ("Progress", "history, charts", "#1A9E7E"), ("Phone and PC", "catch up when the PC wakes", "#3D8FD6")]
    pmap = "<span class=arrow>→</span>".join(f'<div class=part style="background:{c}"><b>{n}</b>{l}</div>'
                                            for n, l, c in parts)
    return page("Personal trainer app", "Ideas", f"""
<div class="cover tangerine"><div class=art>{icon(DUMBBELL, 150)}</div>
<a style="color:#fff">Ideas</a><h1>Personal trainer app</h1>
<div class=line>A training companion for phone, watch and PC that plans your sessions and counts what you did.</div>
<div class=chips><span class=chip>New app idea</span><span class=chip>Proposal · 4 days</span>
<span class=chip>About 2 windows over 14 steps</span></div></div>
<div class=track style="max-width:520px"><div><div class="moon full"></div>Idea<br><span class=tiny>Dec 2</span></div>
<div class=cur><div class="moon half cur"></div>Proposal<br><span class=tiny>Dec 13</span></div>
<div><div class=moon></div>Approved<br><span class=tiny>becomes an app</span></div></div>
<div class=two><div>
<h3>The rough map</h3><div class=mapbox>{pmap}</div>
<h3>What it is</h3><p class=serif style="font-size:16px;margin-top:0">An Android app on your phone and a page on the
PC. The phone works on its own; the PC catches up with what you did when it next starts.</p>
<h3>Before you decide</h3><ul class=serif style="font-size:16px;margin-top:0">
<li>The watch part reads the watch's health app on the phone: no app on the watch itself.</li>
<li>Phone and PC meet in a synced folder: no account, no cloud service.</li>
<li>Exercise plans start from your own list; nothing is fetched from the internet.</li></ul>
<div class=fold>▸ The whole proposal</div><div class=fold>▸ Conversation (3 messages)</div>
</div><div class=card><h3>Your decision</h3>
<div class=box>Your words (optional; required when you ask for changes)…</div>
<div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap"><span class="btn main">Approve</span>
<span class=btn>Ask for changes</span><span class=btn>Reject</span></div>
<div class=small style="margin-top:12px">Approving makes it an app: it gets its page under Apps, and planning
starts. Nothing is built before you approve its guide book.</div></div></div>""")


def app_head(tab: str) -> str:
    tabs = "".join(f'<span class="{"on" if t == tab else ""}">{t}</span>'
                   for t in ("Conversation", "Map", "Work: a new look", "About"))
    return f"""<div class="cover cobalt"><div class=art>{icon(FILM, 150)}</div><a style="color:#fff">Apps</a>
<h1>Watch Companion</h1><div class=line>Your films and series from Stremio, picks from what you liked, and
downloads on campus Wi-Fi.</div>
<div class=chips><span class=chip>Built here, Dec 7</span><span class=chip>In your Projects folder</span>
<span class=chip>Python</span></div>
<div style="margin-top:14px;display:flex;gap:10px"><span class=btn style="background:#fff;color:#1b1b1b">Open in VS Code</span>
<span class=btn style="border-color:#fff;color:#fff">Open folder</span></div></div>
<div class=strip><div class="card2 run"><span class=small>Right now</span><br><b>Look step 03 of 05: the poster
wall</b> · 6 min · writing its tests</div>
<div class=card2><span class=small>Last done</span><br><b>Look step 02</b> at 21:40 · tested · 3% of the window
· <a>its report</a></div></div>
<div class=tabs>{tabs}</div>"""


def app_conversation() -> str:
    return page("Watch Companion", "Apps", app_head("Conversation") + """
<div class=two><div>
<div class="msg claude"><div class=who>Claude · Dec 16, 14:02</div>Drew three looks for the new look: Tungsten,
Poster wall and Manga panels. Pick on the Work tab.</div>
<div class="msg you"><div class=who>You · Dec 16, 18:40</div>Look 1 with look 2's poster wall. Real posters,
please, not the drawn ones.</div>
<div class="msg claude"><div class=who>Claude · Dec 16, 19:31</div><span class=tag>What I understood</span><br>
Tungsten's colours with the poster wall, and real posters. Real posters need a function, so I added step 06
(fetch and keep posters) before the Look steps.</div>
<div class="msg you"><div class=who>You · today, 21:58</div>Can the poster wall also show what is downloading
right now?</div>
<div class="msg claude reply"><div class=who>Claude · today, 21:59 · answered right away</div>
<span class=tag>What I understood</span><br>A small "downloading" mark on a poster while its file comes in.
<br><span class=tag>What will happen</span><br>I'll add it to Look step 04. Nothing built changes.
<br><span class=tag>When</span><br>In the next idle session, between 22:41 and 23:29. Nothing has changed yet.
<div style="display:flex;gap:8px;margin-top:10px;font-family:'Segoe UI'"><span class="btn sm main">Do it now
instead</span><span class="btn sm">That's not what I meant</span></div></div>
<div class=input style="margin-top:18px"><span>Tell Claude… (a wish, a problem, a question)</span>
<span style="display:flex;gap:10px;align-items:center;font-style:normal"><span>📎</span>
<span class="btn main">Send</span></span></div>
<div class=tiny style="margin-top:6px">Claude answers at once to confirm or ask. The work waits for the next idle
session, unless you write that you want it now.</div>
</div><div>
<div class=card><h3>Work on this app</h3>
<div class=list><div><span class="chip lamp">now</span><span><b>A new look</b> · Look step 3 of 5</span></div>
<div><span class="chip">Dec 13</span><span>Request: the queue skips films with no subtitles · done</span></div>
<div><span class="chip">Dec 2–7</span><span>Built here, 34 steps</span></div></div></div>
<div class=card style="margin-top:16px"><h3>Waiting for your folder</h3><div class=small>Nothing yet. When the
new look is finished, <b>Update my folder</b> appears here.</div></div>
</div></div>""")


def app_work() -> str:
    track = [("Proposal", "full", "Dec 16"), ("Plan", "full", "checked by Gemini"), ("Guide book", "full", "you approved"),
             ("Looks", "full", "you picked"), ("Design", "full", "you approved"), ("Look steps", "half cur", "2 of 5"),
             ("Final check", "", "by Gemini"), ("Your folder", "", "Update my folder")]
    tr = "".join(f'<div class="{"cur" if "cur" in m else ""}"><div class="moon {m}"></div>{n}<br>'
                 f'<span class=tiny>{w}</span></div>' for n, m, w in track)
    steps = [("done", "05", "Poster cache: real posters, kept on disk"), ("done", "06", "Posters in the library list"),
             ("done", "L1", "Look: shared styles, Tungsten colours"), ("done", "L2", "Look: the library screen"),
             ("nowx", "L3", "Look: the poster wall, with the downloading mark"), ("", "L4", "Look: downloads and settings"),
             ("", "L5", "Look: a polish pass")]
    st = "".join(f'<div><span class="tick {k}">{"✓" if k == "done" else ""}</span><b style="width:28px">{n}</b>'
                 f'<span>{t}</span></div>' for k, n, t in steps)
    return page("Watch Companion · work", "Apps", app_head("Work: a new look") + f"""
<div class=track>{tr}</div>
<div class=two><div class=card><h3>Steps</h3><div class=steps>{st}</div>
<div class=fold>▸ Commands the last step ran (12, all passed)</div><div class=fold>▸ Calls step L2 made on its
own (1)</div></div>
<div><div class=card><h3>The design you approved</h3>
<div style="height:150px;border-radius:12px;background:linear-gradient(135deg,#2a1a10,#120c08);display:grid;
grid-template-columns:repeat(5,1fr);gap:6px;padding:10px">
{"".join(f'<div style="border-radius:6px;background:hsl({16 + k * 3},{50 + k % 3 * 8}%,{26 + k % 4 * 7}%)"></div>' for k in range(10))}
</div><div class=small style="margin-top:8px">Tungsten with the poster wall · <a>see every screen</a></div></div>
<div class=card style="margin-top:16px"><h3>Guide book</h3><div class=fold>▸ Before you approve (3 points)</div>
<div class=fold>▸ Part by part (4 parts)</div><div class=fold>▸ The manual</div></div>
<div class=card style="margin-top:16px"><h3>Earlier work</h3><div class=fold>▸ Built here, Dec 2–7 (34 steps,
report, final check)</div><div class=fold>▸ Request, Dec 13 (in your folder)</div></div>
</div></div>""")


MARK = ("<span style='position:absolute;left:6px;bottom:6px;font-size:11px;background:#F2B544;color:#1b1208;"
        "border-radius:6px;padding:1px 6px'>downloading</span>")


def poster_screen(selected: bool) -> str:
    cells = "".join(f'<div style="border-radius:8px;background:linear-gradient(160deg,hsl({14 + k * 2},{50 + k % 3 * 10}%,'
                    f'{30 + k % 4 * 7}%),hsl({8 + k},45%,12%));position:relative">'
                    f'{MARK if k in (2, 9) else ""}</div>' for k in range(15))
    return (f'<div style="position:absolute;inset:0;display:grid;grid-template-rows:56px 1fr">'
            f'<div style="display:flex;align-items:center;gap:18px;padding:0 22px;color:#F2D3A0;font:600 20px Sitka,Georgia,serif;'
            f'border-bottom:1px solid #3a2616">Watch Companion<span style="font:13px Segoe UI;color:#c9a77a">Library · Picks · '
            f'Downloads</span></div><div style="display:grid;grid-template-columns:repeat(5,1fr);gap:12px;padding:18px 22px">'
            f'{cells}</div></div>')


def picker() -> str:
    return page("Pick a look", "Apps", app_head("Work: a new look") + f"""
<div class=picker><div class=stage>
<div class=row style="margin-bottom:10px"><h3 style="margin:0">Look 2 of 3: Poster wall</h3>
<div class=dock><span class=on>Library</span><span>Picks</span><span>Downloads</span><span>Phone</span></div></div>
<div class=shot>{poster_screen(True)}<span class=nav style="left:12px">‹</span><span class=nav style="right:12px">›</span></div>
<div class=thumbs><div class=thumb style="background:linear-gradient(135deg,#3a2414,#0f0a07)"><span>1 Tungsten ✓</span></div>
<div class="thumb on" style="background:linear-gradient(135deg,#6b3d1c,#1a120c)"><span>2 Poster wall</span></div>
<div class=thumb style="background:linear-gradient(135deg,#e8e2d6,#c0392b)"><span>3 Manga panels</span></div></div>
<div class=tiny style="margin-top:8px">← → step through the looks · ↑ ↓ through this look's screens</div>
</div><div class=card>
<h3>Poster wall</h3><div class=small>Every film as its real poster, in rows like a cinema lobby; warm amber
light on brown-black.</div>
<div class=check><span class="sq on">✓</span>Use it in my pick</div>
<div class=small style="margin-bottom:6px">What you like or don't about this look</div>
<div class=box>The wall is great. The type is too thin at night.</div>
<div class=small style="margin:14px 0 6px">Ticked: Tungsten, Poster wall · how to combine them</div>
<div class=box>Tungsten's colours and type, Poster wall's grid.</div>
<span class="btn main" style="margin-top:14px">Pick these two</span>
<div class=tiny style="margin-top:10px">Your notes also teach the Taste section of About you.</div>
</div></div>""")


def settings() -> str:
    return page("Settings", "Settings", """
<h1>Settings</h1>
<div class=two><div>
<div class=card><h2>Claude's budget</h2>
<div class=row><b>By day</b><span class=chips style="margin:0"><span class=chip>30%</span><span class=chip>80%</span>
<span class="chip lamp">100%</span><span class=chip>other…</span></span></div>
<div class=small>of a 5-hour window that idle runs may use, in windows a build started</div>
<div class=row style="margin-top:12px"><b>At night</b> <span class=small>23:00 to 08:00</span><span class=chips style="margin:0">
<span class=chip>30%</span><span class=chip>80%</span><span class="chip lamp">100%</span><span class=chip>other…</span></span></div>
<div class=row style="margin-top:12px"><b>The week, up to</b><span class=chips style="margin:0"><span class=chip>90%</span>
<span class="chip lamp">98%</span><span class=chip>other…</span></span></div>
<div class=row style="margin-top:12px"><b>Builds may start a new window</b><span class="chip lamp">on</span></div>
<div class=card2 style="margin-top:16px"><b>Right now</b> <span class=small>· applies over your defaults until you go
back</span><div style="display:flex;gap:8px;margin-top:8px"><span class="btn sm">Use the whole week</span>
<span class="btn sm">Set numbers for now…</span></div></div></div>
<div class=card style="margin-top:18px"><h2>Gemini</h2><div class=small>12% of its week used · its pace line 44% ·
5-hour limit 80%</div><div class=fold>▸ Its limits</div>
<div class=fold>▸ Who does each job (all on Claude; checks by the other side)</div></div>
</div><div>
<div class=card><h2>About you</h2><div class=small>What runs know about you, and the Taste section your picks
teach.</div><div style="margin-top:10px"><span class="btn sm">Edit About you</span> <span class="btn sm">What it
learned</span></div></div>
<div class=card style="margin-top:18px"><h2>Appearance</h2><div class=chips><span class=chip>Light by day, dark at
night</span><span class="chip lamp">Always dark</span><span class=chip>Always light</span></div></div>
<div class=card style="margin-top:18px"><h2>How it works</h2><div class=small>Models, folders and how idle runs
decide are in <a>the app's manual</a>.</div></div>
</div></div>""")


def resume() -> str:
    return (f"<!doctype html><html><head><meta charset=utf-8><style>{CSS}</style></head><body>"
            f"<div class=frame style='min-height:auto'>{side('Home', paused=True, resume=True)}"
            f"<main class=page><h1>Home</h1><div class=ask><span class=dot style='background:#F2C46D'></span>"
            f"<div class=what><div class=app>Paused since 18:20</div>Nothing runs while paused. Your messages "
            f"still get their answer when you resume.</div></div></main></div></body></html>")


def phone() -> str:
    def box(title, lines, color):
        items = "".join(f"<div class=small style='margin-top:6px'>{x}</div>" for x in lines)
        return (f"<div class=card style='flex:1;border-top:4px solid {color}'><h3>{title}</h3>{items}</div>")
    arrow = "<div style='align-self:center;font-size:34px;color:var(--mist)'>⇄</div>"
    return (f"<!doctype html><html><head><meta charset=utf-8><style>{CSS}</style></head><body>"
            "<div style='padding:28px'><h1 style='font-size:40px'>The phone block</h1>"
            "<div class=serif style='font-size:17px;max-width:900px;margin-bottom:22px'>The phone works on its own. "
            "It writes what you do to its own list in a folder both devices reach. The computer reads that list "
            "when it wakes and catches up. No account, no server of ours.</div>"
            "<div style='display:flex;gap:18px'>"
            + box("Your phone", ["You mark a film as watched on the bus.", "It goes into the phone's own list at once, "
                  "even with no connection.", "<span class='chip lamp'>works offline</span>"], "#F2C46D")
            + arrow
            + box("The meeting place", ["A folder that both devices sync, with Syncthing (no account, no cloud) or "
                  "a cloud drive folder you already use.", "One list per device; each device only adds to its own."],
                  "#7FCFC6")
            + arrow
            + box("Your computer", ["When it wakes, it reads the phone's new lines and applies each one once.",
                  "Watch Companion's library shows the film as watched.", "<span class='chip tide'>catches up</span>"],
                  "#2F4FD8")
            + "</div><div class=small style='margin-top:18px'>Any app v2 builds can use it: its plan says so, and its "
            "build steps write the phone side. Watch Companion is the first.</div></div></body></html>")


PAGES = {"home": (home, (1440, 1000)), "apps": (apps, (1440, 1000)), "idea": (idea, (1440, 1000)),
         "app-conversation": (app_conversation, (1440, 1250)), "app-work": (app_work, (1440, 1260)),
         "picker": (picker, (1440, 1200)), "settings": (settings, (1440, 1000)), "resume": (resume, (900, 1430)),
         "phone": (phone, (1240, 400))}


def main() -> None:
    browser = shots.find_browser()
    if browser is None:
        sys.exit("no Edge or Chrome found")
    pages, pictures = HERE / "pages", HERE / "pictures"
    pages.mkdir(exist_ok=True)
    pictures.mkdir(exist_ok=True)
    for name, (make, (w, h)) in PAGES.items():
        html = pages / f"{name}.html"
        html.write_text(make(), encoding="utf-8")
        ok = shots.take(html, pictures / f"{name}.png", (w, h, 1), browser)
        print(name, "ok" if ok else "FAILED")
    board = ROOT / "design" / "map-looks" / "look-2-board-whole.png"
    if board.is_file():
        shutil.copyfile(board, pictures / "map-board-v1.png")


if __name__ == "__main__":
    main()
