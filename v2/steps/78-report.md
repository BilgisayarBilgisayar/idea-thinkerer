# Step 78 report: the map's look

## Built
- `web\src\map\layout.ts`: columns by flow, the scatter from the ids, the parts outside, what you moved.
- `web\src\map\arrows.ts`: one S-curve when nothing is in the way, else the shortest way with few turns along the free
  lanes, corners rounded; the place for the words.
- `web\src\map\board.ts` (`board` and `calm`) and `palace.ts` (v1's `palace.js` in TypeScript).
- `web\src\styles\board.css` and `palace.css`; `web\static\` rebuilt.
- Tests: `web\tests\layout.test.ts`, `arrows.test.ts`, `board.test.ts`; two cases in `tests\test_web_map.py`; a method
  in `tests\test_web_build.py` with the ids and the page tests' names; a case in `tests\test_web_browser.py` (drag,
  reload, Enter, Go inside, the three looks).
- Changed of earlier steps' files: `pages\app.ts` (loads the looks and their styles with the map),
  `map\stage.ts`, `map\camera.ts` and `styles\map.css` (the conductor's two fixes, below), `test_web_build.py`,
  `test_web_map.py`, and `test_web_browser.py`. In the last, step 77's map case now waits for a
  real card and then registers its made-up look over two real ones. It checks what it checked before.

## Calls I made
- Columns are 264 apart (the rule asks 252). Every other column hangs 150 lower, and short columns sit towards the
  middle. A column holds about the square root of the number of parts, and no more than 1500 pixels of them.
- An arrow that runs right to left joins its parts 30 pixels off the middle, so that it doesn't share an end with the
  arrows that run forward. The two arrows of a pair are 40 apart.
- A step shorter than 24 pixels next to an end of a routed arrow is straightened by sliding that end along its side.
- Words keep off other words and other arrows too, not only off the parts. So the board may move them from the place
  `arrow` gave, with a second function, `spotOn`.
- A line that goes both ways has a second head at its start and a second dot that runs back.
- Only the parts you dragged are remembered. v1 remembered the place of every part.
- Rooms' colours hide the big faint moon in a card's corner: on a tinted card it was a grey smudge.
- The board's dot background stays still while the board moves (v1 moved it): the stage's camera tells a look nothing.
- Going between boards moves the camera and fades the new board in. v1 also animated each card, which needs a part of
  the document that rule 4 doesn't list.
- A move out of a part starts close to the part you came out of. v1 also made it glow; left out.
- Mind palace follows the camera (label size, the wall's specks) by watching the world's style. It uses the stage's
  camera, so its zoom and drag feel as on the other looks.

## Doubts
- **A board wider than the window is cut at the right** (rule 10, as v1). `map-build` at 900 wide shows two of its four
  parts half. It would fit at 0.58; the limit is 0.62.
- **Long chains are long boards.** `map-wide` (six top parts, five columns) doesn't fit 1400 wide either: 264 between
  columns is most of the width. SPEC asks for the room.
- Arrows don't know of each other: two that go round the same parts can share a stretch of lane.
- On a board of 120 parts one arrow takes 3 ms on average and 11 ms at worst (40 parts: 0.4 and 1.1). Drawing all of
  them after a drop then takes some 400 ms.
- The palace's look is v1's, but its physics runs on the stage's frames; I compared it by eye with the code, not with
  a picture of v1's.
- **Not from this step:** the first run of the whole suite had one error, in `test_claude.Ends` (step 24): Windows still
  held a temp folder while the test deleted it. Alone and in a second full run it passed.

## Caught before green
- By reading: the arrows' hover listeners piled up each time the board was drawn again. They are in the tree now,
  and a page test counts them.
- In a picture: a 6 pixel step in a long arrow of `map-wide`.
- In a picture: the grey smudge on Rooms' cards.
- In a picture: the palace looked like a pile of cards. It was mid-fan: headless Edge gave 5 frames. With frames from
  a timer it spreads; with less motion it is spread at once.
- By the conductor, reading: a mouse let go outside the map before the drag began left the part in the hand (now
  `letGo` in `camera.ts`, for the board, the palace and the stage's camera).
- By the conductor, in a picture: at 900 wide with a part open, "where you are" in the bar shrank to an empty pill (step
  77's styles; the bar has a second row there now).
- My own tests: a fake clock that stood still, and a browser board with no part outside its inner board.

## Not tested
- A real hand: drags in Edge are made-up events, so pointer capture isn't exercised. Touch not at all.
- The dots moving, and the flights between boards, as something to watch. Stills only.
- "At most 12 arrows" in a real browser (no fixture has more; a page test covers it).
- Dragging a card in Mind palace (ported line by line; only its drawing was seen).
- A board of 120 parts in Edge.

## Ideas this opened
- Arrows that leave the same side could each get their own point on it, ordered by where they go.
- "Whole map" could fit a too-wide board all the same on a second press.

## Left undone
- none

## Tools
Python 3.13 standard library and unittest, mypy (strict), TypeScript 7.0.2 and Node 26.14 in Ubuntu, Edge without a
window.
