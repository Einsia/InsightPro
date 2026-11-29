# 联网版 Single（Astra S11 联网草稿批次，2026-11-27）

这是 2026-11-27 Astra S11 两组对照中**联网组**（webdraft）实际使用的源码快照。对照组（离线组）用同一套运行时、同一模型和同一 LitGraph 库，只是没有公网出口；两组都是每个领域 5 个独立 run、每个 run 交付 1 张 idea card（Top1），共 38 × 5 = 190 个槽位。

| 项目 | 联网组 | 离线组 |
|---|---|---|
| 生成模型 | `gpt-6-astra` / xhigh | 同左 |
| Codex 窗口 / 压缩阈值 / 单回合预算 | 1,050,000 / 900,000 / 43,200 s | 同左 |
| LitGraph | 经宿主 Unix socket 访问同一冻结库 | 同左 |
| 公网 | 沙箱仍 `--unshare-net`；唯一出口是宿主侧每 run 一个的 HTTPS 代理（`host/web_proxy.py`），每条连接记入 `gate/egress.log` | 无；`web_search.py` 指向冻结本地语料 |
| Prompt | `prompts/generation_api_top1.md`（联网查新为必做步骤） | 对应离线版，差异见 `provenance/prompt_offline_to_web.diff` |
| 检索工具 | `tools/web_search.py`：arXiv / OpenAlex / Crossref / DataCite 检索、`citing` 查后续引用、有界的原文读取 | 差异见 `provenance/web_search_offline_to_web.diff` |

出网代理的规则：只放行 443/80 端口；拒绝模型中转与私有/回环地址（agent 不能直接访问模型 API）；按主机在所有 run 之间统一限速（arXiv API 每次连接间隔 ≥ 3.5 s）；OpenAlex 由宿主侧转发并附加项目 key，key 不进入沙箱。原生产物校验未改动。

## 目录

- `prompts/generation_api_top1.md`：联网组 prompt（原样）。
- `tools/web_search.py`：沙箱内的公开检索工具；只按 2026-11-27 改名把 `IDEAX_*` 环境变量和 User-Agent 改为 InsightPro，其余原样。
- `host/run_astra.py`、`host/runner/`：宿主侧单槽启动器与原生 worker 绑定；`host/web_proxy.py`：出网代理；`host/arxiv_slot.py`：跨进程共享的 arXiv 间隔。
- `provenance/`：与离线组 prompt、检索工具的逐行差异。
- `SOURCE.json`：每个文件的来源路径与 SHA-256（`verbatim` = 逐字节相同，`renamed` = 只改了项目名）。

这是部署源码快照，不是即装即跑的入口：机器路径、模型网关端口、凭据文件位置保持原样，需要按自己的环境重新配置。它不属于 `system/run.py` 的四种可移植配置，`scripts/check_release.py` 只校验文件哈希。
