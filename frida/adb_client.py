#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""轻量 ADB 客户端：直接与本机 adb server (5037) 通信，无需 adb.exe 在 PATH。"""

import socket

HOST = "127.0.0.1"
PORT = 5037


class Adb:
    def __init__(self, timeout=10):
        self.sock = socket.create_connection((HOST, PORT), timeout)
        self.sock.settimeout(timeout)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("adb server closed connection")
            buf += chunk
        return buf

    def command(self, cmd, raw=False):
        self.sock.sendall(("%04x" % len(cmd)).encode("ascii") + cmd.encode("utf-8"))
        status = self._read_exact(4)
        if status == b"FAIL":
            length = int(self._read_exact(4), 16)
            raise RuntimeError(self._read_exact(length).decode("utf-8", "replace"))
        if status != b"OKAY":
            raise RuntimeError("unexpected status %r" % status)
        if raw:
            return None
        length = int(self._read_exact(4), 16)
        return self._read_exact(length)

    def devices(self):
        out = self.command("host:devices-l").decode("utf-8", "replace")
        devices = []
        for line in out.strip().splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                props = dict(p.split(":", 1) for p in parts[2:] if ":" in p)
                devices.append({"serial": parts[0], "props": props})
        return devices

    def connect_device(self, serial):
        self.command("host:transport:%s" % serial, raw=True)

    def shell(self, serial, cmd):
        a = Adb()
        try:
            a.connect_device(serial)
            payload = ("shell:%s" % cmd).encode("utf-8")
            a.sock.sendall(("%04x" % len(payload)).encode("ascii") + payload)
            status = a._read_exact(4)
            if status != b"OKAY":
                raise RuntimeError("shell failed: %r" % status)
            buf = b""
            while True:
                try:
                    chunk = a.sock.recv(65536)
                except socket.timeout:
                    break
                if not chunk:
                    break
                buf += chunk
            return buf.decode("utf-8", "replace")
        finally:
            a.close()


def list_devices():
    """返回在线设备 serial 字符串列表。"""
    a = Adb()
    try:
        return [d["serial"] for d in a.devices()]
    finally:
        a.close()


def main():
    a = Adb()
    try:
        devs = a.devices()
        print("Devices:")
        for d in devs:
            print("  %-20s %s" % (d["serial"], d["props"]))
    finally:
        a.close()


if __name__ == "__main__":
    main()
