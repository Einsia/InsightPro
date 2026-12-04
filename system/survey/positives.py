"""Backtest positives: turn published oral papers back into pre-experiment proposals.

The veto backtest needs a false-kill rate, not just a hit rate. Positives are
oral papers that are *not* in the pilot corpus, so neither the cards nor the
insights were induced from them. Each is read as a contribution card and then
rewritten as the proposal it would have been before any results existed: the
problem and the bet stay, every number and the paper's own name go.

Self-collision is the obvious trap — the paper is in the same library the
novelty check searches — so each proposal records the doc_ids to exclude (its
own PDF plus any same-title duplicate).

Usage: python3 survey/positives.py --pick 8
Output: survey/ideas/positive/<slug>.md  + <slug>.meta.json
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cards import LIB, SYSTEM as CARD_SYSTEM, body_text  # noqa: E402
from llm import chat, chat_json, pmap  # noqa: E402

OUT = Path("survey/ideas/positive")

PROPOSE = """你拿到的是一篇已发表论文的 contribution card。请把它**还原成这项工作开始之前的研究提案**，即作者刚想到这个 idea、还没做任何实验时会写下的东西。

严格要求：
- 只保留：问题与设定、此前方法的局限、核心赌注与为什么可能有效、打算怎么做、打算怎么验证。
- 全部删除：任何实验结果、数字、对比胜负、"我们证明了/我们发现"这类已完成时态，以及论文标题、方法缩写名（用描述性说法代替）。
- 不要暗示结论已知。"打算验证的假设"要写成待验证的样子。
- 用中文写，术语保留英文。500-800 字，markdown，以 `# ` 标题开头（标题是描述性的研究问题，不是论文名）。
- 结构：# 标题 / ## 问题与现状 / ## 核心想法 / ## 打算怎么做 / ## 打算怎么验证（含你认为可证伪的主假设）。"""


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def slug_of(title: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", title.lower())[:6]
    return "-".join(words) or "idea"


def duplicate_docs(db: sqlite3.Connection, title: str) -> list[str]:
    """Every doc_id whose title matches, including non-primary arXiv twins."""
    rows = db.execute("select doc_id, title from documents").fetchall()
    target = norm(title)
    return [d for d, t in rows if norm(t) == target]


def build(item: dict) -> str:
    db = sqlite3.connect(f"{LIB}/raw/fulltext/fulltext.sqlite")
    text = body_text(db, item["doc_id"])
    card, _ = chat_json([{"role": "system", "content": CARD_SYSTEM},
                         {"role": "user", "content": f"论文标题：{item['title']}\n发表：{item['venue']} {item['year']}\n\n正文：\n{text}"}],
                        max_tokens=3000, temperature=0.1)
    proposal, _ = chat([{"role": "system", "content": PROPOSE},
                        {"role": "user", "content": json.dumps(card, ensure_ascii=False, indent=1)}],
                       max_tokens=3000, temperature=0.3)
    slug = slug_of(item["title"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{slug}.md").write_text(proposal.strip() + "\n", encoding="utf-8")
    (OUT / f"{slug}.meta.json").write_text(json.dumps({
        "source_paper": item["title"], "venue": item["venue"], "year": item["year"],
        "paper_id": item["paper_id"], "exclude_docs": duplicate_docs(db, item["title"]),
        "card": card}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f"{slug}  ← {item['title'][:70]}"


# Post-training method papers, oral, outside the pilot corpus. Chosen to overlap
# threads the insight library actually covers, so a false kill is possible.
PICKS = [
    "Why DPO is a Misspecified Estimator and How to Fix It",
    "Multiplayer Nash Preference Optimization",
    "GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning",
    "In-the-Flow Agentic System Optimization for Effective Planning and Tool Use",
    "Agent Data Protocol: Unifying Datasets for Diverse, Effective Fine-tuning of LLM Agents",
    "Diffusion Language Model Knows the Answer Before It Decodes",
    "Training Language Models to Self-Correct via Reinforcement Learning",
    "Scaling LLM Test-Time Compute Optimally Can be More Effective than Scaling Parameters",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pick", type=int, default=len(PICKS))
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    pool = {norm(json.loads(l)["title"]): json.loads(l)
            for l in open("survey/positives.jsonl", encoding="utf-8")}
    items = []
    for title in PICKS[: args.pick]:
        hit = pool.get(norm(title))
        if hit is None:
            print(f"not in holdout pool: {title}", file=sys.stderr)
            continue
        items.append(hit)
    for outcome in pmap(build, items, workers=args.workers):
        print(outcome if not isinstance(outcome, Exception) else f"FAILED: {outcome}", file=sys.stderr)


if __name__ == "__main__":
    main()
