# system/survey — how the InsightPro library is built

This folder is the auto-survey pipeline that produced the InsightPro library: the papers are turned into
contribution cards, the cards into research threads, the threads into insights, and every insight is checked
against the full paper library for counter-evidence. `DESIGN.md` is the design note (in Chinese, as written).

| Stage | Script | Output |
|---|---|---|
| 0 select | `s2_batch.py`, `s2_edges.py` | corpus, Semantic Scholar citation edges |
| 1 cards | **not included — see below** | `cards/<paper_id>.json`, one contribution card per paper |
| 2 threads | `threads.py`, `cross_insights.py` | `threads.json`: 8–15 threads with a trend note each |
| 3a insights | `insights.py` | candidate insights per thread |
| 3b evidence | `evidence.py` | support / contradict verdicts from corpus cards and the full library |
| 4 export | `export.py` | `references/insights/` markdown + `INDEX.md` |

## What is and is not in this folder

`cards.py`, the Stage 1 prompt, is **missing**: in every surviving copy of the pipeline it is a file of zero
bytes, so the prompt that generated the cards cannot be recovered and has not been published rather than
published as an empty file. `external_positives.py` (a backtest helper) was lost the same way and is also
omitted. Everything else here is the code as it ran.

The cards themselves are intact in the library (`insight_lib/cards/*.json` in
[`Einsia/InsightPro`](https://huggingface.co/datasets/Einsia/InsightPro)), and their fields show what Stage 1
asked for: `thesis`, `claim_type`, `problem {statement, why_hard, why_it_matters, prior_attempts}`,
`prior_assumption`, the author's bet, the evidence strength, what it enables and what it makes obsolete.

## Prompts

The prompts are Python string constants next to the code that uses them, so that they cannot drift from it:

- `threads.py` → `INSTRUCTIONS`: group the cards into threads and write a trend note per thread.
- `insights.py` → `INSTRUCTIONS`: induce insights from a trend note and its cards. An insight is defined as
  "the derivative of a thread, not a paper abstract", in three kinds — `method` (what to do, with its
  conditions and cost), `taste` (what not to do, with what it rules out) and `anomaly` (where the evidence
  does not add up) — plus `tension` where two supported principles conflict.
- `evidence.py` → `JUDGE`: judge each retrieved passage as support or contradict with respect to the
  insight's `sub_claims` and `negations`.

## Running it

The scripts expect the paths of the machine the library was built on. Three are configurable:

| Variable | Default | Meaning |
|---|---|---|
| `INSIGHTPRO_PAPER_LIBRARY` | `/shared/autoresearch/paper-library` | full-text paper library (SQLite FTS5 over 1.38M pages) |
| `LITGRAPH_ROOT` | a private path | litgraph checkout used by `litgraph_check.py` |
| `LITGRAPH_PYTHON` | a private path | interpreter with the embedding dependencies |
| `IDEAX_CLAUDE_BIN`, `IDEAX_HTTPS_PROXY` | host defaults | model CLI and egress proxy used by `claude_cli.py` |

Model calls go through `claude_cli.py` (a CLI subprocess) or `llm.py` (an OpenAI-compatible relay). Neither
carries a key in the code; both read credentials from the environment or the CLI's own settings file.

Stage 2 and Stage 3a were run with a strong model over each thread; Stage 1 and the evidence judging used a
cheaper model. One insight file carries `statement`, `prior_belief`, `turning_point`, at least three
`evidence` entries, `counter_evidence`, `scope`, `rules_out`, `implies` and `search_hooks`.
