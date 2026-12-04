"""Stage 4 prep: write candidate insights as markdown files for curation.

One file per insight under references/insights/<domain>/<slug>.md with YAML
frontmatter (the schema in docs/insight-pipeline.md) and a body that lays out
evidence, counter-evidence found by evidence.py, and a curation checklist.
INDEX.md is regenerated from all files. Existing files whose frontmatter has
status != draft are left untouched: reviewed insights belong to the human.

Usage: python3 survey/export.py [--domain post-training]
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

INS = Path("survey/insights")
EV = Path("survey/evidence")
CARDS = Path("survey/cards")
ROOT = Path("references/insights")


def slug_of(ins: dict) -> str:
    return re.sub(r"[^A-Za-z0-9\-]+", "-", ins["id"].split("/", 1)[-1]).strip("-")


def yaml_list(items, indent="  ") -> str:
    if not items:
        return " []"
    return "\n" + "\n".join(f"{indent}- {json.dumps(x, ensure_ascii=False)}" for x in items)


def _first_stamp(path: Path) -> str | None:
    """The date this file was first induced, so re-exporting is idempotent."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"trigger: survey, change: induced from thread [^,]+, by: [^}]+}", text)
    m2 = re.search(r"\{at: (\d{4}-\d{2}-\d{2}), trigger: survey", text)
    return m2.group(1) if m2 else None


_KIND_BY_LEVEL = {"method": "method", "mechanism": "method",
                  "taste": "taste", "dead_end": "taste",
                  "anomaly": "anomaly", "observation": "anomaly",
                  "tension": "tension", "principle": "taste"}


def _kind_of(ins: dict) -> str:
    """Infer the category for pre-split insights, which carry only a level."""
    return _KIND_BY_LEVEL.get(str(ins.get("level")), "taste")


def frontmatter(ins: dict, domain: str, today: str) -> str:
    hooks = ins.get("search_hooks") or {}
    lines = ["---",
             f"id: {domain}/{slug_of(ins)}",
             f"kind: {ins.get('kind') or _kind_of(ins)}",
             f"level: {ins.get('level')}",
             f"statement: {json.dumps(ins.get('statement'), ensure_ascii=False)}",
             f"prior_belief: {json.dumps(ins.get('prior_belief'), ensure_ascii=False)}",
             # method: what it is good for and what it costs. An insight that cannot
             # name its cost is usually a restatement of a paper's abstract.
             f"works_when: {json.dumps(ins.get('works_when'), ensure_ascii=False)}",
             f"cost: {json.dumps(ins.get('cost'), ensure_ascii=False)}",
             # anomaly: the reading that does not add up. These need no prior_belief —
             # ResNet started from "deeper trains worse despite strictly more capacity",
             # which overturns nothing and is still where the idea came from.
             f"expectation: {json.dumps(ins.get('expectation'), ensure_ascii=False)}",
             f"discrepancy: {json.dumps(ins.get('discrepancy'), ensure_ascii=False)}",
             f"attribution: {json.dumps(ins.get('attribution'), ensure_ascii=False)}",
             f"turning_point:{yaml_list(ins.get('turning_point'))}",
             f"evidence:{yaml_list(ins.get('evidence'))}",
             f"counter_evidence:{yaml_list(ins.get('counter_evidence'))}",
             f"scope: {json.dumps(ins.get('scope'), ensure_ascii=False)}",
             f"rules_out: {json.dumps(ins.get('rules_out'), ensure_ascii=False)}",
             f"implies:{yaml_list(ins.get('implies'))}",
             f"revival_condition: {json.dumps(ins.get('revival_condition'), ensure_ascii=False)}",
             "search_hooks:",
             f"  keywords:{yaml_list(hooks.get('keywords'), '    ')}",
             f"  sub_claims:{yaml_list(hooks.get('sub_claims'), '    ')}",
             f"  negations:{yaml_list(hooks.get('negations'), '    ')}",
             "spawned_ideas: []",
             "spawned_vetoes: []",
             f"confidence: {ins.get('confidence')}",
             f"valid_as_of: {today[:7]}",
             "status: draft",
             f"thread: {ins.get('_thread')}",
             "history:",
             f"  - {{at: {today}, trigger: survey, change: induced from thread {ins.get('_thread')}, by: survey/insights.py}}",
             "---"]
    return "\n".join(lines)


def paper_title(ref: str, cards: dict) -> str:
    card = cards.get(str(ref))
    if card:
        m = card["_meta"]
        return f"{m['title']} ({m.get('venue')} {m.get('year')})"
    return str(ref)


def body(ins: dict, ev: dict | None, cards: dict) -> str:
    kind = ins.get("kind") or _kind_of(ins)
    out = [f"# {ins.get('statement')}", "",
           f"**kind** {kind} · **level** {ins.get('level')} · **thread** {ins.get('_thread')}"
           f" · **confidence** {ins.get('confidence')}", "",
           "## 为什么这不是常识", ins.get("why_nontrivial") or "", ""]
    if kind == "method":
        out += ["## 何时有效 / 代价",
                f"- 有效条件：{ins.get('works_when')}",
                f"- 代价：{ins.get('cost')}", ""]
    elif kind == "anomaly":
        out += ["## 反常读数",
                f"- 本来预期：{ins.get('expectation')}",
                f"- 实测差距：{ins.get('discrepancy')}",
                f"- 归因：{ins.get('attribution')}", ""]
    if str(ins.get("prior_belief") or "").strip() not in ("", "null", "None"):
        out += ["## 旧观念 → 翻转点", f"- 旧观念：{ins.get('prior_belief')}"]
    else:
        out += ["## 转折点"]
    out += [f"- 翻转点：{t}" for t in ins.get("turning_point") or []]
    out += ["", "## 证据"] + [f"- {e}" for e in ins.get("evidence") or []]
    out += ["", "## 反例 / 削弱条件（归纳时）"] + [f"- {c}" for c in ins.get("counter_evidence") or []]
    if ev:
        s = ev["summary"]
        out += ["", f"## 对抗检索结果（evidence.py：+{s['support']} / −{s['contradict']}）"]
        contra = [v for v in ev["corpus"] + ev["library"] if v["stance"] == "contradict"]
        support_new = [v for v in ev["corpus"] if v["stance"] == "support" and not v.get("already_cited")]
        support_lib = [v for v in ev["library"] if v["stance"] == "support"]
        if contra:
            out += ["", "### 反驳 / 削弱"]
            for v in contra:
                src = paper_title(v.get("ref"), cards) if v["source"] == "corpus" else f"{v.get('title')} ({v.get('venue')} {v.get('year')}) p.{v.get('page')}"
                out.append(f"- **{src}** — {v.get('evidence')}" + (f"（条件：{v['condition']}）" if v.get("condition") else "") + f" ← 对应：{v.get('claim')}")
        if support_new or support_lib:
            out += ["", "### 归纳时未引用的新支持"]
            for v in support_new + support_lib:
                src = paper_title(v.get("ref"), cards) if v["source"] == "corpus" else f"{v.get('title')} ({v.get('venue')} {v.get('year')}) p.{v.get('page')}"
                out.append(f"- {src} — {v.get('evidence')}")
    out += ["", "## 它排除什么", ins.get("rules_out") or "", "",
            "## 它指向什么"] + [f"- {i}" for i in ins.get("implies") or []]
    if ins.get("level") == "dead_end":
        out += ["", "## 复活条件", ins.get("revival_condition") or ""]
    out += ["", "## Curation", "- [ ] accept　- [ ] reject　- [ ] rewrite", "- 备注：", ""]
    return "\n".join(out)


def parse_status(path: Path) -> str:
    m = re.search(r"(?m)^status:\s*(\S+)", path.read_text(encoding="utf-8"))
    return m.group(1) if m else "draft"


def write_index() -> None:
    rows = []
    for path in sorted(ROOT.rglob("*.md")):
        if path.name == "INDEX.md":
            continue
        text = path.read_text(encoding="utf-8")
        get = lambda k: (re.search(rf"(?m)^{k}:\s*(.+)$", text) or [None, ""])[1].strip().strip('"')
        rows.append((get("id"), get("kind") or "?", get("level"), get("confidence"),
                     get("status"), get("valid_as_of"), get("statement"), path.relative_to(ROOT)))
    lines = ["# Insight index", "",
             "每行一条。精读时打开对应文件。`status` 为 draft 的条目尚未人审，引用时须注明。", "",
             "三类分工：**method** 正向可复用的构造做法（generator 拿它当素材）；"
             "**anomaly** 反常读数，是 idea 的起点（不需要推翻任何信念）；"
             "**taste** 负向筛选标准（judge 与 generator 用它排除低价值方向）；"
             "**tension** 两条都有证据的做法互相矛盾。", "",
             "| id | kind | level | conf | status | as of | statement |",
             "|---|---|---|---|---|---|---|"]
    for id_, kind, level, conf, status, asof, stmt, rel in rows:
        lines.append(f"| [{id_}]({rel}) | {kind} | {level} | {conf} | {status} | {asof} | {stmt} |")
    (ROOT / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--domain", default="post-training")
    args = ap.parse_args()
    today = time.strftime("%Y-%m-%d")
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in CARDS.glob("*.json")}
    (ROOT / args.domain).mkdir(parents=True, exist_ok=True)
    written = skipped = 0
    for path in sorted(INS.glob("*.json")):
        for ins in json.loads(path.read_text(encoding="utf-8")).get("insights", []):
            ins["_thread"] = path.stem
            target = ROOT / args.domain / f"{slug_of(ins)}.md"
            if target.exists() and parse_status(target) != "draft":
                skipped += 1
                continue
            ev_path = EV / f"{slug_of(ins)}.json"
            ev = json.loads(ev_path.read_text(encoding="utf-8")) if ev_path.exists() else None
            stamp = _first_stamp(target) or today
            target.write_text(frontmatter(ins, args.domain, stamp) + "\n\n" + body(ins, ev, cards),
                              encoding="utf-8")
            written += 1
    write_index()
    print(f"wrote {written}, kept {skipped} reviewed")


if __name__ == "__main__":
    main()
