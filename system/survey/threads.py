"""Stage 2: group cards into lineages (threads) and write a trend note per thread.

Insights are derivatives of a lineage, so this stage is where the pipeline
gains its leverage. The strong model sees every card in compact form plus the
in-corpus citation edges, and returns threads ordered in time with a trend
note: what changed along the line, what stayed fixed, what was abandoned and
why, and what the next step nobody has taken is.

Usage: python3 survey/threads.py [--model opus] [--dry-run]
Output: survey/threads.json, survey/threads.prompt.md (the exact prompt used)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from claude_cli import call_and_report  # noqa: E402


CARDS = Path("survey/cards")
S2 = Path("survey/s2.jsonl")

INSTRUCTIONS = """你是一名资深 AI 研究者，正在为一个"科研 insight 库"梳理 LLM post-training 领域的研究脉络。
下面是 {n} 篇高质量论文（oral/spotlight）的 contribution card 和它们之间的引用关系。

任务：把这些论文组织成若干条 **thread（脉络）**。一条 thread 是一组在同一个问题或同一条"赌注"上前后相继的工作，按时间排序后能看出变化方向。

要求：
1. thread 数量由数据决定，通常 8–15 条；一篇论文可以属于多条 thread，也可以不属于任何 thread（放进 unassigned）。不要为了覆盖所有论文硬凑。
2. 每条 thread 写一份 trend_note，这是最重要的输出，必须具体、引用论文 id：
   - what_changes：沿这条线，"赌注"是怎么一步步变的（谁把什么假设换成了什么）。
   - what_stays：这条线上始终没变的前提。
   - abandoned：曾经流行、后来被放弃或被证明不成立的做法，以及被哪篇工作/什么证据放弃的。
   - tensions：这条线内部或与其他 thread 之间互相矛盾的主张（这些是最有价值的部分）。
   - **what_works**：这条线上被**反复采用、且越用越好**的构造做法——不是"谁放弃了什么"，而是
     "哪个做法被后来者继承下来并继续加强"。写清楚：做法是什么、在什么条件下有效、代价是什么。
     这是正向可复用的方法素材，与 abandoned 是两个方向，不要用"某做法被否定"来填这一栏。
   - **anomalies**：这条线上的论文各自观察到的**反常现象**——某个量与预期不符、某种做法在该更好的
     地方反而更差、某个能力在不该失效的地方失效。每条写：现象是什么（带数字）、与什么预期不符、
     论文给出的归因（如果有）。**注意：反常现象不需要"推翻某个信念"才算**——
     "更深的网络训练误差反而更高，而它的表达能力严格更强"就是这类，它是问题的起点而非结论。
   - next_unclaimed：顺着这条线的方向，明显该做但 corpus 里没人做的下一步（1–3 条，要具体到可以立刻开题的程度）。
   - external_anchors：不在 corpus 里但这条线绕不开的经典工作（从引用关系和你的知识里取，标明是否在 corpus）。
3. 引用论文时用 card 的 id（形如 [62726]）。不要编造 corpus 里没有的结果。
4. 输出严格 JSON（不要 markdown 代码块），结构：
{{
  "threads": [
    {{"id": "T1", "name": "简短脉络名（中文，可含英文术语）",
      "question": "这条线在回答什么问题（一句）",
      "papers": [{{"id": "62726", "year": 2026, "role": "起点 | 转折 | 延伸 | 反例"}}, ...],   // 按时间排序
      "trend_note": {{"what_changes": "...", "what_stays": "...", "abandoned": "...", "tensions": "...",
                      "what_works": "...", "anomalies": ["..."], "next_unclaimed": ["..."]}},
      "external_anchors": [{{"title": "...", "year": 2022, "why": "..."}}]
    }}
  ],
  "unassigned": [{{"id": "...", "why": "..."}}],
  "cross_thread_observations": ["跨 thread 才能看出来的现象，每条一句，引用 id"]
}}
"""


def compact_card(card: dict) -> str:
    m = card["_meta"]
    lines = [f"[{m['paper_id']}] {m['title']} ({m.get('venue')} {m.get('year')}, {m.get('source')})",
             f"  problem: {card.get('problem')}",
             f"  prior_assumption: {card.get('prior_assumption')}",
             f"  bet: {card.get('bet')}",
             f"  key_result: {card.get('key_result')}",
             f"  ablation: {card.get('ablation_supports_bet')}",
             f"  obsoletes: {card.get('obsoletes')}"]
    if card.get("negative_findings"):
        lines.append("  negative_findings: " + " | ".join(card["negative_findings"]))
    if card.get("surprise") and str(card["surprise"]).strip().lower() != "none":
        lines.append(f"  surprise: {card['surprise']}")
    if card.get("lineage"):
        lines.append("  lineage: " + " | ".join(card["lineage"]))
    return "\n".join(lines)


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def citation_edges(cards: dict[str, dict]) -> tuple[list[str], list[str]]:
    """In-corpus edges (A cites B) and the most-cited external references."""
    if not S2.exists():
        return [], []
    title_to_id = {norm(c["_meta"]["title"]): pid for pid, c in cards.items()}
    edges, external = [], {}
    for line in S2.read_text(encoding="utf-8").splitlines():
        item = json.loads(line)
        src = item["paper_id"]
        if src not in cards:
            continue
        for ref in item.get("references", []):
            dst = title_to_id.get(norm(ref.get("title")))
            if dst and dst != src:
                edges.append(f"[{src}] cites [{dst}]")
            elif ref.get("title"):
                key = norm(ref["title"])
                ext = external.setdefault(key, {"title": ref["title"], "year": ref.get("year"), "cited_by": 0,
                                                "citationCount": ref.get("citationCount") or 0})
                ext["cited_by"] += 1
    top = sorted(external.values(), key=lambda e: (-e["cited_by"], -e["citationCount"]))[:60]
    ext_lines = [f"{e['title']} ({e['year']}) — cited by {e['cited_by']} corpus papers" for e in top if e["cited_by"] >= 3]
    return edges, ext_lines


def build_prompt() -> str:
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(CARDS.glob("*.json"))}
    ordered = sorted(cards.values(), key=lambda c: (c["_meta"].get("year") or 0, c["_meta"]["title"]))
    edges, external = citation_edges(cards)
    parts = [INSTRUCTIONS.format(n=len(cards)), "## Contribution cards\n"]
    parts += [compact_card(c) for c in ordered]
    if edges:
        parts += ["\n## In-corpus citation edges (Semantic Scholar)\n"] + edges
    if external:
        parts += ["\n## External works most cited by the corpus (not in corpus)\n"] + external
    return "\n".join(parts) + "\n"


ENRICH = """你是一名资深 AI 研究者。下面是一条已经梳理好的研究脉络（thread）及其论文的 contribution card。
这条脉络的 trend_note 已经有了 what_changes / what_stays / abandoned / tensions / next_unclaimed，
现在只需要补两栏：

- **what_works**：这条线上被**反复采用、且越用越好**的构造做法——不是"谁放弃了什么"，而是
  "哪个做法被后来者继承下来并继续加强"。写清楚：做法是什么、在什么条件下有效、代价是什么
  （额外计算、额外标注，或牺牲了哪个指标）。**不要用"某做法被否定"来填这一栏。**
- **anomalies**：这条线上的论文各自报告的**反常读数**——某个量与预期相反、某种做法在应当更好的
  设置下反而更差、某个指标在不该下降处下降。每条写：读数是什么（带数字）、本来预期是什么、
  论文给出的归因（没有就写"尚无解释"）。这类读数不需要推翻任何既有结论才算——
  它是问题的起点：例如"层数更多的网络训练误差反而更高，而它的参数量严格更大"。

引用论文用 card id（形如 [62726]）。只依据给出的卡片，不要编造读数。
严格输出 JSON（不要 markdown 代码块）：
{{"thread_id": "{thread_id}", "what_works": "...", "anomalies": ["...", "..."]}}
"""


def enrich(args) -> None:
    """Fill what_works / anomalies per thread, keeping v1's grouping."""
    data = json.loads(Path("survey/threads.json").read_text(encoding="utf-8"))
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in CARDS.glob("*.json")}
    todo = [t for t in data["threads"]
            if not (t["trend_note"].get("what_works") or "").strip()
            or not t["trend_note"].get("anomalies")]
    print(f"{len(todo)} threads need the two new fields", file=sys.stderr)

    def one(thread: dict) -> tuple[str, dict]:
        parts = [ENRICH.format(thread_id=thread["id"]),
                 f"## Thread {thread['id']}: {thread['name']}",
                 f"question: {thread.get('question')}", "",
                 "### 已有的 trend_note",
                 json.dumps(thread.get("trend_note"), ensure_ascii=False, indent=1), "",
                 "### 该脉络的 cards"]
        for p in thread.get("papers", []):
            card = cards.get(str(p["id"]))
            if card:
                parts.append(compact_card(card))
                for key in ("method_gist", "key_result", "negative_findings", "limitations_admitted"):
                    if card.get(key):
                        parts.append(f"  {key}: {card[key]}")
                parts.append("")
        out, _ = call_and_report("\n".join(parts), args.model, timeout=1800)
        return thread["id"], out

    from concurrent.futures import ThreadPoolExecutor
    results = {}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(one, t): t["id"] for t in todo}
        for fut in futures:
            try:
                tid, out = fut.result()
                results[tid] = out
                print(f"  {tid}: what_works {len(out.get('what_works') or '')} chars, "
                      f"{len(out.get('anomalies') or [])} anomalies", file=sys.stderr, flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"  {futures[fut]} FAILED: {exc}", file=sys.stderr, flush=True)
    for thread in data["threads"]:
        got = results.get(thread["id"])
        if got:
            thread["trend_note"]["what_works"] = got.get("what_works")
            thread["trend_note"]["anomalies"] = got.get("anomalies") or []
    Path("survey/threads.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
    filled = sum(1 for t in data["threads"] if (t["trend_note"].get("what_works") or "").strip())
    print(f"threads.json updated: what_works filled {filled}/{len(data['threads'])}", file=sys.stderr)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="opus")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--enrich", action="store_true",
                    help="keep the existing grouping; only fill what_works / anomalies, per thread")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    if args.enrich:
        enrich(args)
        return
    prompt = build_prompt()
    Path("survey/threads.prompt.md").write_text(prompt, encoding="utf-8")
    print(f"prompt: {len(prompt)} chars", file=sys.stderr)
    if args.dry_run:
        return
    threads, receipt = call_and_report(prompt, args.model, timeout=3600)
    Path("survey/threads.raw.txt").write_text(json.dumps(threads, ensure_ascii=False, indent=1), encoding="utf-8")
    threads["_meta"] = receipt
    Path("survey/threads.json").write_text(json.dumps(threads, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"threads: {len(threads.get('threads', []))}, unassigned: {len(threads.get('unassigned', []))}", file=sys.stderr)


if __name__ == "__main__":
    main()
