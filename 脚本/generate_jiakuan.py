#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
家宽版（-jiakuan）五端分流配置独立生成脚本
编写者：Antigravity（独立编写版）
日期：2026-12-17
底稿基准：ixxooxo-alt/proxy @ 91a0a77b120b77dabaadeb3f374486e4a9336653
"""

import json
import os
import re
from urllib.parse import quote

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REF_DIR = os.path.join(BASE_DIR, "ref")
PKG_DIR = os.path.join(BASE_DIR, "dist_pkg")
OUT_CFG_DIR = os.path.join(PKG_DIR, "配置")
os.makedirs(OUT_CFG_DIR, exist_ok=True)

COMMIT_SHA = "91a0a77b120b77dabaadeb3f374486e4a9336653"
ICON_BASE = "https://raw.githubusercontent.com/ixxooxo-alt/icon/main/256px/"

# Load valid 256px icons from icon repository list
VALID_ICONS = set(
    line.strip()
    for line in open(os.path.join(REF_DIR, "icons_256px.txt"), "r", encoding="utf-8").read().splitlines()
    if line.strip()
)


def icon_url(icon_filename: str) -> str:
    assert icon_filename in VALID_ICONS, f"Icon not in ixxooxo-alt/icon 256px: {icon_filename}"
    return ICON_BASE + quote(icon_filename, safe="")


# D1: 统一顺序
REGIONS_MAIN = ["香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区"]
REGIONS_NO_HK = ["台湾", "日本", "新加坡", "韩国", "美国", "其他地区"]
JIAKUAN_REGIONS = ["新加坡", "台湾", "日本", "美国", "韩国"]

REGION_CODE = {
    "香港": "HK",
    "台湾": "TW",
    "日本": "JP",
    "新加坡": "SG",
    "韩国": "KR",
    "美国": "US",
    "其他地区": "OTHER",
}


def cyclic_from(seq, start_item):
    idx = seq.index(start_item)
    return seq[idx:] + seq[:idx]


# E2: 42 Business groups in exact base order (minus Copilot)
STD_LIST = ["国外默认", "香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区", "国内直连"]
GROK_LIST = ["国外默认", "香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区"]
CN_FIRST_LIST = ["国内直连", "国外默认", "香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区"]
JP_FIRST_LIST = ["日本", "国外默认", "香港", "台湾", "新加坡", "韩国", "美国", "其他地区", "国内直连"]

BUSINESS_GROUPS_E2 = [
    ("国外默认", ["香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区"], "国外默认.png"),
    ("OpenAI", ["台湾·无港", "日本·无港", "新加坡·无港", "韩国·无港", "美国·无港", "其他地区·无港", "国外默认"], "OpenAI.png"),
    ("Claude", ["新加坡家宽", "台湾家宽", "日本家宽", "美国家宽", "韩国家宽", "其他地区·故障转移", "国外默认"], "Claude.png"),
    ("Grok", GROK_LIST, "Grok.png"),
    ("Google AI", GROK_LIST, "Google AI.png"),
    ("Apple AI", CN_FIRST_LIST, "Apple AI.png"),
    ("其他 AI", GROK_LIST, "其他 AI.png"),
    ("YouTube", STD_LIST, "YouTube.png"),
    ("Netflix", STD_LIST, "Netflix.png"),
    ("Disney+", STD_LIST, "Disney+.png"),
    ("Max", STD_LIST, "Max.png"),
    ("Prime Video", STD_LIST, "Prime Video.png"),
    ("Hulu US", ["美国", "国外默认", "香港", "台湾", "日本", "新加坡", "韩国", "其他地区", "国内直连"], "Hulu US.png"),
    ("Hulu Japan", JP_FIRST_LIST, "Hulu Japan.png"),
    ("Abema", JP_FIRST_LIST, "Abema.png"),
    ("DMM", JP_FIRST_LIST, "DMM.png"),
    ("日本影音", JP_FIRST_LIST, "日本影音.png"),
    ("Spotify", STD_LIST, "Spotify.png"),
    ("TikTok", STD_LIST, "TikTok.png"),
    ("Twitch", STD_LIST, "Twitch.png"),
    ("Bilibili 港澳台", CN_FIRST_LIST, "Bilibili 港澳台.png"),
    ("Bahamut", ["台湾", "国外默认", "香港", "日本", "新加坡", "韩国", "美国", "其他地区", "国内直连"], "Bahamut.png"),
    ("其他流媒体", STD_LIST, "其他流媒体.png"),
    ("Telegram", STD_LIST, "Telegram.png"),
    ("X", STD_LIST, "X.png"),
    ("Meta 社交", STD_LIST, "Meta 社交.png"),
    ("WhatsApp", STD_LIST, "WhatsApp.png"),
    ("LINE", STD_LIST, "LINE.png"),
    ("Discord", STD_LIST, "Discord.png"),
    ("Reddit", STD_LIST, "Reddit.png"),
    ("LinkedIn", STD_LIST, "LinkedIn.png"),
    ("Apple", CN_FIRST_LIST, "Apple.png"),
    ("Apple Music/TV", CN_FIRST_LIST, "Apple Music／TV.png"),
    ("Apple Push", CN_FIRST_LIST, "Apple Push.png"),
    ("Google", STD_LIST, "Google.png"),
    ("Microsoft", STD_LIST, "Microsoft.png"),
    ("GitHub", STD_LIST, "GitHub.png"),
    ("开发下载", STD_LIST, "开发下载.png"),
    ("远程控制", JP_FIRST_LIST, "远程控制.png"),
    ("PayPal", ["美国家宽"], "PayPal.png"),
    ("广告拦截", ["REJECT", "DIRECT"], "广告拦截.png"),
    ("国内直连", ["DIRECT"], "国内直连.png"),
]

assert len(BUSINESS_GROUPS_E2) == 42, f"Expected 42 business groups, got {len(BUSINESS_GROUPS_E2)}"


def load_region_regex_bodies():
    """Extract compiled broad & strict region regex bodies from commit 91a0a77b loon.conf."""
    loon_full = open(os.path.join(REF_DIR, "dist__loon__loon.conf"), "r", encoding="utf-8").readlines()
    raw = {}
    for line in loon_full:
        m = re.match(r'^(F-[A-Z0-9-]+)\s*=\s*NameRegex,\s*FilterKey\s*=\s*"(.*)"\s*$', line.strip())
        if m:
            pat = m.group(2)
            assert pat.startswith("(?i)^") and pat.endswith("$"), f"Unexpected regex {m.group(1)}"
            raw[m.group(1)] = pat[len("(?i)^") : -1]  # strip '(?i)^' and trailing '$'
    # Also extract 境外DNS 6-region backtick filter from mihomo-simple-profile.yaml
    mihomo_simple = open(os.path.join(REF_DIR, "dist__mihomo__mihomo-simple-profile.yaml"), "r", encoding="utf-8").readlines()
    dns_filter = None
    for idx, line in enumerate(mihomo_simple):
        if line.strip() == "- name: 境外DNS":
            for j in range(idx + 1, idx + 10):
                if mihomo_simple[j].strip().startswith("filter: "):
                    dns_filter = mihomo_simple[j].strip()[len("filter: ") :]
                    break
            break
    assert dns_filter is not None, "Failed to extract 境外DNS filter"
    return raw, dns_filter


RAW_BODIES, MIHOMO_DNS_FILTER = load_region_regex_bodies()

TIER_LOOKAHEAD = {
    "NORMAL": r"(?!.*(?:家[宽寬]|蜂[窝窩]|星[链鏈]))",
    "JK": r"(?=.*家[宽寬])(?!.*(?:蜂[窝窩]|星[链鏈]))",
    "CELL": r"(?=.*蜂[窝窩])(?!.*星[链鏈])",
    "SL": r"(?=.*星[链鏈])",
    "JK_ALL3": r"(?=.*(?:家[宽寬]|蜂[窝窩]|星[链鏈]))",
}


def build_regex(region_name: str, strict: bool, tier_key: str = None, stash: bool = False, qx_placeholder: str = None) -> str:
    code = REGION_CODE[region_name]
    if code == "OTHER":
        body = RAW_BODIES["F-OTHER"]
    else:
        body = RAW_BODIES[f"F-{code}-AUTO" if strict else f"F-{code}"]

    tier_prefix = TIER_LOOKAHEAD[tier_key] if tier_key else ""
    stash_guard = r"(?!(?:DIRECT|REJECT|REJECT-DROP)$)" if stash else ""

    if qx_placeholder:
        esc = re.escape(qx_placeholder)
        return f"(?i)^(?:{esc}$|(?!{esc}$){tier_prefix}{body})$"
    return f"(?i)^{stash_guard}{tier_prefix}{body}$"


def manual_icon(region_name: str) -> str:
    cand = f"{region_name}·手动.png"
    return icon_url(cand if cand in VALID_ICONS else f"{region_name}.png")


def failover_icon(region_name: str) -> str:
    cand = f"{region_name}·故障转移.png"
    return icon_url(cand if cand in VALID_ICONS else f"{region_name}.png")


def region_icon(region_name: str) -> str:
    return icon_url(f"{region_name}.png")


# ==============================================================================
# 1. LOON: 配置/loon-jiakuan.conf
# ==============================================================================
def generate_loon():
    src_path = os.path.join(REF_DIR, "dist__loon__loon-simple.conf")
    lines = open(src_path, "r", encoding="utf-8").read().splitlines()

    # Locate section headers
    sec_idx = {line.strip(): i for i, line in enumerate(lines) if re.match(r"^\[.+\]$", line.strip())}
    idx_general = sec_idx["[General]"]
    idx_proxy = sec_idx["[Proxy]"]
    idx_rproxy = sec_idx["[Remote Proxy]"]
    idx_rfilter = sec_idx["[Remote Filter]"]
    idx_pgroup = sec_idx["[Proxy Group]"]
    idx_rule = sec_idx["[Rule]"]

    header = [
        "# 家宽版（独立编写版） | 编写者：Antigravity | 日期：2026-12-17",
        f"# 基础底稿：ixxooxo-alt/proxy @ {COMMIT_SHA} — dist/loon/loon-simple.conf",
        "# 目标版本：Loon 3.5.2 (996) 及以上（iPhone / iPad / Mac 共用）",
        "# 说明：仅重做策略组与节点筛选，并将 Copilot 规则并入“其他 AI”；DNS、IPv6、UDP、订阅占位符及规则顺序均与底稿一致。",
        "# ⚠ 使用前请将 [Remote Proxy] 中的占位链接替换为你自己的订阅链接。",
        "",
    ]

    # [General] through [Proxy]
    general_and_host = lines[idx_general:idx_proxy]
    proxy_sec = [
        "[Proxy]",
        "# 占位节点：指向本机未监听的端口 1，仅放在各节点筛选组末尾兜底；当某组筛选为空时连接立即失败，绝不退回直连。",
        "无可用节点 = http,127.0.0.1,1",
        "",
    ]
    remote_proxy_sec = lines[idx_rproxy:idx_rfilter]

    # [Remote Filter]: 7 broad x 4 tiers + 6 strict x 4 tiers = 52 filters
    rf_lines = [
        "[Remote Filter]",
        "# 地区词表与宽/严判定沿用仓库 source/regions.yaml；每个地区按名称拆为四档：普通 → 家宽 → 蜂窝 → 星链。",
    ]
    for r in REGIONS_MAIN:
        code = REGION_CODE[r]
        for t_key, t_label in [("NORMAL", "普通"), ("JK", "家宽"), ("CELL", "蜂窝"), ("SL", "星链")]:
            pat = build_regex(r, strict=False, tier_key=t_key)
            rf_lines.append(f'F-{code}-{t_key} = NameRegex, FilterKey = "{pat}"')
    for r in REGIONS_MAIN:
        code = REGION_CODE[r]
        if code == "OTHER":
            continue
        for t_key in ["NORMAL", "JK", "CELL", "SL"]:
            pat = build_regex(r, strict=True, tier_key=t_key)
            rf_lines.append(f'F-{code}-AUTO-{t_key} = NameRegex, FilterKey = "{pat}"')
    rf_lines.append("")

    # [Proxy Group]
    pg_lines = [
        "[Proxy Group]",
        "# 1) 业务组（42 个，列表与默认项严格对齐需求 E2）",
    ]
    for gname, members, ic in BUSINESS_GROUPS_E2:
        m_str = ",".join(members)
        pg_lines.append(f"{gname} = select,{m_str},img-url = {icon_url(ic)}")

    pg_lines.append("# 2) 地区“·手动”层（7 个，宽筛选，顺序：普通 → 家宽 → 蜂窝 → 星链）")
    for r in REGIONS_MAIN:
        code = REGION_CODE[r]
        flts = f"F-{code}-NORMAL,F-{code}-JK,F-{code}-CELL,F-{code}-SL"
        pg_lines.append(f"{r}·手动 = select,{flts},无可用节点,img-url = {manual_icon(r)}")

    pg_lines.append("# 3) 家宽“·手动”层（5 个，宽筛选，顺序：家宽 → 蜂窝 → 星链）")
    for r in JIAKUAN_REGIONS:
        code = REGION_CODE[r]
        flts = f"F-{code}-JK,F-{code}-CELL,F-{code}-SL"
        pg_lines.append(f"{r}家宽·手动 = select,{flts},无可用节点,img-url = {manual_icon(r)}")

    pg_lines.append("# 4) 地区组自动层（7 个，先用“·手动”固定节点，挂了按 普通→家宽→蜂窝→星链 严筛选故障转移，480 秒测一次）")
    for r in REGIONS_MAIN:
        code = REGION_CODE[r]
        prefix = f"F-{code}" if code == "OTHER" else f"F-{code}-AUTO"
        flts = f"{prefix}-NORMAL,{prefix}-JK,{prefix}-CELL,{prefix}-SL"
        pg_lines.append(
            f"{r}·故障转移 = fallback,{r}·手动,{flts},无可用节点,url = http://www.gstatic.com/generate_204,interval = 480,max-timeout = 5000,img-url = {failover_icon(r)}"
        )

    pg_lines.append("# 5) 家宽组自动层（5 个，先用“家宽·手动”，挂了按 家宽→蜂窝→星链 严筛选故障转移，不跨地区、不直连）")
    for r in JIAKUAN_REGIONS:
        code = REGION_CODE[r]
        flts = f"F-{code}-AUTO-JK,F-{code}-AUTO-CELL,F-{code}-AUTO-SL"
        pg_lines.append(
            f"{r}家宽 = fallback,{r}家宽·手动,{flts},无可用节点,url = http://www.gstatic.com/generate_204,interval = 480,max-timeout = 5000,img-url = {region_icon(r)}"
        )

    pg_lines.append("# 6) 跨地区轮换主套（7 个，按 香港→台湾→日本→新加坡→韩国→美国→其他地区 循环故障转移）")
    for r in REGIONS_MAIN:
        chain = ",".join(f"{x}·故障转移" for x in cyclic_from(REGIONS_MAIN, r))
        pg_lines.append(
            f"{r} = fallback,{chain},url = http://www.gstatic.com/generate_204,interval = 480,max-timeout = 5000,img-url = {region_icon(r)}"
        )

    pg_lines.append("# 7) 跨地区轮换·无港套（6 个，全程跳过香港，仅供 OpenAI 使用）")
    for r in REGIONS_NO_HK:
        chain = ",".join(f"{x}·故障转移" for x in cyclic_from(REGIONS_NO_HK, r))
        pg_lines.append(
            f"{r}·无港 = fallback,{chain},url = http://www.gstatic.com/generate_204,interval = 480,max-timeout = 5000,img-url = {region_icon(r)}"
        )
    pg_lines.append("")

    # [Rule] to EOF: only replace trailing ',Copilot' with ',其他 AI'
    tail_lines = []
    copilot_replaced = 0
    for line in lines[idx_rule:]:
        if line.endswith(",Copilot"):
            tail_lines.append(line[: -len(",Copilot")] + ",其他 AI")
            copilot_replaced += 1
        else:
            tail_lines.append(line)
    assert copilot_replaced == 19, f"Loon Copilot rule count mismatch: {copilot_replaced}"

    out = "\n".join(header + general_and_host + proxy_sec + remote_proxy_sec + rf_lines + pg_lines + tail_lines) + "\n"
    out_path = os.path.join(OUT_CFG_DIR, "loon-jiakuan.conf")
    open(out_path, "w", encoding="utf-8", newline="\n").write(out)
    print(f"[OK] Generated {out_path} ({len(out.splitlines())} lines, replaced {copilot_replaced} Copilot rules)")


# ==============================================================================
# 2. STASH: 配置/stash-jiakuan.yaml
# ==============================================================================
def yaml_sq(s: str) -> str:
    """Single-quote a YAML scalar string safely."""
    return "'" + s.replace("'", "''") + "'"


def generate_stash():
    src_path = os.path.join(REF_DIR, "dist__stash__stash-simple.yaml")
    lines = open(src_path, "r", encoding="utf-8").read().splitlines()

    idx_mode = next(i for i, l in enumerate(lines) if l.startswith("mode:"))
    idx_proxies_comment = next(i for i, l in enumerate(lines) if l.startswith("# 占位节点："))
    idx_providers = next(i for i, l in enumerate(lines) if l.startswith("proxy-providers:"))
    idx_pg_comment = next(i for i, l in enumerate(lines) if l.startswith("# 节点筛选（filter）："))
    idx_rules_start = next(
        i for i, l in enumerate(lines) if l.startswith("rule-providers:") or l.startswith("rules:")
    )

    header = [
        "# 家宽版（独立编写版） | 编写者：Antigravity | 日期：2026-12-17",
        f"# 基础底稿：ixxooxo-alt/proxy @ {COMMIT_SHA} — dist/stash/stash-simple.yaml",
        "# 目标版本：Stash iOS 3.6 / macOS 4.3 及以上（hidden 隐藏策略组自 iOS 2.3 起支持）",
        "# 说明：仅重做策略组与占位节点，并将 Copilot 规则并入“其他 AI”；DNS、订阅占位符及分流规则均与底稿一致。",
        "# ⚠ 使用前请将 proxy-providers.订阅1.url 替换为你自己的订阅链接。",
        "",
    ]

    mode_and_dns = lines[idx_mode:idx_proxies_comment]

    proxies_sec = [
        "# 占位节点：Stash 官方文档规定“不包含任何代理的策略组，会被当作为 DIRECT 策略处理”。",
        "# 所有直接筛选订阅的策略组都在 proxies 首位放入此死节点（127.0.0.1:1），保证空组或整组故障时连接失败，绝不退回直连。",
        "# 在“·手动”组中，首次导入默认停在此占位节点（未固定状态），此时上层 fallback 自动跳过它并按档位选用真实节点；点选任意真节点即固定。",
        "proxies:",
        "  - name: 无可用节点",
        "    type: http",
        "    server: 127.0.0.1",
        "    port: 1",
        "    benchmark-url: http://www.gstatic.com/generate_204",
        "    benchmark-timeout: 5",
        "",
    ]

    providers_sec = lines[idx_providers:idx_pg_comment]

    pg_lines = [
        "proxy-groups:",
        "  # 1) 业务组（42 个，可见，列表与默认项严格对齐需求 E2）",
    ]
    for gname, members, ic in BUSINESS_GROUPS_E2:
        m_flow = "[" + ", ".join(members) + "]"
        pg_lines.extend([
            f"  - name: {gname}",
            "    type: select",
            f"    proxies: {m_flow}",
            "    interval: -1",
            f"    icon: {icon_url(ic)}",
        ])

    pg_lines.append("  # 2) 地区“·手动”层（7 个，可见，宽筛选）")
    for r in REGIONS_MAIN:
        flt = "`".join(build_regex(r, strict=False, tier_key=t, stash=True) for t in ["NORMAL", "JK", "CELL", "SL"])
        pg_lines.extend([
            f"  - name: {r}·手动",
            "    type: select",
            "    proxies: [无可用节点]",
            "    use: [订阅1]",
            f"    filter: {yaml_sq(flt)}",
            "    exclude-type: Direct",
            "    interval: -1",
            f"    icon: {manual_icon(r)}",
        ])

    pg_lines.append("  # 3) 家宽“·手动”层（5 个，可见，宽筛选）")
    for r in JIAKUAN_REGIONS:
        flt = "`".join(build_regex(r, strict=False, tier_key=t, stash=True) for t in ["JK", "CELL", "SL"])
        pg_lines.extend([
            f"  - name: {r}家宽·手动",
            "    type: select",
            "    proxies: [无可用节点]",
            "    use: [订阅1]",
            f"    filter: {yaml_sq(flt)}",
            "    exclude-type: Direct",
            "    interval: -1",
            f"    icon: {manual_icon(r)}",
        ])

    pg_lines.append("  # 4) 内部单档自动组（28 个，隐藏，严筛选，确保自动故障转移严格遵循 普通→家宽→蜂窝→星链 顺序）")
    tier_cn = [("NORMAL", "普通"), ("JK", "家宽"), ("CELL", "蜂窝"), ("SL", "星链")]
    for r in REGIONS_MAIN:
        is_strict = (r != "其他地区")
        for t_key, t_name in tier_cn:
            flt = build_regex(r, strict=is_strict, tier_key=t_key, stash=True)
            pg_lines.extend([
                f"  - name: _{r}·{t_name}",
                "    type: fallback",
                "    proxies: [无可用节点]",
                "    use: [订阅1]",
                f"    filter: {yaml_sq(flt)}",
                "    exclude-type: Direct",
                "    interval: 480",
                "    lazy: false",
                "    hidden: true",
            ])

    pg_lines.append("  # 5) 地区组自动层（7 个，隐藏，手动优先 + 四档顺序故障转移）")
    for r in REGIONS_MAIN:
        members = f"[{r}·手动, _{r}·普通, _{r}·家宽, _{r}·蜂窝, _{r}·星链]"
        pg_lines.extend([
            f"  - name: {r}·故障转移",
            "    type: fallback",
            f"    proxies: {members}",
            "    interval: 480",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 6) 家宽组自动层（5 个，隐藏，家宽手动优先 + 三档顺序故障转移，不跨地区、不直连）")
    for r in JIAKUAN_REGIONS:
        members = f"[{r}家宽·手动, _{r}·家宽, _{r}·蜂窝, _{r}·星链]"
        pg_lines.extend([
            f"  - name: {r}家宽",
            "    type: fallback",
            f"    proxies: {members}",
            "    interval: 480",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 7) 跨地区轮换主套（7 个，隐藏）")
    for r in REGIONS_MAIN:
        chain = "[" + ", ".join(f"{x}·故障转移" for x in cyclic_from(REGIONS_MAIN, r)) + "]"
        pg_lines.extend([
            f"  - name: {r}",
            "    type: fallback",
            f"    proxies: {chain}",
            "    interval: 480",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 8) 跨地区轮换·无港套（6 个，隐藏，仅供 OpenAI 使用）")
    for r in REGIONS_NO_HK:
        chain = "[" + ", ".join(f"{x}·故障转移" for x in cyclic_from(REGIONS_NO_HK, r)) + "]"
        pg_lines.extend([
            f"  - name: {r}·无港",
            "    type: fallback",
            f"    proxies: {chain}",
            "    interval: 480",
            "    lazy: false",
            "    hidden: true",
        ])
    pg_lines.append("")

    tail_lines = []
    copilot_replaced = 0
    for line in lines[idx_rules_start:]:
        if line.endswith(",Copilot"):
            tail_lines.append(line[: -len(",Copilot")] + ",其他 AI")
            copilot_replaced += 1
        else:
            tail_lines.append(line)
    assert copilot_replaced == 19, f"Stash Copilot rule count mismatch: {copilot_replaced}"

    out = "\n".join(header + mode_and_dns + proxies_sec + providers_sec + pg_lines + tail_lines) + "\n"
    out_path = os.path.join(OUT_CFG_DIR, "stash-jiakuan.yaml")
    open(out_path, "w", encoding="utf-8", newline="\n").write(out)
    print(f"[OK] Generated {out_path} ({len(out.splitlines())} lines, replaced {copilot_replaced} Copilot rules)")


# ==============================================================================
# 3. FLCLASH / MIHOMO: 配置/mihomo-jiakuan-profile.yaml
# ==============================================================================
def generate_mihomo():
    src_path = os.path.join(REF_DIR, "dist__mihomo__mihomo-simple-profile.yaml")
    lines = open(src_path, "r", encoding="utf-8").read().splitlines()

    idx_mode = next(i for i, l in enumerate(lines) if l.startswith("mode:"))
    idx_providers = next(i for i, l in enumerate(lines) if l.startswith("proxy-providers:"))
    idx_pg_comment = next(i for i, l in enumerate(lines) if l.startswith("# 节点筛选（filter）："))
    idx_rules_start = next(i for i, l in enumerate(lines) if l.startswith("rules:"))

    header = [
        "# 家宽版（独立编写版） | 编写者：Antigravity | 日期：2026-12-17",
        f"# 基础底稿：ixxooxo-alt/proxy @ {COMMIT_SHA} — dist/mihomo/mihomo-simple-profile.yaml",
        "# 目标版本：FlClash v0.9.5（内置 mihomo v1.19.34）及兼容的 mihomo 客户端",
        "# 说明：仅重做策略组、将订阅健康检查与“境外DNS”测速间隔统一设为 480 秒，并将 Copilot 规则并入“其他 AI”。",
        "# ⚠ 使用前请将 proxy-providers.订阅1.url 替换为你自己的订阅链接。",
        "",
    ]

    before_providers = lines[idx_mode:idx_providers]

    # Update proxy-providers.订阅1.health-check: interval 3600 -> 480, lazy true -> false
    providers_sec = []
    interval_changed = 0
    lazy_changed = 0
    for line in lines[idx_providers:idx_pg_comment]:
        if line == "      interval: 3600":
            providers_sec.append("      interval: 480")
            interval_changed += 1
        elif line == "      lazy: true":
            providers_sec.append("      lazy: false")
            lazy_changed += 1
        else:
            providers_sec.append(line)
    assert interval_changed == 1 and lazy_changed == 1, (
        f"Expected provider interval & lazy update (1,1), got ({interval_changed},{lazy_changed})"
    )

    pg_lines = [
        "proxy-groups:",
        "  # 1) 业务组（42 个，可见，列表与默认项严格对齐需求 E2）",
    ]
    for gname, members, ic in BUSINESS_GROUPS_E2:
        m_flow = "[" + ", ".join(members) + "]"
        pg_lines.extend([
            f"  - name: {gname}",
            "    type: select",
            f"    proxies: {m_flow}",
            f"    icon: {icon_url(ic)}",
        ])

    pg_lines.append("  # 2) 地区“·手动”层（7 个，可见，宽筛选，反引号四档排序：普通 → 家宽 → 蜂窝 → 星链）")
    for r in REGIONS_MAIN:
        flt = "`".join(build_regex(r, strict=False, tier_key=t) for t in ["NORMAL", "JK", "CELL", "SL"])
        pg_lines.extend([
            f"  - name: {r}·手动",
            "    type: select",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            f"    icon: {manual_icon(r)}",
        ])

    pg_lines.append("  # 3) 家宽“·手动”层（5 个，可见，宽筛选，反引号三档排序：家宽 → 蜂窝 → 星链）")
    for r in JIAKUAN_REGIONS:
        flt = "`".join(build_regex(r, strict=False, tier_key=t) for t in ["JK", "CELL", "SL"])
        pg_lines.extend([
            f"  - name: {r}家宽·手动",
            "    type: select",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            f"    icon: {manual_icon(r)}",
        ])

    pg_lines.append("  # 4) 地区组自动层（7 个，隐藏，利用反引号首项锚定 ^地区·手动$ 确保手动层排第 1，后接 普通→家宽→蜂窝→星链 直连订阅节点，零中间组竞态）")
    for r in REGIONS_MAIN:
        is_strict = (r != "其他地区")
        flts = [f"^{re.escape(r)}·手动$"] + [
            build_regex(r, strict=is_strict, tier_key=t) for t in ["NORMAL", "JK", "CELL", "SL"]
        ]
        flt = "`".join(flts)
        pg_lines.extend([
            f"  - name: {r}·故障转移",
            "    type: fallback",
            f"    proxies: [{r}·手动]",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            "    url: https://www.gstatic.com/generate_204",
            "    expected-status: '204'",
            "    interval: 480",
            "    timeout: 5000",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 5) 家宽组自动层（5 个，隐藏，先用“家宽·手动”，挂了按 家宽→蜂窝→星链 严筛选故障转移，全挂拒绝绝不直连）")
    for r in JIAKUAN_REGIONS:
        flts = [f"^{re.escape(r)}家宽·手动$"] + [
            build_regex(r, strict=True, tier_key=t) for t in ["JK", "CELL", "SL"]
        ]
        flt = "`".join(flts)
        pg_lines.extend([
            f"  - name: {r}家宽",
            "    type: fallback",
            f"    proxies: [{r}家宽·手动]",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            "    url: https://www.gstatic.com/generate_204",
            "    expected-status: '204'",
            "    interval: 480",
            "    timeout: 5000",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 6) 跨地区轮换主套（7 个，隐藏，按循环顺序将各地区 [地区·手动 + 四档严筛选节点] 单层平铺，彻底消除多层 fallback 测速抢跑跳地区）")
    for r in REGIONS_MAIN:
        ordered_regions = cyclic_from(REGIONS_MAIN, r)
        manual_heads = [f"{x}·手动" for x in ordered_regions]
        flts = []
        for x in ordered_regions:
            is_strict = (x != "其他地区")
            flts.append(f"^{re.escape(x)}·手动$")
            for t in ["NORMAL", "JK", "CELL", "SL"]:
                flts.append(build_regex(x, strict=is_strict, tier_key=t))
        flt = "`".join(flts)
        pg_lines.extend([
            f"  - name: {r}",
            "    type: fallback",
            f"    proxies: [{', '.join(manual_heads)}]",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            "    url: https://www.gstatic.com/generate_204",
            "    expected-status: '204'",
            "    interval: 480",
            "    timeout: 5000",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.append("  # 7) 跨地区轮换·无港套（6 个，隐藏，全程不含任何香港组或香港筛选，仅供 OpenAI 使用）")
    for r in REGIONS_NO_HK:
        ordered_regions = cyclic_from(REGIONS_NO_HK, r)
        manual_heads = [f"{x}·手动" for x in ordered_regions]
        flts = []
        for x in ordered_regions:
            is_strict = (x != "其他地区")
            flts.append(f"^{re.escape(x)}·手动$")
            for t in ["NORMAL", "JK", "CELL", "SL"]:
                flts.append(build_regex(x, strict=is_strict, tier_key=t))
        flt = "`".join(flts)
        pg_lines.extend([
            f"  - name: {r}·无港",
            "    type: fallback",
            f"    proxies: [{', '.join(manual_heads)}]",
            "    include-all-providers: true",
            f"    filter: {yaml_sq(flt)}",
            "    empty-fallback: REJECT",
            "    exclude-type: direct|dns|reject|rematch",
            "    url: https://www.gstatic.com/generate_204",
            "    expected-status: '204'",
            "    interval: 480",
            "    timeout: 5000",
            "    lazy: false",
            "    hidden: true",
        ])

    pg_lines.extend([
        "  # 8) 境外DNS（内部组，照底稿保留，按 H6 将测速间隔改为 480 秒）",
        "  - name: 境外DNS",
        "    type: url-test",
        "    include-all-providers: true",
        f"    filter: {MIHOMO_DNS_FILTER}",
        "    empty-fallback: REJECT",
        "    exclude-type: direct|dns|reject|rematch",
        "    url: https://www.gstatic.com/generate_204",
        "    expected-status: '204'",
        "    interval: 480",
        "    timeout: 5000",
        "    lazy: false",
        "    tolerance: 50",
        "    max-failed-times: 3",
        "    hidden: true",
        f"    icon: {icon_url('国外默认.png')}",
        "",
    ])

    tail_lines = []
    copilot_replaced = 0
    for line in lines[idx_rules_start:]:
        if line.endswith(",Copilot"):
            tail_lines.append(line[: -len(",Copilot")] + ",其他 AI")
            copilot_replaced += 1
        else:
            tail_lines.append(line)
    assert copilot_replaced == 19, f"mihomo Copilot rule count mismatch: {copilot_replaced}"

    out = "\n".join(header + before_providers + providers_sec + pg_lines + tail_lines) + "\n"
    out_path = os.path.join(OUT_CFG_DIR, "mihomo-jiakuan-profile.yaml")
    open(out_path, "w", encoding="utf-8", newline="\n").write(out)
    print(f"[OK] Generated {out_path} ({len(out.splitlines())} lines, replaced {copilot_replaced} Copilot rules)")


# ==============================================================================
# 4. QUANTUMULT X: 配置/quantumultx-jiakuan.conf
# ==============================================================================
def generate_quantumultx():
    src_path = os.path.join(REF_DIR, "dist__quantumultx__quantumultx-simple.conf")
    lines = open(src_path, "r", encoding="utf-8").read().splitlines()

    sec_idx = {line.strip(): i for i, line in enumerate(lines) if re.match(r"^\[.+\]$", line.strip())}
    idx_general = sec_idx["[general]"]
    idx_policy = sec_idx["[policy]"]
    idx_sremote = sec_idx["[server_remote]"]
    idx_slocal = sec_idx["[server_local]"]
    idx_flocal = sec_idx["[filter_local]"]

    header = [
        "# 家宽版（独立编写版） | 编写者：Antigravity | 日期：2026-12-17",
        f"# 基础底稿：ixxooxo-alt/proxy @ {COMMIT_SHA} — dist/quantumultx/quantumultx-simple.conf",
        "# 目标版本：Quantumult X 1.0.19 及以上（按官方 v1.9.0 sample.conf 与 @QuanXNews 官方说明核对）",
        "# 架构限制说明（详见 说明/01-结论.md 与 说明/05-写法调研.md）：",
        "#   1) Quantumult X 官方公告（@QuanXNews/119）明确“当筛选结果为空时，走直连”，故在 [server_local] 加入死节点“无可用节点”兜底；",
        "#   2) available 策略组不可嵌套子策略组，按使用者选定的【写法 A（手动固定优先）】：家宽组（X家宽）将“X家宽·手动”排第 1 位（默认走手选固定节点）、",
        "#      第 2 位放“_X家宽·自动”（available 自动换）；跨地区入口组将“本地区·手动”排第 1 位，后按循环顺序排列各地区“·故障转移”，全程绝不直连。",
        "# ⚠ 使用前请将 [server_remote] 中的占位链接替换为你自己的订阅链接。",
        "",
    ]

    general_and_dns = lines[idx_general:idx_policy]

    pol_lines = [
        "[policy]",
        "# 1) 业务组（42 个，列表与默认项严格对齐需求 E2）",
    ]
    for gname, members, ic in BUSINESS_GROUPS_E2:
        qx_members = ["reject" if m == "REJECT" else ("direct" if m == "DIRECT" else m) for m in members]
        pol_lines.append(f"static={gname}, {', '.join(qx_members)}, img-url={icon_url(ic)}")

    pol_lines.append("# 2) 地区“·手动”层（7 个，宽筛选 + 占位死节点防空组直连）")
    for r in REGIONS_MAIN:
        pat = build_regex(r, strict=False, tier_key=None, qx_placeholder="无可用节点")
        pol_lines.append(f"static={r}·手动, server-tag-regex={pat}, img-url={manual_icon(r)}")

    pol_lines.append("# 3) 家宽“·手动”层（5 个，宽筛选家宽/蜂窝/星链 + 占位死节点防空组直连）")
    for r in JIAKUAN_REGIONS:
        pat = build_regex(r, strict=False, tier_key="JK_ALL3", qx_placeholder="无可用节点")
        pol_lines.append(f"static={r}家宽·手动, server-tag-regex={pat}, img-url={manual_icon(r)}")

    pol_lines.append("# 4) 地区组自动层（7 个，available 按需并发测速故障转移，严筛选 + 占位死节点防空组直连）")
    for r in REGIONS_MAIN:
        is_strict = (r != "其他地区")
        pat = build_regex(r, strict=is_strict, tier_key=None, qx_placeholder="无可用节点")
        pol_lines.append(f"available={r}·故障转移, server-tag-regex={pat}, img-url={failover_icon(r)}")

    pol_lines.append("# 5) 内部家宽自动故障转移组（5 个，available 按需并发测速故障转移，严筛选家宽/蜂窝/星链，供家宽组第 2 顺位备用）")
    for r in JIAKUAN_REGIONS:
        pat = build_regex(r, strict=True, tier_key="JK_ALL3", qx_placeholder="无可用节点")
        pol_lines.append(f"available=_{r}家宽·自动, server-tag-regex={pat}, img-url={failover_icon(r)}")

    pol_lines.append("# 6) 家宽组入口（5 个，写法 A：第 1 位默认走“家宽·手动”固定节点，第 2 位放“_家宽·自动”，全挂连不上、绝不直连）")
    for r in JIAKUAN_REGIONS:
        pol_lines.append(f"static={r}家宽, {r}家宽·手动, _{r}家宽·自动, img-url={region_icon(r)}")

    pol_lines.append("# 7) 跨地区入口主套（7 个，写法 A：第 1 位默认走“本地区·手动”固定节点，后按统一顺序排列各地区·故障转移，绝不直连）")
    for r in REGIONS_MAIN:
        chain = [f"{r}·手动"] + [f"{x}·故障转移" for x in cyclic_from(REGIONS_MAIN, r)]
        pol_lines.append(f"static={r}, {', '.join(chain)}, img-url={region_icon(r)}")

    pol_lines.append("# 8) 跨地区入口·无港套（6 个，写法 A：第 1 位默认走“本地区·手动”，后排列 6 个非香港地区·故障转移，全程无港）")
    for r in REGIONS_NO_HK:
        chain = [f"{r}·手动"] + [f"{x}·故障转移" for x in cyclic_from(REGIONS_NO_HK, r)]
        pol_lines.append(f"static={r}·无港, {', '.join(chain)}, img-url={region_icon(r)}")
    pol_lines.append("")

    sremote_to_slocal = lines[idx_sremote:idx_slocal]
    slocal_sec = [
        "[server_local]",
        "# 占位死节点：防止任何 server-tag-regex 在机场无该地区/无家宽节点时因筛选为空而触发 Quantumult X 默认直连。",
        "http=127.0.0.1:1, fast-open=false, udp-relay=false, tag=无可用节点",
        "",
    ]

    tail_lines = []
    copilot_replaced = 0
    for line in lines[idx_flocal:]:
        if line.endswith(", Copilot"):
            tail_lines.append(line[: -len(", Copilot")] + ", 其他 AI")
            copilot_replaced += 1
        else:
            tail_lines.append(line)
    assert copilot_replaced == 19, f"QX Copilot rule count mismatch: {copilot_replaced}"

    out = "\n".join(header + general_and_dns + pol_lines + sremote_to_slocal + slocal_sec + tail_lines) + "\n"
    out_path = os.path.join(OUT_CFG_DIR, "quantumultx-jiakuan.conf")
    open(out_path, "w", encoding="utf-8", newline="\n").write(out)
    print(f"[OK] Generated {out_path} ({len(out.splitlines())} lines, replaced {copilot_replaced} Copilot rules)")


# ==============================================================================
# 5. SING-BOX: 配置/sing-box-jiakuan-1.14.json
# ==============================================================================
def generate_singbox():
    src_path = os.path.join(REF_DIR, "dist__sing-box__sing-box-simple-1.14.json")
    cfg = json.load(open(src_path, "r", encoding="utf-8"))

    outbounds = []

    # 1) 41 Business selector groups (sing-box base uses route rule action: reject for ads instead of an 广告拦截 outbound)
    for gname, members, _ic in BUSINESS_GROUPS_E2:
        if gname == "广告拦截":
            continue
        outbounds.append({
            "type": "selector",
            "tag": gname,
            "outbounds": list(members),
            "default": members[0],
        })

    # 2) 7 Region ·手动 selector groups
    for r in REGIONS_MAIN:
        outbounds.append({
            "type": "selector",
            "tag": f"{r}·手动",
            "outbounds": ["无可用节点"],
        })

    # 3) 5 Jiakuan ·手动 selector groups
    for r in JIAKUAN_REGIONS:
        outbounds.append({
            "type": "selector",
            "tag": f"{r}家宽·手动",
            "outbounds": ["无可用节点"],
        })

    # 4) 7 Region ·故障转移 urltest groups (tolerance 50000 approximates sequential fallback in sing-box)
    for r in REGIONS_MAIN:
        outbounds.append({
            "type": "urltest",
            "tag": f"{r}·故障转移",
            "outbounds": [f"{r}·手动", "无可用节点"],
            "url": "https://www.gstatic.com/generate_204",
            "interval": "480s",
            "tolerance": 30000,
            "idle_timeout": "30m",
        })

    # 5) 5 Jiakuan urltest groups
    for r in JIAKUAN_REGIONS:
        outbounds.append({
            "type": "urltest",
            "tag": f"{r}家宽",
            "outbounds": [f"{r}家宽·手动", "无可用节点"],
            "url": "https://www.gstatic.com/generate_204",
            "interval": "480s",
            "tolerance": 30000,
            "idle_timeout": "30m",
        })

    # 6) 7 Cross-region main urltest groups (reference X·手动 directly; populate_singbox_nodes.py expands [X·手动, *X严筛选节点] per region to avoid nested *URLTest startup race)
    for r in REGIONS_MAIN:
        outbounds.append({
            "type": "urltest",
            "tag": r,
            "outbounds": [f"{x}·手动" for x in cyclic_from(REGIONS_MAIN, r)],
            "url": "https://www.gstatic.com/generate_204",
            "interval": "480s",
            "tolerance": 30000,
            "idle_timeout": "30m",
        })

    # 7) 6 Cross-region no-HK urltest groups
    for r in REGIONS_NO_HK:
        outbounds.append({
            "type": "urltest",
            "tag": f"{r}·无港",
            "outbounds": [f"{x}·手动" for x in cyclic_from(REGIONS_NO_HK, r)],
            "url": "https://www.gstatic.com/generate_204",
            "interval": "480s",
            "tolerance": 30000,
            "idle_timeout": "30m",
        })

    # 8) Internal 境外DNS + DIRECT + 无可用节点 (block)
    outbounds.append({
        "type": "urltest",
        "tag": "境外DNS",
        "outbounds": ["无可用节点"],
        "url": "https://www.gstatic.com/generate_204",
        "interval": "480s",
        "tolerance": 50,
        "idle_timeout": "30m",
    })
    outbounds.append({"type": "direct", "tag": "DIRECT"})
    outbounds.append({"type": "block", "tag": "无可用节点"})

    cfg["outbounds"] = outbounds

    # Update Copilot -> 其他 AI in route.rules
    copilot_replaced = 0
    for rule in cfg["route"]["rules"]:
        if rule.get("outbound") == "Copilot":
            rule["outbound"] = "其他 AI"
            copilot_replaced += 1
    assert copilot_replaced == 2, f"sing-box Copilot rule count mismatch: {copilot_replaced}"

    header = "\n".join([
        "// 家宽版（独立编写版） | 编写者：Antigravity | 日期：2026-12-17",
        f"// 基础底稿：ixxooxo-alt/proxy @ {COMMIT_SHA} — dist/sing-box/sing-box-simple-1.14.json",
        "// 目标版本：sing-box 1.14.x（SFA 等客户端；1.12 差异详见 说明/05-写法调研.md 与 说明/07-和底稿相比改了什么.md）",
        "// 说明：sing-box 原生无远程订阅与正则筛选语法，节点槽位以 block 型“无可用节点”占位（空组阻断不直连），可配合 脚本/populate_singbox_nodes.py 填入节点。",
    ]) + "\n"

    body = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    out_path = os.path.join(OUT_CFG_DIR, "sing-box-jiakuan-1.14.json")
    open(out_path, "w", encoding="utf-8", newline="\n").write(header + body)
    print(f"[OK] Generated {out_path} ({len((header + body).splitlines())} lines, replaced {copilot_replaced} Copilot rules)")


if __name__ == "__main__":
    generate_loon()
    generate_stash()
    generate_mihomo()
    generate_quantumultx()
    generate_singbox()
    print("ALL 5 JIAKUAN CONFIGURATIONS GENERATED SUCCESSFULLY.")
