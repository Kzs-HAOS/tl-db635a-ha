# TL-DB635A 电池猫眼接入 Home Assistant

将 TP-Link TL-DB635A（国行电池版可视门铃）接入 Home Assistant，实现：

> 在仪表盘点一下「刷新」→ 约 6 秒后显示实时画面 → 5 分钟后自动断开、设备重新休眠。

## 它解决了什么问题

这台设备是**电池供电**的，平时处于休眠状态，RTSP 端口（554）是关闭的。普通 ONVIF / RTSP 集成直接连会失败，因为设备根本没醒。

本项目通过逆向物联 App 的云 API，实现了**按需唤醒**：

1. 点击按钮触发云端唤醒链路（`request_p2p` → `getRelayServerKey` → `request_relay`）；
2. 设备被唤醒后短暂开启本地 RTSP；
3. go2rtc 拉取视频并转码为浏览器兼容的 H.264；
4. WebRTC Camera 卡片显示画面；
5. 5 分钟倒计时结束，卡片隐藏、推流停止、设备休眠。

## 功能特性

| 特性 | 说明 |
|---|---|
| 按需唤醒 | 只在需要观看时唤醒，避免电池长期耗电 |
| 自动断流 | 5 分钟 timer 到点自动关闭画面卡片 |
| 浏览器兼容 | H.265 → H.264 软转码，规避浏览器 WebRTC 不支持 H.265 的问题 |
| 纯标准库唤醒脚本 | 不依赖 `requests` 等第三方包，HAOS 开箱即用 |
| 可复现的抓包方法 | 提供 Frida hook 脚本，可从自己的设备抓取凭据 |

## 目录结构

```
tl-db635a-ha/
├── README.md                    本文件
├── setup_wizard.py              交互式配置向导（自动生成全套部署文件）
├── secrets.example.json         凭据模板（复制为 secrets.json 后填写）
├── scripts/
│   └── doorbell_wake_ha.py      唤醒脚本（纯标准库，部署到 /config/scripts/）
├── config/
│   ├── configuration.yaml.example   HA 实体定义
│   ├── automations.yaml.example     两条自动化
│   ├── go2rtc.yaml.example          流配置（H.264 转码）
│   └── dashboard_card.yaml.example  仪表盘卡片
├── frida/
│   ├── frida_ssl_hook.js           抓 HTTPS 明文请求
│   ├── frida_hmac_crypto_hook.js   抓签名密钥与签名原文
│   ├── frida_native_hook.js        抓 RTSP 路径与凭据
│   ├── frida_run.py                Frida 驱动
│   └── adb_client.py               直连 adb server 的轻量客户端
└── docs/
    ├── 01-配置指南.md             从零部署到 Home Assistant
    └── 02-抓包方法.md             如何抓取自己设备的凭据
```

## 快速开始（推荐用向导）

不想手动改配置？运行交互式向导，它会自动问你几个问题并生成全套可部署文件：

```bash
python3 setup_wizard.py
```

向导会依次询问云 API 凭据、猫眼 IP/RTSP 密码、网络参数、观看时长，
然后在 `output/` 目录生成 `secrets.json`、`go2rtc.yaml`、
`configuration_snippet.yaml`、`automations_snippet.yaml`、`dashboard_card.yaml`
以及一份 `README_部署说明.md`。按说明复制到 HAOS 即可，无需手动改 YAML。

**手动部署**则按下面两步：

1. **抓凭据**：按 [`docs/02-抓包方法.md`](docs/02-抓包方法.md) 从物联 App 抓取签名密钥、Account-Token、Device ID 等，填入 `secrets.json`。
2. **部署**：按 [`docs/01-配置指南.md`](docs/01-配置指南.md) 安装 go2rtc、WebRTC Camera，上传脚本与配置。
3. **使用**：进入「门口猫眼」视图，点「刷新门口实时画面」。

## 关于 root 手机：常见疑问与替代路线

**结论：日常运行完全不需要 root 手机。** 手机只在「首次抓取凭据」时用到，而且是一次性的——凭据写入 `secrets.json` 后，唤醒脚本仅用 Python 标准库直接调云 API，不涉及 adb / Frida / 手机。

真正需要 root 的只有抓包那一步：物联 App 用 native socket 发请求（不走系统代理），且带 TLS 证书绑定，常规中间人抓不到明文。下面是几条路线对比：

| 路线 | 免 root | 说明 |
|---|---|---|
| mitmproxy / Charles + 系统 CA | ❌ | 实测不通。App 走 native socket 且证书绑定，握手即失败 |
| root + Frida server（本仓库方法） | ❌ | 已验证可行，见 [`docs/02-抓包方法.md`](docs/02-抓包方法.md) |
| Frida gadget 静态重打包 APK | ✅ | 理论可行的免 root 路线，详见下文，**未在本型号实测** |
| 账号密码直接调云 API | ✅ | 不可行。签名密钥 `SECRET_KEY` 硬编码在 App 内，仍需先逆向 App |
| 让猫眼常开、跳过唤醒 | ✅ | 方向对但未验证，详见下文 |

### 免 root 抓包：Frida gadget 重打包

不往手机里装 frida-server，而是把 gadget 静态注入物联 App 安装包后重签名安装：

1. 从自己的手机用 `adb pull` 取出 App 安装包（无需 root）；
2. 用 `objection patchapk` 或 `fridapk -a app.apk --autoload-script hook.js` 注入 gadget，并把 `frida/` 下的 hook 脚本改成 gadget script 模式随包打入；
3. 卸载原 App、安装重签名版，启动后脚本自动执行并输出凭据。

已知风险：① 重签名改变签名指纹，若 App 有签名/完整性校验会拒绝启动；② 本项目 hook 涉及 native 层 HMAC，gadget 同样支持 native hook，但脚本需按 gadget 的加载方式改写；③ **该路线未在本型号实测，不能保证成功**，且 App 每次升级都要重新打包。

### 另一种思路：让猫眼常在线

TP-Link 部分型号（如 Tapo D225/D235/TD25）在有线供电 + Always-On 模式下 554 常开，可直接拉 RTSP。但那些是不同型号，本项目的 TL-DB635A 属于 `VIDEO.BATTERYDOORBELL` 族，不能直接照搬。

可花几分钟实测：给猫眼持续供电，在官方 App 中查找「常开 / 持续供电 / Always-On」一类开关。若存在且接电后 554 常开，就能移除唤醒脚本与云凭据，go2rtc 直接拉流——这是最干净的方案。若无此开关，设备仍会休眠，只能回到云唤醒路径。

### 建议

凭据已写入 `secrets.json` 时，无需再动手机。免 root 重打包只在「凭据彻底丢失、且没有 root 手机可用」时才有必要；真到那一步，优先试常开模式，不支持再上 gadget 重打包。

## 重要声明

- **仅限自有设备**：本项目用于研究与你本人合法拥有的设备，请遵守所在地区的法律法规与服务条款。
- **凭据保密**：`secrets.json` 含账号令牌与设备密钥，**已加入 `.gitignore`，切勿提交**。
- **凭据可能过期**：物联 App 更新后令牌可能失效，需重新抓包获取；获取途径见上文「关于 root 手机：常见疑问与替代路线」。
- **电池设备**：唤醒与推流耗电，5 分钟自动停止是刻意设计，不建议改为常开。

## 许可证

MIT License，详见 [LICENSE](LICENSE)。
