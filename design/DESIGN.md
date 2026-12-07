# Design: Idea thinkerer's web UI

Look 4, chosen on 2026-12-07 from the pictures in `looks\` (it combines look 2, "Night shift",
with look 3, "Covers"). The code is `runner\webui.py` (the `CSS` string) and `runner\drawings.py`.

## The idea behind it
A workshop that works while you sleep. The frame is calm and dark at night, light by day, so the
pages feel like a desk lamp left on. The ideas themselves are the colour: each one is a cover
with a drawing of its subject, so a list of ideas reads like a shelf of books rather than a table.

## Colour
Two themes, as CSS variables on `:root` (night) and `:root.day` (day).

| Role | Night | Day | Used for |
|---|---|---|---|
| Background | `#131D33` | `#ECEEF4` | the page |
| Side panel | `#0E1629` | `#FFFFFF` | the panel's sheet |
| Card | `#192540` / `#1F2C4A` | `#FFFFFF` / `#F4F5F9` | cards; the second is for things inside cards |
| Text / mist / dim | `#E8ECF4` / `#9AA6BE` / `#6E7B95` | `#181B2A` / `#596078` / `#858CA2` | three levels of text |
| Lamp | `#F2C46D` | `#FFC21A` (text `#8A5F00`) | what needs you, the current stage, main buttons, counts |
| Tide | `#7FCFC6` | `#0E8F7E` | links, open, done |
| Bad | `#FF968B` | `#B3261E` | failures and rejections |

Lamp yellow means "you": it marks what waits for you and what to press. Tide means "fine" or
"go there". Nothing else in the frame is coloured.

**Covers** take one of eight hues (`drawings.HUES`: cobalt, sun, tangerine, mint, grape, pink,
sky, lime), chosen by the subject's drawing, or by a hash of the name for subjects without one.
At night covers are dimmed slightly (`--cover-filter`).

## Type
- **Sitka** (Display, Heading, Text) for headings, the big numbers, and anything written: idea
  lines, proposals, the conversation, the idea box. Old-style figures for numbers.
- **Segoe UI Variable** for the interface: menus, buttons, labels, tables.
- Page titles 50 px (38 on a phone); an idea's title on its cover 60 px (40).
- No all-caps labels. Sentence case everywhere.

## Shapes and layout
- A side panel 292 px wide on a rounded sheet; on a phone it becomes a top bar with the menu as
  chips and one line for the week.
- Generous rounding: 22 px cards, 26-28 px sheets and covers, pills for buttons, tabs and chips.
- Covers in a 4:5 ratio; their drawing large in a corner, faint and cropped.
- No shadows on cards; separation comes from the card colour.

## Signature pieces
- **The dial** (`drawings.dial`): a 24-hour clock with the night hours as a band, the 5-hour
  window as a dashed arc, the part when idle runs may start drawn solid, the reset as a tick, and
  the time now in the middle.
- **The week column**: one row per percent near the present, with the time each one opens.
- **Moon phases** for an idea's stage: new for an idea, crescent for a proposal, half for the
  guide book, gibbous while building, full when done. The current stage glows.
- **Subject drawings** (`drawings.MOTIFS`): simple line drawings, 1.5-2 px strokes, one filled
  accent at most. An idea's page draws its drawing in once as it opens; that is the only motion
  besides hover and focus, and it is skipped when the system asks for reduced motion.

## Words
Plain verbs, the user's own vocabulary ("needs you", "waiting for your decision", "the guide
book"). A button says what happens: "Add idea", "Approve", "Write this proposal now".

## Not for other apps
This look suits a calm tool used at night. Other apps get their own look from their own subject:
see SPEC.md 5.3 (the design stage).
