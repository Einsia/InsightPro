# IS: IdeaScientist External Metrics

Existing idea cards or Blueprints are scored with the public IdeaScientist evaluation prompts. Each output is assessed once each by GPT (Astra/xhigh) and Claude (Opus 5.5/xhigh). Cards/Blueprints and different generation models get separate directories.

| Metric | Scale and meaning |
|---|---|
| Actionability | 1–10, how executable it is |
| Specificity | 1–10, how specific it is |
| Clarity | 1–10, clarity |
| Impact | 1–10, impact |
| Soundness | 1–10, soundness of the argument |
| Relevance | 1–10, relevance to the given research task |
| Quality mean (Q) | Unweighted mean of the six dimensions above |
| Literature novelty (N) | 1–10, novelty compared with the frozen current literature |
| Structural transfer | 0/1; requires source/target settings, mechanism, shared structure, adaptation and evidence from the original text |

Q does not include novelty or transfer. The IS N is not Generation's conceptual Novelty and is not divided by 20. The reference-material projection for novelty keeps problems, challenges and mechanisms, and excludes abstracts and measured results. Quality is based on the proposal itself; relevance is based on the task actually given, and the task is not inferred backwards from the answer.

This is a **current-literature adaptation of existing outputs**; it does not pass itself off as a reproduction of the original IdeaScientist historical-cutoff tasks. This adaptation does not define the original paper's Overall: the report keeps `Overall: null` and the reason, and does not invent an ad hoc weighting formula.

## Commands

First complete the independent Generation C/S/I evidence acquisition; IS reuses the same frozen evidence.

```bash
python benchmarks/evaluate.py is prepare --input runs/cis --out runs/is
python benchmarks/evaluate.py is run --out runs/is --workers 16
python benchmarks/evaluate.py is report --out runs/is
```

Structural transfer requires explicit mechanism text in the native output. For Markdown or Blueprint input, add `--mechanisms mechanisms.json` at prepare time, with content `idea_id -> mechanism text of the original output`; mechanisms must not be rewritten according to scores.

`results.json` keeps the raw results; `paper_scores.json` reports, for GPT/Claude, the six dimensions, Q, N, transfer, and each metric's valid/missing counts under the fixed target of 190. Unscored items are not filled with zero.

Source: [requests and validation](../ideascientist/rescore.py), [original prompts](../ideascientist/vendor/prompts.py), [execution entry point](../run.py), [dual-judge report](../shared/paper_report.py).
