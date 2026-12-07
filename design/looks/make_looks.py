"""Three looks for the Idea thinkerer, as static pages with the app's real data of 2026-12-07 evening.

Each look is one file with two screens: #ideas (the new Ideas tab) and #idea (one idea's page,
Watch Companion), switched with :target so the files need no script. `python make_looks.py` writes
them; `python make_looks.py --shoot` also takes the pictures (headless Edge, phone at 2x in a frame).
"""
from __future__ import annotations

import html
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
E = html.escape

# ---------------------------------------------------------------- pictures, one per idea

def wave_path() -> str:
    pts = []
    for i in range(81):
        x = 4 + i * 0.5
        y = 24 - 15 * math.exp(-(x - 4) / 13) * math.sin((x - 4) / 40 * 2 * math.pi * 4.5)
        pts.append(f"{x:.1f} {y:.1f}")
    return '<path d="M' + " L".join(pts) + '"/><path d="M4 24h40" class="thin"/>'


MOTIFS = {
    "film": '<rect x="6" y="11" width="36" height="26" rx="2"/><path d="M6 17h36M6 31h36"/>'
            '<path d="M10 14h2M16 14h2M22 14h2M28 14h2M34 14h2M10 34h2M16 34h2M22 34h2M28 34h2M34 34h2"/>'
            '<path d="M21 20.5v7l6-3.5z" class="fill"/>',
    "piano": '<rect x="7" y="11" width="34" height="26" rx="1.5"/><path d="M15.5 25v12M24 25v12M32.5 25v12"/>'
             '<path d="M13.5 11h4v14h-4zM22 11h4v14h-4zM30.5 11h4v14h-4z" class="fill"/>',
    "cube": '<path d="M24 7l15 8.5v17L24 41 9 32.5v-17z"/><path d="M9 15.5L24 24l15-8.5M24 24v17"/>'
            '<ellipse cx="24" cy="15.4" rx="5" ry="2.6"/><path d="M4 18v15M2.5 18h3M2.5 33h3" class="thin"/>',
    "truss": '<path d="M6 31h36M6 31l9-13 9 13 9-13 9 13M15 18h18"/><path d="M6 31l-3.5 5.5h7z"/>'
             '<circle cx="42" cy="34" r="2.5"/><path d="M24 4v9M21 10l3 3 3-3"/>',
    "text": '<path d="M8 12h22M8 20h32M8 36h16"/><path d="M8 28c2.5-2.5 4.5 2.5 7 0s4.5 2.5 7 0 4.5 2.5 7 0"/>'
            '<path d="M36 25v12M33.5 25h5M33.5 37h5"/>',
    "summit": '<path d="M3 40l13-19 7 9 6-8 16 18z"/><path d="M3 12h9l3-6 4 12 3-6h22"/>',
    "wave": wave_path(),
    "mesh": '<rect x="7" y="9" width="34" height="30"/><path d="M7 24h34M24 9v30M7 9l17 15 17-15M7 39l17-15 17 15"/>',
    "book": '<path d="M7 10h11a5 5 0 0 1 5 5v23a4 4 0 0 0-4-4H7z"/><path d="M23 15a5 5 0 0 1 5-5h4"/>'
            '<circle cx="34" cy="29" r="6.5"/><path d="M38.8 33.8l5 5"/>',
    "ibeam": '<path d="M11 8h26v6h-9v20h9v6H11v-6h9V14h-9z"/>',
    "chart": '<path d="M8 7v33h33"/><path d="M12 33l7-9 6 5 7-14 7 6"/>',
    "bar": '<path d="M5 9h38"/><circle cx="24" cy="18" r="3.2"/><path d="M17 9l7 12 7-12M24 21v10M24 31l-5 9M24 31l5 9"/>',
    "note": '<path d="M14 33V12l14-4v21"/><circle cx="10.5" cy="33" r="3.5"/><circle cx="24.5" cy="29" r="3.5"/>'
            '<path d="M32 22c2-4 3.5 4 5.5 0s3.5 4 5.5 0"/>',
    "shield": '<path d="M24 6l14 5v11c0 9-6 15-14 19-8-4-14-10-14-19V11z"/><path d="M17 23l5 5 9-10"/>',
    "curves": '<path d="M5 39h38"/><path d="M5 37c7-22 12-22 16-9s9 6 18-16"/>'
              '<path d="M5 37c9-12 15-12 19-4s9 2 19-10" class="dash"/>',
    "bulb": '<path d="M18 30c-4-3-6-7-6-11a12 12 0 0 1 24 0c0 4-2 8-6 11v5H18z"/><path d="M19 39h10M21 43h6M24 30v-8l-3-3M24 22l3-3"/>',
    "clip": '<path d="M30 14L17 27a4 4 0 0 0 6 6l14-14a7 7 0 0 0-10-10L12 24a10 10 0 0 0 14 14l11-11"/>',
}


def pic(name: str, cls: str = "m") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{MOTIFS[name]}</svg>')


# ---------------------------------------------------------------- the real data (Dec 7, ~20:50)

WAITING = [
    dict(title="Parts Bench", motif="cube", hue="tangerine", src="Your idea", steps=14, since="Dec 3", days=4,
         line="Parametric CAD with Claude for the CR-6 SE and Hi: build123d to STEP and STL, with dimensioned "
              "PDF and DXF drawings"),
    dict(title="FEA Teaching Sandbox", motif="truss", hue="sky", src="Gemini's suggestion", steps=11, since="Dec 2",
         days=5, line="Live 2D truss and frame stiffness and mode shapes, in Python"),
    dict(title="Gıramırli 2.2", motif="text", hue="grape", src="Improves gramirli", steps=13, since="Dec 3", days=4,
         line="Highlights that stay put, real Turkish support, a rewrite preview with a diff, and a hotkey that "
              "works in any app"),
    dict(title="Training Coach", motif="summit", hue="mint", src="Your idea", steps=17, since="Dec 3", days=4,
         line="Plans that adapt to your Strava, Health Connect and Mi Fitness data, with a food log and phone and "
              "watch reminders"),
]
NEXT = dict(title="Ambient vibration and modal identification toolkit", motif="wave", hue="pink",
            line="Reads multi-channel accelerometer time series and finds FFTs, spectrograms, damping ratios and "
                 "natural frequencies", cost="about 4% of a 5-hour window")
SHELF = [("CAD-to-FEA mesh preprocessor", "mesh", "cobalt"), ("Offline paper and code assistant", "book", "sun"),
         ("3D-printable structural models", "ibeam", "tangerine"), ("Endurance analytics from raw files", "chart", "mint"),
         ("Calisthenics tracker from phone clips", "bar", "grape"), ("Live pitch feedback for the piano", "note", "pink"),
         ("A social gateway without feeds", "shield", "sky"), ("Multi-sport fatigue simulator", "curves", "lime")]
WEEK = [("98%", "Tue 23:00", "cap"), ("", "", "gap"), ("90%", "Tue 09:26", "f"), ("89%", "Tue 07:45", "f"),
        ("88%", "Tue 06:03", "f"), ("87%", "Tue 04:22", "f"), ("86%", "Tue 02:40", "f"), ("85%", "Tue 00:58", "f"),
        ("84%", "23:17", "f"), ("83%", "21:35", "line"), ("80–82%", "open now", "open"), ("79%", "used", "used")]
IDEA_TEXT = ("Movie and series companion app linked to my Stremio account: recommends films, series and anime "
             "from what I've watched and liked, lets me describe in plain words what I want, and queues downloads "
             "that start automatically when my laptop joins the school Wi-Fi…")
STEP_DAYS = [3] * 2 + [4] * 3 + [5] * 8 + [6] * 10 + [7] * 11            # the day each of the 34 steps was done
# who, when, kind, text, extra
CONVO = [
    ("you", "Dec 2", "idea", IDEA_TEXT, None),
    ("claude", "Dec 3", "proposal", "Wrote the proposal: a recommender powered by Claude that reads your Stremio "
     "library, and a download queue that runs only on campus Wi-Fi, through Stremio's own links. About 2 windows "
     "over 18 steps.", "Read the proposal"),
    ("you", "Dec 3", "decision", "Approved.", None),
    ("claude", "Dec 3–6", "build", "Built steps 01 to 23: your library import, Picks and Ask, the network watcher, "
     "the downloader, and choosing versions.", (1, 23)),
    ("you", "Dec 6", "wish", "It should also use my Stremio likes. And leave Trakt out.", None),
    ("claude", "Dec 6", "answer", "Count the titles you liked or loved in Stremio as part of your taste, and drop "
     "Trakt. I added steps 26 and 27; nothing built is redone.", None),
    ("claude", "Dec 6", "guide", "The guide book is ready: what you'll have, setting it up, and everyday use, "
     "from your side.", "Read the guide book"),
    ("you", "Dec 6", "decision", "Approved the guide book.", None),
    ("claude", "Dec 7", "build", "Built steps 24 to 34: the scheduler, Stremio likes, link capture, the web app "
     "with a phone layout, and starting with Windows.", (24, 34)),
    ("claude", "Dec 7", "done", "Finished. The report says what to try first. The app is in your Projects folder "
     "as watch-companion.", None),
]
WHO = {"you": "You", "claude": "Claude"}
MENU = [("Home", "#home", "5"), ("Ideas", "#ideas", ""), ("In development", "#dev", ""), ("Projects", "#idea", ""),
        ("Activity", "#activity", ""), ("Settings", "#settings", "")]


def esc_lines(items) -> str:
    return "".join(items)


COMMON_CSS = """
*{box-sizing:border-box}html,body{margin:0}
.screen{display:none;scroll-margin-top:99999px}.screen:target{display:block}
main:not(:has(.screen:target)) #idea{display:block}
.m{display:block}.m .fill{fill:currentColor}.m .dash{stroke-dasharray:2.5 3}
button,input,select,textarea{font:inherit;color:inherit}
a{color:inherit}
:focus-visible{outline:2px solid currentColor;outline-offset:3px}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
"""

ACTIVE = """
body:has(#ideas:target) .menu a[href="#ideas"],body:has(#idea:target) .menu a[href="#idea"],
body:not(:has(.screen:target)) .menu a[href="#idea"]{ACTIVE}
"""


def page(title: str, css: str, body: str, html_class: str = "") -> str:
    cls = f' class="{html_class}"' if html_class else ""
    return (f'<!doctype html><html lang="en"{cls}><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{E(title)}</title>'
            f"<style>{COMMON_CSS}{css}</style></head><body>{body}</body></html>")


def menu(count_cls: str) -> str:
    out = []
    for name, href, count in MENU:
        c = f'<span class="{count_cls}">{count}</span>' if count else ""
        out.append(f'<a href="{href}">{name}{c}</a>')
    return '<nav class="menu" aria-label="Main">' + "".join(out) + "</nav>"


# ================================================================ look 1: drawing sheet

def cloud_uri(color: str) -> str:
    c = color.replace("#", "%23")
    # nine slices of 12 px: one scallop per edge tile, and a three-quarter scallop in each corner tile,
    # each arc kept inside its own tile so the repeated edges stay clean
    s = (f"<svg xmlns='http://www.w3.org/2000/svg' width='36' height='36' fill='none' stroke='{c}' "
         f"stroke-width='1.5' stroke-linecap='round'><path d='M12 9A6 6 0 0 1 24 9M24 27A6 6 0 0 1 12 27"
         f"M9 24A6 6 0 0 1 9 12M27 12A6 6 0 0 1 27 24M9 12A4.12 4.12 0 1 1 12 9M24 9A4.12 4.12 0 1 1 27 12"
         f"M27 24A4.12 4.12 0 1 1 24 27M12 27A4.12 4.12 0 1 1 9 24'/></svg>")
    return 'url("data:image/svg+xml,' + s.replace('"', "'") + '")'


def rev(n: str) -> str:
    return (f'<span class="rev"><svg viewBox="0 0 26 23" aria-hidden="true"><path d="M13 1.5L24.5 21.5h-23z"/></svg>'
            f"<b>{n}</b></span>")


def chain1() -> str:
    """The stages as a dimension chain; x is proportional to time (Dec 2 to Dec 7)."""
    x = {2: 30, 3: 196, 6: 694, 7: 860}
    ticks = "".join(f'<path d="M{v - 6} 47l12-12"/><path d="M{v} 26v30" class="ext"/>' for v in x.values())
    return f"""<svg class="chain" viewBox="0 0 900 96" aria-label="Idea Dec 2, proposal and approval Dec 3, guide book Dec 6, done Dec 7">
<path class="dim" d="M30 41H860"/>{ticks}<circle cx="694" cy="41" r="3.2" class="dot"/>
<text x="113" y="30" text-anchor="middle">1 day</text><text x="528" y="30" text-anchor="middle">4 days, 34 steps built</text>
<text x="30" y="74">Idea</text><text x="30" y="90" class="d">Dec 2</text>
<text x="196" y="74">Proposal, approved</text><text x="196" y="90" class="d">Dec 3</text>
<text x="694" y="74" text-anchor="end">Guide book</text><text x="694" y="90" class="d" text-anchor="end">Dec 6</text>
<text x="860" y="74" text-anchor="end">Done</text><text x="860" y="90" class="d" text-anchor="end">Dec 7</text></svg>"""


def chain1_phone() -> str:
    """The same chain standing up, for a phone: y is proportional to time."""
    y = {2: 14, 3: 56, 6: 182, 7: 224}
    ticks = "".join(f'<path d="M22 {v + 6}l12-12"/><path d="M14 {v}h30" class="ext"/>' for v in y.values())
    lab = [(2, "Idea", "Dec 2"), (3, "Proposal, approved", "Dec 3"), (6, "Guide book", "Dec 6"), (7, "Done", "Dec 7")]
    texts = "".join(f'<text x="56" y="{y[d] + 5}">{n} <tspan class="d">{t}</tspan></text>' for d, n, t in lab)
    return f"""<svg class="chain" viewBox="0 0 340 240" aria-label="Idea Dec 2, proposal and approval Dec 3, guide book Dec 6, done Dec 7">
<path class="dimv" d="M28 14V224"/>{ticks}<circle cx="28" cy="182" r="3.5" class="dot"/>{texts}
<text x="56" y="40" class="d">1 day</text><text x="56" y="124" class="d">4 days, 34 steps built</text></svg>"""


def ticks1(a: int, b: int) -> str:
    cells = "".join(f'<i class="{"on" if a <= n <= b else "was" if n < a else ""}"></i>' for n in range(1, 35))
    return f'<span class="ticks" aria-label="steps {a} to {b} of 34">{cells}</span>'


def look1() -> str:
    red, ink = "#C9362B", "#1B2A3A"
    css = """
:root{--film:#EEF2F5;--sheet:#F8FAFC;--grid:#E1E7ED;--grid2:#D0D9E2;--ink:#1B2A3A;--pencil:#4F5D6E;--faint:#8592A1;
--blue:#245A92;--red:#C9362B}
body{font-family:Bahnschrift,"DIN Alternate","Segoe UI",sans-serif;color:var(--ink);background:var(--film);font-size:15px;
line-height:1.45;font-variant-numeric:tabular-nums}
.app{display:grid;grid-template-columns:272px 1fr;min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;padding:20px 22px 24px;background:var(--sheet);border-right:1.5px solid var(--ink)}
.brand{display:flex;align-items:center;gap:9px;font-weight:600;font-size:19px;font-stretch:87.5%;letter-spacing:.01em}
.brand .m{width:26px;height:26px;stroke-width:2}
.menu{display:flex;flex-direction:column;margin:18px 0 6px}
.menu a{display:flex;align-items:center;justify-content:space-between;padding:6px 10px;margin-left:-10px;text-decoration:none;
font-size:16px;color:var(--pencil);border-left:3px solid transparent}
.menu a:nth-child(5){margin-top:8px;font-size:14px}.menu a:nth-child(6){font-size:14px}
.menu a:hover{color:var(--ink)}
.cnt{position:relative;display:inline-grid;place-items:center;width:22px;height:20px;font-size:11px;font-weight:700;color:var(--red)}
.cnt::before{content:"";position:absolute;inset:0;background:no-repeat center/contain url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 26 23'%3E%3Cpath d='M13 1.5L24.5 21.5h-23z' fill='none' stroke='%23C9362B' stroke-width='1.6'/%3E%3C/svg%3E")}
.cnt{padding-top:5px}
.blk{border-top:1px solid var(--grid2);padding-top:14px;margin-top:14px}
.lbl{display:flex;justify-content:space-between;align-items:baseline;font-size:13px;color:var(--pencil);font-stretch:87.5%}
.lbl b{font-size:15px;color:var(--ink);font-weight:600;font-stretch:100%}
.scale{position:relative;height:16px;margin:8px 0 2px;border:1.5px dashed var(--faint);border-radius:1px}
.scale .stop{position:absolute;left:85%;top:-5px;bottom:-5px;border-left:1.5px solid var(--ink)}
.sc{display:flex;justify-content:space-between;font-size:11.5px;color:var(--faint);padding-right:15%}
.sc span:last-child{transform:translateX(50%)}
.cap{font-size:12.5px;color:var(--pencil);margin:6px 0 0;line-height:1.4}
.wk{margin-top:10px}
.wk .r{display:grid;grid-template-columns:24px 16px 50px 1fr;align-items:center;min-height:16px;font-size:12.5px}
.wk .r i{align-self:stretch;border-left:1.5px solid var(--ink);border-right:1.5px solid var(--ink)}
.wk .r.cap i{border-top:1.5px solid var(--ink)}
.wk .r.f i{background:radial-gradient(circle,var(--faint) .8px,transparent 1px) 0 0/5px 5px}
.wk .r.gap i{border:0;background:no-repeat center/24px 12px url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 12'%3E%3Cpath d='M0 3h7l3-3 4 6 3-3h7M0 9h7l3-3 4 6 3-3h7' fill='none' stroke='%231B2A3A' stroke-width='1.3'/%3E%3C/svg%3E")}
.wk .r.line{color:var(--ink);font-weight:600}
.wk .r.line i{background:radial-gradient(circle,var(--faint) .8px,transparent 1px) 0 0/5px 5px;border-top:2px solid var(--ink)}
.wk .r.open{min-height:30px}.wk .r.open i{background:#fff}
.wk .r.used{min-height:44px;font-weight:600}
.wk .r.used i{border-bottom:1.5px solid var(--ink);background:repeating-linear-gradient(45deg,var(--ink) 0 1px,transparent 1px 5px)}
.wk .el{width:11px;height:9px;justify-self:center}
.wk .el path{fill:none;stroke:var(--pencil);stroke-width:1.3}.wk .line .el path{fill:var(--ink);stroke:var(--ink)}
.wk .p{padding-left:2px}.wk .t{color:var(--pencil)}.wk .line .t{color:var(--ink)}
.wk .r.used .t,.wk .r.open .t{color:var(--ink)}
.wk .r.gap{min-height:14px}
.foot{font-size:12.5px;color:var(--pencil);margin-top:8px}
.choice{font-size:13px;margin-top:6px}
.now{font-size:14px}.now small{display:block;color:var(--pencil);font-size:12.5px}
.btn{display:inline-flex;align-items:center;gap:7px;padding:7px 14px;border:1.5px solid var(--ink);background:var(--sheet);
font-size:14px;text-decoration:none;cursor:pointer;border-radius:2px}
.btn.ink{background:var(--ink);color:#fff}.btn:hover{background:#fff}.btn.ink:hover{background:#26394d}
.btn .m{width:17px;height:17px;stroke-width:2.2}
main{min-width:0;padding:30px 44px 64px;background-color:var(--film);
background-image:linear-gradient(var(--grid2) 1px,transparent 1px),linear-gradient(90deg,var(--grid2) 1px,transparent 1px),
linear-gradient(var(--grid) 1px,transparent 1px),linear-gradient(90deg,var(--grid) 1px,transparent 1px);
background-size:120px 120px,120px 120px,24px 24px,24px 24px;background-position:-1px -1px}
h1{font-size:44px;line-height:1.05;font-weight:600;font-stretch:87.5%;margin:0;letter-spacing:-.005em}
h2{font-size:19px;font-weight:600;margin:0;display:flex;align-items:center;gap:10px}
.sub{color:var(--pencil);font-size:16px;margin:8px 0 0;max-width:62ch}
.panel{background:var(--sheet);border:1.5px solid var(--ink);padding:18px 20px}
.cloud{border:12px solid transparent;border-image:CLOUD 12 round;background:var(--sheet);background-clip:padding-box;padding:8px 10px}
.rev{position:relative;display:inline-grid;place-items:center;width:26px;height:23px;flex:none}
.rev svg{position:absolute;inset:0;fill:none;stroke:var(--red);stroke-width:1.6}.rev b{position:relative;top:3px;font-size:11px;color:var(--red)}
.note{color:var(--red);font-size:14px;font-weight:600}
/* ideas */
.compose{display:grid;grid-template-columns:1fr auto auto auto;gap:10px;align-items:center;margin:24px 0 28px;
background:var(--sheet);border:1.5px solid var(--ink);padding:10px 10px 10px 16px}
.compose span.ph{color:var(--faint);font-size:16px}.compose .sel{font-size:14px;color:var(--pencil);border-left:1px solid var(--grid2);padding-left:12px}
.compose .clip{width:22px;height:22px;stroke-width:2;color:var(--pencil)}
.waiting{margin-top:6px}
.waiting .head{display:flex;align-items:center;gap:10px;padding:2px 6px 12px}
.grid4{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:1px solid var(--grid2);border-left:1px solid var(--grid2)}
.det{display:grid;grid-template-columns:96px 1fr;gap:16px;padding:16px;border-right:1px solid var(--grid2);border-bottom:1px solid var(--grid2);text-decoration:none}
.det:hover{background:#fff}
.frame{position:relative;width:96px;height:96px;border:1px solid var(--grid2);display:grid;place-items:center;color:var(--ink);
background:linear-gradient(var(--grid) 1px,transparent 1px) 0 0/12px 12px,linear-gradient(90deg,var(--grid) 1px,transparent 1px) 0 0/12px 12px,#fff}
.frame .m{width:64px;height:64px;stroke-width:1.5}.frame .thin{stroke-width:.9}
.det h3{margin:0;font-size:19px;font-weight:600;font-stretch:92%}.det p{margin:4px 0 8px;color:var(--pencil);font-size:14px;line-height:1.4}
.tb{display:flex;border:1px solid var(--ink);width:max-content;font-size:12.5px}
.tb span{padding:2px 8px;border-right:1px solid var(--ink)}.tb span:last-child{border:0}.tb em{font-style:normal;color:var(--pencil);margin-right:5px}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:26px}
.nextup{display:grid;grid-template-columns:96px 1fr;gap:16px;align-items:start}
.nextup h3{margin:0 0 4px;font-size:18px;font-weight:600}.nextup p{margin:0 0 10px;color:var(--pencil);font-size:14px}
.shelf{display:grid;grid-template-columns:repeat(2,1fr);gap:0;border-top:1px solid var(--grid2);border-left:1px solid var(--grid2);margin-top:12px}
.shelf a{display:grid;grid-template-columns:34px 1fr;gap:10px;align-items:center;padding:7px 10px;border-right:1px solid var(--grid2);
border-bottom:1px solid var(--grid2);text-decoration:none;font-size:13px;line-height:1.25}
.shelf a:hover{background:#fff}.shelf .m{width:30px;height:30px;stroke-width:1.8}
.shead{display:flex;justify-content:space-between;align-items:center}
/* idea page */
.ihead{display:grid;grid-template-columns:1fr 430px;gap:28px;align-items:start}
.crumb{font-size:14px;color:var(--pencil);margin-bottom:6px}.crumb a{color:var(--blue)}
table.tblock{border-collapse:collapse;background:var(--sheet);width:100%;font-size:13.5px;border:2px solid var(--ink)}
.tblock td{border:1px solid var(--ink);padding:5px 8px;vertical-align:top}
.tblock td small{display:block;font-size:11px;color:var(--pencil);font-stretch:87.5%}
.chainbox{margin:22px 0 8px;background:var(--sheet);border:1px solid var(--grid2);padding:6px 14px 0}
.chain{width:100%;height:auto;display:block;font-family:Bahnschrift,sans-serif;font-size:14px;fill:var(--ink)}
.chain path{stroke:var(--ink);stroke-width:1.5;fill:none}.chain .ext{stroke-width:.9;stroke:var(--pencil)}
.chain .dot{fill:var(--ink)}.chain .d{fill:var(--pencil);font-size:13px}
.chain .dim{stroke-dasharray:830;stroke-dashoffset:830;animation:draw 1.1s .2s cubic-bezier(.4,0,.2,1) forwards}
.chain .dimv{stroke-dasharray:210;stroke-dashoffset:210;animation:draw 1.1s .2s cubic-bezier(.4,0,.2,1) forwards}
.chain.v{display:none}
@keyframes draw{to{stroke-dashoffset:0}}
.tabs{display:flex;gap:0;margin:22px 0 0;border-bottom:1.5px solid var(--ink)}
.tabs a{padding:8px 16px;border:1.5px solid transparent;border-bottom:0;text-decoration:none;color:var(--pencil);margin-bottom:-1.5px;font-size:15px}
.tabs a.on{border-color:var(--ink);background:var(--sheet);color:var(--ink);font-weight:600}
.tabs a small{color:var(--faint);margin-left:5px}
.cols{display:grid;grid-template-columns:1fr 330px;gap:26px;align-items:start}
.convo{background:var(--sheet);border:1.5px solid var(--ink);border-top:0}
.msg{display:grid;grid-template-columns:62px 62px 1fr;gap:10px;padding:11px 16px;border-top:1px solid var(--grid)}
.msg:first-child{border-top:0}
.msg .w{font-size:13px;color:var(--pencil);font-stretch:87.5%;padding-top:1px}.msg .who{font-weight:600;color:var(--ink)}
.msg.claude .who{color:var(--blue)}
.msg p{margin:0;max-width:68ch}.msg.you p{color:var(--ink)}.msg.claude p{color:#2c3b4c}
.msg a.more{color:var(--blue);font-size:14px}
.ticks{display:flex;gap:2px;margin-top:7px}.ticks i{width:7px;height:10px;border:1px solid var(--pencil)}
.ticks i.was{background:var(--grid2);border-color:var(--grid2)}.ticks i.on{background:var(--ink);border-color:var(--ink)}
.u{font-weight:600}
.side2 .cloud{padding:6px 8px}
.side2 h2{font-size:17px;margin-bottom:8px}
.side2 p{margin:0 0 12px;font-size:14px;color:var(--pencil)}
.stack{display:flex;flex-direction:column;gap:8px;align-items:stretch}.stack .btn{justify-content:center}
.ask{display:grid;grid-template-columns:1fr auto auto;gap:10px;align-items:center;margin-top:16px;background:var(--sheet);
border:1.5px solid var(--ink);padding:10px 10px 10px 16px}
.ask .ph{color:var(--faint)}.ask .clip{width:22px;height:22px;stroke-width:2;color:var(--pencil)}
@media (max-width:760px){
.app{grid-template-columns:1fr}
.side{position:static;height:auto;border-right:0;border-bottom:1.5px solid var(--ink);padding:14px 16px 12px}
.side .blk,.side .wk{display:none}.side .mob{display:block}
.menu{flex-direction:row;flex-wrap:nowrap;overflow:auto;gap:4px;margin:12px -4px 0}
.menu a{margin:0;border:1px solid var(--grid2);padding:4px 10px;font-size:14px!important;margin-top:0!important;white-space:nowrap;gap:6px}
main{padding:20px 16px 40px}
h1{font-size:34px}
.ihead,.cols,.row2,.grid4{grid-template-columns:1fr}
.shelf{grid-template-columns:1fr 1fr}
.msg{grid-template-columns:1fr;gap:2px}.msg .w{display:inline}
.msg .who{display:inline;margin-left:8px}
.compose{grid-template-columns:1fr auto}.compose .sel{display:none}
.tabs{overflow:auto}.tabs a{white-space:nowrap;padding:8px 11px}
.chain.h{display:none}.chain.v{display:block;font-size:15px}.chainbox{padding:12px 12px 4px}
}
.mob{display:none;font-size:13px;color:var(--pencil);margin-top:10px}.mob b{color:var(--ink)}
""".replace("CLOUD", cloud_uri(red)) + ACTIVE.replace("ACTIVE", "color:var(--ink);font-weight:600;border-left-color:var(--ink);background:#fff")

    week = []
    for p, t, k in WEEK:
        el = ('<svg class="el" viewBox="0 0 11 9"><path d="M1 1h9L5.5 8z"/></svg>' if k in ("f", "line", "cap") else "<span></span>")
        label = {"line": f"{t}, the pace line", "open": t, "used": t}.get(k, t)
        week.append(f'<div class="r {k}"><i></i>{el}<span class="p">{p}</span><span class="t">{label}</span></div>')
    side = f"""<aside class="side"><div class="brand">{pic('bulb')}Idea thinkerer</div>{menu('cnt')}
<div class="mob">Week <b>79%</b>, line at 83% by 21:35. Nothing running.</div>
<div class="blk"><div class="lbl">5-hour window <b>not measured yet</b></div>
<div class="scale"><span class="stop"></span></div><div class="sc"><span>0</span><span>85: runs stop</span></div>
<p class="cap">Probably started after 19:50, when you used Claude. It's measured once you've been away 20 minutes.</p></div>
<div class="blk"><div class="lbl">This week <b>79%</b></div><div class="wk">{''.join(week)}</div>
<div class="foot">Resets Wed 01:00. <a href="#settings">The week in detail</a></div>
<div class="choice">Max by day, max at night. Builds may start a window.</div></div>
<div class="blk now">Nothing running<small>Next check at 20:51</small><p style="margin:10px 0 0"><a class="btn" href="#pause">Pause idle runs</a></p></div>
</aside>"""

    cards = "".join(f"""<a class="det" href="#idea"><span class="frame">{pic(w['motif'])}</span><span><h3>{E(w['title'])}</h3>
<p>{E(w['line'])}</p><span class="tb"><span><em>From</em>{E(w['src'])}</span><span><em>Steps</em>{w['steps']}</span><span><em>Waiting</em>{w['days']} days</span></span></span></a>"""
                    for w in WAITING)
    shelf = "".join(f'<a href="#ideas">{pic(m)}<span>{E(t)}</span></a>' for t, m, _ in SHELF)
    ideas = f"""<section id="ideas" class="screen"><h1>Ideas</h1>
<p class="sub">What you've written, and the proposals waiting for your decision.</p>
<div class="compose"><span class="ph">A new idea. A rough line is enough, in Turkish or English.</span>
<span class="sel">About a project: none</span>{pic('clip', 'm clip')}<a class="btn ink" href="#ideas">Add idea</a></div>
<div class="cloud waiting"><div class="head">{rev('4')}<h2>Waiting for your decision</h2>
<span class="note">Approve, ask for changes, or reject</span></div><div class="grid4">{cards}</div></div>
<div class="row2"><div class="panel"><h2>Next to be written</h2><div class="nextup" style="margin-top:12px">
<span class="frame">{pic(NEXT['motif'])}</span><div><h3>{E(NEXT['title'])}</h3><p>{E(NEXT['line'])}. Gemini's suggestion.</p>
<a class="btn" href="#ideas">Write it now</a> <span style="color:var(--pencil);font-size:13px;margin-left:6px">{NEXT['cost']}</span></div></div></div>
<div class="panel"><div class="shead"><h2>Suggestions <span style="color:var(--pencil);font-weight:400">8</span></h2>
<a class="btn" href="#ideas">Give me 5 new ideas</a></div><div class="shelf">{shelf}</div></div></div></section>"""

    rows = []
    for who, when, kind, text, extra in CONVO:
        body = f"<p>{E(text)}</p>"
        if kind == "answer":
            body = f'<p><span class="u">What I understood:</span> {E(text)}</p>'
        if kind == "build":
            body += ticks1(*extra)
        if kind in ("proposal", "guide"):
            body += f'<a class="more" href="#idea">{extra}</a>'
        rows.append(f'<div class="msg {who}"><span class="w">{when}</span><span class="w who">{WHO[who]}</span><div>{body}</div></div>')
    idea = f"""<section id="idea" class="screen"><div class="ihead"><div><div class="crumb"><a href="#idea">Projects</a></div>
<h1>Watch Companion</h1><p class="sub">Stremio-linked recommender powered by Claude, with a campus Wi-Fi queue for Stremio's own download links.</p></div>
<table class="tblock"><tr><td><small>Type</small>New app, Python</td><td><small>Started</small>Dec 2</td><td><small>Finished</small>Dec 7</td></tr>
<tr><td><small>Built by</small>Claude, 34 steps</td><td><small>Checked by</small>You</td><td><small>Changes</small>1, on Dec 6</td></tr>
<tr><td colspan="3"><small>Folder</small>watch-companion in your Projects folder</td></tr></table></div>
<div class="chainbox">{chain1().replace('class="chain"', 'class="chain h"', 1)}{chain1_phone().replace('class="chain"', 'class="chain v"', 1)}</div>
<nav class="tabs"><a class="on" href="#idea">Conversation</a><a href="#idea">Proposal</a><a href="#idea">Guide book</a>
<a href="#idea">Progress<small>34/34</small></a><a href="#idea">Files</a></nav>
<div class="cols"><div><div class="convo">{''.join(rows)}</div>
<div class="ask"><span class="ph">A new idea for Watch Companion: what should it do next?</span>{pic('clip', 'm clip')}<a class="btn ink" href="#idea">Add idea</a></div></div>
<div class="side2" style="margin-top:14px"><div class="cloud"><div style="display:flex;gap:8px;align-items:center">{rev('1')}<h2 style="margin:0">Take the result</h2></div>
<p style="margin-top:8px">Finished on Dec 7. Open it, read the report, and run its tests first.</p>
<div class="stack"><a class="btn ink" href="#idea">Open in VS Code</a><a class="btn" href="#idea">Read the report</a>
<a class="btn" href="#idea">Register as a project</a></div></div></div></div></section>"""
    return page("Idea thinkerer: drawing sheet", css, f'<div class="app">{side}<main>{ideas}{idea}</main></div>')


# ================================================================ look 2: night shift

def polar(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def arc(cx, cy, r, h1, h2):
    a, b = h1 * 15, h2 * 15
    if b <= a:
        b += 360
    x1, y1 = polar(cx, cy, r, a)
    x2, y2 = polar(cx, cy, r, b)
    large = 1 if b - a > 180 else 0
    return f"M{x1:.1f} {y1:.1f}A{r} {r} 0 {large} 1 {x2:.1f} {y2:.1f}"


def dial() -> str:
    c, R, r = 90, 70, 56
    now = 20 + 50 / 60
    hours = "".join(
        f'<text x="{polar(c, c, 84, h * 15)[0]:.1f}" y="{polar(c, c, 84, h * 15)[1] + 4:.1f}" text-anchor="middle">{h:02d}</text>'
        for h in (0, 6, 12, 18))
    ticks = "".join(f'<path d="M{polar(c, c, R + 6, h * 15)[0]:.1f} {polar(c, c, R + 6, h * 15)[1]:.1f}L'
                    f'{polar(c, c, R + 9, h * 15)[0]:.1f} {polar(c, c, R + 9, h * 15)[1]:.1f}" class="tk"/>' for h in range(24))
    stars = "".join(f'<circle cx="{polar(c, c, R - 18 + (i % 3) * 5, (23 + i * 0.9) * 15)[0]:.1f}" '
                    f'cy="{polar(c, c, R - 18 + (i % 3) * 5, (23 + i * 0.9) * 15)[1]:.1f}" r="{0.7 + (i % 2) * .4}" class="st"/>'
                    for i in range(10))
    nx, ny = polar(c, c, R, now * 15)
    rx1, ry1 = polar(c, c, r - 7, 0 + 50 / 60 * 15)
    rx2, ry2 = polar(c, c, r + 7, 0 + 50 / 60 * 15)
    return f"""<svg class="dial" viewBox="0 0 180 180" aria-label="20:50 now; night 23:00 to 08:00; the 5-hour window probably runs from after 19:50 to about 00:50">
<circle cx="{c}" cy="{c}" r="{R}" class="track"/><path d="{arc(c, c, R, 23, 8)}" class="night"/>{ticks}{stars}{hours}
<path d="{arc(c, c, r, 19 + 50 / 60, 23 + 50 / 60)}" class="win"/><path d="{arc(c, c, r, 23 + 50 / 60, 24 + 50 / 60)}" class="last"/>
<path d="M{rx1:.1f} {ry1:.1f}L{rx2:.1f} {ry2:.1f}" class="reset"/>
<circle cx="{nx:.1f}" cy="{ny:.1f}" r="9" class="halo"/><circle cx="{nx:.1f}" cy="{ny:.1f}" r="5" class="now"/>
<text x="{c}" y="{c + 4}" text-anchor="middle" class="big">20:50</text><text x="{c}" y="{c + 22}" text-anchor="middle" class="small">Monday</text></svg>"""


def moon(f: float, size: int = 34) -> str:
    cx = cy = 18
    r = 14
    if f <= 0:
        lit = ""
    elif f >= 1:
        lit = f'<circle cx="{cx}" cy="{cy}" r="{r}" class="lit"/>'
    else:
        rx = r * abs(1 - 2 * f)
        s = 1 if f > .5 else 0
        lit = (f'<path class="lit" d="M{cx} {cy - r}A{r} {r} 0 0 1 {cx} {cy + r}A{rx:.1f} {r} 0 0 {s} {cx} {cy - r}z"/>')
    return (f'<svg class="moon" viewBox="0 0 36 36" width="{size}" height="{size}" aria-hidden="true">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" class="disc"/>{lit}</svg>')


def dots2(a: int, b: int) -> str:
    cells = "".join(f'<i class="{"on" if a <= n <= b else "was" if n < a else ""}"></i>' for n in range(1, 35))
    return f'<span class="dots" aria-label="steps {a} to {b} of 34">{cells}</span>'


def look2() -> str:
    css = """
:root{--deep:#0E1629;--night:#131D33;--band:#192540;--line:#28375A;--moon:#E8ECF4;--mist:#9AA6BE;--dim:#6E7B95;
--lamp:#F2C46D;--lampd:#8F7441;--tide:#7FCFC6}
body{background:var(--night);color:var(--moon);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;font-size:15px;line-height:1.5}
.serif,h1,h2,h3{font-family:"Sitka Heading","Sitka Text",Georgia,serif;font-weight:500}
.app{display:grid;grid-template-columns:280px 1fr;min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;background:var(--deep);border-right:1px solid var(--line);padding:22px 22px 24px}
.brand{display:flex;align-items:center;gap:10px;font-family:"Sitka Heading",Georgia,serif;font-size:21px;font-style:italic}
.brand .m{width:24px;height:24px;color:var(--lamp);stroke-width:1.8}
.menu{display:flex;flex-direction:column;margin:20px 0 8px}
.menu a{display:flex;justify-content:space-between;align-items:center;padding:6px 12px;margin:0 -12px;border-radius:9px;color:var(--mist);text-decoration:none;font-size:15px}
.menu a:hover{color:var(--moon);background:#ffffff08}
.menu a:nth-child(5){margin-top:10px}
.cnt{min-width:22px;height:22px;border-radius:11px;background:var(--lamp);color:var(--deep);font-size:12px;font-weight:700;display:grid;place-items:center;padding:0 6px}
.dial{width:180px;height:180px;display:block;margin:8px auto 0;font-family:"Segoe UI Variable Small","Segoe UI",sans-serif}
.dial .track{fill:none;stroke:#1B2742;stroke-width:12}.dial .night{fill:none;stroke:#34488A;stroke-width:12}
.dial .tk{stroke:var(--dim);stroke-width:1}.dial text{fill:var(--dim);font-size:9.5px}.dial .st{fill:#C9D4F0;opacity:.75}
.dial .win{fill:none;stroke:var(--lamp);stroke-width:3;stroke-dasharray:2 4;stroke-linecap:round;opacity:.85}
.dial .last{fill:none;stroke:var(--lamp);stroke-width:5;stroke-linecap:round}
.dial .reset{stroke:var(--moon);stroke-width:1.6}
.dial .halo{fill:#F2C46D2e}.dial .now{fill:var(--lamp)}
.dial .big{font-family:"Sitka Heading",Georgia,serif;font-size:27px;fill:var(--moon);font-variant-numeric:oldstyle-nums}
.dial .small{font-size:10.5px;fill:var(--mist)}
.cap{font-size:12.5px;color:var(--mist);margin:4px 0 0;line-height:1.45}
.cap b{color:var(--moon);font-weight:600}
.blk{border-top:1px solid var(--line);padding-top:14px;margin-top:14px}
.lbl{display:flex;justify-content:space-between;align-items:baseline;color:var(--mist);font-size:13px}
.lbl b{font-family:"Sitka Heading",Georgia,serif;font-size:22px;color:var(--moon);font-weight:500;font-variant-numeric:oldstyle-nums}
.wk{margin-top:6px;font-variant-numeric:oldstyle-nums}
.wk .r{display:grid;grid-template-columns:12px 62px 1fr;gap:8px;align-items:center;min-height:17px;font-size:12.5px;color:var(--dim)}
.wk .r i{align-self:stretch;width:6px;justify-self:center;background:#22305080}
.wk .r.cap i{border-radius:3px 3px 0 0}
.wk .r.gap i{background:none;border-left:1px dotted var(--dim);width:0}
.wk .r.line{color:var(--lamp)}.wk .r.line i{background:linear-gradient(var(--lamp),var(--lamp)) top/100% 2px no-repeat,#22305080;width:12px}
.wk .r.open{min-height:28px;color:var(--tide)}.wk .r.open i{background:var(--tide);opacity:.9}
.wk .r.used{min-height:40px;color:var(--moon)}.wk .r.used i{background:#7C8AA8;border-radius:0 0 3px 3px}
.wk .p{font-family:"Sitka Text",Georgia,serif;font-size:13.5px}
.foot{font-size:12.5px;color:var(--mist);margin-top:8px}.foot a{color:var(--tide)}
.choice{font-size:13px;color:var(--mist);margin-top:4px}
.now p{margin:0;font-size:14px}.now small{color:var(--mist);font-size:12.5px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:8px 16px;border-radius:999px;border:1px solid var(--line);
color:var(--moon);text-decoration:none;font-size:14px;background:transparent;transition:background .2s,border-color .2s}
.btn:hover{background:#ffffff0d;border-color:#3a4b73}
.btn.lamp{background:var(--lamp);border-color:var(--lamp);color:#1d1a12;font-weight:600}.btn.lamp:hover{background:#f6d189}
main{min-width:0;padding:38px 52px 64px}
h1{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-size:50px;line-height:1.05;margin:0;font-weight:500;letter-spacing:-.01em}
.lede{font-family:"Sitka Text",Georgia,serif;font-size:18px;color:var(--mist);margin:10px 0 0;max-width:60ch}
h2{font-size:24px;margin:0}
.compose{display:grid;grid-template-columns:1fr auto auto auto;gap:12px;align-items:center;margin:26px 0 34px;
background:var(--band);border:1px solid var(--line);border-radius:16px;padding:10px 10px 10px 20px}
.compose .ph{font-family:"Sitka Text",Georgia,serif;font-style:italic;color:var(--dim);font-size:17px}
.compose .sel{font-size:13.5px;color:var(--mist)}.compose .clip{width:22px;height:22px;color:var(--mist);stroke-width:2}
.emb{display:grid;place-items:center;border-radius:50%;background:radial-gradient(circle at 35% 30%,#22325a,#16213b 70%);
box-shadow:inset 0 0 0 1px #2f4170;color:var(--lamp)}
.emb .m{stroke-width:1.6}.emb .thin{stroke-width:.8;opacity:.6}
.list{margin-top:12px;border-top:1px solid var(--line)}
.item{display:grid;grid-template-columns:60px 1fr 190px;gap:18px;align-items:center;padding:16px 8px;border-bottom:1px solid var(--line);text-decoration:none;
transition:background .2s}
.item:hover{background:#ffffff06}
.item .emb{width:60px;height:60px}.item .emb .m{width:34px;height:34px}
.item h3{font-size:22px;margin:0;line-height:1.2}.item p{margin:3px 0 0;color:var(--mist);font-size:14.5px;max-width:70ch}
.item .meta{text-align:right;font-size:13px;color:var(--mist)}.item .meta b{display:block;color:var(--lamp);font-weight:600;font-size:13.5px}
.sec{display:flex;align-items:baseline;gap:14px}.sec span{color:var(--mist);font-size:14px}
.two{display:grid;grid-template-columns:1fr 1.25fr;gap:40px;margin-top:40px}
.next{display:grid;grid-template-columns:60px 1fr;gap:16px;margin-top:14px}
.next .emb{width:60px;height:60px}.next .emb .m{width:36px;height:36px}
.next h3{font-size:20px;margin:0}.next p{margin:4px 0 12px;color:var(--mist);font-size:14px}
.shelf{display:grid;grid-template-columns:1fr 1fr;gap:4px 18px;margin-top:12px}
.shelf a{display:grid;grid-template-columns:36px 1fr;gap:10px;align-items:center;padding:7px 0;text-decoration:none;font-size:14px;color:var(--moon)}
.shelf .emb{width:36px;height:36px}.shelf .emb .m{width:21px;height:21px;stroke-width:2}
.shelf a:hover span{color:var(--lamp)}
/* idea */
.ihead{display:grid;grid-template-columns:104px 1fr;gap:24px;align-items:center}
.ihead .emb{width:104px;height:104px}.ihead .emb .m{width:58px;height:58px;stroke-width:1.4}
.crumb{font-size:13.5px;color:var(--mist);margin-bottom:4px}.crumb a{color:var(--tide);text-decoration:none}
.phases{display:grid;grid-template-columns:repeat(5,1fr);margin:30px 0 6px;position:relative}
.phases::before{content:"";position:absolute;left:10%;right:10%;top:17px;border-top:1px solid var(--line)}
.ph{display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;text-align:center}
.moon .disc{fill:var(--night);stroke:#B9C4DC;stroke-width:1.2}.moon .lit{fill:#F4E3B8}
.ph.cur .moon{filter:drop-shadow(0 0 9px #f2c46d80)}
.ph b{font-family:"Sitka Heading",Georgia,serif;font-weight:500;font-size:17px}.ph small{color:var(--mist);font-size:12.5px;margin-top:-4px}
.ph.cur b{color:var(--lamp)}
.tabs{display:flex;gap:26px;margin:28px 0 0;border-bottom:1px solid var(--line)}
.tabs a{padding:10px 0;text-decoration:none;color:var(--mist);font-size:15px;border-bottom:2px solid transparent;margin-bottom:-1px}
.tabs a.on{color:var(--moon);border-bottom-color:var(--lamp)}.tabs small{color:var(--dim);margin-left:4px}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:44px;align-items:start}
.log{position:relative;margin-top:10px}
.log::before{content:"";position:absolute;left:83px;top:18px;bottom:18px;border-left:1px solid var(--line)}
.e{display:grid;grid-template-columns:70px 28px 1fr;gap:0;padding:12px 0}
.e .when{font-family:"Sitka Text",Georgia,serif;color:var(--mist);font-size:14px;text-align:right;padding-right:6px;font-variant-numeric:oldstyle-nums;padding-top:1px}
.e .pin{width:9px;height:9px;border-radius:50%;margin:7px 0 0 9px;background:var(--night);box-shadow:0 0 0 1.5px var(--dim)}
.e.claude .pin{box-shadow:0 0 0 1.5px var(--lamp);background:var(--lampd)}
.e .who{font-size:12.5px;color:var(--mist);display:block;margin-bottom:2px}.e.claude .who{color:var(--lamp)}
.e p{margin:0;font-family:"Sitka Text",Georgia,serif;font-size:16.5px;line-height:1.55;max-width:64ch}
.e.you p{color:var(--moon)}.e.claude p{color:#D6DCE8}
.e a.more{display:inline-block;margin-top:4px;color:var(--tide);font-size:14px;text-decoration:none}
.e .u{font-style:italic;color:var(--lamp)}
.dots{display:flex;flex-wrap:wrap;gap:4px;margin-top:9px}.dots i{width:7px;height:7px;border-radius:50%;background:#26355a}
.dots i.was{background:#57647f}.dots i.on{background:var(--lamp);box-shadow:0 0 5px #f2c46d99}
.result{background:var(--band);border:1px solid var(--line);border-radius:18px;padding:20px;margin-top:20px}
.result h2{font-size:21px}.result p{color:var(--mist);margin:6px 0 16px;font-size:14px}
.stack{display:flex;flex-direction:column;gap:9px}
.ask{display:grid;grid-template-columns:1fr auto auto;gap:12px;align-items:center;margin:16px 0 0 98px;background:var(--band);
border:1px solid var(--line);border-radius:16px;padding:9px 9px 9px 18px}
.ask .ph2{font-family:"Sitka Text",Georgia,serif;font-style:italic;color:var(--dim);font-size:16px}
.ask .clip{width:22px;height:22px;color:var(--mist);stroke-width:2}
@keyframes glow{50%{filter:drop-shadow(0 0 14px #f2c46dcc)}}
.ph.cur .moon{animation:glow 4s ease-in-out infinite}
@media (max-width:760px){
.app{grid-template-columns:1fr}
.side{position:static;height:auto;border-right:0;border-bottom:1px solid var(--line);padding:16px 16px 12px}
.side .blk,.side .dialbox{display:none}.side .mob{display:flex}
.menu{flex-direction:row;overflow:auto;gap:6px;margin:12px 0 0}
.menu a{margin:0!important;border:1px solid var(--line);border-radius:999px;padding:4px 12px;white-space:nowrap;gap:6px;font-size:14px}
main{padding:22px 18px 40px}h1{font-size:36px}
.ihead{grid-template-columns:64px 1fr;gap:14px;align-items:start}.ihead .emb{width:64px;height:64px;margin-top:30px}.ihead .emb .m{width:36px;height:36px}
.lede{font-size:16px}
.phases{grid-template-columns:repeat(5,1fr)}.ph b{font-size:13px}.ph small{font-size:11px}
.cols,.two{grid-template-columns:minmax(0,1fr)}
.item{grid-template-columns:48px 1fr}.item .meta{grid-column:2;text-align:left}.item .meta b{display:inline;margin-right:8px}
.item .emb{width:48px;height:48px}
.log::before{left:13px}.e{grid-template-columns:28px 1fr}.e .when{grid-column:2;text-align:left;order:-1;font-size:13px}
.e .pin{grid-row:1/3;margin-left:9px}
.ask{margin-left:0}.compose{grid-template-columns:1fr auto}.compose .sel{display:none}
.tabs{overflow:auto;gap:18px}.tabs a{white-space:nowrap}
}
.mob{display:none;align-items:center;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--mist)}.mob b{color:var(--moon)}
""" + ACTIVE.replace("ACTIVE", "color:var(--moon);background:#ffffff0d")

    week = []
    for p, t, k in WEEK:
        label = {"line": f"{t}, the pace line"}.get(k, t)
        if k == "gap":
            p, label = "", ""
        week.append(f'<div class="r {k}"><i></i><span class="p">{p}</span><span class="t">{label}</span></div>')
    side = f"""<aside class="side"><div class="brand">{pic('bulb')}Idea thinkerer</div>{menu('cnt')}
<div class="mob"><span>Week <b>79%</b>, line 83% at 21:35</span><span>All quiet</span></div>
<div class="blk dialbox">{dial()}<p class="cap"><b>5-hour window:</b> probably started after 19:50. The bright arc is its last hour,
when idle runs may start. Measured once you've been away 20 minutes.</p></div>
<div class="blk"><div class="lbl">This week <b>79%</b></div><div class="wk">{''.join(week)}</div>
<div class="foot">Resets Wednesday at 01:00. <a href="#settings">The week</a></div>
<div class="choice">Max by day and at night. Builds may start a window.</div></div>
<div class="blk now"><p>All quiet. <small>Next check at 20:51.</small></p><p style="margin-top:10px"><a class="btn" href="#pause">Pause idle runs</a></p></div></aside>"""

    items = "".join(f"""<a class="item" href="#idea"><span class="emb">{pic(w['motif'])}</span><span><h3>{E(w['title'])}</h3>
<p>{E(w['line'])}</p></span><span class="meta"><b>Waiting {w['days']} days</b>{w['steps']} steps, about 2 windows<br>{E(w['src'])}</span></a>"""
                    for w in WAITING)
    shelf = "".join(f'<a href="#ideas"><span class="emb">{pic(m)}</span><span>{E(t)}</span></a>' for t, m, _ in SHELF)
    ideas = f"""<section id="ideas" class="screen"><h1>Ideas</h1>
<p class="lede">Four proposals are waiting for you. The next one gets written in the last hour of a 5-hour window.</p>
<div class="compose"><span class="ph">A new idea. A rough line is enough, in Turkish or English…</span><span class="sel">About a project</span>
{pic('clip', 'm clip')}<a class="btn lamp" href="#ideas">Add idea</a></div>
<div class="sec"><h2>Waiting for your decision</h2><span>approve, ask for changes, or reject</span></div><div class="list">{items}</div>
<div class="two"><div><h2>Next to be written</h2><div class="next"><span class="emb">{pic(NEXT['motif'])}</span><div><h3>{E(NEXT['title'])}</h3>
<p>{E(NEXT['line'])}. Gemini's suggestion, {NEXT['cost']}.</p><a class="btn" href="#ideas">Write it now</a></div></div></div>
<div><div class="sec" style="justify-content:space-between"><h2>On the shelf</h2><a class="btn" href="#ideas">Give me 5 new ideas</a></div>
<div class="shelf">{shelf}</div></div></div></section>"""

    entries = []
    for who, when, kind, text, extra in CONVO:
        body = f"<p>{E(text)}</p>"
        if kind == "answer":
            body = f'<p><span class="u">What I understood:</span> {E(text)}</p>'
        if kind == "build":
            body += dots2(*extra)
        if kind in ("proposal", "guide"):
            body += f'<a class="more" href="#idea">{extra}</a>'
        entries.append(f'<div class="e {who}"><span class="when">{when}</span><span class="pin"></span><div><span class="who">{WHO[who]}</span>{body}</div></div>')
    phases = "".join(f'<div class="ph{" cur" if i == 4 else ""}">{moon(f)}<b>{n}</b><small>{d}</small></div>'
                     for i, (f, n, d) in enumerate([(0, "Idea", "Dec 2"), (.25, "Proposal", "Dec 3"), (.5, "Guide book", "Dec 6"),
                                                    (.78, "Building", "Dec 3 to 7"), (1, "Done", "Dec 7")]))
    idea = f"""<section id="idea" class="screen"><div class="ihead"><span class="emb">{pic('film')}</span><div>
<div class="crumb"><a href="#idea">Projects</a></div><h1>Watch Companion</h1>
<p class="lede" style="margin-top:6px">A Stremio-linked recommender powered by Claude, with a campus Wi-Fi queue for Stremio's own download links.</p></div></div>
<div class="phases">{phases}</div>
<nav class="tabs"><a class="on" href="#idea">Conversation</a><a href="#idea">Proposal</a><a href="#idea">Guide book</a>
<a href="#idea">Progress<small>34 of 34</small></a><a href="#idea">Files</a></nav>
<div class="cols"><div><div class="log">{''.join(entries)}</div>
<div class="ask"><span class="ph2">A new idea for Watch Companion…</span>{pic('clip', 'm clip')}<a class="btn lamp" href="#idea">Add idea</a></div></div>
<div class="result"><h2>Ready for you</h2><p>Finished on Monday. Open it, read the report, and run its tests first.</p>
<div class="stack"><a class="btn lamp" href="#idea">Open in VS Code</a><a class="btn" href="#idea">Read the report</a>
<a class="btn" href="#idea">Register as a project</a></div></div></div></section>"""
    return page("Idea thinkerer: night shift", css, f'<div class="app">{side}<main>{ideas}{idea}</main></div>')


# ================================================================ look 3: covers

HUES = {"cobalt": ("#2F54EB", "#fff"), "sun": ("#FFC21A", "#1A1C29"), "tangerine": ("#FF8F1F", "#1A1C29"),
        "mint": ("#14B88A", "#fff"), "grape": ("#7B4DFF", "#fff"), "pink": ("#FF5C9A", "#fff"),
        "sky": ("#2FB0F0", "#0D2233"), "lime": ("#9ED532", "#1A1C29")}


def cover_style(hue: str) -> str:
    bg, fg = HUES[hue]
    return f"--c:{bg};--f:{fg}"


def quilt() -> str:
    shades = {3: "#C9D4FB", 4: "#9DB0F7", 5: "#6F8BF2", 6: "#4A6CEE", 7: "#2F54EB"}
    cells = "".join(f'<i style="background:{shades[d]}" title="step {n + 1}, Dec {d}"></i>' for n, d in enumerate(STEP_DAYS))
    legend = "".join(f'<span><i style="background:{shades[d]}"></i>Dec {d}: {STEP_DAYS.count(d)}</span>' for d in shades)
    return f'<div class="quilt" aria-label="34 steps, coloured by the day each was built">{cells}</div><div class="legend">{legend}</div>'


def bar3(a: int, b: int) -> str:
    cells = "".join(f'<i class="{"on" if a <= n <= b else "was" if n < a else ""}"></i>' for n in range(1, 35))
    return f'<span class="seg" aria-label="steps {a} to {b} of 34">{cells}</span>'


def look3() -> str:
    css = """
:root{--base:#ECEEF4;--card:#fff;--ink:#181B2A;--soft:#596078;--line:#DCE0EA;--cobalt:#2F54EB;--sun:#FFC21A;--mint:#14B88A;--pink:#FF5C9A}
body{background:var(--base);color:var(--ink);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;font-size:15px;line-height:1.45}
.fr,h1,h2,h3{font-family:"Franklin Gothic Medium","Franklin Gothic","Arial Narrow",sans-serif;font-weight:400}
.app{display:grid;grid-template-columns:286px 1fr;min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;padding:14px 0 14px 14px}
.sheet{background:var(--card);border-radius:26px;padding:20px 18px;min-height:calc(100vh - 28px)}
.brand{display:flex;align-items:center;gap:10px;font-family:"Franklin Gothic Medium",sans-serif;font-size:21px}
.brand span.ic{width:34px;height:34px;border-radius:11px;background:var(--sun);display:grid;place-items:center}
.brand .m{width:22px;height:22px;stroke-width:2.2}
.menu{display:flex;flex-direction:column;gap:2px;margin:18px 0 4px}
.menu a{display:flex;justify-content:space-between;align-items:center;padding:9px 12px;border-radius:14px;text-decoration:none;font-size:15.5px;color:var(--soft);transition:background .15s}
.menu a:hover{background:#F2F3F8;color:var(--ink)}
.menu a:nth-child(5){margin-top:8px}
.cnt{background:var(--pink);color:#fff;border-radius:999px;font-size:12px;font-weight:700;padding:1px 8px}
.blk{background:#F4F5F9;border-radius:18px;padding:13px 14px;margin-top:10px}
.lbl{display:flex;justify-content:space-between;align-items:baseline;font-size:13px;color:var(--soft)}
.lbl b{font-family:"Franklin Gothic Medium",sans-serif;font-weight:400;font-size:24px;color:var(--ink)}
.pill{height:14px;border-radius:7px;margin:8px 0 4px;background:repeating-linear-gradient(-45deg,#D9DDE8 0 6px,#E9EBF2 6px 12px);position:relative}
.pill .stop{position:absolute;left:85%;top:-4px;bottom:-4px;width:3px;border-radius:2px;background:var(--ink)}
.cap{font-size:12.5px;color:var(--soft);margin:4px 0 0}
.wk{display:grid;grid-template-columns:30px 1fr;gap:0 12px;margin-top:10px}
.col{display:flex;flex-direction:column;border-radius:15px;overflow:hidden;background:#E3E6EF}
.col i{display:block}
.labels{display:flex;flex-direction:column;font-size:12.5px;color:var(--soft);font-variant-numeric:tabular-nums}
.labels span{display:flex;align-items:center;gap:6px}.labels b{font-weight:600;color:var(--ink);width:50px}
.foot{font-size:12.5px;color:var(--soft);margin-top:10px}.foot a{color:var(--cobalt)}
.choice{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.chip{font-size:12px;border-radius:999px;padding:2px 9px;background:#fff;border:1px solid var(--line)}
.now{display:flex;align-items:center;justify-content:space-between;gap:8px}.now small{display:block;color:var(--soft);font-size:12.5px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;border-radius:999px;padding:9px 18px;font-size:14.5px;font-weight:600;text-decoration:none;
border:2px solid var(--ink);background:transparent;transition:transform .15s,background .15s}
.btn:hover{transform:translateY(-1px)}.btn.ink{background:var(--ink);color:#fff}.btn.sm{padding:5px 12px;font-size:13px}
.btn.white{background:#fff;color:var(--ink);border-color:#fff}.btn.ghost{border-color:#ffffffa0;color:#fff}
main{min-width:0;padding:26px 34px 60px}
h1{font-size:56px;line-height:1;margin:6px 0 0;letter-spacing:-.01em}
h2{font-size:26px;margin:0;line-height:1.1}
.compose{display:grid;grid-template-columns:1fr auto auto auto;gap:10px;align-items:center;margin:20px 0 30px;background:var(--card);border-radius:999px;padding:8px 8px 8px 24px}
.compose .ph{color:#9097AB;font-size:16px}.compose .sel{font-size:13.5px;color:var(--soft);background:#F2F3F8;border-radius:999px;padding:6px 12px}
.compose .clip{width:24px;height:24px;stroke-width:2;color:var(--soft)}
.sec{display:flex;align-items:center;gap:10px;margin-bottom:14px}.sec .cnt{font-size:14px;padding:2px 10px}
.sec small{color:var(--soft);font-size:14px}
.covers{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}
.cover{position:relative;display:flex;flex-direction:column;justify-content:space-between;aspect-ratio:4/5;border-radius:22px;padding:18px;
background:var(--c);color:var(--f);text-decoration:none;overflow:hidden;transition:transform .25s cubic-bezier(.3,.7,.4,1)}
.cover:hover{transform:translateY(-4px) rotate(-.6deg)}
.cover .m{width:118px;height:118px;stroke-width:1.5;margin:-4px 0 0 -6px}.cover .thin{stroke-width:.9}
.cover .big{position:absolute;right:-34px;top:-30px;width:170px;height:170px;opacity:.18;stroke-width:1.2}
.cover h3{font-size:27px;line-height:1.02;margin:0;font-family:"Franklin Gothic Medium Cond","Franklin Gothic Medium",sans-serif}
.cover p{margin:7px 0 10px;font-size:13.5px;line-height:1.35;opacity:.9;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.tags{display:flex;gap:6px;flex-wrap:wrap}.tags span{font-size:12px;font-weight:600;border-radius:999px;padding:2px 9px;background:color-mix(in srgb,var(--f) 16%,transparent)}
.row2{display:grid;grid-template-columns:1.1fr 1fr;gap:18px;margin-top:22px}
.wide{display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:center;border-radius:22px;padding:20px 22px;background:var(--c);color:var(--f)}
.wide .m{width:120px;height:90px;stroke-width:1.8}
.wide h3{font-size:23px;margin:0;line-height:1.05}.wide p{margin:6px 0 12px;font-size:13.5px;opacity:.92}
.wide small{display:block;font-size:12px;opacity:.85;margin-top:8px}
.shelfbox{background:var(--card);border-radius:22px;padding:18px 18px 16px}
.shelf{display:grid;grid-template-columns:repeat(4,1fr);gap:12px 10px;margin-top:12px}
.shelf a{text-decoration:none;font-size:12.5px;line-height:1.25}
.shelf .t{display:grid;place-items:center;aspect-ratio:1;border-radius:14px;background:var(--c);color:var(--f);margin-bottom:6px;transition:transform .2s}
.shelf a:hover .t{transform:scale(1.04)}
.shelf .m{width:44px;height:44px;stroke-width:2}
/* idea */
.hero{position:relative;border-radius:28px;background:var(--cobalt);color:#fff;padding:26px 30px 26px;overflow:hidden;min-height:236px}
.hero .art{position:absolute;right:-30px;top:-50px;width:400px;height:400px;stroke-width:1.1;color:#fff;opacity:.95}
.hero .art .fill{fill:var(--sun)}
.hero .art rect,.hero .art path{stroke-dasharray:240;stroke-dashoffset:240;animation:draw 1.4s .15s cubic-bezier(.4,0,.2,1) forwards}
@keyframes draw{to{stroke-dashoffset:0}}
.crumb{font-size:13.5px;opacity:.85}.crumb a{color:#fff}
.hero h1{font-size:62px;margin-top:8px}.hero p{max-width:52ch;margin:8px 0 16px;font-size:16px;opacity:.92}
.hero .tags span{background:#ffffff26;color:#fff;font-size:12.5px;padding:3px 11px}
.hero .acts{display:flex;gap:10px;margin-top:18px}
.stages{display:grid;grid-template-columns:repeat(5,1fr);gap:8px;margin:18px 0 0}
.st{display:flex;align-items:center;gap:10px;background:var(--card);border-radius:16px;padding:10px 12px}
.st .ok{width:28px;height:28px;border-radius:50%;background:var(--mint);display:grid;place-items:center;flex:none}
.st .ok svg{width:16px;height:16px;stroke:#fff;stroke-width:2.6;fill:none}
.st b{display:block;font-family:"Franklin Gothic Medium",sans-serif;font-weight:400;font-size:16px;line-height:1.1}.st small{color:var(--soft);font-size:12.5px}
.st.cur{background:var(--ink);color:#fff}.st.cur small{color:#C9CCDA}
.seg2{display:flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;width:max-content;margin:22px 0 14px}
.seg2 a{padding:7px 16px;border-radius:999px;text-decoration:none;font-size:14px;color:var(--soft)}
.seg2 a.on{background:var(--ink);color:#fff}.seg2 small{opacity:.7;margin-left:4px}
.cols{display:grid;grid-template-columns:1fr 300px;gap:22px;align-items:start}
.chat{display:flex;flex-direction:column;gap:10px}
.b{max-width:78%;border-radius:20px;padding:11px 15px}
.b.you{align-self:flex-end;background:var(--ink);color:#fff;border-bottom-right-radius:6px}
.b.claude{align-self:flex-start;background:var(--card);border-bottom-left-radius:6px}
.b .meta{display:block;font-size:12px;opacity:.65;margin-bottom:2px}
.b p{margin:0}.b a.more{display:inline-block;margin-top:6px;font-weight:600;color:var(--cobalt);text-decoration:none;font-size:14px}
.b .u{display:block;background:#FFF1C4;border-radius:10px;padding:6px 10px;margin:2px 0 4px;font-weight:600}
.seg{display:flex;gap:2px;margin-top:9px}.seg i{flex:1;height:9px;border-radius:3px;background:#E6E9F2}
.seg i.was{background:#B9C6F8}.seg i.on{background:var(--cobalt)}
.b.done{background:var(--mint);color:#fff}
.rail{display:flex;flex-direction:column;gap:14px}
.card{background:var(--card);border-radius:22px;padding:18px}
.card h2{font-size:20px}.card p{color:var(--soft);font-size:13.5px;margin:6px 0 0}
.quilt{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-top:12px}.quilt i{aspect-ratio:1;border-radius:6px}
.legend{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:10px;font-size:12px;color:var(--soft)}
.legend i{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px}
.ask{display:grid;grid-template-columns:1fr auto auto;gap:10px;align-items:center;margin-top:14px;background:var(--card);border-radius:999px;padding:7px 7px 7px 22px}
.ask .ph{color:#9097AB}.ask .clip{width:24px;height:24px;stroke-width:2;color:var(--soft)}
@media (max-width:760px){
.app{grid-template-columns:1fr}
.side{position:static;height:auto;padding:10px 10px 0}.sheet{min-height:0;padding:14px 14px 12px;border-radius:22px}
.side .blk{display:none}.side .mob{display:flex}
.menu{flex-direction:row;overflow:auto;gap:6px;margin:12px 0 0}.menu a{white-space:nowrap;background:#F2F3F8;padding:6px 12px;gap:6px;font-size:14px;margin:0!important}
main{padding:14px 10px 40px}
h1{font-size:40px}.hero{padding:20px 18px 104px;min-height:0}.hero h1{font-size:40px}
.hero .art{width:170px;height:170px;right:-18px;top:auto;bottom:-50px}
.hero .acts{flex-direction:column}
.covers{grid-template-columns:1fr 1fr;gap:10px}.cover{padding:14px;border-radius:18px}.cover .m{width:80px;height:80px}.cover h3{font-size:21px}
.cover p{-webkit-line-clamp:2}
.row2,.cols{grid-template-columns:1fr}
.stages{grid-template-columns:1fr 1fr 1fr 1fr 1fr;gap:4px}.st{flex-direction:column;padding:8px 4px;gap:4px;text-align:center}.st b{font-size:12.5px}.st small{font-size:10.5px}
.st .ok{width:22px;height:22px}
.b{max-width:90%}.compose{grid-template-columns:1fr auto}.compose .sel,.compose .clip{display:none}
.seg2{max-width:100%;overflow:auto}.seg2 a{white-space:nowrap;padding:7px 12px}
.shelf{grid-template-columns:repeat(4,1fr)}
}
.mob{display:none;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--soft)}.mob b{color:var(--ink)}
""" + ACTIVE.replace("ACTIVE", "background:var(--ink);color:#fff")

    # the weekly column, top to bottom: future (light), the line (sun), open (mint), used (ink)
    col = ('<i style="height:22px;background:#E3E6EF"></i><i style="height:10px;background:repeating-linear-gradient(#E3E6EF 0 3px,#fff 3px 5px)"></i>'
           + "".join('<i style="height:17px;background:#D5DAE6;border-top:1px solid #fff"></i>' for _ in range(7))
           + '<i style="height:17px;background:#D5DAE6;border-top:3px solid var(--sun)"></i>'
           + '<i style="height:30px;background:var(--mint)"></i><i style="height:42px;background:var(--ink)"></i>')
    lab = []
    for p, t, k in WEEK:
        h = {"cap": 22, "gap": 10, "f": 17, "line": 17, "open": 30, "used": 42}[k]
        label = {"line": f"{t}, the pace line"}.get(k, t)
        style = "color:var(--ink);font-weight:600" if k in ("line", "open", "used") else ""
        lab.append(f'<span style="height:{h}px;{style}"><b>{p}</b>{label}</span>' if k != "gap" else f'<span style="height:{h}px"></span>')
    side = f"""<aside class="side"><div class="sheet"><div class="brand"><span class="ic">{pic('bulb')}</span>Idea thinkerer</div>{menu('cnt')}
<div class="mob"><span>Week <b>79%</b>, line 83% at 21:35</span><span>Nothing running</span></div>
<div class="blk"><div class="lbl">5-hour window <span style="font-weight:600;color:var(--ink)">not measured yet</span></div>
<div class="pill"><span class="stop"></span></div><p class="cap">Probably started after 19:50. Runs stop at 85%. It's measured once you've been away 20 minutes.</p></div>
<div class="blk"><div class="lbl">This week <b>79%</b></div><div class="wk"><div class="col">{col}</div><div class="labels">{''.join(lab)}</div></div>
<div class="foot">Resets Wed 01:00. <a href="#settings">The week in detail</a></div>
<div class="choice"><span class="chip">Day: Max</span><span class="chip">Night: Max</span><span class="chip">May start a window</span></div></div>
<div class="blk now"><span>Nothing running<small>Next check at 20:51</small></span><a class="btn sm" href="#pause">Pause</a></div></div></aside>"""

    covers = "".join(f"""<a class="cover" href="#idea" style="{cover_style(w['hue'])}">{pic(w['motif'], 'm big')}{pic(w['motif'])}<div>
<h3>{E(w['title'])}</h3><p>{E(w['line'])}</p><div class="tags"><span>{w['steps']} steps</span><span>{w['days']} days waiting</span></div></div></a>"""
                     for w in WAITING)
    shelf = "".join(f'<a href="#ideas"><span class="t" style="{cover_style(h)}">{pic(m)}</span>{E(t)}</a>' for t, m, h in SHELF)
    ideas = f"""<section id="ideas" class="screen"><h1>Ideas</h1>
<div class="compose"><span class="ph">A new idea. A rough line is enough, in Turkish or English.</span><span class="sel">About a project</span>
{pic('clip', 'm clip')}<a class="btn ink" href="#ideas">Add idea</a></div>
<div class="sec"><h2>Waiting for your decision</h2><span class="cnt">4</span><small>approve, ask for changes, or reject</small></div>
<div class="covers">{covers}</div>
<div class="row2"><div><div class="sec"><h2>Next to be written</h2></div><div class="wide" style="{cover_style(NEXT['hue'])}">{pic(NEXT['motif'])}
<div><h3>{E(NEXT['title'])}</h3><p>{E(NEXT['line'])}.</p><a class="btn white sm" href="#ideas">Write it now</a><small>Gemini's suggestion, {NEXT['cost']}</small></div></div></div>
<div><div class="sec" style="justify-content:space-between"><h2>Suggestions</h2><a class="btn sm" href="#ideas">Give me 5 new ideas</a></div>
<div class="shelfbox"><div class="shelf">{shelf}</div></div></div></div></section>"""

    check = '<svg viewBox="0 0 16 16"><path d="M3.5 8.5l3 3 6-7"/></svg>'
    stages = "".join(f'<div class="st{" cur" if n == "Done" else ""}"><span class="ok">{check}</span><span><b>{n}</b><small>{d}</small></span></div>'
                     for n, d in [("Idea", "Dec 2"), ("Proposal", "Dec 3"), ("Guide book", "Dec 6"), ("Built", "34 steps"), ("Done", "Dec 7")])
    bubbles = []
    for who, when, kind, text, extra in CONVO:
        body = f"<p>{E(text)}</p>"
        if kind == "answer":
            body = f'<span class="u">What I understood</span><p>{E(text)}</p>'
        if kind == "build":
            body += bar3(*extra)
        if kind in ("proposal", "guide"):
            body += f'<a class="more" href="#idea">{extra}</a>'
        cls = f"b {who}" + (" done" if kind == "done" else "")
        bubbles.append(f'<div class="{cls}"><span class="meta">{WHO[who]}, {when}</span>{body}</div>')
    art = MOTIFS["film"]
    idea = f"""<section id="idea" class="screen"><div class="hero"><svg class="art m" viewBox="0 0 48 48" fill="none" stroke="currentColor"
stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{art}</svg><div class="crumb"><a href="#idea">Projects</a></div>
<h1>Watch Companion</h1><p>A Stremio-linked recommender powered by Claude, with a campus Wi-Fi queue for Stremio's own download links.</p>
<div class="tags"><span>New app</span><span>Python</span><span>Finished Dec 7</span></div>
<div class="acts"><a class="btn white" href="#idea">Open in VS Code</a><a class="btn ghost" href="#idea">Register as a project</a></div></div>
<div class="stages">{stages}</div>
<nav class="seg2"><a class="on" href="#idea">Conversation</a><a href="#idea">Proposal</a><a href="#idea">Guide book</a><a href="#idea">Progress<small>34/34</small></a><a href="#idea">Files</a></nav>
<div class="cols"><div><div class="chat">{''.join(bubbles)}</div>
<div class="ask"><span class="ph">A new idea for Watch Companion…</span>{pic('clip', 'm clip')}<a class="btn ink" href="#idea">Add idea</a></div></div>
<div class="rail"><div class="card"><h2>34 steps in 5 days</h2>{quilt()}</div>
<div class="card"><h2>Next for you</h2><p>Read the report, then run its tests in VS Code before you try it with your Stremio account.</p>
<p style="margin-top:12px"><a class="btn sm" href="#idea">Read the report</a></p></div></div></div></section>"""
    return page("Idea thinkerer: covers", css, f'<div class="app">{side}<main>{ideas}{idea}</main></div>')


# ================================================================ look 4: night shift with covers, in two lights

def look4(theme: str) -> str:
    css = """
:root{--bg:#131D33;--side:#0E1629;--card:#192540;--card2:#1F2C4A;--line:#28375A;--text:#E8ECF4;--mist:#9AA6BE;--dim:#6E7B95;
--lamp:#F2C46D;--lamptext:#F2C46D;--onlamp:#1D1A12;--tide:#7FCFC6;--act-bg:#ffffff12;--act-fg:#E8ECF4;
--dial-track:#1B2742;--dial-night:#34488A;--star:#C9D4F0;--moon-disc:#131D33;--moon-ring:#B9C4DC;--moon-lit:#F4E3B8;
--used:#7C8AA8;--future:#223050;--dot-on:#F2C46D;--dot-was:#57647F;--dot-off:#26355A;--cover-filter:brightness(.94) saturate(.95);
--glow:drop-shadow(0 0 9px #f2c46d80);--quilt-base:#AEBBDD}
:root.day{--bg:#ECEEF4;--side:#FFFFFF;--card:#FFFFFF;--card2:#F4F5F9;--line:#DCE0EA;--text:#181B2A;--mist:#596078;--dim:#858CA2;
--lamp:#FFC21A;--lamptext:#8A5F00;--onlamp:#181B2A;--tide:#0E8F7E;--act-bg:#181B2A;--act-fg:#FFFFFF;
--dial-track:#E8EBF2;--dial-night:#C5CEEE;--star:#5D6B99;--moon-disc:#FFFFFF;--moon-ring:#8F98AE;--moon-lit:#FFC21A;
--used:#181B2A;--future:#DDE1EA;--dot-on:#2F54EB;--dot-was:#B9C6F8;--dot-off:#E3E6EF;--cover-filter:none;
--glow:drop-shadow(0 0 7px #ffc21a99);--quilt-base:#F4F5F9}
body{background:var(--bg);color:var(--text);font-family:"Segoe UI Variable Text","Segoe UI",sans-serif;font-size:15px;line-height:1.5}
h1,h2,h3,.serif{font-family:"Sitka Heading","Sitka Text",Georgia,serif;font-weight:500}
.app{display:grid;grid-template-columns:292px 1fr;min-height:100vh}
.side{position:sticky;top:0;height:100vh;overflow:auto;padding:14px 0 14px 14px}
.sheet{background:var(--side);border-radius:26px;padding:20px 20px 22px;min-height:calc(100vh - 28px)}
:root:not(.day) .sheet{box-shadow:inset 0 0 0 1px #1f2c4a}
.brand{display:flex;align-items:center;gap:11px;font-family:"Sitka Heading",Georgia,serif;font-size:21px;font-style:italic}
.brand .ic{width:34px;height:34px;border-radius:11px;background:var(--lamp);color:var(--onlamp);display:grid;place-items:center;flex:none}
.brand .m{width:22px;height:22px;stroke-width:2.1}
.menu{display:flex;flex-direction:column;gap:1px;margin:18px 0 6px}
.menu a{display:flex;justify-content:space-between;align-items:center;padding:8px 12px;border-radius:13px;text-decoration:none;color:var(--mist);font-size:15px;transition:background .15s}
.menu a:hover{background:var(--card2);color:var(--text)}
.menu a:nth-child(5){margin-top:8px}
.cnt{min-width:22px;height:22px;border-radius:11px;background:var(--lamp);color:var(--onlamp);font-size:12px;font-weight:700;display:grid;place-items:center;padding:0 6px}
.blk{border-top:1px solid var(--line);padding-top:14px;margin-top:14px}
.dial{width:172px;height:172px;display:block;margin:2px auto 0;font-family:"Segoe UI Variable Small","Segoe UI",sans-serif}
.dial .track{fill:none;stroke:var(--dial-track);stroke-width:12}.dial .night{fill:none;stroke:var(--dial-night);stroke-width:12}
.dial .tk{stroke:var(--dim);stroke-width:1}.dial text{fill:var(--dim);font-size:9.5px}.dial .st{fill:var(--star);opacity:.8}
.dial .win{fill:none;stroke:var(--lamp);stroke-width:3;stroke-dasharray:2 4;stroke-linecap:round}
.dial .last{fill:none;stroke:var(--lamp);stroke-width:5;stroke-linecap:round}
.dial .reset{stroke:var(--text);stroke-width:1.6}.dial .halo{fill:var(--lamp);opacity:.22}.dial .now{fill:var(--lamp)}
.dial .big{font-family:"Sitka Heading",Georgia,serif;font-size:27px;fill:var(--text);font-variant-numeric:oldstyle-nums}
.dial .small{font-size:10.5px;fill:var(--mist)}
.cap{font-size:12.5px;color:var(--mist);margin:4px 0 0;line-height:1.45}.cap b{color:var(--text);font-weight:600}
.lbl{display:flex;justify-content:space-between;align-items:baseline;color:var(--mist);font-size:13px}
.lbl b{font-family:"Sitka Heading",Georgia,serif;font-size:23px;color:var(--text);font-weight:500;font-variant-numeric:oldstyle-nums}
.wk{margin-top:6px;font-variant-numeric:oldstyle-nums}
.wk .r{display:grid;grid-template-columns:12px 62px 1fr;gap:8px;align-items:center;min-height:17px;font-size:12.5px;color:var(--dim)}
.wk .r i{align-self:stretch;width:7px;justify-self:center;background:var(--future)}
.wk .r.cap i{border-radius:4px 4px 0 0}.wk .r.gap i{background:none;border-left:1px dotted var(--dim);width:0}
.wk .r.line{color:var(--lamptext);font-weight:600}.wk .r.line i{background:linear-gradient(var(--lamp),var(--lamp)) top/100% 3px no-repeat,var(--future);width:13px}
.wk .r.open{min-height:28px;color:var(--tide);font-weight:600}.wk .r.open i{background:var(--tide)}
.wk .r.used{min-height:40px;color:var(--text);font-weight:600}.wk .r.used i{background:var(--used);border-radius:0 0 4px 4px}
.wk .p{font-family:"Sitka Text",Georgia,serif;font-size:13.5px}
.foot{font-size:12.5px;color:var(--mist);margin-top:8px}.foot a{color:var(--tide)}
.choice{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}.chip{font-size:12px;border-radius:999px;padding:2px 9px;border:1px solid var(--line);color:var(--mist)}
.now{display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:14px}.now small{display:block;color:var(--mist);font-size:12.5px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:8px 17px;border-radius:999px;border:1.5px solid var(--line);
color:var(--text);text-decoration:none;font-size:14px;font-weight:600;background:transparent;transition:background .2s,transform .15s}
.btn:hover{background:var(--card2)}.btn.sm{padding:5px 12px;font-size:13px}
.btn.lamp{background:var(--lamp);border-color:var(--lamp);color:var(--onlamp)}.btn.lamp:hover{filter:brightness(1.06)}
.btn.white{background:#fff;border-color:#fff;color:#181B2A}.btn.ghost{border-color:#ffffffa6;color:#fff}.btn.ghost:hover{background:#ffffff1a}
main{min-width:0;padding:28px 38px 64px}
h1{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-size:54px;line-height:1.02;margin:0;letter-spacing:-.01em}
.lede{font-family:"Sitka Text",Georgia,serif;font-size:18px;color:var(--mist);margin:8px 0 0;max-width:62ch}
h2{font-size:25px;margin:0;line-height:1.15}
.compose{display:grid;grid-template-columns:1fr auto auto auto;gap:12px;align-items:center;margin:22px 0 30px;background:var(--card);
border:1px solid var(--line);border-radius:999px;padding:8px 8px 8px 24px}
.compose .ph{font-family:"Sitka Text",Georgia,serif;font-style:italic;color:var(--dim);font-size:17px}
.compose .sel{font-size:13.5px;color:var(--mist);background:var(--card2);border-radius:999px;padding:6px 12px}
.compose .clip,.ask .clip{width:23px;height:23px;color:var(--mist);stroke-width:2}
.sec{display:flex;align-items:baseline;gap:12px;margin-bottom:14px}.sec small{color:var(--mist);font-size:14px}
.covers{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}
.cover{position:relative;display:flex;flex-direction:column;justify-content:space-between;aspect-ratio:4/5;border-radius:22px;padding:18px;
background:var(--c);color:var(--f);text-decoration:none;overflow:hidden;filter:var(--cover-filter);transition:transform .25s cubic-bezier(.3,.7,.4,1)}
.cover:hover{transform:translateY(-4px) rotate(-.6deg)}
.cover>.m{width:112px;height:112px;stroke-width:1.5;margin:-2px 0 0 -6px}.cover .thin{stroke-width:.9}
.cover .big{position:absolute;right:-34px;top:-30px;width:170px;height:170px;opacity:.17;stroke-width:1.2}
.cover h3{font-family:"Sitka Display","Sitka Heading",Georgia,serif;font-weight:700;font-size:27px;line-height:1.02;margin:0}
.cover p{margin:7px 0 10px;font-size:13.5px;line-height:1.35;opacity:.92;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.tags{display:flex;gap:6px;flex-wrap:wrap}.tags span{font-size:12px;font-weight:600;border-radius:999px;padding:2px 9px;background:color-mix(in srgb,var(--f) 17%,transparent)}
.badge{position:absolute;top:14px;right:14px;width:30px;height:30px;border-radius:50%;background:#0000002e;display:grid;place-items:center}
.badge .moon .disc{fill:none;stroke:#FFF6DE;stroke-width:1.6}.badge .moon .lit{fill:#FFF1C9}
.row2{display:grid;grid-template-columns:1.1fr 1fr;gap:18px;margin-top:24px}
.wide{position:relative;display:grid;grid-template-columns:auto 1fr;gap:18px;align-items:center;border-radius:22px;padding:20px 22px;background:var(--c);color:var(--f);filter:var(--cover-filter)}
.wide>.m{width:120px;height:90px;stroke-width:1.8}
.wide h3{font-family:"Sitka Display",Georgia,serif;font-weight:700;font-size:24px;margin:0;line-height:1.05;padding-right:30px}.wide p{margin:6px 0 12px;font-size:13.5px;opacity:.93}
.wide small{display:block;font-size:12px;opacity:.88;margin-top:8px}
.shelfbox{background:var(--card);border-radius:22px;padding:18px 18px 16px}
.shelf{display:grid;grid-template-columns:repeat(4,1fr);gap:12px 10px}
.shelf a{text-decoration:none;font-size:12.5px;line-height:1.25;color:var(--text)}
.shelf .t{display:grid;place-items:center;aspect-ratio:1;border-radius:14px;background:var(--c);color:var(--f);margin-bottom:6px;filter:var(--cover-filter);transition:transform .2s}
.shelf a:hover .t{transform:scale(1.04)}.shelf .m{width:42px;height:42px;stroke-width:2}
/* idea page */
.hero{position:relative;border-radius:28px;background:var(--c);color:#fff;padding:24px 30px 26px;overflow:hidden;min-height:232px;filter:var(--cover-filter)}
.hero .art{position:absolute;right:-24px;top:-46px;width:380px;height:380px;stroke-width:1.1;color:#fff}
.hero .art .fill{fill:var(--sun,#FFC21A)}
.hero .art rect,.hero .art path{stroke-dasharray:240;stroke-dashoffset:240;animation:draw 1.4s .15s cubic-bezier(.4,0,.2,1) forwards}
@keyframes draw{to{stroke-dashoffset:0}}
.crumb{font-size:13.5px;opacity:.88}.crumb a{color:#fff}
.hero h1{font-size:60px;margin-top:6px;font-weight:600}.hero p{max-width:50ch;margin:8px 0 14px;font-size:16.5px;opacity:.94;font-family:"Sitka Text",Georgia,serif}
.hero .tags span{background:#ffffff26;color:#fff;font-size:12.5px;padding:3px 11px}
.hero .acts{display:flex;gap:10px;margin-top:16px}
.phases{display:grid;grid-template-columns:repeat(5,1fr);margin:24px 0 4px;position:relative}
.phases::before{content:"";position:absolute;left:10%;right:10%;top:17px;border-top:1px solid var(--line)}
.ph{display:flex;flex-direction:column;align-items:center;gap:6px;position:relative;text-align:center}
.moon .disc{fill:var(--moon-disc);stroke:var(--moon-ring);stroke-width:1.2}.moon .lit{fill:var(--moon-lit)}
.ph.cur .moon{filter:var(--glow)}
.ph b{font-family:"Sitka Heading",Georgia,serif;font-weight:500;font-size:17px}.ph small{color:var(--mist);font-size:12.5px;margin-top:-4px}
.ph.cur b{color:var(--lamptext)}
.seg2{display:flex;gap:4px;background:var(--card);border-radius:999px;padding:4px;width:max-content;margin:22px 0 16px;border:1px solid var(--line)}
.seg2 a{padding:7px 16px;border-radius:999px;text-decoration:none;font-size:14px;color:var(--mist)}
.seg2 a.on{background:var(--act-bg);color:var(--act-fg)}.seg2 small{opacity:.7;margin-left:4px}
.cols{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:24px;align-items:start}
.chat{display:flex;flex-direction:column;gap:10px}
.b{max-width:80%;border-radius:20px;padding:11px 16px}
.b .meta{display:block;font-size:12px;opacity:.7;margin-bottom:2px}
.b p{margin:0;font-family:"Sitka Text",Georgia,serif;font-size:16px;line-height:1.5}
.b.you{align-self:flex-end;background:var(--c);color:#fff;border-bottom-right-radius:6px;filter:var(--cover-filter)}
.b.claude{align-self:flex-start;background:var(--card);border-bottom-left-radius:6px}
.b a.more{display:inline-block;margin-top:6px;font-weight:600;color:var(--tide);text-decoration:none;font-size:14px}
.b .u{display:inline-block;background:color-mix(in srgb,var(--lamp) 20%,transparent);color:var(--lamptext);border-radius:9px;padding:2px 10px;margin:2px 0 6px;font-weight:600;font-size:13.5px}
.b.done{background:color-mix(in srgb,var(--tide) 22%,var(--card))}
.dots{display:flex;flex-wrap:wrap;gap:4px;margin-top:9px}.dots i{width:7px;height:7px;border-radius:50%;background:var(--dot-off)}
.dots i.was{background:var(--dot-was)}.dots i.on{background:var(--dot-on)}
:root:not(.day) .dots i.on{box-shadow:0 0 5px #f2c46d99}
.rail{display:flex;flex-direction:column;gap:14px}
.card{background:var(--card);border-radius:22px;padding:18px}
.card h2{font-size:21px}.card p{color:var(--mist);font-size:14px;margin:6px 0 14px}
.stack{display:flex;flex-direction:column;gap:9px}
.quilt{display:grid;grid-template-columns:repeat(7,1fr);gap:5px;margin-top:12px}.quilt i{aspect-ratio:1;border-radius:6px}
.legend{display:flex;flex-wrap:wrap;gap:4px 12px;margin-top:10px;font-size:12px;color:var(--mist)}
.legend i{display:inline-block;width:9px;height:9px;border-radius:3px;margin-right:5px}
.ask{display:grid;grid-template-columns:1fr auto auto;gap:10px;align-items:center;margin-top:14px;background:var(--card);border:1px solid var(--line);
border-radius:999px;padding:7px 7px 7px 22px}
.ask .ph2{font-family:"Sitka Text",Georgia,serif;font-style:italic;color:var(--dim);font-size:16px}
@media (max-width:760px){
.app{grid-template-columns:1fr}
.side{position:static;height:auto;padding:10px 10px 0}.sheet{min-height:0;padding:14px 14px 12px;border-radius:22px}
.side .blk{display:none}.side .mob{display:flex}
.menu{flex-direction:row;overflow:auto;gap:6px;margin:12px 0 0}.menu a{white-space:nowrap;background:var(--card2);padding:6px 12px;gap:6px;font-size:14px;margin:0!important}
main{padding:14px 10px 40px}h1{font-size:40px}
.hero{padding:20px 18px 104px;min-height:0}.hero h1{font-size:40px}.hero .art{width:170px;height:170px;right:-18px;top:auto;bottom:-50px}
.hero .acts{flex-direction:column}
.phases .ph b{font-size:13px}.phases .ph small{font-size:11px}
.covers{grid-template-columns:1fr 1fr;gap:10px}.cover{padding:14px;border-radius:18px}.cover>.m{width:80px;height:80px}.cover h3{font-size:21px}
.cover p{-webkit-line-clamp:2}
.row2,.cols{grid-template-columns:minmax(0,1fr)}
.b{max-width:92%}.compose{grid-template-columns:1fr auto}.compose .sel,.compose .clip{display:none}
.seg2{max-width:100%;overflow:auto}.seg2 a{white-space:nowrap;padding:7px 12px}
}
.mob{display:none;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--mist)}.mob b{color:var(--text)}
""" + ACTIVE.replace("ACTIVE", "background:var(--act-bg);color:var(--act-fg)")

    week = []
    for p, t, k in WEEK:
        label = {"line": f"{t}, the pace line"}.get(k, t)
        if k == "gap":
            p, label = "", ""
        week.append(f'<div class="r {k}"><i></i><span class="p">{p}</span><span class="t">{label}</span></div>')
    side = f"""<aside class="side"><div class="sheet"><div class="brand"><span class="ic">{pic('bulb')}</span>Idea thinkerer</div>{menu('cnt')}
<div class="mob"><span>Week <b>79%</b>, line 83% at 21:35</span><span>All quiet</span></div>
<div class="blk">{dial()}<p class="cap"><b>5-hour window:</b> probably started after 19:50. The bright arc is its last hour,
when idle runs may start. Measured once you've been away 20 minutes.</p></div>
<div class="blk"><div class="lbl">This week <b>79%</b></div><div class="wk">{''.join(week)}</div>
<div class="foot">Resets Wednesday at 01:00. <a href="#settings">The week</a></div>
<div class="choice"><span class="chip">Day: Max</span><span class="chip">Night: Max</span><span class="chip">May start a window</span></div></div>
<div class="blk now"><span>All quiet<small>Next check at 20:51</small></span><a class="btn sm" href="#pause">Pause</a></div></div></aside>"""

    def badge(f):
        return f'<span class="badge">{moon(f, 24)}</span>'

    covers = "".join(f"""<a class="cover" href="#idea" style="{cover_style(w['hue'])}">{pic(w['motif'], 'm big')}{badge(.25)}{pic(w['motif'])}<div>
<h3>{E(w['title'])}</h3><p>{E(w['line'])}</p><div class="tags"><span>{w['steps']} steps</span><span>Waiting {w['days']} days</span></div></div></a>"""
                     for w in WAITING)
    shelf = "".join(f'<a href="#ideas"><span class="t" style="{cover_style(h)}">{pic(m)}</span>{E(t)}</a>' for t, m, h in SHELF)
    ideas = f"""<section id="ideas" class="screen"><h1>Ideas</h1>
<p class="lede">Four proposals are waiting for you. The next one gets written in the last hour of a 5-hour window.</p>
<div class="compose"><span class="ph">A new idea. A rough line is enough, in Turkish or English…</span><span class="sel">About a project</span>
{pic('clip', 'm clip')}<a class="btn lamp" href="#ideas">Add idea</a></div>
<div class="sec"><h2>Waiting for your decision</h2><span class="cnt">4</span><small>approve, ask for changes, or reject</small></div>
<div class="covers">{covers}</div>
<div class="row2"><div><div class="sec"><h2>Next to be written</h2></div><div class="wide" style="{cover_style(NEXT['hue'])}">{badge(0)}{pic(NEXT['motif'])}
<div><h3>{E(NEXT['title'])}</h3><p>{E(NEXT['line'])}.</p><a class="btn white sm" href="#ideas">Write it now</a><small>Gemini's suggestion, {NEXT['cost']}</small></div></div></div>
<div><div class="sec" style="justify-content:space-between"><h2>On the shelf</h2><a class="btn sm" href="#ideas">Give me 5 new ideas</a></div>
<div class="shelfbox"><div class="shelf">{shelf}</div></div></div></div></section>"""

    bubbles = []
    for who, when, kind, text, extra in CONVO:
        body = f"<p>{E(text)}</p>"
        if kind == "answer":
            body = f'<span class="u">What I understood</span><p>{E(text)}</p>'
        if kind == "build":
            body += dots2(*extra)
        if kind in ("proposal", "guide"):
            body += f'<a class="more" href="#idea">{extra}</a>'
        cls = f"b {who}" + (" done" if kind == "done" else "")
        bubbles.append(f'<div class="{cls}"><span class="meta">{WHO[who]}, {when}</span>{body}</div>')
    phases = "".join(f'<div class="ph{" cur" if i == 4 else ""}">{moon(f)}<b>{n}</b><small>{d}</small></div>'
                     for i, (f, n, d) in enumerate([(0, "Idea", "Dec 2"), (.25, "Proposal", "Dec 3"), (.5, "Guide book", "Dec 6"),
                                                    (.78, "Building", "Dec 3 to 7"), (1, "Done", "Dec 7")]))
    tints = {3: 30, 4: 45, 5: 62, 6: 80, 7: 100}
    cells = "".join(f'<i style="background:color-mix(in srgb,var(--c) {tints[d]}%,var(--quilt-base))" title="step {n + 1}, Dec {d}"></i>'
                    for n, d in enumerate(STEP_DAYS))
    legend = "".join(f'<span><i style="background:color-mix(in srgb,var(--c) {tints[d]}%,var(--quilt-base))"></i>Dec {d}: {STEP_DAYS.count(d)}</span>'
                     for d in tints)
    idea = f"""<section id="idea" class="screen" style="{cover_style('cobalt')}"><div class="hero"><svg class="art m" viewBox="0 0 48 48" fill="none"
stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{MOTIFS['film']}</svg>
<div class="crumb"><a href="#idea">Projects</a></div><h1>Watch Companion</h1>
<p>A Stremio-linked recommender powered by Claude, with a campus Wi-Fi queue for Stremio's own download links.</p>
<div class="tags"><span>New app</span><span>Python</span><span>Finished Dec 7</span></div>
<div class="acts"><a class="btn white" href="#idea">Open in VS Code</a><a class="btn ghost" href="#idea">Register as a project</a></div></div>
<div class="phases">{phases}</div>
<nav class="seg2"><a class="on" href="#idea">Conversation</a><a href="#idea">Proposal</a><a href="#idea">Guide book</a><a href="#idea">Progress<small>34/34</small></a><a href="#idea">Files</a></nav>
<div class="cols"><div><div class="chat">{''.join(bubbles)}</div>
<div class="ask"><span class="ph2">A new idea for Watch Companion…</span>{pic('clip', 'm clip')}<a class="btn lamp" href="#idea">Add idea</a></div></div>
<div class="rail"><div class="card"><h2>Ready for you</h2><p>Finished on Monday. Open it, read the report, and run its tests first.</p>
<div class="stack"><a class="btn lamp" href="#idea">Read the report</a><a class="btn" href="#idea">Register as a project</a></div></div>
<div class="card"><h2>34 steps in 5 days</h2><div class="quilt">{cells}</div><div class="legend">{legend}</div></div></div></div></section>"""
    title = "Idea thinkerer: night shift with covers" + (", by day" if theme == "day" else "")
    return page(title, css, f'<div class="app">{side}<main>{ideas}{idea}</main></div>', "day" if theme == "day" else "")


# ================================================================ writing and pictures

LOOKS = {"look-1-drawing-sheet": look1, "look-2-night-shift": look2, "look-3-covers": look3,
         "look-4-combined-night": lambda: look4("night"), "look-4-combined-day": lambda: look4("day")}
SHOTS = [("ideas", 1440, 1000, 1), ("idea", 1440, 1180, 1), ("idea", 390, 844, 2)]
FRAME = ('<!doctype html><style>html,body{{margin:0;overflow:hidden}}iframe{{display:block;border:0;width:{w}px;'
         'height:{h}px;zoom:{z}}}</style><iframe src="{src}"></iframe>')


def shoot(name: str) -> list[Path]:
    out = []
    for screen, w, h, z in SHOTS:
        png = HERE / f"{name}-{screen}-{'phone' if z > 1 else 'desktop'}.png"
        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "frame.html"
            src = (HERE / f"{name}.html").as_uri() + f"#{screen}"
            frame.write_text(FRAME.format(w=w, h=h, z=z, src=src), encoding="utf-8")
            png.unlink(missing_ok=True)
            subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                            f"--user-data-dir={Path(tmp) / 'p'}", f"--window-size={w * z},{h * z}",
                            "--virtual-time-budget=3000", f"--screenshot={png}", frame.as_uri()],
                           capture_output=True, timeout=90)
        out.append(png)
    return out


if __name__ == "__main__":
    for name, make in LOOKS.items():
        (HERE / f"{name}.html").write_text(make(), encoding="utf-8")
        print("wrote", name)
        only = [a for a in sys.argv[1:] if not a.startswith("--")]
        if "--shoot" in sys.argv and (not only or any(o in name for o in only)):
            for p in shoot(name):
                print("  ", p.name, p.exists())
