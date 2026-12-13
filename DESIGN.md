# DESIGN — UniQlo SG Products viewer

> **Original implementation of UniQlo-theory design principles.** No UniQlo logo,
> fonts, imagery, product copy, or brand assets are used. This is an unofficial
> catalogue tracker built from public data. The design language is a set of
> principles (white canvas, rationed red signal, price-forward tabular type,
> hard corners, whitespace as divider), not a reproduction of anyone's site.

## 1. Brief

**Primary action.** Browse and filter the catalogue. Exactly one prominent
control family serves it: the category chips + in-stock toggle. Search and sort
are supporting tools, visually and semantically distinct from those filters —
they are never conflated with them.

**Information priorities (reading order).**
1. **Photo** — packshot, 3:4, first thing the eye lands on.
2. **Name** — product identity, directly under the photo.
3. **Price** — tabular numerals, sale price in signal red with the old price
   struck through.

**Left out on purpose.** No decorative badges ("New", "AI-powered"), no stat
tiles above the grid (the counts already live in the header meta line), no
subtitle under every heading, no coloured stripe on the side of a card, no
accent outline on a rounded card, no glass/blur panels, no fabricated
testimonials or logos, no hero illustration, no repeated serif-accent formula.
A generated version of this screen would add those; this one does not.

**Required content.** Product photo (alt = product name), name, category,
current price, struck-through old price when on promotion, in-stock variant
count, category chips (All/Women/Men/Kids/Baby), in-stock toggle, search input,
sort control, detail dialog (big packshot, name, category, price/promo, full
variant matrix with colour/size/price/stock per `l2Id`, close button + Escape,
focus return), stores list (name + address from `data.stores`), data freshness
meta line, disclaimer footer.

**Data shape → component.** Many comparable items → filter + results grid
(cards, not a table). One object → detail dialog with a table for its variant
matrix. A list of places → `<details>` disclosure with a plain list. A single
verdict (empty result) → inline status with a clear-filters action.

## 2. Layout

`Layout: Single-column page — sticky header (title + freshness meta) over two control rows (tools: search | sort; filters: category chips + in-stock toggle), then a responsive 2/3/4-up product grid, then a stores <details> below the grid; one detail <dialog> overlays on demand.`

- Breakpoints: 2-up < 768px, 3-up 768–1023px, 4-up ≥ 1024px.
- Gutters: 8–16px between controls, 16–24px between grid cards and at page
  edges (16px mobile, 24px ≥ 1024px).
- The grid is the page; the header is the only sticky region and never covers a
  focus ring (controls sit below it in normal flow).

## 3. Tokens

All visual values trace to these CSS custom properties in `web/index.html`.
No hardcoded magic numbers for colour, spacing, type, or radius in components.

| Role | Token | Value | Use |
|---|---|---|---|
| Canvas | `--canvas` | `#fff` | page + header + control backgrounds |
| Surface | `--surface` | `#f5f5f5` | image placeholder |
| Ink | `--ink` | `#1a1a1a` | headings, names, active chip, focus ring |
| Body | `--body` | `#333` | status text |
| Muted | `--muted` | `#666` | category, stock, meta, addresses |
| Faint | `--faint` | `#999` | struck-through old price |
| Line | `--line` | `#e0e0e0` | dividers, table rules, dialog border |
| Border | `--border` | `#ccc` | control edges |
| Signal | `--signal` | `#d32820` | **sale prices only** |
| Success | `--success` | `#1a8917` | in-stock text |
| Font | `--font` | `system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif` | geometric-neutral system sans; no web font |
| Price figures | — | `font-variant-numeric: tabular-nums` | all prices and counts |
| Image corners | — | `0px` | packshots |
| Control corners | — | `2px` | chips, inputs, select, buttons, dialog |
| Grid gap | — | `24px 16px` (row column) | card gutters |
| Control gap | — | `8px` | between chips/tools |
| Page padding | — | `16px` / `24px` | mobile / ≥1024px |

**Signal red is rationed.** `#d32820` appears only on a sale price. Focus is
encoded with a 2px `--ink` ring, selected chips with an `--ink` fill, and stock
with `--success` — never with red. This keeps the one accent meaningful.

## 4. Motion

| Token | Value | Use |
|---|---|---|
| `--t-fast` | `150ms` | hover / colour transitions |
| `--t-mid` | `250ms` | reserved for state changes |
| `--t-slow` | `350ms` | reserved for arrivals |
| `--ease` | `cubic-bezier(0.4, 0, 0.2, 1)` | all of the above |

Motion only on interaction or state change, on `transform`/`opacity`/colour.
Under `prefers-reduced-motion: reduce` all transitions and animations collapse
to `0ms` and smooth scrolling is disabled.

## 5. Components

- **Card** — native `<button class="card">` (button semantics, keyboard
  reachable, `aria-label` = "View details: name, price"). Contains the
  packshot, name, category, price, stock count. Extends the phase-1 card; no
  new primitive.
- **Chip** — phase-1 `<button class="chip" aria-pressed>`; active state is an
  ink fill, not a coloured edge.
- **Tools** — `<input type="search">` and `<select>` in a row above the chips,
  boxed with `--border` and `2px` corners so they read as tools, not filters.
- **Detail dialog** — native `<dialog>` with `showModal()`; close button and
  Escape; focus returns to the originating card on `close`. Variant matrix is
  a real `<table>` inside a horizontal scroll container.
- **Stores** — `<details>` with `<summary>Stores (n)</summary>` and a plain
  list of name + address.

## 6. Accessibility — WCAG 2.2 AA

Provisions built in; live browser probe is a separate T9 acceptance step and is
not claimed here.

| Criterion | Provision | Status |
|---|---|---|
| 1.4.3 / 1.4.11 Contrast | ink `#1a1a1a` on `#fff` ≈ 16:1; muted `#666` ≈ 5.7:1; signal `#d32820` ≈ 4.8:1; success `#1a8917` ≈ 4.6:1 | by construction |
| 2.4.7 / 2.4.11 Focus | 2px `--ink` `:focus-visible` ring on every control; header is the only sticky region | by construction |
| 2.5.8 Target size | chips, search, select, cards, close, summary all ≥ 44px min-height | by construction |
| 2.1.1 / 2.1.2 Keyboard | native buttons/select/dialog; Escape closes dialog; no focus trap beyond modal | by construction |
| 1.4.10 / 1.4.12 Reflow | 2-up at 390px; `overflow-wrap: anywhere` on names/addresses; variant table scrolls horizontally (data-table exemption) | by construction |
| 2.5.7 / 3.3.8 / 3.2.6 / 3.3.7 | no drag, no auth, no cognitive test, no repeated fields | N/A |
| State-stable controls | label/spinner slots unchanged across states; no width shift on hover/press | by construction |

## 7. Accepted debt

- Stores list is capped at 30 entries (`shortcut` in code); raise if the
  store-locator limit changes.
- Search matches product name only; category and stock remain chip filters.
- No history chart in this phase (T6 slice, deferred by ticket).
