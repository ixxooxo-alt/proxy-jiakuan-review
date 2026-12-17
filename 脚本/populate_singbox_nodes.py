#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sing-box 家宽版节点自动分拣填充脚本
用途：sing-box 官方配置不内置远程订阅与正则 filter，本脚本按与 Loon/Stash/mihomo 完全一致的
      宽/严地区正则 + 四档（普通→家宽→蜂窝→星链）规则，把节点列表填入 sing-box-jiakuan-1.14.json。
      某个组没有匹配节点时，保留 "无可用节点"（type: block），确保空组绝不直连。
用法：
  python populate_singbox_nodes.py --template ../配置/sing-box-jiakuan-1.14.json --nodes my_nodes.json --output out.json
  （my_nodes.json 为形如 [{"type": "ss", "tag": "香港 01", ...}, ...] 的 sing-box 出站节点数组）
"""

import argparse
import json
import os
import re
from generate_jiakuan import REGIONS_MAIN, REGIONS_NO_HK, JIAKUAN_REGIONS, build_regex, cyclic_from


def strip_jsonc_header(raw_text: str) -> str:
    lines = [l for l in raw_text.splitlines() if not l.lstrip().startswith("//")]
    return "\n".join(lines)


def classify_and_populate(template_cfg: dict, node_outbounds: list) -> dict:
    cfg = json.loads(json.dumps(template_cfg))
    tags = [n["tag"] for n in node_outbounds]

    # Broad & strict tier lists per region
    broad_region_nodes = {}
    strict_region_nodes = {}
    for r in REGIONS_MAIN:
        is_strict = (r != "其他地区")
        b_list = []
        s_list = []
        for t_key in ["NORMAL", "JK", "CELL", "SL"]:
            b_pat = re.compile(build_regex(r, strict=False, tier_key=t_key))
            s_pat = re.compile(build_regex(r, strict=is_strict, tier_key=t_key))
            b_list.extend(tag for tag in tags if b_pat.search(tag))
            s_list.extend(tag for tag in tags if s_pat.search(tag))
        broad_region_nodes[r] = b_list
        strict_region_nodes[r] = s_list

    broad_jk_nodes = {}
    strict_jk_nodes = {}
    for r in JIAKUAN_REGIONS:
        b_list = []
        s_list = []
        for t_key in ["JK", "CELL", "SL"]:
            b_pat = re.compile(build_regex(r, strict=False, tier_key=t_key))
            s_pat = re.compile(build_regex(r, strict=True, tier_key=t_key))
            b_list.extend(tag for tag in tags if b_pat.search(tag))
            s_list.extend(tag for tag in tags if s_pat.search(tag))
        broad_jk_nodes[r] = b_list
        strict_jk_nodes[r] = s_list

    # 境外DNS: 6 strict regions (excluding 其他地区)
    dns_nodes = []
    for r in REGIONS_MAIN:
        if r == "其他地区":
            continue
        for tag in strict_region_nodes[r]:
            if tag not in dns_nodes:
                dns_nodes.append(tag)

    for ob in cfg["outbounds"]:
        tag = ob.get("tag", "")
        if tag.endswith("家宽·手动"):
            r = tag[: -len("家宽·手动")]
            ob["outbounds"] = broad_jk_nodes[r] if broad_jk_nodes[r] else ["无可用节点"]
        elif tag.endswith("·手动"):
            r = tag[: -len("·手动")]
            if r in broad_region_nodes:
                ob["outbounds"] = broad_region_nodes[r] if broad_region_nodes[r] else ["无可用节点"]
        elif tag.endswith("·故障转移"):
            r = tag[: -len("·故障转移")]
            if r in strict_region_nodes:
                nodes = strict_region_nodes[r]
                ob["outbounds"] = [f"{r}·手动"] + (nodes if nodes else ["无可用节点"])
        elif tag.endswith("家宽") and tag[: -len("家宽")] in JIAKUAN_REGIONS:
            r = tag[: -len("家宽")]
            nodes = strict_jk_nodes[r]
            ob["outbounds"] = [f"{r}家宽·手动"] + (nodes if nodes else ["无可用节点"])
        elif tag in REGIONS_MAIN:
            # Flatten [地区·手动, *该地区四档严筛选节点] in cyclic order to avoid sing-box nested *URLTest checking.Swap(true) race (urltest.go#L404,470)
            flat = []
            for x in cyclic_from(REGIONS_MAIN, tag):
                flat.append(f"{x}·手动")
                for n_tag in strict_region_nodes[x]:
                    if n_tag not in flat:
                        flat.append(n_tag)
            ob["outbounds"] = flat
        elif tag.endswith("·无港") and tag[: -len("·无港")] in REGIONS_NO_HK:
            r = tag[: -len("·无港")]
            flat = []
            for x in cyclic_from(REGIONS_NO_HK, r):
                flat.append(f"{x}·手动")
                for n_tag in strict_region_nodes[x]:
                    if n_tag not in flat:
                        flat.append(n_tag)
            ob["outbounds"] = flat
        elif tag == "境外DNS":
            ob["outbounds"] = dns_nodes if dns_nodes else ["无可用节点"]

    # Append actual node outbound definitions before DIRECT / 无可用节点
    cfg["outbounds"].extend(node_outbounds)
    return cfg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True)
    ap.add_argument("--nodes", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    tpl_text = open(args.template, "r", encoding="utf-8").read()
    tpl = json.loads(strip_jsonc_header(tpl_text))
    nodes = json.load(open(args.nodes, "r", encoding="utf-8"))
    out_cfg = classify_and_populate(tpl, nodes)
    open(args.output, "w", encoding="utf-8", newline="\n").write(
        json.dumps(out_cfg, ensure_ascii=False, indent=2) + "\n"
    )
    print(f"[OK] Wrote populated sing-box config to {args.output} ({len(nodes)} nodes)")


if __name__ == "__main__":
    main()
