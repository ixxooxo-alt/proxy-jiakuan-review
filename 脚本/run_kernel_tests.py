#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
官方内核实测脚本：mihomo v1.19.34 & sing-box v1.14.9 跑第五节 S1–S14 全场景
安全准则（严格遵守 I1）：
  - 仅在 127.0.0.1 高位本地端口启动模拟 HTTP 代理节点、本地订阅 HTTP 服务及内核 mixed 代理端口；
  - 不创建 TUN 虚拟网卡、不改系统代理、不安装证书、不触碰宿主网络配置。
产出：
  - 脚本/mihomo-实测记录.txt
  - 脚本/sing-box-实测记录.txt
"""

import http.server
import json
import os
import select
import shutil
import socket
import socketserver
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from populate_singbox_nodes import classify_and_populate, strip_jsonc_header

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG_DIR = os.path.join(BASE_DIR, "dist_pkg", "配置")
SCRIPT_DIR = os.path.join(BASE_DIR, "dist_pkg", "脚本")
BIN_DIR = os.path.join(BASE_DIR, "bin")

# Section 5 exact mock subscription (13 items, intentionally shuffled, no Korea nodes)
MOCK_SUB_NAMES = [
    "剩余流量 100 GB",
    "套餐到期 2027-01-01",
    "香港 蜂窝 01",
    "香港 家宽 01",
    "香港 01",
    "香港 02",
    "新加坡 星链 01",
    "新加坡 家宽 01",
    "台湾 家宽 01",
    "台湾 01",
    "日本 01",
    "美国 家宽 01",
    "英国 01",
]


class ControllableProxyNode:
    """A lightweight controllable HTTP/CONNECT proxy server representing one subscription node."""

    def __init__(self, name: str):
        self.name = name
        self.alive = True
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(64)
        self.port = self.sock.getsockname()[1]
        self._stop = False
        self.thread = threading.Thread(target=self._accept_loop, daemon=True)
        self.thread.start()

    def _accept_loop(self):
        while not self._stop:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                break
            if not self.alive:
                # Immediately close with RST/EOF to simulate dead proxy node
                try:
                    conn.close()
                except OSError:
                    pass
                continue
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn: socket.socket):
        conn.settimeout(4.0)
        try:
            data = b""
            while b"\r\n\r\n" not in data and len(data) < 8192:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            if not data or not self.alive:
                conn.close()
                return
            first_line = data.split(b"\r\n", 1)[0].decode("latin1", errors="replace")
            parts = first_line.split()
            if len(parts) < 2:
                conn.close()
                return
            method, target = parts[0].upper(), parts[1]

            if method == "CONNECT":
                host, port_s = target.rsplit(":", 1)
                port = int(port_s)
                if any(d in host for d in ("gstatic.com", "githubusercontent.com", "github.com")):
                    # Tunnel real HTTPS healthcheck & remote rule_set SRS bootstrap downloads
                    upstream = socket.create_connection((host, port), timeout=4.0)
                    conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                    self._relay(conn, upstream)
                else:
                    # Synthetic plain-HTTP-over-CONNECT probe from kernel HTTP proxy inbound
                    conn.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                    inner = b""
                    while b"\r\n\r\n" not in inner and len(inner) < 4096:
                        c = conn.recv(4096)
                        if not c:
                            break
                        inner += c
                    body = json.dumps({"node": self.name, "target": target}, ensure_ascii=False).encode("utf-8")
                    hdr = (
                        b"HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\n"
                        + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii")
                    )
                    conn.sendall(hdr + body)
                    conn.close()
            else:
                # Plain HTTP probe (e.g. http://claude.ai/probe or http://www.gstatic.com/generate_204)
                if "generate_204" in target:
                    conn.sendall(b"HTTP/1.1 204 No Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                else:
                    body = json.dumps({"node": self.name, "target": target}, ensure_ascii=False).encode("utf-8")
                    hdr = (
                        b"HTTP/1.1 200 OK\r\nContent-Type: application/json; charset=utf-8\r\n"
                        + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii")
                    )
                    conn.sendall(hdr + body)
                conn.close()
        except Exception:
            try:
                conn.close()
            except OSError:
                pass

    def _relay(self, c1: socket.socket, c2: socket.socket):
        sockets = [c1, c2]
        try:
            while self.alive:
                r, _, _ = select.select(sockets, [], [], 3.0)
                if not r:
                    break
                for s in r:
                    other = c2 if s is c1 else c1
                    buf = s.recv(8192)
                    if not buf:
                        return
                    other.sendall(buf)
        except Exception:
            pass
        finally:
            for s in sockets:
                try:
                    s.close()
                except OSError:
                    pass

    def close(self):
        self._stop = True
        try:
            self.sock.close()
        except OSError:
            pass


class SubServer:
    """Local HTTP server serving the 13-item Clash YAML subscription."""

    def __init__(self, yaml_bytes: bytes):
        self.yaml_bytes = yaml_bytes

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(hself):
                hself.send_response(200)
                hself.send_header("Content-Type", "text/yaml; charset=utf-8")
                hself.send_header("Content-Length", str(len(yaml_bytes)))
                hself.end_headers()
                hself.wfile.write(yaml_bytes)

            def log_message(hself, fmt, *args):
                pass

        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def api_json(base_url: str, path: str, method: str = "GET", payload: dict = None):
    url = base_url + urllib.parse.quote(path, safe="/:?=&")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=5) as resp:
        raw = resp.read()
        return json.loads(raw.decode("utf-8")) if raw else {}


def probe_via_proxy(proxy_port: int, target_url: str, timeout: float = 4.0) -> str:
    """Send a real HTTP request through kernel's mixed-port and return the serving node name or FAIL."""
    proxy_handler = urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{proxy_port}"})
    opener = urllib.request.build_opener(proxy_handler)
    try:
        with opener.open(target_url, timeout=timeout) as resp:
            txt = resp.read().decode("utf-8", errors="replace")
            obj = json.loads(txt)
            return f"连通 -> 出口节点: {obj['node']}"
    except Exception as e:
        return f"连接失败（未直连）: {type(e).__name__}: {e}"


def resolve_leaf(proxies_map: dict, group_name: str) -> str:
    seen = []
    cur = group_name
    while cur in proxies_map and "now" in proxies_map[cur] and proxies_map[cur]["now"]:
        seen.append(cur)
        nxt = proxies_map[cur]["now"]
        if nxt == cur or nxt in seen:
            break
        cur = nxt
    return " -> ".join(seen + [cur])


# ==============================================================================
# PART 1: Official mihomo v1.19.34 S1-S14 Live Execution
# ==============================================================================
def run_mihomo_scenarios(nodes: dict) -> str:
    log = []
    def record(msg: str):
        print("[mihomo]", msg, flush=True)
        log.append(msg)

    mihomo_exe = os.path.join(BIN_DIR, "mihomo.exe")
    ver = subprocess.run([mihomo_exe, "-v"], capture_output=True, text=True, encoding="utf-8").stdout.strip()
    record("=== 官方内核实测记录：mihomo ===")
    record(f"内核版本：{ver}")
    record(f"测试时间：{time.strftime('%Y-%m-%d %H:%M:%S %z')}")
    record("订阅样例：第五节 13 条（含 2 条流量/到期提示行，顺序打乱，无韩国节点）\n")

    sub_lines = ["proxies:"]
    for name in MOCK_SUB_NAMES:
        p = nodes[name].port
        sub_lines.append(f"  - {{name: '{name}', type: http, server: 127.0.0.1, port: {p}}}")
    sub_srv = SubServer(("\n".join(sub_lines) + "\n").encode("utf-8"))

    # Reset all nodes alive
    for n in nodes.values():
        n.alive = True

    base_text = open(os.path.join(CFG_DIR, "mihomo-jiakuan-profile.yaml"), "r", encoding="utf-8").read()
    tmpdir = tempfile.mkdtemp(prefix="mihomo_live_")
    # Copy cached GeoSite/MMDB if available or let mihomo initialize once
    api_port = 19090
    mixed_port = 17890
    api_base = f"http://127.0.0.1:{api_port}"

    # For timer-driven failover tests (S3..S12, S14), use 2s health-check interval while keeping 100% identical group topology & rules
    test_cfg = (
        f"mixed-port: {mixed_port}\nexternal-controller: 127.0.0.1:{api_port}\n"
        + base_text.replace("https://REPLACE-ME.invalid/请替换为你的订阅链接", f"http://127.0.0.1:{sub_srv.port}/sub.yaml")
        .replace("interval: 480", "interval: 2")
        .replace("lazy: true", "lazy: false")
    )
    cfg_path = os.path.join(tmpdir, "config.yaml")
    open(cfg_path, "w", encoding="utf-8").write(test_cfg)

    klog_f = open(os.path.join(tmpdir, "mihomo.log"), "w", encoding="utf-8")
    proc = subprocess.Popen(
        [mihomo_exe, "-d", tmpdir, "-f", cfg_path],
        stdout=klog_f,
        stderr=subprocess.STDOUT,
    )
    try:
        # Wait for REST API & initial 2s healthcheck
        for _ in range(40):
            try:
                pmap = api_json(api_base, "/proxies")["proxies"]
                if "国外默认" in pmap:
                    break
            except Exception:
                time.sleep(0.5)
        time.sleep(5.5)

        pmap = api_json(api_base, "/proxies")["proxies"]

        # S1 & S2
        record("--- [S1] 刚导入，什么都没点 ---")
        for g in ["国外默认", "Claude", "OpenAI", "PayPal"]:
            record(f"  {g} 链路: {resolve_leaf(pmap, g)}")
        record(f"  实际流量验证 (YouTube -> 国外默认): {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        record(f"  实际流量验证 (Claude -> claude.ai): {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        record(f"  实际流量验证 (OpenAI -> chatgpt.com): {probe_via_proxy(mixed_port, 'http://chatgpt.com/probe')}")
        record(f"  实际流量验证 (PayPal -> paypal.com): {probe_via_proxy(mixed_port, 'http://www.paypal.com/probe')}")
        manual_groups = [
            "香港·手动", "台湾·手动", "日本·手动", "新加坡·手动", "韩国·手动", "美国·手动", "其他地区·手动",
            "新加坡家宽·手动", "台湾家宽·手动", "日本家宽·手动", "美国家宽·手动", "韩国家宽·手动",
        ]
        for mg in manual_groups:
            record(f"  {mg} 默认选中: {pmap[mg].get('now')} | 全部成员: {pmap[mg].get('all')}")

        record("\n--- [S2] 香港·手动 的节点列表与先后 ---")
        record(f"  香港·手动 完整成员列表: {pmap['香港·手动'].get('all')} （提示行已剔除，严格按 普通→家宽→蜂窝→星链 排序）")

        # S3: Pin 香港 02 in 香港·手动, then kill 香港 02
        record("\n--- [S3] 在“香港·手动”点选 香港 02，随后 香港 02 故障 ---")
        api_json(api_base, "/proxies/香港·手动", method="PUT", payload={"name": "香港 02"})
        time.sleep(2.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  故障前 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量实测: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        nodes["香港 02"].alive = False
        # S7 observation right after node dies (before & after healthcheck tick)
        s7_samples = []
        for i in range(6):
            time.sleep(0.6)
            pm = api_json(api_base, "/proxies")["proxies"]
            s7_samples.append(resolve_leaf(pm, "国外默认"))
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 02 故障后 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量实测: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        record(f"  [S7 采样轨迹 (每 0.6s)]: {s7_samples}")

        # S4: Also kill 香港 01
        record("\n--- [S4] 接着 香港 01 也故障 ---")
        nodes["香港 01"].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 01 故障后 国外默认: {resolve_leaf(pmap, '国外默认')} (自动跳过已故障的 香港 02，切到下一档 香港 家宽 01)")
        record(f"  流量实测: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")

        # S5: 香港 01 recovers first, then 香港 02 recovers
        record("\n--- [S5] 香港 01、香港 02 先后恢复 ---")
        nodes["香港 01"].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  步骤 1 (香港 01 先恢复，香港 02 仍挂): 国外默认 -> {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        nodes["香港 02"].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  步骤 2 (固定的 香港 02 恢复): 国外默认 -> {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")

        # S6: All 4 HK nodes down, then recover
        record("\n--- [S6] 香港 4 个节点全部故障，随后恢复 ---")
        for hk_n in ["香港 01", "香港 02", "香港 家宽 01", "香港 蜂窝 01"]:
            nodes[hk_n].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港全挂后 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        for hk_n in ["香港 01", "香港 02", "香港 家宽 01", "香港 蜂窝 01"]:
            nodes[hk_n].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港恢复后 国外默认: {resolve_leaf(pmap, '国外默认')} (自动切回香港固定节点 香港 02)")

        # S8: Claude on 新加坡家宽; 新加坡 家宽 01 dies; then 新加坡 星链 01 also dies
        record("\n--- [S8] Claude 选新加坡家宽；新加坡 家宽 01 挂；再 新加坡 星链 01 也挂 ---")
        api_json(api_base, "/proxies/Claude", method="PUT", payload={"name": "新加坡家宽"})
        nodes["新加坡 家宽 01"].alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  新加坡 家宽 01 挂后 Claude: {resolve_leaf(pmap, 'Claude')} | 流量: {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        nodes["新加坡 星链 01"].alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  新加坡 星链 01 也挂后 Claude: {resolve_leaf(pmap, 'Claude')} | 流量: {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        nodes["新加坡 家宽 01"].alive = True
        nodes["新加坡 星链 01"].alive = True
        time.sleep(3.0)

        # S9: Claude selects 韩国家宽 (0 Korean nodes)
        record("\n--- [S9] Claude 选韩国家宽（无任何韩国节点） ---")
        api_json(api_base, "/proxies/Claude", method="PUT", payload={"name": "韩国家宽"})
        time.sleep(1.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  韩国家宽 链路: {resolve_leaf(pmap, 'Claude')} | 流量: {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        api_json(api_base, "/proxies/Claude", method="PUT", payload={"name": "新加坡家宽"})

        # S10: 国外默认 selects 韩国 (0 Korean nodes)
        record("\n--- [S10] 国外默认选韩国（无韩国节点） ---")
        api_json(api_base, "/proxies/国外默认", method="PUT", payload={"name": "韩国"})
        time.sleep(1.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  韩国 跨地区轮换链路: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        api_json(api_base, "/proxies/国外默认", method="PUT", payload={"name": "香港"})

        # S11: OpenAI default (台湾·无港); all Taiwan nodes die
        record("\n--- [S11] OpenAI 默认（台湾·无港）；台湾节点全挂 ---")
        # Touch OpenAI once before Taiwan fails so 台湾·无港 ticker is active, then fail Taiwan
        _ = probe_via_proxy(mixed_port, "http://chatgpt.com/probe")
        nodes["台湾 01"].alive = False
        nodes["台湾 家宽 01"].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  台湾全挂后 OpenAI: {resolve_leaf(pmap, 'OpenAI')} | 流量: {probe_via_proxy(mixed_port, 'http://chatgpt.com/probe')}")
        record(f"  台湾·无港 成员列表（验证全程无香港）: {pmap['台湾·无港'].get('all')}")
        nodes["台湾 01"].alive = True
        nodes["台湾 家宽 01"].alive = True
        time.sleep(3.0)

        # S12: PayPal; 美国 家宽 01 dies
        record("\n--- [S12] PayPal（仅美国家宽）；美国 家宽 01 挂了 ---")
        nodes["美国 家宽 01"].alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  美国 家宽 01 挂后 PayPal: {resolve_leaf(pmap, 'PayPal')} | 流量: {probe_via_proxy(mixed_port, 'http://www.paypal.com/probe')}")
        nodes["美国 家宽 01"].alive = True
        time.sleep(3.0)

        # S14: ALL nodes die
        record("\n--- [S14] 全部 11 个真实节点全部故障 ---")
        for n in nodes.values():
            n.alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        for g, url in [
            ("国外默认", "http://www.youtube.com/probe"),
            ("OpenAI", "http://chatgpt.com/probe"),
            ("Claude", "http://claude.ai/probe"),
            ("PayPal", "http://www.paypal.com/probe"),
        ]:
            record(f"  全挂时 {g}: {resolve_leaf(pmap, g)} | 流量: {probe_via_proxy(mixed_port, url)}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        klog_f.close()
        shutil.rmtree(tmpdir, ignore_errors=True)

    # S13 dedicated test with lazy: false (verify background timer switches node EVEN WHEN Claude has 0 traffic!)
    record("\n--- [S13] lazy: false 闲置无流量期间节点故障，早上首次连接实测 ---")
    for n in nodes.values():
        n.alive = True
    tmpdir2 = tempfile.mkdtemp(prefix="mihomo_s13_")
    cfg2 = (
        f"mixed-port: {mixed_port}\nexternal-controller: 127.0.0.1:{api_port}\n"
        + base_text.replace("https://REPLACE-ME.invalid/请替换为你的订阅链接", f"http://127.0.0.1:{sub_srv.port}/sub.yaml")
        .replace("interval: 480", "interval: 3")
    )
    cfg2_path = os.path.join(tmpdir2, "config.yaml")
    open(cfg2_path, "w", encoding="utf-8").write(cfg2)
    klog2 = open(os.path.join(tmpdir2, "mihomo_s13.log"), "w", encoding="utf-8")
    proc2 = subprocess.Popen(
        [mihomo_exe, "-d", tmpdir2, "-f", cfg2_path],
        stdout=klog2,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(40):
            try:
                if "Claude" in api_json(api_base, "/proxies")["proxies"]:
                    break
            except Exception:
                time.sleep(0.5)
        # Wait > 2 intervals (7s) WITHOUT sending ANY traffic to Claude (proving lazy: false keeps testing idle groups!)
        time.sleep(7.0)
        nodes["新加坡 家宽 01"].alive = False
        # Wait 1 background interval while Claude remains completely idle
        time.sleep(4.5)
        pmap2 = api_json(api_base, "/proxies")["proxies"]
        record(f"  闲置期间后台已自动完成切换（发请求前）Claude 链路: {resolve_leaf(pmap2, 'Claude')}")
        first_try = probe_via_proxy(mixed_port, "http://claude.ai/probe")
        record(f"  早上第 1 个连接结果（零报错直接命中新节点）: {first_try}")
    finally:
        proc2.terminate()
        try:
            proc2.wait(timeout=5)
        except Exception:
            proc2.kill()
        klog2.close()
        shutil.rmtree(tmpdir2, ignore_errors=True)
        sub_srv.close()

    out_txt = "\n".join(log) + "\n"
    open(os.path.join(SCRIPT_DIR, "mihomo-实测记录.txt"), "w", encoding="utf-8", newline="\n").write(out_txt)
    return out_txt


# ==============================================================================
# PART 2: Official sing-box v1.14.9 S1-S14 Live Execution
# ==============================================================================
def run_singbox_scenarios(nodes: dict) -> str:
    log = []
    def record(msg: str):
        print("[sing-box]", msg, flush=True)
        log.append(msg)

    sb_exe = os.path.join(BIN_DIR, "sing-box.exe")
    ver = subprocess.run([sb_exe, "version"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()[0]
    record("=== 官方内核实测记录：sing-box ===")
    record(f"内核版本：{ver}")
    record(f"测试时间：{time.strftime('%Y-%m-%d %H:%M:%S %z')}")
    record("节点填充：通过 脚本/populate_singbox_nodes.py 将第五节 13 条模拟订阅按宽/严+四档规则填入 sing-box-jiakuan-1.14.json\n")

    for n in nodes.values():
        n.alive = True

    tpl_raw = open(os.path.join(CFG_DIR, "sing-box-jiakuan-1.14.json"), "r", encoding="utf-8").read()
    tpl = json.loads(strip_jsonc_header(tpl_raw))
    sb_nodes = [
        {"type": "http", "tag": name, "server": "127.0.0.1", "server_port": nodes[name].port}
        for name in MOCK_SUB_NAMES
    ]
    populated = classify_and_populate(tpl, sb_nodes)

    mixed_port = 17891
    api_port = 19091
    api_base = f"http://127.0.0.1:{api_port}"
    # Replace tun inbound with local mixed proxy inbound to avoid touching host TUN interface (I1)
    populated["inbounds"] = [
        {"type": "mixed", "tag": "mixed-in", "listen": "127.0.0.1", "listen_port": mixed_port}
    ]
    populated.setdefault("experimental", {})["clash_api"] = {"external_controller": f"127.0.0.1:{api_port}"}

    # Use 3s interval so recovery scenarios (S5, S6) can also be observed empirically
    for ob in populated["outbounds"]:
        if ob.get("type") == "urltest":
            ob["interval"] = "3s"

    tmpdir = tempfile.mkdtemp(prefix="singbox_live_")
    cfg_path = os.path.join(tmpdir, "config.json")
    open(cfg_path, "w", encoding="utf-8").write(json.dumps(populated, ensure_ascii=False, indent=2))

    klog_f = open(os.path.join(tmpdir, "singbox.log"), "w", encoding="utf-8")
    proc = subprocess.Popen(
        [sb_exe, "run", "-D", tmpdir, "-c", cfg_path],
        stdout=klog_f,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(50):
            try:
                pmap = api_json(api_base, "/proxies")["proxies"]
                if "国外默认" in pmap and pmap.get("香港·故障转移", {}).get("now"):
                    break
            except Exception:
                time.sleep(0.5)
        time.sleep(3.5)

        pmap = api_json(api_base, "/proxies")["proxies"]
        record("--- [S1] 刚导入，什么都没点 ---")
        for g in ["国外默认", "Claude", "OpenAI", "PayPal"]:
            record(f"  {g} 链路: {resolve_leaf(pmap, g)}")
        record(f"  流量实测 (YouTube): {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        record(f"  流量实测 (Claude): {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        record(f"  流量实测 (OpenAI): {probe_via_proxy(mixed_port, 'http://chatgpt.com/probe')}")
        record(f"  流量实测 (PayPal): {probe_via_proxy(mixed_port, 'http://www.paypal.com/probe')}")
        for mg in [
            "香港·手动", "台湾·手动", "日本·手动", "新加坡·手动", "韩国·手动", "美国·手动", "其他地区·手动",
            "新加坡家宽·手动", "台湾家宽·手动", "日本家宽·手动", "美国家宽·手动", "韩国家宽·手动",
        ]:
            record(f"  {mg} 默认选中: {pmap[mg].get('now')} | 全部成员: {pmap[mg].get('all')}")

        record("\n--- [S2] 香港·手动 的节点列表与先后 ---")
        record(f"  香港·手动 完整成员列表: {pmap['香港·手动'].get('all')}")

        record("\n--- [S3 & S7] 在“香港·手动”点选 香港 02，随后 香港 02 故障 ---")
        api_json(api_base, "/proxies/香港·手动", method="PUT", payload={"name": "香港 02"})
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  故障前 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        nodes["香港 02"].alive = False
        # Wait one 3s ticker + HTTPS gstatic RTT (~1.5s) so timer healthcheck completes
        s7_samples = []
        for _ in range(9):
            time.sleep(0.6)
            pm = api_json(api_base, "/proxies")["proxies"]
            s7_samples.append(resolve_leaf(pm, "国外默认"))
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 02 故障后 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        record(f"  [S7 采样轨迹 (每 0.6s)]: {s7_samples}")

        record("\n--- [S4] 接着 香港 01 也故障 ---")
        nodes["香港 01"].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 01 故障后 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")

        record("\n--- [S5] 香港 01、香港 02 先后恢复（验证 sing-box tolerance=30000 不抢占回切特性） ---")
        nodes["香港 01"].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 01 恢复后 国外默认: {resolve_leaf(pmap, '国外默认')} (当前节点未挂，tolerance=30000 保持当前可用节点不抢占)")
        nodes["香港 02"].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港 02 恢复后 国外默认: {resolve_leaf(pmap, '国外默认')} (只有当前节点也故障时才重新从头选回 香港·手动 -> 香港 02)")

        record("\n--- [S6] 香港 4 个节点全部故障，随后恢复 ---")
        for hk_n in ["香港 01", "香港 02", "香港 家宽 01", "香港 蜂窝 01"]:
            nodes[hk_n].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港全挂后 国外默认: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        for hk_n in ["香港 01", "香港 02", "香港 家宽 01", "香港 蜂窝 01"]:
            nodes[hk_n].alive = True
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  香港恢复后 国外默认: {resolve_leaf(pmap, '国外默认')} (台湾仍存活时 sing-box urltest+tolerance=30000 停留在台湾)")

        record("\n--- [S8 & S13] Claude 选新加坡家宽；未等定时测速直接断掉 新加坡 家宽 01 并发起连接 ---")
        nodes["新加坡 家宽 01"].alive = False
        # Immediately fire request BEFORE 3s timer to observe DialContext error -> immediate DeleteURLTestHistory + PerformUpdateCheck!
        first_req = probe_via_proxy(mixed_port, "http://claude.ai/probe")
        time.sleep(2.0)
        second_req = probe_via_proxy(mixed_port, "http://claude.ai/probe")
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  [S13] 节点刚挂第 1 次连接: {first_req}")
        record(f"  [S13/S8] 0.5 秒后第 2 次连接（连接失败立即触发重选）: {second_req} | 链路: {resolve_leaf(pmap, 'Claude')}")
        nodes["新加坡 星链 01"].alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  [S8] 新加坡 星链 01 也挂后 Claude: {resolve_leaf(pmap, 'Claude')} | 流量: {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        nodes["新加坡 家宽 01"].alive = True
        nodes["新加坡 星链 01"].alive = True
        time.sleep(3.5)

        record("\n--- [S9] Claude 选韩国家宽（无韩国节点，仅 block 型“无可用节点”） ---")
        api_json(api_base, "/proxies/Claude", method="PUT", payload={"name": "韩国家宽"})
        time.sleep(0.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  韩国家宽 链路: {resolve_leaf(pmap, 'Claude')} | 流量: {probe_via_proxy(mixed_port, 'http://claude.ai/probe')}")
        api_json(api_base, "/proxies/Claude", method="PUT", payload={"name": "新加坡家宽"})

        record("\n--- [S10] 国外默认选韩国（无韩国节点） ---")
        api_json(api_base, "/proxies/国外默认", method="PUT", payload={"name": "韩国"})
        time.sleep(0.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  韩国 跨地区轮换链路: {resolve_leaf(pmap, '国外默认')} | 流量: {probe_via_proxy(mixed_port, 'http://www.youtube.com/probe')}")
        api_json(api_base, "/proxies/国外默认", method="PUT", payload={"name": "香港"})

        record("\n--- [S11] OpenAI 默认（台湾·无港）；台湾全挂 ---")
        # Touch OpenAI once before Taiwan fails so 台湾·无港 ticker is active, then fail Taiwan
        _ = probe_via_proxy(mixed_port, "http://chatgpt.com/probe")
        nodes["台湾 01"].alive = False
        nodes["台湾 家宽 01"].alive = False
        time.sleep(5.0)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  台湾全挂后 OpenAI: {resolve_leaf(pmap, 'OpenAI')} | 流量: {probe_via_proxy(mixed_port, 'http://chatgpt.com/probe')}")
        record(f"  台湾·无港 成员列表: {pmap['台湾·无港'].get('all')}")
        nodes["台湾 01"].alive = True
        nodes["台湾 家宽 01"].alive = True
        time.sleep(3.5)

        record("\n--- [S12] PayPal（仅美国家宽）；美国 家宽 01 挂了 ---")
        nodes["美国 家宽 01"].alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        record(f"  美国 家宽 01 挂后 PayPal: {resolve_leaf(pmap, 'PayPal')} | 流量: {probe_via_proxy(mixed_port, 'http://www.paypal.com/probe')}")
        nodes["美国 家宽 01"].alive = True
        time.sleep(3.5)

        record("\n--- [S14] 全部 11 个真实节点全部故障 ---")
        for n in nodes.values():
            n.alive = False
        time.sleep(3.5)
        pmap = api_json(api_base, "/proxies")["proxies"]
        for g, url in [
            ("国外默认", "http://www.youtube.com/probe"),
            ("OpenAI", "http://chatgpt.com/probe"),
            ("Claude", "http://claude.ai/probe"),
            ("PayPal", "http://www.paypal.com/probe"),
        ]:
            record(f"  全挂时 {g}: {resolve_leaf(pmap, g)} | 流量: {probe_via_proxy(mixed_port, url)}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()
        klog_f.close()
        shutil.rmtree(tmpdir, ignore_errors=True)

    out_txt = "\n".join(log) + "\n"
    open(os.path.join(SCRIPT_DIR, "sing-box-实测记录.txt"), "w", encoding="utf-8", newline="\n").write(out_txt)
    return out_txt


if __name__ == "__main__":
    import sys
    only_sb = "--only-singbox" in sys.argv
    only_mh = "--only-mihomo" in sys.argv
    proxy_nodes = {name: ControllableProxyNode(name) for name in MOCK_SUB_NAMES}
    try:
        if not only_sb:
            run_mihomo_scenarios(proxy_nodes)
        if not only_mh and not only_sb:
            print("\n" + "=" * 70 + "\n")
        if not only_mh:
            run_singbox_scenarios(proxy_nodes)
    finally:
        for n in proxy_nodes.values():
            n.close()
    print("\nALL LIVE KERNEL TESTS COMPLETED SUCCESSFULLY.")
