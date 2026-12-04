"""Stage 3a: induce candidate insights from each thread's trend note and cards.

One strong-model call per thread. Candidates follow the schema in
docs/insight-pipeline.md and must satisfy the three hard requirements
(prior_belief, rules_out, counter_evidence) or be dropped by the model itself.
Adversarial evidence retrieval happens afterwards in evidence.py; here the model
only fills counter_evidence from what it can see in the cards.

Usage: python3 survey/insights.py [--model opus] [--threads T1,T3]
Output: survey/insights/<thread_id>.json
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from claude_cli import call_and_report  # noqa: E402
from threads import compact_card  # noqa: E402

CARDS = Path("survey/cards")
OUT = Path("survey/insights")

INSTRUCTIONS = """你是一名资深 AI 研究者，正在为一个"科研 insight 库"从一条研究脉络中归纳 insight。

## 什么是 insight
insight 是脉络的导数，不是论文摘要。它是一条关于领域的、有证据的、能指导下一步做什么的信念。

**三个大类，服务三种不同用途。每条 insight 必须属于且仅属于一类。**

### 一、method（正向教学）——"可以这样做"
可复用的构造做法：被反复采用、被后来者继承并加强的东西。
- `level` 取 `method` 或 `mechanism`。
- 必填 `works_when`（在什么条件下有效）与 `cost`（代价是什么：额外计算、额外标注、牺牲了哪个指标）。
- **不要用"某做法被否定"来填这一类**。这一类回答的是"手上有什么牌可打"。
- 例：当一个损失同时优化两个梯度近正交的子目标时，把它们显式分开、各自单独监督、并对成熟的一侧加保护正则。

### 二、taste（负向筛选）——"这样不值得做"
判断一个 idea 值不值得做的标准，用来筛掉低价值方向。
- `level` 取 `taste` 或 `dead_end`。
- 必填 `rules_out`（相信它就不做什么）。`dead_end` 还必须填 `revival_condition`。
- 例：不把"把预算/秩/宽度调大"本身作为独立贡献；不用单一 LLM-judge 连续分数做 RL 奖励。

### 三、anomaly（问题起点）——"这里有个说不通的地方"
某个量与预期不符、某做法在该更好的地方反而更差、某能力在不该失效处失效。**这一类是 idea 的起点，不是结论。**
- `level` 取 `anomaly` 或 `observation`。
- 必填 `expectation`（本来预期是什么）与 `discrepancy`（实测与预期差多少，带数字）；
  `attribution` 可填"尚无解释"。
- **这一类不需要"推翻某个信念"**。"更深的网络训练误差反而更高，而它的表达能力严格更强"
  就是典型：它没有推翻任何理论，只是指出一个说不通的地方——而正是这个缺口通向了残差连接。
  好的 anomaly 让读者立刻想问"为什么会这样"。

### 四、tension（两类原则打架）
两条都有证据的做法互相矛盾。`level` 取 `tension`，必填 `rules_out`。

## 合格标准（按类别不同）
**所有类别都必须满足**：
- `counter_evidence` 非空：从卡片里找反例或削弱证据；确实没有就写"corpus 内未见反例；需在全库检索 <具体检索什么>"。
- `statement` 具体可证伪，不是常识。

**按类别追加**：
- method：`works_when` 与 `cost` 都要写实（说不出代价的"好方法"通常是复述论文摘要）。
- taste / tension：`rules_out` 非空——排除不了任何东西的 taste 没有用。
- anomaly：`expectation` 与 `discrepancy` 都要带具体数字或具体对比。
- **`prior_belief` 只对 taste 与 tension 必填**（这两类的价值来自"修正了什么旧判断"）。
  method 与 anomaly 可以写 null——**从问题出发的洞察不需要先推翻什么**。

## 反面清单（不要产出这种）
- "数据质量很重要"、"RL 比 SFT 泛化好"这类人尽皆知的话
- 只是某一篇论文方法的复述
- 用隐喻和抽象名词压缩掉具体对象的句子（锚定、漂移、验证门、能力核算……）；statement 必须能让读者知道具体是谁、在什么任务上、做了什么

## 输出
每条 thread 通常能出 3–6 条 insight。**三个大类都要认真找，不要全挤在 taste 一类里**：
`trend_note` 的 `what_works` 是 method 的原料，`anomalies` 是 anomaly 的原料，
`abandoned` 与 `tensions` 是 taste / tension 的原料。某一类确实没有就不要硬凑，
但如果某类为空，请在 `coverage_note` 里说明为什么这条线上没有。

引用论文用 card id（形如 [62726]）。严格输出 JSON（不要 markdown 代码块）：
{{
  "thread_id": "{thread_id}",
  "insights": [
    {{
      "id": "post-training/<english-kebab-slug>",
      "kind": "method | taste | anomaly | tension",
      "level": "method | mechanism | taste | dead_end | anomaly | observation | tension",
      "statement": "一句话命题，具体、可证伪",
      "prior_belief": "仅 taste / tension 必填：它推翻/修正了什么旧判断；method 与 anomaly 写 null",
      "works_when": "仅 method：在什么条件下有效（否则 null）",
      "cost": "仅 method：代价是什么——额外计算/标注，或牺牲了哪个指标（否则 null）",
      "expectation": "仅 anomaly：本来预期是什么（否则 null）",
      "discrepancy": "仅 anomaly：实测与预期差多少，带数字（否则 null）",
      "attribution": "仅 anomaly：论文给的归因，没有就写「尚无解释」（否则 null）",
      "turning_point": ["[id] 一句话：这篇为什么是转折点；anomaly 类填首次报告该现象的论文"],
      "evidence": ["[id] 一句话：它证明了哪个子命题", "... 至少 3 条"],
      "counter_evidence": ["[id] 一句话：它在什么条件下削弱/反驳了 statement"],
      "scope": "在什么条件下成立（任务类型、模型规模、奖励可验证性等）",
      "rules_out": "仅 taste / tension 必填：相信它就不会做什么（具体到方法层面）；其他类可 null",
      "implies": ["它指向的下一步问题，具体到可开题"],
      "revival_condition": "仅 dead_end：什么条件下可以复活；其他写 null",
      "search_hooks": {{
        "keywords": ["跨时期的英文用词，5-8 个"],
        "sub_claims": ["拆成 2-4 条可检索的具体命题（中文）"],
        "negations": ["2-3 条专门用来找反例的反命题（中文）"]
      }},
      "confidence": 0.0,
      "why_nontrivial": "一句话：为什么这不是常识、为什么此前没人这么总结"
    }}
  ],
  "coverage_note": "三类里哪一类在这条线上为空、为什么（若都有则写 null）",
  "rejected_candidates": ["你考虑过但因不满足硬标准而放弃的候选，每条一句，注明卡在哪一条"]
}}
"""


def build_prompt(thread: dict, cards: dict[str, dict], cross: list[str]) -> str:
    parts = [INSTRUCTIONS.format(thread_id=thread["id"]),
             f"## Thread {thread['id']}: {thread['name']}",
             f"question: {thread.get('question')}", "",
             "### trend_note", json.dumps(thread.get("trend_note"), ensure_ascii=False, indent=1), "",
             "### external_anchors", json.dumps(thread.get("external_anchors"), ensure_ascii=False, indent=1), ""]
    if cross:
        parts += ["### cross_thread_observations"] + [f"- {c}" for c in cross] + [""]
    parts.append("### cards（按时间排序；含该 thread 的完整卡片）")
    for p in thread.get("papers", []):
        card = cards.get(str(p["id"]))
        if not card:
            continue
        parts.append(f"role={p.get('role')}")
        parts.append(compact_card(card))
        for key in ("method_gist", "enables", "limitations_admitted"):
            if card.get(key):
                parts.append(f"  {key}: {card[key]}")
        parts.append("")
    return "\n".join(parts) + "\n"


def run_claude(prompt: str, model: str) -> tuple[dict, dict]:
    """Returns the induced insights and a receipt; transport is claude_cli."""
    return call_and_report(prompt, model)


def _guard(fn, item):
    try:
        return fn(item)
    except Exception as exc:  # noqa: BLE001
        return f"{item[0]['id']} FAILED: {exc}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="opus")
    ap.add_argument("--threads", default="")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    data = json.loads(Path("survey/threads.json").read_text(encoding="utf-8"))
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in CARDS.glob("*.json")}
    wanted = set(filter(None, args.threads.split(",")))
    todo = []
    for thread in data["threads"]:
        if wanted and thread["id"] not in wanted:
            continue
        target = OUT / f"{thread['id']}.json"
        if target.exists() and not wanted:
            continue
        prompt = build_prompt(thread, cards, data.get("cross_thread_observations", []))
        (OUT / f"{thread['id']}.prompt.md").write_text(prompt, encoding="utf-8")
        todo.append((thread, prompt, target))
    print(f"{len(todo)} threads to induce", file=sys.stderr)

    def work(item):
        thread, prompt, target = item
        result, meta = run_claude(prompt, args.model)
        result["_meta"] = meta
        target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return f"{thread['id']} {thread['name']}: {len(result.get('insights', []))} insights, {len(result.get('rejected_candidates', []))} rejected, ${meta.get('cost_usd')}"

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for item, outcome in zip(todo, pool.map(lambda x: _guard(work, x), todo)):
            print(outcome, file=sys.stderr)


if __name__ == "__main__":
    main()
