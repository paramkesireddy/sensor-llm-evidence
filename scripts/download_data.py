"""Download HAPT and MIT-BIH into data/ with checksum verification."""

from __future__ import annotations

from pathlib import Path


def main(dest: Path = Path("data")) -> None:
    """Fetch and verify all datasets."""
    raise NotImplementedError


if __name__ == "__main__":
    main()
