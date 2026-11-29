# InsightPro

论文：*InsightPro: Condensed Domain Knowledge as a First Step toward Autonomous Research* · 主页：<https://lab.einsia.ai/insightpro> · 数据集：[Einsia/LitGraph](https://huggingface.co/datasets/Einsia/LitGraph) · Demo：<https://litgraph-api.xiaoaojianghu.fun>

LitGraph 驱动的研究 idea 生成系统及评测代码。此仓库整理了当前使用的 **Single Full / Single API、Multi Full / Multi API、IdeaScientist、CoI**，包含原始 prompt、38 个领域任务、生成流程、Research Blueprint 写作阶段，以及 **Generation、Reconstruction、IS** 三类评测，均分别报告 GPT 和 Claude 分数。

## 目录

| 路径 | 内容 |
|---|---|
| `system/single-full/` | 单个独立研究者；完整领域 insights/problems + LitGraph API + 联网 |
| `system/single-api/` | 单个独立研究者；自主检索 LitGraph，联网可选，不预注入领域材料 |
| `system/multi-full/` | 6 位 Full 作者，每人 5 个候选；讨论 → 修订一轮 → 独立选 Top5 |
| `system/multi-api/` | 相同协作流程；作者使用 API 访问方式 |
| `system/runtime/` | 共享原生执行、阶段检查、失败重试、来源验证及 Blueprint 写作 |
| `system/baselines/` | 当前七套离线 AR baseline 的原生适配、共享模型桥、恢复与评分源码 |
| `system/single-api-web/` | 联网版 Single：2026-11-27 Astra S11 联网草稿批次的 prompt、`web_search.py` 与出网代理源码快照 |
| `baselines/ideascientist/` | IdeaScientist 原生多角色流程与适配源码 |
| `baselines/coi/` | CoI 论文链、查新及内部审阅流程与适配源码 |
| `benchmarks/generation/` | Generation：C（贡献）、N（新颖性）、S（论证可靠性）、I（重要性）；原 Reviewer 与 Interesting 源码保留 |
| `benchmarks/reconstruction/` | Reconstruction：历史贡献重建的等级、方向与机制命中；69 个目标论文、58 个任务、37 个领域；Founder 任务、答案及评分源码保留 |
| `benchmarks/is/` | IS：六维质量、文献新颖性及结构迁移；IdeaScientist 原始 rubric 与源码保留 |
| `benchmarks/evaluate.py` | 三类评测的统一入口与 GPT / Claude 独立报告 |
| `benchmarks/reviewer/web_evidence_v1/` | 联网证据版 C/I/S 评审（web-evidence-v1）：离线原始论文库之上加有界的公开检索 |
| `data/` | 38 个领域定义及 Full 使用的 7,641 条领域材料快照 |
| `provenance/` | 源文件与发布文件的校验信息 |

Multi 的讨论和修订合为一轮。Top1 取外部评审之前 selector 选择的第一名，不根据裁判分数事后择优。每个系统每域交付五张完整 idea card；可再运行 Blueprint 阶段。

## 直接复制 Prompt 使用

[中文 Single API Prompt](docs/single_api_copyable_zh.md) 已填入公开 LitGraph 地址。只需修改“领域”一行，即可交给支持联网 HTTP 请求的 agent；无需下载数据库或安装本仓库的专用脚本。它按需检索领域材料，保留六种探索视角、前作核查和五条完整 idea 的交付要求。

当前 LitGraph 公开只读入口：<https://kevin-wake-stuffed-anti.trycloudflare.com>，无需 LitGraph API key。[接口说明](https://kevin-wake-stuffed-anti.trycloudflare.com/llms.txt) 可直接提供给 agent。该入口于 2026-11-12 验证可用，使用临时隧道域名，后续可能变化；模型调用仍由使用者自己的 agent 环境提供。

该复制版仅适配直接 HTTP 调用、领域填写和输出目录；实验使用的原始 prompt 保留在 `system/single-api/prompts/generation.md`，没有替换其内容或哈希。完整领域预加载版见 [英文 Full Prompt](docs/single_full_copyable_en.txt)，使用 Full 时仍须提供对应领域的完整材料。

## Demo

<https://litgraph-api.xiaoaojianghu.fun>

## 当前离线 AR baselines

[七套 baseline 源码](system/baselines/README.md)包括 AutoResearchClaw、Dr. Claw、ResearchAgent、CycleResearcher、SciAgents、DeepScientist，以及单列的 AI-Scientist v3 ideation；加上根目录的 IdeaScientist 与 CoI，共九个比较系统。它们采用统一离线语料、Astra/xhigh 和生成/评分共用的 250 实际请求上限。每套实现附固定上游 commit、原生规则和源码校验清单。

这是当前部署适配器的源码快照；语料、上游依赖、机器路径和逐槽准入需另行准备，不能将旧批次的运行凭据直接用于新任务。完整说明及零模型调用检查见该目录 README。

## 安装与配置

需要 Linux、Python 3.12、`bubblewrap` 和支持当前模型/effort 参数的 Codex、Claude CLI。生成使用原生 Codex 会话，评分使用独立的 Codex / Claude 会话。本仓库入口默认的生成模型为 Astra / xhigh；两位裁判为 Astra / xhigh 与 Opus 5.5 / xhigh。

```bash
git clone git@github.com:Einsia/InsightPro.git
cd InsightPro
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# 在 .env 中填写服务地址，并引用自己的受保护凭据。
set -a
source .env
set +a
```

Full 的领域快照随代码提供；运行中读取关联论文和跨领域材料仍需要有效 LitGraph API。API 组工作区不会获得 Full 的材料。完整 LitGraph 论文库、Svalbard 数据库、历史运行日志和个人凭据不在此仓库。

## 生成模型

论文的 Generation 使用五个生成模型（每个 38 领域 × 5 槽，同一套 prompt 与流程）。Claude Opus 不在主结果的生成模型之列（它是裁判之一；附录另有以 Opus 5.5 生成的补充结果）。

| 论文名称 | 模型 ID | 服务方式 | 上下文 |
|---|---|---|---|
| GPT-6 Astra（xhigh） | `gpt-6-astra` | 托管 API（OpenAI 兼容） | Codex 窗口 1,050,000 |
| Qwen3.8-27B | `Qwen/Qwen3.8-27B` | 自部署 vLLM（OpenAI 兼容） | 每请求总上下文 262,144 |
| Qwen3.8-Flash-Next | `Qwen/Qwen3.8-Flash-Next` | 自部署 vLLM（OpenAI 兼容） | 每请求总上下文 262,144 |
| DeepSeek-V4.1-Flash-1017 | `deepseek-v4.1-flash-1017` | 托管 API（OpenAI 兼容） | 1M 窗口，单次输出上限 384K |
| GLM-5.3-Flash | `glm-5.3-flash` | 托管 API（OpenAI 兼容） | 1M 窗口，单次输出上限 131,072 |

五个模型都经 OpenAI 兼容的 Responses 端点接入同一个 Codex 原生会话，prompt、流程与产物校验相同。默认是 `gpt-6-astra` / xhigh；换模型时传 `--model`（可选 `--effort`、`--base-url`），或设置 `INSIGHTPRO_GENERATION_MODEL` / `INSIGHTPRO_GENERATION_EFFORT` / `INSIGHTPRO_GENERATION_BASE_URL`。凭据仍按下文配置，凭据里的 base URL 必须与生成端点一致；每个 run 的 `run.json` 记录实际使用的模型、effort 和端点。

```bash
# 例：用自部署 vLLM 上的 Qwen3.8-27B 跑 Single API
OPENAI_BASE_URL=http://127.0.0.1:8000/v1 python system/run.py single-api run --execution runs/single-api \
  --model Qwen/Qwen3.8-27B --effort high --base-url http://127.0.0.1:8000/v1 --gpt-budget 1 --external-gpt-reserved 0
```

## 联网版

- 生成：[`system/single-api-web/`](system/single-api-web/README.md) 收录 2026-11-27 Astra S11 联网草稿批次实际使用的 prompt、`web_search.py` 和出网代理；与离线批次的唯一区别是允许有日志的公开检索。
- 评审：[`benchmarks/reviewer/web_evidence_v1/`](benchmarks/reviewer/web_evidence_v1/README.md) 在离线原始论文库证据之上，增加 5–6 条有界的 arXiv / OpenAlex 公开检索（只取摘要，隐藏生成完成之后才公开的工作）。

## InsightPro 生成

```bash
# 校验 38 领域材料、prompt 和运行依赖；不调用模型。
python system/run.py single-full check

# 准备一个领域；改成 --domains all 即为 38 个领域。
python system/run.py single-full prepare --domains agent-memory --out runs/single-full
python system/run.py single-full run --execution runs/single-full --gpt-budget 1 --external-gpt-reserved 0
python system/run.py single-full status --execution runs/single-full
python system/run.py single-full export --execution runs/single-full
```

将 `single-full` 换为其他三个目录名即可切换系统。Multi 的预算以 6 位作者的完整领域 run 为单位，`--gpt-budget` 至少为 6；阶段验证未通过时不推进下一阶段。`--external-gpt-reserved` 需填写同一账号在其他任务中已经占用的额度。运行会保存 prompt、工具访问、失败尝试、原生会话和来源校验。

可直接复制的英文 Full prompt 在 [docs/single_full_copyable_en.txt](docs/single_full_copyable_en.txt)。实际实验使用的中文原文在各系统 `prompts/generation.md`。英文版是便于使用的翻译，未作为单独实验条件测评。

Baseline、Blueprint 和评测命令见 [运行指南](docs/RUNNING.md)。评分版本及不可混排的协议见 [benchmark 说明](benchmarks/README.md)。来源与第三方许可见 [THIRD_PARTY.md](THIRD_PARTY.md)。

## 离线验证

```bash
python scripts/check_release.py
python -m unittest discover -s tests -v
```

检查覆盖四种配置、Full/API 材料隔离、prompt 哈希、协作阶段约束、评测输入准备和评分完整性。离线检查不发起生成或付费评审。发布整理调整了路径和调度入口，未用这些新入口重跑论文实验；不要把成功导入或通过离线检查理解为重现了论文分数。
