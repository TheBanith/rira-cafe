# Rira Café — menu refinement notes

Refinement of the existing Persian digital menu. The current implementation was used as the
foundation: no redesign, no framework migration, same data file, same brand identity.

## Backup

Full pre-refinement copy of the project (source files, fonts, logo PNGs):

    _backup/rira-20260923-161323/

Note: the four `rira 1–4.png` photographs were added to the folder *after* that snapshot was
taken, so they are not inside it.

## What was preserved

- Deep espresso / warm cream / muted gold / soft beige palette (same hue family, same contrast order)
- The Rira calligraphic mark — now used as the actual logo in the hero, the loading screen and the
  footer (previously the page showed a generic coffee-cup icon instead of the real mark)
- Warm natural photography, Persian-first RTL experience, BTitr display voice, the intimate
  editorial café atmosphere, all menu content and prices exactly as supplied

## Bugs fixed

1. **Loading overlay was unstyled on screen.** `.veil`, its keyframes and the hero drift animation
   were accidentally nested inside `@media print`, so the brand overlay rendered as a bare
   full-width text block at the top of the page. Removed the nesting.
2. **Clear-search button was always visible.** `[hidden]` lost to `display:flex`. Added an explicit
   `[hidden]` rule.
3. **Native duplicate clear glyph** on WebKit search inputs — suppressed, one clear control remains.
4. **Focus-driven scroll run-away** — the global `scroll-behavior: smooth` rule (which interacts
   badly with sticky positioning and focus) was removed; programmatic scrolls are smoothed in JS and
   focus calls use `preventScroll`.
5. **Modal backdrop** hardened to `position: fixed` with explicit stacking isolation on the page
   containers, so the overlay always covers the full viewport.
6. Removed the dead `.rail .card` / `.reel-*` CSS and the inline `onerror` image handlers
   (now one delegated capture-phase error handler).

## Improvements

**Hierarchy** — numbered section headers with hairline rules, quieter category headings with counts,
and one clear reading order: recommendations → section → category → item. The four competing
"recommendation" blocks (featured rail, story reels, barista card, time greeting) were consolidated
into a single curated block: one large daily pick plus four supporting picks, with the time-based
greeting as its subtitle. This removes duplicated items and gets people into the menu sooner.

**Navigation** — section tabs with a gold underline indicator and live scroll-spy; a category chip
row that follows the active section; a new `فهرست` index sheet listing every section and all 15
categories for direct jumps together with counts; in-page anchors now offset for the sticky bar.

**Menu browsing** — the default view is a compact editorial list (thumbnail, name, Persian
ingredients, dotted leader, price in Persian numerals, `منتخب` flag) instead of large cards, and it
becomes two columns above 1100px so names and prices stay close together. A `گالری` toggle restores
the photo-card grid for visual browsing; the choice is remembered. Search matches Persian
spelling variants (ی/ک, ZWNJ, diacritics), shows a live result count, and has a one-click reset.

**Product detail** — one overlay with the photo, description, cheaper same-category pairings, share
link and prev/next stepping through the current list, so a guest can browse without closing it.
Keyboard: `/` to search, Esc to close, arrows to step, Tab is trapped, focus returns on close.

**Mobile** — the bar was reduced from four rows (177px) to two (118px): the category chip row is
replaced by the `فهرست` sheet, sorting moved beside search, and the floating back-to-top now lives
inside the bar so it can no longer sit on top of a price. Row thumbnails shrink and ingredients get
two lines. All tap targets are at least 34–44px.

**Typography** — item names moved off the heavy display face onto Vazirmatn 600 for legibility;
BTitr is kept for the hero, section and category headings, prices and the brand word, so the display
voice is stronger where it matters and the menu text reads faster. Latin names use Playfair Display.
Persian numerals throughout.

**Identity restraint** — the neon-orange accent (`#ff8f00`) was replaced with muted gold
(`#a9822f` / `#c4a265`), glassmorphism (all `backdrop-filter` blur) was removed from the bar,
buttons, chips and backdrop, gradient text and the card shine sweep were dropped, pill radii were
reduced to 6–12px except for small status badges, hero stat chips were replaced by a single
data-driven line, and the number of stacked gradients was cut. Shadows, hairline borders and
moderate 12–16px radii are retained.

## Verification

Checked in Chrome at 1440×900 and 390×844: no console errors or warnings, no failed requests, no
horizontal overflow, RTL and Persian glyphs render correctly, the display/body type contrast is
visible, and the item overlay dims the whole viewport. Screenshots from the final pass are in
`_review_final/`.

## Open items for the café to confirm

1. **Price scale is inconsistent in `menu-data.js`.** Café items are two- and three-digit
   (e.g. `340`, `215`) while breakfast items are six-digit (`190000`, `420000`). One of the two
   groups is almost certainly on a different unit (toman vs. rial) or is stale. Prices were left
   untouched — nothing was invented — but the "sort by price" control mixes the two scales, so this
   should be corrected at the source.
2. **`rira 1–4.png`** (photographs of the physical sign, including a gold-on-espresso version) were
   not used, because they are opaque photographs rather than transparent artwork, so they cannot be
   placed over the hero photo without cutting out the background. Happy to use the gold-on-espresso
   one as a full-bleed brand panel or to key out the background for the hero mark.
3. **The story-reel viewer was removed** as part of consolidating the recommendation blocks. The
   original implementation is intact in `_backup/` if it should be brought back.
4. Preview locally by opening `index.html`, or serve the folder
   (`python -m http.server 8124 --directory .`) — the page is fully static.
