
## Then: the visual manual

When `GUIDE.md` is done, write `{{file}}`: the visual summary of the same product, one self-contained
web page that the user sees above the guide book. The guide book is the detail; the manual is the
picture. It describes the product **as planned** (from `MAP.md`, `PLAN.md`, the proposal and what
is built so far), so say "will" where it isn't built yet.

Start from the frame below: keep its styles and the order of its sections, and replace every
CAPITALISED placeholder; leave out a section only if the product truly has nothing for it.
- **The whole product as one picture** (the hero): an inline SVG drawn from the map's parts and how
  they connect.
- **How it works:** the main flow, drawn.
- **The principles**, one card each: the rule in plain words, its formula in MathML where it has
  one, what each symbol means, and a worked example with numbers from the plan or the proposal.
- **Technical background:** each method the product will rely on, explained as a textbook would for
  an engineer who hasn't met it, then in the `.here` box how and where this product uses it.
- **Logic maps** of its decisions, **Using it** (a day with it, as planned), **Limits and choices**.
- The last line (`.note`): "Written on {{date}} from the plan, before the build" (or how far it is
  built).

The page holds no script, no `on...=` attributes, no `<iframe>`, `<form>` or `<base>`, and loads
nothing from the internet (no web fonts, no remote images): drawings are inline SVG with `viewBox`,
`currentColor`, `role="img"` and an `aria-label`. The app refuses a page that breaks this (and
keeps the guide book). Numbers come from the plan, the proposal or the code, never made up.

```html
{{frame}}
```
