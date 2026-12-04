"""Stage 0b (batch variant): resolve corpus papers on Semantic Scholar with as few
requests as possible, and pull their reference lists in the same call.

Keyless S2 access shares one global rate pool, so the per-paper fetcher stalls
in 429 back-off. The batch endpoint accepts up to 500 ids per POST and returns
nested `references.*` fields, so ids known up front (arXiv, DOI) cost one or two
requests in total. Papers with neither id fall back to a title match request,
spaced widely.

Output: survey/s2.jsonl  (same schema as s2_edges.py)
"""
from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.semanticscholar.org/graph/v1"
REF_FIELDS = "references.paperId,references.title,references.year,references.externalIds,references.citationCount"
FIELDS = "paperId,title,year,externalIds,citationCount," + REF_FIELDS
HEADERS = {"User-Agent": "ideax-survey/0.1", "Content-Type": "application/json"}


def call(url: str, data: dict | None = None, retries: int = 12):
    for attempt in range(retries):
        req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers=HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            wait = 20 * (attempt + 1) if exc.code == 429 else 5 * (attempt + 1)
            print(f"  HTTP {exc.code}, sleeping {wait}s", file=sys.stderr)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError) as exc:
            print(f"  {exc}, sleeping 10s", file=sys.stderr)
            time.sleep(10)
    return None


def norm(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).strip()


def pack(paper_id: str, how: str, hit: dict | None) -> dict:
    item = {"paper_id": paper_id, "match": how if hit else "unresolved", "s2_id": None, "references": []}
    if hit:
        item.update(s2_id=hit["paperId"], s2_title=hit.get("title"), s2_year=hit.get("year"),
                    citationCount=hit.get("citationCount"))
        for cp in hit.get("references") or []:
            if cp and cp.get("paperId"):
                item["references"].append({"s2_id": cp["paperId"], "title": cp.get("title"), "year": cp.get("year"),
                                           "arxiv": (cp.get("externalIds") or {}).get("ArXiv"),
                                           "citationCount": cp.get("citationCount")})
    return item


def main() -> None:
    corpus = [json.loads(l) for l in open("survey/corpus.jsonl", encoding="utf-8")]
    results: dict[str, dict] = {}
    # 1) batch by known ids
    keyed = [(c, f"ARXIV:{c['arxiv_id']}") for c in corpus if c.get("arxiv_id")]
    keyed += [(c, f"DOI:{c['doi']}") for c in corpus if not c.get("arxiv_id") and c.get("doi")]
    for start in range(0, len(keyed), 100):
        chunk = keyed[start:start + 100]
        print(f"batch {start}-{start+len(chunk)}", file=sys.stderr)
        hits = call(f"{API}/paper/batch?fields={FIELDS}", {"ids": [k for _, k in chunk]}) or []
        for (c, key), hit in zip(chunk, hits):
            results[c["paper_id"]] = pack(c["paper_id"], key.split(":")[0].lower(), hit)
        time.sleep(3)
    # 2) title match for the rest
    rest = [c for c in corpus if c["paper_id"] not in results]
    print(f"{len(rest)} papers need title match", file=sys.stderr)
    for i, c in enumerate(rest):
        q = urllib.parse.quote(c["title"])
        hit = call(f"{API}/paper/search/match?query={q}&fields={FIELDS}")
        data = (hit or {}).get("data") or []
        match = data[0] if data and norm(data[0].get("title")) == norm(c["title"]) else None
        results[c["paper_id"]] = pack(c["paper_id"], "title", match)
        print(f"  {i+1}/{len(rest)} {'ok ' if match else 'MISS'} {c['title'][:60]}", file=sys.stderr)
        time.sleep(4)
    with open("survey/s2.jsonl", "w", encoding="utf-8") as f:
        for c in corpus:
            f.write(json.dumps(results[c["paper_id"]], ensure_ascii=False) + "\n")
    resolved = sum(1 for r in results.values() if r["s2_id"])
    refs = sum(len(r["references"]) for r in results.values())
    print(f"resolved {resolved}/{len(corpus)}, {refs} reference edges", file=sys.stderr)


if __name__ == "__main__":
    main()
