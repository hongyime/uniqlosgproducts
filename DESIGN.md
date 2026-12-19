# DESIGN — Singapore product catalogue

## Brief

The viewer is an original, light retail utility for a daily Singapore product
catalogue. It takes layout cues from practical retail catalogues—clear product
media, compact controls, and selection before availability—without copying a
brand logo, asset, proprietary copy, or trade dress. Product names and
packshots remain source data, and the factual source disclaimer remains clear.

## Layout

`Mobile-first masthead (catalogue title, freshness, account) → search/sort →
category and availability filters → result count → responsive product grid →
watchlist and stores disclosures → footer → native detail dialog.`

- The masthead stacks on mobile and becomes a compact two-column utility bar
  from 768px. The freshness stamp is formatted in `Asia/Singapore`, without
  seconds.
- The grid is two columns below 768px, three columns from 768px, and four
  columns from 1024px. Page gutters are 16px on mobile and 24px on desktop.
- Controls are neutral unless they are the primary next step. The red fill is
  reserved for sending a sign-in link and adding a watch.
- The dialog is selection-first: source-labelled colour buttons, then size
  buttons for that colour, then one selected variant's online and store status.

## Availability data

`data/latest.json` is the online source. Its quantity, when present, is shown
only as online quantity. `data/store-stock.json` is lazy-loaded for the selected
variant and supplies only one status character per store: `I` in stock, `L` low
stock, `O` out of stock, and `N` not carried. The UI never presents those
statuses as quantities.

The selected variant gets an accessible segmented status bar and visible counts
of stores in each `I`/`L`/`O`/`N`/`-` state, plus an accessible sortable store
list. These are status counts, never inventory quantities. Its collapsed map
uses Leaflet with OpenStreetMap tiles and the required attribution, has no API
key, and is initialized only when opened. The SRI-pinned map assets and failed
tile loads can be retried; its lettered, shape-differentiated markers and text
legend repeat the store-list status rather than relying on colour. It is a
supporting panel rather than a mobile-first destination.

Colour names/codes and adult numeric size codes are source labels; the viewer
does not infer colour hex values or translate `002`/`003` into letter sizes.
Numeric kids and baby source sizes retain their existing `cm` display.

## States and accessibility

- Catalogue, store-stock, account, and watchlist loading/error/empty states
  remain explicit and retryable where a fetch can fail.
- The auth form's `[hidden]` state explicitly wins over its flex layout rule.
- Live announcements cover catalogue results and selected-store loading.
- The native dialog keeps Escape-to-close and restores focus to the product
  card. Inputs have labels, controls keep 44px targets, and visible focus is a
  red two-pixel outline.
- Motion is limited to 150–200ms opacity and colour feedback, and is disabled
  by `prefers-reduced-motion: reduce`.

## Deliberately excluded

No build tooling, package, API route, brand asset, custom map service, map API
key, store quantity estimate, theme switcher, marketing hero, or history chart
is added.
