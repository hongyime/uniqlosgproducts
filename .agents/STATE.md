# STATE

## 2026-12-13 - scaffold created
- Repo `hongyime/uniqlosgproducts` created (MIT) with daily UniQlo SG tracker scaffold:
  `scripts/scrape_uniqlo.py` (curl_cffi; listing paths 5855–5858 + l2s variants/prices/stocks
  + storelocator), `data/latest.json` tracked output, GitHub Actions daily cron,
  `web/index.html` static viewer.
- Live-probed 2026-12-13: women 875 / men 776 / kids 220 / baby 138 listings; packshot =
  `images.main` entries without `model[]`; stocks keyed by `l2Id`, GST-inclusive prices.
  Full notes: theprawnresearch `docs/research/04-uniqlo-sg-product-tracker.md` (gitignored there).
- Open: per-store pickup stock endpoint unconfirmed (`storeId` rejected on `l2s`; PDP
  "Find in store" data source not isolated). ML face-detection backstop not yet wired.
- Next: first full daily pass in Actions; deploy `web/`; capture store-stock request via
  interactive browser session.
