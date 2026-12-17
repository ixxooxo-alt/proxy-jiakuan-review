# 脚本目录说明与运行方法

> **专业词白话说明**：本目录存放生成五份家宽版配置文件的 Python 脚本、全自动静态校验脚本、sing-box 节点分拣填充脚本，以及使用官方命令行内核（`mihomo v1.19.34` 与 `sing-box v1.14.9`）实际跑完第五节 S1–S14 全部 14 个场景的测试脚本与原始运行记录。

---

## 一、文件清单

| 编号 | 文件名 | 用途说明 |
|---|---|---|
| 1 | `generate_jiakuan.py` | 从提交 `91a0a77b120b77dabaadeb3f374486e4a9336653` 的五份简易版底稿一键生成 `配置/` 下的五份家宽版配置文件 |
| 2 | `populate_singbox_nodes.py` | 将您的 sing-box 节点 JSON 数组按完全相同的地区宽/严正则与四档（普通→家宽→蜂窝→星链）规则填入 `配置/sing-box-jiakuan-1.14.json` |
| 3 | `verify_configs.py` | 对五份配置执行全自动不变量检查（E2 业务组逐项比对、自动组零直连、无港组零香港、图标 URL 全量校验、规则与 DNS 零漂移）并调用官方 `mihomo -t` 与 `sing-box check` 校验语法 |
| 4 | `generate_group_tables.py` | 直接解析 `配置/` 下的五份成品配置，自动生成 `说明/03-组表-<App>.md` 五份完整组表 |
| 5 | `run_kernel_tests.py` | 在本机 `127.0.0.1` 启动第五节 13 条模拟订阅与可控开关的 HTTP 代理节点，驱动官方 `mihomo.exe` 与 `sing-box.exe` 实测 S1–S14 全场景（不改系统代理、不开虚拟网卡） |
| 6 | `mihomo-实测记录.txt` | 官方 `Mihomo Meta v1.19.34` 实际运行 S1–S14 全部 14 个场景的完整输出记录【事实】 |
| 7 | `sing-box-实测记录.txt` | 官方 `sing-box version 1.14.9` 实际运行 S1–S14 全部 14 个场景的完整输出记录【事实】 |

---

## 二、运行环境与运行方法

1. **环境要求**：Python 3.10 及以上（仅使用 Python 标准库，无需 `pip install` 任何第三方包）【事实】。
2. **给 sing-box 填入真实节点（使用 sing-box / SFA 的使用者看这条）**：
   - 把您的节点保存成标准 sing-box 出站数组文件 `my_nodes.json`（格式示例：`[{"type": "ss", "tag": "香港 家宽 01", "server": "...", "server_port": 443, ...}]`）；
   - 在命令行执行：
     ```bash
     python populate_singbox_nodes.py --template ../配置/sing-box-jiakuan-1.14.json --nodes my_nodes.json --output my-singbox-jiakuan.json
     ```
   - 生成的 `my-singbox-jiakuan.json` 即可直接导入 SFA 或 sing-box 使用；您机场没有的地区或家宽组会自动保留 `无可用节点`（`block` 阻断），绝不会直连【事实】。
3. **复现配置生成与官方内核实测（开发者复核用）**：
   - 将仓库 `91a0a77b120b77dabaadeb3f374486e4a9336653` 提交下的底稿放于上级 `ref/` 目录，将官方发布的 `mihomo`（v1.19.34）与 `sing-box`（v1.14.9）可执行文件放于上级 `bin/` 目录后，依次执行：
     ```bash
     python generate_jiakuan.py
     python verify_configs.py
     python run_kernel_tests.py
     ```
