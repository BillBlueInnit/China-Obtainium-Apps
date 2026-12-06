"""Online probes for the source types supported by this catalog."""

from io import SEEK_CUR, SEEK_END, SEEK_SET
import json
import re
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from apk import inspect_apk

VIVO_DETAIL = "https://detail-browser.vivo.com.cn/v115/index.html?appId="
VIVO_API = "https://h5-api.appstore.vivo.com.cn/detailInfo?appId="
VIVO_DOWNLOAD = "https://appstore.vivo.com.cn/appinfo/downloadApkFile?id="
VIVO_SOURCE_RE = re.compile(re.escape(VIVO_DETAIL) + r"[1-9][0-9]*")
VIVO_CDN_RE = re.compile(r"apkwificdn[0-9]+(?:-v6dl)?\.vivo\.com\.cn")
VIVO_WEBSITE_API = "https://www.vivo.com.cn/floating/downLoad"
VIVO_WEBSITE_PACKAGE = "com.vivo.space"
VIVO_WEBSITE_UA = "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 Chrome/130.0.0.0 Mobile Safari/537.36"
VIVO_WEBSITE_CDN = r"^https://cn-exstatic-vivofs\.iqoo\.com/[A-Za-z0-9_/-]+\.apk$"
OPPO_COMMUNITY_APK = "https://imgfs.oppo.cn/uploads/common/OPPOCommunity.apk?v=2022-11-04"
OPPO_COMMUNITY_PACKAGE = "com.oppo.community"
ARKNIGHTS_DOWNLOAD = "https://ak.hypergryph.com/downloads/android_lastest"
ARKNIGHTS_PACKAGE = "com.hypergryph.arknights"
DIRECT_SETTINGS = {"defaultPseudoVersioningMethod": "partialAPKHash"}
VIVO_WEBSITE_SETTINGS = {
    **DIRECT_SETTINGS,
    "customLinkFilterRegex": VIVO_WEBSITE_CDN,
    "requestHeader": [{"requestHeader": "User-Agent: " + VIVO_WEBSITE_UA}],
    "versionDetection": False,
}
CONTENT_RANGE = re.compile(r"bytes ([0-9]+)-([0-9]+)/([0-9]+)")
MAX_READ = 12 * 1024 * 1024
USER_AGENT = "China-Obtainium-Apps source checker/1.0"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, timeout, **headers):
    opener = build_opener(NoRedirect())
    return opener.open(
        Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity", **headers}),
        timeout=timeout,
    )


def read_detail(url, timeout, user_agent=USER_AGENT):
    with request(url, timeout, **{"User-Agent": user_agent}) as response:
        data = response.read(2_000_001)
    if len(data) > 2_000_000:
        raise ValueError("Store metadata exceeds inspection limit")
    detail = json.loads(data)
    if not isinstance(detail, dict):
        raise ValueError("Unexpected store metadata")
    return detail


def vivo_download_urls(app_id, timeout):
    try:
        with request(VIVO_DOWNLOAD + app_id, timeout) as response:
            raise ValueError(f"Expected a vivo CDN redirect, got HTTP {response.status}")
    except HTTPError as error:
        with error:
            if error.code not in {301, 302, 303, 307, 308}:
                raise
            location = error.headers.get("Location", "")
    cdn = urlsplit(location)
    if (
        cdn.scheme not in {"http", "https"}
        or not VIVO_CDN_RE.fullmatch(cdn.netloc)
        or not cdn.path.startswith("/appstore/")
        or not cdn.path.endswith(".apk")
        or cdn.fragment
    ):
        raise ValueError("Unexpected vivo APK CDN redirect")
    return location, urlunsplit(cdn._replace(scheme="https"))


class RangeFile:
    """Seekable view of an APK that never downloads an entire package."""

    def __init__(self, url, timeout):
        self.url = url
        self.timeout = timeout
        self.position = 0
        self.size = None
        self.etag = None
        if self.read(4) != b"PK\x03\x04":
            raise ValueError("Download does not start with an APK ZIP header")

    def tell(self):
        return self.position

    def seek(self, offset, whence=SEEK_SET):
        base = {SEEK_SET: 0, SEEK_CUR: self.position, SEEK_END: self.size}[whence]
        if base + offset < 0:
            raise OSError("Range starts before beginning of APK")
        self.position = base + offset
        return self.position

    def seekable(self):
        return True

    def read(self, count=-1):
        if self.size is not None:
            remaining = max(0, self.size - self.position)
            count = remaining if count < 0 else min(count, remaining)
        if count == 0:
            return b""
        if not 0 < count <= MAX_READ:
            raise ValueError("APK range exceeds inspection limit")
        end = self.position + count - 1
        headers = {"Range": f"bytes={self.position}-{end}"}
        if self.etag and not self.etag.startswith("W/"):
            headers["If-Match"] = self.etag
        with request(self.url, self.timeout, **headers) as response:
            span = CONTENT_RANGE.fullmatch(response.headers.get("Content-Range", ""))
            if not span or response.status != 206:
                raise ValueError("Download server did not honor APK range request")
            first, last, size = map(int, span.groups())
            if (first, last) != (self.position, end) or size <= last:
                raise ValueError("Invalid download byte range")
            if self.size is not None and (size != self.size or response.headers.get("ETag") != self.etag):
                raise ValueError("Download changed during APK inspection")
            self.size, self.etag = size, response.headers.get("ETag")
            data = response.read(count + 1)
        if len(data) != count:
            raise ValueError("APK range length mismatch")
        self.position += count
        return data


def check_vivo(app, timeout):
    source = app["source_url"]
    if not VIVO_SOURCE_RE.fullmatch(source):
        raise ValueError("Invalid vivo application detail URL")
    app_id = parse_qs(urlsplit(source).query)["appId"][0]
    detail = read_detail(VIVO_API + app_id, timeout)
    version = detail.get("version_name")
    if str(detail.get("id")) != app_id or detail.get("package_name") != app["package"]:
        raise ValueError("Store response no longer identifies the expected Android package")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("Store did not return a version")
    original, secure = vivo_download_urls(app_id, timeout)
    if original != secure:
        RangeFile(original, timeout)
    apk = RangeFile(secure, timeout)
    identity = inspect_apk(apk)
    if identity["package"] != app["package"] or identity["versionName"] != version:
        raise ValueError(f"APK identity disagrees with store metadata ({identity['package']}, {identity['versionName']})")
    if str(identity.get("versionCode")) != str(detail.get("version_code")):
        raise ValueError("APK versionCode disagrees with store metadata")
    return {
        "version": version,
        "version_code": str(detail["version_code"]),
        "certificates": identity["certificates"],
        "publisher": detail.get("developer"),
        "store_title": detail.get("title_zh"),
        "apk_transport": urlsplit(original).scheme,
    }


def check_vivo_website(app, timeout):
    if app["source_url"] != VIVO_WEBSITE_API or app["package"] != VIVO_WEBSITE_PACKAGE:
        raise ValueError("Invalid vivo website application source")
    response = read_detail(VIVO_WEBSITE_API, timeout, VIVO_WEBSITE_UA)
    detail = response.get("data")
    if response.get("code") != 0 or not isinstance(detail, dict) or detail.get("affirmVivo") is not False:
        raise ValueError("Expected the official non-vivo Android distribution channel")
    url = detail.get("downLoadUrl")
    if not isinstance(url, str) or not re.fullmatch(VIVO_WEBSITE_CDN, url):
        raise ValueError("Unexpected vivo website APK download URL")
    return inspect_https_download(url, app["package"], timeout)


def inspect_https_download(url, package, timeout):
    identity = inspect_apk(RangeFile(url, timeout))
    if identity["package"] != package or not isinstance(identity.get("versionCode"), int):
        raise ValueError("APK no longer identifies the expected Android package and version code")
    return {"version": identity["versionName"], "version_code": str(identity["versionCode"]),
            "certificates": identity["certificates"], "apk_transport": "https"}


def check_direct_apk(app, timeout):
    if (app["source_url"], app["package"]) == (ARKNIGHTS_DOWNLOAD, ARKNIGHTS_PACKAGE):
        expected = (
            r"https://launcher\.hypergryph\.com/game/latest/GzD1CpaWgmSq1wew/1/1",
            r"https://ak\.hycdn\.cn/GzD1CpaWgmSq1wew/[^?#]+/arknights-hg-[0-9]+\.apk",
        )
        url = ARKNIGHTS_DOWNLOAD
        for target in expected:
            try:
                with request(url, timeout, Range="bytes=0-0") as response:
                    raise ValueError(f"Expected an official Arknights redirect, received HTTP {response.status}")
            except HTTPError as error:
                with error:
                    next_url = error.headers.get("Location", "")
                    if error.code not in {301, 302, 303, 307, 308} or not re.fullmatch(target, next_url):
                        raise ValueError("Unexpected Arknights official download redirect") from error
            url = next_url
        return inspect_https_download(url, ARKNIGHTS_PACKAGE, timeout)
    if (app["source_url"], app["package"]) != (OPPO_COMMUNITY_APK, OPPO_COMMUNITY_PACKAGE):
        raise ValueError("Invalid OPPO Community APK source")
    return inspect_https_download(app["source_url"], app["package"], timeout)


SOURCE_CHECKS = {"vivo": check_vivo, "html": check_vivo_website, "direct_apk": check_direct_apk}
