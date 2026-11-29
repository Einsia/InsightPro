# Current offline AR baselines

This directory holds the adapter sources for the seven baselines of the current offline batch (2026-11-18), together with the shared network-isolated execution, model bridge, local literature access, failure recovery, and scoring implementations. [catalog.json](catalog.json) records the comparison scope and the upstream commits.

| System | Scope | Native workflow and adaptation |
|---|---|---|
| [AutoResearchClaw](autoresearchclaw/README.md) | Main comparison | Native stages 1–9; stops at the proposal |
| [Dr. Claw](dr_claw/README.md) | Main comparison | Native ideation, review, and selection; our extra hard cap of 30 rounds removed |
| [ResearchAgent](researchagent/README.md) | Main comparison | Native problem, method, experiment design, and validation; per-domain seed / citation / entity inputs |
| [CycleResearcher](cycleresearcher/README.md) | Main comparison | 10 candidates per slot, Standard Mode / 4 reviewers, official tutorial Top1 |
| [SciAgents](sciagents/README.md) | Main comparison | Matched domain graph and native conversation; the original-graph transfer is reported separately |
| [DeepScientist](deepscientist/README.md) | Main comparison | Native idea stage, candidate comparison, and selection; proposal-only boundary |
| [AI-Scientist v3 native ideation](ai_scientist_v3_native_ideation/README.md) | Additional | Native ideation stage, reported separately |

The existing CoI and IdeaScientist entry points remain under [`baselines/`](../../baselines/) at the repository root. The retired AI-Researcher, the old online runs, and the source probes are not part of this method list.

## Source layout

`snapshot/` keeps the relative directory structure of the deployment sources; [source_manifest.json](source_manifest.json) records the original and released SHA-256 of every file. This is a source snapshot of the deployment adapters, **not a ready-to-run package with materials and admission credentials already configured**. The sources keep the original batch's directory names, machine paths, version bindings, and recovery constraints; the old paths are not a valid configuration on a new machine.

- `snapshot/phases/offline-20261117/adapters/`: native method adapters and the in-isolation model client.
- `snapshot/phases/offline-20261117/runtime/`: network namespace, read-only mounts, Unix-socket model bridge.
- `snapshot/phases/offline-20261117/services/local_literature/`: building, searching, reading, and verifying the shared offline corpus.
- `snapshot/phases/offline-20261117/scoring/`: the current C/I/S and Novelty judging. The C/I/S evidence comes from `offline_evidence.py` (offline-common-raw-evidence-v1): only full text, abstracts, or metadata from the common frozen raw-paper corpus, with no condensed InsightPro insight/problem entries. Novelty in the main results is judged one card at a time (the same `novelty_prompt.md`, single-card input); the panel of five original proposals from the same system, model, and domain is the old protocol and is archived separately.
- `snapshot/phases/offline-20261117/staging/`: the integration versions of SciAgents and AI-Scientist v3.
- `snapshot/phases/offline-20261117/state/`: sources of the versioned recovery programs; no production queue, run state, admission issuance files, or historical checkpoints.
- `snapshot/adapters/common.py`: host-side model transport and the shared physical request limiter. Credential files are not in the repository; when migrating, configure your own protected credential location.

The current CycleResearcher selection entry point is `adapter_v5.py`: it calls the upstream parser and the tutorial's `extract_average_rating` / `max`, and keeps the original candidate order. The v4 files are kept as a dependency of the existing request carriers; the old compatibility parsing and the fail-on-missing-score policy take no part in v5 selection. The tutorial's internal fallback value is likewise not the benchmark's native-failure zero.

## Protocol

Each current method targets 38 domains × 5 output slots, Astra / xhigh. Actual model requests for generation, scoring, and subagents share a cap of **250**; process counts and internal candidate counts do not substitute for actual request counts.

Research tools access only the common offline corpus, and the public network is unreachable; the model API is reached through the host bridge. Before running, the common corpus, the network-isolation boundary, the shared limiter, the native adapter, the per-domain materials, and offline scoring must all pass acceptance. Widening the scope or the concurrency configuration does not automatically grant slot admission.

API, disk, adapter, and external judge errors are recovered from the original input, the original checkpoint, and the success cache; every actual consumption is kept, and missing usage stays unknown. Attempts are bounded with backoff; exhausting one round's budget does not mean permanent completion. Retries must not be used to pick a better proposal or review.

A native-failure zero requires independent evidence and keeps the original failure type. Unattempted slots, API failures, adapter-invalid, and evaluation-failure are not filled with zeros. The fixed-target denominator, the true success mean, and the native-failure zero coverage are reported separately; when metrics are incomplete the full mean is unknown. Novelty stays unknown when a qualified five-proposal panel is missing.

## Offline checks and reproduction dependencies

Run from the repository root:

```bash
python system/baselines/check.py
python scripts/check_release.py
```

The checks only verify the manifests, Python syntax, source file hashes, method scope, and the run-artifact exclusion rules; they do not import or execute adapters, and make no network or model calls. Passing them means the source package is complete; it does not mean the benchmark scores were reproduced or task admission was obtained.

An actual run additionally needs:

1. The upstream source at the commit specified in each method's `source.json`, plus its dependency environment; upstream repositories are not repackaged in full, and license notices are kept with each method.
2. An independently prepared and frozen common corpus, per-domain seed / graph / entity materials, and input hashes; old chats and old online results cannot serve as new inputs.
3. Configured local paths, read-only mounts, model credentials, and the shared 250-request lock pool, with isolation verified before running.
4. Fresh acceptance against the new paths and actual sources, with a versioned route / manifest / admission; old batch authorizations or success records cannot be copied to skip verification.

This release made no model calls and did not modify any running experiment. Raw results, request logs, usage, databases, graph data, keys, and papers are not in the source package. The current Astra batch and the separately planned unified-matrix are still tracked apart; publishing the sources does not mean either has finished.
