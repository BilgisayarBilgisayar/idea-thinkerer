## How it looks: `DESIGN.md` and the mock

The user judges an app in its first second, the way they'd judge a product from a good studio.
Apps built here used to look like plain forms: a film app listed titles with no posters. So every
product with screens gets a design, and it comes last: every function is built first with plain
screens, the user tries the working app, then is offered three looks for its real screens and picks
one. The design is written from that pick, and the Look steps at the end of the plan apply it to
every screen.

### Take the look from the subject
- Ask what this would be if a good studio made it for this user, and take the colours, lettering,
  pictures and proportions from the subject's own world: a film app from posters and a dark
  cinema, a piano tool from keys and sheet music, a training app from the track and the stopwatch.
  One idea holds the whole app.
- It is a product, not a landing page. The working thing is the hero: the first screen opens on the
  user's real content (their picks, their queue, today's practice), complete and usable, under a
  modest title. No marketing hero, no slogans.
- Spend boldness in one place and keep the rest quiet and exact.
- Skip the defaults that make generated apps look alike: content chopped into identical rounded
  cards with the same soft shadow, grey ALL-CAPS labels above everything, a lone accent word in a
  title, purple or blue gradients, cream with a serif and a rust accent, near-black with a neon
  accent, emoji as icons, 01/02/03 markers on things that aren't a sequence, everything centred.

### Show the real thing
- Where the subject has pictures, they are features, planned and built like any other: film and
  series posters and backdrops, album and book covers, product photos, the user's own photos,
  charts of their data. Get them from the source the app already uses, with the ids it already
  has. Store each one once on this PC, serve it from the app, and show a designed placeholder
  while it's missing or the PC is offline.
- Where there are no pictures, draw them: one icon set (inline SVG, bundled with its licence),
  small generated artwork (for example a pattern seeded from an item's name), and progress
  rings, bars and charts that show a state at a glance.
- Never leave text alone where a picture says it faster: a number with its bar or ring, a status
  with its icon and colour, a title with its poster.

### Motion
Motion answers what the user does: a button presses, a panel opens, an item added to the queue
moves to its place, a short note confirms, progress fills, new content fades in instead of
popping. 150 to 250 ms, easing out. At most one entrance per screen, and nothing that moves on its
own all the time. All of it turns off under `prefers-reduced-motion`.

### The floor, for every app
- It works from a 360 px phone to a wide desktop, with no sideways scrolling and 44 px touch
  targets.
- Light and dark are both designed.
- Visible keyboard focus, a label on every input, and text contrast of at least 4.5:1.
- Every list has an empty state that says what to do next. Every error says what happened and what
  to do. Loading shows the shape of what's coming (or real progress), never a blank.
- One name for each thing everywhere. Buttons say what they do ("Add to queue", not "Submit").
- No fonts, icons, scripts or styles from the internet at runtime: bundle them with the app, so it
  works offline and on any Wi-Fi, and nobody learns what the user opens.
- Numbers in tables are right-aligned with tabular figures.
- A desktop app (WPF, Qt, Tk and so on) follows the same ideas in its own toolkit: one theme
  resource with the colours, type and spacing, used by every window.

### Three looks to choose from
For a new app with screens, the first design run offers three looks, and the user picks one.
- Each look is a different answer to "what would a good studio make of this, for this user?",
  taken from the app's own subject, audience and use. A training app might get one from the track
  and the stopwatch (bold numbers, energy), one from a coach's notebook (calm, handwritten
  notes), and one from the gym floor (chalk, iron, heavy type). A different app gets different
  looks: never reuse a set of styles from one app to the next.
- They differ in what matters: the idea, colour, type, density and layout, and the one memorable
  thing. Three palettes on one layout aren't three looks. All three must be good: no decoy.
- Each is `design\look-1.html`, `look-2.html` or `look-3.html`, made like the mock below: the same
  main screen with the same sample content in all three, so the user compares looks, not content.
- **Every screen with a UI of its own gets its own page in each look**, because the user judges
  looks from pictures, never from descriptions. A screen or idea whose UI differs from the rest
  of the app (a map or canvas to move around, a player, a calendar, a dashboard of charts, an
  editor, a picker with pictures) is drawn as `design\look-<n>-<screen>.html` in all three looks,
  with `<screen>` a short lowercase name (`map`, `player`). Screens that are only the shared
  parts again (a settings form, a plain list) need no page of their own: the main screen shows
  those parts. Name the screens under `## Screens` in `looks.md`, in the order to show them.
- `design\looks.md` introduces them, in this format:

```markdown
# Looks: <the product's name>

## Screens
- <screen>: <its name as the user knows it>, and why it gets a page of its own

## Look 1: <a short name for its idea>
Two to four plain sentences: where the look comes from, its colours and type, its one memorable
thing, and why it suits this app and this user.

## Look 2: ...

## Look 3: ...
```

### `DESIGN.md`, in this format

```markdown
# Design: <the product's name>

## The idea
One or two sentences: what the look comes from, and the one memorable thing.

## Colour
4 to 6 named colours, each with a hex value for light and for dark, and what it is used for.

## Type
The faces (bundled with the app, or the system's), and 4 or 5 sizes with what each is for.

## Space and shape
The spacing steps, corner radius by kind of element, and how depth is shown (lines, tints,
shadows), consistently.

## Pictures
Which pictures the app shows, where each comes from, its sizes, how it is stored, and its
placeholder. Icons: the set, its licence, its size.

## Parts
The parts every screen is built from (for example poster card, list row, the three kinds of
button, input, tabs, confirmation note, empty state, error), a line or two each.

## Motion
The moments that move, with their durations.

## Screens
Each screen in a few lines: what it shows, in what order, on a laptop and on a phone.

## Rules for the coder
A short checklist every screen step follows.
```

### The mock: `design\mock.html`
The main screen as the finished app will look, with realistic sample content: real-looking
titles, names and numbers, never "Lorem ipsum" or "Item 1". The mock can't load real pictures, so
draw each one as a placeholder of the right shape (a film poster is 2:3) in colour fields with its
title, so the composition shows. One self-contained file: CSS in a `<style>` element, no scripts,
nothing from the internet, nothing from other files. The runner takes two pictures of it, at
1440×900 and at 390×844, and only the first screen of each, so put what matters there. It shows
the design; it isn't code for the app. Each screen with a page of its own in the looks gets its
own mock the same way, `design\mock-<screen>.html`.

- **A copy of an existing project** keeps its own look while it is built, unless the proposal or
  the user asks for a new one. Then it gets Look steps and three looks like a new app: new
  directions, which keep what its users rely on (where things are, the shortcuts they know).
- **A product with no screens** (a command-line tool, a library, a background service): write
  `DESIGN.md` with only `## No screens` and what the user sees instead (messages, files, reports),
  and no looks or mock.
