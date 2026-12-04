"""litgraph 冲突检查：拿 idea 的假设去 950 条研究线里查有没有已知结论与之矛盾。

  python3 survey/litgraph_check.py --idea <path/to/idea_card.md> [--model opus] [--out x.json]

和 judge.py 的 insight 库检查互补：
  - insight 库（post-training）是"命题级"的，能直接否决；
  - litgraph 是"领域地图"级，给的是"这条线里已经有人做过/已经发现 X 不成立"，
    更适合回答"这个 idea 落在哪个研究线上、那条线已经知道什么"。
输出：{"lines": [{tag, name, dir, n, problems, insights, relation}], "verdict": "conflict|covered|novel|unclear", "why": "..."}
"""
from __future__ import annotations

import argparse, json, os, re, subprocess, sys
from pathlib import Path

# Point these at a litgraph checkout: LITGRAPH_ROOT (default: the current directory),
# LITGRAPH_QUERY (default: <root>/tools/query_ideax.py) and LITGRAPH_PYTHON
# (default: the interpreter running this script, which must have the embedding
# dependencies installed).
LIT = Path(os.environ.get('LITGRAPH_ROOT', '.'))
QUERY = Path(os.environ.get('LITGRAPH_QUERY', str(LIT / 'tools/query_ideax.py')))
PY = os.environ.get('LITGRAPH_PYTHON', sys.executable)
sys.path.insert(0, str(Path(__file__).resolve().parent))
from claude_cli import call_and_report  # noqa: E402

PROMPT = """你在检查一个研究想法是否与领域里已有的结论冲突。下面是这个想法，以及从 950 条研究线里检索到的相关线（含它们的核心问题、洞见和支撑论文数）。

## 想法
{idea}

## 相关研究线
{lines}

请判断：

1. **每条线**和这个想法的关系：
   - `already_done`：这条线的洞见已经覆盖了想法的核心机制（说明是哪条洞见）。
   - `contradicts`：这条线的洞见与想法的假设冲突（说明是哪条洞见、它的 scope 是否覆盖）。
   - `supports`：这条线的洞见支持想法的假设。
   - `related`：只是同一领域，没有直接关系。

2. **整体判断**（`verdict`）：
   - `conflict`：有至少一条 `contradicts` 且 scope 覆盖，想法的核心假设不成立。
   - `covered`：想法的核心机制已被某条线的洞见覆盖，需要说明比它多什么。
   - `novel`：相关线里都没有覆盖或冲突。
   - `unclear`：检索到的线不相关，需要换关键词重查。

注意：洞见后面的「N 篇支撑」是证据强度，只有 2 篇的是弱证据，不能据此断言 conflict。

只输出 JSON（不要别的文字，字符串里不要出现英文双引号）：
{{"lines": [{{"tag": "…", "relation": "already_done|contradicts|supports|related",
   "insight": "命中的洞见原文（没有就空串）", "why": "一句话"}}],
  "verdict": "conflict|covered|novel|unclear",
  "why": "两句话：整体判断依据，以及想法需要补充什么才能成立"}}
"""


def query(idea: str, k: int = 8) -> list:
    """用 idea 的前两段做检索（太长会稀释语义）。"""
    q = re.sub(r'\s+', ' ', idea)[:600]
    p = subprocess.run([PY, str(QUERY), q, '--k', str(k), '--neighbours', '2', '--json'],
                       capture_output=True, text=True, timeout=600,
                       env={**__import__('os').environ, 'CUDA_VISIBLE_DEVICES': '3'})
    if p.returncode != 0:
        raise RuntimeError(p.stderr[-500:])
    return json.loads(p.stdout)


def format_lines(hits: list) -> str:
    out = []
    for d in hits:
        out.append(f"### [{d['tag']}] {d['name']}（{d['dir']}，{d['n']} 篇，相似度 {d['score']}）")
        for p in d['problems'][:2]:
            out.append(f"- 问题：{p}")
        for i in d['insights']:
            out.append(f"- 洞见：{i['text']}（{i['support']} 篇支撑）")
        for y in d.get('neighbours') or []:
            out.append(f"- 相邻线 [{y['tag']}] {y['name']}：")
            for i in y['insights']:
                out.append(f"    - {i['text'][:300]}（{i['support']} 篇）")
        out.append('')
    return '\n'.join(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--idea', required=True, type=Path)
    ap.add_argument('--model', default='opus')
    ap.add_argument('--k', type=int, default=8)
    ap.add_argument('--out', type=Path, default=None)
    ap.add_argument('--sleep', type=float, default=0.0)
    a = ap.parse_args()
    idea = a.idea.read_text(encoding='utf-8')
    hits = query(idea, a.k)
    print(f'检索到 {len(hits)} 条线', file=sys.stderr)
    report, _ = call_and_report(f"{PROMPT.format(idea=idea[:4000], lines=format_lines(hits))}",
                                a.model, sleep=a.sleep)
    report['idea_file'] = str(a.idea)
    report['retrieved'] = [{'tag': d['tag'], 'name': d['name'], 'dir': d['dir'], 'score': d['score']}
                           for d in hits]
    out = a.out or a.idea.with_suffix('.litgraph.json')
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"\nverdict: {report.get('verdict')}  {str(report.get('why'))[:120]}")
    for l in report.get('lines', []):
        if l.get('relation') in ('contradicts', 'already_done'):
            print(f"  [{l['relation']}] {l.get('tag')}: {str(l.get('why'))[:100]}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
