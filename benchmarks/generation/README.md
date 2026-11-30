# Generation: C, N, S, I

Each system and each generation model uses 38 domains × 5 original proposals. GPT and Claude each score once, independently, and the four dimensions are reported separately rather than merged into one total score.

## C — Contribution (1–5)

The substantive new knowledge or new capability that the proposal still retains relative to the closest prior work. Evidence is acquired independently and then frozen into one shared evidence packet, distinguishing abstracts, structured source cards and body text. **The original Reviewer JSON field `N` maps to the paper's `C`**; the original field and prompt are not rewritten.

## N — Novelty (0–5)

Assesses non-obvious conceptual breakthroughs, such as mechanism connections, problem reformulations and new research directions. No external retrieval is performed. The current version is **`interesting-independent-single-card-v1`**: each original proposal is input on its own, and GPT and Claude each use an independent context. Each judge first pre-reads this single proposal and takes notes, then scores based only on that same original text and its own notes; it receives no other proposals and no cross-proposal calibration notes.

The original Interesting score is 0–100, **`N = score / 20`**, with no early rounding. The original rubric allows a single-proposal input, and its definitions, score bands and acceptance rules stay the same. Missing other outputs from the same domain do not block the N review of proposals that already exist; each system still keeps the target denominator of 190 slots, and missing slots are not filled with zero.

On 2026-11-19, at the user's request, the protocol switched from joint pre-reading of five proposals to independent per-proposal review. N for every system in the same table must be re-scored uniformly; old panel scores and their actual usage are kept separately and must not be mixed into the new version's means. Successful C/I/S results can be reused. The underlying `run.py interesting --novelty-unit panel` keeps the historical grouping feature, and the Generation report refuses to use old panel results as the new-version N.

## S — Soundness (1–5)

Whether the premises, mechanism and expected outcome form a coherent argument. Not yet having run experiments, or high execution cost, is not by itself a reason to deduct points. Comes from the original Reviewer `S` and uses the same frozen evidence as C and I.

## I — Importance (1–5)

The value of the problem itself and the progress that achieving the research goal would bring. Comes from the original Reviewer `I`. The historical Reviewer weighted total is kept, but it does not replace the four independent metrics here.

## Inputs and Commands

The input is a JSON array; each item contains `system`, `task_id`, `idea_id` and `idea_text`, plus context such as `domain_ids` and `task_context`; `selector_top1` may be attached. Each output directory holds only one generation model; if a `generation_model` field is provided, it is checked for consistency. See the [running guide](../../docs/RUNNING.md#benchmark-commands) for the full format.

```bash
# Prepare inputs; does not call models.
python benchmarks/evaluate.py generation cis prepare --input cards.json --out runs/cis
python benchmarks/evaluate.py generation novelty prepare --input cards.json --out runs/novelty

# If evidence still has to be acquired, first deploy a service that only accesses the local frozen corpus; if evidence already exists, see the alternative command below.
export INSIGHTPRO_API_BASE_URL=http://127.0.0.1:8900
python benchmarks/evaluate.py generation cis run --out runs/cis --astra-concurrency 8 --opus-concurrency 8
python benchmarks/evaluate.py generation novelty run --out runs/novelty --workers 16

# Merge after verifying both sets of original inputs and receipts; does not call models.
python benchmarks/evaluate.py generation report --reviewer runs/cis --novelty runs/novelty --generation-model gpt-6-astra --expected-slots 190 --out reports/generation
```

When frozen evidence for the same rubric already exists, use the command below instead of the first CIS prepare; it must use a new output directory that does not yet exist, and old judge scores are not imported:

```bash
python benchmarks/evaluate.py generation cis prepare --from-evaluation frozen-cis --out runs/cis
```

The runs above execute sequentially; running several commands in parallel requires separately coordinating the combined physical request limit of 200 across all generation, scoring and subagent work; the current scoring worker quotas total 144 (GPT 128, Claude 12, R/IS 4). `scores.json` keeps two rows per system, GPT and Claude, with each metric's denominator/coverage/success mean; each cell of `REPORT.md` is ordered **GPT / Claude**, and incomplete means are shown as pending.

Source: [C/S/I pipeline](../reviewer/pipeline.py), [rubric](../reviewer/reviewer_prompt.md), [Novelty pre-reading](../interesting/read_all.py), [scoring loop](../run.py), [report mapping](../shared/paper_report.py).
