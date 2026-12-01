# Model endpoints — 2026-12-01

The model endpoint defaults now point to the official APIs (`https://api.openai.com/v1`,
`https://api.anthropic.com`). Set `OPENAI_BASE_URL`, `ANTHROPIC_BASE_URL` and `INSIGHTPRO_GENERATION_BASE_URL` to use
another endpoint you are entitled to; the sandbox web proxy now blocks the hosts of whatever endpoints are configured.
Experiment outputs are unchanged.

# Paper on arXiv — 2026-12-01

The paper is now on arXiv as [2611.40962](https://arxiv.org/abs/2611.40962). The README links there; `paper/InsightPro.pdf` (the earlier
copy built from the paper source) stays in place for existing links.

# Public domains — 2026-12-01

The public read-only InsightPro API and the demo moved to their final domains,
<https://insightpro-api.einsia.ai> and <https://insightpro-demo.einsia.ai> (a dedicated host; same code, data
and responses as before). Updated: README, `.env.example`, the copy-paste prompt, the integrated reviewer
protocol, and `tools/` (the helper client now defaults to the new API). Earlier entries below keep the
addresses that were current at the time.

# Single: five isolated one-idea sessions per domain — 2026-11-30

Single now runs the same way for every generation model: each domain starts five
isolated sessions, and each session delivers exactly one complete Idea Card
(`IDEAS.json` of length 1). The runtime binds the five accepted cards into one frozen
domain-level scoring source (`runs/<domain>/evaluation_source.json`); a domain advances
only when all five sessions are accepted, and the independent score-blind selector
still fixes Top1 among the five cards. Changed: `system/single-*/prompts/generation.md`
(one idea), `system/runtime/single.py` (`prepare_domain`, `domain_worker`, `assemble`),
`cli.py` (internal `session` action; budgets count sessions, 5 per Single domain),
`single_selector.py`, `blueprint.py` (search logs of all five sessions), and
`release.json` (`sessions_per_domain` 5, `ideas_per_session` 1). Multi is unchanged:
each author still drafts five cards. The copy-paste prompts in `docs/` ask for one idea
as well.

# LitGraph renamed to InsightPro — 2026-11-30

The literature library was called LitGraph in earlier releases; it is now InsightPro
everywhere: prompts, code, environment variables (`LITGRAPH_*` -> `INSIGHTPRO_*`, e.g.
`INSIGHTPRO_API_BASE_URL`), data keys (`litgraph_domain_ids`, `litgraph_support`,
`litgraph_api` -> `insightpro_*`), folders (`data/insightpro-context/`,
`system/*/insightpro/tools/`) and the Hugging Face dataset (`Einsia/LitGraph` ->
`Einsia/InsightPro`). Only the name changed. The public API moved to a temporary `insightpro-api` host (same service as the
former `litgraph-api` host; now <https://insightpro-api.einsia.ai>). Kept: original source paths in `provenance/source_files.json`.

# English translation — 2026-11-29

The whole release is now in English. The generation prompts (`system/*/prompts/`),
the Reconstruction prompts (`benchmarks/founder/prompts/`, where the `*.zh.txt` files
lost their `.zh` suffix), the judge rubrics and output contracts (`benchmarks/reviewer/`,
`benchmarks/interesting/`, the scoring files in `system/baselines/snapshot/`), the web
snapshots, all documentation, code comments and messages were translated in place.
Prompt and code were changed together wherever code checks text that a prompt asks the
model to produce (for example the Research Blueprint section headings, and the
"paper_id <number>: <title>" citation form). The experiments themselves were run with
the Chinese originals, which remain in the git history up to commit `c5351db`; the
translated prompts have not been re-run, so they are a faithful English rendering, not
the exact inputs behind the paper's scores.

Kept in Chinese at that point: the InsightPro domain material, the domain task texts and the
Reconstruction answers (data, as used in the experiments), and a few code literals that
must match that Chinese data or Chinese model output (each marked with an English
comment). The data was switched to English on 2026-12-01 (next section); the code
literals stay, because they match Chinese inputs and outputs of the recorded runs. Hash records follow the existing conventions: `system/*/release.json` pins the
translated prompts, `provenance/source_files.json` marks translated files `adapted`, and
translated snapshot rows are marked `translated` in `system/baselines/source_manifest.json`
and in the two `SOURCE.json` files, with `source_sha256` still recording the original.

# Paper alignment — 2026-11-29

* Baselines: InsightAgents was removed (it is not among the paper's compared systems);
  `system/baselines/` now lists seven methods. The compared systems are these seven plus
  IdeaScientist and CoI. Their upstream commits are recorded in `baselines/*/source.json`.
* Reconstruction: the three supplementary Efficiency targets and their three tasks were
  removed from `benchmarks/founder/data/` (and the Efficiency plan file), so the release
  data are exactly the paper's 69 targets / 58 tasks / 37 domains.
* Case studies and the old demo site (`case_studies/`, `demo/`, the demo workflow and its
  test) were removed; the demo link is left empty until the new site is published.
* Scoring documentation now states the protocols behind the paper's numbers: C/I/S use
  the offline raw-paper evidence (offline-common-raw-evidence-v1, no condensed
  insight/problem entries) and Novelty is judged one proposal at a time.
* Added source snapshots for the web version: `system/single-api-web/` (the 2026-11-27
  Astra S11 web-draft generation batch) and `benchmarks/reviewer/web_evidence_v1/` (the
  web-evidence C/I/S protocol). They are recorded with source hashes in their own
  `SOURCE.json` and are not part of the four portable `system/run.py` configurations.
* README lists the five generation models used in the paper.
* The generation model is configurable: `system/run.py --model / --effort / --base-url`
  (or `INSIGHTPRO_GENERATION_MODEL` / `_EFFORT` / `_BASE_URL`); the default stays
  `gpt-6-astra` / xhigh, and each `run.json` records the values used.
* Demo: <https://insightpro-demo.einsia.ai>; homepage: <https://lab.einsia.ai/insightpro>.
* InsightPro API: the public read-only endpoint moved from the temporary tunnel
  `kevin-wake-stuffed-anti.trycloudflare.com` to a stable temporary domain
  (now <https://insightpro-api.einsia.ai>) (README, `.env.example`, the copy-paste prompt and
  the integrated reviewer protocol); responses are identical.

# Code organization revision — 2026-11-12

## Offline AR baseline source snapshot — 2026-11-18

The current offline baseline adapters (seven since 2026-11-29) are indexed under
[`system/baselines/`](../system/baselines/README.md). The snapshot includes native
integration code, the local literature service, the isolated model bridge,
same-input recovery code and the current scoring implementation. Its own
`source_manifest.json` records original and published hashes; source files are
copied byte for byte. CycleResearcher v5 retains upstream parsing and tutorial
selection, and Dr. Claw retains the uncapped offline workflow.

This is a deployed-source snapshot, not an additional portable installation
target for `system/run.py`. Machine paths and binding checks remain explicit.
Upstream checkouts, corpora, domain materials, environments and fresh acceptance
receipts must be prepared separately. Live queues, credentials, historical
requests, results and checkpoint data are excluded. Packaging does not grant
runtime approval, restart an experiment or establish benchmark completion.

Run `python system/baselines/check.py` for an offline source integrity check.
The existing portable four-system entry points and their frozen prompts are
unchanged.

## Original portable release

This is a source-code release assembled from the completed InsightPro experiments.
It does not overwrite or restart the original experiments.

* Four InsightPro configurations come from `current-six-v4-20261108`. Their Chinese
  generation prompts retain their original bytes and hashes. Multi uses six
  authors, one discussion/revision round and independent selection. The heavy
  v10 workflow is not substituted for multi.
* The two Full configurations share an 8.3 MB snapshot containing 7,641
  domain-specific insights/problems. Each verifies its original per-domain
  hashes. This is not the complete InsightPro paper database. API configurations
  do not mount these snapshots.
* The native runtime's host-specific directory lookup and dependency loading
  were replaced with repository-relative paths and explicit environment
  configuration. The Blueprint endpoint example is now `{api_base}` and is
  filled at runtime. Original cards and source evidence remain immutable.
* Baselines include the deployed CoI chain-recovery source and delivery-v10
  recovery/validation code, plus the native IdeaScientist inference tree. Native
  OpenAlex credential loading supports an explicit environment value. Unused
  model-training code, private credentials, caches and historical outputs are
  excluded. Third-party license files remain alongside each source tree.
* Reviewer acquisition, scoring rubrics, parsers and weights are preserved.
  A portable native CLI transport replaces the host-specific chained transport
  wrappers. Interesting uses the existing read-all schedule and validators.
  IS Bench retains the original prompt generators and reference projection.
* Founder includes task definitions, exported judge truth, prompt protocol and
  v2 matching rubric. The portable scorer checks the complete candidate/target
  Cartesian product. Machine-bound historical campaign launchers and cutoff
  databases are not bundled; cutoff data must be prepared separately.
* All public preparation commands are separate from model-calling commands.
  The release was checked with offline fixtures, original regression tests,
  import checks and source/prompt checksums. No new paid generation or judgment
  was launched to package this release; the new entry points have not produced
  a fresh replication of the paper's scores.

`provenance/source_files.json` records source hashes. A source path that is not
present in the release is marked `omitted`; helpers reduced to reusable
functions are marked `adapted`. `provenance/release_files.json` records the
published artifact hashes. The release excludes Web, Mixed and no-tools
generation conditions from its supported system list.

## English data by default — 2026-12-01

The data used by the experiments is now in English by default, completing the
translation of 2026-11-29:

- `data/insightpro-context/<domain>/full_context.jsonl` (the Full condition's injected
  domain material, 7,641 records in 38 domains) comes from the English edition of the
  InsightPro dataset ([Einsia/InsightPro](https://huggingface.co/datasets/Einsia/InsightPro),
  release 2026-11-12; the Chinese edition is the dataset's tag `insightpro-20261112-zh`).
  Record IDs, kinds, paper lists, counts and order are unchanged; only the text fields
  (`unit_name`, `statement`, `mechanism`, `scope`, technique names) are English.
- `data/domains.json`, `baselines/tasks/<domain>/{domain.json,task-one.md}`,
  `system/*/domains/<domain>/task.json` and `system/*/release.json` use the dataset's
  English domain names and English task texts.
- `benchmarks/founder/data/tasks.jsonl` names the domains in English, and
  `targets.jsonl` takes its ground truth (thesis, problem, insight, mechanism, technique)
  from the English paper cards; the family excerpts were translated.

The Chinese files exactly as used in the experiments are kept under `zh/` at the same
relative paths (`zh/README.md`); `python3 zh/use_chinese.py` puts them back in place to
reproduce a Chinese run and `git restore .` returns to English. `system/*-full/release.json`
pins the English context hashes (the copies under `zh/` pin the original ones), and
`provenance/release_files.json` lists both versions. The paper's scores were produced
with the Chinese data.

## Project rename — 2026-11-27

The project was renamed from IdeaX to InsightPro (GitHub repository
`Einsia/IdeaX` → `Einsia/InsightPro`). Every occurrence of the old name in the
release was replaced, including the frozen prompts (`system/*/prompts/blueprint.md`,
the founder prompts now named `benchmarks/founder/prompts/insightpro_*`), the
reviewer prompt, the judge code, environment variables (`IDEAX_*` →
`INSIGHTPRO_*`), tool and schema identifiers and the `system/*/insightpro/`
directories. Only the name changed; no instruction, rubric, selection rule or
parameter changed. Affected entries in `provenance/source_files.json` are marked
`adapted`, and renamed baseline snapshot files are marked `renamed` in
`system/baselines/source_manifest.json` (their `source_sha256` still records the
original file).

Evaluation outputs prepared before the rename pin the old implementation and
prompt hashes; verify them with the pre-rename commit `a98d491`.
`provenance/benchmark_reporting_20261119.json` is a dated record and keeps the
pre-rename hashes. Names of things outside the release are unchanged: the
Hugging Face Space, server paths, archived run directories, archived system ids
in earlier mapping files and the source archive name.

## Standalone Single API prompt — 2026-11-12

`docs/single_api_copyable_en.md` (originally `docs/single_api_copyable_zh.md`) derives from the
Single API prompt and preserves its research requirements. It replaces workspace-specific
client commands with direct HTTP instructions, supplies the current public
InsightPro endpoint, and makes the domain and output location portable. Its source
and output hashes are recorded in `provenance/single_api_copyable_en.json`.
The original experiment prompts and their release hashes are unchanged. The
public endpoint requires no InsightPro credential but is a temporary tunnel URL.
