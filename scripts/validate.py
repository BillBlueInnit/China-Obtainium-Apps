"""Validate the catalog, Obtainium schema subset, and generated files."""

import argparse
from pathlib import Path

from catalog import ROOT, counts, load_catalog, read_json, validate_import
from merge import files_to_generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        catalog = load_catalog(args.root)
        validate_import(read_json(args.root / "apps.json"))
        for path, expected in files_to_generate(args.root, catalog).items():
            if path.read_bytes() != expected.encode("utf-8"):
                raise ValueError(f"{path.relative_to(args.root)} is out of date. Run python scripts/merge.py")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Validation failed: {error}\n")
    print(f"Validated {len(catalog)} records and {counts(catalog)['verified']} Obtainium configs")


if __name__ == "__main__":
    main()
