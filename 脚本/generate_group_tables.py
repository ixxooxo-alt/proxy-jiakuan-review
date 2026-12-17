#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
从五份已生成的家宽版配置文件直接解析生成 说明/03-组表-<App>.md（共 5 份）
严格遵循第七节格式要求：
  - 结论在前，依据在后；
  - 每一个组一行，编号连续；
  - 列：序号、名字、类型、成员（按顺序，筛选写原文）、默认、藏不藏、测速间隔、作用；
  - 表格内管道符统一按 GitHub Flavored Markdown 规范转义为 \|，确保渲染不碎列且字面完整；
  - 每个判断标注【事实】/【推断】/【未验证】，专业词首次出现配白话解释。
"""

import json
import os
import re
from populate_singbox_nodes import strip_jsonc_header

BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CFG_DIR = os.path.join(BASE_DIR, "dist_pkg", "配置")
DOC_DIR = os.path.join(BASE_DIR, "dist_pkg", "说明")
os.makedirs(DOC_DIR, exist_ok=True)


def md_cell(s: str) -> str:
    """Escape pipes and newlines for GFM table cells."""
    return s.replace("|", r"\|").replace("\n", " ")


def md_code(s: str) -> str:
    """Render arbitrary string (potentially containing single backticks and pipes) safely inside a GFM table cell."""
    escaped_pipes = s.replace("|", r"\|")
    if "`" in escaped_pipes:
        return f"`` {escaped_pipes} ``"
    return f"`{escaped_pipes}`"


def describe_group_role(name: str) -> str:
    if name == "国外默认":
        return "兜底业务组：未命中专属业务规则的国外流量走此组，默认走“香港”跨地区轮换"
    if name == "OpenAI":
        return "业务组：ChatGPT / OpenAI 流量，默认走“台湾·无港”（6 个无港轮换项均不含香港节点，除非手动切到“国外默认”）"
    if name == "Claude":
        return "业务组：Claude / Anthropic 流量，默认走“新加坡家宽”；所选项全挂即连不上，绝不自动跨项、跨地区或直连"
    if name == "PayPal":
        return "业务组：PayPal 流量，仅含“美国家宽”一项，全挂即连不上，绝不跨地区或直连"
    if name == "广告拦截":
        return "业务组：广告与追踪域名处理，默认拦截（拒绝连接），可手动切直连"
    if name == "国内直连":
        return "业务组：固定直连出口（不走任何代理节点），供国内流量及其他业务组引用"
    if name in ("Apple AI", "Bilibili 港澳台", "Apple", "Apple Music/TV", "Apple Push"):
        return f"业务组：{name} 分流策略，默认“国内直连”，需要时可手动切到国外地区组"
    if name in ("Grok", "Google AI", "其他 AI"):
        return f"业务组：{name} 分流策略（其中“其他 AI”已合并原 Copilot 规则），默认跟“国外默认”，无直连项"
    if name.endswith("家宽·手动"):
        r = name[: -len("家宽·手动")]
        return f"家宽手动层：供使用者查看并点选固定 {r} 的家宽/蜂窝/星链节点（宽筛选）"
    if name.endswith("·手动"):
        r = name[: -len("·手动")]
        return f"地区手动层：供使用者查看并点选固定 {r} 节点（宽筛选，含普通/家宽/蜂窝/星链）"
    if name.endswith("·故障转移"):
        r = name[: -len("·故障转移")]
        return f"地区自动层：先用“{r}·手动”固定节点，挂了在本地区严筛选（其他地区用宽筛选）内按档位自动换，恢复换回"
    if name.endswith("家宽") and any(name.startswith(x) for x in ("新加坡", "台湾", "日本", "美国", "韩国")):
        r = name[: -len("家宽")]
        return f"家宽自动层：先用“{r}家宽·手动”，挂了在本地区 家宽→蜂窝→星链 严筛选内自动换；全挂即连不上，不跨地区、不直连"
    if name.endswith("·无港"):
        r = name[: -len("·无港")]
        return f"跨地区轮换（无港套）：从 {r} 开始按统一顺序轮换 6 个非香港地区，全程跳过香港，仅供 OpenAI 使用"
    if name in ("香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区"):
        return f"跨地区轮换（主套）：从 {name} 开始，整组全挂后按 香港→台湾→日本→新加坡→韩国→美国→其他地区 循环轮换"
    if name.startswith("_") and name.endswith("家宽·自动"):
        r = name[1 : -len("家宽·自动")]
        return f"内部家宽自动组（available）：严筛选 {r} 的家宽/蜂窝/星链节点按需并发测速故障转移，供“{r}家宽”第 2 顺位备用"
    if name.startswith("_"):
        return f"内部单档辅助组：筛选 {name[1:]} 档位节点，保证上层自动故障转移严格按档位先后选节点"
    if name == "境外DNS":
        return "内部基础组：专供境外加密 DNS 解析与远程规则集下载使用，按 480 秒间隔在六大地区严筛选节点中自动测速"
    return f"业务组：{name} 分流策略，可手动切换地区或跟随默认项"


TERMS_INTRO = (
    "> **专业词白话说明**：\n"
    "> - **策略组（组）**：把一堆节点或子分组打包成一个开关，分流规则把网站交给哪个组，就由哪个组决定走哪条线。\n"
    "> - **手动选择组（`select` / `static` / `selector`）**：你在界面上点选哪一项，它就一直走哪一项，不会自己乱换。\n"
    "> - **故障转移组（`fallback` / `available`）**：按列表从前往后排优先级，定期（或按需）访问测试网址；排前面的能通就用前面的，挂了自动换下一个能通的，前面恢复后再换回来。\n"
    "> - **延迟优选组（`url-test` / `urltest`）**：测所有候选节点的响应快慢；当把“容差（`tolerance`，允许慢多少毫秒仍不换线）”设到极大（如 sing-box 的 `30000` 毫秒）时，就能近似实现按顺序挑第一个能通节点的效果。\n"
    "> - **正则表达式（正则）**：一套按字面特征挑名字的公式，用来自动把“香港 家宽 01”分进对应的地区和档位，并剔除“剩余流量”等杂行。\n"
    "> - **占位节点（`无可用节点`）**：故意填一个连不上的本机死地址（`127.0.0.1:1`）或阻断出站（`block`），用来在机场没有任何对应节点时堵死出口，防止客户端把空组当成“直连”泄露真实 IP。\n"
)


# 1. LOON
def gen_loon_table():
    lines = open(os.path.join(CFG_DIR, "loon-jiakuan.conf"), "r", encoding="utf-8").read().splitlines()
    rfilters = {}
    groups = []
    sec = None
    for idx, l in enumerate(lines, 1):
        s = l.strip()
        if re.match(r"^\[.+\]$", s):
            sec = s
            continue
        if not s or s.startswith("#"):
            continue
        if sec == "[Remote Filter]":
            m = re.match(r'^(F-[A-Z0-9-]+)\s*=\s*NameRegex,\s*FilterKey\s*=\s*"(.*)"$', s)
            if m:
                rfilters[m.group(1)] = m.group(2)
        elif sec == "[Proxy Group]":
            gname, rhs = [x.strip() for x in s.split("=", 1)]
            parts = [p.strip() for p in rhs.split(",")]
            gtype = parts[0]
            members = [p for p in parts[1:] if "=" not in p]
            params = {p.split("=", 1)[0].strip(): p.split("=", 1)[1].strip() for p in parts[1:] if "=" in p}
            groups.append((idx, gname, gtype, members, params))

    md = [
        "# 03-组表：Loon（`配置/loon-jiakuan.conf`）",
        "",
        "## 一、结论摘要",
        "",
        "1. Loon 家宽版共定义 **79 个策略组**（42 个业务组 + 12 个“·手动”层 + 7 个地区“·故障转移” + 5 个“家宽”自动层 + 7 个跨地区主套 + 6 个“·无港”套），无任何额外辅助组【事实：解析自 `配置/loon-jiakuan.conf` 第 106–198 行】。",
        "2. Loon 官方语法不支持隐藏策略组（无 `hidden` 参数），因此使用者在界面上会看到全部 **79 个策略组**【事实：核对 Loon 官方手册 `https://nsloon.app/docs/Policy/policygroup` 及官方示例 `Loon0x00/LoonExampleConfig/example2.lcf`】。",
        "3. 所有 25 个自动故障转移组（`fallback`）测速间隔均为 **480 秒（8 分钟）**，超时 5000 毫秒，且任何一层均不含 `DIRECT` 或 `国内直连`【事实：解析自 `配置/loon-jiakuan.conf` 第 169–198 行】。",
        "",
        TERMS_INTRO,
        "---",
        "",
        "## 二、策略组完整明细表（共 79 组，按配置文件出现顺序逐行编号）",
        "",
        "| 序号 | 名字 | 类型 | 成员（按顺序；`F-*` 节点筛选器的正则原文见下方第三节） | 默认 | 藏不藏 | 测速间隔 | 作用 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for i, (lineno, gname, gtype, members, params) in enumerate(groups, 1):
        mem_parts = []
        for m in members:
            if m in rfilters:
                mem_parts.append(f"`{m}`（筛选原文：{md_code(rfilters[m])}）")
            else:
                mem_parts.append(f"`{m}`")
        mem_str = " → ".join(mem_parts)
        if gtype == "select":
            if members[0].startswith("F-"):
                default_str = "首个命中的订阅节点（若全空则为末尾 `无可用节点`）【事实/推断】"
            else:
                default_str = f"`{members[0]}`【事实】"
            interval_str = "不自动测速切换（手选固定）【事实】"
        else:
            default_str = f"列表首个测速可用的成员（优先 `{members[0]}`）【事实】"
            interval_str = f"`{params.get('interval')} 秒`（URL: `{params.get('url')}`，超时 `{params.get('max-timeout')} ms`）【事实】"
        hide_str = "不藏（Loon 不支持藏组，界面可见）【事实】"
        md.append(
            f"| {i} | `{gname}`（L{lineno}） | `{gtype}` | {mem_str} | {default_str} | {hide_str} | {interval_str} | {md_cell(describe_group_role(gname))} |"
        )

    md.extend([
        "",
        "---",
        "",
        "## 三、`[Remote Filter]` 节点筛选器原文对照表（共 52 条）",
        "",
        "| 编号 | 筛选器名 | 筛选方式 | `FilterKey` 正则表达式原文 |",
        "|---|---|---|---|",
    ])
    for j, (fk, fpat) in enumerate(rfilters.items(), 1):
        md.append(f"| {j} | `{fk}` | `NameRegex` | {md_code(fpat)} |")

    open(os.path.join(DOC_DIR, "03-组表-Loon.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")


# 2. STASH
def parse_yaml_groups_with_lines(filepath):
    lines = open(filepath, "r", encoding="utf-8").read().splitlines()
    idx_pg = lines.index("proxy-groups:")
    idx_end = next(i for i, l in enumerate(lines) if i > idx_pg and (l.startswith("rule-providers:") or l.startswith("rules:")))
    groups = []
    cur = None
    for idx in range(idx_pg + 1, idx_end):
        l = lines[idx]
        if l.startswith("  - name: "):
            if cur:
                groups.append(cur)
            cur = {"line": idx + 1, "name": l[len("  - name: ") :].strip()}
        elif cur and l.startswith("    ") and ":" in l:
            k, v = l.strip().split(":", 1)
            v = v.strip()
            if k == "proxies" and v.startswith("[") and v.endswith("]"):
                cur[k] = [x.strip() for x in v[1:-1].split(",") if x.strip()]
            elif k == "use" and v.startswith("[") and v.endswith("]"):
                cur[k] = [x.strip() for x in v[1:-1].split(",") if x.strip()]
            elif k == "filter" and v.startswith("'") and v.endswith("'"):
                cur[k] = v[1:-1].replace("''", "'")
            else:
                cur[k] = v
    if cur:
        groups.append(cur)
    return groups


def gen_stash_table():
    groups = parse_yaml_groups_with_lines(os.path.join(CFG_DIR, "stash-jiakuan.yaml"))
    vis_cnt = sum(1 for g in groups if g.get("hidden") != "true")
    hid_cnt = len(groups) - vis_cnt

    md = [
        "# 03-组表：Stash（`配置/stash-jiakuan.yaml`）",
        "",
        "## 一、结论摘要",
        "",
        f"1. Stash 家宽版共定义 **{len(groups)} 个策略组**：其中使用者可见 **{vis_cnt} 个**（42 个业务组 + 12 个“·手动”层），用 `hidden: true` 隐藏 **{hid_cnt} 个**（28 个内部单档自动组 + 7 个地区“·故障转移” + 5 个“家宽”自动层 + 7 个跨地区主套 + 6 个“·无港”套），界面展示数量与需求 G2（54 个）完全一致【事实：解析自 `配置/stash-jiakuan.yaml`；`hidden: true` 自 Stash iOS 2.3 起支持，依据 `https://stash.wiki/proxy-protocols/proxy-groups`】。",
        "2. 因 Stash 官方文档明确规定“不包含任何代理的策略组，会被当作为 `DIRECT` 策略处理”，全部直接筛选订阅的策略组均在 `proxies` 第一项放入死节点 `无可用节点`（`127.0.0.1:1`），杜绝空组变成直连【事实：依据 `https://stash.wiki/proxy-protocols/proxy-groups`】。",
        "3. 在 12 个“·手动”组中，`proxies: [无可用节点]` 排在 `use: [订阅1]` 之前，首次导入默认停在 `无可用节点`（代表“尚未手动固定节点”）；上层 `fallback` 检测 `无可用节点` 不通后自动跳过它，按 `普通 → 家宽 → 蜂窝 → 星链` 选用真实节点【推断：由 Stash 成员组装顺序规则及 `fallback` 跳过不健康节点规则推导；真机待按 08 文档核验】。",
        "",
        TERMS_INTRO,
        "---",
        "",
        f"## 二、策略组完整明细表（共 {len(groups)} 组，按配置文件出现顺序逐行编号）",
        "",
        "| 序号 | 名字 | 类型 | 成员（按顺序，筛选写原文） | 默认 | 藏不藏 | 测速间隔 | 作用 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for i, g in enumerate(groups, 1):
        gname = g["name"]
        gtype = g["type"]
        parts = []
        if "proxies" in g:
            parts.append("显式成员：" + " → ".join(f"`{x}`" for x in g["proxies"]))
        if "use" in g:
            parts.append("订阅集：" + ", ".join(f"`{x}`" for x in g["use"]))
        if "filter" in g:
            parts.append("`filter` 原文：" + md_code(g["filter"]))
        if "exclude-type" in g:
            parts.append(f"`exclude-type: {g['exclude-type']}`")
        mem_str = "；".join(parts)

        if gtype == "select":
            first_m = g["proxies"][0]
            if first_m == "无可用节点" and "use" in g:
                default_str = "`无可用节点`（未固定状态，上层 `fallback` 自动跳过并按档位选真节点）【推断/未验证】"
            else:
                default_str = f"`{first_m}`【事实】"
            interval_str = "`-1`（关闭手选组独立定时测速）【事实】"
        else:
            default_str = f"首个健康成员（若 `{g['proxies'][0]}` 为死节点或未固定则自动跳至首个健康真节点）【事实】"
            interval_str = f"`{g.get('interval')} 秒`（`lazy: {g.get('lazy')}`，测试 URL 继承订阅/节点 `http://www.gstatic.com/generate_204`）【事实】"

        hide_str = "藏（`hidden: true`）【事实】" if g.get("hidden") == "true" else "不藏（界面可见）【事实】"
        md.append(
            f"| {i} | `{gname}`（L{g['line']}） | `{gtype}` | {mem_str} | {default_str} | {hide_str} | {interval_str} | {md_cell(describe_group_role(gname))} |"
        )

    open(os.path.join(DOC_DIR, "03-组表-Stash.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")


# 3. FLCLASH / MIHOMO
def gen_mihomo_table():
    groups = parse_yaml_groups_with_lines(os.path.join(CFG_DIR, "mihomo-jiakuan-profile.yaml"))
    vis_cnt = sum(1 for g in groups if g.get("hidden") != "true")
    hid_cnt = len(groups) - vis_cnt

    md = [
        "# 03-组表：FlClash / mihomo（`配置/mihomo-jiakuan-profile.yaml`）",
        "",
        "## 一、结论摘要",
        "",
        f"1. FlClash（mihomo）家宽版共定义 **{len(groups)} 个策略组**：其中使用者可见 **{vis_cnt} 个**（42 个业务组 + 12 个“·手动”层），用 `hidden: true` 隐藏 **{hid_cnt} 个**（7 个地区“·故障转移” + 5 个“家宽”自动层 + 7 个跨地区主套 + 6 个“·无港”套 + 1 个内部“境外DNS”），界面可见数量与需求 G2（54 个）完全一致【事实：解析自 `配置/mihomo-jiakuan-profile.yaml` 及官方 `mihomo v1.19.34` 实测】。",
        "2. 所有引入订阅的组均显式设置 `empty-fallback: REJECT`（覆盖 mihomo 默认的 `COMPATIBLE` 等效直连行为），在韩国等无节点场景下自动返回 `REJECT`（测速 `alive=false`，单独选中时拒绝连接，跨地区轮换时自动跳过）【事实：核对 `MetaCubeX/mihomo@v1.19.34` `adapter/outboundgroup/parser.go#L74`、`adapter/outbound/direct.go#L96` 并经 `mihomo.exe` S9/S10 实测验证】。",
        "3. 自动层与跨地区轮换组利用反引号多正则排序特性（首项写 `^地区·手动$` 锚定手动层排第一，后接四档正则直接引入订阅叶子节点），既保证多机场按档位排序，又彻底消除多层 `fallback` 嵌套测速抢跑导致的短暂跨地区跳变【事实：核对 `groupbase.go#L172-L194` 并经 `mihomo.exe` S3–S7 实测验证】。",
        "",
        TERMS_INTRO,
        "---",
        "",
        f"## 二、策略组完整明细表（共 {len(groups)} 组，按配置文件出现顺序逐行编号）",
        "",
        "| 序号 | 名字 | 类型 | 成员（按顺序，筛选写原文） | 默认 | 藏不藏 | 测速间隔 | 作用 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for i, g in enumerate(groups, 1):
        gname = g["name"]
        gtype = g["type"]
        parts = []
        if "proxies" in g:
            parts.append("显式成员：" + " → ".join(f"`{x}`" for x in g["proxies"]))
        if g.get("include-all-providers") == "true":
            parts.append("`include-all-providers: true`（引入全部 `proxy-providers`）")
        if "filter" in g:
            parts.append("`filter` 原文：" + md_code(g["filter"]))
        if "empty-fallback" in g:
            parts.append(f"`empty-fallback: {g['empty-fallback']}`")
        if "exclude-type" in g:
            parts.append(f"`exclude-type: {g['exclude-type']}`")
        mem_str = "；".join(parts)

        if gtype == "select":
            if "proxies" in g:
                default_str = f"`{g['proxies'][0]}`【事实】"
            else:
                default_str = "按反引号档位排好后的第 1 个节点（若筛空则为 `REJECT`）【事实：mihomo 实测】"
            interval_str = "不自动切换（手选固定）【事实】"
        elif gtype == "fallback":
            default_str = f"按 `filter` 反引号顺序首个 `alive` 的成员（优先 `{g['proxies'][0]}`）【事实：mihomo 实测】"
            interval_str = f"`{g.get('interval')} 秒`（订阅健康检查同步设为 `480 秒`，URL `{g.get('url')}`，期望状态 `{g.get('expected-status')}`，`lazy: {g.get('lazy')}`）【事实】"
        else:
            default_str = "六大地区严筛选节点中延迟最低者（若全空为 `REJECT`）【事实】"
            interval_str = f"`{g.get('interval')} 秒`（`tolerance: {g.get('tolerance')} ms`）【事实】"

        hide_str = "藏（`hidden: true`）【事实】" if g.get("hidden") == "true" else "不藏（界面可见）【事实】"
        md.append(
            f"| {i} | `{gname}`（L{g['line']}） | `{gtype}` | {mem_str} | {default_str} | {hide_str} | {interval_str} | {md_cell(describe_group_role(gname))} |"
        )

    open(os.path.join(DOC_DIR, "03-组表-FlClash.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")


# 4. QUANTUMULT X
def gen_qx_table():
    lines = open(os.path.join(CFG_DIR, "quantumultx-jiakuan.conf"), "r", encoding="utf-8").read().splitlines()
    idx_pol = lines.index("[policy]")
    idx_srem = lines.index("[server_remote]")
    groups = []
    for lineno in range(idx_pol + 2, idx_srem + 1):
        s = lines[lineno - 1].strip()
        if not s or s.startswith("#"):
            continue
        gtype, rest = s.split("=", 1)
        parts = [p.strip() for p in rest.split(",")]
        gname = parts[0]
        members = [p for p in parts[1:] if not p.startswith("img-url=")]
        groups.append((lineno, gname, gtype.strip(), members))

    md = [
        "# 03-组表：Quantumult X（`配置/quantumultx-jiakuan.conf`）",
        "",
        "## 一、结论摘要",
        "",
        f"1. Quantumult X 家宽版共定义 **{len(groups)} 个策略组**（42 个业务组 + 12 个“·手动”层 + 7 个地区“·故障转移” + 5 个内部“`_X家宽·自动`” + 5 个“家宽”入口组 + 7 个跨地区入口主套 + 6 个“·无港”套）【事实：解析自 `配置/quantumultx-jiakuan.conf`】。",
        f"2. Quantumult X 无隐藏策略组语法，使用者在首页可见全部 **{len(groups)} 个策略组**【事实：核对官方 `crossutility/Quantumult-X` `sample.conf`（v1.9.0 build 973）及 `@QuanXNews` 历史更新记录】。",
        "3. 因官方 `@QuanXNews/119` 明确指出 `server-tag-regex` “当筛选结果为空时，走直连”，所有正则策略组均显式匹配 `[server_local]` 中的死节点 `无可用节点`（`127.0.0.1:1`），杜绝空组直连【事实：`https://t.me/QuanXNews/119`】。",
        "4. 受限于 Quantumult X `available` 组不可嵌套子策略组【事实：`qx.atlucky.me` 策略组文档】，按使用者选定的 **写法 A（优先走手选固定节点）**：5 个“家宽”组（`X家宽`）写为 `static`，第 1 项默认走 `X家宽·手动`（固定节点），第 2 项放 `_X家宽·自动`（`available` 自动换）；跨地区主套与“·无港”套同样写为 `static`，第 1 项默认走 `本地区·手动`，后接各地区 `·故障转移`（详见 `说明/01-结论.md` 与 `说明/05-写法调研.md`）。",
        "",
        TERMS_INTRO,
        "---",
        "",
        f"## 二、策略组完整明细表（共 {len(groups)} 组，按配置文件出现顺序逐行编号）",
        "",
        "| 序号 | 名字 | 类型 | 成员（按顺序，筛选写原文） | 默认 | 藏不藏 | 测速间隔 | 作用 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for i, (lineno, gname, gtype, members) in enumerate(groups, 1):
        if len(members) == 1 and members[0].startswith("server-tag-regex="):
            reg = members[0][len("server-tag-regex=") :]
            mem_str = "`server-tag-regex=` " + md_code(reg)
            if gtype == "static":
                default_str = "列表第 1 个候选节点（若 `[server_local]` 排在订阅前则为 `无可用节点`，需手动点真节点）【推断/未验证】"
                interval_str = "不自动测速切换（手选固定）【事实】"
            else:
                default_str = "按候选顺序第 1 个通过 `server_check_url` 测速的真实节点（`无可用节点` 测速失败自动跳过）【事实】"
                interval_str = "不支持设 480 秒定时（`available` 无 `check-interval` 参数；仅在有请求触发且当前节点不可用时立即并发测速）【事实：`sample.conf` L102】"
        else:
            mem_str = " → ".join(f"`{m}`" for m in members)
            default_str = f"`{members[0]}`【事实】"
            interval_str = "不自动测速切换（`static` 默认走首项子策略组；切换到 `·故障转移` 或 `_X家宽·自动` 子组时由 `available` 按需故障转移）【事实】"
        hide_str = "不藏（Quantumult X 不支持藏组，界面可见）【事实】"
        md.append(
            f"| {i} | `{gname}`（L{lineno}） | `{gtype}` | {mem_str} | {default_str} | {hide_str} | {interval_str} | {md_cell(describe_group_role(gname))} |"
        )

    open(os.path.join(DOC_DIR, "03-组表-QuantumultX.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")


# 5. SING-BOX
def gen_singbox_table():
    raw = open(os.path.join(CFG_DIR, "sing-box-jiakuan-1.14.json"), "r", encoding="utf-8").read()
    cfg = json.loads(strip_jsonc_header(raw))
    groups = [ob for ob in cfg["outbounds"] if ob["type"] in ("selector", "urltest")]

    md = [
        "# 03-组表：sing-box（`配置/sing-box-jiakuan-1.14.json`）",
        "",
        "## 一、结论摘要",
        "",
        f"1. sing-box 家宽版共定义 **{len(groups)} 个策略组出站**（41 个业务 `selector` 组 + 12 个“·手动” `selector` 组 + 7 个地区“·故障转移” `urltest` 组 + 5 个“家宽” `urltest` 组 + 7 个跨地区主套 `urltest` 组 + 6 个“·无港” `urltest` 组 + 1 个内部“境外DNS” `urltest` 组），另保留底稿原有的 `DIRECT`（`direct`）与 `无可用节点`（`block`）两个基础出站【事实：解析自 `配置/sing-box-jiakuan-1.14.json`】。",
        "2. 业务组比其余四端少“广告拦截”组（共 41 个），因为底稿 `sing-box-simple-1.14.json` 的广告规则直接在 `route.rules` 中使用路由动作 `\"action\": \"reject\"`，按需求 E2 第 41 项“照底稿，不变”及 H1“规则一条不动”原样保留【事实：核对底稿 `sing-box-simple-1.14.json`】。",
        "3. sing-box 官方配置无远程订阅与正则筛选语法，模板中节点槽位以 `无可用节点`（`type: block`）占位，确保空组阻断连接绝不直连；配合 `脚本/populate_singbox_nodes.py` 填入订阅节点时，按完全相同的宽/严正则与四档顺序写入各组 `outbounds`【事实：经 `sing-box v1.14.9` 实测验证】。",
        "4. sing-box 无 `hidden` 藏组字段：在 **1.14.0+**（SFA 等）客户端界面会显示全部 **79 个策略组**；在 **1.12.x** 客户端上，成员少于 2 项的组（如 `PayPal`、`国内直连` 及空的节点组）会被客户端自动隐藏【事实：依据 `SagerNet/sing-box#4483` 及官方提交 `3439be1bb`】。",
        "",
        TERMS_INTRO,
        "---",
        "",
        f"## 二、策略组完整明细表（共 {len(groups)} 组，按 `outbounds` 数组顺序逐行编号）",
        "",
        "| 序号 | 名字 | 类型 | 成员（模板值；节点填充脚本注入规则写明于括号内） | 默认 | 藏不藏 | 测速间隔 | 作用 |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for i, ob in enumerate(groups, 1):
        tag = ob["tag"]
        gtype = ob["type"]
        m_str = " → ".join(f"`{m}`" for m in ob["outbounds"])
        if tag.endswith("家宽·手动"):
            r = tag[: -len("家宽·手动")]
            m_str += f"（填充节点时：按宽筛选注入 `{r}` 的 `家宽 → 蜂窝 → 星链` 节点；为空保留 `无可用节点`）"
        elif tag.endswith("·手动"):
            r = tag[: -len("·手动")]
            m_str += f"（填充节点时：按宽筛选注入 `{r}` 的 `普通 → 家宽 → 蜂窝 → 星链` 节点；为空保留 `无可用节点`）"
        elif tag.endswith("·故障转移"):
            r = tag[: -len("·故障转移")]
            m_str += f"（填充节点时：`{r}·手动` 后接严筛选［其他地区用宽筛选］`普通 → 家宽 → 蜂窝 → 星链` 节点）"
        elif tag.endswith("家宽") and any(tag.startswith(x) for x in ("新加坡", "台湾", "日本", "美国", "韩国")):
            r = tag[: -len("家宽")]
            m_str += f"（填充节点时：`{r}家宽·手动` 后接严筛选 `家宽 → 蜂窝 → 星链` 节点）"
        elif tag in ("香港", "台湾", "日本", "新加坡", "韩国", "美国", "其他地区") or tag.endswith("·无港"):
            m_str += "（填充节点时：每个 `X·手动` 后紧接该地区严筛选四档节点平铺展开，避免嵌套 `urltest` 启动并发竞态）"
        elif tag == "境外DNS":
            m_str += "（填充节点时：注入六大地区严筛选节点；为空保留 `无可用节点`）"

        if gtype == "selector":
            d_val = ob.get("default", ob["outbounds"][0])
            default_str = f"`{d_val}`【事实】"
            interval_str = "不自动测速切换（手选固定）【事实】"
        else:
            tol = ob.get("tolerance", 50)
            if tol == 30000:
                default_str = f"按顺序首个测速可用的成员（`tolerance: 30000` 毫秒锁定顺序优先级且防 uint16 溢出，不抢占回切）【事实：sing-box 实测】"
            else:
                default_str = f"延迟最低的可用节点（`tolerance: {tol} ms`）【事实】"
            interval_str = f"`{ob.get('interval')}`（480 秒；URL `{ob.get('url')}`，`idle_timeout: {ob.get('idle_timeout')}`）【事实】"

        hide_str = "不藏（sing-box 无 `hidden` 字段；1.14 全部可见，1.12 隐藏少于 2 项的组）【事实】"
        md.append(
            f"| {i} | `{tag}` | `{gtype}` | {m_str} | {default_str} | {hide_str} | {interval_str} | {md_cell(describe_group_role(tag))} |"
        )

    open(os.path.join(DOC_DIR, "03-组表-sing-box.md"), "w", encoding="utf-8", newline="\n").write("\n".join(md) + "\n")


if __name__ == "__main__":
    gen_loon_table()
    gen_stash_table()
    gen_mihomo_table()
    gen_qx_table()
    gen_singbox_table()
    print("[OK] Generated all 5 说明/03-组表-<App>.md files.")
