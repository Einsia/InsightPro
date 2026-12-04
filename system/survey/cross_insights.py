"""Stage 3a addendum: induce insights from the cross-thread observations.

The observations Stage 2 makes across threads ("more/longer is better" refuted
on four independent lines, "decoupling" as the 2026 design pattern) are the
most meta-level material in the pipeline and belong to no single thread, so
they get their own induction pass over a synthetic thread whose papers are
every card the observations cite.

Output: survey/insights/X.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from insights import CARDS, OUT, build_prompt, run_claude  # noqa: E402


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else "opus"
    data = json.loads(Path("survey/threads.json").read_text(encoding="utf-8"))
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in CARDS.glob("*.json")}
    cross = data.get("cross_thread_observations", [])
    cited = []
    for obs in cross:
        for ref in re.findall(r"\[([^\]]+)\]", obs):
            ref = ref.replace("...", "")
            hits = [pid for pid in cards if pid == ref or pid.startswith(ref)]
            cited += hits
    papers = sorted({pid for pid in cited}, key=lambda p: cards[p]["_meta"].get("year") or 0)
    thread = {"id": "X", "name": "跨脉络观察（meta）",
              "question": "哪些信念在多条独立脉络上被同时证伪或同时采纳？这些跨线现象意味着什么？",
              "papers": [{"id": p, "year": cards[p]["_meta"].get("year"), "role": "证据"} for p in papers],
              "trend_note": {"what_changes": "见 cross_thread_observations", "what_stays": "", "abandoned": "",
                             "tensions": "见各条观察中的对立", "next_unclaimed": []},
              "external_anchors": [],
              "threads_summary": [{"id": t["id"], "name": t["name"], "question": t["question"]} for t in data["threads"]]}
    prompt = build_prompt(thread, cards, cross)
    prompt = prompt.replace("### cross_thread_observations", "### cross_thread_observations（本次归纳的主要材料；每条观察都应考虑能否成为一条跨领域 principle 或 tension）")
    prompt += "\n### 全部 thread 一览\n" + "\n".join(f"- {t['id']} {t['name']}: {t['question']}" for t in data["threads"]) + "\n"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "X.prompt.md").write_text(prompt, encoding="utf-8")
    print(f"{len(papers)} cited cards, prompt {len(prompt)} chars", file=sys.stderr)
    result, meta = run_claude(prompt, model)
    result["_meta"] = meta
    (OUT / "X.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"X: {len(result.get('insights', []))} insights, ${meta.get('cost_usd')}", file=sys.stderr)


if __name__ == "__main__":
    main()
