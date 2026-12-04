"""Stage 0b: resolve corpus papers on Semantic Scholar and pull reference edges.

Resolution order: arXiv id, DOI, then title search. Output survey/s2.jsonl, one
line per corpus paper: {paper_id, s2_id, s2_title, match, references:[{s2_id,
title, year, arxiv, citationCount}]}. Reference lists are the raw material for
thread building; papers outside the corpus are kept as external anchors.
"""
from __future__ import annotations

import os
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,title,year,externalIds,citationCount"
LIB = os.environ.get("INSIGHTPRO_PAPER_LIBRARY", "/shared/autoresearch/paper-library")


def get(url: str, retries: int = 10):
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ideax-survey/0.1"}), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code == 429:
                # Keyless access shares one global pool; back off hard and keep going.
                time.sleep(30 * (attempt + 1))
                continue
            if exc.code >= 500:
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            time.sleep(5 * (attempt + 1))
    return None


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def resolve(rec: dict) -> tuple[dict | None, str]:
    if rec.get("arxiv_id"):
        hit = get(f"{API}/paper/arXiv:{rec['arxiv_id']}?fields={FIELDS}")
        if hit:
            return hit, "arxiv"
    if rec.get("doi"):
        hit = get(f"{API}/paper/DOI:{rec['doi']}?fields={FIELDS}")
        if hit:
            return hit, "doi"
    q = urllib.parse.quote(rec["title"])
    hits = get(f"{API}/paper/search?query={q}&limit=5&fields={FIELDS}") or {}
    for hit in hits.get("data", []):
        if norm(hit.get("title")) == norm(rec["title"]):
            return hit, "title"
    return None, "unresolved"


def main() -> None:
    idx = {}
    for line in open(f"{LIB}/data/paper-index.jsonl", encoding="utf-8"):
        d = json.loads(line)
        idx[d["paper_id"]] = d
    corpus = [json.loads(l) for l in open("survey/corpus.jsonl", encoding="utf-8")]
    done = {}
    try:
        for line in open("survey/s2.jsonl", encoding="utf-8"):
            d = json.loads(line)
            done[d["paper_id"]] = d
    except FileNotFoundError:
        pass
    out = open("survey/s2.jsonl", "a", encoding="utf-8")
    for i, p in enumerate(corpus):
        if p["paper_id"] in done:
            continue
        rec = idx[p["paper_id"]]
        hit, how = resolve(rec)
        item = {"paper_id": p["paper_id"], "match": how, "s2_id": None, "references": []}
        if hit:
            item.update(s2_id=hit["paperId"], s2_title=hit.get("title"), s2_year=hit.get("year"),
                        citationCount=hit.get("citationCount"))
            refs = get(f"{API}/paper/{hit['paperId']}/references?fields={FIELDS}&limit=500") or {}
            for r in refs.get("data", []):
                cp = r.get("citedPaper") or {}
                if cp.get("paperId"):
                    item["references"].append({
                        "s2_id": cp["paperId"], "title": cp.get("title"), "year": cp.get("year"),
                        "arxiv": (cp.get("externalIds") or {}).get("ArXiv"),
                        "citationCount": cp.get("citationCount")})
        out.write(json.dumps(item, ensure_ascii=False) + "\n"); out.flush()
        print(f"{i+1}/{len(corpus)} {how:10s} refs={len(item['references']):3d} {rec['title'][:60]}", file=sys.stderr)
        time.sleep(3.0)


if __name__ == "__main__":
    main()
