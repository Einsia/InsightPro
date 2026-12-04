"""Stage 3b: adversarial evidence retrieval for each candidate insight.

Two sources, both judged by a cheap model against the insight's sub_claims and
negations rather than against the statement as a whole (embeddings do not
encode stance; a judge does):

1. Corpus cards: every card is scored support / contradict / irrelevant in one
   call per insight (compact cards fit comfortably in context).
2. Full library: FTS5 over 1.38M pages with the insight's keywords and
   negations, restricted to papers outside the corpus; top pages are judged the
   same way. This is where counter-evidence the oral-heavy corpus lacks comes from.

Usage: python3 survey/evidence.py [--top-pages 30] [--insight post-training/...]
Output: survey/evidence/<slug>.json ; insight files are not modified here.
"""
from __future__ import annotations

import os
import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from llm import chat, pmap  # noqa: E402
from threads import compact_card  # noqa: E402

LIB = os.environ.get("INSIGHTPRO_PAPER_LIBRARY", "/shared/autoresearch/paper-library")
CARDS = Path("survey/cards")
INS = Path("survey/insights")
OUT = Path("survey/evidence")

JUDGE = """你是一名严格的审稿人。给定一条候选 insight（含它的 sub_claims 与 negations）和一组材料，逐条判断每份材料对该 insight 的立场。
判断标准：
- support：材料的结果直接支持某条 sub_claim（写明是哪条，以及支持的具体证据）。
- contradict：材料的结果支持某条 negation，或在某个条件下削弱 statement（写明条件）。
- irrelevant：只是话题相近，没有可用来支持或反驳的具体结果。
宁可判 irrelevant，不要把"话题相关"当成"支持"。**只输出 support 或 contradict 的材料，irrelevant 的一律省略**。严格输出 JSON：
{"verdicts": [{"ref": "<材料编号>", "stance": "support | contradict", "claim": "对应的 sub_claim 或 negation 原文", "evidence": "不超过 50 字，引用材料中的具体结果", "condition": "contradict 时：在什么条件下削弱（不超过 30 字）；否则 null"}]}
每份材料最多一条 verdict。对 irrelevant 的材料不要输出任何内容；如果没有任何 support 或 contradict，输出 {"verdicts": []}。绝不要把"与本 insight 无关"写成 contradict。"""


def insight_block(ins: dict) -> str:
    hooks = ins.get("search_hooks") or {}
    return "\n".join([f"statement: {ins['statement']}", f"level: {ins.get('level')}", f"scope: {ins.get('scope')}",
                      "sub_claims:"] + [f"  - {c}" for c in hooks.get("sub_claims", [])] +
                     ["negations:"] + [f"  - {n}" for n in hooks.get("negations", [])])


_UNRELATED = re.compile(r"无关|不适用|不相关|不涉及|未涉及|无任何.{0,12}结果|irrelevant|unrelated|not applicable")


def _salvage(text: str) -> list[dict]:
    """Recover the complete verdict objects from a JSON reply cut off mid-array."""
    out = []
    for m in re.finditer(r"\{[^{}]*\"ref\"[^{}]*\}", text):
        try:
            item = json.loads(m.group(0))
        except json.JSONDecodeError:
            continue
        if item.get("stance") in ("support", "contradict"):
            out.append(item)
    return out


def judge(ins: dict, materials: list[tuple[str, str]]) -> list[dict]:
    body = "\n\n".join(f"### 材料 {ref}\n{text}" for ref, text in materials)
    messages = [{"role": "system", "content": JUDGE},
                {"role": "user", "content": f"## 候选 insight\n{insight_block(ins)}\n\n## 材料\n{body}"}]
    text, _ = chat(messages, json_mode=True, max_tokens=8000, temperature=0.0)
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{"):]
    try:
        verdicts = json.loads(text).get("verdicts", [])
    except json.JSONDecodeError:
        verdicts = _salvage(text)
        print(f"  truncated reply; salvaged {len(verdicts)} verdicts", file=sys.stderr, flush=True)
    # A looping reply repeats materials; keep the first verdict per material.
    # A forced-stance reply labels irrelevant material as contradict with an
    # "unrelated" reason; drop those.
    seen, unique = set(), []
    for v in verdicts:
        blob = f"{v.get('evidence','')} {v.get('condition','')}"
        if v.get("stance") == "contradict" and _UNRELATED.search(blob):
            continue
        if v.get("ref") not in seen:
            seen.add(v.get("ref"))
            unique.append(v)
    return unique


def corpus_evidence(ins: dict, cards: dict[str, dict]) -> list[dict]:
    cited = set(re.findall(r"\[(\w+)\]", json.dumps(ins, ensure_ascii=False)))
    materials = [(pid, compact_card(c)) for pid, c in cards.items()]
    verdicts = []
    for start in range(0, len(materials), 25):
        for v in judge(ins, materials[start:start + 25]):
            if v.get("stance") in ("support", "contradict"):
                v["source"] = "corpus"
                v["already_cited"] = v.get("ref") in cited
                v["title"] = cards.get(str(v.get("ref")), {}).get("_meta", {}).get("title")
                verdicts.append(v)
    return verdicts


def fts_query(terms: list[str]) -> str:
    cleaned = []
    for t in terms:
        t = re.sub(r"[^A-Za-z0-9 \-]", " ", t).strip()
        if t:
            cleaned.append('"' + t + '"')  # always quote: bare tokens like R1 parse as column names
    return " OR ".join(cleaned)


def library_evidence(ins: dict, db: sqlite3.Connection, corpus_docs: set[str], top: int) -> list[dict]:
    hooks = ins.get("search_hooks") or {}
    query = fts_query(hooks.get("keywords", []))
    if not query:
        return []
    rows = db.execute(
        "select p.doc_id, p.page, d.title, d.venue, d.year, snippet(pages_fts, 0, '', '', ' … ', 64), bm25(pages_fts) "
        "from pages_fts join pages p on p.rowid = pages_fts.rowid join documents d on d.doc_id = p.doc_id "
        "where pages_fts match ? and d.is_primary = 1 order by bm25(pages_fts) limit ?",
        (query, top * 4)).fetchall()
    seen, materials, meta = set(), [], {}
    for doc_id, page, title, venue, year, snippet, score in rows:
        if doc_id in corpus_docs or doc_id in seen:
            continue
        seen.add(doc_id)
        text = db.execute("select text from pages where doc_id=? and page=?", (doc_id, page)).fetchone()[0]
        ref = f"L{len(materials)+1}"
        materials.append((ref, f"{title} ({venue} {year}), page {page}\n{text[:3500]}"))
        meta[ref] = {"doc_id": doc_id, "page": page, "title": title, "venue": venue, "year": year}
        if len(materials) >= top:
            break
    verdicts = []
    for start in range(0, len(materials), 10):
        for v in judge(ins, materials[start:start + 10]):
            if v.get("stance") in ("support", "contradict"):
                v.update(meta.get(v.get("ref"), {}))
                v["source"] = "library"
                verdicts.append(v)
    return verdicts


def slug(ins: dict) -> str:
    return re.sub(r"[^A-Za-z0-9\-]+", "-", ins["id"].split("/", 1)[-1]).strip("-")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--top-pages", type=int, default=30)
    ap.add_argument("--insight", default="")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    cards = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in CARDS.glob("*.json")}
    corpus_docs = {c["_meta"]["doc_id"] for c in cards.values() if c["_meta"].get("doc_id")}
    insights = []
    for path in sorted(INS.glob("*.json")):
        for ins in json.loads(path.read_text(encoding="utf-8")).get("insights", []):
            ins["_thread"] = path.stem
            if not args.insight or ins["id"] == args.insight:
                insights.append(ins)
    todo = [i for i in insights if not (OUT / f"{slug(i)}.json").exists() or args.insight]
    print(f"{len(todo)} insights to check", file=sys.stderr)

    def work(ins: dict) -> dict:
        db = sqlite3.connect(f"{LIB}/raw/fulltext/fulltext.sqlite")
        corpus = corpus_evidence(ins, cards)
        library = library_evidence(ins, db, corpus_docs, args.top_pages)
        return {"id": ins["id"], "thread": ins["_thread"], "statement": ins["statement"],
                "corpus": corpus, "library": library,
                "summary": {"support": sum(v["stance"] == "support" for v in corpus + library),
                            "contradict": sum(v["stance"] == "contradict" for v in corpus + library),
                            "new_support": sum(v["stance"] == "support" and not v.get("already_cited") for v in corpus),
                            "new_contradict": sum(v["stance"] == "contradict" and not v.get("already_cited") for v in corpus)}}

    def work_and_save(ins: dict) -> str:
        result = work(ins)
        (OUT / f"{slug(ins)}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        s = result["summary"]
        return f"{ins['id']}: +{s['support']} -{s['contradict']} (new: +{s['new_support']} -{s['new_contradict']})"

    for ins, outcome in zip(todo, pmap(work_and_save, todo, workers=args.workers)):
        print(f"FAILED {ins['id']}: {outcome}" if isinstance(outcome, Exception) else outcome, file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
