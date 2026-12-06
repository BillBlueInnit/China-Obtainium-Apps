# China Obtainium Apps

中国大陆常用 Android 应用的 Obtainium 批量配置库。通过一个 `apps.json` 添加多个应用，由 Obtainium 直接向收录的渠道查询各应用的更新。本项目维护配置和验证记录，APK 由对应分发渠道提供。

## 收录范围

### 游戏收录规则

游戏只收录开发商或发行商官网提供的 Android 官服包。加入清单前要记录官网证据页和稳定下载入口，完整下载 APK，核对包名、Android 版本、签名和官服身份。应用宝、vivo、B 服及其他渠道包不作为回退。证据不足或超出客户端可验证范围时，暂不进入导入清单。

<!-- counts:start -->

可导入 **56** 款，均已验证来源。清单共 **57** 款，其中 **1** 款待验证，**0** 款当前无法通过 Obtainium 更新。

| 分类 | 可导入 |
| --- | ---: |
| 游戏与社区 | 1 |
| 社交通讯 | 9 |
| 购物与支付 | 8 |
| 视频 | 7 |
| 音乐 | 3 |
| 地图与出行 | 7 |
| 浏览器与工具 | 9 |
| 新闻与阅读 | 7 |
| 系统与智能设备 | 5 |

<!-- counts:end -->

微信、支付宝、淘宝、抖音等应用的版本以已验证的商店渠道为准。渠道之间可能存在版本、设备架构或签名差异。[查看完整应用状态](docs/APP_STATUS.md)

## 当前来源

首批以 Obtainium 内置的 **vivo 应用商店（中国大陆）**为主，并收录 OPPO 社区的官方 APK 直链和 vivo 官网应用的通用 Android 下载接口。准入检查 APK 内的包名、版本和签名证书，并核对渠道提供的元数据。vivo 应用商店原生下载流程会跳转到 HTTP CDN。所有配置均固定经 HTTPS 读取的签名证书，Obtainium 在安装前检查签名。

OPPO 社区和 vivo 官网应用通过 APK 部分内容哈希检查更新，Obtainium 可能显示哈希而非厂商版本号。vivo 官网应用使用非 vivo 手机渠道。vivo 手机预装变体的签名不同，已有预装版请继续使用原渠道。

Obtainium 也支持 GitHub Releases、应用宝、华为 AppGallery、官方网页和直链等来源。当前导入文件使用上面列明的渠道。APKMirror 在 Obtainium 中只提供更新跟踪。[Obtainium 官方来源文档](https://wiki.obtainium.imranr.dev/zh/sources/)

## 批量导入

<!-- publication:start -->

复制下方 Raw JSON 地址即可获取批量配置文件。

```text
https://raw.githubusercontent.com/BillBlueInnit/China-Obtainium-Apps/main/apps.json
```

[打开 Raw JSON](https://raw.githubusercontent.com/BillBlueInnit/China-Obtainium-Apps/main/apps.json) · [查看 GitHub 仓库](https://github.com/BillBlueInnit/China-Obtainium-Apps)

<!-- publication:end -->

1. 将 `apps.json` 保存到 Android 设备。
2. 打开 Obtainium，进入 **设置 → 导入/导出 → Obtainium 导入**，选择 `apps.json`。
3. 确认导入，返回应用页检查更新。已有同包名配置时，Obtainium 会提示覆盖。

Obtainium v1.7.5 的「从 URL 列表导入」接收逐行填写的应用来源网址。使用 Raw JSON 时，请先保存文件，再走上述入口。导入后 Obtainium 会分别检查每个应用来源。要获得后来新增的条目，可以下载新版 `apps.json` 并重新导入。[官方导入界面说明](https://wiki.obtainium.imranr.dev/ui_overview/#importexport-page)

## 贡献和维护

- 提交新应用时，在对应分类清单附上具体官方分发页和验证证据，再重新生成导入文件。[贡献指南](docs/CONTRIBUTING.md)
- 来源失效时，可在仓库 Issues 报告应用名、包名、出错日期、Obtainium 版本、设备架构及错误信息。请清理日志中的个人信息。[报告来源失效](https://github.com/BillBlueInnit/China-Obtainium-Apps/issues/new)
- GitHub Actions 会检查每次推送和 PR，并于每周一 09:17（北京时间）巡检来源。每次巡检都生成 Markdown 和 JSON 报告。短期超时和限流会重试，重试后仍异常会发出警告。来源内容异常会让巡检失败，目录保留既有配置和历史状态。[查看巡检运行](https://github.com/BillBlueInnit/China-Obtainium-Apps/actions/workflows/validate.yml)
- 本项目的维护由分类清单、可重复的构建与巡检脚本驱动。来源更换、签名轮换和应用下线由维护者根据证据审核。[验证和维护记录](docs/APP_STATUS.md)

本项目使用 [MIT 许可证](LICENSE)。应用、商标和 APK 的权利归各自权利人所有。
