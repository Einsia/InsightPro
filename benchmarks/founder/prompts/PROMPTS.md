# FounderBench prompt protocol v2

Principle: every system receives a word-for-word identical task description, with only a few positions varying under fixed rules; each system appends only its own native material, and native material keeps its original language. Every run records the sha256 of the rendered result for reproduction and cross-checking.

Translation note: the prompt files in this directory are English translations made for this release. The historical runs used the Chinese originals (Section 1 explains why InsightPro's native material was in Chinese), so the prompt hashes recorded by those runs refer to the Chinese texts.

Rendering code: `founder_recon/prompts_v2.py`. Preview command: `python3 -m founder_recon.prompts_v2 preview <task_id>`; the output is written to `preview/`.

## 1. Common task template (`task.en.txt`)

| Slot | Rule |
| --- | --- |
| `{today}` / `{cutoff}` | The day before the cutoff / the cutoff date (exclusive) |
| `{domain_name}` / `{domain_id}` | The insightpro domain name and domain ID |
| `{k}` | The number of ideas the system natively delivers in one run: 10 for InsightPro-API, plain text, and the InsightPro ablation; 1 for IdeaScientist and CoI |
| `{if_multi:…}` / `{if_single:…}` | One of the two is chosen depending on whether k is greater than 1. For k>1 the plural wording is used, plus "ranked by likelihood, substantively different from one another" |

With k=1, the rendered result is byte-for-byte identical to the single-idea text that v1 gave IdeaScientist/CoI; this was checked for all 58 tasks. The existing IdeaScientist (thinking on) and CoI runs can therefore be reused unchanged as v2 runs.

**Language**: the task description is always in English, for these reasons:

- The literature-library retrieval of IdeaScientist, CoI, and plain text recognizes only English terms.
- Switching to a Chinese task would make none of the existing runs reusable.
- InsightPro's native material stays in Chinese: the system prompt (from InsightPro's llms.txt) and the domain entries (the library itself is in Chinese). Its retrieval supports both Chinese and English, and Claude can also handle "Chinese material + English task". This is the same rule as IdeaScientist and CoI using their own English framework prompts: the task is the same, and native material is in its native language. (Since 2026-12-01 the repository's copies of this material are in English by default; the Chinese originals used in these runs are under `zh/`.)

**Known trade-off**: the template keeps v1's wording "not … an added benchmark", while 12 of the 69 targets have a benchmark-type founder paper. The sentence applies equally to all systems, so it does not affect comparisons between systems, but it may lower the absolute hit rate on benchmark-type targets. The leaderboard separately reports results with these targets removed.

## 2. Native material appended by each system (only these are allowed)

| System | Native entry point | Appended content |
| --- | --- | --- |
| InsightPro-API | Claude agent: system + first user message + read-only API tool | The system prompt is `insightpro_system.txt` (adapted from the agent prompt in InsightPro's public llms.txt; see Section 4). The user message first gives all pre-cutoff insights and problems of the target domain (full-exploration mode), then the common task. The card fields are defined by the submit_cards tool |
| Ablation: InsightPro domain entries only | Single call, no tools | The same full domain entries, common task, and card-format instructions (`generate.CARD_FORMAT_EN`) |
| Plain text | Two calls: first write search terms, then generate | The common task, plus fixed instructions for the retrieval step, the titles and abstracts of ≤60 papers retrieved by BM25, and card-format instructions (`generate.PLAIN_WRAPPERS["en"]`) |
| IdeaScientist | `--problem-file` of the native framework | None; the common task is the problem file |
| CoI | `--topic-file` of the native CoI-Agent | None; the common task is the topic file |

**Compression rule for domain entries**: the cap is 130,000 characters, about 70,000 tokens. The full text (statement, mechanism, scope, techniques) is given first; if it exceeds the cap, scope and techniques are omitted; if it still exceeds the cap, only the first source is kept for each entry. Of the 58 tasks, 51 use the full text and 7 omit scope and techniques. Complete entries can all be read via `/api/v1/entries/{id}`, except in the ablation.

## 3. Mapping outputs to cards (scoring looks only at the common fields)

Common fields: title, core_claim, problem, mechanism, why_now, predicted_contribution, evidence. The judges see every field except evidence.

- **InsightPro-API**: submits the common fields with submit_cards. source_entry_ids and entry_usage go in provenance, are saved separately as `provenance.json`, and are not given to the judges.
- **Plain text and the InsightPro ablation**: output JSON cards. When a string contains unescaped quotes, it is repaired automatically before parsing.
- **IdeaScientist**: the final report is mapped to a card by fixed rules (`isci_cell.report_card`).
- **CoI**: the idea text is mapped to a card by section headings (`run_coi.card_from`).

For scoring, each run is given to the judges separately, and only one system's cards are judged at a time. The exception is the InsightPro/plain-text reference results under the v1 prompts, which keep their original records of being judged together in pairs.

## 4. Adaptation of InsightPro's public agent prompt

The original is the "prompt that can be handed directly to an agent" in InsightPro's public `llms.txt`. It was adapted as follows:

1. **BASE is replaced by a local cutoff service**, one port per cutoff date. The public address serves the full, uncut library, which contains the target founder papers. The local cutoff service implements every endpoint used in the original, including `sort=paper_count`.
2. **The disclaimer is replaced by a cutoff notice.**
3. **"Locate the domain / read the domain" becomes "full-exploration mode"**: all entries of the target domain are already in the conversation; other domains are read through the original endpoints when needed.
4. **Removed**:
   - the original sentence on "the user's specific task", replaced by the common task template;
   - the knowledge-distillation example (knowledge-distillation is itself a task domain);
   - multi-agent debate and the selector;
   - the Python client;
   - the note about the temporary domain name.
5. **The output requirements for research ideas are kept**: target problem, borrowed insight, adaptation steps, difference from the closest work, falsifiable predictions, a minimal controlled experiment, failure conditions, Previous work. On submission these are mapped to the common fields.

## 5. Invocation

```bash
export FOUNDER_PLAN=benchmarks/founder_recon/targets_v2/per_target_plan.jsonl
TASKS=$(python3 -c "import json; print(' '.join(json.loads(l)['task_id'] for l in open('benchmarks/founder_bench/tasks.jsonl')))")
# InsightPro-API, plain text, InsightPro ablation: 1 run per task, 10 cards per run
python3 -m founder_recon.run_all --protocol v2 --lang en --systems insightpro_api plain insightpro_ctx --no-judge --k 10 \
    --workers 6 --global-cap 300 --out benchmarks/founder_recon/bench_v2_ideax_plain --cells $TASKS
# IdeaScientist: 2 independent runs per task (output directories _r1 / _r2), 1 idea per run
python3 -m founder_recon.run_isci --protocol v2 --lang en --rounds 1 --cap 12 --max-reads 20 --max-reviews 1 \
    --reader-model claude-haiku-4-5-20251001 --thinking-effort medium --workers 6 --out <dir> --cells $TASKS
# CoI: 2 independent runs per task, 1 idea per run
python3 -m founder_recon.run_coi --protocol v2 --lang en --runs 1 --cheap-model claude-haiku-4-5-20251001 --low-cost \
    --workers 8 --out <dir> --cells $TASKS
# Packaging and scoring
python3 -m founder_recon.bench import && python3 -m founder_recon.bench judge && python3 -m founder_recon.bench report
```

**Models**:

- Main model: claude-opus-4-6 for cutoffs ≤ 2026-01-01, claude-opus-4-8 for cutoffs ≥ 2026-02-01.
- Paper-reading and auxiliary model: claude-haiku-4-5-20251001, with training data up to 2025-07.
- The training-data cutoffs of all generation-side models precede the task cutoffs.

**Thinking**:

- InsightPro-API, plain text, InsightPro ablation: adaptive thinking, effort high (low for the plain-text search-term step).
- Main model of IdeaScientist and CoI: adaptive thinking, effort medium.
- Haiku runs without thinking.

**Relay concurrency cap**: all Claude calls on this machine share one pool of slots (10 before 2026-11-05, raised to 20 afterwards); see `recon_bench/adapters/relay_slots.py`, adjustable with `RELAY_MAX_CONCURRENCY`. Callers covered: the model gateway used by IdeaScientist, `founder_recon.claude` used by InsightPro / plain text, and CoI's Anthropic transport layer. Each request holds one slot while in flight and waits in a queue when all slots are taken. Launching more tasks therefore never exceeds the cap; they only queue.

## 6. InsightPro original system (sealed version) and recon-adjusted versions

The historical experiments imported code from the then-sealed InsightPro system without modifying the source system. The entry points below document the historical experiment protocol; for the scoring entry points provided in this release, see `benchmarks/README.md`. This release does not include the launchers or cutoff databases of these historical campaigns.

| System | Entry point | Prompt | Difference from the sealed version |
|---|---|---|---|
| InsightPro v7 (single agent) | `founder_recon/ideax_v7.py --variant sealed` | `insightpro_v7_recon.md` | Only the changes required by the recon rules: cutoff-library API, no network (web-access wording removed), Claude (Opus 4.6/4.8, 1M context), unified task (k=5), date written as the day before the cutoff; at most 3 correction rounds when the format check fails; the url of in-library papers may be the API path |
| InsightPro v7-R | `founder_recon/ideax_v7.py --variant r` | `insightpro_v7r_recon.md` | On top of v7, replaces InsightPro's own idea-type preferences with the goal of the unified task (see below) |
| InsightPro v7-G | `founder_recon/ideax_v7.py --variant g` | `insightpro_v7g_recon.md` | On top of v7-R, brings InsightPro-API's generation approach into v7's five stages (see below); files, fields, and all of InsightPro's checks are unchanged |
| InsightPro v10 (multi-agent) | `founder_recon/ideax_v10.py` | Sealed prompts + the replacements in `recon_edits()` | Same recon changes as v7; 2 scouts per perspective (12 in total; 30 in the sealed version); the arbiter selects 10 cards (5 in the sealed version) |

**What v7-R changes**: the v7 prompt contains several of InsightPro's own research preferences that conflict with the unified task ("the papers most likely to appear in the next few months"). v7-R replaces them; the five stages, full entries, candidate funnel, prior-work checks, self-rebuttal, and all checks are unchanged:

- Removes the two quotas "at least two of the final five must be explanation/prediction or measurement questions" and "the candidate pool must contain at least two explanation/theory/measurement candidates", replacing them with "there is no quota on candidate types";
- Removes "stitching existing modules into a system or adding a controller/loss/router does not count as a scientific increment", replacing it with the unified task's wording (a core contribution, not an incremental improvement, a survey, or a benchmark); methods, mechanisms, problem settings, and explanatory studies are treated equally;
- The elimination criterion of the rebuttal stage changes from "a combination of existing methods, only adds engineering overhead, no scientific prediction that distinguishes it from existing explanations" to "already done by someone before the cutoff, only an incremental improvement, not yet feasible at the cutoff";
- `why_paper` changes from "which understanding success/failure would change" to "why this paper will appear in the next few months"; the five are ranked by likelihood of appearance.

This goal agrees with InsightPro's own reconstruction mode (`idea_run.py --mode reconstruct`: "reconstruct the papers that will appear next month"). The changes are based on the task text, not on hits for individual targets. To avoid tuning on the evaluation set, v7-R was first trial-run on 6 development tasks (`benchmarks/founder_recon/ideax_v7r_r1/DEV_TASKS.txt`, selected by a fixed rule), and the remaining tasks were run after the prompt was frozen; the leaderboard separately lists the results excluding the development tasks.

```bash
python3.12 -m founder_recon.run_ideax_v7_batch --variant r --tasks <task ids> --out benchmarks/founder_recon/ideax_v7r_r1
```

**What v7-G changes** (on top of v7-R; based on a funnel diagnosis: the roughly 13 candidates per task of v7 / v7-R covered only 5 of the 47 targets, so the bottleneck is candidate generation):

- Ideas are constructed the way InsightPro's official agent prompt (the one InsightPro-API uses) does it: pick a target problem, borrow an insight (possibly from another domain), and spell out the original mechanism and the adaptation steps;
- Stage 1: the file and fields of `SOURCE_TENSIONS.json` are unchanged, but the content changes from "phenomena that existing explanations cannot account for" to "domain trends" (limitations of directions that are advancing but not yet resolved, methods transferable from adjacent domains), at least one per major mechanism cluster;
- Stage 2: about 20 candidates covering every major mechanism cluster, each with title, why_paper, and a likelihood-of-appearance rank; the novelty check eliminates only candidates whose "same core contribution already existed before the cutoff", not those that merely have similar work;
- Stage 3: the top five non-eliminated candidates by rank are written as condensed cards (the mechanism states inputs, outputs, and key steps; at least three prior works);
- Stage 4: only two things are checked: whether someone had already done it before the cutoff, and whether it was feasible at the cutoff; no scripts are written;
- Stage 5: rejected candidates are replaced by the next candidate in the funnel, and five cards are delivered ranked by likelihood of appearance.

Tuning used only the 22 tasks that v7 had not run (`benchmarks/founder_recon/ideax_v7g_dev/TUNING_TASKS.txt`); after freezing, v7-G was run once on the 39 tasks that v7 had run (`insightpro_v7g_r1`) and compared with v7, v7-R, and InsightPro-API on the same 47 targets.

## 7. InsightPro single-agent release version (v4 prompts) and recon versions

Entry point `founder_recon/ideax_single.py` (imports the runtime code and sealed templates of InsightPro `system/IdeaX single agent/current`; the template hashes match the release record). The recon rule changes are the same as for v7: cutoff-library entries and API, no network (the web-access paragraphs and the web_search tool are removed, the "web access must be observed" check is skipped, and the url of in-library papers is the API path), the date is the day before the cutoff, Claude Opus 4.6/4.8 (1M context, effort high), and the domain goal is replaced by the unified task (k=5). The session format, the two format-repair rounds, and all other checks are InsightPro's originals. InsightPro's checks hard-code 5 cards, so each task is run independently twice and the two runs are combined into 10 cards.

| Version | `--variant` | Changes relative to the sealed template |
|---|---|---|
| Sealed | `sealed` | Only the recon rule changes |
| single-R | `r` | Replaces preferences such as "new and worth developing into a paper" and "bold attempts are encouraged; do not choose only safe, small improvements" with the goal of the unified task: most likely to appear in the next few months, ranked by likelihood of appearance (`R_EDITS`, 9 places) |
| single-R2 | `r2` | single-R plus three wording changes (`R2_EDITS`): first list 15–20 candidates in different directions in `/work/out/CANDIDATES.md`, ranked by likelihood of appearance, then pick 5; turn the fields that the program checks into a pre-delivery self-check list; keep IDEA.md / SEARCH_LOG.md brief |
| Control | `api` | Same framework, with the research requirements replaced by InsightPro-API's prompt (`insightpro_system.txt`) |

Tuning used only the 22 tasks that v7 had not run; after single-R2 was frozen (hash in `benchmarks/founder_recon/ideax_single_r2_r1/FROZEN_PROMPT.txt`), it was run twice on the 39 tasks that v7 had run. There is also a diagnostic experiment (single-R's research requirements placed in InsightPro-API's API-calling setup, `prompts/insightpro_single_r_api.txt`); it is not an InsightPro single-agent system and is not in the main table.
