"""Check published sources without changing the reviewed catalog."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from pathlib import Path
from struct import error as StructError
from time import sleep
from urllib.error import HTTPError, URLError
from zipfile import BadZipFile

from catalog import ROOT, atomic_write, json_text, load_catalog, md
from sources import SOURCE_CHECKS

ONLINE_STATES = {"ok": "通过", "network_error": "网络异常", "source_error": "来源异常", "not_published": "待人工复核"}
RETRYABLE_HTTP = {408, 425, 429, 500, 502, 503, 504}


def check_app(app, timeout, attempts):
    proof = app["verification"]
    result = {"name": app["name"], "package": app["package"], "source_url": app["source_url"],
              "catalog_status": app["status"], "last_verified": proof["date"] if proof else None}
    if app["status"] != "verified":
        return result | {"result": "not_published", "detail": app["notes"], "attempts": 0}
    for attempt in range(1, attempts + 1):
        status = "source_error"
        try:
            latest = SOURCE_CHECKS[app["source_type"]](app, timeout)
            if set(latest["certificates"]) != set(proof["certificates"]):
                detail = "Signing certificate changed. Review signer history before updating the catalog."
            elif int(latest["version_code"]) < int(proof["version_code"]):
                detail = "Store returned an APK older than the reviewed version."
            else:
                return result | latest | {"result": "ok", "detail": "", "attempts": attempt}
        except HTTPError as error:
            status = "network_error" if error.code in RETRYABLE_HTTP else "source_error"
            detail = f"HTTP {error.code}"
            error.close()
        except (URLError, TimeoutError, OSError, HTTPException) as error:
            status = "network_error"
            detail = str(error)
        except (ValueError, KeyError, IndexError, StopIteration, StructError, BadZipFile) as error:
            detail = str(error) or type(error).__name__
        if status != "network_error" or attempt == attempts:
            return result | {"result": status, "detail": detail, "attempts": attempt}
        sleep(attempt)


def markdown(report):
    stats = report["counts"]
    lines = ["# Obtainium 来源巡检", "", f"检查时间 `{report['checked_at']}`。", "",
             " | ".join(f"{label} {stats[key]}" for key, label in ONLINE_STATES.items()), "",
             "| 应用 | 最近人工验证 | 巡检结果 | 来源版本 | 备注 |", "| --- | --- | --- | --- | --- |"]
    for row in report["apps"]:
        values = (row["name"], row["last_verified"] or "—", ONLINE_STATES[row["result"]], row.get("version", "—"), row["detail"])
        lines.append("| " + " | ".join(md(value) for value in values) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--timeout", type=float, default=12)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--attempts", type=int, default=3)
    failure_mode = parser.add_mutually_exclusive_group()
    failure_mode.add_argument("--strict", action="store_true", help="exit 2 if there are any source or network anomalies")
    failure_mode.add_argument("--fail-on-source-error", action="store_true", help="exit 2 on source errors and report transient network errors")
    args = parser.parse_args()
    if not 0 < args.timeout <= 60 or not 1 <= args.workers <= 16 or not 1 <= args.attempts <= 5:
        parser.error("Invalid timeout, worker count, or attempt count")
    try:
        apps = load_catalog(args.root)
        start = datetime.now(timezone.utc)
        output = args.output or args.root / "reports" / start.strftime("%Y%m%dT%H%M%S%fZ")
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            results = list(executor.map(lambda app: check_app(app, args.timeout, args.attempts), apps))
        totals = Counter(result["result"] for result in results)
        report = {"checked_at": start.isoformat(timespec="seconds"), "counts": {key: totals[key] for key in ONLINE_STATES}, "apps": results}
        atomic_write(output / "sources.json", json_text(report))
        atomic_write(output / "sources.md", markdown(report))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Source check failed: {error}\n")
    print(f"Sources: {report['counts']}. Reports: {output}")
    if (args.strict and totals["network_error"]) or ((args.strict or args.fail_on_source_error) and totals["source_error"]):
        parser.exit(2)


if __name__ == "__main__":
    main()
