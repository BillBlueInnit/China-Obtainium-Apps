"""Catalog validation and deterministic rendering shared by the CLI tools."""

from collections import Counter
from datetime import date
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit

from sources import (
    ARKNIGHTS_DOWNLOAD, ARKNIGHTS_PACKAGE, DIRECT_SETTINGS, OPPO_COMMUNITY_APK, OPPO_COMMUNITY_PACKAGE, VIVO_SOURCE_RE,
    VIVO_WEBSITE_API, VIVO_WEBSITE_PACKAGE, VIVO_WEBSITE_SETTINGS,
)

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = {
    "games": "游戏与社区",
    "social": "社交通讯", "shopping": "购物与支付", "video": "视频", "music": "音乐",
    "travel": "地图与出行", "tools": "浏览器与工具", "news": "新闻与阅读", "system": "系统与智能设备",
}
STATUSES = {"verified": "已验证", "pending": "待验证", "unavailable": "当前无法通过 Obtainium 更新"}
SOURCE_LABELS = {"vivo": "vivo 应用商店（中国大陆）", "html": "vivo 官网下载接口", "direct_apk": "厂商官网 APK 直链"}
SOURCE_SETTINGS = {"vivo": {}, "html": VIVO_WEBSITE_SETTINGS, "direct_apk": DIRECT_SETTINGS}
FIXED_SOURCES = {"html": (VIVO_WEBSITE_API, VIVO_WEBSITE_PACKAGE), "direct_apk": (OPPO_COMMUNITY_APK, OPPO_COMMUNITY_PACKAGE)}
# Each entry binds a game package to its verified vendor download and evidence page.
OFFICIAL_GAME_SOURCES = {ARKNIGHTS_PACKAGE: (ARKNIGHTS_DOWNLOAD, "https://ak.hypergryph.com/lps/v26")}
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
CERTIFICATE = re.compile(r"[0-9a-f]{64}")
FIELDS = {"name", "package", "category", "source_type", "source_url", "official_url", "checked_on", "status", "notes", "verification"}
EVIDENCE_FIELDS = {"date", "version", "version_code", "publisher", "certificates"}
IMPORT_FIELDS = {"id", "name", "author", "url", "additionalSettings", "apkUrls", "categories"}


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def strict_json(text):
    def invalid_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    return json.loads(text, object_pairs_hook=unique_object, parse_constant=invalid_constant)


def read_json(path):
    return strict_json(path.read_text(encoding="utf-8"))


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staging = Path(temporary.name)
        temporary.write(content.encode("utf-8"))
    try:
        staging.replace(path)
    finally:
        staging.unlink(missing_ok=True)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip() and not any(ord(c) < 32 for c in value)


def https_url(value):
    if not nonempty(value) or not value.isascii() or re.search(r"[\s\\<>]", value):
        return False
    parts = urlsplit(value)
    return (
        parts.scheme == "https"
        and bool(re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z][a-z0-9-]*", parts.netloc))
        and not parts.fragment
    )


def iso_day(value):
    require(isinstance(value, str) and bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)), "Expected date YYYY-MM-DD")
    return date.fromisoformat(value)


def valid_source(kind, url, package):
    if not https_url(url):
        return False
    permitted = OFFICIAL_GAME_SOURCES.get(package)
    if kind == "direct_apk" and permitted and permitted[0] == url:
        return True
    if kind == "vivo":
        return bool(VIVO_SOURCE_RE.fullmatch(url))
    return isinstance(kind, str) and FIXED_SOURCES.get(kind) == (url, package)


def validate_record(app, category):
    require(isinstance(app, dict) and app.keys() == FIELDS, "Unexpected or missing catalog fields")
    require(app["category"] == category, "Category must match filename")
    require(nonempty(app["name"]) and nonempty(app["notes"]), "Missing name or notes")
    require(isinstance(app["status"], str) and app["status"] in STATUSES, "Unknown verification status")
    checked = iso_day(app["checked_on"])
    package = app["package"]
    if package is not None:
        require(isinstance(package, str) and PACKAGE.fullmatch(package), "Invalid Android package name")
    if app["official_url"] is not None:
        require(https_url(app["official_url"]), "Invalid official URL")
    kind = app["source_type"]
    if kind is None:
        require(app["source_url"] is None, "A source URL requires a supported source type")
    else:
        require(valid_source(kind, app["source_url"], package), "Invalid Obtainium application source")
    if category == "games" and kind is not None:
        require(kind == "direct_apk" and OFFICIAL_GAME_SOURCES.get(package) == (app["source_url"], app["official_url"]),
                "Games require an approved first-party, official-server Android package")
    proof = app["verification"]
    if app["status"] == "verified" or proof is not None:
        require(package is not None and kind is not None and app["official_url"] is not None, "Verified evidence requires package and source URLs")
        require(isinstance(proof, dict) and proof.keys() == EVIDENCE_FIELDS, "Missing or invalid verification evidence")
        require(iso_day(proof["date"]) <= checked, "Evidence date follows last review")
        require(nonempty(proof["version"]) and nonempty(proof["publisher"]), "Missing verified version or publisher")
        require(isinstance(proof["version_code"], str) and re.fullmatch(r"[0-9]+", proof["version_code"]), "Invalid version code")
        hashes = proof["certificates"]
        require(isinstance(hashes, list) and hashes and all(isinstance(h, str) and CERTIFICATE.fullmatch(h) for h in hashes), "Missing or invalid signing certificates")
        require(len(set(hashes)) == len(hashes), "Duplicate signing certificates")


def load_catalog(root=ROOT):
    directory = root / "apps"
    require({path.stem for path in directory.glob("*.json")} == CATEGORIES.keys(), "Catalog files must match the configured categories")
    catalog = []
    seen = {field: set() for field in ("name", "package", "source_url")}
    for category in CATEGORIES:
        path = directory / f"{category}.json"
        records = read_json(path)
        require(isinstance(records, list), f"{path.name}: expected an array")
        for index, app in enumerate(records, 1):
            try:
                validate_record(app, category)
                for field, values in seen.items():
                    value = app[field]
                    if value is not None:
                        key = value if field == "source_url" else value.casefold()
                        require(key not in values, f"Duplicate {field}: {value}")
                        values.add(key)
            except (ValueError, TypeError) as error:
                raise ValueError(f"{path.name} #{index}: {error}") from error
            catalog.append(app)
    return catalog


def import_payload(catalog):
    apps = []
    for app in catalog:
        if app["status"] != "verified":
            continue
        proof = app["verification"]
        settings = {"refreshBeforeDownload": True, "allowedSigningCertHashes": "\n".join(proof["certificates"])}
        settings.update(SOURCE_SETTINGS[app["source_type"]])
        exported = {
            "id": app["package"], "name": app["name"], "author": proof["publisher"],
            "url": app["source_url"], "additionalSettings": json.dumps(settings, separators=(",", ":")),
            "apkUrls": "[]", "categories": [CATEGORIES[app["category"]]],
        }
        if app["package"] in OFFICIAL_GAME_SOURCES:
            exported["overrideSource"] = "DirectAPKLink"
        apps.append(exported)
    return {"schemaVersion": 2, "apps": apps}


def validate_import(payload):
    require(isinstance(payload, dict) and payload.keys() == {"schemaVersion", "apps"}, "Invalid Obtainium export envelope")
    require(type(payload["schemaVersion"]) is int and payload["schemaVersion"] == 2, "Expected Obtainium export schema version 2")
    require(isinstance(payload["apps"], list) and payload["apps"], "Obtainium export must contain apps")
    ids = set()
    for app in payload["apps"]:
        require(isinstance(app, dict), "Expected an Obtainium app object")
        official_game = app.get("id") in OFFICIAL_GAME_SOURCES
        expected_fields = IMPORT_FIELDS | {"overrideSource"} if official_game else IMPORT_FIELDS
        require(app.keys() == expected_fields, "Unexpected or missing Obtainium app fields")
        if official_game:
            require(app["overrideSource"] == "DirectAPKLink", "Official game requires the direct APK source override")
        require(all(nonempty(app[key]) for key in ("id", "url", "name", "author")), "Missing Obtainium app identity")
        require(PACKAGE.fullmatch(app["id"]) and app["id"].casefold() not in ids, "Invalid or duplicate Obtainium app ID")
        ids.add(app["id"].casefold())
        kind = next((kind for kind, (url, _) in FIXED_SOURCES.items() if url == app["url"]), "vivo")
        if OFFICIAL_GAME_SOURCES.get(app["id"], (None,))[0] == app["url"]:
            kind = "direct_apk"
        require(valid_source(kind, app["url"], app["id"]), "Invalid active application URL")
        require(isinstance(app["categories"], list) and len(app["categories"]) == 1 and app["categories"][0] in CATEGORIES.values(), "Invalid Obtainium categories")
        if app["categories"] == [CATEGORIES["games"]]:
            require(kind == "direct_apk" and OFFICIAL_GAME_SOURCES.get(app["id"], (None,))[0] == app["url"],
                    "Game imports require an approved official-server download")
        require(app["apkUrls"] == "[]", "Expected an uncached APK URL list")
        require(isinstance(app["additionalSettings"], str), "additionalSettings must be a JSON string")
        settings = strict_json(app["additionalSettings"])
        require(isinstance(settings, dict), "Invalid Obtainium settings")
        hashes = settings.pop("allowedSigningCertHashes", None)
        require(settings.pop("refreshBeforeDownload", None) is True and isinstance(hashes, str) and all(CERTIFICATE.fullmatch(h) for h in hashes.split("\n")), "Invalid download refresh or signing policy")
        require(settings == SOURCE_SETTINGS[kind], "Unexpected source-specific Obtainium settings")


def counts(catalog):
    return Counter(app["status"] for app in catalog)


def md(value):
    text = str(value).replace("\r", " ").replace("\n", " ")
    return re.sub(r"([\\|\[\]`<>&*_])", r"\\\1", text)


def app_status(catalog):
    totals = counts(catalog)
    lines = ["# 应用状态", "", "此文件由 `python scripts/merge.py` 从分类清单生成。在线巡检报告见 Actions。", "",
             f"清单共 {len(catalog)} 款，导入 {totals['verified']} 款，待验证 {totals['pending']} 款，当前无法通过 Obtainium 更新 {totals['unavailable']} 款。", "",
             "| 应用 | 分类 | Android 包名 | 来源 | 最近复核 | 最近验证成功 | 状态 | 备注 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for app in catalog:
        source = app["source_url"] or app["official_url"]
        label = SOURCE_LABELS.get(app["source_type"], "官方参考")
        proof = app["verification"]
        columns = [md(app["name"]), CATEGORIES[app["category"]], f"`{app['package']}`" if app["package"] else "—",
                   f"[{label}](<{source}>)" if source else "—", app["checked_on"], proof["date"] if proof else "—",
                   STATUSES[app["status"]], md(app["notes"])]
        lines.append("| " + " | ".join(columns) + " |")
    return "\n".join(lines) + "\n"
