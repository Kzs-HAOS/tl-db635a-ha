#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TL-DB635A 接入 Home Assistant —— 交互式配置向导

运行:
    python3 setup_wizard.py

它会一步步问你几个问题（每个都有说明和示例），然后自动生成一套
可以直接上传到 HAOS 的配置文件，放到 ./output/ 目录里。

你只需要把 output/ 里的文件按提示复制到 HAOS 对应位置即可，
不用手动改任何 YAML 或 JSON。

纯标准库，无需 pip install 任何东西。
"""
import os
import sys
import json
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, 'output')


# ---------------------------------------------------------------- 终端工具
def _c(code, text):
    """有颜色就上色，没有就原样输出。"""
    if sys.stdout.isatty() and os.name != 'nt':
        return '\033[%sm%s\033[0m' % (code, text)
    return text


def info(msg):
    print(_c('36', '[i] ') + msg)


def ok(msg):
    print(_c('32', '[✓] ') + msg)


def warn(msg):
    print(_c('33', '[!] ') + msg)


def err(msg):
    print(_c('31', '[✗] ') + msg)


def title(msg):
    print()
    print(_c('1', '=' * 64))
    print(_c('1', '  ' + msg))
    print(_c('1', '=' * 64))
    print()


def ask(prompt, default='', required=True, secret=False):
    """询问一个值。required=True 时不能为空。"""
    suffix = ' [回车用默认值: %s]' % (default if not secret else '*' * len(default)) if default else ''
    while True:
        try:
            raw = input(_c('1', '? ') + prompt + suffix + ': ').strip()
        except EOFError:
            print()
            err('输入已结束，向导中止。')
            sys.exit(1)
        value = raw if raw else default
        if required and not value:
            warn('这里不能为空，请重新输入。')
            continue
        return value


def ask_yes_no(prompt, default_yes=True):
    hint = 'Y/n' if default_yes else 'y/N'
    raw = input(_c('1', '? ') + prompt + ' [%s]: ' % hint).strip().lower()
    if not raw:
        return default_yes
    return raw in ('y', 'yes', '是', '1')


def ask_int(prompt, default):
    raw = ask(prompt, default=str(default))
    try:
        return int(raw)
    except ValueError:
        warn('不是有效数字，用默认值 %s。' % default)
        return default


# ---------------------------------------------------------------- 问卷
def collect():
    title('TL-DB635A 接入 HAOS — 配置向导')
    print('本向导会问你几组信息，然后自动生成可直接部署的文件。')
    print('凭据从物联 App 抓取（方法见 docs/02-抓包方法.md）。')
    print('所有输入只写在本地 output/ 目录，不会上传。')
    print()

    cfg = {}

    # --- 第一组：云 API 凭据
    title('第 1 组：云 API 凭据（从 App 抓取）')
    info('如果你还没抓，请先按 docs/02-抓包方法.md 操作。')
    print()
    cfg['SECRET_KEY'] = ask('App 内置签名密钥 SECRET_KEY（32位）')
    cfg['ACCOUNT_TOKEN'] = ask('Account-Token')
    cfg['TERM_ID'] = ask('Term-Id / clientUUID')
    cfg['ACCESS_KEY'] = ask('AccessKey')
    cfg['DEVICE_ID'] = ask('设备 ID DEVICE_ID（40位十六进制）')

    # --- 第二组：猫眼网络与 RTSP
    title('第 2 组：猫眼网络与 RTSP 凭据')
    cfg['CAMERA_IP'] = ask('猫眼局域网 IP', default='192.168.1.100')
    cfg['RTSP_USER'] = ask('RTSP 用户名', default='admin')
    cfg['RTSP_PASSWORD'] = ask('RTSP 密码')

    # --- 第三组：网络参数（可选）
    title('第 3 组：App 上报的网络参数（可选）')
    info('这组来自抓包时 request_p2p 的 body。一般照抄抓到的值即可，')
    info('唤醒不依赖它们精确匹配；留空就用默认占位值。')
    cfg['STUN_URL'] = ask('stun_url（IP 或域名）', default='', required=False)
    cfg['PUB_IP'] = ask('pub_ip（抓包时的公网 IP）', default='', required=False)
    cfg['PUB_PORT'] = ask_int('pub_port', 2101)
    cfg['PRI_IP'] = ask('pri_ip（抓包时的本机内网 IP）', default='', required=False)
    cfg['PRI_PORT'] = ask_int('pri_port', 42878)

    # --- 第四组：部署选项
    title('第 4 组：部署选项')
    cfg['LIVE_MINUTES'] = ask_int('实时画面持续几分钟', 5)
    cfg['HA_IP'] = ask('HA 的 IP（用于生成访问链接提示）', default='homeassistant.local')
    return cfg


# ---------------------------------------------------------------- 生成文件
def fmt_minutes(m):
    return '%02d:%02d:00' % (m // 60, m % 60)


def gen_secrets(cfg):
    return {
        'SECRET_KEY': cfg['SECRET_KEY'],
        'ACCOUNT_TOKEN': cfg['ACCOUNT_TOKEN'],
        'TERM_ID': cfg['TERM_ID'],
        'ACCESS_KEY': cfg['ACCESS_KEY'],
        'DEVICE_ID': cfg['DEVICE_ID'],
        'RTSP_USER': cfg['RTSP_USER'],
        'RTSP_PASSWORD': cfg['RTSP_PASSWORD'],
        'CAMERA_IP': cfg['CAMERA_IP'],
        'STUN_URL': cfg['STUN_URL'],
        'PUB_IP': cfg['PUB_IP'],
        'PUB_PORT': cfg['PUB_PORT'],
        'PRI_IP': cfg['PRI_IP'],
        'PRI_PORT': cfg['PRI_PORT'],
    }


def gen_go2rtc(cfg):
    u, p, ip = cfg['RTSP_USER'], cfg['RTSP_PASSWORD'], cfg['CAMERA_IP']
    return """# 由 setup_wizard.py 生成 —— 放到 HAOS 的 /config/go2rtc.yaml
# 改完必须重启 go2rtc 加载项
streams:
  doorbell: ffmpeg:rtsp://{u}:{p}@{ip}:554/stream1#video=h264#audio=pcmu
""".format(u=u, p=p, ip=ip)


def gen_configuration(cfg):
    return """# 由 setup_wizard.py 生成 —— 合并进 /config/configuration.yaml
# 若已有同名顶层键，把下面的实体复制进对应键，不要重复顶层键名
input_button:
  doorbell_refresh:
    name: 刷新门口画面
    icon: mdi:refresh

input_boolean:
  doorbell_live:
    name: 猫眼实时画面
    icon: mdi:eye

timer:
  doorbell_live:
    name: 猫眼画面倒计时
    duration: "{dur}"

shell_command:
  doorbell_wake: "python3 /config/scripts/doorbell_wake_ha.py"

webrtc:

automation: !include automations.yaml
""".format(dur=fmt_minutes(cfg['LIVE_MINUTES']))


def gen_automations(cfg):
    return """# 由 setup_wizard.py 生成 —— 追加到 /config/automations.yaml
- id: doorbell_live_start
  alias: 门口猫眼 - 刷新并开启实时画面
  mode: restart
  trigger:
    - platform: state
      entity_id: input_button.doorbell_refresh
  action:
    - service: input_boolean.turn_off
      target: {{entity_id: input_boolean.doorbell_live}}
    - service: timer.cancel
      target: {{entity_id: timer.doorbell_live}}
    - service: shell_command.doorbell_wake
    - delay: "00:00:02"
    - service: input_boolean.turn_on
      target: {{entity_id: input_boolean.doorbell_live}}
    - service: timer.start
      target: {{entity_id: timer.doorbell_live}}
      data: {{duration: "{dur}"}}

- id: doorbell_live_stop
  alias: 门口猫眼 - 倒计时结束关闭实时画面
  mode: single
  trigger:
    - platform: event
      event_type: timer.finished
      event_data: {{entity_id: timer.doorbell_live}}
  action:
    - service: input_boolean.turn_off
      target: {{entity_id: input_boolean.doorbell_live}}
""".format(dur=fmt_minutes(cfg['LIVE_MINUTES']))


def gen_dashboard(cfg):
    return """# 由 setup_wizard.py 生成 —— 粘贴到仪表盘（YAML 模式）
type: vertical-stack
cards:
  - type: button
    name: 刷新门口实时画面
    icon: mdi:refresh
    icon_height: 36px
    show_state: false
    tap_action:
      action: call-service
      service: input_button.press
      target: {entity_id: input_button.doorbell_refresh}

  - type: conditional
    conditions:
      - entity: input_boolean.doorbell_live
        state: "on"
    card:
      type: custom:webrtc-camera
      url: doorbell
      server: http://localhost:1984
      ui: true
      muted: true
      media: video,audio
      style: |
        ha-card { aspect-ratio: 16 / 9; }
"""


def gen_readme_output(cfg):
    return """# 你的部署包（由 setup_wizard.py 生成）

把这些文件按下面对应关系复制到 HAOS，**不要改文件名以外的内容**：

| 本目录文件 | 复制到 HAOS 位置 | 说明 |
|---|---|---|
| `doorbell_wake_ha.py` | `/config/scripts/doorbell_wake_ha.py` | 唤醒脚本 |
| `secrets.json` | `/config/scripts/secrets.json` | 你的凭据（敏感！） |
| `go2rtc.yaml` | `/config/go2rtc.yaml` | 流配置，改完重启 go2rtc |
| `configuration_snippet.yaml` | 内容合并进 `/config/configuration.yaml` | 实体定义 |
| `automations_snippet.yaml` | 内容追加到 `/config/automations.yaml` | 自动化 |
| `dashboard_card.yaml` | 粘贴到仪表盘 YAML 模式卡片 | 显示画面 |

## 部署顺序

1. 先确认已装：**Terminal & SSH**、**go2rtc**、**HACS + WebRTC Camera** 加载项/组件。
2. SSH 进 HAOS，`mkdir -p /config/scripts`，把 `doorbell_wake_ha.py` 和 `secrets.json` 放进去：
   ```
   chmod 755 /config/scripts/doorbell_wake_ha.py
   python3 /config/scripts/doorbell_wake_ha.py     # 应输出 WAKE_OK ...
   ```
3. 把 `go2rtc.yaml` 放到 `/config/go2rtc.yaml`，**重启 go2rtc 加载项**。
4. 把 `configuration_snippet.yaml` 的内容合并进 `/config/configuration.yaml`
   （注意顶层键不要重复），把 `automations_snippet.yaml` 追加到 `/config/automations.yaml`。
5. HA 里：设置 → 设备与服务 → 添加集成 → WebRTC，URL 填 `http://localhost:1984`。
6. 开发者工具 → 检查配置 → 重启 HA。
7. 把 `dashboard_card.yaml` 贴进仪表盘，浏览器 **Ctrl+F5** 强刷。

## 使用

进入仪表盘，点「刷新门口实时画面」→ 约 6 秒后出画面 → {m} 分钟后自动关闭。

## 安全提醒

`secrets.json` 含你的账号凭据，**绝不要提交到 Git 或发给别人**。
本次向导仅在本机生成，未联网上传。
""".format(m=cfg['LIVE_MINUTES'])


def write_outputs(cfg):
    if os.path.exists(OUT):
        warn('output/ 目录已存在，将覆盖其中的同名文件。')
    os.makedirs(OUT, exist_ok=True)

    files = {
        'secrets.json': json.dumps(gen_secrets(cfg), ensure_ascii=False, indent=2) + '\n',
        'go2rtc.yaml': gen_go2rtc(cfg),
        'configuration_snippet.yaml': gen_configuration(cfg),
        'automations_snippet.yaml': gen_automations(cfg),
        'dashboard_card.yaml': gen_dashboard(cfg),
        'README_部署说明.md': gen_readme_output(cfg),
    }

    # 复制唤醒脚本本体
    src_script = os.path.join(ROOT, 'scripts', 'doorbell_wake_ha.py')
    if os.path.exists(src_script):
        shutil.copy2(src_script, os.path.join(OUT, 'doorbell_wake_ha.py'))
        files['doorbell_wake_ha.py'] = None  # 已复制

    for name, content in files.items():
        if content is None:
            continue
        with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
            f.write(content)

    # secrets.json 权限收紧（POSIX）
    sec = os.path.join(OUT, 'secrets.json')
    try:
        os.chmod(sec, 0o600)
    except Exception:
        pass

    # output 目录加 .gitignore，防止误提交凭据
    with open(os.path.join(OUT, '.gitignore'), 'w', encoding='utf-8') as f:
        f.write('secrets.json\n')

    return list(files.keys())


def main():
    cfg = collect()
    title('生成部署文件')
    names = write_outputs(cfg)
    for n in names:
        ok('已生成 output/%s' % n)
    print()
    ok('全部完成。部署包在：%s' % OUT)
    info('下一步：按 output/README_部署说明.md 的顺序复制到 HAOS。')
    info('凭据只在本机 output/secrets.json，已设权限并加入 .gitignore。')


if __name__ == '__main__':
    main()
