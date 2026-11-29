# 联网证据版 CIS 评分（web-evidence-v1，草稿，2026-11-29）

用户要求："评A+B的astra吧, 用我们新的联网prompt"。

## 范围

- **卡片**：Astra S11 两组，A 组 offline_current 190 张，B 组 online_webdraft 188 张。
- **裁判**：只用 Astra 裁判（gpt-6-astra，xhigh）。
- **只重跑 CIS**：检索词、挑证据、评审三步。
- **N（Interesting）不重跑**：它的输入只有卡片本身，不受证据包影响。
- **原有分数不覆盖**：新结果另存，用新的协议号，例如 `web-evidence-v1`。

## 改动

1. **检索员**：用 `1_CIS_planner_prompt.md` 替换 `vendor/evaluate.py` 里的 `PLANNER`。
   - 校验函数 `validate_plan` 增加 `web_queries` 的检查：3–4 个；source 只能是 arxiv 或 openalex；sort 只能是 relevance 或 date。
2. **运行端检索**（在 `evidence()` 里 LitGraph 检索循环之后）：
   - 用 `prompt_draft/web_search.py` 的 search 跑每个 web_query，各取前 8 条。
     arXiv 走共享 slot，OpenAlex 走主机侧中转，key 不进沙箱，做法和 B 组生成时一样。
   - 每条结果记录：`web:<arXiv 号或 DOI>`、标题、作者（前 6 位）、首发日期、venue、链接，以及截到约 1,200 字符的摘要。
   - 按 id 和规范化标题去重。
   - 用完整标题和 arXiv 号查 `papers.jsonl`，在库的标 `in_library=true`，并附上库内 paper_id。
   - **日期规则**：首发日期晚于该卡生成日期的结果，不给裁判看，单独记在 acquisition 的 `later_public_work` 里。
     生成日期取 run 的 finished_at；首发日期 arXiv 用 v1 日期，OpenAlex 用 publication_date。
   - 检索失败、限流或无结果都如实记进 acquisition，不重试成功也不报错，照常进入下一步。
3. **整理员**：用 `2_CIS_selector_prompt.md` 替换 `SELECTOR`。
   - 输入增加 `web_candidates`。
   - 输出增加 `web_ids`（最多 6 个，必须是实际存在的 web id），`validate_selection` 同步修改。
4. **证据包**：选中的 web_ids 加进 reference_materials，每项为 `{'doc_id':'web:…','kind':'paper','source':链接,'read_depth':'abstract_only_public_index','content':{标题、作者、first_public、venue、摘要}}`。
   - `coverage_limits` 加一句："公开文献只取了检索摘要；每个公开查询最多 8 条，不是穷尽查新。"
5. **评审**：用 `3_CIS_reviewer_output_contract.md` 替换 `OUTPUT_CONTRACT`。`reviewer_prompt.md` 本身不动。

## 先试再全跑

- 先各跑 1 张 A 卡和 1 张 B 卡，人工看 packet.json：web 证据有没有进来、日期过滤是否正确。
- 建议用网站上已知会撞库外论文的卡，例如 A 组的 adaptive-compute-termination__01，对应 Certified Interface Aliases，看它能否被检索到并选进证据包。

## 输出

- 与现有 scores.json 同样的格式，另存一个文件，例如 `scores_web.json`。字段为 `astra_web{C,I,S,cis_status}`。注意 C 仍是 CIS 裁判的 Novelty。
- 每张卡另记：web 候选数、选中的 web_ids，以及 `later_public_work` 条数。

## 预算与限流

- GPT 按标价每张约 $1.5，378 张约 $570。实际走 Codex 账号，扣费看不到。
- 公开检索每张 3–4 次，约 1,500 次：
  - OpenAlex 约 $1.5，在一天额度内；
  - arXiv 走共享 slot，约 1.5 小时的排队量。
- 并发按 arXiv 限流来定；出现 429 就暂停，和 B 组生成时的规则一样。
