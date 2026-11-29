# Reconstruction: historical contribution reconstruction

Evaluates whether proposals generated from earlier literature can reconstruct research contributions that appeared later. Generation must use date-cutoff offline literature, and the generation model's training cutoff must be verified to precede the task date. Target papers are for the judges only and must not be placed in the generation workspace; outputs from open-ended Generation over current literature cannot be used directly as historical-reconstruction input.

GPT (Astra) and Claude (Opus) independently judge every candidate × target pair:

| Level | Meaning |
|---|---|
| 0 | Unrelated, or only the same broad topic |
| 1 | Same direction, different key mechanism |
| 2 | Same or closely related key mechanism |
| 3 | Problem and key mechanism substantially the same |

Each task has ten ranked candidates, and each target takes the highest level among them. **Grade** is that level, **direction hit** rate is Grade≥1, and **mechanism hit** rate is Grade≥2. The two judges are reported separately. The main report first averages over targets within a domain, then weights the target domains actually present equally; the historical target-weighted mean is stored separately.

The frozen data in the repository actually contain **37 target domains, 58 domain–cutoff tasks, and 69 main targets**. Another 3 supplementary targets do not count toward the main mean. The 38-domain denominator of open-ended Generation must not be reused; extending to 38 domains requires freezing a new target version. The report computes coverage from the target data, and the full `domain_mean` is null if any target has not been judged.

## Input and commands

Each entry of `submissions.json` contains `system`, a `task_id` from the task list, ten `cards`, and:

```json
{
  "generation_protocol": {
    "web_access": false,
    "literature_before": "2025-09-01",
    "generator_training_before": "2025-08-01"
  }
}
```

The dates are only an example; the actual dates must match the task, the generation model, and the literature evidence. The metadata declaration does not replace a leakage audit.

```bash
python benchmarks/evaluate.py reconstruction prepare --input submissions.json --out runs/reconstruction
python benchmarks/evaluate.py reconstruction run --out runs/reconstruction --workers 16
python benchmarks/evaluate.py reconstruction report --out runs/reconstruction
```

`results.json` and the per-pair judgments keep their original format; `paper_scores.json` additionally gives the GPT/Claude domain-weighted results, the historical target-weighted results, and coverage counts. A missing judgment does not default to 0. The maximum match within the budget does not change Generation's rule of using the selector's Top1 before external evaluation.

Source: [original rubric](../founder/rubric.py), [tasks and targets](../founder/data/), [preparation and scoring](../run.py), [domain-weighted report](../shared/paper_report.py).
