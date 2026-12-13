#!/usr/bin/env python3
"""ML face/person backstop — EVALUATION ONLY (ticket T7).

Pure detector interface: any callable ``detect_faces(image_path) -> list[boxes]``.
The default implementation uses an OpenCV Haar cascade, imported lazily so this
module (and its tests/CI) import fine without opencv installed.

CLI: given a file of image URLs or a latest.json-shaped file, download images
serially into a cache dir, run the detector, and print per-image verdicts plus a
summary. NOT wired into the daily scraper — see docs/research/ml-backstop-eval.md.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

DEFAULT_MIN_FACES = 1
DEFAULT_DELAY = 0.3
DEFAULT_CACHE = Path("/tmp/uniqlo-evidence")
MAX_CONSECUTIVE_DOWNLOAD_FAILURES = 3


class HaarDetector:
    """Callable detect_faces(image_path) backed by an OpenCV Haar cascade."""

    def __init__(self, cv2, cascade, *, scale_factor, min_neighbors, min_size):
        self._cv2 = cv2
        self._cascade = cascade
        self._scale_factor = scale_factor
        self._min_neighbors = min_neighbors
        self._min_size = min_size
        # Settings travel with the callable so the eval report can record them.
        self.settings = {
            "detector": "opencv-haar",
            "cascade": "haarcascade_frontalface_default.xml",
            "scaleFactor": scale_factor,
            "minNeighbors": min_neighbors,
            "minSize": list(min_size),
            "cv2_version": cv2.__version__,
        }

    def __call__(self, image_path):
        cv2 = self._cv2
        img = cv2.imread(str(image_path))
        if img is None:
            raise ValueError(f"cannot read image: {image_path}")
        gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        boxes = self._cascade.detectMultiScale(
            gray,
            scaleFactor=self._scale_factor,
            minNeighbors=self._min_neighbors,
            minSize=self._min_size,
        )
        return [tuple(int(v) for v in box) for box in boxes]


def default_detector(*, scale_factor=1.1, min_neighbors=5, min_size=(30, 30)):
    """Build a detect_faces(image_path) callable backed by OpenCV Haar cascade.

    cv2 is imported here, not at module import time, so environments without
    opencv can still import this module and inject their own detector.
    """
    try:
        import cv2
    except ImportError as exc:
        raise RuntimeError(
            "OpenCV is not installed. Use a dedicated venv: "
            "python -m venv /tmp/uniqlo-ml-venv && "
            "/tmp/uniqlo-ml-venv/bin/pip install opencv-python-headless"
        ) from exc

    if not hasattr(cv2, "CascadeClassifier"):
        raise RuntimeError(
            f"opencv {cv2.__version__} removed CascadeClassifier; use opencv-python-headless<5"
        )
    cascade_file = str(Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml")
    cascade = cv2.CascadeClassifier(cascade_file)
    if cascade.empty():
        raise RuntimeError(f"could not load Haar cascade: {cascade_file}")
    return HaarDetector(
        cv2, cascade,
        scale_factor=scale_factor, min_neighbors=min_neighbors, min_size=min_size,
    )


class FaceBackstop:
    """Wrap a detect_faces(image_path) callable and evaluate a set of images."""

    def __init__(self, detector=None, *, min_faces=DEFAULT_MIN_FACES):
        self.detect_faces = detector if detector is not None else default_detector()
        self.min_faces = min_faces

    def has_face(self, image_path) -> bool:
        return len(self.detect_faces(image_path)) >= self.min_faces

    def evaluate(self, records) -> dict:
        """Evaluate records: iterable of {id, category, path}. Returns verdicts + summary.

        A record is flagged (a false-keep) when the detector returns at least
        ``min_faces`` boxes. Detector errors are counted, not fatal, so a single
        corrupt image cannot abort the eval.
        """
        verdicts = []
        sampled = downloaded_ok = errors = faces_total = flagged = 0
        by_category: dict[str, dict] = {}
        for rec in records:
            sampled += 1
            category = str(rec.get("category", "(unknown)"))
            cat = by_category.setdefault(category, {"sampled": 0, "flagged": 0, "faces": 0})
            cat["sampled"] += 1
            try:
                boxes = self.detect_faces(rec["path"])
            except Exception as exc:
                errors += 1
                verdicts.append({
                    "id": rec.get("id"), "category": category,
                    "path": str(rec.get("path")), "faces": None,
                    "flagged": False, "error": str(exc),
                })
                continue
            downloaded_ok += 1
            n = len(boxes)
            faces_total += n
            cat["faces"] += n
            is_flagged = n >= self.min_faces
            if is_flagged:
                flagged += 1
                cat["flagged"] += 1
            verdicts.append({
                "id": rec.get("id"), "category": category,
                "path": str(rec.get("path")), "faces": n,
                "flagged": is_flagged, "error": None,
            })

        summary = {
            "sampled": sampled,
            "downloaded_ok": downloaded_ok,
            "errors": errors,
            "faces_detected": faces_total,
            "flagged": flagged,
            "false_keep_rate": (flagged / sampled) if sampled else 0.0,
            "min_faces": self.min_faces,
            "by_category": by_category,
        }
        settings = getattr(self.detect_faces, "settings", None)
        if settings:
            summary["detector_settings"] = settings
        return {"verdicts": verdicts, "summary": summary}


def load_records_from_urls(path: Path) -> list[dict]:
    """Read a file of image URLs (one per line, or a JSON array)."""
    text = Path(path).read_text(encoding="utf-8").strip()
    if text.startswith("["):
        urls = json.loads(text)
    else:
        urls = [line.strip() for line in text.splitlines()
                if line.strip() and not line.startswith("#")]
    return [{"id": u.rsplit("/", 1)[-1].split("?")[0], "category": "(url)", "url": u}
            for u in urls]


def load_records_from_latest(path: Path) -> list[dict]:
    """Read products[].photo from a latest.json-shaped file."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    records = []
    for p in payload.get("products", []):
        url = p.get("photo")
        if not url:
            continue
        records.append({
            "id": f"{p.get('productId')}-{p.get('priceGroup')}",
            "category": p.get("category", "(unknown)"),
            "url": url,
        })
    return records


def download_image(url: str, dest: Path, *, opener=None) -> Path:
    """Download one URL to dest with stdlib urllib; skip non-empty cache hits."""
    dest = Path(dest)
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    opener = opener or urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with opener.open(req, timeout=30) as resp, dest.open("wb") as fh:
        fh.write(resp.read())
    return dest


def main(argv=None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--urls", type=Path, help="file of image URLs (one per line or JSON array)")
    src.add_argument("--latest", type=Path, help="latest.json-shaped file with products[].photo")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY,
                        help="seconds between serial downloads (default 0.3)")
    parser.add_argument("--limit", type=int, default=None, help="max images to evaluate")
    parser.add_argument("--min-faces", type=int, default=DEFAULT_MIN_FACES)
    parser.add_argument("--no-download", action="store_true",
                        help="treat the URLs/paths as local files (offline rerun)")
    args = parser.parse_args(argv)

    records = (load_records_from_urls(args.urls) if args.urls
               else load_records_from_latest(args.latest))
    if args.limit:
        records = records[: args.limit]
    args.cache_dir.mkdir(parents=True, exist_ok=True)

    prepared = []
    consecutive_failures = 0
    for i, rec in enumerate(records):
        if args.no_download:
            path = Path(rec["url"])
        else:
            name = f"{i:04d}_{rec['url'].rsplit('/', 1)[-1].split('?')[0]}"
            path = args.cache_dir / name
            try:
                download_image(rec["url"], path)
                consecutive_failures = 0
            except Exception as exc:
                consecutive_failures += 1
                print(f"download FAIL {rec['id']}: {exc}", file=sys.stderr)
                if consecutive_failures >= MAX_CONSECUTIVE_DOWNLOAD_FAILURES:
                    print("stopping after repeated download failures", file=sys.stderr)
                    break
                time.sleep(args.delay)
                continue
            time.sleep(args.delay)
        prepared.append({**rec, "path": str(path)})

    result = FaceBackstop(min_faces=args.min_faces).evaluate(prepared)
    for v in result["verdicts"]:
        line = (f"{v['id']}\t{v['category']}\tfaces={v['faces']}"
                f"\tflagged={v['flagged']}")
        if v["error"]:
            line += f"\terror={v['error']}"
        print(line)
    print(json.dumps(result["summary"], indent=2))
    return result


if __name__ == "__main__":
    main()
