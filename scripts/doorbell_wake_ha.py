#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TL-DB635A 唤醒脚本（仅标准库，供 Home Assistant 调用）

原理：电池猫眼平时休眠、本地 554 端口关闭。本脚本通过 TP-Link 云端 API
唤醒设备并让它开启本地 RTSP，随后 go2rtc 即可拉流。

唤醒链路（三步，缺一不可，已实测验证）：
  1. request_p2p         -> 设备联网
  2. getRelayServerKey   -> 拿到 relay cookie / 服务器地址
  3. request_relay       -> 设备启动本地 RTSP（local_req_url=/stream）

凭据从同目录的 secrets.json 读取（见 secrets.example.json）。
部署到 HAOS: /config/scripts/doorbell_wake_ha.py + /config/scripts/secrets.json
shell_command: python3 /config/scripts/doorbell_wake_ha.py
凭据抓取方法见 docs/02-抓包方法.md。
"""
import os
import time
import random
import hashlib
import hmac
import base64
import json
import ssl
import urllib.request
import urllib.error

HOST = 'n-wap-ipc.tplinkcloud.com.cn'
RM_HOST = 'n-rmws-ipc.tplinkcloud.com.cn'
BASE = 'https://' + HOST

QUERY = ('appType=SurveillanceSystem_Android&ospf=15.0.0&appVer=5.16.5.2030'
         '&netType=wifi&locale=zh_cn&model=MI%206')

CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE


def load_secrets():
    """从脚本同目录的 secrets.json 读取凭据。"""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'secrets.json')
    with open(path, 'r', encoding='utf-8') as f:
        cfg = json.load(f)
    required = ['SECRET_KEY', 'ACCOUNT_TOKEN', 'TERM_ID', 'ACCESS_KEY', 'DEVICE_ID']
    missing = [k for k in required if not cfg.get(k) or str(cfg[k]).startswith('<')]
    if missing:
        raise RuntimeError('secrets.json 未填写: ' + ', '.join(missing))
    return cfg


def http_post(url, body, headers, timeout=20):
    data = body.encode('utf-8') if isinstance(body, str) else body
    req = urllib.request.Request(url, data=data, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
            return r.status, r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode('utf-8', 'replace')


def make_signed_post(cfg):
    secret_key = cfg['SECRET_KEY']
    account_token = cfg['ACCOUNT_TOKEN']
    term_id = cfg['TERM_ID']
    access_key = cfg['ACCESS_KEY']
    device_id = cfg['DEVICE_ID']
    extra = 'Account-Token=%s,Term-Id=%s' % (account_token, term_id)

    def signed_post(path, body):
        """带 X-Authorization 签名的云 API 请求。
        签名 = HMAC-SHA1(secret_key, path?query \n extra \n base64(md5(body)) \n ts \n nonce)
        注意：签名里的 path 不带前导斜杠（App 行为）。
        """
        body_md5_b64 = base64.b64encode(hashlib.md5(body.encode('utf-8')).digest()).decode('ascii')
        ts = str(int(time.time()))
        nonce = str(random.randint(100000000, 9999999999))
        sign_data = '\n'.join([path.lstrip('/') + '?' + QUERY, extra, body_md5_b64, ts, nonce])
        sig = hmac.new(secret_key.encode(), sign_data.encode('utf-8'), hashlib.sha1).hexdigest()
        headers = {
            'Host': HOST,
            'Content-Type': 'application/json; charset=UTF-8',
            'User-Agent': 'TP-LINK_APP',
            'X-ExtraInfo': extra,
            'X-Authorization': 'Timestamp=%s,Nonce=%s,AccessKey=%s,Signature=%s'
                               % (ts, nonce, access_key, sig),
        }
        status, text = http_post(BASE + path + '?' + QUERY, body, headers)
        try:
            return status, json.loads(text)
        except Exception:
            return status, text

    return signed_post, extra, account_token, term_id, device_id


def request_p2p(signed_post, cfg):
    device_id = cfg['DEVICE_ID']
    body = (
        '{"deviceId":"%s","requestData":{"method":"do","p2p":{"request_p2p":'
        '{"version":"2.0","app_imp_version":4,"stun_url":"%s",'
        '"pub_ip":"%s","pub_port":%d,"pri_ip":"%s",'
        '"pri_port":%d,"nat_type":6}}}}'
    ) % (device_id, cfg.get('STUN_URL', ''), cfg.get('PUB_IP', ''),
         int(cfg.get('PUB_PORT', 2101)), cfg.get('PRI_IP', ''),
         int(cfg.get('PRI_PORT', 42878)))
    return signed_post('/biz/v1/passthrough', body)


def get_relay_server_key(cfg):
    account_token = cfg['ACCOUNT_TOKEN']
    term_id = cfg['TERM_ID']
    device_id = cfg['DEVICE_ID']
    query = ('token=%s&appType=SurveillanceSystem_Android&termID=%s&ospf=15.0.0'
             '&appVer=5.16.5.2030&netType=wifi&locale=zh_cn&model=MI%%206'
             % (account_token, term_id))
    body = ('{"type":"video","resolution":"VGA","deviceId":"%s",'
            '"deviceType":"VIDEO.BATTERYDOORBELLRE","hwType":"TL-DB635A","channelId":0,'
            '"clientUUID":"%s","clientType":"Android","isPrePostStream":false,"isVipPreview":false}'
            % (device_id, term_id))
    headers = {
        'Host': RM_HOST,
        'Content-Type': 'application/json; charset=UTF-8',
        'User-Agent': 'TP-LINK_APP',
    }
    url = 'https://' + RM_HOST + '/biz/relayMaster/v1/getRelayServerKey?' + query
    status, text = http_post(url, body, headers)
    try:
        return status, json.loads(text)
    except Exception:
        return status, text


def request_relay(signed_post, cfg, cookie, relay_server, relay_ip, relays_port):
    device_id = cfg['DEVICE_ID']
    account_token = cfg['ACCOUNT_TOKEN']
    relay_req_url = ('%%2frelayservice%%3fdeviceid%%3d%s%%26type%%3dvideo%%26resolution%%3dVGA'
                     % device_id)
    body = (
        '{"deviceId":"%s","requestData":{"method":"do","relay":{"request_relay":{'
        '"version":"2.0","token":"%s","stream_type":0,"protocol":1,'
        '"relay_req_url":"%s","local_req_url":"%%2fstream",'
        '"relay_server":"%s","relays_port":%d,"relay_ip":"%s","cookie":"%s"}}}}'
        % (device_id, account_token, relay_req_url, relay_server, relays_port, relay_ip,
           cookie.replace('=', '%3d'))
    )
    return signed_post('/biz/v1/passthrough', body)


def wake():
    """完整唤醒，返回 (success, message)。

    -20002 表示「会话已存在 / 设备已在线推流」，连续点击时会出现，视为成功。
    """
    try:
        cfg = load_secrets()
        signed_post, _extra, _at, _tid, _did = make_signed_post(cfg)

        s1, r1 = request_p2p(signed_post, cfg)
        s2, r2 = get_relay_server_key(cfg)
        if not isinstance(r2, dict) or r2.get('error_code') not in (0, -20002):
            return False, 'relay key failed: %s' % str(r2)[:200]
        result = r2.get('result') or {}
        cookie = result.get('cookie')
        relay_server = result.get('relayServer')
        relay_ip = result.get('relayIp')
        relays_port = result.get('relaysPort')
        if not all([cookie, relay_server, relay_ip, relays_port]):
            return True, 'already_streaming p2p=%s relay_key=%s' % (
                r1.get('error_code') if isinstance(r1, dict) else '?',
                r2.get('error_code'))
        s3, r3 = request_relay(signed_post, cfg, cookie, relay_server, relay_ip, relays_port)
        code3 = r3.get('error_code') if isinstance(r3, dict) else '?'
        ok = (s3 == 200 and code3 in (0, -20002))
        return ok, ('p2p=%s relay_key=%s relay=%s' % (
            r1.get('error_code') if isinstance(r1, dict) else '?',
            r2.get('error_code'), code3))
    except Exception as e:
        return False, 'exception: %s' % e


if __name__ == '__main__':
    ok, msg = wake()
    # 始终以 0 退出：HA shell_command 非 0 会抛异常并中断后续自动化步骤。
    print('WAKE_OK' if ok else 'WAKE_FAIL', msg)
    raise SystemExit(0)
