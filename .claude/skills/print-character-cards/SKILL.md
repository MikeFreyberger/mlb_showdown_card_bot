---
name: print-character-cards
description: Print the fictional character Showdown cards at real trading card size, and track which have been printed. Use when asked to print cards, make a print sheet or PDF, see or pick from the cards made so far, update the card picker, check which cards still need printing, or mark cards as printed. Also use when a message starts with "Print these:" (the picker's copied list).
---

# Print Character Cards

Wraps `mlb_showdown_bot/scripts/print_character_cards.py`. It only needs Pillow: use `.venv/bin/python` when
`.venv` exists, otherwise plain `python3`. Cards come from `build-character-card`; what's been printed lives in
`mlb_showdown_bot/scripts/character_print_log.json`.

## 1. Make sure every card is here

New characters often sit on unmerged `characters/*` branches. Before listing or picking, check:

```bash
REMOTE=$(git remote | grep -x myfork || echo origin)  # the fork: `origin` in cloud sessions
git fetch -q $REMOTE
git branch -r --no-merged HEAD --list "$REMOTE/character-cards" "$REMOTE/characters/*"
```

If that lists any, tell the user which cards are missing and merge those branches into the working
branch (never into `character-cards` or `master` unasked).

## 2. Show what's left

```bash
.venv/bin/python mlb_showdown_bot/scripts/print_character_cards.py status
.venv/bin/python mlb_showdown_bot/scripts/print_character_cards.py picker
```

`picker` writes a page to `mlb_showdown_bot/scripts/output/print/picker/` (gitignored). Republish it
over the user's existing private artifact rather than making a new one:
https://claude.ai/artifact/Na2J5p77SJff5skZx3J264. Send `index.html` and everything in `cards/`, keeping those paths.
If artifact tools aren't available, the user can open `index.html` in a browser.

They pick up to nine, tap "Copy picks", and paste back a line starting with "Print these:".

## 3. Make the PDF

```bash
.venv/bin/python mlb_showdown_bot/scripts/print_character_cards.py sheet --cards "Hulk, Toothless, Aslan"
```

Look at the result before sending it. Nine cards fill a page. With fewer, ask whether to repeat some
as spares (repeat the name) or wait for more cards. `--unprinted` prints everything outstanding.

`--paper letter` (default) leaves 0.5in side and 0.25in top/bottom margins. `--paper tabloid` (11x17)
has far wider ones, for when a printer clips the edges.

Printing advice to pass on:
- Single-sided color at 100% / actual size, never "scale to fit". A card must measure 2.5in wide.
- At Staples, High-Gloss Cover (8pt) was the pickup paper recommended for a trading card look. As of
  December 2026, their site only offered full size with Full Bleed on, which ruled out White Cardstock.
- Trim with a straightedge along the cut marks, round corners with a 1/8in punch, and sleeve with a
  real card behind for stiffness.

## 4. Mark them printed

Only after the user confirms the physical prints came out well, not when the PDF is made:

```bash
.venv/bin/python mlb_showdown_bot/scripts/print_character_cards.py printed --cards "Hulk, Toothless, Aslan"
```

Commit the updated `character_print_log.json`, then rebuild and republish the picker (step 2) so
those cards move to its Printed tab.
