# ML face/person backstop — evaluation (ticket T7)

Date: 2026-12-13 · Scope: EVALUATION ONLY. Nothing here is wired into the daily scraper.

## Question

The packshot photo rule (`images.main`/`sub` entry without `model[]`, see `04-uniqlo-sg-product-tracker.md` §5) is a metadata heuristic. Does it leak on-model photos often enough to justify an ML person/face backstop in the daily path?

## Method

- Sample: listing-API only (no `l2s`/stock calls). 75 listings per category (women/men/kids/baby) via the scraper's own `fetch_listing` + `dedupe_listing` + `packshot()` helpers; manifest of kept packshot URLs per category (300 products with photos).
- Download: 300/300 images OK, 0 detector errors, serial with delay, cached under `/tmp/uniqlo-evidence/` (not in repo).
- Detector: OpenCV Haar frontal-face cascade (`haarcascade_frontalface_default.xml`), the classic baseline. NOTE: OpenCV 5 removed `CascadeClassifier`; eval ran on `opencv-python-headless==4.14.0` in a throwaway venv. `scripts/face_backstop.py` now raises a clear error on OpenCV ≥5.
- Two parameter sets on the identical 300 images:

| Settings | scaleFactor | minNeighbors | minSize | flagged ≥1 face | total "faces" |
|---|---|---|---|---|---|
| default | 1.1 | 5 | 30×30 | 133/300 (44.3%) | 269 |
| strict | 1.1 | 10 | 40×40 | 39/300 (13.0%) | 61 |

- By category (default → strict flagged): women 41→11, men 45→18, kids 32→9, baby 15→1 (of 75 each).
- Extreme case: one women’s packshot (E487689-000-00) produced **11 “faces”** at default settings.

## Interpretation

The detector is operating in a false-positive-dominated regime on garment photography:

1. **Parameter sensitivity is the tell.** Tightening `minNeighbors` 5→10 and `minSize` 30→40 — with no image change — collapses flags by 70% (133→39). A true-face measurement does not move like that; a texture/pattern false-positive process does (Haar features fire on folds, seams, prints, plaids).
2. **Multi-face counts are physically implausible** for packshots (11 claimed faces in one flat product photo).
3. **Visual spot-check was attempted and unavailable** (image-analysis tooling timed out repeatedly on 2026-12-13), so no per-image ground truth is claimed here. The sensitivity evidence stands without it.
4. Even a perfect Haar frontal-face detector would miss profile, cropped, and back-of-head people — it cannot satisfy a *person* backstop by construction.

Conclusion: this eval **cannot estimate the heuristic’s true false-keep rate**, because the instrument (Haar) is invalid for this image domain. The 44.3%/13.0% numbers measure the detector, not the catalogue.

## Decision

- **Do not integrate** Haar (or any detector evaluated here) into the daily path. The metadata heuristic remains the photo rule, as locked in SPEC.
- The ML backstop stays an open item (SPEC T5) requiring: (a) a modern detector (MediaPipe face/person or YOLO-class) evaluated the same way, and (b) a small human-labeled subsample (even 50 images hand-checked) to separate true leaks from detector false positives. Revisit only if that eval shows a true false-keep rate > 1%.
- `scripts/face_backstop.py` is kept as the eval harness (injectable detector, offline tests) so a future detector plugs into the same interface.

## Reproduce

```bash
python3 -m venv /tmp/uniqlo-ml-venv
/tmp/uniqlo-ml-venv/bin/pip install "opencv-python-headless<5"
/tmp/uniqlo-ml-venv/bin/python scripts/face_backstop.py \
  --latest /tmp/uniqlo-evidence/listing-latest.json \
  --cache-dir /tmp/uniqlo-evidence --delay 0
```
