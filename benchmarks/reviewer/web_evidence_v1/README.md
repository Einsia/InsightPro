# C/I/S review with web evidence (web-evidence-v1)

On top of the offline raw-paper corpus protocol used in the paper (offline-common-raw-evidence-v1, see
[`offline_evidence.py`](../../../system/baselines/snapshot/phases/offline-20261117/scoring/offline_evidence.py)),
this adds a bounded public search to check whether closer existing work exists outside the offline corpus. The review prompt and score fields are the same as in the offline version; Novelty (N) is unaffected.

Flow (two sandbox phases per card; the sandbox itself still has no network):

1. **plan** (in the sandbox): in addition to the offline query plan, write 5–6 public queries — each arXiv query has at most 3 terms, at least 2 are OpenAlex queries sorted by relevance, and at least 1 is sorted by date.
2. **Host search** (`run_web_cis.py`): arXiv uses a spacing shared across processes (≥ 3.5 s) and OpenAlex uses the host-side key; when an arXiv query returns fewer than 3 hits it is asked once more with any-term matching; on a 429, new arXiv searches pause for 15 minutes. Each query keeps at most 8 results, with bibliographic metadata and abstracts only.
3. **Date rule**: results first made public after the card's generation finished are not shown to the judge (a result dated only by day that falls on the finish day also counts as after; results without a date are not shown either) and are recorded separately as `later_public_work`.
4. **finish** (in the sandbox): beyond the offline candidates, the curator selects at most 6 more public results (each marked as to whether it is already in the offline corpus); after the evidence packet is frozen, the original review prompt scores the card; the output contract gains one line explaining the material "outside the offline library".

Files: `collect_web.py` and `gpt_cis_web.py` (sandbox side, reusing the frozen scoring runtime and offline launcher from the snapshot), `run_web_cis.py` (host driver: concurrency, spending cap, 429 pauses and resumption from checkpoints), `spec/` (protocol notes and the changes to the three prompts). `SOURCE.json` records each file's source and SHA-256.

This is the source snapshot used on 2026-11-29 to rescore the 378 cards of the two Astra S11 groups (Astra judge only, C/I/S only). Machine paths are kept as they were and must be configured for your own environment; the C/I/S in the paper's main results still use the offline protocol and are not mixed with scores from this protocol.
