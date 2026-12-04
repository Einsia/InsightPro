# ideaX 重构：insight 库与 auto-survey

> 状态：设计已定，pilot 进行中（2026-09-15 起）。分支 `insight-pipeline`。

## 出发点

单纯检索论文出不了 idea。idea 来自对论文集合的二阶理解：哪条脉络在涨、为什么涨、
哪个假设被推翻了。现在 generator 每次 run 都从零做"中立调研"，归纳结果不沉淀。
本重构把归纳抽成独立的 auto-survey 模块，产出可积累、可审、可过期的 **insight 库**，
并让它对 idea 有否决力。

## insight 是什么

insight 是**脉络的导数**，不是论文摘要。"提升推理最有效的杠杆是 scale 思维长度"
来自 CoT → self-consistency → o1 → R1 这条线上的变化，不来自任何单篇。

一条 insight 一个 markdown 文件（frontmatter + 正文），放 `references/insights/<domain>/`，
`INDEX.md` 一行一条。schema：

```yaml
id: reasoning/scale-thinking-length
level: observation | mechanism | principle | tension | dead_end
statement: 一句话命题
prior_belief: 它推翻/修正了什么旧观念          # 必填；说不出来的是常识
turning_point: [翻转发生在哪篇论文]
evidence: [≥3 篇，每篇一句：证明了哪个子命题]
counter_evidence: [必填；或写明"检索过 X 未找到"]
scope: 在什么条件下成立
rules_out: 相信它就不会做什么                   # 必填；排除不了任何东西的 insight 无用
implies: [它指向的下一步问题]
revival_condition: (dead_end 专用) 什么条件下可以复活
search_hooks:
  keywords: [跨时期用词]
  anchors: [种子论文 id，做引用邻域扩展]
  sub_claims: [拆成可检索的具体命题]
  negations: [专门用来找反例的反命题]
spawned_ideas: [已据此产出的 idea]
spawned_vetoes: [(dead_end) 据此否决过的 idea]
history: [{at, trigger: ingest|idea|veto|override|experiment|qa|review, change, by}]
confidence: 0-1
valid_as_of: YYYY-MM
status: draft | reviewed | disputed | needs_review
```

合格三条硬标准：有 prior_belief、有 rules_out、有 counter_evidence。

`dead_end` 是负面 insight（graveyard）："X 在没有 Y 的条件下不成立"。否决 idea 靠它。
来源：analysis/position 论文、trend note 里被放弃的分支、limitation 章节。

## pipeline

```
Stage 0  corpus      选域、选论文（oral/spotlight + shortlist distinguished_with_code），拉 S2 引用边
Stage 1  cards       每篇一张 contribution card：问题 / 前人默认假设 / 作者的赌注 /
                     证据强度 / 让什么变得可能、让什么过时。读 intro+method+conclusion 全文。
                     便宜模型批量（DeepSeek V4 Flash）。
Stage 2  threads     引用边 + label + 卡片"赌注"聚类成时间序脉络；强模型写 trend note：
                     什么在变、什么不变、什么被放弃了、下一步没人做的是什么。
Stage 3  insights    从 trend note 归纳候选（含 dead_end）；每条 ≥3 篇证据；
                     自动对抗：用 negations 检索反例填 counter_evidence；合并去重。
Stage 4  curation    人审 accept / reject / rewrite，taste 只在这里和 generator 里进入，
                     Stage 1–3 保持中立。
维护                 见下节"持续更新"。
```

## 持续更新：insight 是活的（2026-09-15 用户确认为硬性设计）

三类触发：

1. **论文入库**（auto-survey 增量）：新论文 → card → 反查最相关 insight（复用 evidence.py 的
   support/contradict 判定）→ 追加 evidence / counter_evidence，重算 confidence。card 的赌注不被任何
   insight 覆盖 → 进未归纳池，攒够或到期触发增量 Stage 2/3（延长旧 thread 或开新 thread）。
2. **idea 生命周期**：
   - generator 用了 insight I → `I.spawned_ideas += idea`（防重复）；
   - judge 否决 → 对应 dead_end 的 `spawned_vetoes`（backtest 数据）；
   - 用户 override 否决 → `I.status = disputed` + 用户理由 → 人审后缩 scope 或降 confidence；
   - idea 跑了实验 → 结果是新证据：成功进 evidence，失败进 counter_evidence 或生成新 dead_end
     （自己实验的负面结果没人发表，只有自己的库会记住——闭环里最值钱的一步）。
3. **与作者 QA**：作者回答里库中没有的信念 → draft insight，来源 `author-claim`，低 confidence，待文献验证。

防漂移：
- 自动流程只能追加证据、改 confidence、改 spawned_*、置 `needs_review`。
- 改 statement / scope / rules_out、置 reviewed / disputed、删除——必须人审。
- confidence 跌破阈值 → 人审队列，不自动删。
- 每条 insight 带 `history`（at / trigger / change / by）；git 为最终审计；定期全量 re-validation，
  `valid_as_of` 过期未复核自动降 confidence 并在 INDEX 标灰。

## 检索：insight ↔ 论文双向

- 检索单元是 **card 而不是论文原文**（同抽象层）。
- insight 不是一个 query，是 search_hooks 四类：keywords→FTS5(NEAR)、sub_claims/negations→card 检索、
  anchors→S2 引用邻域；合并后便宜模型 rerank 成 支持/反对/无关，并指明对应哪条 sub_claim。
- 用途：Stage 3 反例检查；新论文入库 re-validation；backtest；generator 运行时
  request→insight→证据链（替代每次从零调研）。

## 否决（judge）

否决不是"不行"，是"哪条假设死了、证据、放行条件"。流程：

```
idea → 假设分解(3–6 条默认成立的事) → 逐条查 insight + 全库论文
     → 模型只给 objection 分类 → 判决由代码按规则计算 → veto / recheck / prior_work
```

**判定权在代码，不在模型。** 让模型直接给 fatal/risky/clear 时，它会把"未被证明"和"已被证伪"
混为一谈，2026-09-16 的第一次 backtest 因此把 15 篇已发表论文全部判死。现在模型只负责把每条
objection 归类，后果由 `judge.py:decide()` 计算：

| 类型 | 含义 | 后果 |
|---|---|---|
| `premise_false_direct` | 有文献**直接测量了该假设所指的同一个对象**，结果相反 | **唯一可致命**（须落在 core 假设且 scope 覆盖） |
| `premise_false_inferred` | 由已知结论可**推出**与某测量矛盾，但无人直接测过该对象 | 进 recheck |
| `unsupported_control` | 卡里没证明某个它需要的东西 | 进 recheck：要求补对照/扫描/测量 |
| `corpus_tension` | 与库中普遍规律冲突，或存在已知张力、副作用 | 进 recheck：要求处理该张力 |
| `already_done` | 该机制已被已有论文做过 | 只列出供引用，**不作为评分依据** |

三条关键设计：

1. **只有"同一个对象被直接测量"才能否决。** 判据要求先写出"假设指的对象"和"证据测的对象"，
   两者不同即 inferred。`[61062]` 同义词扰动 61.2→4.44 测的是**动作名表面形式**，而
   "丢弃工具 schema 不影响训练信号"讲的是**字段信息量**——相关但不同对象，不能否决。
   用便宜模型判这条时 31 条里报了 15 条 direct，换 Opus 只报 4 条。
2. **insight 的 level 与 review 状态都不参与闸门。** 最硬的证据往往来自 observation 级
   （"我们测了，读出算子近乎满秩"）；早期版本按 `reviewed` 授权，而库内全是 draft，
   导致 fatal 按构造不可达。
3. **新颖性不构成否决。** 与已发表工作重合说明想法衍生性强，不说明它不可行；库也分不清
   一篇论文和它开启的整条文献线（Constitutional AI 曾被判撞上四篇**它的后继**工作）。

否决永远不是终态，输出必须带 "what would change my mind"；与作者 QA 是误杀的唯一保险。
对话怎么发起、回答怎么被处理、什么情况下判决会变，见 [`author-dialogue.md`](author-dialogue.md)。

## backtest 结果（2026-09-16）

三组样本跑了三轮，判据逐步收紧：

| 口径 | 负样本致命 | 正样本误杀 |
|---|---|---|
| 模型直接下结论 | 4/9 | **15/15** |
| 分类 + 代码判决，按 `reviewed` 授权、按 level 过滤 | 0/9 | 0/14 |
| 同上，去掉闸门 + 新颖性不否决 + direct/inferred 分开（Opus 判） | **0/9** | **3/14** |

正样本 14 篇 = 库内 oral 7 篇（原文从查重池排除）+ 库外已发表方法论文 7 篇
（被 ≥3 篇 corpus 论文引用但不在库中，故新颖性检查真的看不到）。

**剩下 3 条误杀经逐条核对判得站得住**：gepa（假设"基座 pass@k 覆盖足够" vs 证据直接测了
base 的 pass@128 覆盖）、why-dpo（假设"似然位移不是主因" vs 证据做了位移干预并测胜率）、
math-shepherd（假设"步骤评分可用" vs 证据在 fail@128 题上测了正确步骤的续写正确率恒为 0）。
三条都是同一对象的直接测量。

**负样本 0/9 是信息边界，不是逻辑缺陷。** 它们中 7 条的死因是探针自己测出来的
（读出算子满秩、语料并不重复、canvas-prior 被反驳），做实验前文献里不存在这些测量。
离线文献能提前否决的只有"有人已经测过同一个东西"这一种；其余只能靠 recheck 清单暴露风险。
真正的收益因此不在致命率，而在 **recheck 质量**：平均每条 idea 得到 6–8 条具体可执行的补测项。

逐条结果见 `survey/REJECTS.md`（由 `survey/reject_report.py` 从分类结果重算生成）。

库本身的时间序验证（冻结在 T，用 T 之后的 oral 反查覆盖率）尚未做。

## pilot 范围

- 域：LLM post-training。ICML 2026 Oral 19 + Spotlight 49（`references/common/icml-2026-llm-post-training/`）
  + shortlist `distinguished_with_code` 2021–2025 中按关键词筛出的同域论文。目标 150–250 篇。
- 目标：跑完 Stage 1–3，得 20–40 条候选 insight（含 dead_end），人审后看 accept 率和"没想到"的比例。
- 工程：`survey/` 下独立脚本，产物进 `references/insights/`；generator prompt 只加一行读 INDEX.md。
  稳定后再并入 `src/ideax/survey/` 与 `ideax survey` 子命令。

## 基础设施核验（2026-09-15）

- S2 Graph API 经代理可用，`/paper/<id>/references` 返回 200 → 引用边可拉。OpenAlex 404，不用。
- DeepSeek V4 Flash：`~/.autokey` 第 1 行的 relay，模型名 `dsv4-flash`，**必须带浏览器 UA**（urllib 默认 UA 被 Cloudflare 1010 拦）。
- paper-library：1320 篇 distinguished_with_code 中 1234 有本地 PDF；全文在 `raw/fulltext/fulltext.sqlite`（FTS5）。
- 无向量索引；pilot 规模先用 FTS5 + 引用边 + LLM rerank，embedding 后补。

## 待用户拍板

1. insight 三条硬标准（prior_belief / rules_out / counter_evidence）作为 Stage 3 过滤口径。
2. taste 只进 Stage 4 与 generator，Stage 1–3 中立。
3. pilot 阶段每条 insight 人审 2–3 分钟的预算。
4. 90 条 insight 目前全是 draft：要不要按 A 桶（证据稳、有牙齿）先审一批，
   让 `reviewed` 真正有内容——不过按当前设计它已不再影响判决。
