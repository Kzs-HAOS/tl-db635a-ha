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

## 重要声明

- **仅限自有设备**：本项目用于研究与你本人合法拥有的设备，请遵守所在地区的法律法规与服务条款。
- **凭据保密**：`secrets.json` 含账号令牌与设备密钥，**已加入 `.gitignore`，切勿提交**。
- **凭据可能过期**：物联 App 更新后令牌可能失效，需重新抓包获取。
- **电池设备**：唤醒与推流耗电，5 分钟自动停止是刻意设计，不建议改为常开。

## 许可证

MIT License，详见 [LICENSE](LICENSE)。
