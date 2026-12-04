# 贡献指南

## 提交或修正应用

1. 在 `apps/` 下选对应分类，先按 Android 包名搜索已有记录。沿用已验证可用的来源，并在提交中解释更换原因。
2. 优先核对厂商下载页、官方 Releases 或应用在正式分发渠道的详情。若当前检查器只支持其他来源，可提交证据和待验证条目，或同时补上对应的检查逻辑。
3. 对照官网或正式商店的应用身份及发布者，核对 APK 中的包名、版本名、版本号及签名证书 SHA-256。建议用 Android SDK 的 `aapt2 dump badging` 和 `apksigner verify --print-certs` 进行独立验证。渠道签名可能不同，提交签名轮换时请记录证据。
4. 在 Obtainium 中试导入和刷新。提交记录时保留旧状态历史，避免在 PR 中附上整包 APK、凭据或带会话的下载地址。

## 清单字段

| 字段 | 含义 |
| --- | --- |
| `name`、`package`、`category` | 应用名、大小写敏感的 Android 包名和分类。包名尚未确认时填 `null`。|
| `official_url` | 厂商页面或官方渠道的具体应用页。未知时填 `null`。|
| `source_type`、`source_url` | Obtainium 来源类型和精确的支持地址。`vivo` 使用数字 `appId` 的商店详情页，`html` 使用已复核的厂商接口，`direct_apk` 使用已复核的官方固定 APK 链接。缺少可测试来源时填 `null`。|
| `checked_on` | 上次人工复核日期，格式 `YYYY-MM-DD`（北京时间）。|
| `status` | `verified` 表示来源、包名、版本与签名证书已核实。`pending` 表示证据不足。`unavailable` 表示经过复核，目前没有可用的 Obtainium 更新路径。|
| `verification` | 最近一次成功验证的日期、版本、版本号、发布者及当前已验证的签名证书。尚未成功验证时填 `null`。|
| `notes` | 问题、已知渠道差异或复核结论。|

已验证的条目会进入 `apps.json`。如果聚合报告显示网络异常、临时停机或返回版本偏旧，请复核来源后再决定是否改变状态。确认长期不可用后，保留应用、旧来源及最后一次成功验证的证据，再更新状态和说明。[应用状态](APP_STATUS.md)

## 本地检查

需要 Python 3.11 或以上，仅使用标准库。请在仓库根目录运行以下命令。

```sh
python scripts/merge.py
python scripts/validate.py
python -m unittest discover -s tests -v
python scripts/check_sources.py --strict
```

在线巡检会在 `reports/` 产生带 UTC 时间的独立目录，写入 `sources.json` 和 `sources.md`。扫描读取少量 APK 文件区段，核对 Android 二进制清单和 v2/v3 签名区中的证书。发布前的全包验签仍可使用 `apksigner` 执行。`--strict` 在探测到异常时返回状态码 2，报告仍然保留。

## 导入兼容性

Obtainium v1.7.5 的 `ExportSchema` 接收 `schemaVersion: 2` 和 `apps`。本项目生成 `id`、`url`、`author`、`name`、`categories` 和两个以 JSON 字符串保存的字段 `additionalSettings`、`apkUrls`。导入后从源端刷新版本与下载链接。保留已验证的签名，来源地址固定为具体商店条目。可在 Android 的文件导入界面验证完整导入。官方深链 `obtainium://apps/` 另外支持内嵌的 JSON 数组。[导入解析源码](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/providers/apps_provider_import_export.dart) · [应用数据模型](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/models/app.dart) · [vivo 来源实现](https://github.com/ImranR98/Obtainium/blob/v1.7.5/lib/app_sources/vivoappstore.dart) · [深链文档](https://wiki.obtainium.imranr.dev/deep_links/)

## 巡检历史

Actions 的 **Obtainium catalog** 工作流会对推送和 PR 做结构检查。推送、每周定时及手动运行会另外检查线上来源。`Source status` 作业仅有 `contents: read`，每次运行把报告附到摘要，并上传独立命名的 artifact，默认保留 90 天（受仓库上限限制）。网络异常会重试，连续失败时发出警告。来源内容异常会使作业失败，报告仍会上传。需要长期追踪的异常和恢复记录通过普通 PR 写回清单，Git 保留复核历史。
