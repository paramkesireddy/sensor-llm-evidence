"""Download datasets into data/ and verify structural invariants.

Targets:
  hapt  UCI HAPT (Smartphone-Based Recognition of Human Activities and Postural
        Transitions). Downloaded to data/hapt.zip (skipped if present), extracted
        to data/hapt/, sha256-checked against EXPECTED_SHA256, verified (RawData has 123 files; labels.txt has 1214 rows),
        and recorded in data/DATA_MANIFEST.json with the zip's sha256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

HAPT_URL = (
    "https://archive.ics.uci.edu/static/public/341/"
    "smartphone+based+recognition+of+human+activities+and+postural+transitions.zip"
)
EXPECTED_SHA256 = "4ac4ae064227c07045a99551876b54d204837e995e298b6488559e209b3deb09"
HAPT_N_RAWDATA_FILES = 123
HAPT_N_LABEL_ROWS = 1214


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    """Return the hex sha256 digest of ``path``."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"downloading {url}\n  -> {dest}")
    with urllib.request.urlopen(url) as resp, tmp.open("wb") as out:
        while block := resp.read(1 << 20):
            out.write(block)
    tmp.rename(dest)


def _safe_extract(zf: zipfile.ZipFile, dest: Path) -> None:
    root = dest.resolve()
    for member in zf.namelist():
        target = (dest / member).resolve()
        if not target.is_relative_to(root):
            raise RuntimeError(f"unsafe path in archive: {member}")
    zf.extractall(dest)


def fetch_hapt(data_dir: Path) -> int:
    """Download, extract, verify, and manifest HAPT. Returns a process exit code."""
    data_dir.mkdir(parents=True, exist_ok=True)
    zip_path = data_dir / "hapt.zip"
    out_dir = data_dir / "hapt"

    if zip_path.exists():
        print(f"{zip_path} present; skipping download")
    else:
        _download(HAPT_URL, zip_path)

    digest = sha256_file(zip_path)
    if digest != EXPECTED_SHA256:
        print(f"ERROR: {zip_path} sha256 {digest} != pinned {EXPECTED_SHA256}", file=sys.stderr)
        return 1

    with zipfile.ZipFile(zip_path) as zf:
        _safe_extract(zf, out_dir)

    raw = out_dir / "RawData"
    if not raw.is_dir():
        print(f"ERROR: {raw} not found after extraction", file=sys.stderr)
        return 1
    n_files = sum(1 for p in raw.iterdir() if p.is_file())
    labels = raw / "labels.txt"
    n_rows = (
        sum(1 for line in labels.read_text().splitlines() if line.strip())
        if labels.is_file()
        else -1
    )

    ok = True
    if n_files != HAPT_N_RAWDATA_FILES:
        print(f"ERROR: RawData has {n_files} files, expected {HAPT_N_RAWDATA_FILES}",
              file=sys.stderr)
        ok = False
    if n_rows != HAPT_N_LABEL_ROWS:
        print(f"ERROR: labels.txt has {n_rows} rows, expected {HAPT_N_LABEL_ROWS}",
              file=sys.stderr)
        ok = False
    if not ok:
        return 1

    manifest = {
        "source_url": HAPT_URL,
        "sha256": digest,
        "n_rawdata_files": n_files,
        "n_label_rows": n_rows,
        "downloaded_at": datetime.now(UTC).isoformat(),
    }
    (data_dir / "DATA_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"RawData files: {n_files}; labels.txt rows: {n_rows}")
    print(f"hapt.zip sha256: {digest}")
    return 0


TARGETS = {"hapt": fetch_hapt}


def main(argv: list[str] | None = None) -> int:
    """CLI entry point."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("target", nargs="?", default="hapt", choices=sorted(TARGETS))
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    args = ap.parse_args(argv)
    return TARGETS[args.target](args.data_dir)


if __name__ == "__main__":
    raise SystemExit(main())
