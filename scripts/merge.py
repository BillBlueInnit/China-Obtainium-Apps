"""Generate the Obtainium export and the review status page."""

import argparse
from collections import Counter
from pathlib import Path

from catalog import (
    CATEGORIES, ROOT, app_status, atomic_write, counts, import_payload, json_text,
    load_catalog, require, validate_import,
)

START = "<!-- counts:start -->"
END = "<!-- counts:end -->"


def files_to_generate(root, catalog):
    payload = import_payload(catalog)
    validate_import(payload)
    readme = root / "README.md"
    original = readme.read_text(encoding="utf-8")
    require(original.count(START) == original.count(END) == 1 and original.index(START) < original.index(END), "README summary markers are invalid")
    totals = counts(catalog)
    sizes = Counter(app["category"] for app in catalog if app["status"] == "verified")
    summary = [START, "", f"可导入 **{totals['verified']}** 款，均已验证来源。清单共 **{len(catalog)}** 款，其中 **{totals['pending']}** 款待验证，**{totals['unavailable']}** 款当前无法通过 Obtainium 更新。", "",
               "| 分类 | 可导入 |", "| --- | ---: |"]
    summary.extend(f"| {label} | {sizes[category]} |" for category, label in CATEGORIES.items())
    summary.extend(("", END))
    intro, _, after_start = original.partition(START)
    _, _, tail = after_start.partition(END)
    return {
        root / "apps.json": json_text(payload),
        root / "docs" / "APP_STATUS.md": app_status(catalog),
        readme: intro + "\n".join(summary) + tail,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        for path, text in files_to_generate(args.root, load_catalog(args.root)).items():
            if not path.exists() or path.read_bytes() != text.encode("utf-8"):
                atomic_write(path, text)
                print(f"Generated {path.relative_to(args.root)}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Merge failed: {error}\n")


if __name__ == "__main__":
    main()
