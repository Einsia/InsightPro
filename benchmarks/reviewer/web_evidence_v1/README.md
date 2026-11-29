# 联网证据版 C/I/S 评审（web-evidence-v1）

在论文所用的离线原始论文库协议（offline-common-raw-evidence-v1，见
[`offline_evidence.py`](../../../system/baselines/snapshot/phases/offline-20261117/scoring/offline_evidence.py)）之上，
加入有界的公开检索，用来检查离线库之外是否有更接近的已有工作。评审 prompt、评分字段与离线版相同；Novelty（N）不受影响。

流程（每张卡两次沙箱阶段，沙箱本身仍无网络）：

1. **plan**（沙箱内）：离线检索规划之外，再写 5–6 条公开检索词——arXiv 每条不超过 3 个词，至少 2 条 OpenAlex 按相关度、至少 1 条按日期排序。
2. **宿主检索**（`run_web_cis.py`）：arXiv 走跨进程共享的间隔（≥ 3.5 s），OpenAlex 用宿主侧 key；arXiv 命中少于 3 条时改为任一词匹配再查一次；遇到 429 时新的 arXiv 检索暂停 15 分钟。每条检索最多保留 8 条结果，只取题录与摘要。
3. **日期规则**：首次公开时间晚于该卡生成完成时间的结果不给评委看（只有日期、且与完成日同一天的也算之后；没有日期的不给看），单独记为 `later_public_work`。
4. **finish**（沙箱内）：整理员在离线候选之外最多再选 6 篇公开结果（标明是否已在离线库中），冻结证据包后由原评审 prompt 评分；输出契约多一行"离线库之外"的说明。

文件：`collect_web.py`、`gpt_cis_web.py`（沙箱侧，复用快照里的冻结评分运行时与离线启动器），`run_web_cis.py`（宿主驱动：并发、花费上限、429 暂停与断点续跑），`spec/`（协议说明与三段 prompt 改动）。`SOURCE.json` 记录每个文件的来源与 SHA-256。

这是 2026-11-29 对 Astra S11 两组共 378 张卡重评时使用的源码快照（只用 Astra 裁判、只重评 C/I/S）。机器路径保持原样，需要按自己的环境配置；论文主结果的 C/I/S 仍是离线协议，不与本协议的分数混用。
