"""The pictures the web UI draws itself, as inline SVG (the look the user chose on 2026-12-07,
design\\DESIGN.md): a stroke drawing of each idea's subject on a colour of its own, moon phases
for how far an idea has come, and the 24-hour dial in the side panel.

Nothing here reads files; webui.py passes in what to draw.
"""
from __future__ import annotations

import hashlib
import html
import math
import re
import time


def _wave() -> str:
    pts = []
    for i in range(81):
        x = 4 + i * 0.5
        y = 24 - 15 * math.exp(-(x - 4) / 13) * math.sin((x - 4) / 40 * 2 * math.pi * 4.5)
        pts.append(f"{x:.1f} {y:.1f}")
    return '<path d="M' + " L".join(pts) + '"/><path d="M4 24h40" class="thin"/>'


# 48x48 line drawings, drawn with the current text colour.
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
    "wave": _wave(),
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
    "folder": '<path d="M5 13a3 3 0 0 1 3-3h10l4 5h18a3 3 0 0 1 3 3v19a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3z"/>'
              '<path d="M18 27l-4 3 4 3M30 27l4 3-4 3M26 25l-4 10"/>',
    "bulb": '<path d="M18 30c-4-3-6-7-6-11a12 12 0 0 1 24 0c0 4-2 8-6 11v5H18z"/><path d="M19 39h10M21 43h6M24 30v-8l-3-3M24 22l3-3"/>',
    "clip": '<path d="M30 14L17 27a4 4 0 0 0 6 6l14-14a7 7 0 0 0-10-10L12 24a10 10 0 0 0 14 14l11-11"/>',
    # Your projects' own (2026-12-11): a building with its sensor's trace, two voices, the kill switch.
    "building": '<path d="M9 42V10h17v32M26 19h11v23M4 42h40"/>'
                '<path d="M14 16h2M19 16h2M14 22h2M19 22h2M14 28h2M19 28h2M14 34h2M19 34h2M30 25h3M30 31h3"/>'
                '<path d="M29 9c1.6-3.5 3.2 3.5 4.8 0s3.2 3.5 4.8 0 3.2 3.5 4.8 0" class="thin"/>',
    "council": '<path d="M7 9h20a3 3 0 0 1 3 3v10a3 3 0 0 1-3 3H15l-6 5v-5H7a3 3 0 0 1-3-3V12a3 3 0 0 1 3-3z"/>'
               '<path d="M34 19h7a3 3 0 0 1 3 3v9a3 3 0 0 1-3 3h-1v5l-6-5h-8a3 3 0 0 1-3-3v-3"/>'
               '<path d="M11 17h.01M17 17h.01M23 17h.01"/>',
    "power": '<path d="M15.5 13.5a14 14 0 1 0 17 0"/><path d="M24 6v17"/>'
             '<path d="M8 8l3 3M40 8l-3 3" class="thin"/>',
}

# What an idea is about, from words in its title and its idea line: the motif with the most hits wins.
SUBJECTS = [
    ("summit", r"train(er|ing)|coach|fitness|strava|mountain|ironman|marathon|running|endurance|splits|health"),
    ("film", r"movie|film|series|anime|stremio|cinema|tv show"),
    ("piano", r"piano|midi|keyboard"),
    ("note", r"pitch|music|singing|audio|song|tuning"),
    ("cube", r"\bcad\b|3d|parametric|printing|printable|\bstl\b|\bstep\b|build123d|openscad|cadquery"),
    ("truss", r"\bfea\b|truss|stiffness|finite element|mode shape|frames?\b"),
    ("text", r"grammar|writing|rewrite|spell|gramirli|gıramırli|turkish|text"),
    ("wave", r"vibration|accelerometer|modal|\bfft\b|spectr|damping|natural frequenc|signal"),
    ("mesh", r"\bmesh|preprocess|gmsh"),
    ("book", r"paper|research|reading|study|literature"),
    ("ibeam", r"\bbeams?\b|structural model|steel|columns?\b"),
    ("chart", r"analytics|dashboard|chart|statistics|plots?\b"),
    ("bar", r"calisthenics|gym|pull-?ups?|workout|exercise"),
    ("shield", r"privacy|security|social|feeds?\b"),
    ("curves", r"fatigue|simulat"),
]
# The cover colour (background, ink) of each motif; ideas the subjects don't place get one by name.
HUES = {"cobalt": ("#2F54EB", "#fff"), "sun": ("#FFC21A", "#1A1C29"), "tangerine": ("#FF8F1F", "#1A1C29"),
        "mint": ("#14B88A", "#fff"), "grape": ("#7B4DFF", "#fff"), "pink": ("#FF5C9A", "#fff"),
        "sky": ("#2FB0F0", "#0D2233"), "lime": ("#9ED532", "#1A1C29")}
MOTIF_HUE = {"film": "cobalt", "piano": "sun", "note": "pink", "cube": "tangerine", "truss": "sky", "text": "grape",
             "summit": "mint", "wave": "pink", "mesh": "cobalt", "book": "sun", "ibeam": "tangerine", "chart": "mint",
             "bar": "grape", "shield": "sky", "curves": "lime", "folder": "cobalt", "building": "mint",
             "council": "pink", "power": "tangerine"}

# Your projects' drawings by name (the user's request of 2026-12-11), before the idea subjects. Kept apart
# from SUBJECTS so an idea that only says "building" doesn't get a building.
PROJECT_SUBJECTS = [("building", r"building"), ("council", r"council"), ("power", r"order ?66|kill switch")]


def svg(name: str, cls: str = "m") -> str:
    return (f'<svg class="{cls}" viewBox="0 0 48 48" fill="none" stroke="currentColor" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{MOTIFS.get(name, MOTIFS["bulb"])}</svg>')


def subject(*texts: str) -> str:
    """The motif for an idea, from its title and idea line; "bulb" when nothing matches."""
    text = " ".join(texts).lower()
    best, hits = "bulb", 0
    for name, pattern in SUBJECTS:
        n = len(re.findall(pattern, text))
        if n > hits:
            best, hits = name, n
    return best


def project_motif(name: str, description: str = "", built: str = "", app: bool = False) -> str:
    """A project's drawing: the bulb for the app itself, the idea's drawing for an app built here
    (`built`), then its own by name, then what its name and description are about; the folder when
    nothing fits."""
    if app:
        return "bulb"
    if built and built != "bulb":                    # the bulb is the app's own
        return built
    text = f"{name} {description}".lower()
    for motif, pattern in PROJECT_SUBJECTS:
        if re.search(pattern, text):
            return motif
    found = subject(re.sub(r"[-_]", " ", name), description)
    return found if found != "bulb" else "folder"


def hue(motif: str, key: str) -> str:
    if motif in MOTIF_HUE:
        return MOTIF_HUE[motif]
    names = sorted(HUES)
    return names[int(hashlib.sha256(key.encode("utf-8")).hexdigest(), 16) % len(names)]


def cover_style(hue_name: str) -> str:
    bg, ink = HUES.get(hue_name, HUES["cobalt"])
    return f"--c:{bg};--f:{ink}"


# ---------------------------------------------------------------- the moon: how far an idea has come

STAGES = (("Idea", 0.0), ("Proposal", 0.25), ("Guide book", 0.5), ("Building", 0.78), ("Done", 1.0))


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
        lit = f'<path class="lit" d="M{cx} {cy - r}A{r} {r} 0 0 1 {cx} {cy + r}A{rx:.1f} {r} 0 0 {s} {cx} {cy - r}z"/>'
    return (f'<svg class="moon" viewBox="0 0 36 36" width="{size}" height="{size}" aria-hidden="true">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" class="disc"/>{lit}</svg>')


# ---------------------------------------------------------------- the 24-hour dial

def _polar(c: float, r: float, hour: float) -> tuple[float, float]:
    a = math.radians(hour * 15)
    return c + r * math.sin(a), c - r * math.cos(a)


def _arc(c: float, r: float, h1: float, h2: float) -> str:
    if h2 <= h1:
        h2 += 24
    if h2 - h1 >= 24:
        h2 = h1 + 23.99
    x1, y1 = _polar(c, r, h1)
    x2, y2 = _polar(c, r, h2)
    return f"M{x1:.1f} {y1:.1f}A{r} {r} 0 {1 if h2 - h1 > 12 else 0} 1 {x2:.1f} {y2:.1f}"


def hour_of(ts: float) -> float:
    t = time.localtime(ts)
    return t.tm_hour + t.tm_min / 60 + t.tm_sec / 3600


def dial(now: float, night: tuple[str, str], window: tuple[float, float] | None = None,
         runs: tuple[float, float] | None = None, label: str = "") -> str:
    """A day as a clock face: the night hours as a dark band, the 5-hour window (start, reset) as a
    dashed arc, the part when idle runs may start (runs) solid, the reset as a tick, and now as a
    dot, with the time in the middle."""
    c, R, r = 90, 70, 56
    hm = lambda s: int(s[:2]) + int(s[3:]) / 60                                 # noqa: E731
    n1, n2 = hm(night[0]), hm(night[1])
    hours = "".join(f'<text x="{_polar(c, 84, h)[0]:.1f}" y="{_polar(c, 84, h)[1] + 4:.1f}" '
                    f'text-anchor="middle">{h:02d}</text>' for h in (0, 6, 12, 18))
    ticks = "".join('<path d="M{:.1f} {:.1f}L{:.1f} {:.1f}" class="tk"/>'.format(*_polar(c, R + 6, h), *_polar(c, R + 9, h))
                    for h in range(24))
    span = (n2 - n1) % 24 or 24
    stars = "".join(f'<circle cx="{_polar(c, R - 18 + (i % 3) * 5, n1 + span * (i + .5) / 10)[0]:.1f}" '
                    f'cy="{_polar(c, R - 18 + (i % 3) * 5, n1 + span * (i + .5) / 10)[1]:.1f}" '
                    f'r="{0.7 + (i % 2) * .4}" class="st"/>' for i in range(10))
    parts = [f'<circle cx="{c}" cy="{c}" r="{R}" class="track"/>', f'<path d="{_arc(c, R, n1, n2)}" class="night"/>',
             ticks, stars, hours]
    said = [f"{time.strftime('%H:%M', time.localtime(now))} now", f"night {night[0]} to {night[1]}"]
    if window:
        start, reset = window
        parts.append(f'<path d="{_arc(c, r, hour_of(start), hour_of(reset))}" class="win"/>')
        if runs:
            parts.append(f'<path d="{_arc(c, r, hour_of(runs[0]), hour_of(runs[1]))}" class="last"/>')
        parts.append('<path d="M{:.1f} {:.1f}L{:.1f} {:.1f}" class="reset"/>'.format(
            *_polar(c, r - 7, hour_of(reset)), *_polar(c, r + 7, hour_of(reset))))
        said.append(f"5-hour window until {time.strftime('%H:%M', time.localtime(reset))}")
    nx, ny = _polar(c, R, hour_of(now))
    parts.append(f'<circle cx="{nx:.1f}" cy="{ny:.1f}" r="9" class="halo"/><circle cx="{nx:.1f}" cy="{ny:.1f}" r="5" class="now"/>')
    parts.append(f'<text x="{c}" y="{c + 4}" text-anchor="middle" class="big">{time.strftime("%H:%M", time.localtime(now))}</text>')
    if label:
        parts.append(f'<text x="{c}" y="{c + 22}" text-anchor="middle" class="small">{html.escape(label)}</text>')
    return (f'<svg class="dial" viewBox="0 0 180 180" role="img" aria-label="{html.escape("; ".join(said))}">'
            + "".join(parts) + "</svg>")
