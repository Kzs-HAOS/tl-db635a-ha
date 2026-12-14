#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Frida 驱动：启动物联 App，attach 并加载指定 hook 脚本，收集输出。

用法:
    python frida_run.py <hook脚本.js> [采集秒数]
    python frida_run.py frida_ssl_hook.js 20

前置:
    pip install frida
    手机上已运行 frida-server，且 adb 已连接（见 docs/02-抓包方法.md）
"""
import sys
import time
import frida
from adb_client import Adb, list_devices

PKG = 'com.tplink.ipc'  # 国行 TP-Link 物联 App 包名


def on_message(message, data):
    if message['type'] == 'send':
        print(message['payload'], flush=True)
    elif message['type'] == 'error':
        print('[ERROR]', message.get('stack', message), flush=True)


def main():
    script_path = sys.argv[1] if len(sys.argv) > 1 else 'frida_ssl_hook.js'
    wait = int(sys.argv[2]) if len(sys.argv) > 2 else 20

    # 自动选择第一个在线设备；也可用环境变量 SERIAL 指定
    import os
    serial = os.environ.get('SERIAL')
    if not serial:
        devs = list_devices()
        if not devs:
            print('[!] 没有 adb 设备，检查 adb connect / 数据线'); return
        serial = devs[0]
    print('[*] using device', serial, flush=True)

    a = Adb()
    try:
        a.shell(serial, 'monkey -p %s -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1' % PKG)
    finally:
        a.close()
    print('[*] App launched, waiting 3s...', flush=True)
    time.sleep(3)

    a2 = Adb()
    try:
        pid_str = a2.shell(serial, 'pidof ' + PKG).strip().split()
    finally:
        a2.close()
    if not pid_str:
        print('[!] App not running', flush=True); return
    pid = int(pid_str[0])
    print('[*] attaching to pid %d' % pid, flush=True)

    device = frida.get_device(serial, timeout=10)
    session = device.attach(pid)

    with open(script_path, 'r', encoding='utf-8') as f:
        source = f.read()
    script = session.create_script(source)
    script.on('message', on_message)
    script.load()
    print('[*] script loaded, collecting for %ds...' % wait, flush=True)
    print('[*] 现在去 App 里点开猫眼预览 / 按门铃触发唤醒', flush=True)
    time.sleep(wait)
    session.detach()
    print('[*] done', flush=True)


if __name__ == '__main__':
    main()
