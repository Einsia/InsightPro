# Generation 的 C/S/I · 原三维 Reviewer

Astra 与 Opus 各评一次，使用同一冻结证据包。原始 JSON 字段 `N/I/S` 与 prompt 保留，
论文显示映射为 **C/I/S**：原 `N` 表示 Contribution，不能当作独立 Novelty 分数。
Generation 的 Novelty 逐份独立评分（单卡输入，看不到同系统同领域的其他提案），并除以20显示为0–5；旧五份 panel 协议单独留档，分数不复用。

论文分数的 C/I/S 证据来自离线原始论文库协议 offline-common-raw-evidence-v1
（[`offline_evidence.py`](../../system/baselines/snapshot/phases/offline-20261117/scoring/offline_evidence.py)）：
按提案的问题和机制从共同冻结的原始论文库检索，逐篇注明全文 / 摘要 / 元数据，不含 InsightPro 压缩的 insight/problem 条目。
本目录 `vendor/evaluate.py` 的 LitGraph 条目取证是便携入口，没有用来产生论文分数。联网证据版见 [`web_evidence_v1/`](web_evidence_v1/README.md)。

使用 `python benchmarks/evaluate.py generation cis prepare/check/run/report …`，
或原 `pipeline.py` 入口。完整四维定义与双裁判合并报告见[Generation说明](../generation/README.md)。
一次评审没有复评标准差；历史三次复评、工具型 integrated prompt 均保留独立协议，不混排。
