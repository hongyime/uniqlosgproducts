# DESIGN — UniQlo SG Products viewer

## 1. Brief

The viewer is an original, dark, tracker-first catalogue: a useful nightly
readout of the Singapore catalogue, not a storefront recreation. It uses no
UniQlo logo, fonts, imagery, UI copy, or trade dress. Product photos and names
remain public catalogue data.

The reading order is deliberate:

1. The masthead establishes the snapshot as a daily signal and shows freshness.
2. The shelf makes search, sort, category, and availability filters immediate.
3. The result count explains the current filtered set before the product grid.
4. Product media, name, and current price lead each tile; stock is supporting
   evidence.
5. The dialog exposes the complete variant and store-stock detail without
   changing the catalogue route.

Required content is unchanged: category chips, in-stock toggle, search, sort,
packshot, name, price/promotion, online stock count, detail variant matrix,
store list, freshness, authentication, watchlist, alerts, and disclaimer.

Deliberately excluded: a theme switcher, virtualized grid, new API routes,
dependencies, branded UniQlo assets, gradients, decorative badges, marketing
hero content, and a history chart.

## 2. Layout

`Sticky masthead (eyebrow + title, freshness, account controls) → shelf (search/sort then filters) → result count → responsive product grid → signed-in watchlist and stores disclosures → footer → modal detail dialog.`

- Product grid: two columns below 768px, three from 768px, and four from
  1024px. Gaps grow from 12px to 20px horizontally and 32px to 44px vertically.
- Page gutters: 16px mobile and 24px desktop.
- Cards are hard-edged, media-led buttons. The amber divider and reduced image
  opacity are feedback only; they do not move surrounding content.
- The detail dialog remains a native modal with a horizontally scrollable
  variant table. Stores and watchlist remain native `<details>` disclosures.

## 3. Tokens

All component colour, spacing, and timing values are CSS custom properties in
`web/index.html`.

| Role | Token | Value | Use |
|---|---|---|---|
| Canvas | `--canvas` | `#12130f` | Page, header, dialog |
| Surface | `--surface` | `#1b1d17` | Inputs, image fallback |
| Primary text | `--ink` | `#f3f1e8` | Headings and product identity |
| Supporting text | `--muted` | `#a6aa9a` | Metadata and labels |
| Rules | `--line` / `--border` | `#3d4237` / `#646b5a` | Dividers and controls |
| Warm action | `--accent` | `#f4c95d` | Active controls, focus, links |
| Sale | `--signal` | `#ff765c` | Promotional prices only |
| In stock | `--success` | `#b7dc6d` | Positive availability only |
| Error | `--danger` | `#ff9d89` | Load failure copy only |
| Display text | `--font` | System sans stack | All interface copy |
| Numeric text | `--mono` | System monospace stack | Prices, counts, metadata |
| Spacing | `--space-1` … `--space-4` | 8px … 24px | Layout rhythm |
| Motion | `--t-fast` / `--t-mid` | 150ms / 200ms | Colour, opacity, dialog feedback |

There are no rounded cards, gradients, web fonts, or animation-led layout
changes. Images, controls, and the dialog use square corners.

## 4. States and interaction

- Catalogue: loading, loaded count, filtered empty state with Clear filters,
  and a retryable load failure.
- Store stock: pending text in the dialog, unavailable/empty explanation, and
  retryable fetch failure. The `store-stock.json` route and encoding stay
  unchanged.
- Account: account-tools loading and unavailable feedback, sign-in-link send
  pending state, and sign-out state. The Supabase contract remains unchanged.
- Watchlist: loading, empty, populated alerts, fetch failure with retry, and
  save pending feedback.
- A polite live region announces catalogue filter-result changes. Account and
  watchlist feedback is also exposed through polite status regions.

All controls retain visible labels or visually hidden programmatic labels. The
native dialog keeps Escape-to-close and returns focus to the opening card.

## 5. Accessibility

- The dark tokens provide high contrast for primary text, focus, and state
  colour. State is always communicated in words as well as colour.
- Controls retain a 44px minimum target; focus is a 2px amber ring with a 3px
  offset, including links.
- Product names and addresses wrap, while the variant table uses horizontal
  scrolling as a legitimate data-table exception.
- `prefers-reduced-motion: reduce` disables all transition and animation time.
  Otherwise motion is limited to 150–200ms opacity and colour feedback.

## 6. Accepted debt

- The stores disclosure is capped at 30 entries (`shortcut` in code); raise the
  cap if the store-locator limit changes.
- Search still matches product name only. Category and availability remain
  explicit shelf filters.
- Browser, screen-reader, and mobile visual checks are a separate acceptance
  step; the implementation does not claim them without that authorization.
