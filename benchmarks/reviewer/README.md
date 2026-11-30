# Generation C/S/I · Original Three-Axis Reviewer

Astra and Opus each review once, using the same frozen evidence packet. The raw JSON fields `N/I/S` and the prompt are kept;
the paper displays them as **C/I/S**: the original `N` denotes Contribution and must not be treated as an independent Novelty score.
Generation Novelty is scored independently per proposal (single-card input, without seeing other proposals from the same system and domain) and divided by 20 for display on 0–5; the old five-proposal panel protocol is archived separately and its scores are not reused.

The C/I/S evidence for the paper scores comes from the offline raw-paper-library protocol offline-common-raw-evidence-v1
([`offline_evidence.py`](../../system/baselines/snapshot/phases/offline-20261117/scoring/offline_evidence.py)):
it retrieves from a common frozen raw-paper library by the proposal's problem and mechanism, marks each paper as full text / abstract / metadata, and contains no condensed InsightPro insight/problem entries.
The InsightPro entry evidence acquisition in this directory's `vendor/evaluate.py` is a portable entry point and was not used to produce the paper scores. The web-evidence version is in [`web_evidence_v1/`](web_evidence_v1/README.md).

Use `python benchmarks/evaluate.py generation cis prepare/check/run/report …`,
or the original `pipeline.py` entry point. For the full four-dimension definitions and the merged dual-judge report, see the [Generation notes](../generation/README.md).
A single review has no repeat-review standard deviation; historical three-repeat reviews and the tool-based integrated prompt are each kept as independent protocols and are not ranked together.
