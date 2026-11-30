# Benchmark Evaluation: Generation, Reconstruction, IS

All three evaluations report **GPT (Astra / xhigh) and Claude (Opus 5.5 / xhigh)** separately.
Each output is scored once, independently, by each judge; generation models and judge models are registered separately. Each generation model uses its own inputs, manifest and output directory, the two judges share no scoring history, and their scores are not merged into one mean.

| Benchmark | Metrics | Description and source |
|---|---|---|
| **Generation** | **C, N, S, I** | [Four-dimension definitions and commands](generation/README.md); [Reviewer](reviewer/pipeline.py) and [Novelty](interesting/read_all.py) |
| **Reconstruction** | Grade, direction hit rate, mechanism hit rate | [Historical reconstruction protocol and commands](reconstruction/README.md); [matching rubric](founder/rubric.py) |
| **IS** | Six quality dimensions, quality mean, literature novelty, structural transfer | [Adaptation scope and commands](is/README.md); [request construction and validation](ideascientist/rescore.py) |

The unified entry point is [`evaluate.py`](evaluate.py); report mapping and completeness checks are in [`shared/paper_report.py`](shared/paper_report.py). The original `run.py reviewer / interesting / founder / ideascientist` entry points are kept; the original prompts, raw scoring fields and success caches are not rewritten.

```bash
python benchmarks/evaluate.py --help
```

## Shared Inputs and Run Rules

- Research material comes from a local offline corpus or a frozen evidence packet; model APIs may be used. C/S/I evidence acquisition in the new entry point accepts only the local offline InsightPro service; when complete evidence already exists, it is reused directly. Research tools are disabled in scoring sessions. Deployments must still network-isolate research processes; address checks do not replace disconnection.
- Generation N is reviewed independently per proposal, keeping the same original proposal, the original rubric and each judge's own success cache for that version. The old five-proposal panel protocol is archived separately, and its scores cannot be reused as the new-version N. `prepare`, `check` and `report` do not call models; `run` does.
- The new entry point allows raising the scoring workers of a single run to at most **200**; the default quota stays small. Generation, scoring, subagents and other batches of the current experiment share one physical request rate-limiting bridge, with a combined hard cap of **200** actual model requests (latest authorization, 2026-11-19). The batch scoring quotas are GPT 128, Claude 12 and Reconstruction/IS 4, 144 in total; when running several commands they must also share admission and cannot each take all 200. The CLI worker parameter by itself provides no cross-process rate limiting.
- Credentials are loaded from a protected profile or the environment; see `.env.example` in the repository root for configuration. Do not commit credentials, real run logs or private configuration.
- API/adaptation/review failures are retried a bounded number of times with backoff from the original input and checkpoint, keeping successful steps and actual usage. An explicit policy refusal to review is not bypassed by switching keys, models or providers.

## Coverage and Reporting

By default Generation has **38 × 5 = 190** target slots per system/generation model, and each of the two judges has this denominator. The report keeps the actual valid count, the success mean, the number of confirmed native-failure zeros, the covered mean and the missing count; `full_mean` is given only when all targets of the metric are covered. Not yet started, missing original proposal, API failure, adapter_invalid and external review failure cannot be automatically filled with zero; temporary zero-score scenarios are not written back to the original reviews. N takes each proposal as a separate input, so existing proposals can be scored before a domain has all five.

A native-failure zero is a benchmark outcome, not a judge score. The old `zero_score_outcomes.json` of the public entry point only admits existing, verifiable native prior-art-search termination types; it is not a general certifier for arbitrary failure labels. Per-slot certification for the current AR batch and the offline scoring snapshot are in [system/baselines](../system/baselines/README.md).

Top1 must be the first-ranked item recorded by the selector before external review. Card/Blueprint results, different evidence protocols, generation models and historical three-repeat review results are saved separately. The IS adaptation of existing outputs does not define the original paper's Overall, and the six-dimension mean is not passed off as Overall.

## Source Scope

The public portable entry point provides the single-pass dual-judge flow and the paper reporting layer. The original Reviewer's `N` is displayed in the paper as Contribution (C); the paper's Novelty (N) comes from the independent Interesting score divided by 20, and the two must not be confused. The current AR offline evidence acquisition, material versions and recovery have an [independent source snapshot](../system/baselines/README.md). The C/I/S evidence for the paper scores comes from the offline raw-paper-library protocol in that snapshot (offline-common-raw-evidence-v1: it provides only the full text, abstract or metadata of raw papers, with no condensed InsightPro insight/problem entries), and Novelty is a per-proposal single-card review; the InsightPro entry evidence acquisition of the new entry point is a portable version that was not used to produce the paper scores; see the [Reviewer notes](reviewer/README.md) for details. Passing the offline checks does not mean the paper scores have been rerun and reproduced with the new entry point.
