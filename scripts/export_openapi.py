"""Write the service's OpenAPI document to docs/openapi.yaml.

Usage: python scripts/export_openapi.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pledge.config import Settings  # noqa: E402
from pledge.main import create_app  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(key_pepper="export-only-not-a-secret", db_path=f"{tmp}/x.db")
        spec = create_app(settings).openapi()
    out = ROOT / "docs" / "openapi.yaml"
    out.write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True, width=100),
        encoding="utf-8",
        newline="\n",  # same bytes on Windows and Linux
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
