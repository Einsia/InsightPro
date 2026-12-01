# Chinese originals

The repository is in English by default. The experiments in the paper were run in Chinese; this directory keeps the
Chinese files exactly as they were used, at the same relative paths as their English versions:

| Path under `zh/` | What it is |
|---|---|
| `data/insightpro-context/<domain>/full_context.jsonl` | InsightPro domain material (insights and problems) injected in the Full condition, 38 domains |
| `data/domains.json`, `baselines/tasks/<domain>/domain.json`, `baselines/tasks/<domain>/task-one.md` | Benchmark domain records and task texts |
| `system/<system>/domains/<domain>/task.json`, `system/<system>/release.json` | Domain names used by the four systems |
| `benchmarks/founder/data/tasks.jsonl`, `targets.jsonl`, `plans/main_min2_per_target_plan.jsonl` | Reconstruction (founder) tasks, ground-truth answers and the family plan |

The English domain material is the English edition of the InsightPro dataset
([Einsia/InsightPro](https://huggingface.co/datasets/Einsia/InsightPro), release 2026-11-12); the Chinese edition is the
dataset's tag `insightpro-20261112-zh`. Record IDs, paper IDs, counts and order are identical in both languages.
The prompts and judge rubrics were translated into English in place on 2026-11-29; their Chinese originals are in the
git history up to commit `c5351db`.

To reproduce a run in Chinese, put these files back in place and undo afterwards:

```bash
python3 zh/use_chinese.py
git restore .
```
