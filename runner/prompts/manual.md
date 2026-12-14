Today is {{date}}. Write the manual of **{{app}}**: one self-contained web page, `{{file}}`, that
explains how it works the way a good field manual would. Think of MATLAB's "publish", but about
ideas rather than code: the user reads it to understand the app, its principles and the science
or engineering behind it, not to read its source.
{{refresh}}
## What to read

{{sources}}

Read the map and the audits first: they say what each part does and where its code is. Open code
files only where a formula, a threshold or a decision needs its exact form, and then only the lines
the audits point to. Don't read the whole code base.

## What the page holds

Start from the frame at the end: keep its styles and the order of its sections, and replace every
CAPITALISED placeholder. Leave out a section only if the app truly has nothing for it (a plain
tool may have no formulas; then the principles are rules without `.math`).

1. **The whole app as one picture** (the hero): an inline SVG drawn from the map's parts and how
   they connect, with a one-sentence caption.
2. **How it works:** the main flow, drawn, in plain words.
3. **The principles**, one card each (three to seven): the rule in plain words, its formula in
   MathML (`<math display="block">`), what each symbol means, and a worked example with real
   numbers taken from the code or its data, with the result in `<b>`. Long formulas go in an
   `<mtable>` or as several `<math>` lines so they don't overflow on a phone.
4. **Technical background**, one card per method the app relies on: first explain it as a
   textbook would, for an engineer who hasn't met it (for example, what a singular value
   decomposition is, with its formula), then, in the `.here` box, how and where this app uses it
   and why (name the file). Only methods the app really uses.
5. **Logic maps:** two to four small SVG diagrams of the app's decisions (if this, then that).
6. **Using it:** one real session, step by step (`ol.walk`), as the user would live it.
7. **Limits and choices:** what it can't do, and why it was built the way it was.
8. The last line (`.note`): the date, what you wrote it from, and the commit `{{commit}}`.

## Rules for the page

- One file, nothing else: no script, no `on...=` attributes, no `<iframe>`, `<form>` or `<base>`,
  nothing loaded from the internet (no web fonts, no remote images). Drawings are inline SVG;
  pictures, if any, are `data:` URIs. The app refuses a page that breaks this.
- SVGs use `viewBox` and `currentColor` and the frame's colour variables, so they work in light and
  dark and shrink on a phone. Every SVG has `role="img"` and an `aria-label`.
- Plain, concrete words. Short sentences. Numbers from the app, never made up: if a number isn't in
  the code, the data or the records, leave it out.
- Write in English.
- Change no other file. When you're done, reply with two sentences: what the page covers, and
  anything you couldn't find.

## The frame

```html
{{frame}}
```
